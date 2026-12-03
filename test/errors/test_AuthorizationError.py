from src.errors.AuthorizationError import AuthorizationError


def test_authorization_error_preserves_safe_code_and_message():
    error = AuthorizationError("forbidden", "Access denied")
    assert error.code == "forbidden" and str(error) == "Access denied" and error.details == {}
