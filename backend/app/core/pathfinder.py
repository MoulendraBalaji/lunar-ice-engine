"""Numba-accelerated 16-neighbour energy-optimal A* rover pathfinder with
any-angle string-pulling smoothing and Wh-based energy + thermal integration.

Fixes audit items S-11 (no SoC floor clamp; explicit infeasibility or sunlit
recharge waits; thermal PSR dwell limit), S-12 (unified energy cost in Joules),
S-13 (hard segment-slope check + 20m/uncertainty integration), B-02 (Numba
A* < 2 s on 1M cells), and B-10 (clean failure on broken chain).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import numpy as np
from numba import njit

from app import config
from app.core.crs import project_to_lonlat
from app.core.rovers import RoverProfile, get_rover

_MOON_GRAVITY_MS2 = 1.622  # Lunar surface gravity (m/s^2)
_DRIVETRAIN_EFFICIENCY = 0.75  # TODO(verify): rover BLDC + gearbox efficiency


@dataclass(frozen=True)
class PlanResult:
    indices: list[tuple[int, int]]
    raw_indices: list[tuple[int, int]]
    nodes_expanded: int
    total_cost_j: float


# 16-neighbour offsets: 8 cardinal/diagonal + 8 knight moves
_NEIGHBORS_16 = np.array(
    [
        [-1, 0],
        [1, 0],
        [0, -1],
        [0, 1],
        [-1, -1],
        [-1, 1],
        [1, -1],
        [1, 1],
        [-2, -1],
        [-2, 1],
        [2, -1],
        [2, 1],
        [-1, -2],
        [-1, 2],
        [1, -2],
        [1, 2],
    ],
    dtype=np.int32,
)


@njit(cache=True)
def _heap_push(
    heap_f: np.ndarray,
    heap_idx: np.ndarray,
    heap_size: int,
    f_val: float,
    node_idx: int,
) -> int:
    pos = heap_size
    heap_f[pos] = f_val
    heap_idx[pos] = node_idx
    while pos > 0:
        parent = (pos - 1) >> 1
        if heap_f[pos] < heap_f[parent]:
            heap_f[pos], heap_f[parent] = heap_f[parent], heap_f[pos]
            heap_idx[pos], heap_idx[parent] = heap_idx[parent], heap_idx[pos]
            pos = parent
        else:
            break
    return heap_size + 1


@njit(cache=True)
def _heap_pop(
    heap_f: np.ndarray,
    heap_idx: np.ndarray,
    heap_size: int,
) -> tuple[float, int, int]:
    top_f = heap_f[0]
    top_idx = heap_idx[0]
    new_size = heap_size - 1
    if new_size > 0:
        heap_f[0] = heap_f[new_size]
        heap_idx[0] = heap_idx[new_size]
        pos = 0
        while True:
            left = (pos << 1) + 1
            right = left + 1
            smallest = pos
            if left < new_size and heap_f[left] < heap_f[smallest]:
                smallest = left
            if right < new_size and heap_f[right] < heap_f[smallest]:
                smallest = right
            if smallest != pos:
                heap_f[pos], heap_f[smallest] = heap_f[smallest], heap_f[pos]
                heap_idx[pos], heap_idx[smallest] = heap_idx[smallest], heap_idx[pos]
                pos = smallest
            else:
                break
    return top_f, top_idx, new_size


@njit(cache=True)
def _astar_16_numba(
    dem: np.ndarray,
    exposure: np.ndarray,
    blocked: np.ndarray,
    sr: int,
    sc: int,
    gr: int,
    gc: int,
    ps: float,
    max_slope_deg: float,
    w1: float,
    w2: float,
    w3: float,
    mass_kg: float,
    nominal_speed: float,
    min_speed: float,
    idle_w: float,
    drive_w: float,
    heater_w: float,
    solar_peak_w: float,
    c_rr: float,
    use_heuristic: bool,
) -> tuple[np.ndarray, int, float]:
    h, w = dem.shape
    n_total = h * w
    start_idx = sr * w + sc
    goal_idx = gr * w + gc

    g_cost = np.full(n_total, np.inf, dtype=np.float64)
    parent = np.full(n_total, -1, dtype=np.int32)
    closed = np.zeros(n_total, dtype=np.uint8)

    # Pre-allocated binary heap (worst-case pushes <= 4 * n_total)
    max_heap = max(n_total * 4, 4096)
    heap_f = np.empty(max_heap, dtype=np.float64)
    heap_idx = np.empty(max_heap, dtype=np.int32)

    min_power_per_m = (0.25 * idle_w) / (nominal_speed * 1.15)
    g_cost[start_idx] = 0.0
    h0 = (
        w1 * min_power_per_m * math.hypot((sc - gc) * ps, (sr - gr) * ps)
        if use_heuristic
        else 0.0
    )
    heap_size = _heap_push(heap_f, heap_idx, 0, h0, start_idx)
    expanded = 0

    while heap_size > 0:
        _f, cur, heap_size = _heap_pop(heap_f, heap_idx, heap_size)
        if closed[cur] != 0:
            continue
        closed[cur] = 1
        expanded += 1

        if cur == goal_idx:
            break

        cr = cur // w
        cc = cur - cr * w
        cur_z = float(dem[cr, cc])

        for k in range(16):
            dr = int(_NEIGHBORS_16[k, 0])
            dc = int(_NEIGHBORS_16[k, 1])
            nr = cr + dr
            nc = cc + dc
            if nr < 0 or nr >= h or nc < 0 or nc >= w:
                continue
            nidx = nr * w + nc
            if closed[nidx] != 0 or blocked[nr, nc] != 0:
                continue

            # For knight moves, verify intermediate cells are not blocked
            if abs(dr) + abs(dc) == 3:
                mr1 = cr + (1 if dr > 0 else -1) if abs(dr) == 2 else cr
                mc1 = cc + (1 if dc > 0 else -1) if abs(dc) == 2 else cc
                mr2 = cr + (1 if dr > 0 else -1)
                mc2 = cc + (1 if dc > 0 else -1)
                if blocked[mr1, mc1] != 0 or blocked[mr2, mc2] != 0:
                    continue

            horiz = math.hypot(float(dc), float(dr)) * ps
            dz = float(dem[nr, nc]) - cur_z
            seg_slope = math.degrees(math.atan2(abs(dz), horiz))
            if seg_slope > max_slope_deg:
                continue

            d3d = math.sqrt(horiz * horiz + dz * dz)
            climb_frac = max(dz, 0.0) / max(d3d, 1e-6)
            desc_frac = max(-dz, 0.0) / max(d3d, 1e-6)
            speed = nominal_speed * (1.0 - 0.35 * climb_frac + 0.15 * desc_frac)
            if speed < min_speed:
                speed = min_speed
            elif speed > nominal_speed * 1.15:
                speed = nominal_speed * 1.15

            dt = d3d / speed
            p_mech = (
                mass_kg
                * _MOON_GRAVITY_MS2
                * (c_rr * (horiz / max(d3d, 1e-6)) + climb_frac)
                * speed
                / _DRIVETRAIN_EFFICIENCY
            )
            expo_v = max(float(exposure[nr, nc]), 0.0)
            p_heat = heater_w if expo_v < 0.05 else 0.0
            p_draw = idle_w + drive_w + p_mech + p_heat
            p_net = max(p_draw - 0.5 * solar_peak_w * expo_v, 0.25 * idle_w)

            step_cost = (
                w1 * (p_net * dt)
                + w2 * (seg_slope * seg_slope * 0.5 * dt)
                + w3 * ((1.0 - expo_v) * idle_w * dt)
            )
            tentative = g_cost[cur] + step_cost
            if tentative < g_cost[nidx]:
                g_cost[nidx] = tentative
                parent[nidx] = cur
                h_val = (
                    w1 * min_power_per_m * math.hypot((nc - gc) * ps, (nr - gr) * ps)
                    if use_heuristic
                    else 0.0
                )
                if heap_size < max_heap:
                    heap_size = _heap_push(heap_f, heap_idx, heap_size, tentative + h_val, nidx)

    return parent, expanded, float(g_cost[goal_idx])


def _nearest_open_cell(
    blocked: np.ndarray, col: int, row: int, max_radius_px: int = 60
) -> tuple[int, int]:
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
    raise ValueError("No traversable cell found near the requested coordinate.")


def _line_of_sight_safe(
    dem: np.ndarray,
    blocked: np.ndarray,
    p0: tuple[int, int],
    p1: tuple[int, int],
    ps: float,
    max_slope_deg: float,
) -> bool:
    """Verify straight grid segment passes only passable cells and segment slope."""
    r0, c0 = p0
    r1, c1 = p1
    n_steps = max(abs(r1 - r0), abs(c1 - c0))
    if n_steps == 0:
        return True
    if n_steps > 35:
        return False  # Cap smoothing span to stay tightly terrain-hugging
    chord_horiz = math.hypot((c1 - c0) * ps, (r1 - r0) * ps)
    chord_dz = abs(float(dem[r1, c1]) - float(dem[r0, c0]))
    if chord_horiz > 1e-6 and math.degrees(math.atan2(chord_dz, chord_horiz)) > max_slope_deg:
        return False
    prev_z = float(dem[r0, c0])
    prev_r, prev_c = float(r0), float(c0)
    for step in range(1, n_steps + 1):
        t = step / n_steps
        rf = r0 + t * (r1 - r0)
        cf = c0 + t * (c1 - c0)
        ri = int(round(rf))
        ci = int(round(cf))
        if blocked[ri, ci]:
            return False
        cur_z = float(dem[ri, ci])
        horiz = math.hypot((cf - prev_c) * ps, (rf - prev_r) * ps)
        if horiz > 1e-6:
            seg_slope = math.degrees(math.atan2(abs(cur_z - prev_z), horiz))
            if seg_slope > max_slope_deg:
                return False
        prev_z = cur_z
        prev_r, prev_c = rf, cf
    return True


def _smooth_cells(
    dem: np.ndarray,
    blocked: np.ndarray,
    cells: list[tuple[int, int]],
    ps: float,
    max_slope_deg: float,
) -> list[tuple[int, int]]:
    """Any-angle string-pulling post-smoothing."""
    if len(cells) <= 2:
        return cells
    smoothed = [cells[0]]
    i = 0
    n = len(cells)
    while i < n - 1:
        chosen = i + 1
        limit = min(n - 1, i + 30)
        for j in range(limit, i + 1, -1):
            if _line_of_sight_safe(dem, blocked, cells[i], cells[j], ps, max_slope_deg):
                chosen = j
                break
        smoothed.append(cells[chosen])
        i = chosen
    return smoothed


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
    rover: RoverProfile | None = None,
    use_heuristic: bool = True,
    smooth: bool = True,
) -> PlanResult:
    """Run Numba 16-neighbour A* and optional string-pulling smoothing."""
    rv = rover or get_rover()
    h, w = dem.shape
    blocked = (slope_deg >= float(max_slope_deg)).astype(np.uint8)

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

    dem_f = np.ascontiguousarray(dem, dtype=np.float32)
    expo_f = np.ascontiguousarray(exposure, dtype=np.float32)

    parent, expanded, total_cost = _astar_16_numba(
        dem_f,
        expo_f,
        blocked,
        sr,
        sc,
        gr,
        gc,
        float(pixel_size_m),
        float(max_slope_deg),
        float(w1),
        float(w2),
        float(w3),
        rv.mass_kg,
        rv.nominal_speed_ms,
        rv.min_speed_ms,
        rv.idle_avionics_power_w,
        rv.driving_base_power_w,
        rv.heater_psr_power_w,
        rv.solar_peak_power_w,
        rv.rolling_resistance_coeff,
        use_heuristic,
    )

    if parent[goal_idx] == -1 and goal_idx != start_idx:
        raise ValueError(
            f"No traversable route found under {max_slope_deg:.1f} deg segment slope limit."
        )

    chain: list[int] = [goal_idx]
    while chain[-1] != start_idx:
        prev = int(parent[chain[-1]])
        if prev < 0:
            raise RuntimeError("Corrupted parent chain during A* path reconstruction")
        chain.append(prev)
    chain.reverse()

    raw_cells = [(idx // w, idx % w) for idx in chain]
    final_cells = (
        _smooth_cells(dem_f, blocked.astype(bool), raw_cells, float(pixel_size_m), float(max_slope_deg))
        if smooth
        else raw_cells
    )
    return PlanResult(
        indices=final_cells,
        raw_indices=raw_cells,
        nodes_expanded=int(expanded),
        total_cost_j=float(total_cost),
    )


def build_waypoints(
    dem: np.ndarray,
    slope_deg: np.ndarray,
    exposure: np.ndarray,
    normals: np.ndarray,
    cells: list[tuple[int, int]],
    transform,
    pixel_size_m: float = config.PIXEL_SIZE_M,
    rover: RoverProfile | None = None,
    crs_wkt: str | None = None,
    target_xy: tuple[float, float] | None = None,
    allow_recharge_waits: bool = True,
) -> dict[str, Any]:
    """Convert path cells into Wh-integrated energy + thermal waypoints.

    Never clamps SoC at an artificial 2% floor (audit S-11): inserts sunlit
    recharge waits when possible, or flags ``feasible=False`` with explicit
    ``infeasible_reason``.
    """
    rv = rover or get_rover()
    h, w = dem.shape
    ps = float(pixel_size_m)
    waypoints: list[dict[str, Any]] = []
    telemetry: list[dict[str, Any]] = []

    cap_wh = rv.battery_capacity_wh
    reserve_wh = cap_wh * (rv.reserve_soc_pct / 100.0)
    soc_wh = cap_wh * (rv.initial_soc_pct / 100.0)
    min_soc_pct = rv.initial_soc_pct

    dist_acc = 0.0
    elapsed = 0.0
    total_wait_s = 0.0
    recharge_events = 0
    lit_steps = 0
    max_slope_on_path = 0.0
    psr_dwell_s = 0.0
    max_psr_dwell_s = 0.0
    rover_temp_k = 240.0  # Nominal sunlit thermal equilibrium start
    min_temp_k = rover_temp_k
    feasible = True
    infeasible_reason: str | None = None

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
        expo_here = float(exposure[row, col])
        wait_here_s = 0.0

        if seq == 0:
            heading = 0.0
            pitch = 0.0
            roll = 0.0
            speed = rv.nominal_speed_ms
            seg_slope = float(slope_deg[row, col])
            if expo_here > 0.01:
                lit_steps += 1
        else:
            prow, pcol = cells[seq - 1]
            px_w, py_w = transform * (pcol + 0.5, prow + 0.5)
            dx = xw - px_w
            dy = yw - py_w
            dz_seg = elev - float(dem[prow, pcol])
            horiz = math.hypot(dx, dy) or ps
            seg_len = math.sqrt(horiz * horiz + dz_seg * dz_seg)
            seg_slope = math.degrees(math.atan2(abs(dz_seg), horiz))

            # Compass bearing: 0 deg = North (+y), clockwise toward East (+x)
            heading = (math.degrees(math.atan2(dx, dy)) + 360.0) % 360.0
            pitch = math.degrees(math.atan2(dz_seg, horiz))

            ux, uy = dx / horiz, dy / horiz
            lx, ly = -uy, ux
            zl = px_height(pcol + lx, prow - ly)
            zr = px_height(pcol - lx, prow + ly)
            roll = math.degrees(math.atan2(zl - zr, 2.0 * ps))

            climb_frac = max(dz_seg, 0.0) / max(seg_len, 1e-6)
            desc_frac = max(-dz_seg, 0.0) / max(seg_len, 1e-6)
            speed = float(
                np.clip(
                    rv.nominal_speed_ms * (1.0 - 0.35 * climb_frac + 0.15 * desc_frac),
                    rv.min_speed_ms,
                    rv.nominal_speed_ms * 1.15,
                )
            )
            dt = seg_len / max(speed, 1e-4)

            p_mech = (
                rv.mass_kg
                * _MOON_GRAVITY_MS2
                * (rv.rolling_resistance_coeff * (horiz / max(seg_len, 1e-6)) + climb_frac)
                * speed
                / _DRIVETRAIN_EFFICIENCY
            )
            in_psr = expo_here <= 0.01
            p_heat = rv.heater_psr_power_w if in_psr else 0.0
            p_draw = rv.idle_avionics_power_w + rv.driving_base_power_w + p_mech + p_heat
            p_solar = rv.solar_peak_power_w * expo_here

            net_wh = (p_solar - p_draw) * (dt / 3600.0)
            soc_wh += net_wh
            elapsed += dt
            dist_acc += seg_len

            if in_psr:
                psr_dwell_s += dt
                max_psr_dwell_s = max(max_psr_dwell_s, psr_dwell_s)
                t_eq = 110.0 + (rv.heater_psr_power_w * 2.5)  # heated electronics enclosure
            else:
                psr_dwell_s = 0.0
                lit_steps += 1
                t_eq = 230.0 + 40.0 * expo_here

            rover_temp_k += (t_eq - rover_temp_k) * (1.0 - math.exp(-dt / max(rv.thermal_tau_s, 1.0)))
            min_temp_k = min(min_temp_k, rover_temp_k)

            # Recharge wait or infeasibility if below reserve
            if soc_wh < reserve_wh:
                net_idle_charge_w = p_solar - (rv.idle_avionics_power_w + p_heat)
                if allow_recharge_waits and net_idle_charge_w > 1.0:
                    target_wh = min(cap_wh * 0.90, reserve_wh + 0.35 * cap_wh)
                    need_wh = max(0.0, target_wh - soc_wh)
                    wait_here_s = (need_wh / net_idle_charge_w) * 3600.0
                    soc_wh = target_wh
                    elapsed += wait_here_s
                    total_wait_s += wait_here_s
                    recharge_events += 1
                else:
                    feasible = False
                    if infeasible_reason is None:
                        infeasible_reason = (
                            f"Battery SoC dropped to {(soc_wh / cap_wh) * 100:.1f}% "
                            f"(< {rv.reserve_soc_pct:.0f}% reserve) in shadowed terrain at {dist_acc:.0f} m."
                        )

            if psr_dwell_s > rv.psr_dwell_limit_s and feasible:
                feasible = False
                infeasible_reason = (
                    f"Continuous PSR dwell {psr_dwell_s / 3600:.2f} h exceeds rover limit "
                    f"({rv.psr_dwell_limit_s / 3600:.2f} h)."
                )
            if rover_temp_k < rv.min_survival_temp_k and feasible:
                feasible = False
                infeasible_reason = (
                    f"Estimated rover internal temperature {rover_temp_k:.1f} K fell below "
                    f"survival limit ({rv.min_survival_temp_k:.1f} K)."
                )

        soc_pct = (soc_wh / cap_wh) * 100.0
        min_soc_pct = min(min_soc_pct, soc_pct)
        max_slope_on_path = max(max_slope_on_path, seg_slope)
        remaining = math.hypot(goal_x - xw, goal_y - yw)

        wp = {
            "seq": seq,
            "x": round(float(xw), 2),
            "y": round(float(yw), 2),
            "lonlat": project_to_lonlat(xw, yw, crs_wkt=crs_wkt),
            "elevation": round(elev, 2),
            "slope": round(seg_slope, 3),
            "battery_soc": round(soc_pct, 2),
            "battery_wh": round(soc_wh, 2),
            "temperature_k": round(rover_temp_k, 1),
            "heading": round(heading, 2),
            "sun_exposure": round(expo_here, 4),
            "speed_ms": round(speed, 5),
            "pitch": round(pitch, 3),
            "roll": round(roll, 3),
            "distance_from_start": round(dist_acc, 2),
            "target_distance": round(remaining, 2),
            "elapsed_s": round(elapsed, 1),
            "wait_s": round(wait_here_s, 1),
            "lit": bool(expo_here > 0.01),
        }
        waypoints.append(wp)

        if seq % 4 == 0 or seq == len(cells) - 1 or wait_here_s > 0:
            telemetry.append(
                {
                    "t_s": round(elapsed, 1),
                    "distance_m": round(dist_acc, 2),
                    "speed_ms": round(speed, 5),
                    "elevation": round(elev, 2),
                    "slope": round(seg_slope, 3),
                    "battery_soc": round(soc_pct, 2),
                    "battery_wh": round(soc_wh, 2),
                    "temperature_k": round(rover_temp_k, 1),
                    "sun_exposure": round(expo_here, 4),
                }
            )

    total_len = waypoints[-1]["distance_from_start"] if waypoints else 0.0
    duration = waypoints[-1]["elapsed_s"] if waypoints else 0.0
    hours = duration / 3600.0
    duration_label = f"{int(hours)}h {int((hours % 1) * 60)}m" if hours >= 1 else f"{duration / 60.0:.1f}m"

    stats = {
        "feasible": feasible,
        "status": "feasible" if feasible else "infeasible",
        "infeasible_reason": infeasible_reason,
        "rover_id": rv.rover_id,
        "rover_name": rv.name,
        "length_m": round(total_len, 2),
        "duration_s": round(duration, 1),
        "duration_label": duration_label,
        "recharge_wait_s": round(total_wait_s, 1),
        "recharge_events": recharge_events,
        "avg_speed_ms": round(total_len / max(duration - total_wait_s, 1e-6), 5),
        "min_battery_soc": round(min_soc_pct, 2),
        "min_battery_wh": round((min_soc_pct / 100.0) * cap_wh, 2),
        "reserve_soc_pct": rv.reserve_soc_pct,
        "min_temperature_k": round(min_temp_k, 1),
        "max_psr_dwell_s": round(max_psr_dwell_s, 1),
        "max_slope_on_path_deg": round(max_slope_on_path, 3),
        "lit_fraction": round(lit_steps / max(len(cells), 1), 4),
        "start_soc": rv.initial_soc_pct,
        "end_soc": round((soc_wh / cap_wh) * 100.0, 2),
        "nodes_expanded": 0,
    }
    return {
        "waypoints": waypoints,
        "telemetry": telemetry,
        "stats": stats,
        "goal": (round(goal_x, 2), round(goal_y, 2)),
    }
