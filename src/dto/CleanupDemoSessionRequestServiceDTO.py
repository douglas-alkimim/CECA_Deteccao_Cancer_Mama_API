from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True)
class CleanupDemoSessionRequestServiceDTO:
    session_id: UUID

    def __post_init__(self) -> None:
        if not isinstance(self.session_id, UUID):
            raise ValueError("Cleanup service session ID must be a UUID")
