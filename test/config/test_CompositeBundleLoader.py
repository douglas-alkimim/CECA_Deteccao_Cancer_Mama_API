import copy
import hashlib
import json
from pathlib import Path

import pytest

from src.config.CompositeBundleLoader import CompositeBundleLoader


TEMPLATE = Path("artifacts/models/breakhis-three-model-v3-20261129/manifest.json")


def _bundle(tmp_path):
    root = tmp_path / "model-bundles"
    manifest = json.loads(TEMPLATE.read_text(encoding="utf-8"))
    bundle = root / "versions" / manifest["bundle_id"]
    for index, component in enumerate(manifest["components"]):
        checkpoint = bundle / component["checkpoint_path"]
        checkpoint.parent.mkdir(parents=True, exist_ok=True)
        checkpoint.write_bytes(f"checkpoint-{index}".encode())
        component["checkpoint_sha256"] = hashlib.sha256(checkpoint.read_bytes()).hexdigest()
    manifest_path = bundle / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    manifest_hash = hashlib.sha256(manifest_path.read_bytes()).hexdigest()
    registry = CompositeBundleLoader.publicRegistry(manifest, manifest_hash)
    registry_path = root / "registry" / f"{manifest['bundle_id']}.json"
    registry_path.parent.mkdir(parents=True)
    registry_path.write_bytes(CompositeBundleLoader.canonicalBytes(registry))
    marker = {
        "schema_version": 1, "bundle_id": manifest["bundle_id"],
        "model_version": manifest["model_version"], "manifest_sha256": manifest_hash,
        "registry_sha256": hashlib.sha256(registry_path.read_bytes()).hexdigest(),
    }
    (root / "active.json").write_bytes(CompositeBundleLoader.canonicalBytes(marker))
    return root, manifest


def test_loads_strict_active_bundle_and_sanitized_metadata(tmp_path):
    root, manifest = _bundle(tmp_path)
    loaded = CompositeBundleLoader.loadActiveBundle(root)
    assert loaded["manifest"]["bundle_id"] == manifest["bundle_id"]
    assert set(loaded["checkpoint_paths"]) == {"binary", "benign_branch", "malignant_branch"}
    metadata = CompositeBundleLoader.loadActiveMetadata(root)
    assert metadata["registry"]["components"][0].get("checkpoint_path") is None


def test_rejects_checkpoint_tampering(tmp_path):
    root, manifest = _bundle(tmp_path)
    checkpoint = root / "versions" / manifest["bundle_id"] / manifest["components"][0]["checkpoint_path"]
    checkpoint.write_bytes(b"tampered")
    with pytest.raises(ValueError, match="bundle_checkpoint_hash_mismatch"):
        CompositeBundleLoader.loadActiveBundle(root)


def test_rejects_path_traversal_before_reading_checkpoint(tmp_path):
    root, manifest = _bundle(tmp_path)
    manifest_path = root / "versions" / manifest["bundle_id"] / "manifest.json"
    value = copy.deepcopy(manifest)
    value["components"][0]["checkpoint_path"] = "../outside.pth"
    manifest_path.write_text(json.dumps(value), encoding="utf-8")
    marker = json.loads((root / "active.json").read_text())
    marker["manifest_sha256"] = hashlib.sha256(manifest_path.read_bytes()).hexdigest()
    registry = CompositeBundleLoader.publicRegistry(value, marker["manifest_sha256"])
    registry_path = root / "registry" / f"{manifest['bundle_id']}.json"
    registry_path.write_bytes(CompositeBundleLoader.canonicalBytes(registry))
    marker["registry_sha256"] = hashlib.sha256(registry_path.read_bytes()).hexdigest()
    (root / "active.json").write_bytes(CompositeBundleLoader.canonicalBytes(marker))
    with pytest.raises(ValueError, match="bundle_path_invalid"):
        CompositeBundleLoader.loadActiveBundle(root)


def test_v3_label_successor_keeps_checkpoint_hashes_and_changes_only_labels_and_bundle_id():
    predecessor = json.loads(Path("src/resources/bundles/breakhis-three-model-v3-20261129.json").read_text())
    successor = json.loads(Path("src/resources/bundles/breakhis-three-model-v3-20261202.json").read_text())
    assert predecessor["bundle_id"] != successor["bundle_id"]
    assert predecessor["model_version"] == successor["model_version"]
    assert [item["checkpoint_sha256"] for item in predecessor["components"]] == [
        item["checkpoint_sha256"] for item in successor["components"]
    ]
    assert [[item["id"] for item in component["classes"]] for component in predecessor["components"]] == [
        [item["id"] for item in component["classes"]] for component in successor["components"]
    ]
    labels = {item["id"]: item["label"] for component in successor["components"] for item in component["classes"]}
    expected_labels = {"F": "Fibroadenoma", "TA": "Adenoma tubular",
                       "DC": "Carcinoma ductal", "MC": "Carcinoma mucinoso",
                       "PC": "Carcinoma papilar"}
    assert expected_labels.items() <= labels.items()
    release = Path("artifacts/models/breakhis-three-model-v3-20261129")
    for component in successor["components"]:
        with (release / component["checkpoint_path"]).open("rb") as stream:
            assert hashlib.file_digest(stream, "sha256").hexdigest() == component["checkpoint_sha256"]
