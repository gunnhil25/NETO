from typing import Any, Optional

from fastapi import APIRouter, Body, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.collector_settings import (
    COLLECTOR_FIELD_MAP,
    get_masked_collector_configs,
    get_setup_status,
    mark_setup_completed,
    save_collector_config,
)
from app.database import get_db
from app.scheduler import (
    get_discovery_status_async,
    run_discovery_cycle,
    test_collector_connection,
)
from app.seed import clear_all_data, seed_demo_data

router = APIRouter(prefix="/api", tags=["discovery"])


class DiscoveryRunRequest(BaseModel):
    subnet_cidrs: Optional[list[str]] = None


class CollectorConfigUpdateRequest(BaseModel):
    enabled: bool = False
    config: dict[str, Any] = {}


class CollectorTestRequest(BaseModel):
    enabled: Optional[bool] = None
    config: Optional[dict[str, Any]] = None


class SetupCollectorItem(BaseModel):
    name: str
    enabled: bool = False
    config: dict[str, Any] = {}


class SetupCompleteRequest(BaseModel):
    collectors: list[SetupCollectorItem] = []
    run_scan: bool = True
    load_demo: bool = False


@router.get("/setup/status")
async def setup_status(db: AsyncSession = Depends(get_db)) -> dict:
    return await get_setup_status(db)


@router.post("/setup/complete")
async def complete_setup(
    payload: SetupCompleteRequest,
    db: AsyncSession = Depends(get_db),
) -> dict:
    for item in payload.collectors:
        if item.name in COLLECTOR_FIELD_MAP:
            await save_collector_config(db, item.name, item.enabled, item.config)

    await mark_setup_completed(db)

    scan_summary: Optional[dict] = None
    if payload.load_demo:
        scan_summary = await seed_demo_data(db, reset=True)
    elif payload.run_scan:
        scan_summary = await run_discovery_cycle(db)

    return {"status": "ok", "scan_summary": scan_summary}


@router.get("/discovery/status")
async def discovery_status(db: AsyncSession = Depends(get_db)) -> dict:
    return await get_discovery_status_async(db)


@router.post("/discovery/run")
async def trigger_discovery(
    payload: Optional[DiscoveryRunRequest] = Body(default=None),
    db: AsyncSession = Depends(get_db),
) -> dict:
    cidrs = payload.subnet_cidrs if payload else None
    summary = await run_discovery_cycle(db, subnet_cidrs=cidrs)
    return summary


@router.post("/discovery/seed-demo")
async def trigger_seed_demo(
    reset: bool = True,
    db: AsyncSession = Depends(get_db),
) -> dict:
    stats = await seed_demo_data(db, reset=reset)
    return {"status": "ok", "seeded": stats}


@router.post("/discovery/clear")
async def trigger_clear_data(db: AsyncSession = Depends(get_db)) -> dict:
    await clear_all_data(db)
    return {"status": "cleared"}


@router.get("/collectors/config")
async def list_collector_configs(db: AsyncSession = Depends(get_db)) -> dict:
    return await get_masked_collector_configs(db)


@router.put("/collectors/config/{collector_name}")
async def update_collector_config(
    collector_name: str,
    payload: CollectorConfigUpdateRequest,
    db: AsyncSession = Depends(get_db),
) -> dict:
    if collector_name not in COLLECTOR_FIELD_MAP:
        raise HTTPException(status_code=404, detail="Unknown collector")
    await save_collector_config(db, collector_name, payload.enabled, payload.config)
    all_configs = await get_masked_collector_configs(db)
    return {"status": "saved", "collector": collector_name, "configs": all_configs}


@router.post("/collectors/test/{collector_name}")
async def test_collector(
    collector_name: str,
    payload: Optional[CollectorTestRequest] = Body(default=None),
    db: AsyncSession = Depends(get_db),
) -> dict:
    if collector_name not in COLLECTOR_FIELD_MAP:
        raise HTTPException(status_code=404, detail="Unknown collector")
    return await test_collector_connection(
        db,
        collector_name,
        enabled=payload.enabled if payload else None,
        draft_config=payload.config if payload else None,
    )
