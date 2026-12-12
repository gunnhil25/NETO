from __future__ import annotations

from datetime import datetime
from typing import Any, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field, field_validator


NodeType = Literal[
    "router", "switch", "ap", "hypervisor", "vm", "lxc", "server", "client", "iot"
]
ZoneType = Literal["physical_room", "rack", "vlan_group", "cluster", "custom"]
LinkType = Literal["trunk", "ethernet", "wifi", "virtual_bridge"]
AllocationType = Literal["static", "dhcp", "slaac"]
ProtocolType = Literal["tcp", "udp"]
NodeStatus = Literal["online", "degraded", "offline"]
TrustStatus = Literal["trusted", "unknown", "quarantined", "ephemeral"]
EventType = Literal[
    "new_device",
    "ip_change",
    "port_opened",
    "port_closed",
    "node_offline",
    "mac_ip_conflict",
    "vlan_hop",
    "rogue_device",
    "tls_expiring",
]


# --- VLANs ---
class VlanBase(BaseModel):
    vlan_tag: int = Field(ge=1, le=4094)
    name: str = Field(min_length=1, max_length=120)
    cidr: str = Field(min_length=1, max_length=64)
    gateway_ip: Optional[str] = None
    color_hex: str = "#38bdf8"


class VlanCreate(VlanBase):
    pass


class VlanUpdate(BaseModel):
    name: Optional[str] = None
    cidr: Optional[str] = None
    gateway_ip: Optional[str] = None
    color_hex: Optional[str] = None


class VlanOut(VlanBase):
    model_config = ConfigDict(from_attributes=True)
    id: int


# --- Zones ---
class ZoneBase(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    zone_type: ZoneType = "custom"
    color_hex: str = "#1e293b"
    canvas_x: float = 100.0
    canvas_y: float = 100.0
    width: float = 420.0
    height: float = 280.0
    z_index: int = 0
    is_collapsed: bool = False


class ZoneCreate(ZoneBase):
    pass


class ZoneUpdate(BaseModel):
    name: Optional[str] = None
    zone_type: Optional[ZoneType] = None
    color_hex: Optional[str] = None
    canvas_x: Optional[float] = None
    canvas_y: Optional[float] = None
    width: Optional[float] = None
    height: Optional[float] = None
    z_index: Optional[int] = None
    is_collapsed: Optional[bool] = None


class ZoneOut(ZoneBase):
    model_config = ConfigDict(from_attributes=True)
    id: int


# --- Services / IPs / Interfaces / Routes / Containers ---
class ServiceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    ip_address_id: int
    port: int
    protocol: str
    service_name: Optional[str] = None
    http_title: Optional[str] = None
    tls_cn: Optional[str] = None
    tls_expires_at: Optional[datetime] = None
    url: Optional[str] = None
    is_online: bool
    first_seen: datetime
    last_seen: datetime


class IpAddressOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    interface_id: int
    vlan_id: Optional[int] = None
    ip_address: str
    allocation_type: str
    dns_name: Optional[str] = None
    is_online: bool
    first_seen: datetime
    last_seen: datetime
    services: list[ServiceOut] = Field(default_factory=list)

    @field_validator("ip_address", mode="before")
    @classmethod
    def coerce_ip_str(cls, v: Any) -> str:
        return str(v)


class InterfaceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    node_id: int
    mac_address: str
    interface_name: Optional[str] = None
    switch_port: Optional[str] = None
    ap_bssid: Optional[str] = None
    ssid: Optional[str] = None
    rssi: Optional[int] = None
    is_randomized_mac: bool = False
    is_online: bool
    first_seen: datetime
    last_seen: datetime
    ip_addresses: list[IpAddressOut] = Field(default_factory=list)


class ProxyRouteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    service_id: Optional[int] = None
    node_id: int
    domain: str
    target_url: str
    provider: str
    is_external: bool
    tls_enabled: bool


class ContainerOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    node_id: int
    container_id: str
    name: str
    image: str
    status: str
    ports_json: list[str] = Field(default_factory=list)
    compose_project: Optional[str] = None
    last_seen: datetime


# --- Nodes ---
class NodeBase(BaseModel):
    hostname: str = Field(min_length=1, max_length=255)
    custom_label: Optional[str] = None
    node_type: NodeType = "client"
    icon_override: Optional[str] = None
    parent_node_id: Optional[int] = None
    zone_id: Optional[int] = None
    vendor_oui: Optional[str] = None
    os_guess: Optional[str] = None
    notes: Optional[str] = None
    canvas_x: float = 0.0
    canvas_y: float = 0.0
    is_pinned: bool = False
    is_online: bool = True
    status: NodeStatus = "online"
    trust_status: TrustStatus = "trusted"


class NodeCreate(NodeBase):
    pass


class NodeUpdate(BaseModel):
    hostname: Optional[str] = None
    custom_label: Optional[str] = None
    node_type: Optional[NodeType] = None
    icon_override: Optional[str] = None
    parent_node_id: Optional[int] = None
    zone_id: Optional[int] = None
    vendor_oui: Optional[str] = None
    os_guess: Optional[str] = None
    notes: Optional[str] = None
    canvas_x: Optional[float] = None
    canvas_y: Optional[float] = None
    is_pinned: Optional[bool] = None
    is_online: Optional[bool] = None
    status: Optional[NodeStatus] = None
    trust_status: Optional[TrustStatus] = None


class NodeTrustUpdate(BaseModel):
    trust_status: TrustStatus


class NodePositionItem(BaseModel):
    id: int
    canvas_x: float
    canvas_y: float
    zone_id: Optional[int] = None
    update_zone: bool = False
    is_pinned: Optional[bool] = None


class NodePositionsBatch(BaseModel):
    positions: list[NodePositionItem]


class NodeOut(NodeBase):
    model_config = ConfigDict(from_attributes=True)
    id: int
    first_seen: datetime
    last_seen: datetime
    interfaces: list[InterfaceOut] = Field(default_factory=list)
    proxy_routes: list[ProxyRouteOut] = Field(default_factory=list)
    containers: list[ContainerOut] = Field(default_factory=list)


# --- Links & Metrics ---
class LinkMetricOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    link_id: int
    rtt_ms: float
    jitter_ms: float
    packet_loss_pct: float
    sampled_at: datetime


class LinkBase(BaseModel):
    source_node_id: int
    target_node_id: int
    link_type: LinkType = "ethernet"
    port_label: Optional[str] = None
    speed_label: Optional[str] = None
    custom_label: Optional[str] = None
    is_online: bool = True


class LinkCreate(LinkBase):
    pass


class LinkUpdate(BaseModel):
    link_type: Optional[LinkType] = None
    port_label: Optional[str] = None
    speed_label: Optional[str] = None
    custom_label: Optional[str] = None
    is_online: Optional[bool] = None


class LinkOut(LinkBase):
    model_config = ConfigDict(from_attributes=True)
    id: int
    first_seen: datetime
    last_seen: datetime
    metrics: list[LinkMetricOut] = Field(default_factory=list)


# --- Annotations ---
class AnnotationBase(BaseModel):
    text: str = Field(min_length=1)
    canvas_x: float = 0.0
    canvas_y: float = 0.0
    font_size: int = Field(default=14, ge=8, le=72)
    color_hex: str = "#94a3b8"


class AnnotationCreate(AnnotationBase):
    pass


class AnnotationUpdate(BaseModel):
    text: Optional[str] = None
    canvas_x: Optional[float] = None
    canvas_y: Optional[float] = None
    font_size: Optional[int] = None
    color_hex: Optional[str] = None


class AnnotationOut(AnnotationBase):
    model_config = ConfigDict(from_attributes=True)
    id: int


# --- Events ---
class EventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    event_type: str
    node_id: Optional[int] = None
    details_json: dict[str, Any] = Field(default_factory=dict)
    acknowledged: bool
    created_at: datetime


# --- Firewall & Snapshots ---
class FirewallRuleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    source_vlan_id: int
    dest_vlan_id: int
    action: str
    protocol: str
    port_range: str
    description: Optional[str] = None
    rule_order: int


class SnapshotCreate(BaseModel):
    label: str = Field(min_length=1, max_length=160)


class SnapshotSummaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    label: str
    node_count: int
    link_count: int
    created_at: datetime


class SnapshotDiffOut(BaseModel):
    snapshot_id: int
    label: str
    created_at: datetime
    added_nodes: list[dict[str, Any]]
    removed_nodes: list[dict[str, Any]]
    status_changed_nodes: list[dict[str, Any]]
    added_links: list[dict[str, Any]]
    removed_links: list[dict[str, Any]]
    opened_services: list[dict[str, Any]]
    closed_services: list[dict[str, Any]]


# --- Blast Radius & IPAM ---
class BlastRadiusServiceOut(BaseModel):
    node_id: int
    node_hostname: str
    port: int
    service_name: Optional[str] = None
    http_title: Optional[str] = None
    url: Optional[str] = None
    domain: Optional[str] = None


class BlastRadiusOut(BaseModel):
    target_node_id: int
    target_hostname: str
    switch_port: Optional[str] = None
    vlan_id: Optional[int] = None
    affected_node_ids: list[int]
    affected_link_ids: list[int]
    affected_services: list[BlastRadiusServiceOut]
    summary: str


class IpamCellOut(BaseModel):
    octet: int
    ip_address: str
    state: Literal[
        "network", "broadcast", "gateway", "static", "dhcp", "stale", "conflict", "free"
    ]
    hostname: Optional[str] = None
    node_id: Optional[int] = None
    mac_addresses: list[str] = Field(default_factory=list)
    dns_name: Optional[str] = None


class IpamVlanHeatmapOut(BaseModel):
    vlan_id: int
    vlan_tag: int
    name: str
    cidr: str
    gateway_ip: Optional[str] = None
    color_hex: str
    used_count: int
    free_count: int
    conflict_ips: list[str]
    next_free_static: Optional[str] = None
    cells: list[IpamCellOut]


# --- Aggregated Topology Payload ---
class TopologyOut(BaseModel):
    vlans: list[VlanOut]
    zones: list[ZoneOut]
    nodes: list[NodeOut]
    links: list[LinkOut]
    annotations: list[AnnotationOut]
    events: list[EventOut]
    firewall_rules: list[FirewallRuleOut] = Field(default_factory=list)
    snapshots: list[SnapshotSummaryOut] = Field(default_factory=list)
