from unittest.mock import Mock

import pytest

from src.dto.AuthContextDTO import AuthContextDTO
from src.errors.AuthenticationError import AuthenticationError
from src.services.AuthenticateService import AuthenticateService


def test_existing_auth_context_and_denial_are_preserved():
    driver = Mock()
    expected = AuthContextDTO("synthetic-owner", None, None, ["user"])
    driver.validateBearerToken.return_value = expected
    service = AuthenticateService(driver)
    assert service.validateBearerToken("synthetic-token") is expected
    driver.validateBearerToken.assert_called_once_with("synthetic-token")
    driver.validateBearerToken.side_effect = AuthenticationError("unauthorized", "Invalid token")
    with pytest.raises(AuthenticationError):
        service.validateBearerToken("invalid")
