from unittest.mock import Mock

from src.config.AppSettings import AppSettings
from src.entrypoints import api as main
from src.entrypoints.worker_bootstrap import WorkerBootstrap


def test_api_and_worker_use_the_same_configured_heartbeat_ttl(monkeypatch):
    monkeypatch.setenv("WORKER_HEARTBEAT_TTL_SECONDS", "120")
    monkeypatch.delenv("MODEL_CONFIG_PATH", raising=False)
    monkeypatch.delenv("MODEL_CONFIG_PATHS_JSON", raising=False)
    registry = Mock()
    monkeypatch.setattr(main, "ImplePostgresModelVersionRegistryDriver", registry)
    main.buildApp()
    assert registry.call_args.kwargs["heartbeat_ttl_seconds"] == 120
    runtime = WorkerBootstrap(Mock(), AppSettings(env_file=None))
    assert runtime._heartbeat_ttl == 120
