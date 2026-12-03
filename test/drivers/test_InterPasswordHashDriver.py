import inspect

from src.drivers.InterPasswordHashDriver import InterPasswordHashDriver


def test_contract_is_abstract_and_declares_hash_lifecycle():
    assert inspect.isabstract(InterPasswordHashDriver)
    assert InterPasswordHashDriver.__abstractmethods__ == {
        "hashPassword", "verifyPassword", "needsRehash"
    }
