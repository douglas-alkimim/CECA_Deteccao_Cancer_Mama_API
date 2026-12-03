import hashlib
import json
import secrets
import uuid
from uuid import UUID

from sqlalchemy import text

from src.drivers.AbstrPostgresReportExecutionDriver import AbstrPostgresReportExecutionDriver
from src.drivers.InterHistopathologyReportDriver import InterHistopathologyReportDriver
from src.dto.FindHistopathologyReportRepositoryDTO import (
    FindHistopathologyReportRepositoryDTO,
)
from src.dto.HistopathologyReportRepositoryResultDTO import (
    HistopathologyReportRepositoryResultDTO,
)
from src.dto.InsertHistopathologyReportRepositoryDTO import (
    InsertHistopathologyReportRepositoryDTO,
)
from src.dto.InsertAuditLogRepositoryDTO import InsertAuditLogRepositoryDTO
from src.dto.InsertInferenceResultRepositoryDTO import (
    InsertInferenceResultRepositoryDTO,
)
from src.dto.AppUserDTO import AppUserDTO
from src.dto.AppTokenDTO import AppTokenDTO
from src.dto.AppTokenIssuedDTO import AppTokenIssuedDTO
from src.dto.AuthTokenLookupDTO import AuthTokenLookupDTO
from src.dto.ModelVersionExistsDriverDTO import ModelVersionExistsDriverDTO
from src.dto.UpdateHistopathologyReportErrorRepositoryDTO import (
    UpdateHistopathologyReportErrorRepositoryDTO,
)
from src.dto.UpdateHistopathologyReportResultRepositoryDTO import (
    UpdateHistopathologyReportResultRepositoryDTO,
)
from src.dto.UpdateHistopathologyReportStatusRepositoryDTO import (
    UpdateHistopathologyReportStatusRepositoryDTO,
)


class ImplePostgresHistopathologyReportDriver(
    AbstrPostgresReportExecutionDriver, InterHistopathologyReportDriver
):
    def __init__(self, database_url: str, token_pepper: str = "") -> None:
        super().__init__(database_url)
        self._token_pepper = token_pepper

    def _hashToken(self, raw_token: str) -> str:
        data = f"{self._token_pepper}:{raw_token}".encode("utf-8")
        return hashlib.sha256(data).hexdigest()

    def _healthQuery(self) -> None:
        with self._engine.connect() as conn:
            conn.execute(text("SELECT 1"))

    def insertReport(self, dto: InsertHistopathologyReportRepositoryDTO) -> None:
        with self._engine.begin() as conn:
            inserted = conn.execute(
                text(
                    """
                    INSERT INTO histopathology_reports (
                        id, owner_id, image_id, image_source, status, payload, patient_context,
                        model_versions, format, model_snapshot, correlation_id, publication_state,
                        publication_deadline_at, web_session_id, created_at, updated_at
                    ) SELECT
                        :id, :owner_id, :image_id, :image_source, :status,
                        CAST(:payload AS jsonb), CAST(:patient_context AS jsonb),
                        CAST(:model_versions AS jsonb), :format, CAST(:snapshot AS jsonb),
                        :correlation_id, 'pending', clock_timestamp() + interval '300 seconds',
                        :web_session_id, NOW(), NOW()
                    WHERE :web_session_id IS NULL OR EXISTS (
                        SELECT 1 FROM web_sessions
                        WHERE id = CAST(:web_session_id AS uuid)
                          AND user_id::text = :owner_id
                          AND revoked_at IS NULL
                          AND expires_at > clock_timestamp()
                          AND idle_expires_at > clock_timestamp()
                    )
                    """
                ),
                {
                    "id": str(dto.id),
                    "owner_id": dto.owner_id,
                    "image_id": dto.image_id,
                    "image_source": dto.image_source,
                    "status": dto.status,
                    "payload": self._serializeJson(dto.payload),
                    "patient_context": self._serializeJson(dto.patient_context),
                    "model_versions": self._serializeJson(dto.model_versions),
                    "format": dto.format,
                    "snapshot": json.dumps(dto.model_snapshot, allow_nan=False) if dto.model_snapshot is not None else None,
                    "correlation_id": dto.correlation_id,
                    "web_session_id": dto.web_session_id,
                },
            )
            if inserted.rowcount != 1:
                raise ValueError("invalid_web_session_association")
            conn.execute(
                text("""INSERT INTO audit_logs
                    (id, actor_user_id, action, target_type, target_id, details, created_at)
                    VALUES (:audit_id, :actor, 'report.create', 'report', :target,
                            CAST(:details AS jsonb), NOW())"""),
                {"audit_id": str(uuid.uuid4()), "actor": dto.owner_id, "target": str(dto.id),
                 "details": json.dumps(self._auditContext(dto.correlation_id, dto.model_versions, dto.model_snapshot))},
            )

    def confirmReportPublication(self, laudo_id: UUID) -> bool:
        with self._engine.begin() as conn:
            row, now = self._lockReport(conn, laudo_id)
            if (row is None or row["publication_state"] != "pending" or row["status"] != "proc"
                    or row["attempt_count"] != 0 or row["current_attempt_id"] is not None
                    or row["publication_deadline_at"] is None or row["publication_deadline_at"] <= now):
                return False
            conn.execute(text("UPDATE histopathology_reports SET publication_state='confirmed', updated_at=:now WHERE id=:id"),
                         {"id": str(laudo_id), "now": now})
            return True

    def failReportPublication(self, laudo_id: UUID) -> bool:
        with self._engine.begin() as conn:
            row, now = self._lockReport(conn, laudo_id)
            if (row is None or row["publication_state"] != "pending" or row["status"] != "proc"
                    or row["attempt_count"] != 0 or row["current_attempt_id"] is not None):
                return False
            conn.execute(text("UPDATE histopathology_reports SET publication_state='failed' WHERE id=:id"),
                         {"id": str(laudo_id)})
            self._terminalError(conn, row, now, "err_internal", "queue_publish_failed")
            return True

    def findReport(
        self, dto: FindHistopathologyReportRepositoryDTO
    ) -> HistopathologyReportRepositoryResultDTO | None:
        with self._engine.connect() as conn:
            row = conn.execute(
                text("SELECT * FROM histopathology_reports WHERE id = :id"),
                {"id": str(dto.laudo_id)},
            ).mappings().first()
        if row is None:
            return None
        return HistopathologyReportRepositoryResultDTO(
            id=UUID(str(row["id"])),
            owner_id=row["owner_id"],
            image_id=int(row["image_id"]) if row["image_id"] is not None else None,
            status=row["status"],
            classification=row["classification"],
            confidence=row["confidence"],
            report=row["report"],
            heatmap_base64=row["heatmap_base64"],
            payload=row["payload"] if isinstance(row["payload"], dict) else json.loads(row["payload"] or "{}"),
            patient_context=row["patient_context"],
            model_versions=row["model_versions"] if isinstance(row["model_versions"], dict) else json.loads(row["model_versions"] or "{}"),
            format=row["format"],
            error_code=row["error_code"],
            error_message=row["error_message"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            finished_at=row["finished_at"],
            classification_label=row["classification_label"],
            binary_classification=row["binary_classification"],
            class_scores=row["class_scores"],
            binary_scores=row["binary_scores"],
            heatmap_features=row["heatmap_features"],
            model_snapshot=row["model_snapshot"],
            report_generation=row["report_generation"],
            correlation_id=row["correlation_id"],
            attempt_id=UUID(str(row["current_attempt_id"])) if row["current_attempt_id"] else None,
            attempt_count=row["attempt_count"],
            lease_expires_at=row["lease_expires_at"],
            heartbeat_at=row["lease_heartbeat_at"],
            next_retry_at=row["next_attempt_at"],
            route=row.get("route"),
            final_class=row.get("final_class"),
            branch_scores=row.get("branch_scores"),
            binary_heatmap_base64=row.get("binary_heatmap_base64"),
            binary_heatmap_features=row.get("binary_heatmap_features"),
            bundle_id=row.get("bundle_id"),
            image_source=row.get("image_source") or "remote_image_id",
        )

    def updateStatus(self, dto: UpdateHistopathologyReportStatusRepositoryDTO) -> None:
        if dto.attempt_id is not None:
            self.updateAttemptStatus(dto)
            return
        with self._engine.begin() as conn:
            conn.execute(
                text(
                    """
                    UPDATE histopathology_reports
                    SET status = :status, updated_at = NOW()
                    WHERE id = :id AND attempt_count = 0 AND current_attempt_id IS NULL
                      AND publication_state IS DISTINCT FROM 'pending'
                      AND status NOT IN ('finish', 'err_internal', 'err_model', 'err_timeout', 'err_image')
                    """
                ),
                {"id": str(dto.laudo_id), "status": dto.status},
            )

    def updateResult(self, dto: UpdateHistopathologyReportResultRepositoryDTO) -> None:
        if dto.attempt_id is not None:
            raise ValueError("Attempt results require atomic completeReport")
        payload_patch = {}
        if dto.input_image_base64:
            payload_patch["input_image_base64"] = dto.input_image_base64
        with self._engine.begin() as conn:
            conn.execute(
                text(
                    """
                    UPDATE histopathology_reports
                    SET status = :status,
                        classification = :classification,
                        confidence = :confidence,
                        heatmap_base64 = :heatmap_base64,
                        payload = COALESCE(payload, '{}'::jsonb) || CAST(:payload_patch AS jsonb),
                        report = :report,
                        updated_at = NOW(),
                        finished_at = NOW()
                    WHERE id = :id AND attempt_count = 0 AND current_attempt_id IS NULL
                      AND publication_state IS DISTINCT FROM 'pending'
                      AND status NOT IN ('finish', 'err_internal', 'err_model', 'err_timeout', 'err_image')
                    """
                ),
                {
                    "id": str(dto.laudo_id),
                    "status": dto.status,
                    "classification": dto.classification,
                    "confidence": dto.confidence,
                    "heatmap_base64": dto.heatmap_base64,
                    "payload_patch": self._serializeJson(payload_patch),
                    "report": dto.report,
                },
            )

    def updateError(self, dto: UpdateHistopathologyReportErrorRepositoryDTO) -> None:
        if dto.attempt_id is not None:
            self.failReport(dto)
            return
        with self._engine.begin() as conn:
            conn.execute(
                text(
                    """
                    UPDATE histopathology_reports
                    SET status = :status,
                        error_code = :error_code,
                        error_message = :error_message,
                        updated_at = NOW(),
                        finished_at = NOW()
                    WHERE id = :id AND attempt_count = 0 AND current_attempt_id IS NULL
                      AND publication_state IS DISTINCT FROM 'pending'
                      AND status NOT IN ('finish', 'err_internal', 'err_model', 'err_timeout', 'err_image')
                    """
                ),
                {
                    "id": str(dto.laudo_id),
                    "status": dto.status,
                    "error_code": dto.error_code,
                    "error_message": dto.error_message,
                },
            )

    def insertInferenceResult(self, dto: InsertInferenceResultRepositoryDTO) -> None:
        if dto.attempt_id is not None:
            raise ValueError("Attempt results require atomic completeReport")
        with self._engine.begin() as conn:
            # Serialize even the compatibility path against a new acquisition.
            # An unlocked INSERT ... SELECT could observe attempt_count=0 and
            # append a legacy result after another transaction claims the row.
            row, _ = self._lockReport(conn, dto.report_id)
            if (row is None or row["attempt_count"] != 0 or row["current_attempt_id"] is not None
                    or row["publication_state"] == "pending"):
                return
            conn.execute(
                text(
                    """
                    INSERT INTO inference_results (
                        id, report_id, model_version, classification, confidence,
                        metadata, inference_duration_ms, created_at
                    ) VALUES (
                        :id, :report_id, :model_version, :classification, :confidence,
                        CAST(:metadata AS jsonb), :duration_ms, NOW()
                    )
                    """
                ),
                {
                    "id": str(dto.id),
                    "report_id": str(dto.report_id),
                    "model_version": dto.model_version,
                    "classification": dto.classification,
                    "confidence": dto.confidence,
                    "metadata": self._serializeJson(dto.metadata),
                    "duration_ms": dto.inference_duration_ms,
                },
            )

    def modelVersionExists(self, dto: ModelVersionExistsDriverDTO) -> bool:
        with self._engine.connect() as conn:
            row = conn.execute(
                text(
                    """
                    SELECT 1 FROM model_versions
                    WHERE version = :version AND type = :type AND is_active = true
                    LIMIT 1
                    """
                ),
                {"version": dto.version, "type": dto.type},
            ).first()
        return row is not None

    def imageExists(self, image_id: int) -> bool:
        return image_id > 0

    def createAppUser(self, name: str, image_base_url: str) -> AppUserDTO:
        user_id = str(uuid.uuid4())
        with self._engine.begin() as conn:
            conn.execute(
                text(
                    """
                    INSERT INTO app_users (id, name, image_base_url, is_active, created_at)
                    VALUES (:id, :name, :image_base_url, true, NOW())
                    """
                ),
                {
                    "id": user_id,
                    "name": name,
                    "image_base_url": image_base_url,
                },
            )
        return AppUserDTO(
            id=user_id,
            name=name,
            image_base_url=image_base_url,
            is_active=True,
        )

    def deleteAppUser(self, user_id: str) -> None:
        with self._engine.begin() as conn:
            conn.execute(
                text(
                    """
                    UPDATE app_users SET is_active = false
                    WHERE id = :id
                    """
                ),
                {"id": user_id},
            )
            conn.execute(
                text("""
                    UPDATE web_sessions
                    SET revoked_at = COALESCE(revoked_at, NOW())
                    WHERE user_id = :id
                """),
                {"id": user_id},
            )
            conn.execute(
                text(
                    """
                    UPDATE app_tokens
                    SET is_active = false, revoked_at = NOW()
                    WHERE user_id = :id AND is_active = true
                    """
                ),
                {"id": user_id},
            )

    def listAppUsers(self) -> list[AppUserDTO]:
        with self._engine.connect() as conn:
            rows = conn.execute(
                text(
                    """
                    SELECT id, name, image_base_url, is_active
                    FROM app_users
                    ORDER BY created_at DESC
                    """
                )
            ).mappings().all()
        return [
            AppUserDTO(
                id=str(row["id"]),
                name=row["name"],
                image_base_url=row["image_base_url"],
                is_active=bool(row["is_active"]),
            )
            for row in rows
        ]

    def createAppToken(self, user_id: str, label: str | None) -> AppTokenIssuedDTO:
        token_id = str(uuid.uuid4())
        raw_token = secrets.token_urlsafe(32)
        token_hash = self._hashToken(raw_token)
        with self._engine.begin() as conn:
            user_exists = conn.execute(
                text(
                    """
                    SELECT 1 FROM app_users
                    WHERE id = :id AND is_active = true
                    LIMIT 1
                    """
                ),
                {"id": user_id},
            ).first()
            if user_exists is None:
                raise ValueError("user_not_found")
            conn.execute(
                text(
                    """
                    INSERT INTO app_tokens (
                        id, user_id, token_hash, label, is_active, created_at
                    ) VALUES (
                        :id, :user_id, :token_hash, :label, true, NOW()
                    )
                    """
                ),
                {
                    "id": token_id,
                    "user_id": user_id,
                    "token_hash": token_hash,
                    "label": label,
                },
            )
        return AppTokenIssuedDTO(
            id=token_id,
            user_id=user_id,
            token=raw_token,
            label=label,
        )

    def revokeAppToken(self, token_id: str) -> None:
        with self._engine.begin() as conn:
            conn.execute(
                text(
                    """
                    UPDATE app_tokens
                    SET is_active = false, revoked_at = NOW()
                    WHERE id = :id
                    """
                ),
                {"id": token_id},
            )

    def listAppTokens(self, user_id: str | None = None) -> list[AppTokenDTO]:
        sql = """
            SELECT id, user_id, label, is_active
            FROM app_tokens
        """
        params: dict = {}
        if user_id:
            sql += " WHERE user_id = :user_id"
            params["user_id"] = user_id
        sql += " ORDER BY created_at DESC"
        with self._engine.connect() as conn:
            rows = conn.execute(text(sql), params).mappings().all()
        return [
            AppTokenDTO(
                id=str(row["id"]),
                user_id=str(row["user_id"]),
                label=row["label"],
                is_active=bool(row["is_active"]),
            )
            for row in rows
        ]

    def findUserByToken(self, raw_token: str) -> AuthTokenLookupDTO | None:
        token_hash = self._hashToken(raw_token)
        with self._engine.connect() as conn:
            row = conn.execute(
                text(
                    """
                    SELECT u.id AS user_id, u.name AS user_name, u.is_active AS is_active
                    FROM app_tokens t
                    JOIN app_users u ON u.id = t.user_id
                    WHERE t.token_hash = :token_hash
                      AND t.is_active = true
                      AND u.is_active = true
                    LIMIT 1
                    """
                ),
                {"token_hash": token_hash},
            ).mappings().first()
        if row is None:
            return None
        return AuthTokenLookupDTO(
            user_id=str(row["user_id"]),
            user_name=row["user_name"],
            is_active=bool(row["is_active"]),
        )

    def resolveUserImageBaseUrl(self, user_id: str) -> str | None:
        with self._engine.connect() as conn:
            row = conn.execute(
                text(
                    """
                    SELECT image_base_url
                    FROM app_users
                    WHERE id = :id AND is_active = true
                    LIMIT 1
                    """
                ),
                {"id": user_id},
            ).first()
        if row is None:
            return None
        return str(row[0])

    def insertAuditLog(self, dto: InsertAuditLogRepositoryDTO) -> None:
        with self._engine.begin() as conn:
            conn.execute(
                text(
                    """
                    INSERT INTO audit_logs (
                        id, actor_user_id, action, target_type, target_id, details, created_at
                    ) VALUES (
                        :id, :actor_user_id, :action, :target_type, :target_id,
                        CAST(:details AS jsonb), NOW()
                    )
                    """
                ),
                {
                    "id": str(uuid.uuid4()),
                    "actor_user_id": dto.actor_user_id,
                    "action": dto.action,
                    "target_type": dto.target_type,
                    "target_id": dto.target_id,
                    "details": self._serializeJson(dto.details),
                },
            )
