"""Contracts for the minimal Compose, locked dependencies and PowerShell entrypoint."""
from pathlib import Path
import tomllib

import yaml


ROOT = Path(__file__).resolve().parents[2]
COMPOSE = ROOT / "infra" / "compose.yaml"
DOCKERFILE = ROOT / "infra" / "docker" / "Dockerfile"


def load_services():
    return yaml.safe_load(COMPOSE.read_text(encoding="utf-8"))["services"]


def test_consumers_wait_for_single_initializer_and_portal_is_integrated():
    services = load_services()
    assert set(services) == {
        "test", "postgres", "redis", "initialize", "api", "worker", "maintenance-worker"
    }
    assert "src.entrypoints.api:app" in " ".join(services["api"]["command"])
    assert "src.entrypoints.worker.celery_app" in " ".join(services["worker"]["command"])
    assert "src.entrypoints.maintenance_worker.celery_app" in " ".join(
        services["maintenance-worker"]["command"]
    )
    for consumer in ("api", "worker"):
        assert services[consumer]["depends_on"]["initialize"]["condition"] == "service_completed_successfully"
        assert "alembic" not in " ".join(services[consumer]["command"])
        assert "scripts/manage_model_bundle.py ensure" in " ".join(services[consumer]["command"])
        assert services[consumer]["environment"]["MODEL_BUNDLE_ROOT"] == "/app/.runtime/model-bundles"
    initializer = services["initialize"]
    assert initializer["depends_on"]["postgres"]["condition"] == "service_healthy"
    assert initializer["depends_on"]["test"]["condition"] == "service_completed_successfully"
    assert initializer["command"] == [
        "sh", "-ec", "alembic -c infra/db/alembic.ini upgrade head && python scripts/seed_dev.py"
    ]
    assert services["worker"]["restart"] == "on-failure"
    assert "--pool=solo --concurrency=1" in " ".join(services["worker"]["command"])
    assert services["maintenance-worker"]["restart"] == "on-failure"
    assert "--queues=maintenance" in " ".join(services["maintenance-worker"]["command"])
    assert "manage_model_bundle" not in " ".join(services["maintenance-worker"]["command"])


def test_shared_runtime_and_sensitive_optional_settings_are_scoped():
    services = load_services()
    api_env, worker_env, maintenance_env = (
        services[name]["environment"] for name in ("api", "worker", "maintenance-worker")
    )
    assert api_env["WORKER_HEARTBEAT_TTL_SECONDS"] == worker_env["WORKER_HEARTBEAT_TTL_SECONDS"]
    assert worker_env["WORKER_HEARTBEAT_INTERVAL_SECONDS"] == "${WORKER_HEARTBEAT_INTERVAL_SECONDS:-15}"
    for key in ("CODEX_API_KEY", "CODEX_AUTH_DIRECTORY", "GEMINI_API_KEY"):
        assert key not in api_env
        assert key in worker_env and worker_env[key] is None
    openai = {
        "OPENAI_API_KEY", "OPENAI_BASE_URL", "OPENAI_MODEL", "OPENAI_ORG_ID",
        "OPENAI_PROJECT_ID", "OPENAI_MAX_RETRIES", "OPENAI_MAX_COMPLETION_TOKENS",
        "OPENAI_EXTRA_HEADERS_JSON", "OPENAI_USER_AGENT", "OPENAI_SESSION_HEADER_NAME",
    }
    assert openai <= set(worker_env)
    assert openai.isdisjoint(api_env) and openai.isdisjoint(maintenance_env)
    assert worker_env["TEXTUAL_REPORT_PROMPT_VERSION"] == "${TEXTUAL_REPORT_PROMPT_VERSION:-v3}"
    assert api_env["TOKEN_PEPPER"] == worker_env["TOKEN_PEPPER"] == "${TOKEN_PEPPER:-dev-pepper}"
    assert api_env["PORTAL_ENABLED"] == worker_env["PORTAL_ENABLED"] == "true"
    assert api_env["DEMO_CLEANUP_ENABLED"] == "${DEMO_CLEANUP_ENABLED:-true}"
    assert "breakhis-three-model-v3-20261202.json" in api_env["MODEL_BUNDLE_MANIFEST"]


def test_pyproject_and_uv_lock_are_the_only_python_dependency_sources():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    lock = tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))
    package = next(package for package in lock["package"] if package["name"] == project["project"]["name"])
    assert project["project"]["requires-python"] == ">=3.12,<3.13"
    assert lock["requires-python"] == "==3.12.*"
    assert "python-dotenv>=1.2.2" in project["project"]["dependencies"]
    assert "torch==2.12.0" in project["project"]["dependencies"]
    assert "torchvision==0.27.0" in project["project"]["dependencies"]
    assert {"name": "python-dotenv"} in package["dependencies"]
    assert project["tool"]["uv"]["sources"] == {
        "torch": [{"index": "pytorch-cpu"}],
        "torchvision": [{"index": "pytorch-cpu"}],
    }
    assert project["tool"]["uv"]["index"] == [{
        "name": "pytorch-cpu",
        "url": "https://download.pytorch.org/whl/cpu",
        "explicit": True,
    }]
    assert project["tool"]["pytest"]["ini_options"] == {
        "testpaths": ["test"], "pythonpath": ["."], "asyncio_mode": "auto"
    }
    dockerfile = DOCKERFILE.read_text(encoding="utf-8")
    assert "uv sync --frozen --no-install-project" in dockerfile
    assert "--mount=type=cache,target=/root/.cache/uv" in dockerfile
    assert "UV_HTTP_TIMEOUT=600" in dockerfile
    assert "requirements.txt" not in dockerfile and "pip install" not in dockerfile


def test_dev_script_uses_the_moved_compose_file_without_deleting_volumes():
    services = load_services()
    assert set(name for name, service in services.items() if "build" in service) == {"test"}
    assert services["test"]["build"]["context"] == "."
    assert services["test"]["build"]["dockerfile"] == "infra/docker/Dockerfile"
    assert len({services[name]["image"] for name in (
        "test", "initialize", "api", "worker", "maintenance-worker"
    )}) == 1
    script = (ROOT / "scripts" / "dev.ps1").read_text(encoding="utf-8")
    assert '"infra/compose.yaml"' in script
    assert '"--project-directory"' in script
    assert "up --build -d" in script
    assert "--volumes" not in script and " -v" not in script
