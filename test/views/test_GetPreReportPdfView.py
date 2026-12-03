import uuid
from unittest.mock import MagicMock

from fastapi import FastAPI
import pytest
from starlette.requests import Request

from src.dto.AuthContextDTO import AuthContextDTO
from src.dto.PreReportPdfServiceDTO import PreReportPdfServiceDTO
from src.errors.DomainValidationError import DomainValidationError
from src.errors.AuthorizationError import AuthorizationError
from src.errors.NotFoundError import NotFoundError
from src.views.ApiRouterView import ApiRouterView


def _router(pdf_view):
    auth_driver = MagicMock()
    auth_driver.validateBearerToken.return_value = AuthContextDTO(
        owner_id="owner-1", user_name="test", token_id=None, roles=["user"]
    )
    router = ApiRouterView(
        auth_driver,
        MagicMock(),
        MagicMock(),
        MagicMock(),
        pdf_view,
        MagicMock(),
        "admin",
        "secret",
    )
    return router


def _request() -> Request:
    return Request({"type": "http", "method": "GET", "path": "/", "headers": []})


def test_pdf_endpoint_downloads_attachment():
    pdf_view = MagicMock()
    pdf_view.get.return_value = PreReportPdfServiceDTO(
        content=b"%PDF-test", filename="pre-laudo-test.pdf"
    )
    router = _router(pdf_view)
    laudo_id = str(uuid.uuid4())

    response = (
        router._getPreReportPdf(_request(), uuid.UUID(laudo_id), "Bearer token")
    )

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert response.headers["content-disposition"] == 'attachment; filename="pre-laudo-test.pdf"'
    assert response.body == b"%PDF-test"

    app = FastAPI()
    app.include_router(router.router)
    documented = app.openapi()["paths"]["/api/v1/laudo/{laudo_id}/pre-laudo.pdf"]["get"]
    assert "application/pdf" in documented["responses"]["200"]["content"]


def test_pdf_endpoint_requires_authentication():
    response = (
        _router(MagicMock())._getPreReportPdf(_request(), uuid.uuid4(), None)
    )
    assert response.status_code == 401
    assert b'"code":"unauthorized"' in response.body


def test_pdf_endpoint_reports_unfinished_result():
    pdf_view = MagicMock()
    pdf_view.get.side_effect = DomainValidationError(
        "report_not_ready", "Report is not ready"
    )
    response = (
        _router(pdf_view)._getPreReportPdf(
            _request(), uuid.uuid4(), "Bearer token"
        )
    )
    assert response.status_code == 409
    assert b'"code":"report_not_ready"' in response.body


@pytest.mark.parametrize(
    ("error", "status", "code"),
    [
        (AuthorizationError("forbidden", "Access denied"), 403, "forbidden"),
        (NotFoundError("report_not_found", "Report not found"), 404, "report_not_found"),
    ],
)
def test_pdf_endpoint_maps_access_errors(error, status, code):
    pdf_view = MagicMock()
    pdf_view.get.side_effect = error
    response = (
        _router(pdf_view)._getPreReportPdf(
            _request(), uuid.uuid4(), "Bearer token"
        )
    )
    assert response.status_code == status
    assert f'"code":"{code}"'.encode() in response.body
