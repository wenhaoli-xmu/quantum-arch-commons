#!/usr/bin/env python3
from __future__ import annotations

import json
from pathlib import Path
import sys

import numpy as np

PKG_ROOT = Path(__file__).resolve().parent.parent
for cand in (PKG_ROOT, PKG_ROOT.parent.parent):
    if (cand / "qac").is_dir():
        sys.path.insert(0, str(cand))
        break

from qac.qasm import circuit_stats, expectation_value, parse_pauli_hamiltonian, parse_qasm, simulate_statevector

SECTOR_INDICES = [3, 6, 9, 12]


def main() -> int:
    if len(sys.argv) < 2:
        print(json.dumps({"valid": False, "error": "Usage: check.py <submission_dir>"}))
        return 1
    sub_dir = Path(sys.argv[1])
    qasm_file = sub_dir / "circuit.qasm"
    if not qasm_file.is_file():
        print(json.dumps({"valid": False, "error": "Missing circuit.qasm"}))
        return 0

    terms = parse_pauli_hamiltonian((PKG_ROOT / "files/lih_observable.txt").read_text(encoding="utf-8"))
    ref = json.loads((PKG_ROOT / "files/lih_reference_values.json").read_text(encoding="utf-8"))
    task = json.loads((PKG_ROOT / "task.json").read_text(encoding="utf-8"))

    try:
        circ = parse_qasm(qasm_file.read_text(encoding="utf-8"))
        if circ.num_qubits != 4:
            raise ValueError(f"Circuit must declare exactly 4 qubits (got {circ.num_qubits})")
        for idx, op in enumerate(circ.ops):
            if op.name in ("barrier", "measure"):
                continue
            if op.name == "reset" or len(op.qubits) > 2:
                raise ValueError(f"Disallowed op {op.name!r} at #{idx}")
            if len(op.qubits) == 2 and abs(op.qubits[0] - op.qubits[1]) != 1:
                raise ValueError(f"Op #{idx} on {op.qubits} violates linear-chain 0-1-2-3 connectivity")
        state = simulate_statevector(circ, ignore_measurements=True)
        energy = expectation_value(state, terms)
    except Exception as exc:
        print(json.dumps({"valid": False, "error": str(exc)}))
        return 0

    flat = state.reshape(-1)
    sector_prob = float(np.sum(np.abs(flat[SECTOR_INDICES]) ** 2))
    if sector_prob < 1.0 - 1e-6:
        print(json.dumps({
            "valid": False,
            "error": f"Particle/spin sector symmetry violated: sector_prob={sector_prob:.8f} < 0.999999",
        }))
        return 0

    exact_e = float(ref["e_exact_active_space_ha"])
    err_ha = abs(energy - exact_e)
    tol_ha = float(ref["required_accuracy_ha"])
    if err_ha > tol_ha:
        print(json.dumps({
            "valid": False,
            "error": f"Energy error {err_ha:.3e} Ha exceeds threshold {tol_ha:.1e} Ha (E={energy:.8f})",
            "energy_ha": energy,
        }))
        return 0

    stats = circuit_stats(circ)
    score = int(stats["two_qubit_gates"])
    baseline = int(task["baseline_record"])
    beats = score < baseline
    ms_hit = None
    for ms in task["milestones"]:
        if score <= int(ms["threshold"]):
            ms_hit = ms["id"]
    level = "A" if ms_hit == "M3" else ("B" if beats else "C")

    print(json.dumps({
        "valid": True,
        "problem": "QAC-004",
        "score": score,
        "metric": "two_qubit_gates",
        "beats_record": beats,
        "milestone": ms_hit,
        "level": level,
        "energy_ha": round(energy, 10),
        "energy_error_ha": float(f"{err_ha:.3e}"),
        "depth": stats["depth"],
    }))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
