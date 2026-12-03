from unittest.mock import Mock

from src.controllers.ListModelVersionsController import ListModelVersionsController


def test_returns_service_version_catalog():
    service = Mock()
    service.listVersions.return_value = {"active_pre_diagnosis_version": "v3"}

    assert ListModelVersionsController(service).execute() == {
        "active_pre_diagnosis_version": "v3"
    }
    service.listVersions.assert_called_once_with()
