from dataclasses import asdict
from datetime import datetime, timezone
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from src.dto.GetHistopathologyReportServiceDTO import GetHistopathologyReportServiceDTO
from src.dto.HistopathologyReportRepositoryResultDTO import HistopathologyReportRepositoryResultDTO
from src.errors.AuthorizationError import AuthorizationError
from src.errors.DomainValidationError import DomainValidationError
from src.errors.NotFoundError import NotFoundError
from src.services.GetHistopathologyReportService import GetHistopathologyReportService


def _row(**overrides):
    values = dict(id=uuid4(), owner_id="owner-1", image_id=1, status="finish",
                  classification="cancer", confidence=.9, report="Persisted legacy text",
                  heatmap_base64="persisted-map", payload={"input_image_base64": "persisted-image", "secret": "PRIVATE"},
                  patient_context={"name": "PRIVATE"}, model_versions={"llm_version": "v1", "pre_diagnosis_version": "v0"},
                  format="default", error_code=None, error_message=None,
                  created_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
                  updated_at=datetime(2026, 1, 1, tzinfo=timezone.utc), finished_at=None)
    values.update(overrides)
    return HistopathologyReportRepositoryResultDTO(**values)


def _read(row):
    driver = MagicMock()
    driver.findReport.return_value = row
    result = GetHistopathologyReportService(driver).getReport(
        GetHistopathologyReportServiceDTO(str(row.id), "owner-1"))
    return result, driver


def test_preserves_legacy_results_without_inventing_new_fields():
    row = _row(model_snapshot={"private_path": "PRIVATE"})
    result, driver = _read(row)
    out = asdict(result)
    assert out["classification"] == "cancer"
    assert out["report"] == row.report
    assert out["heatmap_base64"] == "persisted-map"
    assert out["input_image_base64"] == "persisted-image"
    assert out["created_at"] == "2026-01-01T00:00:00+00:00"
    for key in ("classification_label", "binary_classification", "class_scores", "binary_scores", "heatmap_features", "report_generation"):
        assert out[key] is None
    assert "PRIVATE" not in repr(out)
    assert [call[0] for call in driver.method_calls] == ["findReport", "insertAuditLog"]


def test_projects_persisted_scores_features_and_safe_provenance():
    provenance = dict(llm_version="v2", prompt_version="v2", provider_requested="gemini",
                      provider_effective="template", fallback=True, fallback_reason="timeout",
                      prompt_hash="a" * 64, config_hash="b" * 64,
                      model_requested="synthetic-model", private_url="PRIVATE", prompt="PRIVATE")
    features = dict(target_class="class_a", status="available", high_activation_fraction=.25,
                    quadrant_activation_share=dict(upper_left=.25, upper_right=.25, lower_left=.25, lower_right=.25, pixels="PRIVATE"),
                    image_path="PRIVATE")
    row = _row(classification="class_a", classification_label="Label com espaços",
               binary_classification="benigno", class_scores={"class_a": .9, "class_b": .1},
               binary_scores={"benigno": .9, "maligno": .1}, heatmap_features=features, report_generation=provenance)
    result, _ = _read(row)
    assert result.classification_label == row.classification_label
    assert result.class_scores == row.class_scores
    assert result.binary_scores == row.binary_scores
    assert result.binary_classification == "benigno"
    assert result.heatmap_features["high_activation_fraction"] == .25
    assert result.report_generation["fallback"] is True
    assert "PRIVATE" not in repr(asdict(result))
    assert "private_url" in row.report_generation  # Reading never mutates persisted data.


@pytest.mark.parametrize("status", ["proc", "running_inference", "generating_heatmap", "generating_report", "persisting_results"])
def test_pending_results_stay_null(status):
    result, _ = _read(_row(status=status, classification=None, confidence=None, report=None, heatmap_base64=None, payload={}))
    assert result.status == status
    assert result.class_scores is None and result.report_generation is None
    assert result.input_image_base64 is None


def test_pipeline_error_message_is_public_and_has_no_raw_exception():
    result, _ = _read(_row(status="err_internal", error_code="queue_publish_failed", error_message="SQL PRIVATE_PATH SECRET"))
    assert result.error == {"code": "queue_publish_failed", "message": "Report processing failed", "details": {}}
    assert "PRIVATE" not in repr(asdict(result))


@pytest.mark.parametrize("row,error_type", [(None, NotFoundError), (_row(owner_id="other"), AuthorizationError)])
def test_access_failure_never_audits_or_returns_images(row, error_type):
    driver = MagicMock()
    driver.findReport.return_value = row
    with pytest.raises(error_type):
        GetHistopathologyReportService(driver).getReport(GetHistopathologyReportServiceDTO(str(uuid4()), "owner-1"))
    driver.insertAuditLog.assert_not_called()


@pytest.mark.parametrize("invalid_id", ["invalid", "", None])
def test_invalid_id_rejected_before_repository(invalid_id):
    driver = MagicMock()
    with pytest.raises(DomainValidationError) as error:
        GetHistopathologyReportService(driver).getReport(GetHistopathologyReportServiceDTO(invalid_id, "owner-1"))
    assert error.value.code == "invalid_payload"
    driver.findReport.assert_not_called()
