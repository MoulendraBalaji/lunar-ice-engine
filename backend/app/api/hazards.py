"""GET /api/hazards/landing-zones - slope hazards & landing corridors.

Also exposes ``GET /api/hazards/terrain``: a wire-optimised elevation /
slope / passability grid (plus the OHRC optical texture) used by the 3D
lunar canvas for heightmap displacement and hazard tinting.
"""

from __future__ import annotations

import base64
import io

from fastapi import APIRouter, HTTPException, Query

from app import config
from app.core import ingest
from app.core import hazards as hazards_core
from app.core.polarimetry import (
    compute_cpr,
    compute_dop,
    depth_inversion,
    detect_ice_mask,
)
from app.schemas.schemas import LandingZonesResponse, TerrainGridResponse
from app.core.solar_model import sun_vector_enu

router = APIRouter(prefix="/api/hazards", tags=["hazards"])

_terrain_cache: dict[tuple, dict] = {}


def _ohrc_data_uri(ohrc, max_px: int = 512) -> str:
    """Encode the OHRC raster as a base64 PNG data URI."""
    try:
        from PIL import Image

        img = Image.fromarray(ohrc.astype("uint8"), mode="L")
        if max(img.size) > max_px:
            img = img.resize((max_px, int(max_px * ohrc.shape[0] / ohrc.shape[1])), Image.LANCZOS)
        buf = io.BytesIO()
        img.save(buf, format="PNG", optimize=True)
        return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")
    except Exception:  # pragma: no cover - Pillow is a hard dep; be safe anyway
        return ""


def _downsample(arr, stride: int):
    small = arr[::stride, ::stride]
    return small.tolist()


def _dataset_key(sun_az: float, sun_el: float) -> tuple:
    return (
        ingest._mtime(config.DEM_PATH),
        ingest._mtime(config.OHRC_PATH),
        round(sun_az, 3),
        round(sun_el, 3),
    )


@router.get("/landing-zones", response_model=LandingZonesResponse)
def get_landing_zones(
    max_slope_deg: float = Query(
        config.DEFAULT_MAX_SLOPE_DEG, gt=0.5, le=30.0, description="Impassable slope limit"
    ),
    search_radius_m: float = Query(
        config.LANDING_SEARCH_RADIUS_M, gt=100.0, le=10000.0,
        description="Landing corridor radius around ice clusters",
    ),
    cpr_threshold: float = Query(config.DEFAULT_CPR_THRESHOLD, gt=0.0, le=3.0),
    dop_threshold: float = Query(config.DEFAULT_DOP_THRESHOLD, gt=0.01, le=1.0),
    sun_azimuth_deg: float = Query(config.SUN_AZIMUTH_DEG, ge=0.0, le=360.0),
    sun_elevation_deg: float = Query(config.SUN_ELEVATION_DEG, ge=-10.0, le=90.0),
) -> dict:
    """Classify slope hazards and rank optimal landing zones near the ice."""
    try:
        rs = ingest.get_rasters()
        slope, _normals, exposure, _lit = hazards_core.scene_layers(
            rs.dem, rs.pixel_size_m, _dataset_key(sun_azimuth_deg, sun_elevation_deg),
            sun_azimuth_deg, sun_elevation_deg,
        )

        s0, s1, s2, s3 = rs.stokes
        cpr = compute_cpr(s0, s3)
        dop = compute_dop(s0, s1, s2, s3)
        ice_mask = detect_ice_mask(cpr, dop, cpr_threshold, dop_threshold, s0=s0)

        zones, zone_features, stats = hazards_core.find_landing_zones(
            slope_deg=slope,
            ice_mask=ice_mask,
            transform=rs.transform,
            pixel_size_m=rs.pixel_size_m,
            max_slope_deg=max_slope_deg,
            search_radius_m=search_radius_m,
            illumination=exposure,
        )
        hazard_feats = hazards_core.hazard_features(
            slope, rs.transform, max_slope_deg=max_slope_deg
        )

        stats.update(
            {
                "ice_cluster_pixels": int(ice_mask.sum()),
                "max_slope_threshold_deg": max_slope_deg,
                "search_radius_m": search_radius_m,
            }
        )

        return {
            "type": "FeatureCollection",
            "crs_name": ingest.crs_name(rs),
            "features": zone_features,
            "zones": zones,
            "hazard_features": hazard_feats,
            "stats": stats,
        }
    except FileNotFoundError as exc:
        raise HTTPException(status_code=503, detail=f"Dataset missing: {exc}") from exc
    except Exception as exc:  # pragma: no cover - defensive
        raise HTTPException(status_code=500, detail=f"Hazard analysis failed: {exc}") from exc


@router.get("/terrain", response_model=TerrainGridResponse)
def get_terrain_grid(
    stride: int = Query(2, ge=1, le=8, description="DEM downsampling stride"),
    include_texture: bool = Query(True, description="Embed OHRC PNG data URI"),
    sun_azimuth_deg: float = Query(config.SUN_AZIMUTH_DEG, ge=0.0, le=360.0),
    sun_elevation_deg: float = Query(config.SUN_ELEVATION_DEG, ge=-10.0, le=90.0),
) -> dict:
    """Wire-format DEM + slope grid powering the 3D terrain displacement."""
    try:
        cache_key = ("terrain", *_dataset_key(sun_azimuth_deg, sun_elevation_deg), stride, include_texture)
        cached = _terrain_cache.get(cache_key)
        if cached is not None:
            return cached

        rs = ingest.get_rasters()
        slope, _normals, exposure, _lit = hazards_core.scene_layers(
            rs.dem, rs.pixel_size_m, _dataset_key(sun_azimuth_deg, sun_elevation_deg),
            sun_azimuth_deg, sun_elevation_deg,
        )
        passable = hazards_core.passable_mask(slope, config.DEFAULT_MAX_SLOPE_DEG)

        elevations_small = [
            [round(v, 2) for v in row] for row in _downsample(rs.dem, stride)
        ]
        slopes_small = [[round(v, 3) for v in row] for row in _downsample(slope, stride)]
        passable_small = [[int(v) for v in row] for row in _downsample(passable, stride)]
        exposure_small = [[round(v, 4) for v in row] for row in _downsample(exposure, stride)]

        payload = {
            "width": len(elevations_small[0]),
            "height": len(elevations_small),
            "stride": stride,
            "pixel_size_m": rs.pixel_size_m * stride,
            "bounds_m": rs.bounds_m,
            "z_min": round(float(rs.dem.min()), 2),
            "z_max": round(float(rs.dem.max()), 2),
            "elevations": elevations_small,
            "slopes": slopes_small,
            "passable": passable_small,
            "exposure": exposure_small,
            "sun_vector_enu": tuple(
                round(float(v), 6) for v in sun_vector_enu(sun_azimuth_deg, sun_elevation_deg)
            ),
            "sun_azimuth_deg": sun_azimuth_deg,
            "sun_elevation_deg": sun_elevation_deg,
            "site_lonlat": (config.SITE_LONGITUDE_DEG, config.SITE_LATITUDE_DEG),
            "ohrc_texture_uri": _ohrc_data_uri(rs.ohrc) if include_texture else None,
        }
        _terrain_cache.clear()
        _terrain_cache[cache_key] = payload
        return payload
    except FileNotFoundError as exc:
        raise HTTPException(status_code=503, detail=f"Dataset missing: {exc}") from exc
    except Exception as exc:  # pragma: no cover - defensive
        raise HTTPException(status_code=500, detail=f"Terrain packaging failed: {exc}") from exc
