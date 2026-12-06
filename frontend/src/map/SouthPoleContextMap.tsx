import React, { useEffect, useRef, useState } from 'react';
import { IceTarget, LandingZone, Waypoint } from '../types';

const IMG_URL = '/textures/lunar_south_pole_lroc.jpg';
const SIDECAR_URL = '/textures/lunar_south_pole_lroc.json';
const MOON_RADIUS_M = 1737400;

interface BasemapSidecar {
  source: string;
  licence: string;
  span_m: number;
  lon0_bearing_deg: number;
}

interface SouthPoleContextMapProps {
  siteName: string;
  siteLonlat?: [number, number];
  iceTargets: IceTarget[];
  landingZones: LandingZone[];
  waypoints: Waypoint[];
}

export default function SouthPoleContextMap({
  siteName,
  siteLonlat = [82.31, -87.39],
  iceTargets,
  landingZones,
  waypoints,
}: SouthPoleContextMapProps) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const [img, setImg] = useState<HTMLImageElement | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [sidecar, setSidecar] = useState<BasemapSidecar>({
    source: 'LROC WAC South Pole Mosaic (PIA13523)',
    licence: 'Public Domain (NASA / GSFC / ASU)',
    span_m: 600000,
    lon0_bearing_deg: 180,
  });

  useEffect(() => {
    let active = true;
    fetch(SIDECAR_URL)
      .then((r) => (r.ok ? r.json() : null))
      .then((data) => {
        if (active && data?.span_m) setSidecar(data);
      })
      .catch(() => undefined);

    const image = new Image();
    image.src = IMG_URL;
    image.onload = () => {
      if (active) {
        setLoadError(null);
        setImg(image);
      }
    };
    image.onerror = () => {
      if (active) setLoadError('LROC basemap texture failed to decode');
    };
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas || !img) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    const SIZE = 480;
    canvas.width = SIZE;
    canvas.height = SIZE;
    ctx.clearRect(0, 0, SIZE, SIZE);
    ctx.drawImage(img, 0, 0, SIZE, SIZE);

    const toPx = (lon: number, lat: number): [number, number] => {
      const colatRad = ((90 + lat) * Math.PI) / 180;
      const r = 2 * MOON_RADIUS_M * Math.tan(colatRad / 2);
      const bearing = ((lon + sidecar.lon0_bearing_deg) * Math.PI) / 180;
      const half = SIZE / 2;
      const frac = r / sidecar.span_m;
      return [
        half + frac * SIZE * Math.sin(bearing),
        half - frac * SIZE * Math.cos(bearing),
      ];
    };

    // Planned traverse polyline
    if (waypoints.length > 1) {
      ctx.strokeStyle = '#f4f2ed';
      ctx.lineWidth = 1.6;
      ctx.beginPath();
      waypoints.forEach((wp, i) => {
        const [px, py] = toPx(wp.lonlat[0], wp.lonlat[1]);
        if (i === 0) ctx.moveTo(px, py);
        else ctx.lineTo(px, py);
      });
      ctx.stroke();
    }

    // Landing zones (sun amber)
    landingZones.forEach((z) => {
      const [px, py] = toPx(z.lonlat[0], z.lonlat[1]);
      ctx.strokeStyle = '#e8b85b';
      ctx.lineWidth = 1.6;
      ctx.beginPath();
      ctx.arc(px, py, 4.5, 0, Math.PI * 2);
      ctx.stroke();
    });

    // Ice targets (glacial ice)
    iceTargets.forEach((t) => {
      const [px, py] = toPx(t.lonlat[0], t.lonlat[1]);
      ctx.fillStyle = '#a8d5e5';
      ctx.beginPath();
      ctx.arc(px, py, 3.5, 0, Math.PI * 2);
      ctx.fill();
    });

    // Site locator reticle
    const [sx, sy] = toPx(siteLonlat[0], siteLonlat[1]);
    ctx.strokeStyle = '#f4f2ed';
    ctx.lineWidth = 1.2;
    ctx.beginPath();
    ctx.moveTo(sx - 10, sy);
    ctx.lineTo(sx + 10, sy);
    ctx.moveTo(sx, sy - 10);
    ctx.lineTo(sx, sy + 10);
    ctx.stroke();
    ctx.strokeStyle = '#e8b85b';
    ctx.beginPath();
    ctx.arc(sx, sy, 7, 0, Math.PI * 2);
    ctx.stroke();

    // 50 km scale bar
    const barPx = (50000 / sidecar.span_m) * SIZE;
    const x0 = 14;
    const y0 = SIZE - 16;
    ctx.strokeStyle = '#ece9e1';
    ctx.lineWidth = 1.5;
    ctx.beginPath();
    ctx.moveTo(x0, y0);
    ctx.lineTo(x0 + barPx, y0);
    ctx.stroke();
    ctx.font = '11px monospace';
    ctx.fillStyle = '#ece9e1';
    ctx.fillText('50 km', x0, y0 - 6);
  }, [img, sidecar, iceTargets, landingZones, waypoints, siteLonlat]);

  return (
    <div className="panel-surface rounded-md p-3 space-y-2">
      <div className="flex items-center justify-between text-xs">
        <span className="font-medium text-regolith-ink">South Pole Context</span>
        <span className="font-data text-regolith-muted">LROC WAC 600 km</span>
      </div>

      {loadError ? (
        <div className="aspect-square rounded border border-white/10 flex items-center justify-center p-4 text-center text-xs text-hazard">
          {loadError}
        </div>
      ) : (
        <canvas
          ref={canvasRef}
          className="w-full aspect-square rounded border border-white/10 bg-black/40"
          aria-label={`LROC South Pole context map centred on ${siteName}`}
        />
      )}

      <div className="flex items-center justify-between text-xs text-regolith-muted">
        <span className="flex items-center gap-1.5">
          <span className="w-2 h-2 rounded-full border border-sun inline-block" />
          Landing
        </span>
        <span className="flex items-center gap-1.5">
          <span className="w-2 h-2 rounded-full bg-ice inline-block" />
          Candidates
        </span>
        <span className="flex items-center gap-1.5">
          <span className="w-3 h-0.5 bg-white inline-block" />
          Route
        </span>
      </div>
      <p className="text-xs text-regolith-muted leading-tight">{sidecar.licence}</p>
    </div>
  );
}
