import json
import uuid

from sqlalchemy import create_engine, text

from src.drivers.InterDemoCleanupDriver import InterDemoCleanupDriver
from src.dto.CleanupDemoSessionDriverDTO import CleanupDemoSessionDriverDTO
from src.dto.CleanupDemoSessionResultDriverDTO import CleanupDemoSessionResultDriverDTO


class ImplePostgresDemoCleanupDriver(InterDemoCleanupDriver):
    _TERMINAL_STATUSES = frozenset(
        {"finish", "err_internal", "err_model", "err_timeout", "err_image"}
    )

    def __init__(self, database_url: str) -> None:
        self._engine = create_engine(database_url, pool_pre_ping=True)

    def close(self) -> None:
        self._engine.dispose()

    @staticmethod
    def _resultFromAudit(details) -> CleanupDemoSessionResultDriverDTO:
        data = details if isinstance(details, dict) else json.loads(details or "{}")
        return CleanupDemoSessionResultDriverDTO(
            status="completed",
            deleted_reports=int(data.get("deleted_reports", 0)),
            deferred_reports=0,
            retained_ambiguous_reports=int(data.get("retained_ambiguous_reports", 0)),
            already_completed=True,
        )

    def cleanupDemoSession(
        self, dto: CleanupDemoSessionDriverDTO
    ) -> CleanupDemoSessionResultDriverDTO:
        session_id = str(dto.session_id)
        with self._engine.begin() as connection:
            current = connection.execute(text("""
                SELECT s.id, s.user_id, s.created_at, s.revoked_at,
                       s.idle_expires_at, s.expires_at, u.is_demo
                FROM web_sessions s
                JOIN app_users u ON u.id = s.user_id
                WHERE s.id = :session_id
            """), {"session_id": session_id}).mappings().first()
            if current is None:
                return CleanupDemoSessionResultDriverDTO("not_applicable", 0, 0, 0)

            user_id = str(current["user_id"])
            connection.execute(
                text("SELECT pg_advisory_xact_lock(hashtextextended(:user_id, 0))"),
                {"user_id": user_id},
            )
            winner = connection.execute(text("""
                SELECT s.id, s.created_at, s.revoked_at, s.idle_expires_at,
                       s.expires_at, u.is_demo
                FROM web_sessions s
                JOIN app_users u ON u.id = s.user_id
                WHERE s.id = :session_id AND s.user_id = CAST(:user_id AS uuid)
                  AND s.expires_at > clock_timestamp()
                  AND s.idle_expires_at > clock_timestamp()
                FOR UPDATE OF s, u
            """), {"session_id": session_id, "user_id": user_id}).mappings().first()
            if (winner is None or not bool(winner["is_demo"])
                    or winner["revoked_at"] is not None):
                return CleanupDemoSessionResultDriverDTO("not_applicable", 0, 0, 0)

            still_current = connection.execute(text("""
                SELECT NOT EXISTS (
                    SELECT 1 FROM web_sessions newer
                    WHERE newer.user_id = CAST(:user_id AS uuid)
                      AND newer.id <> CAST(:session_id AS uuid)
                      AND newer.revoked_at IS NULL
                      AND newer.created_at >= :created_at
                )
            """), {
                "user_id": user_id,
                "session_id": session_id,
                "created_at": winner["created_at"],
            }).scalar_one()
            if not still_current:
                return CleanupDemoSessionResultDriverDTO("not_applicable", 0, 0, 0)

            completed = connection.execute(text("""
                SELECT details FROM audit_logs
                WHERE action = 'demo.cleanup.completed'
                  AND target_type = 'web_session' AND target_id = :session_id
                ORDER BY created_at DESC LIMIT 1
            """), {"session_id": session_id}).scalar_one_or_none()
            if completed is not None:
                return self._resultFromAudit(completed)

            rows = connection.execute(text("""
                SELECT report.id, report.status, report.current_attempt_id,
                       report.lease_expires_at
                FROM histopathology_reports report
                JOIN web_sessions previous ON previous.id = report.web_session_id
                WHERE report.owner_id = :user_id
                  AND report.image_source = 'uploaded_image'
                  AND report.web_session_id <> CAST(:session_id AS uuid)
                  AND previous.user_id = CAST(:user_id AS uuid)
                  AND previous.created_at < :created_at
                  AND (
                      previous.revoked_at IS NOT NULL
                      OR previous.expires_at <= clock_timestamp()
                      OR previous.idle_expires_at <= clock_timestamp()
                  )
                FOR UPDATE OF report
            """), {
                "user_id": user_id,
                "session_id": session_id,
                "created_at": winner["created_at"],
            }).mappings().all()

            now = connection.execute(text("SELECT clock_timestamp()")).scalar_one()
            deletable: list[str] = []
            deferred = 0
            for row in rows:
                active_lease = (
                    row["current_attempt_id"] is not None
                    and row["lease_expires_at"] is not None
                    and row["lease_expires_at"] > now
                )
                if active_lease or row["status"] not in self._TERMINAL_STATUSES:
                    deferred += 1
                else:
                    deletable.append(str(row["id"]))

            retained_ambiguous = int(connection.execute(text("""
                SELECT count(*)
                FROM histopathology_reports report
                WHERE report.owner_id = :user_id
                  AND report.image_source = 'uploaded_image'
                  AND report.web_session_id IS NULL
                  AND report.created_at < :created_at
            """), {
                "user_id": user_id,
                "created_at": winner["created_at"],
            }).scalar_one())

            if deletable:
                identifiers = [uuid.UUID(item) for item in deletable]
                connection.execute(
                    text("DELETE FROM inference_results WHERE report_id = ANY(:report_ids)"),
                    {"report_ids": identifiers},
                )
                connection.execute(
                    text("DELETE FROM report_attempts WHERE report_id = ANY(:report_ids)"),
                    {"report_ids": identifiers},
                )
                connection.execute(
                    text("DELETE FROM histopathology_reports WHERE id = ANY(:report_ids)"),
                    {"report_ids": identifiers},
                )

            if deferred:
                return CleanupDemoSessionResultDriverDTO(
                    "deferred", len(deletable), deferred, retained_ambiguous
                )

            details = {
                "deleted_reports": len(deletable),
                "retained_ambiguous_reports": retained_ambiguous,
                "result_code": "completed",
            }
            connection.execute(text("""
                INSERT INTO audit_logs (
                    id, actor_user_id, action, target_type, target_id, details, created_at
                ) VALUES (
                    :id, CAST(:user_id AS uuid), 'demo.cleanup.completed',
                    'web_session', :session_id, CAST(:details AS jsonb), clock_timestamp()
                )
            """), {
                "id": str(uuid.uuid4()),
                "user_id": user_id,
                "session_id": session_id,
                "details": json.dumps(details, separators=(",", ":")),
            })
            return CleanupDemoSessionResultDriverDTO(
                "completed", len(deletable), 0, retained_ambiguous
            )
