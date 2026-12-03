import inspect

import pytest

from src.drivers.InterHistopathologyReportDriver import InterHistopathologyReportDriver


def test_interface_is_pure_abstract_and_declares_expected_contract():
    expected = {'confirmReportPublication', 'failReportPublication', 'listAppTokens', 'updateError', 'modelVersionExists', 'createAppToken', 'findReport', 'createAppUser', 'findUserByToken', 'insertReport', 'listAppUsers', 'insertAuditLog', 'revokeAppToken', 'updateResult', 'imageExists', 'updateStatus', 'insertInferenceResult', 'resolveUserImageBaseUrl', 'deleteAppUser'}
    assert InterHistopathologyReportDriver.__abstractmethods__ == expected
    public = {key: value for key, value in vars(InterHistopathologyReportDriver).items() if callable(value) and not key.startswith('_')}
    assert set(public) == expected
    assert all(getattr(value, '__isabstractmethod__', False) for value in public.values())
    with pytest.raises(TypeError):
        InterHistopathologyReportDriver()


def test_contract_has_no_model_or_runtime_object_arguments():
    for method in InterHistopathologyReportDriver.__abstractmethods__:
        signature = inspect.signature(getattr(InterHistopathologyReportDriver, method))
        for parameter in signature.parameters.values():
            if parameter.name != 'self':
                assert parameter.annotation is not inspect.Parameter.empty
                assert 'Model' not in str(parameter.annotation).replace('ModelVersion', 'Version')


def test_additive_execution_interface_does_not_make_legacy_repository_abstract():
    from src.drivers.ImplePostgresHistopathologyReportDriver import ImplePostgresHistopathologyReportDriver

    assert not inspect.isabstract(ImplePostgresHistopathologyReportDriver)
