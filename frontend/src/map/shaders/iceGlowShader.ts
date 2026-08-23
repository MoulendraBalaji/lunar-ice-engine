import * as THREE from 'three';

export const IceGlowShader = {
  uniforms: {
    uTime: { value: 0.0 },
    uColor: { value: new THREE.Color('#00F0FF') },
    uThickness: { value: 2.5 },
    uConfidence: { value: 0.9 },
  },

  vertexShader: `
    varying vec3 vNormal;
    varying vec3 vViewPosition;
    varying vec2 vUv;

    void main() {
      vUv = uv;
      vNormal = normalize(normalMatrix * normal);
      vec4 mvPosition = modelViewMatrix * vec4(position, 1.0);
      vViewPosition = -mvPosition.xyz;
      gl_Position = projectionMatrix * mvPosition;
    }
  `,

  fragmentShader: `
    uniform float uTime;
    uniform vec3 uColor;
    uniform float uThickness;
    uniform float uConfidence;

    varying vec3 vNormal;
    varying vec3 vViewPosition;
    varying vec2 vUv;

    void main() {
      vec3 normal = normalize(vNormal);
      vec3 viewDir = normalize(vViewPosition);

      // Fresnel rim glow for volumetric ice trap look
      float fresnel = pow(1.0 - max(dot(viewDir, normal), 0.0), 2.5);
      
      // Dynamic radar subsurface pulse
      float pulse = 0.7 + 0.3 * sin(uTime * 2.8 + vUv.x * 12.0 + vUv.y * 12.0);
      
      // Volumetric glow calculation
      vec3 glowColor = uColor * (0.8 + 0.6 * fresnel) * pulse;
      float alpha = clamp((0.35 + 0.65 * fresnel) * uConfidence * (uThickness / 5.0), 0.15, 0.9);

      // High-energy core
      glowColor += vec3(0.4, 0.8, 1.0) * pow(fresnel, 4.0);

      gl_FragColor = vec4(glowColor, alpha);
    }
  `,
};
