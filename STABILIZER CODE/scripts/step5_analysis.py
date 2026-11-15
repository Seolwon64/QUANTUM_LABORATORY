"""Steps 5 and 6: error rates with bootstrap 95% CIs from one saved raw record (data/ only).

Run from inside STABILIZER CODE/:
    ../.venv/Scripts/python.exe -m scripts.step5_analysis                   # newest data/step5_*_noisy_*.json
    ../.venv/Scripts/python.exe -m scripts.step5_analysis data/<file>.json  # any step 5 or step 6 result
Prints a markdown table; writes nothing. P_u (bare) and P_e (encoded) are total variation
distances to the ideal distribution; `floor` is what finite shots alone would give.
"""

import argparse
import json
import sys
from pathlib import Path

from stab422.analysis import N_BOOT, analyze
from stab422.paths import DATA_DIR
from stab422.readout_check import THRESHOLD, readout_from_record


def _fmt_ci(x: float, ci: tuple[float, float]) -> str:
    return f"{x:.4f} [{ci[0]:.4f}, {ci[1]:.4f}]"


def _fmt_dist(dist: dict[str, float]) -> str:
    return ", ".join(f"{k}: {v:.3g}" for k, v in sorted(dist.items()))


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("record", nargs="?", type=Path, help="raw record (default: newest step 5 file)")
    p.add_argument("--boot", type=int, default=N_BOOT, help="bootstrap resamples")
    args = p.parse_args(argv)

    path = args.record
    if path is None:
        candidates = sorted(DATA_DIR.glob("step5_*_noisy_*.json"))
        if not candidates:
            p.error("no data/step5_*_noisy_*.json yet; run scripts.step5_noisy first")
        path = candidates[-1]
    record = json.loads(path.read_text(encoding="utf-8"))
    rows = analyze(record, n_boot=args.boot)

    print(f"source: {path.name}")
    for key in ("backend", "noise_model", "calibration_date", "job_id", "shots", "saved_at_utc"):
        if record.get(key) is not None:
            print(f"{key}: {record[key]}")
    print(f"bootstrap: {args.boot} resamples, percentile 95% CI; keys are Qiskit order 'l2l1'\n")

    print("| member | ideal | circuit | metric | value [95% CI] | acceptance [95% CI] | accepted / shots | floor |")
    print("|---|---|---|---|---|---|---|---|")
    for r in rows:
        metric = "P_u" if r.role == "bare" else "P_e"
        acceptance = "-" if r.role == "bare" else _fmt_ci(r.acceptance, r.acceptance_ci)
        print(f"| {r.member} | {_fmt_dist(r.ideal)} | {r.circuit} | {metric} | {_fmt_ci(r.error, r.error_ci)} "
              f"| {acceptance} | {r.accepted} / {r.shots} | {r.floor:.4f} |")

    monitor = readout_from_record(record, "readout_monitor")
    if monitor is not None:
        print(f"\nReadout monitor (same job, analysed separately from the comparisons): {len(monitor)} qubits, "
              f"Wilson 95% CI; flagged if a CI lower bound is above {THRESHOLD:.0%}\n")
        print("| qubit | P(1|0) [95% CI] | P(0|1) [95% CI] | flagged |")
        print("|---|---|---|---|")
        for q, r in monitor.items():
            print(f"| {q} | {_fmt_ci(r.p01, r.p01_ci)} | {_fmt_ci(r.p10, r.p10_ci)} | {'yes' if r.fails() else '-'} |")
    return 0


if __name__ == "__main__":
    sys.exit(main())
