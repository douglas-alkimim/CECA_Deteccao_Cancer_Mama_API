from dataclasses import dataclass


@dataclass
class AppTokenDTO:
    id: str
    user_id: str
    label: str | None
    is_active: bool
