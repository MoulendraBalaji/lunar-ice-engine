"""Self-contained synthetic GeoTIFF generator for the Faustini PSR scene.

If ``data/raw/`` is empty the application bootstraps a physically-plausible
South-Polar analogue scene:

* ``ldem_87s_faustini.tif``      - 500x500 float32 DEM, 5 m/px, EPSG:3031.
  A ~1200 m deep crater depression with steep (impassable, >10 deg) inner
  walls plus two engineered switchback traverse ramps carved into the wall
  so that an A* rover path can legally descend to the crater floor.
* ``ch2_sar_sband_stokes.tif``   - 4-band float32 S-band Stokes cube
  (S0, S1, S2, S3). Water-ice patches on the crater floor reproduce the
  classic "CPR > 1.0 & DOP < 0.13" volume-scattering signature; rough
  rocky ejecta raises CPR without the DOP drop, giving realistic false
  positives that the joint filter rejects.
* ``ch2_ohrc_faustini_rim.tif``  - 500x500 uint8 optical grayscale raster
  hill-shaded from the DEM with boulder speckle for surface hazard cues.

All products are written through Rasterio/GDAL so the downstream ingestion
code is identical whether it reads these files or genuine ISRO PRADAN /
PDS4 / NASA LOLA exports re-projected into a polar stereographic CRS.
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np

from app import config

try:  # pragma: no cover - import guard keeps CLI tooling importable
    import rasterio
    from rasterio.transform import from_origin

    _HAS_RASTERIO = True
except ImportError:  # pragma: no cover
    _HAS_RASTERIO = False


# --------------------------------------------------------------------------- #
# Scene constants                                                              #
# --------------------------------------------------------------------------- #
_FLOOR_Z = -1150.0          # crater floor elevation (m)
_RIM_Z = 70.0               # rim crest elevation above datum (m)
_PLAIN_Z = 12.0             # outer plain elevation (m)
_R_FLOOR = 450.0            # floor radius (m)
_R_RIM = 1050.0             # rim radius (m) -> wall annulus 450..1050 m
_WALL_GRADE_DEG = 8.2       # engineered ramp grade (< 10 deg mobility limit)
_RAMP_HALF_WIDTH_PX = 18.0  # switchback corridor half width (pixels)
_RAMP_CORE_FRAC = 0.62      # fraction of half-width kept at full bench grade
_ICE_BLOBS = [              # (i_px, j_px, sigma_px, amplitude)
    (225, 225, 15.0, 1.00),
    (272, 262, 12.5, 0.95),
    (215, 295, 17.0, 0.90),
]
_SEED = 20260822


def dataset_paths() -> dict[str, object]:
    """Return the canonical raw-product paths."""
    return {
        "dem": config.DEM_PATH,
        "dfsar": config.DFSAR_PATH,
        "ohrc": config.OHRC_PATH,
    }


def ensure_dataset(force: bool = False) -> bool:
    """Generate any missing synthetic product.

    Returns ``True`` when at least one file was (re-)generated.
    """
    config.ensure_data_directories()
    if not _HAS_RASTERIO:
        raise RuntimeError(
            "rasterio is required to materialise the synthetic dataset. "
            "Install backend requirements first: pip install -r requirements.txt"
        )

    paths = dataset_paths()
    missing = [str(p) for p in paths.values() if not Path(p).exists()]
    if force or missing:
        dem = _generate_dem(config.DEM_PATH)
        _generate_stokes(config.DFSAR_PATH, dem)
        _generate_ohrc(config.OHRC_PATH, dem)
        return True
    return False


# --------------------------------------------------------------------------- #
# Terrain synthesis                                                            #
# --------------------------------------------------------------------------- #
def _base_noise(n: int, rng: np.random.Generator) -> np.ndarray:
    """Multi-octave sinusoidal regolith undulation (+/- ~12 m)."""
    idx = np.arange(n, dtype=np.float64)
    x, y = np.meshgrid(idx, idx)
    z = np.zeros((n, n), dtype=np.float64)
    octaves = (
        (2, 8.0),
        (4, 4.4),
        (7, 2.0),
        (11, 0.9),
        (17, 0.4),
    )
    for k, (freq, amp) in enumerate(octaves):
        phase_x = rng.uniform(0, 2 * np.pi)
        phase_y = rng.uniform(0, 2 * np.pi)
        z += amp * np.sin(2 * np.pi * freq * x / n + phase_x + k)
        z += amp * np.sin(2 * np.pi * freq * y / n + phase_y + k)
    return z


def _crater_profile() -> tuple[np.ndarray, np.ndarray]:
    """Return (elevation, radial-distance-metres) arrays of the pristine bowl."""
    n = config.GRID_SIZE
    ps = config.PIXEL_SIZE_M
    idx = (np.arange(n, dtype=np.float64)) * ps + ps / 2.0
    x, y = np.meshgrid(idx, idx)
    cx, cy = config.CRATER_CENTER_XY
    r = np.hypot(x - cx, y - cy)

    t_wall = np.clip((r - _R_FLOOR) / (_R_RIM - _R_FLOOR), 0.0, 1.0)
    smooth = t_wall * t_wall * (3.0 - 2.0 * t_wall)
    elev = np.full_like(r, _PLAIN_Z, dtype=np.float64)

    inside_floor = r <= _R_FLOOR
    inside_wall = (r > _R_FLOOR) & (r < _R_RIM)
    elev[inside_floor] = _FLOOR_Z
    elev[inside_wall] = _FLOOR_Z + (_RIM_Z - _FLOOR_Z) * smooth[inside_wall]

    # Rim uplift ridge just outside the crest.
    rim_bump = 42.0 * np.exp(-(((r - _R_RIM) / 110.0) ** 2))
    # Outer plain decays back toward the datum.
    outside = r >= _R_RIM
    decay = np.exp(-((r[outside] - _R_RIM) / 520.0))
    elev[outside] = _RIM_Z * decay + _PLAIN_Z * (1.0 - decay)
    elev += rim_bump
    return elev, r


def _carve_spiral_ramp(
    dem: np.ndarray, theta_start: float, direction: float = 1.0, record: list | None = None
) -> None:
    """Trace a smooth spiral ramp from outer plain down the crater wall to the floor.

    Calculates an arc trajectory matching ~7.2 deg grade (< 10 deg mobility limit)
    to smoothly descend ~1220 m into the PSR without hairpin discontinuities.
    """
    ps = config.PIXEL_SIZE_M
    cx_px, cy_px = 249.5, 249.5
    rho_start = 1180.0
    rho_end = 410.0

    i_st = int(round(cx_px + rho_start / ps * math.sin(theta_start)))
    j_st = int(round(cy_px + rho_start / ps * math.cos(theta_start)))
    i_st = min(max(i_st, 0), dem.shape[0] - 1)
    j_st = min(max(j_st, 0), dem.shape[0] - 1)
    z_start = float(dem[j_st, i_st])
    z_end = _FLOOR_Z + 1.0

    total_drop = abs(z_start - z_end)
    target_grade_tan = math.tan(math.radians(7.2))
    total_arc_m = total_drop / target_grade_tan
    ds_m = 1.5
    n_steps = max(int(total_arc_m / ds_m), 10)
    d_rho = (rho_start - rho_end) / n_steps
    d_z = (z_start - z_end) / n_steps

    stroke: list[list[float]] = []
    theta = theta_start
    rho = rho_start
    z = z_start
    for _ in range(n_steps):
        ni = cx_px + rho / ps * math.sin(theta)
        nj = cy_px + rho / ps * math.cos(theta)
        stroke.append([ni, nj, z])
        theta += direction * (ds_m / max(rho, 50.0))
        rho -= d_rho
        z -= d_z

    for k in range(35):
        rho_floor = max(rho_end - k * 3.0, 80.0)
        theta += direction * (ds_m / rho_floor)
        ni = cx_px + rho_floor / ps * math.sin(theta)
        nj = cy_px + rho_floor / ps * math.cos(theta)
        stroke.append([ni, nj, z_end])

    if record is not None:
        record.extend(stroke)


def _reproject_corridors(
    dem: np.ndarray,
    strokes: list[list],
) -> None:
    """Sculpt all ramp corridors via segment-projected bench interpolation.

    Every pixel within the corridor half-width adopts the elevation of its
    closest point on the closest stroke segment, weighted by a smooth profile.
    """
    n = dem.shape[0]
    hw_px = _RAMP_HALF_WIDTH_PX
    w = int(math.ceil(hw_px)) + 1

    best_d2 = np.full((n, n), np.inf)
    best_z = np.zeros((n, n))

    for stroke in strokes:
        arr = np.asarray(stroke, dtype=np.float64)
        zs = arr[:, 2]
        ax, ay = arr[:-1, 0], arr[:-1, 1]
        bx, by = arr[1:, 0], arr[1:, 1]
        z0s, z1s = zs[:-1], zs[1:]

        for k in range(len(ax)):
            x0, y0, x1, y1 = ax[k], ay[k], bx[k], by[k]
            dx, dy = x1 - x0, y1 - y0
            len2 = dx * dx + dy * dy
            if len2 < 1e-12:
                continue
            i0 = max(int(round(min(x0, x1))) - w - 1, 0)
            i1 = min(int(round(max(x0, x1))) + w + 2, n)
            j0 = max(int(round(min(y0, y1))) - w - 1, 0)
            j1 = min(int(round(max(y0, y1))) + w + 2, n)
            if i0 >= i1 or j0 >= j1:
                continue

            ii = np.arange(i0, i1, dtype=np.float64)[None, :]
            jj = np.arange(j0, j1, dtype=np.float64)[:, None]
            t = np.clip(((ii - x0) * dx + (jj - y0) * dy) / len2, 0.0, 1.0)
            px_ = x0 + t * dx
            py_ = y0 + t * dy
            d2 = (ii - px_) ** 2 + (jj - py_) ** 2
            z_cand = z0s[k] + t * (z1s[k] - z0s[k])

            sub_best = best_d2[j0:j1, i0:i1]
            sub_z = best_z[j0:j1, i0:i1]
            closer = d2 < sub_best
            sub_best[closer] = d2[closer]
            sub_z[closer] = z_cand[closer]
            best_d2[j0:j1, i0:i1] = sub_best
            best_z[j0:j1, i0:i1] = sub_z

    corridor = np.isfinite(best_d2) & (best_d2 <= hw_px * hw_px)
    d = np.sqrt(best_d2)
    core_px = _RAMP_CORE_FRAC * hw_px
    prof = np.clip((hw_px - d) / max(hw_px - core_px, 1e-3), 0.0, 1.0)
    prof = prof * prof * (3.0 - 2.0 * prof)
    dem[corridor] = (
        dem[corridor] * (1.0 - prof[corridor]) + best_z[corridor] * prof[corridor]
    )


def _verify_traverse_corridors(dem: np.ndarray, strokes: list[list]) -> None:
    """Verify that engineered ramps are traversable under the 10 deg limit."""
    from scipy import ndimage
    from app.core.hazards import compute_slope_degrees

    ps = config.PIXEL_SIZE_M
    slope = compute_slope_degrees(dem, ps)

    for idx, stroke in enumerate(strokes):
        hits = 0
        total = 0
        for k in range(0, len(stroke), 10):
            ni, nj, _z = stroke[k]
            i, j = int(round(ni)), int(round(nj))
            if 0 <= i < dem.shape[0] and 0 <= j < dem.shape[1]:
                total += 1
                if slope[j, i] < 9.9:
                    hits += 1
        ratio = hits / max(total, 1)
        if ratio < 0.95:
            raise RuntimeError(
                f"Ramp {idx} corridor grade verification failed: only {ratio * 100:.1f}% traversable"
            )

    passable = slope < config.DEFAULT_MAX_SLOPE_DEG
    labels, _ = ndimage.label(passable, structure=ndimage.generate_binary_structure(2, 2))
    floor_lab = labels[250, 250]
    for idx, stroke in enumerate(strokes):
        st_i, st_j = int(round(stroke[0][0])), int(round(stroke[0][1]))
        en_i, en_j = int(round(stroke[-1][0])), int(round(stroke[-1][1]))
        st_lab = labels[st_j, st_i]
        en_lab = labels[en_j, en_i]
        if st_lab != floor_lab or en_lab != floor_lab:
            raise RuntimeError(
                f"Ramp {idx} does not connect outer plain to crater floor under {config.DEFAULT_MAX_SLOPE_DEG} deg"
            )


def _generate_dem(path) -> np.ndarray:
    from scipy.ndimage import gaussian_filter

    rng = np.random.default_rng(_SEED)
    elev, _r = _crater_profile()
    dem = elev + _base_noise(config.GRID_SIZE, rng)
    dem = gaussian_filter(dem, sigma=1.1)

    # Two opposing spiral ramps from NE (35 deg) and SW (215 deg)
    ramp_a: list = []
    ramp_b: list = []
    _carve_spiral_ramp(dem, math.radians(35.0), direction=1.0, record=ramp_a)
    _carve_spiral_ramp(dem, math.radians(215.0), direction=1.0, record=ramp_b)

    _reproject_corridors(dem, [ramp_a, ramp_b])
    _verify_traverse_corridors(dem, [ramp_a, ramp_b])

    profile = {
        "driver": "GTiff",
        "height": config.GRID_SIZE,
        "width": config.GRID_SIZE,
        "count": 1,
        "dtype": "float32",
        "crs": config.PROJECTED_CRS,
        "transform": from_origin(0.0, config.MAP_EXTENT_M, config.PIXEL_SIZE_M, config.PIXEL_SIZE_M),
        "nodata": None,
        "compress": "deflate",
    }
    with rasterio.open(path, "w", **profile) as dst:
        dst.write(dem.astype(np.float32), 1)
        dst.descriptions = ("lunar_elevation_m",)
    return dem


# --------------------------------------------------------------------------- #
# DFSAR Stokes synthesis                                                       #
# --------------------------------------------------------------------------- #
def _ice_density_field(r_grid: np.ndarray) -> np.ndarray:
    """Smooth 0..1 field marking water-ice patches on the crater floor."""
    n = r_grid.shape[0]
    ps = config.PIXEL_SIZE_M
    idx = (np.arange(n, dtype=np.float64)) * ps + ps / 2.0
    x, y = np.meshgrid(idx, idx)
    cx, cy = config.CRATER_CENTER_XY
    dens = np.zeros_like(x)
    for bi, bj, sigma_px, amp in _ICE_BLOBS:
        bx = bi * ps + ps / 2.0
        by = bj * ps + ps / 2.0
        sigma_m = sigma_px * ps
        dens += amp * np.exp(-(((x - bx) ** 2 + (y - by) ** 2) / (2.0 * sigma_m**2)))
    return dens


def _generate_stokes(path, dem: np.ndarray) -> None:
    from app.core.hazards import compute_slope_degrees

    rng = np.random.default_rng(_SEED + 1)
    slope = compute_slope_degrees(dem, config.PIXEL_SIZE_M)
    idx = (np.arange(config.GRID_SIZE, dtype=np.float64)) * config.PIXEL_SIZE_M + config.PIXEL_SIZE_M / 2.0
    xx, yy = np.meshgrid(idx, idx)
    cx, cy = config.CRATER_CENTER_XY
    r = np.hypot(xx - cx, yy - cy)

    # Roughness: steep walls + fresh ejecta ring around the rim.
    rough = np.clip((slope - 16.0) / 26.0, 0.0, 1.0)
    rough += 0.65 * np.exp(-(((r - _R_RIM) / 95.0) ** 2))
    rough = np.clip(rough, 0.0, 1.0)

    ice = _ice_density_field(r)
    ice = np.clip(ice, 0.0, 1.0)
    ice *= (r < _R_FLOOR + 60.0).astype(np.float64)  # constrain to the floor basin

    speckle = rng.normal(0.0, 0.010, size=rough.shape)

    s0 = 0.24 + 0.13 * rough + 0.055 * ice + 0.02 * np.sin(xx / 90.0) * np.cos(yy / 70.0) + speckle
    s0 = np.clip(s0, 0.06, 1.4)

    s3_pos = s0 * (0.082 + 0.055 * rough)     # bare regolith: positive S3, CPR < 1
    s3_neg = -0.098 * s0                      # icy volume scatter: negative S3, CPR > 1
    w_ice = np.clip((ice - 0.28) / 0.30, 0.0, 1.0)
    s3 = s3_pos * (1.0 - w_ice) + s3_neg * w_ice + rng.normal(0.0, 0.004, size=s0.shape)
    s3 = np.where(w_ice > 0.45, np.minimum(s3, -0.040 * s0), np.maximum(s3, 0.032 * s0))

    depol = (1.0 - 0.75 * w_ice)              # ice suppresses deterministic polarisation
    s1 = s0 * (0.020 + 0.050 * rough) * depol + rng.normal(0.0, 0.0035, size=s0.shape)
    s2 = s0 * (0.011 + 0.035 * rough) * depol + rng.normal(0.0, 0.0030, size=s0.shape)
    # Keep the DOP ceiling honest inside the ice patches.
    cap = 0.115
    mag = np.sqrt(s1**2 + s2**2 + s3**2)
    scale = np.where(mag > cap * s0, (cap * s0) / np.maximum(mag, 1e-9), 1.0)
    s1 *= scale
    s2 *= scale
    s3 *= scale

    profile = {
        "driver": "GTiff",
        "height": config.GRID_SIZE,
        "width": config.GRID_SIZE,
        "count": 4,
        "dtype": "float32",
        "crs": config.PROJECTED_CRS,
        "transform": from_origin(0.0, config.MAP_EXTENT_M, config.PIXEL_SIZE_M, config.PIXEL_SIZE_M),
        "nodata": None,
        "compress": "deflate",
    }
    band_names = ("stokes_s0", "stokes_s1", "stokes_s2", "stokes_s3")
    with rasterio.open(path, "w", **profile) as dst:
        dst.write(np.stack([s0, s1, s2, s3]).astype(np.float32))
        dst.descriptions = band_names


# --------------------------------------------------------------------------- #
# OHRC optical synthesis                                                       #
# --------------------------------------------------------------------------- #
def _generate_ohrc(path, dem: np.ndarray) -> None:
    from app.core.solar_model import compute_normals
    from app.core.solar_model import sun_vector_enu

    rng = np.random.default_rng(_SEED + 2)
    normals = compute_normals(dem, config.PIXEL_SIZE_M)
    sun = sun_vector_enu()
    # Grazing illumination -> classic long-shadowed PSR look.
    shade = np.clip(normals[..., 0] * sun[0] + normals[..., 1] * sun[1] + normals[..., 2] * sun[2], 0.0, 1.0)

    img = 0.10 + 0.85 * shade**1.35
    img += rng.normal(0.0, 0.012, size=img.shape)

    # Boulder speckle concentrated on steep slopes and the ejecta ring.
    slope_proxy = np.clip((1.0 - normals[..., 2]) * 9.0, 0.0, 1.0)
    boulders = (rng.random(img.shape) > 0.9965).astype(np.float64)
    img += boulders * (0.55 + 0.45 * slope_proxy)

    img = np.clip(img, 0.0, 1.0)
    arr = (img * 255.0).astype(np.uint8)

    profile = {
        "driver": "GTiff",
        "height": config.GRID_SIZE,
        "width": config.GRID_SIZE,
        "count": 1,
        "dtype": "uint8",
        "crs": config.PROJECTED_CRS,
        "transform": from_origin(0.0, config.MAP_EXTENT_M, config.PIXEL_SIZE_M, config.PIXEL_SIZE_M),
        "nodata": None,
        "compress": "deflate",
        "photometric": "MINISBLACK",
    }
    with rasterio.open(path, "w", **profile) as dst:
        dst.write(arr, 1)
        dst.descriptions = ("ohrc_visible",)


if __name__ == "__main__":  # pragma: no cover - manual regeneration hook
    created = ensure_dataset(force=True)
    print(f"[generate_mock_data] dataset regenerated: {created}")
