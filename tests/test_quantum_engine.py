"""Unit tests for QuantumArch Commons core quantum simulation, hardware topologies,
pulse-level decoherence fidelity, and neutral-atom 2D AOD kinematics.
"""
from __future__ import annotations

import math
from pathlib import Path
import unittest

import numpy as np

from qac.atom_arch import verify_aod_schedule
from qac.qasm import (
    circuit_unitary,
    expectation_value,
    parse_pauli_hamiltonian,
    parse_qasm,
    safe_eval_angle,
    simulate_statevector,
    unitary_process_fidelity,
)
from qac.sc_arch import evaluate_sc_circuit, make_honeycomb, make_ibm_falcon_27

REPO_ROOT = Path(__file__).resolve().parent.parent


class QuantumEngineTests(unittest.TestCase):
    def test_safe_angle_evaluator_blocks_arbitrary_code_execution(self):
        self.assertAlmostEqual(safe_eval_angle("2*pi/8 + theta", {"theta": 0.5}), math.pi / 4 + 0.5)
        with self.assertRaises(ValueError):
            safe_eval_angle("__import__('os').system('echo pwned')")

    def test_qft_matches_exact_discrete_fourier_transform_matrix(self):
        qft5 = parse_qasm((REPO_ROOT / "problems/QAC-001/files/target.qasm").read_text(encoding="utf-8"))
        u_qft = circuit_unitary(qft5)
        # Note: our MSB convention has wire 0 as MSB (weight 16) and wire 4 as LSB (weight 1),
        # while VQS's _qft treats q[0] as LSB (`q[0] 是最低位`). Bit-reversing indices maps MSB <-> LSB!
        bit_rev = [int(format(k, "05b")[::-1], 2) for k in range(32)]
        u_lsb = u_qft[np.ix_(bit_rev, bit_rev)]
        idx = np.arange(32)
        exact_dft = np.exp(2j * np.pi * np.outer(idx, idx) / 32.0) / math.sqrt(32.0)
        self.assertAlmostEqual(unitary_process_fidelity(exact_dft, u_lsb), 1.0, places=12)

    def test_openqasm3_custom_gate_and_parameter_bindings(self):
        qasm3 = """
        OPENQASM 3.0;
        include "stdgates.inc";
        input float[64] gamma;
        gate zz(t) a, b { cx a, b; rz(t) b; cx a, b; }
        qubit[2] q;
        h q[0];
        h q[1];
        zz(gamma) q[0], q[1];
        """
        c1 = parse_qasm(qasm3, bindings={"gamma": 0.7})
        c2 = parse_qasm('OPENQASM 2.0; qreg q[2]; h q[0]; h q[1]; rzz(0.7) q[0],q[1];')
        self.assertAlmostEqual(
            unitary_process_fidelity(circuit_unitary(c1), circuit_unitary(c2)),
            1.0,
            places=12,
        )

    def test_lih_hartree_fock_and_uccsd_energies_match_pyscf_reference(self):
        import json as _json
        mol = _json.loads((REPO_ROOT / "problems/QAC-030/files/molecule.json").read_text(encoding="utf-8"))
        terms = parse_pauli_hamiltonian(mol["observable"])
        hf_state = simulate_statevector(parse_qasm("OPENQASM 2.0; qreg q[4]; x q[0]; x q[1];"))
        self.assertAlmostEqual(expectation_value(hf_state, terms), -7.8620238601, places=8)

        uccsd_qasm = (REPO_ROOT / "problems/QAC-030/baselines/reference/circuit.qasm").read_text(encoding="utf-8")
        uccsd_state = simulate_statevector(parse_qasm(uccsd_qasm))
        self.assertAlmostEqual(expectation_value(uccsd_state, terms), -7.8622855339, places=8)

    def test_superconducting_degree3_topologies_and_coupling_check(self):
        f27 = make_ibm_falcon_27()
        hex28 = make_honeycomb(4, 7)
        for hw in (f27, hex28):
            deg = [0] * hw["qubits"]
            for u, v in hw["coupling"]:
                deg[u] += 1
                deg[v] += 1
            self.assertLessEqual(max(deg), 3)

        bad_circ = parse_qasm("OPENQASM 2.0; qreg q[27]; cz q[0],q[26];")
        with self.assertRaises(ValueError):
            evaluate_sc_circuit(bad_circ, f27)

    def test_neutral_atom_aod_detects_laser_crossing_and_rydberg_bystanders(self):
        # 1. AOD laser X-column crossing: q0 starts left of q1 (2 < 10) but moves right of q1 (20 > 12)
        crossing_sched = {
            "initial_positions": [[2.0, 95.0], [10.0, 95.0]],
            "steps": [
                {"type": "aod_move", "moves": [{"qubit": 0, "to": [20.0, 50.0]}, {"qubit": 1, "to": [12.0, 50.0]}]},
                {"type": "rydberg_cz", "pairs": [[0, 1]]},
            ],
        }
        with self.assertRaisesRegex(ValueError, "crossing"):
            verify_aod_schedule(crossing_sched, num_qubits=2, required_cz_edges=[(0, 1)])

        # 2. Idle bystander atom q2 left inside entangle zone during global Rydberg pulse on (0, 1)
        bystander_sched = {
            "initial_positions": [[2.0, 95.0], [4.0, 95.0], [30.0, 95.0]],
            "steps": [
                {
                    "type": "aod_move",
                    "moves": [
                        {"qubit": 0, "to": [2.0, 50.0]},
                        {"qubit": 1, "to": [4.0, 50.0]},
                        {"qubit": 2, "to": [30.0, 50.0]},
                    ],
                },
                {"type": "rydberg_cz", "pairs": [[0, 1]]},
            ],
        }
        with self.assertRaisesRegex(ValueError, "bystander"):
            verify_aod_schedule(bystander_sched, num_qubits=3, required_cz_edges=[(0, 1)])
