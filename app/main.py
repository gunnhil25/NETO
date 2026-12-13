from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.config import get_settings
from app.database import init_db
from app.routers import (
    analysis,
    annotations,
    discovery,
    events,
    links,
    nodes,
    topology,
    vlans,
    zones,
)
from app.scheduler import start_scheduler, stop_scheduler

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    if settings.database_url.startswith("sqlite"):
        await init_db()
    start_scheduler()
    try:
        yield
    finally:
        stop_scheduler()


app = FastAPI(
    title="NETO - Network Endpoint & Topology Overview",
    version="0.1.0",
    lifespan=lifespan,
)


@app.middleware("http")
async def no_cache_static(request: Request, call_next):
    response = await call_next(request)
    if request.url.path == "/" or request.url.path.startswith("/static/"):
        response.headers["Cache-Control"] = "no-cache"
    return response

app.include_router(topology.router)
app.include_router(analysis.router)
app.include_router(nodes.router)
app.include_router(vlans.router)
app.include_router(zones.router)
app.include_router(links.router)
app.include_router(annotations.router)
app.include_router(events.router)
app.include_router(discovery.router)

if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/", include_in_schema=False)
async def serve_index() -> FileResponse:
    return FileResponse(str(STATIC_DIR / "index.html"))
