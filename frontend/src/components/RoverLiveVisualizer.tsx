import React, { useMemo, useRef } from 'react';
import { useFrame } from '@react-three/fiber';
import * as THREE from 'three';
import { Waypoint } from '../types';
import { computeRoverYawRad } from '../utils/roverMath';

interface RoverLiveVisualizerProps {
  waypoints: Waypoint[];
  simTimeRef: React.MutableRefObject<number>;
  isPlayingRef: React.MutableRefObject<boolean>;
  speedRef: React.MutableRefObject<number>;
  toSceneCoords: (x: number, y: number, z: number) => [number, number, number];
  sunAzimuth: number;
  sunElevation: number;
}

const DUST_COUNT = 24;

export default function RoverLiveVisualizer({
  waypoints,
  simTimeRef,
  isPlayingRef,
  speedRef,
  toSceneCoords,
  sunAzimuth,
  sunElevation,
}: RoverLiveVisualizerProps) {
  const roverGroupRef = useRef<THREE.Group>(null);
  const wheelsRef = useRef<THREE.Mesh[]>([]);
  const solarPanelRef = useRef<THREE.Group>(null);
  const headlightRef = useRef<THREE.SpotLight>(null);
  const dustRef = useRef<THREE.InstancedMesh>(null);

  const wheelRotationRef = useRef<number>(0);
  const targetPosVec = useRef(new THREE.Vector3());
  const targetQuat = useRef(new THREE.Quaternion());
  const eulerScratch = useRef(new THREE.Euler(0, 0, 0, 'YXZ'));
  const dummyObj = useRef(new THREE.Object3D());
  const dustState = useRef(
    Array.from({ length: DUST_COUNT }, (_, i) => ({
      age: (i / DUST_COUNT) * 1.2,
      pos: new THREE.Vector3(),
      vel: new THREE.Vector3(),
    }))
  );

  const materials = useMemo(
    () => ({
      chassis: new THREE.MeshStandardMaterial({ color: '#c8a44d', metalness: 0.78, roughness: 0.3 }),
      solar: new THREE.MeshStandardMaterial({ color: '#182b45', metalness: 0.85, roughness: 0.2 }),
      wheel: new THREE.MeshStandardMaterial({ color: '#2b2a28', metalness: 0.65, roughness: 0.5 }),
      darkMetal: new THREE.MeshStandardMaterial({ color: '#1d1c1a', metalness: 0.75, roughness: 0.35 }),
      lens: new THREE.MeshStandardMaterial({ color: '#d9ecff', emissive: '#a6d2e6', emissiveIntensity: 0.45 }),
    }),
    []
  );

  const initialPos = useMemo(() => {
    if (!waypoints.length) return [0, 0, 0] as [number, number, number];
    const [sx, sy, sz] = toSceneCoords(waypoints[0].x, waypoints[0].y, waypoints[0].elevation);
    return [sx, sy + 0.32, sz] as [number, number, number];
  }, [waypoints, toSceneCoords]);

  useFrame((_, delta) => {
    if (!roverGroupRef.current || waypoints.length === 0) return;
    const t = simTimeRef.current;

    // Binary search current segment along waypoints by elapsed_s
    let idx = 0;
    const last = waypoints.length - 1;
    if (t >= waypoints[last].elapsed_s) {
      idx = last;
    } else if (t > 0) {
      let lo = 0;
      let hi = last;
      while (lo < hi) {
        const mid = (lo + hi + 1) >> 1;
        if (waypoints[mid].elapsed_s <= t) lo = mid;
        else hi = mid - 1;
      }
      idx = lo;
    }

    const wpA = waypoints[idx];
    const wpB = waypoints[Math.min(idx + 1, last)];
    const segDt = wpB.elapsed_s - wpA.elapsed_s;
    const alpha = segDt > 1e-4 ? THREE.MathUtils.clamp((t - wpA.elapsed_s) / segDt, 0, 1) : 0;

    const wx = THREE.MathUtils.lerp(wpA.x, wpB.x, alpha);
    const wy = THREE.MathUtils.lerp(wpA.y, wpB.y, alpha);
    const wz = THREE.MathUtils.lerp(wpA.elevation, wpB.elevation, alpha);
    const [sx, sy, sz] = toSceneCoords(wx, wy, wz);
    targetPosVec.current.set(sx, sy + 0.32, sz);

    // Frame-rate independent damping
    const smoothFactor = 1 - Math.exp(-12 * Math.min(delta, 0.1));
    roverGroupRef.current.position.lerp(targetPosVec.current, smoothFactor);

    // Heading: rover forward axis is +Z, scene East is +X, scene North is -Z -> atan2(dx, -dy) (fixes F-03!)
    const dx = wpB.x - wpA.x;
    const dy = wpB.y - wpA.y;
    const headingRad = computeRoverYawRad(dx, dy, wpA.heading);

    const pitchRad = (THREE.MathUtils.lerp(wpA.pitch, wpB.pitch, alpha) * Math.PI) / 180;
    const rollRad = (THREE.MathUtils.lerp(wpA.roll, wpB.roll, alpha) * Math.PI) / 180;

    eulerScratch.current.set(pitchRad, headingRad, rollRad, 'YXZ');
    targetQuat.current.setFromEuler(eulerScratch.current);
    roverGroupRef.current.quaternion.slerp(targetQuat.current, smoothFactor);

    // Headlight only active inside shadowed PSR
    if (headlightRef.current) {
      headlightRef.current.intensity = wpA.lit ? 0.0 : 2.2;
    }

    // Wheels & short-lived regolith dust puffs when traversing
    if (isPlayingRef.current) {
      const speed = wpA.speed_ms * speedRef.current;
      wheelRotationRef.current += (speed / 0.15) * delta * 2.2;
      for (const wheel of wheelsRef.current) {
        if (wheel) wheel.rotation.x = wheelRotationRef.current;
      }
    }

    if (dustRef.current) {
      const moving = isPlayingRef.current;
      for (let i = 0; i < DUST_COUNT; i++) {
        const p = dustState.current[i];
        p.age += delta * (moving ? 1.8 : 3.0);
        if (p.age >= 1.0 && moving) {
          p.age = 0;
          const side = i % 2 === 0 ? -0.45 : 0.45;
          p.pos.set(
            roverGroupRef.current.position.x + side * Math.cos(headingRad),
            roverGroupRef.current.position.y - 0.18,
            roverGroupRef.current.position.z - side * Math.sin(headingRad)
          );
          p.vel.set((Math.random() - 0.5) * 0.25, 0.35 + Math.random() * 0.25, (Math.random() - 0.5) * 0.25);
        }
        if (p.age < 1.0 && moving) {
          p.pos.addScaledVector(p.vel, delta);
          p.vel.y -= 0.65 * delta; // lunar 1/6 g ballistic fall
          const sc = (1 - p.age) * 0.12;
          dummyObj.current.position.copy(p.pos);
          dummyObj.current.scale.setScalar(Math.max(sc, 0.001));
        } else {
          dummyObj.current.position.set(0, -999, 0);
          dummyObj.current.scale.setScalar(0.001);
        }
        dummyObj.current.updateMatrix();
        dustRef.current.setMatrixAt(i, dummyObj.current.matrix);
      }
      dustRef.current.instanceMatrix.needsUpdate = true;
    }

    // Solar panel tracks Sun vector
    if (solarPanelRef.current) {
      const sunAzRad = (sunAzimuth * Math.PI) / 180;
      const sunElRad = (sunElevation * Math.PI) / 180;
      solarPanelRef.current.rotation.x = THREE.MathUtils.lerp(
        solarPanelRef.current.rotation.x,
        -sunElRad * 1.2,
        smoothFactor
      );
      solarPanelRef.current.rotation.y = THREE.MathUtils.lerp(
        solarPanelRef.current.rotation.y,
        sunAzRad - headingRad,
        smoothFactor
      );
    }
  });

  return (
    <>
      <group ref={roverGroupRef} position={initialPos}>
        {/* Chassis Body */}
        <mesh position={[0, 0.28, 0]} material={materials.chassis}>
          <boxGeometry args={[0.72, 0.26, 1.04]} />
        </mesh>

        {/* Top Deck */}
        <mesh position={[0, 0.43, 0.08]} material={materials.darkMetal}>
          <boxGeometry args={[0.62, 0.07, 0.76]} />
        </mesh>

        {/* Articulating Solar Array */}
        <group ref={solarPanelRef} position={[0, 0.5, -0.14]}>
          <mesh position={[0, 0.04, 0]} material={materials.darkMetal}>
            <cylinderGeometry args={[0.04, 0.04, 0.08, 10]} />
          </mesh>
          <mesh position={[0, 0.08, 0]} material={materials.solar}>
            <boxGeometry args={[1.28, 0.02, 0.82]} />
          </mesh>
        </group>

        {/* NavCam Mast */}
        <group position={[0.2, 0.46, 0.36]}>
          <mesh position={[0, 0.22, 0]} material={materials.darkMetal}>
            <cylinderGeometry args={[0.022, 0.022, 0.44, 10]} />
          </mesh>
          <mesh position={[0, 0.46, 0]} material={materials.darkMetal}>
            <boxGeometry args={[0.15, 0.08, 0.11]} />
          </mesh>
          <mesh position={[-0.04, 0.46, 0.06]} rotation={[Math.PI / 2, 0, 0]} material={materials.lens}>
            <cylinderGeometry args={[0.018, 0.018, 0.02, 10]} />
          </mesh>
          <mesh position={[0.04, 0.46, 0.06]} rotation={[Math.PI / 2, 0, 0]} material={materials.lens}>
            <cylinderGeometry args={[0.018, 0.018, 0.02, 10]} />
          </mesh>
        </group>

        {/* High-Gain Antenna */}
        <group position={[-0.2, 0.48, -0.3]}>
          <mesh position={[0, 0.11, 0]} material={materials.darkMetal}>
            <cylinderGeometry args={[0.018, 0.018, 0.22, 8]} />
          </mesh>
          <mesh position={[0, 0.24, 0]} rotation={[0.4, 0, 0]} material={materials.chassis}>
            <sphereGeometry args={[0.13, 14, 8, 0, Math.PI * 2, 0, Math.PI / 2.5]} />
          </mesh>
        </group>

        {/* 6-Wheel Rocker-Bogie */}
        {[
          { x: -0.45, y: 0.13, z: 0.4 },
          { x: -0.45, y: 0.13, z: 0.0 },
          { x: -0.45, y: 0.13, z: -0.4 },
          { x: 0.45, y: 0.13, z: 0.4 },
          { x: 0.45, y: 0.13, z: 0.0 },
          { x: 0.45, y: 0.13, z: -0.4 },
        ].map((pos, idx) => (
          <group key={idx} position={[pos.x, pos.y, pos.z]}>
            <mesh
              ref={(el) => {
                if (el) wheelsRef.current[idx] = el;
              }}
              rotation={[0, 0, Math.PI / 2]}
              material={materials.wheel}
            >
              <cylinderGeometry args={[0.12, 0.12, 0.09, 14]} />
            </mesh>
          </group>
        ))}

        {/* Single PSR Headlight (0 intensity in sunlit terrain) */}
        <spotLight
          ref={headlightRef}
          position={[0, 0.34, 0.54]}
          color="#f4eee1"
          intensity={0}
          angle={0.55}
          penumbra={0.5}
          distance={9}
        />

        {/* Blob Shadow */}
        <mesh position={[0, -0.24, 0]} rotation={[-Math.PI / 2, 0, 0]}>
          <circleGeometry args={[0.7, 20]} />
          <meshBasicMaterial color="#0b0a09" transparent opacity={0.45} depthWrite={false} />
        </mesh>
      </group>

      {/* Instanced Regolith Dust Puffs */}
      <instancedMesh ref={dustRef} args={[undefined, undefined, DUST_COUNT]}>
        <dodecahedronGeometry args={[1, 0]} />
        <meshStandardMaterial color="#8b8478" roughness={1} transparent opacity={0.55} />
      </instancedMesh>
    </>
  );
}
