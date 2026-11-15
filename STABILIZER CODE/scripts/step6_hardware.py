"""Step 6: run the hardware plan on an IBM backend. DRY RUN unless --confirm is given.

Run from inside STABILIZER CODE/:
    ../.venv/Scripts/python.exe -m scripts.step6_hardware --backend ibm_marrakesh --exclude 55
        dry run: compile, print placement and gate counts, submit nothing
    ../.venv/Scripts/python.exe -m scripts.step6_hardware --backend ibm_marrakesh --exclude 55 --precheck
        readout pre-check only (a few QPU seconds): prepare every placed qubit in |1>, read it,
        exclude qubits above 2% 1->0 error, place again; the main run is not submitted
    ../.venv/Scripts/python.exe -m scripts.step6_hardware --backend fake_kingston --confirm
        full rehearsal on a local noisy simulator (no account, no QPU time)
    ../.venv/Scripts/python.exe -m scripts.step6_hardware --backend ibm_marrakesh --exclude 55 --confirm
        SPENDS QPU TIME. Only when the user has explicitly approved it. Runs the readout
        pre-check first, then submits the plan on the qubits that passed.
    ../.venv/Scripts/python.exe -m scripts.step6_hardware --fetch data/step6_<...>_submitted_<...>.json
        collect results of an earlier submission (e.g. after the laptop slept)
"""

import argparse
import json
import random
import sys
from pathlib import Path

from stab422.faults import check_compiled
from stab422.hardware import (
    PLAN_SEED,
    active_qubits,
    calibration_snapshot,
    hardware_plan,
    load_backend,
    transpile_for,
)
from stab422.paths import DATA_DIR
from stab422.readout_check import SHOTS as CHECK_SHOTS
from stab422.readout_check import THRESHOLD, check_circuit, one_to_zero_rates, select_qubits
from stab422.run import NO_ERROR_SUPPRESSION, charged_seconds, save_raw, save_record, without_error_suppression

DEFAULT_SHOTS = 20_000
# The SWAP-routed control: the only circuit allowed to gain two-qubit gates, and therefore
# the only encoded circuit allowed undetected single faults. Anything else is a problem.
EXPECTED_SWAPS = {"enc00_paper"}


def compile_and_check(backend, seed: int, exclude: frozenset[int] = frozenset()):
    """Compile the plan for `backend` and check it. Shared by steps 5 and 6.

    Returns (plan, compiled, undetected, problems): `undetected` maps each encoded circuit
    to its undetected single faults as compiled (step 4b harness); `problems` lists what
    must block a run. Excluded device qubits are never used.
    """
    plan = hardware_plan()
    compiled = [transpile_for(backend, qc, seed=seed, exclude=exclude) for qc in plan]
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


def placed_qubits(backend, seed: int, exclude: frozenset[int]) -> set[int]:
    """Every device qubit the compiled plan touches, with these exclusions."""
    return {q for qc in hardware_plan() for q in active_qubits(transpile_for(backend, qc, seed, exclude).circuit)}


def run_readout_check(backend, qubits: list[int], simulated: bool, data_dir: Path = DATA_DIR):
    """Prepare `qubits` in |1>, read them (one job, no error suppression), save the raw counts,
    then return (1->0 error per qubit, record path)."""
    from qiskit_ibm_runtime import SamplerV2

    qc = check_circuit(backend.num_qubits, qubits)
    job = without_error_suppression(SamplerV2(mode=backend)).run([qc], shots=CHECK_SHOTS)
    print(f"  readout check job {job.job_id()}: {len(qubits)} qubits x {CHECK_SHOTS} shots")
    counts = job.result()[0].data.c.get_counts()
    meta = {"step": "6 readout pre-check", "backend": backend.name, "simulated": simulated,
            "job_id": job.job_id(), "shots": CHECK_SHOTS, "qubits": qubits, "threshold": THRESHOLD,
            "quantum_seconds": None if simulated else charged_seconds(job)}
    path = save_raw(f"step6_{backend.name}_readout_check", [qc], [counts], meta, data_dir=data_dir)
    return one_to_zero_rates(counts, qubits), str(path)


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
    meta["quantum_seconds"] = charged_seconds(job)
    path = save_raw(f"step6_{rec['backend']}_result", circuits, counts, meta)
    print(f"raw results saved to {path}")
    return 0


def qubit_list(text: str) -> frozenset[int]:
    """'55,60' -> frozenset({55, 60}) (argparse type for --exclude)."""
    return frozenset(int(q) for q in text.split(",") if q.strip())


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--backend", help="e.g. ibm_marrakesh, or fake_kingston for an offline rehearsal")
    p.add_argument("--shots", type=int, default=DEFAULT_SHOTS)
    p.add_argument("--seed", type=int, default=PLAN_SEED)
    p.add_argument("--exclude", type=qubit_list, default=frozenset(), help="device qubits never to use, e.g. 55,60")
    p.add_argument("--precheck", action="store_true", help="run the readout pre-check only (spends QPU time)")
    p.add_argument("--confirm", action="store_true", help="pre-check, then submit (spends QPU time on real backends)")
    p.add_argument("--fetch", type=Path, help="a step6 *_submitted_*.json file to collect results for")
    args = p.parse_args(argv)

    if args.fetch:
        return _fetch(args.fetch)
    if not args.backend:
        p.error("--backend is required")

    simulated = args.backend.startswith("fake_")
    backend = load_backend(args.backend)
    exclude = args.exclude
    plan, compiled, undetected, problems = compile_and_check(backend, args.seed, exclude)

    rounds = []
    if (args.precheck or args.confirm) and not problems:  # no QPU time for a plan that would be refused
        print(f"readout pre-check: prepare placed qubits in |1>, exclude any above {THRESHOLD:.0%} 1->0 error")
        try:
            exclude, rounds = select_qubits(
                place=lambda ex: placed_qubits(backend, args.seed, ex),
                measure=lambda qubits: run_readout_check(backend, qubits, simulated),
                exclude=exclude,
            )
        except RuntimeError as err:
            print(f"Refusing to continue: {err}", file=sys.stderr)
            return 1
        for i, r in enumerate(rounds, 1):
            worst = max(r.rates, key=r.rates.get)
            print(f"  round {i}: {len(r.qubits)} qubits, worst q{worst} {r.rates[worst]:.4f}, "
                  f"excluded {r.bad or 'none'} ({Path(r.record).name})")
        plan, compiled, undetected, problems = compile_and_check(backend, args.seed, exclude)

    order = list(range(len(compiled)))
    random.Random(args.seed).shuffle(order)  # paper: randomise circuit order against drift

    print(f"backend: {backend.name}{'  (offline snapshot, local simulation)' if simulated else ''}")
    print(f"excluded qubits: {sorted(exclude) or 'none'}")
    print_placement(compiled, undetected)
    print(f"submission order: {[compiled[i].name for i in order]}")
    print(f"shots: {args.shots} per circuit, {args.shots * len(compiled)} in total, one job")
    for msg in problems:
        print(f"WARNING {msg}")

    if not args.confirm:
        print("\nPre-check done. The plan was not submitted." if rounds else "\nDry run only. Nothing was submitted.")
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
        "excluded_qubits": sorted(exclude),
        "readout_checks": [{"qubits": r.qubits, "excluded": r.bad, "record": Path(r.record).name} for r in rounds],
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
        meta["quantum_seconds"] = charged_seconds(job)
    path = save_raw(f"step6_{backend.name}_result", plan, counts, meta)
    print(f"raw results saved to {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
