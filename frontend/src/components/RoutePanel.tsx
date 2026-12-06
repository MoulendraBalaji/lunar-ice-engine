import React from 'react';
import { Crosshair, Info, Navigation, RotateCcw } from 'lucide-react';
import { LayerVisibility, PathPlanResponse, RoverCatalogEntry } from '../types';
import { useMissionStore } from '../stores/useMissionStore';

interface RoutePanelProps {
  rovers: RoverCatalogEntry[];
  plan?: PathPlanResponse;
  isPlanning: boolean;
  planError: string | null;
  onCalculatePlan: () => void;
}

export default function RoutePanel({
  rovers,
  plan,
  isPlanning,
  planError,
  onCalculatePlan,
}: RoutePanelProps) {
  const roverId = useMissionStore((s) => s.roverId);
  const setRoverId = useMissionStore((s) => s.setRoverId);
  const setMaxSlopeDeg = useMissionStore((s) => s.setMaxSlopeDeg);
  const selectLandingZone = useMissionStore((s) => s.selectLandingZone);
  const selectIceTarget = useMissionStore((s) => s.selectIceTarget);
  const epochUtc = useMissionStore((s) => s.epochUtc);
  const setEpochUtc = useMissionStore((s) => s.setEpochUtc);
  const manualSunOverride = useMissionStore((s) => s.manualSunOverride);
  const sunAzimuth = useMissionStore((s) => s.sunAzimuth);
  const sunElevation = useMissionStore((s) => s.sunElevation);
  const setManualSun = useMissionStore((s) => s.setManualSun);
  const clearManualSun = useMissionStore((s) => s.clearManualSun);

  const w1Distance = useMissionStore((s) => s.w1Distance);
  const w2Slope = useMissionStore((s) => s.w2Slope);
  const w3Solar = useMissionStore((s) => s.w3Solar);
  const allowRechargeWaits = useMissionStore((s) => s.allowRechargeWaits);
  const setW1Distance = useMissionStore((s) => s.setW1Distance);
  const setW2Slope = useMissionStore((s) => s.setW2Slope);
  const setW3Solar = useMissionStore((s) => s.setW3Solar);
  const setAllowRechargeWaits = useMissionStore((s) => s.setAllowRechargeWaits);

  const customStart = useMissionStore((s) => s.customStart);
  const customGoal = useMissionStore((s) => s.customGoal);
  const pickMode = useMissionStore((s) => s.pickMode);
  const setPickMode = useMissionStore((s) => s.setPickMode);
  const setCustomStart = useMissionStore((s) => s.setCustomStart);
  const setCustomGoal = useMissionStore((s) => s.setCustomGoal);

  const layers = useMissionStore((s) => s.layers);
  const toggleLayer = useMissionStore((s) => s.toggleLayer);

  const activeRover = rovers.find((r) => r.rover_id === roverId);

  // Epoch scrubber: days offset from 2026-01-01 across 2026-2030 (1826 days)
  const epochOriginMs = Date.UTC(2026, 0, 1, 0, 0, 0);
  const currentMs = Date.parse(epochUtc) || epochOriginMs;
  const dayOffset = Math.max(0, Math.min(1826, Math.round((currentMs - epochOriginMs) / 86400000)));

  const handleDayScrub = (days: number) => {
    const d = new Date(epochOriginMs + days * 86400000);
    setEpochUtc(d.toISOString().slice(0, 19) + 'Z');
  };

  return (
    <aside
      aria-label="Route & Mission Planning Panel"
      className="w-80 lg:w-96 h-full border-l border-white/10 bg-regolith-surface overflow-y-auto p-4 flex flex-col justify-between gap-4 z-20"
    >
      <div className="space-y-4">
        {/* Rover Hardware Profile */}
        <section className="panel-surface rounded-md p-3 space-y-2.5">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-medium text-regolith-ink">Rover Profile</h2>
            <span
              className="text-xs text-regolith-muted flex items-center gap-1"
              title={activeRover?.mass_source || 'Rover engineering parameters'}
            >
              <Info className="w-3.5 h-3.5" />
              Specs
            </span>
          </div>

          <label className="block">
            <span className="sr-only">Rover Preset</span>
            <select
              aria-label="Rover Preset"
              value={roverId}
              onChange={(e) => {
                const nextId = e.target.value;
                setRoverId(nextId);
                const r = rovers.find((item) => item.rover_id === nextId);
                if (r) setMaxSlopeDeg(r.max_slope_deg);
              }}
              className="w-full bg-regolith-bg text-regolith-ink border border-white/15 rounded px-2.5 py-1.5 text-xs"
            >
              {rovers.map((r) => (
                <option key={r.rover_id} value={r.rover_id}>
                  {r.name} ({r.mass_kg} kg · {r.battery_capacity_wh} Wh)
                </option>
              ))}
            </select>
          </label>

          {activeRover && (
            <div className="grid grid-cols-3 gap-2 pt-1 text-xs font-data">
              <div className="bg-regolith-bg rounded p-2 border border-white/5">
                <div className="text-regolith-muted">Speed</div>
                <div className="text-regolith-ink mt-0.5">{activeRover.nominal_speed_ms} m/s</div>
              </div>
              <div className="bg-regolith-bg rounded p-2 border border-white/5">
                <div className="text-regolith-muted">Reserve</div>
                <div className="text-sun mt-0.5">{activeRover.reserve_soc_pct}% SoC</div>
              </div>
              <div className="bg-regolith-bg rounded p-2 border border-white/5">
                <div className="text-regolith-muted">PSR Limit</div>
                <div className="text-ice mt-0.5">
                  {(activeRover.psr_dwell_limit_s / 3600).toFixed(1)} h
                </div>
              </div>
            </div>
          )}
        </section>

        {/* SPICE Epoch Scrubber & Solar Override */}
        <section className="panel-surface rounded-md p-3 space-y-2.5">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-medium text-regolith-ink">SPICE Ephemeris (2026–2030)</h2>
            {manualSunOverride && (
              <button
                type="button"
                onClick={clearManualSun}
                className="text-xs text-sun hover:underline flex items-center gap-1"
              >
                <RotateCcw className="w-3 h-3" />
                Sync SPICE
              </button>
            )}
          </div>

          <div>
            <div className="flex justify-between text-xs mb-1">
              <label htmlFor="epoch-scrubber" className="text-regolith-muted">
                Mission Epoch
              </label>
              <span className="font-data text-sun">{epochUtc.slice(0, 10)}</span>
            </div>
            <input
              id="epoch-scrubber"
              type="range"
              min={0}
              max={1826}
              step={1}
              value={dayOffset}
              onChange={(e) => handleDayScrub(parseInt(e.target.value, 10))}
              className="w-full"
            />
          </div>

          <div className="grid grid-cols-2 gap-2 pt-1">
            <div>
              <div className="flex justify-between text-xs mb-1">
                <label htmlFor="az-slider" className="text-regolith-muted">Azimuth</label>
                <span className="font-data text-regolith-ink">{sunAzimuth.toFixed(0)}°</span>
              </div>
              <input
                id="az-slider"
                type="range"
                min={0}
                max={360}
                step={2}
                value={sunAzimuth}
                onChange={(e) => setManualSun(parseFloat(e.target.value), sunElevation)}
                className="w-full"
              />
            </div>
            <div>
              <div className="flex justify-between text-xs mb-1">
                <label htmlFor="el-slider" className="text-regolith-muted">Elev</label>
                <span className="font-data text-regolith-ink">{sunElevation.toFixed(1)}°</span>
              </div>
              <input
                id="el-slider"
                type="range"
                min={-1.5}
                max={6.0}
                step={0.1}
                value={sunElevation}
                onChange={(e) => setManualSun(sunAzimuth, parseFloat(e.target.value))}
                className="w-full"
              />
            </div>
          </div>
        </section>

        {/* Energy Planner Weights & Interactive Terrain Pin Picking */}
        <section className="panel-surface rounded-md p-3 space-y-2.5">
          <h2 className="text-sm font-medium text-regolith-ink">Energy-Optimal Planner</h2>

          <div className="grid grid-cols-2 gap-2">
            <button
              type="button"
              onClick={() => setPickMode(pickMode === 'start' ? null : 'start')}
              className={`px-2.5 py-1.5 rounded border text-xs flex items-center justify-center gap-1.5 ${
                pickMode === 'start'
                  ? 'border-sun bg-sun/15 text-sun'
                  : 'border-white/15 hover:bg-white/5 text-regolith-ink'
              }`}
            >
              <Crosshair className="w-3.5 h-3.5" />
              {customStart ? 'Start Pinned' : 'Pick Start'}
            </button>
            <button
              type="button"
              onClick={() => setPickMode(pickMode === 'goal' ? null : 'goal')}
              className={`px-2.5 py-1.5 rounded border text-xs flex items-center justify-center gap-1.5 ${
                pickMode === 'goal'
                  ? 'border-ice bg-ice/15 text-ice'
                  : 'border-white/15 hover:bg-white/5 text-regolith-ink'
              }`}
            >
              <Crosshair className="w-3.5 h-3.5" />
              {customGoal ? 'Goal Pinned' : 'Pick Goal'}
            </button>
          </div>
          {(customStart || customGoal) && (
            <button
              type="button"
              onClick={() => {
                setCustomStart(null);
                setCustomGoal(null);
              }}
              className="text-xs text-regolith-muted hover:text-regolith-ink underline"
            >
              Clear custom terrain pins
            </button>
          )}

          <div className="space-y-2 pt-1">
            <div>
              <div className="flex justify-between text-xs mb-0.5">
                <label htmlFor="w1-slider" className="text-regolith-muted">Energy Weight</label>
                <span className="font-data">{w1Distance.toFixed(2)}</span>
              </div>
              <input
                id="w1-slider"
                type="range"
                min={0.2}
                max={3.0}
                step={0.1}
                value={w1Distance}
                onChange={(e) => setW1Distance(parseFloat(e.target.value))}
                className="w-full"
              />
            </div>
            <div>
              <div className="flex justify-between text-xs mb-0.5">
                <label htmlFor="w2-slider" className="text-regolith-muted">Slope Grade Weight</label>
                <span className="font-data">{w2Slope.toFixed(2)}</span>
              </div>
              <input
                id="w2-slider"
                type="range"
                min={0}
                max={2.0}
                step={0.05}
                value={w2Slope}
                onChange={(e) => setW2Slope(parseFloat(e.target.value))}
                className="w-full"
              />
            </div>
            <div>
              <div className="flex justify-between text-xs mb-0.5">
                <label htmlFor="w3-slider" className="text-regolith-muted">Shadow Avoidance</label>
                <span className="font-data">{w3Solar.toFixed(2)}</span>
              </div>
              <input
                id="w3-slider"
                type="range"
                min={0}
                max={2.0}
                step={0.05}
                value={w3Solar}
                onChange={(e) => setW3Solar(parseFloat(e.target.value))}
                className="w-full"
              />
            </div>
            <label className="flex items-center gap-2 text-xs text-regolith-muted pt-1 cursor-pointer">
              <input
                type="checkbox"
                checked={allowRechargeWaits}
                onChange={(e) => setAllowRechargeWaits(e.target.checked)}
              />
              Insert sunlit recharge waits if SoC &lt; reserve
            </label>
          </div>
        </section>

        {/* Stage Layer Toggles */}
        <section className="panel-surface rounded-md p-3 space-y-2">
          <h2 className="text-sm font-medium text-regolith-ink">Stage Layers</h2>
          <div className="grid grid-cols-2 gap-1.5">
            {(
              [
                ['hazards', 'Slope Hazards'],
                ['slopes', 'Slope Map'],
                ['iceOverlay', 'Ice Candidates'],
                ['sunExposure', 'Horizon Shadows'],
                ['sunArc', 'Sun Path Arc'],
                ['coreVolume', 'Core Volume'],
                ['orbiterSwath', 'Orbiter Swath'],
                ['landingZones', 'Landing Sites'],
                ['path', 'Traverse Path'],
                ['wireframe', 'Mesh Wireframe'],
              ] as [keyof LayerVisibility, string][]
            ).map(([key, label]) => {
              const active = layers[key];
              return (
                <button
                  key={key}
                  type="button"
                  onClick={() => toggleLayer(key)}
                  aria-pressed={active}
                  className={`px-2.5 py-1.5 rounded border text-xs text-left transition-colors ${
                    active
                      ? 'border-white/30 bg-white/10 text-regolith-ink font-medium'
                      : 'border-white/5 text-regolith-muted hover:text-regolith-ink'
                  }`}
                >
                  {label}
                </button>
              );
            })}
          </div>
        </section>

        {/* Feasibility / Plan Summary Alert */}
        {plan && !plan.stats.feasible && (
          <div className="rounded border border-hazard/50 bg-hazard/10 p-3 text-xs text-hazard space-y-1">
            <div className="font-medium">Mission Infeasible</div>
            <p>{plan.stats.infeasible_reason}</p>
          </div>
        )}
        {planError && (
          <div className="rounded border border-hazard/50 bg-hazard/10 p-3 text-xs text-hazard space-y-2">
            <div>{planError}</div>
            <button
              type="button"
              onClick={() => {
                selectLandingZone(null);
                selectIceTarget(null);
                setCustomStart(null);
                setCustomGoal(null);
                setMaxSlopeDeg(Math.max(activeRover?.max_slope_deg ?? 15.0, 15.0));
                setTimeout(onCalculatePlan, 180);
              }}
              className="px-2.5 py-1 rounded border border-white/20 bg-regolith-bg text-regolith-ink hover:bg-white/10"
            >
              Auto-Select Reachable Route (15° Limit)
            </button>
          </div>
        )}
      </div>

      {/* Execute Route Plan CTA */}
      <button
        type="button"
        onClick={onCalculatePlan}
        disabled={isPlanning}
        className="w-full py-2.5 px-4 rounded font-medium text-sm flex items-center justify-center gap-2 transition-colors bg-regolith-ink text-regolith-bg hover:opacity-90 disabled:opacity-50"
      >
        <Navigation className="w-4 h-4" />
        {isPlanning ? 'Planning Route…' : 'Compute Energy Route'}
      </button>
    </aside>
  );
}
