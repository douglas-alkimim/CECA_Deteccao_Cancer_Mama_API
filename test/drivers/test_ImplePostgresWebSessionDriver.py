"""Web-session repository behavior on an explicit disposable PostgreSQL 16 database."""
from datetime import datetime, timedelta, timezone
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import subprocess
import sys
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url

from src.drivers.ImplePostgresWebSessionDriver import ImplePostgresWebSessionDriver
from src.dto.CreateWebSessionDriverDTO import CreateWebSessionDriverDTO


URL = os.environ.get("TEST_WEB_SESSION_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="explicit disposable web-session PostgreSQL URL required")


@pytest.fixture(scope="module")
def database():
    url = make_url(URL)
    assert url.get_backend_name() == "postgresql"
    assert url.host in {"127.0.0.1", "localhost", "::1"}
    assert url.database == "web_session_test_disposable" and not url.query
    admin = create_engine(url)
    schema = "web_session_" + uuid4().hex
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
        yield create_engine(scoped), scoped.render_as_string(hide_password=False)
    finally:
        with admin.begin() as connection:
            connection.exec_driver_sql(f'DROP SCHEMA "{schema}" CASCADE')
        admin.dispose()


def test_demo_upsert_lookup_session_touch_and_revocation(database):
    engine, url = database
    driver = ImplePostgresWebSessionDriver(url)
    now = datetime.now(timezone.utc)
    try:
        user_id = driver.upsertDemoUser("demo", "Demo", "https://images", "hash-one")
        same_id = driver.upsertDemoUser("DEMO", "Updated", "https://new-images", "hash-two")
        user = driver.findDemoUserByLogin("DeMo")
        assert same_id == user_id
        assert (user.user_name, user.password_hash, user.is_active) == ("Updated", "hash-two", True)

        identifier = uuid4()
        driver.createWebSession(CreateWebSessionDriverDTO(
            identifier, user_id, "t" * 64, "c" * 64, now, now,
            now + timedelta(minutes=30), now + timedelta(hours=8),
        ))
        stored = driver.findWebSession("t" * 64)
        assert stored.session_id == identifier
        assert stored.user_id == user_id
        assert driver.touchWebSession(
            identifier, now + timedelta(minutes=1), now + timedelta(minutes=31)
        ) is True
        driver.revokeWebSession(identifier, now + timedelta(minutes=2))
        assert driver.findWebSession("t" * 64).revoked_at is not None

        driver.updateDemoPasswordHash(user_id, "hash-three")
        assert driver.findDemoUserByLogin("demo").password_hash == "hash-three"
        driver.revokeUserWebSessions(user_id, now + timedelta(minutes=3))
    finally:
        driver.close()
        engine.dispose()


def test_concurrent_logins_leave_exactly_one_active_session(database):
    engine, url = database
    driver = ImplePostgresWebSessionDriver(url)
    user_id = driver.upsertDemoUser("concurrent", "Concurrent", "https://images", "hash")
    now = datetime.now(timezone.utc)

    def create(index):
        driver.createWebSession(CreateWebSessionDriverDTO(
            uuid4(), user_id, f"{index:064x}", f"{index + 100:064x}", now, now,
            now + timedelta(minutes=30), now + timedelta(hours=8),
        ))

    try:
        with ThreadPoolExecutor(max_workers=6) as pool:
            list(pool.map(create, range(12)))
        with engine.connect() as connection:
            active = connection.execute(text(
                "SELECT count(*) FROM web_sessions WHERE user_id=:id AND revoked_at IS NULL"
            ), {"id": user_id}).scalar_one()
        assert active == 1
    finally:
        driver.close()
        engine.dispose()
