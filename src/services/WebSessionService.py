import hashlib
import hmac
import re
import secrets
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from src.drivers.InterPasswordHashDriver import InterPasswordHashDriver
from src.drivers.InterWebSessionDriver import InterWebSessionDriver
from src.dto.AuthContextDTO import AuthContextDTO
from src.dto.CreateWebSessionDriverDTO import CreateWebSessionDriverDTO
from src.dto.WebSessionServiceDTO import WebSessionServiceDTO
from src.errors.AuthenticationError import AuthenticationError
from src.errors.AuthorizationError import AuthorizationError
from src.errors.DomainValidationError import DomainValidationError


class WebSessionService:
    def __init__(
        self,
        session_driver: InterWebSessionDriver,
        password_driver: InterPasswordHashDriver,
        *,
        session_pepper: str,
        trusted_origins: tuple[str, ...],
        absolute_seconds: int = 28800,
        idle_seconds: int = 1800,
        clock=None,
        token_factory=None,
    ) -> None:
        if (not session_pepper or not trusted_origins or absolute_seconds <= 0
                or idle_seconds <= 0 or idle_seconds > absolute_seconds):
            raise ValueError("invalid_session_configuration")
        self._driver = session_driver
        self._password = password_driver
        self._pepper = session_pepper
        self._trusted_origins = frozenset(origin.rstrip("/") for origin in trusted_origins)
        self._absolute_seconds = absolute_seconds
        self._idle_seconds = idle_seconds
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        self._token_factory = token_factory or secrets.token_urlsafe
        self._dummy_hash = self._password.hashPassword("invalid-account-equalization-only")

    def _digest(self, purpose: str, value: str) -> str:
        return hashlib.sha256(f"{purpose}:{self._pepper}:{value}".encode("utf-8")).hexdigest()

    def _csrfToken(self, session_token: str) -> str:
        return hmac.new(self._pepper.encode("utf-8"),
                        f"csrf:{session_token}".encode("utf-8"), hashlib.sha256).hexdigest()

    def validateOrigin(self, origin: str | None) -> None:
        if not isinstance(origin, str) or origin.rstrip("/") not in self._trusted_origins:
            raise AuthorizationError("invalid_origin", "Origin is not trusted")

    def login(self, login: str, password: str, origin: str | None) -> WebSessionServiceDTO:
        self.validateOrigin(origin)
        normalized = login.strip().casefold() if isinstance(login, str) else ""
        if (not re.fullmatch(r"[a-z0-9._@-]{3,128}", normalized)
                or not isinstance(password, str) or not 1 <= len(password) <= 1024):
            raise AuthenticationError("invalid_credentials", "Invalid credentials")
        user = self._driver.findDemoUserByLogin(normalized)
        encoded = user.password_hash if user is not None else self._dummy_hash
        valid = self._password.verifyPassword(password, encoded)
        if user is None or not valid or not user.is_active:
            raise AuthenticationError("invalid_credentials", "Invalid credentials")
        if self._password.needsRehash(user.password_hash):
            self._driver.updateDemoPasswordHash(user.user_id, self._password.hashPassword(password))
        now = self._clock()
        token = self._token_factory(32)
        csrf = self._csrfToken(token)
        expires_at = now + timedelta(seconds=self._absolute_seconds)
        self._driver.revokeUserWebSessions(user.user_id, now)
        session_id = uuid4()
        self._driver.createWebSession(CreateWebSessionDriverDTO(
            session_id=session_id, user_id=user.user_id,
            token_hash=self._digest("session", token), csrf_hash=self._digest("csrf", csrf),
            created_at=now, last_seen_at=now,
            idle_expires_at=now + timedelta(seconds=self._idle_seconds), expires_at=expires_at,
        ))
        return WebSessionServiceDTO(
            auth=AuthContextDTO(user.user_id, user.user_name, None, ["user"], str(session_id)),
            csrf_token=csrf, session_token=token, expires_at=expires_at.isoformat(),
        )

    def validateSession(self, session_token: str | None, *, touch: bool = True) -> WebSessionServiceDTO:
        row, now = self._validateStoredSession(session_token)
        if touch:
            self._touch(row, now)
        return self._sessionResponse(row, session_token or "")

    def _validateStoredSession(self, session_token: str | None):
        if not isinstance(session_token, str) or not session_token:
            raise AuthenticationError("unauthorized", "Authentication required")
        row = self._driver.findWebSession(self._digest("session", session_token))
        now = self._clock()
        if (row is None or row.revoked_at is not None or not row.user_is_active
                or row.expires_at <= now or row.idle_expires_at <= now):
            if row is not None and row.revoked_at is None:
                self._driver.revokeWebSession(row.session_id, now)
            raise AuthenticationError("unauthorized", "Session is invalid or expired")
        return row, now

    def _touch(self, row, now: datetime) -> None:
        idle_expires = min(row.expires_at, now + timedelta(seconds=self._idle_seconds))
        if not self._driver.touchWebSession(row.session_id, now, idle_expires):
            raise AuthenticationError("unauthorized", "Session is invalid or expired")

    def _sessionResponse(self, row, session_token: str) -> WebSessionServiceDTO:
        return WebSessionServiceDTO(
            auth=AuthContextDTO(row.user_id, row.user_name, None, ["user"], str(row.session_id)),
            csrf_token=self._csrfToken(session_token), session_token=None,
            expires_at=row.expires_at.isoformat(),
        )

    def validateMutation(self, session_token: str | None, csrf_token: str | None,
                         origin: str | None) -> WebSessionServiceDTO:
        self.validateOrigin(origin)
        row, now = self._validateStoredSession(session_token)
        supplied = self._digest("csrf", csrf_token or "")
        if not hmac.compare_digest(supplied, row.csrf_hash):
            raise AuthorizationError("csrf_failed", "CSRF validation failed")
        self._touch(row, now)
        return self._sessionResponse(row, session_token or "")

    def logout(self, session_token: str | None, csrf_token: str | None, origin: str | None) -> None:
        result = self.validateMutation(session_token, csrf_token, origin)
        row = self._driver.findWebSession(self._digest("session", session_token or ""))
        if row is not None and row.user_id == result.auth.owner_id:
            self._driver.revokeWebSession(row.session_id, self._clock())

    def seedDemoUser(self, login: str, password: str, name: str, image_base_url: str) -> str:
        normalized = login.strip().casefold() if isinstance(login, str) else ""
        if (not re.fullmatch(r"[a-z0-9._@-]{3,128}", normalized)
                or not isinstance(password, str) or len(password) < 12
                or len(password) > 1024 or not isinstance(name, str) or not name.strip()):
            raise DomainValidationError("invalid_demo_credentials", "Invalid demo account configuration")
        return self._driver.upsertDemoUser(
            normalized, name.strip(), image_base_url, self._password.hashPassword(password)
        )

