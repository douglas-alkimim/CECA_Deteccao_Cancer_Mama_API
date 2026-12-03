import pytest

from src.errors.DomainValidationError import DomainValidationError


def test_domain_validation_error_attributes():
    err = DomainValidationError("invalid_payload", "bad field", {"field": "x"})
    assert err.code == "invalid_payload"
    assert err.message == "bad field"
    assert err.details == {"field": "x"}


def test_domain_validation_error_raise():
    with pytest.raises(DomainValidationError) as exc:
        raise DomainValidationError("invalid_payload", "msg")
    assert exc.value.code == "invalid_payload"
