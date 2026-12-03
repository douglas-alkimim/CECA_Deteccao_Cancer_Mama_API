"""Real PostgreSQL 16 tests; explicit isolated localhost database is mandatory.

TEST_REGISTRY_DATABASE_URL must name registry_test_disposable on loopback.
The public schema must be empty. Migrations run in a unique temporary schema,
which is removed after this module; no production/default DB is accepted.
"""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime, timezone
import os
from pathlib import Path
import subprocess
import sys
import time
import uuid

import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url

from src.drivers.ImplePostgresModelVersionRegistryDriver import ImplePostgresModelVersionRegistryDriver
from src.drivers.RegistrySnapshot import RegistrySnapshot
from src.dto.ModelVersionExistsDriverDTO import ModelVersionExistsDriverDTO
from src.dto.ModelVersionRegistrationDriverDTO import ModelVersionRegistrationDriverDTO
from test.drivers.registry_fixtures import modelSnapshot, textualSnapshot


URL = os.environ.get("TEST_REGISTRY_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="explicit disposable registry PostgreSQL URL required")


@pytest.fixture(scope="module")
def database():
    url = make_url(URL)
    assert url.get_backend_name() == "postgresql"
    assert url.host in {"127.0.0.1", "localhost", "::1"}
    assert url.database == "registry_test_disposable"
    assert not url.query, "base test URL must not override connection options"
    admin = create_engine(url)
    schema = "registry_wave3c_" + uuid.uuid4().hex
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
def registry(database):
    engine, url = database
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM worker_heartbeats"))
        conn.execute(text("DELETE FROM model_versions"))
    driver = ImplePostgresModelVersionRegistryDriver(url, heartbeat_ttl_seconds=60)
    try:
        yield driver, engine
    finally:
        driver.close()


def registration(snapshot=None, *, worker="worker-a", active=True):
    snapshot = snapshot or modelSnapshot()
    kind = "classification" if "pre_diagnosis_version" in snapshot else "llm"
    version = snapshot.get("pre_diagnosis_version", snapshot.get("llm_version"))
    config_hash = snapshot.get("model_effective_config_hash", snapshot.get("config_hash"))
    if snapshot == RegistrySnapshot.legacyModel():
        config_hash = RegistrySnapshot.hashConfig(snapshot)
    return ModelVersionRegistrationDriverDTO(version, kind, "Synthetic binding", active,
        snapshot, config_hash, worker, datetime(1990, 1, 1, tzinfo=timezone.utc))


def find(driver, dto):
    return driver.findModelVersion(ModelVersionExistsDriverDTO(dto.version, dto.type))


def expire(engine, worker, key):
    with engine.begin() as conn:
        conn.execute(text("""UPDATE worker_heartbeats SET metadata=jsonb_set(metadata,
            ARRAY['versions', :key, 'heartbeat_at'], to_jsonb((clock_timestamp()-interval '2 hours')::text))
            WHERE worker_id=:worker"""), {"key": key, "worker": worker})


def test_register_is_idempotent_and_availability_requires_db_heartbeat(registry):
    driver, engine = registry
    dto = registration()
    driver.registerModelVersion(dto)
    driver.registerModelVersion(dto)
    stored = find(driver, dto)
    assert stored.model_snapshot == dto.model_snapshot and stored.is_active
    assert stored.worker_id is stored.heartbeat_at is None
    assert driver.findCompatibleWorker([ModelVersionExistsDriverDTO(dto.version, dto.type)]) is None
    with engine.connect() as conn:
        before = conn.execute(text("SELECT clock_timestamp()")).scalar_one()
    driver.heartbeatModelVersion(dto)
    with engine.connect() as conn:
        after = conn.execute(text("SELECT clock_timestamp()")).scalar_one()
        assert conn.execute(text("SELECT count(*) FROM model_versions")).scalar_one() == 1
    stored = find(driver, dto)
    assert before <= stored.heartbeat_at <= after
    assert stored.heartbeat_at != dto.heartbeat_at and stored.worker_id == "worker-a"


def test_unknown_inactive_and_unicode_versions(registry):
    driver, _ = registry
    assert driver.findModelVersion(ModelVersionExistsDriverDTO("not found", "classification")) is None
    dto = registration(modelSnapshot("modelo á versão 1"), active=False)
    driver.registerModelVersion(dto)
    assert find(driver, dto).version == "modelo á versão 1"
    assert not find(driver, dto).is_active
    with pytest.raises(ValueError, match="model_snapshot_mismatch"):
        driver.heartbeatModelVersion(replace(dto, is_active=True))


def test_live_conflict_rejected_but_restart_same_version_after_expiry_is_allowed(registry):
    driver, engine = registry
    old = registration()
    driver.registerModelVersion(old)
    driver.heartbeatModelVersion(old)
    changed = modelSnapshot()
    changed["checkpoint_hash"] = "f" * 64
    new = registration(changed, worker="worker-b")
    with pytest.raises(ValueError, match="model_version_conflict"):
        driver.registerModelVersion(new)
    assert find(driver, old).model_snapshot == old.model_snapshot
    expire(engine, old.worker_id, old.type + ":" + old.version)
    driver.registerModelVersion(new)
    assert find(driver, new).worker_id is None
    driver.heartbeatModelVersion(new)
    assert find(driver, new).model_snapshot == new.model_snapshot
    assert old.model_snapshot["checkpoint_hash"] != new.model_snapshot["checkpoint_hash"]
    with pytest.raises(ValueError, match="model_snapshot_mismatch"):
        driver.heartbeatModelVersion(old)


def test_text_provider_change_requires_old_worker_expiry(registry):
    driver, engine = registry
    old, new = registration(textualSnapshot("ollama")), registration(textualSnapshot("gemini"), worker="worker-b")
    driver.registerModelVersion(old)
    driver.heartbeatModelVersion(old)
    with pytest.raises(ValueError, match="model_version_conflict"):
        driver.registerModelVersion(new)
    expire(engine, "worker-a", "llm:v2")
    driver.registerModelVersion(new)
    driver.heartbeatModelVersion(new)
    assert find(driver, new).model_snapshot["provider_requested"] == "gemini"
    assert old.model_snapshot["provider_requested"] == "ollama"


def test_each_binding_has_independent_timestamp_and_withdrawal(registry):
    driver, engine = registry
    model, profile = registration(), registration(textualSnapshot())
    for dto in (model, profile):
        driver.registerModelVersion(dto)
        driver.heartbeatModelVersion(dto)
    model_time = find(driver, model).heartbeat_at
    driver.heartbeatModelVersion(profile)
    assert find(driver, model).heartbeat_at == model_time
    expire(engine, "worker-a", "classification:" + model.version)
    driver.heartbeatModelVersion(profile)
    assert find(driver, model).heartbeat_at is None
    assert find(driver, profile).heartbeat_at is not None
    driver.heartbeatModelVersion(model)
    driver.heartbeatModelVersion(replace(profile, is_active=False))
    assert find(driver, profile).heartbeat_at is None
    assert find(driver, model).heartbeat_at is not None


def test_no_pair_with_disjoint_workers_then_common_worker_returns_ordered_fresh_bindings(registry):
    driver, engine = registry
    model = registration(worker="worker-a")
    profile = registration(textualSnapshot(), worker="worker-b")
    for dto in (model, profile):
        driver.registerModelVersion(dto)
        driver.heartbeatModelVersion(dto)
    requested = [ModelVersionExistsDriverDTO(profile.version, profile.type), ModelVersionExistsDriverDTO(model.version, model.type)]
    assert find(driver, model).heartbeat_at and find(driver, profile).heartbeat_at
    assert driver.findCompatibleWorker(requested) is None
    driver.heartbeatModelVersion(replace(profile, worker_id="worker-a"))
    result = driver.findCompatibleWorker(requested)
    assert [dto.worker_id for dto in result] == ["worker-a", "worker-a"]
    assert [dto.type for dto in result] == ["llm", "classification"]
    assert result[0].heartbeat_at != result[1].heartbeat_at
    # Another complete worker does not change deterministic selection.
    driver.heartbeatModelVersion(replace(model, worker_id="worker-b"))
    assert driver.findCompatibleWorker(requested)[0].worker_id == "worker-a"
    expire(engine, "worker-a", "classification:" + model.version)
    assert driver.findCompatibleWorker(requested)[0].worker_id == "worker-b"
    expire(engine, "worker-b", "llm:v2")
    assert driver.findCompatibleWorker(requested) is None


def test_pair_query_rejects_empty_duplicate_and_missing_selection(registry):
    driver, _ = registry
    dto = ModelVersionExistsDriverDTO("a", "classification")
    with pytest.raises(ValueError, match="registry_version_selection_invalid"):
        driver.findCompatibleWorker([])
    with pytest.raises(ValueError, match="registry_version_selection_invalid"):
        driver.findCompatibleWorker([dto, dto])
    assert driver.findCompatibleWorker([dto]) is None


def test_concurrent_same_registration_and_multi_binding_heartbeats_do_not_lose_data(registry):
    driver, engine = registry
    model, profile = registration(), registration(textualSnapshot())
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(driver.registerModelVersion, [model, model]))
    driver.registerModelVersion(profile)
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(driver.heartbeatModelVersion, [model, profile]))
    with engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM model_versions")).scalar_one() == 2
        metadata = conn.execute(text("SELECT metadata FROM worker_heartbeats")).scalar_one()
    assert set(metadata["versions"]) == {"classification:synthetic-v1", "llm:v2"}


def test_concurrent_conflicting_bootstraps_cannot_both_announce_ready(registry):
    driver, _ = registry
    first = registration()
    changed = modelSnapshot()
    changed["checkpoint_hash"] = "a" * 64
    second = registration(changed, worker="worker-b")

    def start(dto):
        try:
            driver.registerModelVersion(dto)
            driver.heartbeatModelVersion(dto)
            return "ready"
        except ValueError as error:
            return str(error)

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(start, [first, second]))
    assert results.count("ready") == 1
    assert any(value in {"model_version_conflict", "model_snapshot_mismatch"} for value in results)


def test_registration_and_heartbeat_wait_on_the_same_transaction_lock(registry):
    driver, engine = registry
    old = registration()
    changed = modelSnapshot()
    changed["checkpoint_hash"] = "e" * 64
    new = registration(changed, worker="worker-b")
    driver.registerModelVersion(old)

    def run(operation, dto):
        try:
            operation(dto)
            return "committed"
        except ValueError as error:
            return str(error)

    with ThreadPoolExecutor(max_workers=2) as pool:
        with engine.begin() as blocker:
            driver._lock(blocker, driver._identity(old.version, old.type)[1])
            heartbeat = pool.submit(run, driver.heartbeatModelVersion, old)
            registration_result = pool.submit(run, driver.registerModelVersion, new)
            deadline = time.monotonic() + 10
            while True:
                with engine.connect() as observer:
                    waiting = observer.execute(text("""SELECT count(*) FROM pg_locks
                        WHERE locktype='advisory' AND NOT granted
                          AND database=(SELECT oid FROM pg_database WHERE datname=current_database())""")).scalar_one()
                if waiting == 2:
                    break
                assert time.monotonic() < deadline, "both mutations must wait for the registry lock"
                time.sleep(0.01)
        results = [heartbeat.result(timeout=10), registration_result.result(timeout=10)]
    assert results.count("committed") == 1
    stored = find(driver, old)
    if results[0] == "committed":
        assert results[1] == "model_version_conflict"
        assert stored.model_snapshot == old.model_snapshot and stored.worker_id == old.worker_id
    else:
        assert results[0] == "model_snapshot_mismatch"
        assert stored.model_snapshot == new.model_snapshot and stored.worker_id is None


def test_seed_identity_name_and_created_at_preserved_while_metadata_enriched(registry):
    driver, engine = registry
    seeded_id = str(uuid.uuid4())
    with engine.begin() as conn:
        conn.execute(text("""INSERT INTO model_versions (id,name,version,type,is_active)
            VALUES (:id,'Original mock seed','v0','classification',true)"""), {"id": seeded_id})
        before = conn.execute(text("SELECT created_at FROM model_versions")).scalar_one()
    dto = registration(RegistrySnapshot.legacyModel())
    driver.registerModelVersion(dto)
    driver.heartbeatModelVersion(dto)
    assert find(driver, dto).name == "Original mock seed"
    with engine.connect() as conn:
        row = conn.execute(text("SELECT id,created_at FROM model_versions")).one()
    assert str(row.id) == seeded_id and row.created_at == before


def test_bad_hash_sensitive_snapshot_and_inactive_heartbeat_never_persist(registry):
    driver, engine = registry
    dto = registration()
    with pytest.raises(ValueError, match="registry_registration_invalid"):
        driver.registerModelVersion(replace(dto, config_hash="0" * 64))
    dto.model_snapshot["api_key"] = "SECRET_SENTINEL"
    with pytest.raises(ValueError, match="registry_snapshot_invalid"):
        driver.registerModelVersion(dto)
    with engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM model_versions")).scalar_one() == 0


@pytest.mark.parametrize("ttl", [0, -1, True, float("inf")])
def test_invalid_ttl_is_configuration_error(database, ttl):
    with pytest.raises(ValueError, match="registry_configuration_invalid"):
        ImplePostgresModelVersionRegistryDriver(database[1], heartbeat_ttl_seconds=ttl)
