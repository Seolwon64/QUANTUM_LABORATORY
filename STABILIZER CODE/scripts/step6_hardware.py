"""Step 6: run the hardware plan on an IBM backend. DRY RUN unless --confirm is given.

Run from inside STABILIZER CODE/:
    ../.venv/Scripts/python.exe -m scripts.step6_hardware --backend ibm_kingston
        dry run: compile, print placement and gate counts, submit nothing
    ../.venv/Scripts/python.exe -m scripts.step6_hardware --backend fake_kingston --confirm
        full rehearsal on a local noisy simulator (no account, no QPU time)
    ../.venv/Scripts/python.exe -m scripts.step6_hardware --backend ibm_kingston --confirm
        SPENDS QPU TIME. Only when the user has explicitly approved it.
    ../.venv/Scripts/python.exe -m scripts.step6_hardware --fetch data/step6_<...>_submitted_<...>.json
        collect results of an earlier submission (e.g. after the laptop slept)
"""

import argparse
import json
import random
import sys
from pathlib import Path

from stab422.faults import check_compiled
from stab422.hardware import PLAN_SEED, calibration_snapshot, hardware_plan, load_backend, transpile_for
from stab422.run import NO_ERROR_SUPPRESSION, save_raw, save_record, without_error_suppression

DEFAULT_SHOTS = 20_000
# The SWAP-routed control: the only circuit allowed to gain two-qubit gates, and therefore
# the only encoded circuit allowed undetected single faults. Anything else is a problem.
EXPECTED_SWAPS = {"enc00_paper"}


def compile_and_check(backend, seed: int):
    """Compile the plan for `backend` and check it. Shared by steps 5 and 6.

    Returns (plan, compiled, undetected, problems): `undetected` maps each encoded circuit
    to its undetected single faults as compiled (step 4b harness); `problems` lists what
    must block a run.
    """
    plan = hardware_plan()
    compiled = [transpile_for(backend, qc, seed=seed) for qc in plan]
    undetected = {c.name: sum(r.undetected for r in check_compiled(c))
                  for c in compiled if c.circuit.metadata.get("role") == "encoded"}
    problems = []
    for c in compiled:
        if c.swaps_added and c.name not in EXPECTED_SWAPS:
            problems.append(f"{c.name}: compiled with extra two-qubit gates (SWAPs) - fault tolerance not guaranteed")
        if undetected.get(c.name) and c.name not in EXPECTED_SWAPS:
            problems.append(f"{c.name}: {undetected[c.name]} undetected single faults as compiled (step 4b harness)")
    return plan, compiled, undetected, problems


def print_placement(compiled, undetected: dict[str, int]) -> None:
    print(f"{'circuit':<18}{'physical qubits':<28}{'opt':>4}{'2q design':>11}{'2q compiled':>13}{'undetected':>12}")
    for c in compiled:
        print(f"{c.name:<18}{str(c.physical):<28}{c.optimization_level:>4}{c.design_2q:>11}{c.compiled_2q:>13}"
              f"{undetected.get(c.name, '-'):>12}")


def placement_record(compiled, undetected: dict[str, int]) -> dict:
    return {c.name: {"physical": c.physical, "optimization_level": c.optimization_level,
                     "design_2q": c.design_2q, "compiled_2q": c.compiled_2q,
                     "undetected_faults": undetected.get(c.name)}
            for c in compiled}


def _counts_in_plan_order(result, order: list[int]) -> list[dict[str, int]]:
    by_plan = [None] * len(order)
    for pub_result, plan_index in zip(result, order):
        by_plan[plan_index] = pub_result.data.c.get_counts()
    return by_plan


def _fetch(submitted_path: Path) -> int:
    from qiskit_ibm_runtime import QiskitRuntimeService

    rec = json.loads(submitted_path.read_text(encoding="utf-8"))
    job = QiskitRuntimeService().job(rec["job_id"])
    print(f"job {rec['job_id']} status: {job.status()}")
    result = job.result()  # blocks until done
    circuits = hardware_plan()
    counts = _counts_in_plan_order(result, rec["submission_order"])
    meta = {k: v for k, v in rec.items() if k not in ("saved_at_utc", "versions")}  # save_record adds fresh ones
    meta["quantum_seconds"] = job.usage()  # QPU seconds charged (metrics: usage.qpu_charge_time_seconds)
    path = save_raw(f"step6_{rec['backend']}_result", circuits, counts, meta)
    print(f"raw results saved to {path}")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--backend", help="e.g. ibm_kingston, or fake_kingston for an offline rehearsal")
    p.add_argument("--shots", type=int, default=DEFAULT_SHOTS)
    p.add_argument("--seed", type=int, default=PLAN_SEED)
    p.add_argument("--confirm", action="store_true", help="actually submit (spends QPU time on real backends)")
    p.add_argument("--fetch", type=Path, help="a step6 *_submitted_*.json file to collect results for")
    args = p.parse_args(argv)

    if args.fetch:
        return _fetch(args.fetch)
    if not args.backend:
        p.error("--backend is required")

    simulated = args.backend.startswith("fake_")
    backend = load_backend(args.backend)
    plan, compiled, undetected, problems = compile_and_check(backend, args.seed)
    order = list(range(len(compiled)))
    random.Random(args.seed).shuffle(order)  # paper: randomise circuit order against drift

    print(f"backend: {backend.name}{'  (offline snapshot, local simulation)' if simulated else ''}")
    print_placement(compiled, undetected)
    print(f"submission order: {[compiled[i].name for i in order]}")
    print(f"shots: {args.shots} per circuit, {args.shots * len(compiled)} in total, one job")
    for msg in problems:
        print(f"WARNING {msg}")

    if not args.confirm:
        print("\nDry run only. Nothing was submitted.")
        return 0
    if problems:
        print("Refusing to submit while the warnings above stand.", file=sys.stderr)
        return 1

    from qiskit_ibm_runtime import SamplerV2

    sampler = without_error_suppression(SamplerV2(mode=backend))
    meta = {
        "step": "6",
        "backend": backend.name,
        "simulated": simulated,
        "shots": args.shots,
        "seed": args.seed,
        "submission_order": order,
        "error_suppression": NO_ERROR_SUPPRESSION,
        "placement": placement_record(compiled, undetected),
        "calibration": {c.name: calibration_snapshot(backend, c) for c in compiled},
    }
    job = sampler.run([compiled[i].circuit for i in order], shots=args.shots)
    meta["job_id"] = job.job_id()
    submitted = save_record(f"step6_{backend.name}_submitted", meta)
    print(f"submitted job {meta['job_id']}; record saved to {submitted}")
    print("waiting for results (safe to interrupt; collect later with --fetch)...")

    result = job.result()
    counts = _counts_in_plan_order(result, order)
    if not simulated:
        meta["quantum_seconds"] = job.usage()  # QPU seconds charged (metrics: usage.qpu_charge_time_seconds)
    path = save_raw(f"step6_{backend.name}_result", plan, counts, meta)
    print(f"raw results saved to {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
