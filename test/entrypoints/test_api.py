"""Composition remains HTTP-only: no worker imports, weights or provider calls."""
import builtins
from datetime import datetime, timezone
import importlib
import importlib.util
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from fastapi.testclient import TestClient
import pytest

from src.dto.ModelVersionRegistrationDriverDTO import ModelVersionRegistrationDriverDTO


@pytest.fixture
def bootstrap(monkeypatch):
    settings = SimpleNamespace(database_url="postgresql://synthetic:synthetic@127.0.0.1:1/http_test_disposable",
        redis_url="redis://127.0.0.1:1/14", celery_broker_url="redis://127.0.0.1:1/14",
        token_pepper="synthetic-pepper", auth_dev_token="synthetic-dev", auth_dev_owner_id="synthetic-owner",
        admin_login="synthetic-admin", admin_password="synthetic-password", app_env="test", worker_heartbeat_ttl_seconds=120,
        loadModelConfigs=lambda: [{"model_version": "synthetic-model"}])
    monkeypatch.setattr(importlib.import_module("src.config.AppSettings"), "AppSettings", lambda: settings)
    factories = {}
    for name in ("ImplePostgresHistopathologyReportDriver", "ImplePostgresModelVersionRegistryDriver",
                 "ImplePostgresImageStorageDriver", "ImpleDependencyHealthDriver", "ImpleRedisRateLimitDriver"):
        factory = Mock()
        monkeypatch.setattr(importlib.import_module("src.drivers." + name), name, factory)
        factories[name] = factory
    celery_factory = Mock()
    monkeypatch.setattr(importlib.import_module("celery"), "Celery", celery_factory)
    original_import = builtins.__import__

    def safeImport(name, *args, **kwargs):
        assert name not in {"worker", "torch", "torchvision"}, "HTTP bootstrap must not import model execution"
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", safeImport)
    spec = importlib.util.spec_from_file_location("wave5b_http_bootstrap", Path(__file__).resolve().parents[2] / "src" / "entrypoints" / "api.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module, settings, factories, celery_factory


def test_bootstrap_preserves_queue_and_injects_real_creation_dependencies(bootstrap):
    module, settings, factories, celery = bootstrap
    celery.assert_called_once_with("histopathology_api", broker=settings.celery_broker_url)
    celery.return_value.conf.update.assert_called_once_with(task_default_queue="histopathology",
        task_routes={"process_histopathology_report": {"queue": "histopathology"},
                     "cleanup_demo_session": {"queue": "maintenance"}})
    factories["ImplePostgresHistopathologyReportDriver"].assert_called_once_with(settings.database_url, token_pepper="synthetic-pepper")
    factories["ImplePostgresImageStorageDriver"].assert_called_once_with(settings.database_url)
    factories["ImplePostgresModelVersionRegistryDriver"].assert_called_once_with(settings.database_url, heartbeat_ttl_seconds=120)
    routes = {route.path for route in module.app.routes}
    assert {"/live", "/health", "/ready", "/api/v1/laudo", "/api/v1/laudo/{laudo_id}/pre-laudo.pdf"} <= routes


def test_liveness_has_no_dependencies_and_readiness_uses_configured_pairs(bootstrap):
    module, _, factories, _ = bootstrap
    dependencies = factories["ImpleDependencyHealthDriver"].return_value
    registry = factories["ImplePostgresModelVersionRegistryDriver"].return_value
    dependencies.checkPostgres.return_value = True
    dependencies.checkRedis.return_value = True

    def compatible(versions):
        return [ModelVersionRegistrationDriverDTO(item.version, item.type, "synthetic", True, {"synthetic": True},
                    "a" * 64, "same-worker", datetime.now(timezone.utc)) for item in versions]

    registry.findCompatibleWorker.side_effect = compatible
    with TestClient(module.app) as client:
        assert client.get("/live").status_code == 200
        dependencies.checkPostgres.assert_not_called()
        dependencies.checkRedis.assert_not_called()
        registry.findCompatibleWorker.assert_not_called()
        assert client.get("/ready").status_code == 200
        pairs = [[(item.version, item.type) for item in call.args[0]] for call in registry.findCompatibleWorker.call_args_list]
        assert pairs == [[("v0", "classification"), ("v1", "llm")],
                         [("synthetic-model", "classification"), ("v1", "llm")],
                         [("synthetic-model", "classification"), ("v2", "llm")],
                         [("synthetic-model", "classification"), ("v3", "llm")]]
        dependencies.checkRedis.return_value = False
        assert client.get("/health").status_code == 503
        assert client.get("/live").status_code == 200
    for name in ("ImpleDependencyHealthDriver", "ImpleRedisRateLimitDriver", "ImplePostgresModelVersionRegistryDriver"):
        factories[name].return_value.close.assert_called_once_with()


def test_enabled_portal_composes_session_and_upload_routes(bootstrap):
    module, settings, _, _ = bootstrap
    settings.portal_enabled = True
    settings.demo_cleanup_enabled = True
    settings.session_token_pepper = "session-pepper"
    settings.portal_trusted_origins = ("https://demo.example",)
    settings.portal_session_absolute_seconds = 28800
    settings.portal_session_idle_seconds = 1800
    settings.upload_max_bytes = 20 * 1024 * 1024
    settings.upload_max_pixels = 40_000_000
    settings.upload_max_dimension = 12_000
    settings.portal_cookie_secure = True
    module.ImplePostgresWebSessionDriver = Mock()
    module.ImpleArgon2PasswordHashDriver = Mock()
    module.ImpleArgon2PasswordHashDriver.return_value.hashPassword.return_value = "dummy-hash"
    module.ImplePillowImageNormalizationDriver = Mock()

    app = module.buildApp()

    routes = {(method, route.path) for route in app.routes for method in getattr(route, "methods", set())}
    assert ("POST", "/api/portal/session") in routes
    assert ("GET", "/api/portal/session") in routes
    assert ("DELETE", "/api/portal/session") in routes
    assert ("POST", "/api/v1/laudo/upload") in routes
    assert ("GET", "/demo") in routes
    assert ("GET", "/demo/assets/{asset_name}") in routes
    module.ImplePostgresWebSessionDriver.assert_called_once_with(settings.database_url)


def test_portal_can_disable_new_cleanup_publications_for_rollback(bootstrap):
    module, settings, _, _ = bootstrap
    settings.portal_enabled = True
    settings.demo_cleanup_enabled = False
    settings.session_token_pepper = "session-pepper"
    settings.portal_trusted_origins = ("https://demo.example",)
    settings.portal_session_absolute_seconds = 28800
    settings.portal_session_idle_seconds = 1800
    settings.upload_max_bytes = 20 * 1024 * 1024
    settings.upload_max_pixels = 40_000_000
    settings.upload_max_dimension = 12_000
    settings.portal_cookie_secure = True
    module.ImplePostgresWebSessionDriver = Mock()
    module.ImpleArgon2PasswordHashDriver = Mock()
    module.ImpleArgon2PasswordHashDriver.return_value.hashPassword.return_value = "dummy-hash"
    module.ImplePillowImageNormalizationDriver = Mock()
    module.PublishDemoCleanupService = Mock()

    module.buildApp()

    module.PublishDemoCleanupService.assert_not_called()
