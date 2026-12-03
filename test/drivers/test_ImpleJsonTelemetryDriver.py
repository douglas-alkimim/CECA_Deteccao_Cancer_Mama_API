from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import io
import json
import uuid

import pytest

from src.drivers.ImpleJsonTelemetryDriver import ImpleJsonTelemetryDriver
from src.dto.TelemetryEventDriverDTO import TelemetryEventDriverDTO
from src.dto.TelemetryMetricDriverDTO import TelemetryMetricDriverDTO


def test_structured_events_metrics_and_internal_correlation_are_emitted():
    stream = io.StringIO()
    telemetry = ImpleJsonTelemetryDriver(stream, allowed_worker_ids=("worker-a",), allowed_versions=("v1", "v2", "modelo á"))
    correlation, report = str(uuid.uuid4()), str(uuid.uuid4())
    telemetry.recordEvent(TelemetryEventDriverDTO(event="report.generated", correlation_id=correlation,
        laudo_id=report, worker_id="worker-a", model_version="modelo á", prompt_version="v2",
        prompt_hash="a" * 64, config_hash="b" * 64, provider_requested="ollama", provider_effective="template",
        model_effective="template-v2", fallback=True, error_code="provider_timeout", duration_ms=12.5))
    telemetry.observeMetric(TelemetryMetricDriverDTO(name="llm_generation_duration_ms", value=12.5,
        labels={"version": "v2", "provider": "template", "fallback": "true", "code": "provider_timeout"}))
    event, metric = map(json.loads, stream.getvalue().splitlines())
    assert event["correlation_id"] == correlation and event["laudo_id"] == report
    assert event["provider_effective"] == "template" and event["fallback"] is True
    assert metric["kind"] == "metric" and metric["value"] == 12.5
    assert not {"correlation_id", "laudo_id", "config_hash"} & metric["labels"].keys()


def test_admin_user_route_metric_uses_normalized_path():
    stream = io.StringIO()
    telemetry = ImpleJsonTelemetryDriver(stream)
    telemetry.observeMetric(TelemetryMetricDriverDTO(name="api_requests_total", value=1,
        labels={"endpoint": "/api/v1/admin/users/{user_id}", "method": "DELETE", "status": "204"}))
    assert json.loads(stream.getvalue())["labels"]["endpoint"] == "/api/v1/admin/users/{user_id}"


@pytest.mark.parametrize("field", ["event", "correlation_id", "laudo_id", "actor_id", "worker_id", "attempt_id",
    "status", "previous_status", "model_version", "llm_version", "prompt_version", "prompt_hash", "config_hash",
    "provider_requested", "provider_effective", "model_effective", "error_code"])
@pytest.mark.parametrize("sentinel", ["PATIENT_AND_SECRET_SENTINEL", "https://private.invalid/image", "C:\\clinical\\secret.png",
                                      "data:image/png;base64,IMAGE_SENTINEL", "clinical content\nPROMPT_SENTINEL"])
def test_all_string_event_channels_reject_sentinels_without_partial_write(field, sentinel):
    stream = io.StringIO()
    telemetry = ImpleJsonTelemetryDriver(stream)
    dto = replace(TelemetryEventDriverDTO(event="model.failed"), **{field: sentinel})
    with pytest.raises(ValueError, match="telemetry_fields_invalid") as error:
        telemetry.recordEvent(dto)
    assert sentinel not in str(error.value)
    assert stream.getvalue() == ""


def test_unknown_dynamic_payload_fields_are_not_serialized():
    stream = io.StringIO()
    telemetry = ImpleJsonTelemetryDriver(stream)
    dto = TelemetryEventDriverDTO(event="model.loaded")
    object.__setattr__(dto, "payload", {"patient": "PATIENT_SENTINEL", "api_key": "SECRET_SENTINEL"})
    with pytest.raises(ValueError, match="telemetry_fields_invalid"):
        telemetry.recordEvent(dto)
    assert stream.getvalue() == ""


@pytest.mark.parametrize("field,value", [("duration_ms", float("nan")), ("duration_ms", -1),
    ("duration_ms", True), ("attempt_count", -1), ("attempt_count", True), ("fallback", "true")])
def test_invalid_numbers_and_types_rejected(field, value):
    stream = io.StringIO()
    with pytest.raises(ValueError):
        ImpleJsonTelemetryDriver(stream).recordEvent(replace(TelemetryEventDriverDTO(event="model.failed"), **{field: value}))
    assert not stream.getvalue()


@pytest.mark.parametrize("label", ["environment", "version", "provider", "fallback", "code", "endpoint", "method", "status", "queue", "job", "pool"])
def test_every_metric_dimension_rejects_unbounded_sensitive_values(label):
    stream = io.StringIO()
    telemetry = ImpleJsonTelemetryDriver(stream)
    with pytest.raises(ValueError, match="telemetry_fields_invalid"):
        telemetry.observeMetric(TelemetryMetricDriverDTO(name="api_requests_total", value=1.0, labels={label: "PATIENT_SECRET_SENTINEL"}))
    assert not stream.getvalue()


def test_unknown_metric_name_and_forged_identifier_label_rejected():
    stream = io.StringIO()
    telemetry = ImpleJsonTelemetryDriver(stream)
    with pytest.raises(ValueError):
        telemetry.observeMetric(TelemetryMetricDriverDTO(name="SECRET_SENTINEL", value=1.0))
    metric = TelemetryMetricDriverDTO(name="api_requests_total", value=1.0)
    metric.labels["correlation_id"] = str(uuid.uuid4())
    with pytest.raises(ValueError):
        telemetry.observeMetric(metric)
    assert not stream.getvalue()


def test_concurrent_lines_remain_complete_and_stream_errors_are_sanitized():
    stream = io.StringIO()
    telemetry = ImpleJsonTelemetryDriver(stream)
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(telemetry.recordEvent, [TelemetryEventDriverDTO(event="worker.ready") for _ in range(20)]))
    assert len([json.loads(line) for line in stream.getvalue().splitlines()]) == 20

    class BrokenStream:
        def write(self, value):
            raise OSError("SECRET_SENTINEL /clinical/image.png")

    with pytest.raises(RuntimeError, match="^telemetry_unavailable$"):
        ImpleJsonTelemetryDriver(BrokenStream()).recordEvent(TelemetryEventDriverDTO(event="worker.ready"))


@pytest.mark.parametrize("model", ["llama3:latest", "organization/model", "modelo á versão 1"])
def test_explicit_provider_model_names_accept_colons_slashes_spaces_and_unicode(model):
    stream = io.StringIO()
    telemetry = ImpleJsonTelemetryDriver(stream, allowed_models=(model,))
    telemetry.recordEvent(TelemetryEventDriverDTO(event="report.generated", model_effective=model))
    assert json.loads(stream.getvalue())["model_effective"] == model


@pytest.mark.parametrize("version", ["/tmp/model-v1", "C:\\private\\model", "https://private.invalid/model", "modelo\n1"])
def test_valid_versions_with_private_text_do_not_block_work_or_expose_the_value(version):
    stream = io.StringIO()
    telemetry = ImpleJsonTelemetryDriver(stream, allowed_versions=(version,))
    telemetry.recordEvent(TelemetryEventDriverDTO(event="model.loaded", model_version=version))
    telemetry.observeMetric(TelemetryMetricDriverDTO(name="model_load_duration_ms", value=3,
        labels={"version": version, "provider": "template"}))
    event, metric = map(json.loads, stream.getvalue().splitlines())
    assert "model_version" not in event
    assert metric["labels"] == {"provider": "template"}
    assert version not in stream.getvalue()


@pytest.mark.parametrize("model", ["C:\\private\\model", "https://private.invalid/model", "model\nSECRET_SENTINEL"])
def test_private_provider_model_configuration_is_rejected_before_emitting(model):
    stream = io.StringIO()
    with pytest.raises(ValueError):
        ImpleJsonTelemetryDriver(stream, allowed_models=(model,))
    assert stream.getvalue() == ""
