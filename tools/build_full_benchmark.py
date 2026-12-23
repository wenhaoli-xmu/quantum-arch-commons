#!/usr/bin/env python3
"""Deterministically build the full 40-task QuantumArch-Bench & Commons suite
(`QAC-001` .. `QAC-040`) directly from VisualQuantumStudio's hardware topologies,
neutral-atom zoned layouts, QEC codes, and Chemistry/Biomed/Finance models.
"""
from __future__ import annotations

import itertools
import json
import math
from pathlib import Path
import shutil
import sys
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from qac.intake import run_isolated_checker
from qac.qasm import _PAULI_MATS, parse_pauli_hamiltonian
from qac.sc_arch import DEFAULT_PARAMS, DEFAULT_TIMING_NS, make_grid, make_honeycomb
from qac.solvers import baseline_solve_task, codesign_solve_task

PROBLEMS_DIR = ROOT / "problems"


def write_json(p: Path, obj: Any) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


# ==============================================================================
# Circuit generators matching VisualQuantumStudio `catalog.py` & `builders.py`
# ==============================================================================
HDR = 'OPENQASM 2.0;\ninclude "qelib1.inc";\n'


def gen_ghz(n: int) -> str:
    return HDR + f"qreg q[{n}];\nh q[0];\n" + "".join(f"cx q[{i}],q[{i + 1}];\n" for i in range(n - 1))


def gen_qft(n: int) -> str:
    s = HDR + f"qreg q[{n}];\n"
    for t in reversed(range(n)):
        s += f"h q[{t}];\n"
        for c in reversed(range(t)):
            s += f"cp(pi/{2 ** (t - c)}) q[{c}],q[{t}];\n"
    for i in range(n // 2):
        s += f"swap q[{i}],q[{n - 1 - i}];\n"
    return s


def gen_qaoa_ring(n: int, p: int) -> str:
    s = HDR + f"qreg q[{n}];\n" + "".join(f"h q[{i}];\n" for i in range(n))
    for layer in range(p):
        gamma, beta = round(0.8 / (layer + 1), 3), round(0.6 / (layer + 1), 3)
        for par in (0, 1):
            s += "".join(f"rzz({gamma}) q[{i}],q[{(i + 1) % n}];\n" for i in range(par, n, 2) if i + 1 < n or n > 2)
        s += "".join(f"rx({beta}) q[{i}];\n" for i in range(n))
    return s


def gen_qpe(m: int, j: int = 5) -> str:
    j %= 1 << m
    s = HDR + f"qreg q[{m + 1}];\nx q[{m}];\n" + "".join(f"h q[{k}];\n" for k in range(m))
    s += "".join(f"cp(2*pi*{j}/{1 << (m - k)}) q[{k}],q[{m}];\n" for k in range(m))
    s += "".join(f"swap q[{i}],q[{m - 1 - i}];\n" for i in range(m // 2))
    for t in range(m):
        s += "".join(f"cp(-pi/{2 ** (t - c)}) q[{c}],q[{t}];\n" for c in range(t)) + f"h q[{t}];\n"
    return s


def gen_bv(n: int) -> str:
    m = n - 1
    sec = ("1011010" * (m // 7 + 1))[:m]
    s = HDR + f"qreg q[{n}];\nx q[{m}];\n" + "".join(f"h q[{i}];\n" for i in range(n))
    s += "".join(f"cx q[{i}],q[{m}];\n" for i in range(m) if sec[i] == "1")
    s += "".join(f"h q[{i}];\n" for i in range(m))
    return s


def gen_teleport(deg: int = 72) -> str:
    th = round(deg * math.pi / 180.0, 6)
    return (
        HDR
        + "qreg q[4];\n"
        + f"ry({th}) q[0];\nh q[1];\ncx q[1],q[3];\ncx q[0],q[1];\nh q[0];\ncx q[1],q[3];\ncz q[0],q[3];\n"
    )


def gen_rand_cliffordt(n: int, depth: int, seed: int = 7) -> str:
    rng = np.random.default_rng(seed)
    ones = ["h", "s", "sdg", "t", "tdg"]
    s = HDR + f"qreg q[{n}];\n"
    for _ in range(depth):
        for q in range(n):
            s += f"{rng.choice(ones)} q[{q}];\n"
        order = list(rng.permutation(n))
        for k in range(0, n - 1, 2):
            s += f"cx q[{order[k]}],q[{order[k + 1]}];\n"
    return s


def gen_full_ansatz(n: int, layers: int = 2, seed: int = 11) -> str:
    rng = np.random.default_rng(seed)
    s = HDR + f"qreg q[{n}];\n"
    for l in range(layers + 1):
        for g in ("ry", "rz"):
            for q in range(n):
                s += f"{g}({round(float(rng.uniform(-math.pi, math.pi)), 4)}) q[{q}];\n"
        if l < layers:
            for a in range(n):
                for b in range(a + 1, n):
                    s += f"cx q[{a}],q[{b}];\n"
    return s


# ==============================================================================
# Reusable standalone `check.py` templates per Task Family
# ==============================================================================
CHECK_SC_ROUTING = r'''#!/usr/bin/env python3
from __future__ import annotations
import json, sys
from pathlib import Path

PKG_ROOT = Path(__file__).resolve().parent.parent
for cand in (PKG_ROOT, PKG_ROOT.parent.parent):
    if (cand / "qac").is_dir():
        sys.path.insert(0, str(cand))
        break

from qac.qasm import check_routed_unitary_equivalence, parse_qasm
from qac.sc_arch import NATIVE_GATES, evaluate_sc_circuit


def main() -> int:
    if len(sys.argv) < 2:
        print(json.dumps({"valid": False, "error": "Usage: check.py <submission_dir>"}))
        return 1
    sub_dir = Path(sys.argv[1])
    qasm_file = sub_dir / "circuit.qasm"
    meta_file = sub_dir / "submission.json"
    if not qasm_file.is_file():
        print(json.dumps({"valid": False, "error": "Missing circuit.qasm"}))
        return 0

    task = json.loads((PKG_ROOT / "task.json").read_text(encoding="utf-8"))
    target = parse_qasm((PKG_ROOT / "files/target.qasm").read_text(encoding="utf-8"))
    hw = json.loads((PKG_ROOT / "files/hardware.json").read_text(encoding="utf-8"))
    meta = json.loads(meta_file.read_text(encoding="utf-8")) if meta_file.is_file() else {}
    init_l = meta.get("initial_layout", list(range(target.num_qubits)))
    fin_l = meta.get("final_layout", init_l)

    try:
        routed = parse_qasm(qasm_file.read_text(encoding="utf-8"))
        sc_m = evaluate_sc_circuit(routed, hw, allowed_gates=NATIVE_GATES, include_readout=False)
        eq_ok, proc_fid, msg = check_routed_unitary_equivalence(target, routed, init_l, fin_l, tol=1e-7)
    except Exception as exc:
        print(json.dumps({"valid": False, "error": str(exc)}))
        return 0

    if not eq_ok:
        print(json.dumps({"valid": False, "error": f"Unitary equivalence failed: {msg}", "process_fidelity": proc_fid}))
        return 0

    score = round(sc_m["fidelity"], 6)
    baseline = float(task["baseline_record"])
    beats = score > baseline + 1e-6
    ms_hit = None
    for m in task["milestones"]:
        if score >= float(m["threshold"]) - 1e-9:
            ms_hit = m["id"]
    level = "A" if ms_hit == "M3" else ("B" if beats else "C")
    print(json.dumps({
        "valid": True,
        "problem": task["id"],
        "score": score,
        "metric": "survival_fidelity",
        "beats_record": beats,
        "milestone": ms_hit,
        "level": level,
        "cz_gates": sc_m["two_q_gates"],
        "duration_ns": sc_m["duration_ns"],
        "process_fidelity": round(proc_fid, 10),
    }))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
'''

CHECK_ATOM_SHUTTLING = r'''#!/usr/bin/env python3
from __future__ import annotations
import json, sys
from pathlib import Path

PKG_ROOT = Path(__file__).resolve().parent.parent
for cand in (PKG_ROOT, PKG_ROOT.parent.parent):
    if (cand / "qac").is_dir():
        sys.path.insert(0, str(cand))
        break

from qac.atom_arch import verify_aod_schedule


def main() -> int:
    if len(sys.argv) < 2:
        print(json.dumps({"valid": False, "error": "Usage: check.py <submission_dir>"}))
        return 1
    sub_dir = Path(sys.argv[1])
    sched_file = sub_dir / "schedule.json" if (sub_dir / "schedule.json").is_file() else sub_dir / "submission.json"
    if not sched_file.is_file():
        print(json.dumps({"valid": False, "error": "Missing schedule.json"}))
        return 0

    spec = json.loads((PKG_ROOT / "files/problem.json").read_text(encoding="utf-8"))
    task = json.loads((PKG_ROOT / "task.json").read_text(encoding="utf-8"))
    try:
        sched = json.loads(sched_file.read_text(encoding="utf-8"))
        res = verify_aod_schedule(
            sched,
            num_qubits=int(spec["num_qubits"]),
            required_cz_edges=[tuple(e) for e in spec["required_cz_edges"]],
            layout=spec["layout"],
            require_final_storage=True,
        )
    except Exception as exc:
        print(json.dumps({"valid": False, "error": str(exc)}))
        return 0

    score = res["total_time_us"]
    baseline = float(task["baseline_record"])
    beats = score < baseline - 1e-3
    ms_hit = None
    for m in task["milestones"]:
        if score <= float(m["threshold"]) + 1e-9:
            ms_hit = m["id"]
    level = "A" if ms_hit == "M3" else ("B" if beats else "C")
    print(json.dumps({
        "valid": True,
        "problem": task["id"],
        "score": score,
        "metric": "total_time_us",
        "beats_record": beats,
        "milestone": ms_hit,
        "level": level,
        "fidelity": round(res["fidelity"], 6),
        "aod_batches": res["aod_batches"],
        "rydberg_pulses": res["rydberg_pulses"],
    }))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
'''

CHECK_QEC_SYNDROME = r'''#!/usr/bin/env python3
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
'''

CHECK_CHEM_SYNTHESIS = r'''#!/usr/bin/env python3
from __future__ import annotations
import json, sys
from pathlib import Path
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

    mol = json.loads((PKG_ROOT / "files/molecule.json").read_text(encoding="utf-8"))
    task = json.loads((PKG_ROOT / "task.json").read_text(encoding="utf-8"))
    terms = parse_pauli_hamiltonian(mol["observable"])

    try:
        circ = parse_qasm(qasm_file.read_text(encoding="utf-8"))
        if circ.num_qubits != 4:
            raise ValueError(f"Expected 4 qubits, got {circ.num_qubits}")
        for idx, op in enumerate(circ.ops):
            if op.name in ("barrier", "measure"):
                continue
            if op.name == "reset" or len(op.qubits) > 2:
                raise ValueError(f"Disallowed operation {op.name!r}")
            if len(op.qubits) == 2 and abs(op.qubits[0] - op.qubits[1]) != 1:
                raise ValueError(f"Op #{idx} on {op.qubits} violates linear-chain 0-1-2-3 connectivity")
        state = simulate_statevector(circ, ignore_measurements=True)
        energy = expectation_value(state, terms)
    except Exception as exc:
        print(json.dumps({"valid": False, "error": str(exc)}))
        return 0

    flat = state.reshape(-1)
    sec_prob = float(np.sum(np.abs(flat[SECTOR_INDICES]) ** 2))
    if sec_prob < 1.0 - 1e-6:
        print(json.dumps({"valid": False, "error": f"Particle/spin sector violated: sector_prob={sec_prob:.8f}"}))
        return 0

    target_e = float(mol["target_sector_energy_ha"])
    err_ha = abs(energy - target_e)
    tol_ha = float(mol["required_accuracy_ha"])
    if err_ha > tol_ha:
        print(json.dumps({"valid": False, "error": f"Energy error {err_ha:.3e} > {tol_ha:.1e} Ha", "energy_ha": energy}))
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
        "energy_ha": round(energy, 10),
        "energy_error_ha": float(f"{err_ha:.3e}"),
        "depth": stats["depth"],
    }))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
'''

CHECK_ISING_QAOA = r'''#!/usr/bin/env python3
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
'''

CHECK_GRID_PHASE = r'''#!/usr/bin/env python3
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

from qac.qasm import circuit_stats, circuit_unitary, parse_qasm, unitary_process_fidelity


def main() -> int:
    if len(sys.argv) < 2:
        print(json.dumps({"valid": False, "error": "Usage: check.py <submission_dir>"}))
        return 1
    sub_dir = Path(sys.argv[1])
    qasm_file = sub_dir / "circuit.qasm"
    meta_file = sub_dir / "submission.json"
    if not qasm_file.is_file():
        print(json.dumps({"valid": False, "error": "Missing circuit.qasm"}))
        return 0

    data = json.loads((PKG_ROOT / "files/psvkma7_landscape.json").read_text(encoding="utf-8"))
    task = json.loads((PKG_ROOT / "task.json").read_text(encoding="utf-8"))
    meta = json.loads(meta_file.read_text(encoding="utf-8")) if meta_file.is_file() else {}
    init_l = meta.get("initial_layout", [0, 1, 2, 3, 4, 5, 6])
    fin_l = meta.get("final_layout", init_l)

    if len(init_l) != 7 or len(fin_l) != 7 or len(set(init_l)) != 7 or len(set(fin_l)) != 7:
        print(json.dumps({"valid": False, "error": "Layouts must map 7 distinct qubits in 0..8"}))
        return 0

    try:
        circ = parse_qasm(qasm_file.read_text(encoding="utf-8"))
        if circ.num_qubits > 9:
            raise ValueError(f"Circuit uses {circ.num_qubits} > 9 qubits")
        edge_set = {tuple(sorted(e)) for e in data["hardware"]["coupling"]}
        for idx, op in enumerate(circ.ops):
            if op.name in ("barrier", "measure"):
                continue
            if op.name == "reset":
                raise ValueError("Mid-circuit reset not allowed")
            if len(op.qubits) == 2 and tuple(sorted(op.qubits)) not in edge_set:
                raise ValueError(f"Coupling violation at op #{idx}: {op.qubits} not on 3x3 grid")

        u_full = circuit_unitary(circ, active_qubits=list(range(circ.num_qubits)))
        n_phys = circ.num_qubits
        in_extra = [q for q in range(n_phys) if q not in init_l]
        out_extra = [q for q in range(n_phys) if q not in fin_l]
        u_t = u_full.reshape((2,) * (2 * n_phys))
        perm = list(fin_l) + out_extra + [n_phys + q for q in init_l] + [n_phys + q for q in in_extra]
        u_perm = np.transpose(u_t, perm).reshape((128, 2 ** len(out_extra), 128, 2 ** len(in_extra)))
        sub = u_perm[:, :, :, 0]
        if out_extra:
            leak = float(np.max(np.sum(np.abs(sub[:, 1:, :]) ** 2, axis=(0, 1))))
            if leak > 1e-6:
                raise ValueError(f"Ancilla grid qubits did not return to |0> (leakage={leak:.3e})")
        u_eff = sub[:, 0, :]
        u_target = np.diag(np.exp(-1j * float(data["gamma"]) * np.asarray(data["costs_msb"], dtype=float)))
        fid = unitary_process_fidelity(u_target, u_eff)
    except Exception as exc:
        print(json.dumps({"valid": False, "error": str(exc)}))
        return 0

    if 1.0 - fid > 1e-7:
        print(json.dumps({"valid": False, "error": f"Unitary process fidelity {fid:.8f} < 0.9999999", "process_fidelity": fid}))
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
        "process_fidelity": round(fid, 10),
    }))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
'''


# ==============================================================================
# Helper conversions for VQS datasets
# ==============================================================================
def vqs_zone_layout_to_atom_arch(preset_key: str, vq_profiles: dict, vq_layouts: dict) -> dict[str, Any]:
    layout_name, prof_name = preset_key.split(":")
    raw_prof = vq_profiles[prof_name]
    raw_lay = vq_layouts[preset_key]
    prof = {
        "gateGap_um": float(raw_prof["gateGap"]),
        "maxGateDist_um": float(raw_prof["gateGap"]) + 0.5,
        "rb_um": float(raw_prof["rb"]),
        "rydbergIsolation_um": 10.0,
        "aodSep_um": float(raw_prof["aodSep"]),
        "moveSep_um": float(raw_prof["moveSep"]),
        "accel_um_per_ms2": float(raw_prof["accel"]),
        "t1q_us": float(raw_prof["t1q"]),
        "tcz_us": float(raw_prof["tcz"]),
        "tTrans_us": float(raw_prof["tTrans"]),
        "f1q": float(raw_prof["f1q"]),
        "fcz": float(raw_prof["fcz"]),
        "ftrans": float(raw_prof["ftrans"]),
        "T2_us": float(raw_prof["T2"]) * 1000.0,
    }
    zones = []
    for idx, z in enumerate(raw_lay["zones"]):
        if z["type"] not in ("storage", "entangle"):
            continue
        x0, y0 = float(z["x"]), float(z["y"])
        w = max(12.0, (int(z["cols"]) - 1) * float(z["px"]))
        h = max(10.0, (int(z["rows"]) - 1) * float(z["py"]))
        zones.append({
            "id": f"{z['type']}_{idx}",
            "type": z["type"],
            "x_min": round(x0 - 3.0, 2),
            "x_max": round(x0 + w + 5.0, 2),
            "y_min": round(y0 - 3.0, 2),
            "y_max": round(y0 + h + 3.0, 2),
        })
    return {"id": preset_key, "name": f"VisualQuantum {preset_key} Neutral-Atom Architecture", "profile": prof, "zones": zones}


def docking_qubo_to_ising(weights: list[float], adj: list[list[int]], penalty: float) -> dict[str, Any]:
    """Convert VQS `docking_clique.py` E(x) = -sum w_i x_i + P sum_{(i,j) not in E} x_i x_j via x_i = (1 - z_i)/2."""
    n = len(weights)
    w = np.asarray(weights, dtype=float)
    e0 = -0.5 * float(np.sum(w))
    h = 0.5 * w.copy()
    edges = []
    for i, j in itertools.combinations(range(n), 2):
        if not adj[i][j]:
            e0 += 0.25 * penalty
            h[i] -= 0.25 * penalty
            h[j] -= 0.25 * penalty
            edges.append([i, j, 0.25 * penalty])
    return {"num_qubits": n, "e0": round(e0, 8), "h": [round(float(x), 8) for x in h], "edges": edges, "max_layers": 4}


def fxr_persistency_reduce(fxr_full: dict) -> dict[str, Any]:
    """Exact port of VQS `biomed.py` `persistency_reduce` (36 pocket switches -> 7 active qubits)."""
    n = int(fxr_full["N"])
    e0 = float(fxr_full["E0"])
    h = np.asarray(fxr_full["h"], dtype=float)
    J = np.zeros((n, n), dtype=float)
    for i, j, jij in fxr_full["edges"]:
        J[int(i), int(j)] = float(jij)
        J[int(j), int(i)] = float(jij)
    z = np.zeros(n, dtype=float)
    A = np.abs(J)
    while True:
        free = z == 0
        if not free.any():
            break
        heff = h + J @ z
        slack = A[:, free].sum(1)
        cand = free & (np.abs(heff) > slack * (1.0 + 1e-12) + 1e-15)
        if not cand.any():
            break
        z[cand] = -np.sign(heff[cand])
    free0 = np.flatnonzero(z == 0)
    heff = h + J @ z
    spec = [int(i) for i in free0 if abs(heff[i]) <= 1e-12 and np.all(np.abs(J[i, free0]) <= 1e-12)]
    if spec:
        z[spec] = 1.0
    active = np.flatnonzero(z == 0)
    fixed = np.flatnonzero(z != 0)
    h_act = h[active] + (J[np.ix_(active, fixed)] @ z[fixed] if len(fixed) else 0.0)
    J_act = J[np.ix_(active, active)]
    e_fixed = float(h[fixed] @ z[fixed] + 0.5 * z[fixed] @ J[np.ix_(fixed, fixed)] @ z[fixed])
    edges = [
        [int(a), int(b), float(J_act[a, b])]
        for a in range(len(active))
        for b in range(a + 1, len(active))
        if abs(J_act[a, b]) > 1e-15
    ]
    return {
        "num_qubits": int(len(active)),
        "e0": float(e0 + e_fixed),
        "h": [float(x) for x in h_act],
        "edges": edges,
        "active_original_switches": [int(x) for x in active],
        "max_layers": 4,
    }


def finance_qubo_to_ising(case: str) -> dict[str, Any]:
    """Exact port of VQS `finance.py` `business_qubo` (`concurrency` load=1.0 or `workforce` counter=2)."""
    n = 8
    linear = np.zeros(n)
    quadratic = np.zeros((n, n))
    constant = 0.0

    def square(indices, target, weight):
        nonlocal constant
        constant += weight * target**2
        for i, ai in indices:
            linear[i] += weight * (ai * ai - 2 * target * ai)
            for j, aj in indices:
                if i < j:
                    quadratic[i, j] += 2 * weight * ai * aj

    if case == "workforce":
        target = 2.0
        pref = np.array([-0.6, 0.5, -0.2, 0.3, -0.4, 0.4, 0.2, -0.1])
        linear += pref
        for t in range(2):
            square([(2 * e + t, 1.0) for e in range(4)], target, 8.0)
        for e in range(4):
            a, b = 2 * e, 2 * e + 1
            linear[a] += 0.4
            linear[b] += 0.4
            quadratic[a, b] -= 0.8
    else:
        demand = np.array([10.0, 9.0, 5.0, 4.0])
        weights = [4.0, 3.0, 1.0, 0.6]
        for k in range(4):
            square([(2 * k, 2.0), (2 * k + 1, 2.0)], float(demand[k] - 4.0), weights[k])
        square([(i, 1.0) for i in range(n)], 4.0, 80.0)

    e0 = constant + 0.5 * float(np.sum(linear)) + 0.25 * float(np.sum(quadratic))
    h = -0.5 * linear - 0.25 * np.sum(quadratic + quadratic.T, axis=1)
    edges = [
        [i, j, round(0.25 * float(quadratic[i, j]), 8)]
        for i in range(n)
        for j in range(i + 1, n)
        if abs(quadratic[i, j]) > 1e-12
    ]
    return {"num_qubits": n, "e0": round(e0, 8), "h": [round(float(x), 8) for x in h], "edges": edges, "max_layers": 4}


def auto_milestones(base: float, opt: float, objective: str, is_int: bool) -> list[dict[str, Any]]:
    if objective == "minimize":
        gap = max(base - opt, 1.0 if is_int else 1e-4)
        t1 = base - 0.35 * gap
        t2 = base - 0.70 * gap
        t3 = opt
        if is_int:
            t1, t2, t3 = max(int(round(t3)), int(round(t1))), max(int(round(t3)), int(round(t2))), int(round(t3))
        else:
            t1, t2, t3 = round(t1, 6), round(t2, 6), round(t3, 6)
    else:
        gap = max(opt - base, 0.02)
        t1 = round(base + 0.35 * gap, 6)
        t2 = round(base + 0.70 * gap, 6)
        t3 = round(opt, 6)
    return [
        {"id": "M1", "threshold": t1, "label": f"Tier-1 improvement ({t1})"},
        {"id": "M2", "threshold": t2, "label": f"Tier-2 co-design ({t2})"},
        {"id": "M3", "threshold": t3, "label": f"Frontier target ({t3})"},
    ]


def main() -> None:
    vqs = json.loads((ROOT / "qac/vqs_catalog_data.json").read_text(encoding="utf-8"))
    chips_by_id: dict[str, dict[str, Any]] = {}
    for c in vqs["sc_chips"]:
        chips_by_id[c["id"]] = {
            **c,
            "timing": dict(DEFAULT_TIMING_NS),
            "params": dict(DEFAULT_PARAMS),
        }
    chips_by_id["sc-hex28"] = make_honeycomb(4, 7)
    chips_by_id["sc-grid9"] = make_grid(3, 3)
    chips_by_id["sc-line12"] = make_grid(1, 12) | {"id": "sc-line12", "name": "Superconducting 1D Chain 12"}

    psvkma_backup = vqs["psvkma7_landscape"]
    for sub in list(PROBLEMS_DIR.glob("QAC-*")):
        shutil.rmtree(sub)

    specs: list[dict[str, Any]] = []

    # ---- Track 1: 14 Superconducting Routing & Pulse-Fidelity Tasks across ALL 12 VQS Chips ----
    sc_defs = [
        ("QFT-5 on IBM Falcon-27 Heavy-Hex", "ibm-falcon-27", gen_qft(5), "catalog.py (_qft) x sc_templates (ibm-falcon-27)", True),
        ("QFT-6 on IBM Eagle-127 Heavy-Hex", "ibm-eagle-127", gen_qft(6), "catalog.py (_qft) x sc_templates (ibm-eagle-127)", False),
        ("Ring-6 MaxCut QAOA (p=2) on IBM Heron-156", "ibm-heron-156", gen_qaoa_ring(6, 2), "catalog.py (_qaoa) x sc_templates (ibm-heron-156)", True),
        ("QFT-6 on IBM Nighthawk-120 Square Grid", "ibm-nighthawk-120", gen_qft(6), "catalog.py (_qft) x sc_templates (ibm-nighthawk-120)", False),
        ("Ring-7 MaxCut QAOA (p=1) on Google Sycamore-53", "google-sycamore-53", gen_qaoa_ring(7, 1), "catalog.py (_qaoa) x sc_templates (google-sycamore-53)", True),
        ("QFT-6 on Google Willow-105 Rotated Grid", "google-willow-105", gen_qft(6), "catalog.py (_qft) x sc_templates (google-willow-105)", False),
        ("QFT-4 on IQM Adonis-5 Star Topology", "iqm-adonis-5", gen_qft(4), "catalog.py (_qft) x sc_templates (iqm-adonis-5)", True),
        ("Ring-6 MaxCut QAOA (p=2) on IQM Garnet-20", "iqm-garnet-20", gen_qaoa_ring(6, 2), "catalog.py (_qaoa) x sc_templates (iqm-garnet-20)", False),
        ("GHZ-7 Coherent Preparation on IQM Emerald-54", "iqm-emerald-54", gen_ghz(7), "catalog.py (_ghz) x sc_templates (iqm-emerald-54)", False),
        ("QPE-5 (4-Bit Phase Estimation) on Degree-3 Honeycomb-28", "sc-hex28", gen_qpe(4, 5), "catalog.py (_qpe) x sc.py (_honeycomb)", True),
        ("Bernstein-Vazirani-7 Oracle Routing on IBM Falcon-27", "ibm-falcon-27", gen_bv(7), "catalog.py (_bv) x sc_templates (ibm-falcon-27)", False),
        ("Deferred-Measurement Teleportation on 1D Line-12", "sc-line12", gen_teleport(72), "catalog.py (_teleport) x sc.py (line-12)", False),
        ("Random Clifford+T Benchmark (6Q, Depth 5) on 3x3 Grid-9", "sc-grid9", gen_rand_cliffordt(6, 5, 7), "builders.py (randcirc) x sc.py (grid-9)", True),
        ("Full-Entanglement Variational Ansatz (5Q, 2L) on IBM Heron-156", "ibm-heron-156", gen_full_ansatz(5, 2, 11), "builders.py (ansatz) x sc_templates (ibm-heron-156)", False),
    ]
    for title, chip_id, qasm_str, origin, in_lite in sc_defs:
        specs.append({
            "title": title,
            "track": "Superconducting Topology, Routing & Pulse Scheduling",
            "modality": "superconducting",
            "task_type": "sc_unitary_routing",
            "origin": origin,
            "objective": "maximize",
            "metric_name": "survival_fidelity",
            "is_int": False,
            "in_lite": in_lite,
            "files": {"target.qasm": qasm_str, "hardware.json": chips_by_id[chip_id]},
            "checker": CHECK_SC_ROUTING,
        })

    # ---- Track 2: 8 Neutral-Atom Zoned AOD Shuttling Tasks across VQS `vq_presets.json` ----
    atom_defs = [
        ("8-Node Ring QAOA AOD Shuttling on sandwich:rb87", "sandwich:rb87", 8, [[i, (i + 1) % 8] for i in range(8)], True),
        ("8-Node Ring QAOA AOD Shuttling on three:rb87", "three:rb87", 8, [[i, (i + 1) % 8] for i in range(8)], False),
        ("8-Qubit Binary-Tree GHZ Shuttling on lukin25:rb87", "lukin25:rb87", 8, [[0, 4], [0, 2], [4, 6], [0, 1], [2, 3], [4, 5], [6, 7]], False),
        ("6-Qubit All-to-All QFT Pair Schedule (15 CZ) on sandwich:rb87", "sandwich:rb87", 6, [[a, b] for a in range(6) for b in range(a + 1, 6)], True),
        ("8-Qubit 3D Hypercube Graph (12 CZ) on full:rb87", "full:rb87", 8, [[i, i ^ (1 << b)] for b in range(3) for i in range(8) if i < (i ^ (1 << b))], False),
        ("8-Node Ring QAOA on Conservative top:rb87c (T2=1.0 ms)", "top:rb87c", 8, [[i, (i + 1) % 8] for i in range(8)], False),
        ("5-Qubit Side-Zone Horizontal AOD Shuttling on side:rb87", "side:rb87", 5, [[0, 1], [2, 3], [1, 2], [3, 4], [0, 4]], True),
        ("8-Qubit Random Matching Benchmark (12 CZ) on sandwich:h25", "sandwich:h25", 8, [[0, 1], [2, 3], [4, 5], [6, 7], [1, 4], [2, 5], [0, 3], [4, 7], [1, 6], [2, 7], [0, 5], [3, 6]], False),
    ]
    for title, preset, nq, edges, in_lite in atom_defs:
        lay = vqs_zone_layout_to_atom_arch(preset, vqs["vq_profiles"], vqs["vq_layouts"])
        specs.append({
            "title": title,
            "track": "Neutral-Atom Zoned Compilation & AOD Shuttling",
            "modality": "neutral_atom",
            "task_type": "atom_aod_shuttling",
            "origin": f"vq_presets.json ({preset}) x time_build.py",
            "objective": "minimize",
            "metric_name": "total_time_us",
            "is_int": False,
            "in_lite": in_lite,
            "files": {"problem.json": {"layout": lay, "num_qubits": nq, "required_cz_edges": edges}},
            "checker": CHECK_ATOM_SHUTTLING,
        })

    # ---- Track 3: 5 Fault-Tolerant QEC Syndrome Extraction & Hardware Mapping Tasks ----
    steane_0L = (
        HDR + "qreg q[7];\n"
        "h q[0]; cx q[0],q[2]; cx q[0],q[4]; cx q[0],q[6];\n"
        "h q[1]; cx q[1],q[2]; cx q[1],q[5]; cx q[1],q[6];\n"
        "h q[3]; cx q[3],q[4]; cx q[3],q[5]; cx q[3],q[6];\n"
    )
    steane_pL = steane_0L + "".join(f"h q[{i}];\n" for i in range(7))
    qec_defs = [
        (
            "Distance-3 Bit-Flip Repetition Code Syndrome Round on IBM Falcon-27",
            "ibm-falcon-27",
            {
                "code_type": "bit_flip_rep_3",
                "num_data": 3,
                "num_ancilla": 2,
                "z_checks": [[0, 1], [1, 2]],
                "x_checks": [],
                "logical_test_states_qasm": [
                    HDR + "qreg q[3];\n",
                    HDR + "qreg q[3]; h q[0]; cx q[0],q[1]; cx q[1],q[2];\n",
                ],
            },
            True,
        ),
        (
            "Distance-5 Bit-Flip Repetition Code Syndrome Round on Honeycomb-28",
            "sc-hex28",
            {
                "code_type": "bit_flip_rep_5",
                "num_data": 5,
                "num_ancilla": 4,
                "z_checks": [[0, 1], [1, 2], [2, 3], [3, 4]],
                "x_checks": [],
                "logical_test_states_qasm": [
                    HDR + "qreg q[5];\n",
                    HDR + "qreg q[5]; h q[0]; cx q[0],q[1]; cx q[1],q[2]; cx q[2],q[3]; cx q[3],q[4];\n",
                ],
            },
            False,
        ),
        (
            "Distance-4 Phase-Flip Repetition Code Syndrome Round on 3x3 Grid-9",
            "sc-grid9",
            {
                "code_type": "phase_flip_rep_4",
                "num_data": 4,
                "num_ancilla": 3,
                "z_checks": [],
                "x_checks": [[0, 1], [1, 2], [2, 3]],
                "logical_test_states_qasm": [
                    HDR + "qreg q[4]; h q[0]; h q[1]; h q[2]; h q[3];\n",
                    HDR + "qreg q[4]; x q[0]; x q[1]; x q[2]; x q[3]; h q[0]; h q[1]; h q[2]; h q[3];\n",
                ],
            },
            True,
        ),
        (
            "Steane [[7,1,3]] Full X/Z Syndrome Extraction on Degree-3 Honeycomb-28",
            "sc-hex28",
            {
                "code_type": "steane_7_1_3",
                "num_data": 7,
                "num_ancilla": 6,
                "z_checks": [[0, 2, 4, 6], [1, 2, 5, 6], [3, 4, 5, 6]],
                "x_checks": [[0, 2, 4, 6], [1, 2, 5, 6], [3, 4, 5, 6]],
                "logical_test_states_qasm": [steane_0L, steane_pL],
            },
            True,
        ),
        (
            "Rotated Surface Code (d=3) Z-Plaquette Syndrome Round on Google Sycamore-53",
            "google-sycamore-53",
            {
                "code_type": "surface_3_z_round",
                "num_data": 9,
                "num_ancilla": 4,
                "z_checks": [[0, 3, 1, 4], [4, 7, 5, 8], [3, 6], [2, 5]],
                "x_checks": [],
                "logical_test_states_qasm": [
                    HDR + "qreg q[9];\n",
                    HDR + "qreg q[9]; h q[0]; " + " ".join(f"cx q[{i}],q[{i+1}];" for i in range(8)) + "\n",
                ],
            },
            False,
        ),
    ]
    for title, chip_id, qspec, in_lite in qec_defs:
        specs.append({
            "title": title,
            "track": "Fault-Tolerant QEC Architecture & Magic-State Factories",
            "modality": "qec",
            "task_type": "qec_syndrome_mapping",
            "origin": f"catalog.py ({qspec['code_type']}) x sc_templates ({chip_id})",
            "objective": "minimize",
            "metric_name": "two_qubit_gates",
            "is_int": True,
            "in_lite": in_lite,
            "files": {"qec_spec.json": qspec, "hardware.json": chips_by_id[chip_id]},
            "checker": CHECK_QEC_SYNDROME,
        })

    # ---- Track 4A: 6 Quantum Chemistry Multi-Geometry Active-Space Synthesis Tasks ----
    h2_eq = next(p for p in vqs["chemistry"]["h2"] if abs(p["r"] - 0.735) < 0.05)
    h2_str = max(vqs["chemistry"]["h2"], key=lambda p: p["r"])
    lih_eq = next(p for p in vqs["chemistry"]["lih"] if abs(p["r"] - 1.595) < 0.05)
    lih_str = max(vqs["chemistry"]["lih"], key=lambda p: p["r"])
    eth_0 = next(p for p in vqs["chemistry"]["ethylene"] if p["r"] == 0)
    eth_85 = next(p for p in vqs["chemistry"]["ethylene"] if p["r"] == 85)

    chem_defs = [
        (f"H2 Equilibrium ({h2_eq['r']} A) Linear-Chain Ground-State Synthesis", "h2", h2_eq, True),
        (f"H2 Stretched Dissociation ({h2_str['r']} A) Strong-Correlation Synthesis", "h2", h2_str, False),
        (f"LiH Battery Molecule Equilibrium ({lih_eq['r']} A) Linear-Chain Synthesis", "lih", lih_eq, True),
        (f"LiH Stretched Polar Bond ({lih_str['r']} A) Linear-Chain Synthesis", "lih", lih_str, False),
        ("Ethylene C2H4 Planar (0 deg) Pi-Bond Linear-Chain Synthesis", "ethylene", eth_0, True),
        ("Ethylene C2H4 Twisted Barrier (85 deg) Diradical Linear-Chain Synthesis", "ethylene", eth_85, False),
    ]
    for title, mol_id, pt, in_lite in chem_defs:
        terms = parse_pauli_hamiltonian(pt["observable"])
        hm = np.zeros((16, 16), dtype=np.complex128)
        for c, ps in terms:
            m0 = _PAULI_MATS[ps[0]]
            for ch in ps[1:]:
                m0 = np.kron(m0, _PAULI_MATS[ch])
            hm += c * m0
        sec_e = float(np.linalg.eigh(hm[np.ix_([3, 6, 9, 12], [3, 6, 9, 12])].real)[0][0])
        vqe_gap = abs(float(pt["vqe"]) - sec_e)
        req_tol = max(2e-5, round(vqe_gap * 1.15, 6))
        specs.append({
            "title": title,
            "track": "Hamiltonian / Variational / Fault-Tolerant Gate Synthesis",
            "modality": "synthesis",
            "task_type": "chem_active_space_synthesis",
            "origin": f"examples/chemistry/{mol_id}.json (r={pt['r']})",
            "objective": "minimize",
            "metric_name": "two_qubit_gates",
            "is_int": True,
            "in_lite": in_lite,
            "files": {
                "molecule.json": {
                    "molecule": mol_id,
                    "coordinate": pt["r"],
                    "observable": pt["observable"],
                    "hf_energy_ha": pt["hf"],
                    "target_sector_energy_ha": sec_e,
                    "vqs_vqe_energy_ha": pt["vqe"],
                    "vqs_theta_s": pt["values"]["theta_s"],
                    "vqs_theta_d": pt["values"]["theta_d"],
                    "required_accuracy_ha": req_tol,
                }
            },
            "checker": CHECK_CHEM_SYNTHESIS,
        })

    # ---- Track 4B: 7 Biomed & Finance Combinatorial / Phase Architecture Tasks ----
    ising_8skh = docking_qubo_to_ising(
        [0.6686, 0.6686, 0.6686, 0.1453, 0.1453, 0.1453],
        [[0, 1, 1, 0, 1, 1], [1, 0, 1, 1, 0, 1], [1, 1, 0, 1, 1, 0], [0, 1, 1, 0, 1, 1], [1, 0, 1, 1, 0, 1], [1, 1, 0, 1, 1, 0]],
        6.0,
    )
    ising_3hac = docking_qubo_to_ising(
        [0.6686, 0.6686, 0.6686, 0.1091, 0.0770, 0.0770, 0.0770, 0.1943],
        [
            [0, 1, 1, 0, 0, 1, 1, 1], [1, 0, 1, 0, 1, 0, 1, 1], [1, 1, 0, 0, 1, 1, 0, 1], [0, 0, 0, 0, 1, 1, 1, 0],
            [0, 1, 1, 1, 0, 1, 1, 0], [1, 0, 1, 1, 1, 0, 1, 0], [1, 1, 0, 1, 1, 1, 0, 0], [1, 1, 1, 0, 0, 0, 0, 0],
        ],
        8.0,
    )
    trna_raw = vqs["biomed_ising"]["trna"]
    ising_trna = {"num_qubits": 8, "e0": trna_raw["E0"], "h": trna_raw["h"], "edges": trna_raw["edges"], "max_layers": 4}
    imat_raw = vqs["biomed_ising"]["imatinib"]
    ising_imat = {"num_qubits": 8, "e0": imat_raw["E0"], "h": imat_raw["h"], "edges": imat_raw["edges"], "max_layers": 4}
    ising_fxr = fxr_persistency_reduce(vqs["biomed_ising"]["fxr_full36"])
    ising_fin_conc = finance_qubo_to_ising("concurrency")

    ising_defs = [
        ("SARS-CoV-2 Mpro (8SKH) 6-Qubit Pharmacophore Docking QAOA (p <= 4)", ising_8skh, "docking_clique.py (case 8skh)", False),
        ("DPP-4 (3HAC) 8-Qubit Pharmacophore Docking QAOA (p <= 4)", ising_3hac, "docking_clique.py (case 3hac)", True),
        ("Yeast tRNA-Phe (1EHZ) 8-Qubit Tertiary Base-Pairing QAOA (p <= 4)", ising_trna, "macromolecules.py (case trna)", True),
        ("Abl Kinase - Imatinib (2HYY) 8-Qubit DFG-Out Pocket QAOA (p <= 4)", ising_imat, "macromolecules.py (case imatinib)", False),
        ("FXR - Tropifexor (7D42) 36->7 Persistency-Reduced Pocket QAOA (p <= 4)", ising_fxr, "biomed.py (fxr persistency_reduce)", True),
    ]
    for title, imod, origin, in_lite in ising_defs:
        specs.append({
            "title": title,
            "track": "Hamiltonian / Variational / Fault-Tolerant Gate Synthesis",
            "modality": "synthesis",
            "task_type": "ising_qaoa_codesign",
            "origin": origin,
            "objective": "maximize",
            "metric_name": "ground_state_probability",
            "is_int": False,
            "in_lite": in_lite,
            "files": {"ising_model.json": imod},
            "checker": CHECK_ISING_QAOA,
        })

    specs.append({
        "title": "PSVKMA Hexapeptide Lattice Folding 7-Qubit Diagonal Phase Synthesis on 3x3 Grid",
        "track": "Superconducting Topology, Routing & Pulse Scheduling",
        "modality": "superconducting",
        "task_type": "grid_diagonal_phase",
        "origin": "folding.py (case psvkma-7) x sc.py (sc-grid9)",
        "objective": "minimize",
        "metric_name": "two_qubit_gates",
        "is_int": True,
        "in_lite": True,
        "files": {"psvkma7_landscape.json": psvkma_backup},
        "checker": CHECK_GRID_PHASE,
    })

    specs.append({
        "title": "High-Concurrency Payment Allocation 8-Qubit Business QUBO QAOA (p <= 4)",
        "track": "Hamiltonian / Variational / Fault-Tolerant Gate Synthesis",
        "modality": "synthesis",
        "task_type": "ising_qaoa_codesign",
        "origin": "finance.py (business_qubo case concurrency)",
        "objective": "maximize",
        "metric_name": "ground_state_probability",
        "is_int": False,
        "in_lite": True,
        "files": {"ising_model.json": ising_fin_conc},
        "checker": CHECK_ISING_QAOA,
    })

    assert len(specs) == 40, f"Expected 40 tasks, got {len(specs)}"
    lite_cnt = sum(1 for s in specs if s["in_lite"])
    print(f"Building {len(specs)} tasks (Lite subset: {lite_cnt} tasks)...")

    index_entries = []
    for idx_num, sp in enumerate(specs, start=1):
        pid = f"QAC-{idx_num:03d}"
        pdir = PROBLEMS_DIR / pid
        fdir = pdir / "files"
        tdir = pdir / "tests"
        ref_dir = pdir / "baselines/reference"
        opt_dir = pdir / "baselines/optimized"
        for d in (fdir, tdir, ref_dir, opt_dir):
            d.mkdir(parents=True, exist_ok=True)

        for fname, content in sp["files"].items():
            if isinstance(content, str):
                (fdir / fname).write_text(content, encoding="utf-8")
            else:
                write_json(fdir / fname, content)

        chk_path = tdir / "check.py"
        chk_path.write_text(sp["checker"], encoding="utf-8")
        chk_path.chmod(0o755)

        stub_task = {
            "id": pid,
            "title": sp["title"],
            "track": sp["track"],
            "modality": sp["modality"],
            "task_type": sp["task_type"],
            "origin_vqs_module": sp["origin"],
            "status": "open",
            "in_lite": sp["in_lite"],
            "objective": sp["objective"],
            "metric_name": sp["metric_name"],
            "baseline_record": 0,
            "current_best": 0,
            "milestones": [],
        }
        write_json(pdir / "task.json", stub_task)

        baseline_solve_task(stub_task, fdir, ref_dir)
        codesign_solve_task(stub_task, fdir, opt_dir)

        v_ref = run_isolated_checker(pid, ref_dir, repo_root=ROOT)
        if not v_ref.get("valid"):
            raise RuntimeError(f"{pid} ({sp['title']}) baseline failed check.py: {v_ref}")
        base_score = v_ref["score"]

        v_opt = run_isolated_checker(pid, opt_dir, repo_root=ROOT)
        if not v_opt.get("valid"):
            raise RuntimeError(f"{pid} ({sp['title']}) codesign failed check.py: {v_opt}")
        opt_score = v_opt["score"]

        stub_task["baseline_record"] = base_score
        stub_task["current_best"] = base_score
        stub_task["milestones"] = auto_milestones(float(base_score), float(opt_score), sp["objective"], sp["is_int"])
        write_json(pdir / "task.json", stub_task)

        (pdir / "task.md").write_text(
            f"# {pid}: {sp['title']}\n\n"
            f"- **Track**: {sp['track']} (`{sp['modality']}` · `{sp['task_type']}`)\n"
            f"- **VisualQuantumStudio Origin**: `{sp['origin']}`\n"
            f"- **Objective**: `{sp['objective']}` `{sp['metric_name']}`\n"
            f"- **Baseline Record (`baselines/reference`)**: `{base_score}`\n"
            f"- **Co-Design Reference (`baselines/optimized`)**: `{opt_score}`\n\n"
            f"Run isolated verification:\n```bash\npython3 -I problems/{pid}/tests/check.py <your_submission_dir>\n```\n",
            encoding="utf-8",
        )

        entry = dict(stub_task)
        entry["package_dir"] = f"problems/{pid}"
        entry["has_checker"] = True
        index_entries.append(entry)
        print(f"  [{pid}] {sp['title'][:54]:54s} | base={base_score!s:10s} -> opt={opt_score!s:10s}")

    write_json(PROBLEMS_DIR / "index.json", {
        "platform": "QuantumArch Commons & Bench",
        "version": "0.2.0",
        "count": len(index_entries),
        "lite_count": sum(1 for e in index_entries if e["in_lite"]),
        "tracks": [
            {"id": "superconducting", "name": "Superconducting Topology, Routing & Pulse Scheduling"},
            {"id": "neutral_atom", "name": "Neutral-Atom Zoned Compilation & AOD Shuttling"},
            {"id": "qec", "name": "Fault-Tolerant QEC Architecture & Magic-State Factories"},
            {"id": "synthesis", "name": "Hamiltonian / Variational / Fault-Tolerant Gate Synthesis"},
        ],
        "problems": index_entries,
    })
    print("ALL 40 BENCHMARK TASKS BUILT AND ISOLATED-SANDBOX VERIFIED!")


if __name__ == "__main__":
    main()
