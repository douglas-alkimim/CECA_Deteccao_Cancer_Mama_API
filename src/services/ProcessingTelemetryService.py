"""Project operational facts to a closed internal channel, never provider input.

Collector errors are deliberately contained. Events correlate existing report and
attempt IDs; they are not distributed spans or an external tracing exporter.
"""
import math
import re
from datetime import datetime, timezone
from uuid import UUID

from src.drivers.InterTelemetryDriver import InterTelemetryDriver
from src.dto.TelemetryEventDriverDTO import TelemetryEventDriverDTO
from src.dto.TelemetryMetricDriverDTO import TelemetryMetricDriverDTO


class ProcessingTelemetryService:
    def __init__(self, telemetry_driver: InterTelemetryDriver, *, allowed_versions=("v0", "v1", "v2"),
                 allowed_models=("template-v1", "template-v2", "gpt-5.6-luna")):
        self._driver = telemetry_driver
        self._versions = frozenset(allowed_versions)
        self._models = frozenset(allowed_models)

    @staticmethod
    def _uuid(value):
        try:
            value = str(value)
            return value if str(UUID(value)) == value else None
        except (ValueError, TypeError, AttributeError):
            return None

    def _context(self, row, lease):
        fields = {key: value for key, value in {
            "laudo_id": self._uuid(row.id), "actor_id": self._uuid(row.owner_id),
            "correlation_id": self._uuid(row.correlation_id), "worker_id": self._uuid(lease.worker_id),
            "attempt_id": self._uuid(lease.attempt_id), "attempt_count": lease.attempt_count,
        }.items() if value is not None}
        versions = row.model_versions or {}
        for field, key in (("model_version", "pre_diagnosis_version"), ("llm_version", "llm_version")):
            if versions.get(key) in self._versions:
                fields[field] = versions[key]
        return fields

    def _event(self, event, row, lease, **facts):
        try:
            self._driver.recordEvent(TelemetryEventDriverDTO(event, **self._context(row, lease), **facts))
        except Exception:
            pass

    def _metric(self, name, value, **labels):
        try:
            if type(value) in {int, float} and math.isfinite(value) and value >= 0:
                self._driver.observeMetric(TelemetryMetricDriverDTO(name=name, value=float(value), labels=labels))
        except Exception:
            pass

    def processingStarted(self, row, lease):
        self._event("laudo.processing_started", row, lease, status=row.status)
        try:
            self._metric("queue_wait_ms", (datetime.now(timezone.utc) - row.created_at).total_seconds() * 1000)
        except (AttributeError, TypeError, ValueError):
            pass

    def stageChanged(self, row, lease, previous_status, status):
        self._event("laudo.stage_changed", row, lease, previous_status=previous_status, status=status)

    def inferenceFinished(self, row, lease, prediction, duration_ms, heatmap_duration_ms=None):
        self._event("laudo.inference_finished", row, lease, duration_ms=duration_ms)
        self._metric("inference_duration_ms", duration_ms)
        if heatmap_duration_ms is not None:
            self._metric("heatmap_generation_duration_ms", heatmap_duration_ms)
        if (prediction.heatmap_features or {}).get("status") == "unavailable":
            self._event("heatmap.unavailable", row, lease, error_code="heatmap_unavailable")

    def reportGenerated(self, row, lease, textual, duration_ms):
        provenance = textual.report_generation
        facts = {"duration_ms": duration_ms}
        if provenance is not None:
            for name in ("provider_requested", "provider_effective"):
                value = getattr(provenance, name, None)
                if value in {"template", "ollama", "gemini", "codex"}:
                    facts[name] = value
            if type(provenance.fallback) is bool:
                facts["fallback"] = provenance.fallback
            if provenance.prompt_version in self._versions:
                facts["prompt_version"] = provenance.prompt_version
            for name in ("prompt_hash", "config_hash"):
                value = getattr(provenance, name, None)
                if isinstance(value, str) and re.fullmatch(r"[a-f0-9]{64}", value):
                    facts[name] = value
            if provenance.model_effective in self._models:
                facts["model_effective"] = provenance.model_effective
            if provenance.fallback:
                if provenance.fallback_reason in {
                    "provider_timeout", "provider_unavailable", "provider_http_error", "provider_refused",
                    "invalid_response", "unsafe_input", "unsafe_content", "codex_timeout", "codex_unavailable",
                    "codex_process_failed", "codex_tool_event", "codex_invalid_response", "codex_invalid_input",
                }:
                    facts["error_code"] = provenance.fallback_reason
                self._metric("llm_fallbacks_total", 1, provider=facts.get("provider_requested", "template"))
                if provenance.fallback_reason == "codex_tool_event":
                    self._event("codex.tool_event", row, lease, error_code="codex_tool_event")
                    self._metric("codex_tool_events_total", 1)
                elif facts.get("provider_requested") == "codex":
                    self._event("codex.failed", row, lease, error_code=facts.get("error_code", "internal_error"))
        self._event("report.generated", row, lease, **facts)
        self._metric("llm_generation_duration_ms", duration_ms)

    def processingFinished(self, row, lease, duration_ms):
        # Caller invokes this only after completeReport has returned from commit.
        self._event("laudo.finished", row, lease, status="finish", duration_ms=duration_ms)
        self._metric("reports_finished_total", 1)
