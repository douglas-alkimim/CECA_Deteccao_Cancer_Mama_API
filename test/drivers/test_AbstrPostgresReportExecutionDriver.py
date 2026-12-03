"""Execution contract against real isolated PostgreSQL 16."""
from dataclasses import replace
import json
from uuid import uuid4

import pytest
from sqlalchemy import text

from src.drivers.InterReportExecutionDriver import InterReportExecutionDriver
from src.drivers.AbstrPostgresReportExecutionDriver import AbstrPostgresReportExecutionDriver
from src.dto.RenewReportExecutionLeaseRepositoryDTO import RenewReportExecutionLeaseRepositoryDTO
from src.dto.RetryReportExecutionRepositoryDTO import RetryReportExecutionRepositoryDTO
from src.dto.UpdateHistopathologyReportErrorRepositoryDTO import UpdateHistopathologyReportErrorRepositoryDTO
from src.dto.UpdateHistopathologyReportStatusRepositoryDTO import UpdateHistopathologyReportStatusRepositoryDTO
from test.drivers.test_ImplePostgresHistopathologyReportDriver import (
    URL, database, repository, createReport, acquire, read, advance, completion,
)

pytestmark = pytest.mark.skipif(not URL, reason="explicit disposable report execution PostgreSQL URL required")


def test_creation_and_execution_audit_include_safe_persisted_context(repository):
    from src.dto.InsertHistopathologyReportRepositoryDTO import InsertHistopathologyReportRepositoryDTO
    driver, engine = repository
    report_id, correlation, worker = uuid4(), str(uuid4()), str(uuid4())
    snapshot = {"model_config_hash": "a" * 64, "classes": [{"description": "PRIVATE_SENTINEL"}],
                "textual_config": {"prompt_hash": "b" * 64, "config_hash": "c" * 64}}
    driver.insertReport(InsertHistopathologyReportRepositoryDTO(report_id,
        "11111111-1111-4111-8111-111111111111", 1, "proc", {"secret": "PRIVATE_SENTINEL"},
        {"secret": "PRIVATE_SENTINEL"}, {"pre_diagnosis_version": "v0", "llm_version": "v1"},
        "default", snapshot, correlation))
    assert driver.confirmReportPublication(report_id)
    lease = acquire(driver, report_id, worker=worker).lease
    with engine.connect() as conn:
        records = conn.execute(text("SELECT action, details FROM audit_logs WHERE target_id=:id ORDER BY created_at"),
                               {"id": str(report_id)}).mappings().all()
    created = next(row["details"] for row in records if row["action"] == "report.create")
    started = next(row["details"] for row in records if row["action"] == "laudo.processing_started")
    assert created["correlation_id"] == started["correlation_id"] == correlation
    assert created["model_config_hash"] == "a" * 64 and started["prompt_hash"] == "b" * 64
    assert started["attempt_id"] == str(lease.attempt_id) and started["worker_id"] == worker
    assert "PRIVATE_SENTINEL" not in json.dumps([dict(row) for row in records])


def expire(engine, report_id):
    with engine.begin() as conn:
        conn.execute(text("UPDATE histopathology_reports SET lease_expires_at=clock_timestamp()-interval '1 second' WHERE id=:id"),
                     {"id": str(report_id)})


def test_acquisition_outcomes_and_database_timestamps(repository):
    driver, engine = repository
    assert isinstance(driver, InterReportExecutionDriver)
    assert isinstance(driver, AbstrPostgresReportExecutionDriver)
    with pytest.raises(TypeError):
        AbstrPostgresReportExecutionDriver("postgresql://unused")
    assert acquire(driver, uuid4()).status == "not_found"
    report_id = createReport(driver)
    with engine.connect() as conn:
        before = conn.execute(text("SELECT clock_timestamp()")).scalar_one()
    claimed = acquire(driver, report_id, lease=60, limit=1)
    with engine.connect() as conn:
        after = conn.execute(text("SELECT clock_timestamp()")).scalar_one()
    assert before <= claimed.checked_at <= after
    assert (claimed.lease.lease_expires_at - claimed.checked_at).total_seconds() == 60
    stored = read(driver, report_id)
    assert stored.attempt_count == 1 and stored.attempt_id == claimed.lease.attempt_id
    assert stored.heartbeat_at == claimed.checked_at
    duplicate = acquire(driver, report_id, limit=1)
    assert duplicate.status == "active"  # live last attempt takes precedence over exhaustion
    assert duplicate.next_check_at == claimed.lease.lease_expires_at
    assert duplicate.checked_at < duplicate.next_check_at
    assert read(driver, report_id).attempt_count == 1


def test_renewal_does_not_shorten_lease_and_cannot_revive_expired_attempt(repository):
    driver, engine = repository
    report_id = createReport(driver)
    lease = acquire(driver, report_id).lease
    assert driver.renewReportLease(RenewReportExecutionLeaseRepositoryDTO(report_id, lease.attempt_id, 1))
    assert read(driver, report_id).lease_expires_at >= lease.lease_expires_at
    assert driver.renewReportLease(RenewReportExecutionLeaseRepositoryDTO(report_id, lease.attempt_id, 120))
    assert read(driver, report_id).lease_expires_at > lease.lease_expires_at
    expire(engine, report_id)
    before = read(driver, report_id)
    assert not driver.renewReportLease(RenewReportExecutionLeaseRepositoryDTO(report_id, lease.attempt_id, 120))
    assert read(driver, report_id) == before


def test_retry_preserves_counter_and_schedules_using_database_time(repository):
    driver, engine = repository
    report_id = createReport(driver)
    first = acquire(driver, report_id).lease
    assert driver.retryReport(RetryReportExecutionRepositoryDTO(report_id, first.attempt_id,
        "inference_timeout", "sensitive-message-must-not-be-persisted", 60))
    stored = read(driver, report_id)
    assert stored.status == "proc" and stored.attempt_count == 1
    assert stored.finished_at is stored.error_code is stored.error_message is stored.attempt_id is None
    assert (stored.next_retry_at - stored.updated_at).total_seconds() == 60
    waiting = acquire(driver, report_id)
    assert waiting.status == "waiting_retry" and waiting.next_check_at == stored.next_retry_at
    assert read(driver, report_id).attempt_count == 1
    with engine.begin() as conn:
        conn.execute(text("UPDATE histopathology_reports SET next_attempt_at=clock_timestamp()-interval '1 second' WHERE id=:id"),
                     {"id": str(report_id)})
    second_outcome = acquire(driver, report_id)
    assert second_outcome.lease_recovered is False
    second = second_outcome.lease
    assert second.attempt_count == 2 and second.attempt_id != first.attempt_id
    with engine.connect() as conn:
        attempts = conn.execute(text("SELECT * FROM report_attempts ORDER BY attempt_number")).mappings().all()
        assert attempts[0]["outcome"] == "retry" and attempts[0]["error_code"] == "inference_timeout"
        audit = json.dumps([dict(row) for row in conn.execute(text("SELECT action, details FROM audit_logs")).mappings()])
        assert "sensitive-message" not in audit and "private-context-sentinel" not in audit


def test_recovered_flag_is_set_only_for_expired_owned_lease(repository):
    driver, engine = repository
    report_id = createReport(driver)
    assert acquire(driver, report_id).lease_recovered is False
    expire(engine, report_id)
    outcome = acquire(driver, report_id)
    assert outcome.status == "acquired" and outcome.lease_recovered is True


@pytest.mark.parametrize(("code", "expected"), [
    ("inference_timeout", "err_timeout"), ("image_not_found", "err_image"),
    ("model_snapshot_mismatch", "err_model"), ("database_unavailable", "err_internal"),
])
def test_exhaustion_precedes_future_backoff_and_is_audited_once(repository, code, expected):
    driver, engine = repository
    report_id = createReport(driver)
    lease = acquire(driver, report_id, limit=1).lease
    assert driver.retryReport(RetryReportExecutionRepositoryDTO(report_id, lease.attempt_id, code, "Synthetic error", 3600))
    outcome = acquire(driver, report_id, limit=1)
    assert outcome.status == "attempts_exhausted" and outcome.terminal_status == expected
    assert outcome.error_code == code
    stored = read(driver, report_id)
    assert stored.status == expected and stored.finished_at is not None
    assert stored.attempt_id is stored.lease_expires_at is stored.next_retry_at is None
    assert acquire(driver, report_id, limit=1).status == "terminal"
    assert read(driver, report_id) == stored
    with engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM audit_logs WHERE action='laudo.failed'")).scalar_one() == 1
        assert conn.execute(text("SELECT count(*) FROM audit_logs WHERE action='worker.attempts_exhausted'")).scalar_one() == 1
        assert conn.execute(text("SELECT count(*) FROM report_attempts")).scalar_one() == 1


def test_crash_on_last_attempt_exhausts_without_new_acquisition(repository):
    driver, engine = repository
    report_id = createReport(driver)
    acquire(driver, report_id, limit=1)
    expire(engine, report_id)
    outcome = acquire(driver, report_id, limit=1)
    assert outcome.status == "attempts_exhausted"
    assert outcome.error_code == "attempts_exhausted" and outcome.terminal_status == "err_internal"
    with engine.connect() as conn:
        attempt = conn.execute(text("SELECT * FROM report_attempts")).mappings().one()
        assert attempt["outcome"] == "attempts_exhausted" and attempt["finished_at"] is not None


@pytest.mark.parametrize("reclaim", [False, True])
def test_expired_or_replaced_attempt_cannot_perform_any_mutation(repository, reclaim):
    driver, engine = repository
    report_id = createReport(driver)
    lease = acquire(driver, report_id).lease
    advance(driver, report_id, lease.attempt_id)
    expire(engine, report_id)
    if reclaim:
        second = acquire(driver, report_id).lease
        assert second.attempt_count == 2 and second.attempt_id != lease.attempt_id
    before = read(driver, report_id)
    assert not driver.renewReportLease(RenewReportExecutionLeaseRepositoryDTO(report_id, lease.attempt_id, 60))
    assert not driver.updateAttemptStatus(UpdateHistopathologyReportStatusRepositoryDTO(report_id, "running_inference", lease.attempt_id))
    assert not driver.retryReport(RetryReportExecutionRepositoryDTO(report_id, lease.attempt_id, "timeout", "Synthetic", 0))
    assert not driver.failReport(UpdateHistopathologyReportErrorRepositoryDTO(report_id, "err_model", "invalid_model", "Synthetic", lease.attempt_id))
    assert not driver.completeReport(completion(report_id, lease.attempt_id))
    assert read(driver, report_id) == before
    if reclaim:
        with engine.connect() as conn:
            assert conn.execute(text("SELECT outcome FROM report_attempts WHERE id=:id"),
                                {"id": str(lease.attempt_id)}).scalar_one() == "lease_expired"


@pytest.mark.parametrize("status", ["err_image", "err_timeout", "err_model", "err_internal"])
def test_terminal_failure_is_atomic_and_cannot_be_reopened(repository, status):
    driver, engine = repository
    report_id = createReport(driver)
    lease = acquire(driver, report_id).lease
    dto = UpdateHistopathologyReportErrorRepositoryDTO(report_id, status, "safe_error", "RAW_SECRET_ERROR", lease.attempt_id)
    assert driver.failReport(dto)
    stored = read(driver, report_id)
    assert stored.status == status and stored.finished_at is not None
    assert stored.attempt_id is stored.lease_expires_at is None
    assert "RAW_SECRET_ERROR" not in stored.error_message
    assert not driver.failReport(dto)
    assert acquire(driver, report_id).status == "terminal"
    assert read(driver, report_id) == stored
    with engine.connect() as conn:
        assert conn.execute(text("SELECT outcome FROM report_attempts")).scalar_one() == status
        assert conn.execute(text("SELECT count(*) FROM audit_logs WHERE action='laudo.failed'")).scalar_one() == 1


def test_stages_require_owner_and_forward_order_and_no_duplicate_audits(repository):
    driver, engine = repository
    report_id = createReport(driver)
    lease = acquire(driver, report_id).lease
    assert not driver.updateAttemptStatus(UpdateHistopathologyReportStatusRepositoryDTO(report_id, "running_inference"))
    assert not driver.updateAttemptStatus(UpdateHistopathologyReportStatusRepositoryDTO(report_id, "generating_report", lease.attempt_id))
    assert not driver.completeReport(completion(report_id, lease.attempt_id))
    advance(driver, report_id, lease.attempt_id)
    assert not driver.updateAttemptStatus(UpdateHistopathologyReportStatusRepositoryDTO(report_id, "running_inference", lease.attempt_id))
    assert driver.updateAttemptStatus(UpdateHistopathologyReportStatusRepositoryDTO(report_id, "persisting_results", lease.attempt_id))
    with pytest.raises(ValueError):
        driver.updateAttemptStatus(UpdateHistopathologyReportStatusRepositoryDTO(report_id, "finish", lease.attempt_id))
    with engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM audit_logs WHERE action='laudo.stage_changed'")).scalar_one() == 4


def test_completion_preserves_snapshot_and_null_optional_data(repository):
    driver, engine = repository
    snapshot = {"synthetic_snapshot": True}
    report_id = createReport(driver, snapshot=snapshot)
    lease = acquire(driver, report_id).lease
    advance(driver, report_id, lease.attempt_id)
    with pytest.raises(ValueError, match="model_snapshot_mismatch"):
        driver.completeReport(completion(report_id, lease.attempt_id, model_snapshot={"changed": True}))
    assert read(driver, report_id).status == "persisting_results"
    dto = completion(report_id, lease.attempt_id, model_snapshot=None,
        heatmap_base64=None, class_scores=None, binary_scores=None, heatmap_features=None, report_generation=None)
    assert driver.completeReport(dto)
    stored = read(driver, report_id)
    assert stored.model_snapshot == snapshot
    assert stored.heatmap_base64 is stored.class_scores is stored.report_generation is None
    with engine.connect() as conn:
        assert conn.execute(text("SELECT class_scores IS NULL AND report_generation IS NULL FROM histopathology_reports")).scalar_one()


@pytest.mark.parametrize("field", ["confidence", "class_scores", "heatmap_features"])
def test_nonfinite_completion_does_not_write_partial_data(repository, field):
    driver, engine = repository
    report_id = createReport(driver)
    lease = acquire(driver, report_id).lease
    advance(driver, report_id, lease.attempt_id)
    value = float("nan") if field == "confidence" else {"synthetic": float("inf")}
    with pytest.raises(ValueError):
        driver.completeReport(completion(report_id, lease.attempt_id, **{field: value}))
    assert read(driver, report_id).status == "persisting_results"
    with engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM inference_results")).scalar_one() == 0
