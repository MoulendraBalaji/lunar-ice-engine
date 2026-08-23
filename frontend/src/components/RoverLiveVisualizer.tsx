import React, { useRef, useMemo } from 'react';
import { useFrame } from '@react-three/fiber';
import * as THREE from 'three';
import { Waypoint } from '../types';

interface RoverLiveVisualizerProps {
  waypoints: Waypoint[];
  currentIndex: number;
  isPlaying: boolean;
  playbackSpeed: number;
  onWaypointChange: (index: number) => void;
  toSceneCoords: (x: number, y: number, z: number) => [number, number, number];
  sunAzimuth: number;
  sunElevation: number;
}

export default function RoverLiveVisualizer({
  waypoints,
  currentIndex,
  isPlaying,
  playbackSpeed,
  toSceneCoords,
  sunAzimuth,
  sunElevation,
}: RoverLiveVisualizerProps) {
  const roverGroupRef = useRef<THREE.Group>(null);
  const wheelsRef = useRef<THREE.Mesh[]>([]);
  const solarPanelRef = useRef<THREE.Group>(null);
  const wheelRotationRef = useRef<number>(0);

  const curWp = waypoints[Math.min(currentIndex, waypoints.length - 1)];
  const nextWp = waypoints[Math.min(currentIndex + 1, waypoints.length - 1)];

  // Convert current waypoint coordinates
  const currentPos = useMemo(() => {
    if (!curWp) return new THREE.Vector3(0, 0, 0);
    const [sx, sy, sz] = toSceneCoords(curWp.x, curWp.y, curWp.elevation);
    return new THREE.Vector3(sx, sy + 0.42, sz);
  }, [curWp, toSceneCoords]);

  // Materials
  const chassisMaterial = useMemo(
    () =>
      new THREE.MeshStandardMaterial({
        color: '#D4AF37', // Gold thermal MLI blanket
        metalness: 0.85,
        roughness: 0.25,
      }),
    []
  );

  const solarCellMaterial = useMemo(
    () =>
      new THREE.MeshStandardMaterial({
        color: '#0B2545', // Dark deep blue photovoltaic cells
        metalness: 0.9,
        roughness: 0.15,
      }),
    []
  );

  const wheelMaterial = useMemo(
    () =>
      new THREE.MeshStandardMaterial({
        color: '#2A2D34', // Titanium alloy / black anodized aluminum
        metalness: 0.7,
        roughness: 0.4,
      }),
    []
  );

  const metalDarkMaterial = useMemo(
    () =>
      new THREE.MeshStandardMaterial({
        color: '#1A1C20',
        metalness: 0.8,
        roughness: 0.3,
      }),
    []
  );

  const lensMaterial = useMemo(
    () =>
      new THREE.MeshStandardMaterial({
        color: '#00F0FF',
        emissive: '#00F0FF',
        emissiveIntensity: 0.8,
      }),
    []
  );

  useFrame((_, delta) => {
    if (!roverGroupRef.current || !curWp) return;

    // Smooth position interpolation
    roverGroupRef.current.position.lerp(currentPos, 0.2);

    // Compute heading vector
    let headingRad = 0;
    if (nextWp && (nextWp.x !== curWp.x || nextWp.y !== curWp.y)) {
      const dx = nextWp.x - curWp.x;
      const dy = nextWp.y - curWp.y;
      // In Three.js: X is East, -Z is North
      headingRad = Math.atan2(dx, dy);
    }

    // Kinematic Pitch and Roll from terrain normal / waypoint telemetry
    const pitchRad = (curWp.pitch * Math.PI) / 180;
    const rollRad = (curWp.roll * Math.PI) / 180;

    // Compose rotations: Yaw (heading) * Pitch * Roll
    const targetQuaternion = new THREE.Quaternion();
    const euler = new THREE.Euler(pitchRad, headingRad, rollRad, 'YXZ');
    targetQuaternion.setFromEuler(euler);
    roverGroupRef.current.quaternion.slerp(targetQuaternion, 0.15);

    // Rotate wheels while traversing
    if (isPlaying) {
      const speed = curWp.speed_ms * playbackSpeed;
      wheelRotationRef.current += (speed / 0.15) * delta * 2.5;
      wheelsRef.current.forEach((wheel) => {
        if (wheel) {
          wheel.rotation.x = wheelRotationRef.current;
        }
      });
    }

    // Articulate Solar Panel to track the Sun Vector
    if (solarPanelRef.current) {
      const sunAzRad = (sunAzimuth * Math.PI) / 180;
      const sunElRad = (sunElevation * Math.PI) / 180;
      // Solar panel gimbal tracks sun elevation angle
      solarPanelRef.current.rotation.x = THREE.MathUtils.lerp(
        solarPanelRef.current.rotation.x,
        -sunElRad * 1.5,
        0.05
      );
      solarPanelRef.current.rotation.y = THREE.MathUtils.lerp(
        solarPanelRef.current.rotation.y,
        sunAzRad - headingRad,
        0.05
      );
    }
  });

  return (
    <group ref={roverGroupRef} position={currentPos}>
      {/* Chassis Body */}
      <mesh position={[0, 0.28, 0]} material={chassisMaterial} castShadow>
        <boxGeometry args={[0.75, 0.28, 1.1]} />
      </mesh>

      {/* Top Deck Equipment */}
      <mesh position={[0, 0.44, 0.1]} material={metalDarkMaterial}>
        <boxGeometry args={[0.65, 0.08, 0.8]} />
      </mesh>

      {/* Articulating Solar Array */}
      <group ref={solarPanelRef} position={[0, 0.52, -0.15]}>
        {/* Gimbal Mount */}
        <mesh position={[0, 0.04, 0]} material={metalDarkMaterial}>
          <cylinderGeometry args={[0.04, 0.04, 0.08, 12]} />
        </mesh>
        {/* Solar Panel Wing */}
        <mesh position={[0, 0.08, 0]} material={solarCellMaterial} castShadow>
          <boxGeometry args={[1.35, 0.02, 0.85]} />
        </mesh>
        {/* Solar Panel Border */}
        <mesh position={[0, 0.08, 0]} material={metalDarkMaterial}>
          <boxGeometry args={[1.38, 0.015, 0.88]} />
        </mesh>
      </group>

      {/* Navigation Mast & PanCam */}
      <group position={[0.22, 0.48, 0.38]}>
        {/* Mast pole */}
        <mesh position={[0, 0.25, 0]} material={metalDarkMaterial}>
          <cylinderGeometry args={[0.025, 0.025, 0.5, 12]} />
        </mesh>
        {/* Camera Head */}
        <mesh position={[0, 0.52, 0]} material={metalDarkMaterial}>
          <boxGeometry args={[0.16, 0.09, 0.12]} />
        </mesh>
        {/* Dual Stereo Lenses */}
        <mesh position={[-0.045, 0.52, 0.065]} rotation={[Math.PI / 2, 0, 0]} material={lensMaterial}>
          <cylinderGeometry args={[0.02, 0.02, 0.02, 12]} />
        </mesh>
        <mesh position={[0.045, 0.52, 0.065]} rotation={[Math.PI / 2, 0, 0]} material={lensMaterial}>
          <cylinderGeometry args={[0.02, 0.02, 0.02, 12]} />
        </mesh>
      </group>

      {/* High-Gain Parabolic Dish Antenna */}
      <group position={[-0.22, 0.5, -0.32]}>
        <mesh position={[0, 0.12, 0]} material={metalDarkMaterial}>
          <cylinderGeometry args={[0.02, 0.02, 0.24, 8]} />
        </mesh>
        <mesh position={[0, 0.26, 0]} rotation={[0.4, 0, 0]} material={chassisMaterial}>
          <sphereGeometry args={[0.14, 16, 8, 0, Math.PI * 2, 0, Math.PI / 2.5]} />
        </mesh>
      </group>

      {/* Rocker-Bogie 6-Wheel Suspension */}
      {[
        // Left side wheels (x = -0.48)
        { x: -0.48, y: 0.14, z: 0.42 },
        { x: -0.48, y: 0.14, z: 0.0 },
        { x: -0.48, y: 0.14, z: -0.42 },
        // Right side wheels (x = 0.48)
        { x: 0.48, y: 0.14, z: 0.42 },
        { x: 0.48, y: 0.14, z: 0.0 },
        { x: 0.48, y: 0.14, z: -0.42 },
      ].map((pos, idx) => (
        <group key={idx} position={[pos.x, pos.y, pos.z]}>
          {/* Wheel Axle Bogie arm */}
          <mesh
            position={[pos.x > 0 ? -0.06 : 0.06, 0.06, 0]}
            rotation={[0, 0, pos.x > 0 ? 0.3 : -0.3]}
            material={metalDarkMaterial}
          >
            <cylinderGeometry args={[0.018, 0.018, 0.14, 8]} />
          </mesh>

          {/* Rotating Wheel Mesh */}
          <mesh
            ref={(el) => {
              if (el) wheelsRef.current[idx] = el;
            }}
            rotation={[0, 0, Math.PI / 2]}
            material={wheelMaterial}
            castShadow
          >
            <cylinderGeometry args={[0.13, 0.13, 0.1, 16]} />
          </mesh>
        </group>
      ))}

      {/* Headlights / Proximity Hazard Illuminators */}
      <spotLight
        position={[0, 0.35, 0.58]}
        target-position={[0, 0, 3.5]}
        color="#00F0FF"
        intensity={2.8}
        angle={0.65}
        penumbra={0.4}
        distance={8}
      />
      <mesh position={[-0.2, 0.28, 0.56]} material={lensMaterial}>
        <sphereGeometry args={[0.025, 8, 8]} />
      </mesh>
      <mesh position={[0.2, 0.28, 0.56]} material={lensMaterial}>
        <sphereGeometry args={[0.025, 8, 8]} />
      </mesh>

      {/* Ground Telemetry Locator Ring */}
      <mesh position={[0, -0.32, 0]} rotation={[-Math.PI / 2, 0, 0]}>
        <ringGeometry args={[0.7, 0.82, 32]} />
        <meshBasicMaterial color="#39FF14" transparent opacity={0.6} side={THREE.DoubleSide} />
      </mesh>
    </group>
  );
}
