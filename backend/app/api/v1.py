"""Lunar Ice Engine API v1 routes: binary rasters, SPICE ephemeris, calibrated
ML ice inference, uncertainty-aware landing zones, and Numba energy pathfinding.
"""

from __future__ import annotations

import datetime as _dt
import hashlib
import io
import json
import threading
import uuid
from collections import OrderedDict
from typing import Any

import anyio
import numpy as np
from fastapi import APIRouter, HTTPException, Query, Request, Response
from fastapi.responses import StreamingResponse
from PIL import Image

from app import config
from app.core import analysis, ingest, solar_model
from app.core import hazards as hazards_core
from app.core import pathfinder as pf_core
from app.core.rovers import get_rover, list_rovers
from app.core.sites import list_sites
from app.schemas.schemas import PathPlanRequest

router = APIRouter(prefix="/api/v1", tags=["v1"])

_job_lock = threading.Lock()
_plan_jobs: OrderedDict[str, dict[str, Any]] = OrderedDict()


def _store_job(job_id: str, payload: dict[str, Any]) -> None:
    with _job_lock:
        _plan_jobs[job_id] = payload
        _plan_jobs.move_to_end(job_id)
        while len(_plan_jobs) > 32:
            _plan_jobs.popitem(last=False)


def _encode_png_gray(arr_u8: np.ndarray) -> bytes:
    img = Image.fromarray(np.ascontiguousarray(arr_u8, dtype=np.uint8))
    buf = io.BytesIO()
    img.save(buf, format="PNG", compress_level=3)
    return buf.getvalue()


def _encode_png_rgba(rgba_u8: np.ndarray) -> bytes:
    img = Image.fromarray(np.ascontiguousarray(rgba_u8, dtype=np.uint8))
    buf = io.BytesIO()
    img.save(buf, format="PNG", compress_level=3)
    return buf.getvalue()


def _etag_check(request: Request, etag: str) -> bool:
    inm = request.headers.get("if-none-match")
    return inm is not None and inm.strip('"') == etag.strip('"')


def _resolve_sun(
    scene,
    epoch_utc: str | None,
    sun_azimuth_deg: float | None,
    sun_elevation_deg: float | None,
) -> tuple[float, float, float, float, str]:
    if sun_azimuth_deg is not None and sun_elevation_deg is not None:
        eaz, eel, esrc = solar_model.earth_az_el(scene.site_lat_deg, scene.site_lon_deg, epoch_utc)
        return float(sun_azimuth_deg), float(sun_elevation_deg), eaz, eel, "manual_override"
    saz, sel, src = solar_model.sun_az_el(scene.site_lat_deg, scene.site_lon_deg, epoch_utc)
    eaz, eel, _ = solar_model.earth_az_el(scene.site_lat_deg, scene.site_lon_deg, epoch_utc)
    if sun_azimuth_deg is not None:
        saz = float(sun_azimuth_deg)
    if sun_elevation_deg is not None:
        sel = float(sun_elevation_deg)
    return saz, sel, eaz, eel, src


@router.get("/sites")
def get_sites() -> dict[str, Any]:
    sites = []
    for s in list_sites():
        real_dem = config.REAL_DIR / s.site_id / f"{s.site_id}_dem_5m.tif"
        sites.append(
            {
                "site_id": s.site_id,
                "name": s.name,
                "lat_deg": s.lat_deg,
                "lon_deg_e": s.lon_deg_e,
                "diameter_km": s.diameter_km,
                "aoi_half_km": s.aoi_half_km,
                "in_lola_87s_5m": s.in_lola_87s_5m,
                "verified": s.verified,
                "source": s.source,
                "local_measured_dem_ready": real_dem.exists(),
            }
        )
    return {"default_site": config.DEFAULT_SITE_ID, "sites": sites}


@router.get("/rovers")
def get_rovers() -> dict[str, Any]:
    rovers = []
    for r in list_rovers():
        rovers.append(
            {
                "rover_id": r.rover_id,
                "name": r.name,
                "description": r.description,
                "mass_kg": r.mass_kg,
                "mass_source": r.mass_source,
                "max_slope_deg": r.max_slope_deg,
                "nominal_speed_ms": r.nominal_speed_ms,
                "battery_capacity_wh": r.battery_capacity_wh,
                "reserve_soc_pct": r.reserve_soc_pct,
                "solar_peak_power_w": r.solar_peak_power_w,
                "psr_dwell_limit_s": r.psr_dwell_limit_s,
                "min_survival_temp_k": r.min_survival_temp_k,
            }
        )
    return {"rovers": rovers}


@router.get("/scene/{site_id}")
def get_scene_metadata(
    site_id: str,
    epoch_utc: str | None = Query(None),
) -> dict[str, Any]:
    try:
        scene = ingest.get_scene(site_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    saz, sel, eaz, eel, src = _resolve_sun(scene, epoch_utc, None, None)
    return {
        "site_id": scene.site_id,
        "site_name": scene.site_name,
        "site_lonlat": [scene.site_lon_deg, scene.site_lat_deg],
        "shape": list(scene.shape),
        "pixel_size_m": scene.pixel_size_m,
        "bounds_m": scene.bounds_m,
        "z_min": round(float(scene.dem.min()), 2),
        "z_max": round(float(scene.dem.max()), 2),
        "crs_name": scene.crs_name,
        "crs_wkt": scene.crs_wkt,
        "data_provenance": scene.data_provenance,
        "is_synthetic": scene.is_synthetic,
        "has_sar": scene.has_sar,
        "interpolated_pct": scene.interpolated_pct,
        "provenance": scene.provenance,
        "sun_azimuth_deg": round(saz, 3),
        "sun_elevation_deg": round(sel, 3),
        "earth_azimuth_deg": round(eaz, 3),
        "earth_elevation_deg": round(eel, 3),
        "ephemeris_source": src,
    }


@router.get("/ephemeris")
def get_ephemeris(
    site: str | None = Query(None),
    epoch_utc: str | None = Query(None),
    days: int = Query(30, ge=1, le=366),
) -> dict[str, Any]:
    scene = ingest.get_scene(site)
    ephem = analysis.get_site_ephemeris(scene)
    saz, sel, eaz, eel, src = _resolve_sun(scene, epoch_utc, None, None)
    sub_lon, sub_lat = solar_model.subsolar_point(epoch_utc)

    dt0 = solar_model.parse_epoch(epoch_utc)
    ts0 = dt0.timestamp()
    ts_arr = ephem["epochs_unix"]
    start_idx = int(np.searchsorted(ts_arr, ts0))
    n_pts = min(len(ts_arr) - start_idx, int(days * 24 / ephem["step_hours"]))
    sl = slice(max(0, start_idx), max(0, start_idx) + max(1, n_pts))
    arc = [
        {
            "epoch_utc": _dt.datetime.fromtimestamp(float(t), tz=_dt.UTC).isoformat(),
            "sun_az_deg": round(float(az), 2),
            "sun_el_deg": round(float(el), 2),
        }
        for t, az, el in zip(
            ts_arr[sl][::2], ephem["sun_az_deg"][sl][::2], ephem["sun_el_deg"][sl][::2]
        )
    ]
    return {
        "site_id": scene.site_id,
        "epoch_utc": dt0.isoformat(),
        "sun_azimuth_deg": round(saz, 3),
        "sun_elevation_deg": round(sel, 3),
        "earth_azimuth_deg": round(eaz, 3),
        "earth_elevation_deg": round(eel, 3),
        "subsolar_lonlat": [sub_lon, sub_lat],
        "ephemeris_source": src,
        "arc": arc,
    }


@router.get("/terrain/height", response_model=None)
def get_terrain_height_binary(
    request: Request,
    site: str | None = Query(None),
    stride: int = Query(2, ge=1, le=8),
) -> Response:
    """Binary uint16 quantized heightmap (`~180 KB` gzipped vs `1.23 MB` JSON)."""
    scene = ingest.get_scene(site)
    dem_s = scene.dem[::stride, ::stride]
    z_min = float(dem_s.min())
    z_max = float(dem_s.max())
    span = max(z_max - z_min, 1e-3)
    q16 = np.clip(np.rint((dem_s - z_min) / span * 65535.0), 0, 65535).astype("<u2")
    raw_bytes = q16.tobytes()
    etag = f'"{hashlib.blake2b(raw_bytes[:4096], digest_size=8).hexdigest()}-{scene.site_id}-s{stride}"'

    headers = {
        "ETag": etag,
        "Cache-Control": "public, max-age=3600",
        "X-Width": str(dem_s.shape[1]),
        "X-Height": str(dem_s.shape[0]),
        "X-Stride": str(stride),
        "X-Pixel-Size-M": str(scene.pixel_size_m * stride),
        "X-Z-Min": f"{z_min:.4f}",
        "X-Z-Max": f"{z_max:.4f}",
        "X-Bounds-Json": json.dumps(scene.bounds_m),
        "X-Data-Provenance": scene.data_provenance,
    }
    if _etag_check(request, etag):
        return Response(status_code=304, headers=headers)
    return Response(content=raw_bytes, media_type="application/octet-stream", headers=headers)


@router.get("/terrain/layers", response_model=None)
def get_terrain_layers_png(
    request: Request,
    site: str | None = Query(None),
    stride: int = Query(2, ge=1, le=8),
    max_slope_deg: float = Query(config.DEFAULT_MAX_SLOPE_DEG, gt=0.5, le=30.0),
) -> Response:
    """RGBA uint8 PNG: R=slope_5m, G=illum_fraction, B=P(slope>limit), A=hillshade."""
    scene = ingest.get_scene(site)
    tr = analysis.get_time_resolved_illumination(scene)
    sl_s = scene.slope[::stride, ::stride]
    sig_s = scene.slope_sigma[::stride, ::stride]
    il_s = tr["illum_fraction"][::stride, ::stride]
    p_exc = hazards_core.slope_exceedance_probability(sl_s, sig_s, max_slope_deg)

    r_u8 = np.clip(sl_s / 45.0 * 255.0, 0, 255).astype(np.uint8)
    g_u8 = np.clip(il_s * 255.0, 0, 255).astype(np.uint8)
    b_u8 = np.clip(p_exc * 255.0, 0, 255).astype(np.uint8)
    if scene.hillshade is not None:
        a_u8 = scene.hillshade[::stride, ::stride].astype(np.uint8)
    else:
        a_u8 = np.full(sl_s.shape, 255, dtype=np.uint8)

    rgba = np.stack([r_u8, g_u8, b_u8, a_u8], axis=-1)
    png_bytes = _encode_png_rgba(rgba)
    etag = f'"layers-{scene.site_id}-s{stride}-{max_slope_deg:.1f}"'
    headers = {"ETag": etag, "Cache-Control": "public, max-age=3600"}
    if _etag_check(request, etag):
        return Response(status_code=304, headers=headers)
    return Response(content=png_bytes, media_type="image/png", headers=headers)


@router.get("/terrain/exposure", response_model=None)
def get_terrain_exposure_png(
    request: Request,
    site: str | None = Query(None),
    az: float | None = Query(None, ge=0.0, le=360.0),
    el: float | None = Query(None, ge=-10.0, le=90.0),
    epoch_utc: str | None = Query(None),
    stride: int = Query(2, ge=1, le=8),
) -> Response:
    """Fast (< 80 ms) horizon-bank lookup returning a uint8 exposure PNG."""
    scene = ingest.get_scene(site)
    saz, sel, eaz, eel, src = _resolve_sun(scene, epoch_utc, az, el)
    bank = analysis.get_horizon_bank(scene)
    exposure, _lit, irradiance = solar_model.illumination_grid(
        scene.dem,
        scene.pixel_size_m,
        sun_azimuth_deg=saz,
        sun_elevation_deg=sel,
        normals=scene.normals,
        include_horizon=True,
        horizon_bank=bank,
        grid_az_offset_deg=solar_model.scene_grid_az_offset_deg(scene),
    )
    expo_s = exposure[::stride, ::stride]
    png_bytes = _encode_png_gray(np.clip(expo_s * 255.0, 0, 255).astype(np.uint8))
    etag = f'"expo-{scene.site_id}-s{stride}-{saz:.1f}-{sel:.2f}"'
    headers = {
        "ETag": etag,
        "Cache-Control": "public, max-age=600",
        "X-Sun-Azimuth-Deg": f"{saz:.3f}",
        "X-Sun-Elevation-Deg": f"{sel:.3f}",
        "X-Earth-Azimuth-Deg": f"{eaz:.3f}",
        "X-Earth-Elevation-Deg": f"{eel:.3f}",
        "X-Ephemeris-Source": src,
        "X-Mean-Irradiance-Wm2": f"{float(irradiance.mean()):.2f}",
    }
    if _etag_check(request, etag):
        return Response(status_code=304, headers=headers)
    return Response(content=png_bytes, media_type="image/png", headers=headers)


@router.get("/ice/probability")
def get_ice_probability(
    site: str | None = Query(None),
    cpr_threshold: float = Query(config.DEFAULT_CPR_THRESHOLD, gt=0.0, le=3.0),
    dop_threshold: float = Query(config.DEFAULT_DOP_THRESHOLD, gt=0.01, le=1.0),
    prob_threshold: float = Query(0.45, ge=0.05, le=0.95),
) -> dict[str, Any]:
    scene = ingest.get_scene(site)
    res = analysis.get_ice_analysis(scene, cpr_threshold, dop_threshold, prob_threshold)
    targets = res["targets"]
    total_p10 = sum(t["mass_p10_kg"] for t in targets)
    total_p50 = sum(t["mass_p50_kg"] for t in targets)
    total_p90 = sum(t["mass_p90_kg"] for t in targets)
    total_area = sum(t["area_m2"] for t in targets)
    total_vol = sum(t["volume_m3"] for t in targets)

    return {
        "type": "FeatureCollection",
        "site_id": scene.site_id,
        "crs_name": scene.crs_name,
        "data_provenance": scene.data_provenance,
        "is_synthetic": scene.is_synthetic,
        "has_sar": scene.has_sar,
        "inference_mode": res["inference_mode"],
        "invalid_stokes_pixels": res["invalid_stokes_pixels"],
        "features": res["features"],
        "targets": targets,
        "summary": {
            "clusters": len(targets),
            "total_area_m2": round(total_area, 1),
            "total_volume_m3": round(total_vol, 1),
            "total_mass_p10_kg": round(total_p10, 1),
            "total_mass_p50_kg": round(total_p50, 1),
            "total_mass_p90_kg": round(total_p90, 1),
            "total_mass_kg": round(total_p50, 1),
            "coverage_pct": round(float(res["candidate_mask"].mean() * 100.0), 4),
            "mean_probability": round(float(res["probability"].mean()), 4),
            "site": scene.site_name,
            "site_lonlat": [scene.site_lon_deg, scene.site_lat_deg],
            "uncertainty_note": "Model probabilities & P10-P90 masses are model estimates (radar cannot uniquely determine ice mass).",
        },
        "thresholds": {
            "cpr": cpr_threshold,
            "dop": dop_threshold,
            "prob": prob_threshold,
        },
    }


@router.get("/ice/raster", response_model=None)
def get_ice_probability_png(
    site: str | None = Query(None),
    cpr_threshold: float = Query(config.DEFAULT_CPR_THRESHOLD, gt=0.0, le=3.0),
    dop_threshold: float = Query(config.DEFAULT_DOP_THRESHOLD, gt=0.01, le=1.0),
    prob_threshold: float = Query(0.45, ge=0.05, le=0.95),
    stride: int = Query(2, ge=1, le=8),
) -> Response:
    scene = ingest.get_scene(site)
    res = analysis.get_ice_analysis(scene, cpr_threshold, dop_threshold, prob_threshold)
    prob_s = res["probability"][::stride, ::stride]
    png_bytes = _encode_png_gray(np.clip(prob_s * 255.0, 0, 255).astype(np.uint8))
    return Response(
        content=png_bytes,
        media_type="image/png",
        headers={
            "Cache-Control": "public, max-age=300",
            "X-Inference-Mode": res["inference_mode"],
            "X-Data-Provenance": scene.data_provenance,
        },
    )


@router.get("/hazards/landing-zones")
def get_v1_landing_zones(
    site: str | None = Query(None),
    max_slope_deg: float = Query(config.DEFAULT_MAX_SLOPE_DEG, gt=0.5, le=30.0),
    search_radius_m: float = Query(config.LANDING_SEARCH_RADIUS_M, gt=100.0, le=10000.0),
    cpr_threshold: float = Query(config.DEFAULT_CPR_THRESHOLD, gt=0.0, le=3.0),
    dop_threshold: float = Query(config.DEFAULT_DOP_THRESHOLD, gt=0.01, le=1.0),
    epoch_utc: str | None = Query(None),
    sun_azimuth_deg: float | None = Query(None, ge=0.0, le=360.0),
    sun_elevation_deg: float | None = Query(None, ge=-10.0, le=90.0),
) -> dict[str, Any]:
    scene = ingest.get_scene(site)
    saz, sel, eaz, eel, _src = _resolve_sun(scene, epoch_utc, sun_azimuth_deg, sun_elevation_deg)
    bank = analysis.get_horizon_bank(scene)
    az_off = solar_model.scene_grid_az_offset_deg(scene)
    exposure, _lit, _irr = solar_model.illumination_grid(
        scene.dem,
        scene.pixel_size_m,
        saz,
        sel,
        normals=scene.normals,
        horizon_bank=bank,
        grid_az_offset_deg=az_off,
    )
    tr = analysis.get_time_resolved_illumination(scene)
    earth_hor = solar_model.lookup_horizon_from_bank(bank, (eaz + az_off) % 360.0)
    earth_vis = eel > earth_hor

    ice_res = analysis.get_ice_analysis(scene, cpr_threshold, dop_threshold)
    zones, zone_features, stats = hazards_core.find_landing_zones(
        slope_deg=scene.slope,
        ice_mask=ice_res["candidate_mask"],
        transform=scene.transform,
        pixel_size_m=scene.pixel_size_m,
        max_slope_deg=max_slope_deg,
        search_radius_m=search_radius_m,
        illumination=exposure,
        illum_fraction=tr["illum_fraction"],
        earth_visible=earth_vis,
        slope_sigma=scene.slope_sigma,
        crs_wkt=scene.crs_wkt,
    )
    hazard_feats = hazards_core.hazard_features(scene.slope, scene.transform, max_slope_deg=max_slope_deg)
    stats["ice_cluster_pixels"] = int(ice_res["candidate_mask"].sum())
    stats["max_slope_threshold_deg"] = max_slope_deg
    return {
        "type": "FeatureCollection",
        "crs_name": scene.crs_name,
        "data_provenance": scene.data_provenance,
        "features": zone_features,
        "zones": zones,
        "hazard_features": hazard_feats,
        "stats": stats,
    }


def execute_plan(request: PathPlanRequest) -> dict[str, Any]:
    """Shared path-planning execution for both v1 and legacy endpoints."""
    scene = ingest.get_scene(request.site)
    rover = get_rover(request.rover_id)
    saz, sel, _eaz, _eel, _src = _resolve_sun(
        scene, request.epoch_utc, request.sun_azimuth_deg, request.sun_elevation_deg
    )
    bank = analysis.get_horizon_bank(scene)
    exposure, _lit, _irr = solar_model.illumination_grid(
        scene.dem,
        scene.pixel_size_m,
        saz,
        sel,
        normals=scene.normals,
        horizon_bank=bank,
        grid_az_offset_deg=solar_model.scene_grid_az_offset_deg(scene),
    )
    tr = analysis.get_time_resolved_illumination(scene)
    ice_res = analysis.get_ice_analysis(scene, request.cpr_threshold, request.dop_threshold)

    effective_max_slope = float(
        request.max_slope_deg if request.max_slope_deg is not None else rover.max_slope_deg
    )
    zones_all: list[dict[str, Any]] = []
    if request.start is None:
        zones_all, _f, _st = hazards_core.find_landing_zones(
            slope_deg=scene.slope,
            ice_mask=ice_res["candidate_mask"],
            transform=scene.transform,
            pixel_size_m=scene.pixel_size_m,
            max_slope_deg=effective_max_slope,
            illumination=exposure,
            illum_fraction=tr["illum_fraction"],
            slope_sigma=scene.slope_sigma,
            crs_wkt=scene.crs_wkt,
        )

    def _comp_label(lbl_map: np.ndarray, x: float, y: float) -> int:
        c, r = ~scene.transform * (x, y)
        ri = int(np.clip(round(r), 0, scene.shape[0] - 1))
        ci = int(np.clip(round(c), 0, scene.shape[1] - 1))
        return int(lbl_map[ri, ci])

    targets_all = ice_res["targets"]
    if request.start is None and request.target is None and zones_all and targets_all:
        from scipy import ndimage

        comp_map, _ = ndimage.label(
            scene.slope < effective_max_slope, structure=np.ones((3, 3), dtype=np.int8)
        )
        chosen_pair: tuple[tuple[float, float], tuple[float, float]] | None = None
        best_rank = 10**9
        for zi, z in enumerate(zones_all):
            zx, zy = float(z["center"]["x"]), float(z["center"]["y"])
            zl = _comp_label(comp_map, zx, zy)
            if zl <= 0:
                continue
            for ti, tgt in enumerate(targets_all):
                tx, ty = float(tgt["center"]["x"]), float(tgt["center"]["y"])
                if _comp_label(comp_map, tx, ty) != zl:
                    continue
                dist_m = float(np.hypot(tx - zx, ty - zy))
                if dist_m < 300.0:
                    continue
                rank = zi + ti
                if rank < best_rank:
                    best_rank = rank
                    chosen_pair = ((zx, zy), (tx, ty))
                    break
        if chosen_pair is not None:
            start_xy, target_xy = chosen_pair
        else:
            start_xy = (float(zones_all[0]["center"]["x"]), float(zones_all[0]["center"]["y"]))
            target_xy = (float(targets_all[0]["center"]["x"]), float(targets_all[0]["center"]["y"]))
    else:
        if request.start is not None:
            start_xy = (request.start.x, request.start.y)
        elif zones_all:
            start_xy = (float(zones_all[0]["center"]["x"]), float(zones_all[0]["center"]["y"]))
        else:
            lit_flat = np.where(exposure > 0.01, scene.slope, 999.0)
            r0, c0 = np.unravel_index(int(np.argmin(lit_flat)), lit_flat.shape)
            sx, sy = scene.transform * (c0 + 0.5, r0 + 0.5)
            start_xy = (float(sx), float(sy))

        if request.target is not None:
            target_xy = (request.target.x, request.target.y)
        elif targets_all:
            target_xy = (float(targets_all[0]["center"]["x"]), float(targets_all[0]["center"]["y"]))
        else:
            r1, c1 = np.unravel_index(int(np.argmin(scene.dem)), scene.dem.shape)
            tx, ty = scene.transform * (c1 + 0.5, r1 + 0.5)
            target_xy = (float(tx), float(ty))

    res = pf_core.astar(
        dem=scene.dem,
        slope_deg=scene.slope,
        exposure=exposure,
        start_xy=start_xy,
        goal_xy=target_xy,
        transform=scene.transform,
        pixel_size_m=scene.pixel_size_m,
        max_slope_deg=effective_max_slope,
        w1=request.w1_distance,
        w2=request.w2_slope,
        w3=request.w3_solar,
        rover=rover,
    )
    built = pf_core.build_waypoints(
        dem=scene.dem,
        slope_deg=scene.slope,
        exposure=exposure,
        normals=scene.normals,
        cells=res.indices,
        transform=scene.transform,
        pixel_size_m=scene.pixel_size_m,
        rover=rover,
        crs_wkt=scene.crs_wkt,
        target_xy=target_xy,
        allow_recharge_waits=request.allow_recharge_waits,
    )
    stats = dict(built["stats"])
    stats["nodes_expanded"] = res.nodes_expanded
    coords = [[wp["x"], wp["y"]] for wp in built["waypoints"]]
    sun_vec = tuple(round(float(v), 6) for v in solar_model.sun_vector_enu(saz, sel))
    job_id = uuid.uuid4().hex[:12]

    payload = {
        "job_id": job_id,
        "data_provenance": scene.data_provenance,
        "waypoints": built["waypoints"],
        "telemetry": built["telemetry"],
        "stats": stats,
        "path_line_geojson": {
            "type": "Feature",
            "properties": {"name": "traverse", **stats},
            "geometry": {"type": "LineString", "coordinates": coords},
        },
        "sun_vector_enu": sun_vec,
    }
    _store_job(job_id, payload)
    return payload


@router.post("/plan")
async def plan_v1(request: PathPlanRequest) -> dict[str, Any]:
    try:
        return await anyio.to_thread.run_sync(execute_plan, request)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.get("/plan/{job_id}")
def get_plan_job(job_id: str) -> dict[str, Any]:
    with _job_lock:
        job = _plan_jobs.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail=f"Plan job {job_id!r} not found")
    return job


@router.get("/plan/{job_id}/events")
async def stream_plan_events(job_id: str) -> StreamingResponse:
    with _job_lock:
        job = _plan_jobs.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail=f"Plan job {job_id!r} not found")

    async def gen():
        yield f"event: progress\ndata: {json.dumps({'job_id': job_id, 'progress': 1.0, 'status': job['stats']['status']})}\n\n"
        yield f"event: complete\ndata: {json.dumps({'job_id': job_id, 'stats': job['stats']})}\n\n"

    return StreamingResponse(gen(), media_type="text/event-stream")
