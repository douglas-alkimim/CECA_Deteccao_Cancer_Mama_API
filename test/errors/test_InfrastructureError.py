from src.errors.InfrastructureError import InfrastructureError


def test_infrastructure_error_keeps_explicit_safe_details():
    error = InfrastructureError("unavailable", "Service unavailable", {"retryable": True})
    assert error.code == "unavailable" and error.details == {"retryable": True}
