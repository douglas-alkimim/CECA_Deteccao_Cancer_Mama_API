"""Verify the self-contained three-model research release using stdlib only."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_RELEASE = ROOT / "artifacts" / "models" / "breakhis-three-model-v3-20261129"
FORBIDDEN_PREFIXES = ("research-release", "local-research", "model-bundles", "reports")
REQUIRED_FILES = {
    "README.md",
    "manifest.json",
    "SHA256SUMS.txt",
    "docs/DATA_LICENSE.md",
    "docs/PUBLICATION_SCOPE.md",
    "docs/HEATMAP.md",
    "metrics/comparison_val.json",
    "provenance/freeze.json",
    "provenance/provenance.json",
    "provenance/selection_v3.json",
    "provenance/split_master_v5.csv",
}


def digest(path: Path) -> str:
    value = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


def _safe_relative(root: Path, raw: str) -> Path:
    relative = Path(raw.replace("\\", "/"))
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError(f"external_path:{raw}")
    if relative.parts and relative.parts[0].lower() in FORBIDDEN_PREFIXES:
        raise ValueError(f"external_path:{raw}")
    resolved = (root / relative).resolve(strict=True)
    resolved.relative_to(root.resolve(strict=True))
    return resolved


def verify(release: Path) -> dict:
    release = release.resolve(strict=True)
    missing = sorted(name for name in REQUIRED_FILES if not (release / name).is_file())
    if missing:
        raise ValueError(f"missing_files:{','.join(missing)}")

    manifest = json.loads((release / "manifest.json").read_text(encoding="utf-8"))
    if manifest.get("research_only") is not True or manifest.get("test_accessed") is not False:
        raise ValueError("manifest_research_contract_invalid")
    if len(manifest.get("components", [])) != 3:
        raise ValueError("manifest_component_count_invalid")

    checked_components = []
    referenced = []
    source = manifest.get("source", {})
    for key, raw in source.items():
        if key.endswith("_path"):
            referenced.append(_safe_relative(release, raw))
    role_directories = {
        "binary": "binary",
        "benign_branch": "benign",
        "malignant_branch": "malignant",
    }
    for component in manifest["components"]:
        directory = role_directories.get(component.get("role"))
        if directory is None:
            raise ValueError("manifest_component_role_invalid")
        for raw in (
            component["checkpoint_path"],
            f"models/{directory}/config.json",
            f"models/{directory}/run_manifest.json",
        ):
            referenced.append(_safe_relative(release, raw))
        checkpoint = _safe_relative(release, component["checkpoint_path"])
        actual = digest(checkpoint)
        if actual != component["checkpoint_sha256"]:
            raise ValueError(f"checkpoint_hash_mismatch:{component['role']}")
        checked_components.append({"role": component["role"], "sha256": actual})

    sums = {}
    for line in (release / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines():
        expected, separator, raw = line.partition("  ")
        if not separator or len(expected) != 64:
            raise ValueError("sha256sums_format_invalid")
        path = _safe_relative(release, raw)
        if raw in sums or digest(path) != expected:
            raise ValueError(f"sha256sums_mismatch:{raw}")
        sums[raw] = expected
    actual_files = {
        path.relative_to(release).as_posix()
        for path in release.rglob("*")
        if path.is_file() and path.name != "SHA256SUMS.txt"
    }
    if set(sums) != actual_files:
        raise ValueError("sha256sums_inventory_mismatch")

    return {
        "status": "passed",
        "release": str(release),
        "bundle_id": manifest["bundle_id"],
        "model_version": manifest["model_version"],
        "component_count": len(checked_components),
        "components": checked_components,
        "file_count": len(actual_files) + 1,
        "external_paths": 0,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--release", type=Path, default=DEFAULT_RELEASE)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = verify(args.release)
    output = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(output, encoding="utf-8")
    print(output, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
