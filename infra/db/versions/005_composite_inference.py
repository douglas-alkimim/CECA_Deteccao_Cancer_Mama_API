"""Add nullable three-model cascade result fields without inferred backfill."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "005"
down_revision = "004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for name in ("route", "final_class", "binary_heatmap_base64", "bundle_id"):
        op.add_column("histopathology_reports", sa.Column(name, sa.Text(), nullable=True))
    for name in ("branch_scores", "binary_heatmap_features"):
        op.add_column("histopathology_reports", sa.Column(name, postgresql.JSONB(), nullable=True))


def downgrade() -> None:
    for name in ("binary_heatmap_features", "branch_scores", "bundle_id",
                 "binary_heatmap_base64", "final_class", "route"):
        op.drop_column("histopathology_reports", name)
