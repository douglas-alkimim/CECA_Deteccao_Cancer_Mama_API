"""Local structural configuration only; checkpoint validation belongs to the driver."""

import json
from pathlib import Path


class ModelConfigLoader:
    _FIELDS = frozenset({"schema_version", "model_version", "weights_path", "architecture",
                         "output_type", "positive_class_id", "classes"})
    _CLASS_FIELDS = frozenset({"id", "label", "binary", "description"})

    @staticmethod
    def _uniqueObject(pairs: list[tuple]) -> dict:
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("model_config: duplicate JSON field")
            result[key] = value
        return result

    @staticmethod
    def _string(value: object, field: str, limit: int | None = None) -> str:
        if not isinstance(value, str) or not value.strip() or (limit and len(value) > limit):
            raise ValueError(f"model_config: invalid {field}")
        return value

    def loadConfig(self, config_path: str | Path, checkpoint_path: str | Path | None = None) -> dict:
        """Return a fresh normalized dict, keeping class order and optional descriptions.

        JSON weights paths are relative to the JSON directory. The explicit checkpoint
        fallback is relative to cwd (AppSettings supplies an absolute path). Neither
        weights existence nor contents are inspected here. `auto` is left unresolved
        for the driver to verify against the checkpoint head.
        """
        path = Path(config_path).resolve()
        try:
            config = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=self._uniqueObject)
        except (OSError, UnicodeError, json.JSONDecodeError):
            raise ValueError("model_config: unreadable or invalid JSON") from None
        if not isinstance(config, dict) or config.keys() - self._FIELDS:
            raise ValueError("model_config: expected object with supported fields")
        if type(config.get("schema_version", 1)) is not int or config.get("schema_version", 1) != 1:
            raise ValueError("model_config: unsupported schema_version")
        version = self._string(config.get("model_version"), "model_version", 64)
        architecture = config.get("architecture", "convnext_small")
        if not isinstance(architecture, str) or architecture not in {"convnext_small", "resnext50_32x4d"}:
            raise ValueError("model_config: unsupported architecture")
        output_type = config.get("output_type", "auto")
        if not isinstance(output_type, str) or output_type not in {"auto", "one_logit", "class_logits"}:
            raise ValueError("model_config: invalid output_type")
        classes = config.get("classes")
        if not isinstance(classes, list) or len(classes) < 2:
            raise ValueError("model_config: at least two classes required")
        normalized = []
        ids = set()
        for item in classes:
            if not isinstance(item, dict) or item.keys() - self._CLASS_FIELDS:
                raise ValueError("model_config: invalid class fields")
            class_id = self._string(item.get("id"), "class id", 128)
            label = self._string(item.get("label"), "class label", 2000)
            binary = item.get("binary")
            if not isinstance(binary, str) or binary not in {"benigno", "maligno"}:
                raise ValueError("model_config: invalid class binary")
            if class_id in ids:
                raise ValueError("model_config: duplicate class id")
            ids.add(class_id)
            entry = {"id": class_id, "label": label, "binary": binary}
            if "description" in item:
                entry["description"] = self._string(item["description"], "class description", 2000)
            normalized.append(entry)
        positive = config.get("positive_class_id")
        if positive is not None:
            self._string(positive, "positive_class_id", 128)
            if positive not in ids or len(classes) != 2 or output_type == "class_logits":
                raise ValueError("model_config: incompatible positive_class_id")
        if output_type == "one_logit":
            if len(classes) != 2:
                raise ValueError("model_config: one_logit requires two classes")
            positive = positive or normalized[1]["id"]
        if "weights_path" in config:
            weights = Path(self._string(config["weights_path"], "weights_path"))
            weights = weights if weights.is_absolute() else path.parent / weights
        elif checkpoint_path is not None:
            weights = Path(self._string(str(checkpoint_path), "checkpoint_path"))
        else:
            raise ValueError("model_config: weights_path or MODEL_CHECKPOINT_PATH required")
        return {"schema_version": 1, "model_version": version, "weights_path": str(weights.resolve()),
                "architecture": architecture, "output_type": output_type,
                "positive_class_id": positive, "classes": normalized}
