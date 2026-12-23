# QAC-037: Abl Kinase - Imatinib (2HYY) 8-Qubit DFG-Out Pocket QAOA (p <= 4)

- **Track**: Hamiltonian / Variational / Fault-Tolerant Gate Synthesis (`synthesis` · `ising_qaoa_codesign`)
- **VisualQuantumStudio Origin**: `macromolecules.py (case imatinib)`
- **Objective**: `maximize` `ground_state_probability`
- **Baseline Record (`baselines/reference`)**: `0.000627`
- **Co-Design Reference (`baselines/optimized`)**: `0.43407`

Run isolated verification:
```bash
python3 -I problems/QAC-037/tests/check.py <your_submission_dir>
```
