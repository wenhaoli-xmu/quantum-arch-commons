# QAC-005: Ring-7 MaxCut QAOA (p=1) on Google Sycamore-53

- **Track**: Superconducting Topology, Routing & Pulse Scheduling (`superconducting` · `sc_unitary_routing`)
- **VisualQuantumStudio Origin**: `catalog.py (_qaoa) x sc_templates (google-sycamore-53)`
- **Objective**: `maximize` `survival_fidelity`
- **Baseline Record (`baselines/reference`)**: `0.649304`
- **Co-Design Reference (`baselines/optimized`)**: `0.763523`

Run isolated verification:
```bash
python3 -I problems/QAC-005/tests/check.py <your_submission_dir>
```
