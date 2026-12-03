"""Operational fault injection around the legacy synthetic driver, never weights.

Run as a subprocess in a disposable network namespace. The production transport,
bootstrap, registry, leases, controller and database drivers remain unchanged.
"""
import json
import os
from pathlib import Path
import sys
import time

from src.drivers.ImpleMockInferenceDriver import ImpleMockInferenceDriver


probe = Path(os.environ["OPERATIONAL_PROBE_DIRECTORY"])
original_init = ImpleMockInferenceDriver.__init__
original_run = ImpleMockInferenceDriver.runInference


def record(kind, **fields):
    with (probe / "calls.jsonl").open("a") as stream:
        stream.write(json.dumps({"kind": kind, "pid": os.getpid(), **fields}) + "\n")


def construct(self, *args, **kwargs):
    original_init(self, *args, **kwargs)
    record("load", instance=id(self))


def infer(self, dto, **kwargs):
    record("inference", instance=id(self))
    mode = (probe / "mode").read_text() if (probe / "mode").exists() else "normal"
    if mode in {"block", "timeout_once", "fail_once"}:
        try:
            descriptor = os.open(probe / "fault_claimed", os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            pass
        else:
            os.close(descriptor)
            record("fault", mode=mode)
            if mode == "fail_once":
                raise RuntimeError("SYNTHETIC_PRIVATE_EXCEPTION_SENTINEL")
            time.sleep(120 if mode == "block" else 5)
    if mode == "slow":
        time.sleep(2)
    return original_run(self, dto, **kwargs)


ImpleMockInferenceDriver.__init__ = construct
ImpleMockInferenceDriver.runInference = infer

from src.entrypoints import worker

# Short visibility only in this disposable runtime: a SIGKILL must be recovered
# from Redis's unacknowledged delivery, without a second publish by the test.
worker.celery_app.conf.broker_transport_options = {"visibility_timeout": 3, "polling_interval": 0.2}
record("process")
worker.celery_app.worker_main(["worker", "--pool=solo", "--concurrency=1", "--loglevel=INFO",
                             "--without-gossip", "--without-mingle", "--without-heartbeat",
                             "--hostname=operational@" + str(os.getpid())])
