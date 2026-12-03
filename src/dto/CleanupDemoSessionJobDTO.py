from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True)
class CleanupDemoSessionJobDTO:
    session_id: str

    def __post_init__(self) -> None:
        if not isinstance(self.session_id, str):
            raise ValueError("Cleanup session ID must be a UUID string")
        try:
            parsed = UUID(self.session_id)
        except (TypeError, ValueError, AttributeError):
            raise ValueError("Cleanup session ID must be a UUID string") from None
        if str(parsed) != self.session_id:
            raise ValueError("Cleanup session ID must be a canonical UUID string")

    def toDict(self) -> dict:
        return {"session_id": self.session_id}

    @classmethod
    def fromDict(cls, data: dict) -> "CleanupDemoSessionJobDTO":
        if not isinstance(data, dict) or set(data) != {"session_id"}:
            raise ValueError("Cleanup payload must contain only session_id")
        return cls(session_id=data["session_id"])
