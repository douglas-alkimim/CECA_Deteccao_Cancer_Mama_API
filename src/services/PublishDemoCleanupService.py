from src.drivers.InterMaintenanceQueueDriver import InterMaintenanceQueueDriver
from src.drivers.InterTelemetryDriver import InterTelemetryDriver
from src.dto.CleanupDemoSessionJobDTO import CleanupDemoSessionJobDTO
from src.dto.TelemetryEventDriverDTO import TelemetryEventDriverDTO
from src.dto.TelemetryMetricDriverDTO import TelemetryMetricDriverDTO


class PublishDemoCleanupService:
    """Best-effort publication: a cleanup outage must never invalidate login."""

    def __init__(self, queue: InterMaintenanceQueueDriver,
                 telemetry: InterTelemetryDriver | None = None) -> None:
        self._queue = queue
        self._telemetry = telemetry

    def _observe(self, event: str, metric: str) -> None:
        if self._telemetry is None:
            return
        try:
            self._telemetry.recordEvent(TelemetryEventDriverDTO(event=event))
            self._telemetry.observeMetric(TelemetryMetricDriverDTO(name=metric, value=1.0))
        except Exception:
            pass

    def publishSession(self, session_id: str) -> bool:
        dto = CleanupDemoSessionJobDTO(session_id=session_id)
        try:
            self._queue.publishCleanupDemoSessionJob(dto)
        except Exception:
            self._observe(
                "demo.cleanup_publish_failed", "demo_cleanup_publish_failures_total"
            )
            return False
        self._observe("demo.cleanup_published", "demo_cleanup_jobs_published_total")
        return True
