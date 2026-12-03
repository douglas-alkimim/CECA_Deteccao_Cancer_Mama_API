from dataclasses import dataclass


@dataclass
class AppTokenIssuedDTO:
    id: str
    user_id: str
    token: str
    label: str | None
