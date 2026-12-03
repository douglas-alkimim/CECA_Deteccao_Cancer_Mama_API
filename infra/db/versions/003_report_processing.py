"""Add report provenance and processing coordination.

Revision ID: 003
Revises: 002

Existing inference rows remain untouched. A partial unique index limits new,
identified conclusions to one per report without deleting legacy duplicates.
The driver must atomically acquire/renew leases and validate attempts when
writing a conclusion; these structures alone do not implement that protocol.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "003"
down_revision: Union[str, None] = "002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    for name in ("classification_label", "binary_classification"):
        op.add_column("histopathology_reports", sa.Column(name, sa.Text(), nullable=True))
    for name in ("class_scores", "binary_scores", "heatmap_features", "model_snapshot", "report_generation"):
        op.add_column("histopathology_reports", sa.Column(name, postgresql.JSONB(), nullable=True))
    op.add_column("histopathology_reports", sa.Column("correlation_id", sa.String(128), nullable=True))
    op.add_column("histopathology_reports", sa.Column("attempt_count", sa.Integer(), nullable=False, server_default="0"))
    op.create_check_constraint("ck_report_attempt_count_nonnegative", "histopathology_reports", "attempt_count >= 0")
    op.add_column("histopathology_reports", sa.Column("current_attempt_id", postgresql.UUID(as_uuid=True), nullable=True))
    for name in ("lease_expires_at", "lease_heartbeat_at", "next_attempt_at"):
        op.add_column("histopathology_reports", sa.Column(name, sa.DateTime(timezone=True), nullable=True))
    op.create_index("idx_report_acquisition", "histopathology_reports", ["status", "next_attempt_at", "lease_expires_at"])

    op.create_table(
        "report_attempts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("report_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("histopathology_reports.id"), nullable=False),
        sa.Column("attempt_number", sa.Integer(), nullable=False),
        sa.Column("worker_id", sa.String(128), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("outcome", sa.String(64), nullable=True),
        sa.Column("error_code", sa.String(128), nullable=True),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("attempt_number > 0", name="ck_report_attempt_number_positive"),
        sa.UniqueConstraint("report_id", "attempt_number", name="uq_report_attempt_number"),
        sa.UniqueConstraint("id", "report_id", name="uq_attempt_id_report"),
    )
    op.create_index("idx_report_attempts_report_id", "report_attempts", ["report_id"])
    op.create_table(
        "worker_heartbeats",
        sa.Column("worker_id", sa.String(128), primary_key=True),
        sa.Column("heartbeat_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("is_ready", sa.Boolean(), nullable=False),
        sa.Column("metadata", postgresql.JSONB(), nullable=True),
    )
    op.create_index("idx_worker_heartbeats_at", "worker_heartbeats", ["heartbeat_at"])
    op.add_column("inference_results", sa.Column("conclusion_attempt_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.create_foreign_key("fk_inference_conclusion_attempt", "inference_results", "report_attempts", ["conclusion_attempt_id", "report_id"], ["id", "report_id"])
    op.create_index("uq_inference_new_conclusion_report", "inference_results", ["report_id"], unique=True, postgresql_where=sa.text("conclusion_attempt_id IS NOT NULL"))


def downgrade() -> None:
    op.drop_index("uq_inference_new_conclusion_report", table_name="inference_results")
    op.drop_constraint("fk_inference_conclusion_attempt", "inference_results", type_="foreignkey")
    op.drop_column("inference_results", "conclusion_attempt_id")
    op.drop_table("worker_heartbeats")
    op.drop_table("report_attempts")
    op.drop_index("idx_report_acquisition", table_name="histopathology_reports")
    op.drop_constraint("ck_report_attempt_count_nonnegative", "histopathology_reports", type_="check")
    for name in ("next_attempt_at", "lease_heartbeat_at", "lease_expires_at", "current_attempt_id", "attempt_count", "correlation_id", "report_generation", "model_snapshot", "heatmap_features", "binary_scores", "class_scores", "binary_classification", "classification_label"):
        op.drop_column("histopathology_reports", name)

