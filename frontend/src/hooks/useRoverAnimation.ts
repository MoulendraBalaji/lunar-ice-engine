import { useState, useEffect, useRef, useCallback } from 'react';
import { Waypoint } from '../types';

interface UseRoverAnimationProps {
  waypoints: Waypoint[];
  initialSpeed?: number;
}

export function useRoverAnimation({
  waypoints,
  initialSpeed = 5,
}: UseRoverAnimationProps) {
  const [isPlaying, setIsPlaying] = useState<boolean>(false);
  const [playbackSpeed, setPlaybackSpeed] = useState<number>(initialSpeed);
  const [currentIndex, setCurrentIndex] = useState<number>(0);
  const [progress, setProgress] = useState<number>(0);

  const requestRef = useRef<number>();
  const lastTimeRef = useRef<number>();

  const totalWaypoints = waypoints.length;

  const currentWaypoint: Waypoint | null =
    totalWaypoints > 0 ? waypoints[Math.min(currentIndex, totalWaypoints - 1)] : null;

  const play = useCallback(() => {
    if (totalWaypoints === 0) return;
    if (currentIndex >= totalWaypoints - 1) {
      setCurrentIndex(0);
    }
    setIsPlaying(true);
  }, [totalWaypoints, currentIndex]);

  const pause = useCallback(() => {
    setIsPlaying(false);
  }, []);

  const reset = useCallback(() => {
    setIsPlaying(false);
    setCurrentIndex(0);
    setProgress(0);
  }, []);

  const seek = useCallback(
    (index: number) => {
      const clamped = Math.max(0, Math.min(index, totalWaypoints - 1));
      setCurrentIndex(clamped);
      setProgress(totalWaypoints > 1 ? clamped / (totalWaypoints - 1) : 0);
    },
    [totalWaypoints]
  );

  const seekProgress = useCallback(
    (p: number) => {
      const clampedP = Math.max(0, Math.min(1, p));
      const targetIdx = Math.round(clampedP * (totalWaypoints - 1));
      seek(targetIdx);
    },
    [seek, totalWaypoints]
  );

  // Animation loop
  useEffect(() => {
    if (!isPlaying || totalWaypoints < 2) return;

    let subIndex = currentIndex;

    const animate = (time: number) => {
      if (lastTimeRef.current !== undefined) {
        const delta = (time - lastTimeRef.current) / 1000;
        // Step waypoints based on delta and speed multiplier
        const step = delta * playbackSpeed * 4;
        subIndex += step;

        if (subIndex >= totalWaypoints - 1) {
          setCurrentIndex(totalWaypoints - 1);
          setProgress(1);
          setIsPlaying(false);
          return;
        }

        const nextIdx = Math.floor(subIndex);
        setCurrentIndex(nextIdx);
        setProgress(nextIdx / (totalWaypoints - 1));
      }

      lastTimeRef.current = time;
      requestRef.current = requestAnimationFrame(animate);
    };

    lastTimeRef.current = performance.now();
    requestRef.current = requestAnimationFrame(animate);

    return () => {
      if (requestRef.current) {
        cancelAnimationFrame(requestRef.current);
      }
    };
  }, [isPlaying, totalWaypoints, playbackSpeed]);

  return {
    isPlaying,
    playbackSpeed,
    currentIndex,
    progress,
    currentWaypoint,
    play,
    pause,
    reset,
    seek,
    seekProgress,
    setPlaybackSpeed,
  };
}
