# 🌖 Vidura Conscience: Lunar Subsurface Ice Engine & Solar-Aware Rover Navigation

[![FastAPI](https://img.shields.io/badge/FastAPI-0.111.0-009688.svg?style=flat&logo=fastapi)](https://fastapi.tiangolo.com)
[![React](https://img.shields.io/badge/React-18.2.0-61DAFB.svg?style=flat&logo=react)](https://react.dev/)
[![Three.js](https://img.shields.io/badge/Three.js-r163-black.svg?style=flat&logo=three.js)](https://threejs.org/)
[![TypeScript](https://img.shields.io/badge/TypeScript-5.2-blue.svg?style=flat&logo=typescript)](https://www.typescriptlang.org/)
[![Python](https://img.shields.io/badge/Python-3.11%20%7C%203.12%20%7C%203.14-3776AB.svg?style=flat&logo=python)](https://www.python.org/)
[![TailwindCSS](https://img.shields.io/badge/TailwindCSS-3.4-38B2AC.svg?style=flat&logo=tailwind-css)](https://tailwindcss.com/)
[![Docker](https://img.shields.io/badge/Docker-Compose-2496ED.svg?style=flat&logo=docker)](https://www.docker.com/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

**Vidura Conscience** is an autonomous mission-planning engine and 3D lunar mission control console engineered for South Polar lunar exploration. Ingesting **ISRO Chandrayaan-2 Dual-Frequency SAR (DFSAR)** hybrid-polarimetry Stokes cubes, **OHRC high-resolution optical imagery**, and **LOLA/DEM elevation rasters**, the engine identifies subsurface water-ice deposits in **Permanently Shadowed Regions (PSRs)**, assesses terrain hazards, and computes solar-optimized, energy-preserving 3D rover traversal trajectories.

---

## 📸 System Overview & Workflow

### End-to-End System Workflow
The Vidura Conscience architecture pipelines multi-modal planetary datasets through polarimetric inversion, hazard scanning, horizon shadow ray-marching, and 3D weighted A* graph search to feed an interactive mission console:

![Vidura Conscience System Workflow](docs/images/workflow.png)

---

### Real Moon South Pole Path & Inversion Results
Optimal 3D rover traversal calculated across **Faustini Crater (86.80°S, 139.30°E)** from the illuminated rim landing corridor into the permanently shadowed floor:

![Moon South Pole Faustini Traversal Results](docs/images/lunar_south_pole_path.png)

---

## ✨ Key Capabilities

1. **Chandrayaan-2 Polarimetric Ice Inversion**:
   - Computes **Circular Polarisation Ratio (CPR)**:
     $$\text{CPR} = \frac{S_0 - S_3}{S_0 + S_3}$$
   - Computes **Degree of Polarisation (DoP)**:
     $$\text{DoP} = \frac{\sqrt{S_1^2 + S_2^2 + S_3^2}}{S_0}$$
   - Subsurface volume scattering signature detection ($\text{CPR} > 1.0$ and $\text{DoP} < 0.13$).
   - Volumetric ice thickness, volume ($m^3$), and mass ($kg$) inversion.

2. **Terrain Hazard Assessment & Safe Landing Zones**:
   - DEM gradient slope raster computation with a strict rover mobility ceiling ($\text{slope} < 10.0^\circ$).
   - Shared-edge cliff detection guarding against vertical drop-offs ($|\Delta z| \le 0.72 \cdot \text{step}$).
   - Multi-factor landing site scoring (slope, distance to ice cluster, solar illumination).

3. **Horizon-Aware Grazing Solar Model**:
   - Models extreme lunar south polar illumination (grazing elevation $1.5^\circ$, sub-solar azimuth $310.0^\circ$).
   - 1.4 km ray-marching horizon shadow test for crater rims and local topography.
   - Calculates real-time surface exposure factors $[0, 1]$ used for solar-aware path costing.

4. **3D Solar-Aware Weighted A\* Pathfinding**:
   - Multi-objective edge cost function:
     $$\text{Cost}(u, v) = w_1 \cdot d_{3D} + w_2 \cdot (\text{Slope}_{uv})^2 + w_3 \cdot (1 - \vec{s} \cdot \hat{n}_v)$$
   - Full telemetry stream generation: heading, pitch, roll, ground speed, and battery State of Charge (SoC) integration.

5. **3D WebGL / Three.js Mission Control Console**:
   - Hardware-accelerated 3D terrain viewer with dynamic ice-glow shaders and elevation contours.
   - Real-time parameter tuning (thresholds, heuristic weights, solar bearings) with instantaneous re-planning.
   - Interactive waypoint telemetry scrubber and Recharts elevation/battery dynamic profiles.

---

## 🚀 Quickstart: Running Frontend & Backend

### Prerequisites
- **Python**: 3.11+ (tested on 3.11, 3.12, 3.14)
- **Node.js**: 20.x or 22.x with `npm`
- *(Optional)* **Docker & Docker Compose**

---

### Option 1: Native Local Setup (Recommended for Development)

#### 1. Start the Backend (FastAPI)

Open a terminal in the project root:

```bash
# Navigate to the backend directory
cd backend

# Create and activate a Python virtual environment
# Windows (PowerShell):
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# macOS / Linux:
# python3 -m venv .venv
# source .venv/bin/activate

# Install dependencies
pip install --upgrade pip
pip install -r requirements.txt

# Run the FastAPI server with live reloading
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

The backend will automatically bootstrap the synthetic **Faustini PSR** dataset on first run.
- 📡 **API Base URL**: `http://localhost:8000`
- 📚 **Interactive Swagger Docs**: `http://localhost:8000/docs`
- 🩺 **Health Check**: `http://localhost:8000/api/health`

---

#### 2. Start the Frontend (Vite + React + Three.js)

Open a second terminal in the project root:

```bash
# Navigate to the frontend directory
cd frontend

# Install dependencies
npm install

# Start the Vite development server
npm run dev
```

- 🖥️ **Mission Console URL**: `http://localhost:5173`

---

### Option 2: Run with Docker Compose

Run both the backend and frontend in isolated production containers with a single command:

```bash
docker-compose up --build
```

- 🖥️ **Frontend UI**: `http://localhost:5173`
- 📡 **Backend API**: `http://localhost:8000`
- 📚 **Swagger Docs**: `http://localhost:8000/docs`

To stop the containers:
```bash
docker-compose down
```

---

## 📡 REST API Reference

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/api/health` | Health status and dataset readiness confirmation |
| `GET` | `/api/polarimetry/ice-targets` | GeoJSON FeatureCollection of detected ice clusters with volume & mass |
| `GET` | `/api/polarimetry/stokes-stats` | Descriptive statistics for $S_0, S_1, S_2, S_3$, CPR, and DoP |
| `GET` | `/api/hazards/landing-zones` | Ranked safe landing corridors within 2 km of ice deposits |
| `GET` | `/api/hazards/terrain` | Elevation grid, slopes, surface normals, and OHRC texture |
| `POST` | `/api/pathfinder/plan` | 3D solar-aware A* path calculation and waypoint telemetry |

---

## 🧪 Running Automated Tests

### Backend Test Suite
```bash
cd backend
pytest tests -v
```

### Frontend Typecheck & Production Build
```bash
cd frontend
npm run build
```

### Regenerate System Workflow & Moon Path Figures
```bash
# Regenerate docs/images/workflow.png and docs/workflow.drawio
python scripts/generate_workflow_assets.py

# Regenerate docs/images/lunar_south_pole_path.png
python scripts/generate_path_visualization.py
```

---

## 📁 Repository Structure

```text
lunar-ice-engine/
├── .github/
│   └── workflows/
│       ├── ci.yml                 # Automated pytest, build, and Docker CI
│       └── deploy.yml             # CD deployment pipeline
├── backend/
│   ├── app/
│   │   ├── api/                   # FastAPI route controllers (polarimetry, hazards, pathfinder)
│   │   ├── core/                  # Science engines (ingest, polarimetry, hazards, solar_model, pathfinder)
│   │   ├── schemas/               # Pydantic schema validation definitions
│   │   ├── utils/                 # Dataset generation & geospatial utilities
│   │   ├── config.py              # Mission constants, CRS, & science parameters
│   │   └── main.py                # Application entrypoint & CORS configuration
│   ├── tests/
│   │   └── test_api.py            # End-to-end integration & pipeline tests
│   ├── Dockerfile
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── components/            # ControlSidebar, TelemetryHUD, TraversalChart, Header
│   │   ├── hooks/                 # Rover animation & playback hooks
│   │   ├── map/                   # Three.js / React Three Fiber LunarMap & custom shaders
│   │   ├── services/              # Axios API service client
│   │   ├── types/                 # TypeScript interfaces
│   │   ├── App.tsx                # Main Mission Console layout
│   │   └── main.tsx
│   ├── public/textures/           # Lunar South Pole basemaps
│   ├── Dockerfile
│   ├── package.json
│   └── vite.config.ts
├── docs/
│   ├── images/
│   │   ├── workflow.png           # Rendered dark-theme system architecture
│   │   └── lunar_south_pole_path.png # Rendered Moon South Pole Faustini path visualization
│   └── workflow.drawio            # Editable diagrams.net workflow diagram
├── scripts/
│   ├── generate_workflow_assets.py # Workflow diagram & PNG generator
│   └── generate_path_visualization.py # Scientific map & telemetry figure generator
├── docker-compose.yml             # Multi-service container orchestration
└── README.md                      # Comprehensive project documentation
```

---

## 📜 Scientific References & Acknowledgments
- **ISRO Chandrayaan-2 DFSAR**: Dual-Frequency Synthetic Aperture Radar polarimetric data and Stokes parameters.
- **ISRO Chandrayaan-2 OHRC**: Optical High Resolution Camera optical context.
- **NASA Lunar Reconnaissance Orbiter (LRO) LOLA**: Lunar Orbiter Laser Altimeter gridded elevation models.
- **EPSG:3031 / IAU-2000**: Lunar South Pole Stereographic projection coordinates.

---

## 📄 License
This project is open-source under the [MIT License](LICENSE).
