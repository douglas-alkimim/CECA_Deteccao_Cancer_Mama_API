from unittest.mock import MagicMock, Mock

import pytest

import scripts.seed_dev as seed_dev


def test_seed_configures_demo_account_without_logging_credentials(monkeypatch, capsys):
    connection = Mock()
    engine = MagicMock()
    engine.begin.return_value.__enter__.return_value = connection
    monkeypatch.setattr(seed_dev, "create_engine", Mock(return_value=engine))
    session_driver_factory = Mock()
    session_service_factory = Mock()
    monkeypatch.setattr(seed_dev, "ImplePostgresWebSessionDriver", session_driver_factory)
    monkeypatch.setattr(seed_dev, "WebSessionService", session_service_factory)
    monkeypatch.setattr(seed_dev, "ImpleArgon2PasswordHashDriver", Mock())
    monkeypatch.setattr(seed_dev, "DEMO_LOGIN", "private-login")
    monkeypatch.setattr(seed_dev, "DEMO_PASSWORD", "private-password")
    monkeypatch.setattr(seed_dev, "DEMO_NAME", "Demo User")

    seed_dev.seed()

    session_service_factory.return_value.seedDemoUser.assert_called_once_with(
        "private-login", "private-password", "Demo User", seed_dev.DEV_IMAGE_BASE_URL
    )
    session_driver_factory.return_value.close.assert_called_once_with()
    output = capsys.readouterr().out
    assert "private-password" not in output and "private-login" not in output


def test_seed_rejects_partial_demo_credentials_before_database_access(monkeypatch):
    engine_factory = Mock()
    monkeypatch.setattr(seed_dev, "create_engine", engine_factory)
    monkeypatch.setattr(seed_dev, "DEMO_LOGIN", "demo")
    monkeypatch.setattr(seed_dev, "DEMO_PASSWORD", "")

    with pytest.raises(ValueError, match="configured together"):
        seed_dev.seed()

    engine_factory.assert_not_called()
