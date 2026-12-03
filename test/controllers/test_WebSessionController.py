from unittest.mock import Mock

from src.controllers.WebSessionController import WebSessionController
from src.dto.AuthContextDTO import AuthContextDTO
from src.dto.WebSessionServiceDTO import WebSessionServiceDTO


def sessionResult():
    return WebSessionServiceDTO(
        AuthContextDTO("owner", "Demo", None, ["user"],
                       "11111111-1111-1111-1111-111111111111"),
        "csrf", "session", "expires"
    )


def test_delegates_session_lifecycle_and_returns_only_auth_for_guards():
    service = Mock()
    service.login.return_value = sessionResult()
    service.validateSession.return_value = sessionResult()
    service.validateMutation.return_value = sessionResult()
    cleanup = Mock()
    controller = WebSessionController(service, cleanup)

    assert controller.login("demo", "password", "origin").session_token == "session"
    assert controller.getSession("session").csrf_token == "csrf"
    assert controller.authenticate("session").owner_id == "owner"
    assert controller.authenticateMutation("session", "csrf", "origin").owner_id == "owner"
    controller.logout("session", "csrf", "origin")

    service.login.assert_called_once_with("demo", "password", "origin")
    cleanup.publishSession.assert_called_once_with("11111111-1111-1111-1111-111111111111")
    service.validateSession.assert_any_call("session")
    service.validateMutation.assert_called_once_with("session", "csrf", "origin")
    service.logout.assert_called_once_with("session", "csrf", "origin")
