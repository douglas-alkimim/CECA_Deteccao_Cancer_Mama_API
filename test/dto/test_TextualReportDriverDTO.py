import pytest
from pydantic import ValidationError

from src.dto.TextualReportDriverDTO import TextualReportDriverDTO


def test_legacy_text_is_preserved():
    assert TextualReportDriverDTO("Texto legado").report_text == "Texto legado"


def test_content_and_adapter_provenance_are_separate(provenance):
    dto = TextualReportDriverDTO(content={"summary": "Síntese", "heatmap_description": None, "limitations": ["Assistivo."]}, report_generation=provenance)
    assert dto.report_text is None
    assert dto.toDict()["content"]["summary"] == "Síntese"
    assert dto.toDict()["report_generation"]["provider_effective"] == "template"


def test_structured_content_requires_provenance():
    with pytest.raises(ValidationError):
        TextualReportDriverDTO(content={"summary": "A", "heatmap_description": None, "limitations": ["B"]})
