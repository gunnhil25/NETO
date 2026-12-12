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
