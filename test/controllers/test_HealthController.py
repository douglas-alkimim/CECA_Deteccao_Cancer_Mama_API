from unittest.mock import Mock

from src.controllers.HealthController import HealthController


def test_registry_is_not_queried_when_database_is_down():
    dependencies, workers = Mock(), Mock()
    dependencies.check.return_value = {"postgres": False, "redis": True}
    assert HealthController(dependencies, workers).check() == {"postgres": False, "redis": True, "worker": False}
    workers.check.assert_not_called()


def test_worker_readiness_is_combined_with_dependencies():
    dependencies, workers = Mock(), Mock()
    dependencies.check.return_value = {"postgres": True, "redis": True}
    workers.check.return_value = True
    assert all(HealthController(dependencies, workers).check().values())
