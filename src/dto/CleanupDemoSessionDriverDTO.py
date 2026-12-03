from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True)
class CleanupDemoSessionDriverDTO:
    session_id: UUID

    def __post_init__(self) -> None:
        if not isinstance(self.session_id, UUID):
            raise ValueError("Cleanup driver session ID must be a UUID")
