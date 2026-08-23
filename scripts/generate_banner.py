"""Generate a graphic banner for the Lunar Ice Engine repository.

Emits:
  docs/images/banner.png - ultra-crisp 1920x440 dark-theme mission header banner

Run: .venv/Scripts/python.exe scripts/generate_banner.py
"""

from __future__ import annotations

import math
import random
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUT_PNG = ROOT / "docs" / "images" / "banner.png"

CANVAS_W, CANVAS_H = 1920, 440
SCALE = 2  # Supersample for high-DPI crispness
W, H = CANVAS_W * SCALE, CANVAS_H * SCALE

# Colors
BG_DARK = (7, 11, 22)
BG_LIGHT = (16, 26, 48)
CYAN_GLOW = (0, 229, 255)
CYAN_DIM = (0, 140, 180)
GOLD_GLOW = (255, 215, 64)
WHITE = (248, 250, 255)
MUTED = (148, 163, 184)
DIM = (71, 85, 105)
CARD_BG = (13, 20, 38)
CARD_BORDER = (35, 50, 80)


def _font(size: int, bold: bool = False):
    names = ["segoeuib.ttf" if bold else "segoeui.ttf", "arialbd.ttf" if bold else "arial.ttf"]
    for name in names:
        try:
            return ImageFont.truetype(f"C:\\Windows\\Fonts\\{name}", size * SCALE)
        except OSError:
            continue
    return ImageFont.load_default()


def render_banner():
    # 1. Base Gradient Canvas
    img = Image.new("RGB", (W, H), BG_DARK)
    draw = ImageDraw.Draw(img)

    # Vertical subtle radial/linear glow gradient
    grad = np.zeros((H, W, 3), dtype=np.float32)
    for y in range(H):
        t = y / float(H)
        # Center glow factor
        for x in range(W):
            cx = (x - W / 2.0) / (W / 2.0)
            radial = max(0.0, 1.0 - math.sqrt(cx * cx * 0.7 + (t - 0.45) * (t - 0.45) * 2.5))
            r = BG_DARK[0] * (1 - t) + BG_LIGHT[0] * t + radial * 18
            g = BG_DARK[1] * (1 - t) + BG_LIGHT[1] * t + radial * 35
            b = BG_DARK[2] * (1 - t) + BG_LIGHT[2] * t + radial * 65
            grad[y, x] = [min(r, 255), min(g, 255), min(b, 255)]

    img = Image.fromarray(grad.astype(np.uint8))
    draw = ImageDraw.Draw(img)

    # 2. Starfield & Cosmic Dust
    rng = random.Random(1337)
    for _ in range(400):
        sx = rng.randint(0, W)
        sy = rng.randint(0, H)
        rad = rng.choice([1, 1, 2, 2, 3]) * SCALE
        brightness = rng.randint(90, 240)
        draw.ellipse([sx, sy, sx + rad, sy + rad], fill=(brightness, brightness, min(255, brightness + 35)))

    # 3. Geometric Background Accents (Perspective Horizon Grid & Radar Arcs)
    horizon_y = int(H * 0.88)
    # Perspective grid lines
    for gx in range(-12, 13):
        x_top = int(W / 2.0 + gx * (W / 32.0) * 0.25)
        x_bot = int(W / 2.0 + gx * (W / 20.0) * 1.8)
        draw.line([(x_top, int(H * 0.45)), (x_bot, H)], fill=(25, 45, 80, 100), width=1 * SCALE)

    for h_line in range(5):
        hy = int(horizon_y + (h_line ** 1.6) * (H - horizon_y) / 8.0)
        draw.line([(0, hy), (W, hy)], fill=(30, 55, 95, 120), width=1 * SCALE)

    # Radar Range Concentric Arcs in Top Right
    arc_cx, arc_cy = int(W * 0.88), int(H * 0.25)
    for rad in [140, 240, 360, 480]:
        r_sc = rad * SCALE
        draw.ellipse(
            [arc_cx - r_sc, arc_cy - r_sc, arc_cx + r_sc, arc_cy + r_sc],
            outline=(20, 45, 75),
            width=1 * SCALE,
        )

    # 4. Top Micro-Tag
    f_tag = _font(11, bold=True)
    tag_text = "ISRO CHANDRAYAAN-2 DFSAR · NASA LOLA DEM · AUTONOMOUS EXPLORATION SUITE"
    t_bbox = f_tag.getbbox(tag_text)
    t_w = t_bbox[2] - t_bbox[0]
    draw.text(((W - t_w) // 2, int(42 * SCALE)), tag_text, font=f_tag, fill=CYAN_GLOW)

    # Small indicator diamond
    d_x = (W - t_w) // 2 - 24 * SCALE
    draw.polygon(
        [(d_x, int(47 * SCALE)), (d_x + 5 * SCALE, int(42 * SCALE)), (d_x + 10 * SCALE, int(47 * SCALE)), (d_x + 5 * SCALE, int(52 * SCALE))],
        fill=GOLD_GLOW,
    )
    d_x2 = (W + t_w) // 2 + 14 * SCALE
    draw.polygon(
        [(d_x2, int(47 * SCALE)), (d_x2 + 5 * SCALE, int(42 * SCALE)), (d_x2 + 10 * SCALE, int(47 * SCALE)), (d_x2 + 5 * SCALE, int(52 * SCALE))],
        fill=GOLD_GLOW,
    )

    # 5. Main Hero Title: LUNAR ICE ENGINE
    f_title = _font(54, bold=True)
    title_text = "LUNAR ICE ENGINE"
    title_bbox = f_title.getbbox(title_text)
    title_w = title_bbox[2] - title_bbox[0]
    title_x = (W - title_w) // 2
    title_y = int(82 * SCALE)

    # Glow shadow behind title
    for offset in range(6, 0, -1):
        draw.text(
            (title_x, title_y),
            title_text,
            font=f_title,
            fill=(0, 70, 110),
        )

    # Crisp Front Text
    draw.text((title_x, title_y), title_text, font=f_title, fill=WHITE)

    # 6. Subtitle Banner
    f_sub = _font(18, bold=False)
    sub_text = "Subsurface Ice Detection & 3D Solar-Aware Autonomous Rover Navigation"
    sub_bbox = f_sub.getbbox(sub_text)
    sub_w = sub_bbox[2] - sub_bbox[0]
    sub_x = (W - sub_w) // 2
    sub_y = int(168 * SCALE)
    draw.text((sub_x, sub_y), sub_text, font=f_sub, fill=CYAN_GLOW)

    # 7. Sector Telemetry Badge Bar (4 Rounded Cards)
    f_badge_t = _font(11, bold=True)
    f_badge_v = _font(13, bold=False)
    cards = [
        ("TARGET SECTOR", "Faustini Crater Floor (PSR)", CYAN_GLOW),
        ("LUNAR COORDINATES", "86.80° S, 139.30° E (EPSG:3031)", GOLD_GLOW),
        ("RADAR POLARIMETRY", "S-Band Hybrid Stokes [S0-S3]", WHITE),
        ("ROVER MOBILITY", "Slope < 10.0° · Horizon Shadow Raymarch", (0, 230, 118)),
    ]

    card_total_w = int(1640 * SCALE)
    gap = int(24 * SCALE)
    each_w = (card_total_w - gap * 3) // 4
    start_x = (W - card_total_w) // 2
    card_y = int(240 * SCALE)
    card_h = int(72 * SCALE)

    for i, (head, val, col) in enumerate(cards):
        cx = start_x + i * (each_w + gap)
        draw.rounded_rectangle(
            [cx, card_y, cx + each_w, card_y + card_h],
            radius=8 * SCALE,
            fill=CARD_BG,
            outline=CARD_BORDER,
            width=2 * SCALE,
        )
        draw.text((cx + int(16 * SCALE), card_y + int(12 * SCALE)), head, font=f_badge_t, fill=DIM)
        draw.text((cx + int(16 * SCALE), card_y + int(36 * SCALE)), val, font=f_badge_v, fill=col)

    # 8. Bottom Accent Line
    line_y = int(370 * SCALE)
    draw.line([(start_x, line_y), (start_x + card_total_w, line_y)], fill=(30, 48, 80), width=1 * SCALE)

    f_foot = _font(10, bold=False)
    foot_text = "HYBRID POLARIMETRIC INVERSION (CPR/DoP)  ·  3D WEIGHTED A* KINEMATICS  ·  WEBGL THREE.JS MISSION CONSOLE"
    foot_bbox = f_foot.getbbox(foot_text)
    foot_w = foot_bbox[2] - foot_bbox[0]
    draw.text(((W - foot_w) // 2, line_y + int(14 * SCALE)), foot_text, font=f_foot, fill=MUTED)

    # Downsample and save
    final_img = img.resize((CANVAS_W, CANVAS_H), Image.Resampling.LANCZOS)
    OUT_PNG.parent.mkdir(parents=True, exist_ok=True)
    final_img.save(OUT_PNG, optimize=True)
    print(f"Rendered graphic banner: {OUT_PNG}")


if __name__ == "__main__":
    render_banner()
