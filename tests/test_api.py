import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_health_and_index(client: AsyncClient) -> None:
    res = await client.get("/api/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"

    idx = await client.get("/")
    assert idx.status_code == 200
    assert "NETO" in idx.text


@pytest.mark.asyncio
async def test_seed_demo_and_topology(client: AsyncClient) -> None:
    seed_res = await client.post("/api/discovery/seed-demo?reset=true")
    assert seed_res.status_code == 200
    counts = seed_res.json()["seeded"]
    assert counts["vlans"] == 5
    assert counts["zones"] == 4
    assert counts["nodes"] == 17

    topo_res = await client.get("/api/topology")
    assert topo_res.status_code == 200
    topo = topo_res.json()
    assert len(topo["vlans"]) == 5
    assert len(topo["zones"]) == 4
    assert len(topo["nodes"]) == 17
    assert len(topo["links"]) == 16
    assert len(topo["annotations"]) == 3
    assert len(topo["events"]) == 6

    # Verify nested interfaces -> ip_addresses -> services
    gw = next(n for n in topo["nodes"] if n["hostname"] == "opnsense-gw")
    assert len(gw["interfaces"]) == 1
    assert len(gw["interfaces"][0]["ip_addresses"]) == 5
    assert any(
        svc["port"] == 443 and svc["tls_cn"] == "opnsense.home.arpa"
        for ip in gw["interfaces"][0]["ip_addresses"]
        for svc in ip["services"]
    )


@pytest.mark.asyncio
async def test_node_position_and_zone_persistence(client: AsyncClient) -> None:
    await client.post("/api/discovery/seed-demo?reset=true")
    topo = (await client.get("/api/topology")).json()
    node = topo["nodes"][0]
    zone = topo["zones"][1]

    patch_res = await client.patch(
        "/api/nodes/positions",
        json={
            "positions": [
                {
                    "id": node["id"],
                    "canvas_x": 320.0,
                    "canvas_y": 480.0,
                    "zone_id": zone["id"],
                    "update_zone": True,
                    "is_pinned": True,
                }
            ]
        },
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["updated"] == 1

    updated = (await client.get(f"/api/nodes/{node['id']}")).json()
    assert updated["canvas_x"] == 320.0
    assert updated["canvas_y"] == 480.0
    assert updated["zone_id"] == zone["id"]
    assert updated["is_pinned"] is True


@pytest.mark.asyncio
async def test_zones_annotations_and_events_crud(client: AsyncClient) -> None:
    # Create Zone
    z_res = await client.post(
        "/api/zones",
        json={
            "name": "Garage Rack",
            "zone_type": "rack",
            "color_hex": "#22c55e",
            "canvas_x": 200,
            "canvas_y": 200,
            "width": 400,
            "height": 250,
        },
    )
    assert z_res.status_code == 201
    zone_id = z_res.json()["id"]

    # Update Zone collapse
    z_upd = await client.patch(f"/api/zones/{zone_id}", json={"is_collapsed": True})
    assert z_upd.status_code == 200
    assert z_upd.json()["is_collapsed"] is True

    # Create & Update Annotation
    a_res = await client.post(
        "/api/annotations",
        json={"text": "Fiber Trunk 10G", "canvas_x": 150, "canvas_y": 90, "font_size": 14},
    )
    assert a_res.status_code == 201
    ann_id = a_res.json()["id"]

    a_upd = await client.patch(f"/api/annotations/{ann_id}", json={"text": "Updated Note"})
    assert a_upd.status_code == 200
    assert a_upd.json()["text"] == "Updated Note"

    # Seed & acknowledge events
    await client.post("/api/discovery/seed-demo?reset=true")
    ev_list = (await client.get("/api/events?unacknowledged_only=true")).json()
    assert len(ev_list) == 5

    ack_one = await client.patch(f"/api/events/{ev_list[0]['id']}/acknowledge")
    assert ack_one.status_code == 200
    assert ack_one.json()["acknowledged"] is True

    ack_all = await client.post("/api/events/acknowledge-all")
    assert ack_all.status_code == 200
    assert ack_all.json()["acknowledged"] == 4


@pytest.mark.asyncio
async def test_clear_data_endpoint(client: AsyncClient) -> None:
    await client.post("/api/discovery/seed-demo?reset=true")
    topo_before = (await client.get("/api/topology")).json()
    assert len(topo_before["nodes"]) == 17

    clr = await client.post("/api/discovery/clear")
    assert clr.status_code == 200
    assert clr.json()["status"] == "cleared"

    topo_after = (await client.get("/api/topology")).json()
    assert topo_after["vlans"] == []
    assert topo_after["zones"] == []
    assert topo_after["nodes"] == []
    assert topo_after["links"] == []
    assert topo_after["annotations"] == []
    assert topo_after["events"] == []
