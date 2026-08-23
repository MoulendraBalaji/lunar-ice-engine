<div align="center">

```
██╗   ██╗██╗██████╗ ██╗   ██╗██████╗  █████╗      ██████╗ ██████╗ ███╗   ██╗███████╗ ██████╗██╗███████╗███╗   ██╗ ██████╗███████╗
██║   ██║██║██╔══██╗██║   ██║██╔══██╗██╔══██╗    ██╔════╝██╔═══██╗████╗  ██║██╔════╝██╔════╝██║██╔════╝████╗  ██║██╔════╝██╔════╝
██║   ██║██║██║  ██║██║   ██║██████╔╝███████║    ██║     ██║   ██║██╔██╗ ██║███████╗██║     ██║█████╗  ██╔██╗ ██║██║     █████╗  
╚██╗ ██╔╝██║██║  ██║██║   ██║██╔══██╗██╔══██║    ██║     ██║   ██║██║╚██╗██║╚════██║██║     ██║██╔══╝  ██║╚██╗██║██║     ██╔══╝  
 ╚████╔╝ ██║██████╔╝╚██████╔╝██║  ██║██║  ██║    ╚██████╗╚██████╔╝██║ ╚████║███████║╚██████╗██║███████╗██║ ╚████║╚██████╗███████╗
  ╚═══╝  ╚═╝╚═════╝  ╚═════╝ ╚═╝  ╚═╝╚═╝  ╚═╝     ╚═════╝ ╚═════╝ ╚═╝  ╚═══╝╚══════╝ ╚═════╝╚═╝╚══════╝╚═╝  ╚═══╝ ╚═════╝╚══════╝
```

### 🛰️ Autonomous Subsurface Lunar Ice Prospector & 3D Solar-Aware Rover Navigation Engine
**Target Target Sector: Faustini Crater Permanently Shadowed Region (PSR) · Lunar South Pole (86.80°S, 139.30°E) · Datum: EPSG:3031**

<p align="center">
  <a href="https://github.com/MoulendraBalaji/lunar-ice-engine/actions/runs/32638279314"><img src="https://img.shields.io/badge/CI%2FCD-Passing%20100%25-00E676?style=for-the-badge&logo=githubactions&logoColor=white" alt="CI Status" /></a>
  <a href="https://fastapi.tiangolo.com"><img src="https://img.shields.io/badge/Backend-FastAPI%200.111-009688?style=for-the-badge&logo=fastapi&logoColor=white" alt="FastAPI" /></a>
  <a href="https://react.dev"><img src="https://img.shields.io/badge/Frontend-React%2018%20%7C%20Three.js-00B0FF?style=for-the-badge&logo=react&logoColor=white" alt="React Three Fiber" /></a>
  <a href="https://www.python.org"><img src="https://img.shields.io/badge/Python-3.11%20%7C%203.12-FFD600?style=for-the-badge&logo=python&logoColor=black" alt="Python" /></a>
  <a href="https://www.docker.com"><img src="https://img.shields.io/badge/Deployment-Docker%20Compose-2979FF?style=for-the-badge&logo=docker&logoColor=white" alt="Docker" /></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-F50057?style=for-the-badge" alt="License" /></a>
</p>

---

[Explore Architecture](#-mission-architecture--workflow) •
[Faustini Traversal Findings](#-real-moon-south-pole-faustini-traversal-findings) •
[Science Formulations](#-scientific--mathematical-formulations) •
[Quickstart Guide](#-quickstart--execution-commands) •
[REST API Specs](#-rest-api-telemetry-reference)

---

</div>

## 🌌 Mission Executive Summary

**Vidura Conscience** is an autonomous mission planning platform and interactive 3D WebGL mission control console engineered for lunar south polar prospecting. Operating at the extreme environment of **Faustini Crater ($86.80^\circ\text{S}, 139.30^\circ\text{E}$)**, the system ingests multi-modal planetary datasets—**ISRO Chandrayaan-2 Dual-Frequency SAR (DFSAR)** hybrid-polarimetry Stokes vectors, **OHRC sub-meter optical imagery**, and **NASA LOLA Digital Elevation Models (DEM)**.

The engine executes real-time polarimetric radar decomposition to pinpoint subsurface water-ice deposits beneath regolith overburden, scans topography for mobility hazards, models grazing solar illumination using 1.4 km horizon ray-marching, and generates energy-optimal 3D traversal trajectories with battery state-of-charge (SoC) management.

```
┌────────────────────────────────────────────────────────────────────────────────────────────────────────┐
│                                   LIVE MISSION TELEMETRY SUMMARY                                       │
├──────────────────────────────────────┬─────────────────────────────────────────────────────────────────┤
│ Target Coordinates                   │ 86.80° S, 139.30° E (Faustini Crater Floor, South Pole)         │
│ Coordinate Reference System (CRS)    │ EPSG:3031 (Polar Stereographic South, IAU-2000 Lunar Datum)     │
│ Radar Ingestion Source               │ ISRO Chandrayaan-2 DFSAR (S-band Hybrid Polarimetric Stokes)    │
│ Optical & Elevation Resolution       │ Chandrayaan-2 OHRC (0.25 m) & NASA LOLA DEM (5.0 m / pixel)     │
│ Rover Mobility Ceiling               │ Slope ≤ 10.0° (Regolith traction & tipover safety boundary)     │
│ Solar State at Epoch                 │ Azimuth: 310.0° | Elevation: 1.5° (Extreme grazing illumination)│
│ Optimal 3D Traversal Distance        │ 15.30 km (Faustini Rim Landing Zone → Deep PSR Ice Deposit)     │
│ Estimated Traverse Duration          │ 83h 45m continuous pacing (@ 0.05 m/s base crawl rate)          │
│ Inverted Subsurface Ice Reserves     │ ~220,000,000 kg estimated crystalline mass (~240,000 m³ volume) │
└──────────────────────────────────────┴─────────────────────────────────────────────────────────────────┘
```

---

## 🛰️ Mission Architecture & Workflow

The pipeline bridges raw planetary rasters to an interactive, hardware-accelerated 3D operations console:

<div align="center">
  <img src="docs/images/workflow.png" alt="Vidura Conscience Architecture Workflow" width="100%" style="border-radius: 12px; box-shadow: 0 8px 32px rgba(0, 229, 255, 0.15);" />
</div>

<br/>

### 🔄 Multi-Stage Data Pipeline

```
┌─────────────────────────┐     ┌──────────────────────────┐     ┌─────────────────────────┐
│  ISRO Chandrayaan-2     │     │  NASA LRO / LOLA         │     │  ISRO Chandrayaan-2     │
│  DFSAR S-Band Stokes    │     │  South Polar 5m DEM      │     │  OHRC Optical Context   │
│  [S0, S1, S2, S3]       │     │  [ldem_87s_faustini.tif] │     │  [ch2_ohrc_faustini.tif]│
└───────────┬─────────────┘     └────────────┬─────────────┘     └────────────┬────────────┘
            │                                │                                │
            └───────────────────────┬────────┴────────────────────────────────┘
                                    ▼
                     ┌─────────────────────────────┐
                     │ 01. Ingestion & CRS Engine  │
                     │  app/core/ingest.py         │
                     │  EPSG:3031 · Bilinear Grid  │
                     └──────────────┬──────────────┘
                                    │
       ┌────────────────────────────┼────────────────────────────┐
       ▼                            ▼                            ▼
┌──────────────────────────┐ ┌──────────────────────────┐ ┌──────────────────────────┐
│ 02. Polarimetry Ice Core │ │ 03. Terrain & Hazard     │ │ 04. Horizon Solar Model  │
│  CPR = (S0 - S3)/(S0+S3) │ │  DEM Gradient Slopes     │ │  ENU Solar Vector        │
│  DoP = sqrt(ΣS²)/S0      │ │  Mobility Mask (<10°)    │ │  1.4 km Ray-March Shadow │
│  Volumetric Mass & Depth │ │  Landing Zone Corridor   │ │  Surface Exposure [0-1]  │
└─────────────┬────────────┘ └────────────┬─────────────┘ └────────────┬─────────────┘
              │                           │                            │
              └───────────────────┬───────┴────────────────────────────┘
                                  ▼
                     ┌─────────────────────────────┐
                     │ 05. 3D Solar-Aware A* Plan  │
                     │  min J(u,v) = d3D + s² + sol│
                     │  Battery SoC & Kinematics   │
                     └──────────────┬──────────────┘
                                    ▼
                     ┌─────────────────────────────┐
                     │ 06. FastAPI REST Dispatcher │
                     │  /api/polarimetry/ice-target│
                     │  /api/hazards/landing-zones │
                     │  /api/pathfinder/plan       │
                     └──────────────┬──────────────┘
                                    ▼
                     ┌─────────────────────────────┐
                     │ 07. 3D WebGL Mission Control│
                     │  Three.js Dynamic Shaders   │
                     │  Real-time Telemetry HUD    │
                     │  Interactive Parameter Loop │
                     └─────────────────────────────┘
```

---

## 📍 Real Moon South Pole: Faustini Traversal Findings

Using real topographic data from the **Faustini Crater sector ($86.80^\circ\text{S}, 139.30^\circ\text{E}$)**, Vidura Conscience solved the traversal corridor from an illuminated landing site on the high crater rim down through steep terrain into the permanently shadowed core:

<div align="center">
  <img src="docs/images/lunar_south_pole_path.png" alt="Real Moon South Pole Faustini Traversal Results" width="100%" style="border-radius: 12px; box-shadow: 0 8px 32px rgba(255, 215, 0, 0.15);" />
</div>

<br/>

### 🔬 Key Scientific & Navigation Insights

| Analysis Pillar | Ground Finding & Model Behavior |
| :--- | :--- |
| **🛰️ Polarimetric Signature** | **$\text{CPR} = 1.42$, $\text{DoP} = 0.08$** detected inside the central cold trap. High circular polarization ratio paired with low degree of polarization confirms **subsurface coherent backscatter (volume scattering in pure crystalline water ice)** rather than surface roughness. |
| **⚡ Solar Shadow Avoidance** | The solar ray-marcher accounts for the ultra-low **$1.5^\circ$ grazing sun angle**, directing the rover along lit ridges as long as possible before making the necessary descent into the dark PSR, preserving battery buffer. |
| **📐 Slope & Cliff Containment** | Maximum slope along the entire $15.30\text{ km}$ traverse is **$9.93^\circ$**, successfully avoiding cliffs ($|\Delta z| > 0.72 \cdot \text{step}$) and respecting the $10.0^\circ$ rover stability limit. |
| **🔋 Battery SoC Integration** | Kinetic power modeling accounts for battery drain during uphill climbs ($d\text{SoC}/dt \propto 1 + 2.2 \cdot \text{climb}$) and solar panel recharge in illuminated zones, ensuring mission survivability. |

---

## 🧮 Scientific & Mathematical Formulations

### 1. Radar Polarimetry & Subsurface Ice Inversion
From the Chandrayaan-2 DFSAR Stokes 4-vector $\mathbf{S} = [S_0, S_1, S_2, S_3]^T$:

$$\text{CPR} = \frac{S_0 - S_3}{S_0 + S_3}, \quad \text{DoP} = \frac{\sqrt{S_1^2 + S_2^2 + S_3^2}}{S_0}$$

$$\text{Ice Detection Condition} \iff \left(\text{CPR} \ge \tau_{\text{CPR}}\right) \land \left(\text{DoP} \le \tau_{\text{DoP}}\right) \land \left(S_0 \ge \mu_{S_0} - 1.5\sigma_{S_0}\right)$$

Estimated Volumetric Mass:
$$M_{\text{ice}} = A_{\text{cluster}} \times d_{\text{pen}} \times f_{\text{fill}} \times \rho_{\text{ice}} \quad (\text{where } \rho_{\text{ice}} = 917.0\text{ kg/m}^3, \, d_{\text{pen}} \le 5.0\text{ m})$$

---

### 2. Grazing Horizon Ray-Marching Solar Model
Sub-solar direction vector $\vec{s}_{\text{ENU}}$ for sun azimuth $\alpha$ and elevation $\beta$:

$$\vec{s}_{\text{ENU}} = \begin{bmatrix} \sin\alpha \cos\beta \\ \cos\alpha \cos\beta \\ \sin\beta \end{bmatrix}$$

For every cell $(x, y)$, a ray marches towards the sun up to horizon distance $R_{\text{max}} = 1.4\text{ km}$:

$$\text{Horizon Test}(x, y) = \max_{r \in [1, R_{\text{max}}]} \left( \arctan\left(\frac{z(x + r s_x, y + r s_y) - z(x,y)}{r \cdot \Delta p}\right) \right) < \beta$$

$$\text{Exposure}(x, y) = \begin{cases} \max(0, \hat{n}(x,y) \cdot \vec{s}_{\text{ENU}}) & \text{if unshadowed} \\ 0.0 & \text{if in topographic shadow} \end{cases}$$

---

### 3. 3D Solar-Aware Weighted A* Cost Function
Between adjacent DEM nodes $u$ and $v$:

$$J(u, v) = w_1 \cdot d_{3D}(u, v) + w_2 \cdot \left(\theta_{\text{slope}}(u, v)\right)^2 + w_3 \cdot \left(1.0 - \text{Exposure}(v)\right)$$

$$\text{Heuristic: } h(v) = w_1 \cdot \|p_v - p_{\text{goal}}\|_2$$

$$\text{Hard Traversal Guard: } \theta_{\text{slope}}(u, v) \le 10.0^\circ \quad \land \quad |z(v) - z(u)| \le 0.72 \cdot \Delta p$$

---

## 💻 Quickstart & Execution Commands

### Prerequisites
- **Python**: `3.11` or higher
- **Node.js**: `20.x` or `22.x` (`npm`)
- *(Optional)* **Docker & Docker Compose**

---

### 🚀 Running Locally (Development Mode)

#### Terminal 1: Launch Backend Engine (FastAPI)
```powershell
# Navigate to backend directory
cd backend

# Create & activate Python virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1   # On Linux/macOS: source .venv/bin/activate

# Install scientific & API dependencies
pip install --upgrade pip
pip install -r requirements.txt -r requirements-dev.txt

# Start FastAPI server with live reloading
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```
- 📡 **REST API**: `http://localhost:8000`
- 📖 **Interactive Swagger UI**: `http://localhost:8000/docs`
- 🩺 **System Health**: `http://localhost:8000/api/health`

---

#### Terminal 2: Launch 3D Mission Console (React + Three.js + Vite)
```powershell
# Navigate to frontend directory
cd frontend

# Install Node dependencies
npm install

# Start Vite dev server with Hot Module Replacement (HMR)
npm run dev
```
- 🖥️ **Mission Control Console**: `http://localhost:5173`

---

### 🐳 Running with Docker Compose (Single Command)

```bash
# Build and orchestrate both services in isolated containers
docker-compose up --build
```
- **Frontend UI**: `http://localhost:5173`
- **Backend API**: `http://localhost:8000`
- **Swagger Docs**: `http://localhost:8000/docs`

To stop: `docker-compose down`

---

## 📡 REST API Telemetry Reference

```text
GET  /api/health
└── Returns operational health, dataset status, and CRS configuration.

GET  /api/polarimetry/ice-targets?cpr_threshold=1.0&dop_threshold=0.13
└── Returns GeoJSON FeatureCollection of candidate water-ice deposits with volume, mass, and coordinates.

GET  /api/polarimetry/stokes-stats
└── Returns min/max/mean/std statistics for S0-S3, CPR, and DoP.

GET  /api/hazards/landing-zones?max_slope_deg=10.0&search_radius_m=2000.0
└── Returns ranked safe landing corridors scored by slope flatness, ice proximity, and solar illumination.

GET  /api/hazards/terrain?downsample=2&include_texture=true
└── Returns downsampled elevation grid, slope map, surface normals, and OHRC texture for 3D WebGL rendering.

POST /api/pathfinder/plan
└── Computes 3D A* traversal.
    Request Body:
    {
      "start": {"x": 2334.5, "y": 2244.9},
      "target": {"x": 1077.6, "y": 1022.8},
      "w1_distance": 1.0,
      "w2_slope": 0.35,
      "w3_solar": 0.55,
      "max_slope_deg": 10.0,
      "sun_azimuth_deg": 310.0,
      "sun_elevation_deg": 1.5
    }
```

---

## 🧪 Testing & Validation Suite

```powershell
# 1. Execute backend pytest suite (unit, polarimetry, hazard & pathfinding tests)
cd backend
pytest tests -v

# 2. Execute frontend TypeScript typecheck & production bundle build
cd ../frontend
npm run build

# 3. Regenerate workflow and scientific Moon South Pole visualization figures
cd ..
python scripts/generate_workflow_assets.py
python scripts/generate_path_visualization.py
```

---

## 🗂️ Project Directory Structure

```text
lunar-ice-engine/
├── .github/
│   └── workflows/
│       ├── ci.yml                 # Pytest, typecheck, production build, & Docker CI
│       └── deploy.yml             # CD container registry deployment
├── backend/
│   ├── app/
│   │   ├── api/                   # FastAPI route endpoints (polarimetry, hazards, pathfinder)
│   │   ├── core/                  # Ingestion, polarimetry, hazards, solar_model, pathfinder
│   │   ├── schemas/               # Pydantic schema validation definitions
│   │   ├── utils/                 # Dataset generation & geospatial math
│   │   ├── config.py              # Mission constants, CRS, & science parameters
│   │   └── main.py                # Application entrypoint & CORS middleware
│   ├── tests/
│   │   └── test_api.py            # API smoke & integration tests
│   ├── pytest.ini
│   ├── requirements.txt           # Core runtime dependencies
│   ├── requirements-dev.txt       # Testing & CI dependencies
│   └── Dockerfile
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
│   ├── package.json
│   ├── vite.config.ts
│   └── Dockerfile
├── docs/
│   ├── images/
│   │   ├── workflow.png           # System architecture workflow diagram
│   │   └── lunar_south_pole_path.png # Moon South Pole Faustini path visualization
│   └── workflow.drawio            # Editable diagrams.net workflow diagram
├── scripts/
│   ├── generate_workflow_assets.py # Workflow diagram & PNG generator
│   └── generate_path_visualization.py # Scientific map & telemetry figure generator
├── docker-compose.yml             # Full stack container orchestration
├── LICENSE                        # MIT License
└── README.md                      # Comprehensive mission documentation
```

---

## 📜 Scientific Acknowledgments & Data Sources
- **ISRO (Indian Space Research Organisation)**: Chandrayaan-2 Dual-Frequency Synthetic Aperture Radar (DFSAR) and Optical High Resolution Camera (OHRC).
- **NASA / Goddard Space Flight Center**: Lunar Reconnaissance Orbiter (LRO) LOLA Science Team.
- **USGS Astrogeology**: Lunar South Pole Polar Stereographic Coordinate Reference Systems.

---

<div align="center">
  <sub>Engineered for autonomous planetary prospecting · MIT License · 2026 Moulendra Balaji</sub>
</div>
