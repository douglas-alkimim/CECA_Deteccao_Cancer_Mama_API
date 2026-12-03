from abc import ABC, abstractmethod


class InterPasswordHashDriver(ABC):
    @abstractmethod
    def hashPassword(self, password: str) -> str: ...

    @abstractmethod
    def verifyPassword(self, password: str, encoded_hash: str) -> bool: ...

    @abstractmethod
    def needsRehash(self, encoded_hash: str) -> bool: ...

