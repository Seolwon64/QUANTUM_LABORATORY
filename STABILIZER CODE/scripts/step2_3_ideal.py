"""Steps 2-3: encoded and unencoded logical |00> on the noise-free Aer sampler.

Run from inside STABILIZER CODE/:
    ../.venv/Scripts/python.exe -m scripts.step2_3_ideal
Raw counts go to data/step2_3_ideal_aer_<timestamp>.json before anything is printed.
"""

from qiskit_aer.primitives import SamplerV2

from stab422.circuits import bare_00, encode_00_fork, encode_00_paper, with_measurement
from stab422.decode import decode_counts
from stab422.metrics import ideal_distribution, normalize, tvd
from stab422.run import sample_counts, save_raw

SHOTS = 4000
SEED = 20261115


def main() -> None:
    circuits = [with_measurement(f()) for f in (encode_00_paper, encode_00_fork, bare_00)]
    counts = sample_counts(circuits, SamplerV2(seed=SEED), SHOTS)
    path = save_raw(
        "step2_3_ideal_aer",
        circuits,
        counts,
        {"step": "2-3", "sampler": "qiskit_aer.primitives.SamplerV2 (noise-free)", "shots": SHOTS, "seed": SEED},
    )

    ideal = ideal_distribution(bare_00())
    print(f"ideal logical distribution: {ideal}\n")
    for qc, c in zip(circuits, counts):
        print(f"[{qc.name}] raw counts: {dict(sorted(c.items()))}")
        if qc.num_qubits == 5:
            anc_ones = sum(n for s, n in c.items() if s[0] == "1")
            d = decode_counts(c)
            print(f"  ancilla=1 shots: {anc_ones}   acceptance: {d.acceptance:.4f}")
            print(f"  decoded: {d.logical}   P_e = {tvd(normalize(d.logical), ideal):.4f}")
        else:
            print(f"  P_u = {tvd(normalize(c), ideal):.4f}")
        print()
    print(f"raw data saved to {path}")


if __name__ == "__main__":
    main()
