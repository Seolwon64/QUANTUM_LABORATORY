"""Decoding rules and the bit-order convention."""

import itertools

import pytest
from qiskit import QuantumCircuit

from conftest import SHOTS
from stab422.circuits import with_measurement
from stab422.decode import decode, decode_counts, logical_key, paper_bits
from stab422.run import sample_counts


def qiskit_string(b1, b2, b3, b4, a=None):
    """Build a Qiskit-order string from bits written in paper order."""
    s = f"{b4}{b3}{b2}{b1}"
    return s if a is None else f"{a}{s}"


def test_bit_order_convention(ideal_sampler):
    """X on qubit index 0 (paper qubit 1) must show up as the RIGHTMOST character."""
    qc = QuantumCircuit(5, name="x_on_q0")
    qc.x(0)
    counts = sample_counts([with_measurement(qc)], ideal_sampler, SHOTS)[0]
    assert counts == {"00001": SHOTS}
    assert paper_bits("00001") == (1, 0, 0, 0, 0)


# Paper Eqs. (1)-(4): every codeword string and the logical value it encodes.
CODEWORDS = [
    ((0, 0, 0, 0), (0, 0)), ((1, 1, 1, 1), (0, 0)),
    ((1, 1, 0, 0), (0, 1)), ((0, 0, 1, 1), (0, 1)),
    ((1, 0, 1, 0), (1, 0)), ((0, 1, 0, 1), (1, 0)),
    ((0, 1, 1, 0), (1, 1)), ((1, 0, 0, 1), (1, 1)),
]


@pytest.mark.parametrize("paper, expected", CODEWORDS)
def test_codewords_decode_to_paper_values(paper, expected):
    assert decode(qiskit_string(*paper, a=0)) == expected  # with ancilla bit
    assert decode(qiskit_string(*paper)) == expected  # circuits without ancilla


def test_every_odd_parity_string_is_rejected():
    odd = [b for b in itertools.product((0, 1), repeat=4) if sum(b) % 2 == 1]
    assert len(odd) == 8
    for bits in odd:
        assert decode(qiskit_string(*bits, a=0)) is None
        assert decode(qiskit_string(*bits)) is None


def test_ancilla_one_is_rejected_even_for_a_valid_codeword():
    for paper, _ in CODEWORDS:
        assert decode(qiskit_string(*paper, a=1)) is None


def test_logical_key_puts_logical_qubit_1_rightmost():
    assert logical_key(1, 0) == "01"
    assert logical_key(0, 1) == "10"


def test_decode_counts_tracks_acceptance():
    counts = {
        qiskit_string(0, 0, 0, 0, a=0): 60,  # accepted -> 00
        qiskit_string(1, 1, 0, 0, a=0): 20,  # accepted -> paper 01 -> key "10"
        qiskit_string(1, 0, 0, 0, a=0): 15,  # odd parity -> rejected
        qiskit_string(1, 1, 1, 1, a=1): 5,  # ancilla flag -> rejected
    }
    d = decode_counts(counts)
    assert d.logical == {"00": 60, "10": 20}
    assert (d.accepted, d.total) == (80, 100)
    assert d.acceptance == pytest.approx(0.8)
