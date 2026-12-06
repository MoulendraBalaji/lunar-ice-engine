# Data Provenance & Pipeline — Lunar Ice Engine

## 1. Real Planetary Datasets Wired In
All real datasets are tracked in `data/manifest.yaml` and fetched via `scripts/fetch_real_data.py` using GDAL `/vsicurl/` HTTP range requests (avoiding full multi-GB mosaic downloads) with SHA-256 verification and GDAL overviews.

| Dataset | Source | Resolution | Status |
|---|---|---|---|
| LRO LOLA 5 m/px South Polar DEM (`ldem_87s_5mpp.tif`) | NASA GSFC PGDA (`pgda.gsfc.nasa.gov/data/LOLA_5mpp/87S/`) | 5 m/px | Wired & fetched (`Faustini_F2_DSC`, ~91.65% interpolated) |
| LRO LOLA 5 m/px Data Counts (`ldec_87s_5mpp.tif`) | NASA GSFC PGDA | 5 m/px | Wired & fetched (drives `slope_sigma` uncertainty) |
| LRO LOLA 5 m/px Hillshade (`ldem_87s_5mpp_hillshade.tif`) | NASA GSFC PGDA | 5 m/px | Wired & fetched |
| LRO LOLA 5 m/px Slope (`ldsm_87s_5mpp.tif`) | NASA GSFC PGDA | 5 m/px | Wired & fetched |
| LRO LOLA 75S–90S Coarse DEM (`LDEM_75S_240M.IMG`) | NASA LOLA Team / MIT (`imbrium.mit.edu`) | 240 m/px | Wired for far-field regional horizon |
| LRO LOLA Polar Illumination (`AVGVISIB_85S_060M_201608.IMG`) | Mazarico et al. (2011) / MIT | 60 m/px | Wired & used for illumination RMSE validation |
| LROC WAC South Pole Mosaic (`PIA13523`) | NASA / GSFC / ASU (Wikimedia Commons) | ~100 m/px | Verified 6082x6082 JPEG (web-optimized 1200x1200 + JSON sidecar) |
| NAIF SPICE Kernels (`de440s.bsp`, `moon_pa_de440_200625.bpc`, `moon_de440_250416.tf`, `pck00011.tpc`, `naif0012.tls`) | NASA/JPL NAIF (`naif.jpl.nasa.gov`) | — | Wired & fetched |

## 2. Datasets Requiring Manual Download / Geocoding
The following products are documented in `data/manifest.yaml` and require external registration or PDS ODE orbit selection + geocoding before placing a 4-band float32 GeoTIFF at `backend/data/real/{site_id}/{site_id}_stokes_5m.tif`:
- **Chandrayaan-2 DFSAR** (L+S band hybrid/full-pol): ISSDC PRADAN registration (`https://pradan.issdc.gov.in/ch2/`).
- **LRO Mini-RF** (S-band hybrid-pol polar mosaics): PDS Geosciences / ODE (`https://ode.rsl.wustl.edu/moon/`).
- **LRO Diviner** (polar $T_{\max}$, $T_{\text{mean}}$, rock abundance): PDS Geosciences (`https://pds-geosciences.wustl.edu/missions/lro/diviner.htm`).
- **KPLO ShadowCam** (PSR optical imagery): ShadowCam PDS Archive (`https://pds.shadowcam.im-ldi.com/`).

## 3. Synthetic Fixture Policy
The old runtime procedural crater (`generate_mock_data.py`) has been deleted from runtime execution. A lightweight Moon-CRS test fixture remains strictly under `backend/tests/fixtures/synthetic_scene.py` and is explicitly tagged `data_provenance = "synthetic"`.
