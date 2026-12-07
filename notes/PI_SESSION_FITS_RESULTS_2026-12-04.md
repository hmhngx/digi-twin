# Pi twin session fits: results of the one registered run

**EXPLORATORY. Per-session fits of the C1 form and leave-one-session-out refits on the three existing sessions, rules registered in notes/PI_PHASE1_PREREG_2026-12-04.md (section 3). None of the three sessions is blind. No electrical-draw measurement exists on a Pi 3 B+.**

## 0. What was run

- registration note `notes/PI_PHASE1_PREREG_2026-12-04.md`, sha256 (LF) `3e2171d383df463ccbd9c77f7e0b270685678c615f4a844d5f28833a875a4e34`
- tool sha256 (LF) `8a5b25115da4595b048becbb106f0feabee409269683ec50b7ab9b13c773eaf9`
- helper files, sha256 (LF): `fit_pi_temp_model_v1.py` `f0e8cbcee76ad5042b5adbe7db1d82133f473194be72f620ec5ff3531c44c597`; `eval_pi_v0_baseline.py` `aa2cf0cc55d75875ad7c53c7f1acf3050c9ca66e1759c4a3451031aa59e11589`; `score_pi_apps_session.py` `c44dcc96f2c44ce28bcfdde34f8ea7f5d4fbcd96767d9bbda5ef4caa826d0b98`; `fit_pi_thermal_formula.py` `9b425a717b2b4f91805b4d2ab4e237d30c315c007abe1fd415e38fcd0e05fee7`; `pi_interval_stats.py` `810a2767c1a74533c53f9fd25d2404b23a7901861b54bb9470e3318897b7dc17`
- run date, as typed on the command line: 2026-12-06. The file names keep the registered date 2026-12-04.
- grid of time constants (s): 10, 15, 20, 30, 45, 60, 90, 120, 180, 240, 360, 480, 720, 1080, 1620, 2400; horizons (s): 15, 30, 60, 120, 240, 300; the target is the nearest reading within 1.5 s
- bootstrap: 1000 resamples of whole blocks, seed 20261204, 5th and 95th percentile

| input | name | sha256 (LF) |
|---|---|---|
| design_note | notes/PI_NEXT_VALUE_EVAL_DESIGN_2026-11-20.md | `eb26c3db9b19fd25f923338a70ad312fa6acb6ee291ec9950a82678bc232ffae` |
| v0 | notes/PI_MODEL_V0_FROZEN_2026-11-08.json | `d0e9890dd93e8a3d2a839e17349589bbef30bcc663d4d2534639e54578f200ce` |
| v1 | notes/PI_MODEL_V1_CANDIDATE_2026-11-14.json | `fbda9d6900f70b35b11ab4720ae02eaf6f55b13ce82ada4f9dda27a161cfd7bd` |
| run1_receiver | receiver_20261030T051323Z.jsonl | `80542581cbc3ff3f621c8df9861c24d6a213cab699f1304fd23da077989e4104` |
| run1_phases | stimulus_pred1.jsonl | `feaea8fbe9d2805e4b57121eeb40db73ecfb6d09ec8afeb403ca301ae3278386` |
| monday_receiver | receiver_20261110T030822Z.jsonl | `bee5ec9d6a6ffb2f231151473365ead30a95197f8e04c7e721382f03c20ebdc0` |
| monday_phases | apps_session_2.jsonl | `eec7a6aab6343fc5a978f38d59ff893fb0e16fc645f7672a82e99fe12a10dc95` |
| saturday_logger | thu_logger.jsonl | `6da284e448cafc9f72de671da4eae698102736a797b2af90b535c831f8bd842d` |
| saturday_events | thu_events.jsonl | `7019462b3def2584166fd0d0b681a8c73956a6032e1c58ee399c5ea5d756d184` |
| stored_interval | notes/PI_INTERVAL_CURVE_RESULTS_2026-12-04.json | `8223201e8821c582bf0664a411978179e73efad7667e7281e99cabe51af21c4b` |

Reader checks: passed.
- R1, pooled fit of run 1 and Monday against the stored candidate: 10902 pairs (run1_2026-10-30 3711, apps_session2_2026-11-10 7191), tau 60 s, largest absolute difference of a and b 0, 16 profile points.
- R2, eligible origins at one reading ahead: run1 660 (registered 660), monday 1240 (registered 1240), saturday 2597 (registered 2597)
- R3, fold (i) from the stored interval results: 132 values reproduced to 9 decimals.

## 1. Limits

None of the three sessions is blind. This is a model fit on sessions that were already seen, and it changes no existing model; nothing fitted here is saved or used elsewhere.

- Overlapping pairs are not independent, so no p-value is computed. The bootstrap ranges resample whole blocks and are a rough range, not a test. The windows of the pairs are up to 300 s long and cross block boundaries, so every range is too narrow.
- The sensor step is 0.538 C; differences below one step cannot be seen.
- Pairs are pooled for a fit only inside a fold; no pair joins two sessions.
- Labels used: stable, not stable, NOT DECIDABLE (QW-3) and "k of 3 folds", NOT EVALUABLE (QW-4). No cause is stated.

## 2. QW-3: one fit per session

### run 1 (2026-10-30)

- pairs: 3711; skipped: no_target 20, target_outside_fold 235, no_load 0; memory series: memory readings of the file
- best fit: tau 30 s, a = 51.5452 C, b = 0.18223 C per percent CPU; b refitted at zero: no; edge: none
- sum of squared misses 16216.109 (sum of the squared residuals 16216.109)

Profile: the sum of squared misses at each time constant (one row per grid value).

| tau (s) | sum of squared misses | mark |
|---|---|---|
| 10 | 21433.654 |  |
| 15 | 18805.921 |  |
| 20 | 17345.511 |  |
| 30 | 16216.109 | best |
| 45 | 16489.563 |  |
| 60 | 17762.439 |  |
| 90 | 21561.082 |  |
| 120 | 26042.230 |  |
| 180 | 35221.221 |  |
| 240 | 43566.880 |  |
| 360 | 56828.924 |  |
| 480 | 66382.049 |  |
| 720 | 78798.070 |  |
| 1080 | 89156.418 |  |
| 1620 | 97209.539 |  |
| 2400 | 103013.599 |  |

Best three time constants and the steady value a + 100 b at 100 percent CPU of each (each with its own a and b); spread 1.849 C. No label is attached.

| tau (s) | sum of squared misses | a | b | b at zero | steady value at 100 percent CPU |
|---|---|---|---|---|---|
| 30 | 16216.109 | 51.5452 | 0.18223 | no | 69.768 |
| 45 | 16489.563 | 51.2468 | 0.19543 | no | 70.789 |
| 20 | 17345.511 | 51.7835 | 0.17156 | no | 68.940 |

Block bootstrap (29 blocks, 1000 resamples used of 1000, 0 skipped; pairs before the first block 0): windows of up to 300 s cross block boundaries, so the range is too narrow.

| quantity | 5th percentile | 95th percentile |
|---|---|---|
| a (C) | 50.3394 | 52.9837 |
| b (C per percent CPU) | 0.15791 | 0.21454 |
| best tau (s) | 20.0 | 60.0 |

Resamples with the best tau at each grid value: 10: 0, 15: 32, 20: 231, 30: 404, 45: 265, 60: 68, 90: 0, 120: 0, 180: 0, 240: 0, 360: 0, 480: 0, 720: 0, 1080: 0, 1620: 0, 2400: 0. On the first edge: 0; on the last edge: 0; with b refitted at zero: 0.

### Monday (2026-11-09, second attempt)

- pairs: 7191; skipped: no_target 0, target_outside_fold 255, no_load 0; memory series: memory readings of the file
- best fit: tau 45 s, a = 53.1849 C, b = 0.21978 C per percent CPU; b refitted at zero: no; edge: none
- sum of squared misses 19383.977 (sum of the squared residuals 19383.977)

Profile: the sum of squared misses at each time constant (one row per grid value).

| tau (s) | sum of squared misses | mark |
|---|---|---|
| 10 | 41572.368 |  |
| 15 | 34151.334 |  |
| 20 | 28897.362 |  |
| 30 | 22654.163 |  |
| 45 | 19383.977 | best |
| 60 | 19917.910 |  |
| 90 | 26025.957 |  |
| 120 | 34753.032 |  |
| 180 | 53383.144 |  |
| 240 | 70345.809 |  |
| 360 | 97048.279 |  |
| 480 | 116095.906 |  |
| 720 | 140659.008 |  |
| 1080 | 161013.613 |  |
| 1620 | 176765.517 |  |
| 2400 | 188083.420 |  |

Best three time constants and the steady value a + 100 b at 100 percent CPU of each (each with its own a and b); spread 1.051 C. No label is attached.

| tau (s) | sum of squared misses | a | b | b at zero | steady value at 100 percent CPU |
|---|---|---|---|---|---|
| 45 | 19383.977 | 53.1849 | 0.21978 | no | 75.163 |
| 60 | 19917.910 | 52.9774 | 0.22682 | no | 75.659 |
| 30 | 22654.163 | 53.4156 | 0.21192 | no | 74.608 |

Block bootstrap (15 blocks, 1000 resamples used of 1000, 0 skipped; pairs before the first block 0): windows of up to 300 s cross block boundaries, so the range is too narrow.

| quantity | 5th percentile | 95th percentile |
|---|---|---|
| a (C) | 52.4775 | 53.9721 |
| b (C per percent CPU) | 0.20651 | 0.23673 |
| best tau (s) | 30.0 | 60.0 |

Resamples with the best tau at each grid value: 10: 0, 15: 0, 20: 1, 30: 51, 45: 703, 60: 244, 90: 1, 120: 0, 180: 0, 240: 0, 360: 0, 480: 0, 720: 0, 1080: 0, 1620: 0, 2400: 0. On the first edge: 0; on the last edge: 0; with b refitted at zero: 0.

### Saturday trial set (14 Nov)

- pairs: 15333; skipped: no_target 78, target_outside_fold 177, no_load 0; memory series: memory readings of the file
- best fit: tau 60 s, a = 48.2080 C, b = 0.31725 C per percent CPU; b refitted at zero: no; edge: none
- sum of squared misses 14492.989 (sum of the squared residuals 14492.989)

Profile: the sum of squared misses at each time constant (one row per grid value).

| tau (s) | sum of squared misses | mark |
|---|---|---|
| 10 | 27469.970 |  |
| 15 | 23524.568 |  |
| 20 | 20638.337 |  |
| 30 | 16997.456 |  |
| 45 | 14694.378 |  |
| 60 | 14492.989 | best |
| 90 | 17177.522 |  |
| 120 | 21701.024 |  |
| 180 | 32063.196 |  |
| 240 | 41856.378 |  |
| 360 | 57593.246 |  |
| 480 | 68954.434 |  |
| 720 | 83705.683 |  |
| 1080 | 95988.214 |  |
| 1620 | 105519.965 |  |
| 2400 | 112380.123 |  |

Best three time constants and the steady value a + 100 b at 100 percent CPU of each (each with its own a and b); spread 2.492 C. No label is attached.

| tau (s) | sum of squared misses | a | b | b at zero | steady value at 100 percent CPU |
|---|---|---|---|---|---|
| 60 | 14492.989 | 48.2080 | 0.31725 | no | 79.933 |
| 45 | 14694.378 | 48.2937 | 0.30436 | no | 78.729 |
| 30 | 16997.456 | 48.3849 | 0.29056 | no | 77.441 |

Block bootstrap (11 blocks, 1000 resamples used of 1000, 0 skipped; pairs before the first block 0): windows of up to 300 s cross block boundaries, so the range is too narrow.

| quantity | 5th percentile | 95th percentile |
|---|---|---|
| a (C) | 48.0977 | 48.3624 |
| b (C per percent CPU) | 0.27449 | 0.35789 |
| best tau (s) | 45.0 | 60.0 |

Resamples with the best tau at each grid value: 10: 0, 15: 0, 20: 0, 30: 15, 45: 393, 60: 592, 90: 0, 120: 0, 180: 0, 240: 0, 360: 0, 480: 0, 720: 0, 1080: 0, 1620: 0, 2400: 0. On the first edge: 0; on the last edge: 0; with b refitted at zero: 0.

### Decisions for the three pairs of sessions

| pair | best taus (s) | ratio larger / smaller | edge | tau part | difference of a (C) | a part |
|---|---|---|---|---|---|---|
| run1 and monday | 30 and 45 | 1.500 | no | **stable** | 1.640 | **not stable** |
| run1 and saturday | 30 and 60 | 2.000 | no | **NOT DECIDABLE** | 3.337 | **not stable** |
| monday and saturday | 45 and 60 | 1.333 | no | **stable** | 4.977 | **not stable** |

Structure: **not stable** (2 of 6 parts stable, 3 not stable, 1 not decidable).

`b` by session, with no rule: run1 0.18223, monday 0.21978, saturday 0.31725.

Prediction written before the data: `a` will be "not stable" for at least one pair of sessions: met

## 3. QW-4: leave one session out

- Rule (a) skill ratio <= 1.05 at 1 reading ahead, needed in 3 of 3 folds: satisfied in 1 of 3 folds (3 evaluable); rule not met. Per fold: i no, ii yes, iii no.
- Rule (b) skill ratio <= 0.95 at 100 readings ahead, needed in at least 2 of 3 folds: satisfied in 0 of 3 folds (3 evaluable); rule not met. Per fold: i no, ii no, iii no.

High-load origins at one reading ahead (F1:cpu>50, F2:T>=70, either): run1 171, 5, 171; monday 420, 179, 421; saturday 0, 0, 0. A stratum with fewer than 100 origins is not evaluable.

### Fold (i): train on run 1 and Monday, test Saturday

- fit: read from the stored interval results; not refitted
- model: tau 60.000 s, a = 52.1591 C, b = 0.22606 C per percent CPU

- extrapolation listing: **not listed** (training holders of 100 or more high-load origins: run1, monday; training pool holds 592; held-out session holds 0)

Held-out session, all origins (errors in C, prediction minus actual; skill ratio = MAE of the model over MAE of hold-last).

| readings ahead | n | hold-last MAE | model MAE | skill ratio | hold-last RMSE | model RMSE | model bias | model share within one step |
|---|---|---|---|---|---|---|---|---|
| 1 | 2597 | 0.363 | 0.430 | 1.185 | 0.535 | 0.547 | 0.164 | 0.67 |
| 2 | 2596 | 0.372 | 0.502 | 1.349 | 0.580 | 0.639 | 0.320 | 0.68 |
| 3 | 2595 | 0.432 | 0.624 | 1.446 | 0.675 | 0.789 | 0.468 | 0.43 |
| 5 | 2593 | 0.478 | 0.870 | 1.822 | 0.806 | 1.053 | 0.744 | 0.30 |
| 7 | 2591 | 0.550 | 1.134 | 2.060 | 0.959 | 1.329 | 0.993 | 0.18 |
| 10 | 2588 | 0.646 | 1.500 | 2.322 | 1.167 | 1.696 | 1.322 | 0.09 |
| 15 | 2583 | 0.838 | 2.007 | 2.394 | 1.488 | 2.210 | 1.772 | 0.04 |
| 20 | 2578 | 1.022 | 2.411 | 2.358 | 1.790 | 2.628 | 2.121 | 0.03 |
| 30 | 2568 | 1.410 | 2.993 | 2.123 | 2.339 | 3.249 | 2.603 | 0.02 |
| 50 | 2548 | 2.150 | 3.695 | 1.719 | 3.281 | 4.029 | 3.065 | 0.02 |
| 70 | 2528 | 2.842 | 4.165 | 1.465 | 4.071 | 4.572 | 3.227 | 0.02 |
| 100 | 2498 | 3.660 | 4.786 | 1.307 | 4.972 | 5.274 | 3.284 | 0.02 |

### Fold (ii): train on Monday and Saturday, test run 1

- fit: fitted on the two training sessions pooled
- model: tau 90 s, a = 49.0914 C, b = 0.29744 C per percent CPU

- extrapolation listing: **listed as an extrapolation** (training holders of 100 or more high-load origins: monday; training pool holds 421; held-out session holds 171)

Held-out session, all origins (errors in C, prediction minus actual; skill ratio = MAE of the model over MAE of hold-last).

| readings ahead | n | hold-last MAE | model MAE | skill ratio | hold-last RMSE | model RMSE | model bias | model share within one step |
|---|---|---|---|---|---|---|---|---|
| 1 | 660 | 0.460 | 0.480 | 1.044 | 0.794 | 0.773 | 0.011 | 0.67 |
| 2 | 659 | 0.654 | 0.642 | 0.981 | 1.195 | 1.174 | 0.022 | 0.63 |
| 3 | 658 | 0.854 | 0.816 | 0.956 | 1.577 | 1.580 | 0.033 | 0.59 |
| 5 | 656 | 1.242 | 1.209 | 0.974 | 2.222 | 2.321 | 0.053 | 0.49 |
| 7 | 654 | 1.602 | 1.635 | 1.021 | 2.766 | 3.012 | 0.073 | 0.40 |
| 10 | 651 | 2.082 | 2.279 | 1.095 | 3.406 | 3.958 | 0.096 | 0.30 |
| 15 | 646 | 2.605 | 3.020 | 1.159 | 4.051 | 4.968 | 0.137 | 0.22 |
| 20 | 641 | 3.068 | 3.633 | 1.184 | 4.573 | 5.826 | 0.173 | 0.15 |
| 30 | 631 | 3.763 | 4.705 | 1.250 | 5.352 | 7.331 | 0.233 | 0.09 |
| 50 | 611 | 4.811 | 5.258 | 1.093 | 6.343 | 8.330 | 0.309 | 0.09 |
| 70 | 591 | 6.354 | 7.713 | 1.214 | 7.944 | 10.654 | 0.350 | 0.03 |
| 100 | 561 | 7.930 | 9.533 | 1.202 | 9.475 | 12.260 | 0.374 | 0.02 |

### Fold (iii): train on run 1 and Saturday, test Monday

- fit: fitted on the two training sessions pooled
- model: tau 60 s, a = 48.7805 C, b = 0.26141 C per percent CPU

- extrapolation listing: **listed as an extrapolation** (training holders of 100 or more high-load origins: run1; training pool holds 171; held-out session holds 421)

Held-out session, all origins (errors in C, prediction minus actual; skill ratio = MAE of the model over MAE of hold-last).

| readings ahead | n | hold-last MAE | model MAE | skill ratio | hold-last RMSE | model RMSE | model bias | model share within one step |
|---|---|---|---|---|---|---|---|---|
| 1 | 1240 | 0.379 | 0.428 | 1.129 | 0.600 | 0.592 | -0.145 | 0.67 |
| 2 | 1239 | 0.459 | 0.538 | 1.171 | 0.789 | 0.790 | -0.284 | 0.63 |
| 3 | 1238 | 0.539 | 0.660 | 1.226 | 0.999 | 1.023 | -0.416 | 0.53 |
| 5 | 1236 | 0.714 | 0.941 | 1.318 | 1.401 | 1.488 | -0.660 | 0.39 |
| 7 | 1234 | 0.898 | 1.231 | 1.371 | 1.761 | 1.909 | -0.881 | 0.30 |
| 10 | 1231 | 1.185 | 1.640 | 1.383 | 2.260 | 2.502 | -1.175 | 0.25 |
| 15 | 1226 | 1.679 | 2.271 | 1.353 | 2.988 | 3.357 | -1.576 | 0.20 |
| 20 | 1221 | 2.165 | 2.816 | 1.301 | 3.632 | 4.099 | -1.891 | 0.19 |
| 30 | 1211 | 3.113 | 3.757 | 1.207 | 4.768 | 5.354 | -2.333 | 0.16 |
| 50 | 1191 | 4.711 | 5.262 | 1.117 | 6.511 | 7.333 | -2.782 | 0.12 |
| 70 | 1171 | 5.892 | 6.408 | 1.088 | 7.680 | 8.763 | -2.974 | 0.08 |
| 100 | 1141 | 6.801 | 7.741 | 1.138 | 8.649 | 10.197 | -3.128 | 0.04 |

## 4. What could mislead

- QW-3: Saturday has no origin above 50 percent CPU. Saturday's programs average 25 to 28 percent CPU, so `b` is poorly pinned there; run 1 holds last 90 s, so a slow part cannot show; Monday's holds start from different temperatures; error bars from autocorrelated pairs are too small (use the profile and the block bootstrap); the sessions were already used to fit v0 and v1. The tau and the plateau trade off, which is why the whole profile and the best three steady values are listed.
- QW-4: a fold whose training pool holds the only high-load data of the other sessions forces extrapolation; Saturday as training adds almost no high-CPU information. The scheme is held out by construction, not blind: the grid, the form and the metrics were chosen after all three sessions were seen.
- Hazards of the two cards are quoted from the plan note; this tool did not re-check the statements that cite other notes.

## 5. Choices the registration left open (declared)

1. Pins: every helper file of the import chain (the fit tool of model v1, the evaluation tool it loads, the apps scorer, the formula tool, the interval statistics module and, through it, the frozen evaluation tool) and the stored interval results are checked against their SHA-256 (CRLF turned into LF) before anything is imported or read, and the inputs again after the run.
2. Run 1 and Monday are loaded through the fit tool's own loader, so their pairs are the pairs of the stored candidate; Saturday is read with the evaluation tool's logger reader and the fit tool's pair builder.
3. In a training pair the load is the realised CPU, the held series of the recorded readings over the pair; the QW-4 scoring is causal as in the interval tool, with the CPU of the origin held over the whole window.
4. A memory reading must exist at or before the origin, as in the fit tool; if a session file holds no memory reading at all, the CPU series stands in for it (memory does not enter the C1 fit).
5. No limit on the step between readings is applied to training pairs (the registered pair rule has none); the interval tool's step rule applies only to the scored origins.
6. The sum of squared misses is the fit tool's (from the normal equations); at the best tau it is checked against the sum of the squared residuals, and the run stops if they differ by more than 1e-6 in relative terms.
7. The best tau is chosen by the fit tool's rule: the first strictly smaller sum, so the smaller tau wins an exact tie, on the raw numbers.
8. A negative b at a tau is refitted with b = 0 at that tau, as in the fit tool; the flag is kept for the best fit and counted in the bootstrap.
9. The steady value at 100 percent CPU is a + 100 b for each of the best three taus, each with its own a and b; the spread is listed and no label is attached to it.
10. The edge flag (best tau at 10 s or 2400 s) is also reported for the fold fits and counted per bootstrap resample.
11. Blocks are those of the evaluation tool (29, 15 and 11); a pair belongs to the block that holds its origin time; pairs before the first block are left out and counted. The windows of the pairs are up to 300 s long and cross block boundaries, so the bootstrap range is too narrow.
12. Each resample draws as many blocks as the session has, with replacement, from a fresh generator seeded with 20261204, with the same draws for every tau; each resample is refitted at every tau from the sum of the per-block sufficient statistics, which equals a refit on the duplicated pairs.
13. A resample with fewer than 3 pairs, or with a singular fit at every tau, is skipped and counted.
14. Percentiles use the interval tool's rule (position p times n minus 1, linear interpolation); the number of resamples at each grid value and at the two edges is listed.
15. The tau ratio is compared in whole numbers (2 times the larger tau <= 3 times the smaller for stable; larger > 2 times the smaller for not stable; a ratio of exactly 2 is NOT DECIDABLE); a tau on either edge makes the tau part NOT DECIDABLE; the differences of a are compared after rounding to 9 decimals.
16. The prediction counts as met only if at least one pair's a part is labelled not stable; NOT DECIDABLE does not meet it.
17. Fold (i) is read from the stored interval results (all origins, the v1 columns, no refit) and recomputed with this tool's scoring path; the run stops if n, MAE, RMSE, bias, the share within one step or the skill ratio differ at 9 decimals.
18. Folds (ii) and (iii) are scored with the interval tool's origins and cell metrics, the fitted model standing in the slot of v1; only the all-origins cell is shown, with no strata and no bootstrap, and hold-last is scored on the same origins.
19. Rule (a) is the ratio rounded to 9 decimals <= 1.05 and rule (b) is <= 0.95 (the interval tool's class labels are not used, because they call a ratio of exactly 1.05 a loss); a cell with fewer than 100 origins is NOT EVALUABLE and is not counted as satisfied; each rule is printed as k of 3 with the number of evaluable folds.
20. Extrapolation listing: a fold is listed if only one of its two training sessions holds 100 or more high-load origins at one reading ahead (origins in F1:cpu>50 or F2:T>=70, each counted once), or if the held-out session holds 100 or more of them where the whole training pool holds fewer than 100; the counts of each stratum are printed; it is a label only and changes no count of k of 3.
21. Reader checks that stop the run without output (exit 3): the pooled fit of run 1 and Monday reproduces the stored candidate C1; the eligible origins at one reading ahead are 660, 1240 and 2597; fold (i) is reproduced from the stored interval results.
22. The run date is the one typed on the command line (no clock is read); the file names keep the registered date 2026-12-04.

Nothing was tuned; this file states the registered labels and no cause.

Amendments: none.
