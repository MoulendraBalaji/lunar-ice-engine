/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        space: {
          950: '#07090e',
          900: '#0b0e14',
          850: '#0f131a',
          800: '#141923',
          700: '#1d2433',
          600: '#2b354b',
        },
        cyan: {
          glow: '#00F0FF',
          dim: 'rgba(0, 240, 255, 0.25)',
        },
        neon: {
          green: '#39FF14',
          dim: 'rgba(57, 255, 20, 0.25)',
        },
        hazard: {
          red: '#FF3B30',
          dim: 'rgba(255, 59, 48, 0.25)',
        },
        solar: {
          gold: '#FFD700',
          dim: 'rgba(255, 215, 0, 0.25)',
        }
      },
      fontFamily: {
        mono: ['ui-monospace', 'SFMono-Regular', 'Menlo', 'Monaco', 'Consolas', 'monospace'],
        sans: ['Inter', 'system-ui', '-apple-system', 'BlinkMacSystemFont', 'Segoe UI', 'Roboto', 'sans-serif'],
      },
      boxShadow: {
        'glow-cyan': '0 0 20px rgba(0, 240, 255, 0.35)',
        'glow-green': '0 0 20px rgba(57, 255, 20, 0.35)',
        'glow-red': '0 0 20px rgba(255, 59, 48, 0.35)',
        'hud': '0 8px 32px 0 rgba(0, 0, 0, 0.45), inset 0 0 0 1px rgba(255, 255, 255, 0.08)',
      },
      animation: {
        'pulse-fast': 'pulse 1.2s cubic-bezier(0.4, 0, 0.6, 1) infinite',
        'scanline': 'scan 6s linear infinite',
      },
      keyframes: {
        scan: {
          '0%': { transform: 'translateY(-100%)' },
          '100%': { transform: 'translateY(1000%)' },
        }
      }
    },
  },
  plugins: [],
}
