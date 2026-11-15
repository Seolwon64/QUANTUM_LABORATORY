"""Steps 5-7: error rates with bootstrap confidence intervals, from a saved record only.

For each circuit of a raw record (`stab422.run.save_raw` format):
  bare     P_u = TVD(ideal, outcome distribution); outputs relabeled when `swap_outputs`
  encoded  P_e = TVD(ideal, decoded distribution of the accepted shots), plus acceptance
The ideal distribution comes from the circuit's family member (`metadata["member"]`).

Bootstrap: the raw shots are resampled (multinomial, same total) and decoded again; the
95% interval is the 2.5-97.5 percentile range. Acceptance varies between resamples, so
the P_e interval includes that uncertainty too.

`floor` is the mean TVD of the same number of shots drawn from the ideal distribution
itself: how far above zero the metric sits from finite shots alone (CLAUDE.md: about
0.011 at 4,000 shots and 0.005 at 20,000 for a uniform 4-outcome distribution).
"""

from dataclasses import dataclass

import numpy as np

from stab422.decode import decode, logical_key, swap_logical
from stab422.family import FAMILY_BY_ID, logical
from stab422.metrics import ideal_distribution

LOGICAL_KEYS = ("00", "01", "10", "11")  # Qiskit order "l2l1"
READOUT_ROLES = ("readout_check", "readout_monitor")  # analysed by stab422.readout_check instead
N_BOOT = 10_000
SEED = 20261115


@dataclass(frozen=True)
class Row:
    member: str
    circuit: str
    role: str  # "bare" (error is P_u) or "encoded" (error is P_e)
    ideal: dict[str, float]
    shots: int
    accepted: int
    error: float
    error_ci: tuple[float, float]
    acceptance: float
    acceptance_ci: tuple[float, float]
    floor: float


def _ideal_vector(ideal: dict[str, float]) -> np.ndarray:
    return np.array([ideal.get(k, 0.0) for k in LOGICAL_KEYS])


def _raw_to_logical(counts: dict[str, int], role: str, swap_outputs: bool) -> tuple[np.ndarray, np.ndarray]:
    """(raw count vector, matrix): row i of the matrix is the one-hot logical outcome of raw
    key i, or all zeros if that key is rejected."""
    if role == "bare" and swap_outputs:
        counts = swap_logical(counts)
    keys = sorted(counts)
    matrix = np.zeros((len(keys), len(LOGICAL_KEYS)))
    for i, key in enumerate(keys):
        if role == "bare":
            matrix[i, LOGICAL_KEYS.index(key)] = 1
        else:
            result = decode(key)
            if result is not None:
                matrix[i, LOGICAL_KEYS.index(logical_key(*result))] = 1
    return np.array([counts[k] for k in keys], dtype=float), matrix


def _tvd_and_accepted(raw: np.ndarray, matrix: np.ndarray, ideal: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """TVD to the ideal and accepted shots, for one count vector or a stack of them."""
    logical_counts = raw @ matrix
    accepted = logical_counts.sum(axis=-1)
    with np.errstate(invalid="ignore", divide="ignore"):
        dist = logical_counts / accepted[..., None]
    return 0.5 * np.abs(dist - ideal).sum(axis=-1), accepted


def shot_noise_floor(ideal: dict[str, float], shots: int, n_boot: int = N_BOOT, seed: int = SEED) -> float:
    """Mean TVD between the ideal distribution and `shots` samples drawn from it."""
    p = _ideal_vector(ideal)
    if shots == 0:
        return float("nan")
    samples = np.random.default_rng(seed).multinomial(shots, p, size=n_boot) / shots
    return float(np.mean(0.5 * np.abs(samples - p).sum(axis=-1)))


def analyze(record: dict, n_boot: int = N_BOOT, seed: int = SEED) -> list[Row]:
    """One row per comparison circuit of the record, in record order. Readout check and
    monitor circuits are not comparisons and are skipped (see `readout_from_record`)."""
    rng = np.random.default_rng(seed)
    rows = []
    for res in record["results"]:
        meta = res.get("metadata") or {}
        if meta.get("role") in READOUT_ROLES:
            continue
        if "member" not in meta:
            raise ValueError(f"{res['name']}: no family metadata (saved before step 4?)")
        ideal = ideal_distribution(logical(FAMILY_BY_ID[meta["member"]]))
        ideal_vec = _ideal_vector(ideal)
        raw, matrix = _raw_to_logical(res["counts"], meta["role"], meta.get("swap_outputs", False))
        shots = int(raw.sum())

        error, accepted = _tvd_and_accepted(raw, matrix, ideal_vec)
        resampled = rng.multinomial(shots, raw / shots, size=n_boot).astype(float)
        boot_error, boot_accepted = _tvd_and_accepted(resampled, matrix, ideal_vec)

        rows.append(Row(
            member=meta["member"],
            circuit=res["name"],
            role=meta["role"],
            ideal=ideal,
            shots=shots,
            accepted=int(accepted),
            error=float(error),
            error_ci=tuple(float(x) for x in np.nanpercentile(boot_error, [2.5, 97.5])),
            acceptance=float(accepted / shots),
            acceptance_ci=tuple(float(x) for x in np.percentile(boot_accepted / shots, [2.5, 97.5])),
            floor=shot_noise_floor(ideal, int(accepted), n_boot, seed),
        ))
    return rows
