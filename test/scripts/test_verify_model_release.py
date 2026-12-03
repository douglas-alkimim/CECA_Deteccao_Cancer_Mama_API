import json
from pathlib import Path

import pytest

from scripts.verify_model_release import DEFAULT_RELEASE, verify


def test_production_model_release_is_complete_and_self_contained():
    result = verify(DEFAULT_RELEASE)
    assert result["status"] == "passed"
    assert result["component_count"] == 3
    assert result["external_paths"] == 0


def test_verifier_rejects_external_manifest_path(tmp_path):
    release = tmp_path / "release"
    release.mkdir()
    for source in DEFAULT_RELEASE.rglob("*"):
        if source.is_file():
            target = release / source.relative_to(DEFAULT_RELEASE)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(source.read_bytes())
    manifest_path = release / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["source"]["data_license_path"] = "../DATA_LICENSE.md"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(ValueError, match="external_path"):
        verify(release)
