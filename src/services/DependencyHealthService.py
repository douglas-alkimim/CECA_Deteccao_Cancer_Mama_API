from src.drivers.InterDependencyHealthDriver import InterDependencyHealthDriver


class DependencyHealthService:
    def __init__(self, driver: InterDependencyHealthDriver) -> None:
        self._driver = driver

    def check(self) -> dict:
        result = {}
        for name, check in (("postgres", self._driver.checkPostgres), ("redis", self._driver.checkRedis)):
            try:
                result[name] = check() is True
            except Exception:
                result[name] = False
        return result
