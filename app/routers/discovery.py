from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.scheduler import get_discovery_status, run_discovery_cycle
from app.seed import clear_all_data, seed_demo_data

router = APIRouter(prefix="/api/discovery", tags=["discovery"])


@router.get("/status")
async def discovery_status() -> dict:
    return get_discovery_status()


@router.post("/run")
async def trigger_discovery(db: AsyncSession = Depends(get_db)) -> dict:
    summary = await run_discovery_cycle(db)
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
