"""Step 5 end to end on a small scale: noisy local sampler -> raw record -> analysis."""

import json

import pytest

from scripts.step5_noisy import main
from stab422.analysis import analyze
from stab422.hardware import PLAN_SEED, hardware_plan, load_backend, transpile_for
from stab422.run import noisy_sampler, sample_counts, save_raw

SHOTS = 300
SUBSET = ("enc00_fork", "bare00", "enc0p")


def test_noisy_run_is_saved_then_analysed(tmp_path):
    backend = load_backend("fake_kingston")
    plan = [qc for qc in hardware_plan() if qc.name in SUBSET]
    compiled = [transpile_for(backend, qc, seed=PLAN_SEED) for qc in plan]
    counts = sample_counts([c.circuit for c in compiled], noisy_sampler(backend, seed=1), SHOTS)
    path = save_raw("step5_test", plan, counts, {"step": "5", "shots": SHOTS}, data_dir=tmp_path)

    rows = analyze(json.loads(path.read_text(encoding="utf-8")), n_boot=500)
    assert [r.circuit for r in rows] == list(SUBSET)
    for r in rows:
        assert r.shots == SHOTS
        assert r.error_ci[0] <= r.error <= r.error_ci[1]
    for r in rows:
        if r.role == "encoded":
            assert 0.5 < r.acceptance < 1  # noise is on, and the decoder rejects some shots


def test_fewer_than_20000_shots_are_refused():
    with pytest.raises(SystemExit):
        main(["--backend", "fake_kingston", "--shots", "1000"])
