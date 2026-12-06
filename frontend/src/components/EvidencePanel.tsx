import React from 'react';
import { motion } from 'motion/react';
import { Info } from 'lucide-react';
import {
  IceProbabilityResponse,
  IceTarget,
  LandingZone,
  LandingZonesResponse,
  SceneMetadata,
  Waypoint,
} from '../types';
import { useMissionStore } from '../stores/useMissionStore';
import SouthPoleContextMap from '../map/SouthPoleContextMap';

interface EvidencePanelProps {
  scene?: SceneMetadata;
  iceData?: IceProbabilityResponse;
  landingData?: LandingZonesResponse;
  selectedIceTarget: IceTarget | null;
  selectedLandingZone: LandingZone | null;
  waypoints: Waypoint[];
  isLoading: boolean;
}

export default function EvidencePanel({
  scene,
  iceData,
  landingData,
  selectedIceTarget,
  selectedLandingZone,
  waypoints,
  isLoading,
}: EvidencePanelProps) {
  const cprThreshold = useMissionStore((s) => s.cprThreshold);
  const dopThreshold = useMissionStore((s) => s.dopThreshold);
  const probThreshold = useMissionStore((s) => s.probThreshold);
  const maxSlopeDeg = useMissionStore((s) => s.maxSlopeDeg);
  const searchRadiusM = useMissionStore((s) => s.searchRadiusM);

  const setCprThreshold = useMissionStore((s) => s.setCprThreshold);
  const setDopThreshold = useMissionStore((s) => s.setDopThreshold);
  const setProbThreshold = useMissionStore((s) => s.setProbThreshold);
  const setMaxSlopeDeg = useMissionStore((s) => s.setMaxSlopeDeg);
  const setSearchRadiusM = useMissionStore((s) => s.setSearchRadiusM);
  const selectIceTarget = useMissionStore((s) => s.selectIceTarget);
  const selectLandingZone = useMissionStore((s) => s.selectLandingZone);

  const targets = iceData?.targets ?? [];
  const zones = landingData?.zones ?? [];

  return (
    <aside
      aria-label="Scientific Evidence Panel"
      className="w-80 lg:w-96 h-full border-r border-white/10 bg-regolith-surface overflow-y-auto p-4 space-y-5 z-20"
    >
      {/* Provenance & SAR disclaimer */}
      <section className="panel-surface rounded-md p-3 space-y-2">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-medium text-regolith-ink">Polarimetric &amp; Cold-Trap Model</h2>
          <span className="font-data text-xs text-ice">
            {targets.length} candidates
          </span>
        </div>

        <p className="text-xs text-regolith-muted leading-relaxed">
          {iceData?.has_sar
            ? 'Calibrated S-band polarimetric + topographic ML model (P(radar_detectable)).'
            : 'No local DFSAR/Mini-RF GeoTIFF loaded; displaying calibrated LOLA + SPICE cold-trap persistence priors.'}
        </p>

        {/* Threshold Sliders */}
        <div className="space-y-3 pt-1">
          <div>
            <div className="flex justify-between text-xs mb-1">
              <label htmlFor="prob-slider" className="text-regolith-muted">
                Candidate Probability Cutoff
              </label>
              <span className="font-data text-ice">{(probThreshold * 100).toFixed(0)}%</span>
            </div>
            <input
              id="prob-slider"
              type="range"
              min={0.15}
              max={0.85}
              step={0.05}
              value={probThreshold}
              onChange={(e) => setProbThreshold(parseFloat(e.target.value))}
              className="w-full"
            />
          </div>

          {iceData?.has_sar && (
            <>
              <div>
                <div className="flex justify-between text-xs mb-1">
                  <label htmlFor="cpr-slider" className="text-regolith-muted">
                    CPR Sensitivity
                  </label>
                  <span className="font-data text-ice">{cprThreshold.toFixed(2)}</span>
                </div>
                <input
                  id="cpr-slider"
                  type="range"
                  min={0.6}
                  max={1.6}
                  step={0.05}
                  value={cprThreshold}
                  onChange={(e) => setCprThreshold(parseFloat(e.target.value))}
                  className="w-full"
                />
              </div>

              <div>
                <div className="flex justify-between text-xs mb-1">
                  <label htmlFor="dop-slider" className="text-regolith-muted">
                    DoP Ceiling
                  </label>
                  <span className="font-data text-ice">{dopThreshold.toFixed(2)}</span>
                </div>
                <input
                  id="dop-slider"
                  type="range"
                  min={0.04}
                  max={0.3}
                  step={0.01}
                  value={dopThreshold}
                  onChange={(e) => setDopThreshold(parseFloat(e.target.value))}
                  className="w-full"
                />
              </div>
            </>
          )}
        </div>
      </section>

      {/* Candidate Targets & P10-P90 Uncertainty */}
      <section className="panel-surface rounded-md p-3 space-y-2.5">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-medium text-regolith-ink">Candidate Ice Deposits</h2>
          <span
            className="text-xs text-regolith-muted flex items-center gap-1"
            title={iceData?.summary.uncertainty_note}
          >
            <Info className="w-3.5 h-3.5" />
            P10–P90
          </span>
        </div>

        {isLoading ? (
          <div className="space-y-2">
            <div className="h-12 rounded bg-white/5 animate-pulse" />
            <div className="h-12 rounded bg-white/5 animate-pulse" />
          </div>
        ) : targets.length === 0 ? (
          <p className="text-xs text-regolith-muted">
            No candidates exceed current probability cutoff. Lower the threshold to inspect PSR floor priors.
          </p>
        ) : (
          <div className="space-y-1.5">
            {targets.slice(0, 6).map((tgt) => {
              const active = selectedIceTarget?.id === tgt.id;
              return (
                <button
                  key={tgt.id}
                  type="button"
                  onClick={() => selectIceTarget(tgt.id)}
                  className={`w-full text-left p-2.5 rounded border transition-colors relative ${
                    active
                      ? 'border-ice/60 bg-ice/10 text-regolith-ink'
                      : 'border-white/10 hover:border-white/20 text-regolith-muted'
                  }`}
                >
                  {active && (
                    <motion.span
                      layoutId="active-ice-indicator"
                      className="absolute left-0 top-1 bottom-1 w-0.5 bg-ice rounded-full"
                    />
                  )}
                  <div className="flex items-center justify-between text-xs font-medium">
                    <span className="text-regolith-ink">Candidate #{tgt.id}</span>
                    <span className="font-data text-ice">
                      P={(tgt.probability * 100).toFixed(0)}%
                    </span>
                  </div>
                  <div className="flex items-center justify-between text-xs mt-1 font-data">
                    <span>
                      {(tgt.mass_p50_kg / 1e6).toFixed(2)} M kg
                      <span className="text-regolith-muted ml-1">
                        ({(tgt.mass_p10_kg / 1e6).toFixed(1)}–{(tgt.mass_p90_kg / 1e6).toFixed(1)})
                      </span>
                    </span>
                    <span>{tgt.wt_pct_p50.toFixed(1)} wt%</span>
                  </div>
                </button>
              );
            })}
          </div>
        )}

        {/* Subsurface depth strata breakdown for selected target */}
        {selectedIceTarget?.depth_profile && (
          <div className="pt-2 border-t border-white/10 space-y-1.5">
            <div className="flex justify-between text-xs text-regolith-muted">
              <span>Subsurface Profile (Candidate #{selectedIceTarget.id})</span>
              <span className="font-data">
                h ≈ {selectedIceTarget.thickness_m.toFixed(1)} m
              </span>
            </div>
            <div className="space-y-1">
              {selectedIceTarget.depth_profile.map((b) => (
                <div key={b.depth_range_m} className="flex items-center gap-2 text-xs font-data">
                  <span className="w-12 text-regolith-muted">{b.depth_range_m} m</span>
                  <div className="flex-1 h-2 bg-black/30 rounded overflow-hidden">
                    <div
                      className="h-full bg-ice/75"
                      style={{ width: `${Math.min(100, (b.wt_pct / 8) * 100)}%` }}
                    />
                  </div>
                  <span className="w-16 text-right">{b.wt_pct.toFixed(1)} wt%</span>
                </div>
              ))}
            </div>
          </div>
        )}
      </section>

      {/* Terrain Hazards & Landing Corridors */}
      <section className="panel-surface rounded-md p-3 space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-medium text-regolith-ink">Terrain Hazards &amp; Landing</h2>
          <span className="font-data text-xs text-hazard">
            {landingData ? `${landingData.stats.hazardous_pct.toFixed(1)}% steep` : '—'}
          </span>
        </div>

        <div className="space-y-2.5">
          <div>
            <div className="flex justify-between text-xs mb-1">
              <label htmlFor="slope-slider" className="text-regolith-muted">
                Rover Segment Slope Limit
              </label>
              <span className="font-data text-hazard">{maxSlopeDeg.toFixed(1)}°</span>
            </div>
            <input
              id="slope-slider"
              type="range"
              min={6}
              max={24}
              step={0.5}
              value={maxSlopeDeg}
              onChange={(e) => setMaxSlopeDeg(parseFloat(e.target.value))}
              className="w-full"
            />
          </div>

          <div>
            <div className="flex justify-between text-xs mb-1">
              <label htmlFor="radius-slider" className="text-regolith-muted">
                Landing Corridor Radius
              </label>
              <span className="font-data text-sun">{searchRadiusM.toFixed(0)} m</span>
            </div>
            <input
              id="radius-slider"
              type="range"
              min={500}
              max={4000}
              step={100}
              value={searchRadiusM}
              onChange={(e) => setSearchRadiusM(parseFloat(e.target.value))}
              className="w-full"
            />
          </div>
        </div>

        <div className="space-y-1.5">
          {zones.slice(0, 4).map((zone) => {
            const active = selectedLandingZone?.id === zone.id;
            return (
              <button
                key={zone.id}
                type="button"
                onClick={() => selectLandingZone(zone.id)}
                className={`w-full text-left p-2.5 rounded border transition-colors relative ${
                  active
                    ? 'border-sun/60 bg-sun/10 text-regolith-ink'
                    : 'border-white/10 hover:border-white/20 text-regolith-muted'
                }`}
              >
                {active && (
                  <motion.span
                    layoutId="active-lz-indicator"
                    className="absolute left-0 top-1 bottom-1 w-0.5 bg-sun rounded-full"
                  />
                )}
                <div className="flex items-center justify-between text-xs font-medium">
                  <span className="text-regolith-ink">Landing Site #{zone.id}</span>
                  <span className="font-data text-sun">
                    Score {(zone.score * 100).toFixed(0)}%
                  </span>
                </div>
                <div className="flex items-center justify-between text-xs mt-1 font-data">
                  <span>{zone.mean_slope_deg.toFixed(1)}° slope</span>
                  <span>{(zone.illum_fraction * 100).toFixed(0)}% yr lit</span>
                  <span>{zone.earth_los ? 'Earth LOS' : 'Occulted'}</span>
                </div>
              </button>
            );
          })}
        </div>
      </section>

      <SouthPoleContextMap
        siteName={scene?.site_name ?? 'Faustini F2'}
        siteLonlat={scene?.site_lonlat}
        iceTargets={targets}
        landingZones={zones}
        waypoints={waypoints}
      />
    </aside>
  );
}
