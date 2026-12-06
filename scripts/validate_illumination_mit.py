#!/usr/bin/env python3
"""Validate Lunar Ice Engine's SPICE + near/far spherical horizon-bank model against
NASA/MIT LOLA Polar Average Visibility product (Mazarico et al. 2011):
  AVGVISIB_85S_060M_201608.IMG / .LBL (60 m/px, 85-90S)
and regional LOLA 240 m DEM:
  LDEM_75S_240M.IMG / .LBL
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from rasterio.transform import from_origin
from rasterio.warp import Resampling, reproject

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from app import config
from app.core import analysis, ingest, solar_model
from app.core import crs as crs_core

IMG_PATH = config.VALIDATION_DIR / "AVGVISIB_85S_060M_201608.IMG"
DEM240_PATH = config.VALIDATION_DIR / "LDEM_75S_240M.IMG"
OUT_JSON = config.VALIDATION_DIR / "illumination_validation.json"


def _load_mit_vis() -> tuple[np.ndarray, any]:
    n = 5058
    ps_ref = 60.0
    raw = np.fromfile(IMG_PATH, dtype="<i2").reshape((n, n))
    ref_vis = raw.astype(np.float32) * 0.00004
    ref_transform = from_origin(-(2528.5 + 0.5) * ps_ref, (2528.5 + 0.5) * ps_ref, ps_ref, ps_ref)
    return ref_vis, ref_transform


def _metrics(ref_arr: np.ndarray, pred_arr: np.ndarray) -> dict:
    diff = pred_arr - ref_arr
    rmse = float(np.sqrt(np.mean(diff**2)))
    mae = float(np.mean(np.abs(diff)))
    bias = float(np.mean(diff))
    if float(np.std(ref_arr)) > 1e-6 and float(np.std(pred_arr)) > 1e-6:
        corr = float(np.corrcoef(ref_arr.ravel(), pred_arr.ravel())[0, 1])
    else:
        corr = None
    psr_ref = ref_arr <= 0.005
    psr_pred = pred_arr <= 0.005
    inter = int(np.logical_and(psr_ref, psr_pred).sum())
    union = int(np.logical_or(psr_ref, psr_pred).sum())
    psr_iou = float(inter / union) if union > 0 else 1.0
    return {
        "rmse": round(rmse, 4),
        "mae": round(mae, 4),
        "bias": round(bias, 4),
        "pearson_r": round(corr, 4) if corr is not None else None,
        "psr_agreement_iou": round(psr_iou, 4),
        "ref_mean_illum": round(float(ref_arr.mean()), 4),
        "pred_mean_illum": round(float(pred_arr.mean()), 4),
        "ref_psr_pct": round(100.0 * float(psr_ref.mean()), 2),
        "pred_psr_pct": round(100.0 * float(psr_pred.mean()), 2),
    }


def validate_site(site_id: str = "Faustini_F2_DSC") -> dict:
    if not IMG_PATH.exists():
        raise FileNotFoundError(f"Missing MIT validation raster: {IMG_PATH}")

    ref_vis, ref_transform = _load_mit_vis()
    n = ref_vis.shape[0]
    ps_ref = 60.0

    # 1. Local 5 m AOI + 200 km far-field horizon validation on Faustini_F2_DSC
    scene = ingest.get_scene(site_id)
    tr = analysis.get_time_resolved_illumination(scene)
    pred_5m = tr["illum_fraction"].astype(np.float32)

    c0_f, r0_f = ~ref_transform * (scene.bounds_m["minx"], scene.bounds_m["maxy"])
    c1_f, r1_f = ~ref_transform * (scene.bounds_m["maxx"], scene.bounds_m["miny"])
    r0 = max(0, int(np.floor(min(r0_f, r1_f))))
    r1 = min(n, int(np.ceil(max(r0_f, r1_f))))
    c0 = max(0, int(np.floor(min(c0_f, c1_f))))
    c1 = min(n, int(np.ceil(max(c0_f, c1_f))))

    ref_crop = ref_vis[r0:r1, c0:c1]
    crop_transform = from_origin(
        ref_transform.c + c0 * ps_ref,
        ref_transform.f - r0 * ps_ref,
        ps_ref,
        ps_ref,
    )
    pred_60m = np.zeros_like(ref_crop, dtype=np.float32)
    reproject(
        source=pred_5m,
        destination=pred_60m,
        src_transform=scene.transform,
        src_crs=scene.crs_wkt,
        dst_transform=crop_transform,
        dst_crs=scene.crs_wkt,
        resampling=Resampling.average,
    )

    inner_ref = ref_crop[1:-1, 1:-1]
    inner_pred = pred_60m[1:-1, 1:-1]
    local_metrics = _metrics(inner_ref, inner_pred)

    # 2. Broad 60x60 km Faustini Crater rim+floor test at 240 m/px vs AVGVISIB_85S_060M
    regional_metrics: dict | None = None
    if DEM240_PATH.exists():
        n_far = 3812
        ps_far = 240.0
        far_dem = np.fromfile(DEM240_PATH, dtype="<i2").reshape((n_far, n_far)).astype(np.float32) * 0.5
        far_transform = from_origin(-(1905.5 + 0.5) * ps_far, (1905.5 + 0.5) * ps_far, ps_far, ps_far)
        fx, fy = crs_core.project_from_lonlat(77.0, -87.3, scene.crs_wkt)
        fc, fr = ~far_transform * (fx, fy)
        half_px = 125  # +/- 30 km (60x60 km covering full 40 km Faustini rim + floor)
        margin_px = 650  # ~156 km horizon margin
        rr0 = int(round(fr)) - half_px
        cc0 = int(round(fc)) - half_px
        aoi_h = aoi_w = 2 * half_px
        win_full = far_dem[rr0 - margin_px : rr0 + aoi_h + margin_px, cc0 - margin_px : cc0 + aoi_w + margin_px]
        reg_bank = solar_model.build_horizon_bank(
            win_full,
            (aoi_h, aoi_w),
            margin_px=margin_px,
            pixel_size_m=ps_far,
            az_step_deg=6.0,
            max_range_m=150_000.0,
            step_m=480.0,
        )
        ephem = analysis.get_site_ephemeris(scene)
        step = max(1, round(24.0 / ephem["step_hours"]))
        n_yr = min(len(ephem["sun_az_deg"]), int(365.25 * 24.0 / ephem["step_hours"]))
        grid_az = (ephem["sun_az_deg"][:n_yr:step] + 77.0) % 360.0
        reg_pred_240m, _ = solar_model._time_resolved_numba(
            reg_bank,
            np.ascontiguousarray(grid_az, dtype=np.float32),
            np.ascontiguousarray(ephem["sun_el_deg"][:n_yr:step], dtype=np.float32),
            6.0,
            solar_model._HORIZON_MIN_DEG,
            solar_model._HORIZON_STEP_DEG,
            float(config.SOLAR_DISC_HALF_ANGLE_DEG),
            float(ephem["step_hours"] * step),
        )
        reg_transform = from_origin(
            far_transform.c + cc0 * ps_far,
            far_transform.f - rr0 * ps_far,
            ps_far,
            ps_far,
        )
        reg_ref_240m = np.zeros_like(reg_pred_240m, dtype=np.float32)
        reproject(
            source=ref_vis,
            destination=reg_ref_240m,
            src_transform=ref_transform,
            src_crs=scene.crs_wkt,
            dst_transform=reg_transform,
            dst_crs=scene.crs_wkt,
            resampling=Resampling.average,
        )
        regional_metrics = {
            "region": "Faustini Crater 60x60 km rim+PSR (87.3S, 77.0E, 240 m/px)",
            "grid_shape": list(reg_pred_240m.shape),
            **_metrics(reg_ref_240m[2:-2, 2:-2], reg_pred_240m[2:-2, 2:-2]),
        }

    report = {
        "site_id": site_id,
        "reference_product": "AVGVISIB_85S_060M_201608 (Mazarico et al. 2011, 60 m/px)",
        "model_notes": "Combined 5 m local horizon (0-2 km) + spherical LOLA 240 m far-field horizon (1.8-200 km) with meridian convergence",
        "grid_shape_60m": list(inner_ref.shape),
        **local_metrics,
        "regional_crater_validation": regional_metrics,
    }
    OUT_JSON.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    return report


if __name__ == "__main__":
    validate_site()
