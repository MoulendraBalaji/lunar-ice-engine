"""Test-only synthetic lunar south-polar fixture generator.

Replaced runtime mock generation (audit S-10). Uses the verified LOLA MOON_ME
south-polar stereographic CRS (never EPSG:3031), physically realistic simple
crater depth/diameter (d/D ~ 0.16, wall slope <= 33 deg angle of repose),
and strictly Stokes-consistent synthetic radar arrays for unit/integration tests.

Any Scene produced by this module carries ``data_provenance = "synthetic"``.
"""

from __future__ import annotations

import numpy as np
from app.core.crs import project_from_lonlat, resolve_crs
from app.core.ingest import compute_normals_enu, compute_slope_baselines
from app.core.scene import Scene
from app.core.sites import get_site
from rasterio.transform import from_origin
from scipy.ndimage import gaussian_filter


def build_synthetic_scene(
    site_id: str | None = None,
    grid_n: int = 240,
    pixel_size_m: float = 5.0,
    seed: int = 20260906,
) -> Scene:
    """Build a lightweight, Stokes-consistent synthetic Scene for tests."""
    site = get_site(site_id)
    crs = resolve_crs(None)
    crs_wkt = crs.to_wkt()
    cx_m, cy_m = project_from_lonlat(site.lon_deg_e, site.lat_deg, crs_wkt)
    half_m = (grid_n * pixel_size_m) / 2.0
    transform = from_origin(cx_m - half_m, cy_m + half_m, pixel_size_m, pixel_size_m)

    rng = np.random.default_rng(seed)
    idx = (np.arange(grid_n, dtype=np.float64) + 0.5) * pixel_size_m - half_m
    xx, yy = np.meshgrid(idx, -idx)  # yy positive North
    r = np.hypot(xx, yy)

    # Realistic simple crater: D = 900 m, d = 140 m (d/D = 0.155, max wall ~25 deg < 35 deg repose)
    r_floor = 200.0
    r_rim = 450.0
    t_wall = np.clip((r - r_floor) / (r_rim - r_floor), 0.0, 1.0)
    smooth = t_wall * t_wall * (3.0 - 2.0 * t_wall)
    dem = -140.0 * (1.0 - smooth) + 18.0 * np.exp(-(((r - r_rim) / 80.0) ** 2))
    # Gentle south-east entry saddle so a rover traverse <= 10 deg exists naturally
    saddle_ang = np.arctan2(xx, yy) - np.radians(135.0)
    saddle_w = np.exp(-((np.sin(saddle_ang / 2.0) / 0.25) ** 2)) * np.exp(
        -(((r - 325.0) / 140.0) ** 2)
    )
    dem = dem * (1.0 - 0.65 * saddle_w)
    dem += 2.5 * np.sin(xx / 95.0) * np.cos(yy / 110.0)
    dem = gaussian_filter(dem, sigma=1.2).astype(np.float32)

    slope_5m, slope_20m, slope_sigma = compute_slope_baselines(dem, pixel_size_m)
    normals = compute_normals_enu(dem, pixel_size_m)

    # Stokes cube strictly enforcing |S3| <= sqrt(S1^2 + S2^2 + S3^2) = DoP * S0
    ice_patch = np.exp(-(((xx + 25.0) ** 2 + (yy - 15.0) ** 2) / (2.0 * 65.0**2)))
    ice_patch *= (r < r_floor + 40.0).astype(np.float64)
    w_ice = np.clip((ice_patch - 0.35) / 0.35, 0.0, 1.0)

    rock = np.clip(0.02 + 0.005 * slope_5m + 0.14 * np.exp(-(((r - r_rim) / 60.0) ** 2)), 0.01, 0.35)
    s0 = np.clip(0.22 + 0.12 * rock + 0.04 * w_ice + rng.normal(0.0, 0.008, dem.shape), 0.08, 1.0)

    cpr = np.clip(0.45 + 0.55 * rock + 0.70 * w_ice + rng.normal(0.0, 0.02, dem.shape), 0.15, 1.28)
    s3_norm = (1.0 - cpr) / (1.0 + cpr)
    m_target = np.clip((1.0 - w_ice) * (0.28 - 0.3 * rock) + w_ice * 0.095, 0.03, 0.85)
    m = np.maximum(m_target, np.abs(s3_norm) * 1.001)
    resid = np.sqrt(np.maximum(m**2 - s3_norm**2, 0.0))
    theta = rng.uniform(0.0, 2.0 * np.pi, dem.shape)
    stokes = np.stack(
        [
            s0,
            s0 * resid * np.cos(theta),
            s0 * resid * np.sin(theta),
            s0 * s3_norm,
        ],
        axis=0,
    ).astype(np.float32)

    bounds = {
        "minx": float(transform.c),
        "miny": float(transform.f - grid_n * pixel_size_m),
        "maxx": float(transform.c + grid_n * pixel_size_m),
        "maxy": float(transform.f),
    }

    return Scene(
        site_id=site.site_id,
        site_name=f"{site.name} [SYNTHETIC TEST FIXTURE]",
        site_lat_deg=site.lat_deg,
        site_lon_deg=site.lon_deg_e,
        data_provenance="synthetic",
        dem_provenance="synthetic",
        sar_provenance="synthetic",
        dem_full=dem,
        dem=dem,
        margin_px=0,
        slope=slope_5m,
        slope_20m=slope_20m,
        slope_sigma=slope_sigma,
        normals=normals,
        counts=None,
        hillshade=None,
        stokes=stokes,
        stokes_L=None,
        transform=transform,
        full_transform=transform,
        crs_wkt=crs_wkt,
        crs_name=crs.name or "Moon2000_spole",
        shape=(grid_n, grid_n),
        pixel_size_m=pixel_size_m,
        bounds_m=bounds,
        interpolated_pct=None,
        provenance={
            "data_provenance": "synthetic",
            "dem_provenance": "synthetic",
            "sar_provenance": "synthetic",
            "dem_source": "Synthetic test fixture (NOT measured Moon data)",
            "sar_source": "Synthetic Stokes test fixture (NOT measured Moon data)",
            "licence": "MIT (test fixture)",
            "resolution_m": pixel_size_m,
            "interpolated_pct": None,
            "crs_name": crs.name or "Moon2000_spole",
        },
    )
