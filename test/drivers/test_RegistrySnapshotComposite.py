import copy
import hashlib
import json

import pytest

from src.drivers.RegistrySnapshot import RegistrySnapshot


def _snapshot():
    manifest = json.loads(open("artifacts/models/breakhis-three-model-v3-20261129/manifest.json", encoding="utf-8").read())
    value = {
        "schema_version": 2, "pre_diagnosis_version": manifest["model_version"],
        "bundle_id": manifest["bundle_id"], "bundle_manifest_sha256": "a" * 64,
        "research_only": True, "test_accessed": False,
        "components": [{key: item[key] for key in item if key != "checkpoint_path"}
                       for item in manifest["components"]],
        "heatmap_config": {"feature_schema_version": "v2", "method": "grad_cam",
                           "normalization": "min_max_per_image", "high_activation_threshold": 0.7,
                           "normalization_epsilon": 1e-12},
        "numeric_tolerances": {"score_atol": 0.001, "score_rtol": 0.0001},
        "synthetic": False, "implementation": "three_model_cascade",
    }
    value["model_effective_config_hash"] = RegistrySnapshot.hashConfig(value)
    return value


def test_accepts_closed_composite_snapshot_and_returns_copy():
    value = _snapshot()
    result = RegistrySnapshot.model(value)
    assert result == value and result is not value


def test_rejects_changed_component_order_and_hash_drift():
    value = _snapshot()
    changed = copy.deepcopy(value)
    changed["components"].reverse()
    with pytest.raises(ValueError, match="registry_snapshot_invalid"):
        RegistrySnapshot.model(changed)
    changed = copy.deepcopy(value)
    changed["bundle_id"] = "other-bundle"
    with pytest.raises(ValueError, match="registry_snapshot_invalid"):
        RegistrySnapshot.model(changed)
