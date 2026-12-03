from unittest.mock import Mock

import pytest

from src.dto.AdminCreateTokenDTO import AdminCreateTokenDTO
from src.dto.AdminCreateUserDTO import AdminCreateUserDTO
from src.dto.AppTokenDTO import AppTokenDTO
from src.dto.AppTokenIssuedDTO import AppTokenIssuedDTO
from src.dto.AppUserDTO import AppUserDTO
from src.dto.InsertAuditLogRepositoryDTO import InsertAuditLogRepositoryDTO
from src.errors.DomainValidationError import DomainValidationError
from src.errors.NotFoundError import NotFoundError
from src.services.AdminUserManagementService import AdminUserManagementService


@pytest.fixture
def driver():
    return Mock()


@pytest.fixture
def service(driver):
    return AdminUserManagementService(driver)


def test_create_user_normalizes_name_and_audits(service, driver):
    user = AppUserDTO('user-1', 'Synthetic', 'https://example.invalid', True)
    driver.createAppUser.return_value = user
    assert service.createUser(AdminCreateUserDTO(' Synthetic ', 'https://example.invalid '), 'actor-1') == user
    driver.createAppUser.assert_called_once_with(name='Synthetic', image_base_url='https://example.invalid')
    driver.insertAuditLog.assert_called_once_with(InsertAuditLogRepositoryDTO(
        'actor-1', 'admin.user.create', 'user', 'user-1', {'name': 'Synthetic'}))


@pytest.mark.parametrize('name,url', [('', 'https://example.invalid'), ('  ', 'https://example.invalid'), ('Synthetic', 'ftp://example.invalid'), ('Synthetic', '')])
def test_invalid_user_does_not_write_or_audit(service, driver, name, url):
    with pytest.raises(DomainValidationError) as error:
        service.createUser(AdminCreateUserDTO(name, url), 'actor-1')
    assert error.value.code == 'invalid_payload'
    driver.createAppUser.assert_not_called()
    driver.insertAuditLog.assert_not_called()


def test_list_users_returns_driver_results(service, driver):
    users = [AppUserDTO('user-1', 'Synthetic', 'https://example.invalid', False)]
    driver.listAppUsers.return_value = users
    assert service.listUsers() == users
    driver.insertAuditLog.assert_not_called()


def test_delete_user_delegates_deactivation_and_audits(service, driver):
    driver.listAppUsers.return_value = [AppUserDTO('user-1', 'Synthetic', 'https://example.invalid', True)]
    service.deleteUser('user-1', None)
    driver.deleteAppUser.assert_called_once_with('user-1')
    driver.insertAuditLog.assert_called_once_with(InsertAuditLogRepositoryDTO(
        None, 'admin.user.delete', 'user', 'user-1'))


def test_delete_missing_user_does_not_mutate_or_audit(service, driver):
    driver.listAppUsers.return_value = []
    with pytest.raises(NotFoundError) as error:
        service.deleteUser('missing', 'actor-1')
    assert error.value.code == 'user_not_found'
    driver.deleteAppUser.assert_not_called()
    driver.insertAuditLog.assert_not_called()


def test_create_token_audits_metadata_without_secret(service, driver):
    issued = AppTokenIssuedDTO('token-1', 'user-1', 'synthetic-secret', 'test')
    driver.createAppToken.return_value = issued
    assert service.createToken(AdminCreateTokenDTO('user-1', 'test'), 'actor-1') == issued
    driver.createAppToken.assert_called_once_with('user-1', 'test')
    driver.insertAuditLog.assert_called_once_with(InsertAuditLogRepositoryDTO(
        'actor-1', 'admin.token.create', 'token', 'token-1', {'user_id': 'user-1', 'label': 'test'}))
    assert issued.token not in repr(driver.insertAuditLog.call_args)


def test_create_token_missing_user_is_not_audited(service, driver):
    driver.createAppToken.side_effect = ValueError('missing user')
    with pytest.raises(NotFoundError) as error:
        service.createToken(AdminCreateTokenDTO('missing'), 'actor-1')
    assert error.value.code == 'user_not_found'
    driver.insertAuditLog.assert_not_called()


@pytest.mark.parametrize('user_id', [None, 'user-1'])
def test_list_tokens_passes_optional_filter(service, driver, user_id):
    tokens = [AppTokenDTO('token-1', 'user-1', None, True)]
    driver.listAppTokens.return_value = tokens
    assert service.listTokens(user_id) == tokens
    driver.listAppTokens.assert_called_once_with(user_id=user_id)
    driver.insertAuditLog.assert_not_called()


def test_revoke_token_audits_even_when_driver_has_no_result(service, driver):
    driver.revokeAppToken.return_value = None
    service.revokeToken('missing-or-revoked', 'actor-1')
    driver.revokeAppToken.assert_called_once_with('missing-or-revoked')
    driver.insertAuditLog.assert_called_once_with(InsertAuditLogRepositoryDTO(
        'actor-1', 'admin.token.revoke', 'token', 'missing-or-revoked'))
