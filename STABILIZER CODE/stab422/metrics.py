"""Ideal distributions and the paper's error metric."""

from qiskit import QuantumCircuit
from qiskit.quantum_info import Statevector

from stab422.decode import decode, logical_key


def normalize(counts: dict[str, int]) -> dict[str, float]:
    total = sum(counts.values())
    if total == 0:
        raise ValueError("no shots to normalize")
    return {k: v / total for k, v in counts.items()}


def ideal_distribution(logical_qc: QuantumCircuit, tol: float = 1e-12) -> dict[str, float]:
    """Exact output distribution of a measurement-free logical circuit (Qiskit order)."""
    probs = Statevector(logical_qc).probabilities_dict()
    return {str(k): float(v) for k, v in probs.items() if v > tol}  # plain types: JSON-safe


def post_select(probs: dict[str, float], tol: float = 1e-12) -> tuple[dict[str, float], float]:
    """Exact post-selection of an outcome distribution over raw bitstrings.

    Returns (normalised decoded logical distribution, acceptance). The distribution is
    empty when no outcome is accepted.
    """
    accepted: dict[str, float] = {}
    for bitstring, p in probs.items():
        result = decode(bitstring)
        if result is not None:
            key = logical_key(*result)
            accepted[key] = accepted.get(key, 0.0) + float(p)
    acceptance = sum(accepted.values())
    if acceptance <= tol:
        return {}, acceptance
    return {k: v / acceptance for k, v in accepted.items() if v > tol}, acceptance


def exact_decoded(encoded_qc: QuantumCircuit, tol: float = 1e-12) -> tuple[dict[str, float], float]:
    """Exact post-selected logical distribution and acceptance of a measurement-free encoded
    circuit: Statevector probabilities pushed through `decode`, no sampling."""
    decoded, acceptance = post_select(Statevector(encoded_qc).probabilities_dict(), tol)
    if not decoded:
        raise ValueError(f"{encoded_qc.name}: every outcome is rejected")
    return decoded, acceptance


def tvd(p: dict[str, float], q: dict[str, float]) -> float:
    """Statistical distance 1/2 * sum |p_i - q_i| (paper, Eqs. A5-A6)."""
    keys = set(p) | set(q)
    return 0.5 * sum(abs(p.get(k, 0.0) - q.get(k, 0.0)) for k in keys)
