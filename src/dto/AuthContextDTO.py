from dataclasses import dataclass


@dataclass
class AuthContextDTO:
    owner_id: str
    user_name: str | None
    token_id: str | None
    roles: list[str]
    web_session_id: str | None = None

    def toDict(self) -> dict:
        return {
            "owner_id": self.owner_id,
            "user_name": self.user_name,
            "token_id": self.token_id,
            "roles": self.roles,
        }
