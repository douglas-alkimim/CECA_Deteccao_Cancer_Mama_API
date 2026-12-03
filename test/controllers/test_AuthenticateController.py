from unittest.mock import Mock

from src.controllers.AuthenticateController import AuthenticateController
from src.dto.AuthContextDTO import AuthContextDTO


def test_controller_preserves_authentication_context():
    service = Mock()
    service.validateBearerToken.return_value = AuthContextDTO("owner", None, None, [])
    assert AuthenticateController(service).validateBearerToken("synthetic-token") is service.validateBearerToken.return_value
    service.validateBearerToken.assert_called_once_with("synthetic-token")
