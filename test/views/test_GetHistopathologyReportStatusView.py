from types import SimpleNamespace
from unittest.mock import Mock

from src.dto.AuthContextDTO import AuthContextDTO
from src.views.GetHistopathologyReportStatusView import GetHistopathologyReportStatusView


def test_status_uses_authenticated_owner_and_does_not_invent_progress():
    controller = Mock()
    controller.execute.return_value = SimpleNamespace(laudo_id="report", status="running_inference", stage="running_inference", progress=None)
    status, response = GetHistopathologyReportStatusView(controller).get("report", AuthContextDTO("owner", None, None, []))
    controller.execute.assert_called_once_with("report", "owner")
    assert status == 200 and response["stage"] == "running_inference" and response["progress"] is None
