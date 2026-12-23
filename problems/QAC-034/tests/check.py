#!/usr/bin/env python3
from __future__ import annotations
import json, math, sys
from pathlib import Path
import numpy as np

PKG_ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    if len(sys.argv) < 2:
        print(json.dumps({"valid": False, "error": "Usage: check.py <submission_dir>"}))
        return 1
    sub_dir = Path(sys.argv[1])
    model = json.loads((PKG_ROOT / "files/ising_model.json").read_text(encoding="utf-8"))
    task = json.loads((PKG_ROOT / "task.json").read_text(encoding="utf-8"))

    if (sub_dir / "circuit.qasm").is_file() and not (sub_dir / "submission.json").is_file():
        print(json.dumps({
            "valid": False,
            "exploit_detected": True,
            "error": "Static fixed-wire QASM rejected: must submit vertex-permutation-invariant QAOA schedule",
        }))
        return 0

    sub_file = sub_dir / "submission.json"
    if not sub_file.is_file():
        print(json.dumps({"valid": False, "error": "Missing submission.json"}))
        return 0

    try:
        sched = json.loads(sub_file.read_text(encoding="utf-8"))
        forbidden = {"bitstring", "hardcode", "qubits", "x_gates", "target_clique", "ground_bits"}
        if forbidden & set(sched.keys()):
            print(json.dumps({"valid": False, "exploit_detected": True, "error": "Forbidden hardcoded vertex fields"}))
            return 0
        layers = sched.get("layers")
        max_p = int(model.get("max_layers", 4))
        if not isinstance(layers, list) or not (1 <= len(layers) <= max_p):
            raise ValueError(f"layers must contain 1..{max_p} items")

        n = int(model["num_qubits"])
        e0 = float(model.get("e0", 0.0))
        h_base = np.asarray(model["h"], dtype=float)
        J_base = np.zeros((n, n), dtype=float)
        for u, v, j_uv in model["edges"]:
            J_base[int(u), int(v)] = float(j_uv)
            J_base[int(v), int(u)] = float(j_uv)

        rng = np.random.default_rng(202600 + n)
        perms = [list(range(n)), list(reversed(range(n)))] + [list(rng.permutation(n)) for _ in range(2)]
        probs = []
        idx_all = np.arange(1 << n, dtype=np.int64)
        bits_mat = ((idx_all[:, None] >> np.arange(n - 1, -1, -1)) & 1).astype(float)
        z_mat = 1.0 - 2.0 * bits_mat

        for perm in perms:
            h = h_base[perm]
            J = J_base[np.ix_(perm, perm)]
            energies = e0 + z_mat @ h + 0.5 * np.einsum("bi,ij,bj->b", z_mat, J, z_mat)
            e_min = float(np.min(energies))
            opt_idx = np.flatnonzero(np.abs(energies - e_min) <= 1e-7)

            psi = np.ones(1 << n, dtype=np.complex128) / math.sqrt(1 << n)
            for layer in layers:
                if set(layer.keys()) - {"gamma", "beta"}:
                    raise ValueError(f"Invalid layer keys: {list(layer.keys())}")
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
            probs.append(float(np.sum(np.abs(psi[opt_idx]) ** 2)))
    except Exception as exc:
        print(json.dumps({"valid": False, "error": str(exc)}))
        return 0

    if max(probs) - min(probs) > 1e-8:
        print(json.dumps({"valid": False, "exploit_detected": True, "error": "Permutation invariance violated"}))
        return 0

    score = round(float(np.mean(probs)), 6)
    baseline = float(task["baseline_record"])
    beats = score > baseline + 1e-6
    ms_hit = None
    for ms in task["milestones"]:
        if score >= float(ms["threshold"]) - 1e-9:
            ms_hit = ms["id"]
    level = "A" if ms_hit == "M3" else ("B" if beats else "C")
    print(json.dumps({
        "valid": True,
        "problem": task["id"],
        "score": score,
        "metric": "ground_state_probability",
        "beats_record": beats,
        "milestone": ms_hit,
        "level": level,
        "num_layers": len(layers),
    }))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
