from abc import ABC, abstractmethod


class InterDependencyHealthDriver(ABC):
    @abstractmethod
    def checkPostgres(self) -> bool: ...

    @abstractmethod
    def checkRedis(self) -> bool: ...
