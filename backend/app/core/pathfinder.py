"""3D A* rover path planning over the DEM with solar-aware costing.

Graph search
------------
Nodes are DEM cells; edges connect 8-neighbours whose shared segment is not
a cliff (|dz| <= 0.72 * horizontal step) and whose cells both respect the
mobility limit ``slope < max_slope_deg``.

Edge cost follows the mission spec::

    Cost(u, v) = w1 * Distance(u, v)
               + w2 * (Slope_uv)^2
               + w3 * (1 - SunVector . SurfaceNormal_v)

where ``Distance`` is the 3-D segment length, ``Slope_uv`` the segment grade
in degrees, and the solar term penalises shadowed cells using the horizon-
aware exposure grid from :mod:`app.core.solar_model`. The heuristic is the
admissible ``w1 * euclidean_distance`` lower bound.

Telemetry synthesis
-------------------
The returned waypoint stream carries per-node elevation, slope, heading,
chassis pitch/roll, sun exposure, and a battery state-of-charge integration:

    dSoC/dt = charge * sun_exposure - drain * (1 + 2.2 * climb_fraction)

with the rover crawling at 0.05 m/s (modulated +/-30% by grade), matching
flight-rover pacing on regolith.
"""

from __future__ import annotations

import heapq
import math
from dataclasses import dataclass

import numpy as np

from app import config
from app.core.hazards import project_to_lonlat


@dataclass(frozen=True)
class PlanResult:
    indices: list[tuple[int, int]]
    nodes_expanded: int


# --------------------------------------------------------------------------- #
# A* core                                                                      #
# --------------------------------------------------------------------------- #
def _nearest_open_cell(
    blocked: np.ndarray, col: int, row: int, max_radius_px: int = 40
) -> tuple[int, int]:
    """BFS outward from ``(col,row)`` until an unblocked cell is found."""
    h, w = blocked.shape
    if not blocked[row, col]:
        return col, row
    from collections import deque

    seen = {(col, row)}
    q = deque([(col, row)])
    while q:
        c, r = q.popleft()
        if abs(c - col) > max_radius_px or abs(r - row) > max_radius_px:
            continue
        if not blocked[r, c]:
            return c, r
        for dc in (-1, 0, 1):
            for dr in (-1, 0, 1):
                nc, nr = c + dc, r + dr
                if 0 <= nc < w and 0 <= nr < h and (nc, nr) not in seen:
                    seen.add((nc, nr))
                    q.append((nc, nr))
    raise ValueError("No traversable cell found near the requested coordinate")


def astar(
    dem: np.ndarray,
    slope_deg: np.ndarray,
    exposure: np.ndarray,
    start_xy: tuple[float, float],
    goal_xy: tuple[float, float],
    transform,
    pixel_size_m: float = config.PIXEL_SIZE_M,
    max_slope_deg: float = config.DEFAULT_MAX_SLOPE_DEG,
    w1: float = 1.0,
    w2: float = 0.35,
    w3: float = 0.55,
) -> PlanResult:
    """Run weighted A* and return cell indices of the optimal corridor."""
    h, w = dem.shape
    blocked = ~(slope_deg < float(max_slope_deg))

    def to_cell(x: float, y: float) -> tuple[int, int]:
        inv = ~transform
        colf, rowf = inv * (x, y)
        col = int(np.clip(round(float(colf)), 0, w - 1))
        row = int(np.clip(round(float(rowf)), 0, h - 1))
        return _nearest_open_cell(blocked, col, row)

    sc, sr = to_cell(*start_xy)
    gc, gr = to_cell(*goal_xy)
    start_idx = sr * w + sc
    goal_idx = gr * w + gc

    dem_f = dem.astype(np.float32)
    slope_f = slope_deg.astype(np.float32)
    expo_f = exposure.astype(np.float32)
    ps = float(pixel_size_m)

    diag = ps * math.sqrt(2.0)
    cliff_guard = 0.72 * ps

    g_cost = np.full(h * w, np.inf, dtype=np.float64)
    parent = np.full(h * w, -1, dtype=np.int64)
    closed = np.zeros(h * w, dtype=bool)

    def heuristic(idx: int) -> float:
        r, c = divmod(int(idx), w)
        dx = (c - gc) * ps
        dy = (r - gr) * ps
        return w1 * math.sqrt(dx * dx + dy * dy)

    g_cost[start_idx] = 0.0
    open_heap: list[tuple[float, float, int]] = [(heuristic(start_idx), 0.0, start_idx)]
    tie_break = 1
    expanded = 0
    max_expansions = h * w * 6

    while open_heap and expanded < max_expansions:
        _f, _g, cur = heapq.heappop(open_heap)
        if closed[cur]:
            continue
        closed[cur] = True
        expanded += 1

        if cur == goal_idx:
            break

        cr, cc = divmod(cur, w)
        cur_z = dem_f[cr, cc]
        for dr in (-1, 0, 1):
            for dc in (-1, 0, 1):
                if dr == 0 and dc == 0:
                    continue
                nr_, nc_ = cr + dr, cc + dc
                if nr_ < 0 or nr_ >= h or nc_ < 0 or nc_ >= w:
                    continue
                nidx = nr_ * w + nc_
                if closed[nidx] or blocked[nr_, nc_]:
                    continue

                horiz = diag if (dr != 0 and dc != 0) else ps
                dz = float(dem_f[nr_, nc_] - cur_z)
                if abs(dz) > cliff_guard:
                    continue  # vertical cliff step

                seg_3d = math.sqrt(horiz * horiz + dz * dz)
                seg_slope = math.degrees(math.atan2(abs(dz), horiz))
                solar_deficit = 1.0 - max(float(expo_f[nr_, nc_]), 0.0)

                step_cost = (
                    w1 * seg_3d
                    + w2 * seg_slope * seg_slope
                    + w3 * solar_deficit
                )
                tentative = g_cost[cur] + step_cost
                if tentative < g_cost[nidx]:
                    g_cost[nidx] = tentative
                    parent[nidx] = cur
                    tie_break += 1
                    heapq.heappush(
                        open_heap,
                        (tentative + heuristic(nidx), tentative, nidx),
                    )

    if parent[goal_idx] == -1 and goal_idx != start_idx:
        raise ValueError(
            "No traversable route found: every corridor violates the "
            f"{max_slope_deg:.1f} deg mobility limit."
        )

    # Reconstruct.
    chain: list[int] = [goal_idx]
    while chain[-1] != start_idx:
        prev = int(parent[chain[-1]])
        if prev < 0:
            break
        chain.append(prev)
    chain.reverse()

    cells = [divmod(idx, w) for idx in chain]
    return PlanResult(indices=cells, nodes_expanded=expanded)


def nearest_open_point(
    dem: np.ndarray,
    slope_deg: np.ndarray,
    x: float,
    y: float,
    transform,
    max_slope_deg: float = config.DEFAULT_MAX_SLOPE_DEG,
) -> tuple[float, float]:
    """Snap an arbitrary coordinate to its nearest safe cell centre."""
    h, w = dem.shape
    inv = ~transform
    colf, rowf = inv * (x, y)
    col = int(np.clip(round(float(colf)), 0, w - 1))
    row = int(np.clip(round(float(rowf)), 0, h - 1))
    blocked = ~(slope_deg < max_slope_deg)
    oc, orow = _nearest_open_cell(blocked, col, row)
    xw, yw = transform * (oc + 0.5, orow + 0.5)
    return float(xw), float(yw)


# --------------------------------------------------------------------------- #
# Waypoint enrichment                                                          #
# --------------------------------------------------------------------------- #
def build_waypoints(
    dem: np.ndarray,
    slope_deg: np.ndarray,
    exposure: np.ndarray,
    normals: np.ndarray,
    cells: list[tuple[int, int]],
    transform,
    pixel_size_m: float = config.PIXEL_SIZE_M,
    base_speed_ms: float = config.ROVER_BASE_SPEED_MS,
    target_xy: tuple[float, float] | None = None,
) -> dict[str, list]:
    """Convert raw A* cells into a full telemetry-annotated waypoint array."""
    h, w = dem.shape
    ps = float(pixel_size_m)
    waypoints: list[dict] = []
    telemetry: list[dict] = []

    dist_acc = 0.0
    soc = 100.0
    elapsed = 0.0
    min_soc = 100.0
    lit_steps = 0
    max_slope_on_path = 0.0

    def px_height(col: float, row: float) -> float:
        c0 = int(np.clip(np.floor(col), 0, w - 2))
        r0 = int(np.clip(np.floor(row), 0, h - 2))
        fx = col - c0
        fy = row - r0
        top = dem[r0, c0] * (1 - fx) + dem[r0, c0 + 1] * fx
        bot = dem[r0 + 1, c0] * (1 - fx) + dem[r0 + 1, c0 + 1] * fx
        return float(top * (1 - fy) + bot * fy)

    goal_x, goal_y = transform * (cells[-1][1] + 0.5, cells[-1][0] + 0.5)
    if target_xy is not None:
        goal_x, goal_y = target_xy

    for seq, (row, col) in enumerate(cells):
        xw, yw = transform * (col + 0.5, row + 0.5)
        elev = float(dem[row, col])
        slope_here = float(slope_deg[row, col])
        expo_here = float(exposure[row, col])

        if seq == 0:
            heading = 0.0
            pitch = 0.0
            roll = 0.0
            speed = base_speed_ms
            dz_seg = 0.0
            seg_len = 0.0
        else:
            prow, pcol = cells[seq - 1]
            px_w, py_w = transform * (pcol + 0.5, prow + 0.5)
            dx = xw - px_w
            dy = yw - py_w
            dz_seg = elev - float(dem[prow, pcol])
            horiz = math.hypot(dx, dy) or ps
            seg_len = math.sqrt(horiz * horiz + dz_seg * dz_seg)

            # Heading: compass bearing, 0 deg = North (+y), clockwise.
            heading = (math.degrees(math.atan2(dx, dy)) + 360.0) % 360.0
            pitch = math.degrees(math.atan2(dz_seg, horiz))

            # Roll from cross-slope: sample perpendicular neighbours.
            ux, uy = dx / horiz, dy / horiz
            lx, ly = -uy, ux
            zl = px_height(pcol + lx, prow + ly)
            zr = px_height(pcol - lx, prow - ly)
            roll = math.degrees(math.atan2(zl - zr, 2.0 * ps))

            climb_frac = max(dz_seg, 0.0) / max(seg_len, 1e-6)
            speed = base_speed_ms * (1.0 - 0.35 * climb_frac + 0.20 * max(-dz_seg, 0.0) / max(seg_len, 1e-6))
            speed = max(speed, base_speed_ms * 0.45)

            dt = seg_len / max(speed, 1e-4)
            elapsed += dt
            dist_acc += seg_len

            drain = config.BATTERY_DRAIN_PCT_PER_S * (1.0 + 2.2 * climb_frac)
            charge = config.BATTERY_CHARGE_PCT_PER_S * expo_here
            soc = float(np.clip(soc + (charge - drain) * dt, 2.0, 100.0))
            min_soc = min(min_soc, soc)
            if expo_here > 0.01:
                lit_steps += 1

        max_slope_on_path = max(max_slope_on_path, slope_here)
        remaining = math.hypot(goal_x - xw, goal_y - yw)

        wp = {
            "seq": seq,
            "x": round(float(xw), 2),
            "y": round(float(yw), 2),
            "lonlat": project_to_lonlat(xw, yw),
            "elevation": round(elev, 2),
            "slope": round(slope_here, 3),
            "battery_soc": round(soc, 2),
            "heading": round(heading, 2),
            "sun_exposure": round(expo_here, 4),
            "speed_ms": round(speed, 5),
            "pitch": round(pitch, 3),
            "roll": round(roll, 3),
            "distance_from_start": round(dist_acc, 2),
            "target_distance": round(remaining, 2),
            "elapsed_s": round(elapsed, 1),
            "lit": bool(expo_here > 0.01),
        }
        waypoints.append(wp)

        if seq % 8 == 0 or seq == len(cells) - 1:
            telemetry.append(
                {
                    "t_s": round(elapsed, 1),
                    "distance_m": round(dist_acc, 2),
                    "speed_ms": round(speed, 5),
                    "elevation": round(elev, 2),
                    "slope": round(slope_here, 3),
                    "battery_soc": round(soc, 2),
                    "sun_exposure": round(expo_here, 4),
                }
            )

    total_len = waypoints[-1]["distance_from_start"] if waypoints else 0.0
    duration = waypoints[-1]["elapsed_s"] if waypoints else 0.0
    hours = duration / 3600.0
    duration_label = (
        f"{int(hours)}h {int((hours % 1) * 60)}m" if hours >= 1 else f"{duration / 60.0:.1f}m"
    )
    normals_at_cells = [
        tuple(float(v) for v in normals[row, col]) for row, col in cells[: min(len(cells), 4000): 8]
    ]

    stats = {
        "length_m": round(total_len, 2),
        "duration_s": round(duration, 1),
        "duration_label": duration_label,
        "avg_speed_ms": round(total_len / max(duration, 1e-6), 5),
        "min_battery_soc": round(min_soc, 2),
        "max_slope_on_path_deg": round(max_slope_on_path, 3),
        "lit_fraction": round(lit_steps / max(len(cells), 1), 4),
        "start_soc": 100.0,
        "end_soc": round(soc, 2),
        "nodes_expanded": 0,
    }
    return {
        "waypoints": waypoints,
        "telemetry": telemetry,
        "stats": stats,
        "normals_sample": normals_at_cells,
        "goal": (round(goal_x, 2), round(goal_y, 2)),
    }
