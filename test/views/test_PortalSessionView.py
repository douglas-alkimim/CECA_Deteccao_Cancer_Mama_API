from unittest.mock import Mock

from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.dto.AuthContextDTO import AuthContextDTO
from src.dto.WebSessionServiceDTO import WebSessionServiceDTO
from src.errors.AuthenticationError import AuthenticationError
from src.views.PortalSessionView import PortalSessionView


def result(*, session_token="opaque-session"):
    return WebSessionServiceDTO(
        AuthContextDTO("owner-id", "Demo", None, ["user"]),
        "csrf-token", session_token, "2026-11-30T20:00:00+00:00",
    )


def clientFor(controller):
    app = FastAPI()
    app.include_router(PortalSessionView(
        controller, None, cookie_secure=False, session_max_age=3600
    ).router)
    return TestClient(app)


def test_login_sets_hardened_cookie_without_exposing_session_token_in_json():
    controller = Mock()
    controller.login.return_value = result()

    response = clientFor(controller).post(
        "/api/portal/session", json={"login": "demo", "password": "long-password"},
        headers={"Origin": "https://demo.example"},
    )

    assert response.status_code == 200
    assert response.json()["csrf_token"] == "csrf-token"
    assert "opaque-session" not in response.text
    cookie = response.headers["set-cookie"]
    assert "HttpOnly" in cookie and "SameSite=lax" in cookie and "Max-Age=3600" in cookie
    assert response.headers["cache-control"] == "no-store"
    controller.login.assert_called_once_with("demo", "long-password", "https://demo.example")


def test_session_reads_cookie_and_logout_requires_csrf_origin_then_deletes_cookie():
    controller = Mock()
    controller.getSession.return_value = result(session_token=None)
    test_client = clientFor(controller)
    test_client.cookies.set("histopathology_demo_session", "opaque-session")

    current = test_client.get("/api/portal/session")
    logout = test_client.delete(
        "/api/portal/session",
        headers={"Origin": "https://demo.example", "X-CSRF-Token": "csrf-token"},
    )

    assert current.status_code == 200
    assert current.headers["cache-control"] == "no-store"
    assert logout.status_code == 204
    assert "Max-Age=0" in logout.headers["set-cookie"]
    controller.getSession.assert_called_once_with("opaque-session")
    controller.logout.assert_called_once_with("opaque-session", "csrf-token", "https://demo.example")


def test_authentication_errors_are_sanitized_and_never_cached():
    controller = Mock()
    controller.login.side_effect = AuthenticationError("invalid_credentials", "private detail")

    response = clientFor(controller).post(
        "/api/portal/session", json={"login": "demo", "password": "wrong"},
        headers={"Origin": "https://demo.example"},
    )

    assert response.status_code == 401
    assert response.json()["message"] == "Invalid credentials"
    assert "private detail" not in response.text
    assert response.headers["cache-control"] == "no-store"
