"""Closed registry snapshots and canonical JSON (UTF-8, sorted keys, compact).

Array order is significant. File hashes are supplied by the loaded classifier,
never recomputed from normalized JSON or replaced by an effective-config hash.
This module never reads checkpoints, environment variables or clinical inputs.
"""
import copy
import hashlib
import json
import math
import re
from urllib.parse import urlsplit


class RegistrySnapshot:
    MODEL_KEYS = frozenset({
        "schema_version", "pre_diagnosis_version", "model_config_hash",
        "model_effective_config_hash", "checkpoint_hash", "architecture", "output_type",
        "positive_class_id", "classes", "heatmap_config", "preprocessing",
        "class_mapping_source", "synthetic", "implementation",
    })
    TEXTUAL_KEYS = frozenset({"llm_version", "prompt_version", "prompt_hash",
        "provider_requested", "model_requested", "timeout_seconds", "reasoning_effort",
        "config_hash", "implementation", "base_url", "organization_configured",
        "project_configured", "max_retries", "max_completion_tokens", "extra_header_names",
        "user_agent", "session_header_name"})
    COMPOSITE_KEYS = frozenset({
        "schema_version", "pre_diagnosis_version", "bundle_id", "bundle_manifest_sha256",
        "model_effective_config_hash", "research_only", "test_accessed", "components",
        "heatmap_config", "numeric_tolerances", "synthetic", "implementation",
    })

    @staticmethod
    def canonical(value: dict) -> str:
        try:
            return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
        except (ValueError, TypeError, RecursionError):
            raise ValueError("registry_snapshot_invalid") from None

    @classmethod
    def hashConfig(cls, value: dict) -> str:
        return hashlib.sha256(cls.canonical(value).encode("utf-8")).hexdigest()

    @staticmethod
    def identifier(value: str, maximum: int = 128) -> str:
        if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", value) or len(value) > maximum:
            raise ValueError("registry_identifier_invalid")
        return value

    @staticmethod
    def version(value: str) -> str:
        """Match the product JSON contract; do not normalize a logical version."""
        if not isinstance(value, str) or not value.strip() or len(value) > 64:
            raise ValueError("registry_version_invalid")
        return value

    @staticmethod
    def sha256(value: str) -> str:
        if not isinstance(value, str) or re.fullmatch(r"[0-9a-f]{64}", value) is None:
            raise ValueError("registry_snapshot_invalid")
        return value

    @classmethod
    def _safeData(cls, value) -> None:
        if isinstance(value, dict):
            for key, item in value.items():
                cls._safeData(key)
                cls._safeData(item)
        elif isinstance(value, list):
            for item in value:
                cls._safeData(item)
        elif isinstance(value, str):
            if (len(value) > 2000 or any(ord(char) < 32 for char in value)
                    or re.search(r"(?i)(https?://|data:|[a-z]:[/\\]|\\\\|/home/|/tmp/|/app/|/etc/|/users/|-----BEGIN)", value)):
                raise ValueError("registry_snapshot_invalid")
        elif value is not None and type(value) not in {bool, int, float}:
            raise ValueError("registry_snapshot_invalid")
        elif type(value) is float and not math.isfinite(value):
            raise ValueError("registry_snapshot_invalid")

    @classmethod
    def model(cls, snapshot: dict) -> dict:
        if isinstance(snapshot, dict) and snapshot.get("schema_version") == 2:
            return cls.compositeModel(snapshot)
        if not isinstance(snapshot, dict) or set(snapshot) - cls.MODEL_KEYS:
            raise ValueError("registry_snapshot_invalid")
        cls._safeData({key: value for key, value in snapshot.items() if key != "pre_diagnosis_version"})
        if snapshot.get("schema_version") != 1:
            raise ValueError("registry_snapshot_invalid")
        version = cls.version(snapshot.get("pre_diagnosis_version"))
        if version == "v0" and snapshot == cls.legacyModel():
            return copy.deepcopy(snapshot)
        for key in ("model_config_hash", "model_effective_config_hash", "checkpoint_hash"):
            cls.sha256(snapshot.get(key))
        if snapshot.get("architecture") not in {"convnext_small", "resnext50_32x4d"} or snapshot.get("output_type") not in {"one_logit", "class_logits"}:
            raise ValueError("registry_snapshot_invalid")
        classes = snapshot.get("classes")
        if not isinstance(classes, list) or len(classes) < 2:
            raise ValueError("registry_snapshot_invalid")
        ids = []
        for item in classes:
            if (not isinstance(item, dict) or set(item) - {"id", "label", "binary", "description"}
                    or not {"id", "label", "binary"} <= set(item)
                    or item["binary"] not in {"benigno", "maligno"}
                    or any(not isinstance(item[key], str) or not item[key].strip() for key in item)):
                raise ValueError("registry_snapshot_invalid")
            ids.append(item["id"])
        if len(ids) != len(set(ids)) or (snapshot["output_type"] == "one_logit" and (len(ids) != 2 or snapshot.get("positive_class_id") not in ids)):
            raise ValueError("registry_snapshot_invalid")
        nested = {
            "heatmap_config": {"feature_schema_version", "normalization", "high_activation_threshold", "normalization_epsilon"},
            "preprocessing": {"color_space", "resize", "interpolation", "mean", "std"},
        }
        for key, keys in nested.items():
            if key not in snapshot or not isinstance(snapshot[key], dict) or set(snapshot[key]) != keys:
                raise ValueError("registry_snapshot_invalid")
        cls.canonical(snapshot)
        return copy.deepcopy(snapshot)

    @classmethod
    def compositeModel(cls, snapshot: dict) -> dict:
        if not isinstance(snapshot, dict) or set(snapshot) != cls.COMPOSITE_KEYS:
            raise ValueError("registry_snapshot_invalid")
        cls._safeData({key: value for key, value in snapshot.items() if key != "pre_diagnosis_version"})
        cls.version(snapshot.get("pre_diagnosis_version"))
        cls.identifier(snapshot.get("bundle_id"), maximum=64)
        for key in ("bundle_manifest_sha256", "model_effective_config_hash"):
            cls.sha256(snapshot.get(key))
        if (snapshot.get("research_only") is not True or snapshot.get("test_accessed") is not False
                or snapshot.get("synthetic") is not False or snapshot.get("implementation") != "three_model_cascade"):
            raise ValueError("registry_snapshot_invalid")
        components = snapshot.get("components")
        roles = ("binary", "benign_branch", "malignant_branch")
        component_keys = {"role", "architecture", "checkpoint_sha256", "output_type", "positive_class_id",
                          "classes", "unknown_class_id", "preprocessing", "gradcam_target_layer"}
        if not isinstance(components, list) or len(components) != 3:
            raise ValueError("registry_snapshot_invalid")
        for role, component in zip(roles, components):
            if not isinstance(component, dict) or set(component) != component_keys or component.get("role") != role:
                raise ValueError("registry_snapshot_invalid")
            cls.sha256(component.get("checkpoint_sha256"))
            if component.get("architecture") not in {"resnext50_32x4d", "densenet121"}:
                raise ValueError("registry_snapshot_invalid")
            classes = component.get("classes")
            if (not isinstance(classes, list) or not classes
                    or any(not isinstance(item, dict) or set(item) != {"id", "label"}
                           or not all(isinstance(item[key], str) and item[key].strip() for key in item)
                           for item in classes)):
                raise ValueError("registry_snapshot_invalid")
        heatmap = snapshot.get("heatmap_config")
        numeric = snapshot.get("numeric_tolerances")
        if (not isinstance(heatmap, dict)
                or set(heatmap) != {"feature_schema_version", "method", "normalization",
                                    "high_activation_threshold", "normalization_epsilon"}
                or heatmap.get("feature_schema_version") not in {"v2", "v3"} or heatmap.get("method") != "grad_cam"
                or heatmap.get("normalization") != "min_max_per_image"
                or not isinstance(numeric, dict) or set(numeric) != {"score_atol", "score_rtol"}):
            raise ValueError("registry_snapshot_invalid")
        canonical = {key: copy.deepcopy(value) for key, value in snapshot.items()
                     if key != "model_effective_config_hash"}
        if cls.hashConfig(canonical) != snapshot["model_effective_config_hash"]:
            raise ValueError("registry_snapshot_invalid")
        cls.canonical(snapshot)
        return copy.deepcopy(snapshot)

    @staticmethod
    def legacyModel() -> dict:
        return {"schema_version": 1, "pre_diagnosis_version": "v0", "implementation": "legacy_mock", "synthetic": True}

    @classmethod
    def textual(cls, snapshot: dict) -> dict:
        if not isinstance(snapshot, dict) or set(snapshot) - cls.TEXTUAL_KEYS:
            raise ValueError("registry_snapshot_invalid")
        cls._safeData({key: value for key, value in snapshot.items() if key != "base_url"})
        if snapshot.get("llm_version") not in {"v1", "v2", "v3"} or snapshot.get("prompt_version") != snapshot["llm_version"]:
            raise ValueError("registry_snapshot_invalid")
        if snapshot.get("provider_requested") not in {"template", "ollama", "gemini", "codex", "openai"}:
            raise ValueError("registry_snapshot_invalid")
        if snapshot["llm_version"] == "v1" and snapshot["provider_requested"] != "template":
            raise ValueError("registry_snapshot_invalid")
        if snapshot["provider_requested"] == "openai":
            if snapshot["llm_version"] != "v3":
                raise ValueError("registry_snapshot_invalid")
            try:
                base_url = snapshot.get("base_url")
                parsed = urlsplit(base_url)
                valid_url = (isinstance(base_url, str) and parsed.scheme in {"http", "https"}
                             and bool(parsed.hostname) and parsed.username is None and parsed.password is None
                             and not parsed.query and not parsed.fragment)
                parsed.port
            except (TypeError, ValueError):
                valid_url = False
            headers = snapshot.get("extra_header_names")
            if (not valid_url or type(snapshot.get("organization_configured")) is not bool
                    or type(snapshot.get("project_configured")) is not bool
                    or type(snapshot.get("max_retries")) is not int or snapshot["max_retries"] < 0
                    or type(snapshot.get("max_completion_tokens")) is not int
                    or snapshot["max_completion_tokens"] <= 0
                    or not isinstance(headers, list) or headers != sorted(set(headers))
                    or any(not isinstance(name, str) or not name for name in headers)
                    or not isinstance(snapshot.get("user_agent"), str)
                    or not snapshot["user_agent"]):
                raise ValueError("registry_snapshot_invalid")
        elif any(key in snapshot for key in {
            "base_url", "organization_configured", "project_configured", "max_retries",
            "max_completion_tokens", "extra_header_names", "user_agent", "session_header_name",
        }):
            raise ValueError("registry_snapshot_invalid")
        for key in ("prompt_hash", "config_hash"):
            cls.sha256(snapshot.get(key))
        if snapshot["provider_requested"] == "codex" and (snapshot.get("model_requested") != "gpt-5.6-luna" or snapshot.get("reasoning_effort") != "low"):
            raise ValueError("registry_snapshot_invalid")
        cls.canonical(snapshot)
        return copy.deepcopy(snapshot)
