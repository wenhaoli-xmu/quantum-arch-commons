# QAC-002: Neutral-Atom Zoned Trap 2D AOD Shuttling Schedule for 8-Node Ring QAOA

## Background (Ported from VisualQuantumStudio `vq_presets.json` `sandwich:rb87`)
In zoned neutral-atom processors (`Rb-87`), atoms are stored in shielded `storage` zones (`storage_top` and `storage_bot`) and shuttled by 2D Acousto-Optic Deflector (AOD) laser tweezers into a central `entangle` zone (`y in [40, 60] um`) where a global Rydberg laser pulse executes parallel `CZ` gates.

## Physical Constraints Checked by `tests/check.py`
1. **2D AOD Grid Product & Non-Crossing Law**: Simultaneous AOD moves cannot split a shared row/column tone or cross X/Y laser ordering (`aodSep >= 2.0 um`, continuous trajectory `moveSep >= 1.5 um`).
2. **Global Rydberg Blockade & Crosstalk Isolation**: Every active `CZ` pair must reside inside `entangle` with distance in `[1.5, 2.5] um`, **no idle bystander atoms** may remain in `entangle` during a pulse, and distinct parallel pairs must be separated by **`>= 10.0 um`**.
3. **Complete Execution & Return**: Execute all 8 ring edges `(0,1)..(7,0)` and return all atoms to `storage`.
- **Baseline Record**: `2601.406 us` (sequential pair shuttling, fidelity `0.000001`).
- **Goal**: **Minimize `total_time_us`** (maximizing $T_2$ coherence survival).
