import pytest
from src.drivers.InterTracingDriver import InterTracingDriver


def test_interface_is_abstract():
    with pytest.raises(TypeError):
        InterTracingDriver()
