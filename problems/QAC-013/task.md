# QAC-013: Random Clifford+T Benchmark (6Q, Depth 5) on 3x3 Grid-9

- **Track**: Superconducting Topology, Routing & Pulse Scheduling (`superconducting` · `sc_unitary_routing`)
- **VisualQuantumStudio Origin**: `builders.py (randcirc) x sc.py (grid-9)`
- **Objective**: `maximize` `survival_fidelity`
- **Baseline Record (`baselines/reference`)**: `0.289736`
- **Co-Design Reference (`baselines/optimized`)**: `0.719094`

Run isolated verification:
```bash
python3 -I problems/QAC-013/tests/check.py <your_submission_dir>
```
