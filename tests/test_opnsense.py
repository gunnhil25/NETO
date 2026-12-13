import httpx
import pytest

from app.collectors.opnsense import OPNsenseCollector
from app.config import Settings


@pytest.mark.asyncio
async def test_opnsense_collector_parses_arp_dhcp_unbound() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/diagnostics/interface/getArp":
            return httpx.Response(
                200,
                json=[
                    {
                        "mac": "18:31:bf:77:88:01",
                        "ip": "10.10.30.50",
                        "intf": "igb0_vlan30",
                        "hostname": "?",
                    },
                    {
                        "mac": "0c:c4:7a:90:10:05",
                        "ip": "10.10.20.5",
                        "intf": "igb0.20",
                        "hostname": "truenas-01",
                    },
                    {
                        "mac": "0c:c4:7a:90:10:05",
                        "ip": "10.10.10.5",
                        "intf": "igb0.10",
                        "hostname": "truenas-01",
                    },
                ],
            )
        if request.url.path == "/api/dhcpv4/leases/searchLease":
            return httpx.Response(
                200,
                json={
                    "rows": [
                        {
                            "mac": "18:31:bf:77:88:01",
                            "address": "10.10.30.50",
                            "hostname": "workstation-dev",
                        }
                    ]
                },
            )
        if request.url.path == "/api/unbound/settings/searchHostOverride":
            return httpx.Response(
                200,
                json={
                    "rows": [
                        {
                            "hostname": "truenas",
                            "domain": "lab.home.arpa",
                            "server": "10.10.20.5",
                        }
                    ]
                },
            )
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport, base_url="https://opnsense.local") as client:
        collector = OPNsenseCollector(Settings(opnsense_enabled=True), client=client)
        result = await collector.collect()

    assert result.source == "opnsense"
    assert not result.warnings
    assert len(result.nodes) == 2

    ws = next(n for n in result.nodes if n.hostname == "workstation-dev")
    assert ws.vendor_oui == "ASUSTek Computer"
    assert ws.interfaces[0].ip_addresses[0].vlan_tag == 30
    assert ws.interfaces[0].ip_addresses[0].allocation_type == "dhcp"

    nas = next(n for n in result.nodes if n.hostname == "truenas-01")
    assert len(nas.interfaces[0].ip_addresses) == 2
    ips = {ip.ip_address: ip for ip in nas.interfaces[0].ip_addresses}
    assert ips["10.10.20.5"].vlan_tag == 20
    assert ips["10.10.20.5"].dns_name == "truenas.lab.home.arpa"
    assert ips["10.10.10.5"].vlan_tag == 10


@pytest.mark.asyncio
async def test_opnsense_collector_supports_dnsmasq_dhcp() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/diagnostics/interface/getArp":
            return httpx.Response(
                200,
                json=[
                    {
                        "mac": "18:31:bf:77:88:01",
                        "ip": "10.32.0.50",
                        "intf": "igb0_vlan32",
                        "hostname": "?",
                    },
                    {
                        "mac": "bc:24:11:aa:bb:cc",
                        "ip": "10.32.0.110",
                        "intf": "igb0_vlan32",
                        "hostname": "?",
                    },
                ],
            )
        if request.url.path == "/api/dnsmasq/leases/search":
            return httpx.Response(
                200,
                json={
                    "rows": [
                        {
                            "hwaddr": "18:31:bf:77:88:01",
                            "address": "10.32.0.50",
                            "hostname": "gaming-pc",
                            "is_reserved": "0",
                        },
                        {
                            "hwaddr": "bc:24:11:aa:bb:cc",
                            "address": "10.32.0.110",
                            "hostname": "neto-lxc",
                            "is_reserved": "1",
                        },
                    ]
                },
            )
        if request.url.path == "/api/dnsmasq/settings/searchHost":
            return httpx.Response(
                200,
                json={
                    "rows": [
                        {
                            "host": "neto-lxc",
                            "domain": "home.arpa",
                            "ip": "10.32.0.110",
                            "hwaddr": "bc:24:11:aa:bb:cc",
                        }
                    ]
                },
            )
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport, base_url="https://opnsense.local") as client:
        collector = OPNsenseCollector(Settings(opnsense_enabled=True), client=client)
        result = await collector.collect()

    assert not result.warnings
    assert len(result.nodes) == 2

    pc = next(n for n in result.nodes if n.hostname == "gaming-pc")
    assert pc.interfaces[0].ip_addresses[0].allocation_type == "dhcp"

    neto = next(n for n in result.nodes if n.hostname == "neto-lxc")
    assert neto.interfaces[0].ip_addresses[0].allocation_type == "static"
    assert neto.interfaces[0].ip_addresses[0].dns_name == "neto-lxc.home.arpa"


@pytest.mark.asyncio
async def test_opnsense_collector_26_7_snake_case_endpoints() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        # Simulate OPNsense 25.7+/26.7 rejecting camelCase with 403 Forbidden
        if request.url.path in (
            "/api/diagnostics/interface/getArp",
            "/api/unbound/settings/searchHostOverride",
            "/api/dhcpv4/leases/searchLease",
        ):
            return httpx.Response(403, json={"message": "Forbidden"})
        if request.url.path == "/api/diagnostics/interface/get_arp":
            return httpx.Response(
                200,
                json=[
                    {
                        "mac": "ec:f4:bb:30:40:10",
                        "ip": "10.32.0.10",
                        "intf": "vtnet0",
                        "hostname": "?",
                    }
                ],
            )
        if request.url.path == "/api/dnsmasq/leases/search":
            return httpx.Response(
                200,
                json={
                    "rows": [
                        {
                            "hwaddr": "ec:f4:bb:30:40:10",
                            "address": "10.32.0.10",
                            "hostname": "pve-01",
                            "is_reserved": "1",
                        }
                    ]
                },
            )
        if request.url.path == "/api/unbound/settings/search_host_override":
            return httpx.Response(
                200,
                json={
                    "rows": [
                        {
                            "hostname": "pve-01",
                            "domain": "home.arpa",
                            "server": "10.32.0.10",
                        }
                    ]
                },
            )
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport, base_url="https://opnsense.local") as client:
        collector = OPNsenseCollector(Settings(opnsense_enabled=True), client=client)
        result = await collector.collect()

    assert not result.warnings
    assert len(result.nodes) == 1
    assert result.nodes[0].hostname == "pve-01"
    assert result.nodes[0].interfaces[0].ip_addresses[0].dns_name == "pve-01.home.arpa"
