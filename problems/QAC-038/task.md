# QAC-038: FXR - Tropifexor (7D42) 36->7 Persistency-Reduced Pocket QAOA (p <= 4)

- **Track**: Hamiltonian / Variational / Fault-Tolerant Gate Synthesis (`synthesis` · `ising_qaoa_codesign`)
- **VisualQuantumStudio Origin**: `biomed.py (fxr persistency_reduce)`
- **Objective**: `maximize` `ground_state_probability`
- **Baseline Record (`baselines/reference`)**: `0.00144`
- **Co-Design Reference (`baselines/optimized`)**: `0.462948`

Run isolated verification:
```bash
python3 -I problems/QAC-038/tests/check.py <your_submission_dir>
```
