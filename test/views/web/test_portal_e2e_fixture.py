"""Qualify the synthetic browser fixture contract without a live socket."""
import httpx
import pytest

from test.fixtures.portal_e2e_app import CSRF, REPORT_ID, app


async def _login(client: httpx.AsyncClient) -> None:
    response = await client.post(
        "/api/portal/session",
        json={"login": "demo", "password": "synthetic-password"},
    )
    assert response.status_code == 200
    assert response.json()["csrf_token"] == CSRF


async def _upload(client: httpx.AsyncClient, filename: str, content: bytes, content_type: str) -> None:
    response = await client.post(
        "/api/v1/laudo/upload",
        headers={"X-CSRF-Token": CSRF},
        files={"file": (filename, content, content_type)},
        data={
            "format": "default",
            "llm_version": "v2",
            "pre_diagnosis_version": "breakhis-three-model-v3",
        },
    )
    assert response.status_code == 202
    assert response.json()["laudo_id"] == str(REPORT_ID)


@pytest.mark.asyncio
async def test_synthetic_e2e_contract_covers_png_jpeg_result_pdf_and_logout():
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        await _login(client)
        await _upload(client, "synthetic.png", b"\x89PNG\r\nsynthetic", "image/png")
        await _upload(client, "synthetic.jpg", b"\xff\xd8\xff\xe0synthetic", "image/jpeg")

        statuses = [(await client.get(f"/api/v1/laudo/{REPORT_ID}/status")).json()["status"] for _ in range(4)]
        assert statuses == ["running_inference", "generating_heatmap", "generating_report", "finish"]

        result = await client.get(f"/api/v1/laudo/{REPORT_ID}")
        assert result.status_code == 200
        payload = result.json()
        assert payload["binary_classification"] == "benigno"
        assert payload["route"] == "benigno"
        assert payload["binary_heatmap_base64"]
        assert payload["heatmap_base64"]

        pdf = await client.get(f"/api/v1/laudo/{REPORT_ID}/pre-laudo.pdf")
        assert pdf.status_code == 200
        assert pdf.headers["content-type"] == "application/pdf"
        assert pdf.content.startswith(b"%PDF-")

        logout = await client.delete("/api/portal/session", headers={"X-CSRF-Token": CSRF})
        assert logout.status_code == 204
        assert (await client.get("/api/portal/session")).status_code == 401
