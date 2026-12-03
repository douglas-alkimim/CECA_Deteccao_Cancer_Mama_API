"""Link uploaded reports to demo sessions for scoped asynchronous cleanup.

Revision ID: 007
Revises: 006

The migration is structural only. It never removes or rewrites report data.
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "007"
down_revision = "006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "histopathology_reports",
        sa.Column("web_session_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_histopathology_reports_web_session",
        "histopathology_reports",
        "web_sessions",
        ["web_session_id"],
        ["id"],
    )
    op.create_index(
        "idx_histopathology_reports_web_session",
        "histopathology_reports",
        ["web_session_id"],
    )
    op.create_index(
        "idx_histopathology_reports_demo_cleanup",
        "histopathology_reports",
        ["owner_id", "image_source", "web_session_id", "status", "lease_expires_at"],
    )


def downgrade() -> None:
    op.drop_index("idx_histopathology_reports_demo_cleanup", table_name="histopathology_reports")
    op.drop_index("idx_histopathology_reports_web_session", table_name="histopathology_reports")
    op.drop_constraint(
        "fk_histopathology_reports_web_session",
        "histopathology_reports",
        type_="foreignkey",
    )
    op.drop_column("histopathology_reports", "web_session_id")
