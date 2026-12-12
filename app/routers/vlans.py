from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import Vlan
from app.schemas import VlanCreate, VlanOut, VlanUpdate

router = APIRouter(prefix="/api/vlans", tags=["vlans"])


@router.get("", response_model=list[VlanOut])
async def list_vlans(db: AsyncSession = Depends(get_db)) -> list[Vlan]:
    res = await db.execute(select(Vlan).order_by(Vlan.vlan_tag))
    return list(res.scalars().all())


@router.post("", response_model=VlanOut, status_code=status.HTTP_201_CREATED)
async def create_vlan(payload: VlanCreate, db: AsyncSession = Depends(get_db)) -> Vlan:
    existing = await db.execute(select(Vlan).where(Vlan.vlan_tag == payload.vlan_tag))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="VLAN tag already exists")
    vlan = Vlan(**payload.model_dump())
    db.add(vlan)
    await db.commit()
    await db.refresh(vlan)
    return vlan


@router.patch("/{vlan_id}", response_model=VlanOut)
async def update_vlan(
    vlan_id: int, payload: VlanUpdate, db: AsyncSession = Depends(get_db)
) -> Vlan:
    vlan = await db.get(Vlan, vlan_id)
    if not vlan:
        raise HTTPException(status_code=404, detail="VLAN not found")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(vlan, field, value)
    await db.commit()
    await db.refresh(vlan)
    return vlan


@router.delete("/{vlan_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_vlan(vlan_id: int, db: AsyncSession = Depends(get_db)) -> None:
    vlan = await db.get(Vlan, vlan_id)
    if not vlan:
        raise HTTPException(status_code=404, detail="VLAN not found")
    await db.delete(vlan)
    await db.commit()
