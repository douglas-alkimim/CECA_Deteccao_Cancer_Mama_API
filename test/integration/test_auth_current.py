"""Current authentication contract against an explicitly isolated PostgreSQL.

Run only with TEST_AUTH_DATABASE_URL pointing to the dedicated test container.
The caller provisions an empty database and destroys the container afterwards.
"""
import os
import subprocess
import sys
import uuid

import pytest
import sqlalchemy as sa
from sqlalchemy.engine import make_url
from fastapi.testclient import TestClient

URL = os.environ.get("TEST_AUTH_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="isolated auth test database required")


@pytest.fixture(scope="module")
def client():
    url = make_url(URL)
    assert url.host == "localhost" and url.database == "auth_test_disposable"
    engine = sa.create_engine(URL)
    with engine.connect() as conn:
        assert int(conn.exec_driver_sql("SHOW server_version_num").scalar_one()) // 10000 == 16
        assert not sa.inspect(conn).get_table_names()
    env = os.environ.copy()
    env["DATABASE_URL"] = URL
    subprocess.run([sys.executable, "-m", "alembic", "-c", "infra/db/alembic.ini", "upgrade", "head"], env=env, check=True)
    from fastapi import FastAPI
    from src.drivers.ImpleDevAuthDriver import ImpleDevAuthDriver
    from src.drivers.ImplePostgresHistopathologyReportDriver import ImplePostgresHistopathologyReportDriver
    from src.services.AdminUserManagementService import AdminUserManagementService
    from src.services.GetHistopathologyReportService import GetHistopathologyReportService
    from src.services.GetHistopathologyReportStatusService import GetHistopathologyReportStatusService
    from src.services.GetPreReportPdfService import GetPreReportPdfService
    from src.controllers.AdminUserManagementController import AdminUserManagementController
    from src.controllers.GetHistopathologyReportController import GetHistopathologyReportController
    from src.controllers.GetHistopathologyReportStatusController import GetHistopathologyReportStatusController
    from src.controllers.GetPreReportPdfController import GetPreReportPdfController
    from src.views.GetHistopathologyReportView import GetHistopathologyReportView
    from src.views.GetHistopathologyReportStatusView import GetHistopathologyReportStatusView
    from src.views.GetPreReportPdfView import GetPreReportPdfView
    from src.views.ApiRouterView import ApiRouterView

    driver = ImplePostgresHistopathologyReportDriver(URL, "synthetic-pepper")
    router = ApiRouterView(
        ImpleDevAuthDriver(driver, "synthetic-dev", "dev-owner"), None,
        GetHistopathologyReportView(GetHistopathologyReportController(GetHistopathologyReportService(driver))),
        GetHistopathologyReportStatusView(GetHistopathologyReportStatusController(GetHistopathologyReportStatusService(driver))),
        GetPreReportPdfView(GetPreReportPdfController(GetPreReportPdfService(driver, None))),
        AdminUserManagementController(AdminUserManagementService(driver)),
        "synthetic-admin", "synthetic-password",
    )
    app = FastAPI()
    app.include_router(router.router)
    with TestClient(app) as http:
        yield http, engine
    engine.dispose()


def test_current_auth_admin_and_ownership(client):
    http, engine = client
    admin = {"X-Admin-Login": "synthetic-admin", "X-Admin-Password": "synthetic-password"}
    for headers in ({}, {"X-Admin-Login": "synthetic-admin"},
                    {"X-Admin-Login": "synthetic-admin", "X-Admin-Password": "wrong"},
                    {"Authorization": "Bearer synthetic-dev"}):
        assert http.get("/api/v1/admin/users", headers=headers).status_code == 401
    assert http.get("/api/v1/admin/users", headers=admin).status_code == 200
    users = []
    tokens = []
    for name in ("Synthetic One", "Synthetic Two"):
        response = http.post("/api/v1/admin/users", headers=admin,
                             json={"name": name, "image_base_url": "https://example.invalid"})
        assert response.status_code == 200
        user = response.json()
        users.append(user)
        response = http.post("/api/v1/admin/tokens", headers=admin, json={"user_id": user["id"]})
        assert response.status_code == 200
        tokens.append(response.json())
    listed = http.get("/api/v1/admin/tokens", headers=admin).text
    assert all(token["token"] not in listed for token in tokens)
    report_id = str(uuid.uuid4())
    with engine.begin() as conn:
        conn.execute(sa.text("""INSERT INTO histopathology_reports
            (id, owner_id, image_id, status, payload, model_versions, format)
            VALUES (:id, :owner, 1, 'proc', CAST('{}' AS jsonb),
                    CAST('{"llm_version":"v1","pre_diagnosis_version":"v0"}' AS jsonb), 'default')"""),
            {"id": report_id, "owner": users[0]["id"]})
    paths = [f"/api/v1/laudo/{report_id}", f"/api/v1/laudo/{report_id}/status",
             f"/api/v1/laudo/{report_id}/pre-laudo.pdf"]
    owner = {"Authorization": "Bearer " + tokens[0]["token"]}
    other = {"Authorization": "Bearer " + tokens[1]["token"]}
    for path in paths:
        for headers in ({}, {"Authorization": "Basic x"}, {"Authorization": "Bearer invalid"}):
            assert http.get(path, headers=headers).status_code == 401
        assert http.get(path, headers=other).status_code == 403
        assert http.get(path, headers={**admin, "Authorization": "Bearer synthetic-dev"}).status_code == 403
    assert http.get(paths[0], headers=owner).status_code == 202
    assert http.get(paths[1], headers=owner).status_code == 200
    assert http.get(paths[2], headers=owner).status_code == 409
    assert http.delete("/api/v1/admin/tokens/" + tokens[0]["id"], headers=admin).status_code == 204
    assert http.get(paths[1], headers=owner).status_code == 401
    # Make the user inactive without revoking its token to test both conditions independently.
    with engine.begin() as conn:
        conn.execute(sa.text("UPDATE app_users SET is_active=false WHERE id=:id"), {"id": users[1]["id"]})
    assert http.get(paths[1], headers=other).status_code == 401



