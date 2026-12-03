import copy
import hashlib

import pytest

from src.drivers.RegistrySnapshot import RegistrySnapshot
from test.drivers.registry_fixtures import modelSnapshot, textualSnapshot


def test_file_bytes_and_effective_hashes_remain_distinct():
    first, second = modelSnapshot(raw=b'{ "classes": [] }'), modelSnapshot(raw=b'{"classes":[]}')
    assert first["model_config_hash"] == hashlib.sha256(b'{ "classes": [] }').hexdigest()
    assert first["model_config_hash"] != second["model_config_hash"]
    assert first["model_effective_config_hash"] == second["model_effective_config_hash"]
    assert RegistrySnapshot.model(first) == first


def test_canonical_preserves_list_order_and_unicode_but_orders_keys():
    assert RegistrySnapshot.canonical({"b": ["á", "a"], "a": 1}) == '{"a":1,"b":["á","a"]}'
    assert RegistrySnapshot.hashConfig({"b": 1, "a": 2}) == RegistrySnapshot.hashConfig({"a": 2, "b": 1})
    assert RegistrySnapshot.hashConfig({"a": [1, 2]}) != RegistrySnapshot.hashConfig({"a": [2, 1]})


@pytest.mark.parametrize("key,value", [("checkpoint_path", "C:\\clinical\\secret.pth"),
    ("api_key", "SECRET_SENTINEL"), ("payload", {"patient": "PATIENT_SENTINEL"})])
def test_unknown_sensitive_snapshot_fields_are_rejected(key, value):
    snapshot = modelSnapshot()
    snapshot[key] = value
    with pytest.raises(ValueError, match="registry_snapshot_invalid"):
        RegistrySnapshot.model(snapshot)


@pytest.mark.parametrize("sentinel", ["https://private.invalid/patient", "C:\\Users\\private", "/home/secret", "-----BEGIN PRIVATE KEY-----"])
def test_paths_urls_and_key_material_rejected_even_inside_reference_text(sentinel):
    snapshot = modelSnapshot()
    snapshot["classes"][0]["description"] = sentinel
    with pytest.raises(ValueError, match="registry_snapshot_invalid"):
        RegistrySnapshot.model(snapshot)


def test_returned_model_snapshot_is_defensive_and_nested_extras_rejected():
    snapshot = modelSnapshot()
    result = RegistrySnapshot.model(snapshot)
    result["classes"][0]["label"] = "Changed"
    assert snapshot["classes"][0]["label"] == "A"
    snapshot["heatmap_config"]["secret"] = "SENTINEL"
    with pytest.raises(ValueError):
        RegistrySnapshot.model(snapshot)


def test_legacy_snapshot_does_not_fabricate_file_hashes():
    assert RegistrySnapshot.model(RegistrySnapshot.legacyModel())["synthetic"] is True
    assert "model_config_hash" not in RegistrySnapshot.legacyModel()


def test_textual_snapshot_rejects_private_and_invalid_codex_settings():
    snapshot = textualSnapshot()
    assert RegistrySnapshot.textual(snapshot) == snapshot
    with pytest.raises(ValueError):
        RegistrySnapshot.textual({**snapshot, "base_url": "http://private.invalid"})
    with pytest.raises(ValueError):
        RegistrySnapshot.textual({**snapshot, "provider_requested": "codex", "reasoning_effort": "high"})


def test_openai_snapshot_validates_endpoint_and_redacted_configuration():
    config = {
        "prompt_version": "v3", "prompt_hash": "a" * 64,
        "provider_requested": "openai", "model_requested": "synthetic-model",
        "timeout_seconds": 30.0, "base_url": "https://api.openai.com/v1",
        "organization_configured": False, "project_configured": False,
        "max_retries": 2, "max_completion_tokens": 600,
        "extra_header_names": ["x-provider"], "user_agent": "synthetic/1.0",
        "session_header_name": "x-session",
    }
    snapshot = {**config, "llm_version": "v3", "config_hash": RegistrySnapshot.hashConfig(config)}
    assert RegistrySnapshot.textual(snapshot) == snapshot
    with pytest.raises(ValueError, match="registry_snapshot_invalid"):
        RegistrySnapshot.textual({**snapshot, "base_url": "not-a-url"})


@pytest.mark.parametrize("value", [float("nan"), float("inf"), object()])
def test_canonical_rejects_non_json_or_nonfinite_values(value):
    with pytest.raises(ValueError, match="registry_snapshot_invalid"):
        RegistrySnapshot.canonical({"a": value})
