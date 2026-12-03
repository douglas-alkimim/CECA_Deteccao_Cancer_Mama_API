from src.openapi.CreateHistopathologyReportResponseSchema import CreateHistopathologyReportResponseSchema


def test_response_keeps_requested_versions():
    model = {"llm_version": "v1", "pre_diagnosis_version": "v0"}
    response = CreateHistopathologyReportResponseSchema(laudo_id="id", status="proc", model=model, format="default")
    assert response.model_dump()["model"] == model
