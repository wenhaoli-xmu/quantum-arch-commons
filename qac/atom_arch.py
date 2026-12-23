"""Neutral-atom zoned architecture & 2D AOD laser shuttling kinematics validator,
modeled after VisualQuantumStudio's `vq_presets.json` (`rb87` + `sandwich:rb87`).
"""
from __future__ import annotations

import math
from typing import Any

RB87_PROFILE = {
    "gateGap_um": 2.0,
    "maxGateDist_um": 2.5,
    "rb_um": 4.3,
    "rydbergIsolation_um": 10.0,
    "aodSep_um": 2.0,
    "moveSep_um": 1.5,
    "accel_um_per_ms2": 11000.0,  # 0.011 um / us^2
    "t1q_us": 5.0,
    "tcz_us": 0.27,
    "tTrans_us": 15.0,
    "f1q": 0.9991,
    "fcz": 0.995,
    "ftrans": 0.999,
    "T2_us": 1500.0,
}

SANDWICH_RB87_LAYOUT = {
    "id": "sandwich:rb87",
    "name": "Rb-87 Zoned Sandwich Architecture (Top/Bottom Storage + Central Entangle Zone)",
    "profile": dict(RB87_PROFILE),
    "zones": [
        {"id": "storage_top", "type": "storage", "x_min": 0.0, "x_max": 52.0, "y_min": 88.0, "y_max": 112.0},
        {"id": "entangle", "type": "entangle", "x_min": 0.0, "x_max": 52.0, "y_min": 40.0, "y_max": 60.0},
        {"id": "storage_bot", "type": "storage", "x_min": 0.0, "x_max": 52.0, "y_min": 0.0, "y_max": 24.0},
    ],
}


def _in_zone(x: float, y: float, z: dict[str, Any], eps: float = 1e-6) -> bool:
    return (z["x_min"] - eps <= x <= z["x_max"] + eps) and (z["y_min"] - eps <= y <= z["y_max"] + eps)


def _zone_type_at(x: float, y: float, zones: list[dict[str, Any]]) -> str | None:
    for z in zones:
        if _in_zone(x, y, z):
            return str(z["type"])
    return None


def _segment_min_distance(
    p0: tuple[float, float],
    p1: tuple[float, float],
    q0: tuple[float, float],
    q1: tuple[float, float],
) -> float:
    """Exact minimum Euclidean distance between two linearly interpolated trajectories p(s), q(s), s in [0, 1]."""
    ux, uy = p0[0] - q0[0], p0[1] - q0[1]
    vx, vy = (p1[0] - p0[0]) - (q1[0] - q0[0]), (p1[1] - p0[1]) - (q1[1] - q0[1])
    vv = vx * vx + vy * vy
    if vv < 1e-12:
        return math.hypot(ux, uy)
    s_star = max(0.0, min(1.0, -(ux * vx + uy * vy) / vv))
    dx = ux + s_star * vx
    dy = uy + s_star * vy
    return math.hypot(dx, dy)


def verify_aod_schedule(
    schedule: dict[str, Any],
    *,
    num_qubits: int,
    required_cz_edges: list[tuple[int, int]],
    layout: dict[str, Any] = SANDWICH_RB87_LAYOUT,
    require_final_storage: bool = True,
) -> dict[str, Any]:
    """Deterministically verify a 2D AOD neutral-atom shuttling & Rydberg CZ schedule.

    Schedule schema:
      {
        "initial_positions": [[x0, y0], [x1, y1], ...],   # must start in `storage` zones
        "steps": [
          {"type": "aod_move", "moves": [{"qubit": 0, "to": [10.0, 50.0]}, ...]},
          {"type": "rydberg_cz", "pairs": [[0, 1], [3, 4]]}
        ]
      }
    """
    prof = layout["profile"]
    zones = layout["zones"]
    move_sep = float(prof["moveSep_um"])
    aod_sep = float(prof["aodSep_um"])
    max_gate_dist = float(prof["maxGateDist_um"])
    iso_dist = float(prof["rydbergIsolation_um"])
    accel_um_us2 = float(prof["accel_um_per_ms2"]) * 1e-6  # 1 ms^2 = 1e6 us^2

    init_pos = schedule.get("initial_positions")
    if not isinstance(init_pos, list) or len(init_pos) != num_qubits:
        raise ValueError(f"initial_positions must be a list of {num_qubits} [x, y] pairs")

    pos: list[tuple[float, float]] = []
    for q, xy in enumerate(init_pos):
        if not (isinstance(xy, (list, tuple)) and len(xy) == 2):
            raise ValueError(f"Invalid coordinate for qubit {q}: {xy!r}")
        x, y = float(xy[0]), float(xy[1])
        if not (math.isfinite(x) and math.isfinite(y)):
            raise ValueError(f"Non-finite coordinate for qubit {q}")
        ztype = _zone_type_at(x, y, zones)
        if ztype != "storage":
            raise ValueError(f"Qubit {q} initial position {(x, y)} must be inside a storage zone (got {ztype!r})")
        pos.append((x, y))

    for i in range(num_qubits):
        for j in range(i + 1, num_qubits):
            d = math.dist(pos[i], pos[j])
            if d < move_sep - 1e-6:
                raise ValueError(f"Initial collision between qubits {i} and {j}: dist={d:.3f} < {move_sep}")

    steps = schedule.get("steps")
    if not isinstance(steps, list) or not steps:
        raise ValueError("steps must be a non-empty list")
    if len(steps) > 2000:
        raise ValueError("Schedule exceeds 2000 steps limit")

    total_time_us = 0.0
    aod_transfers = 0
    aod_batches = 0
    rydberg_pulses = 0
    executed_edges: list[tuple[int, int]] = []

    for s_idx, step in enumerate(steps):
        if not isinstance(step, dict):
            raise ValueError(f"Step #{s_idx} must be an object")
        stype = step.get("type")

        if stype == "aod_move":
            moves = step.get("moves")
            if not isinstance(moves, list) or not moves:
                raise ValueError(f"Step #{s_idx}: aod_move requires non-empty moves list")
            moving_map: dict[int, tuple[float, float]] = {}
            for m in moves:
                q = m.get("qubit")
                to = m.get("to")
                if type(q) is not int or not (0 <= q < num_qubits) or q in moving_map:
                    raise ValueError(f"Step #{s_idx}: invalid or duplicate moving qubit {q!r}")
                if not (isinstance(to, (list, tuple)) and len(to) == 2):
                    raise ValueError(f"Step #{s_idx}: invalid destination {to!r}")
                tx, ty = float(to[0]), float(to[1])
                if _zone_type_at(tx, ty, zones) is None:
                    raise ValueError(f"Step #{s_idx}: destination {(tx, ty)} for qubit {q} lies outside hardware zones")
                moving_map[q] = (tx, ty)

            m_qubits = sorted(moving_map)
            # Enforce 2D AOD Row/Column Product & Non-Crossing Monotonicity Law
            for idx_a in range(len(m_qubits)):
                qa = m_qubits[idx_a]
                xa0, ya0 = pos[qa]
                xa1, ya1 = moving_map[qa]
                for idx_b in range(idx_a + 1, len(m_qubits)):
                    qb = m_qubits[idx_b]
                    xb0, yb0 = pos[qb]
                    xb1, yb1 = moving_map[qb]
                    # X-axis AOD column tone rule
                    if abs(xa0 - xb0) < 1e-6:
                        if abs(xa1 - xb1) > 1e-5:
                            raise ValueError(
                                f"Step #{s_idx}: AOD column split violation on qubits ({qa}, {qb}) "
                                f"(start x={xa0} -> end x={xa1} vs {xb1})"
                            )
                    else:
                        if abs(xa0 - xb0) < aod_sep - 1e-6 or abs(xa1 - xb1) < aod_sep - 1e-6:
                            raise ValueError(
                                f"Step #{s_idx}: Simultaneous AOD X-tones for ({qa}, {qb}) closer than aodSep={aod_sep} um"
                            )
                        if (xa0 - xb0) * (xa1 - xb1) <= 0:
                            raise ValueError(
                                f"Step #{s_idx}: AOD column laser crossing between qubits ({qa}, {qb})!"
                            )
                    # Y-axis AOD row tone rule
                    if abs(ya0 - yb0) < 1e-6:
                        if abs(ya1 - yb1) > 1e-5:
                            raise ValueError(
                                f"Step #{s_idx}: AOD row split violation on qubits ({qa}, {qb}) "
                                f"(start y={ya0} -> end y={ya1} vs {yb1})"
                            )
                    else:
                        if abs(ya0 - yb0) < aod_sep - 1e-6 or abs(ya1 - yb1) < aod_sep - 1e-6:
                            raise ValueError(
                                f"Step #{s_idx}: Simultaneous AOD Y-tones for ({qa}, {qb}) closer than aodSep={aod_sep} um"
                            )
                        if (ya0 - yb0) * (ya1 - yb1) <= 0:
                            raise ValueError(
                                f"Step #{s_idx}: AOD row laser crossing between qubits ({qa}, {qb})!"
                            )

            next_pos = [moving_map.get(q, pos[q]) for q in range(num_qubits)]
            # Check continuous trajectory collision & endpoint separation against all atoms
            for i in range(num_qubits):
                for j in range(i + 1, num_qubits):
                    if i in moving_map and j in moving_map:
                        d_min = _segment_min_distance(pos[i], next_pos[i], pos[j], next_pos[j])
                        if d_min < move_sep - 1e-6:
                            raise ValueError(
                                f"Step #{s_idx}: In-flight AOD collision between qubits ({i}, {j}) (min_dist={d_min:.3f} um)"
                            )
                    if math.dist(next_pos[i], next_pos[j]) < move_sep - 1e-6:
                        raise ValueError(
                            f"Step #{s_idx}: Endpoint collision between qubits ({i}, {j}) at {next_pos[i]} and {next_pos[j]}"
                        )

            max_dist = max(math.dist(pos[q], moving_map[q]) for q in m_qubits)
            move_time_us = 2.0 * math.sqrt(max_dist / accel_um_us2) + 2.0 * float(prof["tTrans_us"])
            total_time_us += move_time_us
            aod_transfers += 2 * len(m_qubits)  # pick from SLM + drop to SLM
            aod_batches += 1
            pos = next_pos

        elif stype == "rydberg_cz":
            pairs = step.get("pairs")
            if not isinstance(pairs, list) or not pairs:
                raise ValueError(f"Step #{s_idx}: rydberg_cz requires non-empty pairs list")
            active_qubits: set[int] = set()
            norm_pairs: list[tuple[int, int]] = []
            for p in pairs:
                if not (isinstance(p, (list, tuple)) and len(p) == 2):
                    raise ValueError(f"Step #{s_idx}: invalid pair {p!r}")
                qa, qb = int(p[0]), int(p[1])
                if qa == qb or not (0 <= qa < num_qubits and 0 <= qb < num_qubits):
                    raise ValueError(f"Step #{s_idx}: invalid pair qubits {p!r}")
                if qa in active_qubits or qb in active_qubits:
                    raise ValueError(f"Step #{s_idx}: qubit appears in multiple pairs in same Rydberg pulse")
                za = _zone_type_at(pos[qa][0], pos[qa][1], zones)
                zb = _zone_type_at(pos[qb][0], pos[qb][1], zones)
                if za != "entangle" or zb != "entangle":
                    raise ValueError(
                        f"Step #{s_idx}: pair {(qa, qb)} must both reside in entangle zone (got {za!r}, {zb!r})"
                    )
                d_pair = math.dist(pos[qa], pos[qb])
                if not (move_sep - 1e-6 <= d_pair <= max_gate_dist + 1e-6):
                    raise ValueError(
                        f"Step #{s_idx}: pair {(qa, qb)} distance {d_pair:.3f} um outside [{move_sep}, {max_gate_dist}] um"
                    )
                active_qubits.update((qa, qb))
                norm_pairs.append(tuple(sorted((qa, qb))))

            # Global entangle-zone Rydberg beam crosstalk & bystander check!
            entangle_residents = [
                q for q in range(num_qubits) if _zone_type_at(pos[q][0], pos[q][1], zones) == "entangle"
            ]
            bystanders = set(entangle_residents) - active_qubits
            if bystanders:
                raise ValueError(
                    f"Step #{s_idx}: idle bystander qubits {sorted(bystanders)} left inside entangle zone during global Rydberg pulse!"
                )
            for idx_a in range(len(norm_pairs)):
                for idx_b in range(idx_a + 1, len(norm_pairs)):
                    for qa in norm_pairs[idx_a]:
                        for qb in norm_pairs[idx_b]:
                            d_cross = math.dist(pos[qa], pos[qb])
                            if d_cross < iso_dist - 1e-6:
                                raise ValueError(
                                    f"Step #{s_idx}: Rydberg blockade crosstalk between pairs {norm_pairs[idx_a]} "
                                    f"and {norm_pairs[idx_b]} (dist={d_cross:.3f} < {iso_dist} um)"
                                )

            total_time_us += float(prof["tcz_us"])
            rydberg_pulses += 1
            executed_edges.extend(norm_pairs)
        else:
            raise ValueError(f"Step #{s_idx}: unknown step type {stype!r}")

    if require_final_storage:
        for q in range(num_qubits):
            if _zone_type_at(pos[q][0], pos[q][1], zones) != "storage":
                raise ValueError(f"Qubit {q} was not returned to a storage zone at end of schedule")

    req_sorted = sorted(tuple(sorted(e)) for e in required_cz_edges)
    exec_sorted = sorted(executed_edges)
    if exec_sorted != req_sorted:
        raise ValueError(
            f"Executed CZ interaction multiset {exec_sorted} does not match required {req_sorted}"
        )

    f_cz = float(prof["fcz"]) ** len(executed_edges)
    f_trans = float(prof["ftrans"]) ** aod_transfers
    f_decoherence = math.exp(-(num_qubits * total_time_us) / float(prof["T2_us"]))
    fidelity = f_cz * f_trans * f_decoherence

    return {
        "total_time_us": round(total_time_us, 3),
        "aod_batches": aod_batches,
        "aod_transfers": aod_transfers,
        "rydberg_pulses": rydberg_pulses,
        "cz_gates": len(executed_edges),
        "factors": {
            "f_cz": round(f_cz, 8),
            "f_trans": round(f_trans, 8),
            "f_decoherence": round(f_decoherence, 8),
        },
        "fidelity": float(fidelity),
    }
