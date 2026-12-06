import React, { useMemo, useState } from 'react';
import {
  Area,
  AreaChart,
  CartesianGrid,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { Waypoint } from '../types';

interface TraversalChartProps {
  waypoints: Waypoint[];
  currentIndex: number;
  maxSlopeDeg: number;
  reserveSocPct: number;
  onSeekIndex?: (index: number) => void;
}

export default function TraversalChart({
  waypoints,
  currentIndex,
  maxSlopeDeg,
  reserveSocPct,
  onSeekIndex,
}: TraversalChartProps) {
  const [activeTab, setActiveTab] = useState<'elevation' | 'energy'>('elevation');

  const chartData = useMemo(() => {
    if (!waypoints || waypoints.length === 0) return [];
    const step = Math.max(1, Math.floor(waypoints.length / 90));
    return waypoints
      .filter((_, idx) => idx % step === 0 || idx === waypoints.length - 1)
      .map((wp) => ({
        index: wp.seq,
        distM: Math.round(wp.distance_from_start),
        elevation: +wp.elevation.toFixed(1),
        slope: +wp.slope.toFixed(1),
        batterySoc: +wp.battery_soc.toFixed(1),
        sunExposure: +(wp.sun_exposure * 100).toFixed(0),
      }));
  }, [waypoints]);

  const curDistM =
    waypoints.length > 0 && waypoints[currentIndex]
      ? Math.round(waypoints[currentIndex].distance_from_start)
      : 0;

  if (waypoints.length === 0) return null;

  return (
    <div className="panel-surface rounded-md p-3 space-y-2 pointer-events-auto">
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs font-medium text-regolith-ink">Traverse Profile</span>
        <div className="flex items-center gap-1 border border-white/10 rounded p-0.5 text-xs">
          <button
            type="button"
            onClick={() => setActiveTab('elevation')}
            className={`px-2.5 py-0.5 rounded ${
              activeTab === 'elevation'
                ? 'bg-regolith-ink text-regolith-bg font-medium'
                : 'text-regolith-muted hover:text-regolith-ink'
            }`}
          >
            Elevation &amp; Slope
          </button>
          <button
            type="button"
            onClick={() => setActiveTab('energy')}
            className={`px-2.5 py-0.5 rounded ${
              activeTab === 'energy'
                ? 'bg-regolith-ink text-regolith-bg font-medium'
                : 'text-regolith-muted hover:text-regolith-ink'
            }`}
          >
            Battery SoC &amp; Sun
          </button>
        </div>
      </div>

      <div className="h-36 w-full">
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
              <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.06)" />
              <XAxis dataKey="distM" stroke="#9b9488" tick={{ fontSize: 11 }} unit=" m" />
              <YAxis yAxisId="elev" stroke="#a8d5e5" tick={{ fontSize: 11 }} domain={['auto', 'auto']} unit=" m" />
              <YAxis yAxisId="slope" orientation="right" stroke="#c96550" tick={{ fontSize: 11 }} domain={[0, 25]} unit="°" />
              <Tooltip
                contentStyle={{
                  backgroundColor: '#1f1d1a',
                  borderColor: 'rgba(255,255,255,0.18)',
                  borderRadius: '6px',
                  fontSize: '12px',
                }}
              />
              <ReferenceLine yAxisId="slope" y={maxSlopeDeg} stroke="#c96550" strokeDasharray="4 4" />
              <ReferenceLine yAxisId="elev" x={curDistM} stroke="#f4f2ed" strokeWidth={1.5} />
              <Area
                yAxisId="elev"
                type="monotone"
                dataKey="elevation"
                name="Elevation (m)"
                stroke="#a8d5e5"
                fill="#a8d5e5"
                fillOpacity={0.14}
                strokeWidth={2}
                isAnimationActive={false}
              />
              <Line
                yAxisId="slope"
                type="monotone"
                dataKey="slope"
                name="Segment Slope (°)"
                stroke="#c96550"
                strokeWidth={1.5}
                dot={false}
                isAnimationActive={false}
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
              <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.06)" />
              <XAxis dataKey="distM" stroke="#9b9488" tick={{ fontSize: 11 }} unit=" m" />
              <YAxis yAxisId="soc" stroke="#f4f2ed" tick={{ fontSize: 11 }} domain={[0, 100]} unit="%" />
              <YAxis yAxisId="sun" orientation="right" stroke="#e8b85b" tick={{ fontSize: 11 }} domain={[0, 100]} unit="%" />
              <Tooltip
                contentStyle={{
                  backgroundColor: '#1f1d1a',
                  borderColor: 'rgba(255,255,255,0.18)',
                  borderRadius: '6px',
                  fontSize: '12px',
                }}
              />
              <ReferenceLine yAxisId="soc" y={reserveSocPct} stroke="#c96550" strokeDasharray="4 4" />
              <ReferenceLine yAxisId="soc" x={curDistM} stroke="#f4f2ed" strokeWidth={1.5} />
              <Line
                yAxisId="soc"
                type="monotone"
                dataKey="batterySoc"
                name="Battery SoC (%)"
                stroke="#f4f2ed"
                strokeWidth={2}
                dot={false}
                isAnimationActive={false}
              />
              <Line
                yAxisId="sun"
                type="monotone"
                dataKey="sunExposure"
                name="Solar Exposure (%)"
                stroke="#e8b85b"
                strokeWidth={1.5}
                dot={false}
                isAnimationActive={false}
              />
            </LineChart>
          )}
        </ResponsiveContainer>
      </div>
    </div>
  );
}
