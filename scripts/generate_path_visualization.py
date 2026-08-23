"""Generate high-resolution scientific visualization of the Moon South Pole path.

Emits:
  docs/images/lunar_south_pole_path.png - publication-quality dark-theme map and telemetry charts

Run: .venv/Scripts/python.exe scripts/generate_path_visualization.py
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from app.core import hazards, ingest, pathfinder, polarimetry, solar_model
from app.utils.generate_mock_data import ensure_dataset

OUT_PNG = ROOT / "docs" / "images" / "lunar_south_pole_path.png"

# Color Palette (Dark Mission Theme)
BG_COLOR = (11, 18, 32)
CARD_BG = (19, 28, 51)
CARD_BORDER = (45, 60, 95)
TEXT_WHITE = (240, 246, 255)
TEXT_MUTED = (148, 163, 184)
TEXT_DIM = (100, 116, 139)
ACCENT_CYAN = (0, 229, 255)
ACCENT_GREEN = (0, 230, 118)
ACCENT_GOLD = (255, 215, 0)
ACCENT_AMBER = (255, 179, 0)
ACCENT_RED = (255, 82, 82)
PATH_COLOR = (255, 215, 64)


def _font(size: int, bold: bool = False):
    names = ["segoeuib.ttf" if bold else "segoeui.ttf", "arialbd.ttf" if bold else "arial.ttf"]
    for name in names:
        try:
            return ImageFont.truetype(f"C:\\Windows\\Fonts\\{name}", size)
        except OSError:
            continue
    return ImageFont.load_default()


def render_lunar_path_figure():
    ensure_dataset()
    rs = ingest.get_rasters()
    slope = hazards.compute_slope_degrees(rs.dem, rs.pixel_size_m)
    pol = polarimetry.analyse_polarimetry(rs.stokes, rs.transform, rs.pixel_size_m)
    s0, s1, s2, s3 = rs.stokes
    cpr = polarimetry.compute_cpr(s0, s3)
    dop = polarimetry.compute_dop(s0, s1, s2, s3)
    ice_mask = polarimetry.detect_ice_mask(cpr, dop, 1.0, 0.13, s0=s0)
    normals = solar_model.compute_normals(rs.dem, rs.pixel_size_m)
    exposure, lit = solar_model.illumination_grid(rs.dem, rs.pixel_size_m, normals=normals)
    zones, _, zstats = hazards.find_landing_zones(
        slope_deg=slope,
        ice_mask=ice_mask,
        transform=rs.transform,
        pixel_size_m=rs.pixel_size_m,
        illumination=exposure,
    )

    start_xy = (zones[0]["center"]["x"], zones[0]["center"]["y"])
    best_target = pol["targets"][0]
    tgt_xy = (best_target["center"]["x"], best_target["center"]["y"])

    plan_res = pathfinder.astar(rs.dem, slope, exposure, start_xy, tgt_xy, rs.transform)
    waypoints_data = pathfinder.build_waypoints(
        rs.dem, slope, exposure, normals, plan_res.indices, rs.transform, target_xy=tgt_xy
    )
    wps = waypoints_data["waypoints"]
    stats = waypoints_data["stats"]

    # Render image canvas (High resolution 1920x1080)
    CANVAS_W, CANVAS_H = 1920, 1080
    img = Image.new("RGB", (CANVAS_W, CANVAS_H), BG_COLOR)
    draw = ImageDraw.Draw(img)

    # Fonts
    f_header = _font(28, bold=True)
    f_sub = _font(14)
    f_title = _font(16, bold=True)
    f_body = _font(13)
    f_stat_num = _font(22, bold=True)
    f_stat_lbl = _font(11)
    f_mono = _font(12, bold=False)

    # Top Header
    draw.text((40, 24), "LUNAR SOUTH POLE - FAUSTINI CRATER PSR TRAVERSAL", font=f_header, fill=TEXT_WHITE)
    draw.text(
        (40, 62),
        "Optimal Solar-Aware A* Rover Navigation  |  Chandrayaan-2 DFSAR Hybrid-Pol + LOLA DEM Inversion  |  EPSG:3031 Polar Stereographic (86.80°S, 139.30°E)",
        font=f_sub,
        fill=ACCENT_CYAN,
    )

    # -------------------------------------------------------------------------
    # LEFT PANEL: 2D Cartographic Map (880 x 880)
    # -------------------------------------------------------------------------
    map_x, map_y, map_size = 40, 110, 890
    draw.rounded_rectangle(
        [map_x - 4, map_y - 4, map_x + map_size + 4, map_y + map_size + 4],
        radius=12,
        fill=CARD_BG,
        outline=CARD_BORDER,
        width=2,
    )

    # Generate composite texture: Hillshade + Ice Glow + Shadows + Hazards
    dem = rs.dem
    h, w = dem.shape
    # Hillshade computation
    azimuth = math.radians(310.0)
    elevation = math.radians(1.5)
    dx = np.gradient(dem, rs.pixel_size_m, axis=1)
    dy = np.gradient(dem, rs.pixel_size_m, axis=0)
    sl = np.arctan(np.sqrt(dx * dx + dy * dy))
    asp = np.arctan2(-dx, dy)
    hillshade = np.sin(elevation) * np.cos(sl) + np.cos(elevation) * np.sin(sl) * np.cos(azimuth - asp)
    hillshade = np.clip((hillshade + 1.0) / 2.0 * 255.0, 15, 255).astype(np.uint8)

    map_rgb = np.zeros((h, w, 3), dtype=np.uint8)
    for c in range(3):
        map_rgb[:, :, c] = (hillshade * 0.7 + 18).astype(np.uint8)

    # Blend shadows (low exposure)
    shadow_mask = exposure < 0.05
    map_rgb[shadow_mask] = (map_rgb[shadow_mask] * 0.35).astype(np.uint8)

    # Blend Ice deposit CPR mask (Cyan highlight)
    ice_indices = np.where(ice_mask)
    map_rgb[ice_indices[0], ice_indices[1], 0] = np.clip(map_rgb[ice_indices[0], ice_indices[1], 0] * 0.4, 0, 255)
    map_rgb[ice_indices[0], ice_indices[1], 1] = np.clip(map_rgb[ice_indices[0], ice_indices[1], 1] * 0.5 + 160, 0, 255)
    map_rgb[ice_indices[0], ice_indices[1], 2] = np.clip(map_rgb[ice_indices[0], ice_indices[1], 2] * 0.5 + 230, 0, 255)

    # Blend steep hazard slopes > 10 deg (Red tint)
    hazard_indices = np.where(slope >= 10.0)
    map_rgb[hazard_indices[0], hazard_indices[1], 0] = np.clip(map_rgb[hazard_indices[0], hazard_indices[1], 0] + 70, 0, 255)
    map_rgb[hazard_indices[0], hazard_indices[1], 1] = np.clip(map_rgb[hazard_indices[0], hazard_indices[1], 1] * 0.5, 0, 255)
    map_rgb[hazard_indices[0], hazard_indices[1], 2] = np.clip(map_rgb[hazard_indices[0], hazard_indices[1], 2] * 0.5, 0, 255)

    map_img = Image.fromarray(map_rgb).resize((map_size, map_size), Image.Resampling.BILINEAR)
    img.paste(map_img, (map_x, map_y))

    # Grid overlay on map
    d_map = ImageDraw.Draw(img)
    inv_scale = map_size / float(rs.pixel_size_m * w)
    for gx in range(0, 2600, 500):
        px = map_x + int(gx * inv_scale)
        d_map.line([(px, map_y), (px, map_y + map_size)], fill=(50, 70, 110, 80), width=1)
        d_map.text((px + 4, map_y + map_size - 22), f"{gx}m", font=f_mono, fill=TEXT_DIM)
    for gy in range(0, 2600, 500):
        py = map_y + map_size - int(gy * inv_scale)
        d_map.line([(map_x, py), (map_x + map_size, py)], fill=(50, 70, 110, 80), width=1)
        d_map.text((map_x + 6, py - 18), f"{gy}m", font=f_mono, fill=TEXT_DIM)

    # Draw Waypoint Traversal Path
    path_points = []
    for p in wps:
        px = map_x + int(p["x"] * inv_scale)
        py = map_y + map_size - int(p["y"] * inv_scale)
        path_points.append((px, py))

    # Path line with glow
    if len(path_points) > 1:
        # Glow
        d_map.line(path_points, fill=(255, 170, 0), width=5)
        # Core line
        d_map.line(path_points, fill=PATH_COLOR, width=3)

    # Waypoint ticks every 200 nodes
    for i in range(0, len(path_points), 200):
        pt = path_points[i]
        d_map.ellipse([pt[0] - 4, pt[1] - 4, pt[0] + 4, pt[1] + 4], fill=ACCENT_GOLD, outline=(0, 0, 0), width=1)

    # Start Point (Landing Zone) Marker
    start_pt = path_points[0]
    d_map.polygon(
        [
            (start_pt[0], start_pt[1] - 14),
            (start_pt[0] + 14, start_pt[1]),
            (start_pt[0], start_pt[1] + 14),
            (start_pt[0] - 14, start_pt[1]),
        ],
        fill=ACCENT_GREEN,
        outline=(0, 0, 0),
    )
    d_map.text((start_pt[0] + 18, start_pt[1] - 12), "LANDING ZONE (LZ-1)", font=f_title, fill=ACCENT_GREEN)
    d_map.text((start_pt[0] + 18, start_pt[1] + 6), f"X:{start_xy[0]:.1f}m, Y:{start_xy[1]:.1f}m", font=f_mono, fill=TEXT_WHITE)

    # Target Point (Subsurface Ice Core) Marker
    tgt_pt = path_points[-1]
    d_map.ellipse([tgt_pt[0] - 14, tgt_pt[1] - 14, tgt_pt[0] + 14, tgt_pt[1] + 14], outline=ACCENT_CYAN, width=3)
    d_map.ellipse([tgt_pt[0] - 5, tgt_pt[1] - 5, tgt_pt[0] + 5, tgt_pt[1] + 5], fill=ACCENT_CYAN)
    d_map.text((tgt_pt[0] - 190, tgt_pt[1] - 28), "TARGET: FAUSTINI PSR ICE", font=f_title, fill=ACCENT_CYAN)
    d_map.text((tgt_pt[0] - 190, tgt_pt[1] - 10), f"CPR:{best_target['mean_cpr']:.2f} | Thick:{best_target['thickness_m']:.1f}m", font=f_mono, fill=TEXT_WHITE)

    # North and Sun Illumination Compass on Map
    d_map.text((map_x + 20, map_y + 20), "▲ N (EPSG:3031)", font=f_title, fill=TEXT_WHITE)
    d_map.text((map_x + 20, map_y + 42), "☀ Sun Bearing: 310° / 1.5° Elev", font=f_body, fill=ACCENT_AMBER)

    # Map Legend Bar
    leg_x, leg_y = map_x + 20, map_y + map_size - 50
    draw.rounded_rectangle([leg_x, leg_y, leg_x + 580, leg_y + 36], radius=6, fill=(15, 23, 42, 220), outline=CARD_BORDER)
    # Legend items
    items = [
        ("Landing Zone", ACCENT_GREEN),
        ("A* Optimal Path", PATH_COLOR),
        ("DFSAR Ice Deposit", ACCENT_CYAN),
        ("Slope Hazard >10°", ACCENT_RED),
        ("PSR Shadow", (80, 90, 110)),
    ]
    cur_lx = leg_x + 12
    for label, col in items:
        draw.rectangle([cur_lx, leg_y + 12, cur_lx + 14, leg_y + 24], fill=col)
        draw.text((cur_lx + 18, leg_y + 10), label, font=f_stat_lbl, fill=TEXT_WHITE)
        cur_lx += len(label) * 7 + 38

    # -------------------------------------------------------------------------
    # RIGHT PANEL: Elevation, Slope, Battery & Mission Telemetry
    # -------------------------------------------------------------------------
    right_x = map_x + map_size + 30
    right_w = CANVAS_W - right_x - 40

    # 1. Key Mission Metrics Cards (4 columns)
    card_w = (right_w - 30) // 4
    metrics = [
        ("TOTAL DISTANCE", f"{stats['length_m'] / 1000.0:.2f} km", "Optimal 3D Traversal", ACCENT_GOLD),
        ("EST. DURATION", f"{stats['duration_label']}", f"@ {stats['avg_speed_ms']:.2f} m/s pacing", ACCENT_CYAN),
        ("MAX TERRAIN SLOPE", f"{stats['max_slope_on_path_deg']:.1f}°", "Safety Limit < 10.0°", ACCENT_GREEN),
        ("EST. ICE MASS", f"{best_target['mass_kg'] / 1e6:.1f} M kg", f"Vol: {best_target['volume_m3']/1e3:.1f}k m³", ACCENT_CYAN),
    ]

    for idx, (title, val, sub, col) in enumerate(metrics):
        cx = right_x + idx * (card_w + 10)
        draw.rounded_rectangle([cx, map_y, cx + card_w, map_y + 88], radius=8, fill=CARD_BG, outline=CARD_BORDER, width=1)
        draw.text((cx + 12, map_y + 10), title, font=f_stat_lbl, fill=TEXT_MUTED)
        draw.text((cx + 12, map_y + 28), val, font=f_stat_num, fill=col)
        draw.text((cx + 12, map_y + 62), sub, font=f_stat_lbl, fill=TEXT_DIM)

    # 2. Elevation & Slope Cross-Section Chart
    chart1_y = map_y + 110
    chart1_h = 360
    draw.rounded_rectangle([right_x, chart1_y, right_x + right_w, chart1_y + chart1_h], radius=10, fill=CARD_BG, outline=CARD_BORDER, width=1)
    draw.text((right_x + 20, chart1_y + 16), "TRAVERSAL PROFILE: ELEVATION & TERRAIN SLOPE", font=f_title, fill=TEXT_WHITE)
    draw.text((right_x + 20, chart1_y + 40), "Descent from illuminated crater rim into permanently shadowed floor", font=f_body, fill=TEXT_MUTED)

    # Plot Elevation profile
    plot_x = right_x + 60
    plot_y = chart1_y + 80
    plot_w = right_w - 90
    plot_h = 240

    draw.rectangle([plot_x, plot_y, plot_x + plot_w, plot_y + plot_h], fill=(15, 23, 42), outline=CARD_BORDER)

    elevations = [p["elevation"] for p in wps]
    slopes = [p["slope"] for p in wps]
    dists = [p["distance_from_start"] for p in wps]
    min_elev, max_elev = min(elevations), max(elevations)
    max_d = dists[-1] if dists else 1.0

    # Grid lines
    for i in range(5):
        gy = plot_y + int(i * (plot_h / 4.0))
        e_val = max_elev - i * (max_elev - min_elev) / 4.0
        draw.line([(plot_x, gy), (plot_x + plot_w, gy)], fill=(30, 45, 75), width=1)
        draw.text((right_x + 10, gy - 7), f"{e_val:.0f}m", font=f_mono, fill=TEXT_DIM)

    for i in range(5):
        gx = plot_x + int(i * (plot_w / 4.0))
        d_val = i * (max_d / 1000.0) / 4.0
        draw.line([(gx, plot_y), (gx, plot_y + plot_h)], fill=(30, 45, 75), width=1)
        draw.text((gx - 16, plot_y + plot_h + 8), f"{d_val:.1f}km", font=f_mono, fill=TEXT_DIM)

    # Elevation line & fill
    elev_pts = []
    step = max(1, len(wps) // plot_w)
    for i in range(0, len(wps), step):
        p = wps[i]
        px = plot_x + int((p["distance_from_start"] / max_d) * plot_w)
        py = plot_y + plot_h - int(((p["elevation"] - min_elev) / max(max_elev - min_elev, 1e-4)) * plot_h)
        elev_pts.append((px, py))

    if elev_pts:
        # Fill polygon
        poly = [(plot_x, plot_y + plot_h)] + elev_pts + [(plot_x + plot_w, plot_y + plot_h)]
        draw.polygon(poly, fill=(20, 40, 75))
        draw.line(elev_pts, fill=ACCENT_CYAN, width=3)

    # Slope overlay line
    slope_pts = []
    for i in range(0, len(wps), step):
        p = wps[i]
        px = plot_x + int((p["distance_from_start"] / max_d) * plot_w)
        py = plot_y + plot_h - int((p["slope"] / 15.0) * plot_h)
        slope_pts.append((px, py))
    if slope_pts:
        draw.line(slope_pts, fill=ACCENT_AMBER, width=2)

    # Mobility Limit Line (10 deg)
    limit_y = plot_y + plot_h - int((10.0 / 15.0) * plot_h)
    draw.line([(plot_x, limit_y), (plot_x + plot_w, limit_y)], fill=ACCENT_RED, width=1)
    draw.text((plot_x + plot_w - 180, limit_y - 16), "ROVER SLOPE LIMIT (10°)", font=f_stat_lbl, fill=ACCENT_RED)

    # Legend for chart 1
    draw.rectangle([plot_x + 10, plot_y + 10, plot_x + 24, plot_y + 20], fill=ACCENT_CYAN)
    draw.text((plot_x + 30, plot_y + 8), "Elevation (m)", font=f_stat_lbl, fill=TEXT_WHITE)
    draw.rectangle([plot_x + 130, plot_y + 10, plot_x + 144, plot_y + 20], fill=ACCENT_AMBER)
    draw.text((plot_x + 150, plot_y + 8), "Slope Angle (deg)", font=f_stat_lbl, fill=TEXT_WHITE)

    # 3. Solar Illumination & Battery State-of-Charge Chart
    chart2_y = chart1_y + chart1_h + 20
    chart2_h = 360
    draw.rounded_rectangle([right_x, chart2_y, right_x + right_w, chart2_y + chart2_h], radius=10, fill=CARD_BG, outline=CARD_BORDER, width=1)
    draw.text((right_x + 20, chart2_y + 16), "SOLAR ILLUMINATION & BATTERY STATE OF CHARGE (SoC)", font=f_title, fill=TEXT_WHITE)
    draw.text((right_x + 20, chart2_y + 40), "Solar grazing exposure vs. RTG/battery power balance along path", font=f_body, fill=TEXT_MUTED)

    plot2_y = chart2_y + 80
    draw.rectangle([plot_x, plot2_y, plot_x + plot_w, plot2_y + plot_h], fill=(15, 23, 42), outline=CARD_BORDER)

    # Grid lines
    for i in range(5):
        gy = plot2_y + int(i * (plot_h / 4.0))
        soc_val = 100 - i * 25
        draw.line([(plot_x, gy), (plot_x + plot_w, gy)], fill=(30, 45, 75), width=1)
        draw.text((right_x + 15, gy - 7), f"{soc_val}%", font=f_mono, fill=TEXT_DIM)

    for i in range(5):
        gx = plot_x + int(i * (plot_w / 4.0))
        d_val = i * (max_d / 1000.0) / 4.0
        draw.line([(gx, plot2_y), (gx, plot2_y + plot_h)], fill=(30, 45, 75), width=1)
        draw.text((gx - 16, plot2_y + plot_h + 8), f"{d_val:.1f}km", font=f_mono, fill=TEXT_DIM)

    # Battery SoC Curve
    soc_pts = []
    expo_pts = []
    for i in range(0, len(wps), step):
        p = wps[i]
        px = plot_x + int((p["distance_from_start"] / max_d) * plot_w)
        py_soc = plot2_y + plot_h - int((p["battery_soc"] / 100.0) * plot_h)
        py_expo = plot2_y + plot_h - int((p["sun_exposure"]) * plot_h)
        soc_pts.append((px, py_soc))
        expo_pts.append((px, py_expo))

    if expo_pts:
        draw.line(expo_pts, fill=ACCENT_AMBER, width=2)
    if soc_pts:
        draw.line(soc_pts, fill=ACCENT_GREEN, width=3)

    # Legend for chart 2
    draw.rectangle([plot_x + 10, plot2_y + 10, plot_x + 24, plot2_y + 20], fill=ACCENT_GREEN)
    draw.text((plot_x + 30, plot2_y + 8), "Battery SoC (%)", font=f_stat_lbl, fill=TEXT_WHITE)
    draw.rectangle([plot_x + 140, plot2_y + 10, plot_x + 154, plot2_y + 20], fill=ACCENT_AMBER)
    draw.text((plot_x + 160, plot2_y + 8), "Sun Exposure Factor (0-1)", font=f_stat_lbl, fill=TEXT_WHITE)

    # Footer note
    draw.text((map_x, CANVAS_H - 35), "ISRO Chandrayaan-2 DFSAR/OHRC + NASA LOLA Lunar South Pole Dataset  |  Vidura Conscience Engine", font=f_mono, fill=TEXT_DIM)

    OUT_PNG.parent.mkdir(parents=True, exist_ok=True)
    img.save(OUT_PNG, optimize=True)
    print(f"Generated lunar path figure: {OUT_PNG}")


if __name__ == "__main__":
    render_lunar_path_figure()
