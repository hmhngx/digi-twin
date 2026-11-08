# Pi temperature formula from CPU load and memory: results of the exploratory fit on run 1 (2026-11-07)

**STATUS: EXPLORATORY.** The 30 Oct run-1 data was already analysed in earlier notes, so this fit is not a blind test and validates nothing. A real out-of-sample test needs data collected after the formula is frozen. Nothing below is a prediction about overheating. **EXTRAPOLATION: the highest temperature in the data is 70.908 C and nothing reached 75.0 C, so any statement about 75 C is an extrapolation beyond the observed range.**

Rules: `notes/PI_FORMULA_RULES_2026-11-07.md` (commit a04fee7, frozen, not edited). Tool: `scripts/fit_pi_thermal_formula.py` with `tests/test_fit_pi_thermal_formula.py` (commit 6f519c1, 110 tests on synthetic fixtures; a check of 28 deliberately broken copies of the tool was caught by those tests). The tool was run on the real data once, after its anchors-only run. No re-run, no change of any threshold, grid, fold, horizon or margin.

## 1. Inputs

| What | Value |
|---|---|
| Receiver log | `receiver_20261030T051323Z.jsonl`, sha256 `80542581cbc3ff3f621c8df9861c24d6a213cab699f1304fd23da077989e4104` (re-hashed after the run: identical) |
| Stimulus log | `stimulus_pred1.jsonl`, sha256 `feaea8fbe9d2805e4b57121eeb40db73ecfb6d09ec8afeb403ca301ae3278386` (re-hashed after the run: identical) |
| Rules note | sha256 `589afb8c2da073d443b7ce16807dd5537cb3a88cfe305a1edf5238901181c5b8`, MATCH with the value the tool expects |
| Tool | sha256 `9b425a717b2b4f91805b4d2ab4e237d30c315c007abe1fd415e38fcd0e05fee7` |
| Backtest tool (imported read-only) | sha256 prefix `149dcc7bd6ebc821`, MATCH |
| Output | `notes/_formula/fit_run1_2026-11-07.json` (git-ignored scratch), sha256 `3b1549aa49aea72d4c94b0dbe7c74ec1c38e3ce419af93f79e0724c02e04e5e4`; printed report in `fit_run1_2026-11-07.stdout.txt` next to it |

All 33 files of `notes/_pi_runs/` were hashed before and after; the list is identical.

## 2. Anchors (all reproduced before any model number was computed)

| Anchor | Expected | Observed | |
|---|---|---|---|
| Z1 readings | 762 | 762 | MATCH |
| Z1 span (s) | 2283.001 | 2283.001 | MATCH |
| Z1 min / max (C) | 47.774 / 70.908 | 47.774 / 70.908 | MATCH |
| Z1 first / last (C) | 48.312 / 50.464 | 48.312 / 50.464 | MATCH |
| Z2 hold-last MAE and n, 0-15 s | 0.7494, 3064 | 0.7494, 3064 | MATCH |
| Z2 15-30 s | 1.4899, 3754 | 1.4899, 3754 | MATCH |
| Z2 30-60 s | 2.2915, 7409 | 2.2915, 7409 | MATCH |
| Z2 60-120 s | 3.2170, 14431 | 3.217, 14431 | MATCH |
| Z2 120-240 s | 4.9160, 28215 | 4.916, 28215 | MATCH |
| Z3 mean cpu% in cpu25 / cpu50 / cpu75 / cpu100, repeat 1 (tolerance 3 points) | 25.0 / 49.5 / 74.1 / 98.5 | 24.981 / 49.505 / 74.052 / 98.462 | MATCH |
| Z3 same, repeat 2 | 25.0 / 49.5 / 74.1 / 98.5 | 24.608 / 48.599 / 72.73 / 96.731 | MATCH |
| Z4 origins with at least 300 / 120 / 240 s of later data, none with a reading at or above 75.0 C after | 662 / 722 / 682 | 662 / 722 / 682, 0 with an event | MATCH |
| Z5 phases (8 cpu, 6 mem, 15 idle) in the stated order | 29 | 29, same kinds, same names, same order | MATCH |

Definition used for Z4: "at least L s" (last reading time minus origin time at or above L s). The strict "more than L s" counts are 661 / 721 / 681 for 300 / 120 / 240 s.

Two remarks on the anchors. (a) The expected Z3 numbers 25.0 / 49.5 / 74.1 / 98.5 were described when set as the stimulus' achieved values. They are the measured receiver means of repeat 1; the stimulus log's own `achieved_total_percent` in repeat 1 is 24.98, 49.89, 74.80 and 99.77. Only the label was wrong; the numbers match what the rules defined. (b) Repeat 2 measured lower CPU than expected in all four holds (by 0.4, 0.9, 1.4 and 1.8 points, inside the tolerance); not investigated.

## 3. Folds and pairs

| Fold | Span (stimulus times) | Temperature readings inside | Pairs (15 / 30 / 60 / 120 / 240 / 300 s) | Total |
|---|---|---|---|---|
| R1 | start of cpu25_r1 to end of rest_mem300_r1 | 280 | 275 / 270 / 260 / 240 / 200 / 180 | 1425 |
| R2 | start of cpu25_r2 to the stimulus `end` record | 281 | 276 / 271 / 261 / 241 / 201 / 181 | 1431 |

121 readings lie before R1 (the pre-roll and `idle_start`) and 80 after the stimulus `end` record; they belong to no fold. R2 ends at the stimulus `end` record (rules section 3, fixed there); the other reading of "end of the run" is under "Open points" below. Pairs not formed: R1 255 with a target outside the fold; R2 235 with a target outside the fold and 20 (all at horizon 300 s, in the last 61 s of R2) whose target time is beyond the last reading of the log (that split by horizon was counted separately from the log, not read from the JSON); none lacked a load value.

## 4. Fitted coefficients (M1, CPU only)

First-order response: dT/dt = (T_ss - T) / tau, T_ss = a + b * cpu%. a in C, b in C per percentage point of `cpu_utilization`, tau in s, SSE in C squared (pooled over all horizons, equal weight per pair).

| Fit | a (C) | b (C per %cpu) | tau (s) | SSE | Pairs | T_ss at 100% CPU (C) |
|---|---|---|---|---|---|---|
| on R1 | 52.3912 | 0.16019 | 20 | 4682.5 | 1425 | 68.41 |
| on R2 | 53.2922 | 0.16055 | 20 | 4376.0 | 1431 | 69.35 |
| on both folds (in-sample REFERENCE, never a test) | 52.8431 | 0.16036 | 20 | 9512.9 | 2856 | 68.88 |

tau is inside the grid (not at an edge) in all three fits, and b is positive in all three: no anomaly flag.

## 5. Identifiability: training SSE for every tau of the grid

| tau (s) | on R1 | on R2 | on both |
|---|---|---|---|
| 10 | 5545.7 | 5118.6 | 11218.9 |
| 15 | 4895.2 | 4526.6 | 9921.7 |
| **20** | **4682.5** | **4376.0** | **9512.9** |
| 30 | 4898.4 | 4684.5 | 9968.7 |
| 45 | 5845.9 | 5685.0 | 11847.0 |
| 60 | 7015.9 | 6840.7 | 14123.9 |
| 90 | 9417.4 | 9126.3 | 18743.4 |
| 120 | 11674.3 | 11227.2 | 23054.4 |
| 180 | 15616.7 | 14847.9 | 30557.5 |
| 240 | 18858.2 | 17800.5 | 36717.0 |
| 360 | 23719.8 | 22207.8 | 45952.2 |
| 480 | 27107.4 | 25270.1 | 52388.2 |
| 720 | 31432.4 | 29173.3 | 60607.6 |
| 1080 | 34998.8 | 32388.1 | 67387.4 |
| 1620 | 37754.2 | 34870.1 | 72626.6 |
| 2400 | 39733.1 | 36652.0 | 76390.1 |

The three best tau are 20, 15 and 30 s in all three fits. The fitted plateau T_ss at 100% CPU that they imply (a plateau of the model, not a measured steady state; see section 12) is 68.41 / 67.99 / 69.13 C (R1), 69.35 / 68.92 / 70.07 C (R2) and 68.88 / 68.45 / 69.60 C (both folds): a spread of 1.144, 1.153 and 1.148 C, more than the 0.54 C set in the rules. **So tau and T_ss are not well identified**: the data favour a short tau (large values are far worse) but not a single value, and the fitted plateau at 100% CPU is known only to about one degree. The rules expected the 90 s holds to be shorter than tau; the fitted tau (20 s) is shorter than a hold, which is the opposite of that expectation, and it does not change the finding above.

## 6. Held-out scores (hold-last M0 against CPU-only M1)

gap = MAE(M0) - MAE(M1) on the identical pairs; positive means M1 is closer to the measurement than hold-last. bias = prediction minus actual. All in C.

**Fit on R1, scored on R2**

| h (s) | n | M0 MAE | M0 bias | M1 MAE | M1 bias | gap |
|---|---|---|---|---|---|---|
| 15 | 276 | 1.409 | 0.002 | 1.134 | -0.291 | 0.275 |
| 30 | 271 | 2.390 | 0.016 | 1.450 | -0.465 | 0.940 |
| 60 | 261 | 3.541 | 0.070 | 1.570 | -0.681 | 1.971 |
| 120 | 241 | 4.610 | 0.118 | 1.505 | -1.002 | 3.105 |
| 240 | 201 | 7.936 | 1.138 | 1.590 | -1.188 | 6.346 |
| 300 | 181 | 8.798 | 2.039 | 1.597 | -1.165 | 7.202 |

**Fit on R2, scored on R1**

| h (s) | n | M0 MAE | M0 bias | M1 MAE | M1 bias | gap |
|---|---|---|---|---|---|---|
| 15 | 275 | 1.407 | -0.022 | 1.361 | 0.717 | 0.045 |
| 30 | 270 | 2.421 | -0.038 | 1.746 | 1.004 | 0.675 |
| 60 | 260 | 3.621 | -0.033 | 1.776 | 1.089 | 1.845 |
| 120 | 240 | 4.777 | -0.105 | 1.512 | 0.780 | 3.265 |
| 240 | 200 | 8.199 | 0.850 | 1.443 | 0.568 | 6.756 |
| 300 | 180 | 9.086 | 1.811 | 1.444 | 0.619 | 7.643 |

In-sample REFERENCE (fit on both folds, scored on the pairs it was fitted on; not a test): M0 MAE 1.408 / 2.406 / 3.581 / 4.693 / 8.067 / 8.942 and M1 MAE 1.199 / 1.521 / 1.560 / 1.374 / 1.390 / 1.400 at 15 / 30 / 60 / 120 / 240 / 300 s, on 551 / 541 / 521 / 481 / 401 / 361 pairs.

The sign of the M1 bias is opposite in the two directions (negative when fitted on R1 and scored on R2, positive the other way); its size is 0.3 to 1.2 C. It follows the a values in section 4 (R2's fitted intercept is 0.90 C above R1's). No explanation of that difference was examined.

## 7. Verdict per horizon (rule: gap above 0.54 C in BOTH directions, else "no difference claimed")

| h (s) | gap R1 to R2 | gap R2 to R1 | Verdict for M1 |
|---|---|---|---|
| 15 | 0.275 | 0.045 | no difference claimed |
| 30 | 0.940 | 0.675 | better than hold-last |
| 60 | 1.971 | 1.845 | better than hold-last |
| 120 | 3.105 | 3.265 | better than hold-last |
| 240 | 6.346 | 6.756 | better than hold-last |
| 300 | 7.202 | 7.643 | better than hold-last |

"Better than hold-last" here means only: given the CPU load that was actually applied after the origin, M1 is closer to the later measurement than repeating the last reading. M1 is shown the realised future load and hold-last is not, so this is a what-if with known load, not a forecast and not forecasting skill.

## 8. Memory gate

**memory effect not identified.**

The gate (rules section 7) needs both conditions. Condition (i), the sign of d the same in the R1-fit and the R2-fit: met. Condition (ii), the memory model with a lower held-out MAE than the CPU-only model in both directions at a majority of horizons: met at 3 of the 6 horizons, 4 are needed: not met. The gate therefore fails, and no memory coefficient and no number of the memory model are reported here (the tool keeps them in its JSON for audit only). Reasons given in the rules in advance, still true of this data: CPU and memory never ran together, only 2 of 6 memory holds follow a rest after a CPU hold, all six started above idle temperature, and each hold was 90 s.

## 9. What this does NOT show

- It does not validate anything: the data was seen before, both folds are repeats of one schedule in one session, and the formula was not frozen before the data existed.
- It is not a forecast. The models use the load that followed the origin; a real forecast would need that load in advance.
- Heat left over from earlier phases is present in both folds and was not separated out; no claim is made about it.
- Nothing in the data reached 75.0 C and the maximum is 70.908 C, so any statement about 75 C, or about a load held longer than the 90 s holds, is an extrapolation.
- The CPU frequency or governor is not modelled. Readings at or above 60 C were mostly at 1400000 kHz (139 of 151; counted from the receiver log in the read-only study before the fit, not from the JSON), so b mixes cpu% at different clock speeds.
- CPU and memory never ran together, so the data cannot say how they act jointly; memory was not identified.
- tau and the fitted plateau at 100% CPU are not well identified (section 5), and that plateau is not a steady state (section 12).
- One Pi, one run, one phone-hotspot link.

## 10. Plain-English summary

On the 30 Oct run, a simple model in which the Pi's temperature settles with a time constant of about 20 s towards a level set by CPU load (a fitted plateau of 68.41 to 69.35 C at full load on this run; that is the plateau of the fast part only, because the same run read 69.832 C and 70.908 C in its two 100% holds with the temperature still creeping up, so no steady state at full load can be stated from it; see section 12) stays within a mean absolute error of 1.1 to 1.8 C at horizons from 15 s to 5 min, provided it is told the load that actually followed, while repeating the last reading is off by 1.4 to 9.1 C over the same horizons; the model is called better than that at 30 s and longer, and not at 15 s. This is an exploratory fit on data already seen, it is not a forecast and not a validation, the time constant is only roughly pinned down, no memory effect could be identified, and nothing is known above the 70.9 C observed.

## 11. Corrections to the frozen rules note and open points

The rules note was not edited. Two statements in it need correcting here:

1. **Open objection 4** says the origin temperature, being noisy and quantised, "is used as a regressor" and so biases a and b. That is wrong for this model. The origin temperature enters the left-hand side, y = T_target - T_origin * exp(-h/tau), with a known coefficient; the regressors are the loads, which are not the noisy variable. Its noise adds scatter (and correlation between pairs that share a reading) but does not bias a and b by itself. The other half of objection 4 (pooled least squares weights the long horizons more) stands.
2. **Section 10, Z3** called the expected values the stimulus' achieved values; they are the measured receiver means (section 2 above).

Open points left for a later, separate exploratory run, none done here: (a) "end of the run" for R2 was read as the stimulus `end` record; the other reading (end of the receiver log) would add the 80 later readings, an idle tail with no counterpart in R1. (b) `cpu_utilization` readings are 3 s window means held forward, which lags the true load by about one reading; its effect on the 15 s horizon was not measured. (c) The 15 s horizon is the one where M1 shows no difference; (b) is a candidate reason, not a finding. Added with the addendum in section 12: (d) the slow component seen in the 100% traces is unmodelled; (e) the effect of repeat 2's lower measured CPU is not examined (repeat 2 reached the highest readings although its measured CPU was lower than repeat 1's in all four holds, section 2); (f) no second model form was fitted.

## 12. Addendum, 2026-11-07 evening: what the fitted level is and is not

Added after a review found the section 10 wording "about 68 to 69 C at full load" misleading. Sections 1 to 9 and 11 keep their numbers, tables and verdicts; the only in-place changes are the wording of the fitted level in sections 5, 9 and 10 (each now says "fitted plateau" and points here) and the open points (d) to (f) above. The fit tool was not run again and nothing new was fitted. The traces below come from `scripts/describe_pi_hold_traces.py` (commit 3829698, 44 tests on synthetic fixtures), run once on the run-1 logs; the fit JSON was read only for the three fitted levels.

Provenance: script sha256 `a47d9bc0786dd43804761ca00b4c74e77d762010d1ccf8da44324a7cb9f571e2`; output `notes/_formula/hold_traces_run1_2026-11-07.json` (git-ignored) sha256 `dbf9c56fbe0a3fe1c81930f90d2d0c007b5a4c6acd24b6e1b81afb0a3bd61ee1`; its printed report `hold_traces_run1_2026-11-07.stdout.txt` sha256 `8677592554a2eae8e70318df740df5482a8f62cffc8d9b8e908fd9d6b22c2267`; fit JSON read: sha256 `3b1549aa49aea72d4c94b0dbe7c74ec1c38e3ce419af93f79e0724c02e04e5e4`. Both run-1 logs (hashes in section 1) and the 33 files of `notes/_pi_runs/` were hashed before and after: identical.

**Hold traces.** Temperature (C) at the stated seconds after the phase start: the reading nearest to that time within 1.5 s (no cell needed "none").

| phase | 0 s | 10 s | 20 s | 30 s | 45 s | 60 s | 75 s | 90 s |
|---|---|---|---|---|---|---|---|---|
| cpu25_r1 | 48.312 (a) | 49.926 | 50.464 | 50.464 | 51.540 | 51.540 | 51.002 | 51.540 |
| cpu50_r1 | 49.388 (a) | 56.382 | 56.920 | 58.534 | 57.996 | 59.072 | 59.072 | 59.072 |
| cpu75_r1 | 53.154 (a) | 60.686 | 61.224 | 62.300 | 62.300 | 63.376 | 63.376 | 64.452 |
| cpu100_r1 | 54.768 (a) | 63.914 | 65.528 | 67.142 | 67.680 | 68.756 | 69.294 | 69.832 |
| cpu25_r2 | 51.002 | 52.078 | 53.154 | 53.154 | 53.692 | 52.616 | 53.692 | 53.692 (b) |
| cpu50_r2 | 51.540 | 57.996 | 60.148 | 59.072 | 60.148 | 59.610 | 59.610 | 60.148 (b) |
| cpu75_r2 | 53.692 | 61.224 | 62.300 | 62.300 | 63.376 | 63.914 | 64.990 | 64.452 (b) |
| cpu100_r2 | 56.920 | 64.452 | 66.066 | 67.680 | 68.756 | 68.756 | 69.832 | 70.908 (b) |

(a) In the four repeat-1 holds the 0 s reading is the last reading before the phase starts (1.271, 1.300, 1.330 and 1.363 s early), because it is nearer than the first reading inside the phase; those first in-phase readings are 49.388, 52.078, 56.382 and 59.072 C at 1.728, 1.699, 1.669 and 1.636 s. (b) In the four repeat-2 holds the 90 s reading is the first reading of the following rest (90.201, 90.174, 90.149 and 90.119 s after the phase start), not a reading inside the hold; the last readings inside those holds are 53.692, 60.148, 64.990 and 70.370 C at about 87.2 s.

**Rests after the 100% holds.** Temperature (C) at the stated seconds after the rest start.

| phase | 0 s | 5 s | 10 s | 15 s | 20 s | 30 s |
|---|---|---|---|---|---|---|
| rest_cpu100_r1 | 69.832 (c) | 63.914 | 60.686 | 60.148 | 59.072 | 57.996 |
| rest_cpu100_r2 | 70.908 | 63.376 | 62.300 | 60.686 | 60.148 | 59.072 |

(c) In rest_cpu100_r1 the 0 s reading is the last reading of the hold (1.372 s before the rest starts); the first reading inside the rest is 66.604 C at 1.6 s.

**Slope over the last 30 s of each hold** (C per second; the readings with hold end minus 30 s up to the hold end, 10 readings in each hold; "endpoints" divides the difference between the first and last of those readings by their actual spacing, 27 s).

| hold | least squares | endpoints |
|---|---|---|
| cpu25_r1 | 0.0098 | 0.0000 |
| cpu50_r1 | -0.0033 | 0.0000 |
| cpu75_r1 | 0.0348 | 0.0399 |
| cpu100_r1 | 0.0391 | 0.0399 |
| cpu25_r2 | 0.0196 | 0.0399 |
| cpu50_r2 | 0.0185 | 0.0199 |
| cpu75_r2 | 0.0326 | 0.0399 |
| cpu100_r2 | 0.0489 | 0.0598 |

For the 100% holds the 31 Oct note gave +0.036 C/s in both repeats (a rise of 1.076 C, two sensor steps, over readings 30 s apart; `notes/PI_THERMAL_RULES_2026-10-31.md` lines 180, 184 and 198). All three ways of measuring it give a positive slope of 0.036 to 0.060 C/s over the last 30 s of the 100% holds.

**Readings at or above 69.0 and 70.0 C** (of 762): 19 at or above 69.0 C (6 in cpu100_r1, 12 in cpu100_r2, 1 in rest_cpu100_r2) and 5 at or above 70.0 C (4 in cpu100_r2, 1 in rest_cpu100_r2). The highest reading, 70.908 C, occurs twice: 78.119 s into cpu100_r2, and as the first reading of rest_cpu100_r2 (0.107 s into it); in between the hold reads 70.370 C.

**The fitted level against the highest reading.**

| Fit | T_ss at 100% CPU (C) | highest reading 70.908 C minus T_ss (C) | readings at or above T_ss |
|---|---|---|---|
| on R1 | 68.410 | 2.498 | 27 |
| on R2 | 69.348 | 1.560 | 13 |
| on both folds | 68.879 | 2.029 | 19 |

Two of the three levels (68.410 and 68.879) lie below 69.0 C and one (69.348) above it.

T_ss here is the plateau of the fitted single-timescale model; it is not a measured steady state

**Sensor step.** The smallest positive difference between two distinct readings is 0.538 C; there are 44 distinct values, and 43 of the 43 differences between adjacent distinct values are within 0.01 C of a whole multiple of that step. The pre-registered margin of 0.54 C is one step plus 0.002 C, so it amounts to one reading step. The 15 s gaps of 0.275 C (fit on R1) and 0.045 C (fit on R2) are each smaller than one step, and a gap smaller than one reading step is not a gap; this agrees with the verdict "no difference claimed" at 15 s, which is unchanged. No other verdict changes: the smallest gap at the longer horizons is 0.675 C (30 s, fit on R2).

**What the traces show.** Repeat 2 reached the highest readings although its measured CPU was lower than repeat 1's in all four holds (cpu100: 96.731 against 98.462, section 2); that is not examined here.

1. Two timescales are visible in these traces: a fast one of roughly 20 s (cpu100_r1 reads 63.914 C at 10 s and 65.528 C at 20 s; cpu100_r2 reads 64.452 C and 66.066 C) and a slower continued rise (cpu100_r1 goes from 65.528 C at 20 s to 69.832 C at 90 s; cpu100_r2 from 66.066 C at 20 s to 70.370 C at 87 s, the last reading inside the hold), with the slopes in the table above.
2. The single-timescale model captures only the fast one, and therefore sits below the highest readings: its levels of 68.410, 69.348 and 68.879 C are below the highest reading of 70.908 C, and 27, 13 and 19 readings lie at or above them.
3. The 90 s holds cannot show where the slow rise ends, so no steady state at full load can be stated from this run. The remark in section 5 that the fitted tau (20 s) is shorter than a hold refers to the fast part only.
4. Consequently the model cannot answer whether the Pi would reach 75.0 C under a longer full-load run, and any "no" it implies is a property of the model form (a single timescale levels off at its plateau by construction), not of the Pi. The highest reading in the data is 70.908 C, so 75.0 C is an extrapolation.
5. Answering that would need a long hold at full load, which was not done; no decision to do it has been made.
6. What physical parts cause the slow component is not examined here; the two timescales are described, not explained.
