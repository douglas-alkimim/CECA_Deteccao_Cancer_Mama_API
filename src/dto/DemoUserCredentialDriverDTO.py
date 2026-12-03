from dataclasses import dataclass


@dataclass(frozen=True)
class DemoUserCredentialDriverDTO:
    user_id: str
    user_name: str
    login: str
    password_hash: str
    is_active: bool

