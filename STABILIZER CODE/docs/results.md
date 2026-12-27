# Results: full tables

Every table below is the unedited output of `scripts.step5_analysis` run on the raw record named in its
header (from inside `STABILIZER CODE/`: `../.venv/Scripts/python.exe -m scripts.step5_analysis data/<file>.json`),
except the fake_kingston table, which was produced the same way earlier. The summary and the
interpretation are in [details.md](details.md).

Reading the table:
- P_u and P_e are total variation distances to the ideal; acceptance is the fraction of shots kept.
  Intervals are percentile bootstrap intervals over 10,000 resamples of the raw shots.
- `floor` is the mean distance that the same number of shots drawn from the ideal itself would show:
  the finite-shot bias of the metric, which is 0 for deterministic outputs.
- When the ideal output is random and the error is close to the floor, each resample adds its own
  finite-shot bias, so the interval leans upward and the point estimate can sit at its lower end
  (e.g. `enc0p`). Compare such rows against the floor. Rows with deterministic ideals are unaffected.

Contents
1. Run 2 on ibm_marrakesh: primary hardware result, with the readout monitor
2. Run 1 on ibm_marrakesh: excluded from the criterion (qubit 55 readout fault)
3. Noisy simulation with ibm_marrakesh calibration (the hardware's own baseline)
4. Noisy simulation with the fake_kingston snapshot
5. Whole-device readout check before run 2

## 1. Run 2 on ibm_marrakesh (primary)

```
source: step6_ibm_marrakesh_result_20261115T143553Z.json
backend: ibm_marrakesh
job_id: dbss5bfq0h0s73bk2bpg
shots: 25000
saved_at_utc: 2026-11-15T14:35:53+00:00
bootstrap: 10000 resamples, percentile 95% CI; keys are Qiskit order 'l2l1'
```

| member | ideal | circuit | metric | value [95% CI] | acceptance [95% CI] | accepted / shots | floor |
|---|---|---|---|---|---|---|---|
| 00 | 00: 1 | enc00_fork | P_e | 0.0025 [0.0019, 0.0032] | 0.9160 [0.9125, 0.9194] | 22899 / 25000 | 0.0000 |
| 00 | 00: 1 | enc00_paper | P_e | 0.0049 [0.0040, 0.0058] | 0.8894 [0.8856, 0.8933] | 22235 / 25000 | 0.0000 |
| 00 | 00: 1 | bare00 | P_u | 0.0006 [0.0004, 0.0010] | - | 25000 / 25000 | 0.0000 |
| 0p | 00: 0.5, 10: 0.5 | enc0p | P_e | 0.0004 [0.0002, 0.0073] | 0.9745 [0.9725, 0.9765] | 24362 / 25000 | 0.0026 |
| 0p | 00: 0.5, 10: 0.5 | bare0p | P_u | 0.0023 [0.0003, 0.0086] | - | 25000 / 25000 | 0.0025 |
| bell | 00: 0.5, 11: 0.5 | encbell | P_e | 0.0055 [0.0005, 0.0118] | 0.9741 [0.9721, 0.9760] | 24352 / 25000 | 0.0026 |
| bell | 00: 0.5, 11: 0.5 | barebell | P_u | 0.0112 [0.0096, 0.0173] | - | 25000 / 25000 | 0.0025 |
| 00_h | 00: 0.25, 01: 0.25, 10: 0.25, 11: 0.25 | enc00_fork_h | P_e | 0.0019 [0.0015, 0.0094] | 0.9224 [0.9191, 0.9258] | 23061 / 25000 | 0.0046 |
| 00_h | 00: 0.25, 01: 0.25, 10: 0.25, 11: 0.25 | bare00_h | P_u | 0.0031 [0.0014, 0.0098] | - | 25000 / 25000 | 0.0044 |
| 0p_h | 00: 0.5, 10: 0.5 | enc0p_h | P_e | 0.0011 [0.0002, 0.0076] | 0.9775 [0.9757, 0.9793] | 24438 / 25000 | 0.0025 |
| 0p_h | 00: 0.5, 10: 0.5 | bare0p_h | P_u | 0.0017 [0.0003, 0.0079] | - | 25000 / 25000 | 0.0025 |
| 00_x1 | 01: 1 | enc00_fork_x1 | P_e | 0.0030 [0.0023, 0.0037] | 0.9171 [0.9136, 0.9205] | 22927 / 25000 | 0.0000 |
| 00_x1 | 01: 1 | bare00_x1 | P_u | 0.0051 [0.0042, 0.0060] | - | 25000 / 25000 | 0.0000 |
| 00_x2 | 10: 1 | enc00_fork_x2 | P_e | 0.0030 [0.0023, 0.0037] | 0.9152 [0.9118, 0.9186] | 22880 / 25000 | 0.0000 |
| 00_x2 | 10: 1 | bare00_x2 | P_u | 0.0070 [0.0060, 0.0081] | - | 25000 / 25000 | 0.0000 |
| 00_x1_x2 | 11: 1 | enc00_fork_x1_x2 | P_e | 0.0026 [0.0019, 0.0032] | 0.9149 [0.9114, 0.9184] | 22873 / 25000 | 0.0000 |
| 00_x1_x2 | 11: 1 | bare00_x1_x2 | P_u | 0.0116 [0.0103, 0.0130] | - | 25000 / 25000 | 0.0000 |
| bell_s_h | 01: 0.5, 10: 0.5 | encbell_s_h | P_e | 0.0063 [0.0008, 0.0126] | 0.9695 [0.9673, 0.9716] | 24237 / 25000 | 0.0026 |
| bell_s_h | 01: 0.5, 10: 0.5 | barebell_s_h | P_u | 0.0143 [0.0130, 0.0185] | - | 25000 / 25000 | 0.0025 |

Readout monitor (same job, analysed separately from the comparisons): 14 qubits, Wilson 95% CI; flagged if a CI lower bound is above 2%

| qubit | P(1\|0) [95% CI] | P(0\|1) [95% CI] | flagged |
|---|---|---|---|
| 5 | 0.0020 [0.0015, 0.0026] | 0.0061 [0.0052, 0.0071] | - |
| 6 | 0.0023 [0.0018, 0.0030] | 0.0051 [0.0043, 0.0060] | - |
| 63 | 0.0101 [0.0090, 0.0114] | 0.0133 [0.0119, 0.0148] | - |
| 64 | 0.0056 [0.0048, 0.0066] | 0.0216 [0.0199, 0.0235] | - |
| 65 | 0.0002 [0.0001, 0.0004] | 0.0089 [0.0078, 0.0101] | - |
| 66 | 0.0002 [0.0001, 0.0004] | 0.0174 [0.0159, 0.0191] | - |
| 77 | 0.0096 [0.0084, 0.0108] | 0.0132 [0.0118, 0.0146] | - |
| 120 | 0.0002 [0.0001, 0.0005] | 0.0084 [0.0073, 0.0096] | - |
| 134 | 0.0001 [0.0000, 0.0003] | 0.0041 [0.0034, 0.0049] | - |
| 145 | 0.0108 [0.0096, 0.0122] | 0.0218 [0.0201, 0.0237] | yes |
| 146 | 0.0132 [0.0119, 0.0147] | 0.0150 [0.0136, 0.0166] | - |
| 147 | 0.0053 [0.0045, 0.0063] | 0.0118 [0.0105, 0.0132] | - |
| 148 | 0.0024 [0.0018, 0.0030] | 0.0072 [0.0062, 0.0083] | - |
| 149 | 0.0045 [0.0037, 0.0054] | 0.0125 [0.0112, 0.0139] | - |

## 2. Run 1 on ibm_marrakesh (excluded)

Excluded from the criterion as a whole; see [details.md](details.md#run-1-excluded) for the reason. Placements: `enc00_fork`
[39, 53, 52, 55, 54], `enc0p` [5, 6, 54, 55], `encbell` [5, 54, 55, 6], gate-free bare circuits [14, 55],
`barebell` [54, 55], `enc00_paper` [150, 148, 146, 147, 149].

Qubit 55, measured inside this job by the gate-free bare circuits (75,000 shots each):

| circuit | prepared | wrong reads |
|---|---|---|
| `bare00` | q14 = 0, q55 = 0 | 0.33% of shots |
| `bare00_x1` | q14 = 1 | q14 read as 0: 0.84% |
| `bare00_x2` | q55 = 1 | q55 read as 0: 7.89% |
| `bare00_x1_x2` | both 1 | q14: 0.76%, q55: 7.74% |

In `enc00_fork` (qubit 55 is paper qubit 4), single readout errors were mostly qubit 55 reading 1 as 0
(3.8% of all shots, rejected by the parity check). Of the 0.47% of shots that were accepted but decoded
wrongly, about 80% are consistent with 1111 read with qubit 55 and one other data qubit as 0.

```
source: step6_ibm_marrakesh_result_20261115T135051Z.json
backend: ibm_marrakesh
job_id: dbsqtchvvpic738m7g70
shots: 75000
saved_at_utc: 2026-11-15T13:50:51+00:00
bootstrap: 10000 resamples, percentile 95% CI; keys are Qiskit order 'l2l1'
```

| member | ideal | circuit | metric | value [95% CI] | acceptance [95% CI] | accepted / shots | floor |
|---|---|---|---|---|---|---|---|
| 00 | 00: 1 | enc00_fork | P_e | 0.0052 [0.0047, 0.0057] | 0.9097 [0.9077, 0.9118] | 68231 / 75000 | 0.0000 |
| 00 | 00: 1 | enc00_paper | P_e | 0.0066 [0.0060, 0.0072] | 0.8590 [0.8565, 0.8615] | 64428 / 75000 | 0.0000 |
| 00 | 00: 1 | bare00 | P_u | 0.0033 [0.0029, 0.0037] | - | 75000 / 75000 | 0.0000 |
| 0p | 00: 0.5, 10: 0.5 | enc0p | P_e | 0.0004 [0.0004, 0.0044] | 0.9493 [0.9477, 0.9508] | 71195 / 75000 | 0.0015 |
| 0p | 00: 0.5, 10: 0.5 | bare0p | P_u | 0.0418 [0.0383, 0.0453] | - | 75000 / 75000 | 0.0015 |
| bell | 00: 0.5, 11: 0.5 | encbell | P_e | 0.0012 [0.0003, 0.0049] | 0.9472 [0.9456, 0.9487] | 71037 / 75000 | 0.0015 |
| bell | 00: 0.5, 11: 0.5 | barebell | P_u | 0.0483 [0.0452, 0.0519] | - | 75000 / 75000 | 0.0015 |
| 00_h | 00: 0.25, 01: 0.25, 10: 0.25, 11: 0.25 | enc00_fork_h | P_e | 0.0022 [0.0010, 0.0064] | 0.8836 [0.8813, 0.8859] | 66267 / 75000 | 0.0027 |
| 00_h | 00: 0.25, 01: 0.25, 10: 0.25, 11: 0.25 | bare00_h | P_u | 0.0412 [0.0376, 0.0448] | - | 75000 / 75000 | 0.0025 |
| 0p_h | 00: 0.5, 10: 0.5 | enc0p_h | P_e | 0.0023 [0.0004, 0.0061] | 0.9450 [0.9434, 0.9466] | 70873 / 75000 | 0.0015 |
| 0p_h | 00: 0.5, 10: 0.5 | bare0p_h | P_u | 0.0028 [0.0014, 0.0063] | - | 75000 / 75000 | 0.0015 |
| 00_x1 | 01: 1 | enc00_fork_x1 | P_e | 0.0041 [0.0036, 0.0046] | 0.9019 [0.8997, 0.9039] | 67639 / 75000 | 0.0000 |
| 00_x1 | 01: 1 | bare00_x1 | P_u | 0.0099 [0.0092, 0.0106] | - | 75000 / 75000 | 0.0000 |
| 00_x2 | 10: 1 | enc00_fork_x2 | P_e | 0.0049 [0.0043, 0.0054] | 0.9041 [0.9020, 0.9063] | 67810 / 75000 | 0.0000 |
| 00_x2 | 10: 1 | bare00_x2 | P_u | 0.0804 [0.0785, 0.0824] | - | 75000 / 75000 | 0.0000 |
| 00_x1_x2 | 11: 1 | enc00_fork_x1_x2 | P_e | 0.0033 [0.0029, 0.0037] | 0.9095 [0.9075, 0.9115] | 68214 / 75000 | 0.0000 |
| 00_x1_x2 | 11: 1 | bare00_x1_x2 | P_u | 0.0843 [0.0824, 0.0864] | - | 75000 / 75000 | 0.0000 |
| bell_s_h | 01: 0.5, 10: 0.5 | encbell_s_h | P_e | 0.0046 [0.0011, 0.0083] | 0.9440 [0.9423, 0.9456] | 70798 / 75000 | 0.0015 |
| bell_s_h | 01: 0.5, 10: 0.5 | barebell_s_h | P_u | 0.0484 [0.0461, 0.0519] | - | 75000 / 75000 | 0.0015 |

## 3. Noisy simulation, ibm_marrakesh calibration

```
source: step5_ibm_marrakesh_noisy_20261115T114202Z.json
backend: ibm_marrakesh
noise_model: AerSimulator.from_backend(ibm_marrakesh), qiskit-ibm-runtime SamplerV2 local mode
calibration_date: 2026-11-14 02:22:56+09:00
shots: 20000
saved_at_utc: 2026-11-15T11:42:02+00:00
bootstrap: 10000 resamples, percentile 95% CI; keys are Qiskit order 'l2l1'
```

| member | ideal | circuit | metric | value [95% CI] | acceptance [95% CI] | accepted / shots | floor |
|---|---|---|---|---|---|---|---|
| 00 | 00: 1 | enc00_fork | P_e | 0.0009 [0.0005, 0.0014] | 0.9496 [0.9464, 0.9526] | 18991 / 20000 | 0.0000 |
| 00 | 00: 1 | enc00_paper | P_e | 0.0024 [0.0018, 0.0032] | 0.9216 [0.9179, 0.9253] | 18433 / 20000 | 0.0000 |
| 00 | 00: 1 | bare00 | P_u | 0.0030 [0.0023, 0.0038] | - | 20000 / 20000 | 0.0000 |
| 0p | 00: 0.5, 10: 0.5 | enc0p | P_e | 0.0002 [0.0002, 0.0080] | 0.9819 [0.9801, 0.9838] | 19639 / 20000 | 0.0029 |
| 0p | 00: 0.5, 10: 0.5 | bare0p | P_u | 0.0034 [0.0014, 0.0104] | - | 20000 / 20000 | 0.0028 |
| bell | 00: 0.5, 11: 0.5 | encbell | P_e | 0.0003 [0.0003, 0.0081] | 0.9817 [0.9798, 0.9835] | 19633 / 20000 | 0.0028 |
| bell | 00: 0.5, 11: 0.5 | barebell | P_u | 0.0067 [0.0058, 0.0126] | - | 20000 / 20000 | 0.0028 |
| 00_h | 00: 0.25, 01: 0.25, 10: 0.25, 11: 0.25 | enc00_fork_h | P_e | 0.0038 [0.0018, 0.0113] | 0.9473 [0.9442, 0.9504] | 18946 / 20000 | 0.0050 |
| 00_h | 00: 0.25, 01: 0.25, 10: 0.25, 11: 0.25 | bare00_h | P_u | 0.0025 [0.0016, 0.0102] | - | 20000 / 20000 | 0.0049 |
| 0p_h | 00: 0.5, 10: 0.5 | enc0p_h | P_e | 0.0002 [0.0002, 0.0080] | 0.9821 [0.9802, 0.9839] | 19642 / 20000 | 0.0028 |
| 0p_h | 00: 0.5, 10: 0.5 | bare0p_h | P_u | 0.0028 [0.0011, 0.0098] | - | 20000 / 20000 | 0.0028 |
| 00_x1 | 01: 1 | enc00_fork_x1 | P_e | 0.0007 [0.0003, 0.0011] | 0.9478 [0.9447, 0.9509] | 18957 / 20000 | 0.0000 |
| 00_x1 | 01: 1 | bare00_x1 | P_u | 0.0036 [0.0028, 0.0044] | - | 20000 / 20000 | 0.0000 |
| 00_x2 | 10: 1 | enc00_fork_x2 | P_e | 0.0010 [0.0005, 0.0014] | 0.9463 [0.9432, 0.9494] | 18926 / 20000 | 0.0000 |
| 00_x2 | 10: 1 | bare00_x2 | P_u | 0.0032 [0.0024, 0.0040] | - | 20000 / 20000 | 0.0000 |
| 00_x1_x2 | 11: 1 | enc00_fork_x1_x2 | P_e | 0.0007 [0.0004, 0.0012] | 0.9458 [0.9426, 0.9489] | 18916 / 20000 | 0.0000 |
| 00_x1_x2 | 11: 1 | bare00_x1_x2 | P_u | 0.0036 [0.0028, 0.0044] | - | 20000 / 20000 | 0.0000 |
| bell_s_h | 01: 0.5, 10: 0.5 | encbell_s_h | P_e | 0.0007 [0.0002, 0.0081] | 0.9793 [0.9773, 0.9812] | 19586 / 20000 | 0.0028 |
| bell_s_h | 01: 0.5, 10: 0.5 | barebell_s_h | P_u | 0.0073 [0.0063, 0.0128] | - | 20000 / 20000 | 0.0028 |

## 4. Noisy simulation, fake_kingston snapshot (calibration 2026-04-15)

Record: `data/step5_fake_kingston_noisy_20261115T110045Z.json`.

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

## 5. Whole-device readout check before run 2

Record `data/step6_ibm_marrakesh_readout_check_20261115T143315Z.json` (job `dbss57hvvpic738m8tmg`,
8 QPU seconds): every one of the 156 qubits prepared in |0⟩ and in |1⟩, 10,000 shots each, all read
at once. A qubit fails if the lower bound of the Wilson 95% interval of either error is above 2%.

| | count |
|---|---|
| qubits failing | 86 of 156 (qubit 55 among them) |
| failing on 1→0 only | 50 |
| failing on 0→1 only | 2 |
| failing on both | 34 |
| median 1→0 error, all qubits | 2.45% |
| median 0→1 error, all qubits | 0.80% |

An earlier check of the same kind 12 minutes before (`..._readout_check_20261115T142119Z.json`) gave 87
failures; qubits 33 and 106 passed then and failed in this one, with point estimates that moved only
from 2.22% to 2.33% and from 2.23% to 2.38%. A threshold applied to a noisy estimate flips for qubits
whose true error sits near it.
