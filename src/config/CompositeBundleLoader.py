"""Strict, path-confined loader for immutable three-model bundles."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path


class CompositeBundleLoader:
    """Validate active marker, public registry and private manifest before torch.

    The returned structure contains resolved checkpoint paths for the worker only.
    Registry and snapshot projections must never expose those paths.
    """

    _MARKER_KEYS = frozenset({
        "schema_version", "bundle_id", "model_version", "manifest_sha256", "registry_sha256",
    })
    _REGISTRY_KEYS = frozenset({
        "schema_version", "bundle_id", "model_version", "manifest_sha256", "research_only",
        "test_accessed", "components",
    })
    _MANIFEST_KEYS = frozenset({
        "schema_version", "bundle_id", "model_version", "research_only", "test_accessed",
        "freeze_sha256", "source", "components",
    })
    _COMPONENT_KEYS = frozenset({
        "role", "architecture", "checkpoint_path", "checkpoint_sha256", "output_type",
        "positive_class_id", "classes", "unknown_class_id", "preprocessing",
        "gradcam_target_layer",
    })
    _PUBLIC_COMPONENT_KEYS = _COMPONENT_KEYS - {"checkpoint_path"}
    _ROLES = ("binary", "benign_branch", "malignant_branch")
    _ARCHITECTURES = {"resnext50_32x4d", "densenet121"}
    _TARGETS = {"backbone.layer4", "features.denseblock4"}
    _BUNDLE_RE = re.compile(r"[a-z0-9][a-z0-9-]{0,63}")
    _VERSION_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")
    _SHA_RE = re.compile(r"[0-9a-f]{64}")

    @staticmethod
    def _uniqueObject(pairs: list[tuple]) -> dict:
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("bundle_manifest_invalid")
            result[key] = value
        return result

    @classmethod
    def _readJson(cls, path: Path) -> tuple[dict, bytes]:
        try:
            raw = path.read_bytes()
            value = json.loads(raw.decode("utf-8"), object_pairs_hook=cls._uniqueObject)
        except (OSError, UnicodeError, json.JSONDecodeError, ValueError):
            raise ValueError("bundle_manifest_invalid") from None
        if not isinstance(value, dict):
            raise ValueError("bundle_manifest_invalid")
        return value, raw

    @classmethod
    def _sha(cls, value: object) -> str:
        if not isinstance(value, str) or cls._SHA_RE.fullmatch(value) is None:
            raise ValueError("bundle_manifest_invalid")
        return value

    @classmethod
    def _identifier(cls, value: object, *, bundle: bool = False) -> str:
        pattern = cls._BUNDLE_RE if bundle else cls._VERSION_RE
        if not isinstance(value, str) or pattern.fullmatch(value) is None:
            raise ValueError("bundle_manifest_invalid")
        return value

    @staticmethod
    def _canonical(value: object) -> bytes:
        try:
            return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                              allow_nan=False).encode("utf-8")
        except (TypeError, ValueError, RecursionError):
            raise ValueError("bundle_manifest_invalid") from None

    @classmethod
    def _safeCheckpoint(cls, bundle_dir: Path, relative: object) -> Path:
        if (not isinstance(relative, str) or not relative or "\\" in relative
                or relative.startswith("/") or Path(relative).is_absolute()):
            raise ValueError("bundle_path_invalid")
        parts = Path(relative).parts
        if any(part in {"", ".", ".."} for part in parts):
            raise ValueError("bundle_path_invalid")
        candidate = bundle_dir.joinpath(*parts)
        try:
            resolved_bundle = bundle_dir.resolve(strict=True)
            # Symlinks are forbidden even when their final target stays inside the root.
            cursor = resolved_bundle
            for part in parts:
                cursor = cursor / part
                if cursor.is_symlink():
                    raise ValueError("bundle_path_invalid")
            resolved = candidate.resolve(strict=True)
            resolved.relative_to(resolved_bundle)
        except (OSError, RuntimeError, ValueError):
            raise ValueError("bundle_path_invalid") from None
        if not resolved.is_file():
            raise ValueError("bundle_path_invalid")
        return resolved

    @classmethod
    def _classes(cls, value: object, expected: int) -> list[dict]:
        if not isinstance(value, list) or len(value) != expected:
            raise ValueError("bundle_manifest_invalid")
        result, identifiers = [], set()
        for item in value:
            if not isinstance(item, dict) or set(item) != {"id", "label"}:
                raise ValueError("bundle_manifest_invalid")
            identifier, label = item.get("id"), item.get("label")
            if (not isinstance(identifier, str) or not identifier or len(identifier) > 128
                    or identifier in identifiers or not isinstance(label, str) or not label.strip()
                    or len(label) > 512):
                raise ValueError("bundle_manifest_invalid")
            identifiers.add(identifier)
            result.append({"id": identifier, "label": label})
        return result

    @classmethod
    def _component(cls, value: object, role: str, bundle_dir: Path) -> tuple[dict, Path]:
        if not isinstance(value, dict) or set(value) != cls._COMPONENT_KEYS or value.get("role") != role:
            raise ValueError("bundle_manifest_invalid")
        architecture = value.get("architecture")
        if architecture not in cls._ARCHITECTURES:
            raise ValueError("bundle_manifest_invalid")
        expected_arch = "densenet121" if role == "malignant_branch" else "resnext50_32x4d"
        if architecture != expected_arch:
            raise ValueError("bundle_manifest_invalid")
        expected_count = {"binary": 2, "benign_branch": 3, "malignant_branch": 4}[role]
        classes = cls._classes(value.get("classes"), expected_count)
        class_ids = [item["id"] for item in classes]
        if role == "binary":
            if (class_ids != ["benigno", "maligno"] or value.get("output_type") != "one_logit"
                    or value.get("positive_class_id") != "maligno" or value.get("unknown_class_id") is not None):
                raise ValueError("bundle_manifest_invalid")
        elif (value.get("output_type") != "class_logits" or value.get("positive_class_id") is not None
              or value.get("unknown_class_id") != "desconhecido" or class_ids[-1] != "desconhecido"):
            raise ValueError("bundle_manifest_invalid")
        preprocessing = value.get("preprocessing")
        if (not isinstance(preprocessing, dict)
                or set(preprocessing) != {"color_space", "resize", "interpolation", "mean", "std"}
                or preprocessing.get("color_space") != "RGB" or preprocessing.get("resize") != [224, 224]
                or preprocessing.get("interpolation") != "bilinear"
                or preprocessing.get("mean") != [0.485, 0.456, 0.406]
                or preprocessing.get("std") != [0.229, 0.224, 0.225]):
            raise ValueError("bundle_manifest_invalid")
        target = value.get("gradcam_target_layer")
        expected_target = "features.denseblock4" if architecture == "densenet121" else "backbone.layer4"
        if target != expected_target or target not in cls._TARGETS:
            raise ValueError("bundle_manifest_invalid")
        checkpoint = cls._safeCheckpoint(bundle_dir, value.get("checkpoint_path"))
        expected_hash = cls._sha(value.get("checkpoint_sha256"))
        try:
            with checkpoint.open("rb") as stream:
                actual_hash = hashlib.file_digest(stream, "sha256").hexdigest()
        except OSError:
            raise ValueError("bundle_checkpoint_invalid") from None
        if actual_hash != expected_hash:
            raise ValueError("bundle_checkpoint_hash_mismatch")
        normalized = dict(value)
        normalized["classes"] = classes
        normalized["preprocessing"] = dict(preprocessing)
        return normalized, checkpoint

    @classmethod
    def loadActiveBundle(cls, root: str | Path) -> dict:
        try:
            root_path = Path(root).resolve(strict=True)
        except (OSError, RuntimeError):
            raise ValueError("bundle_root_invalid") from None
        marker, marker_raw = cls._readJson(root_path / "active.json")
        if set(marker) != cls._MARKER_KEYS or marker.get("schema_version") != 1:
            raise ValueError("bundle_manifest_invalid")
        bundle_id = cls._identifier(marker.get("bundle_id"), bundle=True)
        version = cls._identifier(marker.get("model_version"))
        manifest_hash, registry_hash = cls._sha(marker.get("manifest_sha256")), cls._sha(marker.get("registry_sha256"))

        registry, registry_raw = cls._readJson(root_path / "registry" / f"{bundle_id}.json")
        if hashlib.sha256(registry_raw).hexdigest() != registry_hash:
            raise ValueError("bundle_registry_hash_mismatch")
        if (set(registry) != cls._REGISTRY_KEYS or registry.get("schema_version") != 1
                or registry.get("bundle_id") != bundle_id or registry.get("model_version") != version
                or registry.get("manifest_sha256") != manifest_hash):
            raise ValueError("bundle_registry_invalid")

        bundle_dir = root_path / "versions" / bundle_id
        manifest, manifest_raw = cls._readJson(bundle_dir / "manifest.json")
        if hashlib.sha256(manifest_raw).hexdigest() != manifest_hash:
            raise ValueError("bundle_manifest_hash_mismatch")
        if (set(manifest) != cls._MANIFEST_KEYS or manifest.get("schema_version") != 1
                or manifest.get("bundle_id") != bundle_id or manifest.get("model_version") != version
                or manifest.get("research_only") is not True or manifest.get("test_accessed") is not False):
            raise ValueError("bundle_manifest_invalid")
        cls._sha(manifest.get("freeze_sha256"))
        if not isinstance(manifest.get("source"), dict):
            raise ValueError("bundle_manifest_invalid")
        components = manifest.get("components")
        if not isinstance(components, list) or len(components) != 3:
            raise ValueError("bundle_manifest_invalid")
        normalized, paths = [], {}
        for role, component in zip(cls._ROLES, components):
            item, path = cls._component(component, role, bundle_dir)
            normalized.append(item)
            paths[role] = path
        public_components = [{key: component[key] for key in cls._PUBLIC_COMPONENT_KEYS}
                             for component in normalized]
        expected_public = {
            "schema_version": 1, "bundle_id": bundle_id, "model_version": version,
            "manifest_sha256": manifest_hash, "research_only": True, "test_accessed": False,
            "components": public_components,
        }
        if registry != expected_public:
            raise ValueError("bundle_registry_invalid")
        return {
            "root": root_path, "bundle_dir": bundle_dir, "marker": dict(marker),
            "marker_sha256": hashlib.sha256(marker_raw).hexdigest(), "manifest": dict(manifest),
            "manifest_sha256": manifest_hash, "registry": dict(registry), "checkpoint_paths": paths,
        }

    @classmethod
    def loadActiveMetadata(cls, root: str | Path) -> dict:
        """Validate the API-visible marker/registry without opening bundle weights."""
        try:
            root_path = Path(root).resolve(strict=True)
        except (OSError, RuntimeError):
            raise ValueError("bundle_root_invalid") from None
        marker, _ = cls._readJson(root_path / "active.json")
        if set(marker) != cls._MARKER_KEYS or marker.get("schema_version") != 1:
            raise ValueError("bundle_manifest_invalid")
        bundle_id = cls._identifier(marker.get("bundle_id"), bundle=True)
        version = cls._identifier(marker.get("model_version"))
        manifest_hash = cls._sha(marker.get("manifest_sha256"))
        registry_hash = cls._sha(marker.get("registry_sha256"))
        registry, raw = cls._readJson(root_path / "registry" / f"{bundle_id}.json")
        if (hashlib.sha256(raw).hexdigest() != registry_hash or set(registry) != cls._REGISTRY_KEYS
                or registry.get("schema_version") != 1 or registry.get("bundle_id") != bundle_id
                or registry.get("model_version") != version or registry.get("manifest_sha256") != manifest_hash
                or registry.get("research_only") is not True or registry.get("test_accessed") is not False):
            raise ValueError("bundle_registry_invalid")
        components = registry.get("components")
        if (not isinstance(components, list) or [item.get("role") if isinstance(item, dict) else None
                                                for item in components] != list(cls._ROLES)
                or any(set(item) != cls._PUBLIC_COMPONENT_KEYS for item in components)):
            raise ValueError("bundle_registry_invalid")
        return {"marker": dict(marker), "registry": dict(registry)}

    @classmethod
    def publicRegistry(cls, manifest: dict, manifest_sha256: str) -> dict:
        """Build the exact sanitized registry used by the preparation script/tests."""
        if not isinstance(manifest, dict) or not isinstance(manifest.get("components"), list):
            raise ValueError("bundle_manifest_invalid")
        return {
            "schema_version": 1,
            "bundle_id": manifest["bundle_id"],
            "model_version": manifest["model_version"],
            "manifest_sha256": cls._sha(manifest_sha256),
            "research_only": manifest["research_only"],
            "test_accessed": manifest["test_accessed"],
            "components": [
                {key: item[key] for key in cls._PUBLIC_COMPONENT_KEYS}
                for item in manifest["components"]
            ],
        }

    @classmethod
    def canonicalBytes(cls, value: object) -> bytes:
        return cls._canonical(value) + b"\n"
