import React, { Suspense, lazy, useEffect, useMemo } from 'react';
import { api } from './services/api';
import { useMissionStore } from './stores/useMissionStore';
import { useMissionQueries } from './hooks/useMissionQueries';
import { useRoverAnimation } from './hooks/useRoverAnimation';
import Header from './components/Header';
import EvidencePanel from './components/EvidencePanel';
import RoutePanel from './components/RoutePanel';
import TelemetryHUD from './components/TelemetryHUD';
import CommandPalette from './components/CommandPalette';
import LunarMap from './map/LunarMap';

const TraversalChart = lazy(() => import('./components/TraversalChart'));
const GlobeIntro = lazy(() => import('./components/GlobeIntro'));

export default function App() {
  const siteId = useMissionStore((s) => s.siteId);
  const manualSunOverride = useMissionStore((s) => s.manualSunOverride);
  const selectedIceTargetId = useMissionStore((s) => s.selectedIceTargetId);
  const selectedLandingZoneId = useMissionStore((s) => s.selectedLandingZoneId);
  const customStart = useMissionStore((s) => s.customStart);
  const customGoal = useMissionStore((s) => s.customGoal);
  const pickMode = useMissionStore((s) => s.pickMode);
  const layers = useMissionStore((s) => s.layers);
  const evidenceOpen = useMissionStore((s) => s.evidenceOpen);
  const routeOpen = useMissionStore((s) => s.routeOpen);
  const cameraPreset = useMissionStore((s) => s.cameraPreset);
  const cameraRequestNonce = useMissionStore((s) => s.cameraRequestNonce);
  const introComplete = useMissionStore((s) => s.introComplete);

  const selectIceTarget = useMissionStore((s) => s.selectIceTarget);
  const selectLandingZone = useMissionStore((s) => s.selectLandingZone);
  const setCustomStart = useMissionStore((s) => s.setCustomStart);
  const setCustomGoal = useMissionStore((s) => s.setCustomGoal);
  const setPickMode = useMissionStore((s) => s.setPickMode);
  const triggerCameraPreset = useMissionStore((s) => s.triggerCameraPreset);
  const setIntroComplete = useMissionStore((s) => s.setIntroComplete);

  const {
    healthQuery,
    sitesQuery,
    roversQuery,
    sceneQuery,
    ephemerisQuery,
    heightQuery,
    iceQuery,
    landingZonesQuery,
    planMutation,
    debounced,
  } = useMissionQueries();

  const iceTargets = iceQuery.data?.targets ?? [];
  const landingZones = landingZonesQuery.data?.zones ?? [];

  const selectedIceTarget = useMemo(
    () => iceTargets.find((t) => t.id === selectedIceTargetId) ?? iceTargets[0] ?? null,
    [iceTargets, selectedIceTargetId]
  );

  const selectedLandingZone = useMemo(
    () => landingZones.find((z) => z.id === selectedLandingZoneId) ?? landingZones[0] ?? null,
    [landingZones, selectedLandingZoneId]
  );

  const activeSunAz = manualSunOverride
    ? debounced.sunAzimuth
    : sceneQuery.data?.sun_azimuth_deg ?? 310.0;
  const activeSunEl = manualSunOverride
    ? debounced.sunElevation
    : sceneQuery.data?.sun_elevation_deg ?? 1.5;

  const layersUrl = api.terrainLayersUrl(siteId, debounced.maxSlopeDeg, 2);
  const exposureUrl = api.terrainExposureUrl(siteId, {
    az: activeSunAz,
    el: activeSunEl,
    epochUtc: debounced.epochUtc,
    manual: manualSunOverride,
    stride: 2,
  });
  const iceUrl = api.iceRasterUrl(
    siteId,
    debounced.cprThreshold,
    debounced.dopThreshold,
    debounced.probThreshold,
    2
  );

  const planData = planMutation.data;
  const waypoints = planData?.waypoints ?? [];

  const {
    isPlaying,
    playbackSpeed,
    currentIndex,
    progress,
    currentWaypoint,
    simTimeRef,
    isPlayingRef,
    speedRef,
    play,
    pause,
    reset,
    seek,
    seekProgress,
    setPlaybackSpeed,
  } = useRoverAnimation({ waypoints, initialSpeed: 25 });

  const handleCalculatePlan = () => {
    const st = useMissionStore.getState();
    const curZones = landingZonesQuery.data?.zones ?? [];
    const curTargets = iceQuery.data?.targets ?? [];
    const selZone = curZones.find((z) => z.id === st.selectedLandingZoneId);
    const selTarget = curTargets.find((t) => t.id === st.selectedIceTargetId);

    planMutation.mutate({
      site: st.siteId,
      rover_id: st.roverId,
      start: st.customStart ?? (st.selectedLandingZoneId !== null ? selZone?.center : undefined),
      target: st.customGoal ?? (st.selectedIceTargetId !== null ? selTarget?.center : undefined),
      w1_distance: st.w1Distance,
      w2_slope: st.w2Slope,
      w3_solar: st.w3Solar,
      max_slope_deg: st.maxSlopeDeg,
      cpr_threshold: st.cprThreshold,
      dop_threshold: st.dopThreshold,
      epoch_utc: st.manualSunOverride ? undefined : st.epochUtc,
      sun_azimuth_deg: st.manualSunOverride ? st.sunAzimuth : undefined,
      sun_elevation_deg: st.manualSunOverride ? st.sunElevation : undefined,
      allow_recharge_waits: st.allowRechargeWaits,
    });
  };

  // Auto-plan once site scene + landing zones + ice targets are ready
  useEffect(() => {
    if (
      heightQuery.data &&
      landingZones.length > 0 &&
      iceTargets.length > 0 &&
      !planMutation.data &&
      !planMutation.isPending &&
      !planMutation.isError
    ) {
      handleCalculatePlan();
    }
  }, [heightQuery.data, landingZones.length, iceTargets.length, siteId]);

  useEffect(() => {
    if (planData) reset();
  }, [planData, reset]);

  // Escape exits terrain pick mode; Space toggles playback
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && pickMode) setPickMode(null);
      if (e.code === 'Space' && document.activeElement === document.body) {
        e.preventDefault();
        if (isPlaying) pause();
        else play();
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [pickMode, setPickMode, isPlaying, pause, play]);

  const handlePickCoordinate = (pt: { x: number; y: number }) => {
    if (pickMode === 'start') setCustomStart(pt);
    else if (pickMode === 'goal') setCustomGoal(pt);
  };

  return (
    <div className="flex flex-col w-screen h-screen bg-regolith-bg text-regolith-ink overflow-hidden">
      <Header
        health={healthQuery.data}
        scene={sceneQuery.data}
        sites={sitesQuery.data?.sites ?? []}
      />

      <main className="flex flex-1 min-h-0 relative overflow-hidden">
        {evidenceOpen && (
          <EvidencePanel
            scene={sceneQuery.data}
            iceData={iceQuery.data}
            landingData={landingZonesQuery.data}
            selectedIceTarget={selectedIceTarget}
            selectedLandingZone={selectedLandingZone}
            waypoints={waypoints}
            isLoading={iceQuery.isLoading || landingZonesQuery.isLoading}
          />
        )}

        {/* Center 3D Terrain Stage */}
        <section
          aria-label="3D Lunar Terrain Stage"
          className="flex-1 relative flex flex-col justify-between min-w-0 overflow-hidden"
        >
          <div className="absolute inset-0">
            <LunarMap
              heightData={heightQuery.data}
              layersUrl={layersUrl}
              exposureUrl={exposureUrl}
              iceUrl={iceUrl}
              arc={ephemerisQuery.data?.arc ?? []}
              iceTargets={iceTargets}
              landingZones={landingZones}
              selectedLandingZone={selectedLandingZone}
              selectedIceTarget={selectedIceTarget}
              customStart={customStart}
              customGoal={customGoal}
              pickMode={pickMode}
              onPickCoordinate={handlePickCoordinate}
              onSelectLandingZone={(id) => selectLandingZone(id)}
              onSelectIceTarget={(id) => selectIceTarget(id)}
              waypoints={waypoints}
              layers={layers}
              maxSlopeDeg={debounced.maxSlopeDeg}
              sunAzimuth={activeSunAz}
              sunElevation={activeSunEl}
              earthAzimuth={sceneQuery.data?.earth_azimuth_deg ?? 0}
              earthElevation={sceneQuery.data?.earth_elevation_deg ?? 3}
              isPlaying={isPlaying}
              simTimeRef={simTimeRef}
              isPlayingRef={isPlayingRef}
              speedRef={speedRef}
              cameraPreset={cameraPreset}
              cameraRequestNonce={cameraRequestNonce}
            />
          </div>

          {/* Camera Preset Bar */}
          <div className="relative z-10 p-3 flex items-start justify-between pointer-events-none">
            <div className="flex-1 max-w-4xl">
              <TelemetryHUD
                currentWaypoint={currentWaypoint}
                currentIndex={currentIndex}
                totalWaypoints={waypoints.length}
                progress={progress}
                isPlaying={isPlaying}
                playbackSpeed={playbackSpeed}
                planStats={planData?.stats ?? null}
                onPlay={play}
                onPause={pause}
                onReset={reset}
                onSeekProgress={seekProgress}
                onSpeedChange={setPlaybackSpeed}
              />
            </div>

            <div className="hidden md:flex flex-col gap-1.5 ml-3 pointer-events-auto">
              {(
                [
                  ['perspective', '3D Orbit'],
                  ['nadir', 'Nadir'],
                  ['target', 'Target'],
                  ['lander', 'Lander'],
                ] as const
              ).map(([preset, label]) => (
                <button
                  key={preset}
                  type="button"
                  onClick={() => triggerCameraPreset(preset)}
                  className="px-2.5 py-1 rounded panel-surface hover:bg-white/10 text-xs text-regolith-ink"
                >
                  {label}
                </button>
              ))}
            </div>
          </div>

          {/* Bottom Traverse Chart */}
          <div className="relative z-10 p-3 max-w-4xl pointer-events-none">
            <Suspense fallback={null}>
              <TraversalChart
                waypoints={waypoints}
                currentIndex={currentIndex}
                maxSlopeDeg={debounced.maxSlopeDeg}
                reserveSocPct={planData?.stats.reserve_soc_pct ?? 20}
                onSeekIndex={seek}
              />
            </Suspense>
          </div>

          {!introComplete && (
            <Suspense fallback={null}>
              <GlobeIntro
                siteName={sceneQuery.data?.site_name ?? 'Faustini F2'}
                siteLonlat={sceneQuery.data?.site_lonlat ?? [82.31, -87.39]}
                sunAzimuthDeg={activeSunAz}
                onComplete={() => setIntroComplete(true)}
              />
            </Suspense>
          )}
        </section>

        {routeOpen && (
          <RoutePanel
            rovers={roversQuery.data?.rovers ?? []}
            plan={planData}
            isPlanning={planMutation.isPending}
            planError={planMutation.isError ? (planMutation.error as Error)?.message : null}
            onCalculatePlan={handleCalculatePlan}
          />
        )}
      </main>

      <CommandPalette
        sites={sitesQuery.data?.sites ?? []}
        rovers={roversQuery.data?.rovers ?? []}
        onRecalculate={handleCalculatePlan}
      />
    </div>
  );
}
