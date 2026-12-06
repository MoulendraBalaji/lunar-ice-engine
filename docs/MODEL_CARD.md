# Model Card — Lunar Ice Engine Polarimetric & Cold-Trap Classifier (`v1`)

## Model Overview
- **Architecture**: `HistGradientBoostingClassifier` with 5-fold site-grouped (`GroupKFold`) out-of-fold `IsotonicRegression` probability calibration (`P(radar_detectable)`), paired with split-conformal quantile `HistGradientBoostingRegressor` heads (`P10`, `P50`, `P90`) for `ice_wt_pct`, `ice_thickness_m`, and `ice_top_depth_m`.
- **Two Runtime Modes**:
  1. `calibrated_ml_s_band_context`: Active when a geocoded local DFSAR/Mini-RF Stokes GeoTIFF is provided alongside LOLA/SPICE context.
  2. `lola_spice_cold_trap_prior_no_sar`: Active when only measured LOLA 5 m DEM + SPICE illumination are present locally (no local SAR cube). Outputs topographic cold-trap persistence priors and LCROSS-anchored wt% uncertainty bands; explicitly flagged `has_sar = false`.

## Training Data & Known Limitations
- **Training set**: `lunar_ice_master_training_v1.csv` (35,900 rows across 10 south-polar sites, site-held-out splits: `train` 26,400 rows / 8 sites, `val` Shackleton 3,500 rows, `test` Faustini 6,000 rows).
- **CRITICAL LIMITATION**: The master CSV is a **physics-constrained synthetic** dataset (`DATA_CARD.md`). There is **no ground-truth subsurface ice map** of the Moon. Site-held-out metrics below verify pipeline calibration, feature ablations, and hard-negative rejection — **real lunar accuracy will be substantially lower**.
- **Weak labels for real-data evaluation**: LCROSS Cabeus ($5.6 \pm 2.9\text{ wt\%}$), LEND epithermal neutron hydrogen maps, and published DFSAR candidate craters (e.g., Faustini F2 at $87.39^\circ\text{S}, 82.31^\circ\text{E}$).

## Site-Held-Out Benchmarks (`test_Faustini`, Synthetic Master Set)
*(Exact measured values from `backend/data/models/model_metrics.json`)*

| Model / Variant | AUROC | AUPRC | F1 @ 0.5 | Brier | ECE | Hard-Neg FPR @ 0.5 |
|---|---:|---:|---:|---:|---:|---:|
| Legacy rule (`CPR>1 & DoP<0.13`) | — | — | 0.2018 | — | — | 1.0000 |
| `radar_only` (S+L Stokes) | 0.9761 | 0.9235 | 0.8457 | 0.04425 | 0.04235 | 0.0814 |
| `s_band_context` (S-band + LOLA/Diviner) | 0.9892 | 0.9563 | 0.8674 | 0.03080 | 0.01072 | 0.0504 |
| `full_ls_context` (S+L + Context) | 0.9973 | 0.9900 | 0.9536 | 0.01312 | 0.00654 | 0.0271 |
| `topo_prior_only` (No SAR prior) | 0.8693 | 0.4673 | 0.0000 | 0.10284 | 0.01305 | 0.0000 |

*(Populated directly from `backend/data/models/model_metrics.json` by `make report`.)*

## Intended Use & Ethical / Scientific Guardrails
- Suitable for **mission-planning prioritisation and candidate target ranking**, never as confirmation of recoverable water-ice reserves.
- UI and API always display `P10–P50–P90` intervals, `data_provenance`, and explicit candidate wording (`"candidate_ice_bearing_regolith"`).
