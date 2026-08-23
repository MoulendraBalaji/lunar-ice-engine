"""Polarimetric subsurface-ice detection from Chandrayaan-2 DFSAR Stokes data.

Definitions (S-band / L-band hybrid-pol architecture):

    CPR = (S0 - S3) / (S0 + S3)                       circular polarisation ratio
    DOP = sqrt(S1^2 + S2^2 + S3^2) / S0               degree of polarisation

Subsurface water-ice exhibits *anomalous* polarisation: coherent backscatter
opposition + volume scattering inside cold-trapped regolith pushes CPR above
1.0 while the depolarised, randomly-oriented inclusions drive DOP below
~0.13. Rocky ejecta also raises CPR but keeps DOP high, so the joint filter

    ice  <=>  (CPR > tau_cpr) & (DOP < tau_dop)

is what separates ice signatures from roughness false positives.

A 0-5 m depth inversion maps detection confidence to a volumetric
concentration profile decaying exponentially with depth (radar energy
attenuates as it penetrates), yielding per-pixel thickness (m),
concentration (%), and total ice volume/mass per cluster.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from app import config
from app.core.hazards import project_to_lonlat


def compute_cpr(s0: np.ndarray, s3: np.ndarray) -> np.ndarray:
    """Circular polarisation ratio with divide-by-zero guarding."""
    denom = s0 + s3
    safe = np.where(np.abs(denom) < 1e-9, np.nan, denom)
    return np.nan_to_num((s0 - s3) / safe, nan=0.0)


def compute_dop(s0: np.ndarray, s1: np.ndarray, s2: np.ndarray, s3: np.ndarray) -> np.ndarray:
    """Degree of polarisation with divide-by-zero guarding."""
    safe = np.where(np.abs(s0) < 1e-9, np.nan, s0)
    dop = np.sqrt(s1**2 + s2**2 + s3**2) / safe
    return np.clip(np.nan_to_num(dop, nan=0.0), 0.0, None)


def detect_ice_mask(
    cpr: np.ndarray,
    dop: np.ndarray,
    cpr_threshold: float = config.DEFAULT_CPR_THRESHOLD,
    dop_threshold: float = config.DEFAULT_DOP_THRESHOLD,
    min_s0: float = 0.10,
    s0: np.ndarray | None = None,
) -> np.ndarray:
    """Joint CPR/DOP anomaly filter (optionally gated on signal strength)."""
    mask = (cpr > float(cpr_threshold)) & (dop < float(dop_threshold))
    if s0 is not None:
        mask &= s0 > float(min_s0)
    return mask


def depth_inversion(
    cpr: np.ndarray,
    dop: np.ndarray,
    ice_mask: np.ndarray,
    cpr_threshold: float = config.DEFAULT_CPR_THRESHOLD,
    dop_threshold: float = config.DEFAULT_DOP_THRESHOLD,
) -> tuple[np.ndarray, np.ndarray]:
    """Map detections to ``(thickness_m, volumetric_concentration_frac)``.

    Confidence blends CPR excess above threshold with DOP suppression below
    threshold; thickness scales linearly to ``ICE_MAX_DEPTH_M`` and the
    concentration profile decays exponentially across five 1 m layers.
    """
    cpr_excess = np.clip((cpr - cpr_threshold) / 0.55, 0.0, 1.0)
    dop_deficit = np.clip((dop_threshold - dop) / dop_threshold, 0.0, 1.0)
    confidence = np.clip(0.65 * cpr_excess + 0.35 * dop_deficit, 0.05, 1.0)
    confidence[~ice_mask] = 0.0

    thickness = config.ICE_MAX_DEPTH_M * confidence
    concentration = np.clip(config.ICE_FILL_FACTOR * confidence, 0.0, config.ICE_FILL_FACTOR)
    return thickness, concentration


def concentration_depth_profile(concentration_frac: float) -> list[float]:
    """Volumetric concentration (%) for layers [0-1 m, ..., 4-5 m]."""
    depths_m = np.array([0.5, 1.5, 2.5, 3.5, 4.5])
    decay = np.exp(-(depths_m - 0.5) / 2.6)
    return [round(float(concentration_frac * d * 100.0), 2) for d in decay]


def downsample_grid(arr: np.ndarray, stride: int) -> list[list[Any]]:
    """Downsample an array by ``stride`` into nested lists for wire transfer."""
    small = arr[::stride, ::stride]
    return np.round(small.astype(np.float64), 4).tolist()


# --------------------------------------------------------------------------- #
# Cluster vectorisation                                                        #
# --------------------------------------------------------------------------- #
def cluster_targets(
    ice_mask: np.ndarray,
    cpr: np.ndarray,
    dop: np.ndarray,
    thickness: np.ndarray,
    transform,
    pixel_size_m: float = config.PIXEL_SIZE_M,
    max_targets: int = 12,
    min_area_m2: float = 1200.0,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Label connected ice patches and emit target dicts + GeoJSON features.

    Targets are ranked by estimated ice volume so downstream pathfinding
    defaults to the richest deposit.
    """
    from scipy import ndimage
    from shapely.geometry import Point, mapping, shape
    from rasterio import features as rfeatures

    labels, n_labels = ndimage.label(ice_mask)
    records: list[dict[str, Any]] = []
    if n_labels == 0:
        return [], []

    for lab in range(1, n_labels + 1):
        region = labels == lab
        px_count = int(region.sum())
        area_m2 = px_count * pixel_size_m * pixel_size_m
        if area_m2 < min_area_m2:
            continue

        mean_cpr = float(cpr[region].mean())
        mean_dop = float(dop[region].mean())
        mean_thick = float(thickness[region].mean())
        conf = float(np.clip(mean_thick / config.ICE_MAX_DEPTH_M, 0.05, 1.0))
        volume_m3 = mean_thick * area_m2
        mass_kg = volume_m3 * config.ICE_DENSITY_KG_M3

        # Polygon of the patch (simplified) for footprint + centroid.
        polys = [
            shape(g)
            for g, _v in rfeatures.shapes(
                region.astype(np.uint8), mask=region, transform=transform, connectivity=8
            )
            if shape(g).area > 0
        ]
        if not polys:
            continue
        merged = polys[0] if len(polys) == 1 else _union(polys)
        centroid = merged.centroid
        lonlat = project_to_lonlat(centroid.x, centroid.y)

        records.append(
            {
                "x": float(centroid.x),
                "y": float(centroid.y),
                "lonlat": lonlat,
                "area_m2": area_m2,
                "mean_cpr": mean_cpr,
                "mean_dop": mean_dop,
                "confidence": conf,
                "thickness_m": mean_thick,
                "volume_m3": volume_m3,
                "mass_kg": mass_kg,
                "geometry_mapping": mapping(merged.simplify(4.0, preserve_topology=True)),
            }
        )

    records.sort(key=lambda r: r["volume_m3"], reverse=True)
    records = records[:max_targets]

    targets: list[dict[str, Any]] = []
    features: list[dict[str, Any]] = []
    for idx, rec in enumerate(records):
        target_id = idx + 1
        center_xy = {"x": round(rec["x"], 2), "y": round(rec["y"], 2)}
        props = {
            "id": target_id,
            "center": center_xy,
            "lonlat": rec["lonlat"],
            "area_m2": round(rec["area_m2"], 1),
            "mean_cpr": round(rec["mean_cpr"], 4),
            "mean_dop": round(rec["mean_dop"], 4),
            "confidence": round(rec["confidence"], 4),
            "thickness_m": round(rec["thickness_m"], 3),
            "volume_m3": round(rec["volume_m3"], 1),
            "mass_kg": round(rec["mass_kg"], 1),
            "depth_profile_pct": concentration_depth_profile(rec["confidence"] * config.ICE_FILL_FACTOR),
        }
        targets.append(
            {
                **props,
                "center": center_xy,
                "lonlat": rec["lonlat"],
            }
        )
        features.append(
            {
                "type": "Feature",
                "id": target_id,
                "properties": props,
                "geometry": rec["geometry_mapping"],
            }
        )
    return targets, features


def _union(polys):
    from functools import reduce
    from shapely.ops import unary_union

    return reduce(lambda a, b: unary_union([a, b]), polys)


def analyse_polarimetry(
    stokes: np.ndarray,
    transform,
    pixel_size_m: float = config.PIXEL_SIZE_M,
    cpr_threshold: float = config.DEFAULT_CPR_THRESHOLD,
    dop_threshold: float = config.DEFAULT_DOP_THRESHOLD,
    grid_stride: int = 4,
) -> dict[str, Any]:
    """End-to-end polarimetric analysis used by the API layer."""
    s0, s1, s2, s3 = (stokes[i] for i in range(4))
    cpr = compute_cpr(s0, s3)
    dop = compute_dop(s0, s1, s2, s3)
    mask = detect_ice_mask(cpr, dop, cpr_threshold, dop_threshold, s0=s0)
    thickness, _conc = depth_inversion(cpr, dop, mask, cpr_threshold, dop_threshold)

    targets, features = cluster_targets(mask, cpr, dop, thickness, transform, pixel_size_m)

    px_area = pixel_size_m * pixel_size_m
    summary = {
        "clusters": len(targets),
        "total_area_m2": round(float(mask.sum() * px_area), 1),
        "total_volume_m3": round(float(thickness.sum() * px_area), 1),
        "coverage_pct": round(float(mask.mean() * 100.0), 4),
        "max_cpr": round(float(cpr.max()), 4),
        "min_dop": round(float(dop.min()), 4),
        "mean_thickness_m": round(float(thickness[mask].mean()) if mask.any() else 0.0, 3),
    }

    return {
        "targets": targets,
        "features": features,
        "summary": summary,
        "cpr_grid": downsample_grid(cpr, grid_stride),
        "dop_grid": downsample_grid(dop, grid_stride),
        "ice_grid": downsample_grid(mask.astype(np.int16), grid_stride),
        "grid_size": int((mask.shape[0] + grid_stride - 1) // grid_stride),
        "thresholds": {"cpr": cpr_threshold, "dop": dop_threshold},
    }
