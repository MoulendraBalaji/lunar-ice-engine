# Lunar Ice Engine

A polar prospecting, illumination, hazard, and rover traverse planning workstation built for Lunar South Pole analysis over NASA LOLA topography and NAIF SPICE ephemeris.

> **Data Provenance Notice**: Terrain elevation, LOLA shot counts, hillshade, slope, solar/Earth ephemeris, and regional horizon shading in the default `Faustini_F2_DSC` site come from **measured NASA GSFC PGDA LOLA 5 m/px, MIT LOLA 240 m/px, LROC WAC, and NAIF SPICE DE440 products**. No local Chandrayaan-2 DFSAR or LRO Mini-RF Stokes GeoTIFF is bundled in this repository; unless a user provides a geocoded `*_stokes_5m.tif` raster, ice suitability maps display **calibrated LOLA + SPICE topographic cold-trap priors** tagged `data_provenance: "measured_dem_no_sar"`. See [docs/DATA.md](docs/DATA.md) and [docs/MODEL_CARD.md](docs/MODEL_CARD.md).

![Lunar Ice Engine Analysis — Faustini Crater F2](docs/images/faustini_f2_analysis.png)

---

## Verified Scientific & Engineering Capabilities

- **True Lunar CRS (`MOON_ME`, $R = 1{,}737.4\text{ km}$)**: Reads native raster WKT projections directly via `pyproj` and checks $r(\phi) = 2R\tan(\text{colat}/2)$ (verified $81{,}888.2\text{ m}$ at $87.3^\circ\text{S}$). Site catalog anchored in [`backend/app/data/sites.yaml`](backend/app/data/sites.yaml), defaulting to the 1.1 km doubly-shadowed crater inside Faustini (`87.39S, 82.31E`).
- **NAIF SPICE DE440 Ephemeris & Multi-Scale Horizon Illumination**: Computes Sun and Earth azimuth/elevation vectors in `MOON_ME_DE440_ME421` (`de440s.bsp`, `moon_pa_de440_200625.bpc`, `moon_de440_250416.tf`, `pck00011.tpc`, `naif0012.tls`). Combines a 5 m/px near-field sub-pixel horizon bank (0–2 km) with spherical LOLA 240 m/px regional horizons (`LDEM_75S_240M.IMG`, 1.8–200 km), polar stereographic meridian convergence, and finite solar disc integration ($R_\odot = 0.2666^\circ$).
- **MIT LOLA Illumination Validation (`AVGVISIB_85S_060M_201608.IMG`)**:
  - `Faustini_F2_DSC` (5x5 km AOI): `RMSE = 0.0`, `PSR IoU = 1.0` (`100%` permanently shadowed floor match).
  - Regional 60x60 km Faustini Crater (`87.3S, 77.0E`, rim + floor at 240 m/px): `RMSE = 0.0387`, Pearson $r = 0.9489$, `PSR IoU = 0.8542` (`30.0%` vs `29.87%` PSR area).
- **Calibrated Candidate Ice Classifier & Conformal Uncertainty**: Enforces Stokes invariants ($|S_3| \le m S_0$, $\text{CPR} \le \frac{1+m}{1-m}$) and trains a site-grouped (`GroupKFold`) `HistGradientBoostingClassifier` + `IsotonicRegression` calibrator and `P10/P50/P90` split-conformal quantile heads. Mass estimates use regolith bulk density $\rho_{\text{bulk}} \sim \mathcal{N}(1500, 90)\text{ kg/m}^3$ and LCROSS Cabeus wt% priors ($5.6 \pm 2.9\text{ wt\%}$).
- **Terrain Hazards & Energy/Thermal Rover Pathfinding**: Numba-accelerated 16-neighbour A* with hard segment-slope bounds, any-angle string-pulling smoothing, Barker et al. (2021) LOLA slope uncertainty (`1.5–2.5 deg` sigma conditioned on `ldec` laser return counts), Wh energy integration, sunlit recharge waits, and PSR thermal dwell limits. No silent battery clamping is permitted.

---

## Verified Model Benchmarks (`test_Faustini`, Synthetic Master Set)

Evaluated on held-out synthetic split `test_Faustini` (6,000 rows from `lunar_ice_master_training_v1.csv`). Because `lunar_ice_master_training_v1.csv` is synthetic, these numbers measure feature ablation and calibration mechanics rather than ground-truth lunar accuracy.

| Model Variant | AUROC | AUPRC | F1 @ 0.5 | Brier | ECE | Hard-Neg FPR |
|---|---:|---:|---:|---:|---:|---:|
| Legacy rule (`CPR>1 & DoP<0.13`) | — | — | 0.2018 | — | — | 1.0000 |
| `radar_only` | 0.9761 | 0.9235 | 0.8457 | 0.04425 | 0.04235 | 0.0814 |
| `s_band_context` | 0.9892 | 0.9563 | 0.8674 | 0.03080 | 0.01072 | 0.0504 |
| `full_ls_context` | 0.9973 | 0.9900 | 0.9536 | 0.01312 | 0.00654 | 0.0271 |
| `topo_prior_only` (no-SAR fallback) | 0.8693 | 0.4673 | 0.0000 | 0.10284 | 0.01305 | 0.0000 |

---

## Live API Performance & Sample Analysis (`Faustini_F2_DSC`, 1000x1000 px)

Measured locally via `make report` (`scripts/generate_report.py`):

- **DEM Relief**: `-2895.75 m` to `-2690.30 m`; LOLA interpolated pixels: `91.72%`; slope percentiles (50/80/90/95th): `3.91 / 8.10 / 12.29 / 18.06 deg`.
- **Default Planned Traverse (`isru_prospector`)**: `739.61 m`, `2h 35m`, max path slope `11.96 deg` (under `15.0 deg` limit), min battery SoC `71.12%` (`1280.24 Wh` above 20% reserve), `52,616` A* nodes expanded (`497.1 ms`, `6,274 B`).

| Endpoint | Mean Latency | Payload Size | Format |
|---|---:|---:|---|
| `GET /api/v1/health` | `3.57 ms` | `779 B` | JSON |
| `GET /api/v1/scene/Faustini_F2_DSC` | `5.03 ms` | `1,541 B` | JSON |
| `GET /api/v1/ephemeris?site=Faustini_F2_DSC&days=30` | `5.16 ms` | `5,071 B` | JSON |
| `GET /api/v1/terrain/height?site=Faustini_F2_DSC&stride=2` | `38.56 ms` | `500,000 B` | `uint16` raw buffer |
| `GET /api/v1/terrain/layers?site=Faustini_F2_DSC&stride=2` | `62.07 ms` | `558,464 B` | RGBA PNG |
| `GET /api/v1/terrain/exposure?site=Faustini_F2_DSC&stride=2` | `86.70 ms` | `322 B` | Gray PNG |
| `GET /api/v1/ice/probability?site=Faustini_F2_DSC` | `30.25 ms` | `460,549 B` | GeoJSON |
| `GET /api/v1/hazards/landing-zones?site=Faustini_F2_DSC` | `1,186.36 ms` | `233,565 B` | GeoJSON |
| `POST /api/v1/plan` | `497.13 ms` | `6,274 B` | JSON + GeoJSON |

*(Deprecated `/api/*` aliases remain active for one release with `Deprecation: true` and `X-API-Warn` response headers.)*

---

## Quickstart

### 1. Fetch Real NASA LOLA & NAIF SPICE Data
```bash
python scripts/fetch_real_data.py --selftest
python scripts/fetch_real_data.py --all-default
```

### 2. Run Backend & Quality Checks
```bash
cd backend
uvicorn app.main:app --host 0.0.0.0 --port 8000
```
Run checks from repository root:
```bash
ruff check backend scripts
cd backend && mypy app && pytest tests -v --cov=app
python scripts/validate_illumination_mit.py
python scripts/generate_report.py
```

### 3. Run Frontend & Tests
```bash
cd frontend
npm ci
npm run test
npm run lint
npm run build
npm run dev
```

### 4. Docker Compose
```bash
docker compose up --build
```

---

## Architecture & Documentation

![Lunar Ice Engine v3.0 Architecture & Pipeline](docs/images/workflow.png)

- **Science, Equations & Constants**: [`docs/SCIENCE.md`](docs/SCIENCE.md)
- **ML Model Card & Limitations**: [`docs/MODEL_CARD.md`](docs/MODEL_CARD.md)
- **Dataset Manifest & Sources**: [`docs/DATA.md`](docs/DATA.md) and [`data/manifest.yaml`](data/manifest.yaml)
- **Before/After Audit Changelog**: [`CHANGELOG.md`](CHANGELOG.md)

---

## Open Questions

The following external products or hardware constants cannot be auto-fetched or independently verified from open metadata in this workspace and require external credentials, manual product selection, or hardware specification sheets:

1. **Chandrayaan-2 DFSAR Local Cubes**: Pre-geocoded 4-band L/S-band Stokes GeoTIFFs (`S0, S1, S2, S3`) for `Faustini_F2_DSC` are hosted behind ISSDC PRADAN registration (`https://pradan.issdc.gov.in/ch2/`) and require user credentials plus calibrated level-2 polarimetric geocoding (`backend/data/real/{site_id}/{site_id}_stokes_5m.tif`).
2. **PDS ODE Mini-RF, Diviner, & ShadowCam Local Crops**: Individual orbital stamp selection and map projection for Mini-RF `S1-S4`, Diviner rock abundance / $T_{\max}$, and ShadowCam optical PSR images require interactive PDS Orbital Data Explorer queries (`https://ode.rsl.wustl.edu/moon/`, `https://pds.shadowcam.im-ldi.com/`).
3. **Engineering Rover Parameters Marked `TODO(verify)`**: Publicly verifiable Chandrayaan-2 Pragyan parameters (`27 kg` mass, `0.01 m/s` speed, `50 W` solar array) are sourced in [`backend/app/data/rovers.yaml`](backend/app/data/rovers.yaml); detailed subsystem values (exact wheel radius, BLDC drivetrain efficiency, PSR heater draw, survival electronics minimum temperature, and `isru_prospector` reference chassis specs) remain tagged `TODO(verify)` and are surfaced as assumption notices in the UI.
4. **Secondary AOI Full Downloads**: High-resolution 10x10 km PGDA LOLA `5 m` windows for secondary sites (`Faustini`, `Shackleton`, `Shoemaker`, etc.) can be pulled on demand via `python scripts/fetch_real_data.py --site <SITE_ID>`; only `Faustini_F2_DSC` is pre-cached locally to keep workspace size bounded.
