from unittest.mock import Mock

from src.services.DependencyHealthService import DependencyHealthService


def test_dependency_failures_are_independent_and_sanitized():
    driver = Mock()
    driver.checkPostgres.side_effect = RuntimeError("synthetic-secret")
    driver.checkRedis.return_value = True
    assert DependencyHealthService(driver).check() == {"postgres": False, "redis": True}
    driver.checkRedis.assert_called_once_with()
