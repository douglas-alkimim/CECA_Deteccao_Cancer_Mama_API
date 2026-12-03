import pytest

from src.dto.CleanupDemoSessionResponseServiceDTO import CleanupDemoSessionResponseServiceDTO


def test_cleanup_response_exposes_retry_only_for_deferred_work():
    assert CleanupDemoSessionResponseServiceDTO("deferred", 1, 2, 3).shouldRetry is True
    assert CleanupDemoSessionResponseServiceDTO("completed", 1, 0, 3).shouldRetry is False


@pytest.mark.parametrize("values", [
    ("bad", 0, 0, 0), ("completed", -1, 0, 0), ("completed", 0, True, 0),
])
def test_cleanup_response_rejects_invalid_values(values):
    with pytest.raises(ValueError):
        CleanupDemoSessionResponseServiceDTO(*values)
