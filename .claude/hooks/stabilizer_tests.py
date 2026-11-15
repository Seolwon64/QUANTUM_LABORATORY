"""Stop hook for QUANTUM_LABORATORY: run the [[4,2,2]] project's tests before Claude finishes.

Runs only when `STABILIZER CODE/` has uncommitted changes (or git can't tell).
  exit 0  nothing to check, or the tests passed
  exit 2  tests failed or none were collected: stderr goes back to Claude, which keeps working
  exit 1  environment problem (pytest missing): shown to the user, does not block
Claude Code caps consecutive Stop-hook continuations, so an unfixable failure cannot loop forever.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
PROJECT = REPO / "STABILIZER CODE"
TEXT = {"text": True, "encoding": "utf-8", "errors": "replace", "capture_output": True}


def project_has_changes() -> bool:
    try:
        out = subprocess.run(["git", "status", "--porcelain", "--", "STABILIZER CODE"], cwd=REPO, timeout=30, **TEXT)
    except (OSError, subprocess.TimeoutExpired):
        return True
    return out.returncode != 0 or bool(out.stdout.strip())


def main() -> int:
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    try:
        json.load(sys.stdin)  # drain the hook input; nothing in it is needed
    except ValueError:
        pass

    if not (PROJECT / "pyproject.toml").is_file() or not project_has_changes():
        return 0
    try:
        import pytest  # noqa: F401
    except ImportError:
        print("stabilizer_tests: pytest is not installed in .venv; see step 0 of "
              "STABILIZER CODE/docs/roadmap.md", file=sys.stderr)
        return 1

    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    try:
        proc = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"],
                              cwd=PROJECT, env=env, timeout=280, **TEXT)
    except subprocess.TimeoutExpired:
        print("[[4,2,2]] tests did not finish within 280 s. Find the hanging test before finishing.", file=sys.stderr)
        return 2
    if proc.returncode == 0:
        return 0
    reason = "no tests were collected" if proc.returncode == 5 else f"pytest exit code {proc.returncode}"
    tail = (proc.stdout + proc.stderr)[-4000:]
    print(f"[[4,2,2]] tests failed ({reason}). Fix them before finishing; "
          f"never weaken or delete a test to make it pass.\n{tail}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
