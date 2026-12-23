# QAC-035: DPP-4 (3HAC) 8-Qubit Pharmacophore Docking QAOA (p <= 4)

- **Track**: Hamiltonian / Variational / Fault-Tolerant Gate Synthesis (`synthesis` · `ising_qaoa_codesign`)
- **VisualQuantumStudio Origin**: `docking_clique.py (case 3hac)`
- **Objective**: `maximize` `ground_state_probability`
- **Baseline Record (`baselines/reference`)**: `0.001242`
- **Co-Design Reference (`baselines/optimized`)**: `0.18301`

Run isolated verification:
```bash
python3 -I problems/QAC-035/tests/check.py <your_submission_dir>
```
