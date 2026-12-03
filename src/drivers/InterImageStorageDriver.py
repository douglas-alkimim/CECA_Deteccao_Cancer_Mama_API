from abc import ABC, abstractmethod

from src.dto.ImagePathDriverDTO import ImagePathDriverDTO
from src.dto.ResolveImagePathDriverDTO import ResolveImagePathDriverDTO


class InterImageStorageDriver(ABC):
    """Owner-scoped HTTP image source, not storage of generated artifacts.

    Resolution must validate accessibility. Result.source_status distinguishes
    available/missing/unavailable; technical failures must never become missing.
    URLs are internal only; original and heatmap remain in report PostgreSQL.
    """

    @abstractmethod
    def resolveImagePath(
        self, dto: ResolveImagePathDriverDTO
    ) -> ImagePathDriverDTO: ...
