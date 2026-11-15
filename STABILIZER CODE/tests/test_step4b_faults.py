"""Step 4b: the fault-injection harness, its negative control, and every encoded circuit."""

import pytest

import scripts.step6_hardware as step6
from stab422.circuits import encode_00_fork, encode_00_paper
from stab422.family import FAMILY, encoded
from stab422.faults import check_compiled, ideal_of, inject_all, negative_control, restrict_to_active
from stab422.hardware import PLAN_SEED, hardware_plan, load_backend, transpile_for
from stab422.paths import DATA_DIR

ENCODED = [encoded(m) for m in FAMILY] + [encoded(FAMILY[0], encode_00_paper)]
NAMES = [qc.name for qc in ENCODED]


def undetected(results):
    return [r for r in results if r.undetected]


@pytest.mark.parametrize("qc", ENCODED, ids=NAMES)
def test_fault_count_follows_the_model(qc):
    """3 Paulis per qubit after preparation and per 1q gate, 15 per 2q gate, 1 flip per measured bit."""
    n = qc.num_qubits
    n1 = sum(inst.operation.num_qubits == 1 for inst in qc.data)
    n2 = sum(inst.operation.num_qubits == 2 for inst in qc.data)
    assert len(inject_all(qc, ideal_of(qc))) == 3 * n + 3 * n1 + 15 * n2 + n


def test_negative_control_has_exactly_8_undetected_faults():
    """Roadmap: a different count means the harness and the model disagree."""
    qc = negative_control()
    results = inject_all(qc, ideal_of(qc))
    bad = undetected(results)
    assert len(results) == 3 * 5 + 3 * 1 + 15 * 5 + 5 == 98
    assert len(bad) == 8
    # X/Y on paper 1 after CX 1->3 (spreads to 4), or X/Y on both 1 and 4 after CX 1->4:
    # X1X4 = logical X1X2 on the data, and the ancilla is flipped twice.
    assert {r.pauli for r in bad if (r.where, r.qubits) == ("cx", (0, 2))} == {"XI", "XZ", "YI", "YZ"}
    assert {r.pauli for r in bad if (r.where, r.qubits) == ("cx", (0, 3))} == {"XX", "XY", "YX", "YY"}


@pytest.mark.parametrize("qc", ENCODED, ids=NAMES)
def test_every_encoded_circuit_is_fault_tolerant(qc):
    assert [str(r) for r in undetected(inject_all(qc, ideal_of(qc)))] == []


def test_harness_refuses_a_wrong_ideal():
    with pytest.raises(ValueError, match="fault-free"):
        inject_all(encode_00_fork(), {"11": 1.0})


@pytest.fixture(scope="module")
def compiled_encoded():
    """The encoded circuits exactly as step 6 compiles them (same seed), on the offline snapshot."""
    heron = load_backend("fake_kingston")
    return {
        qc.name: transpile_for(heron, qc, seed=PLAN_SEED)
        for qc in hardware_plan()
        if qc.metadata["role"] == "encoded"
    }


def test_compiled_encoded_circuits_pass_except_the_paper_control(compiled_encoded):
    failing = {name for name, c in compiled_encoded.items() if undetected(check_compiled(c))}
    assert "enc00_fork" not in failing
    assert failing <= step6.EXPECTED_SWAPS  # only the SWAP-routed control may fail; its count is recorded


def test_compiled_fork_is_checked_on_its_5_active_qubits(compiled_encoded):
    c = compiled_encoded["enc00_fork"]
    qc, measured, physical = restrict_to_active(c.circuit)
    assert qc.num_qubits == 5
    assert physical == sorted(c.physical)
    assert sorted(measured) == list(range(5))


def test_step6_refuses_circuits_with_undetected_faults(monkeypatch, capsys):
    """Without its exemption, the SWAP-routed paper circuit must block submission."""
    before = set(DATA_DIR.glob("*")) if DATA_DIR.exists() else set()
    monkeypatch.setattr(step6, "EXPECTED_SWAPS", set())
    assert step6.main(["--backend", "fake_kingston"]) == 0  # the dry run still only reports
    out = capsys.readouterr().out
    assert "WARNING enc00_paper:" in out and "undetected single faults" in out
    assert step6.main(["--backend", "fake_kingston", "--confirm"]) == 1
    assert (set(DATA_DIR.glob("*")) if DATA_DIR.exists() else set()) == before
