"""HTTP contract tests with synthetic controllers/views and no external services."""
import io
import json
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import UUID, uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.controllers.HttpTelemetryController import HttpTelemetryController
from src.drivers.ImpleJsonTelemetryDriver import ImpleJsonTelemetryDriver
from src.dto.AuthContextDTO import AuthContextDTO
from src.errors.AuthenticationError import AuthenticationError
from src.errors.AuthorizationError import AuthorizationError
from src.errors.DomainValidationError import DomainValidationError
from src.errors.InfrastructureError import InfrastructureError
from src.errors.NotFoundError import NotFoundError
from src.services.HttpTelemetryService import HttpTelemetryService
from src.views.ApiRouterView import ApiRouterView
from src.views.HttpContextView import HttpContextView


ID = str(uuid4())
AUTH = {"Authorization": "Bearer synthetic-token"}
BODY = {"image_id": 1, "model": {"llm_version": "v1", "pre_diagnosis_version": "v0"}}
SENTINEL = "SYNTHETIC_SECRET_PATIENT_SQL_PATH_BASE64"


@pytest.fixture
def api():
    auth = Mock()
    auth.validateBearerToken.return_value = AuthContextDTO("synthetic-owner", None, None, [])
    create, get, status, pdf, admin, limiter = (Mock() for _ in range(6))
    create.post.return_value = (202, {"laudo_id": ID, "status": "proc", "model": BODY["model"], "format": "default"})
    get.get.return_value = (202, {"laudo_id": ID, "status": "proc"})
    status.get.return_value = (200, {"laudo_id": ID, "status": "proc", "stage": None, "progress": None})
    pdf.get.return_value = SimpleNamespace(content=b"%PDF-synthetic", filename="synthetic.pdf")
    limiter.check.return_value = 0
    router = ApiRouterView(auth, create, get, status, pdf, admin, "synthetic-admin", "synthetic-password", limiter)
    stream = io.StringIO()
    telemetry = HttpTelemetryController(HttpTelemetryService(ImpleJsonTelemetryDriver(stream, service="api")))
    app = FastAPI()
    HttpContextView.install(app, telemetry)
    app.include_router(router.router)
    with TestClient(app) as client:
        yield SimpleNamespace(client=client, auth=auth, create=create, get=get, status=status, pdf=pdf,
                              admin=admin, limiter=limiter, stream=stream)


@pytest.mark.parametrize("state", ["proc", "running_inference", "generating_heatmap", "generating_report", "persisting_results"])
def test_all_processing_stages_return_202(api, state):
    api.get.get.return_value = (202, {"laudo_id": ID, "status": state})
    response = api.client.get(f"/api/v1/laudo/{ID}", headers=AUTH)
    assert response.status_code == 202 and response.json()["status"] == state


@pytest.mark.parametrize("state", ["finish", "err_internal", "err_model", "err_timeout", "err_image"])
def test_terminal_report_reads_return_200(api, state):
    api.get.get.return_value = (200, {"laudo_id": ID, "status": state})
    assert api.client.get(f"/api/v1/laudo/{ID}", headers=AUTH).status_code == 200


def test_post_propagates_correlation_outside_body(api):
    correlation_id, request_id = str(uuid4()), str(uuid4())
    response = api.client.post("/api/v1/laudo", headers={**AUTH, "X-Correlation-Id": correlation_id,
                               "X-Request-ID": request_id}, json={**BODY, "patient_context": {"synthetic": SENTINEL}})
    assert response.status_code == 202
    call = api.create.post.call_args
    assert call.kwargs == {"correlation_id": correlation_id}
    assert "correlation_id" not in call.args[0]
    assert response.headers["X-Correlation-Id"] == correlation_id
    assert response.headers["X-Request-ID"] == request_id
    assert SENTINEL not in api.stream.getvalue()


@pytest.mark.parametrize("payload", [{"image_id": SENTINEL}, {"image_id": 0}, {"model": SENTINEL},
                                     {**BODY, "image_id": True}, {**BODY, "image_id": 1.0},
                                     {**BODY, "patient_context": SENTINEL}])
def test_automatic_validation_is_sanitized_422(api, payload):
    response = api.client.post("/api/v1/laudo", headers={**AUTH, "X-Correlation-Id": "x" * 129}, json=payload)
    assert response.status_code == 422
    assert response.json()["code"] == "invalid_payload"
    assert response.json()["details"] == {}
    UUID(response.json()["correlation_id"])
    assert SENTINEL not in response.text + api.stream.getvalue()
    api.create.post.assert_not_called()


def test_malformed_json_and_uuid_do_not_echo_input(api):
    for response in [api.client.post("/api/v1/laudo", headers={**AUTH, "Content-Type": "application/json"}, content='{"'+SENTINEL),
                     api.client.get("/api/v1/laudo/" + SENTINEL, headers=AUTH)]:
        assert response.status_code == 422 and response.json()["code"] == "invalid_payload"
        assert SENTINEL not in response.text
    assert SENTINEL not in api.stream.getvalue()


@pytest.mark.parametrize("failure,expected_status,code", [
    (AuthenticationError("unauthorized", SENTINEL), 401, "unauthorized"),
    (AuthorizationError("forbidden", SENTINEL), 403, "forbidden"),
    (NotFoundError("image_not_found", SENTINEL), 404, "image_not_found"),
    (DomainValidationError("invalid_payload", SENTINEL, {"input": SENTINEL}), 400, "invalid_payload"),
    (DomainValidationError("invalid_model_version", SENTINEL), 422, "invalid_model_version"),
    (InfrastructureError("image_source_unavailable", SENTINEL), 500, "image_source_unavailable"),
    (InfrastructureError("queue_publish_failed", SENTINEL), 500, "queue_publish_failed"),
    (InfrastructureError(SENTINEL, SENTINEL), 500, "internal_error"),
    (RuntimeError(SENTINEL), 500, "internal_error"),
])
def test_errors_use_safe_codes_and_messages(api, failure, expected_status, code):
    api.create.post.side_effect = failure
    response = api.client.post("/api/v1/laudo", headers=AUTH, json=BODY)
    assert response.status_code == expected_status and response.json()["code"] == code
    assert SENTINEL not in response.text + api.stream.getvalue()
    assert response.headers["X-Correlation-Id"] == response.json()["correlation_id"]


@pytest.mark.parametrize("path", [f"/api/v1/laudo/{ID}", f"/api/v1/laudo/{ID}/status", f"/api/v1/laudo/{ID}/pre-laudo.pdf"])
def test_get_quota_shared_by_all_report_routes(api, path):
    api.limiter.check.return_value = 17
    response = api.client.get(path, headers=AUTH)
    assert response.status_code == 429 and response.headers["Retry-After"] == "17"
    assert response.json()["code"] == "rate_limit_exceeded"
    api.limiter.check.assert_called_once_with("synthetic-owner", "GET")
    api.get.get.assert_not_called()
    api.status.get.assert_not_called()
    api.pdf.get.assert_not_called()


def test_post_quota_and_auth_happen_before_creation(api):
    api.limiter.check.return_value = 60
    response = api.client.post("/api/v1/laudo", headers=AUTH, json=BODY)
    assert response.status_code == 429 and response.headers["Retry-After"] == "60"
    api.limiter.check.assert_called_once_with("synthetic-owner", "POST")
    api.create.post.assert_not_called()
    api.limiter.reset_mock()
    assert api.client.post("/api/v1/laudo", json=BODY).status_code == 401
    api.limiter.check.assert_not_called()


@pytest.mark.parametrize("method,path", [("POST", "/api/v1/laudo"), ("GET", f"/api/v1/laudo/{ID}"),
                                          ("GET", f"/api/v1/laudo/{ID}/status"), ("GET", f"/api/v1/laudo/{ID}/pre-laudo.pdf")])
def test_redis_failure_fails_closed_with_safe_503(api, method, path):
    api.limiter.check.side_effect = InfrastructureError("rate_limit_unavailable", SENTINEL)
    response = api.client.request(method, path, headers=AUTH, **({"json": BODY} if method == "POST" else {}))
    assert response.status_code == 503 and response.json()["code"] == "rate_limit_unavailable"
    assert "Retry-After" not in response.headers
    assert SENTINEL not in response.text + api.stream.getvalue()


def test_status_preserves_200_and_null_progress(api):
    response = api.client.get(f"/api/v1/laudo/{ID}/status", headers=AUTH)
    assert response.status_code == 200 and response.json()["progress"] is None


def test_authentication_remains_401_before_rate_limit(api):
    api.auth.validateBearerToken.side_effect = AuthenticationError("unauthorized", SENTINEL)
    response = api.client.get(f"/api/v1/laudo/{ID}", headers=AUTH)
    assert response.status_code == 401 and SENTINEL not in response.text
    api.limiter.check.assert_not_called()


def test_admin_credentials_do_not_grant_report_bypass_or_consume_quota(api):
    api.admin.listUsers.return_value = []
    headers = {"X-Admin-Login": "synthetic-admin", "X-Admin-Password": "synthetic-password"}
    assert api.client.get("/api/v1/admin/users", headers=headers).status_code == 200
    assert api.client.get("/api/v1/admin/users", headers={**headers, "X-Admin-Password": SENTINEL}).status_code == 401
    assert api.client.get(f"/api/v1/laudo/{ID}", headers=headers).status_code == 401
    api.limiter.check.assert_not_called()
    assert SENTINEL not in api.stream.getvalue()


def test_http_metrics_use_route_template_without_query_or_ids(api):
    response = api.client.get(f"/api/v1/laudo/{ID}?secret={SENTINEL}", headers=AUTH)
    assert response.status_code == 202
    records = [json.loads(line) for line in api.stream.getvalue().splitlines()]
    metrics = [record for record in records if record["kind"] == "metric"]
    assert {record["name"] for record in metrics} == {"api_requests_total", "api_latency_ms"}
    assert all(record["labels"]["endpoint"] == "/api/v1/laudo/{laudo_id}" for record in metrics)
    assert SENTINEL not in api.stream.getvalue() and ID not in api.stream.getvalue()


def test_safe_legacy_correlation_round_trips_and_remains_internal(api):
    correlation_id = "synthetic-client-correlation-42"
    response = api.client.post("/api/v1/laudo", headers={**AUTH, "X-Correlation-Id": correlation_id}, json=BODY)
    assert response.status_code == 202 and response.headers["X-Correlation-Id"] == correlation_id
    assert api.create.post.call_args.kwargs == {"correlation_id": correlation_id}
    assert correlation_id not in api.stream.getvalue()
    assert "api_requests_total" in api.stream.getvalue()
