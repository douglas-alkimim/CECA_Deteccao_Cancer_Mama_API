from abc import ABC, abstractmethod
from typing import Any

from src.drivers.InterTextualReportDriver import InterTextualReportDriver


class InterTextualReportRegistryDriver(ABC):
    @abstractmethod
    def resolveTextualReportDriver(self, llm_version: str, model_snapshot: dict[str, Any] | None) -> InterTextualReportDriver:
        """Resolve the frozen logical profile; v1 always uses local legacy template."""
        ...

    @abstractmethod
    def getTextualSnapshot(self, llm_version: str) -> dict[str, Any]: ...
