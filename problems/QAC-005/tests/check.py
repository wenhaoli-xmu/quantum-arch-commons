#!/usr/bin/env python3
from __future__ import annotations

import itertools
import json
import math
from pathlib import Path
import sys

import numpy as np


def main() -> int:
    if len(sys.argv) < 2:
        print(json.dumps({"valid": False, "error": "Usage: check.py <submission_dir>"}))
        return 1
    sub_dir = Path(sys.argv[1])
    PKG_ROOT = Path(__file__).resolve().parent.parent
    spec = json.loads((PKG_ROOT / "files/docking_3hac.json").read_text(encoding="utf-8"))
    task = json.loads((PKG_ROOT / "task.json").read_text(encoding="utf-8"))

    if (sub_dir / "circuit.qasm").is_file() and not (sub_dir / "submission.json").is_file():
        print(json.dumps({
            "valid": False,
            "exploit_detected": True,
            "error": "Static fixed-wire QASM rejected: submission must be a vertex-permutation-invariant QAOA schedule (submission.json)",
        }))
        return 0

    sub_file = sub_dir / "submission.json"
    if not sub_file.is_file():
        print(json.dumps({"valid": False, "error": "Missing submission.json"}))
        return 0

    try:
        schedule = json.loads(sub_file.read_text(encoding="utf-8"))
        forbidden = {"bitstring", "hardcode", "qubits", "x_gates", "target_clique"}
        if forbidden & set(schedule.keys()):
            print(json.dumps({"valid": False, "exploit_detected": True, "error": "Forbidden hardcoded vertex fields in submission.json"}))
            return 0
        layers = schedule.get("layers")
        if not isinstance(layers, list) or not (1 <= len(layers) <= int(spec["max_layers"])):
            raise ValueError(f"layers must contain between 1 and {spec['max_layers']} QAOA layers")

        n = int(spec["qubits"])
        w_base = np.array(spec["weights"], dtype=float)
        A_base = np.array(spec["adjacency"], dtype=int)
        P = float(spec["penalty"])
        opt_set = set(spec["optimal_clique"])
        perms = [
            list(range(n)),
            [3, 7, 0, 5, 1, 6, 2, 4],
            [7, 6, 5, 4, 3, 2, 1, 0],
            [2, 5, 1, 7, 4, 0, 6, 3],
        ]
        probs = []
        for perm in perms:
            w = w_base[perm]
            A = A_base[np.ix_(perm, perm)]
            energies = np.zeros(1 << n, dtype=float)
            t_idx = 0
            for idx in range(1 << n):
                sel = [q for q in range(n) if (idx >> (n - 1 - q)) & 1]
                non_edges = sum(1 for a, b in itertools.combinations(sel, 2) if A[a, b] == 0)
                energies[idx] = -sum(w[q] for q in sel) + P * non_edges
                if {perm[q] for q in sel} == opt_set:
                    t_idx = idx
            psi = np.ones(1 << n, dtype=np.complex128) / math.sqrt(1 << n)
            for layer in layers:
                if set(layer.keys()) - {"gamma", "beta"}:
                    raise ValueError(f"Only vertex-symmetric (gamma, beta) keys allowed in layer; got {list(layer.keys())}")
                gamma, beta = float(layer["gamma"]), float(layer["beta"])
                if not (math.isfinite(gamma) and math.isfinite(beta)):
                    raise ValueError("Non-finite QAOA angle")
                psi = psi * np.exp(-1j * gamma * energies)
                c, s = math.cos(beta), -1j * math.sin(beta)
                rx_m = np.array([[c, s], [s, c]], dtype=np.complex128)
                t = psi.reshape((2,) * n)
                for axis in range(n):
                    t = np.moveaxis(np.tensordot(rx_m, t, axes=((1,), (axis,))), 0, axis)
                psi = t.reshape(-1)
            probs.append(float(abs(psi[t_idx]) ** 2))
    except Exception as exc:
        print(json.dumps({"valid": False, "error": str(exc)}))
        return 0

    if max(probs) - min(probs) > 1e-8:
        print(json.dumps({"valid": False, "exploit_detected": True, "error": "Vertex-permutation invariance check failed"}))
        return 0

    score = round(float(np.mean(probs)), 6)
    baseline = float(task["baseline_record"])
    beats = score > baseline + 1e-6
    ms_hit = None
    for ms in task["milestones"]:
        if score >= float(ms["threshold"]):
            ms_hit = ms["id"]
    level = "A" if ms_hit == "M3" else ("B" if beats else "C")

    print(json.dumps({
        "valid": True,
        "problem": "QAC-005",
        "score": score,
        "metric": "optimal_clique_probability",
        "beats_record": beats,
        "milestone": ms_hit,
        "level": level,
        "num_layers": len(layers),
        "permutation_variance": float(np.var(probs)),
    }))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
