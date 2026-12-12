"""Add extra features: proxy routes, link metrics, containers, firewall matrix, snapshots, triage, TLS expiry

Revision ID: 0002_extra_features
Revises: 0001_initial
Create Date: 2026-12-13
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0002_extra_features"
down_revision: Union[str, None] = "0001_initial"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    jsonb_type = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")

    op.add_column(
        "nodes",
        sa.Column("trust_status", sa.String(length=24), nullable=False, server_default="trusted"),
    )
    op.add_column(
        "interfaces",
        sa.Column("is_randomized_mac", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "services",
        sa.Column("tls_expires_at", sa.DateTime(timezone=True), nullable=True),
    )

    op.create_table(
        "proxy_routes",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("service_id", sa.Integer(), nullable=True),
        sa.Column("node_id", sa.Integer(), nullable=False),
        sa.Column("domain", sa.String(length=255), nullable=False),
        sa.Column("target_url", sa.String(length=512), nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("is_external", sa.Boolean(), nullable=False),
        sa.Column("tls_enabled", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(["node_id"], ["nodes.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["service_id"], ["services.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_proxy_routes_node_id", "proxy_routes", ["node_id"], unique=False)
    op.create_index("ix_proxy_routes_domain", "proxy_routes", ["domain"], unique=False)

    op.create_table(
        "link_metrics",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("link_id", sa.Integer(), nullable=False),
        sa.Column("rtt_ms", sa.Float(), nullable=False),
        sa.Column("jitter_ms", sa.Float(), nullable=False),
        sa.Column("packet_loss_pct", sa.Float(), nullable=False),
        sa.Column("sampled_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["link_id"], ["links.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_link_metrics_link_id", "link_metrics", ["link_id"], unique=False)
    op.create_index("ix_link_metrics_sampled_at", "link_metrics", ["sampled_at"], unique=False)

    op.create_table(
        "containers",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("node_id", sa.Integer(), nullable=False),
        sa.Column("container_id", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("image", sa.String(length=255), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("ports_json", jsonb_type, nullable=False),
        sa.Column("compose_project", sa.String(length=120), nullable=True),
        sa.Column("last_seen", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["node_id"], ["nodes.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_containers_node_id", "containers", ["node_id"], unique=False)

    op.create_table(
        "firewall_rules",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("source_vlan_id", sa.Integer(), nullable=False),
        sa.Column("dest_vlan_id", sa.Integer(), nullable=False),
        sa.Column("action", sa.String(length=16), nullable=False),
        sa.Column("protocol", sa.String(length=16), nullable=False),
        sa.Column("port_range", sa.String(length=64), nullable=False),
        sa.Column("description", sa.String(length=255), nullable=True),
        sa.Column("rule_order", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["dest_vlan_id"], ["vlans.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_vlan_id"], ["vlans.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "topology_snapshots",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("label", sa.String(length=160), nullable=False),
        sa.Column("snapshot_json", jsonb_type, nullable=False),
        sa.Column("node_count", sa.Integer(), nullable=False),
        sa.Column("link_count", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )


def downgrade() -> None:
    op.drop_table("topology_snapshots")
    op.drop_table("firewall_rules")
    op.drop_table("containers")
    op.drop_table("link_metrics")
    op.drop_table("proxy_routes")
    op.drop_column("services", "tls_expires_at")
    op.drop_column("interfaces", "is_randomized_mac")
    op.drop_column("nodes", "trust_status")
