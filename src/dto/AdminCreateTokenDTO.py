from dataclasses import dataclass


@dataclass
class AdminCreateTokenDTO:
    user_id: str
    label: str | None = None
