import pytest
from pydantic import ValidationError
from src.openapi.CreateHistopathologyReportRequestSchema import CreateHistopathologyReportRequestSchema


@pytest.mark.parametrize("image_id", [0, -1, True, "1"])
def test_invalid_image_id_is_rejected(image_id):
    with pytest.raises(ValidationError):
        CreateHistopathologyReportRequestSchema(image_id=image_id, model={"llm_version": "v1", "pre_diagnosis_version": "v0"})
