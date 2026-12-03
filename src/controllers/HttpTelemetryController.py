from src.services.HttpTelemetryService import HttpTelemetryService


class HttpTelemetryController:
    def __init__(self, service: HttpTelemetryService) -> None:
        self._service = service

    def started(self, correlation_id: str) -> None:
        self._service.started(correlation_id)

    def finished(self, correlation_id: str, method: str, endpoint: str, status: int, duration_ms: float) -> None:
        self._service.finished(correlation_id, method, endpoint, status, duration_ms)
