"""Step 6 second-run tooling: QPU charge wait, readout check and monitor, measured-readout placement."""

import json

import pytest

import scripts.step6_hardware as step6
from stab422.analysis import analyze
from stab422.family import FAMILY, bare
from stab422.hardware import load_backend
from stab422.paths import DATA_DIR
from stab422.readout_check import (
    QubitReadout,
    prepared_circuit,
    readout_from_counts,
    readout_from_record,
    wilson_interval,
)
from stab422.run import charged_seconds, save_raw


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


def test_prepared_circuits_set_and_read_each_listed_qubit():
    zero, one = (prepared_circuit(10, [7, 2], value, "readout_check") for value in (0, 1))
    assert dict(zero.count_ops()) == {"measure": 2}
    assert dict(one.count_ops()) == {"x": 2, "measure": 2}
    reads = [(one.find_bit(i.qubits[0]).index, one.find_bit(i.clbits[0]).index)
             for i in one.data if i.operation.name == "measure"]
    assert reads == [(7, 0), (2, 1)]
    assert one.metadata == {"role": "readout_check", "prepared": 1, "qubits": [7, 2]}


def test_wilson_interval_matches_the_textbook_value():
    lo, hi = wilson_interval(200, 10_000)  # 2.0%
    assert lo == pytest.approx(0.01743, abs=1e-4) and hi == pytest.approx(0.02293, abs=1e-4)
    assert wilson_interval(0, 10_000)[0] == 0.0


def test_exclusion_needs_the_lower_bound_above_2_percent():
    """At 10,000 shots, 2.2% measured is not enough evidence; 2.4% is, in either direction."""
    assert not QubitReadout(0.0, 0.022, (0.0, 0.0), wilson_interval(220, 10_000)).fails()
    assert QubitReadout(0.0, 0.024, (0.0, 0.0), wilson_interval(240, 10_000)).fails()
    assert QubitReadout(0.024, 0.0, wilson_interval(240, 10_000), (0.0, 0.0)).fails()


def test_readout_from_counts_reads_both_directions():
    zero = {"00": 9_900, "01": 100}  # clbit 0 = qubit 5 read 1 in 1% of |0> shots
    one = {"11": 9_700, "01": 300}  # clbit 1 = qubit 8 read 0 in 3% of |1> shots
    r = readout_from_counts(zero, one, [5, 8])
    assert (r[5].p01, r[5].p10) == pytest.approx((0.01, 0.0))
    assert (r[8].p01, r[8].p10) == pytest.approx((0.0, 0.03))
    assert r[8].error == pytest.approx(0.015)
    assert r[8].fails() and not r[5].fails()


def test_failed_qubits_are_excluded_and_measured_errors_used():
    measured = {1: QubitReadout(0.0, 0.03, (0.0, 0.0), (0.025, 0.035)),
                2: QubitReadout(0.001, 0.002, (0.0, 0.01), (0.0, 0.01))}
    exclude, readout = step6.exclusions_and_readout(frozenset({55}), measured)
    assert exclude == {1, 55}
    assert readout == pytest.approx({1: 0.015, 2: 0.0015})
    assert step6.exclusions_and_readout(frozenset({55}), None) == ({55}, None)


def test_monitor_circuits_are_kept_out_of_the_comparisons(tmp_path):
    circuits = [bare(FAMILY[0])] + step6.readout_pair(10, [3, 4], "readout_monitor")
    counts = [{"00": 100}, {"00": 99, "01": 1}, {"11": 100}]
    record = json.loads(save_raw("t", circuits, counts, {}, data_dir=tmp_path).read_text(encoding="utf-8"))
    assert [r.circuit for r in analyze(record, n_boot=100)] == ["bare00"]
    monitor = readout_from_record(record, "readout_monitor")
    assert monitor[3].p01 == pytest.approx(0.01) and monitor[4].p01 == 0.0
    assert readout_from_record(record, "readout_check") is None


def test_readout_check_runs_on_the_runtime_sampler(tmp_path):
    """The check circuits are accepted as they are by SamplerV2 (local mode on a fake backend)."""
    measured, record = step6.run_readout_check(load_backend("fake_kingston"), [50, 148], simulated=True,
                                               data_dir=tmp_path)
    assert set(measured) == {50, 148}
    assert all(r.p01 < 0.2 and r.p10 < 0.2 for r in measured.values())
    assert str(record).startswith(str(tmp_path))
    assert readout_from_record(json.loads(record.read_text(encoding="utf-8")), "readout_check") == measured


def test_runtime_sampler_needs_one_shot_count_per_job():
    """Why the readout monitor runs at the plan's shot count: qiskit-ibm-runtime 0.52 refuses
    pubs with different shots in one job, and the monitor must share the plan's job."""
    from qiskit_ibm_runtime import SamplerV2

    backend = load_backend("fake_kingston")
    zero, one = step6.readout_pair(backend.num_qubits, [50], "readout_monitor")
    with pytest.raises(Exception, match="same number of shots"):
        SamplerV2(mode=backend).run([(zero, None, 300), (one, None, 500)])


def test_dry_run_with_exclusions_submits_nothing(capsys):
    before = set(DATA_DIR.glob("*")) if DATA_DIR.exists() else set()
    assert step6.main(["--backend", "fake_kingston", "--exclude", "148"]) == 0  # 148: a best-readout qubit
    out = capsys.readouterr().out
    assert "excluded qubits: [148]" in out and "WARNING" not in out and "Dry run only" in out
    assert "148" not in out.split("readout monitor")[0].split("undetected", 1)[1]  # not in the placement table
    assert "readout monitor:" in out
    assert (set(DATA_DIR.glob("*")) if DATA_DIR.exists() else set()) == before
