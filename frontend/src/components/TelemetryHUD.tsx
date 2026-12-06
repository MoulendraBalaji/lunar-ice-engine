import React from 'react';
import { Pause, Play, RotateCcw } from 'lucide-react';
import { PlanStats, Waypoint } from '../types';

interface TelemetryHUDProps {
  currentWaypoint: Waypoint | null;
  currentIndex: number;
  totalWaypoints: number;
  progress: number;
  isPlaying: boolean;
  playbackSpeed: number;
  planStats: PlanStats | null;
  onPlay: () => void;
  onPause: () => void;
  onReset: () => void;
  onSeekProgress: (p: number) => void;
  onSpeedChange: (speed: number) => void;
}

export default function TelemetryHUD({
  currentWaypoint,
  currentIndex,
  totalWaypoints,
  progress,
  isPlaying,
  playbackSpeed,
  planStats,
  onPlay,
  onPause,
  onReset,
  onSeekProgress,
  onSpeedChange,
}: TelemetryHUDProps) {
  if (!currentWaypoint) return null;

  const soc = currentWaypoint.battery_soc;
  const reserve = planStats?.reserve_soc_pct ?? 20;

  return (
    <div className="flex flex-col gap-2 pointer-events-none">
      {/* Compact Instrument Strip */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2 pointer-events-auto">
        <div className="panel-surface rounded-md px-3 py-2">
          <div className="text-xs text-regolith-muted">Distance</div>
          <div className="font-display text-2xl leading-tight text-regolith-ink">
            {currentWaypoint.distance_from_start.toFixed(0)}{' '}
            <span className="font-data text-xs text-regolith-muted">
              / {planStats ? planStats.length_m.toFixed(0) : '—'} m
            </span>
          </div>
        </div>

        <div className="panel-surface rounded-md px-3 py-2">
          <div className="text-xs text-regolith-muted">Battery State</div>
          <div
            className={`font-display text-2xl leading-tight ${
              soc < reserve ? 'text-hazard' : soc < 40 ? 'text-sun' : 'text-regolith-ink'
            }`}
          >
            {soc.toFixed(1)}%{' '}
            <span className="font-data text-xs text-regolith-muted">
              ({currentWaypoint.battery_wh.toFixed(0)} Wh)
            </span>
          </div>
        </div>

        <div className="panel-surface rounded-md px-3 py-2">
          <div className="text-xs text-regolith-muted">Segment Slope</div>
          <div
            className={`font-display text-2xl leading-tight ${
              currentWaypoint.slope >= 12 ? 'text-hazard' : 'text-regolith-ink'
            }`}
          >
            {currentWaypoint.slope.toFixed(1)}°{' '}
            <span className="font-data text-xs text-regolith-muted">
              P {currentWaypoint.pitch.toFixed(1)}°
            </span>
          </div>
        </div>

        <div className="panel-surface rounded-md px-3 py-2">
          <div className="text-xs text-regolith-muted">Elevation (LOLA)</div>
          <div className="font-display text-2xl leading-tight text-regolith-ink">
            {currentWaypoint.elevation.toFixed(1)}{' '}
            <span className="font-data text-xs text-regolith-muted">m</span>
          </div>
        </div>

        <div className="panel-surface rounded-md px-3 py-2">
          <div className="text-xs text-regolith-muted">Solar Exposure</div>
          <div className="font-display text-2xl leading-tight text-sun">
            {(currentWaypoint.sun_exposure * 100).toFixed(0)}%{' '}
            <span className="font-data text-xs text-regolith-muted">
              {currentWaypoint.lit ? 'Lit' : 'PSR'}
            </span>
          </div>
        </div>

        <div className="panel-surface rounded-md px-3 py-2">
          <div className="text-xs text-regolith-muted">Rover Temp</div>
          <div className="font-display text-2xl leading-tight text-ice">
            {currentWaypoint.temperature_k.toFixed(0)}{' '}
            <span className="font-data text-xs text-regolith-muted">K</span>
          </div>
        </div>
      </div>

      {/* Playback Scrub Bar */}
      <div className="panel-surface rounded-md px-3 py-2 flex flex-wrap items-center gap-3 pointer-events-auto">
        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={isPlaying ? onPause : onPlay}
            aria-label={isPlaying ? 'Pause Traversal' : 'Play Traversal'}
            className="w-8 h-8 rounded bg-regolith-ink text-regolith-bg flex items-center justify-center hover:opacity-90"
          >
            {isPlaying ? <Pause className="w-4 h-4" /> : <Play className="w-4 h-4 ml-0.5" />}
          </button>
          <button
            type="button"
            onClick={onReset}
            aria-label="Reset Traversal"
            className="w-8 h-8 rounded border border-white/15 hover:bg-white/10 text-regolith-ink flex items-center justify-center"
          >
            <RotateCcw className="w-3.5 h-3.5" />
          </button>
        </div>

        <div className="flex-1 min-w-[160px] flex flex-col gap-1">
          <div className="flex justify-between text-xs font-data text-regolith-muted">
            <span>
              WP {currentIndex + 1}/{totalWaypoints}
            </span>
            <span>
              {(progress * 100).toFixed(1)}% · Duration {planStats?.duration_label ?? '—'}
              {planStats && planStats.recharge_events > 0
                ? ` (${planStats.recharge_events} charge wait)`
                : ''}
            </span>
          </div>
          <input
            type="range"
            aria-label="Traversal Timeline"
            min={0}
            max={1}
            step={0.002}
            value={progress}
            onChange={(e) => onSeekProgress(parseFloat(e.target.value))}
            className="w-full"
          />
        </div>

        <div className="flex items-center gap-1 border border-white/10 rounded p-0.5">
          {[5, 25, 100, 250].map((spd) => (
            <button
              key={spd}
              type="button"
              onClick={() => onSpeedChange(spd)}
              className={`px-2 py-1 rounded text-xs font-data ${
                playbackSpeed === spd
                  ? 'bg-regolith-ink text-regolith-bg font-medium'
                  : 'text-regolith-muted hover:text-regolith-ink'
              }`}
            >
              {spd}×
            </button>
          ))}
        </div>
      </div>
    </div>
  );
}
