"""PostgreSQL concurrency, injected transactional failure and lock-wait expiry."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event

import pytest
from sqlalchemy import event, text
from sqlalchemy.exc import DBAPIError

from src.dto.RenewReportExecutionLeaseRepositoryDTO import RenewReportExecutionLeaseRepositoryDTO
from test.drivers.test_ImplePostgresHistopathologyReportDriver import (
    URL, database, repository, createReport, acquire, read, advance, completion,
)
from test.drivers.test_AbstrPostgresReportExecutionDriver import expire

pytestmark = pytest.mark.skipif(not URL, reason="explicit disposable report execution PostgreSQL URL required")


def test_two_concurrent_acquisitions_have_only_one_owner(repository):
    driver, engine = repository
    report_id = createReport(driver)
    barrier = Barrier(2)

    def claim(worker):
        barrier.wait(timeout=5)
        return acquire(driver, report_id, worker=worker)

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(claim, ["synthetic-worker-a", "synthetic-worker-b"]))
    assert sorted(item.status for item in outcomes) == ["acquired", "active"]
    lease = next(item.lease for item in outcomes if item.status == "acquired")
    assert read(driver, report_id).attempt_id == lease.attempt_id
    with engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM report_attempts")).scalar_one() == 1


def test_two_concurrent_completions_write_one_consistent_conclusion(repository):
    driver, engine = repository
    report_id = createReport(driver)
    lease = acquire(driver, report_id).lease
    advance(driver, report_id, lease.attempt_id)
    barrier = Barrier(2)

    def finish(label):
        barrier.wait(timeout=5)
        return driver.completeReport(completion(report_id, lease.attempt_id, report=label))

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(finish, ["Synthetic A", "Synthetic B"])) == [False, True]
    stored = read(driver, report_id)
    assert stored.status == "finish" and stored.report in {"Synthetic A", "Synthetic B"}
    with engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM inference_results")).scalar_one() == 1
        assert conn.execute(text("SELECT count(*) FROM audit_logs WHERE action='laudo.finished'")).scalar_one() == 1
        assert conn.execute(text("SELECT outcome FROM report_attempts")).scalar_one() == "finish"


@pytest.mark.parametrize("failure_point", ["inference_results", "audit_logs"])
def test_completion_failure_rolls_back_report_technical_attempt_and_audit(repository, failure_point):
    driver, engine = repository
    report_id = createReport(driver)
    lease = acquire(driver, report_id).lease
    advance(driver, report_id, lease.attempt_id)
    before = read(driver, report_id)
    with engine.begin() as conn:
        conn.execute(text("""CREATE FUNCTION synthetic_completion_failure() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN RAISE EXCEPTION 'synthetic injected failure'; END; $$"""))
        conn.execute(text("CREATE TRIGGER synthetic_failure BEFORE INSERT ON " + failure_point +
                          " FOR EACH ROW EXECUTE FUNCTION synthetic_completion_failure()"))
    try:
        with pytest.raises(DBAPIError):
            driver.completeReport(completion(report_id, lease.attempt_id))
        assert read(driver, report_id) == before
        with engine.connect() as conn:
            assert conn.execute(text("SELECT count(*) FROM inference_results")).scalar_one() == 0
            assert conn.execute(text("SELECT outcome FROM report_attempts")).scalar_one() is None
            assert conn.execute(text("SELECT count(*) FROM audit_logs WHERE action='laudo.finished'")).scalar_one() == 0
    finally:
        with engine.begin() as conn:
            conn.execute(text("DROP TRIGGER synthetic_failure ON " + failure_point))
            conn.execute(text("DROP FUNCTION synthetic_completion_failure()"))
    assert driver.completeReport(completion(report_id, lease.attempt_id))


def test_exhaustion_failure_rolls_back_terminal_and_abandoned_attempt(repository):
    driver, engine = repository
    report_id = createReport(driver)
    lease = acquire(driver, report_id, limit=1).lease
    expire(engine, report_id)
    before = read(driver, report_id)
    with engine.begin() as conn:
        conn.execute(text("""CREATE FUNCTION synthetic_exhaustion_failure() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN IF NEW.action = 'laudo.failed' THEN RAISE EXCEPTION 'synthetic failure'; END IF;
            RETURN NEW; END; $$"""))
        conn.execute(text("CREATE TRIGGER synthetic_failure BEFORE INSERT ON audit_logs FOR EACH ROW EXECUTE FUNCTION synthetic_exhaustion_failure()"))
    try:
        with pytest.raises(DBAPIError):
            acquire(driver, report_id, limit=1)
        assert read(driver, report_id) == before
        with engine.connect() as conn:
            assert conn.execute(text("SELECT outcome FROM report_attempts WHERE id=:id"), {"id": str(lease.attempt_id)}).scalar_one() is None
            assert conn.execute(text("SELECT count(*) FROM audit_logs WHERE action='worker.attempts_exhausted'")).scalar_one() == 0
    finally:
        with engine.begin() as conn:
            conn.execute(text("DROP TRIGGER synthetic_failure ON audit_logs"))
            conn.execute(text("DROP FUNCTION synthetic_exhaustion_failure()"))
    assert acquire(driver, report_id, limit=1).status == "attempts_exhausted"


@pytest.mark.parametrize("operation", ["renew", "complete", "acquire"])
def test_database_clock_is_checked_after_waiting_for_row_lock(repository, operation):
    driver, engine = repository
    report_id = createReport(driver)
    lease = acquire(driver, report_id, lease=60).lease
    advance(driver, report_id, lease.attempt_id)
    about_to_lock = Event()

    def observe(conn, cursor, statement, parameters, context, executemany):
        if "FOR UPDATE" in statement:
            about_to_lock.set()

    def blockedOperation():
        if operation == "renew":
            return driver.renewReportLease(RenewReportExecutionLeaseRepositoryDTO(report_id, lease.attempt_id, 60))
        if operation == "complete":
            return driver.completeReport(completion(report_id, lease.attempt_id))
        return acquire(driver, report_id)

    event.listen(driver._engine, "before_cursor_execute", observe)
    try:
        with ThreadPoolExecutor(max_workers=1) as pool:
            with engine.begin() as conn:
                conn.execute(text("UPDATE histopathology_reports SET lease_expires_at=clock_timestamp()+interval '1 second' WHERE id=:id"),
                             {"id": str(report_id)})
                future = pool.submit(blockedOperation)
                assert about_to_lock.wait(timeout=5)
                conn.execute(text("SELECT pg_sleep(1.2)"))
                released_at = conn.execute(text("SELECT clock_timestamp()")).scalar_one()
            result = future.result(timeout=5)
        if operation == "acquire":
            assert result.status == "acquired" and result.lease.attempt_count == 2
            assert result.checked_at >= released_at
            assert (result.lease.lease_expires_at - result.checked_at).total_seconds() == 60
        else:
            assert result is False
            assert read(driver, report_id).status == "persisting_results"
    finally:
        event.remove(driver._engine, "before_cursor_execute", observe)
