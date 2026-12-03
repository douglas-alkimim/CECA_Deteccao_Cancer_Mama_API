"""Concrete collector against explicit disposable PostgreSQL and Redis only."""
from dataclasses import replace
from datetime import datetime, timezone
import os
from pathlib import Path
import subprocess
import sys
from uuid import uuid4

import pytest
from redis import Redis
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from src.drivers.ImplePostgresModelVersionRegistryDriver import ImplePostgresModelVersionRegistryDriver
from src.drivers.ImplePostgresRedisOperationalMetricsDriver import ImplePostgresRedisOperationalMetricsDriver
from src.drivers.RegistrySnapshot import RegistrySnapshot
from src.drivers.ImpleLoadedTextualReportRegistryDriver import ImpleLoadedTextualReportRegistryDriver
from src.drivers.ImpleTemplateTextualReportDriver import ImpleTemplateTextualReportDriver
from src.dto.ModelVersionRegistrationDriverDTO import ModelVersionRegistrationDriverDTO


@pytest.fixture
def collector():
    url = os.environ.get("TEST_OPERATIONAL_METRICS_DATABASE_URL")
    redis_url = os.environ.get("TEST_OPERATIONAL_METRICS_REDIS_URL")
    if not url or not redis_url:
        pytest.skip("explicit disposable operational metrics database/Redis required")
    assert make_url(url).database == "operational_metrics_test_disposable"
    assert make_url(url).host == "127.0.0.1" and redis_url == "redis://127.0.0.1:6379/13"
    admin = create_engine(url)
    schema = "metrics_" + uuid4().hex
    with admin.begin() as connection:
        connection.execute(text('CREATE SCHEMA "' + schema + '"'))
    environment = {**os.environ, "DATABASE_URL": url, "PGOPTIONS": "-csearch_path=" + schema}
    subprocess.run([sys.executable, "-m", "alembic", "-c", "infra/db/alembic.ini", "upgrade", "head"], cwd=Path(__file__).resolve().parents[2],
                   env=environment, check=True, capture_output=True)
    scoped = make_url(url).update_query_dict({"options": "-csearch_path=" + schema}).render_as_string(hide_password=False)
    driver = ImplePostgresRedisOperationalMetricsDriver(scoped, redis_url)
    registry = ImplePostgresModelVersionRegistryDriver(scoped)
    redis = Redis.from_url(redis_url)
    redis.flushdb()
    try:
        yield driver, registry, redis
    finally:
        driver.close()
        registry.close()
        redis.flushdb()
        redis.close()
        with admin.begin() as connection:
            connection.execute(text('DROP SCHEMA "' + schema + '" CASCADE'))
        admin.dispose()


def test_real_observations_require_coherent_same_worker_and_include_priority_queues(collector):
    driver, registry, redis = collector
    assert driver.collectMetrics() == {"active_workers": 0.0, "queue_depth": 0.0}
    model = RegistrySnapshot.legacyModel()
    profile = ImpleLoadedTextualReportRegistryDriver({"v1": ImpleTemplateTextualReportDriver()}).getTextualSnapshot("v1")
    worker_a, worker_b = str(uuid4()), str(uuid4())
    registrations = [ModelVersionRegistrationDriverDTO("v0", "classification", "Synthetic", True, model,
        RegistrySnapshot.hashConfig(model), worker_a, datetime.now(timezone.utc)),
        ModelVersionRegistrationDriverDTO("v1", "llm", "Synthetic", True, profile,
        profile["config_hash"], worker_b, datetime.now(timezone.utc))]
    for item in registrations:
        registry.registerModelVersion(item)
        registry.heartbeatModelVersion(item)
    assert driver.collectMetrics()["active_workers"] == 0
    coherent = replace(registrations[1], worker_id=worker_a)
    registry.heartbeatModelVersion(coherent)
    redis.rpush("histopathology", "synthetic", "synthetic")
    redis.rpush("histopathology\x06\x169", "synthetic")
    assert driver.collectMetrics() == {"active_workers": 1.0, "queue_depth": 3.0}
    registry.heartbeatModelVersion(replace(coherent, is_active=False))
    assert driver.collectMetrics()["active_workers"] == 0


def test_unavailable_collector_omits_unknown_values_instead_of_inventing_zero():
    driver = ImplePostgresRedisOperationalMetricsDriver(
        "postgresql://synthetic:synthetic@127.0.0.1:1/operational_metrics_test_disposable", "redis://127.0.0.1:1/13")
    try:
        assert driver.collectMetrics() == {}
    finally:
        driver.close()
