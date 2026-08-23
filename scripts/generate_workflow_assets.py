"""Generate the Vidura Conscience system-workflow assets.

Emits, from ONE shared layout definition:
  1. docs/workflow.drawio            - editable diagrams.net (draw.io) diagram
  2. docs/images/workflow.png        - rendered dark-theme figure for the README

Run:  .venv/Scripts/python.exe scripts/generate_workflow_assets.py
"""

from __future__ import annotations

import random
import xml.sax.saxutils as sax
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUT_DRAWIO = ROOT / "docs" / "workflow.drawio"
OUT_PNG = ROOT / "docs" / "images" / "workflow.png"

CANVAS_W, CANVAS_H = 1280, 1120

# --------------------------------------------------------------------------- #
# Shared layout definition                                                     #
# --------------------------------------------------------------------------- #

STAGES = {
    "src": {"png": "#7FB3FF", "drawio_fill": "#dae8fc", "drawio_stroke": "#6c8ebf"},
    "ingest": {"png": "#7BD88F", "drawio_fill": "#d5e8d4", "drawio_stroke": "#82b366"},
    "pol": {"png": "#FFB36B", "drawio_fill": "#ffe6cc", "drawio_stroke": "#d79b00"},
    "haz": {"png": "#FF8A8A", "drawio_fill": "#f8cecc", "drawio_stroke": "#b85450"},
    "sol": {"png": "#FFE066", "drawio_fill": "#fff2cc", "drawio_stroke": "#d6b656"},
    "plan": {"png": "#CBAEFF", "drawio_fill": "#e1d5e7", "drawio_stroke": "#9673a6"},
    "api": {"png": "#5FD9E7", "drawio_fill": "#B0E3E6", "drawio_stroke": "#0E8088"},
    "fe": {"png": "#E2E8F0", "drawio_fill": "#f5f5f5", "drawio_stroke": "#666666"},
}

BOXES = [
    dict(id="title", kind="text", x=90, y=16, w=1100, h=34,
         title="VIDURA CONSCIENCE - SYSTEM WORKFLOW", stage=None),
    dict(id="subtitle", kind="text", x=90, y=54, w=1100, h=22,
         title="Subsurface-ice detection & solar-aware rover navigation  |  Chandrayaan-2 DFSAR / OHRC + DEM  |  Faustini crater, lunar south pole",
         stage=None),

    dict(id="src_dfsar", kind="box", x=40, y=112, w=360, h=100, stage="src",
         title="Chandrayaan-2 DFSAR",
         lines=["S-band hybrid-pol Stokes cube (S0-S3)", "ch2_sar_sband_stokes.tif"]),
    dict(id="src_dem", kind="box", x=460, y=112, w=360, h=100, stage="src",
         title="Lunar DEM - Faustini PSR tile",
         lines=["ldem_87s_faustini.tif  -  500 x 500 px @ 5 m", "EPSG:3031 polar stereographic"]),
    dict(id="src_ohrc", kind="box", x=880, y=112, w=360, h=100, stage="src",
         title="Chandrayaan-2 OHRC",
         lines=["Optical high-resolution context", "ch2_ohrc_faustini_rim.tif"]),

    dict(id="ingest", kind="box", x=190, y=272, w=900, h=88, stage="ingest",
         title="Rasterio / GDAL Ingestion  -  app/core/ingest.py",
         lines=["DEM (H,W)  |  Stokes (4,H,W)  |  OHRC (H,W)  ->  NumPy grids",
                "affine transform  -  mtime-keyed cache  -  bilinear sampling"]),

    dict(id="note", kind="note", x=1112, y=272, w=138, h=88,
         title="first boot:\ngenerate_mock_data rebuilds the synthetic Faustini scene"),

    dict(id="pol", kind="box", x=40, y=424, w=380, h=184, stage="pol",
         title="Polarimetric Ice Detection",
         lines=["CPR = (S0 - S3) / (S0 + S3)",
                "DOP = sqrt(S1\u00b2 + S2\u00b2 + S3\u00b2) / S0",
                "ice mask: CPR > 1.0 and DOP < 0.13",
                "depth inversion <= 5 m",
                "clusters -> ranked ice targets + GeoJSON"]),
    dict(id="haz", kind="box", x=450, y=424, w=380, h=184, stage="haz",
         title="Terrain Hazard Analysis",
         lines=["slope grid from DEM gradients",
                "mobility mask: slope < 10\u00b0 (rover limit)",
                "cliff detection on shared cell edges",
                "landing zones scored in 2 km corridor",
                "scene_layers() shared with planner"]),
    dict(id="sol", kind="box", x=860, y=424, w=380, h=184, stage="sol",
         title="Solar Illumination Model",
         lines=["sun vector ENU - az 310\u00b0, el 1.5\u00b0 grazing",
                "surface normals via central differences",
                "horizon ray-march shadow test (1.4 km)",
                "exposure grid [0-1] + lit mask",
                "PSR cells forced to zero exposure"]),

    dict(id="plan", kind="box", x=190, y=668, w=900, h=132, stage="plan",
         title="Solar-Aware A* Path Planner  -  app/core/pathfinder.py",
         lines=["min Cost(u,v) = w1\u00b7d3D + w2\u00b7grade\u00b2 + w3\u00b7(1 - sun\u00b7normal)",
                "8-neighbour graph  |  cliff guard |dz| <= 0.72\u00b7step  |  admissible heuristic",
                "telemetry waypoints: heading/pitch/roll/speed + battery-SoC integration"]),

    dict(id="api", kind="box", x=190, y=852, w=900, h=82, stage="api",
         title="FastAPI REST Layer  -  app/main.py",
         lines=["GET /api/polarimetry/ice-targets   -   GET /api/hazards/landing-zones   -   GET /api/hazards/terrain",
                "POST /api/pathfinder/plan   -   GET /api/health   -   CORS <-> Vite dev server"]),

    dict(id="fe", kind="box", x=190, y=982, w=900, h=106, stage="fe",
         title="React + Three.js Mission Console  -  frontend/",
         lines=["ControlSidebar: thresholds - weights w1/w2/w3 - sun az/el - layer toggles",
                "LunarMap 3D terrain + ice-glow shader  -  TelemetryHUD playback  -  TraversalChart profiles"]),
]

EDGES = [
    dict(src="src_dfsar", dst="ingest", label="GeoTIFF", ex=0.5, ey=1.0, nx=0.05, ny=0.0),
    dict(src="src_dem", dst="ingest", label="GeoTIFF", ex=0.5, ey=1.0, nx=0.5, ny=0.0),
    dict(src="src_ohrc", dst="ingest", label="GeoTIFF", ex=0.5, ey=1.0, nx=0.95, ny=0.0),
    dict(src="ingest", dst="pol", label="", ex=0.05, ey=1.0, nx=0.5, ny=0.0),
    dict(src="ingest", dst="haz", label="", ex=0.5, ey=1.0, nx=0.5, ny=0.0),
    dict(src="ingest", dst="sol", label="", ex=0.95, ey=1.0, nx=0.5, ny=0.0),
    dict(src="pol", dst="plan", label="richest ice target", ex=0.5, ey=1.0, nx=0.05, ny=0.0),
    dict(src="haz", dst="plan", label="traversable mask + landing zones", ex=0.5, ey=1.0, nx=0.5, ny=0.0),
    dict(src="sol", dst="plan", label="exposure grid", ex=0.5, ey=1.0, nx=0.95, ny=0.0),
    dict(src="plan", dst="api", label="JSON plan + telemetry", ex=0.5, ey=1.0, nx=0.5, ny=0.0),
    dict(src="api", dst="fe", label="REST / JSON", ex=0.5, ey=1.0, nx=0.5, ny=0.0),
    dict(src="fe", dst="plan", label="operator tunes parameters  ->  instant re-plan",
         ex=0.0, ey=0.5, nx=0.0, ny=0.5, dashed=True, route="left"),
]


def _anchor(box: dict, fx: float, fy: float) -> tuple[float, float]:
    return box["x"] + box["w"] * fx, box["y"] + box["h"] * fy


# --------------------------------------------------------------------------- #
# draw.io emitter                                                              #
# --------------------------------------------------------------------------- #

def emit_drawio(path: Path) -> None:
    cells: list[str] = []
    for box in BOXES:
        geom = f'<mxGeometry x="{box["x"]}" y="{box["y"]}" width="{box["w"]}" height="{box["h"]}" as="geometry" />'
        if box["kind"] == "text":
            style = (
                "text;html=1;align=center;verticalAlign=middle;"
                + ("fontSize=21;fontStyle=1;fontColor=#111827;" if box["id"] == "title" else "fontSize=13;fontColor=#374151;")
            )
            value = sax.escape(box["title"])
        elif box["kind"] == "note":
            style = (
                "shape=note;size=14;whiteSpace=wrap;html=1;align=left;verticalAlign=top;spacing=6;"
                "fillColor=#fff2cc;strokeColor=#d6b656;dashed=1;fontSize=10;fontColor=#333333;"
            )
            value = sax.escape(box["title"])
        else:
            st = STAGES[box["stage"]]
            html = f"<b>{box['title']}</b>"
            lines = box.get("lines", [])
            if lines:
                html += "<br/>" + "<br/>".join(lines)
            value = sax.escape(html)
            style = (
                "rounded=1;arcSize=6;whiteSpace=wrap;html=1;"
                f"fillColor={st['drawio_fill']};strokeColor={st['drawio_stroke']};"
                "fontColor=#1F2937;fontSize=12;spacing=4;"
            )
        cells.append(
            f'    <mxCell id="{box["id"]}" value="{value}" style="{style}" vertex="1" parent="1">{geom}</mxCell>'
        )

    for i, e in enumerate(EDGES):
        dash = "dashed=1;strokeColor=#B85450;" if e.get("dashed") else "strokeColor=#4A5568;strokeWidth=2;"
        style = (
            "edgeStyle=orthogonalEdgeStyle;rounded=1;html=1;"
            f"exitX={e['ex']};exitY={e['ey']};exitDx=0;exitDy=0;"
            f"entryX={e['nx']};entryY={e['ny']};entryDx=0;entryDy=0;"
            f"{dash}fontSize=11;fontColor=#1F2937;labelBackgroundColor=#FFFFFF;endArrow=blockThin;endFill=1;"
        )
        cells.append(
            f'    <mxCell id="e{i}" value="{sax.escape(e["label"])}" style="{style}" '
            f'edge="1" parent="1" source="{e["src"]}" target="{e["dst"]}">'
            f'<mxGeometry relative="1" as="geometry" /></mxCell>'
        )

    xml = f'''<mxfile host="app.diagrams.net" agent="vidura-scripts" version="24.7.8" type="device">
  <diagram id="vidura-conscience-workflow" name="System Workflow">
    <mxGraphModel dx="1420" dy="760" grid="1" gridSize="10" guides="1" tooltips="1" connect="1" arrows="1" fold="1" page="1" pageScale="1" pageWidth="{CANVAS_W}" pageHeight="{CANVAS_H}" math="0" shadow="0">
      <root>
        <mxCell id="0" />
        <mxCell id="1" parent="0" />
{chr(10).join(cells)}
      </root>
    </mxGraphModel>
  </diagram>
</mxfile>
'''
    path.write_text(xml, encoding="utf-8")
    print(f"wrote {path}")


# --------------------------------------------------------------------------- #
# PNG renderer                                                                 #
# --------------------------------------------------------------------------- #

BG = (11, 18, 32)
PANEL = (19, 28, 51)
BODY_TXT = (199, 210, 232)
LABEL_TXT = (154, 170, 200)


def _font(size: int, bold: bool = False):
    names = ["segoeuib.ttf" if bold else "segoeui.ttf", "arialbd.ttf" if bold else "arial.ttf"]
    for name in names:
        try:
            return ImageFont.truetype(f"C:\\Windows\\Fonts\\{name}", size)
        except OSError:
            continue
    return ImageFont.load_default()


def render_png(path: Path) -> None:
    scale = 2  # supersample for crisp text
    W, H = CANVAS_W * scale, CANVAS_H * scale
    img = Image.new("RGB", (W, H), BG)
    rng = random.Random(42)
    d = ImageDraw.Draw(img)
    for _ in range(260):
        x, y = rng.randrange(W), rng.randrange(H)
        r = rng.choice((1, 1, 1, 2))
        c = rng.randint(52, 120)
        d.ellipse([x, y, x + r * scale, y + r * scale], fill=(c, c, min(c + 20, 255)))

    f_title = _font(26 * scale, bold=True)
    f_sub = _font(13 * scale)
    f_box_title = _font(15 * scale, bold=True)
    f_body = _font(12.5 * scale if False else 13 * scale)
    f_label = _font(11 * scale)
    f_note = _font(10 * scale)

    def text_center(xy, s, font, fill):
        l, t, r, b = font.getbbox(s)
        d.text((xy[0] - (r - l) / 2, xy[1] - (b - t) / 2), s, font=font, fill=fill)

    def rounded(box, radius, fill, outline, width):
        d.rounded_rectangle(
            [box["x"] * scale, box["y"] * scale, (box["x"] + box["w"]) * scale, (box["y"] + box["h"]) * scale],
            radius=radius * scale, fill=fill, outline=outline, width=width,
        )

    # ---- edges first (under panels) ----
    by_id = {b["id"]: b for b in BOXES}
    for e in EDGES:
        sb, db = by_id[e["src"]], by_id[e["dst"]]
        x1, y1 = _anchor(sb, e["ex"], e["ey"])
        x2, y2 = _anchor(db, e["nx"], e["ny"])
        color = (255, 122, 122) if e.get("dashed") else (96, 116, 160)
        pts: list[tuple[float, float]]
        if e.get("route") == "left":
            mx = 70
            pts = [(x1, y1), (mx, y1), (mx, y2), (x2, y2)]
        elif abs(x1 - x2) < 14:
            pts = [(x1, y1), (x2, y2)]
        else:
            my = (y1 + y2) / 2
            pts = [(x1, y1), (x1, my), (x2, my), (x2, y2)]
        sp = [(px * scale, py * scale) for px, py in pts]
        if e.get("dashed"):
            _dash_line(d, sp, color, 2 * scale, dash=8 * scale)
        else:
            d.line(sp, fill=color, width=2 * scale, joint="curve")
        # arrowhead along final segment
        (ax, ay), (bx, by_) = sp[-2], sp[-1]
        _arrow_head(d, (ax, ay), (bx, by_), color, head=9 * scale)

        if e["label"]:
            seg = max(zip(sp, sp[1:]), key=lambda p: abs(p[0][0] - p[1][0]) + abs(p[0][1] - p[1][1]))
            lx = (seg[0][0] + seg[1][0]) / 2
            ly = (seg[0][1] + seg[1][1]) / 2
            tw = d.textlength(e["label"], font=f_label)
            pad = 6 * scale
            box = [lx - tw / 2 - pad, ly - 11 * scale, lx + tw / 2 + pad, ly + 11 * scale]
            d.rounded_rectangle(box, radius=6 * scale, fill=BG, outline=(58, 74, 110), width=scale)
            text_center((lx, ly), e["label"], f_label, LABEL_TXT)

    # ---- panels ----
    for b in BOXES:
        if b["kind"] == "text":
            if b["id"] == "title":
                text_center(((b["x"] + b["w"] / 2) * scale, (b["y"] + b["h"] / 2) * scale), b["title"], f_title, (240, 246, 255))
            else:
                text_center(((b["x"] + b["w"] / 2) * scale, (b["y"] + b["h"] / 2) * scale), b["title"], f_sub, LABEL_TXT)
            continue
        if b["kind"] == "note":
            rounded(b, 8, (34, 42, 64), STAGES["sol"]["png"] and (214, 182, 86), 1 * scale)
            tx, ty = (b["x"] + 8) * scale, (b["y"] + 8) * scale
            for line in b["title"].split("\n"):
                d.text((tx, ty), line, font=f_note, fill=(222, 208, 150))
                ty += 14 * scale
            continue

        color = STAGES[b["stage"]]
        rgb = tuple(int(color["png"][i:i + 2], 16) for i in (1, 3, 5))
        rounded(b, 10, PANEL, rgb, 2 * scale)
        cx = (b["x"] + b["w"] / 2) * scale
        ty = (b["y"] + 12) * scale
        l, t, r_, bm = f_box_title.getbbox(b["title"])
        d.text((cx - (r_ - l) / 2, ty), b["title"], font=f_box_title, fill=rgb)
        ty += (bm - t) + 16 * scale
        for line in b.get("lines", []):
            text_center((cx, ty + 9 * scale), line, f_body, BODY_TXT)
            ty += 21 * scale

    img = img.resize((CANVAS_W, CANVAS_H), Image.LANCZOS)
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path, optimize=True)
    print(f"wrote {path}")


def _dash_line(d: ImageDraw.ImageDraw, pts, color, width, dash=10):
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        dist = ((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5 or 1
        n = int(dist // dash)
        for k in range(0, n, 2):
            t0, t1 = k / n, min((k + 1) / n, 1)
            d.line([(x1 + (x2 - x1) * t0, y1 + (y2 - y1) * t0),
                    (x1 + (x2 - x1) * t1, y1 + (y2 - y1) * t1)], fill=color, width=width)


def _arrow_head(d: ImageDraw.ImageDraw, tail, tip, color, head=12):
    import math
    ang = math.atan2(tip[1] - tail[1], tip[0] - tail[0])
    a1, a2 = ang + math.radians(153), ang - math.radians(153)
    p1 = (tip[0] + head * math.cos(a1), tip[1] + head * math.sin(a1))
    p2 = (tip[0] + head * math.cos(a2), tip[1] + head * math.sin(a2))
    d.polygon([tip, p1, p2], fill=color)


if __name__ == "__main__":
    emit_drawio(OUT_DRAWIO)
    render_png(OUT_PNG)
