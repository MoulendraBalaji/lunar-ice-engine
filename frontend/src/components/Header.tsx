import React, { useState, useEffect } from 'react';
import { Radio, Compass, Satellite, ShieldCheck, Activity, Moon } from 'lucide-react';
import { HealthResponse } from '../types';

interface HeaderProps {
  health: HealthResponse | null;
  siteName?: string;
  crsName?: string;
}

export default function Header({
  health,
  siteName = 'Faustini Crater PSR (87.3°S, 77.0°E)',
  crsName = 'IAU2000 Moon Polar Stereographic (EPSG:3031)',
}: HeaderProps) {
  const [currentTime, setCurrentTime] = useState<string>('');

  useEffect(() => {
    const update = () => {
      const now = new Date();
      setCurrentTime(now.toISOString().replace('T', ' ').substring(0, 19) + ' UTC');
    };
    update();
    const interval = setInterval(update, 1000);
    return () => clearInterval(interval);
  }, []);

  const isNominal = health?.status === 'NOMINAL' || health?.datasets_ready;

  return (
    <header className="w-full bg-space-900/90 backdrop-blur-md border-b border-slate-700/60 px-4 py-2.5 flex flex-wrap items-center justify-between gap-3 z-30 select-none">
      {/* Left: Mission Branding & ISRO SAR Polarimetry */}
      <div className="flex items-center gap-3">
        <div className="relative flex items-center justify-center w-9 h-9 rounded-lg bg-cyan-glow/10 border border-cyan-glow/40 shadow-glow-cyan">
          <Moon className="w-5 h-5 text-cyan-glow animate-pulse" />
          <span className="absolute -top-1 -right-1 w-2.5 h-2.5 rounded-full bg-neon-green border-2 border-space-950" />
        </div>

        <div>
          <div className="flex items-center gap-2">
            <h1 className="text-sm font-bold tracking-wider text-slate-100 font-mono-tech flex items-center gap-1.5">
              VIDURA CONSCIENCE
              <span className="text-[10px] px-1.5 py-0.5 rounded bg-cyan-glow/20 text-cyan-glow border border-cyan-glow/30">
                CHANDRAYAAN-2 SAR
              </span>
            </h1>
          </div>
          <p className="text-[11px] text-slate-400 font-mono-tech flex items-center gap-2">
            <span>{siteName}</span>
            <span className="text-slate-600">•</span>
            <span className="text-slate-400">{crsName}</span>
          </p>
        </div>
      </div>

      {/* Center: Mission Sensors & Status Indicators */}
      <div className="hidden lg:flex items-center gap-6 text-xs font-mono-tech text-slate-300">
        <div className="flex items-center gap-1.5">
          <Satellite className="w-4 h-4 text-cyan-glow" />
          <span className="text-slate-400">DFSAR:</span>
          <span className="text-cyan-glow">S/L-Band Stokes</span>
        </div>

        <div className="flex items-center gap-1.5">
          <Compass className="w-4 h-4 text-solar-gold" />
          <span className="text-slate-400">OHRC:</span>
          <span className="text-solar-gold">0.25m Optical</span>
        </div>

        <div className="flex items-center gap-1.5">
          <Radio className="w-4 h-4 text-neon-green" />
          <span className="text-slate-400">DEM:</span>
          <span className="text-neon-green">LOLA/TMC 5m/px</span>
        </div>
      </div>

      {/* Right: Live UTC Epoch & System Status Pill */}
      <div className="flex items-center gap-3">
        {/* Live UTC Clock */}
        <div className="flex items-center gap-1.5 px-2.5 py-1 rounded bg-space-850 border border-slate-700/50 text-xs font-mono-tech text-slate-300">
          <Activity className="w-3.5 h-3.5 text-cyan-glow animate-pulse" />
          <span>{currentTime || '2026-08-22 12:00:00 UTC'}</span>
        </div>

        {/* Telemetry Status Pill */}
        <div
          className={`flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-mono-tech font-semibold border transition-colors ${
            isNominal
              ? 'bg-neon-green/10 text-neon-green border-neon-green/40 shadow-glow-green'
              : 'bg-solar-gold/10 text-solar-gold border-solar-gold/40'
          }`}
        >
          <ShieldCheck className="w-3.5 h-3.5" />
          <span>{isNominal ? 'TEL: NOMINAL' : 'INITIALIZING'}</span>
        </div>
      </div>
    </header>
  );
}
