"""Step 5 analysis: P_u, P_e, acceptance and their bootstrap CIs, on records with known answers."""

import pytest

from stab422.analysis import analyze, shot_noise_floor
from stab422.decode import decode_counts
from stab422.family import FAMILY_BY_ID, logical
from stab422.metrics import ideal_distribution, normalize, tvd


def result(name, member, role, counts, swap_outputs=False):
    meta = {"member": member, "role": role}
    if role == "bare":
        meta["swap_outputs"] = swap_outputs
    return {"name": name, "num_qubits": len(next(iter(counts))), "metadata": meta, "counts": counts}


def one_row(res, n_boot=2000):
    (row,) = analyze({"results": [res]}, n_boot=n_boot)
    return row


def test_perfect_counts_give_zero_error_and_zero_width_intervals():
    bare = one_row(result("bare00", "00", "bare", {"00": 20_000}))
    enc = one_row(result("enc00_fork", "00", "encoded", {"00000": 10_000, "01111": 10_000}))
    for row in (bare, enc):
        assert row.error == 0.0 and row.error_ci == (0.0, 0.0)
        assert row.acceptance == 1.0 and row.acceptance_ci == (1.0, 1.0)
        assert row.floor == 0.0  # deterministic ideal: no finite-shot bias


def test_bare_error_matches_tvd_and_lies_inside_its_interval():
    counts = {"00": 18_000, "01": 2_000}
    row = one_row(result("bare00", "00", "bare", counts))
    assert row.error == pytest.approx(0.1)
    assert row.error == pytest.approx(tvd(normalize(counts), {"00": 1.0}))
    lo, hi = row.error_ci
    assert lo < 0.1 < hi and hi - lo < 0.01


def test_bare_outputs_are_relabeled_for_the_logical_swap():
    """bare0p_h measures 00/01; the logical SWAP makes that 00/10, which is the ideal."""
    counts = {"00": 10_000, "01": 10_000}
    assert one_row(result("bare0p_h", "0p_h", "bare", counts, swap_outputs=True)).error == pytest.approx(0, abs=1e-12)
    assert one_row(result("bare0p_h", "0p_h", "bare", counts, swap_outputs=False)).error == pytest.approx(0.5)


def test_encoded_acceptance_and_error_follow_the_decoder():
    counts = {
        "00000": 9_000,  # logical 00
        "01111": 8_000,  # logical 00
        "00011": 1_000,  # paper bits 1100 -> logical (0, 1) -> key "10": an accepted logical error
        "00001": 1_500,  # odd parity -> rejected
        "10000": 500,  # ancilla flag -> rejected
    }
    row = one_row(result("enc00_fork", "00", "encoded", counts))
    d = decode_counts(counts)
    assert (row.accepted, row.shots) == (18_000, 20_000)
    assert row.acceptance == pytest.approx(d.acceptance) == pytest.approx(0.9)
    assert row.error == pytest.approx(tvd(normalize(d.logical), {"00": 1.0})) == pytest.approx(1 / 18)
    assert row.acceptance_ci[0] < 0.9 < row.acceptance_ci[1]
    assert row.error_ci[0] < 1 / 18 < row.error_ci[1]


def test_floor_matches_the_bias_quoted_in_claude_md():
    """Uniform 4-outcome ideal: about 0.011 at 4,000 shots and 0.005 at 20,000."""
    uniform = ideal_distribution(logical(FAMILY_BY_ID["00_h"]))
    assert shot_noise_floor(uniform, 4_000) == pytest.approx(0.011, abs=0.001)
    assert shot_noise_floor(uniform, 20_000) == pytest.approx(0.005, abs=0.0005)
    assert shot_noise_floor({"00": 1.0}, 20_000) == 0.0


def test_records_without_family_metadata_are_refused():
    with pytest.raises(ValueError, match="no family metadata"):
        analyze({"results": [{"name": "bare00", "num_qubits": 2, "counts": {"00": 10}}]})
