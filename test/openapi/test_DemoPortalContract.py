from unittest.mock import Mock

from fastapi import FastAPI

from src.views.ApiRouterView import ApiRouterView
from src.views.PortalSessionView import PortalSessionView


def test_openapi_keeps_legacy_json_and_adds_strict_session_and_multipart_contracts():
    upload = Mock()
    app = FastAPI()
    app.include_router(ApiRouterView(
        Mock(), Mock(), Mock(), Mock(), Mock(), Mock(), "admin", "password",
        web_session_controller=Mock(), upload_view=upload,
    ).router)
    app.include_router(PortalSessionView(
        Mock(), Mock(), cookie_secure=True, session_max_age=28800
    ).router)

    schema = app.openapi()

    legacy = schema["paths"]["/api/v1/laudo"]["post"]
    uploaded = schema["paths"]["/api/v1/laudo/upload"]["post"]
    login = schema["paths"]["/api/portal/session"]["post"]
    session_get = schema["paths"]["/api/portal/session"]["get"]
    logout = schema["paths"]["/api/portal/session"]["delete"]
    assert set(legacy["requestBody"]["content"]) == {"application/json"}
    assert set(uploaded["requestBody"]["content"]) == {"multipart/form-data"}
    upload_schema = next(iter(uploaded["requestBody"]["content"].values()))["schema"]
    upload_fields = schema["components"]["schemas"][upload_schema["$ref"].split("/")[-1]]["properties"]
    assert set(upload_fields) == {"file", "format", "llm_version", "pre_diagnosis_version"}
    file_schema = upload_fields["file"]
    assert (
        file_schema.get("format") == "binary"
        or (
            file_schema.get("type") == "string"
            and file_schema.get("contentMediaType") == "application/octet-stream"
        )
    )
    assert {"202", "413", "415", "422", "429"} <= set(uploaded["responses"])
    assert set(login["requestBody"]["content"]) == {"application/json"}
    assert {"200", "401", "403", "429", "503"} <= set(login["responses"])
    assert {"200", "401", "429"} <= set(session_get["responses"])
    assert {"204", "401", "403", "429"} <= set(logout["responses"])
    assert "requestBody" not in logout
