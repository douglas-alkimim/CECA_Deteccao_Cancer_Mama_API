from dataclasses import asdict

from src.dto.HistopathologyReportRepositoryResultDTO import HistopathologyReportRepositoryResultDTO


def test_legacy_row_keeps_images_and_unknown_new_fields_null(report_row):
    dto = HistopathologyReportRepositoryResultDTO(**report_row)
    assert dto.classification == "cancer" and dto.binary_classification is None
    for name in ("classification_label", "class_scores", "binary_scores", "heatmap_features", "model_snapshot", "report_generation"):
        assert getattr(dto, name) is None
    assert dto.payload["input_image_base64"] == "aW1hZ2U="
    assert asdict(dto)["heatmap_base64"] == "aGVhdG1hcA=="


def test_new_row_roundtrips_snapshot_and_lease_fields(report_row):
    dto = HistopathologyReportRepositoryResultDTO(**report_row, model_snapshot={"schema_version": 1}, lease_expires_at=report_row["created_at"], attempt_count=1)
    assert asdict(dto)["model_snapshot"] == {"schema_version": 1}
    assert dto.lease_expires_at.tzinfo is not None
