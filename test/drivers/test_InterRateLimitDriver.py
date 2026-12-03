import pytest

from src.drivers.InterRateLimitDriver import InterRateLimitDriver


def test_rate_limit_interface_requires_a_concrete_transport():
    with pytest.raises(TypeError):
        InterRateLimitDriver()
