"""JOB-001 transport. A supervisor must restart a quarantined process (exit 75)."""
import os

from celery import Celery, Task, bootsteps
from celery.concurrency.solo import TaskPool
from celery.exceptions import Reject
from celery.worker.request import Request

from src.config.AppSettings import AppSettings
from src.dto.ProcessHistopathologyReportJobDTO import ProcessHistopathologyReportJobDTO
from src.entrypoints.worker_bootstrap import WorkerBootstrap

settings = AppSettings()

celery_app = Celery(
    "histopathology_worker",
    broker=settings.celery_broker_url,
)
celery_app.conf.update(
    task_default_queue="histopathology",
    task_routes={"process_histopathology_report": {"queue": "histopathology"}},
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    task_ignore_result=True,
    task_serializer="json",
    accept_content=["json"],
    worker_pool="solo",
    worker_concurrency=1,
    worker_prefetch_multiplier=1,
    task_max_retries=None,
)
_runtime = None


def _replaceProcessIfRequired():
    if _runtime is not None and _runtime.requiresRestart():
        os._exit(75)


class _ProcessRequest(Request):
    """Replace after ACK/reject, or preserve an unACKed delivery on failure."""

    def acknowledge(self):
        try:
            return super().acknowledge()
        finally:
            _replaceProcessIfRequired()

    def reject(self, requeue=False):
        try:
            return super().reject(requeue=requeue)
        finally:
            _replaceProcessIfRequired()


class _ProcessTask(Task):
    Request = _ProcessRequest
    max_retries = None


class _RuntimeStep(bootsteps.StartStopStep):
    requires = ("celery.worker.components:Pool",)

    def __init__(self, worker, **kwargs):
        # Reject overrides before Pool starts and before importing PyTorch.
        if worker.pool_cls is not TaskPool or worker.concurrency != 1:
            raise ValueError("worker_requires_solo_pool")
        super().__init__(worker, **kwargs)

    def start(self, worker):
        global _runtime
        if _runtime is not None:
            raise RuntimeError("worker_process_replacement_required")
        _runtime = WorkerBootstrap(worker.app, settings)
        _runtime.start()

    def stop(self, worker):
        if _runtime is not None:
            _runtime.stop()

    terminate = stop


celery_app.steps["worker"].add(_RuntimeStep)


@celery_app.task(name="process_histopathology_report", bind=True, base=_ProcessTask)
def process_histopathology_report(self, payload: dict) -> None:
    try:
        dto = ProcessHistopathologyReportJobDTO.fromDict(payload)
    except (ValueError, TypeError):
        raise Reject("invalid_job_payload", requeue=False) from None
    if _runtime is None or not _runtime.isReady():
        raise Reject("worker_not_ready", requeue=True)
    controller = _runtime.controller
    try:
        controller.execute(dto)
    except Exception:
        # DB/scheduling failures must preserve the only delivery. PostgreSQL owns
        # attempts/backoff; transport redelivery has no Celery retry limit.
        raise Reject("job_delivery_unconfirmed", requeue=True) from None
    finally:
        if controller.requiresWorkerRestart():
            # Retry is already durable, or Reject above preserves this delivery.
            # The Request replaces the process after its transport decision.
            _runtime.retire()
