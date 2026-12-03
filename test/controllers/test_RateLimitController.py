from unittest.mock import Mock

from src.controllers.RateLimitController import RateLimitController


def test_controller_preserves_shared_quota_decision():
    service = Mock()
    service.check.return_value = 17
    assert RateLimitController(service).check("owner", "GET") == 17
    service.check.assert_called_once_with("owner", "GET")
