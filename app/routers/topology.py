from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.database import get_db
from app.models import (
    Annotation,
    Event,
    FirewallRule,
    Interface,
    IpAddress,
    Link,
    Node,
    TopologySnapshot,
    Vlan,
    Zone,
)
from app.schemas import TopologyOut

router = APIRouter(prefix="/api", tags=["topology"])


@router.get("/health")
async def health_check() -> dict[str, str]:
    return {"status": "ok", "service": "neto"}


@router.get("/topology", response_model=TopologyOut)
async def get_topology(db: AsyncSession = Depends(get_db)) -> TopologyOut:
    vlans_res = await db.execute(select(Vlan).order_by(Vlan.vlan_tag))
    zones_res = await db.execute(select(Zone).order_by(Zone.z_index, Zone.id))
    nodes_res = await db.execute(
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
    links_res = await db.execute(
        select(Link).options(selectinload(Link.metrics)).order_by(Link.id)
    )
    annotations_res = await db.execute(select(Annotation).order_by(Annotation.id))
    events_res = await db.execute(
        select(Event).order_by(Event.created_at.desc(), Event.id.desc()).limit(100)
    )
    fw_res = await db.execute(
        select(FirewallRule).order_by(FirewallRule.rule_order, FirewallRule.id)
    )
    snap_res = await db.execute(
        select(TopologySnapshot).order_by(
            TopologySnapshot.created_at.desc(), TopologySnapshot.id.desc()
        )
    )

    return TopologyOut(
        vlans=list(vlans_res.scalars().all()),
        zones=list(zones_res.scalars().all()),
        nodes=list(nodes_res.scalars().all()),
        links=list(links_res.scalars().all()),
        annotations=list(annotations_res.scalars().all()),
        events=list(events_res.scalars().all()),
        firewall_rules=list(fw_res.scalars().all()),
        snapshots=list(snap_res.scalars().all()),
    )
