"""Geospatial ingestion layer for real LOLA / DFSAR / Mini-RF rasters.

Loads an immutable :class:`Scene` at application startup into a thread-safe LRU
store (no per-request disk probing or synthetic auto-regeneration).
"""

from __future__ import annotations

import hashlib
import json
import os
import threading
from pathlib import Path
from typing import Any

import numpy as np
import rasterio
from pyproj import CRS
from rasterio.transform import Affine
from scipy.ndimage import gaussian_filter

from app import config
from app.core.crs import crs_display_name, project_from_lonlat, resolve_crs
from app.core.scene import Scene
from app.core.sites import SiteSpec, get_site


def _file_sha256_short(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


def compute_normals_enu(dem: np.ndarray, pixel_size_m: float) -> np.ndarray:
    """Per-cell unit surface normals in ENU (East=x, North=y, Up=z).

    Rasters are north-up (row 0 = North, row increases South). Therefore:
        dz/dx_east  =  np.gradient(dem, axis=1) / pixel_size_m
        dz/dy_north = -np.gradient(dem, axis=0) / pixel_size_m
    So the upward surface normal (-dz/dx, -dz/dy_north, 1) has:
        nx = -dz/dx_east
        ny = +dz/d_row   (negative when terrain rises toward North)
        nz = 1.0
    """
    g_row, g_col = np.gradient(dem.astype(np.float64), pixel_size_m, pixel_size_m)
    nx = -g_col
    ny = g_row
    nz = np.ones_like(g_col)
    norm = np.sqrt(nx * nx + ny * ny + nz * nz)
    return np.stack([nx / norm, ny / norm, nz / norm], axis=-1).astype(np.float32)


def compute_slope_baselines(
    dem: np.ndarray,
    pixel_size_m: float,
    counts: np.ndarray | None = None,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return ``(slope_5m_deg, slope_20m_deg, slope_sigma_deg)`` in float32."""
    g_row, g_col = np.gradient(dem.astype(np.float64), pixel_size_m, pixel_size_m)
    slope_5m = np.degrees(np.arctan(np.hypot(g_col, g_row))).astype(np.float32)

    # 20 m baseline slope (4x pixel spacing smoothed to suppress pixel-scale noise)
    sigma_px = max(1.0, (20.0 / pixel_size_m) * 0.5)
    dem_smooth = gaussian_filter(dem.astype(np.float64), sigma=sigma_px)
    g_row20, g_col20 = np.gradient(dem_smooth, pixel_size_m, pixel_size_m)
    slope_20m = np.degrees(np.arctan(np.hypot(g_col20, g_row20))).astype(np.float32)

    # Barker et al. 2021 (PSS 203:105119): 5 m DEM slope RMS error 1.5-2.5 deg.
    if counts is not None:
        slope_sigma = np.where(
            counts > 0,
            config.LOLA_SLOPE_RMS_ERR_MIN_DEG,
            config.LOLA_SLOPE_RMS_ERR_MAX_DEG,
        ).astype(np.float32)
    else:
        slope_sigma = np.full(
            dem.shape,
            0.5 * (config.LOLA_SLOPE_RMS_ERR_MIN_DEG + config.LOLA_SLOPE_RMS_ERR_MAX_DEG),
            dtype=np.float32,
        )
    return slope_5m, slope_20m, slope_sigma


def _read_single_band(path: Path) -> tuple[np.ndarray, Affine, str, str]:
    with rasterio.open(path) as src:
        arr = src.read(1)
        if src.nodata is not None and np.issubdtype(arr.dtype, np.floating):
            arr = arr.astype(np.float32)
            arr[arr == src.nodata] = np.nan
        crs_wkt = src.crs.to_wkt() if src.crs else resolve_crs(None).to_wkt()
        crs_obj = CRS.from_wkt(crs_wkt)
        return arr, src.transform, crs_wkt, crs_display_name(crs_obj)


def _crop_aoi_slice(
    full_shape: tuple[int, int],
    full_transform: Affine,
    site: SiteSpec,
    crs_wkt: str,
) -> tuple[slice, slice, int, Affine]:
    """Compute the inner AOI slice and margin in pixels around the site centre."""
    ps = abs(full_transform.a)
    h_full, w_full = full_shape
    cx_m, cy_m = project_from_lonlat(site.lon_deg_e, site.lat_deg, crs_wkt)
    ccol, crow = ~full_transform * (cx_m, cy_m)
    aoi_half_px = int(round(site.aoi_half_m / ps))

    r0 = max(0, int(round(crow)) - aoi_half_px)
    r1 = min(h_full, int(round(crow)) + aoi_half_px)
    c0 = max(0, int(round(ccol)) - aoi_half_px)
    c1 = min(w_full, int(round(ccol)) + aoi_half_px)

    margin_px = min(r0, h_full - r1, c0, w_full - c1)
    margin_px = max(margin_px, 0)
    aoi_transform = full_transform * Affine.translation(c0, r0)
    return slice(r0, r1), slice(c0, c1), int(margin_px), aoi_transform


def load_real_scene(site_id: str | None = None) -> Scene:
    """Load real PGDA LOLA rasters (and optional measured SAR) for ``site_id``."""
    site = get_site(site_id)
    site_dir = config.REAL_DIR / site.site_id
    dem_path = site_dir / f"{site.site_id}_dem_5m.tif"
    if not dem_path.exists():
        raise FileNotFoundError(
            f"Real LOLA DEM not found at {dem_path}. Run `python scripts/fetch_real_data.py --site {site.site_id}`."
        )

    dem_full_raw, full_transform, crs_wkt, crs_name_str = _read_single_band(dem_path)
    dem_full = np.nan_to_num(dem_full_raw.astype(np.float32), nan=0.0)
    ps = float(abs(full_transform.a))

    r_sl, c_sl, margin_px, aoi_transform = _crop_aoi_slice(
        dem_full.shape, full_transform, site, crs_wkt
    )
    dem = np.ascontiguousarray(dem_full[r_sl, c_sl], dtype=np.float32)

    counts_path = site_dir / f"{site.site_id}_counts_5m.tif"
    counts: np.ndarray | None = None
    interpolated_pct: float | None = None
    if counts_path.exists():
        counts_full, _, _, _ = _read_single_band(counts_path)
        counts = np.ascontiguousarray(counts_full[r_sl, c_sl], dtype=np.int32)
        interpolated_pct = round(float(np.mean(counts == 0) * 100.0), 2)

    hillshade_path = site_dir / f"{site.site_id}_hillshade_5m.tif"
    hillshade: np.ndarray | None = None
    if hillshade_path.exists():
        hs_full, _, _, _ = _read_single_band(hillshade_path)
        hillshade = np.ascontiguousarray(hs_full[r_sl, c_sl], dtype=np.uint8)

    slope_5m, slope_20m, slope_sigma = compute_slope_baselines(dem, ps, counts)
    normals = compute_normals_enu(dem, ps)

    # Optional measured geocoded DFSAR / Mini-RF Stokes cube
    stokes_path = site_dir / f"{site.site_id}_stokes_5m.tif"
    stokes: np.ndarray | None = None
    sar_provenance = "unavailable"
    if stokes_path.exists():
        with rasterio.open(stokes_path) as ssrc:
            sdata = ssrc.read().astype(np.float32)
            if sdata.shape[0] >= 4:
                stokes = np.ascontiguousarray(
                    sdata[:4, r_sl, c_sl] if sdata.shape[1:] == dem_full.shape else sdata[:4]
                )
                sar_provenance = "measured"

    meta_path = site_dir / "metadata.json"
    meta_json: dict[str, Any] = {}
    if meta_path.exists():
        meta_json = json.loads(meta_path.read_text(encoding="utf-8"))

    left = float(aoi_transform.c)
    top = float(aoi_transform.f)
    right = left + ps * dem.shape[1]
    bottom = top - ps * dem.shape[0]

    data_provenance = "measured" if sar_provenance == "measured" else "measured_dem_no_sar"
    provenance = {
        "data_provenance": data_provenance,
        "dem_provenance": "measured",
        "sar_provenance": sar_provenance,
        "dem_source": meta_json.get(
            "citation",
            "LRO LOLA 5 m/px PGDA South Polar DEM (Barker et al. 2021, PSS 203:105119)",
        ),
        "sar_source": "Measured geocoded DFSAR/Mini-RF"
        if sar_provenance == "measured"
        else "No geocoded local DFSAR/Mini-RF Stokes GeoTIFF loaded (showing LOLA/SPICE cold-trap priors only)",
        "licence": meta_json.get("licence", "Public Domain (NASA / GSFC PGDA)"),
        "resolution_m": ps,
        "interpolated_pct": interpolated_pct,
        "crs_name": crs_name_str,
        "dem_sha256_prefix": _file_sha256_short(dem_path),
        "fetched_utc": meta_json.get("fetched_utc"),
    }

    return Scene(
        site_id=site.site_id,
        site_name=site.name,
        site_lat_deg=site.lat_deg,
        site_lon_deg=site.lon_deg_e,
        data_provenance=data_provenance,
        dem_provenance="measured",
        sar_provenance=sar_provenance,
        dem_full=dem_full,
        dem=dem,
        margin_px=margin_px,
        slope=slope_5m,
        slope_20m=slope_20m,
        slope_sigma=slope_sigma,
        normals=normals,
        counts=counts,
        hillshade=hillshade,
        stokes=stokes,
        stokes_L=None,
        transform=aoi_transform,
        full_transform=full_transform,
        crs_wkt=crs_wkt,
        crs_name=crs_name_str,
        shape=(int(dem.shape[0]), int(dem.shape[1])),
        pixel_size_m=ps,
        bounds_m={"minx": left, "miny": bottom, "maxx": right, "maxy": top},
        interpolated_pct=interpolated_pct,
        provenance=provenance,
    )


def load_synthetic_fixture_scene(site_id: str | None = None) -> Scene:
    """Explicitly build an in-memory synthetic test fixture (labelled synthetic)."""
    from app.core.synthetic_fallback import build_synthetic_scene

    return build_synthetic_scene(site_id=site_id)


class SceneStore:
    """Thread-safe immutable Scene cache loaded at startup."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._scenes: dict[str, Scene] = {}

    def get(self, site_id: str | None = None, allow_synthetic: bool = False) -> Scene:
        site = get_site(site_id)
        with self._lock:
            if site.site_id in self._scenes:
                return self._scenes[site.site_id]

        try:
            scene = load_real_scene(site.site_id)
        except FileNotFoundError:
            env_syn = os.getenv("LUNAR_ALLOW_SYNTHETIC_FALLBACK", "0") == "1"
            if not (allow_synthetic or env_syn):
                raise
            scene = load_synthetic_fixture_scene(site.site_id)

        with self._lock:
            self._scenes[site.site_id] = scene
        return scene

    def put(self, scene: Scene) -> None:
        with self._lock:
            self._scenes[scene.site_id] = scene

    def clear(self) -> None:
        with self._lock:
            self._scenes.clear()


scene_store = SceneStore()


def get_scene(site_id: str | None = None) -> Scene:
    allow_syn = os.getenv("LUNAR_ALLOW_SYNTHETIC_FALLBACK", "0") == "1"
    return scene_store.get(site_id=site_id, allow_synthetic=allow_syn)


def crs_name(scene: Scene | None = None) -> str:
    if scene is not None:
        return scene.crs_name
    return "Moon2000_spole"


def world_to_pixel(transform: Affine, x: float, y: float) -> tuple[float, float]:
    inv = ~transform
    col, row = inv * (x, y)
    return float(col), float(row)


def pixel_to_world(transform: Affine, col: float, row: float) -> tuple[float, float]:
    x, y = transform * (col, row)
    return float(x), float(y)


def sample_bilinear(arr: np.ndarray, transform: Affine, x: float, y: float) -> float:
    h, w = arr.shape[-2], arr.shape[-1]
    col, row = world_to_pixel(transform, x, y)
    c0 = int(np.clip(np.floor(col), 0, w - 2))
    r0 = int(np.clip(np.floor(row), 0, h - 2))
    fx = float(np.clip(col - c0, 0.0, 1.0))
    fy = float(np.clip(row - r0, 0.0, 1.0))
    top = arr[r0, c0] * (1 - fx) + arr[r0, c0 + 1] * fx
    bot = arr[r0 + 1, c0] * (1 - fx) + arr[r0 + 1, c0 + 1] * fx
    return float(top * (1 - fy) + bot * fy)
