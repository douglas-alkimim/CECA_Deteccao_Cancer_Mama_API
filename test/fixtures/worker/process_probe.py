"""Independent Python process, only synthetic weights and infrastructure doubles."""
import json
import os
from pathlib import Path
import sys
import threading
from contextlib import ExitStack
from unittest.mock import Mock
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

import torch
from src.config.AppSettings import AppSettings
from test.fixtures.worker.runtime_fixture import installDoubles, addJob
from src.dto.ProcessHistopathologyReportJobDTO import ProcessHistopathologyReportJobDTO
from src.entrypoints.worker_bootstrap import WorkerBootstrap


if __name__ == "__main__":
    torch.set_num_threads(1)
    config, image_path = sys.argv[1:3]
    os.environ["MODEL_CONFIG_PATH"] = config
    os.environ["TEXTUAL_REPORT_DRIVER"] = "template"
    with ExitStack() as stack:
        doubles = installDoubles(stack, image_path)
        settings = AppSettings(env_file=None)
        if sys.argv[3:] == ["--timeout"]:
            settings.inference_timeout_seconds = 0.02
        runtime = WorkerBootstrap(Mock(), settings)
        try:
            runtime.start()
            if sys.argv[3:] == ["--timeout"]:
                from src.entrypoints import worker
                from kombu import Message
                driver = runtime.inference_registry.resolveInferenceDriver("synthetic-worker-v1",
                    runtime.inference_registry.getModelSnapshot("synthetic-worker-v1"))
                driver.runInference = lambda *args, **kwargs: threading.Event().wait(5)
                worker._runtime = runtime
                payload = addJob(runtime, doubles)
                worker.process_histopathology_report.run(payload)
                assert runtime.requiresRestart() and not runtime.isReady()
                assert doubles.report.retryReport.call_count == 1
                message = Message(body=([payload], {}, {}), headers={"id": str(uuid4()),
                    "task": worker.process_histopathology_report.name})
                request = worker._ProcessRequest(message, decoded=True, app=worker.celery_app,
                    task=worker.process_histopathology_report,
                    on_ack=lambda *args: print("ACKED_DURABLE_RETRY", flush=True))
                request.on_success((False, None, 0.01))
                raise AssertionError("Quarantined process must exit before another job")
            for index in range(2):
                runtime.controller.execute(ProcessHistopathologyReportJobDTO.fromDict(addJob(runtime, doubles)))
            result = {"pid": os.getpid(), "worker_id": runtime.worker_id, "loads": len(doubles.loads),
                "completions": doubles.report.completeReport.call_count, "ready": runtime.isReady(),
                "snapshot": runtime.inference_registry.getModelSnapshot("synthetic-worker-v1")}
        finally:
            runtime.stop()
        print("PROBE=" + json.dumps(result))
