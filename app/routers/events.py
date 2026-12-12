from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import Event
from app.schemas import EventOut

router = APIRouter(prefix="/api/events", tags=["events"])


@router.get("", response_model=list[EventOut])
async def list_events(
    unacknowledged_only: bool = False,
    limit: int = 100,
    db: AsyncSession = Depends(get_db),
) -> list[Event]:
    stmt = select(Event).order_by(Event.created_at.desc(), Event.id.desc()).limit(limit)
    if unacknowledged_only:
        stmt = stmt.where(Event.acknowledged.is_(False))
    res = await db.execute(stmt)
    return list(res.scalars().all())


@router.patch("/{event_id}/acknowledge", response_model=EventOut)
async def acknowledge_event(
    event_id: int, db: AsyncSession = Depends(get_db)
) -> Event:
    ev = await db.get(Event, event_id)
    if not ev:
        raise HTTPException(status_code=404, detail="Event not found")
    ev.acknowledged = True
    await db.commit()
    await db.refresh(ev)
    return ev


@router.post("/acknowledge-all")
async def acknowledge_all_events(db: AsyncSession = Depends(get_db)) -> dict[str, int]:
    res = await db.execute(
        update(Event).where(Event.acknowledged.is_(False)).values(acknowledged=True)
    )
    await db.commit()
    return {"acknowledged": res.rowcount or 0}
