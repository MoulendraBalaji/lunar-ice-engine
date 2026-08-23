"""Pydantic models for requests, waypoints, telemetry, and layer responses."""

from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, Field

from app import config


class Coordinate2D(BaseModel):
    """Projected map coordinate in metres (polar stereographic)."""

    x: float = Field(..., description="Easting in metres", ge=-1e7, le=1e7)
    y: float = Field(..., description="Northing in metres", ge=-1e7, le=1e7)


# --------------------------------------------------------------------------- #
# Polarimetry                                                                  #
# --------------------------------------------------------------------------- #
class IceTarget(BaseModel):
    id: int
    center: Coordinate2D
    lonlat: tuple[float, float]
    area_m2: float
    mean_cpr: float
    mean_dop: float
    confidence: float = Field(..., ge=0.0, le=1.0)
    thickness_m: float = Field(..., ge=0.0, le=config.ICE_MAX_DEPTH_M)
    volume_m3: float
    mass_kg: float


class IceTargetsResponse(BaseModel):
    type: str = "FeatureCollection"
    crs_name: str
    features: list[dict[str, Any]]
    # Mixed scalar + tuple payloads (e.g. site_lonlat as [lon, lat]).
    summary: dict[str, Any]
    cpr_grid: list[list[float]]
    dop_grid: list[list[float]]
    ice_grid: list[list[int]]
    grid_size: int
    thresholds: dict[str, float]


# --------------------------------------------------------------------------- #
# Hazards                                                                      #
# --------------------------------------------------------------------------- #
class LandingZone(BaseModel):
    id: int
    center: Coordinate2D
    lonlat: tuple[float, float]
    radius_m: float
    area_m2: float
    mean_slope_deg: float
    distance_to_ice_m: float
    score: float = Field(..., ge=0.0, le=1.0)


class LandingZonesResponse(BaseModel):
    type: str = "FeatureCollection"
    crs_name: str
    features: list[dict[str, Any]]
    zones: list[LandingZone]
    hazard_features: list[dict[str, Any]]
    stats: dict[str, float | int]


class TerrainGridResponse(BaseModel):
    width: int
    height: int
    stride: int
    pixel_size_m: float
    bounds_m: dict[str, float]
    z_min: float
    z_max: float
    elevations: list[list[float]]
    slopes: list[list[float]]
    passable: list[list[int]]
    exposure: list[list[float]]
    sun_vector_enu: tuple[float, float, float]
    sun_azimuth_deg: float
    sun_elevation_deg: float
    site_lonlat: tuple[float, float]
    ohrc_texture_uri: Optional[str] = None


# --------------------------------------------------------------------------- #
# Pathfinder                                                                   #
# --------------------------------------------------------------------------- #
class PathPlanRequest(BaseModel):
    start: Optional[Coordinate2D] = None
    target: Optional[Coordinate2D] = None
    w1_distance: float = Field(1.0, gt=0.0, le=10.0, description="Weight on horizontal distance")
    w2_slope: float = Field(0.35, ge=0.0, le=10.0, description="Weight on slope^2 penalty")
    w3_solar: float = Field(0.55, ge=0.0, le=10.0, description="Weight on solar exposure deficit")
    max_slope_deg: float = Field(
        config.DEFAULT_MAX_SLOPE_DEG,
        gt=0.5,
        le=30.0,
        description="Impassable slope threshold",
    )
    cpr_threshold: float = Field(config.DEFAULT_CPR_THRESHOLD, gt=0.0, le=3.0)
    dop_threshold: float = Field(config.DEFAULT_DOP_THRESHOLD, gt=0.01, le=1.0)
    sun_azimuth_deg: float = Field(config.SUN_AZIMUTH_DEG, ge=0.0, le=360.0)
    sun_elevation_deg: float = Field(config.SUN_ELEVATION_DEG, ge=-10.0, le=90.0)


class Waypoint(BaseModel):
    seq: int
    x: float
    y: float
    elevation: float
    slope: float
    battery_soc: float = Field(..., ge=0.0, le=100.0)
    heading: float
    sun_exposure: float = Field(..., ge=0.0, le=1.0)
    speed_ms: float
    pitch: float
    roll: float
    distance_from_start: float
    target_distance: float
    elapsed_s: float
    lit: bool


class PlanStats(BaseModel):
    length_m: float
    duration_s: float
    duration_label: str
    avg_speed_ms: float
    min_battery_soc: float
    max_slope_on_path_deg: float
    lit_fraction: float
    start_soc: float
    end_soc: float
    nodes_expanded: int


class TelemetryPoint(BaseModel):
    t_s: float
    distance_m: float
    speed_ms: float
    elevation: float
    slope: float
    battery_soc: float
    sun_exposure: float


class PathPlanResponse(BaseModel):
    waypoints: list[Waypoint]
    telemetry: list[TelemetryPoint]
    stats: PlanStats
    path_line_geojson: dict[str, Any]
    sun_vector_enu: tuple[float, float, float]


class HealthResponse(BaseModel):
    status: str
    version: str
    datasets_ready: bool
    dataset_files: dict[str, str]
