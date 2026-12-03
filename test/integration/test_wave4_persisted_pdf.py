"""Cross-layer PostgreSQL completion, read and PDF using disposable data only."""
import base64
from io import BytesIO
import os
from pathlib import Path
import subprocess
import sys
from uuid import uuid4

from PIL import Image
import pytest
import reportlab.rl_config
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url

from src.drivers.ImplePostgresHistopathologyReportDriver import ImplePostgresHistopathologyReportDriver
from src.drivers.ImpleReportLabPreReportPdfDriver import ImpleReportLabPreReportPdfDriver
from src.dto.AcquireReportExecutionRepositoryDTO import AcquireReportExecutionRepositoryDTO
from src.dto.CompleteReportExecutionRepositoryDTO import CompleteReportExecutionRepositoryDTO
from src.dto.GetHistopathologyReportServiceDTO import GetHistopathologyReportServiceDTO
from src.dto.InsertHistopathologyReportRepositoryDTO import InsertHistopathologyReportRepositoryDTO
from src.dto.InsertInferenceResultRepositoryDTO import InsertInferenceResultRepositoryDTO
from src.dto.UpdateHistopathologyReportResultRepositoryDTO import UpdateHistopathologyReportResultRepositoryDTO
from src.dto.UpdateHistopathologyReportStatusRepositoryDTO import UpdateHistopathologyReportStatusRepositoryDTO
from src.errors.AuthorizationError import AuthorizationError
from src.services.GetHistopathologyReportService import GetHistopathologyReportService
from src.services.GetPreReportPdfService import GetPreReportPdfService


URL = os.environ.get("TEST_WAVE4_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="explicit disposable wave 4 PostgreSQL URL required")


@pytest.fixture
def repository():
    url = make_url(URL)
    assert url.get_backend_name() == "postgresql"
    assert url.host in {"127.0.0.1", "localhost", "::1"}
    assert url.database == "wave4_integration_test_disposable" and not url.query
    engine = create_engine(url)
    schema = "wave4_integration_" + uuid4().hex
    with engine.begin() as conn:
        assert int(conn.exec_driver_sql("SHOW server_version_num").scalar_one()) // 10000 == 16
        assert not inspect(conn).get_table_names(schema="public")
        conn.exec_driver_sql('CREATE SCHEMA "' + schema + '"')
    environment = os.environ.copy()
    environment["DATABASE_URL"] = url.render_as_string(hide_password=False)
    environment["PGOPTIONS"] = "-csearch_path=" + schema
    try:
        subprocess.run([sys.executable, "-m", "alembic", "-c", "infra/db/alembic.ini", "upgrade", "head"],
                       cwd=Path(__file__).resolve().parents[2], env=environment,
                       capture_output=True, check=True)
        scoped = url.update_query_dict({"options": "-csearch_path=" + schema})
        driver = ImplePostgresHistopathologyReportDriver(scoped.render_as_string(hide_password=False))
        try:
            yield driver
        finally:
            driver._engine.dispose()
    finally:
        with engine.begin() as conn:
            conn.exec_driver_sql('DROP SCHEMA "' + schema + '" CASCADE')
        engine.dispose()


def test_completed_report_is_read_and_rendered_from_postgresql(repository, monkeypatch):
    image = BytesIO()
    Image.new("RGB", (12, 12), "white").save(image, format="PNG")
    image_base64 = base64.b64encode(image.getvalue()).decode("ascii")
    report_id, owner = uuid4(), str(uuid4())
    repository.insertReport(InsertHistopathologyReportRepositoryDTO(
        report_id, owner, 17, "proc", {}, {"private": "PATIENT_CONTEXT_SENTINEL"},
        {"pre_diagnosis_version": "v0", "llm_version": "v1"}, "default"))
    assert repository.confirmReportPublication(report_id)
    acquired = repository.acquireReport(AcquireReportExecutionRepositoryDTO(report_id, "worker-test", 120))
    assert acquired.status == "acquired"
    attempt = acquired.lease.attempt_id
    for stage in ("running_inference", "generating_heatmap", "generating_report", "persisting_results"):
        assert repository.updateAttemptStatus(UpdateHistopathologyReportStatusRepositoryDTO(report_id, stage, attempt))
    provenance = {"llm_version": "v1", "prompt_version": "v1", "provider_requested": "template",
                  "provider_effective": "template", "fallback": False}
    result = UpdateHistopathologyReportResultRepositoryDTO(
        report_id, "class_a", 0.75, image_base64, image_base64,
        "Synthetic persisted narrative", "finish", classification_label="Class A",
        binary_classification="benigno", class_scores={"class_a": 0.75, "class_b": 0.25},
        binary_scores={"benigno": 0.75, "maligno": 0.25}, report_generation=provenance,
        attempt_id=attempt)
    inference = InsertInferenceResultRepositoryDTO(uuid4(), report_id, "v0", "class_a", 0.75, {}, 10, attempt)
    assert repository.completeReport(CompleteReportExecutionRepositoryDTO(attempt, result, inference))

    request = GetHistopathologyReportServiceDTO(str(report_id), owner)
    response = GetHistopathologyReportService(repository).getReport(request)
    assert response.classification_label == "Class A"
    assert response.class_scores == {"class_a": 0.75, "class_b": 0.25}
    assert response.input_image_base64 == image_base64 and response.heatmap_base64 == image_base64
    assert response.report == "Synthetic persisted narrative"
    with repository._engine.connect() as conn:
        row = conn.execute(text("SELECT payload, heatmap_base64 FROM histopathology_reports WHERE id=:id"),
                           {"id": str(report_id)}).mappings().one()
        assert row["payload"]["input_image_base64"] == image_base64
        assert row["heatmap_base64"] == image_base64
        assert conn.execute(text("SELECT count(*) FROM inference_results WHERE report_id=:id"),
                            {"id": str(report_id)}).scalar_one() == 1

    monkeypatch.setattr(reportlab.rl_config, "pageCompression", 0)
    pdf = GetPreReportPdfService(repository, ImpleReportLabPreReportPdfDriver()).getPdf(request).content
    assert pdf.startswith(b"%PDF") and b"Synthetic persisted narrative" in pdf
    assert b"PATIENT_CONTEXT_SENTINEL" not in pdf
    with pytest.raises(AuthorizationError):
        GetPreReportPdfService(repository, ImpleReportLabPreReportPdfDriver()).getPdf(
            GetHistopathologyReportServiceDTO(str(report_id), str(uuid4())))
