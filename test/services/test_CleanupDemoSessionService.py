from unittest.mock import Mock
from uuid import uuid4

from src.dto.CleanupDemoSessionRequestServiceDTO import CleanupDemoSessionRequestServiceDTO
from src.dto.CleanupDemoSessionResultDriverDTO import CleanupDemoSessionResultDriverDTO
from src.services.CleanupDemoSessionService import CleanupDemoSessionService


def test_cleanup_service_maps_boundary_and_retry_signal():
    driver = Mock()
    driver.cleanupDemoSession.return_value = CleanupDemoSessionResultDriverDTO(
        "deferred", 1, 2, 3
    )
    identifier = uuid4()

    result = CleanupDemoSessionService(driver).cleanupSession(
        CleanupDemoSessionRequestServiceDTO(identifier)
    )

    assert (result.status, result.deleted_reports, result.deferred_reports) == (
        "deferred", 1, 2
    )
    assert result.shouldRetry is True
    assert driver.cleanupDemoSession.call_args.args[0].session_id == identifier
