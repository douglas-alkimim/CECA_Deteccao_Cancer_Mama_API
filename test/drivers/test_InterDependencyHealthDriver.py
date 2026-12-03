import pytest

from src.drivers.InterDependencyHealthDriver import InterDependencyHealthDriver


def test_health_interface_requires_both_checks():
    with pytest.raises(TypeError):
        InterDependencyHealthDriver()
