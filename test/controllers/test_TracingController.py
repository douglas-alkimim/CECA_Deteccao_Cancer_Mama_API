from unittest.mock import MagicMock
from src.controllers.TracingController import TracingController


def test_controller_passes_parent():
    service = MagicMock()
    parent = object()
    TracingController(service).span("http.request", parent=parent)
    service.span.assert_called_once_with("http.request", parent=parent)
