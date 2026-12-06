import React, { useEffect, useMemo, useRef, useState } from 'react';
import { Canvas, ThreeEvent, useFrame, useThree } from '@react-three/fiber';
import { Line, OrbitControls, PerformanceMonitor } from '@react-three/drei';
import * as THREE from 'three';
import {
  BinaryHeightData,
  Coordinate2D,
  EphemerisArcPoint,
  IceTarget,
  LandingZone,
  LayerVisibility,
  Waypoint,
} from '../types';
import { CameraPreset, PickMode } from '../stores/useMissionStore';
import { TerrainShader } from './shaders/terrainShader';
import RoverLiveVisualizer from '../components/RoverLiveVisualizer';

const SCENE_SPAN = 100.0;

interface SceneTransform {
  centerX: number;
  centerY: number;
  scale: number;
  zMin: number;
}

function buildSceneTransform(heightData: BinaryHeightData | undefined): SceneTransform {
  if (!heightData) {
    return { centerX: 0, centerY: 0, scale: 0.02, zMin: 0 };
  }
  const { minx, maxx, miny, maxy } = heightData.boundsM;
  const spanM = Math.max(maxx - minx, maxy - miny, 100);
  return {
    centerX: (minx + maxx) / 2,
    centerY: (miny + maxy) / 2,
    scale: SCENE_SPAN / spanM,
    zMin: heightData.zMin,
  };
}

function sampleElevationM(heightData: BinaryHeightData | undefined, x: number, y: number): number {
  if (!heightData) return 0;
  const { minx, maxx, miny, maxy } = heightData.boundsM;
  const u = THREE.MathUtils.clamp((x - minx) / Math.max(maxx - minx, 1e-3), 0, 1);
  const v = THREE.MathUtils.clamp((maxy - y) / Math.max(maxy - miny, 1e-3), 0, 1);
  const col = Math.min(heightData.width - 1, Math.max(0, Math.round(u * (heightData.width - 1))));
  const row = Math.min(heightData.height - 1, Math.max(0, Math.round(v * (heightData.height - 1))));
  return heightData.elevationsM[row * heightData.width + col] ?? heightData.zMin;
}

function TerrainMesh({
  heightData,
  sceneTransform,
  layersUrl,
  exposureUrl,
  iceUrl,
  layers,
  maxSlopeDeg,
  sunAzimuth,
  sunElevation,
  pickMode,
  onPickCoordinate,
}: {
  heightData: BinaryHeightData;
  sceneTransform: SceneTransform;
  layersUrl: string;
  exposureUrl: string;
  iceUrl: string;
  layers: LayerVisibility;
  maxSlopeDeg: number;
  sunAzimuth: number;
  sunElevation: number;
  pickMode: PickMode;
  onPickCoordinate: (pt: Coordinate2D) => void;
}) {
  const matRef = useRef<THREE.ShaderMaterial>(null);
  const { invalidate } = useThree();

  const { geometry, heightTex, heightScale } = useMemo(() => {
    const segX = Math.min(heightData.width - 1, 256);
    const segY = Math.min(heightData.height - 1, 256);
    const geom = new THREE.PlaneGeometry(SCENE_SPAN, SCENE_SPAN, segX, segY);
    geom.rotateX(-Math.PI / 2);

    const rgba = new Uint8Array(heightData.width * heightData.height * 4);
    for (let i = 0; i < heightData.quantizedU16.length; i++) {
      const q = heightData.quantizedU16[i];
      rgba[i * 4 + 0] = (q >> 8) & 0xff;
      rgba[i * 4 + 1] = q & 0xff;
      rgba[i * 4 + 2] = 0;
      rgba[i * 4 + 3] = 255;
    }
    const hTex = new THREE.DataTexture(rgba, heightData.width, heightData.height, THREE.RGBAFormat);
    hTex.minFilter = THREE.LinearFilter;
    hTex.magFilter = THREE.LinearFilter;
    hTex.wrapS = THREE.ClampToEdgeWrapping;
    hTex.wrapT = THREE.ClampToEdgeWrapping;
    hTex.flipY = false;
    hTex.needsUpdate = true;

    const zSpan = Math.max(heightData.zMax - heightData.zMin, 1.0);
    return {
      geometry: geom,
      heightTex: hTex,
      heightScale: zSpan * sceneTransform.scale,
    };
  }, [heightData, sceneTransform.scale]);

  const uniforms = useMemo(() => TerrainShader.createUniforms(), []);

  useEffect(() => {
    uniforms.uHeightTex.value = heightTex;
    uniforms.uHeightScale.value = heightScale;
    uniforms.uTexelSize.value.set(1 / heightData.width, 1 / heightData.height);
    uniforms.uPlaneSpan.value = SCENE_SPAN;
    invalidate();
    return () => {
      heightTex.dispose();
    };
  }, [heightTex, heightScale, heightData.width, heightData.height, uniforms, invalidate]);

  useEffect(() => {
    let active = true;
    const loader = new THREE.TextureLoader();
    loader.load(layersUrl, (tex) => {
      if (!active) {
        tex.dispose();
        return;
      }
      tex.minFilter = THREE.LinearFilter;
      tex.magFilter = THREE.LinearFilter;
      tex.flipY = false;
      uniforms.uLayersTex.value = tex;
      uniforms.uHasLayers.value = 1.0;
      invalidate();
    });
    return () => {
      active = false;
    };
  }, [layersUrl, uniforms, invalidate]);

  useEffect(() => {
    let active = true;
    const loader = new THREE.TextureLoader();
    loader.load(exposureUrl, (tex) => {
      if (!active) {
        tex.dispose();
        return;
      }
      tex.minFilter = THREE.LinearFilter;
      tex.magFilter = THREE.LinearFilter;
      tex.flipY = false;
      uniforms.uExposureTex.value = tex;
      uniforms.uHasExposure.value = 1.0;
      invalidate();
    });
    return () => {
      active = false;
    };
  }, [exposureUrl, uniforms, invalidate]);

  useEffect(() => {
    let active = true;
    const loader = new THREE.TextureLoader();
    loader.load(iceUrl, (tex) => {
      if (!active) {
        tex.dispose();
        return;
      }
      tex.minFilter = THREE.LinearFilter;
      tex.magFilter = THREE.LinearFilter;
      tex.flipY = false;
      uniforms.uIceTex.value = tex;
      uniforms.uHasIce.value = 1.0;
      invalidate();
    });
    return () => {
      active = false;
    };
  }, [iceUrl, uniforms, invalidate]);

  useEffect(() => {
    const azR = (sunAzimuth * Math.PI) / 180;
    const elR = (sunElevation * Math.PI) / 180;
    uniforms.uSunDirection.value.set(
      Math.sin(azR) * Math.cos(elR),
      Math.sin(elR),
      -Math.cos(azR) * Math.cos(elR)
    );
    uniforms.uShowSlopes.value = layers.slopes ? 1.0 : 0.0;
    uniforms.uShowHazards.value = layers.hazards ? 1.0 : 0.0;
    uniforms.uShowExposure.value = layers.sunExposure ? 1.0 : 0.0;
    uniforms.uShowIce.value = layers.iceOverlay ? 1.0 : 0.0;
    uniforms.uMaxSlope.value = maxSlopeDeg;
    invalidate();
  }, [sunAzimuth, sunElevation, layers, maxSlopeDeg, uniforms, invalidate]);

  const handlePointerClick = (e: ThreeEvent<MouseEvent>) => {
    if (!pickMode) return;
    e.stopPropagation();
    const wx = sceneTransform.centerX + e.point.x / sceneTransform.scale;
    const wy = sceneTransform.centerY - e.point.z / sceneTransform.scale;
    onPickCoordinate({ x: Math.round(wx * 10) / 10, y: Math.round(wy * 10) / 10 });
  };

  return (
    <mesh geometry={geometry} onClick={handlePointerClick}>
      <shaderMaterial
        ref={matRef}
        vertexShader={TerrainShader.vertexShader}
        fragmentShader={TerrainShader.fragmentShader}
        uniforms={uniforms}
        wireframe={layers.wireframe}
      />
    </mesh>
  );
}

function SunPathArc({
  arc,
  sunAzimuth,
  sunElevation,
}: {
  arc: EphemerisArcPoint[];
  sunAzimuth: number;
  sunElevation: number;
}) {
  const radius = 58;
  const arcPts = useMemo(() => {
    if (!arc || arc.length < 2) return [];
    return arc.map((pt) => {
      const azR = (pt.sun_az_deg * Math.PI) / 180;
      const elR = (Math.max(pt.sun_el_deg, -2) * Math.PI) / 180;
      return new THREE.Vector3(
        radius * Math.sin(azR) * Math.cos(elR),
        12 + radius * Math.sin(elR) * 2.2,
        -radius * Math.cos(azR) * Math.cos(elR)
      );
    });
  }, [arc]);

  const azR = (sunAzimuth * Math.PI) / 180;
  const elR = (sunElevation * Math.PI) / 180;
  const sunPos: [number, number, number] = [
    radius * Math.sin(azR) * Math.cos(elR),
    12 + radius * Math.sin(elR) * 2.2,
    -radius * Math.cos(azR) * Math.cos(elR),
  ];

  return (
    <group>
      {arcPts.length >= 2 && (
        <Line points={arcPts} color="#d9a441" lineWidth={1.2} transparent opacity={0.45} />
      )}
      <mesh position={sunPos}>
        <sphereGeometry args={[1.35, 16, 16]} />
        <meshBasicMaterial color="#f2c464" />
      </mesh>
    </group>
  );
}

function OrbiterSwath({ visible }: { visible: boolean }) {
  const groupRef = useRef<THREE.Group>(null);
  useFrame(({ clock }) => {
    if (!visible || !groupRef.current) return;
    const t = clock.getElapsedTime() * 0.25;
    groupRef.current.position.set(Math.sin(t) * 35, 34, ((t * 14) % 100) - 50);
  });
  if (!visible) return null;
  return (
    <group ref={groupRef}>
      <mesh>
        <boxGeometry args={[1.4, 0.5, 1.0]} />
        <meshStandardMaterial color="#d4cfc4" metalness={0.7} roughness={0.3} />
      </mesh>
      <mesh position={[0, -16, 0]}>
        <coneGeometry args={[11, 32, 4, 1, true]} />
        <meshBasicMaterial
          color="#a8d5e5"
          transparent
          opacity={0.14}
          side={THREE.DoubleSide}
          depthWrite={false}
        />
      </mesh>
    </group>
  );
}

function SubsurfaceCoreVolume({
  target,
  position,
  scale,
}: {
  target: IceTarget;
  position: [number, number, number];
  scale: number;
}) {
  const rad = Math.max(Math.sqrt(target.area_m2 / Math.PI) * scale, 1.4);
  const depthVis = Math.max(target.thickness_m * 0.9, 1.2);
  return (
    <group position={[position[0], position[1] - depthVis * 0.35, position[2]]}>
      {/* P50 core body */}
      <mesh>
        <cylinderGeometry args={[rad * 0.65, rad * 0.65, depthVis, 24]} />
        <meshBasicMaterial color="#a8d5e5" transparent opacity={0.38} depthWrite={false} />
      </mesh>
      {/* P10-P90 uncertainty shell */}
      <mesh>
        <cylinderGeometry args={[rad, rad, depthVis * 1.35, 24]} />
        <meshBasicMaterial color="#a8d5e5" transparent opacity={0.14} depthWrite={false} wireframe />
      </mesh>
    </group>
  );
}

function CameraController({
  preset,
  nonce,
  targetCoords,
  landerCoords,
}: {
  preset: CameraPreset;
  nonce: number;
  targetCoords: [number, number, number] | null;
  landerCoords: [number, number, number] | null;
}) {
  const controlsRef = useRef<any>(null);
  const { camera, invalidate } = useThree();
  const goalPos = useRef<THREE.Vector3 | null>(null);
  const goalTarget = useRef<THREE.Vector3 | null>(null);

  useEffect(() => {
    if (nonce === 0) return;
    if (preset === 'perspective') {
      goalPos.current = new THREE.Vector3(0, 52, 62);
      goalTarget.current = new THREE.Vector3(0, 4, 0);
    } else if (preset === 'nadir') {
      goalPos.current = new THREE.Vector3(0, 96, 0.01);
      goalTarget.current = new THREE.Vector3(0, 0, 0);
    } else if (preset === 'target' && targetCoords) {
      goalPos.current = new THREE.Vector3(targetCoords[0] + 18, targetCoords[1] + 18, targetCoords[2] + 22);
      goalTarget.current = new THREE.Vector3(...targetCoords);
    } else if (preset === 'lander' && landerCoords) {
      goalPos.current = new THREE.Vector3(landerCoords[0] + 16, landerCoords[1] + 16, landerCoords[2] + 18);
      goalTarget.current = new THREE.Vector3(...landerCoords);
    }
    invalidate();
  }, [preset, nonce, targetCoords, landerCoords, invalidate]);

  useFrame((_, delta) => {
    if (!goalPos.current || !goalTarget.current || !controlsRef.current) return;
    const t = 1 - Math.exp(-6 * Math.min(delta, 0.1));
    camera.position.lerp(goalPos.current, t);
    controlsRef.current.target.lerp(goalTarget.current, t);
    controlsRef.current.update();
    if (camera.position.distanceTo(goalPos.current) < 0.25) {
      goalPos.current = null;
      goalTarget.current = null;
    } else {
      invalidate();
    }
  });

  return (
    <OrbitControls
      ref={controlsRef}
      enableDamping
      dampingFactor={0.08}
      maxPolarAngle={Math.PI / 2 - 0.03}
      minDistance={8}
      maxDistance={175}
    />
  );
}

interface LunarMapProps {
  heightData: BinaryHeightData | undefined;
  layersUrl: string;
  exposureUrl: string;
  iceUrl: string;
  arc: EphemerisArcPoint[];
  iceTargets: IceTarget[];
  landingZones: LandingZone[];
  selectedLandingZone: LandingZone | null;
  selectedIceTarget: IceTarget | null;
  customStart: Coordinate2D | null;
  customGoal: Coordinate2D | null;
  pickMode: PickMode;
  onPickCoordinate: (pt: Coordinate2D) => void;
  onSelectLandingZone: (id: number) => void;
  onSelectIceTarget: (id: number) => void;
  waypoints: Waypoint[];
  layers: LayerVisibility;
  maxSlopeDeg: number;
  sunAzimuth: number;
  sunElevation: number;
  earthAzimuth: number;
  earthElevation: number;
  isPlaying: boolean;
  simTimeRef: React.MutableRefObject<number>;
  isPlayingRef: React.MutableRefObject<boolean>;
  speedRef: React.MutableRefObject<number>;
  cameraPreset: CameraPreset;
  cameraRequestNonce: number;
}

export default function LunarMap({
  heightData,
  layersUrl,
  exposureUrl,
  iceUrl,
  arc,
  iceTargets,
  landingZones,
  selectedLandingZone,
  selectedIceTarget,
  customStart,
  customGoal,
  pickMode,
  onPickCoordinate,
  onSelectLandingZone,
  onSelectIceTarget,
  waypoints,
  layers,
  maxSlopeDeg,
  sunAzimuth,
  sunElevation,
  earthAzimuth,
  earthElevation,
  isPlaying,
  simTimeRef,
  isPlayingRef,
  speedRef,
  cameraPreset,
  cameraRequestNonce,
}: LunarMapProps) {
  const [dpr, setDpr] = useState(1.5);
  const st = useMemo(() => buildSceneTransform(heightData), [heightData]);

  const toSceneCoords = useMemo(
    () =>
      (x: number, y: number, z: number): [number, number, number] => [
        (x - st.centerX) * st.scale,
        (z - st.zMin) * st.scale,
        -(y - st.centerY) * st.scale,
      ],
    [st]
  );

  const pathPoints = useMemo(() => {
    if (!waypoints || waypoints.length < 2) return [];
    return waypoints.map((wp) => {
      const [sx, sy, sz] = toSceneCoords(wp.x, wp.y, wp.elevation);
      return new THREE.Vector3(sx, sy + 0.25, sz);
    });
  }, [waypoints, toSceneCoords]);

  const selectedTargetPos = useMemo<[number, number, number] | null>(() => {
    if (!selectedIceTarget) return null;
    const z = sampleElevationM(heightData, selectedIceTarget.center.x, selectedIceTarget.center.y);
    return toSceneCoords(selectedIceTarget.center.x, selectedIceTarget.center.y, z);
  }, [selectedIceTarget, heightData, toSceneCoords]);

  const selectedLanderPos = useMemo<[number, number, number] | null>(() => {
    const pt = customStart ?? selectedLandingZone?.center;
    if (!pt) return null;
    const z = sampleElevationM(heightData, pt.x, pt.y);
    return toSceneCoords(pt.x, pt.y, z);
  }, [customStart, selectedLandingZone, heightData, toSceneCoords]);

  const earthVecEnd = useMemo<[number, number, number] | null>(() => {
    if (!selectedLanderPos) return null;
    const azR = (earthAzimuth * Math.PI) / 180;
    const elR = (Math.max(earthElevation, 1) * Math.PI) / 180;
    const len = 24;
    return [
      selectedLanderPos[0] + len * Math.sin(azR) * Math.cos(elR),
      selectedLanderPos[1] + len * Math.sin(elR) + 4,
      selectedLanderPos[2] - len * Math.cos(azR) * Math.cos(elR),
    ];
  }, [selectedLanderPos, earthAzimuth, earthElevation]);

  const activeDemandLoop = isPlaying || layers.orbiterSwath ? 'always' : 'demand';

  return (
    <div
      className={`relative w-full h-full bg-regolith-bg ${
        pickMode ? 'cursor-crosshair' : 'cursor-grab active:cursor-grabbing'
      }`}
    >
      {pickMode && (
        <div className="absolute top-3 left-1/2 -translate-x-1/2 z-20 panel-elevated px-4 py-1.5 rounded text-xs font-medium text-sun">
          Click terrain to place {pickMode === 'start' ? 'landing start pin' : 'target goal pin'}
        </div>
      )}

      <Canvas
        dpr={dpr}
        frameloop={activeDemandLoop}
        camera={{ position: [0, 52, 62], fov: 44, near: 0.2, far: 600 }}
        gl={{ antialias: true, toneMapping: THREE.ACESFilmicToneMapping, toneMappingExposure: 1.05 }}
      >
        <color attach="background" args={['#151412']} />
        <PerformanceMonitor onDecline={() => setDpr(1)} onIncline={() => setDpr(1.5)} />

        <ambientLight intensity={0.22} color="#ded9ce" />
        <directionalLight
          position={[
            50 * Math.sin((sunAzimuth * Math.PI) / 180),
            Math.max(8, 50 * Math.sin((sunElevation * Math.PI) / 180)),
            -50 * Math.cos((sunAzimuth * Math.PI) / 180),
          ]}
          intensity={1.65}
          color="#f4ebd8"
        />

        <CameraController
          preset={cameraPreset}
          nonce={cameraRequestNonce}
          targetCoords={selectedTargetPos}
          landerCoords={selectedLanderPos}
        />

        {heightData && layers.dem && (
          <TerrainMesh
            heightData={heightData}
            sceneTransform={st}
            layersUrl={layersUrl}
            exposureUrl={exposureUrl}
            iceUrl={iceUrl}
            layers={layers}
            maxSlopeDeg={maxSlopeDeg}
            sunAzimuth={sunAzimuth}
            sunElevation={sunElevation}
            pickMode={pickMode}
            onPickCoordinate={onPickCoordinate}
          />
        )}

        {layers.sunArc && (
          <SunPathArc arc={arc} sunAzimuth={sunAzimuth} sunElevation={sunElevation} />
        )}

        <OrbiterSwath visible={layers.orbiterSwath} />

        {/* Candidate ice deposit rings draped directly onto DEM */}
        {layers.iceOverlay &&
          iceTargets.map((target) => {
            const z = sampleElevationM(heightData, target.center.x, target.center.y);
            const [sx, sy, sz] = toSceneCoords(target.center.x, target.center.y, z);
            const radius = Math.max(Math.sqrt(target.area_m2 / Math.PI) * st.scale, 1.4);
            const selected = selectedIceTarget?.id === target.id;
            return (
              <group
                key={target.id}
                position={[sx, sy + 0.35, sz]}
                onClick={(e) => {
                  e.stopPropagation();
                  onSelectIceTarget(target.id);
                }}
              >
                <mesh rotation={[-Math.PI / 2, 0, 0]}>
                  <ringGeometry args={[radius * 0.85, radius, 28]} />
                  <meshBasicMaterial
                    color={selected ? '#f4f2ed' : '#a8d5e5'}
                    transparent
                    opacity={selected ? 0.95 : 0.72}
                    side={THREE.DoubleSide}
                  />
                </mesh>
              </group>
            );
          })}

        {/* Subsurface Core-Sample 3D volume for selected target */}
        {layers.coreVolume && selectedIceTarget && selectedTargetPos && (
          <SubsurfaceCoreVolume
            target={selectedIceTarget}
            position={selectedTargetPos}
            scale={st.scale}
          />
        )}

        {/* Landing ellipses draped onto DEM */}
        {layers.landingZones &&
          landingZones.map((zone) => {
            const z = sampleElevationM(heightData, zone.center.x, zone.center.y);
            const [sx, sy, sz] = toSceneCoords(zone.center.x, zone.center.y, z);
            const radius = Math.max(zone.radius_m * st.scale * 0.45, 1.6);
            const selected = selectedLandingZone?.id === zone.id;
            return (
              <group
                key={zone.id}
                position={[sx, sy + 0.35, sz]}
                onClick={(e) => {
                  e.stopPropagation();
                  onSelectLandingZone(zone.id);
                }}
              >
                <mesh rotation={[-Math.PI / 2, 0, 0]}>
                  <ringGeometry args={[radius * 0.88, radius, 28]} />
                  <meshBasicMaterial
                    color={selected ? '#f2c464' : '#c99c45'}
                    transparent
                    opacity={selected ? 0.95 : 0.65}
                    side={THREE.DoubleSide}
                  />
                </mesh>
                {selected && (
                  <mesh position={[0, 0.55, 0]}>
                    <cylinderGeometry args={[0.25, 0.45, 0.9, 6]} />
                    <meshStandardMaterial color="#d8d2c7" metalness={0.6} roughness={0.4} />
                  </mesh>
                )}
              </group>
            );
          })}

        {/* Custom picked pins */}
        {customStart && (
          <mesh
            position={toSceneCoords(
              customStart.x,
              customStart.y,
              sampleElevationM(heightData, customStart.x, customStart.y) + 25
            )}
          >
            <coneGeometry args={[0.7, 2.2, 12]} />
            <meshBasicMaterial color="#e8b85b" />
          </mesh>
        )}
        {customGoal && (
          <mesh
            position={toSceneCoords(
              customGoal.x,
              customGoal.y,
              sampleElevationM(heightData, customGoal.x, customGoal.y) + 25
            )}
          >
            <coneGeometry args={[0.7, 2.2, 12]} />
            <meshBasicMaterial color="#a8d5e5" />
          </mesh>
        )}

        {/* Earth Line-of-Sight ray from lander */}
        {selectedLanderPos && earthVecEnd && (
          <Line
            points={[selectedLanderPos, earthVecEnd]}
            color="#a8d5e5"
            lineWidth={1}
            dashed
            dashSize={1.2}
            gapSize={0.8}
          />
        )}

        {/* Ink-white traversal polyline */}
        {layers.path && pathPoints.length >= 2 && (
          <Line points={pathPoints} color="#f5f3ee" lineWidth={2.8} />
        )}

        {/* Rover Visualizer */}
        {layers.rover && waypoints.length > 0 && (
          <RoverLiveVisualizer
            waypoints={waypoints}
            simTimeRef={simTimeRef}
            isPlayingRef={isPlayingRef}
            speedRef={speedRef}
            toSceneCoords={toSceneCoords}
            sunAzimuth={sunAzimuth}
            sunElevation={sunElevation}
          />
        )}
      </Canvas>
    </div>
  );
}
