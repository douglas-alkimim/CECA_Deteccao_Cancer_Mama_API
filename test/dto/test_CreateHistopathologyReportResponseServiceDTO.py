from dataclasses import asdict

from src.dto.CreateHistopathologyReportResponseServiceDTO import CreateHistopathologyReportResponseServiceDTO


def test_service_acceptance_response_keeps_requested_versions():
    versions = {"llm_version": "v2", "pre_diagnosis_version": "synthetic-v1"}
    dto = CreateHistopathologyReportResponseServiceDTO("report-id", "proc", versions, "default")

    assert asdict(dto) == {
        "laudo_id": "report-id", "status": "proc", "model_versions": versions, "format": "default",
    }
