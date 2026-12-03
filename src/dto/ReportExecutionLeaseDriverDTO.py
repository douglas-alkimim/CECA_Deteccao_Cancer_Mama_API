from dataclasses import dataclass
from datetime import datetime
from uuid import UUID


@dataclass(frozen=True)
class ReportExecutionLeaseDriverDTO:
    laudo_id: UUID
    attempt_id: UUID
    attempt_count: int
    lease_expires_at: datetime
    worker_id: str

    def __post_init__(self) -> None:
        if self.attempt_count <= 0 or self.lease_expires_at.utcoffset() is None:
            raise ValueError("Lease requires positive attempt and timezone-aware expiry")
