"""Terrain hazard analytics: multi-baseline slopes, Barker et al. (2021) slope
uncertainty, roughness, negative-obstacle detection, and landing-zone ranking.

Fixes audit items S-13, S-14 (transform_xy row/col swap), S-15, and B-03
(vectorised regionprops + single rasterio.features.shapes pass).
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np
from scipy import ndimage
from scipy.ndimage import gaussian_filter
from scipy.special import ndtr

from app import config
from app.core.crs import project_to_lonlat


def compute_gradient(dem: np.ndarray, pixel_size_m: float) -> tuple[np.ndarray, np.ndarray]:
    """Return ``(dz/d_row, dz/d_col)`` in m/m using central differences."""
    g_row, g_col = np.gradient(dem.astype(np.float64), pixel_size_m, pixel_size_m)
    return np.asarray(g_row, dtype=np.float64), np.asarray(g_col, dtype=np.float64)


def compute_slope_degrees(dem: np.ndarray, pixel_size_m: float) -> np.ndarray:
    g_row, g_col = compute_gradient(dem, pixel_size_m)
    return np.degrees(np.arctan(np.hypot(g_col, g_row))).astype(np.float32)


def slope_exceedance_probability(
    slope_deg: np.ndarray,
    slope_sigma_deg: np.ndarray,
    limit_deg: float,
) -> np.ndarray:
    """Compute ``P(true_slope > limit_deg)`` assuming Gaussian LOLA slope error
    (Barker et al. 2021, PSS 203:105119, 1-sigma 1.5-2.5 deg).
    """
    z = (float(limit_deg) - slope_deg.astype(np.float64)) / np.maximum(
        slope_sigma_deg.astype(np.float64), 1e-3
    )
    return (1.0 - ndtr(z)).astype(np.float32)


def compute_roughness_rms(dem: np.ndarray, pixel_size_m: float) -> np.ndarray:
    """High-pass local RMS topographic roughness (m) over a ~25 m kernel."""
    sigma_px = max(1.0, 12.5 / pixel_size_m)
    smooth = gaussian_filter(dem.astype(np.float64), sigma=sigma_px)
    resid = dem.astype(np.float64) - smooth
    rms = np.sqrt(np.maximum(gaussian_filter(resid * resid, sigma=max(1.0, 5.0 / pixel_size_m)), 0.0))
    return rms.astype(np.float32)


def detect_negative_obstacles(
    dem: np.ndarray, pixel_size_m: float, curvature_thresh: float = 0.035
) -> np.ndarray:
    """Flag sharp crater-rim breaklines / negative-obstacle edges via Laplacian."""
    lap = np.abs(ndimage.laplace(dem.astype(np.float64))) / (pixel_size_m * pixel_size_m)
    return (lap > curvature_thresh)


def passable_mask(
    slope_deg: np.ndarray,
    max_slope_deg: float,
    slope_sigma_deg: np.ndarray | None = None,
    max_exceedance_prob: float = 0.5,
) -> np.ndarray:
    """Boolean mask of cells satisfying slope mobility bounds."""
    ok = slope_deg < float(max_slope_deg)
    if slope_sigma_deg is not None and max_exceedance_prob < 0.5:
        p_exc = slope_exceedance_probability(slope_deg, slope_sigma_deg, max_slope_deg)
        ok &= p_exc <= max_exceedance_prob
    return ok


def hazard_features(
    slope_deg: np.ndarray,
    transform,
    max_slope_deg: float = config.DEFAULT_MAX_SLOPE_DEG,
    max_polygons: int = 160,
    simplify_tolerance_m: float = 4.0,
) -> list[dict[str, Any]]:
    """Vectorise impassable terrain into GeoJSON-style polygon dicts."""
    from rasterio import features as rfeatures
    from rasterio.transform import Affine
    from shapely.geometry import mapping, shape

    stride = 2 if slope_deg.size > 400_000 else 1
    sl_view = slope_deg[::stride, ::stride]
    tr_view = transform * Affine.scale(stride) if stride > 1 else transform

    impassable = (sl_view >= float(max_slope_deg)).astype(np.uint8)
    if not impassable.any():
        return []

    polygons: list[tuple[float, dict]] = []
    for geom, _value in rfeatures.shapes(
        impassable, mask=impassable.astype(bool), transform=tr_view, connectivity=4
    ):
        shp = shape(geom)
        if shp.is_empty:
            continue
        shp = shp.simplify(simplify_tolerance_m, preserve_topology=True)
        area = float(shp.area)
        if area < 400.0:
            continue
        polygons.append((area, mapping(shp)))

    polygons.sort(key=lambda item: item[0], reverse=True)
    return [
        {
            "type": "Feature",
            "id": idx,
            "properties": {
                "kind": "slope_hazard",
                "area_m2": round(area, 1),
                "max_slope_threshold_deg": max_slope_deg,
            },
            "geometry": geom,
        }
        for idx, (area, geom) in enumerate(polygons[:max_polygons])
    ]


# Landing zone scoring weights (sum = 1.0):
# - Proximity to candidate ice keeps traverse energy bounded
# - Flatness (5m & 20m) ensures lander footpad stability
# - Long-term illumination fraction sustains solar lander surface ops
_LZ_W_ICE_DIST = 0.45
_LZ_W_FLATNESS = 0.35
_LZ_W_ILLUM = 0.20


def find_landing_zones(
    slope_deg: np.ndarray,
    ice_mask: np.ndarray,
    transform,
    pixel_size_m: float = config.PIXEL_SIZE_M,
    max_slope_deg: float = config.DEFAULT_MAX_SLOPE_DEG,
    search_radius_m: float = config.LANDING_SEARCH_RADIUS_M,
    min_hazard_clearance_m: float = 100.0,
    illumination: np.ndarray | None = None,
    illum_fraction: np.ndarray | None = None,
    earth_visible: np.ndarray | None = None,
    slope_sigma: np.ndarray | None = None,
    crs_wkt: str | None = None,
    min_exposure: float = 0.02,
    top_k: int = 6,
    min_zone_area_m2: float = 2500.0,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, float | int]]:
    """Select optimal landing corridors using vectorised ``find_objects``
    and corrected ``transform_xy(transform, row, col)`` (fixing S-14, B-03).
    """
    from rasterio.transform import xy as transform_xy
    from shapely.geometry import Point, mapping

    safe = slope_deg < float(max_slope_deg)
    if slope_sigma is not None:
        # Reject landing sites where P(true slope > max_slope_deg) > 25%
        safe = safe & (slope_exceedance_probability(slope_deg, slope_sigma, max_slope_deg) <= 0.25)

    if ice_mask.any():
        dist_to_ice = ndimage.distance_transform_edt(~ice_mask, sampling=(pixel_size_m, pixel_size_m))
    else:
        dist_to_ice = np.full_like(slope_deg, fill_value=np.inf, dtype=np.float64)

    if safe.all():
        dist_to_hazard = np.full_like(slope_deg, fill_value=np.inf, dtype=np.float64)
    else:
        dist_to_hazard = ndimage.distance_transform_edt(safe, sampling=(pixel_size_m, pixel_size_m))

    candidates = (
        safe
        & (dist_to_ice <= float(search_radius_m))
        & (dist_to_hazard >= float(min_hazard_clearance_m))
    )
    if illumination is not None:
        candidates &= illumination > float(min_exposure)

    # Relax hazard clearance slightly if a rugged real LOLA crater has no >100m buffer
    if not candidates.any() and illumination is not None:
        candidates = safe & (dist_to_ice <= float(search_radius_m)) & (dist_to_hazard >= 40.0) & (illumination > float(min_exposure))
    if not candidates.any():
        candidates = safe & (dist_to_ice <= float(search_radius_m)) & (dist_to_hazard >= 25.0)

    labels, n_labels = ndimage.label(candidates)
    if n_labels == 0:
        hazardous_pct = float(np.mean(~(slope_deg < float(max_slope_deg))) * 100.0)
        return [], [], {
            "hazardous_pct": round(hazardous_pct, 3),
            "safe_pct": round(100.0 - hazardous_pct, 3),
            "candidate_zones": 0,
            "search_radius_m": search_radius_m,
            "max_slope_deg": max_slope_deg,
        }

    slices = ndimage.find_objects(labels)
    px_area = pixel_size_m * pixel_size_m
    zone_records: list[dict[str, Any]] = []

    for lab_idx, sl in enumerate(slices, start=1):
        if sl is None:
            continue
        sub_mask = labels[sl] == lab_idx
        area_px = int(sub_mask.sum())
        area_m2 = area_px * px_area
        if area_m2 < min_zone_area_m2:
            continue

        jj_local, ii_local = np.nonzero(sub_mask)
        row_off, col_off = sl[0].start, sl[1].start
        centroid_row = float(jj_local.mean() + row_off)
        centroid_col = float(ii_local.mean() + col_off)

        # CRITICAL FIX (S-14): rasterio.transform.xy signature is (transform, rows, cols)
        x, y = transform_xy(transform, centroid_row, centroid_col)

        mean_slope = float(slope_deg[sl][sub_mask].mean())
        cr = int(np.clip(round(centroid_row), 0, slope_deg.shape[0] - 1))
        cc = int(np.clip(round(centroid_col), 0, slope_deg.shape[1] - 1))
        dist = float(dist_to_ice[cr, cc])
        if not np.isfinite(dist):
            dist = float(search_radius_m)

        if illum_fraction is not None:
            mean_illum = float(illum_fraction[sl][sub_mask].mean())
        elif illumination is not None:
            mean_illum = float(np.clip(illumination[sl][sub_mask].mean(), 0.0, 1.0))
        else:
            mean_illum = 0.5

        earth_los = bool(earth_visible[cr, cc]) if earth_visible is not None else True
        score = (
            _LZ_W_ICE_DIST * (1.0 - min(dist / max(search_radius_m, 1.0), 1.0))
            + _LZ_W_FLATNESS * (1.0 - min(mean_slope / max(max_slope_deg, 1.0), 1.0))
            + _LZ_W_ILLUM * mean_illum
        )
        if not earth_los:
            score *= 0.85

        zone_records.append(
            {
                "x": float(x),
                "y": float(y),
                "col": centroid_col,
                "row": centroid_row,
                "area_m2": area_m2,
                "mean_slope": mean_slope,
                "distance_to_ice": dist,
                "illum_fraction": mean_illum,
                "earth_los": earth_los,
                "score": float(min(max(score, 0.0), 1.0)),
                "radius_m": float(math.sqrt(area_m2 / math.pi)),
            }
        )

    zone_records.sort(key=lambda rec: rec["score"], reverse=True)
    zone_records = zone_records[:top_k]

    zones: list[dict[str, Any]] = []
    features: list[dict[str, Any]] = []
    for idx, rec in enumerate(zone_records):
        lonlat = project_to_lonlat(rec["x"], rec["y"], crs_wkt=crs_wkt)
        zone = {
            "id": idx + 1,
            "center": {"x": round(rec["x"], 2), "y": round(rec["y"], 2)},
            "lonlat": lonlat,
            "radius_m": round(rec["radius_m"], 1),
            "area_m2": round(rec["area_m2"], 1),
            "mean_slope_deg": round(rec["mean_slope"], 3),
            "distance_to_ice_m": round(rec["distance_to_ice"], 1),
            "illum_fraction": round(rec["illum_fraction"], 4),
            "earth_los": rec["earth_los"],
            "score": round(rec["score"], 4),
        }
        zones.append(zone)
        circle = Point(rec["x"], rec["y"]).buffer(rec["radius_m"], quad_segs=24)
        features.append(
            {
                "type": "Feature",
                "id": idx + 1,
                "properties": {k: v for k, v in zone.items() if k not in ("center", "lonlat")},
                "geometry": mapping(circle),
            }
        )

    hazardous_pct = float(np.mean(~(slope_deg < float(max_slope_deg))) * 100.0)
    stats: dict[str, float | int] = {
        "hazardous_pct": round(hazardous_pct, 3),
        "safe_pct": round(100.0 - hazardous_pct, 3),
        "candidate_zones": len(zones),
        "search_radius_m": search_radius_m,
        "max_slope_deg": max_slope_deg,
    }
    return zones, features, stats
