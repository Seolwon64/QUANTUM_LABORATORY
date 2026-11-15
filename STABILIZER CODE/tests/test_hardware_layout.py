"""Placement on a heavy-hex chip (offline calibration snapshot of ibm_kingston, no account needed)."""

import pytest
from qiskit.transpiler import generate_preset_pass_manager

from stab422.circuits import bare_00, encode_00_fork, encode_00_paper, encode_0p, interaction_edges, with_measurement
from stab422.hardware import (
    active_qubits,
    best_embedding,
    best_readout_qubits,
    hardware_plan,
    load_backend,
    placement_cost,
    transpile_for,
    two_qubit_gate_count,
)


@pytest.fixture(scope="module")
def heron():
    return load_backend("fake_kingston")


def test_fork_circuit_compiles_without_swaps(heron):
    c = transpile_for(heron, with_measurement(encode_00_fork()))
    assert (c.design_2q, c.compiled_2q) == (5, 5)
    coupling = {frozenset(e) for e in heron.coupling_map.get_edges()}
    for edge in interaction_edges(encode_00_fork()):
        a, b = tuple(edge)
        assert frozenset((c.physical[a], c.physical[b])) in coupling  # every CNOT pair is a real coupler


def test_paper_circuit_needs_swaps_on_heavy_hex(heron):
    """The control: Fig. 2 needs a 5-qubit ring, which heavy-hex does not have."""
    c = transpile_for(heron, with_measurement(encode_00_paper()))
    assert c.design_2q == 5
    assert c.compiled_2q > c.design_2q


def test_bare_reference_uses_best_readout_qubits(heron):
    """Paper: the unencoded circuit must run on the best qubits available."""
    c = transpile_for(heron, with_measurement(bare_00()))
    assert c.physical == best_readout_qubits(heron, 2)


def test_placement_avoids_the_bad_qubit_trivial_layout_picked(heron):
    """Level-1 TrivialLayout put enc0p on qubits 0-3, and qubit 1 misreads 16.8% of shots."""
    c = transpile_for(heron, with_measurement(encode_0p()))
    assert c.physical != [0, 1, 2, 3]
    assert max(heron.target["measure"][(q,)].error for q in c.physical) < 0.05


def test_chooser_is_never_worse_than_qiskits_own_layout(heron):
    """Under the documented cost (coupler + readout error), for every SWAP-free plan circuit."""
    for qc in hardware_plan():
        if two_qubit_gate_count(qc) == 0:
            continue
        ours = best_embedding(heron, qc)
        if ours is None:  # enc00_paper: no SWAP-free placement exists
            assert qc.name == "enc00_paper"
            continue
        tqc = generate_preset_pass_manager(optimization_level=1, backend=heron, seed_transpiler=7).run(qc)
        if two_qubit_gate_count(tqc) == two_qubit_gate_count(qc):
            theirs = list(tqc.layout.final_index_layout()[: qc.num_qubits])
            assert placement_cost(heron, qc, ours) <= placement_cost(heron, qc, theirs) + 1e-12, qc.name


def test_excluded_qubits_are_never_used(heron):
    fork = with_measurement(encode_00_fork())
    centre = transpile_for(heron, fork).physical[1]
    moved = transpile_for(heron, fork, exclude=frozenset({centre}))
    assert centre not in active_qubits(moved.circuit)
    assert moved.design_2q == moved.compiled_2q == 5  # still SWAP-free

    best = best_readout_qubits(heron, 1)[0]
    bare = transpile_for(heron, with_measurement(bare_00()), exclude=frozenset({best}))
    assert best not in bare.physical


def test_routed_paper_circuit_also_avoids_excluded_qubits(heron):
    """enc00_paper is placed and routed by Qiskit; the masked target steers it away."""
    paper = with_measurement(encode_00_paper())
    used = set(active_qubits(transpile_for(heron, paper).circuit))
    rerouted = transpile_for(heron, paper, exclude=frozenset(used))
    assert not used & set(active_qubits(rerouted.circuit))


def test_measured_readout_replaces_the_reported_one(heron):
    """Step 6: placement uses the readout check's numbers, not the calibration's."""
    fork = with_measurement(encode_00_fork())
    before = transpile_for(heron, fork).physical
    reported = {}
    for q in range(heron.num_qubits):
        props = heron.target["measure"].get((q,))
        reported[q] = props.error if props is not None and props.error is not None else 1.0
    assert transpile_for(heron, fork, readout=reported).physical == before  # same numbers, same placement
    disagreeing = {**reported, before[0]: 0.5}  # the check finds a qubit the calibration calls good
    assert before[0] not in transpile_for(heron, fork, readout=disagreeing).physical
    unmeasured = {q: e for q, e in reported.items() if q != before[1]}
    assert before[1] not in active_qubits(transpile_for(heron, fork, readout=unmeasured).circuit)


def test_identical_shapes_get_identical_qubits(heron):
    """Placement depends on the interaction pattern only, so every fork variant shares its qubits."""
    forks = [qc for qc in hardware_plan() if qc.name.startswith("enc00_fork")]
    assert len(forks) == 5
    assert len({tuple(transpile_for(heron, qc).physical) for qc in forks}) == 1
