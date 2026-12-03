import pytest
from src.drivers.InterAuthDriver import InterAuthDriver


def test_authentication_contract_cannot_be_instantiated_without_implementation():
    with pytest.raises(TypeError):
        InterAuthDriver()
    assert InterAuthDriver.__abstractmethods__ == {"validateBearerToken"}
