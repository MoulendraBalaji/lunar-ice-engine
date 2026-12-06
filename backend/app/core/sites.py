"""Site registry loader backed by ``backend/app/data/sites.yaml``."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from typing import Any

import yaml

from app import config


@dataclass(frozen=True)
class SiteSpec:
    site_id: str
    name: str
    lat_deg: float
    lon_deg_e: float
    diameter_km: float
    aoi_half_km: float
    margin_km: float
    in_lola_87s_5m: bool
    split: str
    verified: bool
    source: str

    @property
    def aoi_half_m(self) -> float:
        return self.aoi_half_km * 1000.0

    @property
    def margin_m(self) -> float:
        return self.margin_km * 1000.0


@lru_cache(maxsize=1)
def load_site_registry() -> tuple[str, dict[str, SiteSpec]]:
    with open(config.SITES_YAML, encoding="utf-8") as f:
        raw: dict[str, Any] = yaml.safe_load(f)
    default_id = str(raw["default_site"])
    sites: dict[str, SiteSpec] = {}
    for sid, entry in raw["sites"].items():
        sites[sid] = SiteSpec(
            site_id=sid,
            name=str(entry["name"]),
            lat_deg=float(entry["lat_deg"]),
            lon_deg_e=float(entry["lon_deg_E"]),
            diameter_km=float(entry["diameter_km"]),
            aoi_half_km=float(entry["aoi_half_km"]),
            margin_km=float(entry.get("margin_km", 2.0)),
            in_lola_87s_5m=bool(entry.get("in_lola_87s_5m", False)),
            split=str(entry.get("split", "train")),
            verified=bool(entry.get("verified", False)),
            source=str(entry.get("source", "")),
        )
    return default_id, sites


def get_site(site_id: str | None = None) -> SiteSpec:
    default_id, sites = load_site_registry()
    key = site_id or default_id
    if key not in sites:
        raise KeyError(f"Unknown lunar site {key!r}. Available: {sorted(sites)}")
    return sites[key]


def list_sites() -> list[SiteSpec]:
    _default_id, sites = load_site_registry()
    return list(sites.values())
