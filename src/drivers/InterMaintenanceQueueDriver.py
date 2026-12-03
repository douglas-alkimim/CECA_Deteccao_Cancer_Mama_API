from abc import ABC, abstractmethod

from src.dto.CleanupDemoSessionJobDTO import CleanupDemoSessionJobDTO


class InterMaintenanceQueueDriver(ABC):
    @abstractmethod
    def publishCleanupDemoSessionJob(self, dto: CleanupDemoSessionJobDTO) -> None: ...

    @abstractmethod
    def scheduleCleanupDemoSessionJob(
        self, dto: CleanupDemoSessionJobDTO, delay_seconds: int
    ) -> None: ...
