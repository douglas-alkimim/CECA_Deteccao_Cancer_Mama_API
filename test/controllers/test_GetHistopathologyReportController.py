from unittest.mock import Mock

from src.controllers.GetHistopathologyReportController import GetHistopathologyReportController


def test_controller_preserves_identity_and_returns_service_result():
    service = Mock()
    result = GetHistopathologyReportController(service).execute("report", "owner")
    request = service.getReport.call_args.args[0]
    assert (request.laudo_id, request.owner_id) == ("report", "owner")
    assert result is service.getReport.return_value
