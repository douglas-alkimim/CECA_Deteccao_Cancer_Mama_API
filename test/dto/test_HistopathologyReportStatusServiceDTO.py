from dataclasses import asdict

from src.dto.HistopathologyReportStatusServiceDTO import HistopathologyReportStatusServiceDTO


def test_status_service_dto_preserves_unknown_stage_and_progress_as_null():
    dto = HistopathologyReportStatusServiceDTO("report-id", "proc", None, None)

    assert asdict(dto) == {"laudo_id": "report-id", "status": "proc", "stage": None, "progress": None}
