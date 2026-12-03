"""Dedicated demo-retention worker. This module never imports ML runtime code."""

from celery import Celery
from celery.exceptions import Reject
from celery.signals import worker_shutdown

from src.config.AppSettings import AppSettings
from src.controllers.CleanupDemoSessionController import CleanupDemoSessionController
from src.drivers.ImpleCeleryMaintenanceQueueDriver import ImpleCeleryMaintenanceQueueDriver
from src.drivers.ImpleJsonTelemetryDriver import ImpleJsonTelemetryDriver
from src.drivers.ImplePostgresDemoCleanupDriver import ImplePostgresDemoCleanupDriver
from src.dto.CleanupDemoSessionJobDTO import CleanupDemoSessionJobDTO
from src.dto.TelemetryEventDriverDTO import TelemetryEventDriverDTO
from src.dto.TelemetryMetricDriverDTO import TelemetryMetricDriverDTO
from src.services.CleanupDemoSessionService import CleanupDemoSessionService


settings = AppSettings()
celery_app = Celery("histopathology_maintenance", broker=settings.celery_broker_url)
celery_app.conf.update(
    task_default_queue="maintenance",
    task_routes={"cleanup_demo_session": {"queue": "maintenance"}},
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    task_ignore_result=True,
    task_serializer="json",
    accept_content=["json"],
    worker_pool="solo",
    worker_concurrency=1,
    worker_prefetch_multiplier=1,
)

_cleanup_driver = ImplePostgresDemoCleanupDriver(settings.database_url)
_controller = CleanupDemoSessionController(CleanupDemoSessionService(_cleanup_driver))
_queue = ImpleCeleryMaintenanceQueueDriver(celery_app)
_telemetry = ImpleJsonTelemetryDriver(
    environment=settings.app_env,
    service="maintenance-worker",
    allowed_queues=("maintenance",),
)


def _observe(event: str, metric: str | None = None, value: float = 1.0) -> None:
    try:
        _telemetry.recordEvent(TelemetryEventDriverDTO(event=event))
        if metric is not None:
            _telemetry.observeMetric(TelemetryMetricDriverDTO(name=metric, value=value))
    except Exception:
        pass


@celery_app.task(name="cleanup_demo_session", bind=True, max_retries=None)
def cleanup_demo_session(self, payload: dict) -> None:
    try:
        dto = CleanupDemoSessionJobDTO.fromDict(payload)
    except (TypeError, ValueError):
        raise Reject("invalid_cleanup_payload", requeue=False) from None

    _observe("demo.cleanup_started")
    try:
        result = _controller.execute(dto)
        if result.deleted_reports:
            try:
                _telemetry.observeMetric(TelemetryMetricDriverDTO(
                    name="demo_cleanup_reports_deleted_total",
                    value=float(result.deleted_reports),
                ))
            except Exception:
                pass
        if result.shouldRetry:
            _queue.scheduleCleanupDemoSessionJob(dto, 30)
            _observe("demo.cleanup_deferred", "demo_cleanup_jobs_deferred_total")
            return
        _observe("demo.cleanup_completed", "demo_cleanup_jobs_completed_total")
    except Exception:
        _observe("demo.cleanup_failed", "demo_cleanup_failures_total")
        raise self.retry(countdown=30, max_retries=None) from None


@worker_shutdown.connect
def _closeResources(**_kwargs) -> None:
    _cleanup_driver.close()
    celery_app.close()
