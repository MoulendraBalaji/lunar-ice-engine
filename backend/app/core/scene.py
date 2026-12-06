"""Immutable Scene container holding all geospatial grids and provenance
for a south-polar lunar AOI.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np
from rasterio.transform import Affine


@dataclass(frozen=True)
class Scene:
    """Immutable bundle of terrain, optional radar, and provenance metadata."""

    site_id: str
    site_name: str
    site_lat_deg: float
    site_lon_deg: float
    data_provenance: str          # "measured" | "measured_dem_no_sar" | "synthetic"
    dem_provenance: str           # "measured" | "synthetic"
    sar_provenance: str           # "measured" | "unavailable" | "synthetic"

    dem_full: np.ndarray          # (H_full, W_full) float32 metres (with margin)
    dem: np.ndarray               # (H, W) float32 metres (AOI)
    margin_px: int
    slope: np.ndarray             # (H, W) float32 5 m baseline slope (deg)
    slope_20m: np.ndarray         # (H, W) float32 20 m wheelbase/macro slope (deg)
    slope_sigma: np.ndarray       # (H, W) float32 1-sigma slope uncertainty (deg)
    normals: np.ndarray           # (H, W, 3) float32 unit normals in ENU (E, N, U)

    counts: np.ndarray | None          # (H, W) int32 LOLA return counts
    hillshade: np.ndarray | None       # (H, W) uint8 LOLA hillshade
    stokes: np.ndarray | None          # (4, H, W) float32 S-band Stokes (S0..S3)
    stokes_L: np.ndarray | None        # (4, H, W) float32 L-band Stokes (optional)

    transform: Affine
    full_transform: Affine
    crs_wkt: str
    crs_name: str
    shape: tuple[int, int]
    pixel_size_m: float
    bounds_m: dict[str, float]
    interpolated_pct: float | None
    provenance: dict[str, Any] = field(default_factory=dict)

    @property
    def has_sar(self) -> bool:
        return self.stokes is not None

    @property
    def is_synthetic(self) -> bool:
        return self.data_provenance != "measured"
