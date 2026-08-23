import React, { useState, useEffect, useCallback } from 'react';
import { api } from './services/api';
import {
  HealthResponse,
  IceTarget,
  LandingZone,
  LayerVisibility,
  PathPlanResponse,
  TerrainGridResponse,
  Waypoint,
} from './types';
import Header from './components/Header';
import ControlSidebar from './components/ControlSidebar';
import TelemetryHUD from './components/TelemetryHUD';
import TraversalChart from './components/TraversalChart';
import LunarMap from './map/LunarMap';
import { useRoverAnimation } from './hooks/useRoverAnimation';
import { Sparkles, AlertTriangle, CheckCircle } from 'lucide-react';

export default function App() {
  // System Health
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [loadingInitial, setLoadingInitial] = useState<boolean>(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  // Map and Science Data
  const [terrain, setTerrain] = useState<TerrainGridResponse | null>(null);
  const [iceTargets, setIceTargets] = useState<IceTarget[]>([]);
  const [landingZones, setLandingZones] = useState<LandingZone[]>([]);
  const [selectedLandingZone, setSelectedLandingZone] = useState<LandingZone | null>(null);
  const [selectedIceTarget, setSelectedIceTarget] = useState<IceTarget | null>(null);

  // Path & Waypoints
  const [pathPlan, setPathPlan] = useState<PathPlanResponse | null>(null);
  const [waypoints, setWaypoints] = useState<Waypoint[]>([]);
  const [isCalculatingPath, setIsCalculatingPath] = useState<boolean>(false);

  // Control Parameters
  const [cprThreshold, setCprThreshold] = useState<number>(1.0);
  const [dopThreshold, setDopThreshold] = useState<number>(0.13);
  const [maxSlopeDeg, setMaxSlopeDeg] = useState<number>(10.0);
  const [searchRadiusM, setSearchRadiusM] = useState<number>(2000.0);
  const [w1Distance, setW1Distance] = useState<number>(1.0);
  const [w2Slope, setW2Slope] = useState<number>(0.35);
  const [w3Solar, setW3Solar] = useState<number>(0.55);
  const [sunAzimuth, setSunAzimuth] = useState<number>(310.0);
  const [sunElevation, setSunElevation] = useState<number>(1.5);

  // Layer Visibility
  const [layers, setLayers] = useState<LayerVisibility>({
    dem: true,
    slopes: false,
    hazards: true,
    iceOverlay: true,
    landingZones: true,
    sunExposure: false,
    path: true,
    rover: true,
    wireframe: false,
    basemap: true,
  });

  const toggleLayer = (layerKey: keyof LayerVisibility) => {
    setLayers((prev) => ({ ...prev, [layerKey]: !prev[layerKey] }));
  };

  // Traversal Animation Hook
  const {
    isPlaying,
    playbackSpeed,
    currentIndex,
    progress,
    currentWaypoint,
    play,
    pause,
    reset,
    seek,
    seekProgress,
    setPlaybackSpeed,
  } = useRoverAnimation({ waypoints, initialSpeed: 5 });

  // Initial Load: Fetch Health, Terrain, Ice Targets & Landing Zones
  const loadInitialData = useCallback(async () => {
    try {
      setLoadingInitial(true);
      setErrorMsg(null);

      // Check health
      const h = await api.getHealth();
      setHealth(h);

      // Fetch terrain grid
      const terr = await api.getTerrainGrid(2, true, sunAzimuth, sunElevation);
      setTerrain(terr);

      // Fetch ice targets
      const iceRes = await api.getIceTargets(cprThreshold, dopThreshold);
      const targets = (iceRes.features || [])
        .filter((f) => f.properties?.center)
        .map((f) => ({
          id: f.properties.id,
          center: { x: f.properties.center.x, y: f.properties.center.y },
          lonlat: [f.properties.lonlat[0], f.properties.lonlat[1]] as [number, number],
          area_m2: f.properties.area_m2,
          mean_cpr: f.properties.mean_cpr,
          mean_dop: f.properties.mean_dop,
          confidence: f.properties.confidence,
          thickness_m: f.properties.thickness_m,
          volume_m3: f.properties.volume_m3,
          mass_kg: f.properties.mass_kg,
        }));
      setIceTargets(targets);
      if (targets.length > 0) {
        setSelectedIceTarget(targets[0]);
      }

      // Fetch landing zones
      const lzRes = await api.getLandingZones(
        maxSlopeDeg,
        searchRadiusM,
        cprThreshold,
        dopThreshold,
        sunAzimuth,
        sunElevation
      );
      setLandingZones(lzRes.zones || []);
      if (lzRes.zones && lzRes.zones.length > 0) {
        setSelectedLandingZone(lzRes.zones[0]);
      }
    } catch (err: any) {
      console.error('Failed to load initial mission data:', err);
      setErrorMsg(err?.message || 'Error connecting to Vidura Conscience backend.');
    } finally {
      setLoadingInitial(false);
    }
  }, []);

  useEffect(() => {
    loadInitialData();
  }, [loadInitialData]);

  // Execute A* Path Planning
  const calculatePath = async () => {
    try {
      setIsCalculatingPath(true);
      setErrorMsg(null);

      const request = {
        start: selectedLandingZone ? selectedLandingZone.center : undefined,
        target: selectedIceTarget ? selectedIceTarget.center : undefined,
        w1_distance: w1Distance,
        w2_slope: w2Slope,
        w3_solar: w3Solar,
        max_slope_deg: maxSlopeDeg,
        cpr_threshold: cprThreshold,
        dop_threshold: dopThreshold,
        sun_azimuth_deg: sunAzimuth,
        sun_elevation_deg: sunElevation,
      };

      const plan = await api.planPath(request);
      setPathPlan(plan);
      setWaypoints(plan.waypoints);
      reset();
    } catch (err: any) {
      console.error('Path planning failed:', err);
      setErrorMsg(err?.response?.data?.detail || err?.message || 'A* Traversal calculation failed.');
    } finally {
      setIsCalculatingPath(false);
    }
  };

  // Trigger path calculation automatically once initial targets and landing zones are loaded
  useEffect(() => {
    if (!loadingInitial && landingZones.length > 0 && iceTargets.length > 0 && waypoints.length === 0) {
      calculatePath();
    }
  }, [loadingInitial, landingZones.length, iceTargets.length]);

  return (
    <div className="flex flex-col w-screen h-screen bg-space-950 text-slate-100 overflow-hidden select-none">
      {/* Top ISRO Status Header */}
      <Header health={health} />

      {/* Main Mission Control Workspace */}
      <div className="flex flex-1 relative overflow-hidden">
        {/* Left Interactive Control Sidebar */}
        <ControlSidebar
          cprThreshold={cprThreshold}
          dopThreshold={dopThreshold}
          maxSlopeDeg={maxSlopeDeg}
          searchRadiusM={searchRadiusM}
          w1Distance={w1Distance}
          w2Slope={w2Slope}
          w3Solar={w3Solar}
          sunAzimuth={sunAzimuth}
          sunElevation={sunElevation}
          onCprChange={setCprThreshold}
          onDopChange={setDopThreshold}
          onSlopeChange={setMaxSlopeDeg}
          onSearchRadiusChange={setSearchRadiusM}
          onW1Change={setW1Distance}
          onW2Change={setW2Slope}
          onW3Change={setW3Solar}
          onSunAzimuthChange={setSunAzimuth}
          onSunElevationChange={setSunElevation}
          layers={layers}
          onToggleLayer={toggleLayer}
          iceTargets={iceTargets}
          landingZones={landingZones}
          selectedLandingZone={selectedLandingZone}
          selectedIceTarget={selectedIceTarget}
          onSelectLandingZone={setSelectedLandingZone}
          onSelectIceTarget={setSelectedIceTarget}
          onCalculatePath={calculatePath}
          isCalculating={isCalculatingPath}
        />

        {/* Center/Right 3D Lunar Visualization Canvas */}
        <div className="flex-1 relative flex flex-col justify-between overflow-hidden">
          {/* 3D WebGL Canvas */}
          <div className="absolute inset-0 z-0">
            <LunarMap
              terrain={terrain}
              iceTargets={iceTargets}
              landingZones={landingZones}
              selectedLandingZone={selectedLandingZone}
              selectedIceTarget={selectedIceTarget}
              onSelectLandingZone={setSelectedLandingZone}
              onSelectIceTarget={setSelectedIceTarget}
              waypoints={waypoints}
              currentWaypointIndex={currentIndex}
              layers={layers}
              sunAzimuth={sunAzimuth}
              sunElevation={sunElevation}
              isPlaying={isPlaying}
              playbackSpeed={playbackSpeed}
              onWaypointChange={seek}
            />
          </div>

          {/* Floating Top Telemetry Overlay */}
          <div className="relative z-10 p-4 max-w-7xl mx-auto w-full">
            <TelemetryHUD
              currentWaypoint={currentWaypoint}
              currentIndex={currentIndex}
              totalWaypoints={waypoints.length}
              progress={progress}
              isPlaying={isPlaying}
              playbackSpeed={playbackSpeed}
              planStats={pathPlan ? pathPlan.stats : null}
              onPlay={play}
              onPause={pause}
              onReset={reset}
              onSeekProgress={seekProgress}
              onSpeedChange={setPlaybackSpeed}
            />
          </div>

          {/* Floating Bottom Recharts Telemetry Profiles */}
          <div className="relative z-10 p-4 max-w-7xl mx-auto w-full">
            <TraversalChart
              waypoints={waypoints}
              currentIndex={currentIndex}
              onSeekIndex={seek}
            />
          </div>

          {/* Error Notification Toast */}
          {errorMsg && (
            <div className="absolute top-6 left-1/2 -translate-x-1/2 z-50 bg-hazard-red/90 text-white px-4 py-2.5 rounded-lg shadow-glow-red flex items-center gap-2 text-xs font-mono-tech backdrop-blur-md animate-bounce">
              <AlertTriangle className="w-4 h-4" />
              <span>{errorMsg}</span>
              <button
                onClick={() => setErrorMsg(null)}
                className="ml-2 font-bold hover:opacity-80"
              >
                ✕
              </button>
            </div>
          )}

          {/* Initial Loading Overlay */}
          {loadingInitial && (
            <div className="absolute inset-0 z-40 bg-space-950/90 backdrop-blur-xl flex flex-col items-center justify-center gap-4 text-center">
              <div className="w-12 h-12 rounded-full border-4 border-cyan-glow/30 border-t-cyan-glow animate-spin shadow-glow-cyan" />
              <div className="font-mono-tech space-y-1">
                <h3 className="text-base font-bold text-slate-100">
                  INGESTING CHANDRAYAAN-2 SAR &amp; DEM DATASETS
                </h3>
                <p className="text-xs text-slate-400">
                  Bootstrapping polar stereographic Stokes cubes &amp; surface hazard maps...
                </p>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
