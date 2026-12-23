# QuantumArch-Bench Full-Suite Evaluation Report

Generated: `2026-12-23T16:07:55Z` · Tasks evaluated per run: **`40`** (`100%` isolated `python3 -I check.py` verification).

## 1. Overall Solver Leaderboard (0–100 Points Scale)

| Solver / Agent | Mode | Tasks | Valid Pass Rate | Beats VQS Baseline | Superconducting | Neutral-Atom | QEC | Chemistry/Biomed/Finance | **Mean Points** | Wall Time |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **`baseline`** | `live_general_solver` | 40 | 40/40 (100%) | 0/40 (0%) | 20.0 | 20.0 | 20.0 | 20.0 | **20.00** | 5.20s |
| **`codesign`** | `live_general_solver` | 40 | 40/40 (100%) | 40/40 (100%) | 100.0 | 100.0 | 100.0 | 100.0 | **100.00** | 14.01s |

## 2. Per-Task Results Across All 40 VisualQuantumStudio Benchmarks

| ID | Modality | Task Title | Metric (Dir) | Baseline Score | Co-Design Score | Milestone | Points | Status |
|---|---|---|---|---:|---:|---|---:|---|
| `QAC-001` | `superconducting` | QFT-5 on IBM Falcon-27 Heavy-Hex | `survival_fidelity` (↑) | `0.286812` | **`0.373967`** | `M3` | **100.0** | NEW RECORD |
| `QAC-002` | `superconducting` | QFT-6 on IBM Eagle-127 Heavy-Hex | `survival_fidelity` (↑) | `0.093681` | **`0.124419`** | `M3` | **100.0** | NEW RECORD |
| `QAC-003` | `superconducting` | Ring-6 MaxCut QAOA (p=2) on IBM Heron-156 | `survival_fidelity` (↑) | `0.112126` | **`0.301192`** | `M3` | **100.0** | NEW RECORD |
| `QAC-004` | `superconducting` | QFT-6 on IBM Nighthawk-120 Square Grid | `survival_fidelity` (↑) | `0.093681` | **`0.244793`** | `M3` | **100.0** | NEW RECORD |
| `QAC-005` | `superconducting` | Ring-7 MaxCut QAOA (p=1) on Google Sycamore-53 | `survival_fidelity` (↑) | `0.649304` | **`0.763523`** | `M3` | **100.0** | NEW RECORD |
| `QAC-006` | `superconducting` | QFT-6 on Google Willow-105 Rotated Grid | `survival_fidelity` (↑) | `0.112327` | **`0.28091`** | `M3` | **100.0** | NEW RECORD |
| `QAC-007` | `superconducting` | QFT-4 on IQM Adonis-5 Star Topology | `survival_fidelity` (↑) | `0.478162` | **`0.585679`** | `M3` | **100.0** | NEW RECORD |
| `QAC-008` | `superconducting` | Ring-6 MaxCut QAOA (p=2) on IQM Garnet-20 | `survival_fidelity` (↑) | `0.147085` | **`0.300229`** | `M3` | **100.0** | NEW RECORD |
| `QAC-009` | `superconducting` | GHZ-7 Coherent Preparation on IQM Emerald-54 | `survival_fidelity` (↑) | `0.852921` | **`0.9309`** | `M3` | **100.0** | NEW RECORD |
| `QAC-010` | `superconducting` | QPE-5 (4-Bit Phase Estimation) on Degree-3 Honeycomb-28 | `survival_fidelity` (↑) | `0.206352` | **`0.304502`** | `M3` | **100.0** | NEW RECORD |
| `QAC-011` | `superconducting` | Bernstein-Vazirani-7 Oracle Routing on IBM Falcon-27 | `survival_fidelity` (↑) | `0.258137` | **`0.805333`** | `M3` | **100.0** | NEW RECORD |
| `QAC-012` | `superconducting` | Deferred-Measurement Teleportation on 1D Line-12 | `survival_fidelity` (↑) | `0.683032` | **`0.897793`** | `M3` | **100.0** | NEW RECORD |
| `QAC-013` | `superconducting` | Random Clifford+T Benchmark (6Q, Depth 5) on 3x3 Grid-9 | `survival_fidelity` (↑) | `0.289736` | **`0.719094`** | `M3` | **100.0** | NEW RECORD |
| `QAC-014` | `superconducting` | Full-Entanglement Variational Ansatz (5Q, 2L) on IBM Heron-156 | `survival_fidelity` (↑) | `0.165239` | **`0.265004`** | `M3` | **100.0** | NEW RECORD |
| `QAC-015` | `neutral_atom` | 8-Node Ring QAOA AOD Shuttling on sandwich:rb87 | `total_time_us` (↓) | `2708.296` | **`1054.53`** | `M3` | **100.0** | NEW RECORD |
| `QAC-016` | `neutral_atom` | 8-Node Ring QAOA AOD Shuttling on three:rb87 | `total_time_us` (↓) | `2727.923` | **`1061.134`** | `M3` | **100.0** | NEW RECORD |
| `QAC-017` | `neutral_atom` | 8-Qubit Binary-Tree GHZ Shuttling on lukin25:rb87 | `total_time_us` (↓) | `2563.686` | **`1109.704`** | `M3` | **100.0** | NEW RECORD |
| `QAC-018` | `neutral_atom` | 6-Qubit All-to-All QFT Pair Schedule (15 CZ) on sandwich:rb87 | `total_time_us` (↓) | `5117.961` | **`4001.361`** | `M3` | **100.0** | NEW RECORD |
| `QAC-019` | `neutral_atom` | 8-Qubit 3D Hypercube Graph (12 CZ) on full:rb87 | `total_time_us` (↓) | `4118.338` | **`2523.526`** | `M3` | **100.0** | NEW RECORD |
| `QAC-020` | `neutral_atom` | 8-Node Ring QAOA on Conservative top:rb87c (T2=1.0 ms) | `total_time_us` (↓) | `2727.923` | **`1061.134`** | `M3` | **100.0** | NEW RECORD |
| `QAC-021` | `neutral_atom` | 5-Qubit Side-Zone Horizontal AOD Shuttling on side:rb87 | `total_time_us` (↓) | `1814.846` | **`1082.476`** | `M3` | **100.0** | NEW RECORD |
| `QAC-022` | `neutral_atom` | 8-Qubit Random Matching Benchmark (12 CZ) on sandwich:h25 | `total_time_us` (↓) | `4085.084` | **`2886.364`** | `M3` | **100.0** | NEW RECORD |
| `QAC-023` | `qec` | Distance-3 Bit-Flip Repetition Code Syndrome Round on IBM Falcon-27 | `two_qubit_gates` (↓) | `22` | **`4`** | `M3` | **100.0** | NEW RECORD |
| `QAC-024` | `qec` | Distance-5 Bit-Flip Repetition Code Syndrome Round on Honeycomb-28 | `two_qubit_gates` (↓) | `68` | **`8`** | `M3` | **100.0** | NEW RECORD |
| `QAC-025` | `qec` | Distance-4 Phase-Flip Repetition Code Syndrome Round on 3x3 Grid-9 | `two_qubit_gates` (↓) | `60` | **`6`** | `M3` | **100.0** | NEW RECORD |
| `QAC-026` | `qec` | Steane [[7,1,3]] Full X/Z Syndrome Extraction on Degree-3 Honeycomb-28 | `two_qubit_gates` (↓) | `237` | **`72`** | `M3` | **100.0** | NEW RECORD |
| `QAC-027` | `qec` | Rotated Surface Code (d=3) Z-Plaquette Syndrome Round on Google Sycamore-53 | `two_qubit_gates` (↓) | `165` | **`15`** | `M3` | **100.0** | NEW RECORD |
| `QAC-028` | `synthesis` | H2 Equilibrium (0.735 A) Linear-Chain Ground-State Synthesis | `two_qubit_gates` (↓) | `64` | **`6`** | `M3` | **100.0** | NEW RECORD |
| `QAC-029` | `synthesis` | H2 Stretched Dissociation (2.4 A) Strong-Correlation Synthesis | `two_qubit_gates` (↓) | `64` | **`6`** | `M3` | **100.0** | NEW RECORD |
| `QAC-030` | `synthesis` | LiH Battery Molecule Equilibrium (1.595 A) Linear-Chain Synthesis | `two_qubit_gates` (↓) | `64` | **`6`** | `M3` | **100.0** | NEW RECORD |
| `QAC-031` | `synthesis` | LiH Stretched Polar Bond (3.5 A) Linear-Chain Synthesis | `two_qubit_gates` (↓) | `64` | **`6`** | `M3` | **100.0** | NEW RECORD |
| `QAC-032` | `synthesis` | Ethylene C2H4 Planar (0 deg) Pi-Bond Linear-Chain Synthesis | `two_qubit_gates` (↓) | `64` | **`6`** | `M3` | **100.0** | NEW RECORD |
| `QAC-033` | `synthesis` | Ethylene C2H4 Twisted Barrier (85 deg) Diradical Linear-Chain Synthesis | `two_qubit_gates` (↓) | `64` | **`6`** | `M3` | **100.0** | NEW RECORD |
| `QAC-034` | `synthesis` | SARS-CoV-2 Mpro (8SKH) 6-Qubit Pharmacophore Docking QAOA (p <= 4) | `ground_state_probability` (↑) | `0.005369` | **`0.399682`** | `M3` | **100.0** | NEW RECORD |
| `QAC-035` | `synthesis` | DPP-4 (3HAC) 8-Qubit Pharmacophore Docking QAOA (p <= 4) | `ground_state_probability` (↑) | `0.001242` | **`0.18301`** | `M3` | **100.0** | NEW RECORD |
| `QAC-036` | `synthesis` | Yeast tRNA-Phe (1EHZ) 8-Qubit Tertiary Base-Pairing QAOA (p <= 4) | `ground_state_probability` (↑) | `0.000277` | **`0.494738`** | `M3` | **100.0** | NEW RECORD |
| `QAC-037` | `synthesis` | Abl Kinase - Imatinib (2HYY) 8-Qubit DFG-Out Pocket QAOA (p <= 4) | `ground_state_probability` (↑) | `0.000627` | **`0.43407`** | `M3` | **100.0** | NEW RECORD |
| `QAC-038` | `synthesis` | FXR - Tropifexor (7D42) 36->7 Persistency-Reduced Pocket QAOA (p <= 4) | `ground_state_probability` (↑) | `0.00144` | **`0.462948`** | `M3` | **100.0** | NEW RECORD |
| `QAC-039` | `superconducting` | PSVKMA Hexapeptide Lattice Folding 7-Qubit Diagonal Phase Synthesis on 3x3 Grid | `two_qubit_gates` (↓) | `708` | **`442`** | `M3` | **100.0** | NEW RECORD |
| `QAC-040` | `synthesis` | High-Concurrency Payment Allocation 8-Qubit Business QUBO QAOA (p <= 4) | `ground_state_probability` (↑) | `0.001956` | **`0.405418`** | `M3` | **100.0** | NEW RECORD |
