from typing import Optional

from fastapi import APIRouter, Body, Depends
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.scheduler import get_discovery_status, run_discovery_cycle
from app.seed import clear_all_data, seed_demo_data

router = APIRouter(prefix="/api/discovery", tags=["discovery"])


class DiscoveryRunRequest(BaseModel):
    subnet_cidrs: Optional[list[str]] = None


@router.get("/status")
async def discovery_status() -> dict:
    return get_discovery_status()


@router.post("/run")
async def trigger_discovery(
    payload: Optional[DiscoveryRunRequest] = Body(default=None),
    db: AsyncSession = Depends(get_db),
) -> dict:
    cidrs = payload.subnet_cidrs if payload else None
    summary = await run_discovery_cycle(db, subnet_cidrs=cidrs)
    return summary


@router.post("/seed-demo")
async def trigger_seed_demo(
    reset: bool = True,
    db: AsyncSession = Depends(get_db),
) -> dict:
    stats = await seed_demo_data(db, reset=reset)
    return {"status": "ok", "seeded": stats}


@router.post("/clear")
async def trigger_clear_data(db: AsyncSession = Depends(get_db)) -> dict:
    await clear_all_data(db)
    return {"status": "cleared"}
