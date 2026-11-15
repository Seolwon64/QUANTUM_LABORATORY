# [[4,2,2]] error detection — project rules

Reproduce Gottesman, arXiv:1610.03507 (PDF in `docs/`): for each circuit, compare the
unencoded error P_u with the encoded, post-selected error P_e on the same IBM hardware.
The plan and each step's "done when" list are in `docs/roadmap.md`. Read it before starting a step.

## Commands (Windows + Git Bash, run from this folder)
- If the session is at the repo root: `cd "STABILIZER CODE"` first.
- Python is `../.venv/Scripts/python.exe`. Never call bare `python` or `pip`.
- Tests: `../.venv/Scripts/python.exe -m pytest -q`
- Steps: `../.venv/Scripts/python.exe -m scripts.<name>` (e.g. `scripts.step2_3_ideal`)
- Install dependencies (asks first): `../.venv/Scripts/python.exe -m pip install -r requirements.txt`

## Conventions (change only with the user)
- Qubit index 0..3 = paper qubits 1..4; index 4 = ancilla A.
- Raw bitstrings are Qiskit order (rightmost = qubit 0). Only `stab422/decode.py` converts to paper order.
- `decode()` returns `(l1, l2)` in paper order; `logical_key()` gives the Qiskit-order key `"l2l1"`.
- Circuit builders return circuits WITHOUT measurement; `with_measurement()` adds one register `c`
  holding every bit, so each shot keeps its data and ancilla bits together.
- Layout of new work: library code in `stab422/`, entry point `scripts/stepN_*.py`, tests `tests/test_stepN_*.py`.

## Invariants
- `encode_00_paper` keeps the gate order of Fig. 2; `encode_00_fork` keeps its order.
  Any new or changed encoder must pass the fault-injection test (roadmap step 4b) before steps 5–6 use it.
- H on all four qubits = logical H⊗H followed by a logical SWAP. Ideal distributions and unencoded
  references must include the SWAP (relabel outputs; no extra gates on the bare circuit).
- Unencoded references run on the best qubits (`stab422.hardware.transpile_for` does this).
  When compiled for hardware, only `enc00_paper` (the SWAP control) may gain two-qubit gates.

## Data
- Raw results are write-once: scripts save to `data/` through `stab422.run.save_raw` / `save_record`,
  which always create a new timestamped file. Never edit, rename or delete anything in `data/`.
- Save raw counts before computing anything; analysis reads `data/` only.
- Encoded and unencoded versions of a comparison go in the same job.

## Hardware and credentials (hard rules)
- Never run `scripts.step6_hardware --confirm` on a real backend unless the user asked for it in this
  session. Run the dry run first, show its output, and stop.
- `--backend fake_*` is a local rehearsal (no account, no QPU time) and is always fine.
- The IBM account is saved on this machine; code calls `QiskitRuntimeService()` only.
  Never read, print or write credentials, `~/.qiskit`, or `.env` files.

## Statistics
- Steps 5–6: at least 20,000 shots per circuit. Report P_e together with the acceptance rate,
  each with a bootstrap 95% CI.
- The error metric is biased upward by finite shots (about 0.011 at 4,000 shots for a uniform
  4-outcome distribution, 0.005 at 20,000). Do not state P_e < P_u unless the CIs do not overlap.
- Present numbers, not verdicts: the conclusion in the write-up is the user's to make.

## How to work
- One roadmap step per session. When its "done when" list is met, update the status table in
  `docs/roadmap.md`, then stop and report.
- The Stop hook runs these tests. Fix failures; never weaken or delete a test to make it pass.
- Do not touch `STABILIZER CODE.ipynb` or other folders of the repository.
- No git commit or push unless asked; commit messages in English.
