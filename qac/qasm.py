"""Zero-dependency (NumPy-only) OpenQASM 2.0/3.0 parser, statevector/unitary simulator,
unitary equivalence verifier, and Pauli Hamiltonian expectation calculator.

Qubit indexing convention:
  State tensors have shape (2,) * n where axis k corresponds directly to logical qubit k.
  When flattened to a vector of length 2**n (or unitary 2**n x 2**n), qubit 0 is the
  most-significant bit: basis index idx = (b_0 << (n-1)) | (b_1 << (n-2)) | ... | b_{n-1}.
  Pauli strings like "YZXI" are read left-to-right as (q0, q1, q2, q3), matching
  VisualQuantumStudio's chemistry & circuit modules.
"""
from __future__ import annotations

import ast
from dataclasses import dataclass, field
import math
import operator
import re
from typing import Any

import numpy as np

SQRT2_INV = 1.0 / math.sqrt(2.0)

_SAFE_BINOPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
}
_SAFE_UNARYOPS = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}
_SAFE_FUNCS = {
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "asin": math.asin,
    "acos": math.acos,
    "atan": math.atan,
    "sqrt": math.sqrt,
    "exp": math.exp,
    "ln": math.log,
}


def safe_eval_angle(expr: str, bindings: dict[str, float] | None = None) -> float:
    """Safely evaluate an OpenQASM arithmetic parameter expression using AST whitelist."""
    env = {"pi": math.pi, "π": math.pi}
    if bindings:
        for k, v in bindings.items():
            env[k] = float(v)
    node = ast.parse(expr.strip(), mode="eval")

    def _eval(n: ast.AST) -> float:
        if isinstance(n, ast.Expression):
            return _eval(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            return float(n.value)
        if isinstance(n, ast.Name):
            if n.id not in env:
                raise ValueError(f"Unbound QASM parameter: {n.id!r}")
            return float(env[n.id])
        if isinstance(n, ast.BinOp) and type(n.op) in _SAFE_BINOPS:
            return float(_SAFE_BINOPS[type(n.op)](_eval(n.left), _eval(n.right)))
        if isinstance(n, ast.UnaryOp) and type(n.op) in _SAFE_UNARYOPS:
            return float(_SAFE_UNARYOPS[type(n.op)](_eval(n.operand)))
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in _SAFE_FUNCS:
            if len(n.args) != 1 or n.keywords:
                raise ValueError(f"Invalid function call in QASM expression: {expr!r}")
            return float(_SAFE_FUNCS[n.func.id](_eval(n.args[0])))
        raise ValueError(f"Unsupported expression in QASM parameter: {expr!r}")

    val = _eval(node)
    if not math.isfinite(val):
        raise ValueError(f"Non-finite QASM parameter value in {expr!r}")
    return val


@dataclass(frozen=True)
class GateOp:
    name: str
    qubits: tuple[int, ...]
    params: tuple[float, ...] = ()
    clbits: tuple[int, ...] = ()


@dataclass
class ParsedCircuit:
    num_qubits: int
    num_clbits: int = 0
    ops: list[GateOp] = field(default_factory=list)
    qregs: dict[str, list[int]] = field(default_factory=dict)
    cregs: dict[str, list[int]] = field(default_factory=dict)
    inputs: list[str] = field(default_factory=list)


def _strip_comments(qasm: str) -> str:
    qasm = re.sub(r"/\*.*?\*/", "", qasm, flags=re.DOTALL)
    qasm = re.sub(r"//[^\n]*", "", qasm)
    return qasm


def _split_top_level(s: str, sep: str = ",") -> list[str]:
    parts, buf, depth = [], [], 0
    for ch in s:
        if ch in "([":
            depth += 1
        elif ch in ")]":
            depth -= 1
        if ch == sep and depth == 0:
            parts.append("".join(buf).strip())
            buf = []
        else:
            buf.append(ch)
    tail = "".join(buf).strip()
    if tail:
        parts.append(tail)
    return parts


def parse_qasm(qasm: str, bindings: dict[str, float] | None = None, max_ops: int = 50000) -> ParsedCircuit:
    """Parse OpenQASM 2.0 / 3.0 circuit text into a flat list of GateOps."""
    clean = _strip_comments(qasm)
    custom_gates: dict[str, tuple[list[str], list[str], list[str]]] = {}

    # Extract custom gate definitions: gate name[(params)] qargs { body }
    gate_pat = re.compile(
        r"\bgate\s+([A-Za-z_]\w*)\s*(?:\(([^)]*)\))?\s+([^{]+)\{([^}]*)\}",
        flags=re.MULTILINE,
    )
    while True:
        m = gate_pat.search(clean)
        if not m:
            break
        gname = m.group(1)
        pnames = [p.strip() for p in m.group(2).split(",") if p.strip()] if m.group(2) else []
        qnames = [q.strip() for q in m.group(3).split(",") if q.strip()]
        body_stmts = [st.strip() for st in m.group(4).split(";") if st.strip()]
        custom_gates[gname] = (pnames, qnames, body_stmts)
        clean = clean[: m.start()] + clean[m.end() :]

    circ = ParsedCircuit(num_qubits=0, num_clbits=0)
    stmts = [st.strip() for st in clean.split(";") if st.strip()]

    def resolve_qarg(arg: str, local_qmap: dict[str, int] | None = None) -> list[int]:
        arg = arg.strip()
        if local_qmap and arg in local_qmap:
            return [local_qmap[arg]]
        m_idx = re.fullmatch(r"([A-Za-z_]\w*)\s*\[\s*(\d+)\s*\]", arg)
        if m_idx:
            reg, idx = m_idx.group(1), int(m_idx.group(2))
            if reg not in circ.qregs or not (0 <= idx < len(circ.qregs[reg])):
                raise ValueError(f"Invalid qubit reference: {arg!r}")
            return [circ.qregs[reg][idx]]
        if arg in circ.qregs:
            return list(circ.qregs[arg])
        raise ValueError(f"Unknown qubit argument: {arg!r}")

    def resolve_carg(arg: str) -> list[int]:
        arg = arg.strip()
        m_idx = re.fullmatch(r"([A-Za-z_]\w*)\s*\[\s*(\d+)\s*\]", arg)
        if m_idx:
            reg, idx = m_idx.group(1), int(m_idx.group(2))
            if reg not in circ.cregs or not (0 <= idx < len(circ.cregs[reg])):
                raise ValueError(f"Invalid classical bit reference: {arg!r}")
            return [circ.cregs[reg][idx]]
        if arg in circ.cregs:
            return list(circ.cregs[arg])
        raise ValueError(f"Unknown classical argument: {arg!r}")

    def emit_stmt(st: str, env: dict[str, float], local_qmap: dict[str, int] | None = None) -> None:
        if len(circ.ops) > max_ops:
            raise ValueError(f"Circuit exceeds maximum allowed operations ({max_ops})")
        if re.match(r"^OPENQASM\b", st, flags=re.IGNORECASE) or re.match(r"^include\b", st):
            return
        m_in = re.fullmatch(r"input\s+\w+(?:\s*\[\s*\d+\s*\])?\s+([A-Za-z_]\w*)", st)
        if m_in:
            circ.inputs.append(m_in.group(1))
            return
        m_qreg = re.fullmatch(r"qreg\s+([A-Za-z_]\w*)\s*\[\s*(\d+)\s*\]", st) or re.fullmatch(
            r"qubit\s*\[\s*(\d+)\s*\]\s+([A-Za-z_]\w*)", st
        )
        if m_qreg:
            if st.startswith("qreg"):
                name, sz = m_qreg.group(1), int(m_qreg.group(2))
            else:
                sz, name = int(m_qreg.group(1)), m_qreg.group(2)
            circ.qregs[name] = list(range(circ.num_qubits, circ.num_qubits + sz))
            circ.num_qubits += sz
            return
        m_creg = re.fullmatch(r"creg\s+([A-Za-z_]\w*)\s*\[\s*(\d+)\s*\]", st) or re.fullmatch(
            r"bit\s*\[\s*(\d+)\s*\]\s+([A-Za-z_]\w*)", st
        )
        if m_creg:
            if st.startswith("creg"):
                name, sz = m_creg.group(1), int(m_creg.group(2))
            else:
                sz, name = int(m_creg.group(1)), m_creg.group(2)
            circ.cregs[name] = list(range(circ.num_clbits, circ.num_clbits + sz))
            circ.num_clbits += sz
            return
        m_meas = re.fullmatch(r"measure\s+(.+?)\s*->\s*(.+)", st) or re.fullmatch(
            r"(.+?)\s*=\s*measure\s+(.+)", st
        )
        if m_meas:
            if st.startswith("measure"):
                qs, cs = resolve_qarg(m_meas.group(1), local_qmap), resolve_carg(m_meas.group(2))
            else:
                cs, qs = resolve_carg(m_meas.group(1)), resolve_qarg(m_meas.group(2), local_qmap)
            if len(qs) != len(cs):
                raise ValueError(f"Mismatched measurement register sizes in {st!r}")
            for q, c in zip(qs, cs):
                circ.ops.append(GateOp("measure", (q,), (), (c,)))
            return
        if st.startswith("barrier"):
            rest = st[len("barrier") :].strip()
            qs = []
            if rest:
                for tok in _split_top_level(rest, ","):
                    qs.extend(resolve_qarg(tok, local_qmap))
            else:
                qs = list(range(circ.num_qubits))
            circ.ops.append(GateOp("barrier", tuple(qs)))
            return
        if st.startswith("reset "):
            qs = resolve_qarg(st[len("reset ") :].strip(), local_qmap)
            for q in qs:
                circ.ops.append(GateOp("reset", (q,)))
            return

        m_op = re.fullmatch(r"([A-Za-z_]\w*)\s*(?:\((.*?)\))?\s+(.+)", st)
        if not m_op:
            raise ValueError(f"Cannot parse QASM statement: {st!r}")
        gname = m_op.group(1)
        p_raw = _split_top_level(m_op.group(2), ",") if m_op.group(2) else []
        q_raw = _split_top_level(m_op.group(3), ",")
        p_vals = tuple(safe_eval_angle(p, env) for p in p_raw)
        q_lists = [resolve_qarg(q, local_qmap) for q in q_raw]

        lengths = {len(ql) for ql in q_lists if len(ql) > 1}
        if len(lengths) > 1:
            raise ValueError(f"Inconsistent broadcast register lengths in {st!r}")
        reps = next(iter(lengths), 1)
        for idx in range(reps):
            q_tuple = tuple(ql[idx] if len(ql) > 1 else ql[0] for ql in q_lists)
            if len(set(q_tuple)) != len(q_tuple):
                raise ValueError(f"Duplicate qubit in gate {st!r}: {q_tuple}")
            if gname in custom_gates:
                c_pnames, c_qnames, c_body = custom_gates[gname]
                if len(p_vals) != len(c_pnames) or len(q_tuple) != len(c_qnames):
                    raise ValueError(f"Signature mismatch calling custom gate {gname!r}")
                sub_env = {**env, **dict(zip(c_pnames, p_vals))}
                sub_qmap = dict(zip(c_qnames, q_tuple))
                for bst in c_body:
                    emit_stmt(bst, sub_env, sub_qmap)
            else:
                circ.ops.append(GateOp(gname.lower(), q_tuple, p_vals))

    base_env = dict(bindings or {})
    for st in stmts:
        emit_stmt(st, base_env, None)
    return circ


def gate_matrix(name: str, params: tuple[float, ...] = ()) -> np.ndarray:
    """Return exact unitary matrix (2x2 or 4x4) for standard OpenQASM 2/3 quantum gates."""
    g = name.lower()
    if g in ("id", "i"):
        return np.eye(2, dtype=np.complex128)
    if g == "x":
        return np.array([[0, 1], [1, 0]], dtype=np.complex128)
    if g == "y":
        return np.array([[0, -1j], [1j, 0]], dtype=np.complex128)
    if g == "z":
        return np.array([[1, 0], [0, -1]], dtype=np.complex128)
    if g == "h":
        return np.array([[1, 1], [1, -1]], dtype=np.complex128) * SQRT2_INV
    if g == "s":
        return np.array([[1, 0], [0, 1j]], dtype=np.complex128)
    if g == "sdg":
        return np.array([[1, 0], [0, -1j]], dtype=np.complex128)
    if g == "t":
        return np.array([[1, 0], [0, np.exp(1j * math.pi / 4)]], dtype=np.complex128)
    if g == "tdg":
        return np.array([[1, 0], [0, np.exp(-1j * math.pi / 4)]], dtype=np.complex128)
    if g == "sx":
        return 0.5 * np.array([[1 + 1j, 1 - 1j], [1 - 1j, 1 + 1j]], dtype=np.complex128)
    if g == "sxdg":
        return 0.5 * np.array([[1 - 1j, 1 + 1j], [1 + 1j, 1 - 1j]], dtype=np.complex128)
    if g == "rx":
        (th,) = params
        c, s = math.cos(th / 2), math.sin(th / 2)
        return np.array([[c, -1j * s], [-1j * s, c]], dtype=np.complex128)
    if g == "ry":
        (th,) = params
        c, s = math.cos(th / 2), math.sin(th / 2)
        return np.array([[c, -s], [s, c]], dtype=np.complex128)
    if g == "rz":
        (th,) = params
        return np.array([[np.exp(-0.5j * th), 0], [0, np.exp(0.5j * th)]], dtype=np.complex128)
    if g in ("p", "u1"):
        (lam,) = params
        return np.array([[1, 0], [0, np.exp(1j * lam)]], dtype=np.complex128)
    if g == "u2":
        phi, lam = params
        return SQRT2_INV * np.array(
            [[1, -np.exp(1j * lam)], [np.exp(1j * phi), np.exp(1j * (phi + lam))]],
            dtype=np.complex128,
        )
    if g in ("u", "u3"):
        th, phi, lam = params
        c, s = math.cos(th / 2), math.sin(th / 2)
        return np.array(
            [[c, -np.exp(1j * lam) * s], [np.exp(1j * phi) * s, np.exp(1j * (phi + lam)) * c]],
            dtype=np.complex128,
        )
    if g in ("cx", "cnot"):
        return np.array([[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 0, 1], [0, 0, 1, 0]], dtype=np.complex128)
    if g == "cz":
        return np.diag([1.0, 1.0, 1.0, -1.0]).astype(np.complex128)
    if g in ("cp", "cu1"):
        (lam,) = params
        return np.diag([1.0, 1.0, 1.0, np.exp(1j * lam)]).astype(np.complex128)
    if g == "swap":
        return np.array([[1, 0, 0, 0], [0, 0, 1, 0], [0, 1, 0, 0], [0, 0, 0, 1]], dtype=np.complex128)
    if g == "rzz":
        (th,) = params
        em, ep = np.exp(-0.5j * th), np.exp(0.5j * th)
        return np.diag([em, ep, ep, em]).astype(np.complex128)
    if g == "rxx":
        (th,) = params
        c, s = math.cos(th / 2), -1j * math.sin(th / 2)
        return np.array([[c, 0, 0, s], [0, c, s, 0], [0, s, c, 0], [s, 0, 0, c]], dtype=np.complex128)
    if g == "ccx":
        m = np.eye(8, dtype=np.complex128)
        m[6, 6], m[7, 7], m[6, 7], m[7, 6] = 0, 0, 1, 1
        return m
    raise ValueError(f"Unsupported quantum gate: {name!r}")


def _apply_unitary_tensor(tensor: np.ndarray, mat: np.ndarray, qubits: tuple[int, ...], n_axes: int) -> np.ndarray:
    """Apply k-qubit gate matrix to axes `qubits` of `tensor` (which has >= n_axes axes)."""
    k = len(qubits)
    u_tensor = mat.reshape((2,) * (2 * k))
    contract_axes = (tuple(range(k, 2 * k)), qubits)
    out = np.tensordot(u_tensor, tensor, axes=contract_axes)
    # tensordot places the k output axes at positions 0..k-1; move them back to `qubits`
    src = list(range(k))
    return np.moveaxis(out, src, list(qubits))


def simulate_statevector(
    circ: ParsedCircuit,
    initial_state: np.ndarray | None = None,
    ignore_measurements: bool = True,
) -> np.ndarray:
    """Simulate pure-state tensor of shape (2,)*n (axis i = qubit i)."""
    n = circ.num_qubits
    if n > 20:
        raise ValueError(f"Statevector simulation supports up to 20 qubits (got {n})")
    if initial_state is None:
        state = np.zeros((2,) * n, dtype=np.complex128)
        state[(0,) * n] = 1.0
    else:
        state = np.asarray(initial_state, dtype=np.complex128).reshape((2,) * n).copy()

    for op in circ.ops:
        if op.name == "barrier":
            continue
        if op.name in ("measure", "reset"):
            if ignore_measurements:
                continue
            raise ValueError(f"Non-unitary operation {op.name!r} disallowed in pure unitary check")
        mat = gate_matrix(op.name, op.params)
        state = _apply_unitary_tensor(state, mat, op.qubits, n)
    return state


def circuit_unitary(circ: ParsedCircuit, active_qubits: list[int] | None = None) -> np.ndarray:
    """Compute exact 2^m x 2^m unitary matrix over `active_qubits` (or all qubits).
    If `active_qubits` is a proper subset of physical qubits, verifies that all unused
    ancilla qubits remain strictly unentangled in |0> and no operations touch outside active+idle.
    """
    if active_qubits is None:
        active = list(range(circ.num_qubits))
    else:
        active = list(active_qubits)
    m = len(active)
    if m > 11:
        raise ValueError(f"Full unitary matrix check supports up to 11 active qubits (got {m})")

    # Map active + any touched auxiliary physical qubits into a compact register
    touched = set(active)
    for op in circ.ops:
        if op.name not in ("barrier", "measure"):
            if op.name == "reset":
                raise ValueError("Mid-circuit reset is non-unitary")
            touched.update(op.qubits)
    extra = sorted(touched - set(active))
    all_q = active + extra
    k_tot = len(all_q)
    if k_tot > 12:
        raise ValueError(f"Routed circuit touches too many physical qubits ({k_tot} > 12) for dense unitary check")
    q_remap = {phys: idx for idx, phys in enumerate(all_q)}

    # Batch state: (2,)*k_tot + (2**m,), initialized to basis states on `0..m-1` and |0> on `m..k_tot-1`
    batch = np.zeros((2**m, 2**extra.__len__(), 2**m), dtype=np.complex128)
    for col in range(2**m):
        batch[col, 0, col] = 1.0
    tensor = batch.reshape((2,) * k_tot + (2**m,))

    for op in circ.ops:
        if op.name in ("barrier", "measure"):
            continue
        mat = gate_matrix(op.name, op.params)
        mapped_qs = tuple(q_remap[q] for q in op.qubits)
        tensor = _apply_unitary_tensor(tensor, mat, mapped_qs, k_tot)

    reshaped = tensor.reshape((2**m, 2 ** len(extra), 2**m))
    # Verify any extra borrowed routing qubits return cleanly to |0>
    if extra:
        leak = float(np.max(np.sum(np.abs(reshaped[:, 1:, :]) ** 2, axis=(0, 1))))
        if leak > 1e-7:
            raise ValueError(f"Borrowed physical routing qubits did not return cleanly to |0> (leakage={leak:.3e})")
    return reshaped[:, 0, :]


def unitary_process_fidelity(u_target: np.ndarray, u_actual: np.ndarray) -> float:
    """Global-phase-invariant Hilbert-Schmidt process fidelity |Tr(U^dagger V)|^2 / d^2 in [0, 1]."""
    if u_target.shape != u_actual.shape:
        raise ValueError(f"Unitary shape mismatch: {u_target.shape} vs {u_actual.shape}")
    d = u_target.shape[0]
    inner = np.vdot(u_target, u_actual)
    return float((abs(inner) ** 2) / (d * d))


def check_routed_unitary_equivalence(
    target_circ: ParsedCircuit,
    routed_circ: ParsedCircuit,
    initial_layout: list[int],
    final_layout: list[int] | None = None,
    tol: float = 1e-7,
) -> tuple[bool, float, str]:
    """Verify that `routed_circ` implements `target_circ` up to `initial_layout` and `final_layout`.
    `initial_layout[i]` = physical qubit holding logical qubit i at t=0;
    `final_layout[i]` = physical qubit holding logical qubit i at end (defaults to initial_layout).
    """
    n_log = target_circ.num_qubits
    if final_layout is None:
        final_layout = list(initial_layout)
    if len(initial_layout) != n_log or len(final_layout) != n_log:
        return False, 0.0, f"Layout length must equal {n_log}"
    if len(set(initial_layout)) != n_log or len(set(final_layout)) != n_log:
        return False, 0.0, "Layout contains duplicate physical qubits"
    if any(not (0 <= q < routed_circ.num_qubits) for q in initial_layout + final_layout):
        return False, 0.0, "Layout references out-of-range physical qubit"

    active_union = list(dict.fromkeys(initial_layout + final_layout))
    u_target = circuit_unitary(target_circ)
    u_phys = circuit_unitary(routed_circ, active_qubits=active_union)

    k = len(active_union)
    pos_of = {q: idx for idx, q in enumerate(active_union)}
    in_pos = [pos_of[q] for q in initial_layout]
    out_pos = [pos_of[q] for q in final_layout]
    in_extra = [i for i in range(k) if i not in in_pos]
    out_extra = [i for i in range(k) if i not in out_pos]

    u_t = u_phys.reshape((2,) * (2 * k))
    # Permute output axes so logical final qubits come first, then extra; same for input axes
    perm = out_pos + out_extra + [k + p for p in in_pos] + [k + p for p in in_extra]
    u_perm = np.transpose(u_t, perm).reshape((2**n_log, 2 ** len(out_extra), 2**n_log, 2 ** len(in_extra)))
    # Restrict input extra qubits to |0>, verify output extra qubits end in |0>
    sub = u_perm[:, :, :, 0]  # shape (2**n_log, 2**extra, 2**n_log)
    if out_extra:
        leak = float(np.max(np.sum(np.abs(sub[:, 1:, :]) ** 2, axis=(0, 1))))
        if leak > 1e-6:
            return False, 0.0, f"Swap ancilla leakage at end of circuit ({leak:.3e})"
    u_eff = sub[:, 0, :]
    fid = unitary_process_fidelity(u_target, u_eff)
    ok = (1.0 - fid) <= tol
    return ok, fid, "OK" if ok else f"Process fidelity {fid:.8f} below required {1.0 - tol:.8f}"


def parse_pauli_hamiltonian(text: str) -> list[tuple[float, str]]:
    """Parse Pauli sum string like '-7.5089*IIII + 0.1561*ZIII - 0.0139*XZXI' (q0 is leftmost)."""
    terms: list[tuple[float, str]] = []
    for sign, coef, pauli in re.findall(r"([+-]?)\s*([0-9]+(?:\.[0-9]*)?(?:[eE][+-]?\d+)?)\s*\*\s*([IXYZ]+)", text):
        c = -float(coef) if sign == "-" else float(coef)
        terms.append((c, pauli))
    if not terms:
        raise ValueError("No Pauli terms parsed from Hamiltonian string")
    return terms


_PAULI_MATS = {
    "I": np.eye(2, dtype=np.complex128),
    "X": np.array([[0, 1], [1, 0]], dtype=np.complex128),
    "Y": np.array([[0, -1j], [1j, 0]], dtype=np.complex128),
    "Z": np.array([[1, 0], [0, -1]], dtype=np.complex128),
}


def expectation_value(state_tensor: np.ndarray, terms: list[tuple[float, str]]) -> float:
    """Compute exact <psi | H | psi> for a normalized state tensor of shape (2,)*n."""
    n = state_tensor.ndim
    norm2 = float(np.vdot(state_tensor, state_tensor).real)
    if abs(norm2 - 1.0) > 1e-6:
        raise ValueError(f"Statevector is not normalized (norm^2 = {norm2})")
    total = 0.0
    for coef, pstr in terms:
        if len(pstr) != n:
            raise ValueError(f"Pauli string {pstr!r} length != {n}")
        cur = state_tensor
        for axis, ch in enumerate(pstr):
            if ch != "I":
                cur = _apply_unitary_tensor(cur, _PAULI_MATS[ch], (axis,), n)
        total += coef * float(np.vdot(state_tensor, cur).real)
    return total


def circuit_stats(circ: ParsedCircuit) -> dict[str, Any]:
    """Compute gate counts, 2-qubit gate count, total circuit depth, and 2-qubit gate depth."""
    counts: dict[str, int] = {}
    layer_all = [0] * max(1, circ.num_qubits)
    layer_2q = [0] * max(1, circ.num_qubits)
    two_q = 0
    total = 0
    for op in circ.ops:
        if op.name in ("barrier", "measure", "reset"):
            continue
        counts[op.name] = counts.get(op.name, 0) + 1
        total += 1
        t = max(layer_all[q] for q in op.qubits) + 1
        for q in op.qubits:
            layer_all[q] = t
        if len(op.qubits) >= 2:
            two_q += 1
            t2 = max(layer_2q[q] for q in op.qubits) + 1
            for q in op.qubits:
                layer_2q[q] = t2
    return {
        "total_gates": total,
        "two_qubit_gates": two_q,
        "gate_counts": counts,
        "depth": max(layer_all, default=0),
        "depth_2q": max(layer_2q, default=0),
    }
