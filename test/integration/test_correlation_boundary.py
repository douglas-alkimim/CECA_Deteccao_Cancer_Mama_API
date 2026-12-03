from src.controllers.CreateHistopathologyReportController import CreateHistopathologyReportController
from src.dto.AuthContextDTO import AuthContextDTO
from src.dto.CreateHistopathologyReportResponseServiceDTO import CreateHistopathologyReportResponseServiceDTO
from src.views.CreateHistopathologyReportView import CreateHistopathologyReportView


def test_creation_correlation_is_internal_and_does_not_enter_payload():
    class Service:
        def createReport(self, dto):
            self.dto = dto
            return CreateHistopathologyReportResponseServiceDTO("id", "proc", {}, "default")

    service = Service()
    view = CreateHistopathologyReportView(CreateHistopathologyReportController(service))
    view.post({"image_id": 1, "model": {"llm_version": "v1", "pre_diagnosis_version": "v0"}},
              AuthContextDTO("owner", None, None, []), correlation_id="correlation-synthetic")
    assert service.dto.correlation_id == "correlation-synthetic"
    assert "correlation_id" not in service.dto.payload
