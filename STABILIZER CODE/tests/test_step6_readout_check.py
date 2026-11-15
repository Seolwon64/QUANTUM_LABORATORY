"""Step 6 re-run tooling: waiting for the QPU charge, the readout pre-check, qubit exclusion."""

import pytest

import scripts.step6_hardware as step6
from stab422.hardware import load_backend
from stab422.paths import DATA_DIR
from stab422.readout_check import check_circuit, one_to_zero_rates, select_qubits
from stab422.run import charged_seconds


class FakeJob:
    """job.usage() reads the given values in turn, then keeps the last one."""

    def __init__(self, readings):
        self.readings = list(readings)

    def usage(self):
        return self.readings.pop(0) if len(self.readings) > 1 else self.readings[0]


def test_charge_is_awaited_until_it_is_nonzero():
    assert charged_seconds(FakeJob([0, 0, 378]), interval=0) == 378


def test_charge_is_none_if_never_finalised():
    assert charged_seconds(FakeJob([0]), timeout=0, interval=0) is None


def test_one_to_zero_rates_read_each_clbit():
    counts = {"11": 950, "10": 30, "01": 20}  # clbit 0 (rightmost) = qubit 5, clbit 1 = qubit 8
    assert one_to_zero_rates(counts, [5, 8]) == pytest.approx({5: 0.03, 8: 0.02})


def test_check_circuit_prepares_and_reads_each_listed_qubit():
    qc = check_circuit(10, [7, 2])
    assert dict(qc.count_ops()) == {"x": 2, "measure": 2}
    reads = [(qc.find_bit(i.qubits[0]).index, qc.find_bit(i.clbits[0]).index)
             for i in qc.data if i.operation.name == "measure"]
    assert reads == [(7, 0), (2, 1)]


def test_select_qubits_excludes_then_checks_only_the_new_qubits():
    def place(exclude):  # excluding qubit 2 moves the plan onto qubit 4
        return {1, 3, 4} if 2 in exclude else {1, 2, 3}

    measured = []

    def measure(qubits):
        measured.append(qubits)
        return {q: (0.08 if q == 2 else 0.01) for q in qubits}, None

    exclude, rounds = select_qubits(place, measure, exclude=frozenset({55}))
    assert exclude == {2, 55}
    assert measured == [[1, 2, 3], [4]]
    assert [r.bad for r in rounds] == [[2], []]


def test_select_qubits_gives_up_after_max_rounds():
    with pytest.raises(RuntimeError, match="not running"):
        select_qubits(lambda ex: {len(ex)}, lambda qs: ({q: 0.5 for q in qs}, None), max_rounds=2)


def test_readout_check_runs_on_the_runtime_sampler(tmp_path):
    """The check circuit is accepted as it is by SamplerV2 (local mode on a fake backend)."""
    rates, record = step6.run_readout_check(load_backend("fake_kingston"), [50, 148], simulated=True,
                                            data_dir=tmp_path)
    assert set(rates) == {50, 148} and all(0 <= r < 0.2 for r in rates.values())
    assert record.startswith(str(tmp_path))


def test_dry_run_with_exclusions_submits_nothing(capsys):
    before = set(DATA_DIR.glob("*")) if DATA_DIR.exists() else set()
    assert step6.main(["--backend", "fake_kingston", "--exclude", "148"]) == 0  # 148: a best-readout qubit
    out = capsys.readouterr().out
    assert "excluded qubits: [148]" in out and "WARNING" not in out and "Dry run only" in out
    assert "148" not in out.split("submission order")[0].split("undetected", 1)[1]  # not in the placement table
    assert (set(DATA_DIR.glob("*")) if DATA_DIR.exists() else set()) == before
