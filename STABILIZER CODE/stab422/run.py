"""Run circuits through any SamplerV2-compatible primitive and keep raw data.

The same `sample_counts` call works for the ideal Aer sampler (steps 2-4),
qiskit-ibm-runtime local testing mode with a noisy AerSimulator (step 5),
and real hardware (step 6). Only the sampler object changes.

Raw data is write-once: every save creates a new timestamped file and refuses
to overwrite an existing one.
"""

import json
import time
from datetime import datetime, timezone
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from qiskit import QuantumCircuit

from stab422.paths import DATA_DIR


NO_ERROR_SUPPRESSION = {"dynamical_decoupling": False, "twirling_gates": False, "twirling_measure": False}


def sample_counts(circuits: list[QuantumCircuit], sampler, shots: int) -> list[dict[str, int]]:
    """One job, one PUB per circuit. Reads the classical register named 'c'."""
    result = sampler.run(circuits, shots=shots).result()
    return [pub.data.c.get_counts() for pub in result]


def charged_seconds(job, timeout: float = 600, interval: float = 10) -> int | None:
    """QPU seconds charged for a finished IBM job.

    IBM finalises the charge some time after the results arrive, and `job.usage()` reads 0
    until then (the first ibm_marrakesh full run recorded 0 instead of 378). Poll until it
    is non-zero; None if it is still 0 after `timeout` seconds.
    """
    deadline = time.monotonic() + timeout
    while True:
        seconds = job.usage()
        if seconds:
            return seconds
        if time.monotonic() >= deadline:
            return None
        time.sleep(interval)


def without_error_suppression(sampler):
    """Raw comparison: no dynamical decoupling or twirling on either side (NO_ERROR_SUPPRESSION)."""
    sampler.options.dynamical_decoupling.enable = False
    sampler.options.twirling.enable_gates = False
    sampler.options.twirling.enable_measure = False
    return sampler


def noisy_sampler(backend, seed: int):
    """Step 5: qiskit-ibm-runtime SamplerV2 in local testing mode on
    `AerSimulator.from_backend(backend)`, the step 6 code path with a noise model built
    from the backend's reported calibration (no crosstalk, no leakage)."""
    from qiskit_aer import AerSimulator
    from qiskit_ibm_runtime import SamplerV2

    sampler = without_error_suppression(SamplerV2(mode=AerSimulator.from_backend(backend)))
    sampler.options.simulator.seed_simulator = seed
    return sampler


def _versions() -> dict[str, str]:
    out = {}
    for pkg in ("qiskit", "qiskit-aer", "qiskit-ibm-runtime"):
        try:
            out[pkg] = version(pkg)
        except PackageNotFoundError:
            out[pkg] = "not installed"
    return out


def _new_path(stem: str, data_dir: Path) -> Path:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    path = data_dir / f"{stem}_{stamp}.json"
    n = 2
    while path.exists():
        path = data_dir / f"{stem}_{stamp}_{n}.json"
        n += 1
    return path


def save_record(stem: str, record: dict, data_dir: Path = DATA_DIR) -> Path:
    """Write a new JSON file `<stem>_<UTC timestamp>.json`. Never overwrites."""
    data_dir = Path(data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)
    path = _new_path(stem, data_dir)
    full = {
        "saved_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "versions": _versions(),
        **record,
    }
    with path.open("x", encoding="utf-8") as f:  # "x": fail instead of overwriting
        json.dump(full, f, indent=2)
    return path


def save_raw(stem: str, circuits: list[QuantumCircuit], counts: list[dict[str, int]], meta: dict,
             data_dir: Path = DATA_DIR) -> Path:
    """Save raw counts plus provenance before any analysis happens.

    Each circuit's metadata (member, role, swap_outputs from `stab422.family`) is kept, so
    analysis can pair encoded with bare runs and relabel bare outputs from the file alone.
    """
    results = [
        {"name": qc.name, "num_qubits": qc.num_qubits, "metadata": dict(qc.metadata or {}), "counts": c}
        for qc, c in zip(circuits, counts)
    ]
    return save_record(stem, {**meta, "results": results}, data_dir)
