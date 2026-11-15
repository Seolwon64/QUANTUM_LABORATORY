"""Step 4b: fault-injection test of every encoded circuit (exact Statevector, no sampling).

Run from inside STABILIZER CODE/:
    ../.venv/Scripts/python.exe -m scripts.step4b_faults
    ../.venv/Scripts/python.exe -m scripts.step4b_faults --backend fake_kingston --seed 20261115
Checks, under the fault model in stab422/faults.py:
  * the negative control has exactly 8 undetected faults (the harness can see failures);
  * every encoded circuit of the family, plus enc00_paper, passes as designed;
  * every encoded circuit compiled for the backend passes, except the SWAP-routed
    enc00_paper, whose result is recorded.
The summary is saved to data/step4b_faults_<timestamp>.json. Exit code 1 if a check fails.
"""

import argparse
import sys
from dataclasses import asdict

from scripts.step6_hardware import EXPECTED_SWAPS
from stab422.circuits import encode_00_paper
from stab422.family import FAMILY, encoded
from stab422.faults import FAULT_MODEL, FaultResult, check_compiled, ideal_of, inject_all, negative_control
from stab422.hardware import PLAN_SEED, hardware_plan, load_backend, transpile_for
from stab422.run import save_record

CONTROL_UNDETECTED = 8  # roadmap step 4b, derived independently of this harness


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--backend", default="fake_kingston", help="compile target (fake_* needs no account)")
    p.add_argument("--seed", type=int, default=PLAN_SEED, help="transpiler seed (step 6 default)")
    args = p.parse_args(argv)

    # (circuit, version, fault results, expectation) with expectation "control", "pass" or "record"
    rows: list[tuple[str, str, list[FaultResult], str]] = []
    control = negative_control()
    rows.append((control.name, "design", inject_all(control, ideal_of(control)), "control"))
    for qc in [encoded(m) for m in FAMILY] + [encoded(FAMILY[0], encode_00_paper)]:
        rows.append((qc.name, "design", inject_all(qc, ideal_of(qc)), "pass"))
    backend = load_backend(args.backend)
    for qc in hardware_plan():
        if qc.metadata["role"] == "encoded":
            c = transpile_for(backend, qc, seed=args.seed)
            rows.append((c.name, backend.name, check_compiled(c), "record" if c.name in EXPECTED_SWAPS else "pass"))

    path = save_record("step4b_faults", {
        "step": "4b",
        "fault_model": FAULT_MODEL,
        "backend": backend.name,
        "seed": args.seed,
        "control_expected_undetected": CONTROL_UNDETECTED,
        "results": [
            {"circuit": name, "version": version, "faults": len(results),
             "undetected_faults": [asdict(r) for r in results if r.undetected]}
            for name, version, results, _ in rows
        ],
    })

    print(f"fault model: {FAULT_MODEL}\n")
    print(f"{'circuit':<18}{'version':<15}{'faults':>7}{'undetected':>12}  check")
    failures = 0
    for name, version, results, expect in rows:
        bad = [r for r in results if r.undetected]
        if expect == "control":
            ok = len(bad) == CONTROL_UNDETECTED
            check = f"negative control, expected {CONTROL_UNDETECTED}: {'ok' if ok else 'MISMATCH'}"
        elif expect == "pass":
            ok = not bad
            check = "pass" if ok else "FAIL"
        else:
            ok = True
            check = "recorded (SWAP-routed control)"
        failures += not ok
        print(f"{name:<18}{version:<15}{len(results):>7}{len(bad):>12}  {check}")
        for r in bad:
            print(f"    {r}  (acceptance {r.acceptance:.3f}, TVD {r.tvd:.3f})")

    print(f"\nsummary saved to {path}")
    print(f"{failures} check(s) failed." if failures else "All checks passed.")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
