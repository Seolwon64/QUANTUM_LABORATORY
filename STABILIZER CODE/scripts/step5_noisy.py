"""Step 5: the hardware plan on a noisy simulator built from a backend's reported calibration.

Run from inside STABILIZER CODE/:
    ../.venv/Scripts/python.exe -m scripts.step5_noisy --dry-run      # placement and checks only
    ../.venv/Scripts/python.exe -m scripts.step5_noisy                # ibm_marrakesh calibration, no QPU time
    ../.venv/Scripts/python.exe -m scripts.step5_noisy --backend fake_kingston   # offline snapshot
Same path as step 6 (compile_and_check, qiskit-ibm-runtime SamplerV2, no error suppression),
except that the sampler runs locally on AerSimulator.from_backend(backend). The noise model has
no crosstalk and no leakage. Raw counts go to data/step5_<backend>_noisy_<timestamp>.json before
anything is computed; scripts.step5_analysis computes the error rates from that file.
"""

import argparse
import sys

from scripts.step6_hardware import compile_and_check, placement_record, print_placement, qubit_list
from stab422.hardware import PLAN_SEED, calibration_snapshot, load_backend
from stab422.run import NO_ERROR_SUPPRESSION, noisy_sampler, sample_counts, save_raw

MIN_SHOTS = 20_000  # CLAUDE.md, statistics


def _calibration_date(backend) -> str | None:
    try:
        date = backend.properties().last_update_date
    except Exception:  # not every backend reports properties; the date is provenance only
        return None
    return None if date is None else str(date)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--backend", default="ibm_marrakesh", help="calibration source; fake_* needs no account")
    p.add_argument("--shots", type=int, default=MIN_SHOTS, help=f"per circuit, at least {MIN_SHOTS}")
    p.add_argument("--seed", type=int, default=PLAN_SEED, help="transpiler seed (same as step 6)")
    p.add_argument("--sim-seed", type=int, default=PLAN_SEED, help="simulator seed")
    p.add_argument("--exclude", type=qubit_list, default=frozenset(), help="device qubits never to use, e.g. 55")
    p.add_argument("--dry-run", action="store_true", help="compile, check and print the placement only")
    args = p.parse_args(argv)
    if args.shots < MIN_SHOTS:
        p.error(f"--shots must be at least {MIN_SHOTS} per circuit")

    backend = load_backend(args.backend)
    calibration_date = _calibration_date(backend)
    plan, compiled, undetected, problems = compile_and_check(backend, args.seed, args.exclude)
    print(f"backend: {backend.name}  (noise model from its reported calibration, {calibration_date})")
    print(f"excluded qubits: {sorted(args.exclude) or 'none'}")
    print_placement(compiled, undetected)
    print(f"shots: {args.shots} per circuit, {args.shots * len(compiled)} in total, one job (local)")
    for msg in problems:
        print(f"WARNING {msg}")
    if args.dry_run:
        print("\nDry run only. Nothing was simulated.")
        return 0
    if problems:
        print("Refusing to simulate while the warnings above stand.", file=sys.stderr)
        return 1

    print("simulating (several minutes for the full plan)...")
    counts = sample_counts([c.circuit for c in compiled], noisy_sampler(backend, args.sim_seed), args.shots)
    meta = {
        "step": "5",
        "backend": backend.name,
        "noise_model": f"AerSimulator.from_backend({backend.name}), qiskit-ibm-runtime SamplerV2 local mode",
        "calibration_date": calibration_date,
        "simulated": True,
        "shots": args.shots,
        "seed": args.seed,
        "simulator_seed": args.sim_seed,
        "error_suppression": NO_ERROR_SUPPRESSION,
        "excluded_qubits": sorted(args.exclude),
        "placement": placement_record(compiled, undetected),
        "calibration": {c.name: calibration_snapshot(backend, c) for c in compiled},
    }
    path = save_raw(f"step5_{backend.name}_noisy", plan, counts, meta)
    print(f"raw counts saved to {path}")
    print("next: ../.venv/Scripts/python.exe -m scripts.step5_analysis")
    return 0


if __name__ == "__main__":
    sys.exit(main())
