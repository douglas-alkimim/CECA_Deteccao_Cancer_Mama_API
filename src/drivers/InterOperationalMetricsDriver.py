from abc import ABC, abstractmethod


class InterOperationalMetricsDriver(ABC):
    @abstractmethod
    def collectMetrics(self) -> dict[str, float]: ...

    @abstractmethod
    def close(self) -> None: ...
