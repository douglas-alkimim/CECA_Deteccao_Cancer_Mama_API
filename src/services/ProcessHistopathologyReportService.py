"""Atomic execution ownership and recovery operations; workflow is in the controller."""
import math
import re
import threading
from contextlib import contextmanager
from uuid import UUID

from src.drivers.InterHistopathologyReportDriver import InterHistopathologyReportDriver
from src.drivers.InterQueueDriver import InterQueueDriver
from src.drivers.InterReportExecutionDriver import InterReportExecutionDriver
from src.drivers.InterTelemetryDriver import InterTelemetryDriver
from src.dto.AcquireReportExecutionRepositoryDTO import AcquireReportExecutionRepositoryDTO
from src.dto.AcquireReportExecutionResultDriverDTO import AcquireReportExecutionResultDriverDTO
from src.dto.FindHistopathologyReportRepositoryDTO import FindHistopathologyReportRepositoryDTO
from src.dto.HistopathologyReportRepositoryResultDTO import HistopathologyReportRepositoryResultDTO
from src.dto.ProcessHistopathologyReportJobDTO import ProcessHistopathologyReportJobDTO
from src.dto.ReportExecutionLeaseDriverDTO import ReportExecutionLeaseDriverDTO
from src.dto.TraceContextDTO import TraceContextDTO
from src.dto.RenewReportExecutionLeaseRepositoryDTO import RenewReportExecutionLeaseRepositoryDTO
from src.dto.RetryReportExecutionRepositoryDTO import RetryReportExecutionRepositoryDTO
from src.dto.UpdateHistopathologyReportErrorRepositoryDTO import UpdateHistopathologyReportErrorRepositoryDTO
from src.dto.UpdateHistopathologyReportStatusRepositoryDTO import UpdateHistopathologyReportStatusRepositoryDTO
from src.dto.TelemetryEventDriverDTO import TelemetryEventDriverDTO
from src.dto.TelemetryMetricDriverDTO import TelemetryMetricDriverDTO
from src.errors.DomainValidationError import DomainValidationError
from src.errors.InfrastructureError import InfrastructureError


class ProcessHistopathologyReportService:
    def __init__(
        self, report_driver: InterHistopathologyReportDriver,
        execution_driver: InterReportExecutionDriver, queue_driver: InterQueueDriver,
        *, worker_id: str, lease_seconds: int = 600, max_attempts: int = 3,
        retry_base_seconds: int = 30, retry_max_seconds: int = 300,
        telemetry_driver: InterTelemetryDriver | None = None, telemetry_versions=("v0", "v1", "v2"),
    ) -> None:
        if (not isinstance(worker_id, str) or not worker_id.strip()
                or any(type(value) is not int or value <= 0 for value in
                       (lease_seconds, max_attempts, retry_base_seconds, retry_max_seconds))
                or retry_max_seconds < retry_base_seconds):
            raise ValueError("Invalid execution configuration")
        self._report_driver = report_driver
        self._execution_driver = execution_driver
        self._queue_driver = queue_driver
        self._worker_id = worker_id
        self._lease_seconds = lease_seconds
        self._max_attempts = max_attempts
        self._retry_base_seconds = retry_base_seconds
        self._retry_max_seconds = retry_max_seconds
        self._telemetry_driver = telemetry_driver
        self._telemetry_versions = frozenset(telemetry_versions)

    def _observe(self, event, report_id, *, lease=None, status=None, error_code=None, metric=None):
        if self._telemetry_driver is None:
            return
        try:
            fields = {}
            for key, value in (("laudo_id", report_id), ("worker_id", self._worker_id),
                               ("attempt_id", lease.attempt_id if lease else None)):
                try:
                    if value is not None and str(UUID(str(value))) == str(value):
                        fields[key] = str(value)
                except (ValueError, TypeError, AttributeError):
                    pass
            if lease is not None:
                fields["attempt_count"] = lease.attempt_count
            if status is not None:
                fields["status"] = status
            if error_code is not None:
                fields["error_code"] = error_code if error_code in {
                    "model_snapshot_mismatch", "inference_timeout", "image_not_found", "invalid_image", "image_source_unavailable"
                } else "internal_error"
            # Read only internally persisted coordination data, never copy payload.
            try:
                row = self._report_driver.findReport(FindHistopathologyReportRepositoryDTO(report_id))
                if row is not None:
                    correlation = row.correlation_id
                    if correlation is not None and str(UUID(str(correlation))) == str(correlation):
                        fields["correlation_id"] = str(correlation)
                    for key, source in (("model_version", "pre_diagnosis_version"), ("llm_version", "llm_version")):
                        version = (row.model_versions or {}).get(source)
                        if version in self._telemetry_versions:
                            fields[key] = version
            except Exception:
                pass
            try:
                self._telemetry_driver.recordEvent(TelemetryEventDriverDTO(event, **fields))
            except Exception:
                pass
            if metric is not None:
                self._telemetry_driver.observeMetric(TelemetryMetricDriverDTO(name=metric, value=1.0))
        except Exception:
            pass

    def acquireJob(self, dto: ProcessHistopathologyReportJobDTO) -> AcquireReportExecutionResultDriverDTO:
        outcome = self._execution_driver.acquireReport(AcquireReportExecutionRepositoryDTO(
            laudo_id=UUID(dto.laudo_id), worker_id=self._worker_id,
            lease_seconds=self._lease_seconds, max_attempts=self._max_attempts,
        ))
        if outcome.status in {"active", "waiting_retry"}:
            delay = max(1, math.ceil((outcome.next_check_at - outcome.checked_at).total_seconds()))
            self._scheduleDelivery(dto, delay)
        if outcome.status in {"active", "terminal"}:
            self._observe("worker.duplicate", UUID(dto.laudo_id), metric="duplicate_jobs_total")
        elif outcome.status == "attempts_exhausted":
            self._observe("laudo.failed", UUID(dto.laudo_id), status=outcome.terminal_status,
                          error_code=outcome.error_code, metric="reports_failed_total")
        elif outcome.status == "acquired" and getattr(outcome, "lease_recovered", False) is True:
            self._observe("worker.lease_recovered", UUID(dto.laudo_id), lease=outcome.lease,
                          metric="lease_recoveries_total")
        return outcome

    def getReport(self, lease: ReportExecutionLeaseDriverDTO) -> HistopathologyReportRepositoryResultDTO:
        row = self._report_driver.findReport(FindHistopathologyReportRepositoryDTO(lease.laudo_id))
        if row is None or row.attempt_id != lease.attempt_id:
            raise InfrastructureError("execution_lease_lost", "Execution ownership changed")
        return row

    def getTraceContext(self, dto: ProcessHistopathologyReportJobDTO) -> TraceContextDTO | None:
        """Read only the internal trace parent; never obtain it from the job body."""
        row = self._report_driver.findReport(FindHistopathologyReportRepositoryDTO(UUID(dto.laudo_id)))
        payload = getattr(row, "payload", None)
        if not isinstance(payload, dict):
            payload = {}
        context = payload.get("_trace_context")
        if not isinstance(context, dict) or set(context) != {"trace_id", "span_id"}:
            return None
        trace_id, span_id = context["trace_id"], context["span_id"]
        if (not isinstance(trace_id, str) or not isinstance(span_id, str)
                or not re.fullmatch(r"[0-9a-f]{32}", trace_id)
                or not re.fullmatch(r"[0-9a-f]{16}", span_id)):
            return None
        return TraceContextDTO(trace_id, span_id)

    def changeStage(self, lease: ReportExecutionLeaseDriverDTO, status: str) -> None:
        if not self._execution_driver.updateAttemptStatus(UpdateHistopathologyReportStatusRepositoryDTO(
            laudo_id=lease.laudo_id, status=status, attempt_id=lease.attempt_id,
        )):
            raise InfrastructureError("execution_lease_lost", "Execution ownership changed")

    @contextmanager
    def keepLease(self, lease: ReportExecutionLeaseDriverDTO):
        """Renew ownership while bounded work runs outside DB transactions."""
        stopped = threading.Event()
        lost = threading.Event()

        def heartbeat():
            while not stopped.wait(self._lease_seconds / 3):
                try:
                    renewed = self._execution_driver.renewReportLease(RenewReportExecutionLeaseRepositoryDTO(
                        laudo_id=lease.laudo_id, attempt_id=lease.attempt_id,
                        lease_seconds=self._lease_seconds,
                    ))
                except Exception:
                    renewed = False
                if not renewed:
                    lost.set()
                    return

        thread = threading.Thread(target=heartbeat, daemon=True, name="report-lease-heartbeat")
        thread.start()
        try:
            yield
            if lost.is_set():
                raise InfrastructureError("execution_lease_lost", "Execution ownership changed")
        finally:
            stopped.set()
            thread.join(timeout=1)

    def handleFailure(self, lease: ReportExecutionLeaseDriverDTO, error: Exception) -> None:
        """Persist a safe cause and secure redelivery before permitting an ACK."""
        known_code = error.code if isinstance(error, (DomainValidationError, InfrastructureError)) else None
        if known_code == "execution_lease_lost":
            self._scheduleDelivery(ProcessHistopathologyReportJobDTO(str(lease.laudo_id)), 1)
            return
        if isinstance(error, DomainValidationError) and known_code in {"image_not_found", "image_invalid", "invalid_image"}:
            status, code, message = "err_image", known_code, "Image is missing or invalid"
            permanent = True
        elif isinstance(error, DomainValidationError):
            status, code, message = "err_model", "model_snapshot_mismatch", "Requested model configuration is unavailable"
            permanent = True
        elif isinstance(error, TimeoutError) or known_code == "inference_timeout":
            status, code, message = "err_timeout", "inference_timeout", "Processing timed out"
            permanent = False
        else:
            status, code, message = "err_internal", "processing_failed", "Processing failed"
            permanent = False
        if permanent or lease.attempt_count >= self._max_attempts:
            committed = self._execution_driver.failReport(UpdateHistopathologyReportErrorRepositoryDTO(
                laudo_id=lease.laudo_id, status=status, error_code=code,
                error_message=message, attempt_id=lease.attempt_id,
            ))
            if committed:
                self._observe("laudo.failed", lease.laudo_id, lease=lease, status=status,
                              error_code=code, metric="reports_failed_total")
                if status == "err_model":
                    self._observe("snapshot.mismatch", lease.laudo_id, lease=lease,
                                  error_code="model_snapshot_mismatch", metric="snapshot_mismatches_total")
                return
            delay = 1
        else:
            delay = min(self._retry_max_seconds, self._retry_base_seconds * 2 ** (lease.attempt_count - 1))
            committed = self._execution_driver.retryReport(RetryReportExecutionRepositoryDTO(
                laudo_id=lease.laudo_id, attempt_id=lease.attempt_id, error_code=code,
                error_message=message, retry_delay_seconds=delay,
            ))
            if not committed:
                delay = 1
            else:
                self._observe("worker.retry", lease.laudo_id, lease=lease, status="proc",
                              error_code=code, metric="queue_job_retries_total")
        self._scheduleDelivery(ProcessHistopathologyReportJobDTO(str(lease.laudo_id)), delay)

    def _scheduleDelivery(self, dto: ProcessHistopathologyReportJobDTO, delay: int) -> None:
        try:
            self._queue_driver.scheduleProcessReportJob(dto, delay)
        except Exception:
            raise InfrastructureError("queue_publish_failed", "Failed to schedule job delivery") from None
