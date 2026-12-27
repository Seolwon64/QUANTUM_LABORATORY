# Details: [[4,2,2]] error detection on IBM Quantum

The full write-up. The short version is the [README](../README.md).

Reproduction of the small fault-tolerance test proposed in D. Gottesman,
"Quantum fault tolerance in small experiments", [arXiv:1610.03507](https://arxiv.org/abs/1610.03507) (2016):
for each circuit, compare the error rate of the unencoded version (P_u) with the encoded,
post-selected version (P_e) on the same hardware.

Progress and every decision, with its reason and when it was made: [roadmap.md](roadmap.md).
Full result tables: [results.md](results.md).

## Result summary

On `ibm_marrakesh` (run 2, 2026-11-15, job `dbss5bfq0h0s73bk2bpg`, 25,000 shots per circuit), the
paper's criterion, that the encoded version has the lower error for **every** circuit of the family,
was **not met**:

| Outcome (95% intervals) | Circuits |
|---|---|
| Encoded lower, intervals separate | `00_x1`, `00_x2`, `00_x1_x2` |
| Encoded lower, intervals separate by only 0.0004 (weak) | `bell_s_h` |
| Encoded higher, intervals separate | `00`: P_e 0.0025 vs P_u 0.0006 |
| Not resolved: errors at the finite-shot floor | `0p`, `bell`, `00_h`, `0p_h` |

- The encoded error was nearly the same for all four computational-basis states (0.0025–0.0030),
  while the unencoded error grew with the number of 1s the bare circuit had to read
  (0.0006 → 0.0116). Readout on this device errs almost only from 1 to 0, so the unencoded |00⟩,
  which reads only 0s, is nearly error-free and is the one comparison the encoding loses.
  [Details below.](#why-00-is-the-exception)
- The SWAP-routed control, the paper's own circuit, had about twice the error of the SWAP-free fork
  encoder (0.0049 vs 0.0025), in line with the 14 single faults it leaves undetected.
- An earlier full run (run 1) is excluded from the criterion because a readout fault on one qubit
  biased both sides; its data are kept. [Details below.](#run-1-excluded)

### Conclusion

- On `ibm_marrakesh`, the paper's criterion was not met: the encoded version had the lower error for `00_x1`, `00_x2` and `00_x1_x2` (and, weakly, `bell_s_h`), but the higher error for `00` (P_e 0.0025 vs P_u 0.0006), and the four circuits with random outputs were not resolved.
- The most likely reason is the asymmetry of readout on this device: a qubit holding 1 was misread as 0 far more often than a qubit holding 0 was misread as 1, so the unencoded |00⟩, which reads only 0s, was almost error-free, while every codeword of the [[4,2,2]] code contains 1s and carries a similar cost for every logical state.
- These statements hold only for one backend, one day (2026-11-15), the nine logical circuits tested and 25,000 shots per circuit; a replication with 75,000 shots is planned after 2026-12-13.
- The run also showed that whether a small detection code pays off depends on the shape of a device's errors, not only on their size, and that reported calibration is not enough to choose qubits: one qubit reported at 0.2% readout error misread 8% of its 1s during run 1.

## Deviation from the paper

The paper's encoded |00⟩ circuit needs a 5-qubit ring (1-2-3-4-A-1). IBM Heron chips use a
heavy-hex lattice whose shortest cycle has 12 qubits, so that circuit only runs with SWAPs, and a
faulty SWAP between two data qubits causes an undetectable two-qubit error. `encode_00_fork` is a
SWAP-free alternative for a qubit with three neighbours: the ancilla relays the cat state across one
branch and then checks it. On hardware the fork version is the main run and the paper version,
routed with SWAPs, is the control.

The logical Bell state is two physical Bell pairs, (2,3) and (1,4). The paper builds the (1,4) pair
through the ancilla because 1 and 4 are not neighbours on its ring; on heavy-hex both pairs are placed
directly, so no SWAP and no ancilla are needed.

## Circuit family (step 4)

`stab422/family.py` builds every member from one spec, three ways: the encoded circuit (transversal
gates on the code), the bare 2-qubit circuit, and a 2-qubit logical reference whose `Statevector`
gives the ideal distribution.

| Member | Logical circuit |
|---|---|
| `00`, `0p`, `bell` | prepare \|00⟩, \|0+⟩ or (\|00⟩+\|11⟩)/√2, measure |
| `00_h`, `0p_h` | prepare, H on all four qubits, measure |
| `00_x1`, `00_x2`, `00_x1_x2` | prepare \|00⟩, logical Paulis, measure |
| `bell_s_h` | prepare Bell, S on all four, H on all four, measure |

- \|0+⟩ and Bell use 4 qubits (two Bell pairs, fault tolerant without an ancilla); \|00⟩ uses the fork encoder.
- H on all four qubits is logical H⊗H followed by a SWAP. The reference includes the SWAP; the bare
  circuit does not (no extra gates) and its outputs are relabeled instead.
- Compilation: encoded circuits at optimization level 1, which keeps their fault-tolerant gate order;
  bare circuits at level 3, because the paper compares the encoding against the best unencoded
  implementation, not a poor one (e.g. `barebell_s_h`: 2 → 1 two-qubit gate).
- Placement is chosen by `stab422.hardware.best_embedding`, not by Qiskit: among all SWAP-free
  placements, the one with the lowest two-qubit-gate error (per gate) plus readout error.
  Gate-free circuits get the best-readout qubits, which is the same cost with no gates. Only
  `enc00_paper`, which has no SWAP-free placement, is routed by Qiskit.

## Fault injection (step 4b)

`stab422/faults.py` injects every single fault, one at a time, and judges each exactly with `Statevector`:
X/Y/Z on each qubit after preparation and after each single-qubit gate, the 15 non-identity two-qubit
Paulis after each two-qubit gate, and a bit flip on each measured bit. A fault is harmless if every shot
is rejected or the accepted shots decode exactly to the ideal distribution; otherwise it is undetected.

Results (`scripts.step4b_faults`, fake_kingston, transpiler seed 20261115, record in `data/step4b_faults_*.json`):

| Circuit | Undetected faults |
|---|---|
| Negative control: cat by fan-out from qubit 1, same 1–4 check | 8 of 98 (expected 8) |
| Every encoded family circuit and `enc00_paper`, as designed | 0 |
| Every encoded circuit compiled for hardware, except `enc00_paper` | 0 (fork: 0 of 194) |
| `enc00_paper` compiled with SWAPs | 14 of 377, all inside one routed SWAP |

`scripts.step6_hardware` runs the same check on the circuits it compiles and refuses to submit if any
encoded circuit other than `enc00_paper` has an undetected fault.

## Noisy simulation (step 5)

`scripts.step5_noisy` compiles and checks the plan exactly as step 6 does, then runs it on
qiskit-ibm-runtime `SamplerV2` in local mode on `AerSimulator.from_backend(backend)`, with no error
suppression, 20,000 shots per circuit, all in one job. Raw counts are saved first. `scripts.step5_analysis`
then computes everything from that file alone. Two runs: the fake_kingston snapshot and live
`ibm_marrakesh` calibration (2026-11-14); tables in [results.md](results.md).

**Limits of this noise model.** It has independent gate errors (depolarising plus thermal relaxation) and
readout errors taken from the backend's reported calibration. It has **no crosstalk and no leakage**,
and no drift or coherent errors beyond the calibrated rates. Its readout error was also almost
independent of the state: with ibm_marrakesh calibration the simulated bare error was 0.0030–0.0036
for all four basis states, where the hardware gave 0.0006–0.0116 (next section).

## Hardware runs (step 6)

Backend `ibm_marrakesh` (IBM Heron, heavy-hex, Open Plan), chosen over `ibm_kingston` because of its
queue, before any hardware data existed. Protocol for every run:

- All 19 plan circuits in one job, in random order; no dynamical decoupling and no twirling.
- Shot counts fixed before the run's error rates were looked at (see the roadmap's "Decided" entries).
- Run 2 only: a whole-device readout check right before submission (every qubit in \|0⟩ and \|1⟩,
  10,000 shots each; a qubit is excluded if the lower bound of the Wilson 95% interval of either error
  is above 2%), placement on the measured readout errors instead of the reported ones, qubit 55
  excluded by hand, and a \|0⟩/\|1⟩ readout monitor on the used qubits inside the same job.

| Run | Job | Shots per circuit | QPU seconds | Use |
|---|---|---|---|---|
| Pilot | `dbsqlrpabdes73frgf6g` | 2,000 | 12 | timing only; error rates not inspected |
| Run 1 | `dbsqtchvvpic738m7g70` | 75,000 | 378 | excluded (qubit 55 readout fault) |
| Run 2 | `dbss5bfq0h0s73bk2bpg` | 25,000 | 141 | primary result |

Readout checks used another 25 QPU seconds; 556 of the 600 Open Plan seconds in total.

### Run 2

Placement: fork encoder on [66, 65, 77, 63, 64] (paper qubits 1–4, then the ancilla), \|0+⟩ and Bell
circuits on [5, 6, 148, 149], gate-free bare circuits on [134, 120], bare Bell circuits on [5, 6],
control on [149, 147, 145, 146, 148]. None of the qubits used by the comparisons was flagged by the
in-job monitor; qubit 145, used only by the control, was (lower bound 2.01%).

| Member | P_e (encoded) | P_u (bare) | Acceptance |
|---|---|---|---|
| `00` | 0.0025 [0.0019, 0.0032] | 0.0006 [0.0004, 0.0010] | 0.916 |
| `00_x1` | 0.0030 [0.0023, 0.0037] | 0.0051 [0.0042, 0.0060] | 0.917 |
| `00_x2` | 0.0030 [0.0023, 0.0037] | 0.0070 [0.0060, 0.0081] | 0.915 |
| `00_x1_x2` | 0.0026 [0.0019, 0.0032] | 0.0116 [0.0103, 0.0130] | 0.915 |
| `bell_s_h` | 0.0063 [0.0008, 0.0126] | 0.0143 [0.0130, 0.0185] | 0.970 |
| `0p` | 0.0004 [0.0002, 0.0073] | 0.0023 [0.0003, 0.0086] | 0.975 |
| `bell` | 0.0055 [0.0005, 0.0118] | 0.0112 [0.0096, 0.0173] | 0.974 |
| `00_h` | 0.0019 [0.0015, 0.0094] | 0.0031 [0.0014, 0.0098] | 0.922 |
| `0p_h` | 0.0011 [0.0002, 0.0076] | 0.0017 [0.0003, 0.0079] | 0.978 |
| control: `enc00_paper` vs `bare00` | 0.0049 [0.0040, 0.0058] | 0.0006 [0.0004, 0.0010] | 0.889 |

The last four members have random ideal outputs; their finite-shot floor is 0.0025 (two outcomes) or
0.0045 (four), so most of these values are indistinguishable from sampling noise at 25,000 shots.

### Why |00⟩ is the exception

| Logical state | 1s the bare circuit reads | P_u (bare) | P_e (encoded) |
|---|---|---|---|
| `00` | 0 | 0.0006 | 0.0025 |
| `00_x1` | 1 (qubit 134) | 0.0051 | 0.0030 |
| `00_x2` | 1 (qubit 120) | 0.0070 | 0.0030 |
| `00_x1_x2` | 2 | 0.0116 | 0.0026 |

The in-job monitor measured the two bare qubits at P(0\|1) = 0.41% (134) and 0.84% (120) but
P(1\|0) = 0.01% and 0.02%: a qubit holding 1 is sometimes read as 0, a qubit holding 0 almost never
as 1. Across the whole chip, the readout check right before the run found a median 1→0 error of 2.45%
against a median 0→1 error of 0.80%. The bare error therefore follows the number of 1s it has to read,
and the two qubits' 1→0 errors add up to roughly the bare error of `00_x1_x2`.

The encoded circuits do not see this asymmetry in the same way: every codeword of the [[4,2,2]] code
has on average two 1s (0000/1111, 1100/0011, 1010/0101, 0110/1001), so every logical basis state is
exposed to the 1→0 error about equally, and a single misread is rejected by the parity check. The cost
of encoding (five qubits, five two-qubit gates, an ancilla) is then similar for every state, while the
unencoded |00⟩ has almost nothing to lose. The paper asks for short circuits in the family for this
kind of reason: earlier error-correction experiments gained only on long circuits, not on short ones
where preparation and measurement errors matter. Its own threshold estimate assumes one error rate for
every location, so it does not capture a readout error that depends on the state, which is what decides
this comparison.

### Run 1 (excluded)

During run 1, device qubit 55 read a prepared 1 as 0 in 7.9% of shots, against 0.2% in the calibration
the placement was based on (2026-11-14). It was used by every encoded circuit except the control and by
the bare circuits. In the six bare circuits that put it in \|1⟩, P_u rose by 4–8 percentage points. In
the encoded circuits a lone misread was rejected (fork acceptance 0.91 against 0.95 simulated), but
together with one more error it passed: about 80% of the accepted-but-wrong shots of `enc00_fork` are
consistent with 1111 read with qubit 55 and one other qubit as 0. Because the fault biased both sides of
the comparison, the whole run is excluded from the criterion rather than selected rows; the exclusion
rests on the measured readout fault, not on the comparison results.

One comparison in run 1 used qubit 55 only in \|0⟩ or not at all: the control. There, too, the
SWAP-routed `enc00_paper` (P_e 0.0066 [0.0060, 0.0072]) did worse than `bare00`
(P_u 0.0033 [0.0029, 0.0037]).

This run also led to the readout check and the in-job monitor used in run 2.

## Limitations

- One device, one day, one counted run, 25,000 shots per circuit.
- Four of nine comparisons are unresolved at this shot count; `bell_s_h` is separated by 0.0004 only.
- The family is narrower than the paper's: it has no random circuits of increasing length, so the result
  covers these nine logical circuits only.
- Encoded and bare circuits run on different qubits. The bare ones get the best-readout qubits, as the
  paper requires; the comparison therefore includes differences in qubit quality.
- The 2% readout threshold acts on a noisy estimate: qubits 33 and 106 passed one check and failed the
  next, 12 minutes later, with nearly unchanged point estimates.
- Percentile bootstrap intervals lean upward when the error is near the floor (see docs/results.md).

## Replication plan

Decided before run 2's results: repeat run 2's protocol with 75,000 shots per circuit after 2026-12-13,
when today's usage leaves the 28-day Open Plan window. Purpose: reproducibility on another day and more
statistics for the four unresolved circuits. The protocol will not be changed in response to run 2's
outcome.

## Reproducibility

| What | Where |
|---|---|
| Code used for run 2 | commit `f5126b1` |
| Code used for run 1 | commit `4486170` |
| Code used for the pilot | commit `822dc7f` (the `quantum_seconds` fix came after it) |
| Raw records | `data/` (write-once, timestamped); run 2: `step6_ibm_marrakesh_result_20261115T143553Z.json` |
| Any table above | `../.venv/Scripts/python.exe -m scripts.step5_analysis data/<file>.json` |

## Layout

```
stab422/    library: circuits, decoding, metrics, raw-data saving, placement, readout check
scripts/    one entry point per step
tests/      pytest suite (also run by a local Claude Code Stop hook)
data/       raw results, write-once, timestamped
docs/       roadmap and full results (the paper PDF is kept local, not committed)
```

## Run (Windows, from this folder)

Run these from `STABILIZER CODE/`, not from `docs/`.

```bash
../.venv/Scripts/python.exe -m pip install -r requirements.txt
../.venv/Scripts/python.exe -m pytest -q
../.venv/Scripts/python.exe -m scripts.step2_3_ideal
../.venv/Scripts/python.exe -m scripts.step4_family                             # exact check, no sampling
../.venv/Scripts/python.exe -m scripts.step4b_faults                            # fault injection, saves a record
../.venv/Scripts/python.exe -m scripts.step5_noisy --backend fake_kingston       # noisy simulation, saves raw counts
../.venv/Scripts/python.exe -m scripts.step5_analysis                           # P_u, P_e, acceptance, bootstrap CIs
../.venv/Scripts/python.exe -m scripts.step6_hardware --backend fake_kingston   # dry run
# hardware (spends QPU time):
../.venv/Scripts/python.exe -m scripts.step6_hardware --backend ibm_marrakesh --exclude 55 --precheck
../.venv/Scripts/python.exe -m scripts.step6_hardware --backend ibm_marrakesh --exclude 55 --shots 25000 --confirm
```

Bit order: raw bitstrings are Qiskit order (rightmost = qubit 0); qubit index 0..3 = paper qubits 1..4,
index 4 = ancilla. Only `stab422/decode.py` converts to paper order.

## How this project was made

The experimental design, the search for the SWAP-free fork encoder, and the review of each step's
results were done in conversation with Claude (Anthropic); most of the code, tests and records were
written by Claude Code under the author's direction, inside guard rails kept in local settings files that
are not part of this repository. The author made the decisions recorded in the roadmap, approved every hardware
submission, and reviewed and approved the conclusion, which was drafted with Claude.
