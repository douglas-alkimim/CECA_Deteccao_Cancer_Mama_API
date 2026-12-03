import pytest
from pydantic import ValidationError

from src.dto.ClassificationDriverDTO import ClassificationDriverDTO


def test_classification_keeps_authoritative_binary_and_legacy_label_absence():
    dto = ClassificationDriverDTO(id="a", confidence=0.6, label="A", binary="benigno")
    assert dto.model_dump()["binary"] == "benigno"
    assert str(dto) == "a"
    assert ClassificationDriverDTO(id="cancer", confidence=0.982).binary is None


@pytest.mark.parametrize("score", [float("nan"), float("inf"), -0.1, 1.1, "0.6", True])
def test_classification_rejects_invalid_score(score):
    with pytest.raises(ValidationError):
        ClassificationDriverDTO(id="a", confidence=score)
