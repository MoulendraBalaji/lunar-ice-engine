"""POST /api/pathfinder/plan - solar-aware A* rover route + telemetry array."""

from __future__ import annotations

import numpy as np
from fastapi import APIRouter, HTTPException

from app import config
from app.core import ingest
from app.core import hazards as hazards_core
from app.core import pathfinder as pf_core
from app.core.polarimetry import (
    cluster_targets,
    compute_cpr,
    compute_dop,
    depth_inversion,
    detect_ice_mask,
)
from app.core.solar_model import sun_vector_enu
from app.schemas.schemas import PathPlanRequest, PathPlanResponse

router = APIRouter(prefix="/api/pathfinder", tags=["pathfinder"])


def _dataset_key(sun_az: float, sun_el: float) -> tuple:
    return (
        ingest._mtime(config.DEM_PATH),
        round(sun_az, 3),
        round(sun_el, 3),
    )


@router.post("/plan", response_model=PathPlanResponse)
def plan_traversal(request: PathPlanRequest) -> dict:
    """Compute the optimal landing-zone -> ice-deposit rover traverse.

    Defaults resolve to the highest-scoring safe landing zone and the
    richest detected ice cluster when start/target are omitted. The A*
    search honours the slope mobility ceiling, cliff guards, and the
    weighted cost function from the mission spec; waypoints ship with full
    battery / heading / pitch / roll / exposure telemetry.
    """
    try:
        rs = ingest.get_rasters()
        slope, normals, exposure, _lit = hazards_core.scene_layers(
            rs.dem,
            rs.pixel_size_m,
            _dataset_key(request.sun_azimuth_deg, request.sun_elevation_deg),
            request.sun_azimuth_deg,
            request.sun_elevation_deg,
        )

        s0, s1, s2, s3 = rs.stokes
        cpr = compute_cpr(s0, s3)
        dop = compute_dop(s0, s1, s2, s3)
        ice_mask = detect_ice_mask(cpr, dop, request.cpr_threshold, request.dop_threshold, s0=s0)

        zones, _feats, _stats = hazards_core.find_landing_zones(
            slope_deg=slope,
            ice_mask=ice_mask,
            transform=rs.transform,
            pixel_size_m=rs.pixel_size_m,
            max_slope_deg=request.max_slope_deg,
            illumination=exposure,
        )

        # ---- resolve start ------------------------------------------------
        if request.start is not None:
            start_xy = (request.start.x, request.start.y)
        elif zones:
            start_xy = (zones[0]["center"]["x"], zones[0]["center"]["y"])
        else:
            raise HTTPException(status_code=422, detail="No safe landing zone found; relax thresholds.")

        # ---- resolve target -------------------------------------------------
        thickness, _conc = depth_inversion(
            cpr, dop, ice_mask, config.DEFAULT_CPR_THRESHOLD, config.DEFAULT_DOP_THRESHOLD
        )
        targets, _tfeat = cluster_targets(
            ice_mask, cpr, dop, thickness, rs.transform, rs.pixel_size_m
        )

        if request.target is not None:
            target_xy = (request.target.x, request.target.y)
        elif targets:
            first = targets[0]["center"]
            target_xy = (float(first["x"]), float(first["y"]))
        else:
            # Fall back to the deepest point of the crater floor.
            row, col = np.unravel_index(int(np.argmin(rs.dem)), rs.dem.shape)
            tx, ty = rs.transform * (col + 0.5, row + 0.5)
            target_xy = (float(tx), float(ty))

        result = pf_core.astar(
            dem=rs.dem,
            slope_deg=slope,
            exposure=exposure,
            start_xy=start_xy,
            goal_xy=target_xy,
            transform=rs.transform,
            pixel_size_m=rs.pixel_size_m,
            max_slope_deg=request.max_slope_deg,
            w1=request.w1_distance,
            w2=request.w2_slope,
            w3=request.w3_solar,
        )

        built = pf_core.build_waypoints(
            dem=rs.dem,
            slope_deg=slope,
            exposure=exposure,
            normals=normals,
            cells=result.indices,
            transform=rs.transform,
            pixel_size_m=rs.pixel_size_m,
            target_xy=target_xy,
        )
        stats = dict(built["stats"])
        stats["nodes_expanded"] = result.nodes_expanded

        coords = [[wp["x"], wp["y"]] for wp in built["waypoints"]]
        path_line = {
            "type": "Feature",
            "properties": {"name": "traverse", **stats},
            "geometry": {"type": "LineString", "coordinates": coords},
        }

        sun_vec = tuple(round(float(v), 6) for v in sun_vector_enu(request.sun_azimuth_deg, request.sun_elevation_deg))

        return {
            "waypoints": built["waypoints"],
            "telemetry": built["telemetry"],
            "stats": stats,
            "path_line_geojson": path_line,
            "sun_vector_enu": sun_vec,
        }
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=503, detail=f"Dataset missing: {exc}") from exc
    except HTTPException:
        raise
    except Exception as exc:  # pragma: no cover - defensive
        raise HTTPException(status_code=500, detail=f"Path planning failed: {exc}") from exc
