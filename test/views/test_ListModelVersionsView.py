from unittest.mock import Mock

from src.views.ListModelVersionsView import ListModelVersionsView


def test_returns_http_ok_with_controller_catalog():
    controller = Mock()
    controller.execute.return_value = {"pre_diagnosis_versions": []}

    assert ListModelVersionsView(controller).get() == (
        200, {"pre_diagnosis_versions": []}
    )
