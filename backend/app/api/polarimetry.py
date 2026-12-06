"""Deprecated legacy alias: /api/polarimetry/* (use /api/v1/ice/*)."""

from __future__ import annotations

import math
from typing import Any

import numpy as np
from fastapi import APIRouter, HTTPException, Query, Response

from app import config
from app.core import analysis, ingest, polarimetry
from app.schemas.schemas import IceTargetsResponse

router = APIRouter(prefix="/api/polarimetry", tags=["polarimetry-deprecated"])


@router.get("/ice-targets", response_model=IceTargetsResponse)
def get_ice_targets(
    response: Response,
    cpr_threshold: float = Query(config.DEFAULT_CPR_THRESHOLD, gt=0.0, le=3.0),
    dop_threshold: float = Query(config.DEFAULT_DOP_THRESHOLD, gt=0.01, le=1.0),
) -> dict[str, Any]:
    response.headers["Deprecation"] = "true"
    response.headers["X-API-Warn"] = "Deprecated; migrate to /api/v1/ice/probability"
    try:
        scene = ingest.get_scene()
        res = analysis.get_ice_analysis(scene, cpr_threshold, dop_threshold)
        stride = max(2, scene.shape[0] // 125)
        targets = res["targets"]
        total_p50 = sum(t["mass_p50_kg"] for t in targets)
        total_vol = sum(t["volume_m3"] for t in targets)
        total_area = sum(t["area_m2"] for t in targets)

        cpr_grid = (
            np.round(res["cpr"][::stride, ::stride].astype(np.float64), 4).tolist()
            if res["cpr"] is not None
            else None
        )
        dop_grid = (
            np.round(res["dop"][::stride, ::stride].astype(np.float64), 4).tolist()
            if res["dop"] is not None
            else None
        )
        ice_small = res["candidate_mask"][::stride, ::stride].astype(np.int16)
        prob_small = np.round(res["probability"][::stride, ::stride].astype(np.float64), 4)

        return {
            "type": "FeatureCollection",
            "crs_name": scene.crs_name,
            "data_provenance": scene.data_provenance,
            "inference_mode": res["inference_mode"],
            "features": res["features"],
            "summary": {
                "clusters": len(targets),
                "total_area_m2": round(total_area, 1),
                "total_volume_m3": round(total_vol, 1),
                "total_mass_kg": round(total_p50, 1),
                "coverage_pct": round(float(res["candidate_mask"].mean() * 100.0), 4),
                "max_cpr": round(float(res["cpr"].max()), 4) if res["cpr"] is not None else 0.0,
                "min_dop": round(float(res["dop"].min()), 4) if res["dop"] is not None else 0.0,
                "mean_thickness_m": round(
                    float(np.mean([t["thickness_m"] for t in targets])) if targets else 0.0, 3
                ),
                "pixel_area_m2": round(scene.pixel_size_m**2, 2),
                "sensor": "Chandrayaan-2 DFSAR / LOLA" if scene.has_sar else "LRO LOLA 5m DEM (no local SAR)",
                "site": scene.site_name,
                "site_lonlat": [round(scene.site_lon_deg, 5), round(scene.site_lat_deg, 5)],
                "data_provenance": scene.data_provenance,
            },
            "cpr_grid": cpr_grid,
            "dop_grid": dop_grid,
            "ice_grid": ice_small.tolist(),
            "prob_grid": prob_small.tolist(),
            "grid_size": int(ice_small.shape[0]),
            "thresholds": {"cpr": cpr_threshold, "dop": dop_threshold},
        }
    except FileNotFoundError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.get("/stokes-stats")
def get_stokes_stats(response: Response) -> dict[str, Any]:
    response.headers["Deprecation"] = "true"
    scene = ingest.get_scene()
    if scene.stokes is None:
        return {
            "sar_available": False,
            "data_provenance": scene.data_provenance,
            "bands": {},
            "scene_pixels": int(math.prod(scene.shape)),
        }
    bands = ("S0", "S1", "S2", "S3")
    out: dict[str, Any] = {}
    for name, band in zip(bands, scene.stokes):
        out[name] = {
            "min": round(float(band.min()), 5),
            "max": round(float(band.max()), 5),
            "mean": round(float(band.mean()), 5),
            "std": round(float(band.std()), 5),
        }
    cpr = polarimetry.compute_cpr(scene.stokes[0], scene.stokes[3])
    dop = polarimetry.compute_dop(*scene.stokes)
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
    return {"sar_available": True, "bands": out, "scene_pixels": int(math.prod(scene.shape))}
