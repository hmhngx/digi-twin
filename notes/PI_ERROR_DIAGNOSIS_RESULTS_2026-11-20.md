# Pi twin error diagnosis: results of the one registered run

**EXPLORATORY. NOT VALIDATED.** One run of `scripts/diagnose_pi_errors.py` on the recorded sessions, running exactly the tests of `notes/PI_ERROR_DIAGNOSIS_PLAN_2026-11-20.md`. No fitting and no new model; nothing was tuned. No electrical-draw measurement exists on a Pi 3 B+; CPU %, memory % and temperature only. "Consistent with" is not a statement of cause: these sessions hold no controlled contrast beyond the program pairs of E3 and the Saturday controls. No session is blind.

- note B sha256 (LF): `e41a3a6502a3deac0184fa59cbfb257fd156e900d39d32325c43e97ffc684ebf`
- tool sha256 (LF): `b9ee24e9a51b77e079ff0c95469fbc8c43099abdde18c1ae009a3c09d80b52aa`

## 0. Summary of the classes

| explanation | part | class |
|---|---|---|
| E1 | v0 | CONSISTENT WITH |
| E1 | v1 | INCONSISTENT WITH |
| E2 | v0 | CONSISTENT WITH |
| E2 | v1 | NOT DECIDABLE |
| E3 | phenomenon_v0 | NOT DECIDABLE |
| E3 | phenomenon_v1 | NOT DECIDABLE |
| E3 | cores | NOT DECIDABLE |
| E4 | v0 | NOT DECIDABLE |
| E4 | v1 | NOT DECIDABLE |
| E5 | 5a | CONSISTENT WITH |
| E5 | 5b_v0 | NOT DECIDABLE |
| E5 | 5b_v1 | INCONSISTENT WITH |
| E5 | 5c | INCONSISTENT WITH |
| E5 | 5d | NOT TESTABLE |
| E6 | 6a_at_idle | CONSISTENT WITH |
| E6 | 6a_under_load | INCONSISTENT WITH |
| E6 | 6b_v0 | NOT DECIDABLE |
| E6 | 6b_v1 | INCONSISTENT WITH |
| E7 | v0 | NOT DECIDABLE |
| E7 | v1 | INCONSISTENT WITH |
| E8 | v0 | NOT DECIDABLE |
| E8 | v1 | NOT DECIDABLE |
| E9 | 9a | CONSISTENT WITH |
| E10 | 10 | NOT DECIDABLE |
| E11 | v0 | NOT DECIDABLE |
| E11 | v1 | NOT DECIDABLE |

## 1. Readings of note B fixed before the run

- A case that satisfies neither the CONSISTENT clause nor the INCONSISTENT clause of a rule is NOT DECIDABLE.
- E3 (3c): the two pairs of replicates are block 1 (A2 against A4) and block 2; 'no more than 1 point' is also required in both pairs.
- E4 (4b) and E6 (6b): the sub-cells of a cell are the values with at least 100 pairs; the difference is the largest among them; a cell with fewer than two such sub-cells is not evaluable.
- E5 (5a) has no inconsistent clause: a share under 80 % in some session is NOT DECIDABLE.
- E6 (6a): the class is given for the idle band (CONSISTENT iff share >= 20 %, else NOT DECIDABLE) and for the bands above 5 % (INCONSISTENT iff all evaluable shares are under 5 %, CONSISTENT iff any is 20 % or more, else NOT DECIDABLE).
- E8: one class per model and horizon (20 and 100 readings); the overall class is CONSISTENT or INCONSISTENT iff both horizons agree.
- A hold's start reading is the last reading at or before its declared start; instants and windows are measured from the declared start; its end is the declared start plus the declared duration.
- E1 and E10: the idle level is the mean temperature from 60 s after the declared start of the first idle phase to its declared end.

## 2. Inputs

| input | file | sha256 (LF) |
|---|---|---|
| eval_results_json | `notes/PI_NEXT_VALUE_EVAL_RESULTS_2026-11-20.json` | `82583e668d0f54499cb3acf2a04c62d7f85800881541516f0065d9c6d4107b0f` |
| design_note | `notes/PI_NEXT_VALUE_EVAL_DESIGN_2026-11-20.md` | `eb26c3db9b19fd25f923338a70ad312fa6acb6ee291ec9950a82678bc232ffae` |
| v0 | `notes/PI_MODEL_V0_FROZEN_2026-11-08.json` | `d0e9890dd93e8a3d2a839e17349589bbef30bcc663d4d2534639e54578f200ce` |
| v1 | `notes/PI_MODEL_V1_CANDIDATE_2026-11-14.json` | `fbda9d6900f70b35b11ab4720ae02eaf6f55b13ce82ada4f9dda27a161cfd7bd` |
| run1_receiver | `receiver_20261030T051323Z.jsonl` | `80542581cbc3ff3f621c8df9861c24d6a213cab699f1304fd23da077989e4104` |
| run1_phases | `stimulus_pred1.jsonl` | `feaea8fbe9d2805e4b57121eeb40db73ecfb6d09ec8afeb403ca301ae3278386` |
| monday_receiver | `receiver_20261110T030822Z.jsonl` | `bee5ec9d6a6ffb2f231151473365ead30a95197f8e04c7e721382f03c20ebdc0` |
| monday_phases | `apps_session_2.jsonl` | `eec7a6aab6343fc5a978f38d59ff893fb0e16fc645f7672a82e99fe12a10dc95` |
| saturday_logger | `thu_logger.jsonl` | `6da284e448cafc9f72de671da4eae698102736a797b2af90b535c831f8bd842d` |
| saturday_events | `thu_events.jsonl` | `7019462b3def2584166fd0d0b681a8c73956a6032e1c58ee399c5ea5d756d184` |

## 3. Explanations

### E1. The 0 % CPU levels against the observed idle levels

Model v0: **CONSISTENT WITH**

| session | idle level (C) | idle CPU (%) | T_ss at idle CPU | gap (C) | gap (steps) | idle-regime pairs | mean predicted change | mean actual change | bias |
|---|---|---|---|---|---|---|---|---|---|
| run1 | 48.440 | 0.347 | 52.899 | 4.459 | 8.29 | 173 | 0.457 | 0.093 | 0.364 |
| monday | 49.180 | 0.200 | 52.875 | 3.696 | 6.87 | 137 | 0.433 | 0.027 | 0.405 |
| saturday | 47.323 | 0.600 | 52.939 | 5.616 | 10.44 | 1924 | 0.605 | -0.003 | 0.607 |

Model v1: **INCONSISTENT WITH**

| session | idle level (C) | idle CPU (%) | T_ss at idle CPU | gap (C) | gap (steps) | idle-regime pairs | mean predicted change | mean actual change | bias |
|---|---|---|---|---|---|---|---|---|---|
| run1 | 48.440 | 0.347 | 52.238 | 3.798 | 7.06 | 173 | 0.128 | 0.093 | 0.035 |
| monday | 49.180 | 0.200 | 52.204 | 3.025 | 5.62 | 137 | 0.119 | 0.027 | 0.091 |
| saturday | 47.323 | 0.600 | 52.295 | 4.971 | 9.24 | 1924 | 0.181 | -0.003 | 0.183 |

### E2. One time constant against a fast and a slower part

Classes: v0 **CONSISTENT WITH**, v1 **NOT DECIDABLE**

Late rise T(start+300 s) - T(start+120 s), monday (error = predicted late rise - actual late rise):

| hold | actual late rise (C) | error v0 (C) | error v1 (C) |
|---|---|---|---|
| A1_alone | 1.076 | -1.054 | 0.085 |
| A2_alone | 1.076 | -1.059 | -0.310 |
| A4_alone | 0.000 | 0.015 | 0.832 |
| A1_A2 | 1.076 | -1.340 | 0.223 |
| A1_A2_A3 | 0.538 | -0.545 | -0.298 |
| A1_A2_A3_A4 | 0.000 | -0.543 | 0.492 |
| full_load | 3.766 | -3.733 | -1.313 |

Late rise T(start+300 s) - T(start+120 s), saturday (error = predicted late rise - actual late rise):

| hold | actual late rise (C) | error v0 (C) | error v1 (C) |
|---|---|---|---|
| T01_A1_b1 | 2.152 | -2.144 | -0.784 |
| T02_A2_b1 | 1.076 | -1.047 | 0.244 |
| T04_A4_b1 | 1.076 | -1.187 | 0.128 |
| T06_A4_b2 | 1.614 | -1.588 | -0.236 |
| T08_A2_b2 | 1.076 | -1.151 | 0.085 |
| T09_A1_b2 | 1.076 | -1.060 | 0.207 |

Quoted, not recomputed (2b): training SSE C4 30963.4 against C1 46393.1; pooled leave-one-phase-out free-run RMSE C4 1.890 against C1 2.400 (gain 0.511 C); C4 edge `first`, eligible no.

### E3. Equal CPU, different heating

Classes: phenomenon_v0 **NOT DECIDABLE**, phenomenon_v1 **NOT DECIDABLE**, cores **NOT DECIDABLE**

| run window | program | pairs | mean actual change (C) | mean predicted change v0 | mean predicted change v1 |
|---|---|---|---|---|---|
| T02_A2_b1 | A2 | 99 | 0.054 | 0.500 | 0.224 |
| T04_A4_b1 | A4 | 99 | 0.114 | -0.037 | 0.035 |
| T06_A4_b2 | A4 | 99 | 0.098 | -0.073 | 0.023 |
| T08_A2_b2 | A2 | 99 | 0.065 | 0.448 | 0.205 |

Predicted one-step change, A2 minus A4 (pooled windows): v0 0.529 C, v1 0.186 C.
Runbook rule A2 against A4: claim yes; difference 4.761 C, twice the larger replicate range 0.430 C, control drift 0.269 C.
Per-core rank differences A2 against A4 per block (pp): [[6.257249999999999, 6.82275, 0.24325000000000008, 0.0036250000000000032], [0.0, 0.3647499999999999, 0.023749999999999993, 0.11125000000000002]].

### E4. Clock frequency and the soft-limit flag

Classes: v0 **NOT DECIDABLE**, v1 **NOT DECIDABLE**

(4a) pairs by CPU band and recorded clock (kHz):

| session | band | pairs by clock |
|---|---|---|
| run1 | F1:cpu<=5 | 1400000: 24, 600000: 390, 800000: 1 |
| run1 | F1:5<cpu<=50 | 1400000: 12, 600000: 3, 800000: 59 |
| run1 | F1:cpu>50 | 1000000: 17, 1400000: 154 |
| monday | F1:cpu<=5 | 1400000: 91, 600000: 421, 700000: 3 |
| monday | F1:5<cpu<=50 | 1400000: 305 |
| monday | F1:cpu>50 | 1400000: 420 |
| saturday | F1:cpu<=5 | 1000000: 2, 1400000: 938, 600000: 1041, 700000: 2, 800000: 2, 900000: 6 |
| saturday | F1:5<cpu<=50 | 1400000: 606 |

(4b) bias (prediction minus actual) by clock within each band:

| session | model | band | clock cells |
|---|---|---|---|
| run1 | v0 | F1:cpu<=5 | 1400000: n 24 bias -0.159, 600000: n 390 bias 0.103, 800000: n 1 bias -0.238 |
| run1 | v0 | F1:5<cpu<=50 | 1400000: n 12 bias 0.397, 600000: n 3 bias 1.642, 800000: n 59 bias 0.596 |
| run1 | v0 | F1:cpu>50 | 1000000: n 17 bias -0.357, 1400000: n 154 bias 0.131 |
| run1 | v1 | F1:cpu<=5 | 1400000: n 24 bias 0.046, 600000: n 390 bias 0.032, 800000: n 1 bias -0.460 |
| run1 | v1 | F1:5<cpu<=50 | 1400000: n 12 bias 0.387, 600000: n 3 bias 1.535, 800000: n 59 bias 0.209 |
| run1 | v1 | F1:cpu>50 | 1000000: n 17 bias -0.429, 1400000: n 154 bias 0.199 |
| monday | v0 | F1:cpu<=5 | 1400000: n 91 bias -0.100, 600000: n 421 bias -0.103, 700000: n 3 bias 0.038 |
| monday | v0 | F1:5<cpu<=50 | 1400000: n 305 bias -0.284 |
| monday | v0 | F1:cpu>50 | 1400000: n 420 bias -0.494 |
| monday | v1 | F1:cpu<=5 | 1400000: n 91 bias -0.054, 600000: n 421 bias -0.017, 700000: n 3 bias -0.015 |
| monday | v1 | F1:5<cpu<=50 | 1400000: n 305 bias -0.087 |
| monday | v1 | F1:cpu>50 | 1400000: n 420 bias -0.009 |
| saturday | v0 | F1:cpu<=5 | 1000000: n 2 bias 1.277, 1400000: n 938 bias 0.776, 600000: n 1041 bias 0.439, 700000: n 2 bias 0.434, 800000: n 2 bias 0.662, 900000: n 6 bias 0.407 |
| saturday | v0 | F1:5<cpu<=50 | 1400000: n 606 bias 0.189 |
| saturday | v1 | F1:cpu<=5 | 1000000: n 2 bias 0.768, 1400000: n 938 bias 0.375, 600000: n 1041 bias 0.022, 700000: n 2 bias -0.051, 800000: n 2 bias 0.203, 900000: n 6 bias -0.061 |
| saturday | v1 | F1:5<cpu<=50 | 1400000: n 606 bias 0.082 |

(4c) Saturday `--hw` rows: 480; rows at 59 C or above: 12, arm clock counts {'1400002000': 2, '1400000000': 10}; throttled flag counts {'0x0': 173, '0x80000': 307}; first nonzero flag {'temp_c': 59.61, 'hex': '0x80000', 's_after_first_reading': 2937.0}.

### E5. Sensor quantisation; alignment and definition of the CPU window

Classes: 5a **CONSISTENT WITH**, 5b_v0 **NOT DECIDABLE**, 5b_v1 **INCONSISTENT WITH**, 5c **INCONSISTENT WITH**, 5d **NOT TESTABLE**

(5a) share of eligible pairs with an actual change of at most one step: run1 0.827, monday 0.854, saturday 0.868

(5b) raw MAE, causal minus oracle (C):

| model | session | first 60 s | later |
|---|---|---|---|
| v0 | run1 | 0.043 | 0.014 |
| v0 | monday | 0.026 | 0.003 |
| v0 | saturday | 0.010 | 0.003 |
| v1 | run1 | 0.023 | 0.007 |
| v1 | monday | 0.014 | 0.002 |
| v1 | saturday | 0.005 | 0.002 |

(5c) the logger's own load at idle: 0.547 pp; effect on the predicted step: v0 0.0122 C, v1 0.0060 C.

### E6. The logger's own load and background activity

Classes: 6a_at_idle **CONSISTENT WITH**, 6a_under_load **INCONSISTENT WITH**, 6b_v0 **NOT DECIDABLE**, 6b_v1 **INCONSISTENT WITH**

| band | pairs | mean own load (pp) | mean cpu_pct | share (%) |
|---|---|---|---|---|
| F1:cpu<=5 | 1991 | 0.549 | 0.721 | 76.1 |
| F1:5<cpu<=50 | 606 | 0.443 | 26.219 | 1.7 |
| F1:cpu>50 | 0 | n/a | n/a | n/a |

n_total range over the session: [32, 39]. Idle-regime bias by n_total (6b):

| model | n_total | pairs | bias |
|---|---|---|---|
| v0 | 33 | 129 | 0.714 |
| v0 | 34 | 1 | -0.235 |
| v0 | 35 | 2 | -0.182 |
| v0 | 36 | 1586 | 0.595 |
| v0 | 37 | 203 | 0.642 |
| v0 | 38 | 3 | 0.749 |
| v1 | 33 | 129 | 0.211 |
| v1 | 34 | 1 | -0.806 |
| v1 | 35 | 2 | -0.443 |
| v1 | 36 | 1586 | 0.182 |
| v1 | 37 | 203 | 0.186 |
| v1 | 38 | 3 | 0.351 |

### E7. Memory

Classes: v0 **NOT DECIDABLE**, v1 **INCONSISTENT WITH**

| Saturday window | program | pairs | mean actual change | mean error v0 | mean error v1 |
|---|---|---|---|---|---|
| T03_A3_b1 | A3 | 99 | 0.000 | 0.708 | 0.219 |
| T05_CTL_b1 | control | 99 | -0.005 | 0.687 | 0.213 |
| T07_A3_b2 | A3 | 99 | 0.000 | 0.616 | 0.188 |
| T10_CTL_b2 | control | 99 | 0.000 | 0.667 | 0.202 |

| run 1 hold | actual change (C) | error v0 (C) | error v1 (C) |
|---|---|---|---|
| mem100_r1 | -4.304 | -0.738 | -0.166 |
| mem200_r1 | -0.538 | 0.822 | 0.254 |
| mem300_r1 | -1.076 | 2.422 | 1.628 |
| mem100_r2 | -4.304 | -1.804 | -1.004 |
| mem200_r2 | -1.076 | 0.302 | -0.031 |
| mem300_r2 | -1.076 | 1.357 | 0.791 |

### E8. The constant-load assumption at longer horizons

Classes: v0 **NOT DECIDABLE**, v1 **NOT DECIDABLE**

| model | h | session | no change n | MAE causal | MAE oracle | with change n | MAE causal | MAE oracle | horizon class |
|---|---|---|---|---|---|---|---|---|---|
| v0 | 20 | run1 | 221 | 2.644 | 2.473 | 420 | 3.971 | 1.595 | CONSISTENT WITH |
| v0 | 20 | monday | 941 | 2.779 | 2.751 | 280 | 4.168 | 2.149 |  |
| v0 | 20 | saturday | 2258 | 3.682 | 3.682 | 320 | 3.436 | 2.923 |  |
| v0 | 100 | run1 | 0 | n/a | n/a | 561 | 6.388 | 1.620 | INCONSISTENT WITH |
| v0 | 100 | monday | 21 | 8.537 | 7.687 | 1120 | 6.141 | 2.580 |  |
| v0 | 100 | saturday | 958 | 4.701 | 4.690 | 1540 | 4.789 | 3.102 |  |
| v1 | 20 | run1 | 221 | 1.925 | 1.738 | 420 | 4.258 | 1.917 | CONSISTENT WITH |
| v1 | 20 | monday | 941 | 1.180 | 1.126 | 280 | 5.059 | 2.069 |  |
| v1 | 20 | saturday | 2258 | 2.253 | 2.249 | 320 | 3.527 | 2.263 |  |
| v1 | 100 | run1 | 0 | n/a | n/a | 561 | 7.542 | 1.845 | NOT DECIDABLE |
| v1 | 100 | monday | 21 | 3.188 | 2.029 | 1120 | 6.704 | 1.570 |  |
| v1 | 100 | saturday | 958 | 4.046 | 4.030 | 1540 | 5.247 | 2.997 |  |

### E9. A non-linear steady state T_ss(cpu)

Classes: 9a **CONSISTENT WITH**

| Monday hold | late level minus start reading (C) | mean CPU (%) |
|---|---|---|
| A1_alone | 10.168 | 27.629 |
| A2_alone | 7.182 | 25.230 |
| A4_alone | 8.581 | 25.104 |
| A1_A2 | 10.087 | 52.511 |
| A1_A2_A3 | 1.506 | 53.594 |
| A1_A2_A3_A4 | 8.931 | 78.187 |
| full_load | 20.982 | 99.184 |

Levels (mean cpu, mean rise): [('26.0', '8.64'), ('53.1', '5.80'), ('78.2', '8.93'), ('99.2', '20.98')]. Secant slopes (C per CPU point): ['-0.105', '0.125', '0.574']. Saturday windows mean rise: 9.052 C.

Quoted, not recomputed (9b): C3 SSE 45995.1 against C1 46393.1; pooled free-run RMSE C3 2.683 against C1 2.400.

### E10. The idle level moves between sessions

Classes: 10 **NOT DECIDABLE**

Idle levels (C): {'run1': '48.440', 'monday': '49.180', 'saturday': '47.323'}; range 1.856 C (3.45 steps).
Saturday trial pre-window means (C): {'T01_A1_b1': '47.397', 'T02_A2_b1': '47.801', 'T03_A3_b1': '47.801', 'T04_A4_b1': '47.613', 'T05_CTL_b1': '48.204', 'T06_A4_b2': '47.774', 'T07_A3_b2': '48.312', 'T08_A2_b2': '47.989', 'T09_A1_b2': '48.204', 'T10_CTL_b2': '48.366'}; range 0.968 C.

### E11. The fit objective was long-horizon, the comparison here is one step

Classes: v0 **NOT DECIDABLE**, v1 **NOT DECIDABLE**

Skill = MAE hold-last minus MAE model (C), raw, all eligible pairs:

| model | session | h = 1 | h = 5 | h = 20 | h = 100 |
|---|---|---|---|---|---|
| v0 | run1 | -0.089 | -0.398 | -0.446 | 1.542 |
| v0 | monday | -0.172 | -0.881 | -0.933 | 0.616 |
| v0 | saturday | -0.260 | -1.550 | -2.629 | -1.095 |
| v1 | run1 | -0.027 | -0.026 | -0.386 | 0.388 |
| v1 | monday | -0.022 | -0.008 | 0.095 | 0.161 |
| v1 | saturday | -0.067 | -0.393 | -1.388 | -1.126 |

## 4. What this cannot show

- A class is a statement about recorded data only: it says whether the numbers agree with an explanation, never what caused an error.
- Three sessions, none blind; the Saturday set holds 10 trials (two per program, two controls); one board, one room.
- Where an explanation needs a controlled contrast (E3's cause beyond core distribution, E4's clock effect, E7, E9), the plan lists the new data it needs.
- The per-core, `n_total`, clock and own-load numbers are post-hoc looks at the Saturday logger.

Amendments: none.
