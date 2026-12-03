import pytest

from src.dto.CleanupDemoSessionResultDriverDTO import CleanupDemoSessionResultDriverDTO


def test_cleanup_driver_result_accepts_aggregate_counts_only():
    result = CleanupDemoSessionResultDriverDTO("completed", 2, 0, 4, True)
    assert (result.deleted_reports, result.retained_ambiguous_reports) == (2, 4)


def test_cleanup_driver_result_rejects_negative_count():
    with pytest.raises(ValueError):
        CleanupDemoSessionResultDriverDTO("completed", 0, 0, -1)
