"""Migration integration test; requires an explicitly designated disposable database.

The database is reset by Alembic. Never point this test at a shared database.
"""
import os
import subprocess
import sys
import uuid
from pathlib import Path

import pytest
import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError
from sqlalchemy.engine import make_url


ROOT = Path(__file__).resolve().parents[2]
URL = os.environ.get("TEST_MIGRATIONS_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="explicit disposable migration database required")


def migrate(revision):
    env = os.environ.copy()
    env["DATABASE_URL"] = URL
    subprocess.run([sys.executable, "-m", "alembic", "-c", "infra/db/alembic.ini", revision[0], revision[1]], cwd=ROOT, env=env, check=True)


def test_upgrade_and_downgrade_preserve_legacy_and_enforce_new_constraints():
    # Prevent accidental use against the application's default or a shared DB.
    assert make_url(URL).database == "migration_test_disposable"
    engine = sa.create_engine(URL)
    with engine.connect() as conn:
        assert int(conn.exec_driver_sql("SHOW server_version_num").scalar_one()) // 10000 == 16
        assert not sa.inspect(conn).get_table_names(), "database must be empty and disposable"
    report_id, attempt_id, other_id = (str(uuid.uuid4()) for _ in range(3))
    migrate(("upgrade", "002"))
    with engine.begin() as conn:
        conn.execute(sa.text("""INSERT INTO histopathology_reports
            (id, owner_id, image_id, status, classification, confidence, report, payload, heatmap_base64, model_versions)
            VALUES (:id, 'owner', 7, 'finish', 'legacy', 0.8, 'legacy report',
                    CAST(:payload AS jsonb), 'legacy-heatmap', CAST(:versions AS jsonb))"""),
            {"id": report_id, "payload": '{"input_image_base64":"legacy-image"}', "versions": '{"llm_version":"v1"}'})
        for _ in range(2):
            conn.execute(sa.text("""INSERT INTO inference_results (id, report_id, model_version, classification, confidence)
                VALUES (:id, :report_id, 'v0', 'legacy', 0.8)"""), {"id": str(uuid.uuid4()), "report_id": report_id})
    migrate(("upgrade", "003"))
    with engine.begin() as conn:
        row = conn.execute(sa.text("SELECT * FROM histopathology_reports WHERE id=:id"), {"id": report_id}).mappings().one()
        assert row["payload"]["input_image_base64"] == "legacy-image"
        assert row["heatmap_base64"] == "legacy-heatmap"
        assert row["classification"] == "legacy" and row["report"] == "legacy report"
        assert all(row[name] is None for name in ("classification_label", "binary_classification", "class_scores", "binary_scores", "heatmap_features", "model_snapshot", "report_generation"))
        assert row["attempt_count"] == 0
        assert "input_image_storage_ref" not in row
        conn.execute(sa.text("""UPDATE histopathology_reports SET classification_label='Classe A', binary_classification='benigno',
          class_scores=CAST('{"a": 0.75, "b": 0.25}' AS jsonb), binary_scores=CAST('{"benigno": 0.75}' AS jsonb),
          heatmap_features=CAST('{"status":"available"}' AS jsonb), model_snapshot=CAST('{"version":"v2"}' AS jsonb),
          report_generation=CAST('{"provider_effective":"template"}' AS jsonb), correlation_id='corr',
          current_attempt_id=:attempt, attempt_count=1, lease_expires_at=now(), lease_heartbeat_at=now(), next_attempt_at=now()
          WHERE id=:id"""), {"id": report_id, "attempt": attempt_id})
        conn.execute(sa.text("INSERT INTO report_attempts (id, report_id, attempt_number, worker_id, started_at) VALUES (:id, :report, 1, 'worker', now())"), {"id": attempt_id, "report": report_id})
        conn.execute(sa.text("INSERT INTO worker_heartbeats (worker_id, heartbeat_at, is_ready, metadata) VALUES ('worker', now(), true, CAST('{\"hash\":\"abc\"}' AS jsonb))"))
        conn.execute(sa.text("""INSERT INTO inference_results (id, report_id, model_version, classification, confidence, conclusion_attempt_id)
             VALUES (:id, :report, 'v2', 'a', 0.75, :attempt)"""), {"id": other_id, "report": report_id, "attempt": attempt_id})
        row = conn.execute(sa.text("SELECT * FROM histopathology_reports WHERE id=:id"), {"id": report_id}).mappings().one()
        assert row["classification_label"] == "Classe A" and row["binary_classification"] == "benigno"
        assert row["class_scores"]["a"] == 0.75 and row["binary_scores"]["benigno"] == 0.75
        assert row["heatmap_features"]["status"] == "available" and row["model_snapshot"]["version"] == "v2"
        assert row["report_generation"]["provider_effective"] == "template" and row["correlation_id"] == "corr"
        assert conn.execute(sa.text("SELECT metadata FROM worker_heartbeats")).scalar_one()["hash"] == "abc"
        indexes = {i["name"] for i in sa.inspect(conn).get_indexes("histopathology_reports")}
        assert {"idx_report_acquisition", "idx_status", "idx_model_versions_gin"} <= indexes
    with pytest.raises(IntegrityError), engine.begin() as conn:
        conn.execute(sa.text("""INSERT INTO inference_results (id, report_id, model_version, classification, confidence, conclusion_attempt_id)
             VALUES (:id, :report, 'v2', 'a', 0.75, :attempt)"""), {"id": str(uuid.uuid4()), "report": report_id, "attempt": attempt_id})
    with pytest.raises(IntegrityError), engine.begin() as conn:
        conn.execute(sa.text("INSERT INTO report_attempts (id, report_id, attempt_number, worker_id, started_at) VALUES (:id, :report, 1, 'worker', now())"), {"id": str(uuid.uuid4()), "report": report_id})
    migrate(("upgrade", "004"))
    with engine.begin() as conn:
        legacy = conn.execute(sa.text("SELECT publication_state, publication_deadline_at, payload FROM histopathology_reports WHERE id=:id"),
                              {"id": report_id}).mappings().one()
        assert legacy["publication_state"] is None and legacy["publication_deadline_at"] is None
        assert legacy["payload"]["input_image_base64"] == "legacy-image"
        conn.execute(sa.text("UPDATE histopathology_reports SET publication_state='pending', publication_deadline_at=now() WHERE id=:id"),
                     {"id": report_id})
    migrate(("upgrade", "005"))
    with engine.begin() as conn:
        legacy = conn.execute(sa.text("SELECT * FROM histopathology_reports WHERE id=:id"),
                              {"id": report_id}).mappings().one()
        assert all(legacy[name] is None for name in (
            "route", "final_class", "branch_scores", "binary_heatmap_base64",
            "binary_heatmap_features", "bundle_id",
        ))
        conn.execute(sa.text("""UPDATE histopathology_reports SET route='maligno', final_class='DC',
            branch_scores=CAST('{"DC": 1.0}' AS jsonb), binary_heatmap_base64='binary-map',
            binary_heatmap_features=CAST('{"stage":"binary"}' AS jsonb), bundle_id='bundle-v3'
            WHERE id=:id"""), {"id": report_id})
        composite = conn.execute(sa.text("SELECT * FROM histopathology_reports WHERE id=:id"),
                                 {"id": report_id}).mappings().one()
        assert composite["route"] == "maligno" and composite["final_class"] == "DC"
        assert composite["branch_scores"]["DC"] == 1.0 and composite["bundle_id"] == "bundle-v3"
    migrate(("upgrade", "006"))
    uploaded_id = str(uuid.uuid4())
    with engine.begin() as conn:
        legacy = conn.execute(sa.text(
            "SELECT image_id, image_source FROM histopathology_reports WHERE id=:id"
        ), {"id": report_id}).mappings().one()
        assert (legacy["image_id"], legacy["image_source"]) == (7, "remote_image_id")
        assert "web_sessions" in sa.inspect(conn).get_table_names()
        app_user_columns = {item["name"] for item in sa.inspect(conn).get_columns("app_users")}
        assert {"login", "password_hash", "is_demo"} <= app_user_columns
        conn.execute(sa.text("""INSERT INTO histopathology_reports
            (id, owner_id, image_id, image_source, status, payload, model_versions)
            VALUES (:id, 'owner', NULL, 'uploaded_image', 'proc',
                    CAST(:payload AS jsonb), CAST(:versions AS jsonb))"""), {
            "id": uploaded_id,
            "payload": '{"input_image_base64":"bm9ybWFsaXplZA=="}',
            "versions": '{"llm_version":"v2","pre_diagnosis_version":"v3"}',
        })
    with pytest.raises(IntegrityError), engine.begin() as conn:
        conn.execute(sa.text("""INSERT INTO histopathology_reports
            (id, owner_id, image_id, image_source, status, payload, model_versions)
            VALUES (:id, 'owner', 8, 'uploaded_image', 'proc', '{}'::jsonb, '{}'::jsonb)"""),
            {"id": str(uuid.uuid4())})
    migrate(("upgrade", "007"))
    session_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    with engine.begin() as conn:
        columns = {item["name"] for item in sa.inspect(conn).get_columns("histopathology_reports")}
        indexes = {item["name"] for item in sa.inspect(conn).get_indexes("histopathology_reports")}
        foreign_keys = {item["name"] for item in sa.inspect(conn).get_foreign_keys("histopathology_reports")}
        assert "web_session_id" in columns
        assert {"idx_histopathology_reports_web_session", "idx_histopathology_reports_demo_cleanup"} <= indexes
        assert "fk_histopathology_reports_web_session" in foreign_keys
        conn.execute(sa.text("""INSERT INTO app_users
            (id, name, image_base_url, login, password_hash, is_demo, is_active)
            VALUES (:id, 'Demo', 'https://images', 'migration-demo', 'hash', true, true)"""),
            {"id": user_id})
        conn.execute(sa.text("""INSERT INTO web_sessions
            (id, user_id, token_hash, csrf_hash, created_at, last_seen_at,
             idle_expires_at, expires_at)
            VALUES (:id, :user_id, :token_hash, :csrf_hash, now(), now(),
                    now() + interval '30 minutes', now() + interval '8 hours')"""), {
            "id": session_id, "user_id": user_id,
            "token_hash": "a" * 64, "csrf_hash": "b" * 64,
        })
        conn.execute(sa.text(
            "UPDATE histopathology_reports SET web_session_id=:session_id WHERE id=:report_id"
        ), {"session_id": session_id, "report_id": uploaded_id})
        assert conn.execute(sa.text(
            "SELECT web_session_id::text FROM histopathology_reports WHERE id=:id"
        ), {"id": uploaded_id}).scalar_one() == session_id
    migrate(("downgrade", "006"))
    with engine.connect() as conn:
        row = conn.execute(sa.text(
            "SELECT * FROM histopathology_reports WHERE id=:id"
        ), {"id": uploaded_id}).mappings().one()
        assert "web_session_id" not in row
        assert row["payload"]["input_image_base64"] == "bm9ybWFsaXplZA=="
    with pytest.raises(subprocess.CalledProcessError):
        migrate(("downgrade", "005"))
    with engine.begin() as conn:
        conn.execute(sa.text("DELETE FROM histopathology_reports WHERE id=:id"), {"id": uploaded_id})
    migrate(("downgrade", "005"))
    with engine.connect() as conn:
        legacy = conn.execute(sa.text(
            "SELECT image_id FROM histopathology_reports WHERE id=:id"
        ), {"id": report_id}).mappings().one()
        assert legacy["image_id"] == 7
        assert "image_source" not in legacy
        assert "web_sessions" not in sa.inspect(conn).get_table_names()
    migrate(("downgrade", "004"))
    with engine.connect() as conn:
        row = conn.execute(sa.text("SELECT * FROM histopathology_reports WHERE id=:id"), {"id": report_id}).mappings().one()
        assert "route" not in row and row["publication_state"] == "pending"
    migrate(("downgrade", "003"))
    with engine.connect() as conn:
        row = conn.execute(sa.text("SELECT * FROM histopathology_reports WHERE id=:id"), {"id": report_id}).mappings().one()
        assert "publication_state" not in row and row["payload"]["input_image_base64"] == "legacy-image"
    migrate(("downgrade", "002"))
    with engine.connect() as conn:
        row = conn.execute(sa.text("SELECT * FROM histopathology_reports WHERE id=:id"), {"id": report_id}).mappings().one()
        assert row["payload"]["input_image_base64"] == "legacy-image" and row["heatmap_base64"] == "legacy-heatmap"
        assert row["classification"] == "legacy" and row["report"] == "legacy report"
        assert "class_scores" not in row and "attempt_count" not in row
        assert conn.execute(sa.text("SELECT count(*) FROM inference_results WHERE report_id=:id"), {"id": report_id}).scalar_one() == 3
        assert "report_attempts" not in sa.inspect(conn).get_table_names()
    engine.dispose()

