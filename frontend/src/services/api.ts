import {
  BinaryHeightData,
  EphemerisResponse,
  HealthResponse,
  IceProbabilityResponse,
  LandingZonesResponse,
  PathPlanRequest,
  PathPlanResponse,
  RoverCatalogEntry,
  SceneMetadata,
  SiteCatalogEntry,
} from '../types';

const API_BASE = import.meta.env.VITE_API_URL || '';

async function fetchJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${url}`, init);
  if (!res.ok) {
    let msg = `HTTP ${res.status}`;
    try {
      const errBody = await res.json();
      msg = errBody?.detail || errBody?.title || msg;
    } catch {
      // ignore non-json error body
    }
    throw new Error(msg);
  }
  return res.json() as Promise<T>;
}

export const api = {
  getHealth: (signal?: AbortSignal): Promise<HealthResponse> =>
    fetchJson('/api/v1/health', { signal }),

  getSites: (signal?: AbortSignal): Promise<{ default_site: string; sites: SiteCatalogEntry[] }> =>
    fetchJson('/api/v1/sites', { signal }),

  getRovers: (signal?: AbortSignal): Promise<{ rovers: RoverCatalogEntry[] }> =>
    fetchJson('/api/v1/rovers', { signal }),

  getScene: (siteId: string, epochUtc?: string, signal?: AbortSignal): Promise<SceneMetadata> => {
    const qs = new URLSearchParams();
    if (epochUtc) qs.set('epoch_utc', epochUtc);
    return fetchJson(`/api/v1/scene/${encodeURIComponent(siteId)}?${qs.toString()}`, { signal });
  },

  getEphemeris: (
    siteId: string,
    epochUtc?: string,
    days = 30,
    signal?: AbortSignal
  ): Promise<EphemerisResponse> => {
    const qs = new URLSearchParams({ site: siteId, days: String(days) });
    if (epochUtc) qs.set('epoch_utc', epochUtc);
    return fetchJson(`/api/v1/ephemeris?${qs.toString()}`, { signal });
  },

  getTerrainHeightBinary: async (
    siteId: string,
    stride = 2,
    signal?: AbortSignal
  ): Promise<BinaryHeightData> => {
    const qs = new URLSearchParams({ site: siteId, stride: String(stride) });
    const res = await fetch(`${API_BASE}/api/v1/terrain/height?${qs.toString()}`, { signal });
    if (!res.ok) {
      throw new Error(`Terrain height fetch failed: HTTP ${res.status}`);
    }
    const width = Number(res.headers.get('X-Width') || 0);
    const height = Number(res.headers.get('X-Height') || 0);
    const pixelSizeM = Number(res.headers.get('X-Pixel-Size-M') || 10);
    const zMin = Number(res.headers.get('X-Z-Min') || 0);
    const zMax = Number(res.headers.get('X-Z-Max') || 1);
    const boundsM = JSON.parse(res.headers.get('X-Bounds-Json') || '{"minx":0,"miny":0,"maxx":100,"maxy":100}');
    const buf = await res.arrayBuffer();
    const quantizedU16 = new Uint16Array(buf);
    const elevationsM = new Float32Array(quantizedU16.length);
    const span = Math.max(zMax - zMin, 1e-3);
    for (let i = 0; i < quantizedU16.length; i++) {
      elevationsM[i] = zMin + (quantizedU16[i] / 65535.0) * span;
    }
    return {
      width,
      height,
      stride,
      pixelSizeM,
      zMin,
      zMax,
      boundsM,
      quantizedU16,
      elevationsM,
    };
  },

  terrainLayersUrl: (siteId: string, maxSlopeDeg: number, stride = 2): string => {
    const qs = new URLSearchParams({
      site: siteId,
      stride: String(stride),
      max_slope_deg: maxSlopeDeg.toFixed(1),
    });
    return `${API_BASE}/api/v1/terrain/layers?${qs.toString()}`;
  },

  terrainExposureUrl: (
    siteId: string,
    params: { az?: number; el?: number; epochUtc?: string; manual: boolean; stride?: number }
  ): string => {
    const qs = new URLSearchParams({
      site: siteId,
      stride: String(params.stride ?? 2),
    });
    if (params.manual && params.az !== undefined && params.el !== undefined) {
      qs.set('az', params.az.toFixed(1));
      qs.set('el', params.el.toFixed(2));
    } else if (params.epochUtc) {
      qs.set('epoch_utc', params.epochUtc);
    }
    return `${API_BASE}/api/v1/terrain/exposure?${qs.toString()}`;
  },

  iceRasterUrl: (
    siteId: string,
    cpr: number,
    dop: number,
    prob: number,
    stride = 2
  ): string => {
    const qs = new URLSearchParams({
      site: siteId,
      cpr_threshold: cpr.toFixed(2),
      dop_threshold: dop.toFixed(2),
      prob_threshold: prob.toFixed(2),
      stride: String(stride),
    });
    return `${API_BASE}/api/v1/ice/raster?${qs.toString()}`;
  },

  getIceProbability: (
    siteId: string,
    cprThreshold: number,
    dopThreshold: number,
    probThreshold: number,
    signal?: AbortSignal
  ): Promise<IceProbabilityResponse> => {
    const qs = new URLSearchParams({
      site: siteId,
      cpr_threshold: String(cprThreshold),
      dop_threshold: String(dopThreshold),
      prob_threshold: String(probThreshold),
    });
    return fetchJson(`/api/v1/ice/probability?${qs.toString()}`, { signal });
  },

  getLandingZones: (
    params: {
      siteId: string;
      maxSlopeDeg: number;
      searchRadiusM: number;
      cprThreshold: number;
      dopThreshold: number;
      epochUtc?: string;
      sunAzimuth?: number;
      sunElevation?: number;
      manualSun: boolean;
    },
    signal?: AbortSignal
  ): Promise<LandingZonesResponse> => {
    const qs = new URLSearchParams({
      site: params.siteId,
      max_slope_deg: String(params.maxSlopeDeg),
      search_radius_m: String(params.searchRadiusM),
      cpr_threshold: String(params.cprThreshold),
      dop_threshold: String(params.dopThreshold),
    });
    if (params.manualSun && params.sunAzimuth !== undefined && params.sunElevation !== undefined) {
      qs.set('sun_azimuth_deg', String(params.sunAzimuth));
      qs.set('sun_elevation_deg', String(params.sunElevation));
    } else if (params.epochUtc) {
      qs.set('epoch_utc', params.epochUtc);
    }
    return fetchJson(`/api/v1/hazards/landing-zones?${qs.toString()}`, { signal });
  },

  planPath: (request: PathPlanRequest, signal?: AbortSignal): Promise<PathPlanResponse> =>
    fetchJson('/api/v1/plan', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(request),
      signal,
    }),
};
