from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import INET, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


INET_TYPE = INET().with_variant(String(45), "sqlite")
JSONB_TYPE = JSON().with_variant(JSONB(), "postgresql")


class Vlan(Base):
    __tablename__ = "vlans"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    vlan_tag: Mapped[int] = mapped_column(Integer, unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    cidr: Mapped[str] = mapped_column(String(64), nullable=False)
    gateway_ip: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    color_hex: Mapped[str] = mapped_column(String(16), nullable=False, default="#38bdf8")

    ip_addresses: Mapped[list["IpAddress"]] = relationship(back_populates="vlan")


class Zone(Base):
    __tablename__ = "zones"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    zone_type: Mapped[str] = mapped_column(String(32), nullable=False, default="custom")
    color_hex: Mapped[str] = mapped_column(String(16), nullable=False, default="#1e293b")
    canvas_x: Mapped[float] = mapped_column(Float, nullable=False, default=100.0)
    canvas_y: Mapped[float] = mapped_column(Float, nullable=False, default=100.0)
    width: Mapped[float] = mapped_column(Float, nullable=False, default=420.0)
    height: Mapped[float] = mapped_column(Float, nullable=False, default=280.0)
    z_index: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_collapsed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    nodes: Mapped[list["Node"]] = relationship(back_populates="zone")


class Node(Base):
    __tablename__ = "nodes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    hostname: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    custom_label: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    node_type: Mapped[str] = mapped_column(String(32), nullable=False, default="client")
    icon_override: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    parent_node_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("nodes.id", ondelete="SET NULL"), nullable=True
    )
    zone_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("zones.id", ondelete="SET NULL"), nullable=True
    )
    vendor_oui: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    os_guess: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    canvas_x: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    canvas_y: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    is_pinned: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_online: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="online")
    trust_status: Mapped[str] = mapped_column(String(24), nullable=False, default="trusted")
    first_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    last_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    zone: Mapped[Optional["Zone"]] = relationship(back_populates="nodes")
    parent_node: Mapped[Optional["Node"]] = relationship(
        remote_side="Node.id", back_populates="child_nodes"
    )
    child_nodes: Mapped[list["Node"]] = relationship(back_populates="parent_node")
    interfaces: Mapped[list["Interface"]] = relationship(
        back_populates="node", cascade="all, delete-orphan"
    )
    proxy_routes: Mapped[list["ProxyRoute"]] = relationship(
        back_populates="node", cascade="all, delete-orphan"
    )
    containers: Mapped[list["Container"]] = relationship(
        back_populates="node", cascade="all, delete-orphan"
    )
    events: Mapped[list["Event"]] = relationship(
        back_populates="node", cascade="all, delete-orphan"
    )


class Interface(Base):
    __tablename__ = "interfaces"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    node_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("nodes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    mac_address: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    interface_name: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    switch_port: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    ap_bssid: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    ssid: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    rssi: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    is_randomized_mac: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_online: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    first_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    last_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    node: Mapped["Node"] = relationship(back_populates="interfaces")
    ip_addresses: Mapped[list["IpAddress"]] = relationship(
        back_populates="interface", cascade="all, delete-orphan"
    )


class IpAddress(Base):
    __tablename__ = "ip_addresses"
    __table_args__ = (
        UniqueConstraint("interface_id", "ip_address", name="uq_interface_ip"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    interface_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("interfaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    vlan_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("vlans.id", ondelete="SET NULL"), nullable=True
    )
    ip_address: Mapped[str] = mapped_column(INET_TYPE, nullable=False, index=True)
    allocation_type: Mapped[str] = mapped_column(String(16), nullable=False, default="dhcp")
    dns_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    is_online: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    first_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    last_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    interface: Mapped["Interface"] = relationship(back_populates="ip_addresses")
    vlan: Mapped[Optional["Vlan"]] = relationship(back_populates="ip_addresses")
    services: Mapped[list["Service"]] = relationship(
        back_populates="ip_address", cascade="all, delete-orphan"
    )


class Service(Base):
    __tablename__ = "services"
    __table_args__ = (
        UniqueConstraint("ip_address_id", "port", "protocol", name="uq_ip_port_proto"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ip_address_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("ip_addresses.id", ondelete="CASCADE"), nullable=False, index=True
    )
    port: Mapped[int] = mapped_column(Integer, nullable=False)
    protocol: Mapped[str] = mapped_column(String(8), nullable=False, default="tcp")
    service_name: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    http_title: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    tls_cn: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    tls_expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    url: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    is_online: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    first_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    last_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    ip_address: Mapped["IpAddress"] = relationship(back_populates="services")


class Link(Base):
    __tablename__ = "links"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source_node_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("nodes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    target_node_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("nodes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    link_type: Mapped[str] = mapped_column(String(24), nullable=False, default="ethernet")
    port_label: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    speed_label: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    custom_label: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    is_online: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    first_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    last_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    metrics: Mapped[list["LinkMetric"]] = relationship(
        back_populates="link", cascade="all, delete-orphan"
    )


class Annotation(Base):
    __tablename__ = "annotations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    canvas_x: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    canvas_y: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    font_size: Mapped[int] = mapped_column(Integer, nullable=False, default=14)
    color_hex: Mapped[str] = mapped_column(String(16), nullable=False, default="#94a3b8")


class Event(Base):
    __tablename__ = "events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    event_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    node_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("nodes.id", ondelete="CASCADE"), nullable=True, index=True
    )
    details_json: Mapped[dict[str, Any]] = mapped_column(JSONB_TYPE, nullable=False, default=dict)
    acknowledged: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    node: Mapped[Optional["Node"]] = relationship(back_populates="events")


class ProxyRoute(Base):
    __tablename__ = "proxy_routes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    service_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("services.id", ondelete="SET NULL"), nullable=True, index=True
    )
    node_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("nodes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    domain: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    target_url: Mapped[str] = mapped_column(String(512), nullable=False)
    provider: Mapped[str] = mapped_column(String(32), nullable=False, default="nginx")
    is_external: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    tls_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    node: Mapped["Node"] = relationship(back_populates="proxy_routes")


class LinkMetric(Base):
    __tablename__ = "link_metrics"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    link_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("links.id", ondelete="CASCADE"), nullable=False, index=True
    )
    rtt_ms: Mapped[float] = mapped_column(Float, nullable=False)
    jitter_ms: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    packet_loss_pct: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    sampled_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, index=True
    )

    link: Mapped["Link"] = relationship(back_populates="metrics")


class Container(Base):
    __tablename__ = "containers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    node_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("nodes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    container_id: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    image: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="running")
    ports_json: Mapped[list[str]] = mapped_column(JSONB_TYPE, nullable=False, default=list)
    compose_project: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    last_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    node: Mapped["Node"] = relationship(back_populates="containers")


class FirewallRule(Base):
    __tablename__ = "firewall_rules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source_vlan_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("vlans.id", ondelete="CASCADE"), nullable=False, index=True
    )
    dest_vlan_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("vlans.id", ondelete="CASCADE"), nullable=False, index=True
    )
    action: Mapped[str] = mapped_column(String(16), nullable=False, default="allow")
    protocol: Mapped[str] = mapped_column(String(16), nullable=False, default="any")
    port_range: Mapped[str] = mapped_column(String(64), nullable=False, default="any")
    description: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    rule_order: Mapped[int] = mapped_column(Integer, nullable=False, default=100)


class TopologySnapshot(Base):
    __tablename__ = "topology_snapshots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    label: Mapped[str] = mapped_column(String(160), nullable=False)
    snapshot_json: Mapped[dict[str, Any]] = mapped_column(JSONB_TYPE, nullable=False)
    node_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    link_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class CollectorConfig(Base):
    __tablename__ = "collector_configs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    collector_name: Mapped[str] = mapped_column(
        String(64), unique=True, nullable=False, index=True
    )
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    config_json: Mapped[dict[str, Any]] = mapped_column(JSONB_TYPE, nullable=False, default=dict)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
