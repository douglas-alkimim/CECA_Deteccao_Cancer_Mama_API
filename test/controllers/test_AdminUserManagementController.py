from unittest.mock import Mock

import pytest

from src.controllers.AdminUserManagementController import AdminUserManagementController
from src.dto.AdminCreateTokenDTO import AdminCreateTokenDTO
from src.dto.AdminCreateUserDTO import AdminCreateUserDTO
from src.dto.AppTokenDTO import AppTokenDTO
from src.dto.AppTokenIssuedDTO import AppTokenIssuedDTO
from src.dto.AppUserDTO import AppUserDTO
from src.errors.NotFoundError import NotFoundError


@pytest.fixture
def service():
    return Mock()


@pytest.fixture
def controller(service):
    return AdminUserManagementController(service)


def test_create_user_maps_input_and_public_response(controller, service):
    service.createUser.return_value = AppUserDTO('user-1', 'Synthetic', 'https://example.invalid', True)
    assert controller.createUser({'name': 'Synthetic', 'image_base_url': 'https://example.invalid'}, 'actor-1') == {
        'id': 'user-1', 'name': 'Synthetic', 'image_base_url': 'https://example.invalid', 'is_active': True}
    service.createUser.assert_called_once_with(AdminCreateUserDTO('Synthetic', 'https://example.invalid'), actor_user_id='actor-1')


def test_list_users_maps_active_and_inactive_users(controller, service):
    service.listUsers.return_value = [AppUserDTO('user-1', 'Synthetic', 'https://example.invalid', False)]
    assert controller.listUsers() == [{'id': 'user-1', 'name': 'Synthetic', 'image_base_url': 'https://example.invalid', 'is_active': False}]


def test_delete_user_forwards_actor_and_propagates_not_found(controller, service):
    controller.deleteUser('user-1', 'actor-1')
    service.deleteUser.assert_called_once_with('user-1', actor_user_id='actor-1')
    service.deleteUser.side_effect = NotFoundError('user_not_found', 'User not found')
    with pytest.raises(NotFoundError):
        controller.deleteUser('missing', None)


@pytest.mark.parametrize('label', [None, 'synthetic'])
def test_create_token_returns_secret_only_at_issuance(controller, service, label):
    service.createToken.return_value = AppTokenIssuedDTO('token-1', 'user-1', 'synthetic-secret', label)
    assert controller.createToken({'user_id': 'user-1', 'label': label}, 'actor-1') == {
        'id': 'token-1', 'user_id': 'user-1', 'label': label, 'token': 'synthetic-secret'}
    service.createToken.assert_called_once_with(AdminCreateTokenDTO('user-1', label), actor_user_id='actor-1')


@pytest.mark.parametrize('user_id', [None, 'user-1'])
def test_list_tokens_exposes_only_metadata(controller, service, user_id):
    service.listTokens.return_value = [AppTokenDTO('token-1', 'user-1', 'synthetic', True)]
    assert controller.listTokens(user_id) == [{'id': 'token-1', 'user_id': 'user-1', 'label': 'synthetic', 'is_active': True}]
    service.listTokens.assert_called_once_with(user_id=user_id)


def test_revoke_token_forwards_identifier_and_actor(controller, service):
    assert controller.revokeToken('token-1', 'actor-1') is None
    service.revokeToken.assert_called_once_with('token-1', actor_user_id='actor-1')
