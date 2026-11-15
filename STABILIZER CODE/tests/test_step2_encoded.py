"""Step 2: encoded logical |00> on a noise-free simulator (paper circuit and fork variant)."""

import math

import numpy as np
import pytest
from qiskit.quantum_info import Statevector

from conftest import SHOTS
from stab422.circuits import bare_00, encode_00_fork, encode_00_paper, interaction_edges, with_measurement
from stab422.decode import decode_counts
from stab422.metrics import ideal_distribution, normalize, tvd
from stab422.run import sample_counts

ENCODERS = [encode_00_paper, encode_00_fork]


@pytest.mark.parametrize("encoder", ENCODERS, ids=lambda f: f.__name__)
def test_state_is_cat_on_data_with_ancilla_zero(encoder):
    """Exact check: (|0000> + |1111>)/sqrt(2) on data, ancilla |0>. Catches sign errors sampling cannot."""
    target = np.zeros(2**5, dtype=complex)
    target[0b00000] = target[0b01111] = 1 / math.sqrt(2)  # bit 4 (ancilla) is 0 in both
    assert Statevector(encoder()).equiv(Statevector(target))


@pytest.mark.parametrize("encoder", ENCODERS, ids=lambda f: f.__name__)
def test_ancilla_always_zero_and_only_cat_strings(encoder, ideal_sampler):
    counts = sample_counts([with_measurement(encoder())], ideal_sampler, SHOTS)[0]
    assert set(counts) == {"00000", "01111"}  # both branches appear, nothing else
    assert all(s[0] == "0" for s in counts)  # leftmost char = ancilla


@pytest.mark.parametrize("encoder", ENCODERS, ids=lambda f: f.__name__)
def test_decoded_distribution_matches_ideal_logical_00(encoder, ideal_sampler):
    counts = sample_counts([with_measurement(encoder())], ideal_sampler, SHOTS)[0]
    d = decode_counts(counts)
    assert d.accepted == SHOTS  # no noise -> nothing discarded
    assert tvd(normalize(d.logical), ideal_distribution(bare_00())) == 0.0


def test_paper_circuit_needs_a_5_ring_but_fork_is_a_tree():
    """Why the fork variant exists: heavy-hex has no cycle shorter than 12 qubits."""
    ring = {frozenset(e) for e in [(0, 1), (1, 2), (2, 3), (3, 4), (4, 0)]}
    assert interaction_edges(encode_00_paper()) == ring

    fork = interaction_edges(encode_00_fork())
    assert fork == {frozenset(e) for e in [(0, 1), (1, 2), (1, 4), (4, 3)]}
    degree = {q: sum(q in e for e in fork) for q in range(5)}
    assert len(fork) == 4 and max(degree.values()) == 3  # 5 nodes, 4 edges, connected -> tree
