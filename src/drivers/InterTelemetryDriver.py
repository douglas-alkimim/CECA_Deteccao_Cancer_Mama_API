from abc import ABC, abstractmethod

from src.dto.TelemetryEventDriverDTO import TelemetryEventDriverDTO
from src.dto.TelemetryMetricDriverDTO import TelemetryMetricDriverDTO


class InterTelemetryDriver(ABC):
    @abstractmethod
    def recordEvent(self, dto: TelemetryEventDriverDTO) -> None: ...

    @abstractmethod
    def observeMetric(self, dto: TelemetryMetricDriverDTO) -> None: ...
