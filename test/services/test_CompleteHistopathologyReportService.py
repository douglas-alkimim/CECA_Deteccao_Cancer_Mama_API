from unittest.mock import MagicMock

import pytest

from src.errors.InfrastructureError import InfrastructureError
from src.services.CompleteHistopathologyReportService import CompleteHistopathologyReportService
from src.services.GenerateHistopathologyTextService import GenerateHistopathologyTextService
from test.services.processing_fixtures import leaseFor, predictionResult, reportRow, textualRegistry


def test_completion_uses_one_atomic_write_and_preserves_accepted_snapshot():
    row, prediction, driver = reportRow(), predictionResult(), MagicMock()
    prediction.metadata.update(inference_duration_ms=42, synthetic=True)
    text = GenerateHistopathologyTextService(textualRegistry()).generateText(row, prediction)
    lease = leaseFor(row)
    CompleteHistopathologyReportService(driver).completeReport(lease, row, prediction, text)
    driver.completeReport.assert_called_once()
    dto = driver.completeReport.call_args.args[0]
    assert dto.attempt_id == dto.result.attempt_id == dto.inference.attempt_id == lease.attempt_id
    assert dto.result.model_snapshot == row.model_snapshot
    assert dto.result.model_snapshot is not row.model_snapshot
    assert dto.result.input_image_base64 == prediction.input_image_base64
    assert dto.result.heatmap_base64 == prediction.heatmap_base64
    assert dto.inference.metadata == {"synthetic": True}
    assert dto.inference.inference_duration_ms == 42
    driver.updateResult.assert_not_called()
    driver.insertInferenceResult.assert_not_called()


def test_stale_completion_raises_without_attempting_legacy_writes():
    row, prediction, driver = reportRow(), predictionResult(), MagicMock()
    driver.completeReport.return_value = False
    text = GenerateHistopathologyTextService(textualRegistry()).generateText(row, prediction)
    with pytest.raises(InfrastructureError) as failure:
        CompleteHistopathologyReportService(driver).completeReport(leaseFor(row), row, prediction, text)
    assert failure.value.code == "execution_lease_lost"
    driver.updateResult.assert_not_called()
