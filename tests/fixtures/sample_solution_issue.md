# [QAC-004] Solution: 6-CX analytical Schmidt + GF(2) linear-chain loader for LiH (err < 1e-14 Ha)

### Problem

QAC-004 LiH (1.595 A) Active-Space Ground-State Synthesis on 4-Qubit Linear Chain

### Claim

improvement of the current record

### Earlier submissions this builds on

None

### Result Summary

Reduced nearest-neighbor CX gate count from 64 (textbook 1st-order Trotterized UCCSD) down to 6 CX on the 4-qubit linear chain `0-1-2-3`, achieving exact CASCI(2,2) ground-state energy `-7.8622855339 Ha` to machine precision via 2x2 singlet SVD + 5-CNOT GF(2) parity routing.

### Local Checker Verdict (JSON)

```json
{"valid": true, "problem": "QAC-004", "score": 6, "beats_record": true, "milestone": "M3", "level": "A"}
```

### Materials URL (Repository or Gist)

inline

### Inline Submission Payload (Optional)

```qasm
OPENQASM 2.0;
include "qelib1.inc";
// Exact 6-CX linear-chain Schmidt + GF(2) sector loader for LiH CASCI(2,2)
qreg q[4];
// 1. Prepare Schmidt entangled state s0|00> + s1|11> on (q[2], q[3]) and rotate by U_svd (x) V_svd (1 CX)
ry(-0.0401140156229677) q[2];
cx q[2],q[3];
ry(6.2694041391583735) q[2];
ry(0.0137811680212133) q[3];
// 2. Nearest-neighbor GF(2) parity routing |0, 0, u, v> -> |1-u, 1-v, u, v> (5 CX)
cx q[2],q[1];
cx q[1],q[0];
cx q[3],q[2];
cx q[2],q[1];
cx q[3],q[2];
x q[0];
x q[1];
```

### Tools & AI Agents Used

Evolutionary Architecture Agent + NumPy SVD

### AI Trajectory Link

https://gist.github.com/example/redacted-qac004-trace

### Contributors

Wenhao Li | Open-QI | | wenhaoli-xmu | solver
