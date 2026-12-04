"""Add owner-scoped AI connections and capability health.

Revision ID: 0004_ai_connections
Revises: 0003_orchestration
"""

import sqlalchemy as sa
from alembic import op

revision = "0004_ai_connections"
down_revision = "0003_orchestration"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "narration_assets",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "project_id",
            sa.Uuid(),
            sa.ForeignKey("projects.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("duration_frames", sa.Integer(), nullable=False),
        sa.Column("language", sa.String(2), nullable=False),
        sa.Column("checksum", sa.String(64), nullable=False),
    )
    op.create_index("ix_narration_assets_project_id", "narration_assets", ["project_id"])
    for metric in ("calls_started", "tokens_reserved", "seconds_reserved"):
        op.add_column(
            "usage_ledger", sa.Column(metric, sa.Integer(), nullable=False, server_default="0")
        )
    op.add_column("usage_ledger", sa.Column("tokens_reported", sa.Integer()))
    op.create_table(
        "connections",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "owner_id", sa.Text(), sa.ForeignKey("User.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("provider", sa.String(24), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("base_url", sa.Text()),
        sa.Column("model_id", sa.Text()),
        sa.Column("credential", sa.Text()),
        sa.Column("runtime_binding", sa.String(100)),
        sa.CheckConstraint(
            "(provider = 'openai_compatible' AND base_url IS NOT NULL "
            "AND model_id IS NOT NULL AND credential IS NOT NULL AND runtime_binding IS NULL) "
            "OR (provider = 'codex' AND base_url IS NULL AND model_id IS NULL "
            "AND credential IS NULL AND runtime_binding IS NOT NULL)",
            name="ck_connection_provider_fields",
        ),
        sa.UniqueConstraint("owner_id", "runtime_binding", name="uq_connection_runtime_binding"),
    )
    op.create_index("ix_connections_owner_id", "connections", ["owner_id"])
    op.create_table(
        "planning_model_registry",
        sa.Column(
            "connection_id",
            sa.Uuid(),
            sa.ForeignKey("connections.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("capabilities", sa.JSON(), nullable=False),
        sa.Column("verified_at", sa.DateTime()),
    )
    op.create_table(
        "harness_registry",
        sa.Column(
            "connection_id",
            sa.Uuid(),
            sa.ForeignKey("connections.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("status", sa.String(48), nullable=False),
        sa.Column("version", sa.String(24)),
        sa.Column("verified_at", sa.DateTime()),
    )


def downgrade() -> None:
    for metric in ("tokens_reported", "seconds_reserved", "tokens_reserved", "calls_started"):
        op.drop_column("usage_ledger", metric)
    op.drop_table("harness_registry")
    op.drop_table("planning_model_registry")
    op.drop_index("ix_connections_owner_id", table_name="connections")
    op.drop_table("connections")
    op.drop_index("ix_narration_assets_project_id", table_name="narration_assets")
    op.drop_table("narration_assets")
