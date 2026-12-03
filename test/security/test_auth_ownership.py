"""Exercise real PostgreSQL-backed auth and ownership on a dedicated disposable database."""
import os
import subprocess
import sys
import uuid

import pytest
import sqlalchemy as sa
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.engine import make_url

URL = os.environ.get("TEST_SECURITY_AUTH_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="dedicated security auth test database required")


@pytest.fixture(scope="module")
def client():
    url = make_url(URL)
    assert url.get_backend_name() == "postgresql"
    assert url.host == "localhost" and url.database == "security_auth_test_disposable" and not url.query
    engine = sa.create_engine(URL)
    driver = None
    try:
        with engine.connect() as conn:
            assert int(conn.exec_driver_sql("SHOW server_version_num").scalar_one()) // 10000 == 16
            assert not sa.inspect(conn).get_table_names(schema="public")
        env = os.environ.copy()
        env["DATABASE_URL"] = URL
        subprocess.run([sys.executable, "-m", "alembic", "-c", "infra/db/alembic.ini", "upgrade", "head"], env=env, check=True)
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
    finally:
        if driver is not None:
            driver._engine.dispose()
        engine.dispose()


def testTwoOwnersCannotReadEachOthersReportsOrUseAdminHeadersAsBypass(client, caplog):
    http, engine = client
    admin = {'X-Admin-Login': 'synthetic-admin', 'X-Admin-Password': 'synthetic-password'}
    users, tokens, reports = [], [], []
    for number in range(2):
        user = http.post('/api/v1/admin/users', headers=admin,
                         json={'name': f'Synthetic Owner {number}', 'image_base_url': 'https://example.invalid'}).json()
        token = http.post('/api/v1/admin/tokens', headers=admin, json={'user_id': user['id']}).json()['token']
        report = str(uuid.uuid4())
        with engine.begin() as conn:
            conn.execute(sa.text('''INSERT INTO histopathology_reports
                (id, owner_id, image_id, status, payload, model_versions, format)
                VALUES (:id, :owner, 1, 'proc', CAST(:payload AS jsonb),
                        CAST('{"llm_version":"v1","pre_diagnosis_version":"v0"}' AS jsonb), 'default')'''),
                {'id': report, 'owner': user['id'], 'payload': '{"input_image_base64":"IMAGE_PRIVATE_SENTINEL"}'})
        users.append(user)
        tokens.append(token)
        reports.append(report)
    for i in range(2):
        owner = {'Authorization': 'Bearer ' + tokens[i]}
        other = {'Authorization': 'Bearer ' + tokens[1-i], **admin}
        base = '/api/v1/laudo/' + reports[i]
        for suffix in ('', '/status', '/pre-laudo.pdf'):
            assert http.get(base + suffix, headers=other).status_code == 403
            assert http.get(base + suffix, headers={'Authorization': 'Bearer invalid'}).status_code == 401
        assert http.get(base, headers=owner).status_code == 202
        assert http.get(base + '/status', headers=owner).status_code == 200
    assert all(token not in http.get('/api/v1/admin/tokens', headers=admin).text for token in tokens)
    assert all(token not in caplog.text for token in tokens)
    assert 'IMAGE_PRIVATE_SENTINEL' not in caplog.text

