"""GET /api/polarimetry/ice-targets - CPR/DOP metrics & GeoJSON ice targets."""

from __future__ import annotations

import math

from fastapi import APIRouter, HTTPException, Query

from app import config
from app.core import ingest, polarimetry
from app.schemas.schemas import IceTargetsResponse

router = APIRouter(prefix="/api/polarimetry", tags=["polarimetry"])


@router.get("/ice-targets", response_model=IceTargetsResponse)
def get_ice_targets(
    cpr_threshold: float = Query(
        config.DEFAULT_CPR_THRESHOLD, gt=0.0, le=3.0, description="CPR anomaly threshold"
    ),
    dop_threshold: float = Query(
        config.DEFAULT_DOP_THRESHOLD, gt=0.01, le=1.0, description="DOP suppression ceiling"
    ),
) -> dict:
    """Detect subsurface water-ice from the DFSAR Stokes cube.

    Applies the joint anomaly filter ``CPR > tau_cpr`` AND ``DOP < tau_dop``,
    runs the 0-5 m depth inversion, vectorises clusters into a GeoJSON
    FeatureCollection, and ships downsampled CPR/DOP/ice rasters so the
    frontend can render heat-maps without re-downloading full imagery.
    """
    try:
        rs = ingest.get_rasters()
        analysis = polarimetry.analyse_polarimetry(
            stokes=rs.stokes,
            transform=rs.transform,
            pixel_size_m=rs.pixel_size_m,
            cpr_threshold=cpr_threshold,
            dop_threshold=dop_threshold,
        )

        total_volume = analysis["summary"]["total_volume_m3"]
        summary = {
            **analysis["summary"],
            "total_mass_kg": round(float(total_volume) * config.ICE_DENSITY_KG_M3, 1),
            "pixel_area_m2": round(rs.pixel_size_m**2, 2),
            "sensor": "Chandrayaan-2 DFSAR S-band",
            "site": "Faustini crater PSR",
            "site_lonlat": (
                round(config.SITE_LONGITUDE_DEG, 5),
                round(config.SITE_LATITUDE_DEG, 5),
            ),
        }

        return {
            "type": "FeatureCollection",
            "crs_name": ingest.crs_name(rs),
            "features": analysis["features"],
            "summary": summary,
            "cpr_grid": analysis["cpr_grid"],
            "dop_grid": analysis["dop_grid"],
            "ice_grid": analysis["ice_grid"],
            "grid_size": analysis["grid_size"],
            "thresholds": analysis["thresholds"],
        }
    except FileNotFoundError as exc:
        raise HTTPException(status_code=503, detail=f"Dataset missing: {exc}") from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:  # pragma: no cover - defensive
        raise HTTPException(status_code=500, detail=f"Polarimetry failed: {exc}") from exc


@router.get("/stokes-stats")
def get_stokes_stats() -> dict:
    """Raw Stokes band statistics for sensor-health dashboards."""
    rs = ingest.get_rasters()
    bands = ("S0", "S1", "S2", "S3")
    out = {}
    for name, band in zip(bands, rs.stokes):
        out[name] = {
            "min": round(float(band.min()), 5),
            "max": round(float(band.max()), 5),
            "mean": round(float(band.mean()), 5),
            "std": round(float(band.std()), 5),
        }
    cpr = polarimetry.compute_cpr(rs.stokes[0], rs.stokes[3])
    dop = polarimetry.compute_dop(*rs.stokes)
    out["CPR"] = {
        "max": round(float(cpr.max()), 4),
        "mean": round(float(cpr.mean()), 4),
        "pixels_above_1": int((cpr > 1.0).sum()),
    }
    out["DOP"] = {
        "min": round(float(dop.min()), 4),
        "mean": round(float(dop.mean()), 4),
        "pixels_below_013": int((dop < 0.13).sum()),
    }
    return {"bands": out, "scene_pixels": int(math.prod(rs.shape))}
