import pytest
from pydantic import ValidationError

from src.dto.ClassDefinitionDriverDTO import ClassDefinitionDriverDTO


def test_optional_description_and_ordered_reference():
    dto = ClassDefinitionDriverDTO(id="a", label="A", binary="benigno")
    assert dto.description is None
    assert dto.model_dump()["id"] == "a"


@pytest.mark.parametrize("extra", [{"description": None}, {"description": " "}, {"description": "x" * 2001}, {"binary": "other"}, {"image_url": "http://synthetic/1"}])
def test_reference_rejects_invalid_shape(extra):
    with pytest.raises(ValidationError):
        ClassDefinitionDriverDTO(**{**{"id": "a", "label": "A", "binary": "benigno"}, **extra})


def test_reference_does_not_rewrite_configured_ids_or_descriptions():
    dto = ClassDefinitionDriverDTO(id=" a ", label=" A ", binary="benigno", description=" Reference ")
    assert dto.id == " a " and dto.description == " Reference "
