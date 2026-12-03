import hashlib
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock
from uuid import UUID

import pytest

from src.dto.DemoUserCredentialDriverDTO import DemoUserCredentialDriverDTO
from src.dto.WebSessionDriverDTO import WebSessionDriverDTO
from src.errors.AuthenticationError import AuthenticationError
from src.errors.AuthorizationError import AuthorizationError
from src.errors.DomainValidationError import DomainValidationError
from src.services.WebSessionService import WebSessionService


NOW = datetime(2026, 11, 30, 12, 0, tzinfo=timezone.utc)


def setupService():
    sessions = Mock()
    passwords = Mock()
    passwords.hashPassword.side_effect = lambda value: "hash:" + value
    passwords.verifyPassword.side_effect = lambda value, encoded: encoded == "hash:" + value
    passwords.needsRehash.return_value = False
    sessions.findDemoUserByLogin.return_value = DemoUserCredentialDriverDTO(
        "11111111-1111-4111-8111-111111111111", "Demo", "demo", "hash:correct-password", True
    )
    service = WebSessionService(
        sessions, passwords, session_pepper="pepper", trusted_origins=("https://demo.example",),
        absolute_seconds=3600, idle_seconds=600, clock=lambda: NOW,
        token_factory=lambda _size: "opaque-session-token",
    )
    return service, sessions, passwords


def persistedRow(created):
    return WebSessionDriverDTO(
        created.session_id, created.user_id, "Demo", created.csrf_hash,
        created.created_at, created.last_seen_at, created.idle_expires_at,
        created.expires_at, None, True,
    )


def test_login_normalizes_identity_rotates_session_and_stores_only_digests():
    service, sessions, passwords = setupService()

    result = service.login(" Demo ", "correct-password", "https://demo.example/")

    assert result.auth.owner_id == "11111111-1111-4111-8111-111111111111"
    assert result.auth.web_session_id == str(sessions.createWebSession.call_args.args[0].session_id)
    assert result.session_token == "opaque-session-token"
    assert result.csrf_token not in {"", result.session_token}
    sessions.findDemoUserByLogin.assert_called_once_with("demo")
    sessions.revokeUserWebSessions.assert_called_once_with(result.auth.owner_id, NOW)
    created = sessions.createWebSession.call_args.args[0]
    assert isinstance(created.session_id, UUID)
    assert created.token_hash == hashlib.sha256(
        b"session:pepper:opaque-session-token"
    ).hexdigest()
    assert created.csrf_hash == hashlib.sha256(
        f"csrf:pepper:{result.csrf_token}".encode()
    ).hexdigest()
    assert "opaque-session-token" not in repr(created)
    assert created.idle_expires_at == NOW + timedelta(minutes=10)
    assert created.expires_at == NOW + timedelta(hours=1)
    passwords.verifyPassword.assert_called_with("correct-password", "hash:correct-password")


def test_successful_login_rehashes_outdated_password_parameters():
    service, sessions, passwords = setupService()
    passwords.needsRehash.return_value = True

    service.login("demo", "correct-password", "https://demo.example")

    sessions.updateDemoPasswordHash.assert_called_once_with(
        "11111111-1111-4111-8111-111111111111", "hash:correct-password"
    )


@pytest.mark.parametrize("known", [True, False])
def test_invalid_credentials_are_uniform_and_always_verify_a_hash(known):
    service, sessions, passwords = setupService()
    if not known:
        sessions.findDemoUserByLogin.return_value = None

    with pytest.raises(AuthenticationError) as failure:
        service.login("demo", "wrong", "https://demo.example")

    assert (failure.value.code, failure.value.message) == ("invalid_credentials", "Invalid credentials")
    passwords.verifyPassword.assert_called_once()
    sessions.createWebSession.assert_not_called()


def test_session_validation_touches_idle_window_and_mutation_requires_origin_and_csrf():
    service, sessions, _ = setupService()
    login = service.login("demo", "correct-password", "https://demo.example")
    row = persistedRow(sessions.createWebSession.call_args.args[0])
    sessions.findWebSession.return_value = row
    sessions.touchWebSession.return_value = True

    auth = service.validateMutation(login.session_token, login.csrf_token, "https://demo.example")

    assert auth.auth.owner_id == row.user_id
    assert auth.auth.web_session_id == str(row.session_id)
    assert sessions.touchWebSession.call_args.args[2] == NOW + timedelta(minutes=10)
    with pytest.raises(AuthorizationError, match="CSRF"):
        service.validateMutation(login.session_token, "wrong", "https://demo.example")
    with pytest.raises(AuthorizationError, match="Origin"):
        service.validateMutation(login.session_token, login.csrf_token, "https://evil.example")


@pytest.mark.parametrize("mutation", [
    lambda row: replace(row, revoked_at=NOW),
    lambda row: replace(row, expires_at=NOW),
    lambda row: replace(row, idle_expires_at=NOW),
    lambda row: replace(row, user_is_active=False),
])
def test_revoked_expired_idle_or_inactive_sessions_are_rejected(mutation):
    service, sessions, _ = setupService()
    login = service.login("demo", "correct-password", "https://demo.example")
    row = mutation(persistedRow(sessions.createWebSession.call_args.args[0]))
    sessions.findWebSession.return_value = row

    with pytest.raises(AuthenticationError, match="invalid or expired"):
        service.validateSession(login.session_token)

    sessions.touchWebSession.assert_not_called()


def test_logout_revokes_valid_session_and_seed_validates_credentials():
    service, sessions, passwords = setupService()
    login = service.login("demo", "correct-password", "https://demo.example")
    row = persistedRow(sessions.createWebSession.call_args.args[0])
    sessions.findWebSession.return_value = row
    sessions.touchWebSession.return_value = True

    service.logout(login.session_token, login.csrf_token, "https://demo.example")
    user_id = service.seedDemoUser(" Demo ", "long-password", " Demo User ", "https://images")

    sessions.revokeWebSession.assert_called_once_with(row.session_id, NOW)
    sessions.upsertDemoUser.assert_called_once_with(
        "demo", "Demo User", "https://images", "hash:long-password"
    )
    assert user_id is sessions.upsertDemoUser.return_value
    with pytest.raises(DomainValidationError):
        service.seedDemoUser("d", "short", "", "https://images")
    passwords.hashPassword.assert_any_call("long-password")
