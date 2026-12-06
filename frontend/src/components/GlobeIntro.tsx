import React, { useMemo, useRef, useState } from 'react';
import { Canvas, useFrame } from '@react-three/fiber';
import * as THREE from 'three';

interface GlobeIntroProps {
  siteName: string;
  siteLonlat: [number, number];
  sunAzimuthDeg: number;
  onComplete: () => void;
}

function LunarSphere({
  siteLonlat,
  progress,
}: {
  siteLonlat: [number, number];
  progress: number;
}) {
  const groupRef = useRef<THREE.Group>(null);
  const texture = useMemo(() => {
    const tex = new THREE.TextureLoader().load('/textures/lunar_south_pole_lroc.jpg');
    tex.colorSpace = THREE.SRGBColorSpace;
    return tex;
  }, []);

  // Target marker at south-polar latitude/longitude on unit sphere
  const markerPos = useMemo(() => {
    const [lon, lat] = siteLonlat;
    const phi = ((90 - lat) * Math.PI) / 180;
    const theta = ((lon + 180) * Math.PI) / 180;
    const r = 1.015;
    return new THREE.Vector3(
      -r * Math.sin(phi) * Math.cos(theta),
      r * Math.cos(phi),
      r * Math.sin(phi) * Math.sin(theta)
    );
  }, [siteLonlat]);

  useFrame(({ camera }) => {
    // Dolly from equatorial view toward lunar south pole as progress 0 -> 1
    const t = THREE.MathUtils.smoothstep(progress, 0, 1);
    camera.position.set(
      THREE.MathUtils.lerp(2.6, 0.35, t),
      THREE.MathUtils.lerp(0.6, -2.15, t),
      THREE.MathUtils.lerp(2.9, 0.55, t)
    );
    camera.lookAt(0, THREE.MathUtils.lerp(0, -0.95, t), 0);
  });

  return (
    <group ref={groupRef}>
      <mesh>
        <sphereGeometry args={[1.0, 64, 48]} />
        <meshStandardMaterial
          map={texture}
          color="#9e998e"
          roughness={0.92}
          metalness={0.02}
        />
      </mesh>
      {/* South pole site reticle */}
      <mesh position={markerPos}>
        <sphereGeometry args={[0.024, 16, 16]} />
        <meshBasicMaterial color="#e8b85b" />
      </mesh>
    </group>
  );
}

export default function GlobeIntro({
  siteName,
  siteLonlat,
  onComplete,
}: GlobeIntroProps) {
  const [progress, setProgress] = useState(0);
  const reducedMotion =
    typeof window !== 'undefined' &&
    window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;

  React.useEffect(() => {
    if (reducedMotion) {
      onComplete();
      return;
    }
    const start = performance.now();
    const duration = 1800;
    let raf = 0;
    const step = (now: number) => {
      const p = Math.min((now - start) / duration, 1);
      setProgress(p);
      if (p < 1) {
        raf = requestAnimationFrame(step);
      } else {
        setTimeout(onComplete, 220);
      }
    };
    raf = requestAnimationFrame(step);
    return () => cancelAnimationFrame(raf);
  }, [onComplete, reducedMotion]);

  if (reducedMotion) return null;

  return (
    <div
      className="absolute inset-0 z-30 flex flex-col items-center justify-end pb-10 transition-opacity duration-300"
      style={{
        backgroundColor: 'var(--bg)',
        opacity: progress > 0.88 ? Math.max(0, (1 - progress) / 0.12) : 1,
      }}
    >
      <div className="absolute inset-0">
        <Canvas camera={{ position: [2.6, 0.6, 2.9], fov: 40 }}>
          <color attach="background" args={['#151412']} />
          <ambientLight intensity={0.14} />
          <directionalLight position={[-4, -0.4, 2.5]} intensity={2.1} color="#f5ecd8" />
          <LunarSphere siteLonlat={siteLonlat} progress={progress} />
        </Canvas>
      </div>

      <div className="relative z-10 panel-elevated rounded-md px-5 py-3 flex items-center gap-6">
        <div>
          <p className="text-xs text-regolith-muted">Descending to Lunar South Pole</p>
          <p className="font-display text-xl text-regolith-ink">
            {siteName}{' '}
            <span className="font-data text-xs text-sun ml-2">
              {Math.abs(siteLonlat[1]).toFixed(2)}°S {siteLonlat[0].toFixed(2)}°E
            </span>
          </p>
        </div>
        <button
          type="button"
          onClick={onComplete}
          className="px-3 py-1.5 text-xs rounded border border-white/15 hover:bg-white/10 text-regolith-ink"
        >
          Skip Descent
        </button>
      </div>
    </div>
  );
}
