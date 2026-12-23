# QAC-001: QFT-5 Routing & Pulse-Level Survival Fidelity on IBM Falcon-27 Heavy-Hex

## Background (Ported from VisualQuantumStudio `catalog.py` & `sc.py`)
The 5-qubit Quantum Fourier Transform (`files/target_qft5.qasm`) requires all-to-all controlled-phase interactions across 10 qubit pairs plus bit-reversal. Compiling it onto **IBM Falcon-27** (`files/hardware_ibm_falcon_27.json`, a degree-3 Heavy-Hex superconducting lattice with native basis `{rz, sx, x, cz}`) incurs heavy `SWAP` overhead and $T_1/T_2^*$ idle thermal-relaxation loss.

## Task & Rules
Submit a directory containing:
- `circuit.qasm`: OpenQASM 2.0 circuit on `qreg q[27];` using ONLY native gates `rz`, `sx`, `x`, `cz`.
- `submission.json`: `{"initial_layout": [p0, p1, p2, p3, p4], "final_layout": [f0, f1, f2, f3, f4]}` mapping logical qubits `0..4` to distinct physical qubits `0..26`.

## Verification & Scoring
`tests/check.py` verifies:
1. Every `cz` gate acts on a valid undirected edge of `IBM Falcon-27`.
2. Exact global-phase-invariant unitary process fidelity $\ge 1 - 10^{-7}$ against `target_qft5.qasm` under `(initial_layout, final_layout)`.
3. ASAP pulse scheduling (`sx`: 25 ns, `x`: 50 ns, `cz`: 40 ns, `rz`: 0 ns virtual-Z) and analytical survival fidelity $F = F_{1\text{q}} \cdot F_{\text{cz}} \cdot F_{\text{idle}}(T_1=60\,\mu\text{s}, T_2^*=5\,\mu\text{s})$.
- **Baseline Record**: `F = 0.322159` (`68 CZ` gates, naive linear embedding).
- **Goal**: **Maximize `survival_fidelity`**.
