import copy

import pytest

from src.drivers.ImpleLoadedInferenceRegistryDriver import ImpleLoadedInferenceRegistryDriver
from src.drivers.ImpleMockInferenceDriver import ImpleMockInferenceDriver
from src.dto.RunInferenceDriverDTO import RunInferenceDriverDTO
from test.drivers.registry_fixtures import LoadedInference, modelSnapshot


def test_selection_reuses_loaded_instance_without_reload_or_inference_during_resolution():
    first = LoadedInference()
    second = LoadedInference(modelSnapshot("synthetic-v2"))
    registry = ImpleLoadedInferenceRegistryDriver({"synthetic-v1": first, "synthetic-v2": second})
    snapshot = registry.getModelSnapshot("synthetic-v1")
    for _ in range(2):
        selected = registry.resolveInferenceDriver("synthetic-v1", snapshot)
        assert selected is first
        selected.runInference(RunInferenceDriverDTO("synthetic-unused", model_version="synthetic-v1"))
    assert first.load_count == 1 and first.calls == 2
    assert second.calls == 0


def test_unknown_missing_mismatch_and_loaded_drift_never_fall_back():
    loaded = LoadedInference()
    registry = ImpleLoadedInferenceRegistryDriver({"synthetic-v1": loaded})
    with pytest.raises(ValueError, match="invalid_model_version"):
        registry.resolveInferenceDriver("unknown", None)
    with pytest.raises(ValueError, match="model_snapshot_required"):
        registry.resolveInferenceDriver("synthetic-v1", None)
    snapshot = registry.getModelSnapshot("synthetic-v1")
    bad = copy.deepcopy(snapshot)
    bad["checkpoint_hash"] = "f" * 64
    with pytest.raises(ValueError, match="model_snapshot_mismatch"):
        registry.resolveInferenceDriver("synthetic-v1", bad)
    loaded.snapshot["heatmap_config"]["high_activation_threshold"] = 0.9
    with pytest.raises(ValueError, match="model_snapshot_mismatch"):
        registry.resolveInferenceDriver("synthetic-v1", snapshot)
    assert loaded.calls == 0


def test_combined_snapshot_and_defensive_copy():
    driver = LoadedInference()
    registry = ImpleLoadedInferenceRegistryDriver({"synthetic-v1": driver})
    snapshot = registry.getModelSnapshot("synthetic-v1")
    assert registry.resolveInferenceDriver("synthetic-v1", {**snapshot, "textual_config": {"llm_version": "v2"}}) is driver
    snapshot["classes"][0]["label"] = "Mutated"
    assert registry.getModelSnapshot("synthetic-v1")["classes"][0]["label"] == "A"


def test_restart_same_version_preserves_accepted_old_snapshot_and_rejects_it():
    original = LoadedInference()
    old = ImpleLoadedInferenceRegistryDriver({"synthetic-v1": original}).getModelSnapshot("synthetic-v1")
    new = copy.deepcopy(old)
    new["checkpoint_hash"] = "a" * 64
    restarted = LoadedInference(new)
    registry = ImpleLoadedInferenceRegistryDriver({"synthetic-v1": restarted})
    with pytest.raises(ValueError, match="model_snapshot_mismatch"):
        registry.resolveInferenceDriver("synthetic-v1", old)
    assert old["checkpoint_hash"] != new["checkpoint_hash"]
    assert registry.resolveInferenceDriver("synthetic-v1", new) is restarted


def test_legacy_mock_is_explicit_and_other_version_binding_rejected():
    legacy = ImpleMockInferenceDriver()
    registry = ImpleLoadedInferenceRegistryDriver({"v0": legacy})
    assert registry.resolveInferenceDriver("v0", None) is legacy
    assert registry.getModelSnapshot("v0")["implementation"] == "legacy_mock"
    with pytest.raises(ValueError, match="model_version_mismatch"):
        ImpleLoadedInferenceRegistryDriver({"other": legacy})


def test_product_version_with_unicode_and_spaces_is_preserved():
    version = "modelo á versão 1"
    driver = LoadedInference(modelSnapshot(version))
    registry = ImpleLoadedInferenceRegistryDriver({version: driver})
    snapshot = registry.getModelSnapshot(version)
    assert snapshot["pre_diagnosis_version"] == version
    assert registry.resolveInferenceDriver(version, snapshot) is driver
