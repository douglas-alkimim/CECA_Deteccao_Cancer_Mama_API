from src.drivers.InterTelemetryDriver import InterTelemetryDriver
from src.dto.TelemetryEventDriverDTO import TelemetryEventDriverDTO
from src.dto.TelemetryMetricDriverDTO import TelemetryMetricDriverDTO
from uuid import UUID


class HttpTelemetryService:
    def __init__(self, driver: InterTelemetryDriver) -> None:
        self._driver = driver

    @staticmethod
    def _telemetryCorrelation(correlation_id: str) -> str | None:
        try:
            return correlation_id if str(UUID(correlation_id)) == correlation_id else None
        except (ValueError, AttributeError, TypeError):
            return None

    def started(self, correlation_id: str) -> None:
        try:
            self._driver.recordEvent(TelemetryEventDriverDTO(event="http.request_started", correlation_id=self._telemetryCorrelation(correlation_id)))
        except Exception:
            pass

    def finished(self, correlation_id: str, method: str, endpoint: str, status: int, duration_ms: float) -> None:
        # Telemetry is best effort; transport failure must not change a committed
        # HTTP outcome. Driver validates every dimension before writing.
        try:
            self._driver.recordEvent(TelemetryEventDriverDTO(event="http.request_finished",
                                    correlation_id=self._telemetryCorrelation(correlation_id), duration_ms=duration_ms))
            labels = {"method": method, "endpoint": endpoint, "status": str(status)}
            self._driver.observeMetric(TelemetryMetricDriverDTO(name="api_requests_total", value=1, labels=labels))
            self._driver.observeMetric(TelemetryMetricDriverDTO(name="api_latency_ms", value=duration_ms, labels=labels))
        except Exception:
            pass
