"""SPICE solar/Earth ephemeris, exact sub-pixel horizon banks, and
disc-averaged south-polar illumination modelling.

Fixes audit items S-03 (N/S mirror), S-04 (integer step quantisation & finite
solar disc), S-05 (frozen sun -> DE440 SPICE 2026-2030 series), and S-16
(physical irradiance W/m^2, illum_fraction, longest_dark_hours).
"""

from __future__ import annotations

import datetime as _dt
import math
import threading
from pathlib import Path
from typing import Any

import numpy as np
from numba import njit, prange

from app import config

_SYNODIC_DAYS = 29.5305882
_TILT_PERIOD_DAYS = 346.620075  # Draconic / nodical month (~1.54 deg obliquity)
_MOON_TILT_DEG = 1.5424

# Horizon bank quantisation: [-10.0, +41.0] deg at 0.2 deg resolution -> uint8
_HORIZON_MIN_DEG = -10.0
_HORIZON_STEP_DEG = 0.2
_HORIZON_AZ_STEP_DEG = 2.0

_spice_lock = threading.Lock()
_spice_loaded = False
_moon_frame_name: str | None = None


def parse_epoch(epoch_utc: str | _dt.datetime | None = None) -> _dt.datetime:
    if epoch_utc is None:
        return _dt.datetime.fromisoformat(config.DEFAULT_MISSION_EPOCH_UTC)
    if isinstance(epoch_utc, _dt.datetime):
        if epoch_utc.tzinfo is None:
            return epoch_utc.replace(tzinfo=_dt.UTC)
        return epoch_utc.astimezone(_dt.UTC)
    dt = _dt.datetime.fromisoformat(str(epoch_utc).replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=_dt.UTC)
    return dt.astimezone(_dt.UTC)


def _ensure_spice_loaded() -> tuple[bool, str | None]:
    """Load NAIF SPICE kernels once in a thread-safe manner."""
    global _spice_loaded, _moon_frame_name
    with _spice_lock:
        if _spice_loaded:
            return _moon_frame_name is not None, _moon_frame_name
        _spice_loaded = True
        kdir = config.KERNELS_DIR
        required = [
            kdir / "naif0012.tls",
            kdir / "pck00011.tpc",
            kdir / "moon_pa_de440_200625.bpc",
            kdir / "moon_de440_250416.tf",
            kdir / "de440s.bsp",
        ]
        if not all(p.exists() and p.stat().st_size > 0 for p in required):
            _moon_frame_name = None
            return False, None
        try:
            import spiceypy as spice

            for p in required:
                spice.furnsh(str(p))
            for candidate in ("MOON_ME_DE440_ME421", "MOON_ME", "MOON_PA_DE440"):
                if spice.namfrm(candidate) != 0:
                    _moon_frame_name = candidate
                    break
            return _moon_frame_name is not None, _moon_frame_name
        except Exception:
            _moon_frame_name = None
            return False, None


def _enu_basis(lat_deg: float, lon_deg: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Local (East, North, Up) unit vectors in body-fixed lunar Cartesian frame."""
    phi = math.radians(lat_deg)
    lam = math.radians(lon_deg)
    east = np.array([-math.sin(lam), math.cos(lam), 0.0], dtype=np.float64)
    north = np.array(
        [-math.sin(phi) * math.cos(lam), -math.sin(phi) * math.sin(lam), math.cos(phi)],
        dtype=np.float64,
    )
    up = np.array(
        [math.cos(phi) * math.cos(lam), math.cos(phi) * math.sin(lam), math.sin(phi)],
        dtype=np.float64,
    )
    return east, north, up


def _analytic_subsolar_point(dt: _dt.datetime) -> tuple[float, float]:
    """Fallback analytic sub-solar (lon_deg_E, lat_deg) with correct retrograde
    synodic drift (longitude decreases ~12.19 deg/day on the prograde Moon).
    """
    j2000 = _dt.datetime(2000, 1, 1, 12, 0, 0, tzinfo=_dt.UTC)
    days = (dt - j2000).total_seconds() / 86400.0
    # Reference phase anchored near 2000-01-06 new moon (~180 deg)
    lon = (180.0 - (days / _SYNODIC_DAYS) * 360.0) % 360.0
    if lon > 180.0:
        lon -= 360.0
    lat = _MOON_TILT_DEG * math.sin(2.0 * math.pi * (days / _TILT_PERIOD_DAYS))
    return float(lon), float(lat)


def _analytic_body_az_el(
    lat_deg: float, lon_deg: float, sub_lon_deg: float, sub_lat_deg: float
) -> tuple[float, float]:
    """Spherical-trigonometry azimuth (deg CW from N) and elevation (deg)."""
    phi = math.radians(lat_deg)
    delta = math.radians(sub_lat_deg)
    hour_ang = math.radians(lon_deg - sub_lon_deg)
    sin_el = math.sin(phi) * math.sin(delta) + math.cos(phi) * math.cos(delta) * math.cos(hour_ang)
    sin_el = max(-1.0, min(1.0, sin_el))
    el = math.degrees(math.asin(sin_el))
    # East and North components of vector toward sub-solar point on unit sphere
    y_n = math.cos(delta) * math.sin(phi) * (-math.cos(hour_ang)) + math.sin(delta) * math.cos(phi)
    x_e = -math.cos(delta) * math.sin(hour_ang)
    az = (math.degrees(math.atan2(x_e, y_n)) + 360.0) % 360.0
    return float(az), float(el)


def body_az_el_spice(
    body: str,
    lat_deg: float,
    lon_deg: float,
    epoch_utc: str | _dt.datetime | None = None,
) -> tuple[float, float, str]:
    """Return ``(azimuth_deg, elevation_deg, source_tag)`` for SUN or EARTH."""
    dt = parse_epoch(epoch_utc)
    ok, frame = _ensure_spice_loaded()
    if ok and frame is not None:
        import spiceypy as spice

        with _spice_lock:
            et = spice.str2et(dt.strftime("%Y-%m-%dT%H:%M:%S.%f"))
            pos_km, _ = spice.spkpos(body.upper(), et, frame, "LT+S", "MOON")
        r_m = config.MOON_SPHERE_RADIUS_M / 1000.0
        east, north, up = _enu_basis(lat_deg, lon_deg)
        site_km = r_m * up
        rel = np.asarray(pos_km, dtype=np.float64) - site_km
        rel /= np.linalg.norm(rel)
        e_comp = float(np.dot(rel, east))
        n_comp = float(np.dot(rel, north))
        u_comp = float(np.dot(rel, up))
        el = math.degrees(math.asin(max(-1.0, min(1.0, u_comp))))
        az = (math.degrees(math.atan2(e_comp, n_comp)) + 360.0) % 360.0
        return float(az), float(el), f"spice_de440:{frame}"

    # Fallback if SPICE kernels have not been fetched yet
    if body.upper() == "EARTH":
        # Earth stays near (0 lat, 0 lon) within +/- ~7 deg optical libration
        az, el = _analytic_body_az_el(lat_deg, lon_deg, 0.0, 0.0)
        return az, el, "analytic_fallback"
    sub_lon, sub_lat = _analytic_subsolar_point(dt)
    az, el = _analytic_body_az_el(lat_deg, lon_deg, sub_lon, sub_lat)
    return az, el, "analytic_fallback"


def subsolar_point(epoch: _dt.datetime | str | None = None) -> tuple[float, float]:
    """Lunar sub-solar ``(lon_deg_E, lat_deg)`` for a UTC epoch."""
    dt = parse_epoch(epoch)
    ok, frame = _ensure_spice_loaded()
    if ok and frame is not None:
        import spiceypy as spice

        with _spice_lock:
            et = spice.str2et(dt.strftime("%Y-%m-%dT%H:%M:%S.%f"))
            pos_km, _ = spice.spkpos("SUN", et, frame, "LT+S", "MOON")
        x, y, z = float(pos_km[0]), float(pos_km[1]), float(pos_km[2])
        r = math.sqrt(x * x + y * y + z * z)
        lat = math.degrees(math.asin(max(-1.0, min(1.0, z / r))))
        lon = math.degrees(math.atan2(y, x))
        return round(lon, 4), round(lat, 4)
    lon, lat = _analytic_subsolar_point(dt)
    return round(lon, 4), round(lat, 4)


def sun_az_el(
    lat_deg: float,
    lon_deg: float,
    epoch_utc: str | _dt.datetime | None = None,
) -> tuple[float, float, str]:
    """Return Sun ``(azimuth_deg_CW_N, elevation_deg, ephemeris_source)``."""
    return body_az_el_spice("SUN", lat_deg, lon_deg, epoch_utc)


def earth_az_el(
    lat_deg: float,
    lon_deg: float,
    epoch_utc: str | _dt.datetime | None = None,
) -> tuple[float, float, str]:
    """Return Earth ``(azimuth_deg_CW_N, elevation_deg, ephemeris_source)``."""
    return body_az_el_spice("EARTH", lat_deg, lon_deg, epoch_utc)


def sun_vector_enu(
    sun_azimuth_deg: float | None = None,
    sun_elevation_deg: float | None = None,
) -> np.ndarray:
    """Unit vector toward the Sun in local ENU frame (E=x, N=y, U=z)."""
    az = float(sun_azimuth_deg if sun_azimuth_deg is not None else config.SUN_AZIMUTH_DEG)
    el = float(sun_elevation_deg if sun_elevation_deg is not None else config.SUN_ELEVATION_DEG)
    az_r = math.radians(az)
    el_r = math.radians(el)
    return np.array(
        [
            math.sin(az_r) * math.cos(el_r),
            math.cos(az_r) * math.cos(el_r),
            math.sin(el_r),
        ],
        dtype=np.float64,
    )


def compute_normals(dem: np.ndarray, pixel_size_m: float) -> np.ndarray:
    """Per-cell unit surface normals in ENU (East, North, Up) for north-up rasters."""
    from app.core.ingest import compute_normals_enu

    return compute_normals_enu(dem, pixel_size_m)


def build_ephemeris_series(
    lat_deg: float,
    lon_deg: float,
    start_year: int = 2026,
    end_year: int = 2030,
    step_hours: float = 3.0,
) -> dict[str, Any]:
    """Generate time-resolved Sun & Earth ephemeris series (cached per site)."""
    t0 = _dt.datetime(start_year, 1, 1, 0, 0, 0, tzinfo=_dt.UTC)
    t1 = _dt.datetime(end_year + 1, 1, 1, 0, 0, 0, tzinfo=_dt.UTC)
    n_steps = int((t1 - t0).total_seconds() / (step_hours * 3600.0)) + 1
    epochs_unix = np.linspace(t0.timestamp(), t1.timestamp(), n_steps, dtype=np.float64)
    sun_az = np.empty(n_steps, dtype=np.float32)
    sun_el = np.empty(n_steps, dtype=np.float32)
    earth_az = np.empty(n_steps, dtype=np.float32)
    earth_el = np.empty(n_steps, dtype=np.float32)

    ok, frame = _ensure_spice_loaded()
    source = f"spice_de440:{frame}" if (ok and frame) else "analytic_fallback"

    if ok and frame is not None:
        import spiceypy as spice

        r_km = config.MOON_SPHERE_RADIUS_M / 1000.0
        east, north, up = _enu_basis(lat_deg, lon_deg)
        site_km = r_km * up
        with _spice_lock:
            et0 = spice.str2et(t0.strftime("%Y-%m-%dT%H:%M:%S"))
            ets = et0 + np.arange(n_steps, dtype=np.float64) * (step_hours * 3600.0)
            for i in range(n_steps):
                et = float(ets[i])
                p_sun, _ = spice.spkpos("SUN", et, frame, "LT+S", "MOON")
                rel_s = np.asarray(p_sun, dtype=np.float64) - site_km
                rel_s /= np.linalg.norm(rel_s)
                sun_el[i] = math.degrees(math.asin(max(-1.0, min(1.0, float(np.dot(rel_s, up))))))
                sun_az[i] = (
                    math.degrees(math.atan2(float(np.dot(rel_s, east)), float(np.dot(rel_s, north))))
                    + 360.0
                ) % 360.0

                p_earth, _ = spice.spkpos("EARTH", et, frame, "LT+S", "MOON")
                rel_e = np.asarray(p_earth, dtype=np.float64) - site_km
                rel_e /= np.linalg.norm(rel_e)
                earth_el[i] = math.degrees(math.asin(max(-1.0, min(1.0, float(np.dot(rel_e, up))))))
                earth_az[i] = (
                    math.degrees(math.atan2(float(np.dot(rel_e, east)), float(np.dot(rel_e, north))))
                    + 360.0
                ) % 360.0
    else:
        for i in range(n_steps):
            dt = _dt.datetime.fromtimestamp(float(epochs_unix[i]), tz=_dt.UTC)
            slon, slat = _analytic_subsolar_point(dt)
            saz, sel = _analytic_body_az_el(lat_deg, lon_deg, slon, slat)
            eaz, eel = _analytic_body_az_el(lat_deg, lon_deg, 0.0, 0.0)
            sun_az[i], sun_el[i] = saz, sel
            earth_az[i], earth_el[i] = eaz, eel

    return {
        "epochs_unix": epochs_unix,
        "sun_az_deg": sun_az,
        "sun_el_deg": sun_el,
        "earth_az_deg": earth_az,
        "earth_el_deg": earth_el,
        "step_hours": float(step_hours),
        "source": source,
    }


# --------------------------------------------------------------------------- #
# Numba sub-pixel horizon scanning & precomputed horizon bank                  #
# --------------------------------------------------------------------------- #
@njit(cache=True)
def _bilinear_sample_numba(arr: np.ndarray, row_f: float, col_f: float) -> float:
    h, w = arr.shape
    if row_f < 0.0 or row_f > h - 1.0 or col_f < 0.0 or col_f > w - 1.0:
        return -1e9
    r0 = int(math.floor(row_f))
    c0 = int(math.floor(col_f))
    if r0 >= h - 1:
        r0 = h - 2
    if c0 >= w - 1:
        c0 = w - 2
    fr = row_f - r0
    fc = col_f - c0
    v00 = arr[r0, c0]
    v01 = arr[r0, c0 + 1]
    v10 = arr[r0 + 1, c0]
    v11 = arr[r0 + 1, c0 + 1]
    return (v00 * (1.0 - fc) + v01 * fc) * (1.0 - fr) + (v10 * (1.0 - fc) + v11 * fc) * fr


@njit(parallel=True, cache=True)
def _horizon_single_azimuth_numba(
    dem_full: np.ndarray,
    aoi_h: int,
    aoi_w: int,
    margin_px: int,
    pixel_size_m: float,
    az_deg: float,
    max_range_m: float,
    step_m: float,
    moon_r_m: float = 1_737_400.0,
) -> np.ndarray:
    """Exact sub-pixel spherical ray-march horizon elevation angle (deg) for one grid azimuth.

    Grid raster convention (north-up raster coordinates):
        Grid East  = +col  -> dcol = +sin(az) * step_m / pixel_size_m
        Grid Top   = -row  -> drow = -cos(az) * step_m / pixel_size_m
    """
    az_r = math.radians(az_deg)
    dcol = math.sin(az_r) * step_m / pixel_size_m
    drow = -math.cos(az_r) * step_m / pixel_size_m
    max_steps = int(max_range_m // step_m)
    h_full, w_full = dem_full.shape
    out = np.empty((aoi_h, aoi_w), dtype=np.float32)

    for r in prange(aoi_h):
        r0 = float(r + margin_px)
        for c in range(aoi_w):
            c0 = float(c + margin_px)
            z0 = dem_full[r + margin_px, c + margin_px]
            best_slope = -1e9
            for k in range(1, max_steps + 1):
                rf = r0 + k * drow
                cf = c0 + k * dcol
                if rf < 0.0 or rf > h_full - 1.0 or cf < 0.0 or cf > w_full - 1.0:
                    break
                z_ahead = _bilinear_sample_numba(dem_full, rf, cf)
                d_m = k * step_m
                curv = (0.5 * d_m * d_m) / moon_r_m
                s = (z_ahead - z0 - curv) / d_m
                best_slope = max(best_slope, s)
            if best_slope < -1e8:
                out[r, c] = np.float32(-10.0)
            else:
                out[r, c] = np.float32(math.degrees(math.atan(best_slope)))
    return out


@njit(parallel=True, cache=True)
def _far_horizon_coarse_numba(
    far_dem: np.ndarray,
    aoi_dem: np.ndarray,
    far_col0: np.ndarray,
    far_row0: np.ndarray,
    aoi_rows: np.ndarray,
    aoi_cols: np.ndarray,
    far_pixel_size_m: float,
    min_range_m: float,
    max_range_m: float,
    az_step_deg: float,
    moon_r_m: float,
) -> np.ndarray:
    """Compute far-field (``min_range_m .. max_range_m``) spherical horizon bank on coarse grid."""
    n_sub_r = len(aoi_rows)
    n_sub_c = len(aoi_cols)
    n_az = round(360.0 / az_step_deg)
    h_far, w_far = far_dem.shape
    coarse = np.empty((n_az, n_sub_r, n_sub_c), dtype=np.float32)

    sin_az = np.empty(n_az, dtype=np.float64)
    cos_az = np.empty(n_az, dtype=np.float64)
    for ia in range(n_az):
        rad = math.radians(ia * az_step_deg)
        sin_az[ia] = math.sin(rad)
        cos_az[ia] = math.cos(rad)

    for sr in prange(n_sub_r):
        ar = float(aoi_rows[sr])
        rf0 = float(far_row0[sr])
        for sc in range(n_sub_c):
            ac = float(aoi_cols[sc])
            cf0 = float(far_col0[sc])
            z0 = _bilinear_sample_numba(aoi_dem, ar, ac)

            for ia in range(n_az):
                dc_per_m = sin_az[ia] / far_pixel_size_m
                dr_per_m = -cos_az[ia] / far_pixel_size_m
                best_slope = -1e9
                d = min_range_m
                while d <= max_range_m:
                    rf = rf0 + d * dr_per_m
                    cf = cf0 + d * dc_per_m
                    if rf < 0.0 or rf > h_far - 1.0 or cf < 0.0 or cf > w_far - 1.0:
                        break
                    z_ahead = _bilinear_sample_numba(far_dem, rf, cf)
                    curv = (0.5 * d * d) / moon_r_m
                    s = (z_ahead - z0 - curv) / d
                    best_slope = max(best_slope, s)
                    d += far_pixel_size_m if d < 50_000.0 else (2.0 * far_pixel_size_m)
                if best_slope < -1e8:
                    coarse[ia, sr, sc] = np.float32(-10.0)
                else:
                    coarse[ia, sr, sc] = np.float32(math.degrees(math.atan(best_slope)))
    return coarse


@njit(parallel=True, cache=True)
def _upsample_and_max_bank_numba(
    near_bank: np.ndarray,
    far_coarse: np.ndarray,
    min_deg: float,
    step_deg: float,
) -> np.ndarray:
    n_az, h, w = near_bank.shape
    _, sr_n, sc_n = far_coarse.shape
    out = np.empty((n_az, h, w), dtype=np.uint8)
    for ia in prange(n_az):
        for r in range(h):
            rf = (r * (sr_n - 1)) / max(h - 1, 1)
            for c in range(w):
                cf = (c * (sc_n - 1)) / max(w - 1, 1)
                far_ang = _bilinear_sample_numba(far_coarse[ia], rf, cf)
                q_far = int(round((far_ang - min_deg) / step_deg))
                if q_far < 0:
                    q_far = 0
                elif q_far > 255:
                    q_far = 255
                q_near = int(near_bank[ia, r, c])
                out[ia, r, c] = np.uint8(q_far if q_far > q_near else q_near)
    return out


def compute_far_field_horizon_coarse(
    aoi_dem: np.ndarray,
    aoi_bounds_m: dict[str, float],
    far_dem_path: Path | None = None,
    az_step_deg: float = _HORIZON_AZ_STEP_DEG,
    min_range_m: float = 1800.0,
    max_range_m: float = 200_000.0,
    n_sub: int = 64,
) -> np.ndarray | None:
    """Compute coarse ``(N_AZ, n_sub, n_sub)`` far-field horizon (deg) from MIT LOLA 240 m IMG."""
    img_path = far_dem_path or (config.VALIDATION_DIR / "LDEM_75S_240M.IMG")
    if not img_path.exists():
        return None
    n_far = 3812
    ps_far = 240.0
    raw = np.fromfile(img_path, dtype="<i2").reshape((n_far, n_far))
    far_dem = np.ascontiguousarray(raw.astype(np.float32) * 0.5)
    origin_x = -(1905.5 + 0.5) * ps_far
    origin_y = (1905.5 + 0.5) * ps_far

    aoi_h, aoi_w = aoi_dem.shape
    aoi_rows = np.linspace(0.0, max(aoi_h - 1, 1), n_sub, dtype=np.float64)
    aoi_cols = np.linspace(0.0, max(aoi_w - 1, 1), n_sub, dtype=np.float64)

    x_min, x_max = float(aoi_bounds_m["minx"]), float(aoi_bounds_m["maxx"])
    y_min, y_max = float(aoi_bounds_m["miny"]), float(aoi_bounds_m["maxy"])
    xs = x_min + ((aoi_cols + 0.5) / max(aoi_w, 1)) * (x_max - x_min)
    ys = y_max - ((aoi_rows + 0.5) / max(aoi_h, 1)) * (y_max - y_min)

    far_cols = (xs - origin_x) / ps_far - 0.5
    far_rows = (origin_y - ys) / ps_far - 0.5

    return _far_horizon_coarse_numba(
        far_dem,
        np.ascontiguousarray(aoi_dem, dtype=np.float32),
        far_cols,
        far_rows,
        aoi_rows,
        aoi_cols,
        ps_far,
        float(min_range_m),
        float(max_range_m),
        float(az_step_deg),
        float(config.MOON_SPHERE_RADIUS_M),
    )


def merge_near_and_far_bank(near_bank: np.ndarray, far_coarse: np.ndarray | None) -> np.ndarray:
    """Take elementwise max of 5 m near-field horizon bank and coarse 240 m far-field bank."""
    if far_coarse is None:
        return near_bank
    return _upsample_and_max_bank_numba(
        near_bank,
        np.ascontiguousarray(far_coarse, dtype=np.float32),
        _HORIZON_MIN_DEG,
        _HORIZON_STEP_DEG,
    )


def compute_horizon_angles(
    dem_full: np.ndarray,
    aoi_shape: tuple[int, int],
    margin_px: int,
    pixel_size_m: float,
    azimuth_deg: float,
    max_range_m: float = 2000.0,
    step_m: float | None = None,
) -> np.ndarray:
    """Exact sub-pixel horizon elevation angles (degrees) toward ``azimuth_deg``."""
    dem_f32 = np.ascontiguousarray(dem_full, dtype=np.float32)
    step = float(step_m if step_m is not None else pixel_size_m)
    return _horizon_single_azimuth_numba(
        dem_f32,
        int(aoi_shape[0]),
        int(aoi_shape[1]),
        int(margin_px),
        float(pixel_size_m),
        float(azimuth_deg),
        float(max_range_m),
        step,
    )


def build_horizon_bank(
    dem_full: np.ndarray,
    aoi_shape: tuple[int, int],
    margin_px: int,
    pixel_size_m: float,
    az_step_deg: float = _HORIZON_AZ_STEP_DEG,
    max_range_m: float = 2000.0,
    step_m: float | None = None,
) -> np.ndarray:
    """Precompute uint8-quantised horizon elevation bank of shape ``(N_AZ, H, W)``."""
    n_az = int(round(360.0 / az_step_deg))
    h, w = aoi_shape
    bank = np.empty((n_az, h, w), dtype=np.uint8)
    step = float(step_m if step_m is not None else max(pixel_size_m, 10.0))
    dem_f32 = np.ascontiguousarray(dem_full, dtype=np.float32)
    for idx in range(n_az):
        az = idx * az_step_deg
        ang = _horizon_single_azimuth_numba(
            dem_f32, h, w, margin_px, float(pixel_size_m), az, float(max_range_m), step
        )
        q = np.clip(np.rint((ang - _HORIZON_MIN_DEG) / _HORIZON_STEP_DEG), 0, 255).astype(np.uint8)
        bank[idx] = q
    return bank


def lookup_horizon_from_bank(
    bank: np.ndarray,
    azimuth_deg: float,
    az_step_deg: float = _HORIZON_AZ_STEP_DEG,
) -> np.ndarray:
    """Interpolate horizon elevation angles (deg) from a precomputed ``uint8`` bank."""
    n_az = bank.shape[0]
    az = float(azimuth_deg) % 360.0
    f_idx = az / az_step_deg
    i0 = int(math.floor(f_idx)) % n_az
    i1 = (i0 + 1) % n_az
    frac = f_idx - math.floor(f_idx)
    h0 = bank[i0].astype(np.float32) * _HORIZON_STEP_DEG + _HORIZON_MIN_DEG
    h1 = bank[i1].astype(np.float32) * _HORIZON_STEP_DEG + _HORIZON_MIN_DEG
    return h0 * (1.0 - frac) + h1 * frac


def solar_disc_visible_fraction(
    sun_elevation_deg: float,
    horizon_angle_deg: np.ndarray,
    disc_half_angle_deg: float = config.SOLAR_DISC_HALF_ANGLE_DEG,
) -> np.ndarray:
    """Fraction of the finite solar disc visible above the local horizon [0, 1]."""
    u = np.clip(
        (float(sun_elevation_deg) - horizon_angle_deg) / float(disc_half_angle_deg),
        -1.0,
        1.0,
    )
    frac = (np.arccos(-u) + u * np.sqrt(np.maximum(0.0, 1.0 - u * u))) / np.pi
    return np.where(u <= -1.0, 0.0, np.where(u >= 1.0, 1.0, frac)).astype(np.float32)


def scene_grid_az_offset_deg(scene: Any) -> float:
    """Meridian convergence offset ``az_grid = (az_enu + offset) % 360`` for South Polar Stereographic rasters."""
    if getattr(scene, "dem_provenance", "") == "measured" and "stere" in str(
        getattr(scene, "crs_wkt", "")
    ).lower():
        return float(getattr(scene, "site_lon_deg", 0.0))
    return 0.0


def illumination_grid(
    dem: np.ndarray,
    pixel_size_m: float,
    sun_azimuth_deg: float = config.SUN_AZIMUTH_DEG,
    sun_elevation_deg: float = config.SUN_ELEVATION_DEG,
    normals: np.ndarray | None = None,
    include_horizon: bool = True,
    dem_full: np.ndarray | None = None,
    margin_px: int = 0,
    horizon_bank: np.ndarray | None = None,
    max_range_m: float = 2000.0,
    grid_az_offset_deg: float = 0.0,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return ``(exposure_0_1, lit_mask, irradiance_w_m2)``.

    ``grid_az_offset_deg`` converts true geographic ENU azimuth to polar
    stereographic grid azimuth CW from raster-top ``-row`` (``site_lon_deg``
    when centered at ``lon_0 = 0``).
    """
    grid_az = (float(sun_azimuth_deg) + float(grid_az_offset_deg)) % 360.0
    if normals is None:
        normals = compute_normals(dem, pixel_size_m)
    sun = sun_vector_enu(grid_az, sun_elevation_deg)
    ndotl = np.clip(
        normals[..., 0] * sun[0] + normals[..., 1] * sun[1] + normals[..., 2] * sun[2],
        0.0,
        1.0,
    ).astype(np.float32)

    if include_horizon:
        if horizon_bank is not None:
            horizon_deg = lookup_horizon_from_bank(horizon_bank, grid_az)
        else:
            full = dem_full if dem_full is not None else dem
            horizon_deg = compute_horizon_angles(
                full,
                dem.shape,
                margin_px=margin_px,
                pixel_size_m=pixel_size_m,
                azimuth_deg=grid_az,
                max_range_m=max_range_m,
            )
        f_disc = solar_disc_visible_fraction(sun_elevation_deg, horizon_deg)
    else:
        f_disc = np.ones(dem.shape, dtype=np.float32)

    exposure = (f_disc * ndotl).astype(np.float32)
    lit = (f_disc > 0.01) & (ndotl > 0.0)
    irradiance = (exposure * float(config.SOLAR_CONSTANT_W_M2)).astype(np.float32)
    return exposure, lit, irradiance


@njit(parallel=True, cache=True)
def _time_resolved_numba(
    bank: np.ndarray,
    sun_az_series: np.ndarray,
    sun_el_series: np.ndarray,
    az_step_deg: float,
    min_deg: float,
    step_deg: float,
    half_disc_deg: float,
    step_hours: float,
) -> tuple[np.ndarray, np.ndarray]:
    n_az, h, w = bank.shape
    n_epochs = len(sun_az_series)
    illum_fraction = np.empty((h, w), dtype=np.float32)
    longest_dark_hours = np.empty((h, w), dtype=np.float32)

    az_i0 = np.empty(n_epochs, dtype=np.int32)
    az_i1 = np.empty(n_epochs, dtype=np.int32)
    az_frac = np.empty(n_epochs, dtype=np.float32)
    for k in range(n_epochs):
        az = float(sun_az_series[k]) % 360.0
        f_idx = az / az_step_deg
        i0 = int(math.floor(f_idx)) % n_az
        az_i0[k] = i0
        az_i1[k] = (i0 + 1) % n_az
        az_frac[k] = np.float32(f_idx - math.floor(f_idx))

    for r in prange(h):
        for c in range(w):
            lit_cnt = 0
            cur_dark = 0
            max_dark = 0
            for k in range(n_epochs):
                el = float(sun_el_series[k])
                if el <= -half_disc_deg:
                    cur_dark += 1
                    max_dark = max(max_dark, cur_dark)
                    continue
                h0 = float(bank[az_i0[k], r, c]) * step_deg + min_deg
                h1 = float(bank[az_i1[k], r, c]) * step_deg + min_deg
                hor = h0 * (1.0 - float(az_frac[k])) + h1 * float(az_frac[k])
                if el + half_disc_deg > hor:
                    lit_cnt += 1
                    cur_dark = 0
                else:
                    cur_dark += 1
                    max_dark = max(max_dark, cur_dark)
            illum_fraction[r, c] = np.float32(lit_cnt / max(n_epochs, 1))
            longest_dark_hours[r, c] = np.float32(max_dark * step_hours)
    return illum_fraction, longest_dark_hours


def time_resolved_illumination(
    horizon_bank: np.ndarray,
    sun_az_series: np.ndarray,
    sun_el_series: np.ndarray,
    step_hours: float = 3.0,
    grid_az_offset_deg: float = 0.0,
) -> tuple[np.ndarray, np.ndarray]:
    """Compute ``(illum_fraction, longest_dark_hours)`` across an epoch series."""
    grid_az_series = (np.asarray(sun_az_series, dtype=np.float32) + float(grid_az_offset_deg)) % 360.0
    return _time_resolved_numba(
        horizon_bank,
        np.ascontiguousarray(grid_az_series, dtype=np.float32),
        np.ascontiguousarray(sun_el_series, dtype=np.float32),
        _HORIZON_AZ_STEP_DEG,
        _HORIZON_MIN_DEG,
        _HORIZON_STEP_DEG,
        float(config.SOLAR_DISC_HALF_ANGLE_DEG),
        float(step_hours),
    )


def exposure_at(exposure: np.ndarray, col: float, row: float) -> float:
    h, w = exposure.shape
    c = int(np.clip(round(col), 0, w - 1))
    r = int(np.clip(round(row), 0, h - 1))
    return float(exposure[r, c])
