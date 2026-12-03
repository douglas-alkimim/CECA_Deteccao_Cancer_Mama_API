"""Immutable three-model BreaKHis cascade with two independent Grad-CAM maps."""

from __future__ import annotations

import base64
import copy
import hashlib
import io
import json
import math
import threading
import time
from collections.abc import Mapping
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import urlopen

import cv2
import numpy as np
import torch
from PIL import Image, UnidentifiedImageError
from torch import nn
from torchvision import transforms
from torchvision.models import densenet121, resnext50_32x4d

from src.config.CompositeBundleLoader import CompositeBundleLoader
from src.drivers.InterInferenceDriver import InterInferenceDriver
from src.dto.PredictionResultDriverDTO import PredictionResultDriverDTO
from src.dto.RunInferenceDriverDTO import RunInferenceDriverDTO
from src.drivers.DockerHostUrl import rewriteLocalhostForDocker


class _ResNextClassifier(nn.Module):
    def __init__(self, outputs: int) -> None:
        super().__init__()
        self.backbone = resnext50_32x4d(weights=None)
        features = self.backbone.fc.in_features
        self.backbone.fc = nn.Identity()
        self.classifier = nn.Sequential(nn.Dropout(0.5), nn.Linear(features, outputs))

    def forward(self, tensor: torch.Tensor) -> torch.Tensor:
        return self.classifier(self.backbone(tensor))


def _denseNet(outputs: int) -> nn.Module:
    model = densenet121(weights=None)
    features = model.classifier.in_features
    model.classifier = nn.Sequential(nn.Dropout(0.5), nn.Linear(features, outputs))
    return model


class ImpleCompositeInferenceDriver(InterInferenceDriver):
    """Load a verified active bundle once and execute the fixed binary→branch cascade."""

    _OUTPUTS = {"binary": 1, "benign_branch": 3, "malignant_branch": 4}
    _V3_BUNDLES = {"breakhis-three-model-v3-20261202"}

    def __init__(self, bundle_root: str | Path, *, device: str | None = None,
                 high_activation_threshold: float = 0.7) -> None:
        started = time.perf_counter()
        if (type(high_activation_threshold) not in {int, float}
                or not math.isfinite(high_activation_threshold)
                or not 0 <= high_activation_threshold <= 1):
            raise ValueError("model_configuration_invalid", "Heatmap threshold is invalid")
        self._threshold = float(high_activation_threshold)
        try:
            loaded = CompositeBundleLoader.loadActiveBundle(bundle_root)
            self._device = torch.device(device or ("cuda" if torch.cuda.is_available() else "cpu"))
        except Exception:
            raise ValueError("model_configuration_invalid", "Composite bundle is unavailable or invalid") from None
        self._manifest = loaded["manifest"]
        self._feature_schema_version = (
            "v3" if self._manifest["bundle_id"] in self._V3_BUNDLES else "v2"
        )
        self._manifest_sha256 = loaded["manifest_sha256"]
        self._components = {item["role"]: copy.deepcopy(item) for item in self._manifest["components"]}
        self._models: dict[str, nn.Module] = {}
        self._targets: dict[str, nn.Module] = {}
        try:
            for role in ("binary", "benign_branch", "malignant_branch"):
                component = self._components[role]
                model = self._buildModel(component["architecture"], self._OUTPUTS[role])
                state = self._loadState(loaded["checkpoint_paths"][role], component,
                                        self._manifest["freeze_sha256"])
                self._validateHead(role, component["architecture"], state)
                model.load_state_dict(state, strict=True)
                model.to(self._device).eval()
                self._models[role] = model
                self._targets[role] = (model.features.denseblock4 if component["architecture"] == "densenet121"
                                       else model.backbone.layer4)
                del state
        except Exception:
            self._models.clear()
            self._targets.clear()
            raise ValueError("model_configuration_invalid", "Composite checkpoint is incompatible") from None
        snapshot = {
            "schema_version": 2,
            "pre_diagnosis_version": self._manifest["model_version"],
            "bundle_id": self._manifest["bundle_id"],
            "bundle_manifest_sha256": self._manifest_sha256,
            "research_only": True,
            "test_accessed": False,
            "components": [
                {key: copy.deepcopy(value) for key, value in component.items() if key != "checkpoint_path"}
                for component in self._manifest["components"]
            ],
            "heatmap_config": {
                "feature_schema_version": self._feature_schema_version, "method": "grad_cam",
                "normalization": "min_max_per_image", "high_activation_threshold": self._threshold,
                "normalization_epsilon": 1e-12,
            },
            "numeric_tolerances": {"score_atol": 0.001, "score_rtol": 0.0001},
            "synthetic": False,
            "implementation": "three_model_cascade",
        }
        effective = hashlib.sha256(json.dumps(snapshot, sort_keys=True, separators=(",", ":"),
                                                ensure_ascii=False, allow_nan=False).encode("utf-8")).hexdigest()
        snapshot["model_effective_config_hash"] = effective
        self._snapshot = snapshot
        self._lock = threading.Lock()
        self._transform = transforms.Compose([
            transforms.Resize((224, 224), interpolation=transforms.InterpolationMode.BILINEAR),
            transforms.ToTensor(),
            transforms.Normalize((0.485, 0.456, 0.406), (0.229, 0.224, 0.225)),
        ])
        self.load_duration_seconds = time.perf_counter() - started

    @staticmethod
    def _buildModel(architecture: str, outputs: int) -> nn.Module:
        if architecture == "resnext50_32x4d":
            return _ResNextClassifier(outputs)
        if architecture == "densenet121":
            return _denseNet(outputs)
        raise ValueError("unsupported architecture")

    @staticmethod
    def _loadState(path: Path, component: dict, freeze_sha256: str) -> Mapping:
        try:
            with path.open("rb") as stream:
                before = path.stat()
                digest = hashlib.file_digest(stream, "sha256").hexdigest()
                stream.seek(0)
                checkpoint = torch.load(stream, map_location="cpu", weights_only=True)
                after = path.stat()
            if digest != component["checkpoint_sha256"] or (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
                raise ValueError("changed checkpoint")
            if (not isinstance(checkpoint, Mapping) or set(checkpoint) != {"state_dict", "metadata"}
                    or not isinstance(checkpoint["metadata"], dict)):
                raise ValueError("invalid checkpoint envelope")
            metadata = checkpoint["metadata"]
            expected = {
                "architecture": component["architecture"], "output_type": component["output_type"],
                "positive_class_id": component["positive_class_id"],
                "class_ids": [item["id"] for item in component["classes"]],
                "preprocessing": component["preprocessing"], "freeze_sha256": freeze_sha256,
                "research_only": True,
            }
            if any(metadata.get(key) != value for key, value in expected.items()):
                raise ValueError("checkpoint metadata mismatch")
            state = checkpoint["state_dict"]
            if (not isinstance(state, Mapping) or not state
                    or any(not isinstance(key, str) or not isinstance(value, torch.Tensor)
                           for key, value in state.items())):
                raise ValueError("invalid checkpoint")
            if any(value.is_floating_point() and not bool(torch.isfinite(value).all()) for value in state.values()):
                raise ValueError("invalid tensor")
            return state
        except Exception:
            raise ValueError("invalid checkpoint") from None

    @staticmethod
    def _validateHead(role: str, architecture: str, state: Mapping) -> None:
        expected = ImpleCompositeInferenceDriver._OUTPUTS[role]
        weight, bias = state.get("classifier.1.weight"), state.get("classifier.1.bias")
        features = 1024 if architecture == "densenet121" else 2048
        if (not isinstance(weight, torch.Tensor) or not isinstance(bias, torch.Tensor)
                or tuple(weight.shape) != (expected, features) or tuple(bias.shape) != (expected,)):
            raise ValueError("invalid head")

    def getModelSnapshot(self) -> dict:
        return copy.deepcopy(self._snapshot)

    def _validateRequest(self, dto: RunInferenceDriverDTO) -> None:
        if dto.model_version != self._snapshot["pre_diagnosis_version"]:
            raise ValueError("invalid_model_version", "Requested model version is not loaded")
        if dto.model_snapshot is not None:
            requested = copy.deepcopy(dto.model_snapshot)
            requested.pop("textual_config", None)
            if requested != self._snapshot:
                raise ValueError("model_snapshot_mismatch", "Requested model snapshot is not loaded")

    @staticmethod
    def _readImage(image_path: str) -> bytes:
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

    def _prepare(self, raw: bytes) -> tuple[np.ndarray, torch.Tensor]:
        try:
            with Image.open(io.BytesIO(raw)) as source:
                rgb = source.convert("RGB")
                tensor = self._transform(rgb).unsqueeze(0).to(self._device)
                bgr = cv2.cvtColor(np.asarray(rgb), cv2.COLOR_RGB2BGR)
            return bgr, tensor
        except (OSError, ValueError, UnidentifiedImageError):
            raise ValueError("image_invalid", "Image cannot be decoded") from None

    @staticmethod
    def _scores(role: str, logits: torch.Tensor) -> tuple[int, list[float]]:
        flat = logits.reshape(-1).double()
        if not bool(torch.isfinite(flat).all()):
            raise ValueError("model_output_invalid", "Model output is not finite")
        if role == "binary":
            if flat.numel() != 1:
                raise ValueError("model_output_invalid", "Binary output shape is invalid")
            malignant = float(torch.sigmoid(flat[0]).item())
            scores = [1.0 - malignant, malignant]
            return (1 if malignant >= 0.5 else 0), scores
        expected = ImpleCompositeInferenceDriver._OUTPUTS[role]
        if flat.numel() != expected:
            raise ValueError("model_output_invalid", "Branch output shape is invalid")
        values = torch.softmax(flat, dim=0).tolist()
        return int(torch.argmax(flat).item()), values

    def _forwardMap(self, role: str, tensor: torch.Tensor) -> tuple[int, list[float], np.ndarray | None]:
        activations = []

        def capture(_module, _inputs, output):
            activations.append(output)

        handle = self._targets[role].register_forward_hook(capture)
        try:
            with torch.enable_grad():
                logits = self._models[role](tensor.detach().requires_grad_(True))
                winner, scores = self._scores(role, logits)
                if not activations or not isinstance(activations[-1], torch.Tensor) or activations[-1].ndim != 4:
                    return winner, scores, None
                target = logits.reshape(-1)[0]
                if role == "binary" and winner == 0:
                    target = -target
                elif role != "binary":
                    target = logits.reshape(-1)[winner]
                activation = activations[-1]
                gradient, = torch.autograd.grad(target, activation, allow_unused=True)
                if gradient is None:
                    return winner, scores, None
                weighted = (gradient.mean(dim=(2, 3), keepdim=True) * activation).sum(dim=1, keepdim=True)
                cam = torch.relu(weighted)
                if self._feature_schema_version == "v2":
                    cam = torch.nn.functional.interpolate(
                        cam, size=tensor.shape[2:], mode="bilinear", align_corners=False
                    )
                return winner, scores, cam[0, 0].detach().cpu().double().numpy()
        finally:
            handle.remove()
            activations.clear()

    def _describe(self, role: str, target_class: str, matrix: np.ndarray | None) -> tuple[np.ndarray | None, dict]:
        component = self._components[role]
        values = {
            "feature_schema_version": self._feature_schema_version,
            "stage": "binary" if role == "binary" else "branch",
            "component_role": role, "target_class": target_class,
            "model_version": self._snapshot["pre_diagnosis_version"], "bundle_id": self._snapshot["bundle_id"],
            "checkpoint_sha256": component["checkpoint_sha256"], "method": "grad_cam",
            "normalization": "min_max_per_image", "status": "unavailable",
            "high_activation_threshold": self._threshold, "high_activation_fraction": None,
            "quadrant_activation_share": {name: None for name in
                ("upper_left", "upper_right", "lower_left", "lower_right")}, "synthetic": False,
            "dominant_region": None, "dominant_region_share": None,
        }
        if matrix is None or matrix.ndim != 2 or not matrix.size or not np.isfinite(matrix).all():
            return None, values
        variation = float(matrix.max()) - float(matrix.min())
        if not math.isfinite(variation) or variation <= 1e-12:
            return None, values
        normalized = (matrix.astype(np.float64) - float(matrix.min())) / variation
        if self._feature_schema_version == "v3" and min(normalized.shape) < 3:
            return None, values
        row, column = normalized.shape[0] // 2, normalized.shape[1] // 2
        total = float(normalized.sum())
        if not math.isfinite(total) or total <= 0:
            return None, values
        quadrants = (normalized[:row, :column], normalized[:row, column:],
                     normalized[row:, :column], normalized[row:, column:])
        values.update(
            status="available",
            high_activation_fraction=float(np.count_nonzero(normalized >= self._threshold) / normalized.size),
            quadrant_activation_share={name: float(part.sum() / total) if total else None
                                       for name, part in zip(values["quadrant_activation_share"], quadrants)},
        )
        if self._feature_schema_version == "v3":
            row_cuts = (0, normalized.shape[0] // 3, (2 * normalized.shape[0]) // 3, normalized.shape[0])
            column_cuts = (0, normalized.shape[1] // 3, (2 * normalized.shape[1]) // 3, normalized.shape[1])
            names = (
                "upper_left", "upper_center", "upper_right",
                "center_left", "center", "center_right",
                "lower_left", "lower_center", "lower_right",
            )
            sums = [
                float(normalized[row_cuts[r]:row_cuts[r + 1], column_cuts[c]:column_cuts[c + 1]].sum())
                for r in range(3) for c in range(3)
            ]
            winner = int(np.argmax(np.asarray(sums, dtype=np.float64)))
            values.update(
                dominant_region=names[winner],
                dominant_region_share=sums[winner] / total,
            )
        return normalized, values

    @staticmethod
    def _encode(matrix: np.ndarray | None, bgr: np.ndarray) -> str | None:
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
        raw = dto.image_bytes if dto.image_bytes is not None else self._readImage(dto.image_path)
        bgr, tensor = self._prepare(raw)
        with self._lock:
            binary_winner, binary_values, binary_matrix = self._forwardMap("binary", tensor)
            route = self._components["binary"]["classes"][binary_winner]["id"]
            if on_heatmap_start is not None:
                on_heatmap_start()
            branch_role = "benign_branch" if route == "benigno" else "malignant_branch"
            branch_winner, branch_values, branch_matrix = self._forwardMap(branch_role, tensor)
        branch_class = self._components[branch_role]["classes"][branch_winner]
        binary_scores = {item["id"]: value for item, value in
                         zip(self._components["binary"]["classes"], binary_values)}
        branch_scores = {item["id"]: value for item, value in
                         zip(self._components[branch_role]["classes"], branch_values)}
        binary_normalized, binary_features = self._describe("binary", route, binary_matrix)
        branch_normalized, branch_features = self._describe(branch_role, branch_class["id"], branch_matrix)
        return PredictionResultDriverDTO(
            classification=branch_class["id"], classification_label=branch_class["label"],
            binary_classification=route, confidence=branch_values[branch_winner],
            class_scores=copy.deepcopy(branch_scores), binary_scores=binary_scores,
            heatmap_features=branch_features, heatmap_base64=self._encode(branch_normalized, bgr),
            input_image_base64=base64.b64encode(raw).decode("ascii"), model_snapshot=self.getModelSnapshot(),
            route=route, final_class=branch_class["id"], branch_scores=branch_scores,
            binary_heatmap_features=binary_features,
            binary_heatmap_base64=self._encode(binary_normalized, bgr), bundle_id=self._snapshot["bundle_id"],
            metadata={"model_version": self._snapshot["pre_diagnosis_version"],
                      "bundle_id": self._snapshot["bundle_id"], "synthetic": False,
                      "duration_ms": round((time.perf_counter() - started) * 1000)},
        )
