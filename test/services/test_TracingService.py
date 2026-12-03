import json
from io import StringIO
from threading import Thread

import pytest
from src.drivers.ImpleJsonTracingDriver import ImpleJsonTracingDriver
from src.dto.TraceContextDTO import TraceContextDTO
from src.services.TracingService import TracingService


def test_nested_spans_and_error_are_closed_and_sanitized():
    stream = StringIO()
    tracing = TracingService(ImpleJsonTracingDriver(stream))
    with tracing.span("http.request") as root:
        with pytest.raises(RuntimeError):
            with tracing.span("report.create.controller", parent=root) as child:
                raise RuntimeError("PRIVATE_SECRET")
    records = [json.loads(line) for line in stream.getvalue().splitlines()]
    assert child.trace_id == root.trace_id and child.span_id != root.span_id
    assert records[1]["parent_span_id"] == root.span_id
    assert records[2]["phase"] == "end" and records[2]["status"] == "error"
    assert records[3]["status"] == "ok" and "PRIVATE_SECRET" not in stream.getvalue()
    with pytest.raises(ValueError):
        with tracing.span("PRIVATE_SECRET"):
            pass


def test_bad_parent_and_broken_collector_do_not_break_work():
    class Broken:
        def recordSpan(self, _):
            raise RuntimeError("PRIVATE_SECRET")
    tracing = TracingService(Broken())
    with tracing.span("worker.process", parent=TraceContextDTO("bad", "bad")) as ctx:
        assert len(ctx.trace_id) == 32 and len(ctx.span_id) == 16


def test_detached_heatmap_span_can_start_on_inference_thread_and_end_on_caller():
    stream = StringIO()
    tracing = TracingService(ImpleJsonTracingDriver(stream))
    entered = []
    with tracing.span("worker.inference") as parent:
        def start():
            span = tracing.detachedSpan("worker.heatmap", parent=parent)
            span.__enter__()
            entered.append(span)
        thread = Thread(target=start)
        thread.start()
        thread.join()
        entered[0].__exit__(None, None, None)
    records = [json.loads(line) for line in stream.getvalue().splitlines()]
    heatmap = [item for item in records if item["name"] == "worker.heatmap"]
    assert [item["phase"] for item in heatmap] == ["start", "end"]
    assert heatmap[0]["parent_span_id"] == parent.span_id and heatmap[1]["status"] == "ok"
