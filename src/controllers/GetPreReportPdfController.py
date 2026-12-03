from src.dto.GetHistopathologyReportServiceDTO import GetHistopathologyReportServiceDTO
from src.dto.PreReportPdfServiceDTO import PreReportPdfServiceDTO
from src.services.GetPreReportPdfService import GetPreReportPdfService


class GetPreReportPdfController:
    def __init__(self, service: GetPreReportPdfService) -> None:
        self._service = service

    def execute(self, laudo_id: str, owner_id: str) -> PreReportPdfServiceDTO:
        return self._service.getPdf(
            GetHistopathologyReportServiceDTO(laudo_id=laudo_id, owner_id=owner_id)
        )
