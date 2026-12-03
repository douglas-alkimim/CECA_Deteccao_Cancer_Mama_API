from src.openapi.ErrorResponseSchema import ErrorResponseSchema


def test_error_details_default_is_independent():
    first = ErrorResponseSchema(code="error", message="safe", correlation_id="a")
    second = ErrorResponseSchema(code="error", message="safe", correlation_id="b")
    first.details["synthetic"] = 1
    assert second.details == {} and second.model_dump()["correlation_id"] == "b"
