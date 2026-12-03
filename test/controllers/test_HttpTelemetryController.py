from unittest.mock import Mock
from uuid import uuid4

from src.controllers.HttpTelemetryController import HttpTelemetryController


def test_http_trace_forwards_only_safe_structural_fields():
    service = Mock()
    controller = HttpTelemetryController(service)
    correlation_id = str(uuid4())
    controller.started(correlation_id)
    controller.finished(correlation_id, "GET", "/live", 200, 1.5)
    service.started.assert_called_once_with(correlation_id)
    service.finished.assert_called_once_with(correlation_id, "GET", "/live", 200, 1.5)
