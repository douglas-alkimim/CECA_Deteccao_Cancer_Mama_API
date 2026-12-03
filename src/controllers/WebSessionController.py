from src.services.WebSessionService import WebSessionService
from src.services.PublishDemoCleanupService import PublishDemoCleanupService


class WebSessionController:
    def __init__(self, service: WebSessionService,
                 cleanup_publisher: PublishDemoCleanupService | None = None) -> None:
        self._service = service
        self._cleanup_publisher = cleanup_publisher

    def login(self, login: str, password: str, origin: str | None):
        result = self._service.login(login, password, origin)
        session_id = result.auth.web_session_id
        if self._cleanup_publisher is not None and session_id is not None:
            self._cleanup_publisher.publishSession(session_id)
        return result

    def getSession(self, session_token: str | None):
        return self._service.validateSession(session_token)

    def authenticate(self, session_token: str | None):
        return self._service.validateSession(session_token).auth

    def authenticateMutation(self, session_token: str | None, csrf_token: str | None,
                             origin: str | None):
        return self._service.validateMutation(session_token, csrf_token, origin).auth

    def logout(self, session_token: str | None, csrf_token: str | None, origin: str | None) -> None:
        self._service.logout(session_token, csrf_token, origin)

