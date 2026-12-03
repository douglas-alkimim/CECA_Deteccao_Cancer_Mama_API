from dataclasses import asdict

from src.dto.InsertHistopathologyReportRepositoryDTO import InsertHistopathologyReportRepositoryDTO


def test_accepted_request_can_pin_snapshot_and_internal_correlation(report_row):
    fields = {name: report_row[name] for name in ("id", "owner_id", "image_id", "status", "payload", "patient_context", "model_versions", "format")}
    legacy = InsertHistopathologyReportRepositoryDTO(**fields)
    assert legacy.model_snapshot is None
    assert legacy.web_session_id is None
    snapshot = {"schema_version": 1, "classes": [{"id": "a", "label": "A", "binary": "benigno"}], "checkpoint_hash": "a" * 64}
    dto = InsertHistopathologyReportRepositoryDTO(**fields, model_snapshot=snapshot, correlation_id="synthetic-correlation")
    assert asdict(dto)["model_snapshot"] == snapshot
    assert dto.payload["input_image_base64"] == "aW1hZ2U="
