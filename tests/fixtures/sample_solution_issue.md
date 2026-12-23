# [QAC-030] Solution: 6-CX analytical Schmidt + GF(2) linear-chain loader for LiH (err < 1e-14 Ha)

### Problem

QAC-030 LiH Battery Molecule Equilibrium (1.595 A) Linear-Chain Synthesis

### Claim

improvement of the current record

### Earlier submissions this builds on

None

### Result Summary

Reduced nearest-neighbor CX gate count from 64 (VisualQuantumStudio 1st-order Trotterized UCCSD) down to 6 CX on the 4-qubit linear chain `0-1-2-3`, achieving exact CASCI(2,2) ground-state energy `-7.8622855339 Ha` to machine precision via 2x2 singlet SVD + 5-CNOT GF(2) parity routing.

### Local Checker Verdict (JSON)

```json
{"valid": true, "problem": "QAC-030", "score": 6, "beats_record": true, "milestone": "M3", "level": "A"}
```

### Materials URL (Repository or Gist)

inline

### Inline Submission Payload (Optional)

```qasm
OPENQASM 2.0;
include "qelib1.inc";
qreg q[4];
ry(-0.0401140112325130) q[2];
cx q[2],q[3];
ry(6.2694040748082358) q[2];
ry(0.0137812323713487) q[3];
cx q[2],q[1];
cx q[1],q[0];
cx q[3],q[2];
cx q[2],q[1];
cx q[3],q[2];
x q[0];
x q[1];
```

### Tools & AI Agents Used

QuantumArch Co-Design General Solver (`qac.solvers:codesign_solve_task`)

### AI Trajectory Link

https://gist.github.com/example/redacted-qac030-trace

### Contributors

Wenhao Li | Open-QI | | wenhaoli-xmu | solver
