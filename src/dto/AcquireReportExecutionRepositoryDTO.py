from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True)
class AcquireReportExecutionRepositoryDTO:
    """Database clock decides eligibility/expiry; worker does not supply a timestamp."""

    laudo_id: UUID
    worker_id: str
    lease_seconds: int
    max_attempts: int = 3

    def __post_init__(self) -> None:
        if not self.worker_id.strip() or self.lease_seconds <= 0 or self.max_attempts <= 0:
            raise ValueError("Worker, positive lease and attempt limit are required")
