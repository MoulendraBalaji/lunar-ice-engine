export interface Coordinate2D {
  x: number;
  y: number;
}

export interface IceTarget {
  id: number;
  center: Coordinate2D;
  lonlat: [number, number];
  area_m2: number;
  mean_cpr: number;
  mean_dop: number;
  confidence: number;
  thickness_m: number;
  volume_m3: number;
  mass_kg: number;
}

export interface IceTargetsResponse {
  type: string;
  crs_name: string;
  features: Array<{
    type: string;
    geometry: {
      type: string;
      coordinates: any;
    };
    properties: Record<string, any>;
  }>;
  summary: {
    clusters: number;
    total_area_m2: number;
    total_volume_m3: number;
    total_mass_kg: number;
    coverage_pct: number;
    max_cpr: number;
    min_dop: number;
    mean_thickness_m: number;
    sensor: string;
    site: string;
    site_lonlat: [number, number];
  };
  cpr_grid: number[][];
  dop_grid: number[][];
  ice_grid: number[][];
  grid_size: number;
  thresholds: {
    cpr: number;
    dop: number;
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
  score: number;
}

export interface LandingZonesResponse {
  type: string;
  crs_name: string;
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

export interface TerrainGridResponse {
  width: number;
  height: number;
  stride: number;
  pixel_size_m: number;
  bounds_m: {
    minx: number;
    miny: number;
    maxx: number;
    maxy: number;
  };
  z_min: number;
  z_max: number;
  elevations: number[][];
  slopes: number[][];
  passable: number[][];
  exposure: number[][];
  sun_vector_enu: [number, number, number];
  sun_azimuth_deg: number;
  sun_elevation_deg: number;
  site_lonlat: [number, number];
  ohrc_texture_uri: string | null;
}

export interface Waypoint {
  seq: number;
  x: number;
  y: number;
  elevation: number;
  slope: number;
  battery_soc: number;
  heading: number;
  sun_exposure: number;
  speed_ms: number;
  pitch: number;
  roll: number;
  distance_from_start: number;
  target_distance: number;
  elapsed_s: number;
  lit: boolean;
}

export interface TelemetryPoint {
  t_s: number;
  distance_m: number;
  speed_ms: number;
  elevation: number;
  slope: number;
  battery_soc: number;
  sun_exposure: number;
}

export interface PlanStats {
  length_m: number;
  duration_s: number;
  duration_label: string;
  avg_speed_ms: number;
  min_battery_soc: number;
  max_slope_on_path_deg: number;
  lit_fraction: number;
  start_soc: number;
  end_soc: number;
  nodes_expanded: number;
}

export interface PathPlanResponse {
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
  start?: Coordinate2D;
  target?: Coordinate2D;
  w1_distance: number;
  w2_slope: number;
  w3_solar: number;
  max_slope_deg: number;
  cpr_threshold: number;
  dop_threshold: number;
  sun_azimuth_deg: number;
  sun_elevation_deg: number;
}

export interface HealthResponse {
  status: string;
  version: string;
  datasets_ready: boolean;
  dataset_files: Record<string, string>;
}

export interface LayerVisibility {
  dem: boolean;
  slopes: boolean;
  hazards: boolean;
  iceOverlay: boolean;
  landingZones: boolean;
  sunExposure: boolean;
  path: boolean;
  rover: boolean;
  wireframe: boolean;
  basemap: boolean;
}
