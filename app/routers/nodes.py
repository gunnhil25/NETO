from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.database import get_db
from app.models import Interface, IpAddress, Node
from app.schemas import (
    NodeCreate,
    NodeOut,
    NodePositionsBatch,
    NodeTrustUpdate,
    NodeUpdate,
)

router = APIRouter(prefix="/api/nodes", tags=["nodes"])


async def _load_node(db: AsyncSession, node_id: int) -> Node | None:
    res = await db.execute(
        select(Node)
        .where(Node.id == node_id)
        .options(
            selectinload(Node.interfaces)
            .selectinload(Interface.ip_addresses)
            .selectinload(IpAddress.services),
            selectinload(Node.proxy_routes),
            selectinload(Node.containers),
        )
    )
    return res.scalar_one_or_none()


@router.get("", response_model=list[NodeOut])
async def list_nodes(db: AsyncSession = Depends(get_db)) -> list[Node]:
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
    return list(res.scalars().all())


@router.patch("/positions")
async def update_node_positions(
    payload: NodePositionsBatch,
    db: AsyncSession = Depends(get_db),
) -> dict[str, int]:
    if not payload.positions:
        return {"updated": 0}
    ids = [item.id for item in payload.positions]
    res = await db.execute(select(Node).where(Node.id.in_(ids)))
    node_map = {n.id: n for n in res.scalars().all()}

    updated = 0
    for item in payload.positions:
        node = node_map.get(item.id)
        if not node:
            continue
        node.canvas_x = item.canvas_x
        node.canvas_y = item.canvas_y
        if item.update_zone:
            node.zone_id = item.zone_id
        if item.is_pinned is not None:
            node.is_pinned = item.is_pinned
        updated += 1

    await db.commit()
    return {"updated": updated}


@router.get("/{node_id}", response_model=NodeOut)
async def get_node(node_id: int, db: AsyncSession = Depends(get_db)) -> Node:
    node = await _load_node(db, node_id)
    if not node:
        raise HTTPException(status_code=404, detail="Node not found")
    return node


@router.post("", response_model=NodeOut, status_code=status.HTTP_201_CREATED)
async def create_node(payload: NodeCreate, db: AsyncSession = Depends(get_db)) -> Node:
    node = Node(**payload.model_dump())
    db.add(node)
    await db.commit()
    loaded = await _load_node(db, node.id)
    assert loaded is not None
    return loaded


@router.patch("/{node_id}", response_model=NodeOut)
async def update_node(
    node_id: int, payload: NodeUpdate, db: AsyncSession = Depends(get_db)
) -> Node:
    node = await _load_node(db, node_id)
    if not node:
        raise HTTPException(status_code=404, detail="Node not found")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(node, field, value)
    await db.commit()
    loaded = await _load_node(db, node_id)
    assert loaded is not None
    return loaded


@router.patch("/{node_id}/trust", response_model=NodeOut)
async def update_node_trust(
    node_id: int, payload: NodeTrustUpdate, db: AsyncSession = Depends(get_db)
) -> Node:
    node = await _load_node(db, node_id)
    if not node:
        raise HTTPException(status_code=404, detail="Node not found")
    node.trust_status = payload.trust_status
    await db.commit()
    loaded = await _load_node(db, node_id)
    assert loaded is not None
    return loaded


@router.delete("/{node_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_node(node_id: int, db: AsyncSession = Depends(get_db)) -> None:
    node = await db.get(Node, node_id)
    if not node:
        raise HTTPException(status_code=404, detail="Node not found")
    await db.delete(node)
    await db.commit()
