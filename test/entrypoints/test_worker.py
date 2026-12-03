"""Worker transport/lifecycle with real Celery Request and synthetic jobs."""
import builtins
import importlib
import importlib.util
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

from billiard.einfo import ExceptionInfo
from celery.exceptions import Reject
from celery.worker.request import create_request_cls
from kombu import Message
import pytest

from src.entrypoints import worker


@pytest.fixture
def runtime(monkeypatch):
    runtime = Mock()
    runtime.isReady.return_value = True
    runtime.requiresRestart.return_value = False
    runtime.controller.requiresWorkerRestart.return_value = False
    monkeypatch.setattr(worker, "_runtime", runtime)
    return runtime


def job():
    return {"laudo_id": str(uuid4())}


def test_import_does_not_load_pytorch_or_construct_runtime(monkeypatch):
    original = builtins.__import__

    def checked(name, *args, **kwargs):
        assert not (name == "torch" or name.startswith("torchvision") or "ImplePytorch" in name)
        return original(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", checked)
    factory = Mock(side_effect=AssertionError("import must not construct runtime"))
    monkeypatch.setattr(importlib.import_module("src.entrypoints.worker_bootstrap"), "WorkerBootstrap", factory)
    spec = importlib.util.spec_from_file_location("synthetic_worker_import", Path(worker.__file__))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module._runtime is None
    assert module.celery_app.conf.worker_pool == "solo"
    assert module.celery_app.conf.worker_prefetch_multiplier == 1
    assert module.process_histopathology_report.max_retries is None
    module.celery_app.close()


def test_two_deliveries_reuse_the_ready_controller(runtime):
    first, second = job(), job()
    worker.process_histopathology_report.run(first)
    worker.process_histopathology_report.run(second)
    assert [call.args[0].toDict() for call in runtime.controller.execute.call_args_list] == [first, second]
    runtime.retire.assert_not_called()


@pytest.mark.parametrize("payload", [{}, {"laudo_id": "invalid"}, {"laudo_id": str(uuid4()), "image": "PRIVATE"}, None])
def test_invalid_message_is_rejected_permanently_without_execution(runtime, payload):
    with pytest.raises(Reject) as caught:
        worker.process_histopathology_report.run(payload)
    assert not caught.value.requeue
    assert caught.value.reason == "invalid_job_payload"
    runtime.controller.execute.assert_not_called()


def test_not_ready_preserves_delivery(runtime):
    runtime.isReady.return_value = False
    with pytest.raises(Reject) as caught:
        worker.process_histopathology_report.run(job())
    assert caught.value.requeue
    runtime.controller.execute.assert_not_called()


@pytest.mark.parametrize("quarantined", [False, True])
def test_scheduling_failure_preserves_original_without_retry_limit(runtime, quarantined):
    runtime.controller.execute.side_effect = RuntimeError("PRIVATE_SECRET_BROKER")
    runtime.controller.requiresWorkerRestart.return_value = quarantined
    for retry in range(5):
        worker.process_histopathology_report.push_request(retries=retry)
        try:
            with pytest.raises(Reject) as caught:
                worker.process_histopathology_report.run(job())
            assert caught.value.requeue and caught.value.reason == "job_delivery_unconfirmed"
            assert "PRIVATE" not in str(caught.value)
        finally:
            worker.process_histopathology_report.pop_request()
    assert runtime.retire.call_count == (5 if quarantined else 0)


def test_timeout_with_durable_retry_retires_in_finally(runtime):
    runtime.controller.requiresWorkerRestart.return_value = True
    worker.process_histopathology_report.run(job())
    runtime.retire.assert_called_once_with()


@pytest.mark.parametrize("failure", [False, True])
def test_optimized_celery_request_replaces_after_ack_or_requeue(runtime, monkeypatch, failure):
    # Celery's optimized Request overrides on_success. Exercise that generated
    # subclass so replacement cannot accidentally depend on the base callback.
    order = []
    runtime.requiresRestart.return_value = True
    monkeypatch.setattr(worker.os, "_exit", lambda code: order.append(("exit", code)))
    task = worker.process_histopathology_report
    request_cls = create_request_cls(worker._ProcessRequest, task, Mock(), "synthetic", None, app=worker.celery_app)
    message = Message(body=([job()], {}, {}), headers={"id": str(uuid4()), "task": task.name})
    request = request_cls(message, decoded=True, app=worker.celery_app, task=task,
        on_ack=lambda *args: order.append(("ack", None)),
        on_reject=lambda *args: order.append(("reject", args[-1])))
    if failure:
        try:
            raise Reject("job_delivery_unconfirmed", requeue=True)
        except Reject:
            info = ExceptionInfo()
        request.on_success((True, info, 0.01))
        assert order == [("reject", True), ("exit", 75)]
    else:
        request.on_success((False, None, 0.01))
        assert order == [("ack", None), ("exit", 75)]


def test_bootstep_initializes_before_consumer_and_forbids_pool_override(monkeypatch):
    factory = Mock()
    monkeypatch.setattr(worker, "WorkerBootstrap", factory)
    monkeypatch.setattr(worker, "_runtime", None)
    parent = SimpleNamespace(pool_cls=worker.TaskPool, concurrency=1, app=worker.celery_app)
    step = worker._RuntimeStep(parent)
    step.start(parent)
    factory.return_value.start.assert_called_once_with()
    assert "celery.worker.components:Pool" in step.requires
    with pytest.raises(RuntimeError, match="replacement_required"):
        step.start(parent)
    step.stop(parent)
    factory.return_value.stop.assert_called_once_with()
    for pool, concurrency in ((object, 1), (worker.TaskPool, 2)):
        with pytest.raises(ValueError, match="requires_solo_pool"):
            worker._RuntimeStep(SimpleNamespace(pool_cls=pool, concurrency=concurrency))
