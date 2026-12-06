#!/usr/bin/env python3
"""Fetch real NASA/USGS/NAIF lunar south-polar datasets with HTTP range reads,
SHA-256 provenance tracking, overviews, and sidecar metadata.

Usage:
  python scripts/fetch_real_data.py --site Faustini_F2_DSC
  python scripts/fetch_real_data.py --site Faustini
  python scripts/fetch_real_data.py --all-default
  python scripts/fetch_real_data.py --selftest
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import rasterio
import yaml
from pyproj import CRS, Transformer
from rasterio.enums import Resampling
from rasterio.transform import from_origin
from rasterio.windows import Window

ROOT = Path(__file__).resolve().parent.parent
SITES_YAML = ROOT / "backend" / "app" / "data" / "sites.yaml"
MANIFEST_YAML = ROOT / "data" / "manifest.yaml"
REAL_DIR = ROOT / "backend" / "data" / "real"
KERNELS_DIR = ROOT / "backend" / "data" / "kernels"
VALIDATION_DIR = ROOT / "backend" / "data" / "validation"
BASEMAP_PATH = ROOT / "frontend" / "public" / "textures" / "lunar_south_pole_lroc.jpg"
BASEMAP_SIDECAR = ROOT / "frontend" / "public" / "textures" / "lunar_south_pole_lroc.json"

PGDA_BASE = "https://pgda.gsfc.nasa.gov/data/LOLA_5mpp/87S/"
PGDA_PRODUCTS = {
    "dem": "ldem_87s_5mpp.tif",
    "slope": "ldsm_87s_5mpp.tif",
    "counts": "ldec_87s_5mpp.tif",
    "hillshade": "ldem_87s_5mpp_hillshade.tif",
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_sites() -> dict[str, Any]:
    with open(SITES_YAML, encoding="utf-8") as f:
        return yaml.safe_load(f)


def load_manifest() -> dict[str, Any]:
    with open(MANIFEST_YAML, encoding="utf-8") as f:
        return yaml.safe_load(f)


def download_file(url: str, dst: Path, force: bool = False) -> Path:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists() and not force and dst.stat().st_size > 0:
        return dst
    tmp = dst.with_suffix(dst.suffix + ".part")
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "LunarIceEngine/3.0 (planetary-science-pipeline)"},
    )
    with urllib.request.urlopen(req, timeout=120) as resp, open(tmp, "wb") as out:
        while True:
            chunk = resp.read(1 << 16)
            if not chunk:
                break
            out.write(chunk)
    os.replace(tmp, dst)
    return dst


def cut_window(
    src_path: str | Path,
    lon_deg: float,
    lat_deg: float,
    half_m: float,
    out_path: Path,
) -> dict[str, Any]:
    """Cut a square window centred at (lon_deg, lat_deg) using GDAL range reads."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    env_opts = {
        "GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR",
        "CPL_VSIL_CURL_ALLOWED_EXTENSIONS": ".tif,.TIF",
        "VSI_CACHE": "TRUE",
        "VSI_CACHE_SIZE": "67108864",
    }
    with rasterio.Env(**env_opts), rasterio.open(src_path) as src:
        crs = CRS.from_wkt(src.crs.to_wkt())
        tr = Transformer.from_crs(crs.geodetic_crs, crs, always_xy=True)
        x, y = tr.transform(lon_deg, lat_deg)
        col, row = ~src.transform * (x, y)
        ps = abs(src.transform.a)
        r_px = int(round(half_m / ps))
        win = Window(
            int(round(col)) - r_px,
            int(round(row)) - r_px,
            2 * r_px,
            2 * r_px,
        ).intersection(Window(0, 0, src.width, src.height))
        if win.width <= 0 or win.height <= 0:
            raise ValueError(
                f"Requested window ({x:.1f}, {y:.1f}) +/- {half_m} m lies outside {src_path}"
            )
        data = src.read(1, window=win)
        win_transform = src.window_transform(win)
        prof = src.profile.copy()
        prof.update(
            {
                "driver": "GTiff",
                "height": int(data.shape[0]),
                "width": int(data.shape[1]),
                "transform": win_transform,
                "compress": "deflate",
                "tiled": True,
                "blockxsize": 256,
                "blockysize": 256,
            }
        )
        with rasterio.open(out_path, "w", **prof) as dst:
            dst.write(data, 1)
            dst.build_overviews([2, 4, 8], Resampling.average)
            dst.update_tags(ns="rio_overview", resampling="average")

    try:
        rel_path = str(out_path.relative_to(ROOT)).replace("\\", "/")
    except ValueError:
        rel_path = str(out_path).replace("\\", "/")

    return {
        "path": rel_path,
        "shape": [int(data.shape[0]), int(data.shape[1])],
        "dtype": str(data.dtype),
        "pixel_size_m": float(ps),
        "center_xy_m": [round(float(x), 3), round(float(y), 3)],
        "crs_wkt": crs.to_wkt(),
        "crs_proj4": crs.to_proj4(),
        "sha256": sha256_file(out_path),
    }


def fetch_site(site_id: str, include_optional: bool = True, force: bool = False) -> Path:
    sites_cfg = load_sites()
    site = sites_cfg["sites"].get(site_id)
    if not site:
        raise KeyError(f"Unknown site {site_id!r}")
    if not site.get("in_lola_87s_5m", False):
        raise ValueError(f"Site {site_id!r} lies outside the 87-90S 5m LOLA mosaic.")

    lon = float(site["lon_deg_E"])
    lat = float(site["lat_deg"])
    aoi_half_m = float(site["aoi_half_km"]) * 1000.0
    margin_m = float(site.get("margin_km", 2.0)) * 1000.0
    total_half_m = aoi_half_m + margin_m

    site_dir = REAL_DIR / site_id
    site_dir.mkdir(parents=True, exist_ok=True)
    meta_path = site_dir / "metadata.json"

    products_to_fetch = ["dem", "counts", "hillshade"]
    if include_optional:
        products_to_fetch.append("slope")

    records: dict[str, Any] = {}
    for prod in products_to_fetch:
        fname = f"{site_id}_{prod}_5m.tif"
        out_path = site_dir / fname
        url = PGDA_BASE + PGDA_PRODUCTS[prod]
        if out_path.exists() and not force:
            with rasterio.open(out_path) as src:
                crs = CRS.from_wkt(src.crs.to_wkt())
                tr = Transformer.from_crs(crs.geodetic_crs, crs, always_xy=True)
                cx, cy = tr.transform(lon, lat)
                records[prod] = {
                    "path": str(out_path.relative_to(ROOT)).replace("\\", "/"),
                    "shape": [src.height, src.width],
                    "dtype": str(src.dtypes[0]),
                    "pixel_size_m": float(abs(src.transform.a)),
                    "center_xy_m": [round(float(cx), 3), round(float(cy), 3)],
                    "crs_wkt": crs.to_wkt(),
                    "crs_proj4": crs.to_proj4(),
                    "sha256": sha256_file(out_path),
                    "source_url": url,
                }
        else:
            print(f"[fetch] {site_id} {prod} ({total_half_m * 2 / 1000:.1f} km window) <- {url}")
            rec = cut_window("/vsicurl/" + url, lon, lat, total_half_m, out_path)
            rec["source_url"] = url
            records[prod] = rec

    interpolated_pct = None
    counts_file = site_dir / f"{site_id}_counts_5m.tif"
    if counts_file.exists():
        with rasterio.open(counts_file) as csrc:
            carr = csrc.read(1)
            interpolated_pct = round(float(np.mean(carr == 0) * 100.0), 2)

    meta = {
        "site_id": site_id,
        "site_name": site["name"],
        "lat_deg": lat,
        "lon_deg_E": lon,
        "aoi_half_m": aoi_half_m,
        "margin_m": margin_m,
        "data_provenance": "measured_lola_dem",
        "citation": "Barker et al. 2021, Planetary and Space Science 203:105119 (LRO LOLA 5 m/px PGDA)",
        "licence": "Public Domain (NASA / GSFC PGDA)",
        "interpolated_pct": interpolated_pct,
        "fetched_utc": datetime.now(UTC).isoformat(),
        "products": records,
    }
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2)
    print(f"[fetch] wrote {meta_path} (interpolated_pct={interpolated_pct}%)")
    return meta_path


def fetch_spice_kernels(force: bool = False) -> dict[str, str]:
    manifest = load_manifest()
    kernels = manifest["datasets"]["spice_kernels"]
    out = {}
    KERNELS_DIR.mkdir(parents=True, exist_ok=True)
    for info in kernels.values():
        dst = KERNELS_DIR / info["filename"]
        print(f"[spice] {info['filename']} <- {info['url']}")
        download_file(info["url"], dst, force=force)
        out[info["filename"]] = sha256_file(dst)
    with open(KERNELS_DIR / "checksums.json", "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)
    return out


def fetch_validation_illumination(force: bool = False) -> None:
    manifest = load_manifest()
    illum = manifest["datasets"]["lola_polar_illumination_2016"]
    VALIDATION_DIR.mkdir(parents=True, exist_ok=True)
    for k_url, k_name in (("url", "filename"), ("label_url", "label_filename")):
        dst = VALIDATION_DIR / illum[k_name]
        print(f"[validation] {illum[k_name]} <- {illum[k_url]}")
        download_file(illum[k_url], dst, force=force)


def fetch_lroc_basemap(force: bool = False) -> None:
    from PIL import Image

    manifest = load_manifest()
    info = manifest["datasets"]["lroc_wac_south_pole_mosaic"]
    print(f"[basemap] {BASEMAP_PATH.name} <- {info['url']}")
    download_file(info["url"], BASEMAP_PATH, force=force)
    # Verify it is a real JPEG image (fixing audit F-06)
    with open(BASEMAP_PATH, "rb") as f:
        magic = f.read(4)
    if magic[:2] != b"\xff\xd8":
        raise RuntimeError(f"Downloaded basemap is not a JPEG (magic={magic!r})")
    with Image.open(BASEMAP_PATH) as im:
        width, height = im.size
    sidecar = {
        "source": info["name"],
        "url": info["url"],
        "catalog_url": info["catalog_url"],
        "licence": info["licence"],
        "width_px": width,
        "height_px": height,
        "sha256": sha256_file(BASEMAP_PATH),
        "crs_proj4": "+proj=stere +lat_0=-90 +lat_ts=-90 +lon_0=0 +x_0=0 +y_0=0 +R=1737400 +units=m +no_defs",
        "span_m": 600000.0,
        "lon0_bearing_deg": 180.0,
        "notes": "PIA13523 LROC WAC 600 km south-polar stereographic mosaic (prime meridian down).",
    }
    with open(BASEMAP_SIDECAR, "w", encoding="utf-8") as f:
        json.dump(sidecar, f, indent=2)
    print(f"[basemap] verified {width}x{height} JPEG -> {BASEMAP_SIDECAR}")


def selftest() -> None:
    moon = CRS.from_proj4(
        "+proj=stere +lat_0=-90 +lat_ts=-90 +lon_0=0 +x_0=0 +y_0=0 +R=1737400 +units=m +no_defs"
    )
    n = 4000
    ps = 50.0
    half = n * ps / 2.0
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "fake_lola.tif"
        with rasterio.open(
            p,
            "w",
            driver="GTiff",
            height=n,
            width=n,
            count=1,
            dtype="float32",
            crs=moon.to_wkt(),
            transform=from_origin(-half, half, ps, ps),
        ) as dst:
            dst.write(np.random.default_rng(0).random((n, n)).astype("float32"), 1)
        rec = cut_window(p, 77.0, -87.3, 2500.0, Path(d) / "w.tif")
        r_expected = 2 * 1737400.0 * np.tan(np.radians(2.7) / 2.0)
        r_got = float(np.hypot(*rec["center_xy_m"]))
        assert rec["shape"] == [100, 100], f"unexpected shape {rec['shape']}"
        assert abs(r_expected - r_got) < 1.0, f"r mismatch {r_expected} vs {r_got}"
        print(f"SELFTEST OK (shape={rec['shape']}, r={r_got:.2f} m)")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--site", default="Faustini_F2_DSC")
    ap.add_argument("--all-default", action="store_true", help="Fetch F2, Faustini, SPICE, basemap, and validation map")
    ap.add_argument("--spice", action="store_true")
    ap.add_argument("--basemap", action="store_true")
    ap.add_argument("--validation", action="store_true")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()

    if args.selftest:
        selftest()
        return

    if args.all_default:
        fetch_site("Faustini_F2_DSC", force=args.force)
        fetch_site("Faustini", force=args.force)
        fetch_spice_kernels(force=args.force)
        fetch_lroc_basemap(force=args.force)
        fetch_validation_illumination(force=args.force)
        return

    if args.spice:
        fetch_spice_kernels(force=args.force)
    if args.basemap:
        fetch_lroc_basemap(force=args.force)
    if args.validation:
        fetch_validation_illumination(force=args.force)
    if not (args.spice or args.basemap or args.validation):
        fetch_site(args.site, force=args.force)


if __name__ == "__main__":
    main()
