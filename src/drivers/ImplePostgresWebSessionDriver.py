import uuid
from datetime import datetime

from sqlalchemy import create_engine, text

from src.drivers.InterWebSessionDriver import InterWebSessionDriver
from src.dto.CreateWebSessionDriverDTO import CreateWebSessionDriverDTO
from src.dto.DemoUserCredentialDriverDTO import DemoUserCredentialDriverDTO
from src.dto.WebSessionDriverDTO import WebSessionDriverDTO


class ImplePostgresWebSessionDriver(InterWebSessionDriver):
    def __init__(self, database_url: str) -> None:
        self._engine = create_engine(database_url, pool_pre_ping=True)

    def close(self) -> None:
        self._engine.dispose()

    def findDemoUserByLogin(self, login: str) -> DemoUserCredentialDriverDTO | None:
        with self._engine.connect() as conn:
            row = conn.execute(text("""
                SELECT id, name, login, password_hash, is_active
                FROM app_users
                WHERE lower(login) = lower(:login) AND is_demo = true
                LIMIT 1
            """), {"login": login}).mappings().first()
        if row is None or not row["password_hash"]:
            return None
        return DemoUserCredentialDriverDTO(
            user_id=str(row["id"]), user_name=row["name"], login=row["login"],
            password_hash=row["password_hash"], is_active=bool(row["is_active"]),
        )

    def updateDemoPasswordHash(self, user_id: str, password_hash: str) -> None:
        with self._engine.begin() as conn:
            conn.execute(text("""
                UPDATE app_users SET password_hash = :password_hash
                WHERE id = :id AND is_demo = true
            """), {"id": user_id, "password_hash": password_hash})

    def upsertDemoUser(self, login: str, name: str, image_base_url: str, password_hash: str) -> str:
        with self._engine.begin() as conn:
            row = conn.execute(text("""
                INSERT INTO app_users (id, name, image_base_url, login, password_hash, is_demo, is_active, created_at)
                VALUES (:id, :name, :image_base_url, :login, :password_hash, true, true, NOW())
                ON CONFLICT (lower(login)) WHERE login IS NOT NULL
                DO UPDATE SET name = EXCLUDED.name, image_base_url = EXCLUDED.image_base_url,
                              password_hash = EXCLUDED.password_hash, is_demo = true, is_active = true
                RETURNING id
            """), {
                "id": str(uuid.uuid4()), "name": name, "image_base_url": image_base_url,
                "login": login, "password_hash": password_hash,
            }).first()
            return str(row[0])

    def createWebSession(self, dto: CreateWebSessionDriverDTO) -> None:
        with self._engine.begin() as conn:
            conn.execute(
                text("SELECT pg_advisory_xact_lock(hashtextextended(:user_id, 0))"),
                {"user_id": dto.user_id},
            )
            conn.execute(text("""
                UPDATE web_sessions
                SET revoked_at = COALESCE(revoked_at, :revoked_at)
                WHERE user_id = :user_id AND revoked_at IS NULL
            """), {"user_id": dto.user_id, "revoked_at": dto.created_at})
            conn.execute(text("""
                INSERT INTO web_sessions (
                    id, user_id, token_hash, csrf_hash, created_at, last_seen_at,
                    idle_expires_at, expires_at, revoked_at
                ) VALUES (
                    :id, :user_id, :token_hash, :csrf_hash, :created_at, :last_seen_at,
                    :idle_expires_at, :expires_at, NULL
                )
            """), {
                "id": str(dto.session_id), "user_id": dto.user_id,
                "token_hash": dto.token_hash, "csrf_hash": dto.csrf_hash,
                "created_at": dto.created_at, "last_seen_at": dto.last_seen_at,
                "idle_expires_at": dto.idle_expires_at, "expires_at": dto.expires_at,
            })

    def findWebSession(self, token_hash: str) -> WebSessionDriverDTO | None:
        with self._engine.connect() as conn:
            row = conn.execute(text("""
                SELECT s.id, s.user_id, u.name AS user_name, s.csrf_hash,
                       s.created_at, s.last_seen_at, s.idle_expires_at, s.expires_at,
                       s.revoked_at, u.is_active AS user_is_active
                FROM web_sessions s
                JOIN app_users u ON u.id = s.user_id
                WHERE s.token_hash = :token_hash
                LIMIT 1
            """), {"token_hash": token_hash}).mappings().first()
        if row is None:
            return None
        return WebSessionDriverDTO(
            session_id=row["id"], user_id=str(row["user_id"]), user_name=row["user_name"],
            csrf_hash=row["csrf_hash"], created_at=row["created_at"], last_seen_at=row["last_seen_at"],
            idle_expires_at=row["idle_expires_at"], expires_at=row["expires_at"],
            revoked_at=row["revoked_at"], user_is_active=bool(row["user_is_active"]),
        )

    def touchWebSession(self, session_id, last_seen_at: datetime, idle_expires_at: datetime) -> bool:
        with self._engine.begin() as conn:
            result = conn.execute(text("""
                UPDATE web_sessions
                SET last_seen_at = :last_seen_at, idle_expires_at = :idle_expires_at
                WHERE id = :id AND revoked_at IS NULL AND expires_at > :last_seen_at
                  AND idle_expires_at > :last_seen_at
            """), {"id": str(session_id), "last_seen_at": last_seen_at,
                    "idle_expires_at": idle_expires_at})
            return result.rowcount == 1

    def revokeWebSession(self, session_id, revoked_at: datetime) -> None:
        with self._engine.begin() as conn:
            conn.execute(text("""
                UPDATE web_sessions SET revoked_at = COALESCE(revoked_at, :revoked_at)
                WHERE id = :id
            """), {"id": str(session_id), "revoked_at": revoked_at})

    def revokeUserWebSessions(self, user_id: str, revoked_at: datetime) -> None:
        with self._engine.begin() as conn:
            conn.execute(text("""
                UPDATE web_sessions SET revoked_at = COALESCE(revoked_at, :revoked_at)
                WHERE user_id = :user_id
            """), {"user_id": user_id, "revoked_at": revoked_at})

