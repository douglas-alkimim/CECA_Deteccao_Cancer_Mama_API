from abc import ABC, abstractmethod
from typing import Any

from src.drivers.InterInferenceDriver import InterInferenceDriver


class InterInferenceRegistryDriver(ABC):
    @abstractmethod
    def resolveInferenceDriver(self, version: str, model_snapshot: dict[str, Any] | None) -> InterInferenceDriver:
        """Return already-loaded instance matching snapshot, or fail explicitly."""
        ...

    @abstractmethod
    def getModelSnapshot(self, version: str) -> dict[str, Any]: ...
