from __future__ import annotations

from datetime import datetime, timezone

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.collectors.base import (
    DiscoveredInterface,
    DiscoveredIP,
    DiscoveredNode,
    DiscoveryResult,
    is_locally_administered_mac,
)
from app.collectors.docker_host import DockerHostCollector
from app.collectors.reverse_proxy import (
    parse_cloudflare_tunnel_yaml,
    parse_nginx_config,
)
from app.config import Settings
from app.models import Interface, IpAddress, Node, Vlan
from app.scheduler import reconcile_result


def test_mac_randomization_laa_bit_detection() -> None:
    assert is_locally_administered_mac("F6:5C:89:99:11:22") is True
    assert is_locally_administered_mac("2A:4F:11:88:32:09") is True
    assert is_locally_administered_mac("02:00:00:00:00:01") is True
    assert is_locally_administered_mac("18:31:BF:77:88:01") is False
    assert is_locally_administered_mac("74:83:C2:11:22:02") is False


@pytest.mark.asyncio
async def test_blast_radius_node_and_switch_port(client: AsyncClient) -> None:
    await client.post("/api/discovery/seed-demo?reset=true")
    topo = (await client.get("/api/topology")).json()

    pve = next(n for n in topo["nodes"] if n["hostname"] == "pve-01")
    res_pve = await client.get(f"/api/analysis/blast-radius/{pve['id']}")
    assert res_pve.status_code == 200
    blast_pve = res_pve.json()
    # 5 guest VMs/LXCs must be impacted
    assert len(blast_pve["affected_node_ids"]) == 5
    assert any(s["domain"] == "grafana.skynet5045.uk" for s in blast_pve["affected_services"])

    # Port-level blast radius on core switch gi4 (ap-study -> macbook-pro)
    sw = next(n for n in topo["nodes"] if n["hostname"] == "core-sw-24p")
    res_port = await client.get(f"/api/analysis/blast-radius/{sw['id']}?switch_port=gi4")
    assert res_port.status_code == 200
    blast_port = res_port.json()
    affected_hosts = {
        n["hostname"]
        for n in topo["nodes"]
        if n["id"] in blast_port["affected_node_ids"]
    }
    assert affected_hosts == {"ap-study", "macbook-pro"}


@pytest.mark.asyncio
async def test_ipam_heatmap_and_collision_guard(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    await client.post("/api/discovery/seed-demo?reset=true")
    res = await client.get("/api/ipam/heatmap")
    assert res.status_code == 200
    heatmaps = res.json()
    assert len(heatmaps) == 5

    vlan20 = next(h for h in heatmaps if h["vlan_tag"] == 20)
    assert len(vlan20["cells"]) == 256
    assert vlan20["next_free_static"] is not None
    assert vlan20["conflict_ips"] == []

    # Inject a second MAC claiming static IP 10.10.20.10 to trigger collision guard
    other_node = Node(hostname="rogue-spoof", node_type="client")
    db_session.add(other_node)
    await db_session.flush()
    other_iface = Interface(node_id=other_node.id, mac_address="AA:BB:CC:DD:EE:FF")
    db_session.add(other_iface)
    await db_session.flush()
    v20_row = (
        await db_session.execute(select(Vlan).where(Vlan.vlan_tag == 20))
    ).scalar_one()
    db_session.add(
        IpAddress(
            interface_id=other_iface.id,
            vlan_id=v20_row.id,
            ip_address="10.10.20.10",
            allocation_type="dhcp",
        )
    )
    await db_session.commit()

    res2 = await client.get("/api/ipam/heatmap")
    vlan20_after = next(h for h in res2.json() if h["vlan_tag"] == 20)
    assert "10.10.20.10" in vlan20_after["conflict_ips"]


@pytest.mark.asyncio
async def test_triage_and_trust_update(client: AsyncClient) -> None:
    await client.post("/api/discovery/seed-demo?reset=true")
    triage = (await client.get("/api/triage")).json()
    hosts = {n["hostname"] for n in triage}
    assert "iphone-guest" in hosts
    assert "unknown-pixel-7a" in hosts

    rogue = next(n for n in triage if n["hostname"] == "unknown-pixel-7a")
    upd = await client.patch(
        f"/api/nodes/{rogue['id']}/trust", json={"trust_status": "quarantined"}
    )
    assert upd.status_code == 200
    assert upd.json()["trust_status"] == "quarantined"


@pytest.mark.asyncio
async def test_firewall_matrix_and_snapshot_diff(client: AsyncClient) -> None:
    await client.post("/api/discovery/seed-demo?reset=true")
    fw = (await client.get("/api/firewall/matrix")).json()
    assert len(fw["vlans"]) == 5
    assert len(fw["rules"]) >= 10

    snaps = (await client.get("/api/snapshots")).json()
    assert len(snaps) == 1
    diff = (await client.get(f"/api/snapshots/{snaps[0]['id']}/diff")).json()
    assert any(n["hostname"] == "unknown-pixel-7a" for n in diff["added_nodes"])
    assert any(
        n["hostname"] == "reolink-front-cam" and n["new_status"] == "offline"
        for n in diff["status_changed_nodes"]
    )

    new_snap = await client.post("/api/snapshots", json={"label": "Post-Check"})
    assert new_snap.status_code == 201


def test_reverse_proxy_parsers() -> None:
    nginx_cfg = """
    server {
        listen 443 ssl;
        server_name jellyfin.home.arpa media.home.arpa;
        proxy_pass http://10.10.20.21:8096;
    }
    """
    n_routes = parse_nginx_config(nginx_cfg)
    assert len(n_routes) == 2
    assert n_routes[0].domain == "jellyfin.home.arpa"
    assert n_routes[0].tls_enabled is True

    cf_yaml = """
    tunnel: homelab-tunnel
    ingress:
      - hostname: grafana.skynet5045.uk
        service: http://10.10.20.23:3000
      - service: http_status:404
    """
    c_routes = parse_cloudflare_tunnel_yaml(cf_yaml)
    assert len(c_routes) == 1
    assert c_routes[0].provider == "cloudflare_tunnel"
    assert c_routes[0].is_external is True


@pytest.mark.asyncio
async def test_docker_host_collector() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/containers/json":
            return httpx.Response(
                200,
                json=[
                    {
                        "Id": "abc123def4567890",
                        "Names": ["/neto-app"],
                        "Image": "neto:latest",
                        "State": "running",
                        "Ports": [{"PublicPort": 8000, "PrivatePort": 8000, "Type": "tcp"}],
                        "Labels": {"com.docker.compose.project": "neto"},
                    }
                ],
            )
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport, base_url="http://docker.local") as ac:
        col = DockerHostCollector(Settings(docker_enabled=True), client=ac, host_override="docker-host-vm")
        res = await col.collect()

    assert len(res.containers) == 1
    assert res.containers[0].name == "neto-app"
    assert res.containers[0].ports == ["8000->8000/tcp"]


@pytest.mark.asyncio
async def test_drift_detection_mac_ip_conflict_and_vlan_hop(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    await client.post("/api/discovery/seed-demo?reset=true")
    # Spoof static IP 10.10.20.5 (truenas-01) from a different MAC, and hop existing MAC to VLAN 30
    res = DiscoveryResult(
        source="opnsense",
        nodes=[
            DiscoveredNode(
                hostname="spoof-host",
                interfaces=[
                    DiscoveredInterface(
                        mac_address="DE:AD:BE:EF:00:01",
                        ip_addresses=[
                            DiscoveredIP(ip_address="10.10.20.5", vlan_tag=20, allocation_type="dhcp")
                        ],
                    )
                ],
            ),
            DiscoveredNode(
                hostname="esp32-thermostat",
                interfaces=[
                    DiscoveredInterface(
                        mac_address="30:AE:A4:40:10:11",
                        ip_addresses=[
                            DiscoveredIP(ip_address="10.10.30.99", vlan_tag=30, allocation_type="dhcp")
                        ],
                    )
                ],
            ),
        ],
    )
    _, _, events = await reconcile_result(db_session, res, datetime.now(timezone.utc))
    ev_types = {e.event_type for e in events}
    assert "mac_ip_conflict" in ev_types
    assert "vlan_hop" in ev_types


@pytest.mark.asyncio
async def test_subnet_scanner_collector_and_api_run(
    client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.collectors.latency_prober import LatencyProber
    from app.collectors.service_prober import AsyncServiceProber
    from app.collectors.subnet_scanner import SubnetScannerCollector

    async def fake_tcp_check(self, ip: str, port: int, timeout: float = 0.35) -> bool:
        return (ip == "10.32.0.1" and port == 443) or (ip == "10.32.0.10" and port == 8006)

    async def fake_ping_check(self, ip: str) -> bool:
        return ip == "10.32.0.25"

    async def fake_rdns(self, ip: str):
        return {"10.32.0.1": "opnsense.lan", "10.32.0.10": "pve-01.lan"}.get(ip)

    async def fake_probe_collect(self):
        return DiscoveryResult(source="service_prober")

    async def fake_latency_probe(self, db):
        return 0

    monkeypatch.setattr(SubnetScannerCollector, "_tcp_check", fake_tcp_check)
    monkeypatch.setattr(SubnetScannerCollector, "_ping_check", fake_ping_check)
    monkeypatch.setattr(SubnetScannerCollector, "_reverse_dns", fake_rdns)
    monkeypatch.setattr(AsyncServiceProber, "collect", fake_probe_collect)
    monkeypatch.setattr(LatencyProber, "probe_core_links", fake_latency_probe)

    res = await client.post(
        "/api/discovery/run", json={"subnet_cidrs": ["10.32.0.0/29"]}
    )
    assert res.status_code == 200
    body = res.json()
    assert "subnet_scanner" in body["sources_run"]
    assert body["nodes_upserted"] == 1  # .1 is in /29 (.1-.6); .10 and .25 are outside

    # Re-run on /24 to catch .1, .10, and .25
    res2 = await client.post(
        "/api/discovery/run", json={"subnet_cidrs": ["10.32.0.0/24"]}
    )
    assert res2.status_code == 200
    assert res2.json()["nodes_upserted"] == 3

    topo2 = (await client.get("/api/topology")).json()
    by_host = {n["hostname"]: n for n in topo2["nodes"]}
    assert by_host["opnsense"]["node_type"] == "router"
    assert by_host["pve-01"]["node_type"] == "hypervisor"
    assert "host-10-32-0-25" in by_host

    status = (await client.get("/api/discovery/status")).json()
    assert "subnet_scanner" in status["collectors"]
    assert status["nodes_upserted"] == 3


@pytest.mark.asyncio
async def test_collector_config_db_persistence_and_test_endpoint(
    client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Save OPNsense config via WebGUI API
    put_res = await client.put(
        "/api/collectors/config/opnsense",
        json={
            "enabled": True,
            "config": {
                "opnsense_url": "https://10.10.10.1",
                "opnsense_api_key": "my-api-key",
                "opnsense_api_secret": "super-secret-value",
                "opnsense_verify_ssl": False,
            },
        },
    )
    assert put_res.status_code == 200
    configs = put_res.json()["configs"]
    assert configs["opnsense"]["enabled"] is True
    assert configs["opnsense"]["source"] == "db"
    # Secret must be masked on read
    assert configs["opnsense"]["config"]["opnsense_api_secret"] == "********"
    assert configs["opnsense"]["has_secrets"]["opnsense_api_secret"] is True

    # Updating without re-entering secret preserves the stored secret
    put_res2 = await client.put(
        "/api/collectors/config/opnsense",
        json={
            "enabled": True,
            "config": {
                "opnsense_url": "https://10.10.10.254",
                "opnsense_api_key": "my-api-key",
                "opnsense_api_secret": "********",
            },
        },
    )
    assert put_res2.status_code == 200
    assert put_res2.json()["configs"]["opnsense"]["has_secrets"]["opnsense_api_secret"] is True

    status = (await client.get("/api/discovery/status")).json()
    assert status["collectors"]["opnsense"] is True

    # Test connection endpoint for subnet_scanner with mocked probes
    from app.collectors.subnet_scanner import SubnetScannerCollector

    async def fake_tcp(self, ip: str, port: int, timeout: float = 0.35) -> bool:
        return ip == "10.32.0.1" and port == 443

    async def fake_ping(self, ip: str) -> bool:
        return False

    async def fake_rdns(self, ip: str):
        return "gw.lan" if ip == "10.32.0.1" else None

    monkeypatch.setattr(SubnetScannerCollector, "_tcp_check", fake_tcp)
    monkeypatch.setattr(SubnetScannerCollector, "_ping_check", fake_ping)
    monkeypatch.setattr(SubnetScannerCollector, "_reverse_dns", fake_rdns)

    test_res = await client.post(
        "/api/collectors/test/subnet_scanner",
        json={"enabled": True, "config": {"subnet_scan_cidrs": "10.32.0.0/29"}},
    )
    assert test_res.status_code == 200
    t_body = test_res.json()
    assert t_body["ok"] is True
    assert t_body["nodes_found"] == 1


@pytest.mark.asyncio
async def test_first_run_setup_flow(
    client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Fresh DB starts with setup_completed = false
    st0 = (await client.get("/api/setup/status")).json()
    assert st0["setup_completed"] is False

    from app.collectors.latency_prober import LatencyProber
    from app.collectors.service_prober import AsyncServiceProber
    from app.collectors.subnet_scanner import SubnetScannerCollector

    async def fake_tcp(self, ip: str, port: int, timeout: float = 0.35) -> bool:
        return ip == "10.32.0.1" and port == 443

    async def fake_ping(self, ip: str) -> bool:
        return False

    async def fake_rdns(self, ip: str):
        return "router.lan" if ip == "10.32.0.1" else None

    async def fake_probe(self):
        return DiscoveryResult(source="service_prober")

    async def fake_lat(self, db):
        return 0

    monkeypatch.setattr(SubnetScannerCollector, "_tcp_check", fake_tcp)
    monkeypatch.setattr(SubnetScannerCollector, "_ping_check", fake_ping)
    monkeypatch.setattr(SubnetScannerCollector, "_reverse_dns", fake_rdns)
    monkeypatch.setattr(AsyncServiceProber, "collect", fake_probe)
    monkeypatch.setattr(LatencyProber, "probe_core_links", fake_lat)

    comp = await client.post(
        "/api/setup/complete",
        json={
            "collectors": [
                {
                    "name": "subnet_scanner",
                    "enabled": True,
                    "config": {"subnet_scan_cidrs": "10.32.0.0/29"},
                }
            ],
            "run_scan": True,
            "load_demo": False,
        },
    )
    assert comp.status_code == 200
    body = comp.json()
    assert body["status"] == "ok"
    assert body["scan_summary"]["nodes_upserted"] == 1

    st1 = (await client.get("/api/setup/status")).json()
    assert st1["setup_completed"] is True
    assert st1["has_nodes"] is True
    assert "subnet_scanner" in st1["enabled_collectors"]


@pytest.mark.asyncio
async def test_proxmox_opnsense_merge_and_trust_all(
    client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    from app.collectors.base import DiscoveredLink

    # 1. Proxmox discovers pve + lxc neto (with MAC BC:24:11:10:20:30)
    pve_res = DiscoveryResult(
        source="proxmox",
        nodes=[
            DiscoveredNode(
                hostname="pve",
                node_type="hypervisor",
                os_guess="Proxmox VE",
                interfaces=[
                    DiscoveredInterface(
                        mac_address="",
                        ip_addresses=[DiscoveredIP(ip_address="10.32.0.199")],
                    )
                ],
            ),
            DiscoveredNode(
                hostname="neto",
                node_type="lxc",
                parent_hostname="pve",
                os_guess="Debian Linux (LXC 110)",
                interfaces=[
                    DiscoveredInterface(
                        mac_address="BC:24:11:10:20:30",
                        ip_addresses=[DiscoveredIP(ip_address="10.32.0.110")],
                    )
                ],
            ),
        ],
        links=[
            DiscoveredLink(
                source_hostname="pve",
                target_hostname="neto",
                link_type="virtual_bridge",
                port_label="vmbr0",
            )
        ],
    )
    await reconcile_result(db_session, pve_res, datetime.now(timezone.utc))

    # 2. OPNsense discovers ARP for neto (unknown hostname) + unknown desktop client
    opn_res = DiscoveryResult(
        source="opnsense",
        nodes=[
            DiscoveredNode(
                hostname="host-10-32-0-110",
                node_type="client",
                interfaces=[
                    DiscoveredInterface(
                        mac_address="BC:24:11:10:20:30",
                        ip_addresses=[DiscoveredIP(ip_address="10.32.0.110", vlan_tag=32)],
                    )
                ],
            ),
            DiscoveredNode(
                hostname="host-10-32-0-50",
                node_type="client",
                vendor_oui="ASUSTek Computer",
                interfaces=[
                    DiscoveredInterface(
                        mac_address="18:31:BF:77:88:01",
                        ip_addresses=[DiscoveredIP(ip_address="10.32.0.50", vlan_tag=32)],
                    )
                ],
            ),
        ],
        links=[
            DiscoveredLink(source_hostname="opnsense", target_mac="BC:24:11:10:20:30", link_type="ethernet"),
            DiscoveredLink(source_hostname="opnsense", target_mac="18:31:BF:77:88:01", link_type="ethernet"),
        ],
    )
    await reconcile_result(db_session, opn_res, datetime.now(timezone.utc))
    await db_session.commit()

    topo = (await client.get("/api/topology")).json()
    hosts = {n["hostname"]: n for n in topo["nodes"]}
    # No duplicate node for neto, and opnsense router was auto-created
    assert "host-10-32-0-110" not in hosts
    assert "neto" in hosts and hosts["neto"]["node_type"] == "lxc"
    assert "opnsense" in hosts and hosts["opnsense"]["node_type"] == "router"

    # Redundant opnsense -> neto link skipped because neto has parent_node_id=pve
    opn_id = hosts["opnsense"]["id"]
    neto_id = hosts["neto"]["id"]
    assert not any(
        l["source_node_id"] == opn_id and l["target_node_id"] == neto_id
        for l in topo["links"]
    )

    # Trust-all hardware MACs marks host-10-32-0-50 trusted
    ta = await client.post("/api/triage/trust-all")
    assert ta.status_code == 200
    assert ta.json()["trusted"] == 1
