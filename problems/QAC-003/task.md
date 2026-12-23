# QAC-003: Steane `[[7,1,3]]` Full X/Z Syndrome Extraction on Degree-3 Honeycomb-28

## Background (Ported from VisualQuantumStudio `catalog.py` `_steane` & `sc.py` `_honeycomb`)
The Steane `[[7,1,3]]` quantum error-correcting code uses 7 data qubits and 6 syndrome ancillas (3 $Z$-stabilizers + 3 $X$-stabilizers, weight-4 checks requiring 24 bipartite CNOTs). Because every stabilizer has weight 4 while the superconducting **Honeycomb-28** lattice (`files/hardware_honeycomb_28.json`) has **maximum degree 3**, direct star connectivity is physically impossible.

## Exact Fault-Detection Verification (`tests/check.py`)
1. Every 2-qubit gate (`cx` / `cz`) must lie on an edge of `Honeycomb-28` (`qreg q[28];`).
2. `check.py` prepares exact logical $|0_L\rangle$ and $|+_L\rangle$ on `initial_data[0..6]` (with all other physical qubits in $|0\rangle$), runs your syndrome circuit, and checks:
   - **No-fault preservation**: All 6 `final_ancilla` read `000000` with probability `1.0` AND `final_data` preserves $|0_L\rangle$ and $|+_L\rangle$ with fidelity $\ge 1 - 10^{-7}$.
   - **Complete Single-Fault Table**: Injecting each of the 14 single-qubit faults ($X_0..X_6$ on $|0_L\rangle$ and $Z_0..Z_6$ on $|+_L\rangle$) produces the exact unique 6-bit Steane syndrome on `final_ancilla`!
- **Baseline Record**: `243` two-qubit gates.
- **Goal**: **Minimize `two_qubit_gates`** (tie-broken by 2Q depth).
