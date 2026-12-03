from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock

import pytest

from src.dto.AcquireReportExecutionResultDriverDTO import AcquireReportExecutionResultDriverDTO
from src.dto.ProcessHistopathologyReportJobDTO import ProcessHistopathologyReportJobDTO
from src.errors.DomainValidationError import DomainValidationError
from src.errors.InfrastructureError import InfrastructureError
from src.services.ProcessHistopathologyReportService import ProcessHistopathologyReportService
from test.services.processing_fixtures import leaseFor, reportRow


def setupExecution(**kwargs):
    repository, execution, queue = (MagicMock() for _ in range(3))
    service = ProcessHistopathologyReportService(repository, execution, queue, worker_id="synthetic-worker", **kwargs)
    row = reportRow()
    repository.findReport.return_value = row
    return service, repository, execution, queue, leaseFor(row)


@pytest.mark.parametrize("state", ["active", "waiting_retry"])
def test_deferred_delivery_is_secured_before_return_and_uses_database_clock(state):
    service, repository, execution, queue, lease = setupExecution()
    checked = datetime(2020, 1, 1, tzinfo=timezone.utc)
    outcome = AcquireReportExecutionResultDriverDTO(lease.laudo_id, state, checked,
        next_check_at=checked + timedelta(seconds=4.01))
    execution.acquireReport.return_value = outcome
    job = ProcessHistopathologyReportJobDTO(str(lease.laudo_id))
    assert service.acquireJob(job) is outcome
    queue.scheduleProcessReportJob.assert_called_once_with(job, 5)
    repository.findReport.assert_not_called()
    execution.retryReport.assert_not_called()


def test_deferred_publish_failure_preserves_delivery_by_raising():
    service, _, execution, queue, lease = setupExecution()
    now = datetime.now(timezone.utc)
    execution.acquireReport.return_value = AcquireReportExecutionResultDriverDTO(
        lease.laudo_id, "active", now, next_check_at=now + timedelta(seconds=60))
    queue.scheduleProcessReportJob.side_effect = RuntimeError("PRIVATE_BROKER")
    with pytest.raises(InfrastructureError, match="Failed to schedule job delivery"):
        service.acquireJob(ProcessHistopathologyReportJobDTO(str(lease.laudo_id)))


@pytest.mark.parametrize("attempt,expected_delay", [(1, 30), (2, 60), (8, 300)])
def test_retry_persists_before_publication_and_backoff_is_bounded(attempt, expected_delay):
    service, _, execution, queue, lease = setupExecution(max_attempts=10)
    from dataclasses import replace
    lease = replace(lease, attempt_count=attempt)
    events = []
    execution.retryReport.side_effect = lambda data: events.append(("retry", data)) or True
    queue.scheduleProcessReportJob.side_effect = lambda job, delay: events.append(("publish", (job, delay)))
    service.handleFailure(lease, RuntimeError("PRIVATE_SQL"))
    assert [event[0] for event in events] == ["retry", "publish"]
    assert events[0][1].attempt_id == lease.attempt_id
    assert events[0][1].retry_delay_seconds == events[1][1][1] == expected_delay
    assert events[1][1][0].toDict() == {"laudo_id": str(lease.laudo_id)}
    assert "PRIVATE_SQL" not in events[0][1].error_message


def test_retry_publish_failure_after_release_raises_for_transport_recovery():
    service, _, execution, queue, lease = setupExecution()
    queue.scheduleProcessReportJob.side_effect = ConnectionError("secret")
    with pytest.raises(InfrastructureError):
        service.handleFailure(lease, TimeoutError("private"))
    execution.retryReport.assert_called_once()
    assert execution.retryReport.call_args.args[0].error_code == "inference_timeout"


@pytest.mark.parametrize("error,status", [
    (DomainValidationError("image_not_found", "private"), "err_image"),
    (DomainValidationError("image_invalid", "private"), "err_image"),
    (DomainValidationError("model_snapshot_mismatch", "private"), "err_model"),
    (TimeoutError("private"), "err_timeout"),
    (RuntimeError("private"), "err_internal"),
])
def test_permanent_or_exhausted_errors_are_terminal_and_safe(error, status):
    service, _, execution, queue, lease = setupExecution(max_attempts=1)
    service.handleFailure(lease, error)
    failed = execution.failReport.call_args.args[0]
    assert failed.status == status and failed.attempt_id == lease.attempt_id
    assert "private" not in failed.error_message
    execution.retryReport.assert_not_called()
    queue.scheduleProcessReportJob.assert_not_called()


@pytest.mark.parametrize("operation", ["retryReport", "failReport"])
def test_cas_rejection_secures_redelivery_without_overwriting_new_attempt(operation):
    service, _, execution, queue, lease = setupExecution(max_attempts=1 if operation == "failReport" else 3)
    getattr(execution, operation).return_value = False
    service.handleFailure(lease, RuntimeError())
    queue.scheduleProcessReportJob.assert_called_once_with(ProcessHistopathologyReportJobDTO(str(lease.laudo_id)), 1)


def test_lost_lease_does_not_attempt_retry_or_terminal_mutation():
    service, _, execution, queue, lease = setupExecution()
    service.handleFailure(lease, InfrastructureError("execution_lease_lost", "safe"))
    execution.retryReport.assert_not_called()
    execution.failReport.assert_not_called()
    queue.scheduleProcessReportJob.assert_called_once()


def test_status_cas_loss_aborts_work():
    service, _, execution, _, lease = setupExecution()
    execution.updateAttemptStatus.return_value = False
    with pytest.raises(InfrastructureError) as failure:
        service.changeStage(lease, "generating_heatmap")
    assert failure.value.code == "execution_lease_lost"


def test_heartbeat_renews_matching_attempt_and_stops():
    import threading
    service, _, execution, _, lease = setupExecution(lease_seconds=1)
    renewed = threading.Event()
    execution.renewReportLease.side_effect = lambda data: renewed.set() or True
    with service.keepLease(lease):
        assert renewed.wait(2)
    assert execution.renewReportLease.call_args.args[0].attempt_id == lease.attempt_id
    calls = execution.renewReportLease.call_count
    assert not any(t.name == "report-lease-heartbeat" and t.is_alive() for t in threading.enumerate())
    assert execution.renewReportLease.call_count == calls


def test_failed_heartbeat_is_reported():
    import threading
    service, _, execution, _, lease = setupExecution(lease_seconds=1)
    attempted = threading.Event()
    execution.renewReportLease.side_effect = lambda data: attempted.set() or False
    with pytest.raises(InfrastructureError):
        with service.keepLease(lease):
            assert attempted.wait(2)


@pytest.mark.parametrize("config", [{"lease_seconds": 0}, {"max_attempts": True}, {"retry_base_seconds": -1}, {"retry_max_seconds": 1}])
def test_invalid_execution_configuration_rejected(config):
    with pytest.raises(ValueError):
        setupExecution(**config)


@pytest.mark.parametrize("cas", [False, True])
def test_retry_telemetry_requires_committed_retry_and_does_not_copy_exception(cas):
    import io
    from src.drivers.ImpleJsonTelemetryDriver import ImpleJsonTelemetryDriver
    stream = io.StringIO()
    collector = ImpleJsonTelemetryDriver(stream)
    service, repository, execution, queue, lease = setupExecution(telemetry_driver=collector)
    execution.retryReport.return_value = cas
    service.handleFailure(lease, RuntimeError("PRIVATE_EXCEPTION_TEXT"))
    assert ('"event":"worker.retry"' in stream.getvalue()) is cas
    assert ('"name":"queue_job_retries_total"' in stream.getvalue()) is cas
    assert "PRIVATE" not in stream.getvalue()
    queue.scheduleProcessReportJob.assert_called_once()


def test_duplicate_telemetry_is_emitted_after_durable_scheduling_and_collector_cannot_drop_delivery():
    collector = MagicMock()
    service, repository, execution, queue, lease = setupExecution(telemetry_driver=collector)
    now = datetime.now(timezone.utc)
    execution.acquireReport.return_value = AcquireReportExecutionResultDriverDTO(
        lease.laudo_id, "active", now, next_check_at=now + timedelta(seconds=2))
    order = []
    queue.scheduleProcessReportJob.side_effect = lambda *args: order.append("durable")
    collector.recordEvent.side_effect = lambda dto: order.append(dto.event)
    service.acquireJob(ProcessHistopathologyReportJobDTO(str(lease.laudo_id)))
    assert order == ["durable", "worker.duplicate"]
    collector.recordEvent.side_effect = RuntimeError("PRIVATE_COLLECTOR")
    collector.observeMetric.side_effect = RuntimeError("PRIVATE_COLLECTOR")
    assert service.acquireJob(ProcessHistopathologyReportJobDTO(str(lease.laudo_id))).status == "active"


@pytest.mark.parametrize("committed", [False, True])
def test_failed_report_telemetry_requires_successful_terminal_cas(committed):
    collector = MagicMock()
    service, repository, execution, queue, lease = setupExecution(max_attempts=1, telemetry_driver=collector)
    execution.failReport.return_value = committed
    service.handleFailure(lease, TimeoutError("PRIVATE_TIMEOUT"))
    assert collector.recordEvent.call_count == (1 if committed else 0)
    if committed:
        event = collector.recordEvent.call_args.args[0]
        assert event.event == "laudo.failed" and event.status == "err_timeout" and event.error_code == "inference_timeout"


@pytest.mark.parametrize("recovered", [False, True])
def test_lease_recovery_requires_authoritative_acquisition_fact(recovered):
    from types import SimpleNamespace
    collector = MagicMock()
    service, repository, execution, queue, lease = setupExecution(telemetry_driver=collector)
    lease = leaseFor(reportRow(), attempt_count=2)
    execution.acquireReport.return_value = SimpleNamespace(status="acquired", lease=lease, lease_recovered=recovered)
    service.acquireJob(ProcessHistopathologyReportJobDTO(str(lease.laudo_id)))
    assert collector.recordEvent.call_count == (1 if recovered else 0)
    if recovered:
        assert collector.recordEvent.call_args.args[0].event == "worker.lease_recovered"
