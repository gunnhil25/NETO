import httpx
import pytest

from app.collectors.snmp_switch import (
    OID_DOT1D_BASE_PORT_IFINDEX,
    OID_DOT1Q_TP_FDB_PORT,
    OID_IF_DESCR,
    SnmpSwitchCollector,
)
from app.collectors.unifi import UniFiCollector
from app.config import Settings


@pytest.mark.asyncio
async def test_snmp_switch_collector_maps_qbridge_ports() -> None:
    async def mock_walk(oid: str) -> list[tuple[str, str]]:
        if oid == OID_IF_DESCR:
            return [
                (f"{OID_IF_DESCR}.4", "gi4"),
                (f"{OID_IF_DESCR}.8", "gi8"),
            ]
        if oid == OID_DOT1D_BASE_PORT_IFINDEX:
            return [
                (f"{OID_DOT1D_BASE_PORT_IFINDEX}.104", "4"),
                (f"{OID_DOT1D_BASE_PORT_IFINDEX}.108", "8"),
            ]
        if oid == OID_DOT1Q_TP_FDB_PORT:
            # VLAN 30, MAC 18:31:BF:77:88:01 (24.49.191.119.136.1) -> bridge port 108
            return [
                (f"{OID_DOT1Q_TP_FDB_PORT}.30.24.49.191.119.136.1", "108"),
                (f"{OID_DOT1Q_TP_FDB_PORT}.10.120.138.32.170.1.16", "104"),
            ]
        return []

    collector = SnmpSwitchCollector(
        Settings(snmp_enabled=True, snmp_host="10.10.10.2"),
        walk_fn=mock_walk,
        switch_hostname="core-sw-24p",
    )
    res = await collector.collect()

    assert res.source == "snmp_switch"
    assert len(res.nodes) == 2
    assert len(res.links) == 2

    ws = next(n for n in res.nodes if n.interfaces[0].mac_address == "18:31:BF:77:88:01")
    assert ws.interfaces[0].switch_port == "gi8"
    assert ws.vendor_oui == "ASUSTek Computer"

    link_ws = next(l for l in res.links if l.target_mac == "18:31:BF:77:88:01")
    assert link_ws.source_hostname == "core-sw-24p"
    assert link_ws.port_label == "gi8"
    assert link_ws.link_type == "ethernet"


@pytest.mark.asyncio
async def test_unifi_collector_maps_aps_and_wifi_clients() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/s/default/stat/device":
            return httpx.Response(
                200,
                json={
                    "data": [
                        {
                            "mac": "78:8a:20:aa:01:10",
                            "name": "ap-study",
                            "type": "uap",
                            "ip": "10.10.10.10",
                            "state": 1,
                        }
                    ]
                },
            )
        if request.url.path == "/api/s/default/stat/sta":
            return httpx.Response(
                200,
                json={
                    "data": [
                        {
                            "mac": "ac:de:48:33:44:55",
                            "name": "macbook-pro",
                            "ip": "10.10.30.55",
                            "ap_mac": "78:8a:20:aa:01:10",
                            "essid": "Homelab-5G",
                            "rssi": -52,
                            "is_wired": False,
                        }
                    ]
                },
            )
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport, base_url="https://unifi.local:8443") as client:
        collector = UniFiCollector(Settings(unifi_enabled=True), client=client)
        res = await collector.collect()

    assert res.source == "unifi"
    assert len(res.nodes) == 2
    assert len(res.links) == 1

    mbp = next(n for n in res.nodes if n.hostname == "macbook-pro")
    assert mbp.interfaces[0].ssid == "Homelab-5G"
    assert mbp.interfaces[0].rssi == -52
    assert mbp.interfaces[0].ap_bssid == "78:8A:20:AA:01:10"

    wifi_link = res.links[0]
    assert wifi_link.source_hostname == "ap-study"
    assert wifi_link.link_type == "wifi"
    assert "-52 dBm" in (wifi_link.port_label or "")
