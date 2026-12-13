from __future__ import annotations

import asyncio
import ipaddress
import logging
import re
import socket
from typing import Any, Optional

import httpx

from app.collectors.base import (
    BaseCollector,
    DiscoveredInterface,
    DiscoveredIP,
    DiscoveredLink,
    DiscoveredNode,
    DiscoveredVlan,
    DiscoveryResult,
    lookup_oui,
    normalize_mac,
)
from app.config import Settings, get_settings

logger = logging.getLogger(__name__)

VLAN_IFACE_RE = re.compile(r"(?:vlan|\.)(\d{1,4})$", re.IGNORECASE)
VLAN_COLORS = ["#38bdf8", "#34d399", "#a78bfa", "#fbbf24", "#f472b6", "#fb7185"]


def _infer_vlan_tag(intf: str | None, ip: str) -> Optional[int]:
    if intf:
        m = VLAN_IFACE_RE.search(intf.strip())
        if m:
            return int(m.group(1))
    parts = ip.split(".")
    if len(parts) == 4 and parts[2].isdigit():
        octet = int(parts[2])
        if 1 <= octet <= 4094:
            return octet
    return None


def _guess_node_type_from_hints(hostname: str, vendor: Optional[str]) -> str:
    h = hostname.lower()
    v = (vendor or "").lower()
    if any(k in h for k in ("proxmox", "pve", "esxi", "xcp")):
        return "hypervisor"
    if any(k in h for k in ("opnsense", "pfsense", "router", "gateway")):
        return "router"
    if "ubiquiti" in v:
        if any(k in h for k in ("sw", "usw", "switch")):
            return "switch"
        if any(k in h for k in ("ap", "u6", "u7", "uap", "nano", "lite", "pro")):
            return "ap"
    if any(k in h for k in ("switch", "usw")):
        return "switch"
    if any(k in v for k in ("synology", "qnap", "super micro")) or any(
        k in h for k in ("truenas", "nas", "synology", "unraid", "plex", "jellyfin")
    ):
        return "server"
    if any(k in v for k in ("espressif", "shelly", "reolink", "philips")) or any(
        k in h for k in ("esp", "shelly", "cam", "thermostat", "plug", "sensor")
    ):
        return "iot"
    if "proxmox" in v:
        return "lxc"
    if "qemu" in v or "vmware" in v or "hyper-v" in v:
        return "vm"
    return "client"


class OPNsenseCollector(BaseCollector):
    name = "opnsense"

    def __init__(
        self,
        settings: Settings | None = None,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self._client = client

    def is_enabled(self) -> bool:
        return bool(
            self.settings.opnsense_enabled
            and self.settings.opnsense_url
            and self.settings.opnsense_api_key
            and self.settings.opnsense_api_secret
        )

    def _build_client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            base_url=self.settings.opnsense_url.rstrip("/"),
            auth=(self.settings.opnsense_api_key, self.settings.opnsense_api_secret),
            verify=self.settings.opnsense_verify_ssl,
            timeout=10.0,
        )

    async def _reverse_dns(self, ip: str) -> Optional[str]:
        if self._client is not None:
            return None

        def _lookup() -> Optional[str]:
            try:
                host, _, _ = socket.gethostbyaddr(ip)
                return host
            except Exception:
                return None

        try:
            return await asyncio.wait_for(asyncio.to_thread(_lookup), timeout=0.4)
        except Exception:
            return None

    async def collect(self) -> DiscoveryResult:
        result = DiscoveryResult(source=self.name)
        if not self.is_enabled() and self._client is None:
            return result

        owns_client = self._client is None
        client = self._client or self._build_client()
        try:
            arp_entries = await self._fetch_first_json(
                client,
                [
                    "/api/diagnostics/interface/get_arp",
                    "/api/diagnostics/interface/getArp",
                ],
            )
            if arp_entries is None:
                result.warnings.append(
                    "Failed to fetch /api/diagnostics/interface/get_arp — check URL, API key/secret, and 'Diagnostics: ARP Table' privilege."
                )
                return result

            isc_data = await self._fetch_first_json(
                client,
                [
                    "/api/dhcpv4/leases/search_lease",
                    "/api/dhcpv4/leases/searchLease",
                ],
            )
            dnsmasq_leases = await self._fetch_json(client, "/api/dnsmasq/leases/search")
            kea_leases = await self._fetch_json(client, "/api/kea/leases4/search")
            unbound_data = await self._fetch_first_json(
                client,
                [
                    "/api/unbound/settings/search_host_override",
                    "/api/unbound/settings/searchHostOverride",
                ],
            )
            dnsmasq_hosts = await self._fetch_first_json(
                client,
                [
                    "/api/dnsmasq/settings/search_host",
                    "/api/dnsmasq/settings/searchHost",
                ],
            )

            dhcp_by_mac: dict[str, dict[str, Any]] = {}
            for source_data in (isc_data, dnsmasq_leases, kea_leases):
                for row in (source_data or {}).get("rows", []):
                    raw_m = row.get("mac") or row.get("hwaddr")
                    if raw_m:
                        dhcp_by_mac[normalize_mac(raw_m)] = row

            dns_by_ip: dict[str, str] = {}
            static_macs: set[str] = set()
            for row in (unbound_data or {}).get("rows", []):
                server_ip = row.get("server")
                host = row.get("hostname")
                domain = row.get("domain")
                if server_ip and host:
                    fqdn = f"{host}.{domain}" if domain else host
                    dns_by_ip[str(server_ip).strip()] = fqdn

            for row in (dnsmasq_hosts or {}).get("rows", []):
                ip_val = row.get("ip")
                host = row.get("host") or row.get("hostname")
                domain = row.get("domain")
                raw_m = row.get("hwaddr") or row.get("mac")
                if raw_m:
                    static_macs.add(normalize_mac(raw_m))
                if ip_val and host:
                    fqdn = f"{host}.{domain}" if domain else host
                    dns_by_ip[str(ip_val).strip()] = fqdn

            nodes_by_mac: dict[str, DiscoveredNode] = {}
            seen_subnets: dict[str, int] = {}
            entries = (
                arp_entries
                if isinstance(arp_entries, list)
                else (arp_entries or {}).get("arp", [])
            )

            for entry in entries:
                raw_mac = entry.get("mac")
                ip = entry.get("ip")
                if not raw_mac or not ip:
                    continue
                mac = normalize_mac(raw_mac)
                intf = entry.get("intf") or entry.get("interface")
                lease = dhcp_by_mac.get(mac, {})
                dns_name = dns_by_ip.get(ip)

                raw_arp_host = (entry.get("hostname") or "").strip()
                if raw_arp_host in ("?", "(incomplete)"):
                    raw_arp_host = ""

                hostname = (
                    raw_arp_host
                    or (lease.get("hostname") or "").strip()
                    or (dns_name.split(".")[0] if dns_name else "")
                )
                if not hostname:
                    rdns = await self._reverse_dns(ip)
                    if rdns:
                        dns_name = dns_name or rdns
                        hostname = rdns.split(".")[0]
                    else:
                        hostname = f"host-{ip.replace('.', '-')}"

                is_reserved = str(lease.get("is_reserved", "")).lower() in (
                    "1",
                    "true",
                    "yes",
                )
                if mac in static_macs or is_reserved or not lease:
                    alloc = "static"
                else:
                    alloc = "dhcp"

                vlan_tag = _infer_vlan_tag(intf, ip)
                vendor = entry.get("manufacturer") or lookup_oui(mac)
                node_type = _guess_node_type_from_hints(hostname, vendor)

                # Track /24 subnet for VLAN auto-discovery
                try:
                    net = ipaddress.ip_network(f"{ip}/24", strict=False)
                    cidr_str = str(net)
                    if cidr_str not in seen_subnets and vlan_tag is not None:
                        seen_subnets[cidr_str] = vlan_tag
                except ValueError:
                    pass

                node = nodes_by_mac.get(mac)
                if node is None:
                    iface = DiscoveredInterface(
                        mac_address=mac,
                        interface_name=intf,
                        ip_addresses=[
                            DiscoveredIP(
                                ip_address=ip,
                                vlan_tag=vlan_tag,
                                allocation_type=alloc,
                                dns_name=dns_name,
                            )
                        ],
                    )
                    node = DiscoveredNode(
                        hostname=hostname,
                        node_type=node_type,
                        vendor_oui=vendor,
                        is_online=True,
                        status="online",
                        interfaces=[iface],
                    )
                    nodes_by_mac[mac] = node
                    result.links.append(
                        DiscoveredLink(
                            source_hostname="opnsense",
                            target_mac=mac,
                            link_type="ethernet",
                            port_label=intf or "lan",
                        )
                    )
                else:
                    existing_ips = {i.ip_address for i in node.interfaces[0].ip_addresses}
                    if ip not in existing_ips:
                        node.interfaces[0].ip_addresses.append(
                            DiscoveredIP(
                                ip_address=ip,
                                vlan_tag=vlan_tag,
                                allocation_type=alloc,
                                dns_name=dns_name,
                            )
                        )

            for idx, (cidr_str, tag) in enumerate(seen_subnets.items()):
                net = ipaddress.ip_network(cidr_str, strict=False)
                gw_ip = str(ipaddress.IPv4Address(int(net.network_address) + 1))
                result.vlans.append(
                    DiscoveredVlan(
                        vlan_tag=tag,
                        name=f"VLAN {tag}",
                        cidr=cidr_str,
                        gateway_ip=gw_ip,
                        color_hex=VLAN_COLORS[idx % len(VLAN_COLORS)],
                    )
                )

            result.nodes = list(nodes_by_mac.values())
        except Exception as exc:
            logger.warning("OPNsense collector error: %s", exc)
            result.warnings.append(str(exc))
        finally:
            if owns_client:
                await client.aclose()

        return result

    async def _fetch_first_json(
        self, client: httpx.AsyncClient, paths: list[str]
    ) -> Any:
        for path in paths:
            data = await self._fetch_json(client, path)
            if data is not None:
                return data
        return None

    async def _fetch_json(self, client: httpx.AsyncClient, path: str) -> Any:
        try:
            resp = await client.get(path)
            resp.raise_for_status()
            return resp.json()
        except Exception as exc:
            logger.debug("OPNsense endpoint %s failed: %s", path, exc)
            return None
