import io
import json
import pytest
from dataclasses import replace
from uuid import uuid4

from src.drivers.ImpleJsonTelemetryDriver import ImpleJsonTelemetryDriver
from src.dto.ReportGenerationDriverDTO import ReportGenerationDriverDTO
from src.dto.TextualReportDriverDTO import TextualReportDriverDTO
from src.services.ProcessingTelemetryService import ProcessingTelemetryService
from test.services.processing_fixtures import leaseFor, predictionResult, reportRow


def capture():
    stream = io.StringIO()
    versions = ("v0", "v1", "v2", "synthetic-v1")
    driver = ImpleJsonTelemetryDriver(stream, allowed_versions=versions)
    service = ProcessingTelemetryService(driver, allowed_versions=versions)
    row = reportRow()
    row.correlation_id = str(uuid4())
    lease = replace(leaseFor(row), worker_id=str(uuid4()))
    return service, stream, row, lease


def test_closed_projection_correlates_without_payload_or_high_cardinality_metric_labels():
    service, stream, row, lease = capture()
    service.processingStarted(row, lease)
    service.stageChanged(row, lease, "running_inference", "generating_heatmap")
    service.inferenceFinished(row, lease, predictionResult(), 2.0, 3.0)
    service.processingFinished(row, lease, 7.0)
    records = [json.loads(line) for line in stream.getvalue().splitlines()]
    events = [item for item in records if item["kind"] == "event"]
    assert {item["event"] for item in events} == {"laudo.processing_started", "laudo.stage_changed",
        "laudo.inference_finished", "heatmap.unavailable", "laudo.finished"}
    assert all(item["correlation_id"] == row.correlation_id and item["attempt_id"] == str(lease.attempt_id) for item in events)
    metrics = {item["name"]: item["value"] for item in records if item["kind"] == "metric"}
    assert metrics["inference_duration_ms"] == 2.0 and metrics["heatmap_generation_duration_ms"] == 3.0
    assert metrics["reports_finished_total"] == 1.0 and metrics["queue_wait_ms"] >= 0
    assert all(item["labels"] == {} for item in records if item["kind"] == "metric")
    assert "PRIVATE" not in stream.getvalue() and "Classe A" not in stream.getvalue()


@pytest.mark.parametrize("reason,event", [("codex_tool_event", "codex.tool_event"), ("codex_timeout", "codex.failed")])
def test_provider_provenance_and_observed_tool_event_are_internal_and_safe(reason, event):
    service, stream, row, lease = capture()
    result = TextualReportDriverDTO(report_text="PRIVATE_REPORT", report_generation=ReportGenerationDriverDTO(
        llm_version="v2", prompt_version="v2", provider_requested="codex", provider_effective="template",
        fallback=True, fallback_reason=reason, model_effective="PRIVATE_UNKNOWN_MODEL",
        prompt_hash="a" * 64, config_hash="b" * 64))
    service.reportGenerated(row, lease, result, 5)
    records = [json.loads(line) for line in stream.getvalue().splitlines()]
    assert {item.get("event") for item in records} >= {"report.generated", event}
    assert next(item for item in records if item.get("event") == event)["error_code"] == reason
    assert {item.get("name") for item in records} >= {"llm_generation_duration_ms", "llm_fallbacks_total"}
    assert any(item.get("name") == "codex_tool_events_total" for item in records) is (reason == "codex_tool_event")
    assert "PRIVATE" not in stream.getvalue()


def test_invalid_ids_are_omitted_and_collector_failure_is_contained():
    service, stream, row, lease = capture()
    row.correlation_id = "PRIVATE_CORRELATION"
    service.processingStarted(row, replace(lease, worker_id="PRIVATE_WORKER"))
    event = next(json.loads(line) for line in stream.getvalue().splitlines() if json.loads(line)["kind"] == "event")
    assert "correlation_id" not in event and "worker_id" not in event

    class Broken:
        def recordEvent(self, _):
            raise RuntimeError("PRIVATE_COLLECTOR")

        def observeMetric(self, _):
            raise RuntimeError("PRIVATE_COLLECTOR")

    broken = ProcessingTelemetryService(Broken())
    broken.processingStarted(row, lease)
    broken.inferenceFinished(row, lease, predictionResult(), 1, 2)
    broken.processingFinished(row, lease, 3)
