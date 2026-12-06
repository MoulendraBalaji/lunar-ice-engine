import { useEffect, useState } from 'react';
import { useMutation, useQuery } from '@tanstack/react-query';
import { api } from '../services/api';
import { useMissionStore } from '../stores/useMissionStore';
import { PathPlanRequest } from '../types';

export function useDebouncedValue<T>(value: T, delayMs = 150): T {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const t = setTimeout(() => setDebounced(value), delayMs);
    return () => clearTimeout(t);
  }, [value, delayMs]);
  return debounced;
}

export function useMissionQueries() {
  const siteId = useMissionStore((s) => s.siteId);
  const epochUtc = useMissionStore((s) => s.epochUtc);
  const manualSunOverride = useMissionStore((s) => s.manualSunOverride);
  const sunAzimuth = useMissionStore((s) => s.sunAzimuth);
  const sunElevation = useMissionStore((s) => s.sunElevation);
  const cprThreshold = useMissionStore((s) => s.cprThreshold);
  const dopThreshold = useMissionStore((s) => s.dopThreshold);
  const probThreshold = useMissionStore((s) => s.probThreshold);
  const maxSlopeDeg = useMissionStore((s) => s.maxSlopeDeg);
  const searchRadiusM = useMissionStore((s) => s.searchRadiusM);

  const dCpr = useDebouncedValue(cprThreshold, 150);
  const dDop = useDebouncedValue(dopThreshold, 150);
  const dProb = useDebouncedValue(probThreshold, 150);
  const dSlope = useDebouncedValue(maxSlopeDeg, 150);
  const dRadius = useDebouncedValue(searchRadiusM, 150);
  const dAz = useDebouncedValue(sunAzimuth, 120);
  const dEl = useDebouncedValue(sunElevation, 120);
  const dEpoch = useDebouncedValue(epochUtc, 150);

  const healthQuery = useQuery({
    queryKey: ['health'],
    queryFn: ({ signal }) => api.getHealth(signal),
    staleTime: 60_000,
  });

  const sitesQuery = useQuery({
    queryKey: ['sites'],
    queryFn: ({ signal }) => api.getSites(signal),
    staleTime: Infinity,
  });

  const roversQuery = useQuery({
    queryKey: ['rovers'],
    queryFn: ({ signal }) => api.getRovers(signal),
    staleTime: Infinity,
  });

  const sceneQuery = useQuery({
    queryKey: ['scene', siteId, dEpoch],
    queryFn: ({ signal }) => api.getScene(siteId, dEpoch, signal),
    staleTime: 30_000,
  });

  const ephemerisQuery = useQuery({
    queryKey: ['ephemeris', siteId, dEpoch],
    queryFn: ({ signal }) => api.getEphemeris(siteId, dEpoch, 30, signal),
    staleTime: 30_000,
  });

  const heightQuery = useQuery({
    queryKey: ['terrain-height', siteId],
    queryFn: ({ signal }) => api.getTerrainHeightBinary(siteId, 2, signal),
    staleTime: Infinity,
  });

  const iceQuery = useQuery({
    queryKey: ['ice-prob', siteId, dCpr, dDop, dProb],
    queryFn: ({ signal }) => api.getIceProbability(siteId, dCpr, dDop, dProb, signal),
    staleTime: 15_000,
  });

  const landingZonesQuery = useQuery({
    queryKey: [
      'landing-zones',
      siteId,
      dSlope,
      dRadius,
      dCpr,
      dDop,
      dEpoch,
      manualSunOverride ? dAz : null,
      manualSunOverride ? dEl : null,
    ],
    queryFn: ({ signal }) =>
      api.getLandingZones(
        {
          siteId,
          maxSlopeDeg: dSlope,
          searchRadiusM: dRadius,
          cprThreshold: dCpr,
          dopThreshold: dDop,
          epochUtc: dEpoch,
          sunAzimuth: dAz,
          sunElevation: dEl,
          manualSun: manualSunOverride,
        },
        signal
      ),
    staleTime: 15_000,
  });

  const planMutation = useMutation({
    mutationFn: (req: PathPlanRequest) => api.planPath(req),
  });

  return {
    healthQuery,
    sitesQuery,
    roversQuery,
    sceneQuery,
    ephemerisQuery,
    heightQuery,
    iceQuery,
    landingZonesQuery,
    planMutation,
    debounced: {
      cprThreshold: dCpr,
      dopThreshold: dDop,
      probThreshold: dProb,
      maxSlopeDeg: dSlope,
      searchRadiusM: dRadius,
      sunAzimuth: dAz,
      sunElevation: dEl,
      epochUtc: dEpoch,
    },
  };
}
