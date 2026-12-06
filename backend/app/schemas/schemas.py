"""Pydantic models for Lunar Ice Engine v1 and legacy endpoints."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from app import config


class Coordinate2D(BaseModel):
    """Projected map coordinate in metres (lunar south-polar stereographic)."""

    x: float = Field(..., description="Easting in metres", ge=-1e7, le=1e7)
    y: float = Field(..., description="Northing in metres", ge=-1e7, le=1e7)


class IceTarget(BaseModel):
    id: int
    label: str = "candidate_ice_bearing_regolith"
    center: Coordinate2D
    lonlat: tuple[float, float]
    area_m2: float
    probability: float = Field(..., ge=0.0, le=1.0)
    confidence: float = Field(..., ge=0.0, le=1.0)
    mean_cpr: float = 0.0
    mean_dop: float = 0.0
    thickness_m: float = Field(..., ge=0.0, le=config.ICE_MAX_DEPTH_M)
    top_depth_m: float = 0.0
    wt_pct_p10: float = 0.0
    wt_pct_p50: float = 0.0
    wt_pct_p90: float = 0.0
    volume_m3: float
    mass_kg: float
    mass_p10_kg: float = 0.0
    mass_p50_kg: float = 0.0
    mass_p90_kg: float = 0.0


class IceTargetsResponse(BaseModel):
    type: str = "FeatureCollection"
    crs_name: str
    data_provenance: str = "measured_dem_no_sar"
    inference_mode: str = "lola_spice_cold_trap_prior_no_sar"
    features: list[dict[str, Any]]
    summary: dict[str, Any]
    cpr_grid: list[list[float]] | None = None
    dop_grid: list[list[float]] | None = None
    ice_grid: list[list[int]]
    prob_grid: list[list[float]] | None = None
    grid_size: int
    thresholds: dict[str, float]


class LandingZone(BaseModel):
    id: int
    center: Coordinate2D
    lonlat: tuple[float, float]
    radius_m: float
    area_m2: float
    mean_slope_deg: float
    distance_to_ice_m: float
    illum_fraction: float = 0.0
    earth_los: bool = True
    score: float = Field(..., ge=0.0, le=1.0)


class LandingZonesResponse(BaseModel):
    type: str = "FeatureCollection"
    crs_name: str
    data_provenance: str = "measured_dem_no_sar"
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
    data_provenance: str = "measured_dem_no_sar"
    elevations: list[list[float]]
    slopes: list[list[float]]
    passable: list[list[int]]
    exposure: list[list[float]]
    sun_vector_enu: tuple[float, float, float]
    sun_azimuth_deg: float
    sun_elevation_deg: float
    site_lonlat: tuple[float, float]
    ohrc_texture_uri: str | None = None


class PathPlanRequest(BaseModel):
    site: str | None = None
    rover_id: str | None = None
    start: Coordinate2D | None = None
    target: Coordinate2D | None = None
    w1_distance: float = Field(1.0, gt=0.0, le=10.0)
    w2_slope: float = Field(0.35, ge=0.0, le=10.0)
    w3_solar: float = Field(0.55, ge=0.0, le=10.0)
    max_slope_deg: float | None = Field(None, gt=0.5, le=30.0)
    cpr_threshold: float = Field(config.DEFAULT_CPR_THRESHOLD, gt=0.0, le=3.0)
    dop_threshold: float = Field(config.DEFAULT_DOP_THRESHOLD, gt=0.01, le=1.0)
    epoch_utc: str | None = None
    sun_azimuth_deg: float | None = Field(None, ge=0.0, le=360.0)
    sun_elevation_deg: float | None = Field(None, ge=-10.0, le=90.0)
    allow_recharge_waits: bool = True


class Waypoint(BaseModel):
    seq: int
    x: float
    y: float
    lonlat: tuple[float, float] = (0.0, 0.0)
    elevation: float
    slope: float
    battery_soc: float
    battery_wh: float = 0.0
    temperature_k: float = 240.0
    heading: float
    sun_exposure: float = Field(..., ge=0.0, le=1.0)
    speed_ms: float
    pitch: float
    roll: float
    distance_from_start: float
    target_distance: float
    elapsed_s: float
    wait_s: float = 0.0
    lit: bool


class PlanStats(BaseModel):
    feasible: bool = True
    status: str = "feasible"
    infeasible_reason: str | None = None
    rover_id: str = "isru_prospector"
    rover_name: str = "Mid-Size ISRU Polar Prospector"
    length_m: float
    duration_s: float
    duration_label: str
    recharge_wait_s: float = 0.0
    recharge_events: int = 0
    avg_speed_ms: float
    min_battery_soc: float
    min_battery_wh: float = 0.0
    reserve_soc_pct: float = 20.0
    min_temperature_k: float = 240.0
    max_psr_dwell_s: float = 0.0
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
    battery_wh: float = 0.0
    temperature_k: float = 240.0
    sun_exposure: float


class PathPlanResponse(BaseModel):
    job_id: str | None = None
    data_provenance: str = "measured_dem_no_sar"
    waypoints: list[Waypoint]
    telemetry: list[TelemetryPoint]
    stats: PlanStats
    path_line_geojson: dict[str, Any]
    sun_vector_enu: tuple[float, float, float]


class HealthResponse(BaseModel):
    status: str
    version: str
    datasets_ready: bool
    data_provenance: str
    default_site: str
    dataset_files: dict[str, str]
