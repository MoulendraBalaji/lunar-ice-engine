"""Lunar Ice Engine — Subsurface Ice Detection & Solar-Aware Lunar Rover
Navigation Engine. FastAPI application entrypoint."""

from __future__ import annotations

import contextlib
import threading
import time
from typing import Any

import structlog
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware

from app import config
from app.api import hazards, pathfinder, polarimetry, v1
from app.core import analysis, ingest
from app.core.logging_utils import configure_logging, new_request_id, problem_response
from app.schemas.schemas import HealthResponse

configure_logging()
log = structlog.get_logger("lunar_ice_engine")


def _warm_default_scene_async() -> None:
    try:
        scene = ingest.get_scene(config.DEFAULT_SITE_ID)
        analysis.get_horizon_bank(scene)
        analysis.get_time_resolved_illumination(scene)
        analysis.get_ice_analysis(scene)
        log.info("background_warm_complete", site_id=scene.site_id)
    except Exception as exc:
        log.warning("background_warm_skipped", reason=str(exc))


@contextlib.asynccontextmanager
async def lifespan(_app: FastAPI):
    """Load default Scene quickly at startup and warm heavy arrays asynchronously."""
    config.ensure_data_directories()
    try:
        scene = ingest.get_scene(config.DEFAULT_SITE_ID)
        log.info(
            "scene_loaded",
            site_id=scene.site_id,
            provenance=scene.data_provenance,
            shape=scene.shape,
            crs=scene.crs_name,
        )
        if scene.dem_provenance == "measured":
            threading.Thread(target=_warm_default_scene_async, daemon=True).start()
    except Exception as exc:
        log.warning("startup_scene_deferred", reason=str(exc))
    yield


app = FastAPI(
    title=config.API_TITLE,
    version=config.API_VERSION,
    description=(
        "Lunar south-polar prospecting & rover navigation engine ingesting NASA LOLA 5 m/px "
        "DEMs, NAIF SPICE DE440 ephemerides, and calibrated polarimetric ice models."
    ),
    lifespan=lifespan,
)

app.add_middleware(GZipMiddleware, minimum_size=1024, compresslevel=5)
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.CORS_ALLOW_ORIGINS,
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)


@app.middleware("http")
async def request_id_and_timing_middleware(request: Request, call_next):
    req_id = request.headers.get("x-request-id") or new_request_id()
    request.state.request_id = req_id
    t0 = time.perf_counter()
    response = await call_next(request)
    dt_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    response.headers["X-Request-ID"] = req_id
    response.headers["X-Process-Time-Ms"] = str(dt_ms)
    return response


@app.exception_handler(HTTPException)
async def http_problem_handler(request: Request, exc: HTTPException):
    return problem_response(
        status=exc.status_code,
        title="Request Error",
        detail=str(exc.detail),
        request=request,
    )


@app.exception_handler(Exception)
async def unhandled_problem_handler(request: Request, exc: Exception):
    log.error("unhandled_exception", path=str(request.url.path), err=type(exc).__name__)
    return problem_response(
        status=500,
        title="Internal Server Error",
        detail="An unexpected server error occurred. Reference X-Request-ID in logs.",
        request=request,
    )


app.include_router(v1.router)
app.include_router(polarimetry.router)
app.include_router(hazards.router)
app.include_router(pathfinder.router)


@app.get("/api/health", response_model=HealthResponse, tags=["system"])
@app.get("/api/v1/health", response_model=HealthResponse, tags=["system"])
def health() -> dict[str, Any]:
    site_dir = config.REAL_DIR / config.DEFAULT_SITE_ID
    dem_file = site_dir / f"{config.DEFAULT_SITE_ID}_dem_5m.tif"
    counts_file = site_dir / f"{config.DEFAULT_SITE_ID}_counts_5m.tif"
    hillshade_file = site_dir / f"{config.DEFAULT_SITE_ID}_hillshade_5m.tif"
    stokes_file = site_dir / f"{config.DEFAULT_SITE_ID}_stokes_5m.tif"

    provenance = "unavailable"
    try:
        scene = ingest.get_scene(config.DEFAULT_SITE_ID)
        provenance = scene.data_provenance
        ready = True
    except FileNotFoundError:
        ready = False

    return {
        "status": "NOMINAL" if ready else "DATA_MISSING",
        "version": config.API_VERSION,
        "datasets_ready": ready,
        "data_provenance": provenance,
        "default_site": config.DEFAULT_SITE_ID,
        "dataset_files": {
            "dem": str(dem_file),
            "counts": str(counts_file),
            "hillshade": str(hillshade_file),
            "stokes": str(stokes_file),
        },
    }


@app.get("/", tags=["system"])
def root() -> dict[str, Any]:
    return {
        "name": "Lunar Ice Engine",
        "version": config.API_VERSION,
        "docs": "/docs",
        "v1_endpoints": [
            "GET /api/v1/health",
            "GET /api/v1/sites",
            "GET /api/v1/rovers",
            "GET /api/v1/scene/{site}",
            "GET /api/v1/ephemeris",
            "GET /api/v1/terrain/height",
            "GET /api/v1/terrain/layers",
            "GET /api/v1/terrain/exposure",
            "GET /api/v1/ice/probability",
            "GET /api/v1/ice/raster",
            "GET /api/v1/hazards/landing-zones",
            "POST /api/v1/plan",
        ],
    }
