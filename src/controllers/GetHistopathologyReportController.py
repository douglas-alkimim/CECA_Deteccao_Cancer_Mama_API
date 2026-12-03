from src.dto.GetHistopathologyReportServiceDTO import GetHistopathologyReportServiceDTO
from src.dto.HistopathologyReportResponseServiceDTO import (
    HistopathologyReportResponseServiceDTO,
)
from src.services.GetHistopathologyReportService import GetHistopathologyReportService


class GetHistopathologyReportController:
    def __init__(self, service: GetHistopathologyReportService) -> None:
        self._service = service

    def execute(
        self, laudo_id: str, owner_id: str
    ) -> HistopathologyReportResponseServiceDTO:
        return self._service.getReport(
            GetHistopathologyReportServiceDTO(laudo_id=laudo_id, owner_id=owner_id)
        )
