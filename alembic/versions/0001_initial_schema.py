"""Initial NETO schema

Revision ID: 0001_initial
Revises:
Create Date: 2026-12-13
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0001_initial"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    inet_type = postgresql.INET().with_variant(sa.String(45), "sqlite")
    jsonb_type = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")

    op.create_table(
        "vlans",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("vlan_tag", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("cidr", sa.String(length=64), nullable=False),
        sa.Column("gateway_ip", sa.String(length=64), nullable=True),
        sa.Column("color_hex", sa.String(length=16), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("vlan_tag"),
    )
    op.create_index("ix_vlans_vlan_tag", "vlans", ["vlan_tag"], unique=True)

    op.create_table(
        "zones",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("zone_type", sa.String(length=32), nullable=False),
        sa.Column("color_hex", sa.String(length=16), nullable=False),
        sa.Column("canvas_x", sa.Float(), nullable=False),
        sa.Column("canvas_y", sa.Float(), nullable=False),
        sa.Column("width", sa.Float(), nullable=False),
        sa.Column("height", sa.Float(), nullable=False),
        sa.Column("z_index", sa.Integer(), nullable=False),
        sa.Column("is_collapsed", sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "nodes",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("hostname", sa.String(length=255), nullable=False),
        sa.Column("custom_label", sa.String(length=255), nullable=True),
        sa.Column("node_type", sa.String(length=32), nullable=False),
        sa.Column("icon_override", sa.String(length=64), nullable=True),
        sa.Column("parent_node_id", sa.Integer(), nullable=True),
        sa.Column("zone_id", sa.Integer(), nullable=True),
        sa.Column("vendor_oui", sa.String(length=120), nullable=True),
        sa.Column("os_guess", sa.String(length=120), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("canvas_x", sa.Float(), nullable=False),
        sa.Column("canvas_y", sa.Float(), nullable=False),
        sa.Column("is_pinned", sa.Boolean(), nullable=False),
        sa.Column("is_online", sa.Boolean(), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("first_seen", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["parent_node_id"], ["nodes.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["zone_id"], ["zones.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_nodes_hostname", "nodes", ["hostname"], unique=False)

    op.create_table(
        "interfaces",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("node_id", sa.Integer(), nullable=False),
        sa.Column("mac_address", sa.String(length=32), nullable=False),
        sa.Column("interface_name", sa.String(length=64), nullable=True),
        sa.Column("switch_port", sa.String(length=64), nullable=True),
        sa.Column("ap_bssid", sa.String(length=32), nullable=True),
        sa.Column("ssid", sa.String(length=120), nullable=True),
        sa.Column("rssi", sa.Integer(), nullable=True),
        sa.Column("is_online", sa.Boolean(), nullable=False),
        sa.Column("first_seen", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["node_id"], ["nodes.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("mac_address"),
    )
    op.create_index("ix_interfaces_node_id", "interfaces", ["node_id"], unique=False)
    op.create_index("ix_interfaces_mac_address", "interfaces", ["mac_address"], unique=True)

    op.create_table(
        "ip_addresses",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("interface_id", sa.Integer(), nullable=False),
        sa.Column("vlan_id", sa.Integer(), nullable=True),
        sa.Column("ip_address", inet_type, nullable=False),
        sa.Column("allocation_type", sa.String(length=16), nullable=False),
        sa.Column("dns_name", sa.String(length=255), nullable=True),
        sa.Column("is_online", sa.Boolean(), nullable=False),
        sa.Column("first_seen", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["interface_id"], ["interfaces.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["vlan_id"], ["vlans.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("interface_id", "ip_address", name="uq_interface_ip"),
    )
    op.create_index("ix_ip_addresses_interface_id", "ip_addresses", ["interface_id"], unique=False)
    op.create_index("ix_ip_addresses_ip_address", "ip_addresses", ["ip_address"], unique=False)

    op.create_table(
        "services",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("ip_address_id", sa.Integer(), nullable=False),
        sa.Column("port", sa.Integer(), nullable=False),
        sa.Column("protocol", sa.String(length=8), nullable=False),
        sa.Column("service_name", sa.String(length=64), nullable=True),
        sa.Column("http_title", sa.String(length=255), nullable=True),
        sa.Column("tls_cn", sa.String(length=255), nullable=True),
        sa.Column("url", sa.String(length=512), nullable=True),
        sa.Column("is_online", sa.Boolean(), nullable=False),
        sa.Column("first_seen", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["ip_address_id"], ["ip_addresses.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("ip_address_id", "port", "protocol", name="uq_ip_port_proto"),
    )
    op.create_index("ix_services_ip_address_id", "services", ["ip_address_id"], unique=False)

    op.create_table(
        "links",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("source_node_id", sa.Integer(), nullable=False),
        sa.Column("target_node_id", sa.Integer(), nullable=False),
        sa.Column("link_type", sa.String(length=24), nullable=False),
        sa.Column("port_label", sa.String(length=64), nullable=True),
        sa.Column("speed_label", sa.String(length=32), nullable=True),
        sa.Column("custom_label", sa.String(length=120), nullable=True),
        sa.Column("is_online", sa.Boolean(), nullable=False),
        sa.Column("first_seen", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["source_node_id"], ["nodes.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["target_node_id"], ["nodes.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_links_source_node_id", "links", ["source_node_id"], unique=False)
    op.create_index("ix_links_target_node_id", "links", ["target_node_id"], unique=False)

    op.create_table(
        "annotations",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("canvas_x", sa.Float(), nullable=False),
        sa.Column("canvas_y", sa.Float(), nullable=False),
        sa.Column("font_size", sa.Integer(), nullable=False),
        sa.Column("color_hex", sa.String(length=16), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "events",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("event_type", sa.String(length=32), nullable=False),
        sa.Column("node_id", sa.Integer(), nullable=True),
        sa.Column("details_json", jsonb_type, nullable=False),
        sa.Column("acknowledged", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["node_id"], ["nodes.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_events_event_type", "events", ["event_type"], unique=False)
    op.create_index("ix_events_node_id", "events", ["node_id"], unique=False)


def downgrade() -> None:
    op.drop_table("events")
    op.drop_table("annotations")
    op.drop_table("links")
    op.drop_table("services")
    op.drop_table("ip_addresses")
    op.drop_table("interfaces")
    op.drop_table("nodes")
    op.drop_table("zones")
    op.drop_table("vlans")
