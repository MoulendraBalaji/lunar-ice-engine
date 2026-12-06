import * as THREE from 'three';

/**
 * World-space lunar terrain shader with:
 * - Vertex displacement from RG-packed 16-bit heightmap texture
 * - Lommel-Seeliger / Hapke-lite photometric function (no Lambert on regolith)
 * - Faint Earthshine ambient fill in shadowed PSR floors (not fog)
 * - Real backend disc-averaged horizon exposure texture
 * - Real backend RGBA layers texture (R=slope, G=illum_fraction, B=P(slope>limit), A=LOLA hillshade)
 * - Calibrated ice probability raster overlay (pale glacial ice accent)
 */
export const TerrainShader = {
  createUniforms: () => ({
    uHeightTex: { value: null as THREE.Texture | null },
    uLayersTex: { value: null as THREE.Texture | null },
    uExposureTex: { value: null as THREE.Texture | null },
    uIceTex: { value: null as THREE.Texture | null },
    uHasLayers: { value: 0.0 },
    uHasExposure: { value: 0.0 },
    uHasIce: { value: 0.0 },
    uHeightScale: { value: 1.0 },
    uTexelSize: { value: new THREE.Vector2(1 / 500, 1 / 500) },
    uPlaneSpan: { value: 100.0 },
    uSunDirection: { value: new THREE.Vector3(-0.76, 0.026, -0.64) },
    uShowSlopes: { value: 0.0 },
    uShowHazards: { value: 1.0 },
    uShowExposure: { value: 1.0 },
    uShowIce: { value: 1.0 },
    uMaxSlope: { value: 12.0 },
    uGridScale: { value: 25.0 },
  }),

  vertexShader: /* glsl */ `
    uniform sampler2D uHeightTex;
    uniform float uHeightScale;
    uniform vec2 uTexelSize;
    uniform float uPlaneSpan;

    varying vec2 vUv;
    varying vec3 vWorldNormal;
    varying vec3 vWorldPos;

    float decodeHeight(vec2 uv) {
      vec4 h = texture2D(uHeightTex, clamp(uv, 0.0, 1.0));
      // RG16 packed: R = high byte, G = low byte
      float q = (h.r * 255.0 * 256.0 + h.g * 255.0) / 65535.0;
      return q * uHeightScale;
    }

    void main() {
      vUv = uv;
      // Flip V because DataTexture row 0 is North (top of DEM, -Z in scene)
      vec2 demUv = vec2(uv.x, 1.0 - uv.y);
      float elev = decodeHeight(demUv);

      float dx = uTexelSize.x * uPlaneSpan;
      float dz = uTexelSize.y * uPlaneSpan;
      float hL = decodeHeight(demUv - vec2(uTexelSize.x, 0.0));
      float hR = decodeHeight(demUv + vec2(uTexelSize.x, 0.0));
      float hU = decodeHeight(demUv - vec2(0.0, uTexelSize.y)); // North (-Z)
      float hD = decodeHeight(demUv + vec2(0.0, uTexelSize.y)); // South (+Z)

      // World-space surface normal (X=East, Y=Up, Z=South)
      vec3 worldN = normalize(vec3(-(hR - hL) / (2.0 * dx), 1.0, -(hD - hU) / (2.0 * dz)));

      vec3 displaced = vec3(position.x, elev, position.z);
      vec4 worldPosition = modelMatrix * vec4(displaced, 1.0);
      vWorldPos = worldPosition.xyz;
      vWorldNormal = normalize(mat3(modelMatrix) * worldN);
      gl_Position = projectionMatrix * viewMatrix * worldPosition;
    }
  `,

  fragmentShader: /* glsl */ `
    uniform sampler2D uLayersTex;
    uniform sampler2D uExposureTex;
    uniform sampler2D uIceTex;
    uniform float uHasLayers;
    uniform float uHasExposure;
    uniform float uHasIce;
    uniform vec3 uSunDirection;
    uniform float uShowSlopes;
    uniform float uShowHazards;
    uniform float uShowExposure;
    uniform float uShowIce;
    uniform float uMaxSlope;
    uniform float uGridScale;

    varying vec2 vUv;
    varying vec3 vWorldNormal;
    varying vec3 vWorldPos;

    void main() {
      vec2 demUv = vec2(vUv.x, 1.0 - vUv.y);
      vec3 N = normalize(vWorldNormal);
      vec3 L = normalize(uSunDirection);
      vec3 V = normalize(cameraPosition - vWorldPos);

      float mu0 = max(dot(N, L), 0.0);
      float mu = max(dot(N, V), 0.05);

      // Lommel-Seeliger / Hapke-lite lunar regolith reflectance:
      // R ~ mu0 / (mu0 + mu) with warm regolith albedo (~0.14 highland-polar average)
      float ls = (mu0 > 0.0) ? (mu0 / (mu0 + mu * 0.65)) : 0.0;
      float horizonVis = 1.0;
      if (uHasExposure > 0.5 && uShowExposure > 0.5) {
        horizonVis = texture2D(uExposureTex, demUv).r;
      }

      vec4 layers = vec4(0.0, 0.5, 0.0, 0.5);
      if (uHasLayers > 0.5) {
        layers = texture2D(uLayersTex, demUv);
      }

      float slopeDeg = layers.r * 45.0;
      float illumFrac = layers.g;
      float pExceed = layers.b;
      float hillshade = layers.a;

      // Base warm basaltic/anorthositic regolith tone
      vec3 regolith = vec3(0.24, 0.23, 0.215);
      if (uHasLayers > 0.5) {
        regolith *= mix(0.78, 1.18, hillshade);
      }

      // Direct solar illumination (masked by real backend horizon exposure) + faint cool Earthshine in PSRs
      vec3 earthshine = vec3(0.032, 0.036, 0.044);
      vec3 solarLight = vec3(1.38, 1.32, 1.21) * ls * (0.25 + 0.75 * horizonVis);
      vec3 color = regolith * (earthshine + solarLight);

      // Subtle PSR delineation tint on permanently shadowed interiors
      if (uHasLayers > 0.5 && illumFrac < 0.01) {
        color = mix(color, color * vec3(0.86, 0.90, 0.98), 0.35);
      }

      // Slope hazard / uncertainty overlay (terracotta hazard accent, no pulsing)
      if (uShowHazards > 0.5 && slopeDeg >= uMaxSlope) {
        vec3 hazardColor = vec3(0.76, 0.29, 0.22);
        float strength = mix(0.32, 0.58, clamp(pExceed, 0.0, 1.0));
        color = mix(color, hazardColor, strength);
      } else if (uShowSlopes > 0.5) {
        float t = clamp(slopeDeg / 25.0, 0.0, 1.0);
        vec3 sLow = vec3(0.28, 0.32, 0.30);
        vec3 sMid = vec3(0.82, 0.64, 0.28);
        vec3 sHigh = vec3(0.76, 0.29, 0.22);
        vec3 heat = (t < 0.45)
          ? mix(sLow, sMid, smoothstep(0.0, 0.45, t))
          : mix(sMid, sHigh, smoothstep(0.45, 1.0, t));
        color = mix(color, heat, 0.48);
      }

      // Calibrated subsurface ice probability overlay (pale glacial ice accent)
      if (uHasIce > 0.5 && uShowIce > 0.5) {
        float prob = texture2D(uIceTex, demUv).r;
        if (prob > 0.25) {
          float w = smoothstep(0.25, 0.85, prob);
          vec3 iceTone = vec3(0.62, 0.82, 0.88);
          color = mix(color, iceTone, w * 0.55);
        }
      }

      // Restrained topographic coordinate graticule (1px hairline at low alpha)
      vec2 grid = abs(fract(vUv * uGridScale - 0.5) - 0.5) / fwidth(vUv * uGridScale);
      float line = min(grid.x, grid.y);
      float gridAlpha = (1.0 - min(line, 1.0)) * 0.06;
      color = mix(color, vec3(0.92, 0.90, 0.86), gridAlpha);

      gl_FragColor = vec4(color, 1.0);
      #include <tonemapping_fragment>
      #include <colorspace_fragment>
    }
  `,
};
