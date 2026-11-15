"""Step 6: run the hardware plan on an IBM backend. DRY RUN unless --confirm is given.

Run from inside STABILIZER CODE/:
    ../.venv/Scripts/python.exe -m scripts.step6_hardware --backend ibm_marrakesh --exclude 55
        dry run: compile, print placement and gate counts, submit nothing
    ../.venv/Scripts/python.exe -m scripts.step6_hardware --backend ibm_marrakesh --exclude 55 --precheck
        readout check only (a few QPU seconds): every qubit read in |0> and |1>, 10,000 shots
        each; failing qubits excluded, measured readout errors used for placement; no plan run
    ../.venv/Scripts/python.exe -m scripts.step6_hardware --backend ibm_marrakesh --exclude 55 --readout-check data/<check>.json
        dry run placed with the result of an earlier readout check (no QPU time)
    ../.venv/Scripts/python.exe -m scripts.step6_hardware --backend fake_kingston --confirm
        full rehearsal on a local noisy simulator (no account, no QPU time)
    ../.venv/Scripts/python.exe -m scripts.step6_hardware --backend ibm_marrakesh --exclude 55 --confirm
        SPENDS QPU TIME. Only when the user has explicitly approved it. Runs a fresh readout
        check, places with it, then submits the plan plus the readout monitor in one job.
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
from stab422.readout_check import SHOTS as READOUT_SHOTS
from stab422.readout_check import (
    THRESHOLD,
    measurable_qubits,
    prepared_circuit,
    readout_from_counts,
    readout_from_record,
)
from stab422.run import NO_ERROR_SUPPRESSION, charged_seconds, save_raw, save_record, without_error_suppression

DEFAULT_SHOTS = 25_000  # roadmap, step 6 second run
# The SWAP-routed control: the only circuit allowed to gain two-qubit gates, and therefore
# the only encoded circuit allowed undetected single faults. Anything else is a problem.
EXPECTED_SWAPS = {"enc00_paper"}


def compile_and_check(backend, seed: int, exclude: frozenset[int] = frozenset(),
                      readout: dict[int, float] | None = None):
    """Compile the plan for `backend` and check it. Shared by steps 5 and 6.

    Returns (plan, compiled, undetected, problems): `undetected` maps each encoded circuit
    to its undetected single faults as compiled (step 4b harness); `problems` lists what
    must block a run. Excluded device qubits are never used; `readout` (measured errors)
    replaces the reported readout errors in placement.
    """
    plan = hardware_plan()
    compiled = [transpile_for(backend, qc, seed=seed, exclude=exclude, readout=readout) for qc in plan]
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


def used_qubits(compiled) -> list[int]:
    """Every device qubit the compiled plan touches."""
    return sorted({q for c in compiled for q in active_qubits(c.circuit)})


def readout_pair(num_device_qubits: int, qubits: list[int], role: str):
    """The |0> and |1> readout circuits on `qubits` (role "readout_check" or "readout_monitor")."""
    return [prepared_circuit(num_device_qubits, qubits, value, role) for value in (0, 1)]


def run_readout_check(backend, qubits: list[int], simulated: bool, data_dir: Path = DATA_DIR):
    """Read `qubits` prepared in |0> and in |1> (one job, no error suppression), save the raw
    counts, then return (per-qubit readout, record path)."""
    from qiskit_ibm_runtime import SamplerV2

    circuits = readout_pair(backend.num_qubits, qubits, "readout_check")
    job = without_error_suppression(SamplerV2(mode=backend)).run(circuits, shots=READOUT_SHOTS)
    print(f"readout check job {job.job_id()}: {len(qubits)} qubits, |0> and |1>, {READOUT_SHOTS} shots each")
    counts = [pub.data.c.get_counts() for pub in job.result()]
    meta = {"step": "6 readout check", "backend": backend.name, "simulated": simulated,
            "job_id": job.job_id(), "shots": READOUT_SHOTS, "threshold": THRESHOLD,
            "quantum_seconds": None if simulated else charged_seconds(job)}
    path = save_raw(f"step6_{backend.name}_readout_check", circuits, counts, meta, data_dir=data_dir)
    return readout_from_counts(counts[0], counts[1], qubits), Path(path)


def exclusions_and_readout(manual: frozenset[int], measured):
    """Qubits to exclude (given ones plus those failing the check) and the measured readout
    errors to place with; (manual, None) when there is no check."""
    if measured is None:
        return frozenset(manual), None
    failed = {q for q, r in measured.items() if r.fails()}
    return frozenset(manual) | failed, {q: r.error for q, r in measured.items()}


def print_readout_check(measured, path: Path, manual: frozenset[int], compiled) -> None:
    failed = sorted(q for q, r in measured.items() if r.fails())
    print(f"readout check ({path.name}): {len(measured)} qubits measured; excluded if the 95% CI lower "
          f"bound of P(1|0) or P(0|1) is above {THRESHOLD:.0%}")
    for q in failed:
        r = measured[q]
        print(f"  excluded q{q}: P(1|0) {r.p01:.4f} [{r.p01_ci[0]:.4f}, {r.p01_ci[1]:.4f}]  "
              f"P(0|1) {r.p10:.4f} [{r.p10_ci[0]:.4f}, {r.p10_ci[1]:.4f}]")
    print(f"  {len(failed)} failed; also excluded by hand: {sorted(manual) or 'none'}")
    print("  measured P(1|0) / P(0|1) of the qubits used: "
          + ", ".join(f"q{q} {measured[q].p01:.4f}/{measured[q].p10:.4f}" for q in used_qubits(compiled)))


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
    if rec.get("monitor_qubits"):
        circuits += readout_pair(rec["num_device_qubits"], rec["monitor_qubits"], "readout_monitor")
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
    p.add_argument("--shots", type=int, default=DEFAULT_SHOTS, help="per plan circuit")
    p.add_argument("--seed", type=int, default=PLAN_SEED)
    p.add_argument("--exclude", type=qubit_list, default=frozenset(), help="device qubits never to use, e.g. 55,60")
    p.add_argument("--precheck", action="store_true", help="run the readout check only (spends QPU time)")
    p.add_argument("--readout-check", type=Path, help="place with an earlier readout check record (dry run only)")
    p.add_argument("--confirm", action="store_true", help="readout check, then submit (spends QPU time on real backends)")
    p.add_argument("--fetch", type=Path, help="a step6 *_submitted_*.json file to collect results for")
    args = p.parse_args(argv)

    if args.fetch:
        return _fetch(args.fetch)
    if not args.backend:
        p.error("--backend is required")
    if args.readout_check and (args.confirm or args.precheck):
        p.error("--readout-check is for dry runs; --confirm and --precheck always run a fresh check")

    simulated = args.backend.startswith("fake_")
    backend = load_backend(args.backend)
    measured, check_path = None, None
    if args.readout_check:
        measured = readout_from_record(json.loads(args.readout_check.read_text(encoding="utf-8")), "readout_check")
        check_path = args.readout_check
    exclude, readout = exclusions_and_readout(args.exclude, measured)
    plan, compiled, undetected, problems = compile_and_check(backend, args.seed, exclude, readout)

    if (args.precheck or args.confirm) and not problems:  # no QPU time for a plan that would be refused
        # Locally, a check of all 156 qubits cannot be simulated with noise; check the placed ones.
        qubits = used_qubits(compiled) if simulated else measurable_qubits(backend)
        measured, check_path = run_readout_check(backend, qubits, simulated)
        exclude, readout = exclusions_and_readout(args.exclude, measured)
        plan, compiled, undetected, problems = compile_and_check(backend, args.seed, exclude, readout)

    monitor_qubits = used_qubits(compiled)
    monitors = readout_pair(backend.num_qubits, monitor_qubits, "readout_monitor")
    circuits = [c.circuit for c in compiled] + monitors
    # The monitor shares the plan's job, and SamplerV2 takes one shot count per job,
    # so it runs at the plan's shots (the roadmap's 10,000 is not possible in the same job).
    order = list(range(len(circuits)))
    random.Random(args.seed).shuffle(order)  # paper: randomise circuit order against drift

    print(f"backend: {backend.name}{'  (offline snapshot, local simulation)' if simulated else ''}")
    if measured is not None:
        print_readout_check(measured, check_path, args.exclude, compiled)
    print(f"excluded qubits: {sorted(exclude) or 'none'}")
    print_placement(compiled, undetected)
    print(f"readout monitor: {len(monitor_qubits)} qubits {monitor_qubits}, |0> and |1>, {args.shots} shots each")
    print(f"submission order: {[circuits[i].name for i in order]}")
    print(f"shots: {args.shots} x ({len(compiled)} plan + {len(monitors)} monitor circuits) = "
          f"{args.shots * len(circuits)} in total, one job")
    for msg in problems:
        print(f"WARNING {msg}")

    if not args.confirm:
        print("\nReadout check done. The plan was not submitted." if args.precheck and check_path
              else "\nDry run only. Nothing was submitted.")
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
        "shots": args.shots,  # plan and monitor circuits alike: SamplerV2 takes one shot count per job
        "seed": args.seed,
        "submission_order": order,
        "error_suppression": NO_ERROR_SUPPRESSION,
        "excluded_qubits": sorted(exclude),
        "readout_check": check_path.name,
        "num_device_qubits": backend.num_qubits,
        "monitor_qubits": monitor_qubits,
        "placement": placement_record(compiled, undetected),
        "calibration": {c.name: calibration_snapshot(backend, c) for c in compiled},
    }
    job = sampler.run([circuits[i] for i in order], shots=args.shots)
    meta["job_id"] = job.job_id()
    submitted = save_record(f"step6_{backend.name}_submitted", meta)
    print(f"submitted job {meta['job_id']}; record saved to {submitted}")
    print("waiting for results (safe to interrupt; collect later with --fetch)...")

    result = job.result()
    counts = _counts_in_plan_order(result, order)
    if not simulated:
        meta["quantum_seconds"] = charged_seconds(job)
    path = save_raw(f"step6_{backend.name}_result", plan + monitors, counts, meta)
    print(f"raw results saved to {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
