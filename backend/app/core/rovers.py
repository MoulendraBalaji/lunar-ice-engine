"""Rover profile registry loader backed by ``backend/app/data/rovers.yaml``."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from typing import Any

import yaml

from app import config


@dataclass(frozen=True)
class RoverProfile:
    rover_id: str
    name: str
    description: str
    mass_kg: float
    mass_source: str
    wheel_radius_m: float
    wheelbase_m: float
    max_slope_deg: float
    nominal_speed_ms: float
    min_speed_ms: float
    battery_capacity_wh: float
    reserve_soc_pct: float
    initial_soc_pct: float
    solar_panel_area_m2: float
    solar_panel_efficiency: float
    solar_peak_power_w: float
    idle_avionics_power_w: float
    heater_psr_power_w: float
    driving_base_power_w: float
    rolling_resistance_coeff: float
    min_survival_temp_k: float
    psr_dwell_limit_s: float
    thermal_tau_s: float


@lru_cache(maxsize=1)
def load_rover_registry() -> tuple[str, dict[str, RoverProfile]]:
    with open(config.ROVERS_YAML, encoding="utf-8") as f:
        raw: dict[str, Any] = yaml.safe_load(f)
    default_id = str(raw["default_rover"])
    rovers: dict[str, RoverProfile] = {}
    for rid, e in raw["rovers"].items():
        rovers[rid] = RoverProfile(
            rover_id=rid,
            name=str(e["name"]),
            description=str(e["description"]),
            mass_kg=float(e["mass_kg"]),
            mass_source=str(e["mass_source"]),
            wheel_radius_m=float(e["wheel_radius_m"]),
            wheelbase_m=float(e["wheelbase_m"]),
            max_slope_deg=float(e["max_slope_deg"]),
            nominal_speed_ms=float(e["nominal_speed_ms"]),
            min_speed_ms=float(e["min_speed_ms"]),
            battery_capacity_wh=float(e["battery_capacity_wh"]),
            reserve_soc_pct=float(e["reserve_soc_pct"]),
            initial_soc_pct=float(e["initial_soc_pct"]),
            solar_panel_area_m2=float(e["solar_panel_area_m2"]),
            solar_panel_efficiency=float(e["solar_panel_efficiency"]),
            solar_peak_power_w=float(e["solar_peak_power_w"]),
            idle_avionics_power_w=float(e["idle_avionics_power_w"]),
            heater_psr_power_w=float(e["heater_psr_power_w"]),
            driving_base_power_w=float(e["driving_base_power_w"]),
            rolling_resistance_coeff=float(e["rolling_resistance_coeff"]),
            min_survival_temp_k=float(e["min_survival_temp_k"]),
            psr_dwell_limit_s=float(e["psr_dwell_limit_s"]),
            thermal_tau_s=float(e["thermal_tau_s"]),
        )
    return default_id, rovers


def get_rover(rover_id: str | None = None) -> RoverProfile:
    default_id, rovers = load_rover_registry()
    key = rover_id or default_id
    if key not in rovers:
        raise KeyError(f"Unknown rover profile {key!r}. Available: {sorted(rovers)}")
    return rovers[key]


def list_rovers() -> list[RoverProfile]:
    _, rovers = load_rover_registry()
    return list(rovers.values())
