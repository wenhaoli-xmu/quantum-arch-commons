"""Superconducting quantum processor topologies, native pulse scheduling, and analytical
survival fidelity model ported from VisualQuantumStudio (services/gateway/sc.py & sc_templates.json).
"""
from __future__ import annotations

import math
from typing import Any

from qac.qasm import ParsedCircuit

DEFAULT_TIMING_NS = {"sx": 25.0, "x": 50.0, "cz": 40.0, "readout": 1000.0}
DEFAULT_PARAMS = {"f1q": 0.9992, "fcz": 0.992, "fro": 0.985, "t1": 60.0, "t2": 15.0, "t2s": 5.0}
NATIVE_GATES = {"rz", "sx", "x", "cz"}

IBM_FALCON_27_COUPLING = [
    [0, 1], [1, 2], [1, 4], [2, 3], [3, 5], [4, 7], [5, 8], [6, 7],
    [7, 10], [8, 9], [8, 11], [10, 12], [11, 14], [12, 13], [12, 15],
    [13, 14], [14, 16], [15, 18], [16, 19], [17, 18], [18, 21],
    [19, 20], [19, 22], [21, 23], [22, 25], [23, 24], [24, 25], [25, 26],
]


def make_grid(rows: int, cols: int) -> dict[str, Any]:
    edges = [[r * cols + c, r * cols + c + 1] for r in range(rows) for c in range(cols - 1)]
    edges += [[r * cols + c, (r + 1) * cols + c] for r in range(rows - 1) for c in range(cols)]
    coords = [[float(c), float(r)] for r in range(rows) for c in range(cols)]
    return {
        "id": f"sc-grid-{rows}x{cols}",
        "name": f"Superconducting Grid {rows}x{cols}",
        "qubits": rows * cols,
        "coupling": sorted(sorted(e) for e in edges),
        "coords": coords,
        "timing": dict(DEFAULT_TIMING_NS),
        "params": dict(DEFAULT_PARAMS),
    }


def make_honeycomb(rows: int = 4, cols: int = 7) -> dict[str, Any]:
    edges = [[r * cols + c, r * cols + c + 1] for r in range(rows) for c in range(cols - 1)]
    edges += [
        [r * cols + c, (r + 1) * cols + c]
        for r in range(rows - 1)
        for c in range(cols)
        if (r + c) % 2 == 0
    ]
    half = math.sqrt(3.0) / 2.0
    coords = [
        [round(c * half, 3), 1.5 * r + (0.25 if (r + c) % 2 == 0 else -0.25)]
        for r in range(rows)
        for c in range(cols)
    ]
    return {
        "id": f"sc-hex-{rows * cols}",
        "name": f"Superconducting Honeycomb {rows}x{cols} (degree <= 3)",
        "qubits": rows * cols,
        "coupling": sorted(sorted(e) for e in edges),
        "coords": coords,
        "timing": dict(DEFAULT_TIMING_NS),
        "params": dict(DEFAULT_PARAMS),
    }


def make_ibm_falcon_27() -> dict[str, Any]:
    return {
        "id": "ibm-falcon-27",
        "name": "IBM Falcon 27 Heavy-Hex (ibmq_montreal topology)",
        "qubits": 27,
        "coupling": [sorted(e) for e in IBM_FALCON_27_COUPLING],
        "timing": dict(DEFAULT_TIMING_NS),
        "params": dict(DEFAULT_PARAMS),
    }


def idle_process_fidelity(dt_ns: float, t1_us: float, t2s_us: float) -> float:
    """Thermal-relaxation idle window process fidelity over `dt_ns` nanoseconds."""
    t_us = dt_ns / 1000.0
    return (1.0 + math.exp(-t_us / t1_us) + 2.0 * math.exp(-t_us / t2s_us)) / 4.0


def evaluate_sc_circuit(
    circ: ParsedCircuit,
    spec: dict[str, Any],
    *,
    allowed_gates: set[str] | None = None,
    include_readout: bool = False,
) -> dict[str, Any]:
    """Validate hardware coupling & gate basis, run ASAP pulse scheduling, and compute
    VisualQuantumStudio's analytical survival fidelity F = F_1q * F_2q * F_idle * F_ro.
    """
    n_hw = int(spec["qubits"])
    if circ.num_qubits > n_hw:
        raise ValueError(f"Circuit uses {circ.num_qubits} qubits, exceeding hardware capacity ({n_hw})")

    allowed = allowed_gates if allowed_gates is not None else NATIVE_GATES
    edge_set = {tuple(sorted(e)) for e in spec["coupling"]}
    timing = {**DEFAULT_TIMING_NS, **(spec.get("timing") or {})}
    params = {**DEFAULT_PARAMS, **(spec.get("params") or {})}
    t1 = float(params["t1"])
    t2 = min(float(params["t2"]), 2.0 * t1)
    t2s = min(float(params["t2s"]), t2)

    avail: dict[int, float] = {}
    pulses: list[dict[str, Any]] = []
    two_q_count = 0
    one_q_physical = 0

    for idx, op in enumerate(circ.ops):
        g = op.name
        if g == "barrier":
            t_sync = max((avail.get(q, 0.0) for q in op.qubits), default=0.0)
            for q in op.qubits:
                if q in avail:
                    avail[q] = t_sync
            continue
        if g == "measure":
            continue
        if g == "reset":
            raise ValueError("Mid-circuit reset not allowed in unitary superconducting schedule")
        if g not in allowed:
            raise ValueError(
                f"Op #{idx} uses disallowed gate {g!r}; allowed basis is {sorted(allowed)}"
            )
        if len(op.qubits) == 2:
            pair = tuple(sorted(op.qubits))
            if pair not in edge_set:
                raise ValueError(
                    f"Op #{idx} ({g} on {op.qubits}) violates hardware coupling graph!"
                )
            dur = float(timing.get("cz", 40.0)) if g != "swap" else 3.0 * float(timing.get("cz", 40.0))
            t0 = max(avail.get(q, 0.0) for q in op.qubits)
            pulses.append({"k": g, "qubits": op.qubits, "t0": t0, "dur": dur})
            for q in op.qubits:
                avail[q] = t0 + dur
            two_q_count += 3 if g == "swap" else 1
        elif len(op.qubits) == 1:
            q = op.qubits[0]
            if g in ("rz", "p", "u1", "z", "s", "sdg", "t", "tdg"):
                # Virtual-Z frame update (0 ns physical pulse duration)
                pulses.append({"k": "vz", "qubits": (q,), "t0": avail.get(q, 0.0), "dur": 0.0})
                avail.setdefault(q, 0.0)
            else:
                dur = float(timing.get("x" if g in ("x", "y") else "sx", 25.0))
                t0 = avail.get(q, 0.0)
                pulses.append({"k": g, "qubits": (q,), "t0": t0, "dur": dur})
                avail[q] = t0 + dur
                one_q_physical += 1
        else:
            raise ValueError(f"Unsupported multi-qubit gate {g!r} on {len(op.qubits)} qubits")

    used = sorted(avail)
    idle_windows = []
    for q in used:
        occ = sorted(
            (p["t0"], p["t0"] + p["dur"])
            for p in pulses
            if p["dur"] > 0.0 and q in p["qubits"]
        )
        for (_, t_end), (t_start, _) in zip(occ, occ[1:]):
            if t_start - t_end > 1e-9:
                idle_windows.append({"q": q, "t0": t_end, "t1": t_start, "dt_ns": t_start - t_end})

    f_1q = float(params["f1q"]) ** one_q_physical
    f_2q = float(params["fcz"]) ** two_q_count
    f_idle = 1.0
    for w in idle_windows:
        f_idle *= idle_process_fidelity(w["dt_ns"], t1, t2s)
    f_ro = (float(params["fro"]) ** len(used)) if include_readout else 1.0
    total_fidelity = f_1q * f_2q * f_idle * f_ro

    return {
        "used_qubits": used,
        "num_used_qubits": len(used),
        "one_q_pulses": one_q_physical,
        "two_q_gates": two_q_count,
        "duration_ns": round(max(avail.values(), default=0.0), 3),
        "idle_windows_count": len(idle_windows),
        "total_idle_ns": round(sum(w["dt_ns"] for w in idle_windows), 3),
        "factors": {
            "f_1q": round(f_1q, 8),
            "f_2q": round(f_2q, 8),
            "f_idle": round(f_idle, 8),
            "f_ro": round(f_ro, 8),
        },
        "fidelity": float(total_fidelity),
    }
