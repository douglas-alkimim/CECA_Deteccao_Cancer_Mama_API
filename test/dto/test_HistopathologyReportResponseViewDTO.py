import pytest
from pydantic import ValidationError

from src.dto.HistopathologyReportResponseViewDTO import HistopathologyReportResponseViewDTO


def test_legacy_response_has_null_new_fields_and_existing_images():
    out = HistopathologyReportResponseViewDTO("synthetic-report", "finish", classification="cancer", input_image_base64="image", heatmap_base64="map").toDict()
    assert out["classification"] == "cancer" and out["input_image_base64"] == "image"
    for name in ("classification_label", "binary_classification", "class_scores", "binary_scores", "heatmap_features", "report_generation"):
        assert out[name] is None
    assert "payload" not in out and "model_snapshot" not in out and "patient_context" not in out


def test_new_response_exposes_safe_provenance(provenance):
    out = HistopathologyReportResponseViewDTO("synthetic-report", "finish", report_generation=provenance).toDict()
    assert out["report_generation"]["provider_effective"] == "template"
    assert out["report_generation"]["model_effective"] is None


def test_public_response_rejects_private_fields_in_provenance(provenance):
    with pytest.raises(ValidationError):
        HistopathologyReportResponseViewDTO("synthetic-report", "finish", report_generation={**provenance, "prompt": "SENTINEL"}).toDict()


def test_public_model_projection_does_not_echo_private_snapshot_fields():
    out = HistopathologyReportResponseViewDTO(
        "synthetic-report",
        "proc",
        model={
            "pre_diagnosis_version": "binary-v1",
            "llm_version": "v2",
            "checkpoint_path": "SENTINEL_PRIVATE_PATH",
            "model_snapshot": {"secret": "SENTINEL_PRIVATE_SNAPSHOT"},
        },
    ).toDict()

    assert out["model"] == {"pre_diagnosis_version": "binary-v1", "llm_version": "v2"}
    assert "SENTINEL_PRIVATE_PATH" not in repr(out)
    assert "SENTINEL_PRIVATE_SNAPSHOT" not in repr(out)
