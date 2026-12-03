from dataclasses import asdict
from uuid import uuid4

from src.dto.UpdateHistopathologyReportResultRepositoryDTO import UpdateHistopathologyReportResultRepositoryDTO


def test_result_adds_provenance_and_original_images_without_storage_reference(provenance):
    dto = UpdateHistopathologyReportResultRepositoryDTO(uuid4(), "a", 0.6, "map", "original", "Texto", "finish")
    assert dto.model_snapshot is None and dto.report_generation is None
    dto.report_generation = provenance
    dto.class_scores = {"a": 0.6, "b": 0.4}
    dto.attempt_id = uuid4()
    out = asdict(dto)
    assert out["input_image_base64"] == "original" and out["heatmap_base64"] == "map"
    assert out["class_scores"]["a"] == 0.6
    assert "input_image_storage_ref" not in out
