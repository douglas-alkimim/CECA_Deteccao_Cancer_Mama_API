"""Health/readiness and distributed HTTP limits using disposable PG/Redis only."""
from dataclasses import replace
from datetime import datetime, timezone
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
from unittest.mock import Mock
from urllib.parse import urlsplit
from uuid import uuid4
import hashlib

from fastapi import FastAPI, Response
from fastapi.testclient import TestClient
import pytest
from redis import Redis
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url

from src.controllers.HealthController import HealthController
from src.controllers.RateLimitController import RateLimitController
from src.drivers.ImpleDependencyHealthDriver import ImpleDependencyHealthDriver
from src.drivers.ImplePostgresModelVersionRegistryDriver import ImplePostgresModelVersionRegistryDriver
from src.drivers.ImpleRedisRateLimitDriver import ImpleRedisRateLimitDriver
from src.dto.AuthContextDTO import AuthContextDTO
from src.dto.ModelVersionRegistrationDriverDTO import ModelVersionRegistrationDriverDTO
from src.services.DependencyHealthService import DependencyHealthService
from src.services.RateLimitService import RateLimitService
from src.services.WorkerReadinessService import WorkerReadinessService
from src.views.ApiRouterView import ApiRouterView
from src.views.HealthView import HealthView
from src.views.HttpContextView import HttpContextView
from test.drivers.registry_fixtures import modelSnapshot, textualSnapshot


@pytest.fixture(scope="module")
def disposableHttp():
    database_url, redis_url = os.environ.get("TEST_HTTP_DATABASE_URL"), os.environ.get("TEST_HTTP_REDIS_URL")
    if not database_url or not redis_url:
        pytest.skip("explicit disposable HTTP PostgreSQL and Redis URLs required")
    database, redis_url_parts = make_url(database_url), urlsplit(redis_url)
    assert database.get_backend_name() == "postgresql" and database.database == "http_test_disposable"
    assert database.host in {"127.0.0.1", "localhost", "::1"} and not database.query
    assert redis_url_parts.scheme == "redis" and redis_url_parts.hostname in {"127.0.0.1", "localhost", "::1"}
    assert redis_url_parts.path == "/14" and not redis_url_parts.query
    admin = create_engine(database_url)
    schema = "http_wave5b_" + uuid4().hex
    with admin.begin() as conn:
        assert int(conn.exec_driver_sql("SHOW server_version_num").scalar_one()) // 10000 == 16
        assert not inspect(conn).get_table_names(schema="public")
        conn.exec_driver_sql('CREATE SCHEMA "' + schema + '"')
    scoped = database.update_query_dict({"options": "-csearch_path=" + schema}).render_as_string(hide_password=False)
    environment = {**os.environ, "DATABASE_URL": database_url, "PGOPTIONS": "-csearch_path=" + schema}
    try:
        subprocess.run([sys.executable, "-m", "alembic", "-c", "infra/db/alembic.ini", "upgrade", "head"],
                       cwd=Path(__file__).resolve().parents[2], env=environment, capture_output=True, check=True)
        engine = create_engine(scoped)
        redis = Redis.from_url(redis_url)
        try:
            assert redis.ping()
            yield engine, scoped, redis_url, redis
        finally:
            redis.close()
            engine.dispose()
    finally:
        with admin.begin() as conn:
            conn.exec_driver_sql('DROP SCHEMA "' + schema + '" CASCADE')
        admin.dispose()


def registration(snapshot, worker):
    model = "pre_diagnosis_version" in snapshot
    return ModelVersionRegistrationDriverDTO(snapshot["pre_diagnosis_version" if model else "llm_version"],
        "classification" if model else "llm", "Synthetic loaded binding", True, snapshot,
        snapshot["model_effective_config_hash" if model else "config_hash"], worker, datetime.now(timezone.utc))


def test_health_fails_for_split_workers_stale_heartbeat_and_recovers_without_ia(disposableHttp):
    engine, database_url, redis_url, _ = disposableHttp
    registry = ImplePostgresModelVersionRegistryDriver(database_url)
    dependencies = ImpleDependencyHealthDriver(database_url, redis_url)
    model = registration(modelSnapshot(), "worker-model")
    profile = registration(textualSnapshot(), "worker-text")
    app = FastAPI()
    HttpContextView.install(app)
    view = HealthView(HealthController(DependencyHealthService(dependencies),
                                      WorkerReadinessService(registry, [(model.version, profile.version)])))
    app.add_api_route("/live", view.live, methods=["GET"])
    app.add_api_route("/ready", view.ready, methods=["GET"])
    app.add_api_route("/health", view.ready, methods=["GET"])
    try:
        for item in (model, profile):
            registry.registerModelVersion(item)
            registry.heartbeatModelVersion(item)
        with TestClient(app) as client:
            assert client.get("/live").status_code == 200
            for path in ("/ready", "/health"):
                response = client.get(path)
                assert response.status_code == 503 and response.json()["dependencies"]["worker"] == "unavailable"
            coherent = replace(profile, worker_id=model.worker_id)
            registry.heartbeatModelVersion(coherent)
            assert client.get("/ready").status_code == 200
            with engine.begin() as conn:
                conn.execute(text("""UPDATE worker_heartbeats SET metadata=jsonb_set(metadata,
                    ARRAY['versions', :key, 'heartbeat_at'], to_jsonb((clock_timestamp()-interval '2 hours')::text))
                    WHERE worker_id=:worker"""), {"key": "llm:" + profile.version, "worker": model.worker_id})
            assert client.get("/ready").status_code == 503
            assert client.get("/live").status_code == 200
            registry.heartbeatModelVersion(coherent)
            assert client.get("/health").status_code == 200
    finally:
        registry.close()
        dependencies.close()


def test_http_limits_are_shared_between_replicas_and_owners_are_independent(disposableHttp):
    _, _, redis_url, redis = disposableHttp
    owners = [str(uuid4()), str(uuid4())]
    report_id = str(uuid4())
    body = {"image_id": 1, "model": {"llm_version": "v1", "pre_diagnosis_version": "v0"}}

    class Auth:
        def validateBearerToken(self, token):
            return AuthContextDTO(owners[int(token)], None, None, [])

    drivers = []
    clients = []
    try:
        for _ in range(2):
            driver = ImpleRedisRateLimitDriver(redis_url)
            drivers.append(driver)
            create, get, status, pdf = (Mock() for _ in range(4))
            create.post.return_value = (202, {"laudo_id": report_id, "status": "proc", "model": body["model"], "format": "default"})
            get.get.return_value = (202, {"laudo_id": report_id, "status": "proc"})
            status.get.return_value = (200, {"laudo_id": report_id, "status": "proc", "stage": None, "progress": None})
            pdf.get.return_value = SimpleNamespace(content=b"%PDF-synthetic", filename="synthetic.pdf")
            router = ApiRouterView(Auth(), create, get, status, pdf, None, "synthetic", "synthetic",
                                   RateLimitController(RateLimitService(driver)))
            app = FastAPI()
            HttpContextView.install(app)
            app.include_router(router.router)
            clients.append(TestClient(app))
        auth = {"Authorization": "Bearer 0"}
        for index in range(10):
            assert clients[index % 2].post("/api/v1/laudo", headers=auth, json=body).status_code == 202
        response = clients[0].post("/api/v1/laudo", headers=auth, json=body)
        assert response.status_code == 429 and 1 <= int(response.headers["Retry-After"]) <= 60
        assert clients[1].post("/api/v1/laudo", headers={"Authorization": "Bearer 1"}, json=body).status_code == 202
        for index in range(60):
            suffix = ("", "/status", "/pre-laudo.pdf")[index % 3]
            assert clients[index % 2].get(f"/api/v1/laudo/{report_id}{suffix}", headers=auth).status_code in {200, 202}
        assert clients[1].get(f"/api/v1/laudo/{report_id}/status", headers=auth).status_code == 429
        assert clients[0].get(f"/api/v1/laudo/{report_id}", headers={"Authorization": "Bearer 1"}).status_code == 202
    finally:
        for client in clients:
            client.close()
        for driver in drivers:
            driver.close()
        for owner in owners:
            for operation in ("POST", "GET"):
                redis.delete("cancer:rate:v1:" + operation + ":" + hashlib.sha256(owner.encode()).hexdigest())
