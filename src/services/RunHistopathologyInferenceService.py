"""Resolve frozen instances and perform bounded inference without patient context."""
import copy
import base64
import math
import queue
import threading
import time
from collections.abc import Callable

from src.drivers.InterImageStorageDriver import InterImageStorageDriver
from src.drivers.InterInferenceRegistryDriver import InterInferenceRegistryDriver
from src.drivers.InterTextualReportRegistryDriver import InterTextualReportRegistryDriver
from src.dto.HeatmapFeaturesDriverDTO import HeatmapFeaturesDriverDTO
from src.dto.HistopathologyReportRepositoryResultDTO import HistopathologyReportRepositoryResultDTO
from src.dto.PredictionResultDriverDTO import PredictionResultDriverDTO
from src.dto.ResolveImagePathDriverDTO import ResolveImagePathDriverDTO
from src.dto.RunInferenceDriverDTO import RunInferenceDriverDTO
from src.errors.DomainValidationError import DomainValidationError
from src.errors.InfrastructureError import InfrastructureError


class RunHistopathologyInferenceService:
    def __init__(self, image_driver: InterImageStorageDriver,
                 inference_registry: InterInferenceRegistryDriver,
                 textual_registry: InterTextualReportRegistryDriver,
                 *, inference_timeout_seconds: float = 300) -> None:
        if (isinstance(inference_timeout_seconds, bool) or not isinstance(inference_timeout_seconds, (int, float))
                or not math.isfinite(inference_timeout_seconds) or inference_timeout_seconds <= 0):
            raise ValueError("Invalid inference timeout")
        self._image_driver = image_driver
        self._inference_registry = inference_registry
        self._textual_registry = textual_registry
        self._timeout = inference_timeout_seconds
        self._quarantined = threading.Event()

    def requiresWorkerRestart(self) -> bool:
        """True after a deadline; native resources may still be occupied.

        Worker composition must stop consumption and replace this process after
        durable retry publication (or original-delivery preservation on failure).
        Reconstructing this service around the same loaded driver is not recovery.
        """
        return self._quarantined.is_set()

    def runInference(self, row: HistopathologyReportRepositoryResultDTO,
                     on_heatmap_start: Callable[[], None]) -> PredictionResultDriverDTO:
        if self._quarantined.is_set():
            raise InfrastructureError("inference_runtime_quarantined", "Inference runtime requires restart")
        versions = row.model_versions or {}
        pre_version, llm_version = versions.get("pre_diagnosis_version"), versions.get("llm_version")
        snapshot = copy.deepcopy(row.model_snapshot)
        try:
            if snapshot is None and (pre_version, llm_version) != ("v0", "v1"):
                raise ValueError()
            driver = self._inference_registry.resolveInferenceDriver(pre_version, snapshot)
            self._textual_registry.resolveTextualReportDriver(llm_version, snapshot)
        except (ValueError, KeyError, TypeError):
            raise DomainValidationError("model_snapshot_mismatch", "Requested model configuration is unavailable") from None
        if snapshot is not None:
            snapshot = {key: value for key, value in snapshot.items() if key != "textual_config"}
        cancelled = threading.Event()
        result_queue = queue.Queue(maxsize=1)

        def heatmapStart():
            if cancelled.is_set():
                raise TimeoutError()
            on_heatmap_start()

        def execute():
            try:
                image_bytes = None
                image_path = ""
                if getattr(row, "image_source", "remote_image_id") == "uploaded_image":
                    encoded = (getattr(row, "payload", None) or {}).get("input_image_base64")
                    try:
                        image_bytes = base64.b64decode(encoded, validate=True)
                    except (ValueError, TypeError):
                        raise DomainValidationError("image_invalid", "Image is missing or invalid") from None
                    if not image_bytes:
                        raise DomainValidationError("image_invalid", "Image is missing or invalid")
                else:
                    image = self._image_driver.resolveImagePath(ResolveImagePathDriverDTO(
                        owner_id=row.owner_id, image_id=row.image_id,
                    ))
                    if image.source_status == "missing":
                        raise DomainValidationError("image_not_found", "Image not found")
                    if image.source_status != "available" or not image.exists:
                        raise InfrastructureError("image_source_unavailable", "Image source is unavailable")
                    image_path = image.image_path
                if cancelled.is_set():
                    raise TimeoutError()
                result = driver.runInference(RunInferenceDriverDTO(
                    image_path=image_path, image_bytes=image_bytes,
                    model_version=pre_version, model_snapshot=snapshot,
                ), on_heatmap_start=heatmapStart)
                result_queue.put((result, None))
            except Exception as error:
                result_queue.put((None, error))

        started = time.monotonic()
        thread = threading.Thread(target=execute, daemon=True, name="report-inference")
        thread.start()
        try:
            prediction, error = result_queue.get(timeout=self._timeout)
        except queue.Empty:
            cancelled.set()
            self._quarantined.set()
            # Native/GPU work is not forcibly interrupted. Late output is
            # discarded and cannot complete a report or start a later stage.
            raise TimeoutError("Inference timed out") from None
        if error is not None:
            self._raiseSafeError(error)
        if not prediction.input_image_base64:
            raise DomainValidationError("image_invalid", "Image could not be loaded")
        if snapshot is not None and prediction.model_snapshot != snapshot and pre_version != "v0":
            raise DomainValidationError("model_snapshot_mismatch", "Inference snapshot does not match")
        try:
            if prediction.heatmap_features is not None:
                features = HeatmapFeaturesDriverDTO.model_validate(prediction.heatmap_features)
                if features.target_class != prediction.classification:
                    raise ValueError()
                if features.status == "unavailable" and pre_version != "v0":
                    prediction.heatmap_base64 = None
                if features.status == "available" and not prediction.heatmap_base64:
                    raise ValueError()
                prediction.heatmap_features = features.model_dump(mode="json")
            elif pre_version != "v0":
                raise ValueError()
            if (snapshot or {}).get("schema_version") == 2:
                self._validateCompositeResult(prediction, snapshot)
        except ValueError:
            raise DomainValidationError("model_output_invalid", "Invalid model result") from None
        prediction.metadata = {
            "model_version": pre_version,
            "bundle_id": prediction.bundle_id,
            "synthetic": bool((snapshot or {}).get("synthetic", pre_version == "v0")),
            "inference_duration_ms": int((time.monotonic() - started) * 1000),
        }
        return prediction

    @staticmethod
    def _validateCompositeResult(prediction: PredictionResultDriverDTO, snapshot: dict) -> None:
        components = {item["role"]: item for item in snapshot["components"]}
        if (prediction.route not in {"benigno", "maligno"}
                or prediction.binary_classification != prediction.route
                or prediction.final_class != prediction.classification
                or prediction.branch_scores != prediction.class_scores
                or prediction.bundle_id != snapshot["bundle_id"]):
            raise ValueError()
        branch_role = "benign_branch" if prediction.route == "benigno" else "malignant_branch"
        branch_ids = [item["id"] for item in components[branch_role]["classes"]]
        binary_ids = [item["id"] for item in components["binary"]["classes"]]
        if (set(prediction.branch_scores or {}) != set(branch_ids)
                or set(prediction.binary_scores or {}) != set(binary_ids)
                or prediction.final_class not in branch_ids):
            raise ValueError()
        for scores in (prediction.branch_scores, prediction.binary_scores):
            if (any(type(value) not in {int, float} or not math.isfinite(value) or not 0 <= value <= 1
                    for value in scores.values()) or not math.isclose(sum(scores.values()), 1.0, abs_tol=1e-6)):
                raise ValueError()
        if (not math.isclose(prediction.confidence, prediction.branch_scores[prediction.final_class], abs_tol=1e-6)
                or any(value > prediction.confidence for value in prediction.branch_scores.values())):
            raise ValueError()
        binary_features = HeatmapFeaturesDriverDTO.model_validate(prediction.binary_heatmap_features)
        if (binary_features.stage != "binary" or binary_features.component_role != "binary"
                or binary_features.target_class != prediction.route):
            raise ValueError()
        if ((binary_features.status == "available") != bool(prediction.binary_heatmap_base64)):
            raise ValueError()
        branch_features = HeatmapFeaturesDriverDTO.model_validate(prediction.heatmap_features)
        if (branch_features.stage != "branch" or branch_features.component_role != branch_role
                or branch_features.target_class != prediction.final_class):
            raise ValueError()
        prediction.binary_heatmap_features = binary_features.model_dump(mode="json")

    @staticmethod
    def _raiseSafeError(error):
        if isinstance(error, (DomainValidationError, InfrastructureError)):
            raise error from None
        code = error.args[0] if error.args and isinstance(error.args[0], str) else None
        if isinstance(error, FileNotFoundError) or code in {"image_invalid", "image_not_found"}:
            raise DomainValidationError("image_invalid", "Image is missing or invalid") from None
        if isinstance(error, ValueError) and code in {
            "invalid_model_version", "model_snapshot_mismatch", "model_output_invalid", "model_configuration_invalid",
        }:
            raise DomainValidationError("model_snapshot_mismatch", "Requested model configuration is unavailable") from None
        if isinstance(error, TimeoutError):
            raise TimeoutError("Inference timed out") from None
        raise InfrastructureError("inference_failed", "Inference failed") from None
