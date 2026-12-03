from abc import ABC, abstractmethod
from typing import Callable

from src.dto.PredictionResultDriverDTO import PredictionResultDriverDTO
from src.dto.RunInferenceDriverDTO import RunInferenceDriverDTO


class InterInferenceDriver(ABC):
    """An already-loaded version; never reload/reinterpret a snapshot per call."""

    @abstractmethod
    def runInference(self, dto: RunInferenceDriverDTO, *,
                     on_heatmap_start: Callable[[], None] | None = None) -> PredictionResultDriverDTO:
        """Notify synchronously before computing the map; propagate callback failures."""
        ...
