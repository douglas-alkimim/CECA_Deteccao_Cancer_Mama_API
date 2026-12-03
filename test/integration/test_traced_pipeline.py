"""A persisted trace links request-side and worker spans, without queue metadata."""
from datetime import datetime, timezone
from io import StringIO
import json

import pytest
from sqlalchemy import text

from src.drivers.ImpleJsonTracingDriver import ImpleJsonTracingDriver
from src.drivers.RegistrySnapshot import RegistrySnapshot
from src.dto.ModelVersionRegistrationDriverDTO import ModelVersionRegistrationDriverDTO
from src.dto.ProcessHistopathologyReportJobDTO import ProcessHistopathologyReportJobDTO
from src.services.TracingService import TracingService
from test.drivers.test_ImplePostgresHistopathologyReportDriver import URL, database, repository
from test.integration.test_report_processing import buildPipeline
from test.services.processing_fixtures import textualRegistry
from test.services.test_CreateHistopathologyReportService import setupCreation


pytestmark = pytest.mark.skipif(not URL, reason="explicit disposable report execution PostgreSQL URL required")


def test_trace_parent_is_persisted_and_links_worker_spans(repository, tmp_path):
    driver, engine = repository
    stream = StringIO()
    tracing = TracingService(ImpleJsonTracingDriver(stream))
    creation, dto, _, queue, _, registry = setupCreation()
    creation._report_driver = driver
    creation._tracing = tracing
    dto.pre_diagnosis_version, dto.llm_version = "v0", "v1"
    now = datetime.now(timezone.utc)
    model, textual = RegistrySnapshot.legacyModel(), textualRegistry().getTextualSnapshot("v1")
    registry.findCompatibleWorker.return_value = [
        ModelVersionRegistrationDriverDTO("v0", "classification", "Synthetic", model_snapshot=model,
                                         worker_id="same-worker", heartbeat_at=now),
        ModelVersionRegistrationDriverDTO("v1", "llm", "Synthetic", model_snapshot=textual,
                                         worker_id="same-worker", heartbeat_at=now),
    ]
    with tracing.span("http.request") as http:
        dto.trace_context = http
        created = creation.createReport(dto)
    queue.publishProcessReportJob.assert_called_once()
    assert queue.publishProcessReportJob.call_args.args[0].toDict() == {"laudo_id": created.laudo_id}
    with engine.connect() as conn:
        payload = conn.execute(text("SELECT payload FROM histopathology_reports WHERE id=:id"),
                               {"id": created.laudo_id}).scalar_one()
    parent = payload["_trace_context"]
    assert parent["trace_id"] == http.trace_id

    controller, _, _ = buildPipeline(repository, tmp_path)
    controller._tracing = tracing
    controller.execute(ProcessHistopathologyReportJobDTO(created.laudo_id))
    records = [json.loads(line) for line in stream.getvalue().splitlines()]
    worker = next(item for item in records if item["name"] == "worker.process" and item["phase"] == "start")
    assert worker["trace_id"] == parent["trace_id"] and worker["parent_span_id"] == parent["span_id"]
    for name in ("worker.acquire", "worker.inference", "worker.heatmap", "worker.text", "worker.persist"):
        assert {item["phase"] for item in records if item["name"] == name} == {"start", "end"}
    assert "PRIVATE_CONTEXT" not in stream.getvalue() and "PRIVATE_PAYLOAD" not in stream.getvalue()
