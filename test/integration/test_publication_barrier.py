"""Ambiguous broker publication must never start an unconfirmed job."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from src.drivers.ImpleCeleryQueueDriver import ImpleCeleryQueueDriver
from src.dto.InsertHistopathologyReportRepositoryDTO import InsertHistopathologyReportRepositoryDTO
from src.dto.ProcessHistopathologyReportJobDTO import ProcessHistopathologyReportJobDTO
from src.services.ProcessHistopathologyReportService import ProcessHistopathologyReportService
from src.errors.InfrastructureError import InfrastructureError
from test.drivers.test_ImpleCeleryQueueDriver import broker
from test.drivers.test_ImplePostgresHistopathologyReportDriver import URL, database, repository, acquire, read
from test.services.test_CreateHistopathologyReportService import setupCreation


pytestmark = pytest.mark.skipif(not URL, reason="explicit disposable report execution PostgreSQL URL required")


def insertPending(driver):
    report_id = uuid4()
    driver.insertReport(InsertHistopathologyReportRepositoryDTO(
        report_id, str(uuid4()), 1, "proc", {}, None,
        {"pre_diagnosis_version": "v0", "llm_version": "v1"}, "default"))
    return report_id


def test_delivered_message_is_deferred_until_ambiguous_failure_is_recorded(repository, broker):
    driver, engine = repository
    app, client = broker
    report_id = insertPending(driver)
    job = ProcessHistopathologyReportJobDTO(str(report_id))
    queue_driver = ImpleCeleryQueueDriver(app)
    queue_driver.publishProcessReportJob(job)
    execution = ProcessHistopathologyReportService(driver, driver, queue_driver, worker_id="test-worker")
    with app.connection_for_read() as connection:
        with connection.SimpleQueue("histopathology") as queue:
            original = queue.get(block=True, timeout=3)
            outcome = execution.acquireJob(ProcessHistopathologyReportJobDTO.fromDict(original.payload[0][0]))
            assert outcome.status == "waiting_retry"
            assert read(driver, report_id).attempt_count == 0
            assert client.llen("histopathology") == 1
            original.ack()
            assert driver.failReportPublication(report_id)
            deferred = queue.get(block=True, timeout=3)
            outcome = execution.acquireJob(ProcessHistopathologyReportJobDTO.fromDict(deferred.payload[0][0]))
            assert outcome.status == "terminal" and outcome.error_code == "queue_publish_failed"
            deferred.ack()
    assert not driver.confirmReportPublication(report_id)
    with engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM report_attempts WHERE report_id=:id"),
                            {"id": str(report_id)}).scalar_one() == 0
        assert conn.execute(text("SELECT count(*) FROM inference_results WHERE report_id=:id"),
                            {"id": str(report_id)}).scalar_one() == 0


def test_publisher_error_after_real_delivery_cannot_race_acquisition(repository, broker):
    driver, engine = repository
    app, _ = broker
    service, dto, _, _, _, _ = setupCreation()
    queue_driver = ImpleCeleryQueueDriver(app)
    published, release = Event(), Event()
    sent = []

    class AmbiguousQueue:
        def publishProcessReportJob(self, job):
            queue_driver.publishProcessReportJob(job)
            sent.append(job)
            published.set()
            assert release.wait(timeout=10)
            raise RuntimeError("synthetic ambiguous broker failure")

        def scheduleProcessReportJob(self, job, delay):
            queue_driver.scheduleProcessReportJob(job, delay)

    service._report_driver = driver
    service._queue_driver = AmbiguousQueue()
    execution = ProcessHistopathologyReportService(driver, driver, queue_driver, worker_id="test-worker")
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(service.createReport, dto)
        try:
            assert published.wait(timeout=10)
            with engine.connect() as conn:
                assert conn.execute(text("SELECT count(*) FROM pg_stat_activity WHERE datname=current_database() "
                                         "AND state='idle in transaction'")).scalar_one() == 0
            with app.connection_for_read() as connection:
                with connection.SimpleQueue("histopathology") as queue:
                    original = queue.get(block=True, timeout=3)
                    outcome = execution.acquireJob(ProcessHistopathologyReportJobDTO.fromDict(original.payload[0][0]))
                    assert outcome.status == "waiting_retry"
                    original.ack()
            assert read(driver, UUID(sent[0].laudo_id)).attempt_count == 0
        finally:
            release.set()
        with pytest.raises(InfrastructureError) as failure:
            future.result(timeout=10)
        assert failure.value.code == "queue_publish_failed"
    final = read(driver, UUID(sent[0].laudo_id))
    assert final.status == "err_internal" and final.error_code == "queue_publish_failed" and final.attempt_count == 0


def test_confirmation_or_failure_wins_exactly_once(repository):
    driver, engine = repository
    report_id = insertPending(driver)
    barrier = Barrier(2)

    def change(operation):
        barrier.wait(timeout=5)
        return operation(report_id)

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(change, operation) for operation in
                   (driver.confirmReportPublication, driver.failReportPublication)]
        confirmed, failed = [future.result(timeout=10) for future in futures]
    assert confirmed != failed
    outcome = acquire(driver, report_id)
    if confirmed:
        assert outcome.status == "acquired"
    else:
        assert outcome.status == "terminal" and outcome.error_code == "queue_publish_failed"


def test_expired_publication_fails_atomically_and_rejects_late_confirmation(repository):
    driver, engine = repository
    report_id = insertPending(driver)
    with engine.begin() as conn:
        conn.execute(text("UPDATE histopathology_reports SET publication_deadline_at=clock_timestamp()-interval '1 second' WHERE id=:id"),
                     {"id": str(report_id)})
        conn.execute(text("""CREATE FUNCTION fail_publication_audit() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN IF NEW.action = 'laudo.failed' THEN RAISE EXCEPTION 'synthetic failure'; END IF;
            RETURN NEW; END; $$"""))
        conn.execute(text("CREATE TRIGGER fail_publication_audit BEFORE INSERT ON audit_logs "
                          "FOR EACH ROW EXECUTE FUNCTION fail_publication_audit()"))
    try:
        with pytest.raises(DBAPIError):
            acquire(driver, report_id)
        with engine.connect() as conn:
            row = conn.execute(text("SELECT status, publication_state, attempt_count FROM histopathology_reports WHERE id=:id"),
                               {"id": str(report_id)}).one()
            assert tuple(row) == ("proc", "pending", 0)
    finally:
        with engine.begin() as conn:
            conn.execute(text("DROP TRIGGER fail_publication_audit ON audit_logs"))
            conn.execute(text("DROP FUNCTION fail_publication_audit()"))
    outcome = acquire(driver, report_id)
    assert outcome.status == "terminal" and outcome.error_code == "queue_publish_failed"
    assert not driver.confirmReportPublication(report_id)
    assert read(driver, report_id).attempt_count == 0
