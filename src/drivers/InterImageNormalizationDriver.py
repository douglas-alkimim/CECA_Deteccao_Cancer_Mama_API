from abc import ABC, abstractmethod

from src.dto.NormalizeImageDriverDTO import NormalizeImageDriverDTO
from src.dto.NormalizedImageDriverDTO import NormalizedImageDriverDTO


class InterImageNormalizationDriver(ABC):
    @abstractmethod
    def normalizeImage(self, dto: NormalizeImageDriverDTO) -> NormalizedImageDriverDTO: ...

