from __future__ import annotations

import asyncio
import logging
import re
from typing import Any, Optional

import httpx

from app.collectors.base import (
    BaseCollector,
    DiscoveredInterface,
    DiscoveredIP,
    DiscoveredLink,
    DiscoveredNode,
    DiscoveryResult,
    lookup_oui,
    normalize_mac,
)
from app.config import Settings, get_settings

logger = logging.getLogger(__name__)

MAC_RE = re.compile(r"^([0-9A-Fa-f]{2}(?::[0-9A-Fa-f]{2}){5})$")
NET_KEY_RE = re.compile(r"^net\d+$")

PROXMOX_OS_MAP: dict[str, str] = {
    "debian": "Debian Linux",
    "ubuntu": "Ubuntu Linux",
    "alpine": "Alpine Linux",
    "centos": "CentOS / RHEL",
    "fedora": "Fedora Linux",
    "archlinux": "Arch Linux",
    "opensuse": "openSUSE",
    "l26": "Linux 6.x/5.x (QEMU)",
    "l24": "Linux 2.4",
    "win11": "Windows 11",
    "win10": "Windows 10",
    "win8": "Windows 8 / Server 2012",
    "win7": "Windows 7 / Server 2008",
    "w2k8": "Windows Server 2008",
    "solaris": "Solaris / OmniOS",
    "other": "Other OS",
}


def _parse_net_entry(net_val: str) -> Optional[DiscoveredInterface]:
    mac: Optional[str] = None
    iface_name: Optional[str] = None
    bridge: Optional[str] = None
    vlan_tag: Optional[int] = None
    ip_addr: Optional[str] = None

    for part in str(net_val).split(","):
        if "=" not in part:
            continue
        k, v = part.split("=", 1)
        k = k.strip().lower()
        v = v.strip()
        if k in ("hwaddr", "macaddr") or (
            k in ("virtio", "e1000", "e1000e", "vmxnet3", "rtl8139") and MAC_RE.match(v)
        ):
            mac = normalize_mac(v)
        elif k == "name":
            iface_name = v
        elif k == "bridge":
            bridge = v
        elif k == "tag" and v.isdigit():
            vlan_tag = int(v)
        elif k == "ip" and v not in ("dhcp", "manual", "auto"):
            raw_ip = v.split("/", 1)[0].strip()
            if "." in raw_ip:
                ip_addr = raw_ip

    if not mac:
        return None

    ips = (
        [DiscoveredIP(ip_address=ip_addr, vlan_tag=vlan_tag, allocation_type="static")]
        if ip_addr
        else []
    )
    return DiscoveredInterface(
        mac_address=mac,
        interface_name=iface_name or bridge or "eth0",
        ip_addresses=ips,
    )


class ProxmoxCollector(BaseCollector):
    name = "proxmox"

    def __init__(
        self,
        settings: Settings | None = None,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self._client = client

    def is_enabled(self) -> bool:
        return bool(
            self.settings.proxmox_enabled
            and self.settings.proxmox_url
            and self.settings.proxmox_token_id
            and self.settings.proxmox_token_secret
        )

    def _build_client(self) -> httpx.AsyncClient:
        token = f"PVEAPIToken={self.settings.proxmox_token_id}={self.settings.proxmox_token_secret}"
        return httpx.AsyncClient(
            base_url=self.settings.proxmox_url.rstrip("/"),
            headers={"Authorization": token},
            verify=self.settings.proxmox_verify_ssl,
            timeout=10.0,
        )

    async def _fetch_guest_config(
        self, client: httpx.AsyncClient, node: str, rtype: str, vmid: Any
    ) -> dict[str, Any]:
        if not node or not vmid:
            return {}
        try:
            resp = await client.get(f"/api2/json/nodes/{node}/{rtype}/{vmid}/config")
            if resp.status_code == 200:
                return resp.json().get("data", {}) or {}
        except Exception:
            pass
        return {}

    async def _fetch_node_ips(
        self, client: httpx.AsyncClient, node: str
    ) -> list[DiscoveredIP]:
        if not node:
            return []
        try:
            resp = await client.get(f"/api2/json/nodes/{node}/network")
            if resp.status_code != 200:
                return []
            ips: list[DiscoveredIP] = []
            for item in resp.json().get("data", []) or []:
                addr = item.get("address")
                if addr and "." in str(addr):
                    ip_clean = str(addr).split("/", 1)[0].strip()
                    ips.append(DiscoveredIP(ip_address=ip_clean, allocation_type="static"))
            return ips
        except Exception:
            return []

    async def collect(self) -> DiscoveryResult:
        result = DiscoveryResult(source=self.name)
        if not self.is_enabled() and self._client is None:
            return result

        owns_client = self._client is None
        client = self._client or self._build_client()
        try:
            resp = await client.get("/api2/json/cluster/resources")
            resp.raise_for_status()
            payload: dict[str, Any] = resp.json()
            items = payload.get("data", [])

            guest_items = [i for i in items if i.get("type") in ("qemu", "lxc")]
            node_items = [i for i in items if i.get("type") == "node"]

            guest_configs, node_ips_list = await asyncio.gather(
                asyncio.gather(
                    *[
                        self._fetch_guest_config(
                            client, i.get("node", ""), i.get("type", ""), i.get("vmid")
                        )
                        for i in guest_items
                    ]
                ),
                asyncio.gather(
                    *[self._fetch_node_ips(client, i.get("node", "")) for i in node_items]
                ),
            )

            for item, node_ips in zip(node_items, node_ips_list):
                status_raw = str(item.get("status", "unknown")).lower()
                is_online = status_raw in ("online", "running")
                host = item.get("node") or item.get("id", "pve-node")
                ifaces = (
                    [
                        DiscoveredInterface(
                            mac_address="",
                            interface_name="vmbr0",
                            ip_addresses=node_ips,
                        )
                    ]
                    if node_ips
                    else []
                )
                result.nodes.append(
                    DiscoveredNode(
                        hostname=host,
                        node_type="hypervisor",
                        os_guess="Proxmox VE",
                        is_online=is_online,
                        status="online" if is_online else "offline",
                        interfaces=ifaces,
                    )
                )

            for item, cfg in zip(guest_items, guest_configs):
                rtype = item.get("type")
                guest_type = "vm" if rtype == "qemu" else "lxc"
                status_raw = str(item.get("status", "unknown")).lower()
                is_online = status_raw in ("online", "running")
                parent_host = item.get("node")
                vmid = item.get("vmid")
                name = item.get("name") or f"{guest_type}-{vmid}"

                ostype = str(cfg.get("ostype", "")).lower()
                os_label = PROXMOX_OS_MAP.get(ostype)
                os_guess = (
                    f"{os_label} ({guest_type.upper()} {vmid})"
                    if os_label and vmid
                    else (os_label or (f"Proxmox {guest_type.upper()} (ID {vmid})" if vmid else None))
                )

                ifaces: list[DiscoveredInterface] = []
                bridge_label = "vmbr0"
                for k, v in cfg.items():
                    if NET_KEY_RE.match(str(k)):
                        parsed_ifc = _parse_net_entry(str(v))
                        if parsed_ifc:
                            ifaces.append(parsed_ifc)
                        m_br = re.search(r"bridge=([^,]+)", str(v))
                        if m_br:
                            bridge_label = m_br.group(1)

                vendor = lookup_oui(ifaces[0].mac_address) if ifaces else (
                    "Proxmox Server Solutions" if guest_type == "lxc" else "QEMU / KVM"
                )
                result.nodes.append(
                    DiscoveredNode(
                        hostname=name,
                        node_type=guest_type,
                        parent_hostname=parent_host,
                        vendor_oui=vendor,
                        os_guess=os_guess,
                        is_online=is_online,
                        status="online" if is_online else "offline",
                        interfaces=ifaces,
                    )
                )
                if parent_host:
                    result.links.append(
                        DiscoveredLink(
                            source_hostname=parent_host,
                            target_hostname=name,
                            link_type="virtual_bridge",
                            port_label=bridge_label,
                            speed_label="10GbE",
                        )
                    )
        except Exception as exc:
            logger.warning("Proxmox collector error: %s", exc)
            result.warnings.append(str(exc))
        finally:
            if owns_client:
                await client.aclose()

        return result
