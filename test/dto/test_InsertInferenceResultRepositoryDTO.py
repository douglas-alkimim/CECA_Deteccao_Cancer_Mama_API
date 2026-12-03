from dataclasses import asdict
from uuid import uuid4

from src.dto.InsertInferenceResultRepositoryDTO import InsertInferenceResultRepositoryDTO


def test_technical_result_keeps_duration_and_attempt_without_second_score_source():
    dto = InsertInferenceResultRepositoryDTO(uuid4(), uuid4(), "v0", "cancer", 0.982, {"synthetic": True}, 12)
    assert dto.attempt_id is None
    dto.attempt_id = uuid4()
    assert asdict(dto)["inference_duration_ms"] == 12
    assert "class_scores" not in asdict(dto)
