import base64
import uuid
from datetime import datetime, timezone
from unittest.mock import MagicMock

import pytest

from src.dto.GetHistopathologyReportServiceDTO import GetHistopathologyReportServiceDTO
from src.dto.HistopathologyReportRepositoryResultDTO import HistopathologyReportRepositoryResultDTO
from src.errors.AuthorizationError import AuthorizationError
from src.errors.DomainValidationError import DomainValidationError
from src.errors.NotFoundError import NotFoundError
from src.services.GetPreReportPdfService import GetPreReportPdfService


def _row(**overrides):
    values = {
        "id": uuid.uuid4(),
        "owner_id": "owner-1",
        "status": "finish",
        "classification": "Maligno",
        "payload": {"input_image_base64": base64.b64encode(b"original").decode()},
        "heatmap_base64": base64.b64encode(b"heatmap").decode(),
        "image_id": 1,
        "confidence": 0.87,
        "report": "Texto persistido legado",
        "patient_context": {"name": "PRIVATE_PATIENT"},
        "model_versions": {"llm_version": "v1", "pre_diagnosis_version": "v0"},
        "format": "default",
        "error_code": None,
        "error_message": None,
        "created_at": datetime(2026, 1, 1, tzinfo=timezone.utc),
        "updated_at": datetime(2026, 1, 1, tzinfo=timezone.utc),
        "finished_at": datetime(2026, 1, 1, tzinfo=timezone.utc),
    }
    values.update(overrides)
    return HistopathologyReportRepositoryResultDTO(**values)


def test_pdf_uses_persisted_result_and_audits_download():
    report_driver = MagicMock()
    report_driver.findReport.return_value = _row()
    pdf_driver = MagicMock()
    pdf_driver.generatePdf.return_value = b"%PDF-test"
    service = GetPreReportPdfService(report_driver, pdf_driver)

    result = service.getPdf(
        GetHistopathologyReportServiceDTO(
            laudo_id=str(report_driver.findReport.return_value.id), owner_id="owner-1"
        )
    )

    assert result.content == b"%PDF-test"
    assert result.filename == f"pre-laudo-{report_driver.findReport.return_value.id}.pdf"
    generation = pdf_driver.generatePdf.call_args.args[0]
    assert generation.classification == "Maligno"
    assert generation.input_image_base64 == report_driver.findReport.return_value.payload["input_image_base64"]
    assert generation.heatmap_base64 == report_driver.findReport.return_value.heatmap_base64
    assert generation.confidence == 0.87
    assert generation.report == "Texto persistido legado"
    assert generation.report_generation is None
    assert generation.binary_classification is None
    assert not hasattr(generation, "patient_context")
    report_driver.insertAuditLog.assert_called_once()


@pytest.mark.parametrize(
    ("row", "owner_id", "error_type", "error_code"),
    [
        (None, "owner-1", NotFoundError, "report_not_found"),
        (_row(owner_id="other"), "owner-1", AuthorizationError, "forbidden"),
        (_row(status="running_inference"), "owner-1", DomainValidationError, "report_not_ready"),
        (_row(status="err_model"), "owner-1", DomainValidationError, "report_not_ready"),
        (_row(heatmap_base64=None), "owner-1", DomainValidationError, "report_assets_unavailable"),
        (_row(classification=None), "owner-1", DomainValidationError, "report_assets_unavailable"),
        (_row(classification="   "), "owner-1", DomainValidationError, "report_assets_unavailable"),
        (_row(payload={}), "owner-1", DomainValidationError, "report_assets_unavailable"),
    ],
)
def test_pdf_rejects_unavailable_or_unauthorized_report(
    row, owner_id, error_type, error_code
):
    report_driver = MagicMock()
    report_driver.findReport.return_value = row
    pdf_driver = MagicMock()
    service = GetPreReportPdfService(report_driver, pdf_driver)

    with pytest.raises(error_type) as exc:
        service.getPdf(
            GetHistopathologyReportServiceDTO(
                laudo_id=str(uuid.uuid4()), owner_id=owner_id
            )
        )

    assert exc.value.code == error_code
    pdf_driver.generatePdf.assert_not_called()
    report_driver.insertAuditLog.assert_not_called()


def test_pdf_rejects_invalid_image_data():
    report_driver = MagicMock()
    report_driver.findReport.return_value = _row()
    pdf_driver = MagicMock()
    pdf_driver.generatePdf.side_effect = ValueError("bad image")
    service = GetPreReportPdfService(report_driver, pdf_driver)

    with pytest.raises(DomainValidationError) as exc:
        service.getPdf(
            GetHistopathologyReportServiceDTO(
                laudo_id=str(report_driver.findReport.return_value.id),
                owner_id="owner-1",
            )
        )

    assert exc.value.code == "report_assets_unavailable"
    report_driver.insertAuditLog.assert_not_called()


def test_pdf_projects_only_persisted_public_fields():
    provenance = dict(llm_version="v2", prompt_version="v2", provider_requested="codex",
                      provider_effective="template", fallback=True,
                      fallback_reason="tool_event", model_requested="gpt-5.6-luna",
                      endpoint="http://PRIVATE", prompt="PRIVATE_PROMPT")
    row = _row(classification="new_class", classification_label="Novo rótulo",
               binary_classification="benigno", class_scores={"new_class": .87, "other": .13},
               binary_scores={"benigno": .87, "maligno": .13}, report_generation=provenance,
               model_snapshot={"path": "PRIVATE_PATH"})
    report_driver, pdf_driver = MagicMock(), MagicMock()
    report_driver.findReport.return_value = row
    pdf_driver.generatePdf.return_value = b"%PDF-test"
    GetPreReportPdfService(report_driver, pdf_driver).getPdf(
        GetHistopathologyReportServiceDTO(str(row.id), row.owner_id))
    passed = pdf_driver.generatePdf.call_args.args[0]
    assert passed.report == row.report
    assert passed.classification_label == row.classification_label
    assert passed.class_scores == row.class_scores
    assert passed.binary_scores == row.binary_scores
    assert passed.binary_classification == "benigno"
    assert passed.report_generation["fallback_reason"] == "tool_event"
    assert "PRIVATE" not in repr(passed)
    assert [call[0] for call in report_driver.method_calls] == ["findReport", "insertAuditLog"]


def test_pdf_unexpected_failure_propagates_without_audit():
    report_driver, pdf_driver = MagicMock(), MagicMock()
    row = _row()
    report_driver.findReport.return_value = row
    pdf_driver.generatePdf.side_effect = RuntimeError("unexpected")
    with pytest.raises(RuntimeError):
        GetPreReportPdfService(report_driver, pdf_driver).getPdf(
            GetHistopathologyReportServiceDTO(str(row.id), row.owner_id))
    report_driver.insertAuditLog.assert_not_called()
