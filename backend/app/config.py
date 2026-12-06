"""Central configuration for Lunar Ice Engine.

Every physical constant, threshold, and projection parameter carries its
literature/product source or is marked ``TODO(verify)`` so assumptions remain
transparent across the API and UI.
"""

from __future__ import annotations

from pathlib import Path

# --------------------------------------------------------------------------- #
# Filesystem layout                                                            #
# --------------------------------------------------------------------------- #
BACKEND_DIR: Path = Path(__file__).resolve().parent.parent
REPO_DIR: Path = BACKEND_DIR.parent
APP_DATA_DIR: Path = Path(__file__).resolve().parent / "data"

DATA_DIR: Path = BACKEND_DIR / "data"
REAL_DIR: Path = DATA_DIR / "real"
KERNELS_DIR: Path = DATA_DIR / "kernels"
VALIDATION_DIR: Path = DATA_DIR / "validation"
MODELS_DIR: Path = DATA_DIR / "models"

SITES_YAML: Path = APP_DATA_DIR / "sites.yaml"
ROVERS_YAML: Path = APP_DATA_DIR / "rovers.yaml"
EPHEMERIS_CACHE_PATH: Path = DATA_DIR / "ephemeris_2026_2030.npz"

# Legacy raw paths kept only for optional backwards-compatible fixture loading.
RAW_DIR: Path = DATA_DIR / "raw"
DEM_DIR: Path = RAW_DIR / "dem"
DFSAR_DIR: Path = RAW_DIR / "dfsar"
OHRC_DIR: Path = RAW_DIR / "ohrc"
DEM_PATH: Path = DEM_DIR / "ldem_87s_faustini.tif"
DFSAR_PATH: Path = DFSAR_DIR / "ch2_sar_sband_stokes.tif"
OHRC_PATH: Path = OHRC_DIR / "ch2_ohrc_faustini_rim.tif"

# --------------------------------------------------------------------------- #
# Lunar coordinate reference system                                            #
# --------------------------------------------------------------------------- #
# Verified directly from PGDA LOLA 5 m/px south-polar GeoTIFF header:
# https://pgda.gsfc.nasa.gov/data/LOLA_5mpp/87S/ldem_87s_5mpp.tif
# Reference sphere R = 1737.4 km, MOON_ME (DE421), South Polar Stereographic
# with standard parallel at -90 deg (lat_ts = -90, scale = 1 at the pole).
MOON_SPHERE_RADIUS_M: float = 1_737_400.0  # IAU 2015 / LOLA MOON_ME sphere
MOON_SOUTH_POLAR_PROJ: str = (
    "+proj=stere +lat_0=-90 +lat_ts=-90 +lon_0=0 "
    "+x_0=0 +y_0=0 +R=1737400 +units=m +no_defs"
)

# Default site (Faustini doubly-shadowed crater F2; ISRO/PRL DFSAR study).
DEFAULT_SITE_ID: str = "Faustini_F2_DSC"
SITE_LATITUDE_DEG: float = -87.39    # ISRO/PRL DFSAR F2 doubly-shadowed crater
SITE_LONGITUDE_DEG: float = 82.31    # 1.1 km DSC inside Faustini
PIXEL_SIZE_M: float = 5.0            # PGDA LOLA 5 m/px grid

# --------------------------------------------------------------------------- #
# Mission illumination state                                                   #
# --------------------------------------------------------------------------- #
DEFAULT_MISSION_EPOCH_UTC: str = "2026-08-22T00:00:00+00:00"
# Solar angular half-width at 1 AU (Mazarico et al. 2011, Icarus 211, 1066).
SOLAR_DISC_HALF_ANGLE_DEG: float = 0.2666
# Total solar irradiance at 1 AU (W/m^2), Kopp & Lean 2011 GRL 38, L01706.
SOLAR_CONSTANT_W_M2: float = 1361.0
SUN_ELEVATION_DEG: float = 1.5       # Fallback grazing angle when epoch not given
SUN_AZIMUTH_DEG: float = 310.0       # Fallback azimuth CW from North

# --------------------------------------------------------------------------- #
# Science thresholds & physical constants                                      #
# --------------------------------------------------------------------------- #
# Candidate radar flag from ISRO/PRL Chandrayaan-2 DFSAR south-polar reports.
# Used ONLY as a baseline comparator; the calibrated ML classifier replaces it.
DEFAULT_CPR_THRESHOLD: float = 1.0
DEFAULT_DOP_THRESHOLD: float = 0.13
DEFAULT_MAX_SLOPE_DEG: float = 10.0  # TODO(verify): conservative rover stability bound
LANDING_SEARCH_RADIUS_M: float = 2000.0

# LOLA 5 m DEM uncertainty band (Barker et al. 2021, PSS 203:105119).
LOLA_SLOPE_RMS_ERR_MIN_DEG: float = 1.5
LOLA_SLOPE_RMS_ERR_MAX_DEG: float = 2.5
LOLA_Z_RMS_ERR_M: float = 0.4        # 0.3-0.5 m vertical RMS (Barker+ 2021)

# Regolith & ice abundance anchors:
# LCROSS Cabeus impact measured 5.6 +/- 2.9 wt% water ice
# (Colaprete et al. 2010, Science 330, 463).
LCROSS_WT_PCT_MEAN: float = 5.6
LCROSS_WT_PCT_STD: float = 2.9
# Lunar polar regolith bulk density ~ 1500 +/- 90 kg/m^3
# (Carrier et al. 1991, Lunar Sourcebook; Barker+ / Hayne+ estimates).
REGOLITH_BULK_DENSITY_KG_M3: float = 1500.0
REGOLITH_BULK_DENSITY_STD_KG_M3: float = 90.0
# Radar effective penetration depths (approximate assumptions, band-dependent).
PENETRATION_S_BAND_M: float = 1.0    # TODO(verify): S-band ~12.6 cm wavelength regolith skin depth
PENETRATION_L_BAND_M: float = 2.5    # TODO(verify): L-band ~24 cm wavelength regolith skin depth
ICE_MAX_DEPTH_M: float = 5.0         # Maximum inversion depth horizon (m)
ICE_DENSITY_KG_M3: float = 917.0     # Pure crystalline Ih water ice density (reference only; never used as regolith bulk)

# Rover fallback defaults (superseded by rovers.yaml RoverProfile).
ROVER_BASE_SPEED_MS: float = 0.08    # TODO(verify): ISRU prospector preset

# --------------------------------------------------------------------------- #
# API metadata                                                                 #
# --------------------------------------------------------------------------- #
API_TITLE: str = "Lunar Ice Engine API"
API_VERSION: str = "3.0.0"
CORS_ALLOW_ORIGINS: list[str] = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
]


def ensure_data_directories() -> None:
    """Create writable data directories if missing (tolerates read-only/root mounts)."""
    for directory in (
        DATA_DIR,
        REAL_DIR,
        KERNELS_DIR,
        VALIDATION_DIR,
        MODELS_DIR,
        RAW_DIR,
        DEM_DIR,
        DFSAR_DIR,
        OHRC_DIR,
    ):
        try:
            directory.mkdir(parents=True, exist_ok=True)
        except OSError:
            continue
