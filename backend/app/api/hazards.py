"""Deprecated legacy alias: /api/hazards/* (use /api/v1/hazards/* and /api/v1/terrain/*)."""

from __future__ import annotations

import base64
import io
from typing import Any

import numpy as np
from fastapi import APIRouter, HTTPException, Query, Response
from PIL import Image

from app import config
from app.api.v1 import get_v1_landing_zones
from app.core import analysis, ingest, solar_model
from app.core import hazards as hazards_core
from app.schemas.schemas import LandingZonesResponse, TerrainGridResponse

router = APIRouter(prefix="/api/hazards", tags=["hazards-deprecated"])


def _hillshade_data_uri(arr: np.ndarray | None, max_px: int = 512) -> str:
    if arr is None:
        return ""
    img = Image.fromarray(arr.astype("uint8"))
    if max(img.size) > max_px:
        img = img.resize((max_px, int(max_px * arr.shape[0] / arr.shape[1])), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


@router.get("/landing-zones", response_model=LandingZonesResponse)
def get_landing_zones(
    response: Response,
    max_slope_deg: float = Query(config.DEFAULT_MAX_SLOPE_DEG, gt=0.5, le=30.0),
    search_radius_m: float = Query(config.LANDING_SEARCH_RADIUS_M, gt=100.0, le=10000.0),
    cpr_threshold: float = Query(config.DEFAULT_CPR_THRESHOLD, gt=0.0, le=3.0),
    dop_threshold: float = Query(config.DEFAULT_DOP_THRESHOLD, gt=0.01, le=1.0),
    sun_azimuth_deg: float = Query(config.SUN_AZIMUTH_DEG, ge=0.0, le=360.0),
    sun_elevation_deg: float = Query(config.SUN_ELEVATION_DEG, ge=-10.0, le=90.0),
) -> dict[str, Any]:
    response.headers["Deprecation"] = "true"
    response.headers["X-API-Warn"] = "Deprecated; migrate to /api/v1/hazards/landing-zones"
    return get_v1_landing_zones(
        site=None,
        max_slope_deg=max_slope_deg,
        search_radius_m=search_radius_m,
        cpr_threshold=cpr_threshold,
        dop_threshold=dop_threshold,
        epoch_utc=None,
        sun_azimuth_deg=sun_azimuth_deg,
        sun_elevation_deg=sun_elevation_deg,
    )


@router.get("/terrain", response_model=TerrainGridResponse)
def get_terrain_grid(
    response: Response,
    stride: int = Query(2, ge=1, le=8),
    include_texture: bool = Query(True),
    max_slope_deg: float = Query(config.DEFAULT_MAX_SLOPE_DEG, gt=0.5, le=30.0),
    sun_azimuth_deg: float = Query(config.SUN_AZIMUTH_DEG, ge=0.0, le=360.0),
    sun_elevation_deg: float = Query(config.SUN_ELEVATION_DEG, ge=-10.0, le=90.0),
) -> dict[str, Any]:
    response.headers["Deprecation"] = "true"
    response.headers["X-API-Warn"] = "Deprecated; migrate to binary /api/v1/terrain/height & /exposure"
    try:
        scene = ingest.get_scene()
        bank = analysis.get_horizon_bank(scene)
        exposure, _lit, _irr = solar_model.illumination_grid(
            scene.dem,
            scene.pixel_size_m,
            sun_azimuth_deg=sun_azimuth_deg,
            sun_elevation_deg=sun_elevation_deg,
            normals=scene.normals,
            horizon_bank=bank,
            grid_az_offset_deg=solar_model.scene_grid_az_offset_deg(scene),
        )
        passable = hazards_core.passable_mask(scene.slope, max_slope_deg)

        dem_s = np.round(scene.dem[::stride, ::stride].astype(np.float64), 2)
        slope_s = np.round(scene.slope[::stride, ::stride].astype(np.float64), 3)
        pass_s = passable[::stride, ::stride].astype(np.int16)
        expo_s = np.round(exposure[::stride, ::stride].astype(np.float64), 4)

        return {
            "width": int(dem_s.shape[1]),
            "height": int(dem_s.shape[0]),
            "stride": stride,
            "pixel_size_m": scene.pixel_size_m * stride,
            "bounds_m": scene.bounds_m,
            "z_min": round(float(scene.dem.min()), 2),
            "z_max": round(float(scene.dem.max()), 2),
            "data_provenance": scene.data_provenance,
            "elevations": dem_s.tolist(),
            "slopes": slope_s.tolist(),
            "passable": pass_s.tolist(),
            "exposure": expo_s.tolist(),
            "sun_vector_enu": tuple(
                round(float(v), 6) for v in solar_model.sun_vector_enu(sun_azimuth_deg, sun_elevation_deg)
            ),
            "sun_azimuth_deg": sun_azimuth_deg,
            "sun_elevation_deg": sun_elevation_deg,
            "site_lonlat": (scene.site_lon_deg, scene.site_lat_deg),
            "ohrc_texture_uri": _hillshade_data_uri(scene.hillshade) if include_texture else None,
        }
    except FileNotFoundError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
