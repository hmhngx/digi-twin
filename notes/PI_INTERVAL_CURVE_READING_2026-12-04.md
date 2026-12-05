# Pi twin interval curve: a plain-words reading of the one registered run

**EXPLORATORY. A reading of the interval curve of the three existing sessions; rules registered in notes/PI_PHASE1_PREREG_2026-12-04.md (section 2). None of the three sessions is blind. No electrical-draw measurement exists on a Pi 3 B+. This note says what the results are consistent or not with, and states no cause.**

## 1. What this note is

- It reads two files and adds no new computation: `notes/PI_INTERVAL_CURVE_RESULTS_2026-12-04.md` (sha256 LF `45085c3af3ea2a74e893d9f9ca8ff2a14036c77370392e941ea25b4083aa5e91`) and `notes/PI_INTERVAL_CURVE_RESULTS_2026-12-04.json` (sha256 LF `8223201e8821c582bf0664a411978179e73efad7667e7281e99cabe51af21c4b`). They were written by one run of the tool `scripts/eval_pi_interval_curve.py` (sha256 LF `fadec13595f921d31f0fd14cbbffeaa0a318cf651c37dfe061510b8c4922103a`).
- Every number below is copied from the results markdown or from the results JSON. A number that is only in the JSON is marked "(JSON)". A count such as "9 of 12 intervals" is a count of the interval labels in those files.
- The tool ran once. Nothing was tuned and nothing was run again.

## 2. The words used

- **Interval**: readings ahead; one reading is about 3 s. The 12 tested intervals are 1, 2, 3, 5, 7, 10, 15, 20, 30, 50, 70 and 100.
- **Error**: prediction minus actual temperature, in C. **MAE**: the mean of the absolute errors. **Bias**: the mean of the signed errors; a positive bias means the predictions are above the actual temperature on average.
- **Hold-last**: predicts that the temperature stays at the value it had at the origin. It is the reference.
- **Skill ratio**: the MAE of a model divided by the MAE of hold-last, over all origins (F0). Below 1 the model misses by less than hold-last.
- **beats**: at least 100 origins and a skill ratio of 0.95 or less. **loses**: a skill ratio of 1.05 or more. **no clear difference**: anything in between.
- **Sensor step**: 0.538 C. Differences below one step cannot be seen.
- **Labels of the registration**: CONSISTENT WITH, INCONSISTENT WITH, NOT DECIDABLE. A cell with fewer than 100 origins is not evaluable and gets no class.
- **Sessions**: run 1 (2026-10-30), Monday (2026-11-09, second attempt) and the Saturday trial set (14 Nov). Sessions are never pooled. "k of 3" counts sessions; it is not a probability.

| session | hold-last | v0 | v1 |
|---|---|---|---|
| run 1 | reference | in-sample | in-sample |
| Monday | reference | out-of-sample | in-sample |
| Saturday | reference | out-of-sample | out-of-sample |

## 3. The run passed its own check

Before any statement was made, the tool compared its numbers with the stored results of 2026-11-20. Pairs at one reading ahead: run 1 660, Monday 1240, Saturday 2597, equal to the registered counts. 780 stored cells were reproduced to 9 decimals, with the largest absolute difference 0. 360 stored cells (strata F3, F4b:first60s and F4b:later) are not computed by this tool and were not checked. The stored numbers exist only for the intervals 1, 5, 20 and 100; the other eight intervals have no stored real numbers to compare with.

## 4. The answers at a glance

| card | statement | v0 | v1 |
|---|---|---|---|
| QI-1 | The model overtakes hold-last as the interval grows | NOT DECIDABLE | INCONSISTENT WITH |
| QI-2 | Error growth with the interval is mostly load-limited | NOT DECIDABLE | CONSISTENT WITH |
| QI-3 | The lean has the same sign in all sessions | INCONSISTENT WITH | INCONSISTENT WITH |
| QI-5 | The miss depends on CPU level | NOT DECIDABLE | NOT DECIDABLE |
| QI-5 | The miss depends on starting temperature | NOT DECIDABLE | NOT DECIDABLE |

QI-4 has no class: hold-last's F0 MAE first reaches one sensor step (0.538 C) at 2 readings ahead in run 1, 3 in Monday and 7 in Saturday.

## 5. Card by card

### QI-1: does the model overtake hold-last as the interval grows

**The rule.** A model has a crossover in a session if, from some tested interval on, it beats hold-last at every longer tested interval, with at least 3 tested intervals from there on. The statement is CONSISTENT WITH if a crossover exists in at least 2 of 3 sessions for that model, INCONSISTENT WITH if in none, and NOT DECIDABLE otherwise.

**v0: NOT DECIDABLE** (a crossover exists in 1 of 3 sessions).
- Run 1: v0 loses at 1, 2, 3, 5, 7, 10, 15, 20 and 30 readings ahead and beats at 50, 70 and 100 (skill ratios 0.846, 0.856, 0.806). The crossover is 50.
- Monday: v0 loses at the same nine intervals. It beats at 70 and 100 (0.889, 0.909); at 50 the ratio is 0.958, no clear difference. Two intervals from 70 on are fewer than the three the rule needs, so there is no crossover.
- Saturday: v0 loses at all 12 intervals (1.716 at 1 reading, 1.299 at 100).

**v1: INCONSISTENT WITH** (a crossover exists in 0 of 3 sessions).
- Run 1: v1 beats only at 50 (0.889). At 70 and 100 the ratios are 0.988 and 0.951, no clear difference.
- Monday: v1 beats at 30, 50 and 70 (0.923, 0.909, 0.912). At 100 the ratio is 0.976, no clear difference, so it does not beat at every longer interval.
- Saturday: v1 loses at all 12 intervals (1.185 at 1 reading, 1.307 at 100).

**At one reading ahead** both models lose in all three sessions. Skill ratios for run 1, Monday and Saturday: v0 1.194, 1.454, 1.716; v1 1.059, 1.059, 1.185.

**Rough ranges** (5th to 95th percentile of a block bootstrap, a range and not a test; too narrow at 20 readings or more) for the skill ratio at 100 readings ahead, v0: run 1 [0.69 to 0.93], Monday [0.76 to 1.09], Saturday [1.09 to 1.53].

### QI-2: is the error growth mostly load-limited

**The rule.** For each model, session and interval, the oracle variant is the same model given the CPU actually realised during the interval. That information is not available at prediction time, so the oracle is descriptive only. The **removed share** is the part of the model's own MAE that the oracle removes. The **leftover ratio** is the oracle's MAE divided by hold-last's MAE. The label is **load-limited** if the removed share is 0.5 or more and the leftover ratio is 0.95 or less; **formula-limited** if the removed share is below 0.25 or the leftover ratio is 1.05 or more; **mixed** otherwise. The statement is CONSISTENT WITH if the label is load-limited at at least 3 of the 4 longest intervals (30, 50, 70, 100) in at least 2 sessions, INCONSISTENT WITH if it is formula-limited at those intervals in at least 2 sessions, and NOT DECIDABLE otherwise. The label names come from the rule; they are not a finding about what limits the Pi.

Labels at 30, 50, 70 and 100 readings ahead:

| session | v0 | v1 |
|---|---|---|
| run 1 | load-limited, load-limited, load-limited, load-limited | load-limited, load-limited, load-limited, load-limited |
| Monday | formula-limited, mixed, mixed, load-limited | mixed, load-limited, load-limited, load-limited |
| Saturday | formula-limited, formula-limited, formula-limited, formula-limited | formula-limited, formula-limited, formula-limited, mixed |

- **v0: NOT DECIDABLE.** Mostly load-limited in 1 of 3 sessions (run 1), mostly formula-limited in 1 of 3 (Saturday). Neither reaches 2 sessions.
- **v1: CONSISTENT WITH.** Mostly load-limited in 2 of 3 sessions (run 1 at 4 of 4 intervals, Monday at 3 of 4), mostly formula-limited in 1 of 3 (Saturday, 3 of 4).
- At 100 readings ahead (removed share / leftover ratio), v0: run 1 0.75 / 0.204, Monday 0.57 / 0.393, Saturday 0.22 / 1.014. v1: run 1 0.76 / 0.233, Monday 0.76 / 0.232, Saturday 0.29 / 0.927.
- A formula-limited label does not say which part of the formula is responsible.

### QI-3: does the lean have the same sign in all sessions

**The rule.** The statement is INCONSISTENT WITH if the sign of the F0 bias of a model differs between two sessions at the same interval, at at least 3 of the 12 intervals; otherwise CONSISTENT WITH.

**v0 and v1: INCONSISTENT WITH.** The sign differs at 12 of 12 intervals for both models. At every one of the 12 intervals, for both models, the bias is positive in run 1, negative in Monday and positive in Saturday (JSON).

F0 bias in C at 1 reading and at 100 readings ahead:

| session | v0 at 1 | v0 at 100 | v1 at 1 | v1 at 100 |
|---|---|---|---|---|
| run 1 | 0.144 | 0.464 | 0.088 | 1.541 |
| Monday | -0.280 | -2.484 | -0.034 | -0.954 |
| Saturday | 0.503 | 3.537 | 0.164 | 3.284 |

**Lean against scatter** (lean share of 0.5 or more is lean-dominated, 0.2 or less scatter-dominated, otherwise mixed), F0, by the number of intervals out of 12:
- run 1, v0 and v1: scatter-dominated at all 12.
- Monday, v0: scatter-dominated at 1, 30, 50, 70 and 100; mixed at 2, 3, 5, 7, 10, 15 and 20. Monday, v1: scatter-dominated at all 12.
- Saturday, v0: lean-dominated at 2, 3, 5, 7, 10, 15, 20, 30, 50 and 70; mixed at 1 and 100. Saturday, v1: scatter-dominated at 1; mixed at 2, 3, 5, 70 and 100; lean-dominated at 7, 10, 15, 20, 30 and 50.

The split into lean and scatter is a description, not two separate causes. The labels for the idle and the cooling regimes (F5) are in the results markdown, section 3.

### QI-4: hold-last against one sensor step

There is no class beyond "step-limited" (hold-last's F0 MAE below 0.538 C).

| session | step-limited at | first interval with MAE of 0.538 C or more | MAE just before / at that interval |
|---|---|---|---|
| run 1 | 1 | 2 | 0.460 / 0.654 |
| Monday | 1, 2 | 3 | 0.459 / 0.539 |
| Saturday | 1, 2, 3, 5 | 7 | 0.478 / 0.550 |

Hold-last's F0 MAE at 100 readings ahead is 7.930 (run 1), 6.801 (Monday) and 3.660 (Saturday). The step limits what can be seen at short intervals; it does not account for misses of several C. How much of the error is quantisation is NOT DECIDABLE here: the continuous truth is not observed.

### QI-5: does the miss depend on CPU level or on starting temperature

**The rule.** Only run 1 and Monday are compared. For each model, an interval is counted only where every band reaches 100 origins in both sessions; at a counted interval the ranking of the band skill ratios (lowest to highest) is compared between the two sessions for the same model. The statement is CONSISTENT WITH if the ranking is the same at at least half of the counted intervals, and NOT DECIDABLE otherwise. This card has no INCONSISTENT WITH class.

- **CPU level, v0 and v1: NOT DECIDABLE, 0 of 0 counted intervals.** The three CPU bands are at most 5 percent, above 5 up to 50 percent, and above 50 percent. At one reading ahead run 1 has 74 origins in the band above 5 up to 50 percent, fewer than 100, and Monday has 305 (JSON). For every one of the 12 intervals the JSON lists only the bands at most 5 percent and above 50 percent as reaching 100 origins in both sessions, so no interval was counted.
- **Starting temperature, v0: NOT DECIDABLE.** The bands below 50 C, 50 to 60 C and 60 to 70 C were used at every interval (JSON). The ranking is the same in run 1 and Monday at 2 of 12 counted intervals (30 and 100). Half of 12 would be 6.
- **Starting temperature, v1: NOT DECIDABLE.** The ranking is the same at 5 of 12 counted intervals (2, 3, 5, 7 and 10).

**Model-worse strata** (at least 100 origins and a skill ratio of 1.05 or more for both models). For F0 (all origins): run 1 at 1, 7, 10, 15, 20 and 30 readings ahead; Monday at 1; Saturday at all 12. The list for every stratum is in the results markdown, section 2.

## 6. What to keep in mind

1. **None of the three sessions is blind.** The Saturday data were opened by the Phase 1 benchmark, and run 1 and Monday are the fitting data of v1 (and run 1 of v0). The only session where v1 is out-of-sample is Saturday, where v1 loses at all 12 intervals.
2. **No p-value.** Neighbouring origins overlap and are not independent. The bootstrap ranges are rough, and at 20 readings or more they are too narrow: the windows cross block boundaries.
3. **Few origins in some strata.** At one reading ahead the origins at 70 C or above number 5 in run 1, 179 in Monday and 0 in Saturday (results markdown, section 1). Saturday has no origin above 50 percent CPU. A stratum with fewer than 100 origins is not evaluable.
4. **Hold-last's own bias at long intervals** (JSON, F0 at 100 readings ahead): -0.835 in run 1, -0.828 in Monday and -0.031 in Saturday. A negative value means the temperature was higher at the end of the window than at its start on average. The registered caution is that a model whose bias is on the warm side can look better at a long interval through its bias alone. The model biases at 100 readings are on the warm side in run 1 (0.464 and 1.541) and on the cold side in Monday (-2.484 and -0.954). This note draws no conclusion from these numbers.
5. **Strata move together.** CPU band, starting temperature and time since a load change overlap in time, so a stratum result is not a clean comparison of one factor.
6. **The oracle is not a forecast.** It uses the CPU realised in the interval.
7. **Only the F0 tables, the decisions and the block ratios are in the results markdown.** Every other stratum, the natural-change quantiles and the counts and MAEs of every block are in the JSON.
8. **No cause is stated.** The results are consistent or not with the registered statements; they do not say why.

## 7. Where to look

- Results markdown: section 0 (inputs, reader check), section 1 (roles and limits), section 2 (the decisions), section 3 (the tables by session), section 4 (what could mislead).
- Results JSON: `decisions.QI-1` to `decisions.QI-5`, `sessions.<session>.intervals.<interval>.cells.<stratum>`, `sessions.<session>.classes`, `reader_check`.
