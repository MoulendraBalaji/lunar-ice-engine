# Scientific Basis, Equations & Assumptions — Lunar Ice Engine

## 1. Lunar Coordinate Reference System (CRS)
All geospatial transformations read the raster's native lunar CRS directly rather than Earth CRSs (`pyproj.Transformer.from_crs(crs.geodetic_crs, crs)`).
- **Verified LOLA South Polar Stereographic (`ldem_87s_5mpp.tif`)**:
  - Projection: South Polar Stereographic (`+proj=stere +lat_0=-90 +lat_ts=-90 +lon_0=0 +x_0=0 +y_0=0 +R=1737400 +units=m +no_defs`)
  - Sphere Radius: $R_{\text{Moon}} = 1{,}737{,}400\text{ m}$ (`MOON_ME` DE421)
  - Analytic radial distance from pole at latitude $\phi$:
    $$r(\phi) = 2 R_{\text{Moon}} \tan\!\left(\frac{90^\circ + \phi}{2}\right)$$
    Check at $87.3^\circ\text{S}$ ($\text{colat} = 2.7^\circ$): $r = 81{,}888.2\text{ m}$.

## 2. Solar & Earth Ephemeris (NAIF SPICE DE440)
- **Kernels**: `naif0012.tls`, `pck00011.tpc`, `moon_pa_de440_200625.bpc`, `moon_de440_250416.tf`, `de440s.bsp`.
- For any UTC epoch $t$, `spice.spkpos("SUN", et, frame, "LT+S", "MOON")` yields the Sun vector in `MOON_ME_DE440_ME421` (`MOON_ME`), projected into the local East-North-Up (ENU) basis at site $(\phi, \lambda)$ to obtain $(\alpha_{\text{az}}, \beta_{\text{el}})$.
- **Analytic fallback** (when kernels are absent): retrograde synodic longitude drift ($-360^\circ / 29.5305882\text{ d} \approx -12.19^\circ/\text{d}$) and spherical-trigonometry elevation $\sin\beta = \sin\phi\sin\delta + \cos\phi\cos\delta\cos H$.

## 3. Topography, Multi-Scale Horizon & Disc-Averaged Illumination
- **Surface Normals (North-Up Raster)**:
  Row index increases South ($-\text{North}$), column index increases East.
  $$\hat{n} \propto \left(-\frac{\partial z}{\partial x_{\text{East}}},\; +\frac{\partial z}{\partial y_{\text{row}}},\; 1\right)$$
  A slope rising toward North gives $\partial z/\partial y_{\text{row}} < 0 \implies n_y < 0$.
- **Horizon Bank (Mazarico et al. 2011 multi-scale formulation)**:
  - Near-field 5 m/px sub-pixel ray-march out to $2\text{ km}$ at $2^\circ$ azimuth spacing (`uint8` quantised $[-10^\circ, +41^\circ]$ at $0.2^\circ$ step).
  - Far-field $240\text{ m/px}$ regional horizon (`LDEM_75S_240M.IMG`, $1.8\text{--}200\text{ km}$ spherical curvature) captures distant crater walls such as Faustini's $39\text{ km}$ rim; effective horizon $\theta_h = \max(\theta_{\text{near}}, \theta_{\text{far}})$ with polar stereographic meridian convergence $\alpha_{\text{grid}} = (\alpha_{\text{ENU}} + \lambda_{\text{site}}) \bmod 360^\circ$.
- **Finite Solar Disc ($R_\odot = 0.2666^\circ$)**:
  For normalised elevation margin $u = \operatorname{clip}((\beta - \theta_h)/R_\odot, -1, 1)$:
  $$f_{\text{disc}}(u) = \frac{1}{\pi}\left(\arccos(-u) + u\sqrt{1 - u^2}\right)$$
- **Physical Irradiance**:
  $$I_{\text{surf}} = S_0 \, f_{\text{disc}} \, \max(0, \hat{n} \cdot \hat{s}_{\text{ENU}}), \qquad S_0 = 1361\text{ W/m}^2$$

## 4. Terrain Hazards & Slope Uncertainty
- **Baselines**: $5\text{ m}$ pixel-scale slope and $20\text{ m}$ smoothed wheelbase-scale slope.
- **LOLA Uncertainty (Barker et al. 2021, PSS 203:105119)**:
  Vertical RMS $0.3\text{--}0.5\text{ m}$, slope RMS $\sigma_{\text{slope}} \in [1.5^\circ, 2.5^\circ]$ conditioned on `ldec` laser return counts (`counts == 0` interpolated pixels assigned $2.5^\circ$; directly measured pixels $1.5^\circ$).
  $$P(\theta_{\text{true}} > \theta_{\text{limit}}) = 1 - \Phi\!\left(\frac{\theta_{\text{limit}} - \theta_{5\text{m}}}{\sigma_{\text{slope}}}\right)$$

## 5. Radar Polarimetry & Subsurface Ice Mass Model
- **Stokes Invariants** (enforced per pixel; violators rejected):
  $$\text{CPR} = \frac{S_0 - S_3}{S_0 + S_3}, \qquad m = \text{DoP} = \frac{\sqrt{S_1^2 + S_2^2 + S_3^2}}{S_0} \in [0, 1]$$
  Because $|S_3| \le m S_0$, $\text{CPR} \le \frac{1 + m}{1 - m}$ identically. At $m < 0.13$, $\text{CPR} < 1.2989$ strictly.
- **Mass & Uncertainty (Monte Carlo P10/P50/P90)**:
  $$M = A \, h \, \rho_{\text{bulk}} \, \frac{w_{\text{ice}}}{100}$$
  where $\rho_{\text{bulk}} \sim \mathcal{N}(1500, 90)\text{ kg/m}^3$ (regolith bulk density, never $917\text{ kg/m}^3$), and $w_{\text{ice}}$ (wt%) is anchored to LCROSS Cabeus ($5.6 \pm 2.9\text{ wt\%}$, Colaprete et al. 2010). **Radar cannot uniquely determine subsurface ice mass**; all outputs are probabilistic candidate estimates.

## 6. Rover Energy & Thermal Model
- **16-Neighbour Numba A* + String-Pulling**: Hard segment-slope check $\arctan2(|\Delta z|, d_h) \le \theta_{\max}$ on every edge and smoothed chord.
- **Power Balance (Wh)**:
  $$P_{\text{mech}} = \frac{m g_{\text{Moon}}}{\eta_{\text{drive}}} \left(C_{rr}\cos\theta + \max(0, \sin\theta)\right) v, \qquad g_{\text{Moon}} = 1.622\text{ m/s}^2$$
  $$P_{\text{draw}} = P_{\text{idle}} + P_{\text{drive}} + P_{\text{mech}} + P_{\text{heater}}\mathbf{1}_{\text{PSR}}$$
  No SoC floor clamp is permitted: routes violating the battery reserve either insert sunlit recharge waits or return `feasible = false` with an explicit reason. Unverified engineering constants are tagged `TODO(verify)` in `backend/app/data/rovers.yaml`.
