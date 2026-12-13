from __future__ import annotations

import ipaddress
from collections import deque
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.database import get_db
from app.models import (
    FirewallRule,
    Interface,
    IpAddress,
    Link,
    Node,
    TopologySnapshot,
    Vlan,
)
from app.schemas import (
    BlastRadiusOut,
    BlastRadiusServiceOut,
    FirewallRuleOut,
    IpamCellOut,
    IpamVlanHeatmapOut,
    NodeOut,
    SnapshotCreate,
    SnapshotDiffOut,
    SnapshotSummaryOut,
)

router = APIRouter(prefix="/api", tags=["analysis"])


@router.get("/analysis/blast-radius/{node_id}", response_model=BlastRadiusOut)
async def blast_radius(
    node_id: int,
    switch_port: Optional[str] = Query(default=None),
    vlan_id: Optional[int] = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> BlastRadiusOut:
    nodes_res = await db.execute(
        select(Node).options(
            selectinload(Node.interfaces)
            .selectinload(Interface.ip_addresses)
            .selectinload(IpAddress.services),
            selectinload(Node.proxy_routes),
        )
    )
    nodes = list(nodes_res.scalars().all())
    node_map = {n.id: n for n in nodes}
    target = node_map.get(node_id)
    if not target:
        raise HTTPException(status_code=404, detail="Node not found")

    links_res = await db.execute(select(Link))
    links = list(links_res.scalars().all())

    # Directed downstream adjacency: parent_node_id -> child, and link source -> target
    outgoing_links: dict[int, list[Link]] = {}
    for lnk in links:
        outgoing_links.setdefault(lnk.source_node_id, []).append(lnk)

    children_by_parent: dict[int, list[int]] = {}
    for n in nodes:
        if n.parent_node_id is not None:
            children_by_parent.setdefault(n.parent_node_id, []).append(n.id)

    affected_nodes: set[int] = set()
    affected_links: set[int] = set()
    queue: deque[int] = deque()

    if switch_port:
        # Filter initial downstream links from target matching switch_port
        port_lower = switch_port.lower()
        for lnk in outgoing_links.get(node_id, []):
            lbl = (lnk.port_label or "").lower()
            if port_lower in lbl:
                affected_links.add(lnk.id)
                if lnk.target_node_id not in affected_nodes:
                    affected_nodes.add(lnk.target_node_id)
                    queue.append(lnk.target_node_id)
        # Also match interfaces directly attached to that switch_port
        for n in nodes:
            if n.id == node_id:
                continue
            if any((ifc.switch_port or "").lower() == port_lower for ifc in n.interfaces):
                if n.id not in affected_nodes:
                    affected_nodes.add(n.id)
                    queue.append(n.id)
    elif vlan_id is not None:
        for n in nodes:
            if n.id == node_id:
                continue
            has_vlan = any(
                ip.vlan_id == vlan_id
                for ifc in n.interfaces
                for ip in ifc.ip_addresses
            )
            if has_vlan:
                affected_nodes.add(n.id)
                queue.append(n.id)
        for lnk in links:
            if lnk.target_node_id in affected_nodes or lnk.source_node_id in affected_nodes:
                affected_links.add(lnk.id)
    else:
        queue.append(node_id)

    while queue:
        curr = queue.popleft()
        for child_id in children_by_parent.get(curr, []):
            if child_id not in affected_nodes and child_id != node_id:
                affected_nodes.add(child_id)
                queue.append(child_id)
        for lnk in outgoing_links.get(curr, []):
            affected_links.add(lnk.id)
            if lnk.target_node_id not in affected_nodes and lnk.target_node_id != node_id:
                affected_nodes.add(lnk.target_node_id)
                queue.append(lnk.target_node_id)

    # Gather affected services from target (if whole node goes down) + all downstream nodes
    service_owner_ids = set(affected_nodes)
    if not switch_port and vlan_id is None:
        service_owner_ids.add(node_id)

    affected_services: list[BlastRadiusServiceOut] = []
    for nid in sorted(service_owner_ids):
        n = node_map.get(nid)
        if not n:
            continue
        route_by_svc = {r.service_id: r.domain for r in n.proxy_routes if r.service_id}
        first_domain = n.proxy_routes[0].domain if n.proxy_routes else None
        for ifc in n.interfaces:
            for ip in ifc.ip_addresses:
                if vlan_id is not None and ip.vlan_id != vlan_id and nid != node_id:
                    continue
                for svc in ip.services:
                    affected_services.append(
                        BlastRadiusServiceOut(
                            node_id=n.id,
                            node_hostname=n.custom_label or n.hostname,
                            port=svc.port,
                            service_name=svc.service_name,
                            http_title=svc.http_title,
                            url=svc.url,
                            domain=route_by_svc.get(svc.id) or first_domain,
                        )
                    )

    scope_desc = (
        f"port {switch_port} on {target.hostname}"
        if switch_port
        else f"VLAN {vlan_id} on {target.hostname}"
        if vlan_id is not None
        else target.custom_label or target.hostname
    )
    summary = (
        f"Taking down {scope_desc} impacts {len(affected_nodes)} downstream device(s) "
        f"and {len(affected_services)} service(s)."
    )
    return BlastRadiusOut(
        target_node_id=node_id,
        target_hostname=target.hostname,
        switch_port=switch_port,
        vlan_id=vlan_id,
        affected_node_ids=sorted(affected_nodes),
        affected_link_ids=sorted(affected_links),
        affected_services=affected_services,
        summary=summary,
    )


@router.get("/ipam/heatmap", response_model=list[IpamVlanHeatmapOut])
async def ipam_heatmap(db: AsyncSession = Depends(get_db)) -> list[IpamVlanHeatmapOut]:
    vlans_res = await db.execute(select(Vlan).order_by(Vlan.vlan_tag))
    vlans = list(vlans_res.scalars().all())

    ips_res = await db.execute(
        select(IpAddress)
        .options(selectinload(IpAddress.interface).selectinload(Interface.node))
    )
    all_ips = list(ips_res.scalars().all())

    by_ip_str: dict[str, list[IpAddress]] = {}
    for ip_obj in all_ips:
        by_ip_str.setdefault(str(ip_obj.ip_address), []).append(ip_obj)

    heatmaps: list[IpamVlanHeatmapOut] = []
    for vlan in vlans:
        try:
            net = ipaddress.ip_network(vlan.cidr, strict=False)
        except ValueError:
            continue
        if net.version != 4 or net.prefixlen != 24:
            continue

        cells: list[IpamCellOut] = []
        used_count = 0
        free_count = 0
        conflict_ips: list[str] = []
        next_free_static: Optional[str] = None
        fallback_free: Optional[str] = None

        base_int = int(net.network_address)
        for octet in range(256):
            addr_str = str(ipaddress.IPv4Address(base_int + octet))
            records = by_ip_str.get(addr_str, [])
            distinct_macs = sorted(
                {r.interface.mac_address for r in records if r.interface}
            )

            if octet == 0:
                state = "network"
            elif octet == 255:
                state = "broadcast"
            elif len(distinct_macs) > 1:
                state = "conflict"
                conflict_ips.append(addr_str)
                used_count += 1
            elif records:
                used_count += 1
                primary = records[0]
                if vlan.gateway_ip and addr_str == vlan.gateway_ip:
                    state = "gateway"
                elif not primary.is_online:
                    state = "stale"
                elif primary.allocation_type == "static":
                    state = "static"
                else:
                    state = "dhcp"
            elif vlan.gateway_ip and addr_str == vlan.gateway_ip:
                state = "gateway"
                used_count += 1
            else:
                state = "free"
                free_count += 1
                if 10 <= octet <= 99 and next_free_static is None:
                    next_free_static = addr_str
                elif 2 <= octet <= 254 and fallback_free is None:
                    fallback_free = addr_str

            first_rec = records[0] if records else None
            node = first_rec.interface.node if first_rec and first_rec.interface else None
            cells.append(
                IpamCellOut(
                    octet=octet,
                    ip_address=addr_str,
                    state=state,  # type: ignore[arg-type]
                    hostname=(node.custom_label or node.hostname) if node else None,
                    node_id=node.id if node else None,
                    mac_addresses=distinct_macs,
                    dns_name=first_rec.dns_name if first_rec else None,
                )
            )

        heatmaps.append(
            IpamVlanHeatmapOut(
                vlan_id=vlan.id,
                vlan_tag=vlan.vlan_tag,
                name=vlan.name,
                cidr=vlan.cidr,
                gateway_ip=vlan.gateway_ip,
                color_hex=vlan.color_hex,
                used_count=used_count,
                free_count=free_count,
                conflict_ips=conflict_ips,
                next_free_static=next_free_static or fallback_free,
                cells=cells,
            )
        )
    return heatmaps


@router.get("/triage", response_model=list[NodeOut])
async def list_triage_devices(db: AsyncSession = Depends(get_db)) -> list[Node]:
    res = await db.execute(
        select(Node)
        .options(
            selectinload(Node.interfaces)
            .selectinload(Interface.ip_addresses)
            .selectinload(IpAddress.services),
            selectinload(Node.proxy_routes),
            selectinload(Node.containers),
        )
        .order_by(Node.id)
    )
    flagged: list[Node] = []
    for n in res.scalars().all():
        has_rand = any(ifc.is_randomized_mac for ifc in n.interfaces)
        if has_rand or n.trust_status != "trusted":
            flagged.append(n)
    return flagged


@router.post("/triage/trust-all")
async def trust_all_hardware_macs(db: AsyncSession = Depends(get_db)) -> dict[str, int]:
    res = await db.execute(
        select(Node)
        .where(Node.trust_status == "unknown")
        .options(selectinload(Node.interfaces))
    )
    updated = 0
    for n in res.scalars().all():
        if not any(ifc.is_randomized_mac for ifc in n.interfaces):
            n.trust_status = "trusted"
            updated += 1
    await db.commit()
    return {"trusted": updated}


@router.get("/firewall/matrix")
async def get_firewall_matrix(db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    vlans_res = await db.execute(select(Vlan).order_by(Vlan.vlan_tag))
    rules_res = await db.execute(
        select(FirewallRule).order_by(FirewallRule.rule_order, FirewallRule.id)
    )
    vlans = [
        {
            "id": v.id,
            "vlan_tag": v.vlan_tag,
            "name": v.name,
            "color_hex": v.color_hex,
        }
        for v in vlans_res.scalars().all()
    ]
    rules = [FirewallRuleOut.model_validate(r).model_dump() for r in rules_res.scalars().all()]
    return {"vlans": vlans, "rules": rules}


@router.get("/snapshots", response_model=list[SnapshotSummaryOut])
async def list_snapshots(db: AsyncSession = Depends(get_db)) -> list[TopologySnapshot]:
    res = await db.execute(
        select(TopologySnapshot).order_by(
            TopologySnapshot.created_at.desc(), TopologySnapshot.id.desc()
        )
    )
    return list(res.scalars().all())


async def _serialize_snapshot_state(db: AsyncSession) -> dict[str, Any]:
    nodes_res = await db.execute(
        select(Node).options(
            selectinload(Node.interfaces)
            .selectinload(Interface.ip_addresses)
            .selectinload(IpAddress.services)
        )
    )
    links_res = await db.execute(select(Link))

    nodes_data = []
    for n in nodes_res.scalars().all():
        services_list = []
        ips_list = []
        for ifc in n.interfaces:
            for ip in ifc.ip_addresses:
                ips_list.append(str(ip.ip_address))
                for svc in ip.services:
                    services_list.append(f"{ip.ip_address}:{svc.port}/{svc.protocol}")
        nodes_data.append(
            {
                "id": n.id,
                "hostname": n.hostname,
                "custom_label": n.custom_label,
                "node_type": n.node_type,
                "is_online": n.is_online,
                "status": n.status,
                "ips": sorted(set(ips_list)),
                "services": sorted(set(services_list)),
            }
        )

    links_data = [
        {
            "id": l.id,
            "source_node_id": l.source_node_id,
            "target_node_id": l.target_node_id,
            "link_type": l.link_type,
        }
        for l in links_res.scalars().all()
    ]
    return {"nodes": nodes_data, "links": links_data}


@router.post(
    "/snapshots", response_model=SnapshotSummaryOut, status_code=status.HTTP_201_CREATED
)
async def create_snapshot(
    payload: SnapshotCreate, db: AsyncSession = Depends(get_db)
) -> TopologySnapshot:
    state = await _serialize_snapshot_state(db)
    snap = TopologySnapshot(
        label=payload.label,
        snapshot_json=state,
        node_count=len(state["nodes"]),
        link_count=len(state["links"]),
    )
    db.add(snap)
    await db.commit()
    await db.refresh(snap)
    return snap


@router.get("/snapshots/{snapshot_id}/diff", response_model=SnapshotDiffOut)
async def diff_snapshot(
    snapshot_id: int, db: AsyncSession = Depends(get_db)
) -> SnapshotDiffOut:
    snap = await db.get(TopologySnapshot, snapshot_id)
    if not snap:
        raise HTTPException(status_code=404, detail="Snapshot not found")

    current = await _serialize_snapshot_state(db)
    old_nodes = {n["hostname"]: n for n in snap.snapshot_json.get("nodes", [])}
    new_nodes = {n["hostname"]: n for n in current["nodes"]}

    added_nodes = [v for k, v in new_nodes.items() if k not in old_nodes]
    removed_nodes = [v for k, v in old_nodes.items() if k not in new_nodes]

    status_changed: list[dict[str, Any]] = []
    opened_services: list[dict[str, Any]] = []
    closed_services: list[dict[str, Any]] = []

    for host, cur_n in new_nodes.items():
        prev_n = old_nodes.get(host)
        if not prev_n:
            continue
        if prev_n.get("status") != cur_n.get("status"):
            status_changed.append(
                {
                    "id": cur_n["id"],
                    "hostname": host,
                    "old_status": prev_n.get("status"),
                    "new_status": cur_n.get("status"),
                }
            )
        old_svcs = set(prev_n.get("services", []))
        new_svcs = set(cur_n.get("services", []))
        for s in sorted(new_svcs - old_svcs):
            opened_services.append({"hostname": host, "service": s})
        for s in sorted(old_svcs - new_svcs):
            closed_services.append({"hostname": host, "service": s})

    old_links = {
        (l["source_node_id"], l["target_node_id"], l["link_type"])
        for l in snap.snapshot_json.get("links", [])
    }
    new_links = {
        (l["source_node_id"], l["target_node_id"], l["link_type"])
        for l in current["links"]
    }
    added_links = [
        {"source_node_id": s, "target_node_id": t, "link_type": lt}
        for (s, t, lt) in sorted(new_links - old_links)
    ]
    removed_links = [
        {"source_node_id": s, "target_node_id": t, "link_type": lt}
        for (s, t, lt) in sorted(old_links - new_links)
    ]

    return SnapshotDiffOut(
        snapshot_id=snap.id,
        label=snap.label,
        created_at=snap.created_at,
        added_nodes=added_nodes,
        removed_nodes=removed_nodes,
        status_changed_nodes=status_changed,
        added_links=added_links,
        removed_links=removed_links,
        opened_services=opened_services,
        closed_services=closed_services,
    )


@router.delete("/snapshots/{snapshot_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_snapshot(
    snapshot_id: int, db: AsyncSession = Depends(get_db)
) -> None:
    snap = await db.get(TopologySnapshot, snapshot_id)
    if not snap:
        raise HTTPException(status_code=404, detail="Snapshot not found")
    await db.delete(snap)
    await db.commit()
