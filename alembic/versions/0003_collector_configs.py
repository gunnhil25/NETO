"""Add collector_configs table for WebGUI setup persistence

Revision ID: 0003_collector_configs
Revises: 0002_extra_features
Create Date: 2026-12-13
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0003_collector_configs"
down_revision: Union[str, None] = "0002_extra_features"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    jsonb_type = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")

    op.create_table(
        "collector_configs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("collector_name", sa.String(length=64), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("config_json", jsonb_type, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("collector_name"),
    )
    op.create_index(
        "ix_collector_configs_collector_name",
        "collector_configs",
        ["collector_name"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index("ix_collector_configs_collector_name", table_name="collector_configs")
    op.drop_table("collector_configs")
