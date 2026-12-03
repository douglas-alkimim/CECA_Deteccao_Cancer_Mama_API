import inspect

from src.drivers.InterImageNormalizationDriver import InterImageNormalizationDriver


def test_contract_is_abstract_and_declares_normalization():
    assert inspect.isabstract(InterImageNormalizationDriver)
    assert "normalizeImage" in InterImageNormalizationDriver.__abstractmethods__
