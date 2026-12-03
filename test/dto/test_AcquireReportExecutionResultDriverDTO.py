from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from src.dto.AcquireReportExecutionResultDriverDTO import AcquireReportExecutionResultDriverDTO
from src.dto.ReportExecutionLeaseDriverDTO import ReportExecutionLeaseDriverDTO


@pytest.fixture
def acquisition_fields():
    return {"laudo_id": uuid4(), "checked_at": datetime(2026, 10, 29, tzinfo=timezone.utc)}


def test_acquired_outcome_contains_only_matching_valid_lease(acquisition_fields):
    lease = ReportExecutionLeaseDriverDTO(acquisition_fields["laudo_id"], uuid4(), 2, acquisition_fields["checked_at"] + timedelta(seconds=60), "synthetic-worker")
    dto = AcquireReportExecutionResultDriverDTO(**acquisition_fields, status="acquired", lease=lease)
    assert dto.lease.attempt_count == 2
    assert dto.next_check_at is None and dto.terminal_status is None


@pytest.mark.parametrize("status", ["active", "waiting_retry"])
def test_deferred_outcome_has_future_check_without_lease_or_attempt(acquisition_fields, status):
    due = acquisition_fields["checked_at"] + timedelta(seconds=60)
    dto = AcquireReportExecutionResultDriverDTO(**acquisition_fields, status=status, next_check_at=due)
    out = asdict(dto)
    assert out["next_check_at"] == due and out["lease"] is None
    assert "attempt_count" not in out and "attempt_id" not in out


def test_exhaustion_reports_committed_safe_error_without_expired_lease(acquisition_fields):
    dto = AcquireReportExecutionResultDriverDTO(**acquisition_fields, status="attempts_exhausted", terminal_status="err_timeout", error_code="inference_timeout")
    assert dto.terminal_status == "err_timeout" and dto.lease is None
    assert dto.next_check_at is None
    assert not {"report", "classification", "patient_context", "payload", "image_path", "metadata"} & asdict(dto).keys()


def test_terminal_and_not_found_are_distinct_final_delivery_outcomes(acquisition_fields):
    terminal = AcquireReportExecutionResultDriverDTO(**acquisition_fields, status="terminal", terminal_status="finish")
    missing = AcquireReportExecutionResultDriverDTO(**acquisition_fields, status="not_found")
    assert terminal.status != missing.status and terminal.terminal_status == "finish"
    assert missing.terminal_status is None


def test_recovery_flag_cannot_be_attached_to_nonacquisition(acquisition_fields):
    with pytest.raises(ValueError, match="Lease recovery"):
        AcquireReportExecutionResultDriverDTO(**acquisition_fields, status="not_found", lease_recovered=True)


@pytest.mark.parametrize("status", ["active", "waiting_retry"])
@pytest.mark.parametrize("offset", [None, -1, 0])
def test_deferred_outcome_rejects_missing_or_nonfuture_check(acquisition_fields, status, offset):
    due = None if offset is None else acquisition_fields["checked_at"] + timedelta(seconds=offset)
    with pytest.raises(ValueError, match="future"):
        AcquireReportExecutionResultDriverDTO(**acquisition_fields, status=status, next_check_at=due)


@pytest.mark.parametrize("status", ["active", "waiting_retry", "terminal", "not_found", "attempts_exhausted"])
def test_nonacquired_outcome_cannot_grant_lease(acquisition_fields, status):
    lease = ReportExecutionLeaseDriverDTO(acquisition_fields["laudo_id"], uuid4(), 1, acquisition_fields["checked_at"] + timedelta(seconds=60), "synthetic-worker")
    with pytest.raises(ValueError, match="Only acquired"):
        AcquireReportExecutionResultDriverDTO(**acquisition_fields, status=status, lease=lease)


@pytest.mark.parametrize("changes", [
    {"status": "acquired"},
    {"status": "terminal"},
    {"status": "attempts_exhausted", "terminal_status": "finish"},
    {"status": "attempts_exhausted", "terminal_status": "err_internal"},
    {"status": "attempts_exhausted", "terminal_status": "err_internal", "error_code": "Traceback: SENTINEL"},
    {"status": "not_found", "error_code": "not_found"},
    {"status": "terminal", "terminal_status": "proc"},
])
def test_rejects_ambiguous_or_unsafe_outcome_shapes(acquisition_fields, changes):
    with pytest.raises(ValueError):
        AcquireReportExecutionResultDriverDTO(**acquisition_fields, **changes)


def test_outcome_rejects_naive_database_time_and_private_payload(acquisition_fields):
    with pytest.raises(ValueError, match="timezone-aware"):
        AcquireReportExecutionResultDriverDTO(laudo_id=acquisition_fields["laudo_id"], status="not_found", checked_at=datetime(2026, 10, 29))
    with pytest.raises(TypeError):
        AcquireReportExecutionResultDriverDTO(**acquisition_fields, status="not_found", metadata={"patient": "SENTINEL"})


def test_acquired_outcome_rejects_other_report_and_expired_lease(acquisition_fields):
    other = ReportExecutionLeaseDriverDTO(uuid4(), uuid4(), 1, acquisition_fields["checked_at"] + timedelta(seconds=60), "synthetic-worker")
    with pytest.raises(ValueError, match="matching"):
        AcquireReportExecutionResultDriverDTO(**acquisition_fields, status="acquired", lease=other)
    expired = ReportExecutionLeaseDriverDTO(acquisition_fields["laudo_id"], uuid4(), 1, acquisition_fields["checked_at"], "synthetic-worker")
    with pytest.raises(ValueError, match="expire after"):
        AcquireReportExecutionResultDriverDTO(**acquisition_fields, status="acquired", lease=expired)
