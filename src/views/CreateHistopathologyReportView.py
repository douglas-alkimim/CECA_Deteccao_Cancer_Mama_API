from src.controllers.CreateHistopathologyReportController import (
    CreateHistopathologyReportController,
)
from src.dto.AuthContextDTO import AuthContextDTO
from src.dto.CreateHistopathologyReportResponseViewDTO import (
    CreateHistopathologyReportResponseViewDTO,
)
from src.dto.CreateHistopathologyReportViewDTO import CreateHistopathologyReportViewDTO


class CreateHistopathologyReportView:
    def __init__(self, controller: CreateHistopathologyReportController) -> None:
        self._controller = controller

    def post(
        self, body: dict, auth: AuthContextDTO, correlation_id: str | None = None, trace_context=None
    ) -> tuple[int, dict]:
        view_dto = CreateHistopathologyReportViewDTO.fromDict(body)
        if trace_context is not None:
            result = self._controller.execute(view_dto, auth.owner_id, correlation_id=correlation_id, trace_context=trace_context)
        elif correlation_id is None:
            result = self._controller.execute(view_dto, auth.owner_id)
        else:
            result = self._controller.execute(view_dto, auth.owner_id, correlation_id=correlation_id)
        response = CreateHistopathologyReportResponseViewDTO(
            laudo_id=result.laudo_id,
            status=result.status,
            model=result.model_versions,
            format=result.format,
        )
        return 202, response.toDict()
