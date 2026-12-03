from uuid import UUID, uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.views.HttpContextView import HttpContextView


def test_context_sanitizes_unhandled_errors_unknown_routes_and_ids():
    app = FastAPI()
    HttpContextView.install(app)

    @app.get("/crash")
    def crash():
        raise RuntimeError("SYNTHETIC_PRIVATE_ERROR")

    client = TestClient(app)
    for path, status in [("/crash", 500), ("/SYNTHETIC_PRIVATE_ERROR", 404)]:
        response = client.get(path, headers={"X-Correlation-Id": "x" * 129, "X-Request-ID": "bad"})
        assert response.status_code == status
        UUID(response.headers["X-Correlation-Id"])
        UUID(response.headers["X-Request-ID"])
        assert "SYNTHETIC_PRIVATE_ERROR" not in response.text


def test_valid_uuid_header_is_preserved_without_payload():
    app = FastAPI()
    HttpContextView.install(app)
    correlation_id = str(uuid4())
    response = TestClient(app).get("/missing", headers={"X-Correlation-Id": correlation_id})
    assert response.json()["correlation_id"] == response.headers["X-Correlation-Id"] == correlation_id


def test_legacy_correlation_header_is_preserved_but_controls_are_replaced():
    app = FastAPI()
    HttpContextView.install(app)
    client = TestClient(app)
    value = "synthetic-client-correlation-42"
    response = client.get("/missing", headers={"X-Correlation-Id": value})
    assert response.headers["X-Correlation-Id"] == response.json()["correlation_id"] == value
    for value in ("bad\nline", "\t", " ", "x" * 129):
        response = client.get("/missing", headers={"X-Correlation-Id": value})
        UUID(response.headers["X-Correlation-Id"])


def test_http_trace_parent_reaches_sync_route_thread():
    import json
    from io import StringIO
    from fastapi import FastAPI, Request
    from fastapi.testclient import TestClient
    from src.controllers.TracingController import TracingController
    from src.drivers.ImpleJsonTracingDriver import ImpleJsonTracingDriver
    from src.services.TracingService import TracingService
    from src.views.HttpContextView import HttpContextView
    stream = StringIO()
    tracing = TracingService(ImpleJsonTracingDriver(stream))
    app = FastAPI()
    HttpContextView.install(app, tracing=TracingController(tracing))

    @app.get("/synthetic")
    def endpoint(request: Request):
        with tracing.span("report.create.controller", parent=request.state.trace_context):
            return {"ok": True}

    assert TestClient(app).get("/synthetic?secret=PRIVATE_SENTINEL").json() == {"ok": True}
    events = [json.loads(line) for line in stream.getvalue().splitlines()]
    assert events[1]["trace_id"] == events[0]["trace_id"]
    assert events[1]["parent_span_id"] == events[0]["span_id"]
    assert "PRIVATE_SENTINEL" not in stream.getvalue()
