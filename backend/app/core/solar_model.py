"""Solar ephemeris + illumination modelling for the lunar south pole.

Two layers are provided:

1. ``subsolar_point`` / ``sun_vector_enu`` - a compact analytic Moon/Sun
   geometry model. The sub-solar longitude advances with the 29.53 d synodic
   month while the sub-solar latitude oscillates +/-1.54 deg with the Moon's
   axial tilt (the "seasons" of the lunar poles). Mission deployments can
   override the derived vector with a mission-locked azimuth/elevation
   (defaults: 1.5 deg grazing elevation, matching LOLA-era south-polar
   illumination maps).

2. ``illumination_grid`` - per-cell sun exposure over the DEM. Because a
   1.5 deg solar elevation is easily blocked by crater walls, exposure
   combines (a) the local surface-normal incidence angle with (b) an
   approximate horizon test obtained by ray-marching the terrain toward
   the sub-solar azimuth. Cells shadowed by the wall receive zero exposure
   regardless of their normal - this is what makes PSRs power-hungry for
   the pathfinder's battery simulation.
"""

from __future__ import annotations

import datetime as _dt

import numpy as np

from app import config

_SYNODIC_DAYS = 29.530588
_TILT_PERIOD_DAYS = 346.62      # nodical period governing polar seasons
_MOON_TILT_DEG = 1.54


def parse_epoch(epoch_utc: str | None = None) -> _dt.datetime:
    if not epoch_utc:
        return _dt.datetime.fromisoformat(config.DEFAULT_MISSION_EPOCH_UTC)
    return _dt.datetime.fromisoformat(epoch_utc.replace("Z", "+00:00"))


def subsolar_point(epoch: _dt.datetime | str | None = None) -> tuple[float, float]:
    """Approximate lunar sub-solar ``(lat_deg, lon_deg)`` for a UTC epoch."""
    dt = parse_epoch(epoch)
    j2000 = dt.replace(tzinfo=None) - _dt.datetime(2000, 1, 1, 12)
    days = j2000.total_seconds() / 86400.0

    lon = ((days % _SYNODIC_DAYS) / _SYNODIC_DAYS) * 360.0 - 180.0
    lat = _MOON_TILT_DEG * np.sin(2.0 * np.pi * (days % _TILT_PERIOD_DAYS) / _TILT_PERIOD_DAYS)
    return round(float(lon), 4), round(float(lat), 4)


def sun_vector_enu(
    sun_azimuth_deg: float | None = None,
    sun_elevation_deg: float | None = None,
) -> np.ndarray:
    """Unit vector toward the Sun in local ENU frame (E=x, N=y, U=z).

    Azimuth measured clockwise from North; defaults to the mission-locked
    grazing illumination state defined in config.
    """
    az = float(sun_azimuth_deg if sun_azimuth_deg is not None else config.SUN_AZIMUTH_DEG)
    el = float(sun_elevation_deg if sun_elevation_deg is not None else config.SUN_ELEVATION_DEG)
    az_r = np.radians(az)
    el_r = np.radians(el)
    return np.array(
        [
            np.sin(az_r) * np.cos(el_r),   # East
            np.cos(az_r) * np.cos(el_r),   # North
            np.sin(el_r),                  # Up
        ],
        dtype=np.float64,
    )


def compute_normals(dem: np.ndarray, pixel_size_m: float) -> np.ndarray:
    """Per-cell unit surface normals in ENU from central differences.

    Returns array of shape (H, W, 3).
    """
    gy, gx = np.gradient(dem.astype(np.float64), pixel_size_m, pixel_size_m)
    nx = -gx
    ny = -gy
    nz = np.ones_like(gx)
    norm = np.sqrt(nx**2 + ny**2 + nz**2)
    return np.stack([nx / norm, ny / norm, nz / norm], axis=-1)


def _horizon_blocked(
    dem: np.ndarray,
    pixel_size_m: float,
    sun_azimuth_deg: float,
    sun_elevation_deg: float,
    max_range_m: float = 1400.0,
    step_m: float = 12.0,
) -> np.ndarray:
    """Boolean mask: True where terrain blocks the Sun along its azimuth.

    Marches up to ``max_range_m`` in fixed steps, tracking the maximum
    elevation angle to terrain samples ahead of each cell.
    """
    n = dem.shape[0]
    pad = int(np.ceil(max_range_m / pixel_size_m)) + 2
    padded = np.pad(dem, pad, mode="edge")
    di = int(round(np.sin(np.radians(sun_azimuth_deg)) * step_m / pixel_size_m))
    dj = int(round(np.cos(np.radians(sun_azimuth_deg)) * step_m / pixel_size_m))

    best_angle = np.full((n, n), -np.inf)
    max_steps = int(max_range_m // step_m)
    for k in range(1, max_steps + 1):
        ahead = padded[pad + dj * k : pad + dj * k + n, pad + di * k : pad + di * k + n]
        dist = k * step_m
        angle = np.arctan2(ahead - dem, dist)
        np.maximum(best_angle, angle, out=best_angle)

    sun_angle = np.radians(sun_elevation_deg)
    return best_angle >= sun_angle


def illumination_grid(
    dem: np.ndarray,
    pixel_size_m: float,
    sun_azimuth_deg: float = config.SUN_AZIMUTH_DEG,
    sun_elevation_deg: float = config.SUN_ELEVATION_DEG,
    normals: np.ndarray | None = None,
    include_horizon: bool = True,
    reference_slope_deg: float = 6.0,
) -> tuple[np.ndarray, np.ndarray]:
    """Return ``(exposure, lit_mask)`` grids.

    ``exposure`` rescales the incidence dot-product so that a flat plain at
    the default grazing elevation scores ~0.18 while a slope inclined at
    ``reference_slope_deg`` toward the Sun saturates at 1.0. Horizon-blocked
    cells are forced to exactly 0.
    """
    if normals is None:
        normals = compute_normals(dem, pixel_size_m)
    sun = sun_vector_enu(sun_azimuth_deg, sun_elevation_deg)

    raw = normals[..., 0] * sun[0] + normals[..., 1] * sun[1] + normals[..., 2] * sun[2]

    lo = np.sin(np.radians(0.25))
    hi = np.sin(np.radians(reference_slope_deg + sun_elevation_deg)) - np.sin(
        np.radians(sun_elevation_deg)
    ) * np.cos(np.radians(reference_slope_deg))
    hi = max(hi, lo + 1e-3)
    exposure = np.clip((raw - lo) / (hi - lo), 0.0, 1.0)

    if include_horizon:
        blocked = _horizon_blocked(dem, pixel_size_m, sun_azimuth_deg, sun_elevation_deg)
        exposure = np.where(blocked, 0.0, exposure)
        lit = ~blocked & (exposure > 0.01)
    else:
        lit = exposure > 0.01

    return exposure.astype(np.float64), lit


def exposure_at(
    exposure: np.ndarray,
    col: float,
    row: float,
) -> float:
    """Nearest-neighbour exposure lookup at fractional pixel indices."""
    h, w = exposure.shape
    c = int(np.clip(round(col), 0, w - 1))
    r = int(np.clip(round(row), 0, h - 1))
    return float(exposure[r, c])
