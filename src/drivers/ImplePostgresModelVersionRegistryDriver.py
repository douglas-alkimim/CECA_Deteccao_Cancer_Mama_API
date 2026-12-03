"""Shared active registry, with per-version availability measured by PostgreSQL.

Call registerModelVersion for every loaded binding, then heartbeatModelVersion
for each binding only after the full worker bootstrap succeeds. A heartbeat
renews ONLY that version, even when a worker hosts several models/profiles.
Use a unique worker_id for each process incarnation. is_active=False on a
heartbeat withdraws that binding without deactivating the global registration.

findModelVersion returns registry metadata even without a live worker. Readiness
requires a non-null heartbeat_at/worker_id, not merely is_active. TTL defaults to
60 seconds, is configurable, and deployments must use the same TTL throughout.
Changing configuration under the same version requires withdrawal/expiry of all
conflicting live bindings. Accepted report snapshots are never touched here.
"""
import hashlib
import math
import uuid

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError

from src.drivers.InterModelVersionRegistryDriver import InterModelVersionRegistryDriver
from src.drivers.RegistrySnapshot import RegistrySnapshot
from src.dto.ModelVersionExistsDriverDTO import ModelVersionExistsDriverDTO
from src.dto.ModelVersionRegistrationDriverDTO import ModelVersionRegistrationDriverDTO


class ImplePostgresModelVersionRegistryDriver(InterModelVersionRegistryDriver):
    def __init__(self, database_url: str, *, heartbeat_ttl_seconds: float = 60) -> None:
        if (type(heartbeat_ttl_seconds) not in {int, float} or not math.isfinite(heartbeat_ttl_seconds)
                or heartbeat_ttl_seconds <= 0):
            raise ValueError("registry_configuration_invalid")
        try:
            if make_url(database_url).get_backend_name() != "postgresql":
                raise ValueError("registry_configuration_invalid")
            self._engine = create_engine(database_url, pool_pre_ping=True, echo=False, hide_parameters=True)
        except (ValueError, TypeError, SQLAlchemyError):
            raise ValueError("registry_configuration_invalid") from None
        self._ttl = float(heartbeat_ttl_seconds)

    def close(self) -> None:
        self._engine.dispose()

    @staticmethod
    def _identity(version: str, kind: str) -> tuple[str, int]:
        RegistrySnapshot.version(version)
        if kind not in {"classification", "llm"}:
            raise ValueError("registry_registration_invalid")
        key = kind + ":" + version
        lock_id = int.from_bytes(hashlib.sha256(key.encode()).digest()[:8], "big", signed=True)
        return key, lock_id

    @classmethod
    def _registration(cls, dto: ModelVersionRegistrationDriverDTO) -> dict:
        cls._identity(dto.version, dto.type)
        if (not isinstance(dto.name, str) or len(dto.name) > 128 or not dto.name.strip()
                or type(dto.is_active) is not bool):
            raise ValueError("registry_registration_invalid")
        RegistrySnapshot._safeData(dto.name)
        snapshot = (RegistrySnapshot.model(dto.model_snapshot) if dto.type == "classification"
                    else RegistrySnapshot.textual(dto.model_snapshot))
        version_key = "pre_diagnosis_version" if dto.type == "classification" else "llm_version"
        expected_hash = (snapshot.get("model_effective_config_hash", RegistrySnapshot.hashConfig(snapshot))
                         if dto.type == "classification" else snapshot["config_hash"])
        if snapshot[version_key] != dto.version or dto.config_hash != expected_hash:
            raise ValueError("registry_registration_invalid")
        return {"registry_schema_version": 1, "model_snapshot": snapshot,
                "config_hash": dto.config_hash, "snapshot_hash": RegistrySnapshot.hashConfig(snapshot)}

    @staticmethod
    def _lock(conn, lock_id: int) -> None:
        # Same transaction-scoped lock for registration, insertion and heartbeat.
        conn.execute(text("SELECT pg_advisory_xact_lock(:lock_id)"), {"lock_id": lock_id})

    def registerModelVersion(self, dto: ModelVersionRegistrationDriverDTO) -> None:
        metadata = self._registration(dto)
        key, lock_id = self._identity(dto.version, dto.type)
        try:
            with self._engine.begin() as conn:
                self._lock(conn, lock_id)
                row = conn.execute(text("SELECT id, is_active, metadata FROM model_versions WHERE version=:version AND type=:type FOR UPDATE"),
                    {"version": dto.version, "type": dto.type}).mappings().one_or_none()
                if row is not None and (row["metadata"] or {}).get("snapshot_hash") == metadata["snapshot_hash"] and row["is_active"] == dto.is_active:
                    return
                conflicting = conn.execute(text("""SELECT 1 FROM worker_heartbeats w,
                    LATERAL jsonb_each(COALESCE(w.metadata->'versions', '{}'::jsonb)) e
                    WHERE w.is_ready AND e.key=:key
                      AND (e.value->>'heartbeat_at')::timestamptz > clock_timestamp() - (:ttl * interval '1 second')
                      AND (e.value->>'snapshot_hash' IS DISTINCT FROM :snapshot_hash OR NOT :active)
                    LIMIT 1"""), {"key": key, "ttl": self._ttl, "snapshot_hash": metadata["snapshot_hash"], "active": dto.is_active}).first()
                if conflicting:
                    raise ValueError("model_version_conflict")
                params = {"version": dto.version, "type": dto.type, "name": dto.name,
                          "active": dto.is_active, "metadata": RegistrySnapshot.canonical(metadata)}
                if row is None:
                    params["id"] = str(uuid.uuid4())
                    conn.execute(text("""INSERT INTO model_versions (id, name, version, type, is_active, metadata)
                        VALUES (:id, :name, :version, :type, :active, CAST(:metadata AS jsonb))"""), params)
                else:
                    # Preserve seeded name, identity and created_at, enrich only metadata/activity.
                    conn.execute(text("""UPDATE model_versions SET is_active=:active, metadata=CAST(:metadata AS jsonb)
                        WHERE version=:version AND type=:type"""), params)
        except SQLAlchemyError:
            raise RuntimeError("model_registry_unavailable") from None

    def heartbeatModelVersion(self, dto: ModelVersionRegistrationDriverDTO) -> None:
        metadata = self._registration(dto)
        RegistrySnapshot.identifier(dto.worker_id)
        key, lock_id = self._identity(dto.version, dto.type)
        try:
            with self._engine.begin() as conn:
                self._lock(conn, lock_id)
                row = conn.execute(text("SELECT is_active, metadata FROM model_versions WHERE version=:version AND type=:type FOR UPDATE"),
                    {"version": dto.version, "type": dto.type}).mappings().one_or_none()
                if row is None or row["metadata"] != metadata or (dto.is_active and not row["is_active"]):
                    raise ValueError("model_snapshot_mismatch")
                # Upsert obtains the row lock even for a new worker. Different
                # version heartbeats on one worker cannot lose each other's keys.
                conn.execute(text("""INSERT INTO worker_heartbeats (worker_id, heartbeat_at, is_ready, metadata)
                    VALUES (:worker, clock_timestamp(), false, '{"versions":{}}'::jsonb)
                    ON CONFLICT (worker_id) DO NOTHING"""), {"worker": dto.worker_id})
                conn.execute(text("SELECT worker_id FROM worker_heartbeats WHERE worker_id=:worker FOR UPDATE"), {"worker": dto.worker_id})
                if dto.is_active:
                    conn.execute(text("""UPDATE worker_heartbeats SET heartbeat_at=clock_timestamp(), is_ready=true,
                        metadata=jsonb_build_object('versions', COALESCE(metadata->'versions', '{}'::jsonb) ||
                          jsonb_build_object(:key, jsonb_build_object('snapshot_hash', :hash,
                            'config_hash', :config_hash, 'heartbeat_at', clock_timestamp()))) WHERE worker_id=:worker"""),
                        {"worker": dto.worker_id, "key": key, "hash": metadata["snapshot_hash"], "config_hash": dto.config_hash})
                else:
                    conn.execute(text("""UPDATE worker_heartbeats SET heartbeat_at=clock_timestamp(),
                        metadata=jsonb_build_object('versions', COALESCE(metadata->'versions', '{}'::jsonb) - :key),
                        is_ready=(COALESCE(metadata->'versions', '{}'::jsonb) - :key <> '{}'::jsonb)
                        WHERE worker_id=:worker"""), {"worker": dto.worker_id, "key": key})
        except SQLAlchemyError:
            raise RuntimeError("model_registry_unavailable") from None

    def findModelVersion(self, dto: ModelVersionExistsDriverDTO) -> ModelVersionRegistrationDriverDTO | None:
        key, _ = self._identity(dto.version, dto.type)
        try:
            with self._engine.connect() as conn:
                row = conn.execute(text("""SELECT m.version, m.type, m.name, m.is_active, m.metadata,
                    live.worker_id, live.heartbeat_at FROM model_versions m
                    LEFT JOIN LATERAL (
                      SELECT w.worker_id, (e.value->>'heartbeat_at')::timestamptz AS heartbeat_at
                      FROM worker_heartbeats w,
                        LATERAL jsonb_each(COALESCE(w.metadata->'versions', '{}'::jsonb)) e
                      WHERE w.is_ready AND m.is_active AND e.key=:key
                        AND e.value->>'snapshot_hash'=m.metadata->>'snapshot_hash'
                        AND (e.value->>'heartbeat_at')::timestamptz > statement_timestamp() - (:ttl * interval '1 second')
                      ORDER BY heartbeat_at DESC, w.worker_id LIMIT 1
                    ) live ON true WHERE m.version=:version AND m.type=:type"""),
                    {"version": dto.version, "type": dto.type, "key": key, "ttl": self._ttl}).mappings().one_or_none()
                if row is None:
                    return None
                metadata = row["metadata"] or {}
                return ModelVersionRegistrationDriverDTO(version=row["version"], type=row["type"], name=row["name"],
                    is_active=row["is_active"], model_snapshot=metadata.get("model_snapshot"),
                    config_hash=metadata.get("config_hash"), worker_id=row["worker_id"], heartbeat_at=row["heartbeat_at"])
        except SQLAlchemyError:
            raise RuntimeError("model_registry_unavailable") from None

    def findCompatibleWorker(self, versions: list[ModelVersionExistsDriverDTO]) -> list[ModelVersionRegistrationDriverDTO] | None:
        """One SQL snapshot, all requested bindings on one live process.

        Choose the lexicographically first compatible worker_id deterministically;
        preserve the caller's version order and each binding's own DB timestamp.
        """
        if not versions:
            raise ValueError("registry_version_selection_invalid")
        keys = [self._identity(dto.version, dto.type)[0] for dto in versions]
        if len(keys) != len(set(keys)):
            raise ValueError("registry_version_selection_invalid")
        requested = [{"version": dto.version, "type": dto.type} for dto in versions]
        try:
            with self._engine.connect() as conn:
                rows = conn.execute(text("""SELECT m.version, m.type, m.name, m.is_active, m.metadata,
                    w.worker_id, (b.binding->>'heartbeat_at')::timestamptz AS heartbeat_at
                    FROM jsonb_to_recordset(CAST(:requested AS jsonb)) AS r(version text, type text)
                    JOIN model_versions m ON m.version=r.version AND m.type=r.type
                    CROSS JOIN worker_heartbeats w
                    CROSS JOIN LATERAL (SELECT w.metadata->'versions'->(r.type || ':' || r.version) AS binding) b
                    WHERE m.is_active AND w.is_ready
                      AND b.binding->>'snapshot_hash'=m.metadata->>'snapshot_hash'
                      AND b.binding->>'config_hash'=m.metadata->>'config_hash'
                      AND (b.binding->>'heartbeat_at')::timestamptz > statement_timestamp() - (:ttl * interval '1 second')
                    ORDER BY w.worker_id, m.type, m.version"""),
                    {"requested": RegistrySnapshot.canonical(requested), "ttl": self._ttl}).mappings().all()
                grouped = {}
                for row in rows:
                    grouped.setdefault(row["worker_id"], {})[(row["type"], row["version"])] = row
                compatible = sorted(worker for worker, bindings in grouped.items() if len(bindings) == len(versions))
                if not compatible:
                    return None
                result = []
                for dto in versions:
                    row = grouped[compatible[0]][(dto.type, dto.version)]
                    metadata = row["metadata"]
                    result.append(ModelVersionRegistrationDriverDTO(version=row["version"], type=row["type"], name=row["name"],
                        is_active=True, model_snapshot=metadata["model_snapshot"], config_hash=metadata["config_hash"],
                        worker_id=row["worker_id"], heartbeat_at=row["heartbeat_at"]))
                return result
        except SQLAlchemyError:
            raise RuntimeError("model_registry_unavailable") from None
