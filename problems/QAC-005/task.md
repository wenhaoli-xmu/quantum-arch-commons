# QAC-005: DPP-4 (`3HAC`) Pharmacophore Docking Permutation-Invariant QAOA Schedule ($p \le 4$)

## Background (Ported from VisualQuantumStudio `docking_clique.py`)
In VisualQuantumStudio's biomed docking benchmark (`3HAC`: DPP-4 with Compound 34, Ding et al. *Phys. Rev. Applied* 2024), 8 candidate ligand-protein pharmacophore contacts form a compatibility graph whose maximum weighted clique `(0, 1, 2, 7)` has weight `2.2001`. Single-layer default QAOA achieves near-random success probability (`0.2035%`).

## Anti-Cheat Permutation-Invariant Verification (`tests/check.py`)
To prevent classical answer hardcoding (e.g. placing `X` gates on `[0, 1, 2, 7]`), submissions must provide a **vertex-agnostic QAOA schedule** (`submission.json`: `{"layers": [{"gamma": ..., "beta": ...}, ...]}` with `1 <= len(layers) <= 4`). `check.py` evaluates the schedule across **hidden vertex permutations** of `3HAC` and rejects any submission that embeds hardcoded qubit indices!
- **Baseline Record**: `P_opt = 0.002035` (VQS default $p=1$ preset).
- **Goal**: **Maximize `optimal_clique_probability`** within $p \le 4$ layers.
