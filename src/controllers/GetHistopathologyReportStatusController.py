from src.dto.GetHistopathologyReportServiceDTO import GetHistopathologyReportServiceDTO
from src.dto.HistopathologyReportStatusServiceDTO import (
    HistopathologyReportStatusServiceDTO,
)
from src.services.GetHistopathologyReportStatusService import (
    GetHistopathologyReportStatusService,
)


class GetHistopathologyReportStatusController:
    def __init__(self, service: GetHistopathologyReportStatusService) -> None:
        self._service = service

    def execute(
        self, laudo_id: str, owner_id: str
    ) -> HistopathologyReportStatusServiceDTO:
        return self._service.getStatus(
            GetHistopathologyReportServiceDTO(laudo_id=laudo_id, owner_id=owner_id)
        )
