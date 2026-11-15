"""Step 4: the circuit family. Exact checks only (Statevector, no sampling)."""

import math

import numpy as np
import pytest
from qiskit.quantum_info import Statevector

from stab422.circuits import encode_00_paper
from stab422.decode import swap_logical
from stab422.family import FAMILY, Member, bare, encoded, logical
from stab422.hardware import best_readout_qubits, hardware_plan, load_backend, transpile_for
from stab422.metrics import exact_decoded, ideal_distribution, tvd

EXACT = 1e-12
BY_ID = {m.id: m for m in FAMILY}
ENCODED = [(encoded(m), m) for m in FAMILY] + [(encoded(FAMILY[0], encode_00_paper), FAMILY[0])]
ENCODED_IDS = [qc.name for qc, _ in ENCODED]

# Paper Eqs. (1)-(4): logical (l1, l2) -> the two data strings of its codeword, paper order b1..b4.
CODEWORDS = {
    (0, 0): ((0, 0, 0, 0), (1, 1, 1, 1)),
    (0, 1): ((1, 1, 0, 0), (0, 0, 1, 1)),
    (1, 0): ((1, 0, 1, 0), (0, 1, 0, 1)),
    (1, 1): ((0, 1, 1, 0), (1, 0, 0, 1)),
}


def encode_state(logical_sv: Statevector, num_qubits: int) -> Statevector:
    """Ideal encoding of a 2-qubit logical state on data qubits 0..3 (ancilla, if any, in |0>)."""
    amps = np.zeros(2**num_qubits, dtype=complex)
    for (l1, l2), strings in CODEWORDS.items():
        a = logical_sv.data[l1 + 2 * l2]  # logical qubit 1 is index 0, the low bit
        for bits in strings:
            amps[sum(b << i for i, b in enumerate(bits))] += a / math.sqrt(2)
    return Statevector(amps)


@pytest.mark.parametrize(
    "member_id, expected",
    [
        ("0p_h", {"00": 0.5, "10": 0.5}),  # logical SWAP visible: without it, 00/01
        ("bell_s_h", {"01": 0.5, "10": 0.5}),  # CZ phase visible: without it, 00/11
        ("00_x1", {"01": 1.0}),
        ("00_x2", {"10": 1.0}),
        ("00_x1_x2", {"11": 1.0}),
    ],
)
def test_logical_reference_matches_roadmap(member_id, expected):
    assert ideal_distribution(logical(BY_ID[member_id])) == pytest.approx(expected)


@pytest.mark.parametrize("qc, m", ENCODED, ids=ENCODED_IDS)
def test_encoded_decodes_exactly_to_ideal(qc, m):
    decoded, acceptance = exact_decoded(qc)
    assert acceptance == pytest.approx(1.0, abs=EXACT)
    assert tvd(decoded, ideal_distribution(logical(m))) < EXACT


@pytest.mark.parametrize("qc, m", ENCODED, ids=ENCODED_IDS)
def test_encoded_state_is_the_encoding_of_the_logical_state(qc, m):
    """Amplitudes and relative phases, not only probabilities: checks H(x)4 = H(x)H then SWAP
    and S(x)4 = CZ then Z(x)Z directly on the code."""
    assert Statevector(qc).equiv(encode_state(Statevector(logical(m)), qc.num_qubits))


@pytest.mark.parametrize("m", FAMILY, ids=lambda m: m.id)
def test_bare_relabeled_equals_ideal(m):
    out = ideal_distribution(bare(m))
    if m.swap_outputs:
        out = swap_logical(out)
    assert tvd(out, ideal_distribution(logical(m))) < EXACT


def test_bare_applies_later_gates_to_the_swapped_qubit():
    """After H(x)4 the logical qubits sit on swapped bare qubits; a later X1 must follow them."""
    m = Member("0p", ("H", "X1"))
    assert ideal_distribution(logical(m)) == pytest.approx({"01": 0.5, "11": 0.5})
    assert swap_logical(ideal_distribution(bare(m))) == pytest.approx({"01": 0.5, "11": 0.5})


def test_bare_circuits_have_no_swap_gate():
    for m in FAMILY:
        assert "swap" not in bare(m).count_ops(), m.id


def test_plan_pairs_every_member_once():
    plan = hardware_plan()
    names = [qc.name for qc in plan]
    assert len(names) == len(set(names))
    assert len(plan) == 2 * len(FAMILY) + 1  # + the enc00_paper control
    roles = {(qc.metadata["member"], qc.metadata["role"]) for qc in plan}
    for m in FAMILY:
        assert {(m.id, "encoded"), (m.id, "bare")} <= roles


@pytest.fixture(scope="module")
def compiled_plan():
    heron = load_backend("fake_kingston")
    return heron, [transpile_for(heron, qc) for qc in hardware_plan()]


def test_only_the_paper_control_gains_two_qubit_gates(compiled_plan):
    _, compiled = compiled_plan
    assert {c.name for c in compiled if c.swaps_added} == {"enc00_paper"}


def test_bare_at_level_3_and_encoded_at_level_1(compiled_plan):
    _, compiled = compiled_plan
    for c in compiled:
        assert c.optimization_level == (3 if c.circuit.metadata["role"] == "bare" else 1), c.name


def test_bare_bell_s_h_needs_one_two_qubit_gate(compiled_plan):
    """Level 3 merges the Bell CX and the logical CZ: the unencoded side is not handicapped."""
    _, compiled = compiled_plan
    c = next(c for c in compiled if c.name == "barebell_s_h")
    assert (c.design_2q, c.compiled_2q) == (2, 1)


def test_gate_free_bare_circuits_use_best_readout_qubits(compiled_plan):
    heron, compiled = compiled_plan
    gate_free = [c for c in compiled if c.circuit.metadata["role"] == "bare" and c.design_2q == 0]
    assert gate_free  # bare00, bare0p, bare00_h, ...
    for c in gate_free:
        assert c.physical == best_readout_qubits(heron, 2), c.name
