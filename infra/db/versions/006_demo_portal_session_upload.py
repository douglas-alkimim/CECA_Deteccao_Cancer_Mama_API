"""Add demo web sessions and uploaded-image report source.

Revision ID: 006
Revises: 005
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "006"
down_revision = "005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("app_users", sa.Column("login", sa.String(128), nullable=True))
    op.add_column("app_users", sa.Column("password_hash", sa.Text(), nullable=True))
    op.add_column("app_users", sa.Column("is_demo", sa.Boolean(), nullable=False, server_default="false"))
    op.create_index(
        "uq_app_users_login_lower",
        "app_users",
        [sa.text("lower(login)")],
        unique=True,
        postgresql_where=sa.text("login IS NOT NULL"),
    )

    op.create_table(
        "web_sessions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("app_users.id"), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("csrf_hash", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("idle_expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("token_hash", name="uq_web_sessions_token_hash"),
        sa.CheckConstraint("idle_expires_at <= expires_at", name="ck_web_sessions_idle_before_absolute"),
    )
    op.create_index("idx_web_sessions_user_active", "web_sessions", ["user_id", "revoked_at"])
    op.create_index("idx_web_sessions_expiry", "web_sessions", ["expires_at", "idle_expires_at"])

    op.add_column("histopathology_reports", sa.Column("image_source", sa.String(32), nullable=True))
    op.execute("UPDATE histopathology_reports SET image_source = 'remote_image_id' WHERE image_source IS NULL")
    op.alter_column("histopathology_reports", "image_source", nullable=False)
    op.alter_column("histopathology_reports", "image_id", existing_type=sa.Integer(), nullable=True)
    op.create_check_constraint(
        "ck_histopathology_reports_image_source",
        "histopathology_reports",
        "(image_source = 'remote_image_id' AND image_id IS NOT NULL) OR "
        "(image_source = 'uploaded_image' AND image_id IS NULL)",
    )
    op.create_index("idx_histopathology_reports_image_source", "histopathology_reports", ["image_source"])


def downgrade() -> None:
    connection = op.get_bind()
    uploaded = connection.execute(
        sa.text("SELECT 1 FROM histopathology_reports WHERE image_source = 'uploaded_image' LIMIT 1")
    ).first()
    if uploaded is not None:
        raise RuntimeError("006 downgrade blocked while uploaded-image reports exist")
    op.drop_index("idx_histopathology_reports_image_source", table_name="histopathology_reports")
    op.drop_constraint("ck_histopathology_reports_image_source", "histopathology_reports", type_="check")
    op.alter_column("histopathology_reports", "image_id", existing_type=sa.Integer(), nullable=False)
    op.drop_column("histopathology_reports", "image_source")

    op.drop_table("web_sessions")
    op.drop_index("uq_app_users_login_lower", table_name="app_users")
    op.drop_column("app_users", "is_demo")
    op.drop_column("app_users", "password_hash")
    op.drop_column("app_users", "login")

