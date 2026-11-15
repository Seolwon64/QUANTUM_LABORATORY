"""Step 3: unencoded reference |00> on a noise-free simulator."""

from conftest import SHOTS
from stab422.circuits import bare_00, with_measurement
from stab422.metrics import ideal_distribution, normalize, tvd
from stab422.run import sample_counts


def test_ideal_distribution_of_logical_00():
    assert ideal_distribution(bare_00()) == {"00": 1.0}


def test_bare_00_gives_only_00(ideal_sampler):
    counts = sample_counts([with_measurement(bare_00())], ideal_sampler, SHOTS)[0]
    assert counts == {"00": SHOTS}
    assert tvd(normalize(counts), ideal_distribution(bare_00())) == 0.0
