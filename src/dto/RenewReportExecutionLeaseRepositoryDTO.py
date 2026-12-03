from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True)
class RenewReportExecutionLeaseRepositoryDTO:
    laudo_id: UUID
    attempt_id: UUID
    lease_seconds: int

    def __post_init__(self) -> None:
        if self.lease_seconds <= 0:
            raise ValueError("Lease duration must be positive")
