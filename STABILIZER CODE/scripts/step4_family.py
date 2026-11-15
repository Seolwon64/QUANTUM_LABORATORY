"""Step 4: the circuit family, checked exactly (Statevector probabilities, no sampling).

Run from inside STABILIZER CODE/:
    ../.venv/Scripts/python.exe -m scripts.step4_family
Nothing is sampled, so nothing is saved to data/. Exit code 1 if any circuit disagrees
with its ideal distribution.
"""

import sys

from stab422.circuits import encode_00_paper
from stab422.decode import swap_logical
from stab422.family import FAMILY, bare, encoded, logical
from stab422.metrics import exact_decoded, ideal_distribution, tvd

EXACT = 1e-12


def _fmt(dist: dict[str, float]) -> str:
    return "{" + ", ".join(f"{k}: {v:.3g}" for k, v in sorted(dist.items())) + "}"


def main() -> int:
    print("keys are Qiskit order 'l2l1' (logical qubit 1 rightmost)\n")
    print(f"{'member':<10}{'ideal':<42}{'encoded':<18}{'TVD':>9}{'accept':>8}  {'bare':<14}{'TVD':>9}  relabel")
    failures = 0
    for m in FAMILY:
        ideal = ideal_distribution(logical(m))
        b = bare(m)
        b_dist = ideal_distribution(b)
        if m.swap_outputs:
            b_dist = swap_logical(b_dist)
        b_tvd = tvd(b_dist, ideal)
        failures += b_tvd > EXACT
        encs = [encoded(m)] + ([encoded(m, encode_00_paper)] if m == FAMILY[0] else [])
        for qc in encs:
            decoded, acceptance = exact_decoded(qc)
            e_tvd = tvd(decoded, ideal)
            failures += e_tvd > EXACT or abs(acceptance - 1) > EXACT
            print(f"{m.id:<10}{_fmt(ideal):<42}{qc.name:<18}{e_tvd:>9.1e}{acceptance:>8.4f}  "
                  f"{b.name:<14}{b_tvd:>9.1e}  {'swap' if m.swap_outputs else '-'}")
    print(f"\n{failures} mismatch(es)." if failures else "\nEvery encoded and bare circuit matches its ideal exactly.")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
