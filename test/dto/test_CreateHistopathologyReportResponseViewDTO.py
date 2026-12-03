from src.dto.CreateHistopathologyReportResponseViewDTO import CreateHistopathologyReportResponseViewDTO


def test_public_acceptance_response_serializes_model_without_internal_data():
    model = {"llm_version": "v1", "pre_diagnosis_version": "v0"}
    dto = CreateHistopathologyReportResponseViewDTO("report-id", "proc", model, "default")

    assert dto.toDict() == {
        "laudo_id": "report-id", "status": "proc", "model": model, "format": "default",
    }
    assert not {"owner_id", "patient_context", "payload"}.intersection(dto.toDict())
