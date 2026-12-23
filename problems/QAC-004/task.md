# QAC-004: LiH ($1.595\,\text{\AA}$) Active-Space Ground-State Synthesis on 4-Qubit Linear Chain

## Background (Ported from VisualQuantumStudio `examples/lih/`)
VisualQuantumStudio's flagship battery-molecule benchmark models **LiH** at $1.595\,\text{\AA}$ (`CASCI(2,2)`, 4 qubits, 27 Jordan-Wigner Pauli terms in `files/lih_observable.txt`, exact ground energy $E_{\text{exact}} = -7.8622855338\,\text{Ha}$). Its textbook 1st-order Trotterized UCCSD circuit requires **64 nearest-neighbor `CX` gates**.

## Physical & Hardware Rules (`tests/check.py`)
1. 4-qubit circuit (`qreg q[4];`) using ONLY nearest-neighbor 2-qubit gates on `0 - 1 - 2 - 3`.
2. **Particle & Spin Symmetry**: At least `99.9999%` of state probability must reside in the physical $(N_\uparrow=1, N_\downarrow=1)$ sector `{|1100>, |1001>, |0110>, |0011>}`.
3. **Sub-10-Microhartree Accuracy**: $|\langle \psi | H_{\text{LiH}} | \psi \rangle - E_{\text{exact}}| \le 1.0 \times 10^{-5}\,\text{Ha}$ (160x tighter than $1.6\,\text{mHa}$ chemical accuracy).
- **Baseline Record**: `64` two-qubit gates.
- **Goal**: **Minimize `two_qubit_gates`** (tie-broken by depth).
