"""Central configuration for the Vidura Conscience engine.

Holds filesystem paths for the raw raster archive (Chandrayaan-2 DFSAR /
OHRC + LOLA-class DEM) and the projected coordinate reference systems used
across the south-polar pipeline.

Generated synthetic products are written in EPSG:3031 (polar stereographic,
metres) exactly as mandated by the mission spec; real ISRO PDS4 / NASA LOLA
products should be re-projected into the IAU-2000 lunar south-polar
stereographic CRS defined in ``MOON_SOUTH_POLAR_PROJ`` before ingestion.
"""

from __future__ import annotations

from pathlib import Path

# --------------------------------------------------------------------------- #
# Filesystem layout                                                            #
# --------------------------------------------------------------------------- #
BACKEND_DIR: Path = Path(__file__).resolve().parent.parent
DATA_DIR: Path = BACKEND_DIR / "data"
RAW_DIR: Path = DATA_DIR / "raw"
DEM_DIR: Path = RAW_DIR / "dem"
DFSAR_DIR: Path = RAW_DIR / "dfsar"
OHRC_DIR: Path = RAW_DIR / "ohrc"

DEM_PATH: Path = DEM_DIR / "ldem_87s_faustini.tif"
DFSAR_PATH: Path = DFSAR_DIR / "ch2_sar_sband_stokes.tif"
OHRC_PATH: Path = OHRC_DIR / "ch2_ohrc_faustini_rim.tif"

# --------------------------------------------------------------------------- #
# Synthetic scene geometry                                                     #
# --------------------------------------------------------------------------- #
GRID_SIZE: int = 500              # 500 x 500 pixel scene
PIXEL_SIZE_M: float = 5.0         # metres per pixel
MAP_EXTENT_M: float = GRID_SIZE * PIXEL_SIZE_M   # 2500 m square tile
CRATER_CENTER_XY: tuple[float, float] = (1250.0, 1250.0)

# --------------------------------------------------------------------------- #
# Coordinate reference systems                                                 #
# --------------------------------------------------------------------------- #
# Polar Stereographic south (spec mandate for generated GeoTIFFs).
PROJECTED_CRS = "EPSG:3031"
GEOGRAPHIC_CRS = "EPSG:4326"
# IAU-2000 Moon south-polar stereographic (a=b=1737.4 km sphere).
MOON_SOUTH_POLAR_PROJ = (
    "+proj=stere +lat_0=-90 +lat_ts=-89.0 +lon_0=0 "
    "+x_0=0 +y_0=0 +a=1737400 +b=1737400 +units=m +no_defs"
)
SITE_LATITUDE_DEG: float = -86.80    # Faustini crater floor sector
SITE_LONGITUDE_DEG: float = 139.30

# --------------------------------------------------------------------------- #
# Mission illumination state                                                   #
# --------------------------------------------------------------------------- #
DEFAULT_MISSION_EPOCH_UTC = "2026-08-22T00:00:00+00:00"
SUN_ELEVATION_DEG: float = 1.5      # grazing solar elevation at the PSR rim
SUN_AZIMUTH_DEG: float = 310.0      # azimuth of the sub-solar bearing (deg from N, CW)

# --------------------------------------------------------------------------- #
# Science thresholds                                                           #
# --------------------------------------------------------------------------- #
DEFAULT_CPR_THRESHOLD = 1.0         # anomalous circular polarisation ratio
DEFAULT_DOP_THRESHOLD = 0.13        # low degree of polarisation -> volume scattering
DEFAULT_MAX_SLOPE_DEG = 10.0        # Chandraayan-class rover mobility limit
LANDING_SEARCH_RADIUS_M = 2000.0    # landing corridor within 2 km of ice cluster
ICE_MAX_DEPTH_M = 5.0               # radar penetration depth used for inversion
ICE_FILL_FACTOR = 0.4               # volumetric ice fill fraction ceiling
ICE_DENSITY_KG_M3 = 917.0           # crystalline water-ice density
ROVER_BASE_SPEED_MS = 0.05          # nominal rover ground speed (m/s)
BATTERY_DRAIN_PCT_PER_S = 0.00090   # RTG-buffered avionics + traction draw
BATTERY_CHARGE_PCT_PER_S = 0.0110   # max solar recharge at full exposure

# --------------------------------------------------------------------------- #
# API metadata                                                                 #
# --------------------------------------------------------------------------- #
API_TITLE = "Vidura Conscience API"
API_VERSION = "2.4.0"
CORS_ALLOW_ORIGINS: list[str] = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
]


def ensure_data_directories() -> None:
    """Create the raw-data directory tree if any level is missing."""
    for directory in (DATA_DIR, RAW_DIR, DEM_DIR, DFSAR_DIR, OHRC_DIR):
        directory.mkdir(parents=True, exist_ok=True)
