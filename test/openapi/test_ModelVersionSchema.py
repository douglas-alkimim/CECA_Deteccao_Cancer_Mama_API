import pytest
from pydantic import ValidationError
from src.openapi.ModelVersionSchema import ModelVersionSchema


def test_both_versions_are_required_and_unicode_is_preserved():
    with pytest.raises(ValidationError):
        ModelVersionSchema(llm_version="v1")
    result = ModelVersionSchema(llm_version="v2", pre_diagnosis_version="modelo á 1")
    assert result.model_dump()["pre_diagnosis_version"] == "modelo á 1"
