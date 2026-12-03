"""Prepare and atomically select immutable model bundles; never loads torch."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.config.CompositeBundleLoader import CompositeBundleLoader  # noqa: E402


def _read(path: Path) -> tuple[dict, bytes]:
    return CompositeBundleLoader._readJson(path)


def _digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _atomic_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(CompositeBundleLoader.canonicalBytes(value))
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, path)
    except Exception:
        try:
            os.unlink(name)
        except OSError:
            pass
        raise


def _validate_prepared(root: Path, bundle_id: str) -> dict:
    bundle_dir = root / "versions" / bundle_id
    manifest, raw = _read(bundle_dir / "manifest.json")
    if manifest.get("bundle_id") != bundle_id:
        raise ValueError("bundle directory and manifest differ")
    manifest_hash = hashlib.sha256(raw).hexdigest()
    registry_path = root / "registry" / f"{bundle_id}.json"
    registry, registry_raw = _read(registry_path)
    expected = CompositeBundleLoader.publicRegistry(manifest, manifest_hash)
    if registry != expected:
        raise ValueError("public registry differs from manifest")
    for component in manifest["components"]:
        checkpoint = bundle_dir.joinpath(*Path(component["checkpoint_path"]).parts)
        if _digest(checkpoint) != component["checkpoint_sha256"]:
            raise ValueError(f"checkpoint hash mismatch: {component['role']}")
    return {
        "schema_version": 1,
        "bundle_id": bundle_id,
        "model_version": manifest["model_version"],
        "manifest_sha256": manifest_hash,
        "registry_sha256": hashlib.sha256(registry_raw).hexdigest(),
    }


def prepare(args) -> None:
    source = Path(args.source).resolve(strict=True)
    root = Path(args.root).resolve()
    manifest_path = Path(args.manifest).resolve(strict=True)
    manifest, manifest_raw = _read(manifest_path)
    bundle_id = manifest["bundle_id"]
    target = root / "versions" / bundle_id
    if target.exists():
        raise FileExistsError(f"bundle already exists: {target}")
    checkpoints = []
    required = len(manifest_raw)
    for component in manifest["components"]:
        relative = Path(component["checkpoint_path"])
        path = source.joinpath(*relative.parts).resolve(strict=True)
        path.relative_to(source)
        if _digest(path) != component["checkpoint_sha256"]:
            raise ValueError(f"source hash mismatch: {component['role']}")
        checkpoints.append((relative, path))
        required += path.stat().st_size
    free = shutil.disk_usage(root.parent if root.parent.exists() else ROOT).free
    if free < max(required + required // 10, required + 64 * 1024 * 1024):
        raise OSError("insufficient free space for atomic bundle preparation")
    (root / "versions").mkdir(parents=True, exist_ok=True)
    (root / "registry").mkdir(parents=True, exist_ok=True)
    temp = Path(tempfile.mkdtemp(prefix=f".{bundle_id}.", dir=root / "versions"))
    try:
        for relative, source_path in checkpoints:
            destination = temp.joinpath(*relative.parts)
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source_path, destination)
            if _digest(destination) != _digest(source_path):
                raise OSError(f"copied checkpoint differs: {relative}")
        (temp / "manifest.json").write_bytes(manifest_raw)
        os.replace(temp, target)
        manifest_hash = hashlib.sha256(manifest_raw).hexdigest()
        registry = CompositeBundleLoader.publicRegistry(manifest, manifest_hash)
        _atomic_json(root / "registry" / f"{bundle_id}.json", registry)
        marker = _validate_prepared(root, bundle_id)
        print(json.dumps({"prepared": True, **marker}, sort_keys=True))
    except Exception:
        if temp.exists():
            shutil.rmtree(temp)
        if target.exists() and not (root / "registry" / f"{bundle_id}.json").exists():
            shutil.rmtree(target)
        raise


def activate(args) -> None:
    root = Path(args.root).resolve(strict=True)
    marker = _validate_prepared(root, args.bundle_id)
    active = root / "active.json"
    previous = root / "active.previous.json"
    if active.exists():
        current, _ = _read(active)
        _atomic_json(previous, current)
    else:
        _atomic_json(previous, {"schema_version": 1, "disabled": True})
    _atomic_json(active, marker)
    CompositeBundleLoader.loadActiveBundle(root)
    print(json.dumps({"activated": True, **marker}, sort_keys=True))


def rollback(args) -> None:
    root = Path(args.root).resolve(strict=True)
    previous = root / "active.previous.json"
    marker, _ = _read(previous)
    active = root / "active.json"
    current, _ = _read(active)
    if marker == {"schema_version": 1, "disabled": True}:
        _atomic_json(active, marker)
        _atomic_json(previous, current)
        print(json.dumps({"rolled_back": True, "bundle_enabled": False}, sort_keys=True))
        return
    verified = _validate_prepared(root, marker["bundle_id"])
    if marker != verified:
        raise ValueError("previous marker no longer matches its immutable bundle")
    _atomic_json(active, marker)
    _atomic_json(previous, current)
    CompositeBundleLoader.loadActiveBundle(root)
    print(json.dumps({"rolled_back": True, **marker}, sort_keys=True))


def ensure(args) -> None:
    """Create and activate the configured bundle when the runtime cache is empty."""
    source = Path(args.source).resolve(strict=True)
    root = Path(args.root).resolve()
    manifest_path = Path(args.manifest).resolve(strict=True)
    manifest, _ = _read(manifest_path)
    bundle_id = manifest["bundle_id"]
    active = root / "active.json"
    if active.is_file():
        marker, _ = _read(active)
        if marker.get("bundle_id") == bundle_id and marker == _validate_prepared(root, bundle_id):
            CompositeBundleLoader.loadActiveBundle(root)
            print(json.dumps({"ensured": True, "reused": True, **marker}, sort_keys=True))
            return
    if not (root / "versions" / bundle_id).exists():
        prepare(argparse.Namespace(source=str(source), root=str(root), manifest=str(manifest_path)))
    else:
        _validate_prepared(root, bundle_id)
    activate(argparse.Namespace(bundle_id=bundle_id, root=str(root)))
    marker, _ = _read(root / "active.json")
    print(json.dumps({"ensured": True, "reused": False, **marker}, sort_keys=True))


def main() -> int:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    prepare_parser = sub.add_parser("prepare")
    release = Path(os.environ.get(
        "MODEL_BUNDLE_SOURCE",
        ROOT / "artifacts" / "models" / "breakhis-three-model-v3-20261129",
    ))
    active_manifest = Path(os.environ.get(
        "MODEL_BUNDLE_MANIFEST",
        ROOT / "src" / "resources" / "bundles" / "breakhis-three-model-v3-20261202.json",
    ))
    runtime_root = Path(os.environ.get(
        "MODEL_BUNDLE_ROOT", ROOT / ".runtime" / "model-bundles"
    ))
    prepare_parser.add_argument("--source", default=str(release))
    prepare_parser.add_argument("--root", default=str(runtime_root))
    prepare_parser.add_argument("--manifest", default=str(active_manifest))
    prepare_parser.set_defaults(run=prepare)
    ensure_parser = sub.add_parser("ensure")
    ensure_parser.add_argument("--source", default=str(release))
    ensure_parser.add_argument("--root", default=str(runtime_root))
    ensure_parser.add_argument("--manifest", default=str(active_manifest))
    ensure_parser.set_defaults(run=ensure)
    activate_parser = sub.add_parser("activate")
    activate_parser.add_argument("bundle_id")
    activate_parser.add_argument("--root", default=str(runtime_root))
    activate_parser.set_defaults(run=activate)
    rollback_parser = sub.add_parser("rollback")
    rollback_parser.add_argument("--root", default=str(runtime_root))
    rollback_parser.set_defaults(run=rollback)
    args = parser.parse_args()
    try:
        args.run(args)
        return 0
    except Exception as exc:
        print(f"model_bundle_error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
