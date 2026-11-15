"""Raw data is write-once."""

import json

from qiskit import QuantumCircuit

from stab422.run import save_raw


def test_save_raw_never_overwrites(tmp_path):
    qc = QuantumCircuit(1, name="demo")
    first = save_raw("demo", [qc], [{"0": 1}], {"step": "test"}, data_dir=tmp_path)
    second = save_raw("demo", [qc], [{"0": 2}], {"step": "test"}, data_dir=tmp_path)
    assert first != second
    assert json.loads(first.read_text(encoding="utf-8"))["results"][0]["counts"] == {"0": 1}
    assert json.loads(second.read_text(encoding="utf-8"))["results"][0]["counts"] == {"0": 2}


def test_save_raw_keeps_circuit_metadata(tmp_path):
    """Analysis pairs and relabels from data/ alone, so the family metadata must be saved."""
    meta = {"member": "0p_h", "role": "bare", "swap_outputs": True}
    qc = QuantumCircuit(2, name="bare0p_h", metadata=meta)
    path = save_raw("demo", [qc], [{"00": 1}], {"step": "test"}, data_dir=tmp_path)
    assert json.loads(path.read_text(encoding="utf-8"))["results"][0]["metadata"] == meta
