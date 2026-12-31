"""FastAPI app: JSON API + static frontend.

Run:  uvicorn app.main:app --reload     then open http://localhost:8000
"""
from __future__ import annotations

import csv
import io
import logging
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles

from app import __version__, analytics
from app.cache import TTLCache
from app.config import ROOT, get_settings
from app.demo_images import scene_svg
from app.models import Place, Report
from app.ratelimit import RateLimiter
from app.service import ConditionsService
from app.storage import Store

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
FRONTEND = ROOT / "frontend"


@asynccontextmanager
async def lifespan(app: FastAPI):
    s = get_settings()
    http = httpx.AsyncClient(timeout=s.http_timeout_s, headers={"User-Agent": s.user_agent})
    store = Store(s.db_path)
    app.state.settings = s
    app.state.store = store
    app.state.cache = TTLCache()
    app.state.limiter = RateLimiter(s.rate_limit_per_minute)
    app.state.service = ConditionsService(s, http, store, app.state.cache)
    yield
    await http.aclose()


app = FastAPI(title="Live Weather Cams", version=__version__, lifespan=lifespan)


def _client_id(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for")
    return fwd.split(",")[0].strip() if fwd else (request.client.host if request.client else "unknown")


@app.get("/api/health")
async def health(request: Request):
    s = request.app.state.settings
    return {
        "status": "ok",
        "version": __version__,
        "mode": "demo" if s.demo_mode else "live",
        "providers": {
            "geocoding": "demo" if s.demo_mode else "open-meteo",
            "weather": "demo" if s.demo_mode else "open-meteo",
            "metar": "demo" if s.demo_mode else "aviationweather.gov",
            "webcams": "demo" if s.demo_mode else ("windy" if s.windy_configured else "not configured"),
            "vision": ("demo" if s.demo_mode else s.vision_model) if s.vision_enabled else "disabled",
        },
        "cache": request.app.state.cache.stats(),
    }


@app.get("/api/geocode", response_model=list[Place])
async def geocode(request: Request, q: str = Query(..., min_length=2, max_length=100)):
    try:
        return await request.app.state.service.geocode(q)
    except httpx.HTTPError as e:
        raise HTTPException(502, f"geocoding failed: {type(e).__name__}") from e


@app.get("/api/conditions", response_model=Report)
async def conditions(
    request: Request,
    q: str | None = Query(None, max_length=100, description="Place name"),
    lat: float | None = Query(None, ge=-90, le=90),
    lon: float | None = Query(None, ge=-180, le=180),
    name: str | None = Query(None, max_length=100, description="Label for a lat/lon point"),
    vision: bool = True,
):
    if not request.app.state.limiter.allow(_client_id(request)):
        raise HTTPException(429, "Too many requests; try again in a minute.")
    svc: ConditionsService = request.app.state.service
    if lat is not None and lon is not None:
        place = Place(name=name or f"{lat:.3f}, {lon:.3f}", latitude=lat, longitude=lon)
    elif q:
        try:
            matches = await svc.geocode(q, 1)
        except httpx.HTTPError as e:
            raise HTTPException(502, f"geocoding failed: {type(e).__name__}") from e
        if not matches:
            hint = " (demo mode knows only the sample places)" if svc.s.demo_mode else ""
            raise HTTPException(404, f"No place found for '{q}'{hint}.")
        place = matches[0]
    else:
        raise HTTPException(400, "Give either q=<place> or lat=<..>&lon=<..>.")
    return await svc.report(place, with_vision=vision)


@app.get("/api/analytics")
async def get_analytics(request: Request):
    return analytics.summary(request.app.state.store)


@app.get("/api/export/{table}.csv")
async def export_csv(request: Request, table: str):
    if table not in {"requests", "observations"}:
        raise HTTPException(404, "unknown table")
    rows = request.app.state.store.query(f"SELECT * FROM {table} ORDER BY id")
    buf = io.StringIO()
    if rows:
        w = csv.DictWriter(buf, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": f"attachment; filename={table}.csv"})


@app.get("/demo-images/{scene}.svg")
async def demo_image(scene: str, cam: str = "", thumb: int = 0):
    return Response(scene_svg(scene, seed=cam), media_type="image/svg+xml",
                    headers={"Cache-Control": "public, max-age=300"})


@app.exception_handler(ValueError)
async def value_error_handler(request: Request, exc: ValueError):
    return JSONResponse(status_code=400, content={"detail": str(exc)})


@app.get("/", include_in_schema=False)
async def index():
    return FileResponse(FRONTEND / "index.html")


app.mount("/", StaticFiles(directory=FRONTEND), name="frontend")
