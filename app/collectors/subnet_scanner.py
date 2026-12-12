from __future__ import annotations

import asyncio
import ipaddress
import logging
import platform
import socket
from typing import Optional

from app.collectors.base import (
    BaseCollector,
    DiscoveredInterface,
    DiscoveredIP,
    DiscoveredNode,
    DiscoveredVlan,
    DiscoveryResult,
)
from app.config import Settings, get_settings

logger = logging.getLogger(__name__)

SCAN_PORTS = [22, 53, 80, 443, 445, 3389, 8000, 8006, 8080, 8123, 8443]
VLAN_COLORS = ["#38bdf8", "#34d399", "#a78bfa", "#fbbf24", "#f472b6", "#fb7185"]


def _synthetic_mac(ip: str) -> str:
    octets = [int(p) for p in ip.split(".")]
    return f"00:00:{octets[0]:02X}:{octets[1]:02X}:{octets[2]:02X}:{octets[3]:02X}"


def _guess_node_type(ip: str, open_ports: set[int]) -> str:
    if 8006 in open_ports:
        return "hypervisor"
    if ip.endswith(".1") and (53 in open_ports or 443 in open_ports or 80 in open_ports):
        return "router"
    if 445 in open_ports or 8000 in open_ports or 9000 in open_ports:
        return "server"
    return "client"


class SubnetScannerCollector(BaseCollector):
    name = "subnet_scanner"

    def __init__(
        self,
        settings: Settings | None = None,
        cidrs_override: list[str] | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self._cidrs_override = cidrs_override

    def is_enabled(self) -> bool:
        if self._cidrs_override:
            return True
        return bool(
            self.settings.subnet_scan_enabled and self.settings.subnet_scan_cidr_list
        )

    async def _tcp_check(self, ip: str, port: int, timeout: float = 0.35) -> bool:
        try:
            _, writer = await asyncio.wait_for(
                asyncio.open_connection(ip, port), timeout=timeout
            )
            writer.close()
            try:
                await writer.wait_closed()
            except Exception:
                pass
            return True
        except Exception:
            return False

    async def _ping_check(self, ip: str) -> bool:
        is_win = platform.system().lower() == "windows"
        args = ["ping", "-n", "1", "-w", "400", ip] if is_win else ["ping", "-c", "1", "-W", "1", ip]
        try:
            proc = await asyncio.create_subprocess_exec(
                *args,
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL,
            )
            await asyncio.wait_for(proc.wait(), timeout=1.5)
            return proc.returncode == 0
        except Exception:
            return False

    async def _reverse_dns(self, ip: str) -> Optional[str]:
        def _lookup() -> Optional[str]:
            try:
                host, _, _ = socket.gethostbyaddr(ip)
                return host
            except Exception:
                return None

        return await asyncio.to_thread(_lookup)

    async def _probe_host(
        self, sem: asyncio.Semaphore, ip: str, vlan_tag: Optional[int]
    ) -> Optional[DiscoveredNode]:
        async with sem:
            port_results = await asyncio.gather(
                *[self._tcp_check(ip, p) for p in SCAN_PORTS],
                return_exceptions=True,
            )
            open_ports = {
                p for p, ok in zip(SCAN_PORTS, port_results) if ok is True
            }
            alive = bool(open_ports) or await self._ping_check(ip)
            if not alive:
                return None

            rdns = await self._reverse_dns(ip)
            hostname = (rdns.split(".")[0] if rdns else f"host-{ip.replace('.', '-')}")
            return DiscoveredNode(
                hostname=hostname,
                node_type=_guess_node_type(ip, open_ports),
                is_online=True,
                status="online",
                interfaces=[
                    DiscoveredInterface(
                        mac_address=_synthetic_mac(ip),
                        interface_name="scanned",
                        ip_addresses=[
                            DiscoveredIP(
                                ip_address=ip,
                                vlan_tag=vlan_tag,
                                allocation_type="dhcp",
                                dns_name=rdns,
                            )
                        ],
                    )
                ],
            )

    async def collect(self) -> DiscoveryResult:
        result = DiscoveryResult(source=self.name)
        cidrs = self._cidrs_override or self.settings.subnet_scan_cidr_list
        if not cidrs:
            return result

        sem = asyncio.Semaphore(96)
        for idx, raw_cidr in enumerate(cidrs):
            try:
                net = ipaddress.ip_network(raw_cidr, strict=False)
            except ValueError as exc:
                result.warnings.append(f"Invalid CIDR '{raw_cidr}': {exc}")
                continue
            if net.version != 4 or net.num_addresses > 1026:
                result.warnings.append(
                    f"Skipping '{raw_cidr}': only IPv4 subnets up to /22 are supported."
                )
                continue

            parts = str(net.network_address).split(".")
            inferred_tag = int(parts[2]) if parts[2].isdigit() and 1 <= int(parts[2]) <= 4094 else (100 + idx)
            gw_ip = str(ipaddress.IPv4Address(int(net.network_address) + 1))
            result.vlans.append(
                DiscoveredVlan(
                    vlan_tag=inferred_tag,
                    name=f"Subnet {net}",
                    cidr=str(net),
                    gateway_ip=gw_ip,
                    color_hex=VLAN_COLORS[idx % len(VLAN_COLORS)],
                )
            )

            hosts = [str(ip) for ip in net.hosts()]
            found = await asyncio.gather(
                *[self._probe_host(sem, ip, inferred_tag) for ip in hosts],
                return_exceptions=True,
            )
            for item in found:
                if isinstance(item, DiscoveredNode):
                    result.nodes.append(item)

        return result
