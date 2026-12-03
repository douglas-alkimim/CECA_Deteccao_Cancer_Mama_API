from abc import ABC, abstractmethod


class InterRateLimitDriver(ABC):
    @abstractmethod
    def consume(self, key: str, limit: int, window_seconds: int) -> int:
        """Return zero when accepted, otherwise a positive Retry-After in seconds."""
        ...
