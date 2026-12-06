export interface Coordinate2D {
  x: number;
  y: number;
}

export interface SiteCatalogEntry {
  site_id: string;
  name: string;
  lat_deg: number;
  lon_deg_e: number;
  diameter_km: number;
  aoi_half_km: number;
  in_lola_87s_5m: boolean;
  verified: boolean;
  source: string;
  local_measured_dem_ready: boolean;
}

export interface RoverCatalogEntry {
  rover_id: string;
  name: string;
  description: string;
  mass_kg: number;
  mass_source: string;
  max_slope_deg: number;
  nominal_speed_ms: number;
  battery_capacity_wh: number;
  reserve_soc_pct: number;
  solar_peak_power_w: number;
  psr_dwell_limit_s: number;
  min_survival_temp_k: number;
}

export interface SceneMetadata {
  site_id: string;
  site_name: string;
  site_lonlat: [number, number];
  shape: [number, number];
  pixel_size_m: number;
  bounds_m: {
    minx: number;
    miny: number;
    maxx: number;
    maxy: number;
  };
  z_min: number;
  z_max: number;
  crs_name: string;
  crs_wkt: string;
  data_provenance: string;
  is_synthetic: boolean;
  has_sar: boolean;
  interpolated_pct: number | null;
  provenance: Record<string, any>;
  sun_azimuth_deg: number;
  sun_elevation_deg: number;
  earth_azimuth_deg: number;
  earth_elevation_deg: number;
  ephemeris_source: string;
}

export interface BinaryHeightData {
  width: number;
  height: number;
  stride: number;
  pixelSizeM: number;
  zMin: number;
  zMax: number;
  boundsM: {
    minx: number;
    miny: number;
    maxx: number;
    maxy: number;
  };
  quantizedU16: Uint16Array;
  elevationsM: Float32Array;
}

export interface EphemerisArcPoint {
  epoch_utc: string;
  sun_az_deg: number;
  sun_el_deg: number;
}

export interface EphemerisResponse {
  site_id: string;
  epoch_utc: string;
  sun_azimuth_deg: number;
  sun_elevation_deg: number;
  earth_azimuth_deg: number;
  earth_elevation_deg: number;
  subsolar_lonlat: [number, number];
  ephemeris_source: string;
  arc: EphemerisArcPoint[];
}

export interface DepthProfileBin {
  depth_range_m: string;
  wt_pct: number;
  mass_kg_m2: number;
}

export interface IceTarget {
  id: number;
  label: string;
  center: Coordinate2D;
  lonlat: [number, number];
  area_m2: number;
  probability: number;
  confidence: number;
  mean_cpr: number;
  mean_dop: number;
  thickness_m: number;
  top_depth_m: number;
  wt_pct_p10: number;
  wt_pct_p50: number;
  wt_pct_p90: number;
  volume_m3: number;
  mass_kg: number;
  mass_p10_kg: number;
  mass_p50_kg: number;
  mass_p90_kg: number;
  depth_profile?: DepthProfileBin[];
}

export interface IceProbabilityResponse {
  type: string;
  site_id: string;
  crs_name: string;
  data_provenance: string;
  is_synthetic: boolean;
  has_sar: boolean;
  inference_mode: string;
  invalid_stokes_pixels: number;
  features: Array<any>;
  targets: IceTarget[];
  summary: {
    clusters: number;
    total_area_m2: number;
    total_volume_m3: number;
    total_mass_p10_kg: number;
    total_mass_p50_kg: number;
    total_mass_p90_kg: number;
    total_mass_kg: number;
    coverage_pct: number;
    mean_probability: number;
    site: string;
    site_lonlat: [number, number];
    uncertainty_note: string;
  };
  thresholds: {
    cpr: number;
    dop: number;
    prob: number;
  };
}

export interface LandingZone {
  id: number;
  center: Coordinate2D;
  lonlat: [number, number];
  radius_m: number;
  area_m2: number;
  mean_slope_deg: number;
  distance_to_ice_m: number;
  illum_fraction: number;
  earth_los: boolean;
  score: number;
}

export interface LandingZonesResponse {
  type: string;
  crs_name: string;
  data_provenance: string;
  features: Array<any>;
  zones: LandingZone[];
  hazard_features: Array<any>;
  stats: {
    hazardous_pct: number;
    safe_pct: number;
    candidate_zones: number;
    search_radius_m: number;
    max_slope_deg: number;
    ice_cluster_pixels?: number;
  };
}

export interface Waypoint {
  seq: number;
  x: number;
  y: number;
  lonlat: [number, number];
  elevation: number;
  slope: number;
  battery_soc: number;
  battery_wh: number;
  temperature_k: number;
  heading: number;
  sun_exposure: number;
  speed_ms: number;
  pitch: number;
  roll: number;
  distance_from_start: number;
  target_distance: number;
  elapsed_s: number;
  wait_s: number;
  lit: boolean;
}

export interface TelemetryPoint {
  t_s: number;
  distance_m: number;
  speed_ms: number;
  elevation: number;
  slope: number;
  battery_soc: number;
  battery_wh: number;
  temperature_k: number;
  sun_exposure: number;
}

export interface PlanStats {
  feasible: boolean;
  status: string;
  infeasible_reason: string | null;
  rover_id: string;
  rover_name: string;
  length_m: number;
  duration_s: number;
  duration_label: string;
  recharge_wait_s: number;
  recharge_events: number;
  avg_speed_ms: number;
  min_battery_soc: number;
  min_battery_wh: number;
  reserve_soc_pct: number;
  min_temperature_k: number;
  max_psr_dwell_s: number;
  max_slope_on_path_deg: number;
  lit_fraction: number;
  start_soc: number;
  end_soc: number;
  nodes_expanded: number;
}

export interface PathPlanResponse {
  job_id?: string;
  data_provenance: string;
  waypoints: Waypoint[];
  telemetry: TelemetryPoint[];
  stats: PlanStats;
  path_line_geojson: {
    type: string;
    geometry: {
      type: string;
      coordinates: [number, number][];
    };
    properties: Record<string, any>;
  };
  sun_vector_enu: [number, number, number];
}

export interface PathPlanRequest {
  site?: string;
  rover_id?: string;
  start?: Coordinate2D;
  target?: Coordinate2D;
  w1_distance: number;
  w2_slope: number;
  w3_solar: number;
  max_slope_deg: number;
  cpr_threshold: number;
  dop_threshold: number;
  epoch_utc?: string;
  sun_azimuth_deg?: number;
  sun_elevation_deg?: number;
  allow_recharge_waits?: boolean;
}

export interface HealthResponse {
  status: string;
  version: string;
  datasets_ready: boolean;
  data_provenance: string;
  default_site: string;
  dataset_files: Record<string, string>;
}

export interface LayerVisibility {
  dem: boolean;
  slopes: boolean;
  hazards: boolean;
  iceOverlay: boolean;
  landingZones: boolean;
  sunExposure: boolean;
  sunArc: boolean;
  coreVolume: boolean;
  orbiterSwath: boolean;
  path: boolean;
  rover: boolean;
  wireframe: boolean;
  basemap: boolean;
}
