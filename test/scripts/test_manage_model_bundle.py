from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
from pathlib import Path
from types import SimpleNamespace


ROOT = Path(__file__).resolve().parents[2]
MODULE_PATH = ROOT / "scripts" / "manage_model_bundle.py"
SPEC = importlib.util.spec_from_file_location("manage_model_bundle", MODULE_PATH)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


def _source(tmp_path: Path) -> tuple[Path, Path]:
    source = tmp_path / "source"
    manifest = json.loads(
        (ROOT / "test" / "fixtures" / "breakhis_composite" / "bundle-manifest-v1.json").read_text(
            encoding="utf-8"
        )
    )
    for index, component in enumerate(manifest["components"]):
        relative = Path("models") / component["role"] / "best.pth"
        payload = f"synthetic-{index}".encode()
        target = source / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(payload)
        component["checkpoint_path"] = relative.as_posix()
        component["checkpoint_sha256"] = hashlib.sha256(payload).hexdigest()
    manifest_path = source / "manifest.json"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    return source, manifest_path


def test_ensure_rebuilds_empty_runtime_and_reuses_verified_bundle(tmp_path: Path) -> None:
    source, manifest = _source(tmp_path)
    runtime = tmp_path / "runtime" / "model-bundles"
    args = SimpleNamespace(source=str(source), root=str(runtime), manifest=str(manifest))

    MODULE.ensure(args)
    first_marker = (runtime / "active.json").read_bytes()
    assert len(list((runtime / "versions").rglob("*.pth"))) == 3
    assert (runtime / "registry" / "breakhis-three-model-v3-20261129.json").is_file()

    MODULE.ensure(args)
    assert (runtime / "active.json").read_bytes() == first_marker
    assert len(list((runtime / "versions").rglob("*.pth"))) == 3
