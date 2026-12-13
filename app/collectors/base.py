from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Optional


OUI_VENDOR_MAP: dict[str, str] = {
    "00:0C:29": "VMware, Inc.",
    "00:50:56": "VMware, Inc.",
    "00:15:5D": "Microsoft Hyper-V",
    "BC:24:11": "Proxmox Server Solutions",
    "52:54:00": "QEMU / KVM",
    "B8:27:EB": "Raspberry Pi Foundation",
    "DC:A6:32": "Raspberry Pi Trading",
    "E4:5F:01": "Raspberry Pi Trading",
    "74:83:C2": "Ubiquiti Inc.",
    "78:8A:20": "Ubiquiti Inc.",
    "F0:9F:C2": "Ubiquiti Inc.",
    "FC:EC:DA": "Ubiquiti Inc.",
    "24:5A:4C": "Ubiquiti Inc.",
    "00:E0:4C": "Realtek Semiconductor",
    "18:31:BF": "ASUSTek Computer",
    "3C:7C:3F": "ASUSTek Computer",
    "AC:DE:48": "Apple, Inc.",
    "A4:83:E7": "Apple, Inc.",
    "F4:5C:89": "Apple, Inc.",
    "28:CF:E9": "Apple, Inc.",
    "3C:22:FB": "Apple, Inc.",
    "00:1B:21": "Intel Corporate",
    "A0:36:9F": "Intel Corporate",
    "90:E2:BA": "Intel Corporate",
    "00:25:90": "Super Micro Computer",
    "0C:C4:7A": "Super Micro Computer",
    "EC:F4:BB": "Dell Inc.",
    "D4:BE:D9": "Dell Inc.",
    "30:AE:A4": "Espressif Inc.",
    "24:6F:28": "Espressif Inc.",
    "EC:71:DB": "Reolink Innovation",
    "00:0D:B9": "PC Engines GmbH",
    "00:11:32": "Synology Incorporated",
    "24:5E:BE": "QNAP Systems, Inc.",
    "00:1B:44": "Cisco Systems, Inc.",
    "00:26:CB": "Cisco Systems, Inc.",
    "B0:BE:76": "TP-Link Technologies",
    "50:C7:BF": "TP-Link Technologies",
    "98:DA:C4": "TP-Link Technologies",
    "C0:56:27": "Belkin / Linksys",
    "E0:46:9A": "NETGEAR",
    "28:C6:8E": "NETGEAR",
    "48:A9:8A": "MikroTik",
    "D4:CA:6D": "MikroTik",
    "E4:8D:8C": "MikroTik",
    "CC:2D:E0": "MikroTik",
    "00:17:88": "Philips Lighting (Hue)",
    "C4:4F:33": "Espressif Inc.",
    "84:CC:A8": "Espressif Inc.",
    "40:F5:20": "Espressif Inc.",
    "A8:48:FA": "Shelly / Allterco",
    "E8:DB:84": "Shelly / Espressif",
    "34:94:54": "Shelly / Espressif",
    "54:60:09": "Google, Inc.",
    "F4:F5:D8": "Google, Inc.",
    "00:17:F2": "Apple, Inc.",
    "D0:03:4B": "Apple, Inc.",
    "94:F6:D6": "Apple, Inc.",
    "00:15:99": "Samsung Electronics",
    "CC:07:AB": "Samsung Electronics",
    "70:5A:0F": "Hewlett Packard",
    "3C:D9:2B": "Hewlett Packard",
    "98:FA:9B": "Lenovo",
    "54:E1:AD": "Lenovo",
    "74:D4:35": "Giga-Byte Technology",
    "D8:BB:C1": "Micro-Star Intl (MSI)",
}


def normalize_mac(mac: str) -> str:
    cleaned = mac.strip().upper().replace("-", ":").replace(".", ":")
    if ":" not in cleaned and len(cleaned) == 12:
        cleaned = ":".join(cleaned[i : i + 2] for i in range(0, 12, 2))
    parts = [p.zfill(2) for p in cleaned.split(":") if p]
    if len(parts) == 6:
        return ":".join(parts)
    return cleaned


def lookup_oui(mac: str) -> Optional[str]:
    norm = normalize_mac(mac)
    prefix = norm[:8]
    return OUI_VENDOR_MAP.get(prefix)


def is_locally_administered_mac(mac: str) -> bool:
    """Return True if the MAC has the U/L (locally administered / randomized) bit set."""
    norm = normalize_mac(mac)
    first_octet = norm.split(":", 1)[0]
    try:
        return (int(first_octet, 16) & 0x02) != 0
    except ValueError:
        return False


@dataclass
class DiscoveredVlan:
    vlan_tag: int
    name: str
    cidr: str
    gateway_ip: Optional[str] = None
    color_hex: str = "#38bdf8"


@dataclass
class DiscoveredService:
    ip_address: str
    port: int
    protocol: str = "tcp"
    service_name: Optional[str] = None
    http_title: Optional[str] = None
    tls_cn: Optional[str] = None
    tls_expires_at: Optional[object] = None
    url: Optional[str] = None
    is_online: bool = True


@dataclass
class DiscoveredProxyRoute:
    domain: str
    target_url: str
    provider: str = "nginx"
    is_external: bool = False
    tls_enabled: bool = True


@dataclass
class DiscoveredContainer:
    node_hostname: str
    container_id: str
    name: str
    image: str
    status: str = "running"
    ports: list[str] = field(default_factory=list)
    compose_project: Optional[str] = None


@dataclass
class DiscoveredIP:
    ip_address: str
    vlan_tag: Optional[int] = None
    allocation_type: str = "dhcp"
    dns_name: Optional[str] = None


@dataclass
class DiscoveredInterface:
    mac_address: str
    interface_name: Optional[str] = None
    switch_port: Optional[str] = None
    ap_bssid: Optional[str] = None
    ssid: Optional[str] = None
    rssi: Optional[int] = None
    ip_addresses: list[DiscoveredIP] = field(default_factory=list)


@dataclass
class DiscoveredNode:
    hostname: str
    node_type: str = "client"
    vendor_oui: Optional[str] = None
    os_guess: Optional[str] = None
    parent_hostname: Optional[str] = None
    is_online: bool = True
    status: str = "online"
    interfaces: list[DiscoveredInterface] = field(default_factory=list)


@dataclass
class DiscoveredLink:
    source_hostname: Optional[str] = None
    target_hostname: Optional[str] = None
    source_mac: Optional[str] = None
    target_mac: Optional[str] = None
    link_type: str = "ethernet"
    port_label: Optional[str] = None
    speed_label: Optional[str] = None


@dataclass
class DiscoveryResult:
    source: str
    vlans: list[DiscoveredVlan] = field(default_factory=list)
    nodes: list[DiscoveredNode] = field(default_factory=list)
    links: list[DiscoveredLink] = field(default_factory=list)
    services: list[DiscoveredService] = field(default_factory=list)
    proxy_routes: list[DiscoveredProxyRoute] = field(default_factory=list)
    containers: list[DiscoveredContainer] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


class BaseCollector(ABC):
    name: str = "base"

    @abstractmethod
    def is_enabled(self) -> bool:
        """Return True if this collector has required configuration and is enabled."""

    @abstractmethod
    async def collect(self) -> DiscoveryResult:
        """Run read-only discovery and return normalized DiscoveryResult."""
