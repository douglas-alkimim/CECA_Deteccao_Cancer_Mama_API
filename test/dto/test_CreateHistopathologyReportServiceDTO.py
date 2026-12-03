from src.dto.CreateHistopathologyReportServiceDTO import CreateHistopathologyReportServiceDTO


def test_service_request_preserves_identity_versions_and_legacy_context():
    context = {"note": "synthetic-private-context"}
    payload = {"input_image_base64": "synthetic-image-placeholder"}
    dto = CreateHistopathologyReportServiceDTO(
        "owner-id", 17, "v2", "synthetic-v1", "default", context, payload, "correlation-id"
    )

    assert dto.owner_id == "owner-id" and dto.image_id == 17
    assert dto.llm_version == "v2" and dto.pre_diagnosis_version == "synthetic-v1"
    assert dto.patient_context is context and dto.payload is payload
    assert dto.correlation_id == "correlation-id"
    assert dto.web_session_id is None
