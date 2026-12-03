from src.drivers.InterAuthDriver import InterAuthDriver
from src.dto.AuthContextDTO import AuthContextDTO


class AuthenticateService:
    def __init__(self, driver: InterAuthDriver) -> None:
        self._driver = driver

    def validateBearerToken(self, token: str) -> AuthContextDTO:
        return self._driver.validateBearerToken(token)
