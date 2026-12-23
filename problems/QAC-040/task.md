# QAC-040: High-Concurrency Payment Allocation 8-Qubit Business QUBO QAOA (p <= 4)

- **Track**: Hamiltonian / Variational / Fault-Tolerant Gate Synthesis (`synthesis` · `ising_qaoa_codesign`)
- **VisualQuantumStudio Origin**: `finance.py (business_qubo case concurrency)`
- **Objective**: `maximize` `ground_state_probability`
- **Baseline Record (`baselines/reference`)**: `0.001956`
- **Co-Design Reference (`baselines/optimized`)**: `0.405418`

Run isolated verification:
```bash
python3 -I problems/QAC-040/tests/check.py <your_submission_dir>
```
