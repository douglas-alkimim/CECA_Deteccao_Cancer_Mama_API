from unittest.mock import Mock
from uuid import uuid4

from src.controllers.CleanupDemoSessionController import CleanupDemoSessionController
from src.dto.CleanupDemoSessionJobDTO import CleanupDemoSessionJobDTO


def test_cleanup_controller_maps_transport_to_service_uuid():
    service = Mock()
    identifier = uuid4()
    expected = object()
    service.cleanupSession.return_value = expected

    result = CleanupDemoSessionController(service).execute(
        CleanupDemoSessionJobDTO(str(identifier))
    )

    assert result is expected
    assert service.cleanupSession.call_args.args[0].session_id == identifier
