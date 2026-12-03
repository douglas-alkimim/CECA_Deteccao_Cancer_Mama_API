import inspect

import pytest

from src.drivers.InterTextualReportRegistryDriver import InterTextualReportRegistryDriver


def test_interface_is_pure_abstract_and_declares_expected_contract():
    expected = {'resolveTextualReportDriver', 'getTextualSnapshot'}
    assert InterTextualReportRegistryDriver.__abstractmethods__ == expected
    public = {key: value for key, value in vars(InterTextualReportRegistryDriver).items() if callable(value) and not key.startswith('_')}
    assert set(public) == expected
    assert all(getattr(value, '__isabstractmethod__', False) for value in public.values())
    with pytest.raises(TypeError):
        InterTextualReportRegistryDriver()


def test_contract_has_no_model_or_runtime_object_arguments():
    for method in InterTextualReportRegistryDriver.__abstractmethods__:
        signature = inspect.signature(getattr(InterTextualReportRegistryDriver, method))
        for parameter in signature.parameters.values():
            if parameter.name != 'self':
                assert parameter.annotation is not inspect.Parameter.empty
                assert 'Model' not in str(parameter.annotation).replace('ModelVersion', 'Version')
