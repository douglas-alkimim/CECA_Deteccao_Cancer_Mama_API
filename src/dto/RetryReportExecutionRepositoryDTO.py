from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True)
class RetryReportExecutionRepositoryDTO:
    """Release current attempt to proc; database computes next_retry_at."""

    laudo_id: UUID
    attempt_id: UUID
    error_code: str
    error_message: str
    retry_delay_seconds: int

    def __post_init__(self) -> None:
        if self.retry_delay_seconds < 0:
            raise ValueError("Retry delay must be nonnegative")
