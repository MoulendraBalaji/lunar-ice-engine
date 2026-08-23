import * as THREE from 'three';

export const TerrainShader = {
  uniforms: {
    uTexture: { value: null },
    uHasTexture: { value: 0.0 },
    uSunDirection: { value: new THREE.Vector3(-0.76, 0.64, 0.026) },
    uShowSlopes: { value: 0.0 },
    uShowHazards: { value: 1.0 },
    uMaxSlope: { value: 10.0 },
    uTime: { value: 0.0 },
    uWireframe: { value: 0.0 },
  },

  vertexShader: `
    varying vec2 vUv;
    varying vec3 vNormal;
    varying vec3 vPosition;
    varying float vSlopeDeg;

    attribute float aSlope;

    void main() {
      vUv = uv;
      vNormal = normalize(normalMatrix * normal);
      vPosition = (modelViewMatrix * vec4(position, 1.0)).xyz;
      vSlopeDeg = aSlope;
      gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
    }
  `,

  fragmentShader: `
    uniform sampler2D uTexture;
    uniform float uHasTexture;
    uniform vec3 uSunDirection;
    uniform float uShowSlopes;
    uniform float uShowHazards;
    uniform float uMaxSlope;
    uniform float uTime;
    uniform float uWireframe;

    varying vec2 vUv;
    varying vec3 vNormal;
    varying vec3 vPosition;
    varying float vSlopeDeg;

    void main() {
      // Base lunar regolith color (dark basaltic gray with mineral variation)
      vec3 regolithBase = vec3(0.12, 0.13, 0.15);
      
      if (uHasTexture > 0.5) {
        vec4 texColor = texture2D(uTexture, vUv);
        // OHRC grayscale optical texture
        regolithBase = mix(regolithBase, texColor.rgb * vec3(0.9, 0.92, 0.95), 0.82);
      }

      // Lunar lighting: directional sun with sharp shadows (no atmosphere)
      vec3 lightDir = normalize(uSunDirection);
      float NdotL = max(dot(vNormal, lightDir), 0.0);
      
      // Secondary earthshine / ambient scattering
      vec3 ambient = vec3(0.02, 0.025, 0.035);
      vec3 litColor = regolithBase * (ambient + vec3(1.2, 1.15, 1.0) * pow(NdotL, 0.85));

      // Slope Hazard Coloring: Highlight impassable terrain (>= uMaxSlope) in pulsing Red
      if (uShowHazards > 0.5 && vSlopeDeg >= uMaxSlope) {
        float pulse = 0.75 + 0.25 * sin(uTime * 3.5 + vPosition.x * 0.1);
        vec3 hazardRed = vec3(1.0, 0.15, 0.12) * pulse;
        litColor = mix(litColor, hazardRed, 0.65);
      } else if (uShowSlopes > 0.5) {
        // Continuous slope heatmap: 0 deg (green) -> 10 deg (yellow) -> 25+ deg (red)
        float slopeNorm = clamp(vSlopeDeg / 25.0, 0.0, 1.0);
        vec3 heatColor = mix(vec3(0.1, 0.8, 0.2), vec3(1.0, 0.8, 0.0), smoothstep(0.0, 0.4, slopeNorm));
        heatColor = mix(heatColor, vec3(1.0, 0.1, 0.1), smoothstep(0.4, 1.0, slopeNorm));
        litColor = mix(litColor, heatColor, 0.5);
      }

      // Subtle cyber grid overlay
      vec2 grid = abs(fract(vUv * 50.0 - 0.5) - 0.5) / fwidth(vUv * 50.0);
      float line = min(grid.x, grid.y);
      float gridIntensity = 1.0 - min(line, 1.0);
      litColor += vec3(0.0, 0.9, 1.0) * gridIntensity * 0.08;

      gl_FragColor = vec4(litColor, 1.0);
    }
  `,
};
