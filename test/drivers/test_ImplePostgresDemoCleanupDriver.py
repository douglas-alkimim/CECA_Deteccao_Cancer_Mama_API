"""Cleanup behavior on an explicitly opted-in disposable PostgreSQL 16 database."""

from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import subprocess
import sys
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url

from src.drivers.ImplePostgresDemoCleanupDriver import ImplePostgresDemoCleanupDriver
from src.dto.CleanupDemoSessionDriverDTO import CleanupDemoSessionDriverDTO


URL = os.environ.get("TEST_DEMO_CLEANUP_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="explicit disposable demo-cleanup PostgreSQL URL required")


@pytest.fixture(scope="module")
def database():
    url = make_url(URL)
    assert url.get_backend_name() == "postgresql"
    assert url.host in {"127.0.0.1", "localhost", "::1"}
    assert url.database == "demo_cleanup_test_disposable" and not url.query
    admin = create_engine(url)
    schema = "demo_cleanup_" + uuid4().hex
    with admin.begin() as connection:
        assert int(connection.exec_driver_sql("SHOW server_version_num").scalar_one()) // 10000 == 16
        assert not inspect(connection).get_table_names(schema="public")
        connection.exec_driver_sql(f'CREATE SCHEMA "{schema}"')
    scoped = url.update_query_dict({"options": "-csearch_path=" + schema})
    environment = os.environ.copy()
    environment["DATABASE_URL"] = url.render_as_string(hide_password=False)
    environment["PGOPTIONS"] = "-csearch_path=" + schema
    try:
        subprocess.run(
            [sys.executable, "-m", "alembic", "-c", "infra/db/alembic.ini", "upgrade", "head"],
            cwd=Path(__file__).resolve().parents[2], env=environment,
            capture_output=True, check=True,
        )
        engine = create_engine(scoped)
        try:
            yield engine, scoped.render_as_string(hide_password=False)
        finally:
            engine.dispose()
    finally:
        with admin.begin() as connection:
            connection.exec_driver_sql(f'DROP SCHEMA "{schema}" CASCADE')
        admin.dispose()


@pytest.fixture
def repository(database):
    engine, url = database
    with engine.begin() as connection:
        for table in (
            "inference_results", "report_attempts", "histopathology_reports",
            "web_sessions", "audit_logs", "app_tokens", "app_users",
        ):
            connection.execute(text("DELETE FROM " + table))
    driver = ImplePostgresDemoCleanupDriver(url)
    try:
        yield driver, engine
    finally:
        driver.close()


def createUser(connection, *, is_demo=True):
    user_id = uuid4()
    connection.execute(text("""INSERT INTO app_users
        (id, name, image_base_url, login, password_hash, is_demo, is_active)
        VALUES (:id, 'Synthetic', 'https://images.invalid', :login, 'hash', :is_demo, true)
    """), {"id": user_id, "login": "user-" + user_id.hex, "is_demo": is_demo})
    return user_id


def createSession(connection, user_id, created_at, *, revoked=False):
    session_id = uuid4()
    connection.execute(text("""INSERT INTO web_sessions
        (id, user_id, token_hash, csrf_hash, created_at, last_seen_at,
         idle_expires_at, expires_at, revoked_at)
        VALUES (:id, :user_id, :token_hash, :csrf_hash, :created_at, :created_at,
                :idle_expires_at, :expires_at, :revoked_at)
    """), {
        "id": session_id, "user_id": user_id,
        "token_hash": uuid4().hex + uuid4().hex,
        "csrf_hash": uuid4().hex + uuid4().hex,
        "created_at": created_at,
        "idle_expires_at": created_at + timedelta(hours=4),
        "expires_at": created_at + timedelta(hours=8),
        "revoked_at": created_at + timedelta(minutes=1) if revoked else None,
    })
    return session_id


def createReport(connection, user_id, created_at, *, session_id=None,
                 image_source="uploaded_image", status="finish", active_lease=False,
                 technical=False):
    report_id = uuid4()
    attempt_id = uuid4() if active_lease or technical else None
    connection.execute(text("""INSERT INTO histopathology_reports
        (id, owner_id, image_id, image_source, web_session_id, status, payload,
         model_versions, current_attempt_id, attempt_count, lease_expires_at,
         created_at, updated_at, finished_at)
        VALUES (:id, :owner_id, :image_id, :image_source, :web_session_id, :status,
                CAST(:payload AS jsonb), '{}'::jsonb, :attempt_id, :attempt_count,
                :lease_expires_at, :created_at, :created_at, :finished_at)
    """), {
        "id": report_id, "owner_id": str(user_id),
        "image_id": 7 if image_source == "remote_image_id" else None,
        "image_source": image_source, "web_session_id": session_id, "status": status,
        "payload": '{"input_image_base64":"c3ludGhldGlj"}',
        "attempt_id": attempt_id if active_lease else None,
        "attempt_count": 1 if attempt_id else 0,
        "lease_expires_at": created_at + timedelta(hours=3) if active_lease else None,
        "created_at": created_at,
        "finished_at": created_at if status.startswith("err_") or status == "finish" else None,
    })
    if attempt_id is not None:
        connection.execute(text("""INSERT INTO report_attempts
            (id, report_id, attempt_number, worker_id, started_at, finished_at, outcome)
            VALUES (:id, :report_id, 1, 'synthetic-worker', :created_at,
                    :finished_at, :outcome)
        """), {
            "id": attempt_id, "report_id": report_id, "created_at": created_at,
            "finished_at": created_at if technical else None,
            "outcome": "success" if technical else None,
        })
    if technical:
        connection.execute(text("""INSERT INTO inference_results
            (id, report_id, model_version, classification, confidence,
             conclusion_attempt_id, metadata)
            VALUES (:id, :report_id, 'synthetic-v1', 'synthetic', 1.0,
                    :attempt_id, '{}'::jsonb)
        """), {"id": uuid4(), "report_id": report_id, "attempt_id": attempt_id})
    return report_id


def test_cleanup_deletes_only_old_linked_terminal_reports_and_is_idempotent(repository):
    driver, engine = repository
    now = datetime.now(timezone.utc)
    with engine.begin() as connection:
        user_id = createUser(connection)
        old_session = createSession(connection, user_id, now - timedelta(hours=2), revoked=True)
        current_session = createSession(connection, user_id, now)
        deleted = createReport(
            connection, user_id, now - timedelta(hours=1),
            session_id=old_session, technical=True,
        )
        deferred = createReport(
            connection, user_id, now - timedelta(minutes=50), session_id=old_session,
            status="running_inference", active_lease=True,
        )
        current = createReport(connection, user_id, now, session_id=current_session)
        bearer = createReport(connection, user_id, now - timedelta(hours=1), session_id=None)
        remote = createReport(
            connection, user_id, now - timedelta(hours=1), session_id=old_session,
            image_source="remote_image_id",
        )

    first = driver.cleanupDemoSession(CleanupDemoSessionDriverDTO(current_session))
    assert (first.status, first.deleted_reports, first.deferred_reports,
            first.retained_ambiguous_reports) == ("deferred", 1, 1, 1)
    with engine.begin() as connection:
        remaining = set(connection.execute(text(
            "SELECT id FROM histopathology_reports"
        )).scalars())
        assert deleted not in remaining
        assert {deferred, current, bearer, remote} <= remaining
        assert connection.execute(text(
            "SELECT count(*) FROM inference_results WHERE report_id=:id"
        ), {"id": deleted}).scalar_one() == 0
        connection.execute(text("""UPDATE histopathology_reports
            SET status='finish', current_attempt_id=NULL, lease_expires_at=NULL,
                finished_at=clock_timestamp()
            WHERE id=:id
        """), {"id": deferred})

    second = driver.cleanupDemoSession(CleanupDemoSessionDriverDTO(current_session))
    third = driver.cleanupDemoSession(CleanupDemoSessionDriverDTO(current_session))
    assert (second.status, second.deleted_reports, second.deferred_reports) == (
        "completed", 1, 0
    )
    assert third.status == "completed" and third.already_completed is True
    with engine.connect() as connection:
        remaining = set(connection.execute(text(
            "SELECT id FROM histopathology_reports"
        )).scalars())
        assert deferred not in remaining
        assert {current, bearer, remote} <= remaining
        assert connection.execute(text("""SELECT count(*) FROM audit_logs
            WHERE action='demo.cleanup.completed' AND target_id=:session_id
        """), {"session_id": str(current_session)}).scalar_one() == 1


def test_revoked_or_non_demo_session_never_authorizes_cleanup(repository):
    driver, engine = repository
    now = datetime.now(timezone.utc)
    with engine.begin() as connection:
        user_id = createUser(connection, is_demo=False)
        old_session = createSession(connection, user_id, now - timedelta(hours=2), revoked=True)
        current_session = createSession(connection, user_id, now)
        report_id = createReport(
            connection, user_id, now - timedelta(hours=1), session_id=old_session
        )
    result = driver.cleanupDemoSession(CleanupDemoSessionDriverDTO(current_session))
    assert result.status == "not_applicable"
    with engine.connect() as connection:
        assert connection.execute(text(
            "SELECT count(*) FROM histopathology_reports WHERE id=:id"
        ), {"id": report_id}).scalar_one() == 1


def test_failure_between_dependency_deletes_rolls_back_everything(repository):
    driver, engine = repository
    now = datetime.now(timezone.utc)
    with engine.begin() as connection:
        user_id = createUser(connection)
        old_session = createSession(connection, user_id, now - timedelta(hours=2), revoked=True)
        current_session = createSession(connection, user_id, now)
        report_id = createReport(
            connection, user_id, now - timedelta(hours=1),
            session_id=old_session, technical=True,
        )
        connection.exec_driver_sql("""CREATE FUNCTION fail_cleanup_attempt_delete()
            RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN RAISE EXCEPTION 'synthetic rollback'; END; $$""")
        connection.exec_driver_sql("""CREATE TRIGGER fail_cleanup_attempt_delete
            BEFORE DELETE ON report_attempts FOR EACH STATEMENT
            EXECUTE FUNCTION fail_cleanup_attempt_delete()""")
    try:
        with pytest.raises(Exception, match="synthetic rollback"):
            driver.cleanupDemoSession(CleanupDemoSessionDriverDTO(current_session))
        with engine.connect() as connection:
            assert connection.execute(text(
                "SELECT count(*) FROM histopathology_reports WHERE id=:id"
            ), {"id": report_id}).scalar_one() == 1
            assert connection.execute(text(
                "SELECT count(*) FROM report_attempts WHERE report_id=:id"
            ), {"id": report_id}).scalar_one() == 1
            assert connection.execute(text(
                "SELECT count(*) FROM inference_results WHERE report_id=:id"
            ), {"id": report_id}).scalar_one() == 1
    finally:
        with engine.begin() as connection:
            connection.exec_driver_sql(
                "DROP TRIGGER IF EXISTS fail_cleanup_attempt_delete ON report_attempts"
            )
            connection.exec_driver_sql("DROP FUNCTION IF EXISTS fail_cleanup_attempt_delete()")
