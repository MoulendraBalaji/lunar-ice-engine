"""Terrain hazard analytics: slope gradients, impassability masks, and
landing-corridor selection around detected subsurface-ice clusters.

Slope model (per-cell, metres on projected grid):

    dz/dx, dz/dy = numpy.gradient(DEM, pixel_size)
    Slope = arctan( sqrt( (dz/dx)^2 + (dz/dy)^2 ) ) * 180 / pi

Any cell with ``Slope >= max_slope_deg`` (default 10 deg) is flagged an
impassable rover hazard. Optimal landing sites are flat regions
(``Slope < max_slope_deg``) lying within ``radius`` (default 2 km) of a
detected ice cluster, ranked by flatness and proximity.
"""

from __future__ import annotations

from typing import Any

import numpy as np
from scipy import ndimage

from app import config


def compute_gradient(dem: np.ndarray, pixel_size_m: float) -> tuple[np.ndarray, np.ndarray]:
    """Return ``(dz/dy, dz/dx)`` in m/m using central differences."""
    gy, gx = np.gradient(dem.astype(np.float64), pixel_size_m, pixel_size_m)
    return gy, gx


def compute_slope_degrees(dem: np.ndarray, pixel_size_m: float) -> np.ndarray:
    """Per-pixel slope angle in degrees."""
    gy, gx = compute_gradient(dem, pixel_size_m)
    return np.degrees(np.arctan(np.hypot(gx, gy)))


def passable_mask(slope_deg: np.ndarray, max_slope_deg: float) -> np.ndarray:
    """Boolean mask of cells the rover may traverse."""
    return slope_deg < float(max_slope_deg)


# --------------------------------------------------------------------------- #
# Shared, cached scene layers                                                  #
# --------------------------------------------------------------------------- #
_layers_cache: dict[tuple, tuple] = {}


def scene_layers(
    dem: np.ndarray,
    pixel_size_m: float,
    cache_key: tuple,
    sun_azimuth_deg: float = config.SUN_AZIMUTH_DEG,
    sun_elevation_deg: float = config.SUN_ELEVATION_DEG,
):
    """Compute (and memoise) ``(slope, normals, exposure, lit)`` for a DEM.

    ``cache_key`` should encode dataset freshness (e.g. source mtimes) plus
    the illumination state so stale layers are never reused.
    """
    from app.core.solar_model import compute_normals, illumination_grid

    cached = _layers_cache.get(cache_key)
    if cached is not None:
        return cached

    slope = compute_slope_degrees(dem, pixel_size_m)
    normals = compute_normals(dem, pixel_size_m)
    exposure, lit = illumination_grid(
        dem,
        pixel_size_m,
        sun_azimuth_deg=sun_azimuth_deg,
        sun_elevation_deg=sun_elevation_deg,
        normals=normals,
    )
    result = (slope, normals, exposure, lit)
    _layers_cache.clear()
    _layers_cache[cache_key] = result
    return result


def hazard_features(
    slope_deg: np.ndarray,
    transform,
    max_slope_deg: float = config.DEFAULT_MAX_SLOPE_DEG,
    max_polygons: int = 160,
    simplify_tolerance_m: float = 4.0,
) -> list[dict[str, Any]]:
    """Vectorise impassable terrain into GeoJSON-style polygon dicts.

    Connected steep zones are merged (4-connectivity), simplified with
    Douglas-Peucker, sorted by area, and capped at ``max_polygons`` so the
    wire payload stays small even for wall-to-wall hazard fields.
    """
    from rasterio import features as rfeatures
    from shapely.geometry import mapping, shape

    impassable = (slope_deg >= float(max_slope_deg)).astype(np.uint8)
    if not impassable.any():
        return []

    polygons: list[tuple[float, dict]] = []
    for geom, _value in rfeatures.shapes(
        impassable, mask=impassable.astype(bool), transform=transform, connectivity=4
    ):
        shp = shape(geom)
        if shp.is_empty:
            continue
        shp = shp.simplify(simplify_tolerance_m, preserve_topology=True)
        area = float(shp.area)
        if area < 400.0:  # skip speckle smaller than ~16 pixels
            continue
        polygons.append((area, mapping(shp)))

    polygons.sort(key=lambda item: item[0], reverse=True)
    features = []
    for idx, (area, geom) in enumerate(polygons[:max_polygons]):
        features.append(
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
        )
    return features


# --------------------------------------------------------------------------- #
# Landing-zone selection                                                       #
# --------------------------------------------------------------------------- #
def find_landing_zones(
    slope_deg: np.ndarray,
    ice_mask: np.ndarray,
    transform,
    pixel_size_m: float = config.PIXEL_SIZE_M,
    max_slope_deg: float = config.DEFAULT_MAX_SLOPE_DEG,
    search_radius_m: float = config.LANDING_SEARCH_RADIUS_M,
    min_hazard_clearance_m: float = 130.0,
    illumination: np.ndarray | None = None,
    min_exposure: float = 0.02,
    top_k: int = 6,
    min_zone_area_m2: float = 2500.0,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, float | int]]:
    """Select optimal landing corridors near ice clusters.

    Candidates must satisfy three constraints::

        Slope < max_slope_deg                    (mobility)
        distance_to_nearest_ice <= search_radius (proximity mandate, 2 km)
        distance_to_nearest_hazard >= clearance  (descent-plume / rockfall safety)

    Zones are scored by::

        score = 0.62 * (1 - dist_to_ice / radius)
              + 0.38 * (1 - mean_slope / max_slope)

    i.e. proximity to ice dominates, flatness breaks ties.
    """
    from rasterio.transform import xy as transform_xy

    safe = slope_deg < float(max_slope_deg)

    # Euclidean distance (in metres) from every cell to the nearest icy cell.
    if ice_mask.any():
        dist_to_ice = ndimage.distance_transform_edt(
            ~ice_mask, sampling=(pixel_size_m, pixel_size_m)
        )
    else:
        dist_to_ice = np.full_like(slope_deg, fill_value=np.inf)

    # Clearance from impassable terrain keeps landings off crater-wall rims.
    if safe.all():
        dist_to_hazard = np.full_like(slope_deg, fill_value=np.inf)
    else:
        dist_to_hazard = ndimage.distance_transform_edt(
            safe, sampling=(pixel_size_m, pixel_size_m)
        )

    candidates = (
        safe
        & (dist_to_ice <= float(search_radius_m))
        & (dist_to_hazard >= float(min_hazard_clearance_m))
    )
    if illumination is not None:
        # A solar-powered lander must touch down in lit terrain - this also
        # excludes horizon-shadowed PSR floors from landing consideration.
        candidates &= illumination > float(min_exposure)
    labels, n_labels = ndimage.label(candidates)
    if n_labels == 0:
        stats = {
            "hazardous_pct": float(np.mean(~safe) * 100.0),
            "safe_pct": float(np.mean(safe) * 100.0),
            "candidate_zones": 0,
        }
        return [], [], stats

    zone_records: list[dict[str, Any]] = []
    for lab in range(1, n_labels + 1):
        region = labels == lab
        area_px = int(region.sum())
        area_m2 = area_px * pixel_size_m * pixel_size_m
        if area_m2 < min_zone_area_m2:
            continue
        jj, ii = np.nonzero(region)
        mean_slope = float(slope_deg[region].mean())
        centroid_i = float(ii.mean())
        centroid_j = float(jj.mean())
        x, y = transform_xy(transform, centroid_i + 0.0, centroid_j + 0.0)
        dist = float(dist_to_ice[int(round(centroid_j)), int(round(centroid_i))])
        score = (
            0.62 * (1.0 - min(dist / search_radius_m, 1.0))
            + 0.38 * (1.0 - min(mean_slope / max_slope_deg, 1.0))
        )
        radius_equiv = math_sqrt(area_m2 / np.pi)
        zone_records.append(
            {
                "x": float(x),
                "y": float(y),
                "col": centroid_i,
                "row": centroid_j,
                "area_m2": area_m2,
                "mean_slope": mean_slope,
                "distance_to_ice": dist,
                "score": float(min(max(score, 0.0), 1.0)),
                "radius_m": float(radius_equiv),
            }
        )

    zone_records.sort(key=lambda rec: rec["score"], reverse=True)
    zone_records = zone_records[:top_k]

    from shapely.geometry import Point, mapping

    zones: list[dict[str, Any]] = []
    features: list[dict[str, Any]] = []
    for idx, rec in enumerate(zone_records):
        lonlat = project_to_lonlat(rec["x"], rec["y"])
        zone = {
            "id": idx + 1,
            "center": {"x": round(rec["x"], 2), "y": round(rec["y"], 2)},
            "lonlat": lonlat,
            "radius_m": round(rec["radius_m"], 1),
            "area_m2": round(rec["area_m2"], 1),
            "mean_slope_deg": round(rec["mean_slope"], 3),
            "distance_to_ice_m": round(rec["distance_to_ice"], 1),
            "score": round(rec["score"], 4),
        }
        zones.append(zone)
        circle = Point(rec["x"], rec["y"]).buffer(rec["radius_m"], quad_segs=24)
        features.append(
            {
                "type": "Feature",
                "id": idx + 1,
                "properties": {k: v for k, v in zone.items() if k != "center" and k != "lonlat"},
                "geometry": mapping(circle),
            }
        )

    hazardous_pct = float(np.mean(~safe) * 100.0)
    stats = {
        "hazardous_pct": round(hazardous_pct, 3),
        "safe_pct": round(100.0 - hazardous_pct, 3),
        "candidate_zones": len(zones),
        "search_radius_m": search_radius_m,
        "max_slope_deg": max_slope_deg,
    }
    return zones, features, stats


def math_sqrt(value: float) -> float:
    return float(np.sqrt(value))


def project_to_lonlat(x: float, y: float) -> tuple[float, float]:
    """Transform projected metres to geographic degrees via GDAL/rasterio."""
    try:
        from rasterio.warp import transform as warp_transform

        xs, ys = warp_transform(
            config.PROJECTED_CRS, config.GEOGRAPHIC_CRS, [x], [y]
        )
        return (round(float(xs[0]), 7), round(float(ys[0]), 7))
    except Exception:  # pragma: no cover - fallback when GDAL grids are absent
        scale = 111320.0
        return (
            round(config.SITE_LONGITUDE_DEG + x / (scale * abs(math_cos(config.SITE_LATITUDE_DEG))), 7),
            round(config.SITE_LATITUDE_DEG - y / scale, 7),
        )


def math_cos(deg: float) -> float:
    return float(np.cos(np.radians(deg)))
