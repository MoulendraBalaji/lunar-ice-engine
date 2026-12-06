"""Lunar Coordinate Reference System (CRS) utilities.

Never uses Earth polar/geographic CRSs. Always reads the CRS directly
from the GeoTIFF raster (or falls back to the verified PGDA LOLA MOON_ME
south-polar stereographic sphere R = 1737.4 km) and builds ``pyproj.Transformer``
against ``crs.geodetic_crs``.
"""

from __future__ import annotations

import math
from functools import lru_cache

from pyproj import CRS, Transformer

from app import config


@lru_cache(maxsize=8)
def resolve_crs(crs_wkt: str | None = None) -> CRS:
    """Return a pyproj ``CRS`` from WKT/Proj4, defaulting to MOON_ME stereo."""
    if crs_wkt:
        return CRS.from_user_input(crs_wkt)
    return CRS.from_proj4(config.MOON_SOUTH_POLAR_PROJ)


def crs_display_name(crs: CRS) -> str:
    """Return a human-readable Moon CRS name even for anonymous PROJ4 objects."""
    name = (crs.name or "").strip()
    if not name or name.lower() == "unknown":
        return "Moon2000_spole"
    return name


@lru_cache(maxsize=8)
def _fwd_inv_transformers(crs_wkt: str) -> tuple[Transformer, Transformer]:
    crs = resolve_crs(crs_wkt)
    geodetic = crs.geodetic_crs
    if geodetic is None:
        raise ValueError(f"CRS has no geodetic base CRS: {crs}")
    to_lonlat = Transformer.from_crs(crs, geodetic, always_xy=True)
    to_proj = Transformer.from_crs(geodetic, crs, always_xy=True)
    return to_lonlat, to_proj


def project_to_lonlat(
    x: float, y: float, crs_wkt: str | None = None
) -> tuple[float, float]:
    """Project lunar polar stereographic metres (x, y) -> (lon_deg, lat_deg)."""
    key = crs_wkt or config.MOON_SOUTH_POLAR_PROJ
    to_lonlat, _ = _fwd_inv_transformers(key)
    lon, lat = to_lonlat.transform(float(x), float(y))
    return (round(float(lon), 7), round(float(lat), 7))


def project_from_lonlat(
    lon_deg: float, lat_deg: float, crs_wkt: str | None = None
) -> tuple[float, float]:
    """Project selenographic (lon_deg, lat_deg) -> lunar polar stereographic (x, y) m."""
    key = crs_wkt or config.MOON_SOUTH_POLAR_PROJ
    _, to_proj = _fwd_inv_transformers(key)
    x, y = to_proj.transform(float(lon_deg), float(lat_deg))
    return (float(x), float(y))


def stereographic_radius_m(lat_deg: float, radius_m: float = config.MOON_SPHERE_RADIUS_M) -> float:
    """Analytic south-polar stereographic distance from the pole: 2 R tan(colat/2)."""
    colat_rad = math.radians(90.0 + float(lat_deg))
    return 2.0 * radius_m * math.tan(colat_rad / 2.0)
