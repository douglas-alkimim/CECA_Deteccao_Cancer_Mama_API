"""Thread-safe JSON-line event/metric transport with closed, safe dimensions.

Use an internal protected collector/stream; no external endpoint is contacted.
Names/versions/models are configuration allowlists, IDs must be opaque UUIDs.
Unknown fields/values fail before writing anything; exception text is constant.
This is telemetry transport, not clinical metrics or a retention implementation.
"""
from dataclasses import fields
from datetime import datetime, timezone
import json
import math
import sys
import threading
import uuid

from src.drivers.InterTelemetryDriver import InterTelemetryDriver
from src.drivers.RegistrySnapshot import RegistrySnapshot
from src.dto.TelemetryEventDriverDTO import TelemetryEventDriverDTO
from src.dto.TelemetryMetricDriverDTO import TelemetryMetricDriverDTO


class ImpleJsonTelemetryDriver(InterTelemetryDriver):
    EVENTS = frozenset({"laudo.created", "queue.publish_failed", "model.loaded", "model.failed",
        "worker.ready", "worker.not_ready", "laudo.processing_started", "laudo.stage_changed",
        "laudo.inference_finished", "heatmap.unavailable", "report.generated", "codex.tool_event",
        "codex.failed", "worker.retry", "worker.duplicate", "worker.lease_recovered",
        "snapshot.mismatch", "laudo.finished", "laudo.failed", "admin.user_created",
        "admin.users_listed", "admin.token_created", "admin.token_revoked", "report.accessed",
        "report.pdf_accessed", "http.request_started", "http.request_finished",
        "demo.cleanup_published", "demo.cleanup_publish_failed", "demo.cleanup_started",
        "demo.cleanup_deferred", "demo.cleanup_completed", "demo.cleanup_failed"})
    METRICS = frozenset({"reports_created_total", "reports_finished_total", "reports_failed_total",
        "inference_duration_ms", "heatmap_generation_duration_ms", "llm_generation_duration_ms",
        "queue_job_retries_total", "queue_depth", "active_workers", "api_requests_total", "api_latency_ms",
        "model_load_failures_total", "llm_fallbacks_total", "codex_tool_events_total",
        "snapshot_mismatches_total", "lease_recoveries_total", "duplicate_jobs_total", "queue_wait_ms",
        "model_load_duration_ms", "image_source_failures_total", "transaction_rollbacks_total",
        "database_contentions_total", "database_deadlocks_total",
        "demo_cleanup_jobs_published_total", "demo_cleanup_publish_failures_total",
        "demo_cleanup_jobs_completed_total", "demo_cleanup_jobs_deferred_total",
        "demo_cleanup_failures_total", "demo_cleanup_reports_deleted_total"})
    STATUSES = frozenset({"proc", "running_inference", "generating_heatmap", "generating_report",
        "persisting_results", "finish", "err_internal", "err_model", "err_timeout", "err_image"})
    CODES = frozenset({"queue_publish_failed", "model_snapshot_mismatch", "textual_config_snapshot_mismatch",
        "model_configuration_invalid", "invalid_model_version", "invalid_llm_version", "model_version_conflict",
        "provider_timeout", "provider_unavailable", "provider_http_error", "provider_refused", "invalid_response",
        "unsafe_input", "unsafe_content", "codex_timeout", "codex_unavailable", "codex_process_failed",
        "codex_tool_event", "codex_invalid_response", "codex_invalid_input", "image_not_found",
        "image_source_unavailable", "invalid_image", "heatmap_unavailable", "constant_map", "nonfinite_map",
        "model_registry_unavailable", "heartbeat_expired", "dependency_unavailable", "internal_error",
        "inference_timeout", "lease_expired", "duplicate", "retry_exhausted", "ok"})
    ROUTES = frozenset({"/api/v1/laudo", "/api/v1/laudo/{laudo_id}", "/api/v1/laudo/{laudo_id}/status",
        "/api/v1/laudo/{laudo_id}/pre-laudo.pdf", "/api/v1/admin/users", "/api/v1/admin/users/{user_id}", "/api/v1/admin/tokens",
        "/api/v1/admin/tokens/{token_id}", "/health", "/live", "/ready", "unmatched"})
    PROVIDERS = frozenset({"template", "ollama", "gemini", "codex", "openai"})

    def __init__(self, stream=None, *, environment: str = "development", service: str = "worker",
                 allowed_versions=("v0", "v1", "v2"), allowed_models=("gpt-5.6-luna", "template-v1", "template-v2"),
                 allowed_worker_ids=(), allowed_queues=("celery",)) -> None:
        RegistrySnapshot.identifier(environment, 64)
        RegistrySnapshot.identifier(service, 64)
        self._versions = frozenset(allowed_versions)
        self._models = frozenset(allowed_models)
        self._workers = frozenset(allowed_worker_ids)
        self._queues = frozenset(allowed_queues)
        self._emitted_versions = set()
        for value in self._versions:
            RegistrySnapshot.version(value)
            # Versions are opaque product identifiers. A valid identifier that
            # resembles a private path remains usable, but is omitted from logs.
            try:
                RegistrySnapshot._safeData(value)
                self._emitted_versions.add(value)
            except ValueError:
                pass
        for value in self._models:
            if not isinstance(value, str) or not value.strip():
                raise ValueError("telemetry_fields_invalid")
            RegistrySnapshot._safeData(value)
        for value in (*self._workers, *self._queues):
            RegistrySnapshot.identifier(value)
        self._environment = environment
        self._service = service
        self._stream = stream if stream is not None else sys.stdout
        self._lock = threading.Lock()

    @staticmethod
    def _opaque(value: str) -> bool:
        try:
            return isinstance(value, str) and str(uuid.UUID(value)) == value
        except (ValueError, AttributeError):
            return False

    @staticmethod
    def _invalid() -> None:
        raise ValueError("telemetry_fields_invalid")

    def _write(self, kind: str, data: dict) -> None:
        record = {"timestamp": datetime.now(timezone.utc).isoformat(), "kind": kind,
                  "environment": self._environment, "service": self._service, **data}
        serialized = json.dumps(record, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n"
        try:
            with self._lock:
                self._stream.write(serialized)
                self._stream.flush()
        except (OSError, ValueError):
            raise RuntimeError("telemetry_unavailable") from None

    def recordEvent(self, dto: TelemetryEventDriverDTO) -> None:
        names = {field.name for field in fields(TelemetryEventDriverDTO)}
        if type(dto) is not TelemetryEventDriverDTO or set(vars(dto)) != names or dto.event not in self.EVENTS:
            self._invalid()
        data = {key: getattr(dto, key) for key in names if getattr(dto, key) is not None}
        for key, value in data.items():
            if key == "event":
                continue
            if key in {"correlation_id", "laudo_id", "actor_id", "attempt_id"}:
                valid = self._opaque(value)
            elif key == "worker_id":
                valid = self._opaque(value) or value in self._workers
            elif key in {"model_version", "llm_version", "prompt_version"}:
                valid = value in self._versions
            elif key in {"provider_requested", "provider_effective"}:
                valid = value in self.PROVIDERS
            elif key == "model_effective":
                valid = value in self._models
            elif key in {"status", "previous_status"}:
                valid = value in self.STATUSES
            elif key == "error_code":
                valid = value in self.CODES
            elif key in {"prompt_hash", "config_hash"}:
                try:
                    RegistrySnapshot.sha256(value)
                    valid = True
                except ValueError:
                    valid = False
            elif key == "duration_ms":
                valid = type(value) in {float, int} and math.isfinite(value) and value >= 0
            elif key == "attempt_count":
                valid = type(value) is int and value >= 0
            elif key == "fallback":
                valid = type(value) is bool
            else:
                valid = False
            if not valid:
                self._invalid()
        for key in ("model_version", "llm_version", "prompt_version"):
            if key in data and data[key] not in self._emitted_versions:
                del data[key]
        self._write("event", data)

    def observeMetric(self, dto: TelemetryMetricDriverDTO) -> None:
        if (type(dto) is not TelemetryMetricDriverDTO or dto.name not in self.METRICS
                or type(dto.value) not in {float, int} or not math.isfinite(dto.value) or dto.value < 0):
            self._invalid()
        allowed = {"environment": {self._environment}, "version": self._versions, "provider": self.PROVIDERS,
            "fallback": {"true", "false"}, "code": self.CODES, "endpoint": self.ROUTES,
            "method": {"GET", "POST", "DELETE", "PUT", "PATCH", "OPTIONS", "HEAD"},
            "status": self.STATUSES | {str(value) for value in range(100, 600)},
            "queue": self._queues, "job": {"JOB-001"}, "pool": {"solo"}}
        if any(key not in allowed or value not in allowed[key] for key, value in dto.labels.items()):
            self._invalid()
        labels = dict(dto.labels)
        if "version" in labels and labels["version"] not in self._emitted_versions:
            del labels["version"]
        self._write("metric", {"name": dto.name, "value": dto.value, "labels": labels})
