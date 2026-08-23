"""Rasterio/GDAL ingestion layer for DEM, DFSAR Stokes cubes, and OHRC imagery.

The loader is deliberately format-agnostic: any GeoTIFF (or GDAL-readable
PDS4/IMG export) works, provided the product carries an affine transform.
Real ISRO PRADAN Chandrayaan-2 DFSAR L/S-band products and NASA LOLA/TMC
DEMs should be re-projected into a polar stereographic CRS (see
``config.MOON_SOUTH_POLAR_PROJ``) before being dropped into ``data/raw``.

Loaded rasters are cached in-process keyed by (path, mtime) so repeated
API calls do not re-open the files.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from typing import Optional

import numpy as np
import rasterio
from rasterio.transform import Affine

from app import config


@dataclass
class RasterSet:
    """Bundle of every raw product required by the science pipeline."""

    dem: np.ndarray                       # (H, W) float32 metres
    stokes: np.ndarray                    # (4, H, W) float32 (S0..S3)
    ohrc: np.ndarray                      # (H, W) uint8 DN
    transform: Affine
    crs: object
    shape: tuple[int, int]
    pixel_size_m: float = config.PIXEL_SIZE_M
    bounds_m: dict[str, float] = field(default_factory=dict)


_cache_lock = threading.Lock()
_cache: dict[tuple[str, float], RasterSet] = {}


def _mtime(path) -> float:
    try:
        return path.stat().st_mtime
    except OSError:
        return -1.0


def load_raster(path) -> tuple[np.ndarray, Affine, object]:
    """Read a single/multi-band GeoTIFF into ``(bands, H, W)`` float64 array."""
    with rasterio.open(path) as src:
        data = src.read().astype(np.float64)
        nodata = src.nodata
        if nodata is not None:
            data[data == nodata] = np.nan
        return data, src.transform, src.crs


def world_to_pixel(transform: Affine, x: float, y: float) -> tuple[float, float]:
    """Map projected metres -> fractional pixel indices ``(col, row)``."""
    inv = ~transform
    col, row = inv * (x, y)
    return float(col), float(row)


def pixel_to_world(transform: Affine, col: float, row: float) -> tuple[float, float]:
    """Map fractional pixel indices -> projected metres."""
    x, y = transform * (col, row)
    return float(x), float(y)


def sample_bilinear(arr: np.ndarray, transform: Affine, x: float, y: float) -> float:
    """Bilinearly sample ``arr`` at projected coordinates ``(x, y)``."""
    h, w = arr.shape[-2], arr.shape[-1]
    col, row = world_to_pixel(transform, x, y)
    c0 = int(np.clip(np.floor(col), 0, w - 2))
    r0 = int(np.clip(np.floor(row), 0, h - 2))
    fx = float(np.clip(col - c0, 0.0, 1.0))
    fy = float(np.clip(row - r0, 0.0, 1.0))
    top = arr[r0, c0] * (1 - fx) + arr[r0, c0 + 1] * fx
    bot = arr[r0 + 1, c0] * (1 - fx) + arr[r0 + 1, c0 + 1] * fx
    return float(top * (1 - fy) + bot * fy)


def get_rasters(force_reload: bool = False) -> RasterSet:
    """Load (and cache) the full raw dataset; auto-generates synthetic data."""
    from app.utils.generate_mock_data import ensure_dataset

    ensure_dataset()

    key = (
        str(config.DEM_PATH),
        _mtime(config.DEM_PATH),
    )
    dfsar_key = str(config.DFSAR_PATH), _mtime(config.DFSAR_PATH)
    ohrc_key = str(config.OHRC_PATH), _mtime(config.OHRC_PATH)
    cache_id = key + dfsar_key + ohrc_key

    with _cache_lock:
        cached = _cache.get(cache_id) if not force_reload else None
        if cached is not None:
            return cached

    dem_data, transform, crs = load_raster(config.DEM_PATH)
    dem = dem_data[0]

    stokes_data, s_transform, s_crs = load_raster(config.DFSAR_PATH)
    if stokes_data.shape[0] < 4:
        raise ValueError(
            f"DFSAR product must contain >=4 Stokes bands, got {stokes_data.shape}"
        )

    ohrc_data, o_transform, o_crs = load_raster(config.OHRC_PATH)

    if s_transform != transform or o_transform != transform:
        # Real products may arrive on differing grids; production deployments
        # should warp them to a common grid upstream. The synthetic scene is
        # always co-registered.
        pass

    ps_x = abs(transform.a)
    ps_y = abs(transform.e)
    pixel_size = float((ps_x + ps_y) / 2.0) or config.PIXEL_SIZE_M

    left = transform.c
    top = transform.f
    right = left + ps_x * dem.shape[1]
    bottom = top - ps_y * dem.shape[0]

    rs = RasterSet(
        dem=dem,
        stokes=stokes_data[:4],
        ohrc=ohrc_data[0],
        transform=transform,
        crs=crs,
        shape=(dem.shape[0], dem.shape[1]),
        pixel_size_m=pixel_size,
        bounds_m={"minx": left, "miny": bottom, "maxx": right, "maxy": top},
    )

    with _cache_lock:
        _cache.clear()
        _cache[cache_id] = rs
    return rs


def invalidate_cache() -> None:
    with _cache_lock:
        _cache.clear()


def crs_name(rs: Optional[RasterSet] = None) -> str:
    """Human-readable CRS identifier for GeoJSON headers."""
    try:
        if rs is not None and rs.crs is not None:
            return str(rs.crs.to_string()) or "unknown"
    except Exception:  # pragma: no cover - defensive for odd CRS objects
        pass
    return str(config.PROJECTED_CRS)
