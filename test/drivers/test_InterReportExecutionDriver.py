import inspect

import pytest

from src.drivers.InterReportExecutionDriver import InterReportExecutionDriver
from src.dto.AcquireReportExecutionResultDriverDTO import AcquireReportExecutionResultDriverDTO


def test_interface_is_pure_abstract_and_declares_expected_contract():
    expected = {'completeReport', 'renewReportLease', 'acquireReport', 'failReport', 'updateAttemptStatus', 'retryReport'}
    assert InterReportExecutionDriver.__abstractmethods__ == expected
    public = {key: value for key, value in vars(InterReportExecutionDriver).items() if callable(value) and not key.startswith('_')}
    assert set(public) == expected
    assert all(getattr(value, '__isabstractmethod__', False) for value in public.values())
    with pytest.raises(TypeError):
        InterReportExecutionDriver()


def test_contract_has_no_model_or_runtime_object_arguments():
    for method in InterReportExecutionDriver.__abstractmethods__:
        signature = inspect.signature(getattr(InterReportExecutionDriver, method))
        for parameter in signature.parameters.values():
            if parameter.name != 'self':
                assert parameter.annotation is not inspect.Parameter.empty
                assert 'Model' not in str(parameter.annotation).replace('ModelVersion', 'Version')


def test_acquisition_returns_explicit_outcome_instead_of_ambiguous_none():
    signature = inspect.signature(InterReportExecutionDriver.acquireReport)
    assert signature.return_annotation is AcquireReportExecutionResultDriverDTO
