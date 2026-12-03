"""Repository behavior on PostgreSQL 16, in a unique disposable schema.

Only TEST_REPORT_EXECUTION_DATABASE_URL, loopback report_execution_test_disposable,
is accepted. Never falls back to application DATABASE_URL or shared databases.
"""
from dataclasses import replace
import hashlib
import os
from pathlib import Path
import subprocess
import sys
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url

from src.drivers.ImplePostgresHistopathologyReportDriver import ImplePostgresHistopathologyReportDriver
from src.dto.AcquireReportExecutionRepositoryDTO import AcquireReportExecutionRepositoryDTO
from src.dto.CompleteReportExecutionRepositoryDTO import CompleteReportExecutionRepositoryDTO
from src.dto.FindHistopathologyReportRepositoryDTO import FindHistopathologyReportRepositoryDTO
from src.dto.InsertHistopathologyReportRepositoryDTO import InsertHistopathologyReportRepositoryDTO
from src.dto.InsertInferenceResultRepositoryDTO import InsertInferenceResultRepositoryDTO
from src.dto.UpdateHistopathologyReportErrorRepositoryDTO import UpdateHistopathologyReportErrorRepositoryDTO
from src.dto.UpdateHistopathologyReportResultRepositoryDTO import UpdateHistopathologyReportResultRepositoryDTO
from src.dto.UpdateHistopathologyReportStatusRepositoryDTO import UpdateHistopathologyReportStatusRepositoryDTO


URL = os.environ.get("TEST_REPORT_EXECUTION_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="explicit disposable report execution PostgreSQL URL required")


@pytest.fixture(scope="module")
def database():
    url = make_url(URL)
    assert url.get_backend_name() == "postgresql"
    assert url.host in {"127.0.0.1", "localhost", "::1"}
    assert url.database == "report_execution_test_disposable" and not url.query
    admin = create_engine(url)
    schema = "report_execution_wave4a_" + uuid4().hex
    with admin.begin() as conn:
        assert int(conn.exec_driver_sql("SHOW server_version_num").scalar_one()) // 10000 == 16
        assert not inspect(conn).get_table_names(schema="public"), "public schema must be empty"
        conn.exec_driver_sql('CREATE SCHEMA "' + schema + '"')
    scoped = url.update_query_dict({"options": "-csearch_path=" + schema})
    environment = os.environ.copy()
    environment["DATABASE_URL"] = url.render_as_string(hide_password=False)
    environment["PGOPTIONS"] = "-csearch_path=" + schema
    try:
        subprocess.run([sys.executable, "-m", "alembic", "-c", "infra/db/alembic.ini", "upgrade", "head"],
            cwd=Path(__file__).resolve().parents[2], env=environment, capture_output=True, check=True)
        engine = create_engine(scoped)
        try:
            yield engine, scoped.render_as_string(hide_password=False)
        finally:
            engine.dispose()
    finally:
        with admin.begin() as conn:
            conn.exec_driver_sql('DROP SCHEMA "' + schema + '" CASCADE')
        admin.dispose()


@pytest.fixture
def repository(database):
    engine, url = database
    with engine.begin() as conn:
        for table in ("inference_results", "report_attempts", "histopathology_reports", "web_sessions", "audit_logs", "app_tokens", "app_users"):
            conn.execute(text("DELETE FROM " + table))
    driver = ImplePostgresHistopathologyReportDriver(url, "fixture-pepper")
    try:
        yield driver, engine
    finally:
        driver._engine.dispose()


def createReport(driver, *, snapshot=None):
    report_id = uuid4()
    driver.insertReport(InsertHistopathologyReportRepositoryDTO(
        report_id, "11111111-1111-4111-8111-111111111111", 1, "proc", {"original_request": True},
        {"synthetic": "private-context-sentinel"},
        {"pre_diagnosis_version": "v0", "llm_version": "v1"}, "default",
        image_source="remote_image_id", model_snapshot=snapshot,
        correlation_id="synthetic-correlation"))
    assert driver.confirmReportPublication(report_id)
    return report_id


def acquire(driver, report_id, **kwargs):
    return driver.acquireReport(AcquireReportExecutionRepositoryDTO(
        report_id, kwargs.get("worker", "synthetic-worker"), kwargs.get("lease", 60), kwargs.get("limit", 3)))


def read(driver, report_id):
    return driver.findReport(FindHistopathologyReportRepositoryDTO(report_id))


def advance(driver, report_id, attempt):
    for stage in ("running_inference", "generating_heatmap", "generating_report", "persisting_results"):
        assert driver.updateAttemptStatus(UpdateHistopathologyReportStatusRepositoryDTO(report_id, stage, attempt))


def completion(report_id, attempt, **kwargs):
    result = UpdateHistopathologyReportResultRepositoryDTO(
        report_id, "synthetic_a", .8, "aGVhdG1hcA==", "aW1hZ2U=", "Synthetic persisted report.", "finish",
        classification_label="Synthetic A", binary_classification="benigno",
        class_scores={"synthetic_a": .8, "synthetic_b": .2}, binary_scores={"benigno": .8, "maligno": .2},
        heatmap_features={"status": "available", "synthetic": True},
        report_generation={"provider_requested": "template", "provider_effective": "template", "fallback": False},
        attempt_id=attempt)
    result = replace(result, **kwargs)
    inference = InsertInferenceResultRepositoryDTO(uuid4(), report_id, "v0", result.classification,
        result.confidence, {"synthetic": True}, 12, attempt)
    return CompleteReportExecutionRepositoryDTO(attempt, result, inference)


def test_insert_reads_snapshot_and_nullable_legacy_fields(repository):
    driver, engine = repository
    report_id = createReport(driver)
    stored = read(driver, report_id)
    assert stored.model_snapshot is stored.class_scores is stored.report_generation is None
    assert stored.attempt_count == 0 and stored.attempt_id is None
    assert stored.correlation_id == "synthetic-correlation"
    with engine.connect() as conn:
        assert conn.execute(text("SELECT model_snapshot IS NULL FROM histopathology_reports WHERE id=:id"),
                            {"id": str(report_id)}).scalar_one()
    snapshot = {"pre_diagnosis_version": "v0", "classes": [{"id": "synthetic_a"}]}
    assert read(driver, createReport(driver, snapshot=snapshot)).model_snapshot == snapshot
    assert read(driver, uuid4()) is None


def test_uploaded_report_accepts_only_active_session_owned_by_report_owner(repository):
    driver, engine = repository
    user = driver.createAppUser("Cookie owner", "https://images.invalid")
    other = driver.createAppUser("Other owner", "https://images.invalid")
    session_id = uuid4()
    with engine.begin() as conn:
        conn.execute(text("""INSERT INTO web_sessions
            (id, user_id, token_hash, csrf_hash, created_at, last_seen_at,
             idle_expires_at, expires_at)
            VALUES (:id, :user_id, :token_hash, :csrf_hash, now(), now(),
                    now() + interval '30 minutes', now() + interval '8 hours')
        """), {
            "id": session_id, "user_id": user.id,
            "token_hash": "c" * 64, "csrf_hash": "d" * 64,
        })
    report_id = uuid4()
    driver.insertReport(InsertHistopathologyReportRepositoryDTO(
        report_id, user.id, None, "proc", {"input_image_base64": "eA=="}, None,
        {"pre_diagnosis_version": "v0", "llm_version": "v1"}, "default",
        image_source="uploaded_image", web_session_id=str(session_id),
    ))
    with engine.connect() as conn:
        assert conn.execute(text(
            "SELECT web_session_id FROM histopathology_reports WHERE id=:id"
        ), {"id": report_id}).scalar_one() == session_id

    with pytest.raises(ValueError, match="invalid_web_session_association"):
        driver.insertReport(InsertHistopathologyReportRepositoryDTO(
            uuid4(), other.id, None, "proc", {"input_image_base64": "eA=="}, None,
            {"pre_diagnosis_version": "v0", "llm_version": "v1"}, "default",
            image_source="uploaded_image", web_session_id=str(session_id),
        ))


def test_completed_result_roundtrips_canonical_images_and_all_new_fields(repository):
    driver, engine = repository
    snapshot = {"synthetic": True}
    report_id = createReport(driver, snapshot=snapshot)
    lease = acquire(driver, report_id).lease
    advance(driver, report_id, lease.attempt_id)
    dto = completion(report_id, lease.attempt_id, model_snapshot=snapshot)
    assert driver.completeReport(dto)
    stored = read(driver, report_id)
    for field in ("classification", "confidence", "classification_label", "binary_classification",
                  "class_scores", "binary_scores", "heatmap_features", "model_snapshot", "report_generation", "report", "heatmap_base64"):
        assert getattr(stored, field) == getattr(dto.result, field)
    assert stored.payload == {"original_request": True, "input_image_base64": "aW1hZ2U="}
    assert stored.status == "finish" and stored.finished_at == stored.updated_at
    assert stored.attempt_id is stored.lease_expires_at is stored.heartbeat_at is stored.next_retry_at is None
    with engine.connect() as conn:
        technical = conn.execute(text("SELECT * FROM inference_results WHERE report_id=:id"), {"id": str(report_id)}).mappings().one()
        assert technical["conclusion_attempt_id"] == lease.attempt_id
        assert technical["metadata"] == {"synthetic": True}
        assert technical["inference_duration_ms"] == 12


def test_legacy_finished_report_and_duplicate_technical_history_remain_readable(repository):
    driver, engine = repository
    report_id = createReport(driver)
    legacy = completion(report_id, uuid4()).result
    driver.updateResult(replace(legacy, attempt_id=None))
    for _ in range(2):
        driver.insertInferenceResult(InsertInferenceResultRepositoryDTO(
            uuid4(), report_id, "v0", "legacy-value", .6, {}, 1))
    before = read(driver, report_id)
    assert before.classification == legacy.classification
    assert before.classification_label is before.class_scores is before.model_snapshot is None
    assert before.payload["input_image_base64"] == legacy.input_image_base64
    assert acquire(driver, report_id).status == "terminal"
    driver.updateStatus(UpdateHistopathologyReportStatusRepositoryDTO(report_id, "proc"))
    driver.updateError(UpdateHistopathologyReportErrorRepositoryDTO(report_id, "err_internal", "bad", "bad"))
    assert read(driver, report_id) == before
    with engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM inference_results")).scalar_one() == 2
        assert conn.execute(text("SELECT count(*) FROM report_attempts")).scalar_one() == 0


def test_legacy_entrypoints_cannot_bypass_attempt_ownership(repository):
    driver, engine = repository
    report_id = createReport(driver)
    lease = acquire(driver, report_id).lease
    before = read(driver, report_id)
    dto = completion(report_id, lease.attempt_id)
    driver.updateResult(replace(dto.result, attempt_id=None))
    driver.updateStatus(UpdateHistopathologyReportStatusRepositoryDTO(report_id, "finish"))
    driver.updateError(UpdateHistopathologyReportErrorRepositoryDTO(report_id, "err_internal", "bad", "bad"))
    driver.insertInferenceResult(replace(dto.inference, attempt_id=None))
    assert read(driver, report_id) == before
    with engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM inference_results")).scalar_one() == 0
    with pytest.raises(ValueError, match="atomic completeReport"):
        driver.updateResult(dto.result)
    with pytest.raises(ValueError, match="atomic completeReport"):
        driver.insertInferenceResult(dto.inference)


def test_token_hash_issuance_lookup_revocation_and_user_deactivation_preserved(repository):
    driver, engine = repository
    user = driver.createAppUser("Synthetic User", "https://example.invalid")
    token = driver.createAppToken(user.id, "Synthetic label")
    assert driver.findUserByToken(token.token).user_id == user.id
    assert driver.findUserByToken("invalid") is None
    with engine.connect() as conn:
        stored_hash = conn.execute(text("SELECT token_hash FROM app_tokens WHERE id=:id"), {"id": token.id}).scalar_one()
    assert stored_hash == hashlib.sha256(("fixture-pepper:" + token.token).encode()).hexdigest()
    assert token.token not in repr(driver.listAppTokens())
    driver.revokeAppToken(token.id)
    assert driver.findUserByToken(token.token) is None
    token2 = driver.createAppToken(user.id, None)
    session_id = uuid4()
    with engine.begin() as conn:
        conn.execute(text("""INSERT INTO web_sessions
            (id, user_id, token_hash, csrf_hash, created_at, last_seen_at, idle_expires_at, expires_at)
            VALUES (:id, :user_id, :token_hash, :csrf_hash, now(), now(), now() + interval '30 minutes', now() + interval '8 hours')"""),
            {"id": session_id, "user_id": user.id, "token_hash": "a" * 64, "csrf_hash": "b" * 64})
    driver.deleteAppUser(user.id)
    assert driver.findUserByToken(token2.token) is None
    assert all(not item.is_active for item in driver.listAppTokens(user.id))
    assert driver.listAppUsers()[0].is_active is False
    assert driver.resolveUserImageBaseUrl(user.id) is None
    with engine.connect() as conn:
        assert conn.execute(text(
            "SELECT revoked_at IS NOT NULL FROM web_sessions WHERE id=:id"
        ), {"id": session_id}).scalar_one() is True
    with pytest.raises(ValueError, match="user_not_found"):
        driver.createAppToken(user.id, None)
