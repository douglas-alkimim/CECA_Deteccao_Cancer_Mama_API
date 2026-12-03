from src.dto.ErrorResponseDTO import ErrorResponseDTO


def test_error_response_uses_safe_envelope_and_normalizes_missing_details():
    dto = ErrorResponseDTO("not_found", "Report not found", "correlation-id")

    assert dto.toDict() == {
        "code": "not_found", "message": "Report not found", "details": {},
        "correlation_id": "correlation-id",
    }
    assert "payload" not in dto.toDict() and "token" not in dto.toDict()


def test_error_response_preserves_safe_detail_fields():
    dto = ErrorResponseDTO("invalid_payload", "Invalid request", "corr", {"field": "image_id"})

    assert dto.toDict()["details"] == {"field": "image_id"}
