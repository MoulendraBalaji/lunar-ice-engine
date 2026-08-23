import React, { useMemo, useRef, useEffect } from 'react';
import { Canvas, useFrame } from '@react-three/fiber';
import { OrbitControls, Stars, Line, Html } from '@react-three/drei';
import * as THREE from 'three';
import {
  IceTarget,
  LandingZone,
  LayerVisibility,
  TerrainGridResponse,
  Waypoint,
} from '../types';
import { TerrainShader } from './shaders/terrainShader';
import { IceGlowShader } from './shaders/iceGlowShader';
import RoverLiveVisualizer from '../components/RoverLiveVisualizer';
import SouthPoleContextMap from './SouthPoleContextMap';

interface LunarMapProps {
  terrain: TerrainGridResponse | null;
  iceTargets: IceTarget[];
  landingZones: LandingZone[];
  selectedLandingZone: LandingZone | null;
  selectedIceTarget: IceTarget | null;
  onSelectLandingZone: (zone: LandingZone) => void;
  onSelectIceTarget: (target: IceTarget) => void;
  waypoints: Waypoint[];
  currentWaypointIndex: number;
  layers: LayerVisibility;
  sunAzimuth: number;
  sunElevation: number;
  isPlaying: boolean;
  playbackSpeed: number;
  onWaypointChange: (index: number) => void;
}

// Scale factors for Three.js scene coordinates
// 2500m map extent mapped to 100 Three.js units (scale = 0.04)
const MAP_SCALE = 0.04;
const ELEV_SCALE = 0.04;
const MAP_CENTER = 1250.0;

function toSceneCoords(x: number, y: number, z: number): [number, number, number] {
  const sx = (x - MAP_CENTER) * MAP_SCALE;
  const sz = -(y - MAP_CENTER) * MAP_SCALE; // Three.js Z corresponds to -Y in polar grid
  const sy = (z + 1150) * ELEV_SCALE;       // Offset so crater floor is near 0
  return [sx, sy, sz];
}

// Terrain Mesh Component
function TerrainMesh({
  terrain,
  layers,
  sunAzimuth,
  sunElevation,
}: {
  terrain: TerrainGridResponse;
  layers: LayerVisibility;
  sunAzimuth: number;
  sunElevation: number;
}) {
  const meshRef = useRef<THREE.Mesh>(null);
  const materialRef = useRef<THREE.ShaderMaterial>(null);

  const { geometry, texture } = useMemo(() => {
    const w = terrain.width;
    const h = terrain.height;
    const geom = new THREE.PlaneGeometry(100, 100, w - 1, h - 1);
    geom.rotateX(-Math.PI / 2);

    const pos = geom.attributes.position;
    const slopeArr = new Float32Array(pos.count);

    for (let j = 0; j < h; j++) {
      for (let i = 0; i < w; i++) {
        const idx = j * w + i;
        const elev = terrain.elevations[j][i];
        const slope = terrain.slopes[j][i];
        pos.setY(idx, (elev + 1150) * ELEV_SCALE);
        slopeArr[idx] = slope;
      }
    }

    geom.computeVertexNormals();
    geom.setAttribute('aSlope', new THREE.BufferAttribute(slopeArr, 1));

    let tex: THREE.Texture | null = null;
    if (terrain.ohrc_texture_uri) {
      tex = new THREE.TextureLoader().load(terrain.ohrc_texture_uri);
      tex.wrapS = THREE.ClampToEdgeWrapping;
      tex.wrapT = THREE.ClampToEdgeWrapping;
    }

    return { geometry: geom, texture: tex };
  }, [terrain]);

  useFrame((state) => {
    if (materialRef.current) {
      materialRef.current.uniforms.uTime.value = state.clock.getElapsedTime();
      materialRef.current.uniforms.uShowHazards.value = layers.hazards ? 1.0 : 0.0;
      materialRef.current.uniforms.uShowSlopes.value = layers.slopes ? 1.0 : 0.0;
      materialRef.current.uniforms.uWireframe.value = layers.wireframe ? 1.0 : 0.0;
      
      const azRad = (sunAzimuth * Math.PI) / 180;
      const elRad = (sunElevation * Math.PI) / 180;
      materialRef.current.uniforms.uSunDirection.value.set(
        Math.sin(azRad) * Math.cos(elRad),
        Math.sin(elRad),
        -Math.cos(azRad) * Math.cos(elRad)
      );
    }
  });

  return (
    <mesh ref={meshRef} geometry={geometry} receiveShadow castShadow>
      <shaderMaterial
        ref={materialRef}
        vertexShader={TerrainShader.vertexShader}
        fragmentShader={TerrainShader.fragmentShader}
        uniforms={{
          uTexture: { value: texture },
          uHasTexture: { value: texture ? 1.0 : 0.0 },
          uSunDirection: { value: new THREE.Vector3(-0.76, 0.026, -0.64) },
          uShowSlopes: { value: layers.slopes ? 1.0 : 0.0 },
          uShowHazards: { value: layers.hazards ? 1.0 : 0.0 },
          uMaxSlope: { value: 10.0 },
          uTime: { value: 0.0 },
          uWireframe: { value: layers.wireframe ? 1.0 : 0.0 },
        }}
        wireframe={layers.wireframe}
      />
    </mesh>
  );
}

// Subsurface Ice Glow Marker Component
function IceTargetMarker({
  target,
  isSelected,
  onSelect,
}: {
  target: IceTarget;
  isSelected: boolean;
  onSelect: () => void;
}) {
  const shaderRef = useRef<THREE.ShaderMaterial>(null);
  const [sx, sy, sz] = toSceneCoords(target.center.x, target.center.y, -1148);

  useFrame((state) => {
    if (shaderRef.current) {
      shaderRef.current.uniforms.uTime.value = state.clock.getElapsedTime();
    }
  });

  const radius = Math.max(Math.sqrt(target.area_m2 / Math.PI) * MAP_SCALE, 1.8);

  return (
    <group position={[sx, sy + 0.3, sz]} onClick={(e) => { e.stopPropagation(); onSelect(); }}>
      {/* Volumetric Pulsating Glow Cylinder */}
      <mesh rotation={[0, 0, 0]}>
        <cylinderGeometry args={[radius, radius * 1.2, 1.5, 32]} />
        <shaderMaterial
          ref={shaderRef}
          vertexShader={IceGlowShader.vertexShader}
          fragmentShader={IceGlowShader.fragmentShader}
          uniforms={{
            uTime: { value: 0.0 },
            uColor: { value: new THREE.Color(isSelected ? '#39FF14' : '#00F0FF') },
            uThickness: { value: target.thickness_m },
            uConfidence: { value: target.confidence },
          }}
          transparent
          depthWrite={false}
          side={THREE.DoubleSide}
        />
      </mesh>

      {/* Surface target beacon ring */}
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.8, 0]}>
        <ringGeometry args={[radius * 0.9, radius * 1.05, 32]} />
        <meshBasicMaterial
          color={isSelected ? '#39FF14' : '#00F0FF'}
          transparent
          opacity={0.85}
          side={THREE.DoubleSide}
        />
      </mesh>

      {/* Sci-Fi Label */}
      <Html position={[0, 2.5, 0]} center distanceFactor={45}>
        <div
          onClick={onSelect}
          className={`cursor-pointer px-2.5 py-1 rounded-md text-xs font-mono-tech flex flex-col items-center gap-0.5 whitespace-nowrap transition-all duration-300 ${
            isSelected
              ? 'bg-neon-green/90 text-space-950 font-bold shadow-glow-green scale-110'
              : 'bg-space-900/85 text-cyan-glow border border-cyan-glow/40 hover:scale-105 shadow-glow-cyan'
          }`}
        >
          <span className="flex items-center gap-1">
            <span className="w-1.5 h-1.5 rounded-full bg-current animate-ping" />
            ICE TRAP #{target.id}
          </span>
          <span className="text-[10px] opacity-80">
            {target.thickness_m.toFixed(1)}m | CPR: {target.mean_cpr.toFixed(2)}
          </span>
        </div>
      </Html>
    </group>
  );
}

// Landing Zone Marker Component
function LandingZoneMarker({
  zone,
  isSelected,
  onSelect,
}: {
  zone: LandingZone;
  isSelected: boolean;
  onSelect: () => void;
}) {
  const [sx, sy, sz] = toSceneCoords(zone.center.x, zone.center.y, 45);
  const radius = Math.max(zone.radius_m * MAP_SCALE * 0.4, 2.0);

  return (
    <group position={[sx, sy + 0.4, sz]} onClick={(e) => { e.stopPropagation(); onSelect(); }}>
      {/* Outer Rotating Landing Corridor Ring */}
      <mesh rotation={[-Math.PI / 2, 0, 0]}>
        <ringGeometry args={[radius * 0.9, radius * 1.0, 32]} />
        <meshBasicMaterial
          color={isSelected ? '#39FF14' : '#FFD700'}
          transparent
          opacity={0.8}
          side={THREE.DoubleSide}
        />
      </mesh>

      {/* Target Crosshairs */}
      <mesh rotation={[-Math.PI / 2, 0, 0]}>
        <circleGeometry args={[0.6, 16]} />
        <meshBasicMaterial color={isSelected ? '#39FF14' : '#FFD700'} />
      </mesh>

      {/* Beacon Light */}
      <pointLight color={isSelected ? '#39FF14' : '#FFD700'} intensity={2.5} distance={12} />

      <Html position={[0, 2.8, 0]} center distanceFactor={45}>
        <div
          onClick={onSelect}
          className={`cursor-pointer px-2.5 py-1 rounded-md text-xs font-mono-tech flex flex-col items-center gap-0.5 whitespace-nowrap transition-all duration-300 ${
            isSelected
              ? 'bg-neon-green/90 text-space-950 font-bold shadow-glow-green scale-110'
              : 'bg-space-900/85 text-solar-gold border border-solar-gold/40 hover:scale-105'
          }`}
        >
          <span>SAFE SITE #{zone.id}</span>
          <span className="text-[10px] opacity-80">
            Slope: {zone.mean_slope_deg.toFixed(1)}° | Score: {(zone.score * 100).toFixed(0)}%
          </span>
        </div>
      </Html>
    </group>
  );
}

// 3D Path Line Spline Component
function TraversalPath({ waypoints }: { waypoints: Waypoint[] }) {
  const points = useMemo(() => {
    if (!waypoints || waypoints.length < 2) return [];
    return waypoints.map((wp) => {
      const [sx, sy, sz] = toSceneCoords(wp.x, wp.y, wp.elevation);
      return new THREE.Vector3(sx, sy + 0.35, sz);
    });
  }, [waypoints]);

  if (points.length < 2) return null;

  return (
    <group>
      <Line
        points={points}
        color="#39FF14"
        lineWidth={3.5}
        dashed={false}
      />
      {/* Waypoint milestone dots */}
      {waypoints.filter((_, idx) => idx % 20 === 0 || idx === waypoints.length - 1).map((wp, idx) => {
        const [sx, sy, sz] = toSceneCoords(wp.x, wp.y, wp.elevation);
        return (
          <mesh key={idx} position={[sx, sy + 0.35, sz]}>
            <sphereGeometry args={[0.22, 12, 12]} />
            <meshBasicMaterial color="#39FF14" />
          </mesh>
        );
      })}
    </group>
  );
}

export default function LunarMap({
  terrain,
  iceTargets,
  landingZones,
  selectedLandingZone,
  selectedIceTarget,
  onSelectLandingZone,
  onSelectIceTarget,
  waypoints,
  currentWaypointIndex,
  layers,
  sunAzimuth,
  sunElevation,
  isPlaying,
  playbackSpeed,
  onWaypointChange,
}: LunarMapProps) {
  const controlsRef = useRef<any>(null);

  // Camera preset actions
  const resetCamera = () => {
    if (controlsRef.current) {
      controlsRef.current.reset();
      controlsRef.current.target.set(0, 0, 0);
    }
  };

  const topDownView = () => {
    if (controlsRef.current) {
      controlsRef.current.object.position.set(0, 85, 0);
      controlsRef.current.target.set(0, 0, 0);
      controlsRef.current.update();
    }
  };

  return (
    <div className="relative w-full h-full bg-space-950 overflow-hidden">
      {/* Georeferenced real NASA LROC south-pole basemap inset */}
      <SouthPoleContextMap
        visible={layers.basemap}
        iceTargets={iceTargets}
        landingZones={landingZones}
        waypoints={waypoints}
        siteLonlat={terrain?.site_lonlat}
      />

      {/* Quick Camera Preset Toolbar */}
      <div className="absolute top-4 right-4 z-20 flex gap-2">
        <button
          onClick={resetCamera}
          className="px-3 py-1.5 bg-space-900/80 hover:bg-space-800 text-slate-200 hover:text-cyan-glow border border-slate-700/60 rounded-md text-xs font-mono-tech backdrop-blur-md transition-colors"
        >
          Perspective 3D
        </button>
        <button
          onClick={topDownView}
          className="px-3 py-1.5 bg-space-900/80 hover:bg-space-800 text-slate-200 hover:text-cyan-glow border border-slate-700/60 rounded-md text-xs font-mono-tech backdrop-blur-md transition-colors"
        >
          Nadir Top-Down
        </button>
      </div>

      <Canvas
        shadows
        camera={{ position: [0, 48, 55], fov: 45, near: 0.1, far: 1000 }}
        className="w-full h-full cursor-grab active:cursor-grabbing"
      >
        <color attach="background" args={['#07090e']} />
        
        {/* Distant Deep Space Background Stars */}
        <Stars radius={150} depth={60} count={6000} factor={4} saturation={0} fade speed={1} />
        
        {/* Lighting */}
        <ambientLight intensity={0.12} />
        <directionalLight
          position={[-60, 45, -50]}
          intensity={2.2}
          castShadow
          shadow-mapSize-width={2048}
          shadow-mapSize-height={2048}
        />
        
        <OrbitControls
          ref={controlsRef}
          enableDamping
          dampingFactor={0.05}
          maxPolarAngle={Math.PI / 2 - 0.02}
          minDistance={10}
          maxDistance={180}
        />

        {/* 3D Lunar DEM Terrain Mesh */}
        {terrain && layers.dem && (
          <TerrainMesh
            terrain={terrain}
            layers={layers}
            sunAzimuth={sunAzimuth}
            sunElevation={sunElevation}
          />
        )}

        {/* Subsurface Ice Targets */}
        {layers.iceOverlay &&
          iceTargets.map((target) => (
            <IceTargetMarker
              key={target.id}
              target={target}
              isSelected={selectedIceTarget?.id === target.id}
              onSelect={() => onSelectIceTarget(target)}
            />
          ))}

        {/* Safe Landing Zones */}
        {layers.landingZones &&
          landingZones.map((zone) => (
            <LandingZoneMarker
              key={zone.id}
              zone={zone}
              isSelected={selectedLandingZone?.id === zone.id}
              onSelect={() => onSelectLandingZone(zone)}
            />
          ))}

        {/* Rover Traversal Path */}
        {layers.path && <TraversalPath waypoints={waypoints} />}

        {/* Animated Lunar Rover Visualizer */}
        {layers.rover && waypoints.length > 0 && (
          <RoverLiveVisualizer
            waypoints={waypoints}
            currentIndex={currentWaypointIndex}
            isPlaying={isPlaying}
            playbackSpeed={playbackSpeed}
            onWaypointChange={onWaypointChange}
            toSceneCoords={toSceneCoords}
            sunAzimuth={sunAzimuth}
            sunElevation={sunElevation}
          />
        )}
      </Canvas>
    </div>
  );
}
