import pytest

from src.dto.ReportGenerationResponseDTO import ReportGenerationResponseDTO


def _provenance(**overrides):
    values = dict(llm_version="v2", prompt_version="v2", provider_requested="ollama",
                  provider_effective="ollama", fallback=False, model_requested="org/model:tag")
    values.update(overrides)
    return values


def test_public_projection_excludes_private_metadata_and_preserves_unknown_model_null():
    value = _provenance(prompt="PRIVATE", patient_context={"name": "PRIVATE"}, endpoint="PRIVATE")
    out = ReportGenerationResponseDTO.fromPersisted(value)
    assert out["model_requested"] == "org/model:tag"
    assert out["model_effective"] is None
    assert out["fallback"] is False
    assert "PRIVATE" not in repr(out)
    assert value["prompt"] == "PRIVATE"


@pytest.mark.parametrize("model", ["C:/private/model", "C:\\private\\model", "/private/model", "../model", "https://private/model", "private?secret=key", {"secret": "value"}])
def test_private_model_identifiers_are_not_public(model):
    out = ReportGenerationResponseDTO.fromPersisted(_provenance(model_requested=model))
    assert out["model_requested"] is None
    assert out["provider_effective"] == "ollama"


@pytest.mark.parametrize("value", [None, {}, {"fallback": True}, _provenance(fallback_reason="PRIVATE EXCEPTION"), _provenance(provider_effective="template")])
def test_absent_or_invalid_legacy_provenance_is_null(value):
    assert ReportGenerationResponseDTO.fromPersisted(value) is None
