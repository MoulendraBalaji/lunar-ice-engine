import { create } from 'zustand';
import { Coordinate2D, LayerVisibility } from '../types';

export type PickMode = 'start' | 'goal' | null;
export type CameraPreset = 'perspective' | 'nadir' | 'target' | 'lander';

interface MissionState {
  siteId: string;
  roverId: string;
  epochUtc: string;
  manualSunOverride: boolean;
  sunAzimuth: number;
  sunElevation: number;

  cprThreshold: number;
  dopThreshold: number;
  probThreshold: number;
  maxSlopeDeg: number;
  searchRadiusM: number;

  w1Distance: number;
  w2Slope: number;
  w3Solar: number;
  allowRechargeWaits: boolean;

  selectedIceTargetId: number | null;
  selectedLandingZoneId: number | null;
  customStart: Coordinate2D | null;
  customGoal: Coordinate2D | null;
  pickMode: PickMode;

  layers: LayerVisibility;
  evidenceOpen: boolean;
  routeOpen: boolean;
  commandPaletteOpen: boolean;
  cameraPreset: CameraPreset;
  cameraRequestNonce: number;
  introComplete: boolean;

  setSiteId: (siteId: string) => void;
  setRoverId: (roverId: string) => void;
  setEpochUtc: (epochUtc: string) => void;
  setManualSun: (az: number, el: number) => void;
  clearManualSun: () => void;
  setCprThreshold: (v: number) => void;
  setDopThreshold: (v: number) => void;
  setProbThreshold: (v: number) => void;
  setMaxSlopeDeg: (v: number) => void;
  setSearchRadiusM: (v: number) => void;
  setW1Distance: (v: number) => void;
  setW2Slope: (v: number) => void;
  setW3Solar: (v: number) => void;
  setAllowRechargeWaits: (v: boolean) => void;
  selectIceTarget: (id: number | null) => void;
  selectLandingZone: (id: number | null) => void;
  setCustomStart: (pt: Coordinate2D | null) => void;
  setCustomGoal: (pt: Coordinate2D | null) => void;
  setPickMode: (mode: PickMode) => void;
  toggleLayer: (key: keyof LayerVisibility) => void;
  setEvidenceOpen: (open: boolean) => void;
  setRouteOpen: (open: boolean) => void;
  setCommandPaletteOpen: (open: boolean) => void;
  triggerCameraPreset: (preset: CameraPreset) => void;
  setIntroComplete: (done: boolean) => void;
}

export const useMissionStore = create<MissionState>((set) => ({
  siteId: 'Faustini_F2_DSC',
  roverId: 'isru_prospector',
  epochUtc: '2026-08-22T00:00:00Z',
  manualSunOverride: false,
  sunAzimuth: 310.0,
  sunElevation: 1.5,

  cprThreshold: 1.0,
  dopThreshold: 0.13,
  probThreshold: 0.45,
  maxSlopeDeg: 12.0,
  searchRadiusM: 2500.0,

  w1Distance: 1.0,
  w2Slope: 0.35,
  w3Solar: 0.55,
  allowRechargeWaits: true,

  selectedIceTargetId: null,
  selectedLandingZoneId: null,
  customStart: null,
  customGoal: null,
  pickMode: null,

  layers: {
    dem: true,
    slopes: false,
    hazards: true,
    iceOverlay: true,
    landingZones: true,
    sunExposure: true,
    sunArc: true,
    coreVolume: true,
    orbiterSwath: false,
    path: true,
    rover: true,
    wireframe: false,
    basemap: true,
  },

  evidenceOpen: true,
  routeOpen: true,
  commandPaletteOpen: false,
  cameraPreset: 'perspective',
  cameraRequestNonce: 0,
  introComplete: false,

  setSiteId: (siteId) =>
    set({
      siteId,
      selectedIceTargetId: null,
      selectedLandingZoneId: null,
      customStart: null,
      customGoal: null,
    }),
  setRoverId: (roverId) => set({ roverId }),
  setEpochUtc: (epochUtc) => set({ epochUtc, manualSunOverride: false }),
  setManualSun: (sunAzimuth, sunElevation) =>
    set({ sunAzimuth, sunElevation, manualSunOverride: true }),
  clearManualSun: () => set({ manualSunOverride: false }),
  setCprThreshold: (cprThreshold) => set({ cprThreshold }),
  setDopThreshold: (dopThreshold) => set({ dopThreshold }),
  setProbThreshold: (probThreshold) => set({ probThreshold }),
  setMaxSlopeDeg: (maxSlopeDeg) => set({ maxSlopeDeg }),
  setSearchRadiusM: (searchRadiusM) => set({ searchRadiusM }),
  setW1Distance: (w1Distance) => set({ w1Distance }),
  setW2Slope: (w2Slope) => set({ w2Slope }),
  setW3Solar: (w3Solar) => set({ w3Solar }),
  setAllowRechargeWaits: (allowRechargeWaits) => set({ allowRechargeWaits }),
  selectIceTarget: (selectedIceTargetId) =>
    set({ selectedIceTargetId, customGoal: null }),
  selectLandingZone: (selectedLandingZoneId) =>
    set({ selectedLandingZoneId, customStart: null }),
  setCustomStart: (customStart) => set({ customStart, pickMode: null }),
  setCustomGoal: (customGoal) => set({ customGoal, pickMode: null }),
  setPickMode: (pickMode) => set({ pickMode }),
  toggleLayer: (key) =>
    set((s) => ({ layers: { ...s.layers, [key]: !s.layers[key] } })),
  setEvidenceOpen: (evidenceOpen) => set({ evidenceOpen }),
  setRouteOpen: (routeOpen) => set({ routeOpen }),
  setCommandPaletteOpen: (commandPaletteOpen) => set({ commandPaletteOpen }),
  triggerCameraPreset: (cameraPreset) =>
    set((s) => ({ cameraPreset, cameraRequestNonce: s.cameraRequestNonce + 1 })),
  setIntroComplete: (introComplete) => set({ introComplete }),
}));
