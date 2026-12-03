from abc import ABC, abstractmethod

from src.dto.CleanupDemoSessionDriverDTO import CleanupDemoSessionDriverDTO
from src.dto.CleanupDemoSessionResultDriverDTO import CleanupDemoSessionResultDriverDTO


class InterDemoCleanupDriver(ABC):
    @abstractmethod
    def cleanupDemoSession(
        self, dto: CleanupDemoSessionDriverDTO
    ) -> CleanupDemoSessionResultDriverDTO: ...
