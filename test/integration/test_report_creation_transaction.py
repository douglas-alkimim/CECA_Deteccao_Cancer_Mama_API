"""Creation and its audit must commit together in an isolated PostgreSQL schema."""
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from src.dto.InsertHistopathologyReportRepositoryDTO import InsertHistopathologyReportRepositoryDTO
from test.drivers.test_ImplePostgresHistopathologyReportDriver import URL, database, repository


pytestmark = pytest.mark.skipif(not URL, reason="explicit disposable report execution PostgreSQL URL required")


def test_creation_audit_failure_rolls_back_report_and_success_is_audited(repository):
    driver, engine = repository
    report_id = uuid4()
    owner = str(uuid4())
    dto = InsertHistopathologyReportRepositoryDTO(
        report_id, owner, 1, "proc", {}, None,
        {"pre_diagnosis_version": "v0", "llm_version": "v1"}, "default")
    with engine.begin() as conn:
        conn.execute(text("""CREATE FUNCTION fail_synthetic_create_audit() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN IF NEW.action = 'report.create' THEN RAISE EXCEPTION 'synthetic failure'; END IF;
            RETURN NEW; END; $$"""))
        conn.execute(text("CREATE TRIGGER fail_synthetic_create_audit BEFORE INSERT ON audit_logs "
                          "FOR EACH ROW EXECUTE FUNCTION fail_synthetic_create_audit()"))
    try:
        with pytest.raises(DBAPIError):
            driver.insertReport(dto)
        with engine.connect() as conn:
            assert conn.execute(text("SELECT count(*) FROM histopathology_reports WHERE id=:id"),
                                {"id": str(report_id)}).scalar_one() == 0
            assert conn.execute(text("SELECT count(*) FROM audit_logs WHERE target_id=:id"),
                                {"id": str(report_id)}).scalar_one() == 0
    finally:
        with engine.begin() as conn:
            conn.execute(text("DROP TRIGGER fail_synthetic_create_audit ON audit_logs"))
            conn.execute(text("DROP FUNCTION fail_synthetic_create_audit()"))
    driver.insertReport(dto)
    with engine.connect() as conn:
        row = conn.execute(text("SELECT actor_user_id, action, details FROM audit_logs WHERE target_id=:id"),
                           {"id": str(report_id)}).mappings().one()
        assert str(row["actor_user_id"]) == owner and row["action"] == "report.create"
        assert row["details"] == {"llm_version": "v1", "pre_diagnosis_version": "v0"}
