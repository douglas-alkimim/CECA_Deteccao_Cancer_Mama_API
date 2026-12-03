import base64
import copy
from typing import Callable
from urllib.error import URLError
from urllib.parse import urlparse
from urllib.request import urlopen

from src.drivers.InterInferenceDriver import InterInferenceDriver
from src.dto.PredictionResultDriverDTO import PredictionResultDriverDTO
from src.dto.RunInferenceDriverDTO import RunInferenceDriverDTO
from src.dto.HeatmapFeaturesDriverDTO import HeatmapFeaturesDriverDTO
from src.drivers.DockerHostUrl import rewriteLocalhostForDocker


class ImpleMockInferenceDriver(InterInferenceDriver):
    """Legacy v0 or explicitly supplied synthetic prediction for integration tests.

    No classification is inferred from the copied image. Configured fixtures may
    include multiple scores but still have exactly one principal classification.
    """

    def __init__(self, prediction: PredictionResultDriverDTO | None = None, *, model_version: str = "v0") -> None:
        self._prediction = copy.deepcopy(prediction)
        self._model_version = model_version
        if self._prediction is not None and self._prediction.model_snapshot is not None:
            self._prediction.model_snapshot["synthetic"] = True

    def _readImageBytes(self, image_path: str) -> bytes | None:
        image_path = rewriteLocalhostForDocker(image_path)
        parsed = urlparse(image_path)
        try:
            if parsed.scheme in {"http", "https"}:
                with urlopen(image_path, timeout=5) as response:
                    return response.read()
            with open(image_path, "rb") as f:
                return f.read()
        except (OSError, URLError, ValueError):
            return None

    def runInference(self, dto: RunInferenceDriverDTO, *,
                     on_heatmap_start: Callable[[], None] | None = None) -> PredictionResultDriverDTO:
        if dto.model_version != self._model_version:
            raise ValueError("invalid_model_version", "Requested synthetic model version is not loaded")
        if self._prediction is not None:
            result = copy.deepcopy(self._prediction)
            if dto.model_snapshot is not None and dto.model_snapshot != result.model_snapshot:
                raise ValueError("model_snapshot_mismatch", "Requested synthetic model snapshot is not loaded")
            if on_heatmap_start is not None:
                on_heatmap_start()
            result.metadata.update(model_version=self._model_version, mock=True, synthetic=True)
            if result.heatmap_features is not None:
                result.heatmap_features.update(synthetic=True, method="synthetic_fixture")
            if result.model_snapshot is not None:
                result.model_snapshot["synthetic"] = True
            return result
        input_image_bytes = dto.image_bytes if dto.image_bytes is not None else self._readImageBytes(dto.image_path)
        input_image_b64 = None
        if input_image_bytes:
            input_image_b64 = base64.b64encode(input_image_bytes).decode("ascii")
        if on_heatmap_start is not None:
            on_heatmap_start()
        heatmap_b64 = input_image_b64
        return PredictionResultDriverDTO(
            classification="cancer",
            confidence=0.982,
            heatmap_base64=heatmap_b64,
            input_image_base64=input_image_b64,
            metadata={
                "model_version": dto.model_version,
                "mock": True,
                "synthetic": True,
                "heatmap_method": "synthetic_image_copy",
            },
            heatmap_features=HeatmapFeaturesDriverDTO(
                target_class="cancer", status="unavailable", method="synthetic_image_copy", synthetic=True,
            ).model_dump(),
        )
