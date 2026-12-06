# Changelog — Lunar Ice Engine

All notable changes and measured before/after audit metrics are documented here.

## Baseline (Pre-Rebuild Audit Snapshot)

Measured on `main` (`6c2d2ac`) before Phase 1:

| Metric | Baseline (Pre-Rebuild) |
|---|---|
| Scene & Data Provenance | 100% procedural synthetic 500x500 px (2.5 km) tile; mislabelled as real Faustini data |
| CRS / Coordinates | `EPSG:3031` (Antarctic Earth) -> `EPSG:4326`; site mismatch `86.80S/139.30E` vs `87.3S/77.0E`; landing-zone `transform_xy(i, j)` swapped |
| Solar & Horizon Model | Frozen snapshot (az 310, el 1.5), mirrored N/S (`ny = -gy`, `+cos(az)` to row), integer step quantization, unused `subsolar_point()` |
| Polarimetry & Mass | Hard threshold `CPR>1 & DoP<0.13`, `mass = thickness * area * 917` shortcut (no wt% / uncertainty), impossible README claim (`CPR=1.42, DoP=0.08`) |
| Rover Planner | Python heap A* (~5.37 s `/plan` end-to-end), mixed units, SoC clamped at 2% floor |
| `GET /api/health` | 23.1 ms, 490 B |
| `GET /api/polarimetry/ice-targets` | 458.6 ms, 245,727 B |
| `GET /api/hazards/landing-zones` | 1,405.2 ms, 73,443 B |
| `GET /api/hazards/terrain?stride=2` | 204.2 ms, 1,227,263 B (1.23 MB) |
| `GET /api/hazards/terrain?stride=1` | 707.5 ms, 4,904,084 B (4.90 MB) |
| `POST /api/pathfinder/plan` | 5,369.7 ms, 642,997 B |
| Backend Tests | 5 smoke tests in `15.32 s` (0 science assertions) |
| Frontend JS Bundle | `1,494,221 B` (1.49 MB single chunk); basemap `lunar_south_pole_lroc.jpg` was 280 KB HTML |
| Frontend Tests / Lint | 0 unit tests, 0 e2e tests, no eslint |

## Phase 1–4 (Science, Real LOLA + SPICE Data, Calibrated ML & Binary v1 API)

### Scientific & Engineering Changes
- **Moon CRS & Site Registry (`S-01`, `S-02`, `S-14`)**: Replaced Earth Antarctic `EPSG:3031` with dynamic raster CRS (`MOON_ME`, $R = 1{,}737{,}400\text{ m}$); unified site metadata in `backend/app/data/sites.yaml` defaulting to **Faustini Crater — Doubly-Shadowed Crater F2** (`87.39S, 82.31E`, 1000x1000 px at 5 m/px from NASA GSFC PGDA `ldem_87s_5mpp.tif` + `ldec_87s_5mpp.tif` counts); fixed transposed `transform_xy(transform, row, col)` in `find_landing_zones`.
- **SPICE & Multi-Scale Spherical Horizon (`S-03`, `S-04`, `S-05`, `S-16`)**: Wired NAIF SPICE DE440 kernels (`de440s.bsp`, `moon_pa_de440_200625.bpc`, `moon_de440_250416.tf`, `pck00011.tpc`, `naif0012.tls`); fixed North/South sign inversion; built Numba sub-pixel 2 km near-field + LOLA 240 m (`LDEM_75S_240M.IMG`) far-field spherical horizon bank out to 200 km with South Polar Stereographic meridian convergence ($\alpha_{\text{grid}} = \alpha_{\text{ENU}} + \lambda_{\text{site}}$) and finite solar disc integration ($0.2666^\circ$).
- **Polarimetry, Mass & Calibrated ML (`S-06`, `S-07`, `S-08`, `S-09`)**: Enforced Stokes bound $|S_3| \le \text{DoP} \cdot S_0$ (`CPR <= (1+m)/(1-m)`); trained `HistGradientBoostingClassifier` + `IsotonicRegression` calibration + split-conformal quantile `P10/P50/P90` heads on `lunar_ice_master_training_v1.csv` with site-held-out validation (`test_Faustini` AUROC `0.9973`, ECE `0.00654`, Hard-Neg FPR `0.0271`); added `topo_prior_only` fallback when local SAR GeoTIFFs are absent (`data_provenance = "measured_dem_no_sar"`). Mass uses regolith bulk density $\rho_{\text{bulk}} \sim \mathcal{N}(1500, 90)\text{ kg/m}^3$ and LCROSS-anchored wt%.
- **Numba Pathfinder & Energy/Thermal Model (`S-11`, `S-12`, `S-13`, `B-02`)**: Replaced Python heap A* with Numba 16-neighbour energy-optimal A* + any-angle string-pulling, segment slope checking, Barker et al. (2021) LOLA uncertainty propagation, Wh-based energy balance, sunlit recharge wait insertion, and thermal PSR dwell tracking without silent SoC floor clamping.
- **API v1 & Binary/PNG Delivery (`B-01..B-11`)**: Added `/api/v1/*` routes (`uint16` height buffer, RGBA/Gray PNG raster overlays with ETags, `orjson`, structured logging, thread-safe LRU caches); kept `/api/*` aliases with `Deprecation: true` and `X-API-Warn`.

## Phase 5–6 (Regolith UI Rebuild, Verification & Audit Benchmarks)

### Frontend & Tooling Changes
- Replaced `frontend` with regolith editorial console (`@fontsource/instrument-serif`, `@fontsource-variable/geist`, `@fontsource/martian-mono`), `zustand` + `@tanstack/react-query` debounced queries, Three.js globe fly-in (`1200x1200` real LROC WAC mosaic + JSON projection sidecar), dual-drawer layout (`EvidencePanel`, `RoutePanel`), `Cmd+K` command palette, corrected rover yaw (`atan2(dx, -dy)`), and lazy-loaded route/intro chunks.
- Added ESLint, Vitest + React Testing Library (`5/5` tests), `ruff`, `mypy`, `pytest --cov`, and updated `.github/workflows/ci.yml` + `docker-compose.yml` + multi-stage `backend/Dockerfile`.

### Measured Before vs After Comparison

| Metric | Baseline (`6c2d2ac`, 250k px synthetic) | Rebuild (`rebuild/audit-v3`, 1M px real LOLA `Faustini_F2_DSC`) |
|---|---|---|
| MIT `AVGVISIB_85S_060M` Illum (`Faustini_F2_DSC`) | Unvalidated frozen snapshot (N/S mirrored) | `RMSE = 0.0`, `PSR IoU = 1.0` (`100%` PSR match; 60x60 km Faustini Crater `RMSE = 0.0387`, Pearson $r = 0.9489$) |
| `GET /api/v1/health` (vs `/api/health`) | `23.1 ms`, `490 B` | `3.57 ms`, `779 B` |
| `GET /api/v1/terrain/height?stride=2` (vs `/terrain` JSON) | `204.2 ms`, `1,227,263 B` | `38.56 ms`, `500,000 B` (for 4x larger AOI) |
| `GET /api/v1/ice/probability` (vs `/ice-targets`) | `458.6 ms`, `245,727 B` | `30.25 ms`, `460,549 B` (`15x` faster on 4x AOI; `/api/polarimetry/ice-targets`: `37.76 ms`) |
| `GET /api/v1/hazards/landing-zones` | `1,405.2 ms`, `73,443 B` | `1,186.36 ms`, `233,565 B` (on 4x larger real crater rim) |
| `POST /api/v1/plan` (vs `/api/pathfinder/plan`) | `5,369.7 ms`, `642,997 B` (clamped at 2% SoC) | `497.13 ms`, `6,274 B` (`10.8x` faster, `102x` smaller payload, feasible `739.61 m` route, min SoC `71.12%`) |
| Backend Quality Suite | 5 tests in `15.32 s`, no linter/typecheck | `19/19` tests in `23.21 s` (`70%` coverage), `ruff` 0 errors, `mypy` 0 errors |
| Frontend Bundle & Checks | `1,494,221 B` single JS chunk; 0 tests, no lint | Max gzipped JS chunk `172.13 kB` (`three`), app entry `27.27 kB` gz; `5/5` Vitest pass, ESLint 0 errors |
