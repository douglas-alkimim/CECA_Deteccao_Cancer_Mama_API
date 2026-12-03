from datetime import datetime, timezone
from unittest.mock import MagicMock
import base64

import pytest

from src.dto.CreateHistopathologyReportServiceDTO import CreateHistopathologyReportServiceDTO
from src.dto.ImagePathDriverDTO import ImagePathDriverDTO
from src.dto.ModelVersionRegistrationDriverDTO import ModelVersionRegistrationDriverDTO
from src.errors.DomainValidationError import DomainValidationError
from src.errors.InfrastructureError import InfrastructureError
from src.errors.NotFoundError import NotFoundError
from src.services.CreateHistopathologyReportService import CreateHistopathologyReportService
from test.services.processing_fixtures import reportRow


def setupCreation():
    report, queue, image, registry = (MagicMock() for _ in range(4))
    report.confirmReportPublication.return_value = True
    report.failReportPublication.return_value = True
    row = reportRow()
    model_snapshot = dict(row.model_snapshot)
    text_snapshot = model_snapshot.pop("textual_config")
    now = datetime.now(timezone.utc)
    registry.findCompatibleWorker.return_value = [
        ModelVersionRegistrationDriverDTO("synthetic-v1", "classification", "Synthetic model", model_snapshot=model_snapshot,
                                         worker_id="worker-a", heartbeat_at=now),
        ModelVersionRegistrationDriverDTO("v2", "llm", "Synthetic text", model_snapshot=text_snapshot,
                                         worker_id="worker-a", heartbeat_at=now),
    ]
    image.resolveImagePath.return_value = ImagePathDriverDTO("private-image-path", True, "available")
    service = CreateHistopathologyReportService(report, queue, image, registry)
    dto = CreateHistopathologyReportServiceDTO("22222222-2222-4222-8222-222222222222", 123, "v2", "synthetic-v1", "default",
        {"private": "PRIVATE_CONTEXT"}, {"private": "PRIVATE_PAYLOAD"}, correlation_id="PRIVATE_CORRELATION")
    return service, dto, report, queue, image, registry


def test_creation_telemetry_after_commit_is_safe_and_survives_transport_failure():
    from io import StringIO
    from src.drivers.ImpleJsonTelemetryDriver import ImpleJsonTelemetryDriver
    service, dto, report, queue, image, registry = setupCreation()
    stream = StringIO()
    telemetry = ImpleJsonTelemetryDriver(stream=stream, allowed_versions=("synthetic-v1", "v2"))
    service = CreateHistopathologyReportService(report, queue, image, registry, telemetry_driver=telemetry)
    dto.correlation_id = "33333333-3333-4333-8333-333333333333"
    report.insertReport.side_effect = lambda _: stream.getvalue() == "" or pytest.fail("emitted before commit")
    response = service.createReport(dto)
    output = stream.getvalue()
    assert '"event":"laudo.created"' in output and '"name":"reports_created_total"' in output
    assert response.laudo_id in output and dto.correlation_id in output
    assert "PRIVATE_CONTEXT" not in output and "PRIVATE_PAYLOAD" not in output and "private-image-path" not in output
    telemetry.recordEvent = MagicMock(side_effect=RuntimeError("secret"))
    telemetry.observeMetric = MagicMock(side_effect=RuntimeError("secret"))
    report.insertReport.side_effect = None
    assert service.createReport(dto).status == "proc"


def test_telemetry_never_emits_before_failed_commit_or_exposes_publish_exception():
    from io import StringIO
    from src.drivers.ImpleJsonTelemetryDriver import ImpleJsonTelemetryDriver
    service, dto, report, queue, image, registry = setupCreation()
    stream = StringIO()
    service = CreateHistopathologyReportService(report, queue, image, registry,
        telemetry_driver=ImpleJsonTelemetryDriver(stream=stream, allowed_versions=("synthetic-v1", "v2")))
    report.insertReport.side_effect = RuntimeError("secret")
    with pytest.raises(InfrastructureError):
        service.createReport(dto)
    assert stream.getvalue() == ""
    report.insertReport.side_effect = None
    queue.publishProcessReportJob.side_effect = RuntimeError("PRIVATE_BROKER secret")
    with pytest.raises(InfrastructureError):
        service.createReport(dto)
    assert '"event":"queue.publish_failed"' in stream.getvalue()
    assert "PRIVATE_BROKER" not in stream.getvalue() and "PRIVATE_CORRELATION" not in stream.getvalue()


def test_create_commits_snapshot_before_publishing_only_id():
    service, dto, report, queue, image, registry = setupCreation()
    events = []
    report.insertReport.side_effect = lambda data: events.append(("commit", data))
    queue.publishProcessReportJob.side_effect = lambda data: events.append(("publish", data))
    report.confirmReportPublication.side_effect = lambda report_id: events.append(("confirm", report_id)) or True
    response = service.createReport(dto)
    assert [item[0] for item in events] == ["commit", "publish", "confirm"]
    saved = events[0][1]
    assert saved.model_snapshot["textual_config"]["llm_version"] == "v2"
    assert saved.correlation_id == dto.correlation_id
    assert events[1][1].toDict() == {"laudo_id": response.laudo_id}
    assert events[2][1] == saved.id
    report.failReportPublication.assert_not_called()
    assert image.resolveImagePath.call_args.args[0].owner_id == dto.owner_id
    report.modelVersionExists.assert_not_called()
    registry.findModelVersion.assert_not_called()
    assert [(item.type, item.version) for item in registry.findCompatibleWorker.call_args.args[0]] == [
        ("classification", "synthetic-v1"), ("llm", "v2")]
    registry.findCompatibleWorker.return_value[0].model_snapshot["classes"][0]["label"] = "Changed"
    assert saved.model_snapshot["classes"][0]["label"] == "Classe A"


def test_uploaded_source_skips_remote_lookup_and_persists_normalized_content_before_id_only_job():
    service, dto, report, queue, image, _ = setupCreation()
    dto.image_id = None
    dto.image_source = "uploaded_image"
    dto.payload = {
        "input_image_base64": base64.b64encode(b"normalized-image").decode("ascii"),
        "input_image_sha256": "a" * 64,
        "input_image_content_type": "image/png",
    }
    dto.web_session_id = "11111111-1111-4111-8111-111111111111"

    response = service.createReport(dto)

    image.resolveImagePath.assert_not_called()
    saved = report.insertReport.call_args.args[0]
    assert saved.image_source == "uploaded_image"
    assert saved.image_id is None
    assert saved.web_session_id == dto.web_session_id
    assert base64.b64decode(saved.payload["input_image_base64"]) == b"normalized-image"
    assert queue.publishProcessReportJob.call_args.args[0].toDict() == {"laudo_id": response.laudo_id}


@pytest.mark.parametrize("image_source,image_id,payload", [
    ("uploaded_image", 1, {"input_image_base64": "eA=="}),
    ("uploaded_image", None, {}),
    ("other", None, {"input_image_base64": "eA=="}),
])
def test_creation_rejects_ambiguous_or_missing_image_source(image_source, image_id, payload):
    service, dto, report, queue, image, registry = setupCreation()
    dto.image_source = image_source
    dto.image_id = image_id
    dto.payload = payload

    with pytest.raises(DomainValidationError) as failure:
        service.createReport(dto)

    assert failure.value.code == "invalid_payload"
    registry.findCompatibleWorker.assert_not_called()
    image.resolveImagePath.assert_not_called()
    report.insertReport.assert_not_called()
    queue.publishProcessReportJob.assert_not_called()


@pytest.mark.parametrize("image_source,web_session_id", [
    ("remote_image_id", "11111111-1111-4111-8111-111111111111"),
    ("uploaded_image", "not-a-uuid"),
])
def test_creation_rejects_invalid_session_association(image_source, web_session_id):
    service, dto, report, queue, image, registry = setupCreation()
    dto.image_source = image_source
    dto.web_session_id = web_session_id
    if image_source == "uploaded_image":
        dto.image_id = None
        dto.payload = {"input_image_base64": "eA=="}

    with pytest.raises(DomainValidationError) as failure:
        service.createReport(dto)

    assert failure.value.code == "invalid_payload"
    registry.findCompatibleWorker.assert_not_called()
    report.insertReport.assert_not_called()
    queue.publishProcessReportJob.assert_not_called()


@pytest.mark.parametrize("state,expected,code", [
    ("missing", NotFoundError, "image_not_found"),
    ("unavailable", InfrastructureError, "image_source_unavailable"),
])
def test_source_absence_and_unavailability_are_distinct(state, expected, code):
    service, dto, report, queue, image, _ = setupCreation()
    image.resolveImagePath.return_value = ImagePathDriverDTO("PRIVATE_URL", False, state)
    with pytest.raises(expected) as failure:
        service.createReport(dto)
    assert failure.value.code == code
    assert "PRIVATE_URL" not in str(failure.value)
    report.insertReport.assert_not_called()
    queue.publishProcessReportJob.assert_not_called()


def test_source_exception_is_sanitized():
    service, dto, report, _, image, _ = setupCreation()
    image.resolveImagePath.side_effect = RuntimeError("PRIVATE_URL password=secret")
    with pytest.raises(InfrastructureError, match="Image source is unavailable"):
        service.createReport(dto)
    report.insertReport.assert_not_called()


@pytest.mark.parametrize("incompatibility", ["missing", "different_workers", "snapshot", "version", "inactive", "missing_heartbeat"])
def test_creation_rejects_incompatible_combination(incompatibility):
    from dataclasses import replace
    service, dto, report, _, _, registry = setupCreation()
    bindings = registry.findCompatibleWorker.return_value
    if incompatibility == "missing":
        registry.findCompatibleWorker.return_value = None
    elif incompatibility == "different_workers":
        bindings[1] = replace(bindings[1], worker_id="worker-b")
    elif incompatibility == "snapshot":
        bindings[0] = replace(bindings[0], model_snapshot=None)
    elif incompatibility == "version":
        bindings[0] = replace(bindings[0], version="other")
    elif incompatibility == "inactive":
        bindings[0] = replace(bindings[0], is_active=False)
    else:
        bindings[0] = replace(bindings[0], heartbeat_at=None)
    with pytest.raises(DomainValidationError) as failure:
        service.createReport(dto)
    assert failure.value.code == "invalid_model_version"
    report.insertReport.assert_not_called()


@pytest.mark.parametrize("image_id", [-1, 0, True, "1"])
def test_invalid_image_id_never_touches_dependencies(image_id):
    service, dto, report, _, _, registry = setupCreation()
    dto.image_id = image_id
    with pytest.raises(DomainValidationError):
        service.createReport(dto)
    registry.findCompatibleWorker.assert_not_called()
    report.insertReport.assert_not_called()


@pytest.mark.parametrize("mark_failure", ["success", "exception", "rejected"])
def test_publication_failure_is_persisted_and_raises_safe_error(mark_failure, caplog):
    service, dto, report, queue, _, _ = setupCreation()
    queue.publishProcessReportJob.side_effect = RuntimeError("PRIVATE_BROKER secret")
    if mark_failure == "exception":
        report.failReportPublication.side_effect = RuntimeError("PRIVATE_SQL password")
    elif mark_failure == "rejected":
        report.failReportPublication.return_value = False
    with pytest.raises(InfrastructureError) as failure:
        service.createReport(dto)
    assert failure.value.code == "queue_publish_failed"
    saved = report.insertReport.call_args.args[0]
    report.failReportPublication.assert_called_once_with(saved.id)
    report.confirmReportPublication.assert_not_called()
    report.updateError.assert_not_called()
    assert "PRIVATE_" not in str(failure.value) + caplog.text
    assert ("queue_publish_failure_persistence_failed" in caplog.text) == (mark_failure != "success")


def test_failed_commit_never_publishes():
    service, dto, report, queue, _, _ = setupCreation()
    report.insertReport.side_effect = RuntimeError("db unavailable")
    with pytest.raises(InfrastructureError):
        service.createReport(dto)
    queue.publishProcessReportJob.assert_not_called()
    report.confirmReportPublication.assert_not_called()
    report.failReportPublication.assert_not_called()


def test_ambiguous_publication_marks_failure_without_confirming_or_republishing():
    service, dto, report, queue, _, _ = setupCreation()
    delivered = []

    def deliverThenFail(job):
        delivered.append(job.toDict())
        raise ConnectionError("PRIVATE_BROKER connection lost after delivery")

    queue.publishProcessReportJob.side_effect = deliverThenFail
    with pytest.raises(InfrastructureError) as failure:
        service.createReport(dto)
    saved = report.insertReport.call_args.args[0]
    assert failure.value.code == "queue_publish_failed"
    assert delivered == [{"laudo_id": str(saved.id)}]
    report.failReportPublication.assert_called_once_with(saved.id)
    report.confirmReportPublication.assert_not_called()
    queue.publishProcessReportJob.assert_called_once()


@pytest.mark.parametrize("confirmation_failure", ["exception", "rejected"])
def test_confirmation_failure_never_accepts_or_marks_publication_failed(confirmation_failure, caplog):
    service, dto, report, queue, _, _ = setupCreation()
    if confirmation_failure == "exception":
        report.confirmReportPublication.side_effect = RuntimeError("PRIVATE_SQL password")
    else:
        report.confirmReportPublication.return_value = False
    with pytest.raises(InfrastructureError) as failure:
        service.createReport(dto)
    assert failure.value.code == "queue_publish_failed"
    queue.publishProcessReportJob.assert_called_once()
    report.confirmReportPublication.assert_called_once_with(report.insertReport.call_args.args[0].id)
    report.failReportPublication.assert_not_called()
    report.updateError.assert_not_called()
    assert "queue_publish_confirmation_failed" in caplog.text
    assert "PRIVATE_" not in str(failure.value) + caplog.text


def test_confirmation_committed_then_connection_lost_never_reverses_confirmed_state():
    service, dto, report, queue, _, _ = setupCreation()
    confirmed_ids = []

    def commitThenFail(report_id):
        confirmed_ids.append(report_id)
        raise ConnectionError("PRIVATE_DB lost confirmation acknowledgement")

    report.confirmReportPublication.side_effect = commitThenFail
    with pytest.raises(InfrastructureError):
        service.createReport(dto)
    assert confirmed_ids == [report.insertReport.call_args.args[0].id]
    report.failReportPublication.assert_not_called()
    report.updateError.assert_not_called()
    queue.publishProcessReportJob.assert_called_once()


def test_create_persists_authoritative_trace_context_without_queue_or_response_leak():
    from io import StringIO
    from src.drivers.ImpleJsonTracingDriver import ImpleJsonTracingDriver
    from src.services.TracingService import TracingService
    from src.dto.TraceContextDTO import TraceContextDTO
    service, dto, report, queue, image, registry = setupCreation()
    stream = StringIO()
    tracing = TracingService(ImpleJsonTracingDriver(stream))
    service = CreateHistopathologyReportService(report, queue, image, registry, tracing=tracing)
    dto.payload["_trace_context"] = {"trace_id": "PRIVATE_SENTINEL"}
    dto.trace_context = TraceContextDTO("a" * 32, "b" * 16)
    response = service.createReport(dto)
    saved = report.insertReport.call_args.args[0]
    assert saved.payload["_trace_context"]["trace_id"] == dto.trace_context.trace_id
    assert saved.payload["_trace_context"]["span_id"] != dto.trace_context.span_id
    assert "PRIVATE_SENTINEL" not in stream.getvalue()
    assert queue.publishProcessReportJob.call_args.args[0].toDict() == {"laudo_id": response.laudo_id}
    assert "trace" not in repr(response)
