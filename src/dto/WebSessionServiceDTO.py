from dataclasses import dataclass

from src.dto.AuthContextDTO import AuthContextDTO


@dataclass(frozen=True)
class WebSessionServiceDTO:
    auth: AuthContextDTO
    csrf_token: str
    session_token: str | None
    expires_at: str

