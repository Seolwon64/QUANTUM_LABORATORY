# [[4,2,2]] error detection on IBM Quantum

Reproduction of the small fault-tolerance test proposed in D. Gottesman,
"Quantum fault tolerance in small experiments", [arXiv:1610.03507](https://arxiv.org/abs/1610.03507) (2016):
for each circuit, compare the error rate of the unencoded version (P_u) with the encoded,
post-selected version (P_e) on the same hardware.

Progress and the plan for each step: [docs/roadmap.md](docs/roadmap.md).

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
  placements, the one with the lowest reported two-qubit-gate error (per gate) plus readout error.
  Gate-free circuits get the best-readout qubits, which is the same cost with no gates. Only
  `enc00_paper`, which has no SWAP-free placement, is routed by Qiskit. (Qiskit's level-1 layout
  had put `enc0p` on a fake_kingston qubit with 16.8% readout error.)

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
then computes everything from that file alone.

**Limits of this noise model.** It has independent gate errors (depolarising plus thermal relaxation) and
readout errors taken from the backend's reported calibration. It has **no crosstalk and no leakage**,
and no drift or coherent errors beyond the calibrated rates, so hardware is likely to do worse.

Run: `data/step5_fake_kingston_noisy_20261115T110045Z.json`. Backend: fake_kingston (offline
calibration snapshot from 2026-04-15). The saved IBM account could not log in, so live `ibm_kingston`
calibration was not used; after re-saving the account, `scripts.step5_noisy` (default `ibm_kingston`)
adds a live-calibration record alongside this one.

| member | ideal (l2l1) | circuit | metric | value [95% CI] | acceptance [95% CI] | floor |
|---|---|---|---|---|---|---|
| 00 | 00: 1 | enc00_fork | P_e | 0.0005 [0.0002, 0.0008] | 0.9556 [0.9528, 0.9585] | 0.0000 |
| 00 | 00: 1 | enc00_paper | P_e | 0.0016 [0.0011, 0.0022] | 0.9337 [0.9303, 0.9373] | 0.0000 |
| 00 | 00: 1 | bare00 | P_u | 0.0038 [0.0029, 0.0046] | – | 0.0000 |
| 0p | 00: 0.5, 10: 0.5 | enc0p | P_e | 0.0002 [0.0002, 0.0081] | 0.9785 [0.9765, 0.9805] | 0.0029 |
| 0p | 00: 0.5, 10: 0.5 | bare0p | P_u | 0.0033 [0.0016, 0.0101] | – | 0.0028 |
| bell | 00: 0.5, 11: 0.5 | encbell | P_e | 0.0004 [0.0003, 0.0082] | 0.9786 [0.9766, 0.9806] | 0.0028 |
| bell | 00: 0.5, 11: 0.5 | barebell | P_u | 0.0092 [0.0080, 0.0143] | – | 0.0028 |
| 00_h | uniform | enc00_fork_h | P_e | 0.0030 [0.0016, 0.0108] | 0.9555 [0.9526, 0.9583] | 0.0050 |
| 00_h | uniform | bare00_h | P_u | 0.0024 [0.0015, 0.0101] | – | 0.0049 |
| 0p_h | 00: 0.5, 10: 0.5 | enc0p_h | P_e | 0.0005 [0.0002, 0.0081] | 0.9760 [0.9739, 0.9781] | 0.0028 |
| 0p_h | 00: 0.5, 10: 0.5 | bare0p_h | P_u | 0.0032 [0.0015, 0.0102] | – | 0.0028 |
| 00_x1 | 01: 1 | enc00_fork_x1 | P_e | 0.0006 [0.0003, 0.0009] | 0.9545 [0.9515, 0.9574] | 0.0000 |
| 00_x1 | 01: 1 | bare00_x1 | P_u | 0.0041 [0.0033, 0.0051] | – | 0.0000 |
| 00_x2 | 10: 1 | enc00_fork_x2 | P_e | 0.0004 [0.0001, 0.0007] | 0.9540 [0.9511, 0.9569] | 0.0000 |
| 00_x2 | 10: 1 | bare00_x2 | P_u | 0.0041 [0.0033, 0.0050] | – | 0.0000 |
| 00_x1_x2 | 11: 1 | enc00_fork_x1_x2 | P_e | 0.0004 [0.0001, 0.0007] | 0.9546 [0.9517, 0.9574] | 0.0000 |
| 00_x1_x2 | 11: 1 | bare00_x1_x2 | P_u | 0.0043 [0.0034, 0.0053] | – | 0.0000 |
| bell_s_h | 01: 0.5, 10: 0.5 | encbell_s_h | P_e | 0.0012 [0.0004, 0.0085] | 0.9731 [0.9709, 0.9754] | 0.0029 |
| bell_s_h | 01: 0.5, 10: 0.5 | barebell_s_h | P_u | 0.0119 [0.0105, 0.0150] | – | 0.0028 |

Reading the table:
- P_u and P_e are total variation distances to the ideal; acceptance is the fraction of shots kept.
  Intervals are percentile bootstrap intervals over 10,000 resamples of the raw shots.
- `floor` is the mean distance that the same number of shots drawn from the ideal itself would show:
  the finite-shot bias of the metric, which is 0 for deterministic outputs.
- When the ideal output is random and the error is close to the floor, each resample adds its own
  finite-shot bias, so the interval leans upward and the point estimate can sit at its lower end
  (e.g. `enc0p`). Compare such rows against the floor. Rows with deterministic ideals are unaffected.

## Layout

```
stab422/    library: circuits, decoding, metrics, raw-data saving, hardware placement
scripts/    one entry point per step
tests/      pytest suite (also run by the repository's Claude Code Stop hook)
data/       raw results, write-once, timestamped
docs/       roadmap (the paper PDF is kept local, not committed)
```

## Run (Windows, from this folder)

```bash
../.venv/Scripts/python.exe -m pip install -r requirements.txt
../.venv/Scripts/python.exe -m pytest -q
../.venv/Scripts/python.exe -m scripts.step2_3_ideal
../.venv/Scripts/python.exe -m scripts.step4_family                             # exact check, no sampling
../.venv/Scripts/python.exe -m scripts.step4b_faults                            # fault injection, saves a record
../.venv/Scripts/python.exe -m scripts.step5_noisy --backend fake_kingston       # noisy simulation, saves raw counts
../.venv/Scripts/python.exe -m scripts.step5_analysis                           # P_u, P_e, acceptance, bootstrap CIs
../.venv/Scripts/python.exe -m scripts.step6_hardware --backend fake_kingston   # dry run
```

Bit order: raw bitstrings are Qiskit order (rightmost = qubit 0); qubit index 0..3 = paper qubits 1..4,
index 4 = ancilla. Only `stab422/decode.py` converts to paper order.
