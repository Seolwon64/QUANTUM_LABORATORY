import pytest
from qiskit_aer.primitives import SamplerV2

SHOTS = 4000


@pytest.fixture(scope="session")
def ideal_sampler():
    """Noise-free Aer sampler with a fixed seed so failures are reproducible."""
    return SamplerV2(seed=20261115)
