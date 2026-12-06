import React from 'react';
import { Command, PanelLeft, PanelRight } from 'lucide-react';
import { HealthResponse, SceneMetadata, SiteCatalogEntry } from '../types';
import { useMissionStore } from '../stores/useMissionStore';

interface HeaderProps {
  health?: HealthResponse;
  scene?: SceneMetadata;
  sites: SiteCatalogEntry[];
}

export default function Header({ health, scene, sites }: HeaderProps) {
  const siteId = useMissionStore((s) => s.siteId);
  const setSiteId = useMissionStore((s) => s.setSiteId);
  const epochUtc = useMissionStore((s) => s.epochUtc);
  const evidenceOpen = useMissionStore((s) => s.evidenceOpen);
  const routeOpen = useMissionStore((s) => s.routeOpen);
  const setEvidenceOpen = useMissionStore((s) => s.setEvidenceOpen);
  const setRouteOpen = useMissionStore((s) => s.setRouteOpen);
  const setCommandPaletteOpen = useMissionStore((s) => s.setCommandPaletteOpen);

  const isSynthetic = scene?.is_synthetic ?? false;
  const hasSar = scene?.has_sar ?? false;

  return (
    <header className="w-full px-4 py-2.5 flex flex-wrap items-center justify-between gap-3 border-b border-white/10 bg-regolith-surface z-30">
      {/* Product identity & site selector */}
      <div className="flex items-center gap-4 min-w-0">
        <div className="flex items-baseline gap-2.5">
          <h1 className="font-display text-2xl leading-none tracking-tight text-regolith-ink">
            Lunar Ice Engine
          </h1>
          <span className="hidden sm:inline text-xs text-regolith-muted">
            South Polar Prospecting
          </span>
        </div>

        <label className="flex items-center gap-2 text-xs text-regolith-muted">
          <span className="sr-only">Target Site</span>
          <select
            aria-label="Target Site"
            value={siteId}
            onChange={(e) => setSiteId(e.target.value)}
            className="bg-regolith-bg text-regolith-ink border border-white/15 rounded px-2.5 py-1 text-xs font-medium"
          >
            {sites.map((s) => (
              <option key={s.site_id} value={s.site_id}>
                {s.site_id} ({Math.abs(s.lat_deg).toFixed(2)}°S, {s.lon_deg_e.toFixed(2)}°E)
                {s.local_measured_dem_ready ? '' : ' [requires fetch]'}
              </option>
            ))}
          </select>
        </label>
      </div>

      {/* Persistent Data Provenance Chip (WP7 honesty requirement) */}
      <div className="flex flex-wrap items-center gap-2 text-xs">
        {scene && (
          <div
            className="flex items-center gap-2 px-2.5 py-1 rounded border border-white/10 bg-regolith-bg font-data text-regolith-muted"
            title={`CRS: ${scene.crs_name} | Source: ${scene.provenance?.dem_source || 'LOLA'}`}
          >
            <span className="text-regolith-ink">LOLA {scene.pixel_size_m} m/px</span>
            {scene.interpolated_pct !== null && (
              <span>{scene.interpolated_pct.toFixed(1)}% interp</span>
            )}
            <span className="hidden md:inline">{scene.crs_name}</span>
            {scene.provenance?.dem_sha256_prefix && (
              <span className="hidden xl:inline opacity-75">
                #{scene.provenance.dem_sha256_prefix.slice(0, 8)}
              </span>
            )}
          </div>
        )}

        {isSynthetic && (
          <span
            className="px-2 py-1 rounded border border-sun/40 bg-sun/10 text-sun font-medium"
            title="Active scene is not fully measured planetary data."
          >
            {scene?.data_provenance === 'synthetic'
              ? 'SYNTHETIC FIXTURE'
              : !hasSar
              ? 'MEASURED DEM · NO LOCAL SAR'
              : 'SYNTHETIC'}
          </span>
        )}

        <span className="hidden lg:inline font-data text-regolith-muted px-2 py-1 rounded border border-white/10">
          {epochUtc.replace('T', ' ').slice(0, 16)} UTC
        </span>

        <span
          className={`px-2 py-1 rounded text-xs font-medium border ${
            health?.status === 'NOMINAL'
              ? 'border-white/15 text-regolith-ink'
              : 'border-hazard/40 text-hazard'
          }`}
        >
          {health?.status ?? 'Connecting'}
        </span>
      </div>

      {/* Panel & Command Palette Controls */}
      <div className="flex items-center gap-1.5">
        <button
          type="button"
          onClick={() => setEvidenceOpen(!evidenceOpen)}
          aria-pressed={evidenceOpen}
          className="px-2.5 py-1.5 rounded border border-white/10 hover:bg-white/5 text-xs flex items-center gap-1.5 text-regolith-ink"
          title="Toggle Evidence Panel"
        >
          <PanelLeft className="w-3.5 h-3.5" />
          <span className="hidden sm:inline">Evidence</span>
        </button>

        <button
          type="button"
          onClick={() => setRouteOpen(!routeOpen)}
          aria-pressed={routeOpen}
          className="px-2.5 py-1.5 rounded border border-white/10 hover:bg-white/5 text-xs flex items-center gap-1.5 text-regolith-ink"
          title="Toggle Route Panel"
        >
          <PanelRight className="w-3.5 h-3.5" />
          <span className="hidden sm:inline">Route</span>
        </button>

        <button
          type="button"
          onClick={() => setCommandPaletteOpen(true)}
          className="px-2.5 py-1.5 rounded border border-white/15 hover:bg-white/10 text-xs flex items-center gap-1.5 text-regolith-ink"
          title="Command Palette (Ctrl/Cmd+K)"
        >
          <Command className="w-3.5 h-3.5" />
          <span className="font-data text-xs">⌘K</span>
        </button>
      </div>
    </header>
  );
}
