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

from qac.qasm import GateOp, ParsedCircuit, _apply_unitary_tensor, circuit_stats, gate_matrix, parse_qasm

STEANE_SETS = [[0, 2, 4, 6], [1, 2, 5, 6], [3, 4, 5, 6]]
STEANE_PIV = [0, 1, 3]


def prepare_steane_logical_state(plus: bool = False) -> np.ndarray:
    ops: list[GateOp] = []
    for k, st in enumerate(STEANE_SETS):
        piv = STEANE_PIV[k]
        ops.append(GateOp("h", (piv,)))
        for q in st:
            if q != piv:
                ops.append(GateOp("cx", (piv, q)))
    if plus:
        for q in range(7):
            ops.append(GateOp("h", (q,)))
    c = ParsedCircuit(num_qubits=7, ops=ops)
    state = np.zeros((2,) * 7, dtype=np.complex128)
    state[(0,) * 7] = 1.0
    for op in c.ops:
        state = _apply_unitary_tensor(state, gate_matrix(op.name, op.params), op.qubits, 7)
    return state


def main() -> int:
    if len(sys.argv) < 2:
        print(json.dumps({"valid": False, "error": "Usage: check.py <submission_dir>"}))
        return 1
    sub_dir = Path(sys.argv[1])
    qasm_file = sub_dir / "circuit.qasm"
    meta_file = sub_dir / "submission.json"
    if not qasm_file.is_file() or not meta_file.is_file():
        print(json.dumps({"valid": False, "error": "Submission requires circuit.qasm and submission.json"}))
        return 0

    hw = json.loads((PKG_ROOT / "files/hardware_honeycomb_28.json").read_text(encoding="utf-8"))
    task = json.loads((PKG_ROOT / "task.json").read_text(encoding="utf-8"))
    meta = json.loads(meta_file.read_text(encoding="utf-8"))

    init_d = meta.get("initial_data", [])
    init_a = meta.get("initial_ancilla", [])
    fin_d = meta.get("final_data", init_d)
    fin_a = meta.get("final_ancilla", init_a)

    if len(init_d) != 7 or len(init_a) != 6 or len(fin_d) != 7 or len(fin_a) != 6:
        print(json.dumps({"valid": False, "error": "Layouts must specify 7 data and 6 ancilla physical qubits"}))
        return 0
    if len(set(init_d + init_a)) != 13 or len(set(fin_d + fin_a)) != 13:
        print(json.dumps({"valid": False, "error": "Overlapping data/ancilla physical qubits in layout"}))
        return 0

    try:
        circ = parse_qasm(qasm_file.read_text(encoding="utf-8"))
    except Exception as exc:
        print(json.dumps({"valid": False, "error": f"QASM parse error: {exc}"}))
        return 0

    edge_set = {tuple(sorted(e)) for e in hw["coupling"]}
    allowed = {"h", "x", "y", "z", "s", "sdg", "sx", "rz", "rx", "ry", "cx", "cz"}
    touched = set(init_d + init_a + fin_d + fin_a)
    for idx, op in enumerate(circ.ops):
        if op.name in ("barrier", "measure"):
            continue
        if op.name not in allowed:
            print(json.dumps({"valid": False, "error": f"Disallowed gate {op.name!r} at op #{idx} (decompose swap into 3 cx)"}))
            return 0
        if any(not (0 <= q < 28) for q in op.qubits):
            print(json.dumps({"valid": False, "error": f"Qubit out of range [0, 27] at op #{idx}"}))
            return 0
        if len(op.qubits) == 2 and tuple(sorted(op.qubits)) not in edge_set:
            print(json.dumps({"valid": False, "error": f"Coupling violation at op #{idx}: {op.qubits} not on Honeycomb-28"}))
            return 0
        touched.update(op.qubits)

    active_phys = sorted(touched)
    if len(active_phys) > 18:
        print(json.dumps({"valid": False, "error": f"Circuit touches {len(active_phys)} > 18 physical qubits"}))
        return 0
    qmap = {p: i for i, p in enumerate(active_phys)}
    m = len(active_phys)

    psi_0L = prepare_steane_logical_state(plus=False)
    psi_pL = prepare_steane_logical_state(plus=True)

    def run_on_data_state(data_state: np.ndarray, fault_gate: str | None = None, fault_dq: int = -1) -> np.ndarray:
        in_state = data_state.copy()
        if fault_gate is not None:
            in_state = _apply_unitary_tensor(in_state, gate_matrix(fault_gate), (fault_dq,), 7)
        d_axes = [qmap[p] for p in init_d]
        other_axes = [i for i in range(m) if i not in d_axes]
        perm_inv = np.argsort(d_axes + other_axes)
        padded = np.zeros((2**7, 2 ** (m - 7)), dtype=np.complex128)
        padded[:, 0] = in_state.reshape(-1)
        full = np.transpose(padded.reshape((2,) * m), perm_inv)
        for op in circ.ops:
            if op.name in ("barrier", "measure"):
                continue
            full = _apply_unitary_tensor(full, gate_matrix(op.name, op.params), tuple(qmap[q] for q in op.qubits), m)
        return full

    def check_outcome(full: np.ndarray, expected_syn: tuple[int, ...], ref_data: np.ndarray | None = None) -> tuple[bool, str]:
        fd_axes = [qmap[p] for p in fin_d]
        fa_axes = [qmap[p] for p in fin_a]
        extra_axes = [i for i in range(m) if i not in fd_axes and i not in fa_axes]
        reordered = np.transpose(full, fd_axes + fa_axes + extra_axes).reshape((2**7, 2**6, 2 ** len(extra_axes)))
        syn_idx = int("".join(map(str, expected_syn)), 2)
        prob_syn = float(np.sum(np.abs(reordered[:, syn_idx, 0]) ** 2))
        if prob_syn < 1.0 - 1e-6:
            return False, f"Expected syndrome {expected_syn} with prob 1.0, got {prob_syn:.6f}"
        if ref_data is not None:
            out_data = reordered[:, syn_idx, 0]
            fid = float(abs(np.vdot(ref_data.reshape(-1), out_data)) ** 2)
            if fid < 1.0 - 1e-6:
                return False, f"Logical codespace distorted (fidelity={fid:.8f})"
        return True, "OK"

    ok0, msg0 = check_outcome(run_on_data_state(psi_0L), (0, 0, 0, 0, 0, 0), ref_data=psi_0L)
    if not ok0:
        print(json.dumps({"valid": False, "error": f"Fault-free |0_L> failed: {msg0}"}))
        return 0
    okp, msgp = check_outcome(run_on_data_state(psi_pL), (0, 0, 0, 0, 0, 0), ref_data=psi_pL)
    if not okp:
        print(json.dumps({"valid": False, "error": f"Fault-free |+_L> failed: {msgp}"}))
        return 0

    for dq in range(7):
        z_syn = tuple(1 if dq in STEANE_SETS[k] else 0 for k in range(3)) + (0, 0, 0)
        ok_x, msg_x = check_outcome(run_on_data_state(psi_0L, "x", dq), z_syn)
        if not ok_x:
            print(json.dumps({"valid": False, "error": f"X-fault on data[{dq}] failed: {msg_x}"}))
            return 0
        x_syn = (0, 0, 0) + tuple(1 if dq in STEANE_SETS[k] else 0 for k in range(3))
        ok_z, msg_z = check_outcome(run_on_data_state(psi_pL, "z", dq), x_syn)
        if not ok_z:
            print(json.dumps({"valid": False, "error": f"Z-fault on data[{dq}] failed: {msg_z}"}))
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
        "problem": "QAC-003",
        "score": score,
        "metric": "two_qubit_gates",
        "beats_record": beats,
        "milestone": ms_hit,
        "level": level,
        "depth_2q": stats["depth_2q"],
        "active_physical_qubits": len(active_phys),
    }))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
