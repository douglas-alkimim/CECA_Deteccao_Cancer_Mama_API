from src.dto.AuthContextDTO import AuthContextDTO
from src.services.AuthenticateService import AuthenticateService


class AuthenticateController:
    def __init__(self, service: AuthenticateService) -> None:
        self._service = service

    def validateBearerToken(self, token: str) -> AuthContextDTO:
        return self._service.validateBearerToken(token)
