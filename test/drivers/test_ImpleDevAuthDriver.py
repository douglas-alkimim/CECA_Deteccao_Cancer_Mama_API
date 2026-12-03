from unittest.mock import MagicMock

import pytest

from src.dto.AuthTokenLookupDTO import AuthTokenLookupDTO
from src.drivers.ImpleDevAuthDriver import ImpleDevAuthDriver
from src.errors.AuthenticationError import AuthenticationError


def test_validate_dev_token():
    report_driver = MagicMock()
    auth = ImpleDevAuthDriver(report_driver, "dev-token", "owner-1")
    ctx = auth.validateBearerToken("dev-token")
    assert ctx.owner_id == "owner-1"
    report_driver.findUserByToken.assert_not_called()


def test_validate_user_token_from_db():
    report_driver = MagicMock()
    report_driver.findUserByToken.return_value = AuthTokenLookupDTO(
        user_id="u-1", user_name="Cliente", is_active=True
    )
    auth = ImpleDevAuthDriver(report_driver, "dev-token", "owner-1")
    ctx = auth.validateBearerToken("real-user-token")
    assert ctx.owner_id == "u-1"
    report_driver.findUserByToken.assert_called_once_with("real-user-token")


def test_validate_strips_bearer_prefix():
    report_driver = MagicMock()
    report_driver.findUserByToken.return_value = AuthTokenLookupDTO(
        user_id="u-1", user_name="Cliente", is_active=True
    )
    auth = ImpleDevAuthDriver(report_driver, "dev-token", "owner-1")
    ctx = auth.validateBearerToken("Bearer real-user-token")
    assert ctx.owner_id == "u-1"
    report_driver.findUserByToken.assert_called_once_with("real-user-token")


def test_validate_invalid_token_raises():
    report_driver = MagicMock()
    report_driver.findUserByToken.return_value = None
    auth = ImpleDevAuthDriver(report_driver, "dev-token", "owner-1")
    with pytest.raises(AuthenticationError):
        auth.validateBearerToken("invalid")

@pytest.mark.parametrize("token", ["", "  "])
def test_empty_token_is_rejected_without_database_lookup(token):
    report_driver = MagicMock()
    auth = ImpleDevAuthDriver(report_driver, "custom-dev-token", "dev-owner")
    with pytest.raises(AuthenticationError):
        auth.validateBearerToken(token)
    report_driver.findUserByToken.assert_not_called()


def test_only_configured_dev_token_bypasses_database():
    report_driver = MagicMock()
    report_driver.findUserByToken.return_value = None
    auth = ImpleDevAuthDriver(report_driver, "custom-dev-token", "dev-owner")
    assert auth.validateBearerToken("Bearer custom-dev-token").owner_id == "dev-owner"
    with pytest.raises(AuthenticationError):
        auth.validateBearerToken("dev-token")
    report_driver.findUserByToken.assert_called_once_with("dev-token")


def test_inactive_user_is_rejected_even_if_lookup_returns_it():
    report_driver = MagicMock()
    report_driver.findUserByToken.return_value = AuthTokenLookupDTO(
        user_id="inactive", user_name="Synthetic", is_active=False
    )
    auth = ImpleDevAuthDriver(report_driver, "dev-token", "dev-owner")
    with pytest.raises(AuthenticationError):
        auth.validateBearerToken("opaque-token")

