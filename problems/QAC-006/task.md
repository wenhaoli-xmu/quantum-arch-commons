# QAC-006: PSVKMA Hexapeptide Lattice Folding 7-Qubit Diagonal Phase Synthesis on `3x3` Grid

## Background (Ported from VisualQuantumStudio `folding.py` `psvkma-7`)
In VisualQuantumStudio's hexapeptide folding benchmark (`PSVKMA`, Perdomo-Ortiz et al. *Sci. Rep.* 2012), 7 turn-encoding qubits span 128 lattice conformations with self-avoidance penalty and pairwise contact energies. Implementing one QAOA cost-phase layer $U(\gamma=0.3) |x\rangle = e^{-i\gamma C(x)} |x\rangle$ requires synthesizing `120` nonzero Walsh-Hadamard parity rotations onto a **`3x3` superconducting grid** (`qreg q[9];`).

## Exact Unitary Verification (`tests/check.py`)
1. Every 2-qubit gate must lie on an edge of the `3x3` grid (`sc-grid-3x3`).
2. `check.py` verifies **exact 7-qubit unitary action** across all $2^7 = 128$ computational basis inputs (verifying zero ancilla entanglement and global-phase-invariant unitary process fidelity $\ge 1 - 10^{-7}$).
- **Baseline Record**: `708` two-qubit gates.
- **Goal**: **Minimize `two_qubit_gates`**.
