from dataclasses import asdict
from uuid import uuid4

import pytest

from src.dto.CompleteReportExecutionRepositoryDTO import CompleteReportExecutionRepositoryDTO
from src.dto.InsertInferenceResultRepositoryDTO import InsertInferenceResultRepositoryDTO
from src.dto.UpdateHistopathologyReportResultRepositoryDTO import UpdateHistopathologyReportResultRepositoryDTO


def test_completion_carries_both_records_and_existing_image_fields():
    report_id, attempt_id = uuid4(), uuid4()
    result = UpdateHistopathologyReportResultRepositoryDTO(report_id, "a", 0.6, "map", "original", "Texto", "finish", attempt_id=attempt_id)
    technical = InsertInferenceResultRepositoryDTO(uuid4(), report_id, "synthetic-v1", "a", 0.6, {"synthetic": True}, 12, attempt_id)
    dto = CompleteReportExecutionRepositoryDTO(attempt_id, result, technical)
    assert asdict(dto)["result"]["input_image_base64"] == "original"
    assert dto.inference.report_id == dto.result.laudo_id


def test_completion_rejects_cross_report_and_stale_attempt_mix():
    report_id, attempt_id = uuid4(), uuid4()
    result = UpdateHistopathologyReportResultRepositoryDTO(report_id, "a", 0.6, None, "original", "Texto", "finish")
    technical = InsertInferenceResultRepositoryDTO(uuid4(), uuid4(), "synthetic-v1", "a", 0.6, {}, 12)
    with pytest.raises(ValueError, match="same report"):
        CompleteReportExecutionRepositoryDTO(attempt_id, result, technical)
    technical.report_id = report_id
    technical.attempt_id = uuid4()
    with pytest.raises(ValueError, match="same attempt"):
        CompleteReportExecutionRepositoryDTO(attempt_id, result, technical)
