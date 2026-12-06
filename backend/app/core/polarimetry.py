"""Polarimetric subsurface-ice inference, Stokes invariant validation, and
unified Monte Carlo wt%-based mass estimation.

Fixes audit items S-06 (Stokes bound validator), S-07 (calibrated ML +
candidate wording), S-08 (wt% * bulk_density mass with P10/P50/P90, no 917
shortcut), S-09 (unified depth profile), and B-03 (vectorised regionprops).
"""

from __future__ import annotations

from functools import lru_cache
from typing import Any

import joblib
import numpy as np
from scipy import ndimage

from app import config
from app.core.crs import project_to_lonlat


def compute_cpr(s0: np.ndarray, s3: np.ndarray) -> np.ndarray:
    """Circular polarisation ratio ``(S0 - S3) / (S0 + S3)`` with zero guard."""
    denom = s0.astype(np.float64) + s3.astype(np.float64)
    safe = np.where(np.abs(denom) < 1e-9, np.nan, denom)
    return np.nan_to_num((s0 - s3) / safe, nan=0.0).astype(np.float32)


def compute_dop(s0: np.ndarray, s1: np.ndarray, s2: np.ndarray, s3: np.ndarray) -> np.ndarray:
    """Degree of polarisation ``sqrt(S1^2 + S2^2 + S3^2) / S0``."""
    safe = np.where(np.abs(s0) < 1e-9, np.nan, s0.astype(np.float64))
    dop = np.sqrt(
        s1.astype(np.float64) ** 2 + s2.astype(np.float64) ** 2 + s3.astype(np.float64) ** 2
    ) / safe
    return np.clip(np.nan_to_num(dop, nan=0.0), 0.0, 1.0).astype(np.float32)


def validate_stokes_invariants(
    stokes: np.ndarray,
    min_s0: float = 1e-6,
    tol: float = 1e-4,
) -> dict[str, Any]:
    """Validate physical Stokes bounds on a ``(4, H, W)`` cube.

    Enforces:
        1. ``S0 > min_s0``
        2. ``DoP in [0, 1]``
        3. ``|S3| <= DoP * S0``  <=>  ``CPR <= (1 + DoP) / (1 - DoP)``
    """
    s0, s1, s2, s3 = (stokes[i].astype(np.float64) for i in range(4))
    cpr = compute_cpr(s0, s3)
    safe_s0 = np.where(np.abs(s0) < 1e-9, np.nan, s0)
    dop_raw = np.sqrt(s1**2 + s2**2 + s3**2) / safe_s0
    dop = np.clip(np.nan_to_num(dop_raw, nan=0.0), 0.0, 1.0).astype(np.float32)
    max_cpr_bound = (1.0 + np.minimum(dop, 0.9999)) / np.maximum(1.0 - np.minimum(dop, 0.9999), 1e-4)

    valid = (
        np.isfinite(s0)
        & np.isfinite(dop_raw)
        & (s0 > min_s0)
        & (dop_raw >= 0.0)
        & (dop_raw <= 1.0 + tol)
        & (np.abs(s3) <= dop_raw * s0 + tol * np.maximum(s0, 1.0))
        & (cpr <= max_cpr_bound + tol)
    )
    return {
        "valid_mask": valid,
        "invalid_pixels": int((~valid).sum()),
        "total_pixels": int(valid.size),
        "cpr": cpr,
        "dop": dop,
    }


def detect_ice_mask(
    cpr: np.ndarray,
    dop: np.ndarray,
    cpr_threshold: float = config.DEFAULT_CPR_THRESHOLD,
    dop_threshold: float = config.DEFAULT_DOP_THRESHOLD,
    min_s0: float = 0.05,
    s0: np.ndarray | None = None,
    valid_mask: np.ndarray | None = None,
) -> np.ndarray:
    """Legacy candidate flag ``CPR > tau & DoP < tau`` gated by Stokes validity."""
    mask = (cpr > float(cpr_threshold)) & (dop < float(dop_threshold))
    if s0 is not None:
        mask &= s0 > float(min_s0)
    if valid_mask is not None:
        mask &= valid_mask
    return mask


@lru_cache(maxsize=1)
def _load_ml_bundle() -> dict[str, Any] | None:
    path = config.MODELS_DIR / "ice_pipeline_v1.joblib"
    if not path.exists():
        return None
    return joblib.load(path)


def infer_ice_probability(
    slope_deg: np.ndarray,
    roughness_m: np.ndarray,
    horizon_deg: np.ndarray,
    illum_frac: np.ndarray,
    dist_to_psr_edge_m: np.ndarray,
    stokes: np.ndarray | None = None,
    cpr_threshold: float = config.DEFAULT_CPR_THRESHOLD,
    dop_threshold: float = config.DEFAULT_DOP_THRESHOLD,
    stride: int = 2,
) -> dict[str, Any]:
    """Run calibrated ML inference (or LOLA/SPICE cold-trap prior when SAR is absent).

    Computes on stride-downsampled grid when ``H*W > 400_000`` and bilinearly
    interpolates back to full grid to keep latency well under 300 ms per AOI.
    """
    h, w = slope_deg.shape
    bundle = _load_ml_bundle()

    # Downsample factor for fast <300ms inference on 1M+ px AOIs
    s = stride if (h * w) > 350_000 else 1
    sl_s = slope_deg[::s, ::s]
    rg_s = roughness_m[::s, ::s]
    hz_s = horizon_deg[::s, ::s]
    il_s = illum_frac[::s, ::s]
    dp_s = dist_to_psr_edge_m[::s, ::s]

    prob_sub: np.ndarray
    wt_p10_sub: np.ndarray
    wt_p50_sub: np.ndarray
    wt_p90_sub: np.ndarray
    thick_p50_sub: np.ndarray
    top_p50_sub: np.ndarray
    mode: str

    if stokes is not None and bundle is not None and "clf_s_band_context" in bundle:
        inv = validate_stokes_invariants(stokes)
        cpr = inv["cpr"]
        dop = inv["dop"]
        s0 = stokes[0]
        cpr_s = cpr[::s, ::s]
        dop_s = dop[::s, ::s]
        s0_s = s0[::s, ::s]
        sig0_db = 10.0 * np.log10(np.maximum(s0_s, 1e-6))
        snr_db = sig0_db + 27.0  # nominal NESZ ~ -27 dB
        inc = np.clip(25.0 + 0.5 * sl_s, 5.0, 70.0)
        rock_proxy = np.clip(0.015 + 0.004 * sl_s + 0.1 * rg_s, 0.0, 0.4)
        # Approximate surface temperatures from illum_frac when Diviner unavailable
        tmax_est = np.where(il_s == 0.0, 65.0 + 1.5 * sl_s, 180.0 + 95.0 * il_s)
        tmean_est = tmax_est * 0.62
        cold_trap = ((tmax_est < 110.0) & (il_s == 0.0)).astype(np.float32)

        # Interior/exterior CPR ratio
        ext_mask = il_s > 0.05
        ext_cpr = float(np.median(cpr_s[ext_mask])) if ext_mask.any() else 0.45
        cpr_ratio = np.where(il_s == 0.0, cpr_s / max(ext_cpr, 0.15), np.nan)

        feat_map = {
            "S_cpr": cpr_s.ravel(),
            "S_dop": dop_s.ravel(),
            "S_s0": s0_s.ravel(),
            "sigma0_S_dB": sig0_db.ravel(),
            "snr_S_dB": snr_db.ravel(),
            "incidence_deg": inc.ravel(),
            "slope5m_deg": sl_s.ravel(),
            "rough_rms_5m_m": rg_s.ravel(),
            "rock_frac": rock_proxy.ravel(),
            "horizon_elev_deg": hz_s.ravel(),
            "illum_frac": il_s.ravel(),
            "tmax_K": tmax_est.ravel(),
            "tmean_K": tmean_est.ravel(),
            "cold_trap": cold_trap.ravel(),
            "dist_to_psr_edge_m": dp_s.ravel(),
            "cpr_in_out_ratio": cpr_ratio.ravel(),
        }
        m_info = bundle["clf_s_band_context"]
        X = np.column_stack([feat_map[f] for f in m_info["features"]]).astype(np.float32)
        raw_p = m_info["clf"].predict_proba(X)[:, 1]
        prob_sub = m_info["iso"].predict(raw_p).reshape(sl_s.shape).astype(np.float32)
        # Enforce physical gate: invalid Stokes pixels get 0 probability
        valid_sub = inv["valid_mask"][::s, ::s]
        prob_sub = np.where(valid_sub, prob_sub, 0.0).astype(np.float32)

        regs = bundle["regressors"]
        X_reg = np.column_stack([feat_map[f] for f in regs["features"]]).astype(np.float32)
        wt_m = regs["ice_wt_pct"]
        wt_p10_sub = np.maximum(0.0, wt_m["p10"].predict(X_reg) - wt_m["conformal_margin"]).reshape(sl_s.shape)
        wt_p50_sub = np.maximum(0.1, wt_m["p50"].predict(X_reg)).reshape(sl_s.shape)
        wt_p90_sub = np.maximum(wt_p50_sub, wt_m["p90"].predict(X_reg) + wt_m["conformal_margin"]).reshape(sl_s.shape)

        th_m = regs["ice_thickness_m"]
        thick_p50_sub = np.clip(th_m["p50"].predict(X_reg), 0.1, config.ICE_MAX_DEPTH_M).reshape(sl_s.shape)
        tp_m = regs["ice_top_depth_m"]
        top_p50_sub = np.clip(tp_m["p50"].predict(X_reg), 0.0, 3.0).reshape(sl_s.shape)
        mode = "calibrated_ml_s_band_context"
    else:
        # Real LOLA DEM + SPICE ephemeris without local SAR Stokes cube:
        # Use topo_prior_only calibrated model (explicitly flagged no_sar).
        if bundle is not None and "clf_topo_prior_only" in bundle:
            m_info = bundle["clf_topo_prior_only"]
            feat_map_t = {
                "slope5m_deg": sl_s.ravel(),
                "rough_rms_5m_m": rg_s.ravel(),
                "horizon_elev_deg": hz_s.ravel(),
                "illum_frac": il_s.ravel(),
                "dist_to_psr_edge_m": dp_s.ravel(),
            }
            X_t = np.column_stack([feat_map_t[f] for f in m_info["features"]]).astype(np.float32)
            raw_p = m_info["clf"].predict_proba(X_t)[:, 1]
            prob_sub = m_info["iso"].predict(raw_p).reshape(sl_s.shape).astype(np.float32)
            # Zero outside PSR / high-slope walls
            prob_sub = np.where((il_s <= 0.005) & (sl_s < 22.0), prob_sub, 0.0).astype(np.float32)
        else:
            prob_sub = np.where((il_s == 0.0) & (sl_s < 15.0) & (dp_s > 0.0), 0.45, 0.0).astype(np.float32)

        # LCROSS Cabeus baseline distribution when no radar thickness inversion is available
        wt_p10_sub = np.full(sl_s.shape, max(0.5, config.LCROSS_WT_PCT_MEAN - 1.28 * config.LCROSS_WT_PCT_STD), dtype=np.float32)
        wt_p50_sub = np.full(sl_s.shape, config.LCROSS_WT_PCT_MEAN, dtype=np.float32)
        wt_p90_sub = np.full(sl_s.shape, config.LCROSS_WT_PCT_MEAN + 1.28 * config.LCROSS_WT_PCT_STD, dtype=np.float32)
        thick_p50_sub = np.full(sl_s.shape, 1.4, dtype=np.float32)
        top_p50_sub = np.full(sl_s.shape, 0.3, dtype=np.float32)
        mode = "lola_spice_cold_trap_prior_no_sar"

    if s > 1:
        zoom_factor = (h / sl_s.shape[0], w / sl_s.shape[1])
        prob = np.clip(ndimage.zoom(prob_sub, zoom_factor, order=1), 0.0, 1.0).astype(np.float32)
        wt_p10 = ndimage.zoom(wt_p10_sub, zoom_factor, order=1).astype(np.float32)
        wt_p50 = ndimage.zoom(wt_p50_sub, zoom_factor, order=1).astype(np.float32)
        wt_p90 = ndimage.zoom(wt_p90_sub, zoom_factor, order=1).astype(np.float32)
        thick_p50 = ndimage.zoom(thick_p50_sub, zoom_factor, order=1).astype(np.float32)
        top_p50 = ndimage.zoom(top_p50_sub, zoom_factor, order=1).astype(np.float32)
    else:
        prob, wt_p10, wt_p50, wt_p90, thick_p50, top_p50 = (
            prob_sub,
            wt_p10_sub,
            wt_p50_sub,
            wt_p90_sub,
            thick_p50_sub,
            top_p50_sub,
        )

    return {
        "probability": prob,
        "wt_pct_p10": wt_p10,
        "wt_pct_p50": wt_p50,
        "wt_pct_p90": wt_p90,
        "thickness_p50_m": thick_p50,
        "top_depth_p50_m": top_p50,
        "inference_mode": mode,
    }


def monte_carlo_ice_mass(
    area_m2: float,
    thickness_m: float,
    wt_pct_p10: float,
    wt_pct_p50: float,
    wt_pct_p90: float,
    n_samples: int = 1000,
    seed: int = 42,
) -> dict[str, float]:
    """Monte Carlo mass estimation ``M = A * h * rho_bulk * (w_ice / 100)``.

    Never uses the 917 kg/m^3 crystalline ice shortcut (audit S-08).
    Models regolith bulk density ``rho_bulk ~ N(1500, 90)`` kg/m^3 and
    uncertainty in wt% and layer thickness.
    """
    rng = np.random.default_rng(seed)
    rho = np.clip(
        rng.normal(config.REGOLITH_BULK_DENSITY_KG_M3, config.REGOLITH_BULK_DENSITY_STD_KG_M3, n_samples),
        1100.0,
        1900.0,
    )
    sigma_wt = max((wt_pct_p90 - wt_pct_p10) / 2.563, 0.5)
    wt = np.clip(rng.normal(wt_pct_p50, sigma_wt, n_samples), 0.1, 35.0)
    h = np.clip(rng.normal(thickness_m, max(0.25 * thickness_m, 0.15), n_samples), 0.05, config.ICE_MAX_DEPTH_M)
    mass = float(area_m2) * h * rho * (wt / 100.0)
    return {
        "mass_p10_kg": round(float(np.percentile(mass, 10)), 1),
        "mass_p50_kg": round(float(np.percentile(mass, 50)), 1),
        "mass_p90_kg": round(float(np.percentile(mass, 90)), 1),
    }


def unified_depth_profile(
    thickness_m: float,
    wt_pct_p50: float,
    top_depth_m: float = 0.0,
    rho_bulk_kg_m3: float = config.REGOLITH_BULK_DENSITY_KG_M3,
) -> list[dict[str, Any]]:
    """5 x 1 m depth bins whose integral equals ``thickness * rho_bulk * wt/100``."""
    z0 = max(0.0, float(top_depth_m))
    z1 = min(config.ICE_MAX_DEPTH_M, z0 + max(0.05, float(thickness_m)))
    total_mass_per_m2 = float(thickness_m) * float(rho_bulk_kg_m3) * (float(wt_pct_p50) / 100.0)

    weights = []
    for i in range(5):
        lo, hi = float(i), float(i + 1)
        overlap = max(0.0, min(hi, z1) - max(lo, z0))
        weights.append(overlap)
    w_sum = sum(weights) or 1.0

    bins = []
    for i, ov in enumerate(weights):
        frac = ov / w_sum
        bin_mass_kg_m2 = total_mass_per_m2 * frac
        bin_wt = (bin_mass_kg_m2 / rho_bulk_kg_m3) * 100.0
        bins.append(
            {
                "depth_range_m": f"{i}-{i+1}",
                "wt_pct": round(float(bin_wt), 3),
                "mass_kg_m2": round(float(bin_mass_kg_m2), 2),
            }
        )
    return bins


def cluster_targets(
    candidate_mask: np.ndarray,
    probability: np.ndarray,
    wt_pct_p10: np.ndarray,
    wt_pct_p50: np.ndarray,
    wt_pct_p90: np.ndarray,
    thickness_m: np.ndarray,
    top_depth_m: np.ndarray,
    transform,
    pixel_size_m: float = config.PIXEL_SIZE_M,
    crs_wkt: str | None = None,
    cpr: np.ndarray | None = None,
    dop: np.ndarray | None = None,
    max_targets: int = 12,
    min_area_m2: float = 1200.0,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Vectorised target clustering using ``find_objects`` + single ``shapes`` pass."""
    from rasterio import features as rfeatures
    from shapely.geometry import mapping, shape
    from shapely.ops import unary_union

    labels, n_labels = ndimage.label(candidate_mask)
    if n_labels == 0:
        return [], []

    slices = ndimage.find_objects(labels)
    px_area = pixel_size_m * pixel_size_m
    keep_ids: list[int] = []
    raw_stats: dict[int, dict[str, Any]] = {}

    for lab_idx, sl in enumerate(slices, start=1):
        if sl is None:
            continue
        sub = labels[sl] == lab_idx
        area_m2 = int(sub.sum()) * px_area
        if area_m2 < min_area_m2:
            continue
        keep_ids.append(lab_idx)
        mean_prob = float(probability[sl][sub].mean())
        mean_th = float(thickness_m[sl][sub].mean())
        mean_top = float(top_depth_m[sl][sub].mean())
        p10_w = float(wt_pct_p10[sl][sub].mean())
        p50_w = float(wt_pct_p50[sl][sub].mean())
        p90_w = float(wt_pct_p90[sl][sub].mean())
        mc = monte_carlo_ice_mass(area_m2, mean_th, p10_w, p50_w, p90_w, seed=42 + lab_idx)
        raw_stats[lab_idx] = {
            "area_m2": area_m2,
            "mean_prob": mean_prob,
            "mean_cpr": float(cpr[sl][sub].mean()) if cpr is not None else 0.0,
            "mean_dop": float(dop[sl][sub].mean()) if dop is not None else 0.0,
            "thickness_m": mean_th,
            "top_depth_m": mean_top,
            "wt_pct_p10": p10_w,
            "wt_pct_p50": p50_w,
            "wt_pct_p90": p90_w,
            **mc,
        }

    if not keep_ids:
        return [], []

    keep_mask = np.isin(labels, keep_ids)
    polys_by_label: dict[int, list] = {k: [] for k in keep_ids}
    for geom, val in rfeatures.shapes(labels.astype(np.int32), mask=keep_mask, transform=transform, connectivity=8):
        lab = int(val)
        if lab in polys_by_label:
            shp = shape(geom)
            if shp.area > 0:
                polys_by_label[lab].append(shp)

    records = []
    for lab in keep_ids:
        polys = polys_by_label[lab]
        if not polys:
            continue
        merged = polys[0] if len(polys) == 1 else unary_union(polys)
        centroid = merged.centroid
        st = raw_stats[lab]
        lonlat = project_to_lonlat(centroid.x, centroid.y, crs_wkt=crs_wkt)
        records.append(
            {
                **st,
                "x": float(centroid.x),
                "y": float(centroid.y),
                "lonlat": lonlat,
                "geometry_mapping": mapping(merged.simplify(4.0, preserve_topology=True)),
            }
        )

    records.sort(key=lambda r: r["mass_p50_kg"], reverse=True)
    records = records[:max_targets]

    targets: list[dict[str, Any]] = []
    features: list[dict[str, Any]] = []
    for idx, rec in enumerate(records):
        tid = idx + 1
        center_xy = {"x": round(rec["x"], 2), "y": round(rec["y"], 2)}
        profile = unified_depth_profile(rec["thickness_m"], rec["wt_pct_p50"], rec["top_depth_m"])
        props = {
            "id": tid,
            "label": "candidate_ice_bearing_regolith",
            "center": center_xy,
            "lonlat": rec["lonlat"],
            "area_m2": round(rec["area_m2"], 1),
            "probability": round(rec["mean_prob"], 4),
            "confidence": round(rec["mean_prob"], 4),
            "mean_cpr": round(rec["mean_cpr"], 4),
            "mean_dop": round(rec["mean_dop"], 4),
            "thickness_m": round(rec["thickness_m"], 3),
            "top_depth_m": round(rec["top_depth_m"], 3),
            "wt_pct_p10": round(rec["wt_pct_p10"], 2),
            "wt_pct_p50": round(rec["wt_pct_p50"], 2),
            "wt_pct_p90": round(rec["wt_pct_p90"], 2),
            "volume_m3": round(rec["area_m2"] * rec["thickness_m"], 1),
            "mass_kg": rec["mass_p50_kg"],
            "mass_p10_kg": rec["mass_p10_kg"],
            "mass_p50_kg": rec["mass_p50_kg"],
            "mass_p90_kg": rec["mass_p90_kg"],
            "depth_profile_pct": [b["wt_pct"] for b in profile],
            "depth_profile": profile,
        }
        targets.append(props)
        features.append(
            {
                "type": "Feature",
                "id": tid,
                "properties": props,
                "geometry": rec["geometry_mapping"],
            }
        )
    return targets, features
