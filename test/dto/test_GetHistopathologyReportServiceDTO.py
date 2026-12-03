from dataclasses import asdict

from src.dto.GetHistopathologyReportServiceDTO import GetHistopathologyReportServiceDTO


def test_report_query_keeps_report_id_and_authenticated_owner():
    dto = GetHistopathologyReportServiceDTO("report-id", "authenticated-owner-id")

    assert asdict(dto) == {"laudo_id": "report-id", "owner_id": "authenticated-owner-id"}
