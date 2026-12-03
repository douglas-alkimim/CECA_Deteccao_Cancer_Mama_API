from src.controllers.GetPreReportPdfController import GetPreReportPdfController
from src.dto.AuthContextDTO import AuthContextDTO
from src.dto.PreReportPdfServiceDTO import PreReportPdfServiceDTO


class GetPreReportPdfView:
    def __init__(self, controller: GetPreReportPdfController) -> None:
        self._controller = controller

    def get(self, laudo_id: str, auth: AuthContextDTO) -> PreReportPdfServiceDTO:
        return self._controller.execute(laudo_id, auth.owner_id)
