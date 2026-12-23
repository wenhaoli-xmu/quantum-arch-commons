#!/usr/bin/env python3
from __future__ import annotations
import json, sys
from pathlib import Path
import numpy as np

PKG_ROOT = Path(__file__).resolve().parent.parent
for cand in (PKG_ROOT, PKG_ROOT.parent.parent):
    if (cand / "qac").is_dir():
        sys.path.insert(0, str(cand))
        break

from qac.qasm import _apply_unitary_tensor, circuit_stats, gate_matrix, parse_qasm, simulate_statevector


def main() -> int:
    if len(sys.argv) < 2:
        print(json.dumps({"valid": False, "error": "Usage: check.py <submission_dir>"}))
        return 1
    sub_dir = Path(sys.argv[1])
    qasm_file = sub_dir / "circuit.qasm"
    meta_file = sub_dir / "submission.json"
    if not qasm_file.is_file() or not meta_file.is_file():
        print(json.dumps({"valid": False, "error": "Requires circuit.qasm and submission.json"}))
        return 0

    qec = json.loads((PKG_ROOT / "files/qec_spec.json").read_text(encoding="utf-8"))
    hw = json.loads((PKG_ROOT / "files/hardware.json").read_text(encoding="utf-8"))
    task = json.loads((PKG_ROOT / "task.json").read_text(encoding="utf-8"))
    meta = json.loads(meta_file.read_text(encoding="utf-8"))

    nd = int(qec["num_data"])
    na = int(qec["num_ancilla"])
    z_checks = qec["z_checks"]
    x_checks = qec["x_checks"]
    init_d = meta.get("initial_data", [])
    init_a = meta.get("initial_ancilla", [])
    fin_d = meta.get("final_data", init_d)
    fin_a = meta.get("final_ancilla", init_a)

    if len(init_d) != nd or len(init_a) != na or len(fin_d) != nd or len(fin_a) != na:
        print(json.dumps({"valid": False, "error": f"Layouts must map {nd} data and {na} ancilla qubits"}))
        return 0
    if len(set(init_d + init_a)) != nd + na or len(set(fin_d + fin_a)) != nd + na:
        print(json.dumps({"valid": False, "error": "Duplicate physical qubits in layout"}))
        return 0

    try:
        circ = parse_qasm(qasm_file.read_text(encoding="utf-8"))
    except Exception as exc:
        print(json.dumps({"valid": False, "error": str(exc)}))
        return 0

    n_hw = int(hw["qubits"])
    edge_set = {tuple(sorted(e)) for e in hw["coupling"]}
    allowed = {"h", "x", "y", "z", "s", "sdg", "sx", "rz", "rx", "ry", "cx", "cz"}
    touched = set(init_d + init_a + fin_d + fin_a)
    for idx, op in enumerate(circ.ops):
        if op.name in ("barrier", "measure"):
            continue
        if op.name not in allowed:
            print(json.dumps({"valid": False, "error": f"Disallowed gate {op.name!r} at op #{idx}"}))
            return 0
        if any(not (0 <= q < n_hw) for q in op.qubits):
            print(json.dumps({"valid": False, "error": f"Qubit out of range at op #{idx}"}))
            return 0
        if len(op.qubits) == 2 and tuple(sorted(op.qubits)) not in edge_set:
            print(json.dumps({"valid": False, "error": f"Coupling violation at op #{idx}: {op.qubits}"}))
            return 0
        touched.update(op.qubits)

    active_phys = sorted(touched)
    if len(active_phys) > 16:
        print(json.dumps({"valid": False, "error": f"Circuit touches {len(active_phys)} > 16 physical qubits"}))
        return 0
    qmap = {p: i for i, p in enumerate(active_phys)}
    m = len(active_phys)

    ref_states = [simulate_statevector(parse_qasm(qasm_s)) for qasm_s in qec["logical_test_states_qasm"]]

    def run_on(data_st: np.ndarray, f_gate: str | None = None, f_dq: int = -1) -> np.ndarray:
        st = data_st.copy()
        if f_gate is not None:
            st = _apply_unitary_tensor(st, gate_matrix(f_gate), (f_dq,), nd)
        d_axes = [qmap[p] for p in init_d]
        o_axes = [i for i in range(m) if i not in d_axes]
        perm_inv = np.argsort(d_axes + o_axes)
        pad = np.zeros((2**nd, 2 ** (m - nd)), dtype=np.complex128)
        pad[:, 0] = st.reshape(-1)
        full = np.transpose(pad.reshape((2,) * m), perm_inv)
        for op in circ.ops:
            if op.name in ("barrier", "measure"):
                continue
            full = _apply_unitary_tensor(full, gate_matrix(op.name, op.params), tuple(qmap[q] for q in op.qubits), m)
        return full

    def verify_out(full: np.ndarray, exp_syn: tuple[int, ...], ref_st: np.ndarray | None = None) -> tuple[bool, str]:
        fd_ax = [qmap[p] for p in fin_d]
        fa_ax = [qmap[p] for p in fin_a]
        ex_ax = [i for i in range(m) if i not in fd_ax and i not in fa_ax]
        reord = np.transpose(full, fd_ax + fa_ax + ex_ax).reshape((2**nd, 2**na, 2 ** len(ex_ax)))
        s_idx = int("".join(map(str, exp_syn)), 2)
        prob = float(np.sum(np.abs(reord[:, s_idx, 0]) ** 2))
        if prob < 1.0 - 1e-6:
            return False, f"Expected syndrome {exp_syn} with prob 1.0, got {prob:.6f}"
        if ref_st is not None:
            fid = float(abs(np.vdot(ref_st.reshape(-1), reord[:, s_idx, 0])) ** 2)
            if fid < 1.0 - 1e-6:
                return False, f"Codespace state distorted (fidelity={fid:.8f})"
        return True, "OK"

    zero_syn = (0,) * na
    for idx_s, rst in enumerate(ref_states):
        ok, msg = verify_out(run_on(rst), zero_syn, ref_st=rst)
        if not ok:
            print(json.dumps({"valid": False, "error": f"Fault-free logical state #{idx_s} failed: {msg}"}))
            return 0

    nz = len(z_checks)
    nx = len(x_checks)
    if nz > 0:
        for dq in range(nd):
            syn = tuple(1 if dq in z_checks[k] else 0 for k in range(nz)) + (0,) * nx
            ok, msg = verify_out(run_on(ref_states[0], "x", dq), syn)
            if not ok:
                print(json.dumps({"valid": False, "error": f"X-fault on data[{dq}] failed: {msg}"}))
                return 0
    if nx > 0:
        ref_x = ref_states[-1]
        for dq in range(nd):
            syn = (0,) * nz + tuple(1 if dq in x_checks[k] else 0 for k in range(nx))
            ok, msg = verify_out(run_on(ref_x, "z", dq), syn)
            if not ok:
                print(json.dumps({"valid": False, "error": f"Z-fault on data[{dq}] failed: {msg}"}))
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
        "problem": task["id"],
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
