from unittest.mock import MagicMock

from src.controllers.CreateHistopathologyReportController import (
    CreateHistopathologyReportController,
)
from src.dto.CreateHistopathologyReportResponseServiceDTO import (
    CreateHistopathologyReportResponseServiceDTO,
)
from src.dto.CreateHistopathologyReportViewDTO import CreateHistopathologyReportViewDTO
from src.dto.ModelVersionViewDTO import ModelVersionViewDTO


def test_controller_maps_view_dto_to_service():
    service = MagicMock()
    service.createReport.return_value = CreateHistopathologyReportResponseServiceDTO(
        laudo_id="uuid-1",
        status="proc",
        model_versions={"llm_version": "v1", "pre_diagnosis_version": "v0"},
        format="default",
    )
    controller = CreateHistopathologyReportController(service)
    view_dto = CreateHistopathologyReportViewDTO(
        image_id=123,
        model=ModelVersionViewDTO(llm_version="v1", pre_diagnosis_version="v0"),
    )
    result = controller.execute(view_dto, "owner-1")
    assert result.laudo_id == "uuid-1"
    call_args = service.createReport.call_args[0][0]
    assert call_args.owner_id == "owner-1"
    assert call_args.image_id == 123
