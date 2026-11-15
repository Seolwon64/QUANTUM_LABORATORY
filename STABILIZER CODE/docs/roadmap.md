# Roadmap

| Step | What | State |
|---|---|---|
| 0 | Environment on Windows | done |
| 1 | Read the paper (Fig. 1–2) | done (user) |
| 2 | Encoded logical \|00⟩, noise-free | done |
| 3 | Unencoded \|00⟩, noise-free | done |
| 4 | Circuit family | done |
| 4b | Fault-injection test | done |
| 5 | Noisy simulation | done (fake_kingston snapshot; live ibm_marrakesh calibration) |
| 6 | IBM hardware | first full run excluded (qubit 55); second run in preparation |
| 7 | Write-up | todo |

Decided: on hardware the main encoded |00⟩ uses `encode_00_fork` (SWAP-free on heavy-hex);
`encode_00_paper` routed with SWAPs is run alongside as the control.
Decided (step 4): bare circuits are compiled at optimization level 3 (the best unencoded implementation,
paper Sec. II); encoded circuits stay at level 1 so their fault-tolerant gate order is not resynthesised.
Decided (step 5): placement by `stab422.hardware.best_embedding` (lowest reported 2q-gate + readout error
among SWAP-free placements), not Qiskit's layout; `enc00_paper` alone is routed by Qiskit.
Decided (step 6): hardware backend `ibm_marrakesh`, chosen over `ibm_kingston` because of its queue;
`scripts.step5_noisy` defaults to it.
Decided (step 6, before any hardware error rate was looked at): full run with 75,000 shots for each of
the 19 circuits, in one job. Basis:
- Pilot job `dbsqlrpabdes73frgf6g` (19 x 2,000 shots): 12 QPU seconds, i.e. 316 us per shot including
  job overhead, so about 450 s of the 588 s left, inside a 20 % margin. The complete pilot record is
  `data/step6_ibm_marrakesh_result_20261115T130523Z.json` (re-fetched; the first result file lacks
  `quantum_seconds` because of a since-fixed bug).
- Step 5 simulation: every comparison whose intervals overlapped had a random ideal output, where the
  finite-shot floor dominates. 75,000 shots lower it from 0.0029 to 0.0015 (50/50) and from 0.0050 to
  0.0026 (uniform 4-outcome); all comparisons keep equal shots.
- The pilot's error rates were not inspected: the analysis ran on the pilot file only to check that it parses.
Decided (step 6 second run), replacing the per-placement pre-check, which did not converge (step 6 log):
- Readout check before every hardware run (`stab422/readout_check.py`): in one job, every device qubit
  prepared in |0> and, in a second circuit, in |1>, 10,000 shots each. A qubit is excluded if the lower
  end of the 95% confidence interval of either error, P(1|0) or P(0|1), is above 2%.
- Placement uses these measured readout errors instead of the reported calibration in the readout term
  of its cost. `--confirm` runs the check just before submitting; `--precheck` runs it alone.
- Device qubit 55 of `ibm_marrakesh` stays excluded (`--exclude 55`).
- Readout monitor: the run's job also holds two circuits that prepare every qubit the plan uses in |0>
  and in |1>. They are analysed separately from the comparisons. They run at the plan's 25,000 shots,
  not the 10,000 first decided: qiskit-ibm-runtime 0.52's SamplerV2 refuses pubs with different shot
  counts in one job, and keeping the monitor in the run's job matters more than its shot count
  (about +30,000 shots, roughly +8 QPU seconds).
- Shots: 25,000 per circuit, down from the 75,000 decided for the first run, because 201 QPU seconds
  are left and 75,000 needs about 378 s. Decided before any result of the second run existed. The
  75,000-shot repeat waits until after 2026-12-13, when the first run's QPU time leaves the 28-day window.
Decided (step 6): the first full run (job `dbsqtchvvpic738m7g70`) is excluded entirely from the paper's
criterion because of the qubit 55 readout defect. Its data stay in `data/`. Only the control comparison,
`enc00_paper` against `bare00` (neither uses qubit 55), is reported, as a supplementary result.

---

## Step 0 — environment
Do
- Install: `../.venv/Scripts/python.exe -m pip install -r requirements.txt` (approval prompt).
  The `.venv` is shared with the repo's notebooks and has qiskit 2.5.2; `requirements.txt` accepts
  qiskit 2.5–2.x, so pip should not need to change qiskit. If it wants to, stop and ask.
- Run the tests, `scripts.step2_3_ideal`, and `scripts.step6_hardware --backend fake_kingston` (dry run).

Done when
- All tests pass on Windows.
- `data/step2_3_ideal_aer_*.json` exists: ancilla always 0, encoded outcomes only `00000`/`01111`, bare only `00`.
- The dry run shows `enc00_fork` with 5 → 5 two-qubit gates and `enc00_paper` with more than 5.

## Step 4 — circuit family
The paper's family (Sec. III): prepare |00⟩, |0+⟩ or the logical Bell state, apply logical Paulis,
H on all four qubits, S on all four qubits, then measure both logical qubits.

Facts (paper order; translate with the index convention):
- |0+⟩_L = Bell pairs on (1,2) and (3,4). Logical Bell (|00⟩+|11⟩)/√2 = Bell pairs on (2,3) and (1,4).
- X̄₁ = X on qubits 1,3; X̄₂ = X on 1,2; Z̄₁ = Z1Z2; Z̄₂ = Z1Z3.
- H on all four = H⊗H, then logical SWAP. S on all four = logical CZ, then Z⊗Z.

Suggested set (each needs an encoded circuit, a bare circuit, and a 2-qubit logical reference):
1. |00⟩ → measure (exists)
2. |0+⟩ → measure
3. logical Bell → measure
4. |00⟩ → H⊗4 → measure
5. |0+⟩ → H⊗4 → measure (checks the logical SWAP)
6. |00⟩ → X̄₁, X̄₂, X̄₁X̄₂ (three circuits) → measure
7. logical Bell → S⊗4 → H⊗4 → measure (checks the CZ phase: ideal is 01/10, not 00/11)

Done when
- Ideal distributions come from `Statevector` of the 2-qubit logical circuit, never by hand.
- For every encoded circuit, the exact decoded distribution (Statevector probabilities, no sampling)
  equals the ideal one, and acceptance is 1.
- `hardware_plan()` includes the new circuits and the fake_kingston dry run shows no SWAPs except `enc00_paper`.

## Step 4b — fault-injection test (required before step 5)
Fault model, one fault at a time:
- X, Y or Z on each qubit right after preparation, and after each single-qubit gate;
- each of the 15 non-identity two-qubit Paulis right after each CNOT;
- a bit flip on each measurement outcome.

For each fault compute the exact output distribution (Statevector; all circuits are Clifford).
Pass: the shot is always rejected, or the post-selected decoded distribution equals the ideal one.

Done when
- Every encoded circuit passes for every fault.
- Negative control: a cat state built by fan-out from paper qubit 1 (CX 1→2, 1→3, 1→4) with the
  same 1–4 ancilla check FAILS with exactly 8 undetected faults under this model (checked independently
  during design). A different count means the harness and the model disagree: find out why first.
- The harness also runs on the hardware-compiled `enc00_fork` and `enc00_paper`, restricted to
  their 5 active qubits. Record the result for both; the fork must pass.

## Step 5 — noisy simulation
- Noise: `AerSimulator.from_backend(backend)` used as the `mode` of qiskit-ibm-runtime `SamplerV2`
  (local testing mode), the same code path as step 6. Prefer the real target backend object for
  current calibration (no QPU time); `fake_kingston` when offline.
- Compile with `stab422.hardware.transpile_for` so placement matches step 6.
- At least 20,000 shots per circuit; save raw first. A separate analysis script computes P_u, P_e,
  acceptance and bootstrap 95% CIs from `data/` only.

Done when
- A table for every circuit is produced from saved data, with CIs.
- The README notes that this noise model omits crosstalk and leakage, so hardware is likely worse.

## Step 6 — IBM hardware
Scaffold: `scripts/step6_hardware.py` (dry run by default, `--confirm`, `--fetch`).
- Dry run on the chosen backend → show the user → stop.
- After the user approves: a small pilot (`--shots 2000 --confirm`), read `quantum_seconds` from the
  result file, size the full run to the budget (Open Plan: 10 minutes per rolling 28 days), then the full run.
- All comparisons in one job (encoded and bare together); order randomised; error suppression off;
  calibration snapshot saved.
- Readout pre-check before the run, and `--exclude` for known-bad qubits (see "Decided (step 6 re-run)").

Done when
- A result file with `job_id` and `quantum_seconds` exists, and the step 5 analysis runs on it.

Log (2026-11-15, `ibm_marrakesh`)
- Full run, job `dbsqtchvvpic738m7g70`, 19 x 75,000 shots, 378 QPU seconds. Raw results:
  `data/step6_ibm_marrakesh_result_20261115T131503Z.json`; the same counts with `quantum_seconds` are in
  `data/step6_ibm_marrakesh_result_20261115T135051Z.json` (re-fetched: the first file recorded 0 because
  IBM had not yet finalised the charge; results are now saved only after `job.usage()` is non-zero).
- Qubit 55 problem: device qubit 55 read |1> as 0 in 7.9% of shots (`bare00_x2`, 5,908 / 75,000) and
  7.7% (`bare00_x1_x2`), while the calibration used for placement (2026-11-14 02:22 +09:00) reported
  P(0|1) = 0.0020. Device qubit 14 in the same circuits: 0.8%. This raises P_u of every bare circuit that
  puts qubit 55 in |1> (`bare0p`, `barebell`, `bare00_h`, `bare00_x2`, `bare00_x1_x2`, `barebell_s_h`),
  against the paper's requirement that the unencoded reference run on the best qubits. Encoded circuits
  also used qubit 55, but there such misreads give odd parity and the shot is rejected (lower acceptance).
  The run's data stay as recorded; how to use them is not decided.
- Readout pre-check with `--exclude 55` (`data/step6_ibm_marrakesh_readout_check_20261115T1358*.json`,
  9 QPU seconds): round 1, 12 qubits, q137 5.83% (next highest 1.43%); round 2, 5 new qubits, q39 2.35%;
  round 3, 3 new qubits, q7 2.95% and q17 2.27%. Still above 2% after 3 rounds, so the script refused.

## Step 7 — write-up
- README results table per circuit: P_u, P_e, acceptance, CIs, backend, date, job id.
- Failures are results: record them as they are.
- The conclusion (whether P_e < P_u holds for every circuit, the paper's criterion) is written by the user.
