import React from 'react';
import {
  Play,
  Pause,
  RotateCcw,
  Zap,
  Gauge,
  Compass,
  Sun,
  MapPin,
  TrendingDown,
  Navigation,
} from 'lucide-react';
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
  const isCharging = currentWaypoint.sun_exposure > 0.15;

  return (
    <div className="flex flex-col gap-3 pointer-events-none select-none font-mono-tech">
      {/* Top Floating Telemetry Cards Grid */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2.5 pointer-events-auto">
        
        {/* Card 1: Rover Speed */}
        <div className="glass-panel p-3 rounded-lg border-l-2 border-l-cyan-glow flex flex-col justify-between shadow-hud">
          <div className="flex items-center justify-between text-slate-400 text-[10px]">
            <span>ROVER SPEED</span>
            <Gauge className="w-3.5 h-3.5 text-cyan-glow" />
          </div>
          <div className="my-1 flex items-baseline gap-1">
            <span className="text-xl font-bold text-slate-100 font-mono">
              {currentWaypoint.speed_ms.toFixed(3)}
            </span>
            <span className="text-xs text-cyan-glow">m/s</span>
          </div>
          <div className="text-[10px] text-slate-400 flex items-center justify-between">
            <span>PACING</span>
            <span className="text-neon-green">NOMINAL</span>
          </div>
        </div>

        {/* Card 2: Battery State of Charge */}
        <div className="glass-panel p-3 rounded-lg border-l-2 border-l-neon-green flex flex-col justify-between shadow-hud">
          <div className="flex items-center justify-between text-slate-400 text-[10px]">
            <span>BATTERY SoC</span>
            <Zap className={`w-3.5 h-3.5 ${isCharging ? 'text-solar-gold animate-bounce' : 'text-neon-green'}`} />
          </div>
          <div className="my-1 flex items-baseline gap-1">
            <span
              className={`text-xl font-bold font-mono ${
                soc < 15 ? 'text-hazard-red' : soc < 40 ? 'text-solar-gold' : 'text-neon-green'
              }`}
            >
              {soc.toFixed(1)}
            </span>
            <span className="text-xs text-slate-400">%</span>
          </div>
          <div className="text-[10px] flex items-center justify-between">
            <span className="text-slate-400">STATE</span>
            <span className={isCharging ? 'text-solar-gold' : 'text-slate-300'}>
              {isCharging ? 'SOLAR HARVEST' : 'DISCHARGING'}
            </span>
          </div>
        </div>

        {/* Card 3: Chassis Pitch & Roll */}
        <div className="glass-panel p-3 rounded-lg border-l-2 border-l-solar-gold flex flex-col justify-between shadow-hud">
          <div className="flex items-center justify-between text-slate-400 text-[10px]">
            <span>CHASSIS TILT</span>
            <Compass className="w-3.5 h-3.5 text-solar-gold" />
          </div>
          <div className="my-1 flex items-baseline justify-between">
            <div>
              <span className="text-[10px] text-slate-400">PITCH: </span>
              <span className="text-sm font-bold text-slate-100 font-mono">
                {currentWaypoint.pitch.toFixed(1)}°
              </span>
            </div>
            <div>
              <span className="text-[10px] text-slate-400">ROLL: </span>
              <span className="text-sm font-bold text-slate-100 font-mono">
                {currentWaypoint.roll.toFixed(1)}°
              </span>
            </div>
          </div>
          <div className="text-[10px] text-slate-400 flex items-center justify-between">
            <span>SLOPE</span>
            <span className={currentWaypoint.slope >= 9.0 ? 'text-hazard-red' : 'text-cyan-glow'}>
              {currentWaypoint.slope.toFixed(1)}°
            </span>
          </div>
        </div>

        {/* Card 4: Current Elevation */}
        <div className="glass-panel p-3 rounded-lg border-l-2 border-l-cyan-glow flex flex-col justify-between shadow-hud">
          <div className="flex items-center justify-between text-slate-400 text-[10px]">
            <span>ELEVATION</span>
            <TrendingDown className="w-3.5 h-3.5 text-cyan-glow" />
          </div>
          <div className="my-1 flex items-baseline gap-1">
            <span className="text-xl font-bold text-slate-100 font-mono">
              {currentWaypoint.elevation.toFixed(1)}
            </span>
            <span className="text-xs text-slate-400">m</span>
          </div>
          <div className="text-[10px] text-slate-400 flex items-center justify-between">
            <span>DATUM</span>
            <span className="text-slate-300">MOON MOA</span>
          </div>
        </div>

        {/* Card 5: Target Distance Remaining */}
        <div className="glass-panel p-3 rounded-lg border-l-2 border-l-neon-green flex flex-col justify-between shadow-hud">
          <div className="flex items-center justify-between text-slate-400 text-[10px]">
            <span>TARGET RANGE</span>
            <MapPin className="w-3.5 h-3.5 text-neon-green" />
          </div>
          <div className="my-1 flex items-baseline gap-1">
            <span className="text-xl font-bold text-slate-100 font-mono">
              {currentWaypoint.target_distance.toFixed(0)}
            </span>
            <span className="text-xs text-slate-400">m</span>
          </div>
          <div className="text-[10px] text-slate-400 flex items-center justify-between">
            <span>TOTAL DIST</span>
            <span className="text-slate-300">{planStats ? (planStats.length_m / 1000).toFixed(2) : '--'} km</span>
          </div>
        </div>

        {/* Card 6: Solar Horizon Exposure */}
        <div className="glass-panel p-3 rounded-lg border-l-2 border-l-solar-gold flex flex-col justify-between shadow-hud">
          <div className="flex items-center justify-between text-slate-400 text-[10px]">
            <span>SOLAR EXPOSURE</span>
            <Sun className="w-3.5 h-3.5 text-solar-gold" />
          </div>
          <div className="my-1 flex items-baseline gap-1">
            <span className="text-xl font-bold text-solar-gold font-mono">
              {(currentWaypoint.sun_exposure * 100).toFixed(0)}
            </span>
            <span className="text-xs text-slate-400">%</span>
          </div>
          <div className="text-[10px] text-slate-400 flex items-center justify-between">
            <span>ILLUMINATION</span>
            <span className={currentWaypoint.lit ? 'text-neon-green' : 'text-slate-500'}>
              {currentWaypoint.lit ? 'DIRECT SUN' : 'IN SHADOW (PSR)'}
            </span>
          </div>
        </div>

      </div>

      {/* Bottom Traversal Playback Control Bar */}
      <div className="glass-panel-glow px-4 py-3 rounded-xl flex flex-wrap items-center justify-between gap-4 pointer-events-auto shadow-2xl">
        {/* Play / Pause / Reset Controls */}
        <div className="flex items-center gap-2">
          <button
            onClick={isPlaying ? onPause : onPlay}
            className="w-10 h-10 rounded-lg bg-cyan-glow text-space-950 flex items-center justify-center font-bold hover:brightness-110 shadow-glow-cyan transition-all active:scale-95"
            title={isPlaying ? 'Pause Traversal' : 'Play Traversal'}
          >
            {isPlaying ? <Pause className="w-5 h-5 fill-current" /> : <Play className="w-5 h-5 fill-current ml-0.5" />}
          </button>

          <button
            onClick={onReset}
            className="w-10 h-10 rounded-lg bg-space-850 hover:bg-space-800 text-slate-300 border border-slate-700/60 flex items-center justify-center transition-all"
            title="Reset to Landing Zone"
          >
            <RotateCcw className="w-4 h-4" />
          </button>
        </div>

        {/* Timeline Slider with Waypoint Counter */}
        <div className="flex-1 min-w-[200px] flex flex-col gap-1">
          <div className="flex items-center justify-between text-[11px] text-slate-300">
            <span className="flex items-center gap-1.5 text-cyan-glow">
              <Navigation className="w-3.5 h-3.5" />
              WAYPOINT: {currentIndex + 1} / {totalWaypoints}
            </span>
            <span className="text-slate-400">
              TRAVERSED: {(progress * 100).toFixed(1)}% | TIME: {planStats?.duration_label || '--'}
            </span>
          </div>
          <input
            type="range"
            min={0}
            max={1}
            step={0.001}
            value={progress}
            onChange={(e) => onSeekProgress(parseFloat(e.target.value))}
            className="w-full h-2 bg-space-700 rounded-lg appearance-none cursor-pointer accent-cyan-glow"
          />
        </div>

        {/* Speed Multipliers (1x, 5x, 10x, 25x) */}
        <div className="flex items-center gap-1.5 bg-space-850 p-1 rounded-lg border border-slate-700/60">
          {[1, 5, 10, 25].map((speed) => (
            <button
              key={speed}
              onClick={() => onSpeedChange(speed)}
              className={`px-2.5 py-1 rounded text-xs transition-all ${
                playbackSpeed === speed
                  ? 'bg-cyan-glow text-space-950 font-bold shadow-glow-cyan'
                  : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              {speed}x
            </button>
          ))}
        </div>
      </div>
    </div>
  );
}
