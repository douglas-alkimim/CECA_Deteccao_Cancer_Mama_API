"""Short, row-serialized PostgreSQL transactions for report execution.

The row lock is taken before reading clock_timestamp(): a caller waiting on
another transaction must not authorize itself with transaction-start time.
No external work belongs inside these transactions.
"""
import json
import math
import re
from datetime import timedelta
from uuid import UUID, uuid4

from sqlalchemy import text

from src.drivers.AbstrPostgresDriver import AbstrPostgresDriver
from src.drivers.InterReportExecutionDriver import InterReportExecutionDriver
from src.drivers.RegistrySnapshot import RegistrySnapshot
from src.dto.AcquireReportExecutionRepositoryDTO import AcquireReportExecutionRepositoryDTO
from src.dto.AcquireReportExecutionResultDriverDTO import AcquireReportExecutionResultDriverDTO
from src.dto.CompleteReportExecutionRepositoryDTO import CompleteReportExecutionRepositoryDTO
from src.dto.RenewReportExecutionLeaseRepositoryDTO import RenewReportExecutionLeaseRepositoryDTO
from src.dto.ReportExecutionLeaseDriverDTO import ReportExecutionLeaseDriverDTO
from src.dto.RetryReportExecutionRepositoryDTO import RetryReportExecutionRepositoryDTO
from src.dto.UpdateHistopathologyReportErrorRepositoryDTO import UpdateHistopathologyReportErrorRepositoryDTO
from src.dto.UpdateHistopathologyReportStatusRepositoryDTO import UpdateHistopathologyReportStatusRepositoryDTO


class AbstrPostgresReportExecutionDriver(AbstrPostgresDriver, InterReportExecutionDriver):
    _TERMINAL = frozenset({"finish", "err_internal", "err_model", "err_timeout", "err_image"})
    _STAGES = ("proc", "running_inference", "generating_heatmap", "generating_report", "persisting_results")
    _ERROR_STATUS = {
        "timeout": "err_timeout", "inference_timeout": "err_timeout",
        "worker_timeout": "err_timeout", "image_source_timeout": "err_timeout",
        "image_not_found": "err_image", "invalid_image": "err_image", "image_invalid": "err_image",
        "model_snapshot_mismatch": "err_model", "textual_config_snapshot_mismatch": "err_model",
        "invalid_model_version": "err_model", "model_unavailable": "err_model",
        "invalid_model": "err_model",
    }
    _ERROR_MESSAGE = {
        "err_timeout": "O processamento excedeu o tempo permitido.",
        "err_image": "A imagem não está disponível ou é inválida.",
        "err_model": "A configuração solicitada não está disponível ou é incompatível.",
        "err_internal": "Não foi possível concluir o processamento.",
    }

    def _lockReport(self, conn, report_id):
        row = conn.execute(text("SELECT * FROM histopathology_reports WHERE id=:id FOR UPDATE"),
                           {"id": str(report_id)}).mappings().first()
        checked_at = conn.execute(text("SELECT clock_timestamp()")).scalar_one()
        return row, checked_at

    def _ownsAttempt(self, row, attempt_id, checked_at) -> bool:
        return bool(row is not None and attempt_id is not None
                    and row["status"] not in self._TERMINAL
                    and str(row["current_attempt_id"]) == str(attempt_id)
                    and row["lease_expires_at"] is not None
                    and row["lease_expires_at"] > checked_at)

    def _safeCode(self, code: str | None) -> str:
        return code if isinstance(code, str) and re.fullmatch(r"[a-z][a-z0-9_]{0,127}", code) else "processing_failed"

    @staticmethod
    def _auditUuid(value):
        try:
            value = str(value)
            return value if str(UUID(value)) == value else None
        except (ValueError, TypeError, AttributeError):
            return None

    @classmethod
    def _auditContext(cls, correlation_id, versions, snapshot):
        result = {}
        correlation = cls._auditUuid(correlation_id)
        if correlation:
            result["correlation_id"] = correlation
        if isinstance(versions, dict):
            for key in ("pre_diagnosis_version", "llm_version"):
                value = versions.get(key)
                try:
                    RegistrySnapshot.version(value)
                    RegistrySnapshot._safeData(value)
                    result[key] = value
                except ValueError:
                    pass
        if isinstance(snapshot, dict):
            textual = snapshot.get("textual_config")
            hashes = {key: snapshot.get(key) for key in
                      ("model_config_hash", "model_effective_config_hash", "checkpoint_hash")}
            if isinstance(textual, dict):
                hashes.update({key: textual.get(key) for key in ("prompt_hash", "config_hash")})
            for key, value in hashes.items():
                try:
                    result[key] = RegistrySnapshot.sha256(value)
                except ValueError:
                    pass
        return result

    def _executionAudit(self, conn, row, action, checked_at, **details) -> None:
        # Only coordination data assembled here; never error_message, DTO/payload,
        # patient_context, worker-supplied arbitrary metadata or medical results.
        details = {"attempt_count": row["attempt_count"], **details}
        details.update(self._auditContext(row.get("correlation_id"), row.get("model_versions"), row.get("model_snapshot")))
        if row["current_attempt_id"] is not None:
            details["attempt_id"] = str(row["current_attempt_id"])
            worker = conn.execute(text("SELECT worker_id FROM report_attempts WHERE id=:attempt AND report_id=:report"),
                                  {"attempt": str(row["current_attempt_id"]), "report": str(row["id"])}).scalar_one_or_none()
            worker = self._auditUuid(worker)
            if worker:
                details["worker_id"] = worker
        conn.execute(text("""INSERT INTO audit_logs
            (id, actor_user_id, action, target_type, target_id, details, created_at)
            VALUES (:id, NULL, :action, 'histopathology_report', :target,
                    CAST(:details AS jsonb), :now)"""),
            {"id": str(uuid4()), "action": action, "target": str(row["id"]),
             "details": json.dumps(details, allow_nan=False), "now": checked_at})

    def _finishAttempt(self, conn, row, checked_at, outcome, error_code=None, next_at=None) -> None:
        if row["current_attempt_id"] is not None:
            conn.execute(text("""UPDATE report_attempts SET finished_at=:now,
                outcome=:outcome, error_code=:code, next_attempt_at=:next_at
                WHERE id=:attempt AND report_id=:id AND finished_at IS NULL"""),
                {"now": checked_at, "outcome": outcome, "code": error_code, "next_at": next_at,
                 "attempt": str(row["current_attempt_id"]), "id": str(row["id"])})

    def _terminalError(self, conn, row, checked_at, status, code) -> None:
        conn.execute(text("""UPDATE histopathology_reports SET status=:status,
            error_code=:code, error_message=:message, finished_at=:now, updated_at=:now,
            current_attempt_id=NULL, lease_expires_at=NULL, lease_heartbeat_at=NULL,
            next_attempt_at=NULL WHERE id=:id"""),
            {"id": str(row["id"]), "status": status, "code": code,
             "message": self._ERROR_MESSAGE[status], "now": checked_at})
        self._executionAudit(conn, row, "laudo.failed", checked_at,
                             previous_status=row["status"], status=status, error_code=code)

    def acquireReport(self, dto: AcquireReportExecutionRepositoryDTO) -> AcquireReportExecutionResultDriverDTO:
        if len(dto.worker_id) > 128:
            raise ValueError("Worker identifier exceeds persistence limit")
        with self._engine.begin() as conn:
            row, now = self._lockReport(conn, dto.laudo_id)
            result = {"laudo_id": dto.laudo_id, "checked_at": now}
            if row is None:
                return AcquireReportExecutionResultDriverDTO(**result, status="not_found")
            if row["status"] in self._TERMINAL:
                code = None if row["status"] == "finish" or row["error_code"] is None else self._safeCode(row["error_code"])
                return AcquireReportExecutionResultDriverDTO(**result, status="terminal",
                    terminal_status=row["status"], error_code=code)
            if row["publication_state"] == "pending":
                deadline = row["publication_deadline_at"]
                if deadline is None or deadline <= now:
                    conn.execute(text("UPDATE histopathology_reports SET publication_state='failed' WHERE id=:id"),
                                 {"id": str(dto.laudo_id)})
                    self._terminalError(conn, row, now, "err_internal", "queue_publish_failed")
                    return AcquireReportExecutionResultDriverDTO(**result, status="terminal",
                        terminal_status="err_internal", error_code="queue_publish_failed")
                return AcquireReportExecutionResultDriverDTO(**result, status="waiting_retry",
                    next_check_at=min(deadline, now + timedelta(seconds=1)))
            if row["lease_expires_at"] is not None and row["lease_expires_at"] > now:
                self._executionAudit(conn, row, "worker.duplicate", now, status="active")
                return AcquireReportExecutionResultDriverDTO(**result, status="active",
                    next_check_at=row["lease_expires_at"])
            if row["attempt_count"] >= dto.max_attempts:
                cause = conn.execute(text("""SELECT error_code FROM report_attempts
                    WHERE report_id=:id AND error_code IS NOT NULL
                    ORDER BY attempt_number DESC LIMIT 1"""), {"id": str(dto.laudo_id)}).scalar_one_or_none()
                code = self._safeCode(cause) if cause else "attempts_exhausted"
                status = self._ERROR_STATUS.get(code, "err_internal")
                self._finishAttempt(conn, row, now, "attempts_exhausted", code)
                self._executionAudit(conn, row, "worker.attempts_exhausted", now, error_code=code)
                self._terminalError(conn, row, now, status, code)
                return AcquireReportExecutionResultDriverDTO(**result, status="attempts_exhausted",
                    terminal_status=status, error_code=code)
            if row["next_attempt_at"] is not None and row["next_attempt_at"] > now:
                return AcquireReportExecutionResultDriverDTO(**result, status="waiting_retry",
                    next_check_at=row["next_attempt_at"])
            recovered = row["current_attempt_id"] is not None
            if recovered:
                self._finishAttempt(conn, row, now, "lease_expired", "lease_expired")
                self._executionAudit(conn, row, "worker.lease_recovered", now, error_code="lease_expired")
            attempt = uuid4()
            count = row["attempt_count"] + 1
            expires = now + timedelta(seconds=dto.lease_seconds)
            conn.execute(text("""INSERT INTO report_attempts
                (id, report_id, attempt_number, worker_id, started_at)
                VALUES (:attempt, :id, :count, :worker, :now)"""),
                {"attempt": str(attempt), "id": str(dto.laudo_id), "count": count,
                 "worker": dto.worker_id, "now": now})
            conn.execute(text("""UPDATE histopathology_reports SET status='proc',
                current_attempt_id=:attempt, attempt_count=:count, lease_expires_at=:expires,
                lease_heartbeat_at=:now, next_attempt_at=NULL, updated_at=:now,
                finished_at=NULL, error_code=NULL, error_message=NULL WHERE id=:id"""),
                {"attempt": str(attempt), "id": str(dto.laudo_id), "count": count,
                 "expires": expires, "now": now})
            claimed = dict(row, current_attempt_id=attempt, attempt_count=count)
            self._executionAudit(conn, claimed, "laudo.processing_started", now,
                                 previous_status=row["status"], status="proc")
            return AcquireReportExecutionResultDriverDTO(**result, status="acquired",
                lease=ReportExecutionLeaseDriverDTO(dto.laudo_id, attempt, count, expires, dto.worker_id),
                lease_recovered=recovered)

    def renewReportLease(self, dto: RenewReportExecutionLeaseRepositoryDTO) -> bool:
        with self._engine.begin() as conn:
            row, now = self._lockReport(conn, dto.laudo_id)
            if not self._ownsAttempt(row, dto.attempt_id, now):
                return False
            conn.execute(text("""UPDATE histopathology_reports SET
                lease_expires_at=GREATEST(lease_expires_at, :expires), lease_heartbeat_at=:now,
                updated_at=:now WHERE id=:id"""),
                {"expires": now + timedelta(seconds=dto.lease_seconds), "now": now, "id": str(dto.laudo_id)})
            return True

    def updateAttemptStatus(self, dto: UpdateHistopathologyReportStatusRepositoryDTO) -> bool:
        if dto.status not in self._STAGES[1:]:
            raise ValueError("Execution stage must be an intermediate processing stage")
        with self._engine.begin() as conn:
            row, now = self._lockReport(conn, dto.laudo_id)
            if not self._ownsAttempt(row, dto.attempt_id, now):
                return False
            if row["status"] == dto.status:
                return True
            if row["status"] not in self._STAGES or self._STAGES.index(dto.status) != self._STAGES.index(row["status"]) + 1:
                return False
            conn.execute(text("UPDATE histopathology_reports SET status=:status, updated_at=:now WHERE id=:id"),
                         {"status": dto.status, "now": now, "id": str(dto.laudo_id)})
            self._executionAudit(conn, row, "laudo.stage_changed", now,
                                 previous_status=row["status"], status=dto.status)
            return True

    def retryReport(self, dto: RetryReportExecutionRepositoryDTO) -> bool:
        with self._engine.begin() as conn:
            row, now = self._lockReport(conn, dto.laudo_id)
            if not self._ownsAttempt(row, dto.attempt_id, now):
                return False
            code = self._safeCode(dto.error_code)
            next_at = now + timedelta(seconds=dto.retry_delay_seconds)
            self._finishAttempt(conn, row, now, "retry", code, next_at)
            conn.execute(text("""UPDATE histopathology_reports SET status='proc',
                current_attempt_id=NULL, lease_expires_at=NULL, lease_heartbeat_at=NULL,
                next_attempt_at=:next_at, updated_at=:now, finished_at=NULL,
                error_code=NULL, error_message=NULL WHERE id=:id"""),
                {"next_at": next_at, "now": now, "id": str(dto.laudo_id)})
            self._executionAudit(conn, row, "worker.retry", now, error_code=code,
                                 previous_status=row["status"], status="proc", next_attempt_at=next_at.isoformat())
            return True

    def failReport(self, dto: UpdateHistopathologyReportErrorRepositoryDTO) -> bool:
        if dto.status not in self._TERMINAL - {"finish"}:
            raise ValueError("Failure requires an official terminal error status")
        with self._engine.begin() as conn:
            row, now = self._lockReport(conn, dto.laudo_id)
            if not self._ownsAttempt(row, dto.attempt_id, now):
                return False
            code = self._safeCode(dto.error_code)
            self._finishAttempt(conn, row, now, dto.status, code)
            self._terminalError(conn, row, now, dto.status, code)
            return True

    def completeReport(self, dto: CompleteReportExecutionRepositoryDTO) -> bool:
        result, inference = dto.result, dto.inference
        if result.status != "finish":
            raise ValueError("Completion requires finish status")
        if (result.classification != inference.classification or result.confidence != inference.confidence
                or not math.isfinite(result.confidence) or not 0 <= result.confidence <= 1):
            raise ValueError("Completion records require consistent finite classification scores")
        # SQL NULL preserves unknown legacy values; never turn missing data into {}.
        fields = ("classification_label", "binary_classification", "class_scores", "binary_scores",
                  "heatmap_features", "report_generation", "route", "final_class", "branch_scores",
                  "binary_heatmap_base64", "binary_heatmap_features", "bundle_id")
        json_fields = {"class_scores", "binary_scores", "heatmap_features", "report_generation",
                       "branch_scores", "binary_heatmap_features"}
        params = {field: getattr(result, field) for field in fields}
        for field in json_fields:
            if params[field] is not None:
                params[field] = json.dumps(params[field], allow_nan=False)
        patch = {} if result.input_image_base64 is None else {"input_image_base64": result.input_image_base64}
        params.update(id=str(result.laudo_id), classification=result.classification, confidence=result.confidence,
                      heatmap=result.heatmap_base64, report=result.report,
                      patch=json.dumps(patch, allow_nan=False))
        metadata = json.dumps(inference.metadata, allow_nan=False)
        with self._engine.begin() as conn:
            row, now = self._lockReport(conn, result.laudo_id)
            if not self._ownsAttempt(row, dto.attempt_id, now) or row["status"] != "persisting_results":
                return False
            if result.model_snapshot is not None and result.model_snapshot != row["model_snapshot"]:
                raise ValueError("model_snapshot_mismatch")
            params["now"] = now
            conn.execute(text("""UPDATE histopathology_reports SET status='finish',
                classification=:classification, confidence=:confidence, classification_label=:classification_label,
                binary_classification=:binary_classification, class_scores=CAST(:class_scores AS jsonb),
                binary_scores=CAST(:binary_scores AS jsonb), heatmap_features=CAST(:heatmap_features AS jsonb),
                report_generation=CAST(:report_generation AS jsonb), heatmap_base64=:heatmap, report=:report,
                route=:route, final_class=:final_class, branch_scores=CAST(:branch_scores AS jsonb),
                binary_heatmap_base64=:binary_heatmap_base64,
                binary_heatmap_features=CAST(:binary_heatmap_features AS jsonb), bundle_id=:bundle_id,
                payload=COALESCE(payload, '{}'::jsonb) || CAST(:patch AS jsonb),
                error_code=NULL, error_message=NULL, updated_at=:now, finished_at=:now,
                current_attempt_id=NULL, lease_expires_at=NULL, lease_heartbeat_at=NULL,
                next_attempt_at=NULL WHERE id=:id"""), params)
            conn.execute(text("""INSERT INTO inference_results
                (id, report_id, model_version, classification, confidence, metadata,
                 inference_duration_ms, conclusion_attempt_id, created_at)
                VALUES (:id, :report_id, :version, :classification, :confidence,
                        CAST(:metadata AS jsonb), :duration, :attempt, :now)"""),
                {"id": str(inference.id), "report_id": str(inference.report_id), "version": inference.model_version,
                 "classification": inference.classification, "confidence": inference.confidence,
                 "metadata": metadata, "duration": inference.inference_duration_ms,
                 "attempt": str(dto.attempt_id), "now": now})
            self._finishAttempt(conn, row, now, "finish")
            self._executionAudit(conn, row, "laudo.finished", now, previous_status=row["status"], status="finish")
            return True
