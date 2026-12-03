"""Bootstrap criteria: real synthetic PyTorch, process reuse and safe composition."""
from contextlib import ExitStack
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
import torch

from src.config.AppSettings import AppSettings
from src.dto.ProcessHistopathologyReportJobDTO import ProcessHistopathologyReportJobDTO
from test.fixtures.worker.runtime_fixture import writeFixture, installDoubles, addJob
from src.entrypoints import worker_bootstrap as bootstrap


@pytest.fixture(autouse=True)
def isolatedSettings(monkeypatch, tmp_path):
    metrics = Mock()
    metrics.collectMetrics.return_value = {}
    monkeypatch.setattr(bootstrap, "ImplePostgresRedisOperationalMetricsDriver", Mock(return_value=metrics))
    prefixes = ("MODEL_", "HEATMAP_", "TEXTUAL_", "OLLAMA_", "CODEX_", "GEMINI_", "WORKER_", "INFERENCE_")
    for name in tuple(os.environ):
        if name.startswith(prefixes):
            monkeypatch.delenv(name)
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("DATABASE_URL", "postgresql://synthetic:synthetic@127.0.0.1:1/worker_test_disposable")
    monkeypatch.setenv("CELERY_BROKER_URL", "redis://127.0.0.1:1/15")
    monkeypatch.setattr(bootstrap.tempfile, "tempdir", str(tmp_path))
    previous = torch.get_num_threads()
    torch.set_num_threads(1)
    yield
    torch.set_num_threads(previous)


@pytest.fixture
def composed(tmp_path, monkeypatch):
    config, checkpoint, image_path = writeFixture(tmp_path)
    monkeypatch.setenv("MODEL_CONFIG_PATH", str(config))
    with ExitStack() as stack:
        doubles = installDoubles(stack, image_path)
        runtime = bootstrap.WorkerBootstrap(Mock(), AppSettings(env_file=None))
        try:
            yield runtime, doubles, (config, checkpoint, image_path)
        finally:
            runtime.stop()


def test_model_loaded_before_readiness_and_reused_for_two_full_jobs(composed):
    runtime, doubles, _ = composed
    assert not runtime.isReady()

    def heartbeat(dto):
        assert runtime.controller is not None
        assert len(doubles.loads) == 1
        assert not runtime.isReady()

    doubles.registry.heartbeatModelVersion.side_effect = heartbeat
    controller = runtime.start()
    doubles.registry.heartbeatModelVersion.side_effect = None
    assert runtime.isReady()
    assert runtime.start() is controller
    for index in range(2):
        controller.execute(ProcessHistopathologyReportJobDTO.fromDict(addJob(runtime, doubles)))
    assert len(doubles.loads) == 1
    assert doubles.report.completeReport.call_count == 2
    assert doubles.source.resolveImagePath.call_count == 2
    assert all(call.args[0].result.report_generation["fallback"] is False
               for call in doubles.report.completeReport.call_args_list)
    registrations = [call.args[0] for call in doubles.registry.registerModelVersion.call_args_list]
    assert {(item.type, item.version) for item in registrations} == {
        ("classification", "v0"), ("classification", "synthetic-worker-v1"), ("llm", "v1"), ("llm", "v2")}
    assert {item.worker_id for item in registrations} == {runtime.worker_id}


def test_gauge_collection_failure_does_not_prevent_ready_or_expose_exception(composed, capsys):
    runtime, _, _ = composed
    metrics = bootstrap.ImplePostgresRedisOperationalMetricsDriver.return_value
    metrics.collectMetrics.side_effect = RuntimeError("PRIVATE_COLLECTOR_SENTINEL")
    runtime.start()
    runtime.heartbeat()
    assert runtime.isReady()
    output = capsys.readouterr().out
    records = [json.loads(line) for line in output.splitlines() if line.startswith('{"timestamp"')]
    assert any(record.get("event") == "model.loaded" and record.get("duration_ms", -1) >= 0 for record in records)
    assert any(record.get("name") == "model_load_duration_ms" for record in records)
    assert not any(record.get("name") in {"queue_depth", "active_workers"} for record in records)
    assert "PRIVATE_COLLECTOR_SENTINEL" not in output


def test_legacy_v0_v1_runs_without_snapshot(composed):
    runtime, doubles, _ = composed
    runtime.start()
    runtime.controller.execute(ProcessHistopathologyReportJobDTO.fromDict(addJob(runtime, doubles, legacy=True)))
    result = doubles.report.completeReport.call_args.args[0].result
    assert result.classification == "cancer"
    assert result.class_scores is None and result.model_snapshot is None
    assert result.report_generation["llm_version"] == "v1"


def test_multiple_config_paths_load_and_register_each_version_once(composed, monkeypatch, tmp_path):
    runtime, doubles, (first, _, _) = composed
    second, _, _ = writeFixture(tmp_path / "second", version="synthetic-second-v1")
    monkeypatch.delenv("MODEL_CONFIG_PATH")
    monkeypatch.setenv("MODEL_CONFIG_PATHS_JSON", json.dumps([str(first), str(second)]))
    runtime.settings = AppSettings(env_file=None)
    runtime.start()
    runtime.start()
    assert len(doubles.loads) == 2
    registrations = [call.args[0] for call in doubles.registry.registerModelVersion.call_args_list]
    assert {item.version for item in registrations if item.type == "classification"} == {
        "v0", "synthetic-worker-v1", "synthetic-second-v1"}


def test_heartbeat_renews_individual_bindings_and_shutdown_withdraws_all(composed):
    runtime, doubles, _ = composed
    runtime.start()
    doubles.registry.heartbeatModelVersion.reset_mock()
    runtime.heartbeat()
    assert doubles.registry.heartbeatModelVersion.call_count == 4
    assert all(call.args[0].is_active for call in doubles.registry.heartbeatModelVersion.call_args_list)
    runtime.stop()
    assert not runtime.isReady() and runtime.requiresRestart()
    assert all(not call.args[0].is_active for call in doubles.registry.heartbeatModelVersion.call_args_list[-4:])
    with pytest.raises(RuntimeError, match="replacement_required"):
        runtime.start()


def test_retirement_serializes_with_inflight_heartbeat(composed):
    runtime, doubles, _ = composed
    runtime.start()
    entered, release, retired = threading.Event(), threading.Event(), threading.Event()
    order = []

    def heartbeat(dto):
        order.append(dto.is_active)
        if dto.is_active and not entered.is_set():
            entered.set()
            assert release.wait(timeout=3)

    doubles.registry.heartbeatModelVersion.side_effect = heartbeat
    renewing = threading.Thread(target=runtime.heartbeat)
    renewing.start()
    assert entered.wait(timeout=2)

    def retire():
        runtime.retire()
        retired.set()

    retiring = threading.Thread(target=retire)
    retiring.start()
    try:
        assert not retired.wait(timeout=0.02)
    finally:
        release.set()
        renewing.join(timeout=3)
        retiring.join(timeout=3)
    assert retired.is_set() and not runtime.isReady()
    assert order == [True] * 4 + [False] * 4
    with pytest.raises(RuntimeError, match="replacement_required"):
        runtime.heartbeat()


def test_heartbeat_failure_retires_and_requests_process_replacement(composed):
    runtime, doubles, _ = composed
    runtime._heartbeat_interval = 0.02
    restarted = threading.Event()
    runtime._restart_process = restarted.set
    runtime.start()
    doubles.registry.heartbeatModelVersion.side_effect = RuntimeError("PRIVATE_DB")
    assert restarted.wait(timeout=3)
    assert runtime.requiresRestart() and not runtime.isReady()


@pytest.mark.parametrize("failure", ["json", "weights", "head", "database", "registry"])
def test_invalid_startup_never_ready_or_consuming(composed, failure):
    runtime, doubles, paths = composed
    config, checkpoint, _ = paths
    if failure == "json":
        config.write_text("PRIVATE_INVALID", encoding="utf-8")
    elif failure == "weights":
        checkpoint.write_bytes(b"PRIVATE_INVALID")
    elif failure == "head":
        state = torch.load(checkpoint, weights_only=True)
        state["classifier.4.weight"] = torch.zeros((3, 2))
        state["classifier.4.bias"] = torch.zeros(3)
        torch.save(state, checkpoint)
    elif failure == "database":
        doubles.health.checkPostgres.return_value = False
    else:
        doubles.registry.heartbeatModelVersion.side_effect = RuntimeError("PRIVATE_DB")
    with pytest.raises(RuntimeError, match="^worker_startup_failed$") as caught:
        runtime.start()
    assert "PRIVATE" not in str(caught.value)
    assert not runtime.isReady() and runtime.requiresRestart()
    doubles.source.resolveImagePath.assert_not_called()


def test_restart_applies_new_weights_and_rejects_accepted_old_snapshot(composed, monkeypatch):
    runtime, doubles, paths = composed
    runtime.start()
    accepted = runtime.inference_registry.getModelSnapshot("synthetic-worker-v1")
    accepted["textual_config"] = runtime.textual_registry.getTextualSnapshot("v2")
    state = torch.load(paths[1], weights_only=True)
    state["classifier.4.bias"].fill_(-10)
    torch.save(state, paths[1])
    config = json.loads(paths[0].read_text(encoding="utf-8"))
    config["classes"][0]["description"] = "Synthetic reference changed after restart."
    paths[0].write_text(json.dumps(config), encoding="utf-8")
    assert runtime.inference_registry.getModelSnapshot("synthetic-worker-v1") == {k: v for k, v in accepted.items() if k != "textual_config"}
    runtime.stop()
    restarted = bootstrap.WorkerBootstrap(Mock(), AppSettings(env_file=None))
    try:
        restarted.start()
        loaded = restarted.inference_registry.getModelSnapshot("synthetic-worker-v1")
        assert loaded["checkpoint_hash"] != accepted["checkpoint_hash"]
        assert loaded["model_config_hash"] != accepted["model_config_hash"]
        doubles.source.resolveImagePath.reset_mock()
        restarted.controller.execute(ProcessHistopathologyReportJobDTO.fromDict(addJob(restarted, doubles, snapshot=accepted)))
        assert doubles.report.failReport.call_args.args[0].status == "err_model"
        doubles.source.resolveImagePath.assert_not_called()
        restarted.controller.execute(ProcessHistopathologyReportJobDTO.fromDict(addJob(restarted, doubles)))
        assert doubles.report.completeReport.call_args.args[0].result.classification == "a"
    finally:
        restarted.stop()


@pytest.mark.parametrize("provider", ["template", "ollama", "gemini", "codex"])
def test_provider_selection_fallback_and_provenance(composed, monkeypatch, provider):
    runtime, doubles, _ = composed
    values = {"TEXTUAL_REPORT_DRIVER": provider, "OLLAMA_BASE_URL": "http://127.0.0.1:1",
              "OLLAMA_MODEL": "synthetic-ollama", "GEMINI_MODEL": "synthetic-gemini",
              "GEMINI_API_KEY": "synthetic-key", "CODEX_API_KEY": "synthetic-key"}
    for name, value in values.items():
        monkeypatch.setenv(name, value)
    runtime.settings = AppSettings(env_file=None)
    monkeypatch.setattr(runtime, "_validateCodex", lambda: None)
    monkeypatch.setattr(bootstrap.ImpleTemplateTextualReportDriver, "postJson", Mock(side_effect=OSError("PRIVATE_HTTP")))
    monkeypatch.setattr(bootstrap.ImpleCodexTextualReportDriver, "_runCodex", Mock(side_effect=RuntimeError("codex_tools_observed")))
    runtime.start()
    runtime.controller.execute(ProcessHistopathologyReportJobDTO.fromDict(addJob(runtime, doubles)))
    generation = doubles.report.completeReport.call_args.args[0].result.report_generation
    assert generation["provider_requested"] == provider
    assert generation["provider_effective"] == "template"
    assert generation["fallback"] is (provider != "template")
    assert "synthetic-key" not in json.dumps(generation)
    assert generation["config_hash"] == runtime.textual_registry.getTextualSnapshot("v2")["config_hash"]


def test_v3_openai_is_composed_without_network_and_v1_v2_remain_registered(composed, monkeypatch):
    runtime, doubles, _ = composed
    monkeypatch.setenv("TEXTUAL_REPORT_DRIVER", "openai")
    monkeypatch.setenv("TEXTUAL_REPORT_PROMPT_VERSION", "v3")
    monkeypatch.setenv("OPENAI_API_KEY", "synthetic-key")
    monkeypatch.setenv("OPENAI_MODEL", "synthetic-model")
    runtime.settings = AppSettings(env_file=None)

    runtime.start()

    assert set(runtime.textual_registry._drivers) == {"v1", "v2", "v3"}
    snapshot = runtime.textual_registry.getTextualSnapshot("v3")
    assert snapshot["provider_requested"] == "openai"
    assert snapshot["model_requested"] == "synthetic-model"
    assert "synthetic-key" not in json.dumps(snapshot)
    registrations = [call.args[0] for call in doubles.registry.registerModelVersion.call_args_list]
    assert {item.version for item in registrations if item.type == "llm"} == {"v1", "v2", "v3"}


@pytest.mark.parametrize("provider", ["unknown", "gemini", "codex"])
def test_invalid_provider_or_missing_selected_credential_prevents_startup(monkeypatch, provider):
    monkeypatch.setenv("TEXTUAL_REPORT_DRIVER", provider)
    if provider == "gemini":
        monkeypatch.setenv("GEMINI_MODEL", "synthetic")
    if provider == "codex":
        runtime = bootstrap.WorkerBootstrap(Mock(), AppSettings(env_file=None))
        with pytest.raises(RuntimeError, match="startup_failed"):
            runtime.start()
        assert not runtime.isReady()
    else:
        with pytest.raises(ValueError):
            AppSettings(env_file=None)


def test_codex_probe_uses_dedicated_temporary_environment(monkeypatch, tmp_path):
    monkeypatch.setenv("TEXTUAL_REPORT_DRIVER", "codex")
    monkeypatch.setenv("CODEX_API_KEY", "synthetic-dedicated-key")
    monkeypatch.setenv("OPENAI_API_KEY", "PRIVATE_PARENT_KEY")
    binary = (
        str(Path(os.environ.get("SystemRoot", "C:/Windows")) / "System32" / "codex.exe")
        if os.name == "nt"
        else "/opt/codex/bin/codex"
    )
    monkeypatch.setattr(bootstrap.shutil, "which", lambda name: binary)
    call = Mock(return_value=SimpleNamespace(stdout=b"codex-cli 0.144.5\n"))
    monkeypatch.setattr(bootstrap.subprocess, "run", call)
    runtime = bootstrap.WorkerBootstrap(Mock(), AppSettings(env_file=None))
    runtime._validateCodex()
    args, kwargs = call.call_args
    assert args[0] == [binary, "--version"]
    assert kwargs["shell"] is False and kwargs["timeout"] == 5
    assert kwargs["stdin"] == subprocess.DEVNULL
    assert "PRIVATE_PARENT_KEY" not in json.dumps(kwargs["env"])
    assert "synthetic-dedicated-key" not in json.dumps(kwargs["env"])
    assert not Path(kwargs["cwd"]).exists()


@pytest.mark.parametrize("authenticated", [False, True])
def test_codex_dedicated_home_requires_local_login_status(monkeypatch, tmp_path, authenticated):
    auth_directory = tmp_path / "dedicated-worker-auth"
    auth_directory.mkdir()
    monkeypatch.setattr(bootstrap, "__file__", str(tmp_path / "project" / "src" / "entrypoints" / "worker_bootstrap.py"))
    monkeypatch.setenv("TEXTUAL_REPORT_DRIVER", "codex")
    monkeypatch.setenv("CODEX_AUTH_DIRECTORY", str(auth_directory))
    binary = str(Path(sys.executable).parent / "codex")
    monkeypatch.setattr(bootstrap.shutil, "which", lambda name: binary)
    calls = []

    def run(command, **kwargs):
        calls.append((command, dict(kwargs), dict(kwargs["env"])))
        if command[-2:] == ["login", "status"] and not authenticated:
            raise subprocess.CalledProcessError(1, command)
        return SimpleNamespace(stdout=b"codex-cli 0.144.5\n")

    monkeypatch.setattr(bootstrap.subprocess, "run", run)
    runtime = bootstrap.WorkerBootstrap(Mock(), AppSettings(env_file=None))
    if authenticated:
        runtime._validateCodex()
    else:
        with pytest.raises(ValueError, match="^codex_unavailable$"):
            runtime._validateCodex()
    assert calls[-1][0] == [binary, "login", "status"]
    assert calls[-1][2]["CODEX_HOME"] == str(auth_directory)
    assert calls[-1][2]["HOME"] != str(auth_directory)
    assert calls[-1][1]["stdout"] == calls[-1][1]["stderr"] == subprocess.DEVNULL
    assert calls[-1][1]["shell"] is False and calls[-1][1]["timeout"] == 5


def test_two_independent_processes_each_load_once_and_execute_twice(composed):
    _, _, (config, _, image_path) = composed
    probe = Path(__file__).parents[1] / "fixtures" / "worker" / "process_probe.py"
    environment = os.environ.copy()
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    outputs = []
    for index in range(2):
        result = subprocess.run([sys.executable, str(probe), str(config), str(image_path)],
            cwd=Path(__file__).resolve().parents[2], env=environment, capture_output=True, text=True, timeout=120, check=True)
        outputs.append(json.loads(next(line[6:] for line in result.stdout.splitlines() if line.startswith("PROBE="))))
    assert outputs[0]["pid"] != outputs[1]["pid"]
    assert outputs[0]["worker_id"] != outputs[1]["worker_id"]
    assert all(item["loads"] == 1 and item["completions"] == 2 and item["ready"] for item in outputs)
    assert outputs[0]["snapshot"] == outputs[1]["snapshot"]


def test_quarantined_native_runtime_exits_process_after_durable_retry_ack(composed):
    _, _, (config, _, image_path) = composed
    probe = Path(__file__).parents[1] / "fixtures" / "worker" / "process_probe.py"
    result = subprocess.run([sys.executable, str(probe), str(config), str(image_path), "--timeout"],
        cwd=Path(__file__).resolve().parents[2], env=os.environ.copy(), capture_output=True, text=True, timeout=120)
    assert result.returncode == 75, result.stderr
    assert "ACKED_DURABLE_RETRY" in result.stdout


@pytest.fixture(scope="module")
def workerDatabase():
    from sqlalchemy import create_engine, inspect
    from sqlalchemy.engine import make_url
    from uuid import uuid4
    url_value = os.environ.get("TEST_WORKER_DATABASE_URL")
    if not url_value or not os.environ.get("TEST_WORKER_REDIS_URL"):
        pytest.skip("explicit disposable worker PostgreSQL/Redis URLs required")
    url = make_url(url_value)
    assert url.get_backend_name() == "postgresql" and url.host in {"127.0.0.1", "localhost", "::1"}
    assert url.database == "worker_test_disposable" and not url.query
    admin = create_engine(url)
    schema = "worker_wave6a_" + uuid4().hex
    with admin.begin() as conn:
        assert int(conn.exec_driver_sql("SHOW server_version_num").scalar_one()) // 10000 == 16
        assert not inspect(conn).get_table_names(schema="public")
        conn.exec_driver_sql('CREATE SCHEMA "' + schema + '"')
    environment = os.environ.copy()
    environment["DATABASE_URL"] = url.render_as_string(hide_password=False)
    environment["PGOPTIONS"] = "-csearch_path=" + schema
    scoped = url.update_query_dict({"options": "-csearch_path=" + schema})
    engine = None
    try:
        subprocess.run([sys.executable, "-m", "alembic", "-c", "infra/db/alembic.ini", "upgrade", "head"],
            cwd=Path(__file__).resolve().parents[2], env=environment, capture_output=True, check=True, timeout=40)
        engine = create_engine(scoped)
        yield engine, scoped.render_as_string(hide_password=False)
    finally:
        if engine is not None:
            engine.dispose()
        with admin.begin() as conn:
            conn.exec_driver_sql('DROP SCHEMA "' + schema + '" CASCADE')
        admin.dispose()


@pytest.fixture
def realRuntime(workerDatabase, monkeypatch):
    from celery import Celery
    from urllib.parse import urlsplit
    redis_url = os.environ["TEST_WORKER_REDIS_URL"]
    parsed = urlsplit(redis_url)
    assert parsed.hostname in {"127.0.0.1", "localhost", "::1"}
    assert parsed.scheme == "redis" and parsed.path == "/13"
    monkeypatch.setenv("DATABASE_URL", workerDatabase[1])
    monkeypatch.setenv("CELERY_BROKER_URL", redis_url)
    monkeypatch.setenv("REDIS_URL", redis_url)
    app = Celery("worker-synthetic-integration", broker=redis_url)
    app.conf.update(task_default_queue="histopathology", task_serializer="json", accept_content=["json"])
    runtime = bootstrap.WorkerBootstrap(app, AppSettings(env_file=None))
    try:
        yield runtime, app, workerDatabase[0]
    finally:
        runtime.stop()
        app.close()


def test_real_postgres_bootstrap_pair_heartbeat_and_withdrawal(realRuntime):
    from src.dto.ModelVersionExistsDriverDTO import ModelVersionExistsDriverDTO
    from sqlalchemy import text
    runtime, _, engine = realRuntime
    runtime.start()
    pair = [ModelVersionExistsDriverDTO("v0", "classification"), ModelVersionExistsDriverDTO("v1", "llm")]
    available = runtime._registry.findCompatibleWorker(pair)
    assert available is not None and {item.worker_id for item in available} == {runtime.worker_id}
    before = {item.version: item.heartbeat_at for item in available}
    runtime.heartbeat()
    after = runtime._registry.findCompatibleWorker(pair)
    assert all(item.heartbeat_at > before[item.version] for item in after)
    runtime.retire()
    assert runtime._registry.findCompatibleWorker(pair) is None
    with engine.connect() as conn:
        assert conn.execute(text("SELECT is_ready FROM worker_heartbeats WHERE worker_id=:id"),
                            {"id": runtime.worker_id}).scalar_one() is False


def test_real_timeout_retry_publish_failure_preserves_original_redis_delivery(realRuntime, monkeypatch, tmp_path):
    from celery.exceptions import Reject
    from src.dto.FindHistopathologyReportRepositoryDTO import FindHistopathologyReportRepositoryDTO
    from src.dto.ImagePathDriverDTO import ImagePathDriverDTO
    from src.dto.InsertHistopathologyReportRepositoryDTO import InsertHistopathologyReportRepositoryDTO
    from sqlalchemy import text
    from uuid import uuid4
    from src.entrypoints import worker
    runtime, app, engine = realRuntime
    runtime.settings.inference_timeout_seconds = 0.02
    runtime.start()
    report_driver = runtime.controller._service._report_driver
    report_id = uuid4()
    report_driver.insertReport(InsertHistopathologyReportRepositoryDTO(report_id, str(uuid4()), 1, "proc", {}, None,
        {"pre_diagnosis_version": "v0", "llm_version": "v1"}, "default"))
    assert report_driver.confirmReportPublication(report_id)
    image_path = tmp_path / "synthetic.bin"
    image_path.write_bytes(b"synthetic-worker-image")
    source = runtime.controller._inference_service._image_driver
    monkeypatch.setattr(source, "resolveImagePath", lambda dto: ImagePathDriverDTO(str(image_path), True, "available"))
    driver = runtime.inference_registry.resolveInferenceDriver("v0", None)
    release = threading.Event()
    original = driver.runInference

    def stalled(*args, **kwargs):
        release.wait(timeout=3)
        return original(*args, **kwargs)

    monkeypatch.setattr(driver, "runInference", stalled)
    monkeypatch.setattr(worker, "_runtime", runtime)
    payload = {"laudo_id": str(report_id)}
    published = app.send_task("process_histopathology_report", args=[payload], queue="histopathology", delivery_mode=2)
    with app.connection() as connection:
        queue = connection.SimpleQueue("histopathology")
        try:
            message = queue.get(block=True, timeout=5)
            assert message.headers["id"] == published.id and message.payload[0] == [payload]
            monkeypatch.setattr(app, "send_task", Mock(side_effect=RuntimeError("PRIVATE_BROKER")))
            with pytest.raises(Reject) as caught:
                worker.process_histopathology_report.run(message.payload[0][0])
            assert caught.value.requeue and runtime.requiresRestart() and not runtime.isReady()
            # Same transport decision made by the tested Celery Request hook.
            message.reject(requeue=True)
            redelivered = queue.get(block=True, timeout=5)
            assert redelivered.headers["id"] == published.id
            assert redelivered.payload[0] == [payload]
            row = report_driver.findReport(FindHistopathologyReportRepositoryDTO(report_id))
            assert row.status == "proc" and row.attempt_count == 1 and row.next_retry_at is not None
            assert row.attempt_id is None
            with engine.connect() as conn:
                assert conn.execute(text("SELECT count(*) FROM inference_results WHERE report_id=:id"),
                                    {"id": str(report_id)}).scalar_one() == 0
            redelivered.ack()
        finally:
            release.set()
            queue.close()
