# QAC-003: Ring-6 MaxCut QAOA (p=2) on IBM Heron-156

- **Track**: Superconducting Topology, Routing & Pulse Scheduling (`superconducting` · `sc_unitary_routing`)
- **VisualQuantumStudio Origin**: `catalog.py (_qaoa) x sc_templates (ibm-heron-156)`
- **Objective**: `maximize` `survival_fidelity`
- **Baseline Record (`baselines/reference`)**: `0.112126`
- **Co-Design Reference (`baselines/optimized`)**: `0.301192`

Run isolated verification:
```bash
python3 -I problems/QAC-003/tests/check.py <your_submission_dir>
```
