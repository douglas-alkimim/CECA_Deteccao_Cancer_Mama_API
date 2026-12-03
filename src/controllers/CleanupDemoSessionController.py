from uuid import UUID

from src.dto.CleanupDemoSessionJobDTO import CleanupDemoSessionJobDTO
from src.dto.CleanupDemoSessionRequestServiceDTO import CleanupDemoSessionRequestServiceDTO
from src.services.CleanupDemoSessionService import CleanupDemoSessionService


class CleanupDemoSessionController:
    def __init__(self, service: CleanupDemoSessionService) -> None:
        self._service = service

    def execute(self, dto: CleanupDemoSessionJobDTO):
        return self._service.cleanupSession(
            CleanupDemoSessionRequestServiceDTO(session_id=UUID(dto.session_id))
        )
