import React, { useState, useMemo } from 'react';
import {
  ResponsiveContainer,
  AreaChart,
  Area,
  LineChart,
  Line,
  XAxis,
  YAxis,
  Tooltip,
  ReferenceLine,
  CartesianGrid,
} from 'recharts';
import { TrendingDown, Zap, ShieldAlert, Sun, Activity } from 'lucide-react';
import { Waypoint } from '../types';

interface TraversalChartProps {
  waypoints: Waypoint[];
  currentIndex: number;
  onSeekIndex?: (index: number) => void;
}

export default function TraversalChart({
  waypoints,
  currentIndex,
  onSeekIndex,
}: TraversalChartProps) {
  const [activeTab, setActiveTab] = useState<'elevation' | 'battery'>('elevation');

  // Downsample data for smooth chart rendering
  const chartData = useMemo(() => {
    if (!waypoints || waypoints.length === 0) return [];
    // Downsample if more than 120 points to ensure smooth 60fps performance
    const step = Math.max(1, Math.floor(waypoints.length / 100));
    return waypoints
      .filter((_, idx) => idx % step === 0 || idx === waypoints.length - 1)
      .map((wp) => ({
        index: wp.seq,
        distKm: +(wp.distance_from_start / 1000).toFixed(2),
        elevation: +wp.elevation.toFixed(1),
        slope: +wp.slope.toFixed(1),
        batterySoc: +wp.battery_soc.toFixed(1),
        sunExposure: +(wp.sun_exposure * 100).toFixed(0),
        lit: wp.lit,
      }));
  }, [waypoints]);

  const curDistKm =
    waypoints.length > 0 && waypoints[currentIndex]
      ? +(waypoints[currentIndex].distance_from_start / 1000).toFixed(2)
      : 0;

  if (waypoints.length === 0) {
    return (
      <div className="glass-panel p-4 rounded-xl flex items-center justify-center text-slate-400 text-xs font-mono-tech">
        Execute a 3D traverse calculation to render real-time terrain and battery telemetry profiles.
      </div>
    );
  }

  return (
    <div className="glass-panel p-3.5 rounded-xl space-y-3 font-mono-tech select-none shadow-hud">
      {/* Header with Tab Switcher */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-700/60 pb-2">
        <div className="flex items-center gap-2">
          <Activity className="w-4 h-4 text-cyan-glow" />
          <span className="text-xs font-bold text-slate-200 tracking-wide">
            TRAVERSAL TELEMETRY PROFILES
          </span>
        </div>

        <div className="flex items-center gap-1 bg-space-850 p-0.5 rounded-lg border border-slate-700/60 text-xs">
          <button
            onClick={() => setActiveTab('elevation')}
            className={`px-3 py-1 rounded-md transition-all flex items-center gap-1.5 ${
              activeTab === 'elevation'
                ? 'bg-cyan-glow text-space-950 font-bold shadow-glow-cyan'
                : 'text-slate-400 hover:text-slate-200'
            }`}
          >
            <TrendingDown className="w-3.5 h-3.5" />
            Elevation & Slope
          </button>

          <button
            onClick={() => setActiveTab('battery')}
            className={`px-3 py-1 rounded-md transition-all flex items-center gap-1.5 ${
              activeTab === 'battery'
                ? 'bg-neon-green text-space-950 font-bold shadow-glow-green'
                : 'text-slate-400 hover:text-slate-200'
            }`}
          >
            <Zap className="w-3.5 h-3.5" />
            Battery SoC & Sun
          </button>
        </div>
      </div>

      {/* Chart Area */}
      <div className="h-44 w-full">
        <ResponsiveContainer width="100%" height="100%">
          {activeTab === 'elevation' ? (
            <AreaChart
              data={chartData}
              onClick={(e) => {
                if (e && e.activePayload && onSeekIndex) {
                  onSeekIndex(e.activePayload[0]?.payload?.index ?? 0);
                }
              }}
            >
              <defs>
                <linearGradient id="elevGradient" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor="#00F0FF" stopOpacity={0.45} />
                  <stop offset="95%" stopColor="#00F0FF" stopOpacity={0.02} />
                </linearGradient>
                <linearGradient id="slopeGradient" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor="#FF3B30" stopOpacity={0.35} />
                  <stop offset="95%" stopColor="#FF3B30" stopOpacity={0.0} />
                </linearGradient>
              </defs>

              <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.06)" />
              <XAxis
                dataKey="distKm"
                stroke="#64748b"
                tick={{ fontSize: 10 }}
                unit=" km"
              />
              <YAxis
                yAxisId="elev"
                stroke="#00F0FF"
                tick={{ fontSize: 10 }}
                domain={[-1250, 100]}
                unit=" m"
              />
              <YAxis
                yAxisId="slope"
                orientation="right"
                stroke="#FF3B30"
                tick={{ fontSize: 10 }}
                domain={[0, 15]}
                unit="°"
              />

              <Tooltip
                contentStyle={{
                  backgroundColor: '#0b0e14',
                  borderColor: '#00F0FF',
                  borderRadius: '8px',
                  fontSize: '11px',
                  fontFamily: 'monospace',
                }}
              />

              {/* 10 degree maximum slope limit line */}
              <ReferenceLine
                yAxisId="slope"
                y={10}
                stroke="#FF3B30"
                strokeDasharray="4 4"
                label={{ value: '10° HAZARD CEILING', fill: '#FF3B30', fontSize: 10, position: 'top' }}
              />

              {/* Current rover position marker */}
              <ReferenceLine
                x={curDistKm}
                stroke="#39FF14"
                strokeWidth={2}
                label={{ value: 'ROVER', fill: '#39FF14', fontSize: 10, position: 'top' }}
              />

              <Area
                yAxisId="elev"
                type="monotone"
                dataKey="elevation"
                name="Elevation (m)"
                stroke="#00F0FF"
                strokeWidth={2}
                fillOpacity={1}
                fill="url(#elevGradient)"
              />
              <Line
                yAxisId="slope"
                type="monotone"
                dataKey="slope"
                name="Slope Grade (°)"
                stroke="#FF3B30"
                strokeWidth={1.5}
                dot={false}
              />
            </AreaChart>
          ) : (
            <LineChart
              data={chartData}
              onClick={(e) => {
                if (e && e.activePayload && onSeekIndex) {
                  onSeekIndex(e.activePayload[0]?.payload?.index ?? 0);
                }
              }}
            >
              <defs>
                <linearGradient id="socGradient" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor="#39FF14" stopOpacity={0.4} />
                  <stop offset="95%" stopColor="#39FF14" stopOpacity={0.0} />
                </linearGradient>
              </defs>

              <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.06)" />
              <XAxis
                dataKey="distKm"
                stroke="#64748b"
                tick={{ fontSize: 10 }}
                unit=" km"
              />
              <YAxis
                yAxisId="soc"
                stroke="#39FF14"
                tick={{ fontSize: 10 }}
                domain={[0, 100]}
                unit="%"
              />
              <YAxis
                yAxisId="sun"
                orientation="right"
                stroke="#FFD700"
                tick={{ fontSize: 10 }}
                domain={[0, 100]}
                unit="%"
              />

              <Tooltip
                contentStyle={{
                  backgroundColor: '#0b0e14',
                  borderColor: '#39FF14',
                  borderRadius: '8px',
                  fontSize: '11px',
                  fontFamily: 'monospace',
                }}
              />

              <ReferenceLine
                x={curDistKm}
                stroke="#39FF14"
                strokeWidth={2}
                label={{ value: 'ROVER', fill: '#39FF14', fontSize: 10, position: 'top' }}
              />

              <Line
                yAxisId="soc"
                type="monotone"
                dataKey="batterySoc"
                name="Battery SoC (%)"
                stroke="#39FF14"
                strokeWidth={2.5}
                dot={false}
              />
              <Line
                yAxisId="sun"
                type="monotone"
                dataKey="sunExposure"
                name="Solar Exposure (%)"
                stroke="#FFD700"
                strokeWidth={1.5}
                dot={false}
              />
            </LineChart>
          )}
        </ResponsiveContainer>
      </div>
    </div>
  );
}
