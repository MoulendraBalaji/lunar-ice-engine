"""Thread-safe shared analysis context and LRU caching (fixes S-15, B-05, B-06).

Ensures terrain, polarimetry, illumination, landing zones, and path planning
all consume identical parameters and cached derived products per ``(site, params)``.
"""

from __future__ import annotations

import threading
from collections import OrderedDict
from typing import Any

import numpy as np
from scipy import ndimage

from app import config
from app.core import hazards as hazards_core
from app.core import polarimetry as pol_core
from app.core import solar_model
from app.core.scene import Scene


class _LRUCache:
    def __init__(self, maxsize: int = 16) -> None:
        self._maxsize = maxsize
        self._lock = threading.Lock()
        self._data: OrderedDict[tuple, Any] = OrderedDict()

    def get(self, key: tuple) -> Any:
        with self._lock:
            val = self._data.get(key)
            if val is not None:
                self._data.move_to_end(key)
            return val

    def set(self, key: tuple, value: Any) -> None:
        with self._lock:
            self._data[key] = value
            self._data.move_to_end(key)
            while len(self._data) > self._maxsize:
                self._data.popitem(last=False)

    def clear(self) -> None:
        with self._lock:
            self._data.clear()


_horizon_cache = _LRUCache(maxsize=4)
_ephem_cache = _LRUCache(maxsize=4)
_time_illum_cache = _LRUCache(maxsize=4)
_ice_cache = _LRUCache(maxsize=16)

_horizon_compute_lock = threading.Lock()
_ephem_compute_lock = threading.Lock()
_time_illum_compute_lock = threading.Lock()
_ice_compute_lock = threading.Lock()


def clear_analysis_caches() -> None:
    _horizon_cache.clear()
    _ephem_cache.clear()
    _time_illum_cache.clear()
    _ice_cache.clear()


def get_horizon_bank(scene: Scene) -> np.ndarray:
    """Compute or return cached uint8 near+far horizon bank for ``scene``."""
    key = (scene.site_id, scene.data_provenance, scene.shape)
    cached = _horizon_cache.get(key)
    if cached is not None:
        return cached
    with _horizon_compute_lock:
        cached = _horizon_cache.get(key)
        if cached is not None:
            return cached
        return _load_or_build_horizon_bank(scene, key)


def _load_or_build_horizon_bank(scene: Scene, key: tuple) -> np.ndarray:

    disk_path = config.REAL_DIR / scene.site_id / f"{scene.site_id}_horizon_bank_v2.npy"
    if scene.dem_provenance == "measured" and disk_path.exists():
        bank = np.load(disk_path, mmap_mode=None)
        if bank.shape[1:] == scene.shape:
            _horizon_cache.set(key, bank)
            return bank

    near_disk_path = config.REAL_DIR / scene.site_id / f"{scene.site_id}_horizon_bank.npy"
    near_bank: np.ndarray | None = None
    if scene.dem_provenance == "measured" and near_disk_path.exists():
        cand = np.load(near_disk_path, mmap_mode=None)
        if cand.shape[1:] == scene.shape:
            near_bank = cand

    if near_bank is None:
        near_bank = solar_model.build_horizon_bank(
            scene.dem_full,
            scene.shape,
            margin_px=scene.margin_px,
            pixel_size_m=scene.pixel_size_m,
            az_step_deg=2.0,
            max_range_m=2000.0,
            step_m=max(scene.pixel_size_m, 10.0),
        )
        if scene.dem_provenance == "measured":
            try:
                near_disk_path.parent.mkdir(parents=True, exist_ok=True)
                np.save(near_disk_path, near_bank)
            except OSError:
                pass

    if scene.dem_provenance == "measured":
        far_coarse = solar_model.compute_far_field_horizon_coarse(
            scene.dem,
            scene.bounds_m,
            az_step_deg=2.0,
            min_range_m=1800.0,
            max_range_m=200_000.0,
        )
        bank = solar_model.merge_near_and_far_bank(near_bank, far_coarse)
        try:
            disk_path.parent.mkdir(parents=True, exist_ok=True)
            np.save(disk_path, bank)
        except OSError:
            pass
    else:
        bank = near_bank
    _horizon_cache.set(key, bank)
    return bank


def get_site_ephemeris(scene: Scene) -> dict[str, Any]:
    key = (scene.site_id,)
    cached = _ephem_cache.get(key)
    if cached is not None:
        return cached
    with _ephem_compute_lock:
        cached = _ephem_cache.get(key)
        if cached is not None:
            return cached
        return _load_or_build_ephemeris(scene, key)


def _load_or_build_ephemeris(scene: Scene, key: tuple) -> dict[str, Any]:

    disk_path = config.DATA_DIR / f"ephemeris_{scene.site_id}_2026_2030.npz"
    if disk_path.exists():
        npz = np.load(disk_path, allow_pickle=False)
        series = {
            "epochs_unix": npz["epochs_unix"],
            "sun_az_deg": npz["sun_az_deg"],
            "sun_el_deg": npz["sun_el_deg"],
            "earth_az_deg": npz["earth_az_deg"],
            "earth_el_deg": npz["earth_el_deg"],
            "step_hours": float(npz["step_hours"]),
            "source": str(npz["source"]),
        }
        _ephem_cache.set(key, series)
        return series

    series = solar_model.build_ephemeris_series(
        scene.site_lat_deg, scene.site_lon_deg, start_year=2026, end_year=2030, step_hours=6.0
    )
    try:
        disk_path.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(
            disk_path,
            epochs_unix=series["epochs_unix"],
            sun_az_deg=series["sun_az_deg"],
            sun_el_deg=series["sun_el_deg"],
            earth_az_deg=series["earth_az_deg"],
            earth_el_deg=series["earth_el_deg"],
            step_hours=np.array(series["step_hours"]),
            source=np.array(series["source"]),
        )
    except OSError:
        pass
    _ephem_cache.set(key, series)
    return series


def get_time_resolved_illumination(scene: Scene) -> dict[str, np.ndarray]:
    key = (scene.site_id, scene.data_provenance, scene.shape)
    cached = _time_illum_cache.get(key)
    if cached is not None:
        return cached
    with _time_illum_compute_lock:
        cached = _time_illum_cache.get(key)
        if cached is not None:
            return cached
        return _compute_time_resolved_illumination(scene, key)


def _compute_time_resolved_illumination(scene: Scene, key: tuple) -> dict[str, np.ndarray]:

    bank = get_horizon_bank(scene)
    ephem = get_site_ephemeris(scene)
    # Sample 1 full year at 12h cadence (~730 epochs) for fast startup & full seasonal cycle
    step = max(1, int(round(12.0 / ephem["step_hours"])))
    n_yr = min(len(ephem["sun_az_deg"]), int(365.25 * 24.0 / ephem["step_hours"]))
    illum_frac, longest_dark_h = solar_model.time_resolved_illumination(
        bank,
        ephem["sun_az_deg"][:n_yr:step],
        ephem["sun_el_deg"][:n_yr:step],
        step_hours=ephem["step_hours"] * step,
        grid_az_offset_deg=solar_model.scene_grid_az_offset_deg(scene),
    )
    roughness = hazards_core.compute_roughness_rms(scene.dem, scene.pixel_size_m)
    neg_obs = hazards_core.detect_negative_obstacles(scene.dem, scene.pixel_size_m)

    # Signed distance to PSR boundary (illum_frac == 0)
    psr_mask = illum_frac <= 0.005
    if psr_mask.any() and (~psr_mask).any():
        dist_in = ndimage.distance_transform_edt(psr_mask, sampling=(scene.pixel_size_m, scene.pixel_size_m))
        dist_out = ndimage.distance_transform_edt(~psr_mask, sampling=(scene.pixel_size_m, scene.pixel_size_m))
        dist_to_psr = np.where(psr_mask, dist_in, -dist_out).astype(np.float32)
    else:
        dist_to_psr = np.where(psr_mask, 500.0, -500.0).astype(np.float32)

    out = {
        "illum_fraction": illum_frac,
        "longest_dark_hours": longest_dark_h,
        "roughness_m": roughness,
        "negative_obstacles": neg_obs,
        "dist_to_psr_edge_m": dist_to_psr,
    }
    _time_illum_cache.set(key, out)
    return out


def get_ice_analysis(
    scene: Scene,
    cpr_threshold: float = config.DEFAULT_CPR_THRESHOLD,
    dop_threshold: float = config.DEFAULT_DOP_THRESHOLD,
    prob_threshold: float = 0.45,
) -> dict[str, Any]:
    key = (
        scene.site_id,
        scene.data_provenance,
        round(float(cpr_threshold), 3),
        round(float(dop_threshold), 3),
        round(float(prob_threshold), 3),
    )
    cached = _ice_cache.get(key)
    if cached is not None:
        return cached

    with _ice_compute_lock:
        cached = _ice_cache.get(key)
        if cached is not None:
            return cached
        return _compute_ice_analysis(scene, cpr_threshold, dop_threshold, prob_threshold, key)


def _compute_ice_analysis(
    scene: Scene,
    cpr_threshold: float,
    dop_threshold: float,
    prob_threshold: float,
    key: tuple,
) -> dict[str, Any]:
    bank = get_horizon_bank(scene)
    tr = get_time_resolved_illumination(scene)
    # Reduce along axis=0 BEFORE float32 conversion (4 MiB vs 2,061 MiB temporary)
    max_horizon = np.max(bank, axis=0).astype(np.float32) * 0.2 - 10.0

    ml = pol_core.infer_ice_probability(
        slope_deg=scene.slope,
        roughness_m=tr["roughness_m"],
        horizon_deg=max_horizon,
        illum_frac=tr["illum_fraction"],
        dist_to_psr_edge_m=tr["dist_to_psr_edge_m"],
        stokes=scene.stokes,
        cpr_threshold=cpr_threshold,
        dop_threshold=dop_threshold,
    )

    prob = ml["probability"]
    cpr: np.ndarray | None = None
    dop: np.ndarray | None = None
    invalid_stokes = 0
    if scene.stokes is not None:
        inv = pol_core.validate_stokes_invariants(scene.stokes)
        cpr = inv["cpr"]
        dop = inv["dop"]
        invalid_stokes = inv["invalid_pixels"]
        # Candidate mask combines calibrated ML probability and slider sensitivity
        eff_thresh = float(np.clip(prob_threshold + 0.15 * (cpr_threshold - 1.0) - 0.5 * (dop_threshold - 0.13), 0.15, 0.85))
        candidate_mask = (prob >= eff_thresh) & inv["valid_mask"]
    else:
        # Without SAR, surface cold-trap candidates come from LOLA+SPICE PSR prior
        candidate_mask = prob >= max(0.30, prob_threshold - 0.15)
        # Fallback if a site has high-illumination or shallow basins: pick deepest PSR floor
        if not candidate_mask.any() and (tr["illum_fraction"] <= 0.01).any():
            psr_floor = (tr["illum_fraction"] <= 0.01) & (scene.slope < 15.0)
            if psr_floor.any():
                z_thresh = float(np.percentile(scene.dem[psr_floor], 15))
                candidate_mask = psr_floor & (scene.dem <= z_thresh)

    targets, features = pol_core.cluster_targets(
        candidate_mask=candidate_mask,
        probability=prob,
        wt_pct_p10=ml["wt_pct_p10"],
        wt_pct_p50=ml["wt_pct_p50"],
        wt_pct_p90=ml["wt_pct_p90"],
        thickness_m=ml["thickness_p50_m"],
        top_depth_m=ml["top_depth_p50_m"],
        transform=scene.transform,
        pixel_size_m=scene.pixel_size_m,
        crs_wkt=scene.crs_wkt,
        cpr=cpr,
        dop=dop,
    )

    out = {
        "probability": prob,
        "candidate_mask": candidate_mask,
        "cpr": cpr,
        "dop": dop,
        "invalid_stokes_pixels": invalid_stokes,
        "targets": targets,
        "features": features,
        "inference_mode": ml["inference_mode"],
        "wt_pct_p10": ml["wt_pct_p10"],
        "wt_pct_p50": ml["wt_pct_p50"],
        "wt_pct_p90": ml["wt_pct_p90"],
        "thickness_p50_m": ml["thickness_p50_m"],
    }
    _ice_cache.set(key, out)
    return out
