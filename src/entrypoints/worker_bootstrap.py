"""Process-local composition; no weights or provider calls at import time."""
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import threading
import time
from dataclasses import replace
from uuid import uuid4

from src.config.AppSettings import AppSettings
from src.controllers.ProcessHistopathologyReportController import ProcessHistopathologyReportController
from src.drivers.ImpleCeleryQueueDriver import ImpleCeleryQueueDriver
from src.drivers.ImpleCodexTextualReportDriver import ImpleCodexTextualReportDriver
from src.drivers.ImpleDependencyHealthDriver import ImpleDependencyHealthDriver
from src.drivers.ImpleGeminiTextualReportDriver import ImpleGeminiTextualReportDriver
from src.drivers.ImpleJsonTelemetryDriver import ImpleJsonTelemetryDriver
from src.drivers.ImpleJsonTracingDriver import ImpleJsonTracingDriver
from src.drivers.ImpleLoadedInferenceRegistryDriver import ImpleLoadedInferenceRegistryDriver
from src.drivers.ImpleLoadedTextualReportRegistryDriver import ImpleLoadedTextualReportRegistryDriver
from src.drivers.ImpleMockInferenceDriver import ImpleMockInferenceDriver
from src.drivers.ImpleOllamaTextualReportDriver import ImpleOllamaTextualReportDriver
from src.drivers.ImpleOpenAITextualReportDriver import ImpleOpenAITextualReportDriver
from src.drivers.ImplePostgresHistopathologyReportDriver import ImplePostgresHistopathologyReportDriver
from src.drivers.ImplePostgresImageStorageDriver import ImplePostgresImageStorageDriver
from src.drivers.ImplePostgresModelVersionRegistryDriver import ImplePostgresModelVersionRegistryDriver
from src.drivers.ImplePostgresRedisOperationalMetricsDriver import ImplePostgresRedisOperationalMetricsDriver
from src.drivers.ImpleTemplateTextualReportDriver import ImpleTemplateTextualReportDriver
from src.drivers.RegistrySnapshot import RegistrySnapshot
from src.dto.ModelVersionRegistrationDriverDTO import ModelVersionRegistrationDriverDTO
from src.dto.TelemetryEventDriverDTO import TelemetryEventDriverDTO
from src.dto.TelemetryMetricDriverDTO import TelemetryMetricDriverDTO
from src.services.CompleteHistopathologyReportService import CompleteHistopathologyReportService
from src.services.GenerateHistopathologyTextService import GenerateHistopathologyTextService
from src.services.ProcessHistopathologyReportService import ProcessHistopathologyReportService
from src.services.RunHistopathologyInferenceService import RunHistopathologyInferenceService
from src.services.TracingService import TracingService
from src.services.ProcessingTelemetryService import ProcessingTelemetryService


class WorkerBootstrap:
    """Own immutable loaded instances for one process incarnation.

    Register only after all components validate. Heartbeats renew each binding
    separately using the DB clock. A failed renewal retires this process; an
    external supervisor must restart it, including after native inference timeout.
    """

    def __init__(self, celery_app, settings: AppSettings | None = None, *, restart_process=None) -> None:
        self.settings = settings if settings is not None else AppSettings()
        self._app = celery_app
        self._pid = os.getpid()
        self.worker_id = str(uuid4())
        self.controller = self.inference_registry = self.textual_registry = None
        self._registry = None
        self._registrations = []
        self._resources = []
        self._stopped = threading.Event()
        self._heartbeat_lock = threading.RLock()
        self._heartbeat_thread = None
        self._ready = self._retired = False
        self._withdrawn = False
        self._restart_process = restart_process or (lambda: os._exit(75))
        self._telemetry = None
        self._operational_metrics = None
        # AppSettings has already merged the explicit .env and process values.
        values = self.settings._values
        self._heartbeat_interval = self._number(values, "WORKER_HEARTBEAT_INTERVAL_SECONDS", 15)
        self._heartbeat_ttl = self.settings.worker_heartbeat_ttl_seconds
        if self._heartbeat_interval >= self._heartbeat_ttl / 2:
            raise ValueError("worker_configuration_invalid")
        self._execution_options = {
            name: self._number(values, key, default, integer=True)
            for name, key, default in (
                ("lease_seconds", "WORKER_LEASE_SECONDS", 600),
                ("max_attempts", "WORKER_MAX_ATTEMPTS", 3),
                ("retry_base_seconds", "WORKER_RETRY_BASE_SECONDS", 30),
                ("retry_max_seconds", "WORKER_RETRY_MAX_SECONDS", 300),
            )
        }

    @staticmethod
    def _number(values, key, default, *, integer=False):
        try:
            value = float(values.get(key, default))
            if not math.isfinite(value) or value <= 0 or (integer and not value.is_integer()):
                raise ValueError
            return int(value) if integer else value
        except (ValueError, TypeError, OverflowError):
            raise ValueError("worker_configuration_invalid") from None

    def isReady(self) -> bool:
        return self._ready and not self._retired and self._pid == os.getpid()

    def requiresRestart(self) -> bool:
        return self._retired

    def _event(self, event, **fields):
        if self._telemetry is not None:
            try:
                self._telemetry.recordEvent(TelemetryEventDriverDTO(event, worker_id=self.worker_id, **fields))
            except Exception:
                pass  # Telemetry failure cannot turn a persisted delivery into loss.

    def _metric(self, name, value):
        if self._telemetry is not None:
            try:
                self._telemetry.observeMetric(TelemetryMetricDriverDTO(name=name, value=float(value)))
            except Exception:
                pass

    def _sampleOperationalMetrics(self):
        if self._operational_metrics is not None:
            try:
                for name, value in self._operational_metrics.collectMetrics().items():
                    if name in {"queue_depth", "active_workers"}:
                        self._metric(name, value)
            except Exception:
                pass

    def _validateCodex(self):
        """Check dedicated credential configuration/CLI without remote auth.

        Personal files are never copied. Dedicated CODEX_HOME and local login
        status do not establish platform-keyring/filesystem isolation, remote
        account/model access or universal unavailability of tools.
        """
        settings = self.settings
        if bool(settings.codex_api_key) == bool(settings.codex_auth_directory):
            raise ValueError("codex_authentication_required")
        if settings.codex_auth_directory:
            directory = Path(settings.codex_auth_directory).resolve()
            project_root = Path(__file__).resolve().parents[2]
            if (directory == (Path.home() / ".codex").resolve()
                    or directory.is_relative_to(project_root)):
                raise ValueError("codex_invalid_configuration")
            if not directory.is_dir():
                raise ValueError("codex_authentication_required") from None
        executable = shutil.which("codex")
        if executable is None or Path(executable).resolve().is_relative_to(Path(__file__).resolve().parents[2]):
            raise ValueError("codex_unavailable")
        try:
            with tempfile.TemporaryDirectory(prefix="codex-startup-") as directory:
                environment = {key: os.environ[key] for key in ("SystemRoot", "WINDIR") if key in os.environ}
                environment.update(CODEX_HOME=directory, HOME=directory, USERPROFILE=directory)
                environment["PATH"] = os.pathsep.join([str(Path(executable).parent), os.defpath])
                result = subprocess.run([executable, "--version"], cwd=directory, env=environment,
                    stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                    timeout=5, check=True, shell=False)
                if not re.fullmatch(rb"codex(?:-cli)? \d+\.\d+\.\d+[^\r\n]*\s*", result.stdout):
                    raise ValueError
                if settings.codex_auth_directory:
                    environment["CODEX_HOME"] = settings.codex_auth_directory
                    subprocess.run([executable, "login", "status"], cwd=directory, env=environment,
                        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                        timeout=5, check=True, shell=False)
        except (OSError, ValueError, subprocess.SubprocessError):
            raise ValueError("codex_unavailable") from None

    def _buildTextualDriver(self):
        settings = self.settings
        options = dict(timeout_seconds=settings.textual_report_timeout_seconds,
                       prompt_version=settings.textual_report_prompt_version)
        match settings.textual_report_driver:
            case "template":
                return ImpleTemplateTextualReportDriver(**options)
            case "ollama":
                return ImpleOllamaTextualReportDriver(settings.ollama_base_url, settings.ollama_model, **options)
            case "gemini":
                return ImpleGeminiTextualReportDriver(settings.gemini_model, settings.gemini_api_key, **options)
            case "codex":
                self._validateCodex()
                return ImpleCodexTextualReportDriver(model=settings.codex_model,
                    reasoning_effort=settings.codex_reasoning_effort, api_key=settings.codex_api_key,
                    auth_directory=settings.codex_auth_directory, **options)
            case "openai":
                return ImpleOpenAITextualReportDriver(
                    api_key=settings.openai_api_key,
                    base_url=settings.openai_base_url,
                    model=settings.openai_model,
                    organization=settings.openai_org_id,
                    project=settings.openai_project_id,
                    max_retries=settings.openai_max_retries,
                    max_completion_tokens=settings.openai_max_completion_tokens,
                    extra_headers=settings.openai_extra_headers,
                    user_agent=settings.openai_user_agent,
                    session_header_name=settings.openai_session_header_name,
                    **options,
                )
        raise ValueError("worker_configuration_invalid")

    def start(self):
        if self._pid != os.getpid() or self._retired:
            raise RuntimeError("worker_process_replacement_required")
        if self.isReady():
            return self.controller
        started = time.monotonic()
        startup_phase = "model_config"
        try:
            settings = self.settings
            self._telemetry = ImpleJsonTelemetryDriver(environment=settings.app_env, service="worker",
                allowed_worker_ids=(self.worker_id,), allowed_queues=("histopathology",))
            configs = settings.loadModelConfigs()
            versions = [config["model_version"] for config in configs]
            bundle_root = getattr(settings, "model_bundle_root", None)
            if bundle_root:
                from src.config.CompositeBundleLoader import CompositeBundleLoader
                versions.append(CompositeBundleLoader.loadActiveBundle(
                    bundle_root,
                )["manifest"]["model_version"])
            if len(set(versions)) != len(versions) or "v0" in versions:
                raise ValueError("worker_configuration_invalid")
            telemetry_models = ["template-v1", "template-v2", "template-v3", "gpt-5.6-luna"]
            for value in (settings.ollama_model, settings.gemini_model, settings.openai_model):
                try:
                    if value:
                        RegistrySnapshot._safeData(value)
                        telemetry_models.append(value)
                except ValueError:
                    pass
            self._telemetry = ImpleJsonTelemetryDriver(environment=settings.app_env, service="worker",
                allowed_versions=("v0", "v1", "v2", "v3", *versions), allowed_worker_ids=(self.worker_id,),
                allowed_models=telemetry_models, allowed_queues=("histopathology",))
            startup_phase = "textual_config"
            textual = self._buildTextualDriver()
            self._resources.append(textual)
            textual_drivers = {
                "v1": ImpleTemplateTextualReportDriver(),
                "v2": ImpleTemplateTextualReportDriver(
                    prompt_version="v2", timeout_seconds=settings.textual_report_timeout_seconds
                ),
            }
            configured_profile = settings.textual_report_prompt_version
            textual_drivers[configured_profile] = textual
            self.textual_registry = ImpleLoadedTextualReportRegistryDriver(textual_drivers)
            textual_versions = tuple(textual_drivers)
            load_started = time.monotonic()
            drivers = {"v0": ImpleMockInferenceDriver()}
            self._event("model.loaded", model_version="v0", duration_ms=(time.monotonic() - load_started) * 1000,
                        config_hash=RegistrySnapshot.hashConfig(RegistrySnapshot.legacyModel()))
            self._metric("model_load_duration_ms", (time.monotonic() - load_started) * 1000)
            if configs:
                # Importing the Celery app never initializes torch/CUDA.
                from src.drivers.inference_driver.ImplePytorchInferenceDriver import ImplePytorchInferenceDriver
                for path, config in zip(settings.model_config_paths, configs):
                    startup_phase = "model_load"
                    load_started = time.monotonic()
                    try:
                        driver = ImplePytorchInferenceDriver(path, settings.model_checkpoint_path,
                            high_activation_threshold=settings.heatmap_high_activation_threshold)
                        snapshot = driver.getModelSnapshot()
                        if snapshot["pre_diagnosis_version"] != config["model_version"]:
                            raise ValueError("worker_configuration_invalid")
                    except Exception:
                        self._event("model.failed", model_version=config["model_version"],
                            duration_ms=(time.monotonic() - load_started) * 1000, error_code="model_configuration_invalid")
                        self._metric("model_load_failures_total", 1)
                        raise
                    drivers[config["model_version"]] = driver
                    self._event("model.loaded", model_version=config["model_version"],
                        config_hash=snapshot["model_effective_config_hash"], duration_ms=(time.monotonic() - load_started) * 1000)
                    self._metric("model_load_duration_ms", (time.monotonic() - load_started) * 1000)
            if bundle_root:
                from src.drivers.inference_driver.ImpleCompositeInferenceDriver import ImpleCompositeInferenceDriver
                startup_phase = "model_load"
                load_started = time.monotonic()
                try:
                    driver = ImpleCompositeInferenceDriver(
                        bundle_root,
                        high_activation_threshold=settings.heatmap_high_activation_threshold,
                    )
                    snapshot = driver.getModelSnapshot()
                    version = snapshot["pre_diagnosis_version"]
                    if version == "v0" or version in drivers or version not in versions:
                        raise ValueError("worker_configuration_invalid")
                except Exception:
                    self._event("model.failed", duration_ms=(time.monotonic() - load_started) * 1000,
                                error_code="model_configuration_invalid")
                    self._metric("model_load_failures_total", 1)
                    raise
                drivers[version] = driver
                self._event("model.loaded", model_version=version,
                            config_hash=snapshot["model_effective_config_hash"],
                            duration_ms=(time.monotonic() - load_started) * 1000)
                self._metric("model_load_duration_ms", (time.monotonic() - load_started) * 1000)
            startup_phase = "dependencies"
            self.inference_registry = ImpleLoadedInferenceRegistryDriver(drivers)
            dependencies = ImpleDependencyHealthDriver(settings.database_url, settings.celery_broker_url)
            self._resources.append(dependencies)
            if not dependencies.checkPostgres() or not dependencies.checkRedis():
                raise RuntimeError("worker_dependency_unavailable")
            report_driver = ImplePostgresHistopathologyReportDriver(settings.database_url, token_pepper=settings.token_pepper)
            self._resources.append(report_driver)
            image_driver = ImplePostgresImageStorageDriver(settings.database_url)
            self._resources.append(image_driver)
            self._registry = ImplePostgresModelVersionRegistryDriver(settings.database_url,
                heartbeat_ttl_seconds=self._heartbeat_ttl)
            self._resources.append(self._registry)
            try:
                self._operational_metrics = ImplePostgresRedisOperationalMetricsDriver(settings.database_url,
                    settings.celery_broker_url, heartbeat_ttl_seconds=self._heartbeat_ttl)
                self._resources.append(self._operational_metrics)
            except Exception:
                self._operational_metrics = None
            self.controller = ProcessHistopathologyReportController(
                ProcessHistopathologyReportService(report_driver, report_driver, ImpleCeleryQueueDriver(self._app),
                    worker_id=self.worker_id, telemetry_driver=self._telemetry,
                    telemetry_versions=("v0", *textual_versions, *versions), **self._execution_options),
                RunHistopathologyInferenceService(image_driver, self.inference_registry, self.textual_registry,
                    inference_timeout_seconds=settings.inference_timeout_seconds),
                GenerateHistopathologyTextService(self.textual_registry),
                CompleteHistopathologyReportService(report_driver),
                ProcessingTelemetryService(self._telemetry, allowed_versions=("v0", *textual_versions, *versions),
                                           allowed_models=telemetry_models),
                tracing=TracingService(ImpleJsonTracingDriver()),
            )
            for version in ("v0", *versions):
                snapshot = self.inference_registry.getModelSnapshot(version)
                self._registrations.append(ModelVersionRegistrationDriverDTO(version, "classification", "Worker classifier",
                    model_snapshot=snapshot, config_hash=snapshot.get("model_effective_config_hash", RegistrySnapshot.hashConfig(snapshot)),
                    worker_id=self.worker_id))
            for version in textual_versions:
                snapshot = self.textual_registry.getTextualSnapshot(version)
                self._registrations.append(ModelVersionRegistrationDriverDTO(version, "llm", "Worker textual profile",
                    model_snapshot=snapshot, config_hash=snapshot["config_hash"], worker_id=self.worker_id))
            for registration in self._registrations:
                self._registry.registerModelVersion(registration)
            self.heartbeat()
            self._ready = True
            self._heartbeat_thread = threading.Thread(target=self._heartbeatLoop, daemon=True, name="worker-registry-heartbeat")
            self._heartbeat_thread.start()
            self._event("worker.ready", duration_ms=(time.monotonic() - started) * 1000)
            return self.controller
        except Exception:
            if startup_phase == "model_config":
                self._event("model.failed", duration_ms=(time.monotonic() - started) * 1000,
                            error_code="model_configuration_invalid")
                self._metric("model_load_failures_total", 1)
            self._event("worker.not_ready", error_code="model_configuration_invalid")
            self.stop()
            raise RuntimeError("worker_startup_failed") from None

    def heartbeat(self):
        with self._heartbeat_lock:
            if self._retired or self._pid != os.getpid():
                raise RuntimeError("worker_process_replacement_required")
            for registration in self._registrations:
                self._registry.heartbeatModelVersion(registration)
        self._sampleOperationalMetrics()

    def _heartbeatLoop(self):
        while not self._stopped.wait(self._heartbeat_interval):
            try:
                self.heartbeat()
            except Exception:
                self.retire()
                self._restart_process()
                return

    def retire(self):
        """Withdraw readiness and forbid any new job; never reuse drivers."""
        self._ready = False
        self._retired = True
        self._stopped.set()
        with self._heartbeat_lock:
            if self._withdrawn:
                return
            for registration in self._registrations:
                try:
                    self._registry.heartbeatModelVersion(replace(registration, is_active=False))
                except Exception:
                    pass  # An unavailable DB expires each binding by its own TTL.
            self._withdrawn = True
        self._event("worker.not_ready", error_code="dependency_unavailable")
        self._sampleOperationalMetrics()

    def stop(self):
        self.retire()
        if self._heartbeat_thread is not None and self._heartbeat_thread is not threading.current_thread():
            self._heartbeat_thread.join(timeout=2)
        for resource in reversed(self._resources):
            try:
                close = getattr(resource, "close", None)
                if callable(close):
                    close()
                elif getattr(resource, "_engine", None) is not None:
                    resource._engine.dispose()
            except Exception:
                pass
        self._resources.clear()
