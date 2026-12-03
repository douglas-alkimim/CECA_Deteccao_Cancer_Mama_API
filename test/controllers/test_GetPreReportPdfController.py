from unittest.mock import Mock

from src.controllers.GetPreReportPdfController import GetPreReportPdfController


def test_controller_binds_report_and_owner_for_pdf():
    service = Mock()
    result = GetPreReportPdfController(service).execute("report", "owner")
    request = service.getPdf.call_args.args[0]
    assert (request.laudo_id, request.owner_id) == ("report", "owner")
    assert result is service.getPdf.return_value
