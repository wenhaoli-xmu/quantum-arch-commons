# QAC-036: Yeast tRNA-Phe (1EHZ) 8-Qubit Tertiary Base-Pairing QAOA (p <= 4)

- **Track**: Hamiltonian / Variational / Fault-Tolerant Gate Synthesis (`synthesis` · `ising_qaoa_codesign`)
- **VisualQuantumStudio Origin**: `macromolecules.py (case trna)`
- **Objective**: `maximize` `ground_state_probability`
- **Baseline Record (`baselines/reference`)**: `0.000277`
- **Co-Design Reference (`baselines/optimized`)**: `0.494738`

Run isolated verification:
```bash
python3 -I problems/QAC-036/tests/check.py <your_submission_dir>
```
