from uuid import uuid4
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from unittest.mock import AsyncMock, Mock

from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.dto.AuthContextDTO import AuthContextDTO
from src.views.ApiRouterView import ApiRouterView


def uploadClient():
    auth = Mock()
    auth.validateBearerToken.return_value = AuthContextDTO("bearer-owner", None, None, ["user"])
    session = Mock()
    session.authenticate.return_value = AuthContextDTO("cookie-owner", "Demo", None, ["user"])
    session.authenticateMutation.return_value = AuthContextDTO("cookie-owner", "Demo", None, ["user"])
    upload = Mock()
    upload.post = AsyncMock(return_value=(202, {
        "laudo_id": "report-id", "status": "proc",
        "model": {"llm_version": "v2", "pre_diagnosis_version": "model-v3"},
        "format": "default",
    }))
    create = Mock()
    router = ApiRouterView(
        auth, create, Mock(), Mock(), Mock(), Mock(), "admin", "password",
        web_session_controller=session, upload_view=upload,
    )
    app = FastAPI()
    app.include_router(router.router)
    return TestClient(app), auth, session, upload, create


def test_upload_cookie_auth_requires_mutation_guard_and_passes_file_to_same_async_flow():
    client, auth, session, upload, _ = uploadClient()
    client.cookies.set("histopathology_demo_session", "cookie-token")

    response = client.post(
        "/api/v1/laudo/upload",
        files={"file": ("sample.png", b"png-bytes", "image/png")},
        data={"format": "default", "llm_version": "v2", "pre_diagnosis_version": "model-v3"},
        headers={"Origin": "https://demo.example", "X-CSRF-Token": "csrf-token"},
    )

    assert response.status_code == 202
    assert response.json()["laudo_id"] == "report-id"
    assert response.headers["cache-control"] == "no-store"
    session.authenticateMutation.assert_called_once_with(
        "cookie-token", "csrf-token", "https://demo.example"
    )
    auth.validateBearerToken.assert_not_called()
    assert upload.post.call_args.args[1].owner_id == "cookie-owner"


def test_upload_bearer_remains_compatible_without_cookie_csrf_or_origin():
    client, auth, session, upload, _ = uploadClient()

    response = client.post(
        "/api/v1/laudo/upload",
        files={"file": ("sample.jpg", b"jpeg-bytes", "image/jpeg")},
        headers={"Authorization": "Bearer legacy-token"},
    )

    assert response.status_code == 202
    assert response.headers["cache-control"] == "no-store"
    auth.validateBearerToken.assert_called_once_with("legacy-token")
    session.authenticateMutation.assert_not_called()
    assert upload.post.call_args.args[1].owner_id == "bearer-owner"


def test_conflicting_cookie_and_bearer_are_rejected_and_legacy_json_post_stays_bearer_only():
    client, auth, session, upload, create = uploadClient()
    client.cookies.set("histopathology_demo_session", "cookie-token")

    conflict = client.post(
        "/api/v1/laudo/upload",
        files={"file": ("sample.png", b"png", "image/png")},
        headers={"Authorization": "Bearer legacy-token", "Origin": "https://demo.example",
                 "X-CSRF-Token": "csrf-token"},
    )
    legacy = client.post("/api/v1/laudo", json={
        "image_id": 1,
        "model": {"llm_version": "v1", "pre_diagnosis_version": "v0"},
    })

    assert conflict.status_code == 401
    assert legacy.status_code == 401
    assert conflict.headers["cache-control"] == "no-store"
    upload.post.assert_not_called()
    create.post.assert_not_called()
    auth.validateBearerToken.assert_not_called()
    session.authenticateMutation.assert_not_called()


def test_report_http_response_preserves_new_fields_and_legacy_nulls():
    class Auth:
        def validateBearerToken(self, token):
            assert token == "synthetic-token"
            return AuthContextDTO("owner", None, None, [])

    class GetView:
        def get(self, report_id, auth):
            assert auth.owner_id == "owner"
            return 200, {"laudo_id": report_id, "status": "finish", "classification": "a",
                         "classification_label": "Class A", "binary_classification": "benigno",
                         "class_scores": {"a": 0.75, "b": 0.25},
                         "binary_scores": {"benigno": 0.75, "maligno": 0.25},
                         "heatmap_features": None,
                         "report_generation": {"llm_version": "v1", "prompt_version": "v1",
                                               "provider_requested": "template", "provider_effective": "template",
                                               "fallback": False}}

    router = ApiRouterView(Auth(), None, GetView(), None, None, None, "admin", "password")
    app = FastAPI()
    app.include_router(router.router)
    response = TestClient(app).get(f"/api/v1/laudo/{uuid4()}", headers={"Authorization": "Bearer synthetic-token"})
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    body = response.json()
    assert body["classification_label"] == "Class A"
    assert body["binary_classification"] == "benigno"
    assert body["class_scores"] == {"a": 0.75, "b": 0.25}
    assert body["binary_scores"] == {"benigno": 0.75, "maligno": 0.25}
    assert body["heatmap_features"] is None
    assert body["report_generation"]["provider_effective"] == "template"


def test_slow_report_dependency_does_not_block_health_request():
    entered, release = Event(), Event()

    class SlowAuth:
        def validateBearerToken(self, token):
            entered.set()
            assert release.wait(10)
            return AuthContextDTO("owner", None, None, [])

    class GetView:
        def get(self, report_id, auth):
            return 200, {"laudo_id": report_id, "status": "finish"}

    router = ApiRouterView(SlowAuth(), None, GetView(), None, None, None, "admin", "password")
    app = FastAPI()
    app.include_router(router.router)

    @app.get("/live")
    def live():
        return {"status": "ok"}

    with TestClient(app) as client, ThreadPoolExecutor(max_workers=2) as pool:
        pending = pool.submit(client.get, f"/api/v1/laudo/{uuid4()}",
                              headers={"Authorization": "Bearer synthetic-token"})
        try:
            assert entered.wait(5)
            health = pool.submit(client.get, "/live")
            assert health.result(timeout=2).status_code == 200
        finally:
            release.set()
        assert pending.result(timeout=5).status_code == 200
