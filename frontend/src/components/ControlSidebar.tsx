import React from 'react';
import {
  Sliders,
  Layers,
  Sparkles,
  ShieldAlert,
  Sun,
  Navigation,
  CheckCircle2,
  Eye,
  EyeOff,
  Flame,
} from 'lucide-react';
import {
  IceTarget,
  LandingZone,
  LayerVisibility,
  PathPlanRequest,
} from '../types';

interface ControlSidebarProps {
  cprThreshold: number;
  dopThreshold: number;
  maxSlopeDeg: number;
  searchRadiusM: number;
  w1Distance: number;
  w2Slope: number;
  w3Solar: number;
  sunAzimuth: number;
  sunElevation: number;
  onCprChange: (val: number) => void;
  onDopChange: (val: number) => void;
  onSlopeChange: (val: number) => void;
  onSearchRadiusChange: (val: number) => void;
  onW1Change: (val: number) => void;
  onW2Change: (val: number) => void;
  onW3Change: (val: number) => void;
  onSunAzimuthChange: (val: number) => void;
  onSunElevationChange: (val: number) => void;
  layers: LayerVisibility;
  onToggleLayer: (layerKey: keyof LayerVisibility) => void;
  iceTargets: IceTarget[];
  landingZones: LandingZone[];
  selectedLandingZone: LandingZone | null;
  selectedIceTarget: IceTarget | null;
  onSelectLandingZone: (zone: LandingZone) => void;
  onSelectIceTarget: (target: IceTarget) => void;
  onCalculatePath: () => void;
  isCalculating: boolean;
}

export default function ControlSidebar({
  cprThreshold,
  dopThreshold,
  maxSlopeDeg,
  w1Distance,
  w2Slope,
  w3Solar,
  sunAzimuth,
  sunElevation,
  onCprChange,
  onDopChange,
  onSlopeChange,
  onW1Change,
  onW2Change,
  onW3Change,
  onSunAzimuthChange,
  onSunElevationChange,
  layers,
  onToggleLayer,
  iceTargets,
  landingZones,
  selectedLandingZone,
  selectedIceTarget,
  onSelectLandingZone,
  onSelectIceTarget,
  onCalculatePath,
  isCalculating,
}: ControlSidebarProps) {
  return (
    <aside className="w-80 md:w-96 h-full bg-space-900/85 backdrop-blur-xl border-r border-slate-700/60 flex flex-col justify-between text-xs font-mono-tech select-none overflow-hidden z-20">
      {/* Scrollable controls container */}
      <div className="flex-1 overflow-y-auto p-4 space-y-5">
        
        {/* Section 1: Polarimetric Ice Inversion Thresholds */}
        <div className="glass-panel p-3.5 rounded-lg space-y-3">
          <div className="flex items-center justify-between text-cyan-glow border-b border-slate-700/60 pb-2">
            <span className="flex items-center gap-1.5 font-bold tracking-wide">
              <Sparkles className="w-4 h-4" />
              SAR POLARIMETRY (ICE)
            </span>
            <span className="text-[10px] px-1.5 py-0.5 rounded bg-cyan-glow/20 text-cyan-glow">
              {iceTargets.length} TARGETS
            </span>
          </div>

          {/* CPR Threshold */}
          <div className="space-y-1">
            <div className="flex justify-between text-slate-300">
              <span>CPR Anomaly (&gt; {cprThreshold.toFixed(2)})</span>
              <span className="text-cyan-glow font-bold">{cprThreshold.toFixed(2)}</span>
            </div>
            <input
              type="range"
              min={0.5}
              max={2.0}
              step={0.05}
              value={cprThreshold}
              onChange={(e) => onCprChange(parseFloat(e.target.value))}
              className="w-full h-1.5 bg-space-700 rounded-lg appearance-none cursor-pointer"
            />
            <div className="flex justify-between text-[10px] text-slate-500">
              <span>0.50 (Loose)</span>
              <span>1.00 (Standard)</span>
              <span>2.00 (Pure Ice)</span>
            </div>
          </div>

          {/* DOP Threshold */}
          <div className="space-y-1">
            <div className="flex justify-between text-slate-300">
              <span>DOP Depolarization (&lt; {dopThreshold.toFixed(2)})</span>
              <span className="text-cyan-glow font-bold">{dopThreshold.toFixed(2)}</span>
            </div>
            <input
              type="range"
              min={0.02}
              max={0.35}
              step={0.01}
              value={dopThreshold}
              onChange={(e) => onDopChange(parseFloat(e.target.value))}
              className="w-full h-1.5 bg-space-700 rounded-lg appearance-none cursor-pointer"
            />
            <div className="flex justify-between text-[10px] text-slate-500">
              <span>0.02 (Max Depol)</span>
              <span>0.13 (Threshold)</span>
              <span>0.35 (Regolith)</span>
            </div>
          </div>
        </div>

        {/* Section 2: Terrain Hazards & Mobility Limits */}
        <div className="glass-panel p-3.5 rounded-lg space-y-3">
          <div className="flex items-center justify-between text-hazard-red border-b border-slate-700/60 pb-2">
            <span className="flex items-center gap-1.5 font-bold tracking-wide">
              <ShieldAlert className="w-4 h-4" />
              SLOPE HAZARD CEILING
            </span>
            <span className="text-[10px] px-1.5 py-0.5 rounded bg-hazard-red/20 text-hazard-red">
              MAX: {maxSlopeDeg.toFixed(1)}°
            </span>
          </div>

          <div className="space-y-1">
            <div className="flex justify-between text-slate-300">
              <span>Rover Max Grade (Slope &lt; {maxSlopeDeg.toFixed(1)}°)</span>
              <span className="text-hazard-red font-bold">{maxSlopeDeg.toFixed(1)}°</span>
            </div>
            <input
              type="range"
              min={5.0}
              max={18.0}
              step={0.5}
              value={maxSlopeDeg}
              onChange={(e) => onSlopeChange(parseFloat(e.target.value))}
              className="w-full h-1.5 bg-space-700 rounded-lg appearance-none cursor-pointer accent-hazard-red"
            />
            <div className="flex justify-between text-[10px] text-slate-500">
              <span>5.0° (Ultra Safe)</span>
              <span>10.0° (Nominal)</span>
              <span>18.0° (Steep)</span>
            </div>
          </div>
        </div>

        {/* Section 3: Solar Pathfinder Cost Weights */}
        <div className="glass-panel p-3.5 rounded-lg space-y-3">
          <div className="flex items-center justify-between text-solar-gold border-b border-slate-700/60 pb-2">
            <span className="flex items-center gap-1.5 font-bold tracking-wide">
              <Sun className="w-4 h-4" />
              SOLAR-AWARE A* WEIGHTS
            </span>
            <span className="text-[10px] px-1.5 py-0.5 rounded bg-solar-gold/20 text-solar-gold">
              3D TRAVERSE
            </span>
          </div>

          {/* w1 Distance */}
          <div className="space-y-1">
            <div className="flex justify-between text-slate-300">
              <span>w1 Distance:</span>
              <span className="text-solar-gold font-bold">{w1Distance.toFixed(2)}</span>
            </div>
            <input
              type="range"
              min={0.1}
              max={3.0}
              step={0.1}
              value={w1Distance}
              onChange={(e) => onW1Change(parseFloat(e.target.value))}
              className="w-full h-1.5 bg-space-700 rounded-lg appearance-none cursor-pointer"
            />
          </div>

          {/* w2 Slope^2 Penalty */}
          <div className="space-y-1">
            <div className="flex justify-between text-slate-300">
              <span>w2 Slope² Penalty:</span>
              <span className="text-solar-gold font-bold">{w2Slope.toFixed(2)}</span>
            </div>
            <input
              type="range"
              min={0.0}
              max={2.0}
              step={0.05}
              value={w2Slope}
              onChange={(e) => onW2Change(parseFloat(e.target.value))}
              className="w-full h-1.5 bg-space-700 rounded-lg appearance-none cursor-pointer"
            />
          </div>

          {/* w3 Solar Exposure Deficit */}
          <div className="space-y-1">
            <div className="flex justify-between text-slate-300">
              <span>w3 Solar Deficit (1 - S·N):</span>
              <span className="text-solar-gold font-bold">{w3Solar.toFixed(2)}</span>
            </div>
            <input
              type="range"
              min={0.0}
              max={2.0}
              step={0.05}
              value={w3Solar}
              onChange={(e) => onW3Change(parseFloat(e.target.value))}
              className="w-full h-1.5 bg-space-700 rounded-lg appearance-none cursor-pointer"
            />
          </div>

          {/* Sun Azimuth & Elevation */}
          <div className="grid grid-cols-2 gap-2 pt-1 border-t border-slate-700/50">
            <div className="space-y-1">
              <span className="text-[11px] text-slate-400">Sun Azimuth: {sunAzimuth.toFixed(0)}°</span>
              <input
                type="range"
                min={0}
                max={360}
                step={5}
                value={sunAzimuth}
                onChange={(e) => onSunAzimuthChange(parseFloat(e.target.value))}
                className="w-full h-1.5 bg-space-700 rounded-lg appearance-none cursor-pointer"
              />
            </div>

            <div className="space-y-1">
              <span className="text-[11px] text-slate-400">Sun Elev: {sunElevation.toFixed(1)}°</span>
              <input
                type="range"
                min={0.5}
                max={8.0}
                step={0.2}
                value={sunElevation}
                onChange={(e) => onSunElevationChange(parseFloat(e.target.value))}
                className="w-full h-1.5 bg-space-700 rounded-lg appearance-none cursor-pointer"
              />
            </div>
          </div>
        </div>

        {/* Section 4: 3D Layer Visibility Toggles */}
        <div className="glass-panel p-3.5 rounded-lg space-y-2.5">
          <div className="flex items-center gap-1.5 font-bold tracking-wide text-slate-200 border-b border-slate-700/60 pb-2">
            <Layers className="w-4 h-4 text-cyan-glow" />
            3D VISUALIZATION LAYERS
          </div>

          <div className="grid grid-cols-2 gap-1.5">
            {[
              { key: 'dem', label: 'DEM Terrain' },
              { key: 'hazards', label: 'Slope Hazards (>10°)' },
              { key: 'slopes', label: 'Slope Heatmap' },
              { key: 'iceOverlay', label: 'Ice Traps (Cyan)' },
              { key: 'landingZones', label: 'Landing Sites' },
              { key: 'path', label: '3D Traversal Path' },
              { key: 'rover', label: '3D Rover Model' },
              { key: 'wireframe', label: 'Mesh Wireframe' },
              { key: 'basemap', label: 'Real S-Pole Map' },
            ].map(({ key, label }) => {
              const active = layers[key as keyof LayerVisibility];
              return (
                <button
                  key={key}
                  onClick={() => onToggleLayer(key as keyof LayerVisibility)}
                  className={`px-2.5 py-1.5 rounded text-[11px] font-mono-tech flex items-center justify-between transition-all ${
                    active
                      ? 'bg-cyan-glow/20 text-cyan-glow border border-cyan-glow/50 shadow-glow-cyan'
                      : 'bg-space-850 text-slate-400 border border-slate-800 hover:text-slate-200'
                  }`}
                >
                  <span className="truncate">{label}</span>
                  {active ? <Eye className="w-3 h-3 shrink-0" /> : <EyeOff className="w-3 h-3 shrink-0 opacity-40" />}
                </button>
              );
            })}
          </div>
        </div>

        {/* Section 5: Target & Landing Site Selection */}
        <div className="glass-panel p-3.5 rounded-lg space-y-2.5">
          <div className="flex items-center justify-between text-slate-200 border-b border-slate-700/60 pb-2">
            <span className="font-bold flex items-center gap-1.5">
              <CheckCircle2 className="w-4 h-4 text-neon-green" />
              ACTIVE MISSION TARGETS
            </span>
          </div>

          {/* Ice Targets */}
          <div className="space-y-1.5">
            <span className="text-[11px] text-slate-400">Selected Subsurface Ice Target:</span>
            <div className="space-y-1">
              {iceTargets.map((tgt) => (
                <div
                  key={tgt.id}
                  onClick={() => onSelectIceTarget(tgt)}
                  className={`p-2 rounded cursor-pointer text-[11px] transition-all flex items-center justify-between ${
                    selectedIceTarget?.id === tgt.id
                      ? 'bg-cyan-glow/25 text-cyan-glow border border-cyan-glow font-bold'
                      : 'bg-space-850 text-slate-300 border border-slate-800 hover:border-slate-700'
                  }`}
                >
                  <span>Deposit #{tgt.id} ({tgt.thickness_m.toFixed(1)}m thick)</span>
                  <span className="text-slate-400 font-mono-tech">{(tgt.volume_m3 / 1000).toFixed(1)}k m³</span>
                </div>
              ))}
            </div>
          </div>

          {/* Landing Sites */}
          <div className="space-y-1.5 pt-1">
            <span className="text-[11px] text-slate-400">Selected Landing Site:</span>
            <div className="space-y-1">
              {landingZones.map((zone) => (
                <div
                  key={zone.id}
                  onClick={() => onSelectLandingZone(zone)}
                  className={`p-2 rounded cursor-pointer text-[11px] transition-all flex items-center justify-between ${
                    selectedLandingZone?.id === zone.id
                      ? 'bg-solar-gold/25 text-solar-gold border border-solar-gold font-bold'
                      : 'bg-space-850 text-slate-300 border border-slate-800 hover:border-slate-700'
                  }`}
                >
                  <span>Landing Site #{zone.id} ({zone.mean_slope_deg.toFixed(1)}° slope)</span>
                  <span className="text-slate-400 font-mono-tech">{(zone.score * 100).toFixed(0)}% safe</span>
                </div>
              ))}
            </div>
          </div>
        </div>

      </div>

      {/* Action Button: Execute Path Planning */}
      <div className="p-4 bg-space-950/90 border-t border-slate-700/60">
        <button
          onClick={onCalculatePath}
          disabled={isCalculating}
          className={`w-full py-3 px-4 rounded-lg font-mono-tech font-bold text-sm tracking-wider flex items-center justify-center gap-2 transition-all ${
            isCalculating
              ? 'bg-slate-700 text-slate-400 cursor-not-allowed'
              : 'bg-gradient-to-r from-cyan-glow to-neon-green text-space-950 hover:brightness-110 shadow-glow-cyan active:scale-[0.98]'
          }`}
        >
          <Navigation className={`w-4 h-4 ${isCalculating ? 'animate-spin' : ''}`} />
          {isCalculating ? 'COMPUTING 3D A* PATH...' : 'CALCULATE TRAVERSE PATH'}
        </button>
      </div>
    </aside>
  );
}
