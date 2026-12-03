"""Real HTTP/API/Celery/Redis/PostgreSQL/PyTorch stack, explicitly opt-in."""
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import time
from uuid import uuid4

import httpx
import pytest
from PIL import Image
from sqlalchemy import create_engine, text

pytestmark = pytest.mark.skipif(os.environ.get("RUN_WAVE8_E2E") != "1", reason="Requires owned disposable E2E stack")


@pytest.fixture(scope="module")
def stack():
    client = httpx.Client(base_url="http://api:8000", timeout=20)
    source = httpx.Client(base_url="http://source:4500", timeout=5)
    engine = create_engine(os.environ["DATABASE_URL"])
    try:
        for _ in range(180):
            try:
                if client.get("/ready").status_code == 200:
                    break
            except httpx.HTTPError:
                pass
            time.sleep(1)
        else:
            pytest.fail("Owned stack did not become ready")
        admin = {"X-Admin-Login": "fixture-admin", "X-Admin-Password": "fixture-admin-only"}
        owners = []
        for name in ("Synthetic Owner A", "Synthetic Owner B"):
            response = client.post("/api/v1/admin/users", headers=admin,
                                   json={"name": name, "image_base_url": "http://source:4500"})
            assert response.status_code == 200, response.text
            owner = response.json()
            response = client.post("/api/v1/admin/tokens", headers=admin, json={"user_id": owner["id"], "label": "E2E artificial"})
            assert response.status_code == 200, response.text
            owners.append((owner["id"], {"Authorization": "Bearer " + response.json()["token"]}))
        yield client, source, engine, owners
    finally:
        client.close()
        source.close()
        engine.dispose()


def createReport(stack, version="synthetic-multi-v1", image_id=1, profile="v2"):
    client, _, _, owners = stack
    response = client.post("/api/v1/laudo", headers=owners[0][1], json={"image_id": image_id,
        "model": {"pre_diagnosis_version": version, "llm_version": profile},
        "patient_context": {"synthetic_marker": "E2E_CONTEXT_MUST_STAY_PRIVATE"}})
    assert response.status_code == 202, response.text
    return response.json()["laudo_id"]


def awaitReport(stack, report_id):
    client, _, _, owners = stack
    for _ in range(100):
        response = client.get(f"/api/v1/laudo/{report_id}", headers=owners[0][1])
        assert response.status_code in (200, 202), response.text
        if response.status_code == 200:
            return response.json()
        time.sleep(1.1)  # Below the production 60/min polling limit.
    pytest.fail("Report did not reach a terminal state")


def persisted(stack, report_id):
    with stack[2].connect() as connection:
        return dict(connection.execute(text("SELECT * FROM histopathology_reports WHERE id=:id"), {"id": report_id}).mappings().one())


def assertFinished(stack, report_id, expected_classes):
    result = awaitReport(stack, report_id)
    assert result["status"] == "finish", result
    scores = result["class_scores"]
    assert set(scores) == set(expected_classes)
    assert all(0 <= score <= 1 for score in scores.values())
    assert sum(scores.values()) == pytest.approx(1, abs=1e-6)
    assert result["confidence"] == scores[result["classification"]]
    assert result["classification"] == max(scores, key=scores.get)
    row = persisted(stack, report_id)
    assert row["payload"]["input_image_base64"] == result["input_image_base64"]
    assert row["heatmap_base64"] == result["heatmap_base64"]
    assert row["class_scores"] == scores
    assert row["report"] == result["report"]
    assert row["attempt_count"] >= 1
    assert row["model_snapshot"]["checkpoint_hash"]
    Image.open(io.BytesIO(base64.b64decode(result["input_image_base64"]))).verify()
    with stack[2].connect() as connection:
        assert connection.execute(text("SELECT count(*) FROM inference_results WHERE report_id=:id"), {"id": report_id}).scalar_one() == 1
    assert "model_snapshot" not in result and "patient_context" not in result
    return result, row


def assertPdf(stack, report_id, result):
    response = stack[0].get(f"/api/v1/laudo/{report_id}/pre-laudo.pdf", headers=stack[3][0][1])
    if result["heatmap_features"]["status"] == "available":
        assert response.status_code == 200, response.text
        assert response.headers["content-type"] == "application/pdf"
        assert response.content.startswith(b"%PDF-")
        assert b"/Subtype /Image" in response.content
        assert b"E2E_CONTEXT_MUST_STAY_PRIVATE" not in response.content
        Image.open(io.BytesIO(base64.b64decode(result["heatmap_base64"]))).verify()
        artifacts = Path(os.environ.get("E2E_ARTIFACT_DIR", "/tmp"))
        (artifacts / f"pre-laudo-{report_id}.pdf").write_bytes(response.content)
    else:
        assert result["heatmap_base64"] is None
        assert response.status_code == 409
        assert response.json()["code"] == "report_assets_unavailable"
    return response


def test_binary_checkpoint_end_to_end(stack):
    report_id = createReport(stack, "binario-v1")
    result, row = assertFinished(stack, report_id, ("benigno", "maligno"))
    assert row["model_snapshot"]["architecture"] == "resnext50_32x4d"
    assert row["model_snapshot"]["positive_class_id"] == "maligno"
    assert row["model_snapshot"]["preprocessing"]["color_space"] == "RGB"
    assert row["model_snapshot"]["class_mapping_source"] == "checkpoint_metadata"
    for key, path in (("model_config_hash", "/app/src/resources/models/binario-v1.json"), ("checkpoint_hash", "/app/artifacts/models/breakhis-three-model-v3-20261129/models/binary/best.pth")):
        assert row["model_snapshot"][key] == hashlib.sha256(Path(path).read_bytes()).hexdigest()
    assertPdf(stack, report_id, result)
    print(json.dumps({"binary_heatmap_status": result["heatmap_features"]["status"], "checkpoint_hash": row["model_snapshot"]["checkpoint_hash"]}))


def test_multiclass_scores_maps_pdf_persistence_and_ownership(stack):
    report_id = createReport(stack)
    result, row = assertFinished(stack, report_id, ("a", "b", "c"))
    assert result["classification"] == "a"
    assert result["binary_classification"] == "benigno"
    assert result["binary_scores"]["maligno"] > result["binary_scores"]["benigno"]
    assert result["heatmap_features"]["status"] == "available"
    assert result["heatmap_features"]["method"] == "grad_cam"
    assert sum(result["heatmap_features"]["quadrant_activation_share"].values()) == pytest.approx(1)
    assert result["report_generation"]["provider_effective"] == "ollama"  # Local protocol stub only.
    assert not result["report_generation"]["fallback"]
    first_pdf = assertPdf(stack, report_id, result)
    calls_before = stack[1].get("/state").json()
    stack[1].post("/control", json={"disabled": True, "mode": "error"}).raise_for_status()
    try:
        assertPdf(stack, report_id, result)
        assert stack[0].get(f"/api/v1/laudo/{report_id}", headers=stack[3][0][1]).json() == result
        for suffix in ("", "/status", "/pre-laudo.pdf"):
            url = f"/api/v1/laudo/{report_id}{suffix}"
            assert stack[0].get(url, headers=stack[3][1][1]).status_code == 403
            assert stack[0].get(url).status_code == 401
        status = stack[0].get(f"/api/v1/laudo/{report_id}/status", headers=stack[3][0][1]).json()
        assert status["status"] == "finish" and status["progress"] is None
        after = stack[1].get("/state").json()
        assert after["calls"] == calls_before["calls"]
        assert len(after["requests"]) == len(calls_before["requests"])
        assert persisted(stack, report_id)["model_snapshot"] == row["model_snapshot"]
        assert len(first_pdf.content) > 1000
    finally:
        stack[1].post("/control", json={"disabled": False, "mode": "valid"}).raise_for_status()


def test_unavailable_map_is_not_fabricated_and_pdf_refuses(stack):
    report_id = createReport(stack, "synthetic-flat-v1")
    result, _ = assertFinished(stack, report_id, ("a", "b", "c"))
    assert result["heatmap_features"]["status"] == "unavailable"
    assert result["heatmap_features"]["high_activation_fraction"] is None
    assert all(value is None for value in result["heatmap_features"]["quadrant_activation_share"].values())
    assertPdf(stack, report_id, result)


@pytest.mark.parametrize("mode", ["invalid", "error"])
def test_text_fallback_provenance(stack, mode):
    stack[1].post("/control", json={"mode": mode}).raise_for_status()
    try:
        result, _ = assertFinished(stack, createReport(stack), ("a", "b", "c"))
        generation = result["report_generation"]
        assert generation["provider_requested"] == "ollama"
        assert generation["provider_effective"] == "template" and generation["fallback"]
        assert generation["fallback_reason"] in ("unsafe_content", "provider_http_error")
        assert "Diagnóstico definitivo" not in result["report"]
    finally:
        stack[1].post("/control", json={"mode": "valid"}).raise_for_status()


def test_missing_disappearing_and_transient_image(stack):
    client, _, _, owners = stack
    payload = {"image_id": 999, "model": {"pre_diagnosis_version": "synthetic-multi-v1", "llm_version": "v2"}}
    response = client.post("/api/v1/laudo", headers=owners[0][1], json=payload)
    assert response.status_code == 404 and response.json()["code"] == "image_not_found"
    report_id = createReport(stack, image_id=3)
    result = awaitReport(stack, report_id)
    assert result["status"] == "err_image"
    assert persisted(stack, report_id)["attempt_count"] == 1
    retry_id = createReport(stack, image_id=4)
    _, row = assertFinished(stack, retry_id, ("a", "b", "c"))
    assert row["attempt_count"] == 2


def test_unknown_version_and_legacy_report_read_pdf(stack):
    client, _, engine, owners = stack
    response = client.post("/api/v1/laudo", headers=owners[1][1], json={"image_id": 1,
        "model": {"pre_diagnosis_version": "unknown-e2e", "llm_version": "v2"}})
    assert response.status_code == 422 and response.json()["code"] == "invalid_model_version"
    legacy_id = str(uuid4())
    image = base64.b64encode(stack[1].get("/1").content).decode()
    with engine.begin() as connection:
        connection.execute(text("""INSERT INTO histopathology_reports
            (id,owner_id,image_id,image_source,status,classification,confidence,report,heatmap_base64,payload,model_versions,format,finished_at)
            VALUES (:id,:owner,1,'remote_image_id','finish','cancer',0.7,'Texto legado persistido.',:image,
                    CAST(:payload AS jsonb),'{"llm_version":"v1","pre_diagnosis_version":"v0"}', 'default',now())"""),
            {"id": legacy_id, "owner": owners[0][0], "image": image, "payload": json.dumps({"input_image_base64": image})})
    result = awaitReport(stack, legacy_id)
    assert result["classification"] == "cancer" and result["report"] == "Texto legado persistido."
    for field in ("classification_label", "binary_classification", "class_scores", "heatmap_features", "report_generation"):
        assert result[field] is None
    pdf = client.get(f"/api/v1/laudo/{legacy_id}/pre-laudo.pdf", headers=owners[0][1])
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF-")


def test_snapshot_mismatch_fails_explicitly_and_provider_allowlist(stack):
    client, source, engine, owners = stack
    # Owned fixture copies an accepted snapshot, changes one hash, and publishes
    # only its ID through the real Celery broker. No production object is edited.
    accepted_id = createReport(stack)
    assertFinished(stack, accepted_id, ("a", "b", "c"))
    with engine.begin() as connection:
        row = connection.execute(text("SELECT model_snapshot FROM histopathology_reports WHERE id=:id"), {"id": accepted_id}).mappings().one()
        snapshot = row["model_snapshot"]
        snapshot["checkpoint_hash"] = "0" * 64
        report_id = str(uuid4())
        connection.execute(text("""INSERT INTO histopathology_reports
            (id,owner_id,image_id,image_source,status,payload,model_versions,model_snapshot,format)
            VALUES (:id,:owner,1,'remote_image_id','proc','{}',CAST(:versions AS jsonb),CAST(:snapshot AS jsonb),'default')"""),
            {"id": report_id, "owner": owners[0][0], "versions": json.dumps({"pre_diagnosis_version": snapshot["pre_diagnosis_version"], "llm_version": "v2"}), "snapshot": json.dumps(snapshot)})
    from celery import Celery
    app = Celery("e2e", broker=os.environ["REDIS_URL"])
    app.send_task("process_histopathology_report", args=[{"laudo_id": report_id}], queue="histopathology")
    app.close()
    result = awaitReport(stack, report_id)
    assert result["status"] == "err_model", result
    assert result["error"]["code"] == "model_snapshot_mismatch"
    requests = source.get("/state").json()["requests"]
    assert requests
    for request in requests:
        assert set(request) == {"model", "stream", "format", "messages"}
        data = json.loads(request["messages"][1]["content"])
        assert set(data) == {"classification", "classes", "class_scores", "heatmap_features", "llm_version", "prompt_version"}
        assert "E2E_CONTEXT_MUST_STAY_PRIVATE" not in json.dumps(request)
        assert all("description" not in entry for entry in data["classes"])
        assert set(data["classification"]) == {"id", "label", "binary", "confidence"}


def test_legacy_v0_v1_runs_through_queue(stack):
    report_id = createReport(stack, "v0", profile="v1")
    result = awaitReport(stack, report_id)
    assert result["status"] == "finish" and result["report"]
    assert result["model"] == {"pre_diagnosis_version": "v0", "llm_version": "v1"}
    response = stack[0].get(f"/api/v1/laudo/{report_id}/pre-laudo.pdf", headers=stack[3][0][1])
    assert response.status_code == 200
