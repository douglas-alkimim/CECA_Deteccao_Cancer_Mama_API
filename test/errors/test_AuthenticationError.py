from src.errors.AuthenticationError import AuthenticationError


def test_authentication_error_preserves_safe_code_and_message():
    error = AuthenticationError("unauthorized", "Authentication required")
    assert error.code == "unauthorized" and str(error) == "Authentication required" and error.details == {}
