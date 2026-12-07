"""Persist discovery operations, selected topics and script provenance."""

import sqlalchemy as sa
from alembic import op

revision = "0005_discovery"
down_revision = "0004_ai_connections"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("projects", sa.Column("selected_topic", sa.JSON()))
    op.add_column("script_revisions", sa.Column("provenance", sa.JSON()))
    op.create_table(
        "discovery_operations",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "project_id",
            sa.Uuid(),
            sa.ForeignKey("projects.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("idempotency_key", sa.String(128), nullable=False),
        sa.Column("request_hash", sa.String(64), nullable=False),
        sa.Column("request", sa.JSON(), nullable=False),
        sa.Column("result", sa.JSON()),
        sa.Column("calls", sa.JSON(), nullable=False),
        sa.Column("error_code", sa.String(48)),
        sa.Column("fence", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("deadline_at", sa.DateTime(), nullable=False),
        sa.Column("dispatch_at", sa.DateTime(), nullable=False),
        sa.Column("lease_expires_at", sa.DateTime()),
        sa.UniqueConstraint("project_id", "idempotency_key"),
    )
    for key in ("project_id", "dispatch_at"):
        op.create_index(f"ix_discovery_operations_{key}", "discovery_operations", [key])


def downgrade() -> None:
    op.drop_table("discovery_operations")
    op.drop_column("script_revisions", "provenance")
    op.drop_column("projects", "selected_topic")
