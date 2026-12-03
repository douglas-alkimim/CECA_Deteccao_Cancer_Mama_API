import copy

import pytest

from src.drivers.ImpleLoadedTextualReportRegistryDriver import ImpleLoadedTextualReportRegistryDriver
from src.drivers.ImpleTemplateTextualReportDriver import ImpleTemplateTextualReportDriver
from src.drivers.ImpleOllamaTextualReportDriver import ImpleOllamaTextualReportDriver
from src.drivers.ImpleGeminiTextualReportDriver import ImpleGeminiTextualReportDriver
from src.drivers.ImpleCodexTextualReportDriver import ImpleCodexTextualReportDriver
from src.dto.GenerateTextualReportDriverDTO import GenerateTextualReportDriverDTO
from test.drivers.registry_fixtures import LoadedText, textualSnapshot


def test_same_loaded_text_instance_reused_and_v1_uses_only_template():
    template, new = ImpleTemplateTextualReportDriver(), LoadedText()
    registry = ImpleLoadedTextualReportRegistryDriver({"v1": template, "v2": new})
    snapshot = registry.getTextualSnapshot("v2")
    assert registry.resolveTextualReportDriver("v2", snapshot) is new
    assert registry.resolveTextualReportDriver("v2", {"textual_config": snapshot}) is new
    legacy = registry.resolveTextualReportDriver("v1", None)
    result = legacy.generateReport(GenerateTextualReportDriverDTO(classification="cancer", confidence=0.7, llm_version="v1"))
    assert result.report_generation.provider_effective == "template"
    assert result.report_generation.config_hash == registry.getTextualSnapshot("v1")["config_hash"]
    assert new.calls == 0


def test_unknown_missing_provider_changed_and_loaded_drift_fail_without_call():
    driver = LoadedText()
    registry = ImpleLoadedTextualReportRegistryDriver({"v2": driver})
    old = registry.getTextualSnapshot("v2")
    with pytest.raises(ValueError, match="invalid_llm_version"):
        registry.resolveTextualReportDriver("missing", None)
    with pytest.raises(ValueError, match="textual_snapshot_required"):
        registry.resolveTextualReportDriver("v2", None)
    changed = LoadedText(textualSnapshot("gemini"))
    restarted = ImpleLoadedTextualReportRegistryDriver({"v2": changed})
    with pytest.raises(ValueError, match="textual_config_snapshot_mismatch"):
        restarted.resolveTextualReportDriver("v2", old)
    driver.snapshot["timeout_seconds"] = 15.0
    with pytest.raises(ValueError, match="textual_config_snapshot_mismatch"):
        registry.resolveTextualReportDriver("v2", old)
    assert driver.calls == changed.calls == 0


@pytest.mark.parametrize("provider", ["template", "ollama", "gemini", "codex"])
def test_shipped_loaded_drivers_match_actual_config_without_calls_or_private_data(provider):
    constructors = {
        "template": lambda: ImpleTemplateTextualReportDriver(),
        "ollama": lambda: ImpleOllamaTextualReportDriver("http://127.0.0.1:38111", "synthetic-model"),
        "gemini": lambda: ImpleGeminiTextualReportDriver("synthetic-model", "SECRET_SENTINEL"),
        "codex": lambda: ImpleCodexTextualReportDriver(api_key="SECRET_SENTINEL"),
    }
    driver = constructors[provider]()
    registry = ImpleLoadedTextualReportRegistryDriver({"v2": driver})
    snapshot = registry.getTextualSnapshot("v2")
    assert registry.resolveTextualReportDriver("v2", snapshot) is driver
    assert snapshot["provider_requested"] == provider
    assert "SECRET_SENTINEL" not in str(snapshot)
    assert "base_url" not in snapshot and "http" not in str(snapshot)


def test_endpoint_change_changes_hash_without_publishing_endpoint_and_credentials_do_not():
    first = ImpleOllamaTextualReportDriver("http://127.0.0.1:38111", "synthetic-model")
    second = ImpleOllamaTextualReportDriver("http://127.0.0.1:38112", "synthetic-model")
    snapshots = [ImpleLoadedTextualReportRegistryDriver({"v2": driver}).getTextualSnapshot("v2") for driver in (first, second)]
    assert snapshots[0]["config_hash"] != snapshots[1]["config_hash"]
    a, b = (ImpleGeminiTextualReportDriver("synthetic-model", secret) for secret in ("SECRET_ONE", "SECRET_TWO"))
    assert ImpleLoadedTextualReportRegistryDriver({"v2": a}).getTextualSnapshot("v2") == ImpleLoadedTextualReportRegistryDriver({"v2": b}).getTextualSnapshot("v2")
    first._model = "changed-model"
    with pytest.raises(ValueError, match="textual_config_snapshot_mismatch"):
        ImpleLoadedTextualReportRegistryDriver({"v2": first})


def test_v1_cannot_be_bound_to_remote_driver():
    with pytest.raises(ValueError, match="textual_profile_mismatch"):
        ImpleLoadedTextualReportRegistryDriver({"v1": ImpleOllamaTextualReportDriver("http://127.0.0.1:38111", "synthetic-model")})
