import axios from 'axios';
import {
  HealthResponse,
  IceTargetsResponse,
  LandingZonesResponse,
  PathPlanRequest,
  PathPlanResponse,
  TerrainGridResponse,
} from '../types';

const API_BASE_URL = import.meta.env.VITE_API_URL || '';

const client = axios.create({
  baseURL: API_BASE_URL,
  timeout: 30000,
});

export const api = {
  getHealth: async (): Promise<HealthResponse> => {
    const { data } = await client.get<HealthResponse>('/api/health');
    return data;
  },

  getIceTargets: async (
    cprThreshold = 1.0,
    dopThreshold = 0.13
  ): Promise<IceTargetsResponse> => {
    const { data } = await client.get<IceTargetsResponse>('/api/polarimetry/ice-targets', {
      params: {
        cpr_threshold: cprThreshold,
        dop_threshold: dopThreshold,
      },
    });
    return data;
  },

  getStokesStats: async (): Promise<any> => {
    const { data } = await client.get('/api/polarimetry/stokes-stats');
    return data;
  },

  getLandingZones: async (
    maxSlopeDeg = 10.0,
    searchRadiusM = 2000.0,
    cprThreshold = 1.0,
    dopThreshold = 0.13,
    sunAzimuthDeg = 310.0,
    sunElevationDeg = 1.5
  ): Promise<LandingZonesResponse> => {
    const { data } = await client.get<LandingZonesResponse>('/api/hazards/landing-zones', {
      params: {
        max_slope_deg: maxSlopeDeg,
        search_radius_m: searchRadiusM,
        cpr_threshold: cprThreshold,
        dop_threshold: dopThreshold,
        sun_azimuth_deg: sunAzimuthDeg,
        sun_elevation_deg: sunElevationDeg,
      },
    });
    return data;
  },

  getTerrainGrid: async (
    stride = 2,
    includeTexture = true,
    sunAzimuthDeg = 310.0,
    sunElevationDeg = 1.5
  ): Promise<TerrainGridResponse> => {
    const { data } = await client.get<TerrainGridResponse>('/api/hazards/terrain', {
      params: {
        stride,
        include_texture: includeTexture,
        sun_azimuth_deg: sunAzimuthDeg,
        sun_elevation_deg: sunElevationDeg,
      },
    });
    return data;
  },

  planPath: async (request: PathPlanRequest): Promise<PathPlanResponse> => {
    const { data } = await client.post<PathPlanResponse>('/api/pathfinder/plan', request);
    return data;
  },
};
