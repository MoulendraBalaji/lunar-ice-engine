import React, { useEffect, useState } from 'react';
import { useMissionStore } from '../stores/useMissionStore';
import { RoverCatalogEntry, SiteCatalogEntry } from '../types';

interface CommandPaletteProps {
  sites: SiteCatalogEntry[];
  rovers: RoverCatalogEntry[];
  onRecalculate: () => void;
}

export default function CommandPalette({
  sites,
  rovers,
  onRecalculate,
}: CommandPaletteProps) {
  const open = useMissionStore((s) => s.commandPaletteOpen);
  const setOpen = useMissionStore((s) => s.setCommandPaletteOpen);
  const setSiteId = useMissionStore((s) => s.setSiteId);
  const setRoverId = useMissionStore((s) => s.setRoverId);
  const triggerCameraPreset = useMissionStore((s) => s.triggerCameraPreset);
  const setPickMode = useMissionStore((s) => s.setPickMode);
  const [query, setQuery] = useState('');

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setOpen(!open);
      } else if (e.key === 'Escape' && open) {
        setOpen(false);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open, setOpen]);

  if (!open) return null;

  const actions = [
    { id: 'cam-persp', label: 'Camera: Perspective 3D', run: () => triggerCameraPreset('perspective') },
    { id: 'cam-nadir', label: 'Camera: Nadir Top-Down', run: () => triggerCameraPreset('nadir') },
    { id: 'cam-target', label: 'Camera: Fly to Ice Target', run: () => triggerCameraPreset('target') },
    { id: 'cam-lander', label: 'Camera: Fly to Lander', run: () => triggerCameraPreset('lander') },
    { id: 'pick-start', label: 'Terrain: Pick Landing Start Pin', run: () => setPickMode('start') },
    { id: 'pick-goal', label: 'Terrain: Pick Target Goal Pin', run: () => setPickMode('goal') },
    { id: 'replan', label: 'Planner: Recompute Energy Route', run: onRecalculate },
    ...sites
      .filter((s) => s.local_measured_dem_ready)
      .map((s) => ({
        id: `site-${s.site_id}`,
        label: `Site: Switch to ${s.site_id} (${Math.abs(s.lat_deg).toFixed(2)}°S)`,
        run: () => setSiteId(s.site_id),
      })),
    ...rovers.map((r) => ({
      id: `rover-${r.rover_id}`,
      label: `Rover: ${r.name}`,
      run: () => setRoverId(r.rover_id),
    })),
  ].filter((a) => a.label.toLowerCase().includes(query.toLowerCase()));

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Command Palette"
      className="fixed inset-0 z-50 flex items-start justify-center pt-24 px-4 bg-black/55 backdrop-blur-sm"
      onClick={() => setOpen(false)}
    >
      <div
        className="panel-elevated w-full max-w-lg rounded-lg overflow-hidden shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <input
          type="text"
          autoFocus
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Jump to site, rover, camera preset, or planner action…"
          className="w-full px-4 py-3 bg-transparent border-b border-white/10 text-sm text-regolith-ink focus:outline-none"
        />
        <div className="max-h-72 overflow-y-auto divide-y divide-white/5">
          {actions.map((act) => (
            <button
              key={act.id}
              type="button"
              onClick={() => {
                act.run();
                setOpen(false);
                setQuery('');
              }}
              className="w-full text-left px-4 py-2.5 text-sm hover:bg-white/10 text-regolith-ink"
            >
              {act.label}
            </button>
          ))}
          {actions.length === 0 && (
            <p className="px-4 py-3 text-xs text-regolith-muted">No matching commands.</p>
          )}
        </div>
      </div>
    </div>
  );
}
