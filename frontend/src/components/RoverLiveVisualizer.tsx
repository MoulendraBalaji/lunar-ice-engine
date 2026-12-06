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

const DUST_COUNT = 28;
const GROUSER_ANGLES = Array.from({ length: 8 }, (_, i) => (i * Math.PI) / 4);
const WHEEL_POSITIONS: Array<{ x: number; y: number; z: number }> = [
  { x: -0.49, y: 0.14, z: 0.44 },
  { x: -0.52, y: 0.14, z: 0.0 },
  { x: -0.49, y: 0.14, z: -0.44 },
  { x: 0.49, y: 0.14, z: 0.44 },
  { x: 0.52, y: 0.14, z: 0.0 },
  { x: 0.49, y: 0.14, z: -0.44 },
];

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
  const wheelsRef = useRef<THREE.Group[]>([]);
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
      mliGold: new THREE.MeshStandardMaterial({
        color: '#c89b3c',
        metalness: 0.88,
        roughness: 0.26,
      }),
      titanium: new THREE.MeshStandardMaterial({
        color: '#8f96a0',
        metalness: 0.82,
        roughness: 0.3,
      }),
      ceramicWhite: new THREE.MeshStandardMaterial({
        color: '#dcd8ce',
        metalness: 0.12,
        roughness: 0.42,
      }),
      radiatorDark: new THREE.MeshStandardMaterial({
        color: '#1c1f24',
        metalness: 0.72,
        roughness: 0.38,
      }),
      solarCell: new THREE.MeshStandardMaterial({
        color: '#11223d',
        metalness: 0.88,
        roughness: 0.18,
      }),
      tireCarbon: new THREE.MeshStandardMaterial({
        color: '#232426',
        metalness: 0.45,
        roughness: 0.65,
      }),
      lens: new THREE.MeshStandardMaterial({
        color: '#b8e0f2',
        emissive: '#76b5d1',
        emissiveIntensity: 0.5,
        metalness: 0.9,
        roughness: 0.1,
      }),
      beaconCyan: new THREE.MeshStandardMaterial({
        color: '#a6d2e6',
        emissive: '#a6d2e6',
        emissiveIntensity: 0.75,
      }),
      drillBit: new THREE.MeshStandardMaterial({
        color: '#b4bcc6',
        metalness: 0.92,
        roughness: 0.2,
      }),
    }),
    []
  );

  const hgaDishGeometry = useMemo(() => {
    const pts: THREE.Vector2[] = [];
    for (let i = 0; i <= 10; i++) {
      const r = (i / 10) * 0.16;
      const y = 1.15 * r * r;
      pts.push(new THREE.Vector2(r, y));
    }
    return new THREE.LatheGeometry(pts, 24);
  }, []);

  const initialPos = useMemo(() => {
    if (!waypoints.length) return [0, 0, 0] as [number, number, number];
    const [sx, sy, sz] = toSceneCoords(waypoints[0].x, waypoints[0].y, waypoints[0].elevation);
    return [sx, sy + 0.34, sz] as [number, number, number];
  }, [waypoints, toSceneCoords]);

  useFrame((_, delta) => {
    if (!roverGroupRef.current || waypoints.length === 0) return;
    const t = simTimeRef.current;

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
    targetPosVec.current.set(sx, sy + 0.34, sz);

    const smoothFactor = 1 - Math.exp(-12 * Math.min(delta, 0.1));
    roverGroupRef.current.position.lerp(targetPosVec.current, smoothFactor);

    const dx = wpB.x - wpA.x;
    const dy = wpB.y - wpA.y;
    const headingRad = computeRoverYawRad(dx, dy, wpA.heading);

    const pitchRad = (THREE.MathUtils.lerp(wpA.pitch, wpB.pitch, alpha) * Math.PI) / 180;
    const rollRad = (THREE.MathUtils.lerp(wpA.roll, wpB.roll, alpha) * Math.PI) / 180;

    eulerScratch.current.set(pitchRad, headingRad, rollRad, 'YXZ');
    targetQuat.current.setFromEuler(eulerScratch.current);
    roverGroupRef.current.quaternion.slerp(targetQuat.current, smoothFactor);

    if (headlightRef.current) {
      headlightRef.current.intensity = wpA.lit ? 0.0 : 2.6;
    }

    if (isPlayingRef.current) {
      const speed = wpA.speed_ms * speedRef.current;
      wheelRotationRef.current += (speed * delta * 6.0) / 0.135;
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
          const side = i % 2 === 0 ? -0.5 : 0.5;
          p.pos.set(
            roverGroupRef.current.position.x + side * Math.cos(headingRad),
            roverGroupRef.current.position.y - 0.19,
            roverGroupRef.current.position.z - side * Math.sin(headingRad)
          );
          p.vel.set((Math.random() - 0.5) * 0.25, 0.35 + Math.random() * 0.25, (Math.random() - 0.5) * 0.25);
        }
        if (p.age < 1.0 && moving) {
          p.pos.addScaledVector(p.vel, delta);
          p.vel.y -= 0.65 * delta;
          const sc = (1 - p.age) * 0.11;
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

    // Articulated vertical polar solar wings rotate in azimuth toward grazing Sun
    if (solarPanelRef.current) {
      const sunAzRad = (sunAzimuth * Math.PI) / 180;
      const sunElRad = (sunElevation * Math.PI) / 180;
      solarPanelRef.current.rotation.y = THREE.MathUtils.lerp(
        solarPanelRef.current.rotation.y,
        sunAzRad - headingRad,
        smoothFactor
      );
      solarPanelRef.current.rotation.x = THREE.MathUtils.lerp(
        solarPanelRef.current.rotation.x,
        -sunElRad * 0.65,
        smoothFactor
      );
    }
  });

  return (
    <>
      <group ref={roverGroupRef} position={initialPos}>
        {/* Lower Skid Plate & Chassis Belly */}
        <mesh position={[0, 0.21, 0]} material={materials.titanium}>
          <boxGeometry args={[0.66, 0.06, 1.06]} />
        </mesh>

        {/* Gold Kapton MLI Warm Electronics Box (WEB) */}
        <mesh position={[0, 0.34, -0.02]} material={materials.mliGold}>
          <boxGeometry args={[0.68, 0.22, 0.96]} />
        </mesh>

        {/* Front & Rear Anodized Bumper Bars */}
        <mesh position={[0, 0.24, 0.53]} material={materials.radiatorDark}>
          <boxGeometry args={[0.7, 0.07, 0.08]} />
        </mesh>
        <mesh position={[0, 0.24, -0.53]} material={materials.radiatorDark}>
          <boxGeometry args={[0.68, 0.07, 0.07]} />
        </mesh>

        {/* Upper Thermal Radiator Louvre Deck */}
        <mesh position={[0, 0.47, -0.02]} material={materials.radiatorDark}>
          <boxGeometry args={[0.6, 0.05, 0.84]} />
        </mesh>
        <mesh position={[0, 0.498, -0.02]} material={materials.ceramicWhite}>
          <boxGeometry args={[0.48, 0.015, 0.68]} />
        </mesh>

        {/* Differential Pivot Tube Across Chassis */}
        <mesh position={[0, 0.31, 0.0]} rotation={[0, 0, Math.PI / 2]} material={materials.titanium}>
          <cylinderGeometry args={[0.028, 0.028, 0.92, 12]} />
        </mesh>

        {/* Left & Right Articulated Rocker-Bogie Suspension Struts */}
        {[-1, 1].map((side) => (
          <group key={side}>
            {/* Differential Pivot Block */}
            <mesh position={[side * 0.41, 0.31, 0]} material={materials.radiatorDark}>
              <boxGeometry args={[0.06, 0.08, 0.1]} />
            </mesh>
            {/* Front Rocker Tube -> Front Wheel */}
            <mesh
              position={[side * 0.44, 0.24, 0.22]}
              rotation={[Math.atan2(0.17, 0.44), 0, side * -0.14]}
              material={materials.titanium}
            >
              <cylinderGeometry args={[0.018, 0.018, 0.49, 8]} />
            </mesh>
            {/* Aft Differential Arm -> Bogie Joint */}
            <mesh
              position={[side * 0.44, 0.26, -0.11]}
              rotation={[-Math.atan2(0.08, 0.22), 0, side * -0.14]}
              material={materials.titanium}
            >
              <cylinderGeometry args={[0.018, 0.018, 0.24, 8]} />
            </mesh>
            {/* Horizontal Bogie Link connecting Mid & Rear Wheel */}
            <mesh
              position={[side * 0.48, 0.18, -0.22]}
              rotation={[Math.PI / 2, 0, 0]}
              material={materials.titanium}
            >
              <cylinderGeometry args={[0.016, 0.016, 0.46, 8]} />
            </mesh>
            {/* Vertical Axles into Wheel Hubs */}
            <mesh position={[side * 0.49, 0.19, 0.44]} material={materials.titanium}>
              <cylinderGeometry args={[0.015, 0.015, 0.11, 8]} />
            </mesh>
            <mesh position={[side * 0.5, 0.16, 0]} material={materials.titanium}>
              <cylinderGeometry args={[0.015, 0.015, 0.06, 8]} />
            </mesh>
            <mesh position={[side * 0.49, 0.16, -0.44]} material={materials.titanium}>
              <cylinderGeometry args={[0.015, 0.015, 0.06, 8]} />
            </mesh>
          </group>
        ))}

        {/* 6 Detailed Grouser Wheels with Titanium Hubs & Rotating Cleats */}
        {WHEEL_POSITIONS.map((pos, idx) => (
          <group
            key={idx}
            position={[pos.x, pos.y, pos.z]}
            ref={(el) => {
              if (el) wheelsRef.current[idx] = el;
            }}
          >
            {/* Outer Dark Carbon Wheel Barrel */}
            <mesh rotation={[0, 0, Math.PI / 2]} material={materials.tireCarbon}>
              <cylinderGeometry args={[0.135, 0.135, 0.095, 20]} />
            </mesh>
            {/* Machined Inner Aluminum Hub */}
            <mesh rotation={[0, 0, Math.PI / 2]} material={materials.titanium}>
              <cylinderGeometry args={[0.08, 0.08, 0.102, 14]} />
            </mesh>
            {/* Gold Hub Cap Spindle */}
            <mesh rotation={[0, 0, Math.PI / 2]} material={materials.mliGold}>
              <cylinderGeometry args={[0.028, 0.028, 0.112, 10]} />
            </mesh>
            {/* Radial Regolith Grouser Cleats */}
            {GROUSER_ANGLES.map((ang, gi) => (
              <mesh
                key={gi}
                position={[0, Math.cos(ang) * 0.135, Math.sin(ang) * 0.135]}
                rotation={[ang, 0, 0]}
                material={materials.titanium}
              >
                <boxGeometry args={[0.098, 0.012, 0.014]} />
              </mesh>
            ))}
          </group>
        ))}

        {/* Forward Volatile Drill & Neutron Spectrometer Fore-Boom */}
        <group position={[-0.14, 0.36, 0.56]}>
          <mesh rotation={[0.25, 0, 0]} material={materials.titanium}>
            <boxGeometry args={[0.11, 0.09, 0.24]} />
          </mesh>
          <mesh position={[0, -0.1, 0.1]} rotation={[0.12, 0, 0]} material={materials.drillBit}>
            <cylinderGeometry args={[0.014, 0.008, 0.24, 10]} />
          </mesh>
        </group>

        {/* Pan-Tilt Stereo NavCam Mast */}
        <group position={[0.22, 0.5, 0.34]}>
          <mesh position={[0, 0.23, 0]} material={materials.titanium}>
            <cylinderGeometry args={[0.022, 0.026, 0.46, 12]} />
          </mesh>
          {/* Gimbal Collar */}
          <mesh position={[0, 0.46, 0]} material={materials.radiatorDark}>
            <cylinderGeometry args={[0.036, 0.036, 0.04, 12]} />
          </mesh>
          {/* White Thermal Stereo Bar */}
          <mesh position={[0, 0.52, 0.01]} material={materials.ceramicWhite}>
            <boxGeometry args={[0.24, 0.09, 0.12]} />
          </mesh>
          {/* Dual NavCam Optics + Baffle Rings */}
          {[-0.065, 0.065].map((lx, li) => (
            <group key={li} position={[lx, 0.52, 0.075]}>
              <mesh rotation={[Math.PI / 2, 0, 0]} material={materials.radiatorDark}>
                <cylinderGeometry args={[0.026, 0.026, 0.03, 12]} />
              </mesh>
              <mesh position={[0, 0, 0.012]} rotation={[Math.PI / 2, 0, 0]} material={materials.lens}>
                <cylinderGeometry args={[0.018, 0.018, 0.012, 12]} />
              </mesh>
            </group>
          ))}
          {/* Status Laser Beacon */}
          <mesh position={[0, 0.57, 0]} material={materials.beaconCyan}>
            <sphereGeometry args={[0.015, 10, 10]} />
          </mesh>
        </group>

        {/* Aft High-Gain Parabolic X/Ka-Band Antenna */}
        <group position={[-0.22, 0.5, -0.32]}>
          <mesh position={[0, 0.11, 0]} material={materials.titanium}>
            <cylinderGeometry args={[0.018, 0.022, 0.22, 10]} />
          </mesh>
          <group position={[0, 0.23, 0]} rotation={[-0.55, 0.25, 0]}>
            <mesh geometry={hgaDishGeometry} material={materials.ceramicWhite} />
            {/* Feed Horn Post */}
            <mesh position={[0, 0.08, 0]} material={materials.titanium}>
              <cylinderGeometry args={[0.008, 0.012, 0.14, 8]} />
            </mesh>
            <mesh position={[0, 0.15, 0]} material={materials.mliGold}>
              <coneGeometry args={[0.026, 0.03, 10]} />
            </mesh>
          </group>
        </group>

        {/* Articulated Steep Polar Solar Wing Array (Side-Steerable for Horizon Sun) */}
        <group ref={solarPanelRef} position={[0, 0.52, -0.06]}>
          <mesh position={[0, 0.06, 0]} material={materials.titanium}>
            <cylinderGeometry args={[0.03, 0.038, 0.12, 12]} />
          </mesh>
          {/* Crossbar Yoke */}
          <mesh position={[0, 0.13, 0]} rotation={[0, 0, Math.PI / 2]} material={materials.titanium}>
            <cylinderGeometry args={[0.014, 0.014, 1.32, 8]} />
          </mesh>
          {/* Left & Right Tilted Vertical-Polar Solar Wings */}
          {[-0.42, 0.42].map((wx, wi) => (
            <group key={wi} position={[wx, 0.16, 0]} rotation={[0.92, 0, 0]}>
              <mesh material={materials.titanium}>
                <boxGeometry args={[0.48, 0.016, 0.62]} />
              </mesh>
              <mesh position={[0, 0.011, 0]} material={materials.solarCell}>
                <boxGeometry args={[0.45, 0.006, 0.58]} />
              </mesh>
            </group>
          ))}
        </group>

        {/* PSR Headlamp Spotlight + Bezel */}
        <mesh position={[0.16, 0.35, 0.5]} rotation={[Math.PI / 2, 0, 0]} material={materials.lens}>
          <cylinderGeometry args={[0.028, 0.028, 0.03, 12]} />
        </mesh>
        <spotLight
          ref={headlightRef}
          position={[0.16, 0.36, 0.54]}
          color="#f4eee1"
          intensity={0}
          angle={0.55}
          penumbra={0.5}
          distance={10}
        />

        {/* Soft Contact Shadow */}
        <mesh position={[0, -0.25, 0]} rotation={[-Math.PI / 2, 0, 0]}>
          <circleGeometry args={[0.78, 24]} />
          <meshBasicMaterial color="#0b0a09" transparent opacity={0.48} depthWrite={false} />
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
