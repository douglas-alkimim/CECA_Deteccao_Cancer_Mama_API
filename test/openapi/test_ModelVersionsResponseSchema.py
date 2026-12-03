import pytest
from pydantic import ValidationError

from src.openapi.ModelVersionsResponseSchema import ModelVersionsResponseSchema


def test_validates_complete_catalog_and_forbids_unknown_fields():
    schema = ModelVersionsResponseSchema(
        active_pre_diagnosis_version="v3",
        pre_diagnosis_versions=[{
            "version": "v3", "bundle_id": "bundle", "research_only": True,
            "available": True, "roles": ["binary", "subtype"], "limitations": ["research"],
        }],
        llm_versions=[{"version": "v2", "available": True}],
    )

    assert schema.pre_diagnosis_versions[0].roles == ["binary", "subtype"]
    with pytest.raises(ValidationError):
        ModelVersionsResponseSchema(
            active_pre_diagnosis_version="v3", pre_diagnosis_versions=[],
            llm_versions=[], extra="forbidden",
        )
