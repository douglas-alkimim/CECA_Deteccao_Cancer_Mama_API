"""Synthetic same-origin contract server for browser-only portal E2E."""
import base64
from uuid import UUID

from fastapi import Cookie, FastAPI, File, Header, Request, Response, UploadFile
from fastapi.responses import JSONResponse

from src.views.DemoPortalView import DemoPortalView


app = FastAPI()
app.include_router(DemoPortalView().router)
REPORT_ID = UUID("11111111-2222-4333-8444-555555555555")
COOKIE = "synthetic-browser-session"
CSRF = "synthetic-browser-csrf"
PNG = base64.b64encode(
    base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=")
).decode("ascii")
polls = {}


def session_body():
    return {"csrf_token": CSRF, "profile": {"name": "Conta sintética"}, "expires_at": "2026-12-01T08:00:00Z"}


@app.post("/api/portal/session")
async def login(request: Request, response: Response):
    body = await request.json()
    if body != {"login": "demo", "password": "synthetic-password"}:
        return JSONResponse({"code": "invalid_credentials", "message": "Invalid credentials"}, status_code=401)
    response.set_cookie("histopathology_demo_session", COOKIE, httponly=True, samesite="lax")
    return session_body()


@app.get("/api/portal/session")
def session(histopathology_demo_session: str | None = Cookie(default=None)):
    if histopathology_demo_session != COOKIE:
        return JSONResponse({"code": "unauthorized", "message": "Authentication required"}, status_code=401)
    return session_body()


@app.delete("/api/portal/session", status_code=204)
def logout(response: Response, histopathology_demo_session: str | None = Cookie(default=None),
           x_csrf_token: str | None = Header(default=None)):
    if histopathology_demo_session != COOKIE or x_csrf_token != CSRF:
        return JSONResponse({"code": "csrf_failed", "message": "CSRF validation failed"}, status_code=403)
    response.delete_cookie("histopathology_demo_session")


@app.get("/api/v1/model-versions")
def versions():
    return {"active_pre_diagnosis_version": "breakhis-three-model-v3",
            "pre_diagnosis_versions": [], "llm_versions": [{"version": "v2", "available": True}]}


@app.post("/api/v1/laudo/upload", status_code=202)
async def upload(file: UploadFile = File(...), histopathology_demo_session: str | None = Cookie(default=None),
                 x_csrf_token: str | None = Header(default=None)):
    if histopathology_demo_session != COOKIE or x_csrf_token != CSRF:
        return JSONResponse({"code": "unauthorized", "message": "Authentication required"}, status_code=401)
    content = await file.read()
    if not content.startswith((b"\x89PNG", b"\xff\xd8\xff")):
        return JSONResponse({"code": "invalid_image", "message": "Image is invalid"}, status_code=422)
    polls[str(REPORT_ID)] = 0
    return {"laudo_id": str(REPORT_ID), "status": "proc",
            "model": {"llm_version": "v2", "pre_diagnosis_version": "breakhis-three-model-v3"}, "format": "default"}


@app.get("/api/v1/laudo/{report_id}/status")
def status(report_id: UUID):
    count = polls.get(str(report_id), 0) + 1
    polls[str(report_id)] = count
    stages = ["running_inference", "generating_heatmap", "generating_report", "finish"]
    stage = stages[min(count - 1, len(stages) - 1)]
    return {"laudo_id": str(report_id), "status": stage, "stage": stage,
            "progress": [30, 55, 78, 100][min(count - 1, 3)]}


@app.get("/api/v1/laudo/{report_id}")
def result(report_id: UUID):
    return {"laudo_id": str(report_id), "status": "finish", "classification": "adenosis",
            "classification_label": "Adenosis", "binary_classification": "benigno",
            "route": "benigno", "final_class": "adenosis",
            "binary_scores": {"benigno": 0.82, "maligno": 0.18},
            "branch_scores": {"adenosis": 0.71, "fibroadenoma": 0.29},
            "input_image_base64": PNG, "binary_heatmap_base64": PNG, "heatmap_base64": PNG,
            "report": "Pré-laudo assistivo baseado exclusivamente nos resultados numéricos fornecidos.",
            "model": {"llm_version": "v2", "pre_diagnosis_version": "breakhis-three-model-v3"},
            "format": "default", "error": None}


@app.get("/api/v1/laudo/{report_id}/pre-laudo.pdf")
def pdf(report_id: UUID):
    return Response(b"%PDF-1.4\n% synthetic browser fixture\n", media_type="application/pdf",
                    headers={"Content-Disposition": 'attachment; filename="pre-laudo.pdf"'})
