import React, { useEffect, useRef, useState } from 'react';
import { Moon } from 'lucide-react';
import { IceTarget, LandingZone, Waypoint } from '../types';

const IMG_URL = '/textures/lunar_south_pole_lroc.jpg';
const MOON_RADIUS_M = 1737400;
const MOSAIC_SPAN_M = 600000; // PIA13523 LROC WAC mosaic width ~600 km
const DEFAULT_SITE_LONLAT: [number, number] = [139.3, -86.8]; // Faustini PSR sector
// Orientation of the mosaic: bearing (deg clockwise from image-up) where
// lunar longitude 0 lies. PIA13523 is published prime-meridian-down.
const LON0_BEARING_DEG = 180;

interface SouthPoleContextMapProps {
  visible: boolean;
  iceTargets: IceTarget[];
  landingZones: LandingZone[];
  waypoints: Waypoint[];
  siteLonlat?: [number, number];
}

function sitePlaneVec(lonDeg: number, latDeg: number): [number, number] {
  const colatRad = ((90 - Math.abs(latDeg)) * Math.PI) / 180;
  const rSite = 2 * MOON_RADIUS_M * Math.tan(colatRad / 2);
  const lonRad = (lonDeg * Math.PI) / 180;
  return [rSite * Math.sin(lonRad), rSite * Math.cos(lonRad)];
}

function tileXYToLonLat(
  xEast: number,
  yNorth: number,
  siteLonlat: [number, number]
): [number, number] {
  const [vx, vy] = sitePlaneVec(siteLonlat[0], siteLonlat[1]);
  const px = vx + xEast;
  const py = vy + yNorth;
  const r = Math.hypot(px, py);
  let lon = (Math.atan2(px, py) * 180) / Math.PI - LON0_BEARING_DEG + 360;
  lon %= 360;
  if (lon > 180) lon -= 360;
  const lat =
    -(90 - 2 * ((Math.atan(r / (2 * MOON_RADIUS_M)) * 180) / Math.PI));
  return [lon, lat];
}

export default function SouthPoleContextMap({
  visible,
  iceTargets,
  landingZones,
  waypoints,
  siteLonlat = DEFAULT_SITE_LONLAT,
}: SouthPoleContextMapProps) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const [img, setImg] = useState<HTMLImageElement | null>(null);
  const CANVAS_PX = 560;

  useEffect(() => {
    const image = new Image();
    image.src = IMG_URL;
    image.onload = () => setImg(image);
  }, [setImg]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas || !img || !visible) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    canvas.width = CANVAS_PX;
    canvas.height = CANVAS_PX;
    ctx.clearRect(0, 0, CANVAS_PX, CANVAS_PX);
    ctx.drawImage(img, 0, 0, CANVAS_PX, CANVAS_PX);

    const toPx = (lon: number, lat: number): [number, number] => {
      const colatRad = ((90 + lat) * Math.PI) / 180;
      const r = 2 * MOON_RADIUS_M * Math.tan(colatRad / 2);
      let bearing = lon + LON0_BEARING_DEG;
      bearing = (bearing * Math.PI) / 180;
      const half = CANVAS_PX / 2;
      const frac = r / MOSAIC_SPAN_M;
      return [
        half + frac * CANVAS_PX * Math.sin(bearing),
        half - frac * CANVAS_PX * Math.cos(bearing),
      ];
    };

    // Planned traverse polyline projected onto the real imagery.
    if (waypoints.length > 1) {
      ctx.strokeStyle = '#39FF14';
      ctx.lineWidth = 1.6;
      ctx.setLineDash([3, 3]);
      ctx.beginPath();
      waypoints.forEach((wp, i) => {
        const [lon, lat] = tileXYToLonLat(wp.x, wp.y, siteLonlat);
        const [px, py] = toPx(lon, lat);
        if (i === 0) ctx.moveTo(px, py);
        else ctx.lineTo(px, py);
      });
      ctx.stroke();
      ctx.setLineDash([]);

      const drawCap = (wp: Waypoint, color: string, label: string) => {
        const [lon, lat] = tileXYToLonLat(wp.x, wp.y, siteLonlat);
        const [px, py] = toPx(lon, lat);
        ctx.fillStyle = color;
        ctx.beginPath();
        ctx.arc(px, py, 4, 0, Math.PI * 2);
        ctx.fill();
        ctx.font = 'bold 11px monospace';
        ctx.fillStyle = color;
        ctx.fillText(label, px + 6, py - 5);
      };
      drawCap(waypoints[0], '#FFD700', 'S');
      drawCap(waypoints[waypoints.length - 1], '#39FF14', 'E');
    }

    // Landing zones (gold) and ice deposits (cyan) at true coordinates.
    landingZones.forEach((z) => {
      const [px, py] = toPx(z.lonlat[0], z.lonlat[1]);
      ctx.strokeStyle = '#FFD700';
      ctx.lineWidth = 1.4;
      ctx.beginPath();
      ctx.arc(px, py, 5, 0, Math.PI * 2);
      ctx.stroke();
    });
    iceTargets.forEach((t) => {
      const [px, py] = toPx(t.lonlat[0], t.lonlat[1]);
      ctx.fillStyle = '#00F0FF';
      ctx.beginPath();
      ctx.arc(px, py, 4, 0, Math.PI * 2);
      ctx.fill();
    });

    // Mission-site locator crosshair on the local DEM tile footprint.
    {
      const [sx, sy] = toPx(siteLonlat[0], siteLonlat[1]);
      ctx.strokeStyle = '#FFFFFF';
      ctx.lineWidth = 1.2;
      ctx.beginPath();
      ctx.moveTo(sx - 12, sy);
      ctx.lineTo(sx + 12, sy);
      ctx.moveTo(sx, sy - 12);
      ctx.lineTo(sx, sy + 12);
      ctx.stroke();
      ctx.strokeStyle = '#00F0FF';
      ctx.lineWidth = 1.4;
      ctx.beginPath();
      ctx.arc(sx, sy, 9, 0, Math.PI * 2);
      ctx.stroke();

      ctx.font = 'bold 10px monospace';
      ctx.fillStyle = '#FFFFFF';
      ctx.fillText('FAUSTINI PSR TILE', sx + 14, sy + 14);
      ctx.fillText(
        `${siteLonlat[1].toFixed(2)}°S ${siteLonlat[0].toFixed(2)}°E`,
        sx + 14,
        sy + 26
      );
    }

    // Scale bar: 50 km on the real mosaic.
    {
      const barM = 50000;
      const barPx = (barM / MOSAIC_SPAN_M) * CANVAS_PX;
      const x0 = 16;
      const y0 = CANVAS_PX - 18;
      ctx.strokeStyle = '#E2E8F0';
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.moveTo(x0, y0);
      ctx.lineTo(x0 + barPx, y0);
      ctx.moveTo(x0, y0 - 4);
      ctx.lineTo(x0, y0 + 4);
      ctx.moveTo(x0 + barPx, y0 - 4);
      ctx.lineTo(x0 + barPx, y0 + 4);
      ctx.stroke();
      ctx.font = '10px monospace';
      ctx.fillStyle = '#E2E8F0';
      ctx.fillText('50 km', x0 + barPx / 2 - 18, y0 - 7);
      ctx.fillText('NASA/GSFC/ASU · LROC WAC PIA13523', 16, 16);
    }
  }, [img, visible, iceTargets, landingZones, waypoints, siteLonlat]);

  if (!visible) return null;

  return (
    <div className="absolute bottom-4 left-4 z-20 w-[290px] glass-panel rounded-xl p-2.5 shadow-hud select-none">
      <div className="flex items-center gap-1.5 text-[10px] font-mono-tech font-bold tracking-wide text-slate-200 border-b border-slate-700/60 pb-1.5 mb-2">
        <Moon className="w-3.5 h-3.5 text-cyan-glow" />
        REAL S-POLE BASEMAP · PATH LOCALIZATION
        <span className="ml-auto px-1 rounded bg-cyan-glow/20 text-cyan-glow">LROC</span>
      </div>
      <canvas ref={canvasRef} className="w-full aspect-square rounded-md border border-slate-700/60" />
      <div className="flex items-center justify-between mt-1.5 text-[9px] font-mono-tech text-slate-400">
        <span className="text-solar-gold">○ LANDING ZONES</span>
        <span className="text-cyan-glow">● ICE DEPOSITS</span>
        <span className="text-neon-green">--- TRAVERSE</span>
      </div>
    </div>
  );
}
