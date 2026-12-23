# QAC-034: SARS-CoV-2 Mpro (8SKH) 6-Qubit Pharmacophore Docking QAOA (p <= 4)

- **Track**: Hamiltonian / Variational / Fault-Tolerant Gate Synthesis (`synthesis` · `ising_qaoa_codesign`)
- **VisualQuantumStudio Origin**: `docking_clique.py (case 8skh)`
- **Objective**: `maximize` `ground_state_probability`
- **Baseline Record (`baselines/reference`)**: `0.005369`
- **Co-Design Reference (`baselines/optimized`)**: `0.399682`

Run isolated verification:
```bash
python3 -I problems/QAC-034/tests/check.py <your_submission_dir>
```
