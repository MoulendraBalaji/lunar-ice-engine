"""Vidura Conscience - Subsurface Ice Detection & Solar-Aware Lunar Rover
Navigation Engine. FastAPI application entrypoint."""

from __future__ import annotations

import contextlib
import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import config
from app.api import hazards, pathfinder, polarimetry
from app.schemas.schemas import HealthResponse
from app.utils.generate_mock_data import dataset_paths, ensure_dataset

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(levelname)s: %(message)s")
log = logging.getLogger("vidura")


@contextlib.asynccontextmanager
async def lifespan(_app: FastAPI):
    """Bootstrap the raw raster archive on first launch."""
    config.ensure_data_directories()
    try:
        generated = ensure_dataset()
        if generated:
            log.info("Synthetic Faustini PSR dataset generated in %s", config.RAW_DIR)
        else:
            log.info("Raw dataset present at %s", config.RAW_DIR)
    except Exception as exc:  # pragma: no cover - startup resilience
        log.error("Dataset bootstrap failed: %s", exc)
    yield


app = FastAPI(
    title=config.API_TITLE,
    version=config.API_VERSION,
    description=(
        "Ingests Chandrayaan-2 DFSAR polarimetry, OHRC optical imagery and "
        "lunar DEMs to detect subsurface ice in South Polar PSRs, analyse "
        "landing hazards, and plan solar-optimised rover traverses."
    ),
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=config.CORS_ALLOW_ORIGINS,
    allow_origin_regex=r"^http://(localhost|127\.0\.0\.1)(:\d+)?$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(polarimetry.router)
app.include_router(hazards.router)
app.include_router(pathfinder.router)


@app.get("/api/health", response_model=HealthResponse, tags=["system"])
def health() -> dict:
    products = dataset_paths()
    paths = {k: str(v) for k, v in products.items()}
    ready = all(p.exists() for p in products.values())
    return {
        "status": "NOMINAL" if ready else "BOOTSTRAPPING",
        "version": config.API_VERSION,
        "datasets_ready": ready,
        "dataset_files": paths,
    }


@app.get("/", tags=["system"])
def root() -> dict:
    return {
        "mission": "Vidura Conscience",
        "engine": "Subsurface Ice Detection & Solar-Aware Lunar Rover Navigation",
        "docs": "/docs",
        "endpoints": [
            "GET /api/polarimetry/ice-targets",
            "GET /api/polarimetry/stokes-stats",
            "GET /api/hazards/landing-zones",
            "GET /api/hazards/terrain",
            "POST /api/pathfinder/plan",
            "GET /api/health",
        ],
    }
