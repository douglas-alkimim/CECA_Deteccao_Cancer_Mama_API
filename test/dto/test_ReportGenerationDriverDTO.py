import pytest
from pydantic import ValidationError

from src.dto.ReportGenerationDriverDTO import ReportGenerationDriverDTO


def test_fallback_origin_is_explicit_and_unknown_remote_model_is_null(provenance):
    dto = ReportGenerationDriverDTO(**provenance)
    assert dto.provider_requested == "ollama"
    assert dto.provider_effective == "template"
    assert dto.model_effective is None


@pytest.mark.parametrize("changes", [{"fallback_reason": "Traceback: secret"}, {"provider_effective": "gemini"}, {"endpoint": "private"}, {"fallback": False}])
def test_rejects_unsafe_or_contradictory_provenance(provenance, changes):
    with pytest.raises(ValidationError):
        ReportGenerationDriverDTO(**{**provenance, **changes})
