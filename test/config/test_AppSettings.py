import json
import os
from pathlib import Path

import pytest

from src.config.AppSettings import AppSettings


@pytest.fixture(autouse=True)
def isolatedEnvironment(monkeypatch):
    monkeypatch.setattr(os, "environ", {})


def test_defaults_preserve_auth_and_broker_in_every_environment(monkeypatch):
    for environment in ("development", "production"):
        monkeypatch.setenv("APP_ENV", environment)
        settings = AppSettings(env_file=None)
        assert settings.database_url == "postgresql://alkimim:alkimim@localhost:5432/alkimim"
        assert settings.redis_url == settings.celery_broker_url == "redis://localhost:6379/0"
        assert settings.auth_dev_token == "dev-token"
        assert settings.auth_dev_owner_id == "11111111-1111-1111-1111-111111111111"
        assert (settings.admin_login, settings.admin_password, settings.token_pepper) == ("admin", "admin123", "change-me-pepper")
        assert settings.textual_report_driver == "template"
        assert settings.textual_report_timeout_seconds == 30
        assert settings.inference_timeout_seconds == 300
        assert settings.heatmap_high_activation_threshold == 0.7
        assert settings.textual_report_prompt_version == "v2"
        assert settings.model_config_paths == settings.loadModelConfigs() == []


def test_portal_defaults_on_only_in_development_and_production_requires_secure_configuration(monkeypatch):
    monkeypatch.setenv("APP_ENV", "development")
    assert AppSettings(env_file=None).portal_enabled is True

    monkeypatch.setenv("APP_ENV", "production")
    assert AppSettings(env_file=None).portal_enabled is False
    monkeypatch.setenv("PORTAL_ENABLED", "true")
    with pytest.raises(ValueError, match="secure portal configuration"):
        AppSettings(env_file=None)

    monkeypatch.setenv("SESSION_TOKEN_PEPPER", "production-session-pepper")
    monkeypatch.setenv("PORTAL_TRUSTED_ORIGINS", "https://demo.example")
    monkeypatch.setenv("DEMO_LOGIN", "demo")
    monkeypatch.setenv("DEMO_PASSWORD", "long-production-password")
    settings = AppSettings(env_file=None)
    assert settings.portal_enabled is True
    assert settings.portal_cookie_secure is True


def test_dotenv_is_loaded_explicitly_with_process_precedence_and_no_mutation(tmp_path, monkeypatch):
    path = tmp_path / ".env"
    path.write_text('AUTH_DEV_TOKEN="file-token"\nADMIN_PASSWORD=file-password\nTOKEN_PEPPER=file-pepper\nREDIS_URL=redis://fixture:6379/1\nLOG_LEVEL=DEBUG\n', encoding="utf-8")
    monkeypatch.setenv("AUTH_DEV_TOKEN", "process-token")
    monkeypatch.setenv("ADMIN_PASSWORD", "")
    before = dict(os.environ)
    settings = AppSettings(path)
    assert settings.auth_dev_token == "process-token"
    assert settings.admin_password == ""  # Existing empty process values also win.
    assert settings.token_pepper == "file-pepper"
    assert settings.celery_broker_url == "redis://fixture:6379/1"
    assert settings.log_level == "DEBUG"
    assert dict(os.environ) == before


def test_default_dotenv_path_is_repository_root_and_does_not_search_parents():
    default_path = AppSettings.__init__.__defaults__[0]
    assert default_path == Path(__file__).parents[2] / ".env"


def test_env_paths_are_relative_to_explicit_dotenv(tmp_path):
    path = tmp_path / ".env"
    path.write_text("MODEL_CONFIG_PATH=models/model.json\nMODEL_CHECKPOINT_PATH=weights/model.pth\n", encoding="utf-8")
    settings = AppSettings(path)
    assert settings.model_config_path == str((tmp_path / "models" / "model.json").resolve())
    assert settings.model_config_paths == [settings.model_config_path]
    assert settings.model_checkpoint_path == str((tmp_path / "weights" / "model.pth").resolve())


def test_config_list_and_explicit_shared_checkpoint_load_no_weights(tmp_path, monkeypatch):
    fixture = json.loads((Path(__file__).parents[1] / "fixtures" / "config" / "minimal.json").read_text(encoding="utf-8"))
    paths = [tmp_path / "a.json", tmp_path / "b.json"]
    for index, path in enumerate(paths):
        fixture["model_version"] = f"version-{index}"
        path.write_text(json.dumps(fixture), encoding="utf-8")
    monkeypatch.setenv("MODEL_CONFIG_PATHS_JSON", json.dumps([str(p) for p in paths]))
    monkeypatch.setenv("MODEL_CHECKPOINT_PATH", str(tmp_path / "shared-does-not-exist.pth"))
    configs = AppSettings(None).loadModelConfigs()
    assert [c["model_version"] for c in configs] == ["version-0", "version-1"]
    assert configs[0]["weights_path"] == configs[1]["weights_path"]


def test_selection_is_mutually_exclusive_even_across_file_and_process(tmp_path, monkeypatch):
    path = tmp_path / ".env"
    path.write_text("MODEL_CONFIG_PATH=model.json\n", encoding="utf-8")
    monkeypatch.setenv("MODEL_CONFIG_PATHS_JSON", '["other.json"]')
    with pytest.raises(ValueError, match="mutually exclusive"):
        AppSettings(path)


@pytest.mark.parametrize("raw", ["", "broken", "null", '"model.json"', "[]", "{}", '[1]', '[""]', '[" "]', '["same.json","./same.json"]'])
def test_bad_config_selection_fails(monkeypatch, raw):
    monkeypatch.setenv("MODEL_CONFIG_PATHS_JSON", raw)
    with pytest.raises(ValueError, match="settings:"):
        AppSettings(None)


@pytest.mark.parametrize("key,value", [
    ("MODEL_CONFIG_PATH", ""), ("MODEL_CHECKPOINT_PATH", " "),
    ("TEXTUAL_REPORT_DRIVER", "unknown"), ("TEXTUAL_REPORT_DRIVER", "GEMINI"),
    ("TEXTUAL_REPORT_PROMPT_VERSION", "v1"), ("TEXTUAL_REPORT_PROMPT_VERSION", "v4"),
    ("HEATMAP_HIGH_ACTIVATION_THRESHOLD", "nan"), ("HEATMAP_HIGH_ACTIVATION_THRESHOLD", "inf"),
    ("HEATMAP_HIGH_ACTIVATION_THRESHOLD", "-0.1"), ("HEATMAP_HIGH_ACTIVATION_THRESHOLD", "1.01"),
    ("TEXTUAL_REPORT_TIMEOUT_SECONDS", "0"), ("TEXTUAL_REPORT_TIMEOUT_SECONDS", "-1"),
    ("TEXTUAL_REPORT_TIMEOUT_SECONDS", "infinity"), ("TEXTUAL_REPORT_TIMEOUT_SECONDS", "text"),
    ("INFERENCE_TIMEOUT_SECONDS", "0"), ("INFERENCE_TIMEOUT_SECONDS", "nan"),
])
def test_invalid_configuration_does_not_silently_fallback(monkeypatch, key, value):
    monkeypatch.setenv(key, value)
    with pytest.raises(ValueError, match="settings:"):
        AppSettings(None)


@pytest.mark.parametrize("value", ["0", "1"])
def test_threshold_bounds_accepted(monkeypatch, value):
    monkeypatch.setenv("HEATMAP_HIGH_ACTIVATION_THRESHOLD", value)
    assert AppSettings(None).heatmap_high_activation_threshold == float(value)


@pytest.mark.parametrize("driver,values", [
    ("template", {}),
    ("ollama", {"OLLAMA_BASE_URL": "http://localhost:11434", "OLLAMA_MODEL": "synthetic-model"}),
    ("codex", {}),
    ("gemini", {"GEMINI_MODEL": "synthetic-model", "GEMINI_API_KEY": "synthetic-key"}),
    ("openai", {"OPENAI_API_KEY": "synthetic-key", "OPENAI_MODEL": "synthetic-model",
                "TEXTUAL_REPORT_PROMPT_VERSION": "v3"}),
])
def test_provider_selection_and_snapshot_excludes_secret(monkeypatch, driver, values):
    monkeypatch.setenv("TEXTUAL_REPORT_DRIVER", driver)
    for key, value in values.items():
        monkeypatch.setenv(key, value)
    settings = AppSettings(None)
    snapshot = settings.getTextualConfigSnapshot()
    assert snapshot["provider_requested"] == driver
    assert len(snapshot["config_hash"]) == len(snapshot["prompt_hash"]) == 64
    assert snapshot == settings.getTextualConfigSnapshot()
    assert "synthetic-key" not in json.dumps(snapshot)
    assert "GEMINI_API_KEY" not in json.dumps(snapshot)
    if driver == "codex":
        assert snapshot["model_requested"] == "gpt-5.6-luna"
        assert snapshot["reasoning_effort"] == "low"
    if driver == "openai":
        assert snapshot["model_requested"] == "synthetic-model"
        assert snapshot["base_url"] == "https://api.openai.com/v1"


@pytest.mark.parametrize("driver,values", [
    ("ollama", {}), ("ollama", {"OLLAMA_BASE_URL": "http://localhost:11434"}),
    ("gemini", {}), ("gemini", {"GEMINI_MODEL": "synthetic"}),
    ("gemini", {"GEMINI_MODEL": "synthetic", "GEMINI_API_KEY": " "}),
    ("codex", {"CODEX_MODEL": "different"}), ("codex", {"CODEX_REASONING_EFFORT": "high"}),
    ("openai", {"TEXTUAL_REPORT_PROMPT_VERSION": "v3"}),
    ("openai", {"TEXTUAL_REPORT_PROMPT_VERSION": "v3", "OPENAI_API_KEY": "synthetic"}),
    ("openai", {"OPENAI_API_KEY": "synthetic", "OPENAI_MODEL": "model"}),
])
def test_selected_provider_missing_or_invalid_settings_fail(monkeypatch, driver, values):
    monkeypatch.setenv("TEXTUAL_REPORT_DRIVER", driver)
    for key, value in values.items():
        monkeypatch.setenv(key, value)
    with pytest.raises(ValueError, match="settings:"):
        AppSettings(None)


@pytest.mark.parametrize("url", ["file:///tmp/private", "localhost:11434", "http://user:secret@localhost:11434", "https://localhost:wrong", "http://localhost?key=secret", "http://localhost#fragment", "http://local host:11434", "http://", "http://localhost\n"])
def test_bad_ollama_urls_are_rejected_without_reflecting_values(monkeypatch, url):
    monkeypatch.setenv("TEXTUAL_REPORT_DRIVER", "ollama")
    monkeypatch.setenv("OLLAMA_MODEL", "synthetic")
    monkeypatch.setenv("OLLAMA_BASE_URL", url)
    with pytest.raises(ValueError, match="invalid OLLAMA_BASE_URL") as error:
        AppSettings(None)
    assert "secret" not in str(error.value)


def test_snapshot_changes_for_model_timeout_and_prompt_configuration(monkeypatch):
    baseline = AppSettings(None).getTextualConfigSnapshot()["config_hash"]
    monkeypatch.setenv("TEXTUAL_REPORT_TIMEOUT_SECONDS", "12.5")
    assert AppSettings(None).getTextualConfigSnapshot()["config_hash"] != baseline


def test_unselected_provider_does_not_require_credentials(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.setenv("OLLAMA_MODEL", "")
    assert AppSettings(None).textual_report_driver == "template"


def test_codex_auth_sources_are_private_and_mutually_exclusive(tmp_path, monkeypatch):
    monkeypatch.setenv("TEXTUAL_REPORT_DRIVER", "codex")
    monkeypatch.setenv("CODEX_API_KEY", "synthetic-codex-secret")
    settings = AppSettings(None)
    snapshot = json.dumps(settings.getTextualConfigSnapshot())
    assert settings.codex_api_key == "synthetic-codex-secret"
    assert settings.codex_auth_directory is None
    assert "synthetic-codex-secret" not in snapshot and "CODEX_API_KEY" not in snapshot
    monkeypatch.setenv("CODEX_AUTH_DIRECTORY", str(tmp_path / "dedicated-auth"))
    with pytest.raises(ValueError, match="mutually exclusive") as error:
        AppSettings(None)
    assert "synthetic-codex-secret" not in str(error.value) and str(tmp_path) not in str(error.value)
    monkeypatch.delenv("CODEX_API_KEY")
    settings = AppSettings(None)
    assert settings.codex_api_key is None
    assert settings.codex_auth_directory == str((tmp_path / "dedicated-auth").resolve())
    assert str(tmp_path) not in json.dumps(settings.getTextualConfigSnapshot())


def test_codex_blank_credentials_remain_absent_without_affecting_other_providers(monkeypatch):
    monkeypatch.setenv("CODEX_API_KEY", " ")
    monkeypatch.setenv("CODEX_AUTH_DIRECTORY", "")
    settings = AppSettings(None)
    assert settings.codex_api_key is None and settings.codex_auth_directory is None


def test_openai_configuration_supports_compatible_endpoint_headers_and_redacted_snapshot(monkeypatch):
    values = {
        "TEXTUAL_REPORT_DRIVER": "openai",
        "TEXTUAL_REPORT_PROMPT_VERSION": "v3",
        "OPENAI_API_KEY": "SENTINEL_API_KEY",
        "OPENAI_BASE_URL": "https://opencode.ai/inference/go/openai/v1",
        "OPENAI_MODEL": "synthetic/model",
        "OPENAI_ORG_ID": "SENTINEL_ORG",
        "OPENAI_PROJECT_ID": "SENTINEL_PROJECT",
        "OPENAI_MAX_RETRIES": "0",
        "OPENAI_MAX_COMPLETION_TOKENS": "321",
        "OPENAI_EXTRA_HEADERS_JSON": json.dumps({"X-Provider-Feature": "SENTINEL_HEADER"}),
        "OPENAI_USER_AGENT": "alkimim-tests/1.0",
        "OPENAI_SESSION_HEADER_NAME": "x-opencode-session",
    }
    for key, value in values.items():
        monkeypatch.setenv(key, value)
    settings = AppSettings(None)
    snapshot = settings.getTextualConfigSnapshot()
    serialized = json.dumps(snapshot)
    assert settings.openai_max_retries == 0
    assert settings.openai_max_completion_tokens == 321
    assert snapshot["extra_header_names"] == ["x-provider-feature"]
    assert snapshot["session_header_name"] == "x-opencode-session"
    for sentinel in ("SENTINEL_API_KEY", "SENTINEL_ORG", "SENTINEL_PROJECT", "SENTINEL_HEADER"):
        assert sentinel not in serialized


@pytest.mark.parametrize("key,value", [
    ("OPENAI_BASE_URL", "file:///private"),
    ("OPENAI_MAX_RETRIES", "-1"),
    ("OPENAI_MAX_COMPLETION_TOKENS", "0"),
    ("OPENAI_EXTRA_HEADERS_JSON", "[]"),
    ("OPENAI_EXTRA_HEADERS_JSON", '{"Authorization":"secret"}'),
    ("OPENAI_EXTRA_HEADERS_JSON", '{"x-opencode-session":"static"}'),
    ("OPENAI_EXTRA_HEADERS_JSON", '{"User-Agent":"override"}'),
    ("OPENAI_SESSION_HEADER_NAME", "Authorization"),
])
def test_openai_invalid_transport_configuration_is_rejected_without_echo(monkeypatch, key, value):
    monkeypatch.setenv(key, value)
    with pytest.raises(ValueError, match="settings:") as error:
        AppSettings(None)
    assert "secret" not in str(error.value) and "override" not in str(error.value)
