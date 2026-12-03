from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True)
class CleanupDemoSessionResponseServiceDTO:
    status: Literal["completed", "deferred", "not_applicable"]
    deleted_reports: int
    deferred_reports: int
    retained_ambiguous_reports: int
    already_completed: bool = False

    def __post_init__(self) -> None:
        if self.status not in {"completed", "deferred", "not_applicable"}:
            raise ValueError("Invalid cleanup status")
        counts = (self.deleted_reports, self.deferred_reports, self.retained_ambiguous_reports)
        if any(type(value) is not int or value < 0 for value in counts):
            raise ValueError("Cleanup counts must be non-negative integers")
        if type(self.already_completed) is not bool:
            raise ValueError("already_completed must be boolean")

    @property
    def shouldRetry(self) -> bool:
        return self.status == "deferred" and self.deferred_reports > 0
