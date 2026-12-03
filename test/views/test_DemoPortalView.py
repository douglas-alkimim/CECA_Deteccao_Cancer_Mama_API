from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.views.DemoPortalView import DemoPortalView


def client():
    app = FastAPI()
    app.include_router(DemoPortalView().router)
    return TestClient(app)


def test_demo_serves_same_origin_shell_with_strict_headers_and_no_inline_code():
    response = client().get("/demo")

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["referrer-policy"] == "no-referrer"
    csp = response.headers["content-security-policy"]
    assert "default-src 'self'" in csp and "frame-ancestors 'none'" in csp
    assert "'unsafe-inline'" not in csp and "http:" not in csp and "https:" not in csp
    assert '<script src="/demo/assets/app.0436ef08.js?v=4" defer></script>' in response.text
    assert "Instituto Federal do Espírito Santo" in response.text
    assert "Vitrella" not in response.text
    assert "Demonstração de pesquisa; não é diagnóstico" not in response.text
    assert "base URL" not in response.text and "Bearer" not in response.text


def test_assets_are_allowlisted_immutable_and_unknown_names_do_not_touch_filesystem():
    http = client()

    css = http.get("/demo/assets/app.0436ef08.css")
    javascript = http.get("/demo/assets/app.0436ef08.js")
    logo = http.get("/demo/assets/ifes-horizontal-cor.png")
    placeholder = http.get("/demo/assets/image-placeholder.svg")
    overrides = http.get("/demo/assets/portal-overrides.0436ef08.css")
    missing = http.get("/demo/assets/unknown.css")
    traversal = http.get("/demo/assets/..%2Findex.html")

    assert css.status_code == javascript.status_code == logo.status_code == 200
    assert placeholder.status_code == overrides.status_code == 200
    assert "immutable" in css.headers["cache-control"] == javascript.headers["cache-control"]
    assert css.headers["content-type"].startswith("text/css")
    assert javascript.headers["content-type"].startswith("text/javascript")
    assert logo.headers["content-type"].startswith("image/png")
    assert placeholder.headers["content-type"].startswith("image/svg+xml")
    assert overrides.headers["content-type"].startswith("text/css")
    assert missing.status_code == 404 and missing.headers["cache-control"] == "no-store"
    assert traversal.status_code == 404
    assert "Authorization" not in javascript.text and "baseUrl" not in javascript.text
    assert "URL.revokeObjectURL" in javascript.text and 'credentials: "same-origin"' in javascript.text
    assert ".style." not in javascript.text and "setAttribute(\"style\"" not in javascript.text
