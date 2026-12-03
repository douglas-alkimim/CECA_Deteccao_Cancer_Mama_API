from fastapi.testclient import TestClient

from src.entrypoints.api import app

client = TestClient(app)


def test_openapi_post_laudo_request_schema():
    schema = client.get("/openapi.json").json()
    post = schema["paths"]["/api/v1/laudo"]["post"]
    body = post["requestBody"]["content"]["application/json"]["schema"]
    props = _resolve_schema(schema, body).get("properties", {})
    assert "image_id" in props
    assert "model" in props
    assert "llm_version" in _resolve_schema(schema, props["model"]).get("properties", {})
    assert "pre_diagnosis_version" in _resolve_schema(
        schema, props["model"]
    ).get("properties", {})
    assert props["image_id"].get("type") == "integer"


def test_openapi_post_laudo_response_schema():
    schema = client.get("/openapi.json").json()
    responses = schema["paths"]["/api/v1/laudo"]["post"]["responses"]
    assert "202" in responses
    ref = responses["202"]["content"]["application/json"]["schema"]
    resolved = _resolve_schema(schema, ref)
    props = resolved.get("properties", {})
    assert props.keys() >= {"laudo_id", "status", "model", "format"}


def test_openapi_get_laudo_response_schemas():
    schema = client.get("/openapi.json").json()
    responses = schema["paths"]["/api/v1/laudo/{laudo_id}"]["get"]["responses"]
    expected_fields = {
        "laudo_id",
        "status",
        "classification",
        "confidence",
        "heatmap_base64",
        "input_image_base64",
        "report",
        "model",
        "format",
        "created_at",
        "finished_at",
        "error",
        "route",
        "final_class",
        "branch_scores",
        "binary_heatmap_base64",
        "binary_heatmap_features",
        "heatmap_features",
    }
    for code in ("200", "202"):
        ref = responses[code]["content"]["application/json"]["schema"]
        resolved = _resolve_schema(schema, ref)
        props = resolved.get("properties", {})
        assert expected_fields.issubset(props.keys())


def test_openapi_upload_documents_multipart_contract_and_composite_heatmaps():
    schema = client.get("/openapi.json").json()
    upload = schema["paths"]["/api/v1/laudo/upload"]["post"]
    multipart = upload["requestBody"]["content"]["multipart/form-data"]["schema"]
    props = _resolve_schema(schema, multipart).get("properties", {})
    assert props.keys() >= {"file", "format", "llm_version", "pre_diagnosis_version"}

    get_report = schema["paths"]["/api/v1/laudo/{laudo_id}"]["get"]
    description = get_report["description"]
    assert "binary_heatmap_base64" in description
    assert "heatmap_base64" in description

    response = get_report["responses"]["200"]["content"]["application/json"]["schema"]
    response_props = _resolve_schema(schema, response)["properties"]
    assert "rota binária" in response_props["binary_heatmap_base64"]["description"]
    assert "classe final" in response_props["heatmap_base64"]["description"]


def test_openapi_get_laudo_status_response_schema():
    schema = client.get("/openapi.json").json()
    responses = schema["paths"]["/api/v1/laudo/{laudo_id}/status"]["get"]["responses"]
    ref = responses["200"]["content"]["application/json"]["schema"]
    resolved = _resolve_schema(schema, ref)
    props = resolved.get("properties", {})
    assert props.keys() >= {"laudo_id", "status", "stage", "progress"}


def _resolve_schema(root: dict, node: dict) -> dict:
    if "$ref" in node:
        ref_path = node["$ref"].removeprefix("#/").split("/")
        cur = root
        for part in ref_path:
            cur = cur[part]
        return cur
    return node
