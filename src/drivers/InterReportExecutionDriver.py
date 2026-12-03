from abc import ABC, abstractmethod

from src.dto.AcquireReportExecutionRepositoryDTO import AcquireReportExecutionRepositoryDTO
from src.dto.AcquireReportExecutionResultDriverDTO import AcquireReportExecutionResultDriverDTO
from src.dto.CompleteReportExecutionRepositoryDTO import CompleteReportExecutionRepositoryDTO
from src.dto.RenewReportExecutionLeaseRepositoryDTO import RenewReportExecutionLeaseRepositoryDTO
from src.dto.RetryReportExecutionRepositoryDTO import RetryReportExecutionRepositoryDTO
from src.dto.UpdateHistopathologyReportErrorRepositoryDTO import UpdateHistopathologyReportErrorRepositoryDTO
from src.dto.UpdateHistopathologyReportStatusRepositoryDTO import UpdateHistopathologyReportStatusRepositoryDTO


class InterReportExecutionDriver(ABC):
    """Additive execution contract; legacy repositories remain instantiable.

    All mutations use database time. Stage/retry/fail/complete require a live
    matching attempt/lease; False means their CAS made no mutation. Acquisition
    explicitly distinguishes eligibility, deferral, terminality and exhaustion.
    Infrastructure failures raise; they must never be reported as a successful CAS.
    """

    @abstractmethod
    def acquireReport(self, dto: AcquireReportExecutionRepositoryDTO) -> AcquireReportExecutionResultDriverDTO:
        """Atomically inspect/claim using DB time and return one explicit outcome.

        acquired: increment persistent attempt_count once and return a new lease.
        active: a live lease takes precedence over exhaustion; never interrupt it.
        waiting_retry: persisted backoff is not yet due. For active/waiting_retry,
        return next_check_at from lease expiry/backoff and checked_at from the same
        DB observation. Do not increment attempt_count or perform inference.

        Neither active nor waiting_retry authorizes a definitive ACK. Caller must
        arrange durable scheduled redelivery/retry at or after next_check_at,
        including on duplicate deliveries, without consuming a new DB attempt.
        Do not ACK the sole recovery message before redelivery is secured. If
        scheduling fails, preserve/requeue delivery or raise, never report success.

        terminal/not_found: no claim or result mutation; caller can finish delivery.
        attempts_exhausted: only when no live lease remains and the attempt limit
        is reached (before considering a future retry backoff), atomically persist
        the safe terminal error, finished_at,
        release stale ownership and audit the expired/abandoned attempt plus
        terminal transition. Use the persisted safe cause to choose the official
        error status; absent such evidence use err_internal/attempts_exhausted.
        Return only after commit; no separate failReport with an expired lease is
        needed or permitted. Roll back entirely on failure. Repeated acquisition
        observes terminal, never duplicates the transition/audit or increments.

        No outcome contains medical data, image references, prompt or raw error.
        """
        ...

    @abstractmethod
    def renewReportLease(self, dto: RenewReportExecutionLeaseRepositoryDTO) -> bool: ...

    @abstractmethod
    def updateAttemptStatus(self, dto: UpdateHistopathologyReportStatusRepositoryDTO) -> bool:
        """Require non-null attempt_id; persist real stage before executing it."""
        ...

    @abstractmethod
    def retryReport(self, dto: RetryReportExecutionRepositoryDTO) -> bool:
        """Record safe retry, release lease, return to proc without finished_at."""
        ...

    @abstractmethod
    def failReport(self, dto: UpdateHistopathologyReportErrorRepositoryDTO) -> bool:
        """Require non-null attempt_id; atomically record terminal error and release."""
        ...

    @abstractmethod
    def completeReport(self, dto: CompleteReportExecutionRepositoryDTO) -> bool:
        """Write images, canonical result, technical row and finish in one transaction.

        Original image remains payload.input_image_base64, map remains
        heatmap_base64. Roll back all changes on failure; no duplicate completion.
        No remote fetch, inference or text generation occurs inside this transaction.
        """
        ...
