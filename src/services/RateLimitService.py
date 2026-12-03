import hashlib

from src.drivers.InterRateLimitDriver import InterRateLimitDriver
from src.errors.InfrastructureError import InfrastructureError


class RateLimitService:
    def __init__(self, driver: InterRateLimitDriver) -> None:
        self._driver = driver

    def check(self, owner_id: str, operation: str) -> int:
        limits = {
            "POST": (10, 60), "GET": (60, 60),
            "UPLOAD": (10, 60), "SESSION": (60, 60),
            "LOGIN_IP": (5, 900), "LOGIN_ACCOUNT": (5, 900),
        }
        if operation not in limits or not isinstance(owner_id, str) or not owner_id:
            raise ValueError("rate_limit_configuration_invalid")
        identity = hashlib.sha256(owner_id.encode("utf-8")).hexdigest()
        try:
            limit, window = limits[operation]
            retry_after = self._driver.consume(f"cancer:rate:v2:{operation}:{identity}", limit, window)
            if type(retry_after) is not int or not 0 <= retry_after <= window:
                raise ValueError("rate_limit_unavailable")
            return retry_after
        except Exception:
            raise InfrastructureError("rate_limit_unavailable", "Request limit service unavailable") from None
