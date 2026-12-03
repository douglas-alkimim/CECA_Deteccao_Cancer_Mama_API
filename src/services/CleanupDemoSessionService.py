from src.drivers.InterDemoCleanupDriver import InterDemoCleanupDriver
from src.dto.CleanupDemoSessionDriverDTO import CleanupDemoSessionDriverDTO
from src.dto.CleanupDemoSessionRequestServiceDTO import CleanupDemoSessionRequestServiceDTO
from src.dto.CleanupDemoSessionResponseServiceDTO import CleanupDemoSessionResponseServiceDTO


class CleanupDemoSessionService:
    def __init__(self, driver: InterDemoCleanupDriver) -> None:
        self._driver = driver

    def cleanupSession(
        self, dto: CleanupDemoSessionRequestServiceDTO
    ) -> CleanupDemoSessionResponseServiceDTO:
        result = self._driver.cleanupDemoSession(
            CleanupDemoSessionDriverDTO(session_id=dto.session_id)
        )
        return CleanupDemoSessionResponseServiceDTO(
            status=result.status,
            deleted_reports=result.deleted_reports,
            deferred_reports=result.deferred_reports,
            retained_ambiguous_reports=result.retained_ambiguous_reports,
            already_completed=result.already_completed,
        )
