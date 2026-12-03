import hashlib
from unittest.mock import Mock

import pytest

from src.errors.InfrastructureError import InfrastructureError
from src.services.RateLimitService import RateLimitService


@pytest.mark.parametrize("operation,limit,window", [
    ("POST", 10, 60), ("GET", 60, 60), ("UPLOAD", 10, 60),
    ("SESSION", 60, 60), ("LOGIN_IP", 5, 900), ("LOGIN_ACCOUNT", 5, 900),
])
def test_shared_owner_key_and_window_do_not_include_credentials(operation, limit, window):
    driver = Mock()
    driver.consume.return_value = 12
    assert RateLimitService(driver).check("owner-synthetic", operation) == 12
    driver.consume.assert_called_once_with("cancer:rate:v2:" + operation + ":" + hashlib.sha256(b"owner-synthetic").hexdigest(), limit, window)


@pytest.mark.parametrize("value", [-1, 901, "secret", None, True])
def test_invalid_transport_response_is_safe_unavailable(value):
    driver = Mock()
    driver.consume.return_value = value
    with pytest.raises(InfrastructureError) as failure:
        RateLimitService(driver).check("synthetic-owner", "GET")
    assert failure.value.code == "rate_limit_unavailable"


def test_redis_exception_is_sanitized():
    driver = Mock()
    driver.consume.side_effect = RuntimeError("synthetic-secret")
    with pytest.raises(InfrastructureError) as failure:
        RateLimitService(driver).check("synthetic-owner", "POST")
    assert "synthetic-secret" not in str(failure.value)
