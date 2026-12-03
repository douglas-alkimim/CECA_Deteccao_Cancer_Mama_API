from unittest.mock import Mock

from src.dto.AuthContextDTO import AuthContextDTO
from src.dto.CreateHistopathologyReportResponseServiceDTO import CreateHistopathologyReportResponseServiceDTO
from src.views.CreateHistopathologyReportView import CreateHistopathologyReportView


def test_creation_binds_authenticated_owner_and_internal_correlation():
    controller = Mock()
    controller.execute.return_value = CreateHistopathologyReportResponseServiceDTO("report", "proc", {}, "default")
    view = CreateHistopathologyReportView(controller)
    status, response = view.post(
        {"image_id": 1, "model": {"pre_diagnosis_version": "v0", "llm_version": "v1"}, "owner_id": "forged"},
        AuthContextDTO("actual-owner", None, None, []), correlation_id="synthetic-correlation")
    dto, owner = controller.execute.call_args.args
    assert status == 202 and response["status"] == "proc"
    assert dto.image_id == 1 and owner == "actual-owner"
    assert controller.execute.call_args.kwargs == {"correlation_id": "synthetic-correlation"}
