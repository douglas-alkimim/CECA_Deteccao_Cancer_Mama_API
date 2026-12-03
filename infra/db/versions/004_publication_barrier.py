"""Coordinate broker publication with acquisition without an outbox.

Revision ID: 004
Revises: 003
"""
from alembic import op
import sqlalchemy as sa

revision = "004"
down_revision = "003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("histopathology_reports", sa.Column("publication_state", sa.String(16), nullable=True))
    op.add_column("histopathology_reports", sa.Column("publication_deadline_at", sa.DateTime(timezone=True), nullable=True))
    op.create_check_constraint("ck_report_publication_state", "histopathology_reports",
                               "publication_state IS NULL OR publication_state IN ('pending', 'confirmed', 'failed')")


def downgrade() -> None:
    op.drop_constraint("ck_report_publication_state", "histopathology_reports", type_="check")
    op.drop_column("histopathology_reports", "publication_deadline_at")
    op.drop_column("histopathology_reports", "publication_state")
