from src.drivers.InterAuthDriver import InterAuthDriver
from src.drivers.InterHistopathologyReportDriver import InterHistopathologyReportDriver
from src.dto.AuthContextDTO import AuthContextDTO
from src.errors.AuthenticationError import AuthenticationError


class ImpleDevAuthDriver(InterAuthDriver):
    def __init__(
        self,
        report_driver: InterHistopathologyReportDriver,
        dev_token: str,
        dev_owner_id: str,
    ) -> None:
        self._report_driver = report_driver
        self._dev_token = dev_token
        self._dev_owner_id = dev_owner_id

    def _normalizeToken(self, token: str) -> str:
        normalized = token.strip()
        if normalized.lower().startswith("bearer "):
            normalized = normalized[7:].strip()
        return normalized

    def validateBearerToken(self, token: str) -> AuthContextDTO:
        token = self._normalizeToken(token)
        if not token:
            raise AuthenticationError("unauthorized", "Authentication required")
        if token == self._dev_token:
            return AuthContextDTO(
                owner_id=self._dev_owner_id,
                user_name="dev-user",
                token_id=None,
                roles=["user"],
            )

        user = self._report_driver.findUserByToken(token)
        if user is None or not user.is_active:
            raise AuthenticationError("unauthorized", "Invalid token")

        return AuthContextDTO(
            owner_id=user.user_id,
            user_name=user.user_name,
            token_id=None,
            roles=["user"],
        )
