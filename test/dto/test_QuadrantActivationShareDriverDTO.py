import pytest
from pydantic import ValidationError

from src.dto.QuadrantActivationShareDriverDTO import QuadrantActivationShareDriverDTO


def test_shares_are_named_small_aggregates_and_nullable():
    assert all(value is None for value in QuadrantActivationShareDriverDTO().model_dump().values())
    dto = QuadrantActivationShareDriverDTO(upper_left=0.0, upper_right=0.25, lower_left=0.25, lower_right=0.5)
    assert sum(dto.model_dump().values()) == 1.0


def test_rejects_pixels_and_nonfinite_values():
    with pytest.raises(ValidationError):
        QuadrantActivationShareDriverDTO(pixels=[1, 2])
    with pytest.raises(ValidationError):
        QuadrantActivationShareDriverDTO(upper_left=float("nan"))
