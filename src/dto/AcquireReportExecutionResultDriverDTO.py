from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from uuid import UUID
import re

from src.dto.ReportExecutionLeaseDriverDTO import ReportExecutionLeaseDriverDTO


@dataclass(frozen=True)
class AcquireReportExecutionResultDriverDTO:
    """Atomic acquisition outcome, containing coordination data only.

    checked_at and next_check_at use the database clock. A deferred outcome is
    never a definitive ACK: arrange durable redelivery at/after next_check_at.
    attempts_exhausted means terminal state and safe audit are already committed.
    """

    laudo_id: UUID
    status: Literal["acquired", "active", "waiting_retry", "terminal", "not_found", "attempts_exhausted"]
    checked_at: datetime
    lease: ReportExecutionLeaseDriverDTO | None = None
    next_check_at: datetime | None = None
    terminal_status: Literal["finish", "err_internal", "err_model", "err_timeout", "err_image"] | None = None
    error_code: str | None = None
    lease_recovered: bool = False

    def __post_init__(self) -> None:
        if self.status not in {"acquired", "active", "waiting_retry", "terminal", "not_found", "attempts_exhausted"}:
            raise ValueError("Unknown acquisition outcome")
        if type(self.lease_recovered) is not bool or (self.lease_recovered and self.status != "acquired"):
            raise ValueError("Lease recovery can only accompany an acquisition")
        if not isinstance(self.checked_at, datetime) or self.checked_at.utcoffset() is None:
            raise ValueError("Acquisition check requires timezone-aware database time")
        if self.status == "acquired":
            if not isinstance(self.lease, ReportExecutionLeaseDriverDTO) or self.lease.laudo_id != self.laudo_id:
                raise ValueError("Acquired outcome requires the matching report lease")
            if self.lease.lease_expires_at <= self.checked_at:
                raise ValueError("Acquired lease must expire after acquisition check")
        elif self.lease is not None:
            raise ValueError("Only acquired outcome may contain a lease")
        if self.status in {"active", "waiting_retry"}:
            if not isinstance(self.next_check_at, datetime) or self.next_check_at.utcoffset() is None or self.next_check_at <= self.checked_at:
                raise ValueError("Deferred outcome requires a future timezone-aware next check")
        elif self.next_check_at is not None:
            raise ValueError("Only deferred outcome may contain a next check")
        if self.status in {"terminal", "attempts_exhausted"}:
            if self.terminal_status not in {"finish", "err_internal", "err_model", "err_timeout", "err_image"}:
                raise ValueError("Terminal outcome requires an official terminal status")
        elif self.terminal_status is not None or self.error_code is not None:
            raise ValueError("Only terminal outcome may contain terminal error data")
        if self.error_code is not None and re.fullmatch(r"[a-z][a-z0-9_]{0,127}", self.error_code) is None:
            raise ValueError("Acquisition error code must be safe")
        if self.status == "attempts_exhausted" and (self.terminal_status == "finish" or self.error_code is None):
            raise ValueError("Exhausted outcome requires a committed terminal error")
        if self.terminal_status == "finish" and self.error_code is not None:
            raise ValueError("Finished outcome cannot contain an error code")
