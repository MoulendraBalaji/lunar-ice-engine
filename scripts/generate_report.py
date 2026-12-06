#!/usr/bin/env python3
"""Generate verified Lunar Ice Engine benchmark, science, and figure report (`make report`).

Measures real FastAPI TestClient latencies/payloads on both `/api/v1/*` and
deprecated `/api/*` aliases, extracts model metrics from ``model_metrics.json``
and MIT illumination validation from ``illumination_validation.json``, updates
the ``docs/MODEL_CARD.md`` ablation table, and saves:
  - ``docs/images/faustini_f2_analysis.png``
  - ``backend/data/validation/report_snapshot.json``
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from app import config
from app.core import analysis, ingest
from app.main import app


def _bench_endpoint(client: TestClient, method: str, path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
    # Warmup call
    resp = client.get(path) if method == "GET" else client.post(path, json=body or {})
    if resp.status_code >= 400:
        return {"path": path, "status": resp.status_code, "error": resp.text[:200]}

    times_ms: list[float] = []
    size_bytes = len(resp.content)
    for _ in range(3):
        t0 = time.perf_counter()
        r = client.get(path) if method == "GET" else client.post(path, json=body or {})
        dt = (time.perf_counter() - t0) * 1000.0
        times_ms.append(dt)
        size_bytes = len(r.content)
    return {
        "method": method,
        "path": path,
        "status": resp.status_code,
        "mean_ms": round(float(np.mean(times_ms)), 2),
        "min_ms": round(float(np.min(times_ms)), 2),
        "bytes": int(size_bytes),
    }


def _colorize_gray(arr: np.ndarray, lo: float, hi: float, c_lo: tuple[int, int, int], c_hi: tuple[int, int, int]) -> np.ndarray:
    t = np.clip((arr - lo) / max(hi - lo, 1e-6), 0.0, 1.0)[..., None]
    a = np.array(c_lo, dtype=np.float32).reshape((1, 1, 3))
    b = np.array(c_hi, dtype=np.float32).reshape((1, 1, 3))
    return np.clip(a * (1.0 - t) + b * t, 0, 255).astype(np.uint8)


def _render_figure(
    scene: ingest.Scene,
    ice_res: dict[str, Any],
    tr: dict[str, np.ndarray],
    plan_payload: dict[str, Any],
    out_path: Path,
) -> None:
    """Render a clean 2x2 regolith-themed PNG composite for Faustini_F2_DSC."""
    tile = 500
    stride = max(1, scene.shape[0] // tile)
    dem_s = scene.dem[::stride, ::stride][:tile, :tile]
    hs_s = (
        scene.hillshade[::stride, ::stride][:tile, :tile].astype(np.float32)
        if scene.hillshade is not None
        else np.full((tile, tile), 128.0, dtype=np.float32)
    )
    slope_s = scene.slope[::stride, ::stride][:tile, :tile]
    prob_s = ice_res["probability"][::stride, ::stride][:tile, :tile]
    illum_s = tr["illum_fraction"][::stride, ::stride][:tile, :tile]

    max_hor_s = np.max(analysis.get_horizon_bank(scene).astype(np.float32) * 0.2 - 10.0, axis=0)[
        ::stride, ::stride
    ][:tile, :tile]

    # Panel 1: Hillshade + subtle elevation tint
    elev_rgb = _colorize_gray(dem_s, float(dem_s.min()), float(dem_s.max()), (24, 24, 29), (218, 214, 206))
    hs_factor = np.clip(0.45 + 0.65 * (hs_s / 255.0), 0.2, 1.1)[..., None]
    p1 = np.clip(elev_rgb * hs_factor, 0, 255).astype(np.uint8)

    # Panel 2: Slope hazard map (<10 deg slate, 10-15 deg amber, >=15 deg hazard coral)
    p2 = np.zeros((tile, tile, 3), dtype=np.uint8)
    safe = slope_s < 10.0
    caution = (slope_s >= 10.0) & (slope_s < 15.0)
    steep = slope_s >= 15.0
    p2[safe] = np.array([34, 42, 46], dtype=np.uint8)
    p2[caution] = np.array([217, 130, 43], dtype=np.uint8)
    p2[steep] = np.array([175, 58, 49], dtype=np.uint8)
    p2 = np.clip(p2 * np.clip(0.55 + 0.45 * (hs_s / 255.0), 0.3, 1.0)[..., None], 0, 255).astype(np.uint8)

    # Panel 3: Cold-trap / Ice prior probability over hillshade
    p3 = np.clip(p1 * 0.45, 0, 255).astype(np.uint8)
    ice_rgb = _colorize_gray(prob_s, 0.0, 1.0, (18, 30, 40), (166, 210, 230))
    blend = np.clip(prob_s, 0.0, 0.85)[..., None]
    p3 = np.clip(p3 * (1.0 - blend) + ice_rgb * blend, 0, 255).astype(np.uint8)

    # Panel 4: Max horizon blocking elevation angle (shows why 100% of floor is PSR vs Sun peak +4.2 deg)
    p4 = _colorize_gray(max_hor_s, float(max_hor_s.min()), float(max_hor_s.max()), (20, 24, 34), (229, 179, 99))

    pad = 24
    hdr = 42
    w_tot = tile * 2 + pad * 3
    h_tot = tile * 2 + pad * 3 + hdr
    canvas = Image.new("RGB", (w_tot, h_tot), (11, 12, 16))
    draw = ImageDraw.Draw(canvas)

    panels = [
        (p1, pad, pad + hdr, f"LOLA 5m DEM & Hillshade ({dem_s.min():.0f}m to {dem_s.max():.0f}m)"),
        (p2, pad * 2 + tile, pad + hdr, "Slope Hazards (<10 safe / 10-15 caution / >=15 steep) + Route"),
        (p3, pad, pad * 2 + tile + hdr, f"Cold-Trap Prior P(ice) ({len(ice_res['targets'])} candidates)"),
        (
            p4,
            pad * 2 + tile,
            pad * 2 + tile + hdr,
            f"Max Horizon Mask ({max_hor_s.min():.1f}-{max_hor_s.max():.1f} deg; SPICE illum {illum_s.mean()*100:.2f}%)",
        ),
    ]
    for arr, ox, oy, title in panels:
        canvas.paste(Image.fromarray(arr), (ox, oy))
        draw.rectangle([ox - 1, oy - 1, ox + tile, oy + tile], outline=(58, 60, 68), width=1)
        draw.text((ox, oy - 16), title, fill=(214, 210, 200))

    safe_name = scene.site_name.replace("\u2014", "-").replace("\u2013", "-")
    draw.text(
        (pad, 14),
        f"Lunar Ice Engine - {safe_name} ({abs(scene.site_lat_deg):.2f}S, {scene.site_lon_deg:.2f}E) | {scene.data_provenance}",
        fill=(242, 239, 233),
    )

    # Overlay traverse polyline on Panel 2
    waypoints = plan_payload.get("waypoints", [])
    if len(waypoints) >= 2:
        pts: list[tuple[float, float]] = []
        ox2, oy2 = pad * 2 + tile, pad + hdr
        for wp in waypoints:
            col, row = ~scene.transform * (wp["x"], wp["y"])
            px = ox2 + (col / scene.shape[1]) * tile
            py = oy2 + (row / scene.shape[0]) * tile
            pts.append((px, py))
        draw.line(pts, fill=(166, 210, 230), width=3)
        sx, sy = pts[0]
        gx, gy = pts[-1]
        draw.ellipse([sx - 4, sy - 4, sx + 4, sy + 4], fill=(229, 179, 99), outline=(11, 12, 16))
        draw.ellipse([gx - 4, gy - 4, gx + 4, gy + 4], fill=(166, 210, 230), outline=(11, 12, 16))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path, format="PNG", optimize=True)


def _update_model_card(metrics: dict[str, Any]) -> None:
    mc_path = ROOT / "docs" / "MODEL_CARD.md"
    if not mc_path.exists():
        return
    models = metrics["models"]
    leg = models["legacy_rule_CPR>1_DoP<0.13"]["test_Faustini"]
    rows = [
        f"| Legacy rule (`CPR>1 & DoP<0.13`) | — | — | {leg['f1']:.4f} | — | — | {leg['hard_negative_fpr']:.4f} |",
    ]
    labels = {
        "radar_only": "`radar_only` (S+L Stokes)",
        "s_band_context": "`s_band_context` (S-band + LOLA/Diviner)",
        "full_ls_context": "`full_ls_context` (S+L + Context)",
        "topo_prior_only": "`topo_prior_only` (No SAR prior)",
    }
    for key, label in labels.items():
        if key not in models:
            continue
        m = models[key]["test_Faustini"]
        rows.append(
            f"| {label} | {m['auroc']:.4f} | {m['auprc']:.4f} | {m['f1_at_0p5']:.4f} | "
            f"{m['brier']:.5f} | {m['ece']:.5f} | {m['hard_negative_fpr_at_0p5']:.4f} |"
        )
    table = (
        "| Model / Variant | AUROC | AUPRC | F1 @ 0.5 | Brier | ECE | Hard-Neg FPR @ 0.5 |\n"
        "|---|---:|---:|---:|---:|---:|---:|\n"
        + "\n".join(rows)
    )
    txt = mc_path.read_text(encoding="utf-8")
    start_marker = "| Model / Variant | AUROC |"
    end_marker = "## Intended Use"
    i0 = txt.find(start_marker)
    i1 = txt.find(end_marker)
    if i0 != -1 and i1 != -1:
        new_txt = (
            txt[:i0]
            + table
            + "\n\n*(Populated directly from `backend/data/models/model_metrics.json` by `make report`.)*\n\n"
            + txt[i1:]
        )
        mc_path.write_text(new_txt, encoding="utf-8")


def main() -> None:
    scene = ingest.get_scene("Faustini_F2_DSC")
    ice_res = analysis.get_ice_analysis(scene, config.DEFAULT_CPR_THRESHOLD, config.DEFAULT_DOP_THRESHOLD)
    tr = analysis.get_time_resolved_illumination(scene)

    endpoints = [
        ("GET", "/api/v1/health", None),
        ("GET", "/api/v1/scene/Faustini_F2_DSC", None),
        ("GET", "/api/v1/ephemeris?site=Faustini_F2_DSC&days=30", None),
        ("GET", "/api/v1/terrain/height?site=Faustini_F2_DSC&stride=2", None),
        ("GET", "/api/v1/terrain/layers?site=Faustini_F2_DSC&stride=2", None),
        ("GET", "/api/v1/terrain/exposure?site=Faustini_F2_DSC&stride=2", None),
        ("GET", "/api/v1/ice/probability?site=Faustini_F2_DSC", None),
        ("GET", "/api/v1/hazards/landing-zones?site=Faustini_F2_DSC", None),
        ("POST", "/api/v1/plan", {"site": "Faustini_F2_DSC", "rover_id": "isru_prospector"}),
        ("GET", "/api/polarimetry/ice-targets", None),
        ("GET", "/api/hazards/landing-zones", None),
        ("GET", "/api/hazards/terrain?stride=2&include_texture=false", None),
        ("GET", "/api/hazards/terrain?stride=1&include_texture=false", None),
    ]

    with TestClient(app) as client:
        benchmarks = [_bench_endpoint(client, m, p, b) for m, p, b in endpoints]
        plan_resp = client.post(
            "/api/v1/plan",
            json={"site": "Faustini_F2_DSC", "rover_id": "isru_prospector"},
        )
        plan_payload = plan_resp.json() if plan_resp.status_code == 200 else {}

    metrics_path = config.MODELS_DIR / "model_metrics.json"
    model_metrics = json.loads(metrics_path.read_text(encoding="utf-8")) if metrics_path.exists() else {}
    if model_metrics:
        _update_model_card(model_metrics)

    val_path = config.VALIDATION_DIR / "illumination_validation.json"
    illum_val = json.loads(val_path.read_text(encoding="utf-8")) if val_path.exists() else {}

    _render_figure(
        scene,
        ice_res,
        tr,
        plan_payload,
        ROOT / "docs" / "images" / "faustini_f2_analysis.png",
    )

    targets = ice_res["targets"]
    snapshot = {
        "site": {
            "site_id": scene.site_id,
            "name": scene.site_name,
            "shape": list(scene.shape),
            "pixel_size_m": scene.pixel_size_m,
            "data_provenance": scene.data_provenance,
            "interpolated_pct": scene.interpolated_pct,
            "z_min_m": round(float(scene.dem.min()), 2),
            "z_max_m": round(float(scene.dem.max()), 2),
            "slope_percentiles_50_80_90_95": [
                round(float(v), 2) for v in np.percentile(scene.slope, [50, 80, 90, 95])
            ],
        },
        "ice_summary": {
            "candidate_count": len(targets),
            "total_area_m2": round(float(sum(t["area_m2"] for t in targets)), 1),
            "total_mass_p10_kg": round(float(sum(t["mass_p10_kg"] for t in targets)), 1),
            "total_mass_p50_kg": round(float(sum(t["mass_p50_kg"] for t in targets)), 1),
            "total_mass_p90_kg": round(float(sum(t["mass_p90_kg"] for t in targets)), 1),
        },
        "route_stats": plan_payload.get("stats", {}),
        "benchmarks": benchmarks,
        "illumination_validation": illum_val,
    }
    out_snap = config.VALIDATION_DIR / "report_snapshot.json"
    out_snap.write_text(json.dumps(snapshot, indent=2), encoding="utf-8")
    print(json.dumps(snapshot, indent=2))


if __name__ == "__main__":
    main()
