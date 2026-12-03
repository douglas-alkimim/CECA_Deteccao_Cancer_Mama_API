from unittest.mock import Mock

from src.controllers.GetHistopathologyReportStatusController import GetHistopathologyReportStatusController


def test_controller_preserves_identity_and_returns_service_result():
    service = Mock()
    result = GetHistopathologyReportStatusController(service).execute("report", "owner")
    request = service.getStatus.call_args.args[0]
    assert (request.laudo_id, request.owner_id) == ("report", "owner")
    assert result is service.getStatus.return_value
