from src.services.RateLimitService import RateLimitService


class RateLimitController:
    def __init__(self, service: RateLimitService) -> None:
        self._service = service

    def check(self, owner_id: str, operation: str) -> int:
        return self._service.check(owner_id, operation)
