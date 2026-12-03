from src.controllers.GetHistopathologyReportStatusController import (
    GetHistopathologyReportStatusController,
)
from src.dto.AuthContextDTO import AuthContextDTO
from src.dto.HistopathologyReportStatusViewDTO import HistopathologyReportStatusViewDTO


class GetHistopathologyReportStatusView:
    def __init__(self, controller: GetHistopathologyReportStatusController) -> None:
        self._controller = controller

    def get(
        self, laudo_id: str, auth: AuthContextDTO
    ) -> tuple[int, dict]:
        result = self._controller.execute(laudo_id, auth.owner_id)
        response = HistopathologyReportStatusViewDTO(
            laudo_id=result.laudo_id,
            status=result.status,
            stage=result.stage,
            progress=result.progress,
        )
        return 200, response.toDict()
