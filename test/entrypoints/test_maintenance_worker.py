from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from celery.exceptions import Reject, Retry

from src.entrypoints import maintenance_worker as worker


SESSION_ID = "11111111-1111-1111-1111-111111111111"


@pytest.fixture(autouse=True)
def isolated(monkeypatch):
    controller, queue, telemetry = Mock(), Mock(), Mock()
    monkeypatch.setattr(worker, "_controller", controller)
    monkeypatch.setattr(worker, "_queue", queue)
    monkeypatch.setattr(worker, "_telemetry", telemetry)
    return controller, queue, telemetry


def test_completed_cleanup_acks_without_scheduling(isolated):
    controller, queue, telemetry = isolated
    controller.execute.return_value = SimpleNamespace(
        deleted_reports=2, shouldRetry=False
    )

    worker.cleanup_demo_session.run({"session_id": SESSION_ID})

    assert controller.execute.call_args.args[0].toDict() == {"session_id": SESSION_ID}
    queue.scheduleCleanupDemoSessionJob.assert_not_called()
    events = [call.args[0].event for call in telemetry.recordEvent.call_args_list]
    assert events == ["demo.cleanup_started", "demo.cleanup_completed"]


def test_deferred_cleanup_is_scheduled_on_the_maintenance_queue(isolated):
    controller, queue, _ = isolated
    controller.execute.return_value = SimpleNamespace(
        deleted_reports=0, shouldRetry=True
    )

    worker.cleanup_demo_session.run({"session_id": SESSION_ID})

    dto, delay = queue.scheduleCleanupDemoSessionJob.call_args.args
    assert dto.toDict() == {"session_id": SESSION_ID}
    assert delay == 30


def test_invalid_payload_is_rejected_without_retry(isolated):
    with pytest.raises(Reject) as caught:
        worker.cleanup_demo_session.run({"session_id": SESSION_ID, "owner_id": "forbidden"})
    assert caught.value.requeue is False


def test_driver_failure_uses_celery_retry_without_leaking_exception(isolated, monkeypatch):
    controller, _, _ = isolated
    controller.execute.side_effect = RuntimeError("PRIVATE_DATABASE")
    retry = Mock(side_effect=Retry("cleanup_retry"))
    monkeypatch.setattr(worker.cleanup_demo_session, "retry", retry)

    with pytest.raises(Retry, match="cleanup_retry"):
        worker.cleanup_demo_session.run({"session_id": SESSION_ID})
    assert retry.call_args.kwargs == {"countdown": 30, "max_retries": None}


def test_dedicated_worker_source_has_no_ml_runtime_imports():
    source = Path(worker.__file__).read_text(encoding="utf-8")
    for forbidden in ("import torch", "import torchvision", "worker_bootstrap", "manage_model_bundle"):
        assert forbidden not in source
