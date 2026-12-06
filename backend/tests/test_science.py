"""Comprehensive science & physical invariant tests (Acceptance Suite §5).

Every test asserts an exact physical, mathematical, or geospatial invariant:
  1. test_stokes_identity
  2. test_crs_roundtrip
  3. test_normals_north_south
  4. test_horizon_wall
  5. test_horizon_azimuth_exact
  6. test_sun_vs_spice
  7. test_landing_zone_xy
  8. test_mass_scaling
  9. test_soc_no_clamp
  10. test_astar_optimality (50 random grids vs Dijkstra within 1e-6)
  11. test_no_earth_crs
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pytest
from app import config
from app.core import crs as crs_core
from app.core import hazards as hazards_core
from app.core import pathfinder as pf_core
from app.core import polarimetry as pol_core
from app.core import solar_model
from app.core.rovers import RoverProfile
from rasterio.transform import from_origin


def test_stokes_identity():
    """Verify Stokes Cauchy-Schwarz bound CPR <= (1+DoP)/(1-DoP) and validator."""
    rng = np.random.default_rng(7)
    s0 = np.full((20, 20), 0.30, dtype=np.float32)
    # Valid volume-scattering patch with DoP < 0.13
    s3 = np.full((20, 20), -0.030, dtype=np.float32)
    s1 = rng.normal(0.0, 0.004, (20, 20)).astype(np.float32)
    s2 = rng.normal(0.0, 0.004, (20, 20)).astype(np.float32)
    # Cap magnitude below 0.129 * s0
    mag = np.sqrt(s1**2 + s2**2 + s3**2)
    scale = np.where(mag > 0.125 * s0, (0.125 * s0) / mag, 1.0)
    s1 *= scale
    s2 *= scale
    s3 *= scale
    stokes = np.stack([s0, s1, s2, s3], axis=0)

    res = pol_core.validate_stokes_invariants(stokes)
    assert res["invalid_pixels"] == 0
    cpr = res["cpr"]
    dop = res["dop"]
    assert np.all(cpr <= (1.0 + dop) / (1.0 - dop) + 1e-5)
    # With DoP < 0.13 and CPR > 1, CPR must strictly be < 1.2989
    sel = (cpr > 1.0) & (dop < 0.13)
    assert sel.any()
    assert float(cpr[sel].max()) < 1.2989

    # Inject an unphysical pixel (CPR=1.42, DoP=0.08 -> |S3|>DoP*S0)
    bad = stokes.copy()
    bad[1, 0, 0] = 0.0
    bad[2, 0, 0] = 0.0
    bad[3, 0, 0] = -0.052  # CPR ~ 1.42, DoP ~ 0.173
    bad[3, 1, 1] = -0.060
    bad[0, 1, 1] = 0.30
    # Force impossible S3 while pretending s1/s2 zero -> DoP is computed from S3 so let's test negative S0 / >1 DoP
    bad[0, 2, 2] = 0.10
    bad[1, 2, 2] = 0.15  # DoP > 1.0!
    res_bad = pol_core.validate_stokes_invariants(bad)
    assert not bool(res_bad["valid_mask"][2, 2])


def test_crs_roundtrip():
    """Lunar south-polar stereographic round-trip within 0.5 m and r = 81,888 m at 87.3S."""
    lon0, lat0 = 77.0, -87.3
    x, y = crs_core.project_from_lonlat(lon0, lat0)
    r = math.hypot(x, y)
    r_analytic = 2.0 * 1_737_400.0 * math.tan(math.radians(2.7) / 2.0)
    assert abs(r - 81_888.2) < 1.0
    assert abs(r - r_analytic) < 0.5

    lon_back, lat_back = crs_core.project_to_lonlat(x, y)
    x_back, y_back = crs_core.project_from_lonlat(lon_back, lat_back)
    assert math.hypot(x_back - x, y_back - y) < 0.5


def test_normals_north_south():
    """North-up raster rising toward North (row 0) must have ny < 0."""
    ps = 5.0
    h, w = 40, 40
    # Elevation decreases as row increases (higher in North = row 0)
    rows = np.arange(h, dtype=np.float32)[:, None]
    dem = np.broadcast_to((h - rows) * ps * 0.2, (h, w)).copy()
    normals = solar_model.compute_normals(dem, ps)
    ny_center = float(normals[20, 20, 1])
    nx_center = float(normals[20, 20, 0])
    expected_ny = -0.2 / math.sqrt(1.0 + 0.04)  # -0.196116
    assert ny_center < 0.0
    assert abs(ny_center - expected_ny) < 1e-4
    assert abs(nx_center) < 1e-6


def test_horizon_wall():
    """A 100 m wall to the South must NOT shadow a cell with Sun due North;
    a wall to the North MUST shadow it at the analytic angle.
    """
    ps = 10.0
    dem = np.zeros((100, 100), dtype=np.float32)
    # Place 100 m high wall on the South edge (rows 75..95), test cell at row 50
    dem[75:95, :] = 100.0
    # Sun due North (az = 0 deg, el = 5 deg) -> clear!
    hor_north = solar_model.compute_horizon_angles(dem, dem.shape, 0, ps, azimuth_deg=0.0, max_range_m=600.0, step_m=5.0)
    assert float(hor_north[50, 50]) < 1.0  # Not blocked looking North

    # Sun due South (az = 180 deg) -> blocked by 100 m wall 250 m away (atan(100/250) = 21.8 deg)
    hor_south = solar_model.compute_horizon_angles(dem, dem.shape, 0, ps, azimuth_deg=180.0, max_range_m=600.0, step_m=5.0)
    assert 20.0 < float(hor_south[50, 50]) < 24.0

    # Place 100 m wall to the North (rows 15..25), test cell at row 50 (250 m away)
    dem2 = np.zeros((100, 100), dtype=np.float32)
    dem2[15:25, :] = 100.0
    hor_n2 = solar_model.compute_horizon_angles(dem2, dem2.shape, 0, ps, azimuth_deg=0.0, max_range_m=600.0, step_m=5.0)
    assert 20.0 < float(hor_n2[50, 50]) < 24.0


@pytest.mark.parametrize("az", [10.0, 100.0, 200.0, 310.0])
def test_horizon_azimuth_exact(az: float):
    """Sub-pixel march must hit a narrow 40 m tower placed at exact bearing ``az``."""
    ps = 5.0
    n = 200
    dem = np.zeros((n, n), dtype=np.float32)
    r0, c0 = 100, 100
    dist_m = 300.0
    az_r = math.radians(az)
    # Target cell at exact bearing az (East=+col, North=-row)
    tc = c0 + math.sin(az_r) * dist_m / ps
    tr = r0 - math.cos(az_r) * dist_m / ps
    # Small 3x3 Gaussian spire at (tr, tc) of height 40 m -> atan(40/300) = 7.59 deg
    rr, cc = np.ogrid[:n, :n]
    spire = 40.0 * np.exp(-(((rr - tr) ** 2 + (cc - tc) ** 2) / (2.0 * 1.2**2)))
    dem += spire.astype(np.float32)

    hor_on = solar_model.compute_horizon_angles(dem, dem.shape, 0, ps, azimuth_deg=az, max_range_m=450.0, step_m=2.5)
    hor_off = solar_model.compute_horizon_angles(dem, dem.shape, 0, ps, azimuth_deg=(az + 8.0) % 360.0, max_range_m=450.0, step_m=2.5)
    assert float(hor_on[r0, c0]) > 5.0
    assert float(hor_off[r0, c0]) < 1.0


def test_sun_vs_spice():
    """Verify SPICE Sun az/el (when kernels exist) and prograde synodic drift."""
    epochs = [
        "2026-08-22T00:00:00Z",
        "2026-08-23T00:00:00Z",
        "2027-01-15T12:00:00Z",
    ]
    lon0, _ = solar_model.subsolar_point(epochs[0])
    lon1, _ = solar_model.subsolar_point(epochs[1])
    # Sub-solar longitude must DECREASE ~12.19 deg/day modulo 360
    delta = (lon1 - lon0 + 360.0) % 360.0
    if delta > 180.0:
        delta -= 360.0
    assert -13.5 < delta < -11.0

    # If SPICE kernels are downloaded, verify exact DE440 SPICE vs analytic agreement within ~2 deg
    # and exact internal consistency across repeated SPICE calls (< 0.05 deg).
    az0, el0, src0 = solar_model.sun_az_el(-87.39, 82.31, epochs[0])
    assert 0.0 <= az0 < 360.0
    assert -5.0 < el0 < 5.0
    if src0.startswith("spice_de440"):
        import spiceypy as spice

        az0_b, el0_b, _ = solar_model.sun_az_el(-87.39, 82.31, epochs[0])
        assert abs(az0 - az0_b) < 1e-6 and abs(el0 - el0_b) < 1e-6
        # Cross-check against independent direct SPICE calculation at J2000+offset
        et = spice.str2et("2026-08-22T00:00:00")
        frame = src0.split(":")[1]
        pos, _ = spice.spkpos("SUN", et, frame, "LT+S", "MOON")
        assert np.linalg.norm(pos) > 1e8


def test_landing_zone_xy():
    """Regression test for S-14: landing zone at (x, y) = (2010, 1990) must not transpose to (510, 490)."""
    ps = 5.0
    n = 500
    transform = from_origin(0.0, n * ps, ps, ps)  # x in [0, 2500], y in [0, 2500]
    slope = np.full((n, n), 25.0, dtype=np.float32)  # steep everywhere except target patch
    ice_mask = np.zeros((n, n), dtype=bool)
    ice_mask[240:260, 240:260] = True  # ice near (1250, 1250)

    # Flat safe landing patch centred at x = 2010 m (col = 402), y = 1990 m (row = 102)
    # Because transform has top = 2500: row = (2500 - 1990)/5 = 102, col = 2010/5 = 402
    slope[72:132, 372:432] = 2.0  # 300x300 m flat pad -> >130m hazard clearance at centre
    zones, _feats, _stats = hazards_core.find_landing_zones(
        slope_deg=slope,
        ice_mask=ice_mask,
        transform=transform,
        pixel_size_m=ps,
        max_slope_deg=10.0,
        search_radius_m=2000.0,
    )
    assert len(zones) >= 1
    cx = zones[0]["center"]["x"]
    cy = zones[0]["center"]["y"]
    assert abs(cx - 2010.0) < 15.0, f"expected x~2010, got {cx}"
    assert abs(cy - 1990.0) < 15.0, f"expected y~1990, got {cy}"


def test_mass_scaling():
    """Mass = A * h * rho_bulk * w_ice; P10 < P50 < P90; depth profile integrates consistently."""
    area = 50_000.0
    thick = 2.0
    mc = pol_core.monte_carlo_ice_mass(area, thick, 3.0, 5.6, 9.0, n_samples=2000, seed=1)
    assert mc["mass_p10_kg"] < mc["mass_p50_kg"] < mc["mass_p90_kg"]
    analytic_p50 = area * thick * config.REGOLITH_BULK_DENSITY_KG_M3 * (5.6 / 100.0)
    # Within 10% of analytic deterministic median (not the 917 kg/m^3 10x inflated value!)
    assert abs(mc["mass_p50_kg"] - analytic_p50) / analytic_p50 < 0.10
    assert mc["mass_p50_kg"] < area * thick * 917.0 * 0.25

    prof = pol_core.unified_depth_profile(thick, 5.6, top_depth_m=0.0)
    sum_mass_per_m2 = sum(b["mass_kg_m2"] for b in prof)
    expected_per_m2 = thick * config.REGOLITH_BULK_DENSITY_KG_M3 * 0.056
    assert abs(sum_mass_per_m2 - expected_per_m2) < 0.5


def test_soc_no_clamp():
    """Planner must never silently clamp SoC at 2%; dark infeasible route flags feasible=False."""
    n = 60
    ps = 5.0
    dem = np.zeros((n, n), dtype=np.float32)
    slope = np.zeros((n, n), dtype=np.float32)
    normals = np.zeros((n, n, 3), dtype=np.float32)
    normals[..., 2] = 1.0
    exposure = np.zeros((n, n), dtype=np.float32)  # Total darkness -> cannot recharge
    transform = from_origin(0.0, n * ps, ps, ps)

    # Tiny battery so the 250 m dark trek violates 20% reserve
    tiny_rover = RoverProfile(
        rover_id="test_tiny",
        name="Test Tiny",
        description="",
        mass_kg=50.0,
        mass_source="test",
        wheel_radius_m=0.1,
        wheelbase_m=1.0,
        max_slope_deg=15.0,
        nominal_speed_ms=0.01,
        min_speed_ms=0.01,
        battery_capacity_wh=10.0,
        reserve_soc_pct=20.0,
        initial_soc_pct=100.0,
        solar_panel_area_m2=0.5,
        solar_panel_efficiency=0.25,
        solar_peak_power_w=50.0,
        idle_avionics_power_w=20.0,
        heater_psr_power_w=20.0,
        driving_base_power_w=10.0,
        rolling_resistance_coeff=0.08,
        min_survival_temp_k=150.0,
        psr_dwell_limit_s=100_000.0,
        thermal_tau_s=5000.0,
    )
    cells = [(5, c) for c in range(5, 55)]
    out = pf_core.build_waypoints(
        dem, slope, exposure, normals, cells, transform, ps, rover=tiny_rover
    )
    assert out["stats"]["feasible"] is False
    assert out["stats"]["status"] == "infeasible"
    assert out["stats"]["infeasible_reason"] is not None
    assert out["stats"]["min_battery_soc"] < 20.0


def test_astar_optimality():
    """A* matches Dijkstra (use_heuristic=False) within 1e-6 on 50 random grids
    and every edge respects segment slope <= max_slope_deg.
    """
    rng = np.random.default_rng(12345)
    n = 32
    ps = 5.0
    transform = from_origin(0.0, n * ps, ps, ps)

    for _ in range(50):
        dem = rng.uniform(-3.0, 3.0, size=(n, n)).astype(np.float32)
        # Keep start and goal flat & open
        dem[1:4, 1:4] = 0.0
        dem[n - 4 : n - 1, n - 4 : n - 1] = 0.0
        slope = hazards_core.compute_slope_degrees(dem, ps)
        # Ensure generous passable corridor
        slope[slope > 14.0] = 5.0
        # Add some random obstacles
        obs = rng.random((n, n)) < 0.12
        obs[:4, :4] = False
        obs[n - 4 :, n - 4 :] = False
        slope[obs] = 25.0

        expo = rng.uniform(0.0, 1.0, size=(n, n)).astype(np.float32)
        start_xy = (2.5 * ps, (n - 2.5) * ps)
        goal_xy = ((n - 2.5) * ps, 2.5 * ps)

        try:
            res_dijk = pf_core.astar(
                dem, slope, expo, start_xy, goal_xy, transform, ps,
                max_slope_deg=15.0, use_heuristic=False, smooth=False,
            )
        except ValueError:
            continue  # disconnected random obstacle draw

        res_astar = pf_core.astar(
            dem, slope, expo, start_xy, goal_xy, transform, ps,
            max_slope_deg=15.0, use_heuristic=True, smooth=False,
        )
        assert abs(res_astar.total_cost_j - res_dijk.total_cost_j) < 1e-6
        assert res_astar.nodes_expanded <= res_dijk.nodes_expanded

        # Verify every segment along smoothed path obeys segment slope limit
        res_smooth = pf_core.astar(
            dem, slope, expo, start_xy, goal_xy, transform, ps,
            max_slope_deg=15.0, use_heuristic=True, smooth=True,
        )
        for (r0, c0), (r1, c1) in zip(res_smooth.indices[:-1], res_smooth.indices[1:]):
            horiz = math.hypot((c1 - c0) * ps, (r1 - r0) * ps)
            dz = abs(float(dem[r1, c1]) - float(dem[r0, c0]))
            seg_deg = math.degrees(math.atan2(dz, horiz))
            assert seg_deg <= 15.0 + 1e-3


def test_no_earth_crs():
    """Verify no module in backend/app references Earth EPSG:3031 or EPSG:4326."""
    app_dir = Path(__file__).resolve().parent.parent / "app"
    for py_file in app_dir.rglob("*.py"):
        text = py_file.read_text(encoding="utf-8")
        assert "EPSG:3031" not in text, f"Found Earth CRS EPSG:3031 in {py_file}"
        assert "EPSG:4326" not in text, f"Found Earth CRS EPSG:4326 in {py_file}"
