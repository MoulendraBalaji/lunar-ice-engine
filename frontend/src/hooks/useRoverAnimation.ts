import { useState, useEffect, useRef, useCallback } from 'react';
import { Waypoint } from '../types';

interface UseRoverAnimationProps {
  waypoints: Waypoint[];
  initialSpeed?: number;
}

/**
 * Drives rover playback on simulation elapsed time using refs so the 3D scene
 * interpolates smoothly along the polyline at 60 fps while React HUD / Recharts
 * state updates are throttled to ~10 Hz (fixing audit F-02).
 */
export function useRoverAnimation({
  waypoints,
  initialSpeed = 25,
}: UseRoverAnimationProps) {
  const [isPlaying, setIsPlaying] = useState<boolean>(false);
  const [playbackSpeed, setPlaybackSpeed] = useState<number>(initialSpeed);
  const [currentIndex, setCurrentIndex] = useState<number>(0);
  const [progress, setProgress] = useState<number>(0);

  const simTimeRef = useRef<number>(0);
  const isPlayingRef = useRef<boolean>(false);
  const speedRef = useRef<number>(initialSpeed);
  const waypointsRef = useRef<Waypoint[]>(waypoints);
  const lastFrameRef = useRef<number | null>(null);
  const lastUiPublishRef = useRef<number>(0);
  const rafRef = useRef<number>();

  waypointsRef.current = waypoints;
  speedRef.current = playbackSpeed;
  isPlayingRef.current = isPlaying;

  const totalDuration =
    waypoints.length > 0 ? Math.max(waypoints[waypoints.length - 1].elapsed_s, 1) : 1;

  const findIndexAtTime = useCallback((t: number): number => {
    const wps = waypointsRef.current;
    if (wps.length === 0) return 0;
    if (t <= 0) return 0;
    const last = wps.length - 1;
    if (t >= wps[last].elapsed_s) return last;
    let lo = 0;
    let hi = last;
    while (lo < hi) {
      const mid = (lo + hi + 1) >> 1;
      if (wps[mid].elapsed_s <= t) lo = mid;
      else hi = mid - 1;
    }
    return lo;
  }, []);

  const play = useCallback(() => {
    const wps = waypointsRef.current;
    if (wps.length < 2) return;
    const endT = wps[wps.length - 1].elapsed_s;
    if (simTimeRef.current >= endT) {
      simTimeRef.current = 0;
      setCurrentIndex(0);
      setProgress(0);
    }
    setIsPlaying(true);
  }, []);

  const pause = useCallback(() => setIsPlaying(false), []);

  const reset = useCallback(() => {
    setIsPlaying(false);
    simTimeRef.current = 0;
    setCurrentIndex(0);
    setProgress(0);
  }, []);

  const seek = useCallback((index: number) => {
    const wps = waypointsRef.current;
    if (wps.length === 0) return;
    const clamped = Math.max(0, Math.min(index, wps.length - 1));
    simTimeRef.current = wps[clamped].elapsed_s;
    setCurrentIndex(clamped);
    const dur = Math.max(wps[wps.length - 1].elapsed_s, 1);
    setProgress(simTimeRef.current / dur);
  }, []);

  const seekProgress = useCallback(
    (p: number) => {
      const wps = waypointsRef.current;
      if (wps.length === 0) return;
      const clampedP = Math.max(0, Math.min(1, p));
      const dur = Math.max(wps[wps.length - 1].elapsed_s, 1);
      simTimeRef.current = clampedP * dur;
      setCurrentIndex(findIndexAtTime(simTimeRef.current));
      setProgress(clampedP);
    },
    [findIndexAtTime]
  );

  useEffect(() => {
    if (!isPlaying || waypoints.length < 2) {
      lastFrameRef.current = null;
      return;
    }

    const tick = (now: number) => {
      if (lastFrameRef.current !== null) {
        const dtWall = Math.min((now - lastFrameRef.current) / 1000, 0.1);
        // Scale multiplier: 1x = 10 sim-seconds per wall-second so multi-hour lunar traverses scrub smoothly
        simTimeRef.current += dtWall * speedRef.current * 10.0;
        const wps = waypointsRef.current;
        const dur = Math.max(wps[wps.length - 1].elapsed_s, 1);

        if (simTimeRef.current >= dur) {
          simTimeRef.current = dur;
          setCurrentIndex(wps.length - 1);
          setProgress(1);
          setIsPlaying(false);
          return;
        }

        // Throttle React state updates to ~10 Hz (100 ms) so Recharts never stutters
        if (now - lastUiPublishRef.current >= 100) {
          lastUiPublishRef.current = now;
          setCurrentIndex(findIndexAtTime(simTimeRef.current));
          setProgress(simTimeRef.current / dur);
        }
      }
      lastFrameRef.current = now;
      rafRef.current = requestAnimationFrame(tick);
    };

    lastFrameRef.current = performance.now();
    rafRef.current = requestAnimationFrame(tick);
    return () => {
      if (rafRef.current) cancelAnimationFrame(rafRef.current);
    };
  }, [isPlaying, waypoints.length, findIndexAtTime]);

  const currentWaypoint: Waypoint | null =
    waypoints.length > 0 ? waypoints[Math.min(currentIndex, waypoints.length - 1)] : null;

  return {
    isPlaying,
    playbackSpeed,
    currentIndex,
    progress,
    totalDuration,
    currentWaypoint,
    simTimeRef,
    isPlayingRef,
    speedRef,
    play,
    pause,
    reset,
    seek,
    seekProgress,
    setPlaybackSpeed,
  };
}
