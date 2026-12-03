"""Seed de desenvolvimento: modelos mock e imagem sintética."""
import os
import uuid

from sqlalchemy import create_engine, text

from src.drivers.ImpleArgon2PasswordHashDriver import ImpleArgon2PasswordHashDriver
from src.drivers.ImplePostgresWebSessionDriver import ImplePostgresWebSessionDriver
from src.services.WebSessionService import WebSessionService

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://alkimim:alkimim@localhost:5432/alkimim",
)

SEEDS = [
    ("mock_classifier", "v0", "classification"),
    ("mock_llm", "v1", "llm"),
]
DEV_OWNER_ID = os.getenv("AUTH_DEV_OWNER_ID", "11111111-1111-1111-1111-111111111111")
DEV_IMAGE_BASE_URL = os.getenv(
    "DEV_IMAGE_BASE_URL",
    "http://localhost:4500",
)
DEMO_LOGIN = os.getenv("DEMO_LOGIN", "").strip()
DEMO_PASSWORD = os.getenv("DEMO_PASSWORD", "")
DEMO_NAME = os.getenv("DEMO_NAME", "demo-user").strip()


def seed() -> None:
    if bool(DEMO_LOGIN) != bool(DEMO_PASSWORD):
        raise ValueError("DEMO_LOGIN and DEMO_PASSWORD must be configured together")
    engine = create_engine(DATABASE_URL)
    with engine.begin() as conn:
        for name, version, mtype in SEEDS:
            conn.execute(
                text(
                    """
                    INSERT INTO model_versions (id, name, version, type, is_active, metadata)
                    VALUES (:id, :name, :version, :type, true, '{}'::jsonb)
                    ON CONFLICT (version, type) DO NOTHING
                    """
                ),
                {
                    "id": str(uuid.uuid4()),
                    "name": name,
                    "version": version,
                    "type": mtype,
                },
            )
        conn.execute(
            text(
                """
                INSERT INTO app_users (id, name, image_base_url, is_active)
                VALUES (CAST(:id AS uuid), 'dev-user', :image_base_url, true)
                ON CONFLICT (id) DO NOTHING
                """
            ),
            {"id": DEV_OWNER_ID, "image_base_url": DEV_IMAGE_BASE_URL},
        )
    if DEMO_LOGIN:
        session_driver = ImplePostgresWebSessionDriver(DATABASE_URL)
        try:
            WebSessionService(
                session_driver,
                ImpleArgon2PasswordHashDriver(),
                session_pepper=os.getenv("SESSION_TOKEN_PEPPER", "seed-only"),
                trusted_origins=("http://seed.invalid",),
            ).seedDemoUser(DEMO_LOGIN, DEMO_PASSWORD, DEMO_NAME, DEV_IMAGE_BASE_URL)
        finally:
            session_driver.close()
    print("[seed] modelos, usuário de desenvolvimento e conta demo configurada quando informada.")


if __name__ == "__main__":
    seed()
