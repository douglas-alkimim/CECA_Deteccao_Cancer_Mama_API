from abc import ABC, abstractmethod

from src.dto.AuthContextDTO import AuthContextDTO


class InterAuthDriver(ABC):
    @abstractmethod
    def validateBearerToken(self, token: str) -> AuthContextDTO: ...
