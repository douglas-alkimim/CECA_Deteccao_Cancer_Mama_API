"""Already-loaded PyTorch classifier; local trusted weights, no automatic downloads."""

import base64
import copy
import hashlib
import json
import math
import os
import threading
import time
from collections.abc import Callable, Mapping
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import urlopen

import cv2
import numpy as np
import torch
from torch import nn
from torchvision.models import convnext_small, resnext50_32x4d

from src.config.ModelConfigLoader import ModelConfigLoader
from src.drivers.InterInferenceDriver import InterInferenceDriver
from src.dto.HeatmapFeaturesDriverDTO import HeatmapFeaturesDriverDTO
from src.dto.PredictionResultDriverDTO import PredictionResultDriverDTO
from src.dto.RunInferenceDriverDTO import RunInferenceDriverDTO
from src.drivers.DockerHostUrl import rewriteLocalhostForDocker


class _HeatmapCallbackFailure(Exception):
    """Keep a failed stage transition distinct from a model failure."""


class _ConvNextClassifier(nn.Module):
    def __init__(self, output_count: int, hidden_dim: int) -> None:
        super().__init__()
        self.backbone = convnext_small(weights=None)
        in_features = self.backbone.classifier[2].in_features
        self.backbone.classifier = nn.Identity()
        self.classifier = nn.Sequential(
            nn.Linear(in_features, hidden_dim), nn.BatchNorm1d(hidden_dim),
            nn.GELU(), nn.Dropout(0.5), nn.Linear(hidden_dim, output_count),
        )

    def forward(self, tensor: torch.Tensor) -> torch.Tensor:
        # torchvision Identity leaves pooled BCHW, so flatten before the head.
        return self.classifier(self.backbone(tensor).flatten(1))


class _ResNextClassifier(nn.Module):
    """Compatibility with the supplied legacy checkpoint (classifier.1 Linear).

    Its positive-logit mapping to maligno is explicit in binario-v1.json and in
    the final checkpoint metadata.
    RGB/224x224/ImageNet preprocessing was also confirmed by the requester on
    2026-10-29 and is also recorded in the final checkpoint metadata.
    Dropout has no parameters and is inactive in eval; it does not change logits.
    """

    def __init__(self, output_count: int, hidden_dim: int) -> None:
        super().__init__()
        self.backbone = resnext50_32x4d(weights=None)
        in_features = self.backbone.fc.in_features
        self.backbone.fc = nn.Identity()
        self.classifier = nn.Sequential(nn.Dropout(0.5), nn.Linear(in_features, output_count))

    def forward(self, tensor: torch.Tensor) -> torch.Tensor:
        return self.classifier(self.backbone(tensor))


class ImplePytorchInferenceDriver(InterInferenceDriver):
    """Failures use built-ins with (stable_code, safe_message) in exception.args.

    Services translate these technical errors into application/domain errors.
    """

    IMAGE_SIZE = 224
    NORMALIZATION_EPSILON = 1e-12
    _MEAN = np.asarray((0.485, 0.456, 0.406), dtype=np.float32)
    _STD = np.asarray((0.229, 0.224, 0.225), dtype=np.float32)

    def __init__(
        self, config_path: str | Path, checkpoint_path: str | Path | None = None,
        *, device: str | None = None, high_activation_threshold: float = 0.7,
        model_factory: Callable[[int, int], nn.Module] | None = None,
        target_layer_getter: Callable[[nn.Module], nn.Module] | None = None,
    ) -> None:
        """Load once before jobs. Test factory receives (output_count, hidden_dim).

        Factories preserve checkpoint head keys; a getter selects their spatial
        layer. An injected factory explicitly marks the output as synthetic.
        Plain state_dicts do not verify semantic class order; snapshot records it.
        """
        started = time.perf_counter()
        if isinstance(high_activation_threshold, bool) or not isinstance(high_activation_threshold, (int, float)):
            raise ValueError("model_configuration_invalid", "Heatmap threshold is invalid")
        if not math.isfinite(high_activation_threshold) or not 0 <= high_activation_threshold <= 1:
            raise ValueError("model_configuration_invalid", "Heatmap threshold is invalid")
        self._threshold = float(high_activation_threshold)
        self._config, config_file_hash = self._loadConfig(
            config_path, checkpoint_path or os.getenv("MODEL_CHECKPOINT_PATH"),
        )
        self._lock = threading.Lock()
        try:
            self._device = torch.device(device or ("cuda" if torch.cuda.is_available() else "cpu"))
        except (RuntimeError, TypeError, ValueError):
            raise ValueError("model_configuration_invalid", "Model device is invalid") from None
        self._synthetic = model_factory is not None
        state_dict, metadata, checkpoint_hash = self._loadCheckpoint()
        output_count, hidden_dim = self._validateHead(state_dict)
        self._output_count = output_count
        self._resolveOutputType(output_count)
        mapping_verified = self._validateCheckpointMetadata(metadata)
        try:
            architecture = self._config["architecture"]
            factory = _ResNextClassifier if architecture == "resnext50_32x4d" else _ConvNextClassifier
            self._model = (model_factory or factory)(output_count, hidden_dim)
            self._model.load_state_dict(state_dict, strict=True)
            self._model.to(self._device).eval()
            if target_layer_getter:
                self._target_layer = target_layer_getter(self._model)
            elif architecture == "resnext50_32x4d":
                self._target_layer = self._model.backbone.layer4
            else:
                self._target_layer = self._model.backbone.features[-1]
            if not isinstance(self._target_layer, nn.Module):
                raise ValueError("Invalid spatial layer")
        except (RuntimeError, ValueError, KeyError, AttributeError, TypeError):
            raise ValueError("model_configuration_invalid", "Checkpoint and model architecture are incompatible") from None
        del state_dict
        # Canonical effective config excludes file locations and resolves auto.
        canonical = {key: value for key, value in self._config.items() if key != "weights_path"}
        encoded = json.dumps(canonical, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        self._snapshot = {
            "schema_version": 1, "pre_diagnosis_version": self._config["model_version"],
            "model_config_hash": config_file_hash,
            "model_effective_config_hash": hashlib.sha256(encoded).hexdigest(), "checkpoint_hash": checkpoint_hash,
            "architecture": self._config["architecture"], "output_type": self._config["output_type"],
            "positive_class_id": self._config["positive_class_id"], "classes": copy.deepcopy(self._config["classes"]),
            "heatmap_config": {"feature_schema_version": "v1", "normalization": "min_max_per_image",
                               "high_activation_threshold": self._threshold, "normalization_epsilon": self.NORMALIZATION_EPSILON},
            "preprocessing": {"color_space": "RGB", "resize": [self.IMAGE_SIZE, self.IMAGE_SIZE],
                              "interpolation": "bilinear", "mean": [0.485, 0.456, 0.406], "std": [0.229, 0.224, 0.225]},
            "class_mapping_source": "checkpoint_metadata" if mapping_verified else "configuration_unverified",
            "synthetic": self._synthetic,
        }
        self.load_duration_seconds = time.perf_counter() - started

    def getModelSnapshot(self) -> dict:
        """Defensive copy for registry/acceptance; never includes local paths."""
        return copy.deepcopy(self._snapshot)

    @staticmethod
    def _loadConfig(config_path: str | Path, checkpoint_path: str | Path | None) -> tuple[dict, str]:
        """Bind the structural parser result to the original, stable file bytes.

        Byte and filesystem identity checks bracket the parser's own read. A
        rewrite, replacement or disappearance during loading fails startup.
        The raw-file hash includes formatting; the separate effective hash uses
        normalized configuration and never includes file locations.
        """
        try:
            path = Path(config_path).resolve()
            before_stat = path.stat()
            before_bytes = path.read_bytes()
            config = ModelConfigLoader().loadConfig(path, checkpoint_path)
            after_bytes = path.read_bytes()
            after_stat = path.stat()
        except (OSError, ValueError, TypeError):
            raise ValueError("model_configuration_invalid", "Model configuration is unreadable or invalid") from None
        identity_fields = ("st_dev", "st_ino", "st_size", "st_mtime_ns", "st_ctime_ns")
        if before_bytes != after_bytes or any(getattr(before_stat, field) != getattr(after_stat, field)
                                             for field in identity_fields):
            raise ValueError("model_configuration_invalid", "Model configuration changed during loading")
        return config, hashlib.sha256(before_bytes).hexdigest()

    def _loadCheckpoint(self) -> tuple[Mapping, dict, str]:
        try:
            with open(self._config["weights_path"], "rb") as checkpoint_file:
                before = os.fstat(checkpoint_file.fileno())
                digest = hashlib.file_digest(checkpoint_file, "sha256").hexdigest()
                checkpoint_file.seek(0)
                checkpoint = torch.load(checkpoint_file, map_location="cpu", weights_only=True)
                after = os.fstat(checkpoint_file.fileno())
                if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
                    raise ValueError("Changed checkpoint")
            metadata = {}
            if isinstance(checkpoint, Mapping) and "state_dict" in checkpoint:
                metadata = checkpoint.get("metadata", {})
                checkpoint = checkpoint["state_dict"]
            if not isinstance(checkpoint, Mapping) or not checkpoint or not isinstance(metadata, dict):
                raise ValueError("Invalid checkpoint")
            for key, value in checkpoint.items():
                if not isinstance(key, str) or not isinstance(value, torch.Tensor):
                    raise ValueError("Invalid tensor state")
                if value.is_floating_point() and not bool(torch.isfinite(value).all()):
                    raise ValueError("Invalid tensor values")
            return checkpoint, metadata, digest
        except Exception:
            # No unsafe pickle fallback and no leaked paths/deserialization errors.
            raise ValueError("model_configuration_invalid", "Checkpoint is missing, unsafe or invalid") from None

    def _validateHead(self, state_dict: Mapping) -> tuple[int, int]:
        if self._config["architecture"] == "resnext50_32x4d":
            weight, bias = state_dict.get("classifier.1.weight"), state_dict.get("classifier.1.bias")
            if (weight is None or bias is None or weight.ndim != 2 or bias.ndim != 1
                    or weight.shape[1] != 2048 or weight.shape[0] != bias.shape[0] or weight.shape[0] < 1):
                raise ValueError("model_configuration_invalid", "Checkpoint classifier head is incompatible")
            return weight.shape[0], 2048
        first, last, bias = (state_dict.get(key) for key in
                             ("classifier.0.weight", "classifier.4.weight", "classifier.4.bias"))
        if (first is None or last is None or bias is None or first.ndim != 2 or last.ndim != 2
                or bias.ndim != 1 or last.shape[1] != first.shape[0] or bias.shape[0] != last.shape[0]
                or min(*first.shape, *last.shape) <= 0):
            raise ValueError("model_configuration_invalid", "Checkpoint classifier head is incompatible")
        return last.shape[0], first.shape[0]

    def _resolveOutputType(self, output_count: int) -> None:
        classes = self._config["classes"]
        detected = "one_logit" if output_count == 1 and len(classes) == 2 else "class_logits"
        if (detected == "class_logits" and output_count != len(classes)
                or self._config["output_type"] not in {"auto", detected}):
            raise ValueError("model_configuration_invalid", "Checkpoint output count and configured classes differ")
        self._config["output_type"] = detected
        if detected == "class_logits" and self._config["positive_class_id"] is not None:
            raise ValueError("model_configuration_invalid", "Class logits cannot declare a positive class")
        if detected == "one_logit":
            self._config["positive_class_id"] = self._config["positive_class_id"] or classes[1]["id"]
        self._positive_index = next((i for i, entry in enumerate(classes)
                                     if entry["id"] == self._config["positive_class_id"]), None)

    def _validateCheckpointMetadata(self, metadata: dict) -> bool:
        expected = {"architecture": self._config["architecture"], "output_type": self._config["output_type"],
                    "positive_class_id": self._config["positive_class_id"],
                    "class_ids": [entry["id"] for entry in self._config["classes"]]}
        for key, value in expected.items():
            if key in metadata and metadata[key] != value:
                raise ValueError("model_configuration_invalid", "Checkpoint metadata conflicts with configuration")
        return "class_ids" in metadata and (self._config["output_type"] != "one_logit" or "positive_class_id" in metadata)

    def _validateRequest(self, dto: RunInferenceDriverDTO) -> None:
        if dto.model_version != self._config["model_version"]:
            raise ValueError("invalid_model_version", "Requested model version is not loaded")
        if dto.model_snapshot is not None:
            # Combined job snapshots can additionally carry textual_config.
            if any(dto.model_snapshot.get(key) != value for key, value in self._snapshot.items()):
                raise ValueError("model_snapshot_mismatch", "Requested model snapshot is not loaded")

    def _readImageBytes(self, image_path: str) -> bytes:
        try:
            resolved = rewriteLocalhostForDocker(image_path)
            if urlparse(resolved).scheme in {"http", "https"}:
                with urlopen(resolved, timeout=5) as response:
                    return response.read()
            with open(resolved, "rb") as image_file:
                return image_file.read()
        except HTTPError as exc:
            if exc.code == 404:
                raise FileNotFoundError("image_not_found", "Image is not available") from None
            raise ConnectionError("image_source_unavailable", "Image source is unavailable") from None
        except FileNotFoundError:
            raise FileNotFoundError("image_not_found", "Image is not available") from None
        except (OSError, URLError, ValueError, TypeError):
            raise ConnectionError("image_source_unavailable", "Image source is unavailable") from None

    def _prepareImage(self, image_bytes: bytes) -> tuple[np.ndarray, torch.Tensor]:
        try:
            bgr = cv2.imdecode(np.frombuffer(image_bytes, dtype=np.uint8), cv2.IMREAD_COLOR)
            if bgr is None:
                raise ValueError("Invalid image")
            rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
            rgb = cv2.resize(rgb, (self.IMAGE_SIZE, self.IMAGE_SIZE), interpolation=cv2.INTER_LINEAR)
            normalized = (rgb.astype(np.float32) / 255.0 - self._MEAN) / self._STD
            tensor = torch.from_numpy(np.ascontiguousarray(normalized.transpose(2, 0, 1))).unsqueeze(0)
            return bgr, tensor.to(self._device)
        except (ValueError, cv2.error):
            raise ValueError("image_invalid", "Image cannot be decoded") from None
        except RuntimeError:
            raise RuntimeError("inference_failed", "Model input preparation failed") from None

    def _prediction(self, logits: torch.Tensor) -> tuple[int, list[float]]:
        if not isinstance(logits, torch.Tensor) or tuple(logits.shape) not in {(1, self._output_count), (self._output_count,)}:
            raise ValueError("model_output_invalid", "Model output shape is incompatible")
        logits = logits.reshape(-1).double()
        if not bool(torch.isfinite(logits).all()):
            raise ValueError("model_output_invalid", "Model output is not finite")
        if self._config["output_type"] == "one_logit":
            positive = torch.sigmoid(logits[0]).item()
            scores = [1.0 - positive, 1.0 - positive]
            scores[self._positive_index] = positive
            winner = self._positive_index if positive >= 0.5 else 1 - self._positive_index
        else:
            scores = torch.softmax(logits, dim=0).tolist()
            winner = int(torch.argmax(logits).item())
        return winner, scores

    def _predictAndMap(self, tensor: torch.Tensor, on_heatmap_start=None) -> tuple[int, list[float], np.ndarray | None]:
        activations = []

        def captureActivation(module, inputs, output):
            activations.append(output)

        handle = self._target_layer.register_forward_hook(captureActivation)
        try:
            with torch.enable_grad():
                logits = self._model(tensor.detach().requires_grad_(True))
                winner, scores = self._prediction(logits)
                if on_heatmap_start is not None:
                    try:
                        on_heatmap_start()
                    except Exception as exc:
                        raise _HeatmapCallbackFailure() from exc
                if not activations or not isinstance(activations[-1], torch.Tensor) or activations[-1].ndim != 4:
                    return winner, scores, None
                target = logits.reshape(-1)[winner] if self._output_count > 1 else logits.reshape(-1)[0]
                if self._output_count == 1 and winner != self._positive_index:
                    target = -target
                activation = activations[-1]
                if not target.requires_grad or not activation.requires_grad:
                    return winner, scores, None
                gradient, = torch.autograd.grad(target, activation, allow_unused=True)
                if gradient is None:
                    return winner, scores, None
                weighted = (gradient.mean(dim=(2, 3), keepdim=True) * activation).sum(dim=1, keepdim=True)
                cam = torch.nn.functional.interpolate(torch.relu(weighted), size=tensor.shape[2:],
                                                      mode="bilinear", align_corners=False)
                return winner, scores, cam[0, 0].detach().cpu().double().numpy()
        finally:
            handle.remove()
            activations.clear()

    def _describeMap(self, matrix: np.ndarray | None, target_class: str) -> tuple[np.ndarray | None, dict]:
        values = {"target_class": target_class, "status": "unavailable", "high_activation_threshold": self._threshold,
                  "synthetic": self._synthetic}
        if matrix is None or matrix.ndim != 2 or not matrix.size or not np.isfinite(matrix).all():
            return None, HeatmapFeaturesDriverDTO(**values).model_dump()
        minimum, maximum = float(matrix.min()), float(matrix.max())
        variation = maximum - minimum
        if not math.isfinite(variation) or variation <= self.NORMALIZATION_EPSILON:
            return None, HeatmapFeaturesDriverDTO(**values).model_dump()
        normalized = (matrix.astype(np.float64) - minimum) / variation
        row, column = normalized.shape[0] // 2, normalized.shape[1] // 2
        total = float(normalized.sum())
        quadrants = (normalized[:row, :column], normalized[:row, column:],
                     normalized[row:, :column], normalized[row:, column:])
        shares = {name: float(quadrant.sum() / total) if total else None
                  for name, quadrant in zip(("upper_left", "upper_right", "lower_left", "lower_right"), quadrants)}
        values.update(status="available", high_activation_fraction=float(np.count_nonzero(normalized >= self._threshold) / normalized.size),
                      quadrant_activation_share=shares)
        return normalized, HeatmapFeaturesDriverDTO(**values).model_dump()

    @staticmethod
    def _encodeMap(matrix: np.ndarray | None, bgr: np.ndarray) -> str | None:
        if matrix is None:
            return None
        try:
            colored = cv2.applyColorMap(np.uint8(matrix * 255), cv2.COLORMAP_JET)
            colored = cv2.resize(colored, (bgr.shape[1], bgr.shape[0]))
            success, encoded = cv2.imencode(".png", cv2.addWeighted(bgr, 0.5, colored, 0.5, 0))
        except cv2.error:
            raise RuntimeError("heatmap_encoding_failed", "Heatmap could not be encoded") from None
        if not success:
            raise RuntimeError("heatmap_encoding_failed", "Heatmap could not be encoded")
        return base64.b64encode(encoded.tobytes()).decode("ascii")

    def runInference(self, dto: RunInferenceDriverDTO, *, on_heatmap_start=None) -> PredictionResultDriverDTO:
        self._validateRequest(dto)
        started = time.perf_counter()
        image_bytes = dto.image_bytes if dto.image_bytes is not None else self._readImageBytes(dto.image_path)
        bgr, tensor = self._prepareImage(image_bytes)
        # Hooks/autograd share the model; serialize calls within this instance.
        with self._lock:
            try:
                winner, scores, matrix = self._predictAndMap(tensor, on_heatmap_start)
            except _HeatmapCallbackFailure as exc:
                raise exc.__cause__ from None
            except ValueError as exc:
                if exc.args and exc.args[0] == "model_output_invalid":
                    raise
                raise RuntimeError("inference_failed", "Model inference failed") from None
            except (RuntimeError, TypeError):
                raise RuntimeError("inference_failed", "Model inference failed") from None
        classes = self._config["classes"]
        selected = classes[winner]
        normalized, features = self._describeMap(matrix, selected["id"])
        heatmap_base64 = self._encodeMap(normalized, bgr)
        class_scores = {entry["id"]: score for entry, score in zip(classes, scores)}
        binary_scores = {group: sum(score for entry, score in zip(classes, scores) if entry["binary"] == group)
                         for group in ("benigno", "maligno")}
        return PredictionResultDriverDTO(
            classification=selected["id"], classification_label=selected["label"],
            binary_classification=selected["binary"], confidence=scores[winner],
            class_scores=class_scores, binary_scores=binary_scores, heatmap_features=features,
            heatmap_base64=heatmap_base64, input_image_base64=base64.b64encode(image_bytes).decode("ascii"),
            model_snapshot=self.getModelSnapshot(),
            metadata={"model_version": self._config["model_version"], "predicted_index": winner,
                      "device": str(self._device), "synthetic": self._synthetic,
                      "class_mapping_source": self._snapshot["class_mapping_source"],
                      "duration_ms": round((time.perf_counter() - started) * 1000)},
        )
