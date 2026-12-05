# Pi twin interval curve: results of the one registered run

**EXPLORATORY. Interval curve of the three existing sessions, rules registered in notes/PI_PHASE1_PREREG_2026-12-04.md (section 2). None of the three sessions is blind. No electrical-draw measurement exists on a Pi 3 B+.**

## 0. What was run

- registration note `notes/PI_PHASE1_PREREG_2026-12-04.md`, sha256 (LF) `3e2171d383df463ccbd9c77f7e0b270685678c615f4a844d5f28833a875a4e34`
- tool sha256 (LF) `fadec13595f921d31f0fd14cbbffeaa0a318cf651c37dfe061510b8c4922103a`; statistics module sha256 (LF) `810a2767c1a74533c53f9fd25d2404b23a7901861b54bb9470e3318897b7dc17`
- run date, as typed on the command line: 2026-12-04. The names of the output files keep the registered date 2026-12-04.
- grid of intervals, in readings ahead (one reading is about 3 s): 1, 2, 3, 5, 7, 10, 15, 20, 30, 50, 70, 100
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
| stored | notes/PI_NEXT_VALUE_EVAL_RESULTS_2026-11-20.json | `82583e668d0f54499cb3acf2a04c62d7f85800881541516f0065d9c6d4107b0f` |

Reader check (section 2.3): passed. Pairs at one reading: run1 660 (registered 660), monday 1240 (registered 1240), saturday 2597 (registered 2597).
780 stored cells reproduced to 9 decimals (largest absolute difference 0); 360 stored cells of the strata F3:down, F3:flat, F3:none, F3:up, F4b:first60s, F4b:later are not computed by this tool and were not checked.

## 1. Roles and limits

None of the three sessions is blind. The Saturday data were opened by the Phase 1 benchmark; run 1 and Monday are the fitting data of v1 and, for run 1, of v0.

| session | hold-last | v0 | v1 |
|---|---|---|---|
| run 1 (2026-10-30) | reference | in-sample | in-sample |
| Monday (2026-11-09, second attempt) | reference | out-of-sample | in-sample |
| Saturday trial set (14 Nov) | reference | out-of-sample | out-of-sample |

- Sessions are never pooled. All rules are applied session by session and then counted as "k of 3 sessions"; a count is not a probability.
- Overlapping origins are not independent, so no p-value is computed. The bootstrap ranges resample whole blocks and are a rough range, not a test. For intervals of 20 readings or more the windows of an origin cross block boundaries, so the range is too narrow.
- The sensor step is 0.538 C; differences below one step cannot be seen.
- Saturday has no origin above 50 percent CPU.
- At one reading ahead the origins at 70 C or above number: run 1 5, Monday 179, Saturday 0. A stratum with fewer than 100 origins is not evaluable.
- The oracle variants (each model given the CPU realised in the interval) are descriptive only: each uses information not available at prediction time.
- Labels used: CONSISTENT WITH, INCONSISTENT WITH, NOT DECIDABLE (section 2.4). A cell with fewer than 100 origins is not evaluable and gets no class.

## 2. Decisions of the registered rules

### QI-1: "The model overtakes hold-last as the interval grows"

- v0: **NOT DECIDABLE** (a crossover exists in 1 of 3 sessions; crossover interval by session: run1 50, monday n/a, saturday n/a)
- v1: **INCONSISTENT WITH** (a crossover exists in 0 of 3 sessions; crossover interval by session: run1 n/a, monday n/a, saturday n/a)

### QI-2: "Error growth with the interval is mostly load-limited" (intervals 30, 50, 70, 100)

- v0: **NOT DECIDABLE** (mostly load-limited in 1 of 3 sessions, mostly formula-limited in 1 of 3 sessions; load-limited / formula-limited intervals of 4: run1 4 / 0, monday 1 / 1, saturday 0 / 4)
- v1: **CONSISTENT WITH** (mostly load-limited in 2 of 3 sessions, mostly formula-limited in 1 of 3 sessions; load-limited / formula-limited intervals of 4: run1 4 / 0, monday 3 / 0, saturday 0 / 3)

### QI-3: "The lean has the same sign in all sessions"

- v0: **INCONSISTENT WITH** (the sign of the F0 bias differs between sessions at 12 of 12 intervals: 1, 2, 3, 5, 7, 10, 15, 20, 30, 50, 70, 100)
- v1: **INCONSISTENT WITH** (the sign of the F0 bias differs between sessions at 12 of 12 intervals: 1, 2, 3, 5, 7, 10, 15, 20, 30, 50, 70, 100)

### QI-4: Hold-last's F0 MAE against one sensor step (0.538 C)

- first interval at which hold-last's MAE reaches 0.538 C: run1 2, monday 3, saturday 7

### QI-5: "The miss depends on CPU level" and "The miss depends on starting temperature"

- v0, CPU bands: **NOT DECIDABLE** (the ranking is the same in run 1 and Monday at 0 of 0 counted intervals; counted: none; same: none)
- v1, CPU bands: **NOT DECIDABLE** (the ranking is the same in run 1 and Monday at 0 of 0 counted intervals; counted: none; same: none)
- v0, temperature bands: **NOT DECIDABLE** (the ranking is the same in run 1 and Monday at 2 of 12 counted intervals; counted: 1, 2, 3, 5, 7, 10, 15, 20, 30, 50, 70, 100; same: 30, 100)
- v1, temperature bands: **NOT DECIDABLE** (the ranking is the same in run 1 and Monday at 5 of 12 counted intervals; counted: 1, 2, 3, 5, 7, 10, 15, 20, 30, 50, 70, 100; same: 2, 3, 5, 7, 10)

Model-worse strata (n of at least 100 and a skill ratio of at least 1.05 for both models), by session and stratum, with the intervals:

- run 1 (2026-10-30): F0:all: 1, 7, 10, 15, 20, 30; F1:cpu<=5: 10, 15; F1:cpu>50: 30, 70, 100; F1:cpu>5: 1, 5, 7, 10; F2:T<50: 1, 2, 3, 5, 7, 10, 15, 20, 30, 50; F2:50<=T<60: 1, 10; F2:60<=T<70: 30; F4a:first60s: 30; F4a:later: 1, 2, 3, 5, 7, 10, 15, 20, 50; F5:idle_regime: 1, 2, 3, 5, 7, 10, 15, 20, 30, 50
- Monday (2026-11-09, second attempt): F0:all: 1; F1:cpu<=5: 1; F2:T<50: 1, 2, 3, 5, 7, 10, 15, 20, 30; F2:T>=70: 1, 2, 3, 5; F4a:first60s: 100; F4a:later: 1, 2, 3, 5, 7, 10, 15, 20; F5:idle_regime: 1, 2, 3, 5, 7, 10, 15, 20, 30; F5:cooling_regime: 1, 50, 70, 100
- Saturday trial set (14 Nov): F0:all: 1, 2, 3, 5, 7, 10, 15, 20, 30, 50, 70, 100; F1:cpu<=5: 1, 2, 3, 5, 7, 10, 15, 20, 30, 50, 70, 100; F1:5<cpu<=50: 1, 2, 3, 5, 7, 10, 15, 20, 30, 100; F1:cpu>5: 1, 2, 3, 5, 7, 10, 15, 20, 30, 100; F2:T<50: 1, 2, 3, 5, 7, 10, 15, 20, 30, 50, 70, 100; F2:50<=T<60: 1, 2, 3, 5, 7, 10, 15, 20, 30, 50, 70, 100; F4a:first60s: 1, 2, 3, 5, 7, 10, 15, 20, 30, 100; F4a:later: 1, 2, 3, 5, 7, 10, 15, 20, 30, 50, 70, 100; F5:idle_regime: 1, 2, 3, 5, 7, 10, 15, 20, 30, 50, 70, 100

## 3. Tables by session (F0, all origins; errors in C, prediction minus actual)

### run 1 (2026-10-30)

Span 1793337523645 to 1793339506767 (ms of the Pi clock), 29 blocks.

QI-1: skill ratio = MAE of the model over MAE of hold-last; the bracket is the bootstrap range of the ratio.

| readings ahead | n | hold-last MAE | v0 MAE | v0 ratio (class) | v0 range | v1 MAE | v1 ratio (class) | v1 range | bootstrap note |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 660 | 0.460 | 0.549 | 1.194 (loses) | [1.00 to 1.41] | 0.487 | 1.059 (loses) | [1.00 to 1.12] |  |
| 2 | 659 | 0.654 | 0.819 | 1.252 (loses) | [0.95 to 1.61] | 0.658 | 1.007 (no clear difference) | [0.92 to 1.10] |  |
| 3 | 658 | 0.854 | 1.105 | 1.294 (loses) | [0.95 to 1.73] | 0.855 | 1.002 (no clear difference) | [0.90 to 1.12] |  |
| 5 | 656 | 1.242 | 1.640 | 1.321 (loses) | [0.96 to 1.78] | 1.267 | 1.021 (no clear difference) | [0.91 to 1.16] |  |
| 7 | 654 | 1.602 | 2.122 | 1.325 (loses) | [0.98 to 1.79] | 1.701 | 1.062 (loses) | [0.93 to 1.22] |  |
| 10 | 651 | 2.082 | 2.763 | 1.327 (loses) | [1.00 to 1.75] | 2.324 | 1.116 (loses) | [0.97 to 1.28] |  |
| 15 | 646 | 2.605 | 3.230 | 1.240 (loses) | [0.96 to 1.61] | 2.980 | 1.144 (loses) | [0.99 to 1.30] |  |
| 20 | 641 | 3.068 | 3.513 | 1.145 (loses) | [0.92 to 1.45] | 3.454 | 1.126 (loses) | [0.97 to 1.27] | window crosses blocks: the range is too narrow |
| 30 | 631 | 3.763 | 4.051 | 1.077 (loses) | [0.89 to 1.29] | 4.185 | 1.112 (loses) | [0.91 to 1.27] | window crosses blocks: the range is too narrow |
| 50 | 611 | 4.811 | 4.070 | 0.846 (beats) | [0.67 to 0.99] | 4.279 | 0.889 (beats) | [0.64 to 1.10] | window crosses blocks: the range is too narrow |
| 70 | 591 | 6.354 | 5.441 | 0.856 (beats) | [0.74 to 0.95] | 6.281 | 0.988 (no clear difference) | [0.78 to 1.17] | window crosses blocks: the range is too narrow |
| 100 | 561 | 7.930 | 6.388 | 0.806 (beats) | [0.69 to 0.93] | 7.542 | 0.951 (no clear difference) | [0.75 to 1.16] | window crosses blocks: the range is too narrow |

QI-2: oracle removed share and leftover ratio, with the label.

| readings ahead | n with oracle | v0 removed | v0 leftover | v0 label | v1 removed | v1 leftover | v1 label |
|---|---|---|---|---|---|---|---|
| 1 | 660 | 0.06 | 1.123 | formula-limited | 0.03 | 1.023 | formula-limited |
| 2 | 659 | 0.11 | 1.116 | formula-limited | 0.07 | 0.934 | formula-limited |
| 3 | 658 | 0.15 | 1.096 | formula-limited | 0.11 | 0.890 | formula-limited |
| 5 | 656 | 0.24 | 1.009 | formula-limited | 0.18 | 0.834 | formula-limited |
| 7 | 654 | 0.31 | 0.917 | mixed | 0.24 | 0.802 | formula-limited |
| 10 | 651 | 0.39 | 0.804 | mixed | 0.33 | 0.749 | mixed |
| 15 | 646 | 0.43 | 0.704 | mixed | 0.40 | 0.688 | mixed |
| 20 | 641 | 0.46 | 0.619 | mixed | 0.46 | 0.605 | mixed |
| 30 | 631 | 0.53 | 0.511 | load-limited | 0.56 | 0.487 | load-limited |
| 50 | 611 | 0.54 | 0.385 | load-limited | 0.55 | 0.404 | load-limited |
| 70 | 591 | 0.68 | 0.278 | load-limited | 0.70 | 0.301 | load-limited |
| 100 | 561 | 0.75 | 0.204 | load-limited | 0.76 | 0.233 | load-limited |

QI-3: bias, scatter and lean share, with the label; then the labels in the idle and the cooling regime (F5).

| readings ahead | v0 bias | v0 scatter | v0 lean share | v0 label | v1 bias | v1 scatter | v1 lean share | v1 label | v0 idle | v0 cooling | v1 idle | v1 cooling |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 0.144 | 0.783 | 0.03 | scatter-dominated | 0.088 | 0.762 | 0.01 | scatter-dominated | mixed (n=173) | scatter-dominated (n=242) | scatter-dominated (n=173) | scatter-dominated (n=242) |
| 2 | 0.268 | 1.216 | 0.05 | scatter-dominated | 0.172 | 1.150 | 0.02 | scatter-dominated | mixed (n=172) | scatter-dominated (n=242) | scatter-dominated (n=172) | scatter-dominated (n=242) |
| 3 | 0.374 | 1.641 | 0.05 | scatter-dominated | 0.252 | 1.541 | 0.03 | scatter-dominated | mixed (n=171) | scatter-dominated (n=242) | scatter-dominated (n=171) | scatter-dominated (n=242) |
| 5 | 0.540 | 2.384 | 0.05 | scatter-dominated | 0.399 | 2.248 | 0.03 | scatter-dominated | mixed (n=169) | scatter-dominated (n=242) | scatter-dominated (n=169) | scatter-dominated (n=242) |
| 7 | 0.661 | 3.031 | 0.05 | scatter-dominated | 0.532 | 2.900 | 0.03 | scatter-dominated | mixed (n=167) | scatter-dominated (n=242) | scatter-dominated (n=167) | scatter-dominated (n=242) |
| 10 | 0.779 | 3.862 | 0.04 | scatter-dominated | 0.704 | 3.782 | 0.03 | scatter-dominated | mixed (n=167) | mixed (n=239) | scatter-dominated (n=167) | scatter-dominated (n=239) |
| 15 | 0.879 | 4.521 | 0.04 | scatter-dominated | 0.942 | 4.655 | 0.04 | scatter-dominated | mixed (n=163) | mixed (n=238) | scatter-dominated (n=163) | scatter-dominated (n=238) |
| 20 | 0.912 | 4.978 | 0.03 | scatter-dominated | 1.124 | 5.360 | 0.04 | scatter-dominated | mixed (n=162) | scatter-dominated (n=234) | scatter-dominated (n=162) | scatter-dominated (n=234) |
| 30 | 0.899 | 5.762 | 0.02 | scatter-dominated | 1.370 | 6.562 | 0.04 | scatter-dominated | mixed (n=157) | scatter-dominated (n=229) | scatter-dominated (n=157) | scatter-dominated (n=229) |
| 50 | 0.793 | 5.757 | 0.02 | scatter-dominated | 1.576 | 7.017 | 0.05 | scatter-dominated | scatter-dominated (n=157) | scatter-dominated (n=209) | scatter-dominated (n=157) | scatter-dominated (n=209) |
| 70 | 0.668 | 7.307 | 0.01 | scatter-dominated | 1.608 | 8.928 | 0.03 | scatter-dominated | scatter-dominated (n=157) | scatter-dominated (n=189) | scatter-dominated (n=157) | scatter-dominated (n=189) |
| 100 | 0.464 | 8.288 | 0.00 | scatter-dominated | 1.541 | 10.166 | 0.02 | scatter-dominated | mixed (n=157) | scatter-dominated (n=159) | lean-dominated (n=157) | scatter-dominated (n=159) |

QI-4: hold-last's MAE against one sensor step (0.538 C); natural change and the 5th and 95th percentile of the signed miss.

| readings ahead | hold-last MAE | step-limited | natural change median | natural change 90th | hold-last 5th / 95th | v0 5th / 95th | v1 5th / 95th |
|---|---|---|---|---|---|---|---|
| 1 | 0.460 | yes | 0.538 | 1.076 | -1.076 / 1.076 | -0.862 / 1.162 | -0.833 / 1.060 |
| 2 | 0.654 | no | 0.538 | 1.076 | -1.076 / 1.076 | -1.045 / 1.690 | -1.012 / 1.345 |
| 3 | 0.854 | no | 0.538 | 1.614 | -1.614 / 1.614 | -1.453 / 2.284 | -1.066 / 1.714 |
| 5 | 1.242 | no | 0.538 | 3.228 | -3.228 / 3.228 | -2.631 / 3.381 | -2.437 / 3.009 |
| 7 | 1.602 | no | 0.538 | 5.380 | -5.380 / 5.030 | -5.182 / 4.801 | -5.411 / 5.466 |
| 10 | 2.082 | no | 1.076 | 6.456 | -6.994 / 6.456 | -7.262 / 6.823 | -7.142 / 7.660 |
| 15 | 2.605 | no | 1.076 | 8.070 | -8.473 / 7.532 | -8.900 / 7.828 | -8.325 / 10.010 |
| 20 | 3.068 | no | 1.614 | 8.608 | -8.608 / 8.608 | -9.700 / 8.752 | -9.330 / 12.011 |
| 30 | 3.763 | no | 2.152 | 9.684 | -9.684 / 10.760 | -10.478 / 11.142 | -10.861 / 15.518 |
| 50 | 4.811 | no | 3.228 | 10.760 | -9.684 / 13.450 | -7.804 / 14.111 | -8.658 / 19.526 |
| 70 | 6.354 | no | 5.380 | 13.450 | -12.912 / 14.795 | -11.535 / 15.187 | -12.045 / 20.892 |
| 100 | 7.930 | no | 7.532 | 15.064 | -13.988 / 16.140 | -10.493 / 16.293 | -11.148 / 22.123 |

Every block's value at every interval (skill ratios v0 / v1) follows; counts and MAEs of every block are in the JSON file.

| block | load | n at 1 | 1 | 2 | 3 | 5 | 7 | 10 | 15 | 20 | 30 | 50 | 70 | 100 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| idle_start | idle | 100 | 2.46 / 1.39 | 4.17 / 1.71 | 6.01 / 2.22 | 6.43 / 2.42 | 7.74 / 3.04 | 7.71 / 3.31 | 6.76 / 3.29 | 5.57 / 3.04 | 3.78 / 2.34 | 1.83 / 1.41 | 0.96 / 0.88 | 0.61 / 0.63 |
| cpu25_r1 | cpu 25 | 30 | 3.02 / 1.68 | 3.75 / 1.74 | 4.27 / 1.83 | 5.20 / 2.48 | 5.05 / 2.64 | 4.65 / 2.78 | 3.13 / 2.16 | 1.74 / 1.42 | 0.77 / 0.75 | 0.37 / 0.35 | 0.49 / 0.46 | 0.50 / 0.45 |
| rest_cpu25_r1 | idle | 10 | 1.21 / 1.06 | 1.19 / 1.05 | 1.12 / 1.02 | 0.97 / 0.99 | 0.79 / 0.93 | 0.68 / 0.87 | 0.67 / 0.84 | 0.68 / 0.83 | 0.68 / 0.80 | 0.71 / 0.79 | 0.78 / 0.83 | 0.83 / 0.86 |
| cpu50_r1 | cpu 50 | 30 | 0.94 / 1.02 | 0.89 / 0.96 | 0.88 / 0.97 | 0.88 / 0.93 | 0.93 / 1.04 | 1.01 / 1.10 | 0.95 / 1.12 | 0.90 / 1.13 | 1.02 / 1.14 | 0.62 / 0.51 | 0.88 / 0.76 | 0.84 / 0.92 |
| rest_cpu50_r1 | idle | 10 | 0.94 / 0.99 | 0.82 / 0.93 | 0.84 / 0.93 | 0.90 / 0.97 | 0.98 / 1.02 | 1.13 / 1.11 | 1.17 / 1.14 | 1.16 / 1.15 | 1.15 / 1.16 | 1.14 / 1.18 | 1.09 / 1.12 | 1.97 / 2.58 |
| cpu75_r1 | cpu 75 | 30 | 1.24 / 1.29 | 1.24 / 1.26 | 1.17 / 1.19 | 1.11 / 1.22 | 1.06 / 1.24 | 1.03 / 1.26 | 1.06 / 1.46 | 1.03 / 1.44 | 1.13 / 1.27 | 0.70 / 0.56 | 1.34 / 2.03 | 1.29 / 1.77 |
| rest_cpu75_r1 | idle | 10 | 0.91 / 0.98 | 0.71 / 0.87 | 0.79 / 0.89 | 0.90 / 0.96 | 1.07 / 1.05 | 1.32 / 1.20 | 1.38 / 1.25 | 1.36 / 1.26 | 1.33 / 1.28 | 3.52 / 3.94 | 0.47 / 0.68 | 0.21 / 0.22 |
| cpu100_r1 | cpu 100 | 30 | 0.80 / 0.88 | 0.70 / 0.78 | 0.67 / 0.82 | 0.68 / 0.90 | 0.69 / 0.94 | 0.73 / 1.00 | 0.79 / 1.11 | 0.88 / 1.23 | 1.13 / 1.53 | 1.12 / 1.53 | 1.11 / 1.51 | 1.10 / 1.48 |
| rest_cpu100_r1 | idle | 10 | 0.66 / 0.79 | 0.68 / 0.71 | 0.75 / 0.67 | 0.84 / 0.60 | 0.81 / 0.48 | 0.78 / 0.31 | 0.59 / 0.30 | 0.42 / 0.21 | 0.26 / 0.20 | 0.15 / 0.18 | 0.19 / 0.18 | 0.24 / 0.20 |
| mem100_r1 | mem 100 | 30 | 1.22 / 1.07 | 1.36 / 0.95 | 1.04 / 0.77 | 1.02 / 0.43 | 0.90 / 0.37 | 0.70 / 0.29 | 0.47 / 0.22 | 0.35 / 0.18 | 0.22 / 0.16 | 0.23 / 0.14 | 0.31 / 0.17 | 0.35 / 0.24 |
| rest_mem100_r1 | idle | 10 | 0.99 / 1.02 | 0.89 / 0.96 | 0.93 / 1.00 | 0.82 / 0.97 | 0.98 / 1.11 | 1.20 / 1.35 | 0.40 / 0.45 | 0.58 / 0.34 | 0.64 / 0.36 | 0.70 / 0.34 | 0.79 / 0.51 | 0.74 / 1.57 |
| mem200_r1 | mem 200 | 30 | 1.01 / 1.00 | 0.89 / 0.96 | 1.02 / 0.96 | 0.95 / 0.85 | 1.05 / 0.82 | 1.06 / 0.72 | 1.32 / 0.73 | 1.32 / 0.69 | 1.37 / 0.71 | 1.25 / 0.76 | 0.68 / 0.66 | 1.00 / 1.09 |
| rest_mem200_r1 | idle | 10 | 1.14 / 1.01 | 1.37 / 1.02 | 0.95 / 0.94 | 1.65 / 1.01 | 2.56 / 1.13 | 2.37 / 1.00 | 3.60 / 1.46 | 2.33 / 1.16 | 2.08 / 1.25 | 0.70 / 0.70 | 0.47 / 0.83 | 0.88 / 0.96 |
| mem300_r1 | mem 300 | 30 | 1.14 / 1.01 | 1.36 / 1.05 | 1.33 / 1.04 | 2.19 / 1.18 | 2.94 / 1.36 | 2.32 / 1.08 | 2.56 / 1.20 | 1.57 / 0.99 | 0.78 / 0.80 | 0.51 / 0.65 | 0.84 / 0.89 | 0.80 / 0.89 |
| rest_mem300_r1 | idle | 10 | 1.04 / 0.99 | 1.15 / 0.99 | 1.77 / 1.10 | 1.61 / 1.03 | 0.91 / 0.83 | 0.57 / 0.83 | 0.22 / 0.71 | 0.27 / 0.70 | 0.34 / 0.68 | 0.79 / 0.89 | 0.82 / 0.90 | 0.87 / 0.92 |
| cpu25_r2 | cpu 25 | 30 | 1.90 / 1.37 | 2.04 / 1.15 | 2.63 / 1.35 | 2.82 / 1.51 | 3.00 / 1.78 | 2.92 / 1.96 | 2.19 / 1.70 | 1.42 / 1.26 | 0.81 / 0.80 | 0.50 / 0.46 | 0.63 / 0.58 | 0.62 / 0.56 |
| rest_cpu25_r2 | idle | 10 | 1.81 / 1.17 | 1.34 / 1.08 | 1.21 / 1.05 | 1.03 / 1.01 | 0.96 / 1.00 | 0.91 / 1.00 | 0.85 / 0.95 | 0.85 / 0.94 | 0.85 / 0.93 | 0.92 / 1.00 | 0.90 / 0.94 | 0.92 / 0.96 |
| cpu50_r2 | cpu 50 | 30 | 0.98 / 1.04 | 0.80 / 0.95 | 0.83 / 0.98 | 0.83 / 1.04 | 0.87 / 1.09 | 0.94 / 1.19 | 1.02 / 1.36 | 0.92 / 1.20 | 1.02 / 1.05 | 0.75 / 0.56 | 0.91 / 0.79 | 0.89 / 0.95 |
| rest_cpu50_r2 | idle | 10 | 0.73 / 0.89 | 0.66 / 0.86 | 0.75 / 0.89 | 0.85 / 0.94 | 0.97 / 1.01 | 1.32 / 1.22 | 1.31 / 1.23 | 1.29 / 1.23 | 1.26 / 1.23 | 1.26 / 1.33 | 1.16 / 1.18 | 2.18 / 2.71 |
| cpu75_r2 | cpu 75 | 30 | 0.89 / 1.00 | 0.90 / 1.01 | 0.79 / 0.89 | 0.75 / 0.93 | 0.76 / 0.96 | 0.77 / 1.01 | 0.80 / 1.17 | 0.85 / 1.24 | 1.21 / 1.27 | 0.74 / 0.55 | 1.17 / 1.83 | 1.21 / 1.71 |
| rest_cpu75_r2 | idle | 10 | 0.66 / 0.87 | 0.75 / 0.84 | 0.84 / 0.90 | 0.98 / 0.96 | 1.11 / 1.04 | 1.48 / 1.28 | 1.51 / 1.34 | 1.47 / 1.32 | 1.42 / 1.34 | 3.56 / 3.94 | 0.98 / 1.23 | 0.32 / 0.50 |
| cpu100_r2 | cpu 100 | 30 | 0.92 / 0.95 | 0.84 / 0.83 | 0.81 / 0.82 | 0.77 / 0.78 | 0.74 / 0.84 | 0.75 / 0.90 | 0.78 / 1.00 | 0.85 / 1.13 | 1.07 / 1.49 | 1.08 / 1.50 | 1.06 / 1.47 | 1.05 / 1.43 |
| rest_cpu100_r2 | idle | 10 | 0.85 / 0.85 | 0.86 / 0.76 | 0.84 / 0.64 | 0.92 / 0.59 | 0.91 / 0.51 | 0.87 / 0.43 | 0.71 / 0.38 | 0.63 / 0.39 | 0.52 / 0.43 | 0.35 / 0.41 | 0.21 / 0.30 | 0.24 / 0.26 |
| mem100_r2 | mem 100 | 31 | 1.48 / 1.15 | 1.94 / 0.96 | 2.09 / 0.75 | 2.04 / 0.63 | 1.70 / 0.55 | 1.40 / 0.49 | 1.18 / 0.54 | 0.91 / 0.51 | 0.46 / 0.35 | 0.14 / 0.14 | 0.14 / 0.09 | 0.20 / 0.10 |
| rest_mem100_r2 | idle | 10 | 1.13 / 1.07 | 1.20 / 1.12 | 1.12 / 1.04 | 1.26 / 1.05 | 2.33 / 1.67 | 3.94 / 2.86 | 1.58 / 1.25 | 0.65 / 0.57 | 0.29 / 0.35 | 0.22 / 0.19 | 0.42 / 0.20 | n/a / n/a |
| mem200_r2 | mem 200 | 30 | 0.99 / 1.01 | 0.94 / 0.99 | 0.86 / 0.92 | 0.87 / 0.85 | 0.72 / 0.65 | 0.59 / 0.50 | 0.46 / 0.40 | 0.45 / 0.33 | 0.49 / 0.28 | 0.60 / 0.35 | 0.43 / 0.24 | n/a / n/a |
| rest_mem200_r2 | idle | 10 | 1.00 / 1.04 | 1.00 / 1.08 | 0.92 / 1.09 | 0.88 / 1.14 | 0.88 / 1.35 | 1.05 / 1.13 | 1.30 / 0.88 | 1.43 / 0.87 | 1.62 / 0.79 | n/a / n/a | n/a / n/a | n/a / n/a |
| mem300_r2 | mem 300 | 30 | 1.08 / 1.00 | 1.04 / 0.98 | 1.09 / 0.98 | 1.19 / 0.97 | 1.52 / 1.01 | 1.85 / 1.04 | 1.67 / 0.96 | 2.21 / 1.12 | 1.48 / 0.82 | n/a / n/a | n/a / n/a | n/a / n/a |
| rest_mem300_r2 | idle | 9 | 1.55 / 1.09 | 1.49 / 1.05 | 1.35 / 1.02 | 1.23 / 0.95 | 1.23 / 0.89 | n/a / n/a | n/a / n/a | n/a / n/a | n/a / n/a | n/a / n/a | n/a / n/a | n/a / n/a |

### Monday (2026-11-09, second attempt)

Span 1794280872782 to 1794284598747 (ms of the Pi clock), 15 blocks.

QI-1: skill ratio = MAE of the model over MAE of hold-last; the bracket is the bootstrap range of the ratio.

| readings ahead | n | hold-last MAE | v0 MAE | v0 ratio (class) | v0 range | v1 MAE | v1 ratio (class) | v1 range | bootstrap note |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 1240 | 0.379 | 0.551 | 1.454 (loses) | [1.26 to 1.64] | 0.401 | 1.059 (loses) | [1.03 to 1.09] |  |
| 2 | 1239 | 0.459 | 0.841 | 1.831 (loses) | [1.46 to 2.19] | 0.481 | 1.048 (no clear difference) | [1.00 to 1.10] |  |
| 3 | 1238 | 0.539 | 1.120 | 2.079 (loses) | [1.62 to 2.49] | 0.552 | 1.025 (no clear difference) | [0.96 to 1.10] |  |
| 5 | 1236 | 0.714 | 1.595 | 2.234 (loses) | [1.74 to 2.66] | 0.722 | 1.012 (no clear difference) | [0.93 to 1.11] |  |
| 7 | 1234 | 0.898 | 1.958 | 2.181 (loses) | [1.70 to 2.59] | 0.905 | 1.007 (no clear difference) | [0.90 to 1.13] |  |
| 10 | 1231 | 1.185 | 2.364 | 1.994 (loses) | [1.59 to 2.36] | 1.187 | 1.001 (no clear difference) | [0.89 to 1.14] |  |
| 15 | 1226 | 1.679 | 2.799 | 1.668 (loses) | [1.39 to 1.93] | 1.643 | 0.979 (no clear difference) | [0.87 to 1.11] |  |
| 20 | 1221 | 2.165 | 3.098 | 1.431 (loses) | [1.22 to 1.63] | 2.070 | 0.956 (no clear difference) | [0.86 to 1.07] | window crosses blocks: the range is too narrow |
| 30 | 1211 | 3.113 | 3.589 | 1.153 (loses) | [1.04 to 1.27] | 2.872 | 0.923 (beats) | [0.84 to 1.01] | window crosses blocks: the range is too narrow |
| 50 | 1191 | 4.711 | 4.516 | 0.958 (no clear difference) | [0.85 to 1.08] | 4.282 | 0.909 (beats) | [0.81 to 1.02] | window crosses blocks: the range is too narrow |
| 70 | 1171 | 5.892 | 5.240 | 0.889 (beats) | [0.75 to 1.06] | 5.371 | 0.912 (beats) | [0.80 to 1.05] | window crosses blocks: the range is too narrow |
| 100 | 1141 | 6.801 | 6.185 | 0.909 (beats) | [0.76 to 1.09] | 6.639 | 0.976 (no clear difference) | [0.87 to 1.10] | window crosses blocks: the range is too narrow |

QI-2: oracle removed share and leftover ratio, with the label.

| readings ahead | n with oracle | v0 removed | v0 leftover | v0 label | v1 removed | v1 leftover | v1 label |
|---|---|---|---|---|---|---|---|
| 1 | 1240 | 0.02 | 1.432 | formula-limited | 0.01 | 1.047 | formula-limited |
| 2 | 1239 | 0.03 | 1.777 | formula-limited | 0.03 | 1.018 | formula-limited |
| 3 | 1238 | 0.04 | 1.996 | formula-limited | 0.05 | 0.975 | formula-limited |
| 5 | 1236 | 0.05 | 2.113 | formula-limited | 0.09 | 0.922 | formula-limited |
| 7 | 1234 | 0.06 | 2.039 | formula-limited | 0.13 | 0.878 | formula-limited |
| 10 | 1231 | 0.08 | 1.827 | formula-limited | 0.18 | 0.817 | formula-limited |
| 15 | 1226 | 0.12 | 1.471 | formula-limited | 0.27 | 0.714 | mixed |
| 20 | 1221 | 0.16 | 1.207 | formula-limited | 0.35 | 0.620 | mixed |
| 30 | 1211 | 0.25 | 0.869 | formula-limited | 0.48 | 0.481 | mixed |
| 50 | 1191 | 0.40 | 0.576 | mixed | 0.63 | 0.339 | load-limited |
| 70 | 1171 | 0.49 | 0.458 | mixed | 0.70 | 0.272 | load-limited |
| 100 | 1141 | 0.57 | 0.393 | load-limited | 0.76 | 0.232 | load-limited |

QI-3: bias, scatter and lean share, with the label; then the labels in the idle and the cooling regime (F5).

| readings ahead | v0 bias | v0 scatter | v0 lean share | v0 label | v1 bias | v1 scatter | v1 lean share | v1 label | v0 idle | v0 cooling | v1 idle | v1 cooling |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | -0.280 | 0.659 | 0.15 | scatter-dominated | -0.034 | 0.571 | 0.00 | scatter-dominated | mixed (n=137) | scatter-dominated (n=378) | scatter-dominated (n=137) | scatter-dominated (n=378) |
| 2 | -0.521 | 0.963 | 0.23 | mixed | -0.067 | 0.726 | 0.01 | scatter-dominated | lean-dominated (n=137) | mixed (n=377) | scatter-dominated (n=137) | scatter-dominated (n=377) |
| 3 | -0.729 | 1.270 | 0.25 | mixed | -0.098 | 0.912 | 0.01 | scatter-dominated | lean-dominated (n=137) | mixed (n=376) | scatter-dominated (n=137) | scatter-dominated (n=376) |
| 5 | -1.065 | 1.794 | 0.26 | mixed | -0.156 | 1.281 | 0.01 | scatter-dominated | lean-dominated (n=137) | mixed (n=374) | scatter-dominated (n=137) | scatter-dominated (n=374) |
| 7 | -1.316 | 2.189 | 0.27 | mixed | -0.209 | 1.610 | 0.02 | scatter-dominated | mixed (n=137) | mixed (n=372) | scatter-dominated (n=137) | scatter-dominated (n=372) |
| 10 | -1.580 | 2.640 | 0.26 | mixed | -0.281 | 2.076 | 0.02 | scatter-dominated | mixed (n=137) | mixed (n=369) | scatter-dominated (n=137) | scatter-dominated (n=369) |
| 15 | -1.835 | 3.147 | 0.25 | mixed | -0.380 | 2.750 | 0.02 | scatter-dominated | mixed (n=137) | mixed (n=364) | scatter-dominated (n=137) | mixed (n=364) |
| 20 | -1.968 | 3.527 | 0.24 | mixed | -0.460 | 3.350 | 0.02 | scatter-dominated | scatter-dominated (n=137) | mixed (n=359) | scatter-dominated (n=137) | mixed (n=359) |
| 30 | -2.093 | 4.189 | 0.20 | scatter-dominated | -0.582 | 4.406 | 0.02 | scatter-dominated | scatter-dominated (n=137) | mixed (n=349) | scatter-dominated (n=137) | mixed (n=349) |
| 50 | -2.212 | 5.474 | 0.14 | scatter-dominated | -0.730 | 6.187 | 0.01 | scatter-dominated | scatter-dominated (n=137) | mixed (n=329) | mixed (n=137) | mixed (n=329) |
| 70 | -2.316 | 6.509 | 0.11 | scatter-dominated | -0.826 | 7.524 | 0.01 | scatter-dominated | mixed (n=137) | mixed (n=309) | lean-dominated (n=137) | mixed (n=309) |
| 100 | -2.484 | 7.574 | 0.10 | scatter-dominated | -0.954 | 8.875 | 0.01 | scatter-dominated | lean-dominated (n=137) | mixed (n=280) | lean-dominated (n=137) | lean-dominated (n=280) |

QI-4: hold-last's MAE against one sensor step (0.538 C); natural change and the 5th and 95th percentile of the signed miss.

| readings ahead | hold-last MAE | step-limited | natural change median | natural change 90th | hold-last 5th / 95th | v0 5th / 95th | v1 5th / 95th |
|---|---|---|---|---|---|---|---|
| 1 | 0.379 | yes | 0.538 | 1.076 | -1.076 / 1.076 | -1.348 / 0.725 | -1.029 / 0.952 |
| 2 | 0.459 | yes | 0.538 | 1.076 | -1.076 / 1.076 | -2.060 / 0.906 | -1.088 / 0.911 |
| 3 | 0.539 | no | 0.538 | 1.076 | -1.076 / 1.076 | -2.761 / 1.263 | -1.135 / 0.933 |
| 5 | 0.714 | no | 0.538 | 1.614 | -1.076 / 1.614 | -3.983 / 1.844 | -1.394 / 1.055 |
| 7 | 0.898 | no | 0.538 | 2.152 | -2.152 / 2.152 | -4.846 / 2.272 | -1.754 / 1.293 |
| 10 | 1.185 | no | 0.538 | 3.228 | -3.228 / 2.690 | -5.957 / 2.715 | -2.450 / 1.643 |
| 15 | 1.679 | no | 1.076 | 4.842 | -4.842 / 4.304 | -6.928 / 3.140 | -4.424 / 2.823 |
| 20 | 2.165 | no | 1.076 | 5.918 | -6.456 / 5.380 | -7.278 / 3.449 | -5.231 / 4.142 |
| 30 | 3.113 | no | 1.614 | 7.532 | -7.532 / 7.532 | -7.826 / 3.994 | -7.559 / 5.809 |
| 50 | 4.711 | no | 3.228 | 10.760 | -9.146 / 13.450 | -9.479 / 6.479 | -8.922 / 11.591 |
| 70 | 5.892 | no | 5.380 | 13.988 | -9.684 / 15.602 | -15.361 / 8.731 | -15.572 / 14.070 |
| 100 | 6.801 | no | 5.918 | 15.064 | -11.298 / 16.140 | -20.190 / 10.883 | -20.766 / 16.765 |

Every block's value at every interval (skill ratios v0 / v1) follows; counts and MAEs of every block are in the JSON file.

| block | load | n at 1 | 1 | 2 | 3 | 5 | 7 | 10 | 15 | 20 | 30 | 50 | 70 | 100 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| idle_baseline | idle | 100 | 1.81 / 1.22 | 2.51 / 1.33 | 2.98 / 1.34 | 3.57 / 1.49 | 3.52 / 1.61 | 3.34 / 1.73 | 2.72 / 1.68 | 2.21 / 1.57 | 1.53 / 1.29 | 0.95 / 0.95 | 0.73 / 0.78 | 0.59 / 0.67 |
| A1_alone | A1 | 100 | 1.10 / 1.00 | 1.12 / 0.97 | 1.30 / 0.94 | 1.29 / 0.83 | 1.33 / 0.81 | 1.23 / 0.77 | 1.05 / 0.74 | 0.92 / 0.72 | 0.79 / 0.70 | 0.68 / 0.70 | 0.63 / 0.70 | 0.95 / 1.09 |
| rest_A1 | idle | 40 | 0.94 / 0.99 | 0.83 / 0.93 | 0.78 / 0.87 | 0.69 / 0.77 | 0.66 / 0.74 | 0.66 / 0.74 | 0.66 / 0.75 | 0.70 / 0.79 | 0.86 / 0.96 | 1.16 / 1.28 | 1.15 / 1.28 | 1.14 / 1.26 |
| A2_alone | A2 | 100 | 1.20 / 1.02 | 1.42 / 1.04 | 1.50 / 1.01 | 1.68 / 0.96 | 1.89 / 1.01 | 1.68 / 0.97 | 1.50 / 0.95 | 1.30 / 0.93 | 1.04 / 0.87 | 0.79 / 0.80 | 0.69 / 0.79 | 0.68 / 0.88 |
| rest_A2 | idle | 40 | 0.90 / 0.98 | 0.84 / 0.95 | 0.72 / 0.88 | 0.60 / 0.69 | 0.49 / 0.58 | 0.47 / 0.52 | 0.46 / 0.53 | 0.47 / 0.55 | 0.56 / 0.81 | 0.72 / 1.27 | 0.43 / 0.93 | 0.29 / 0.58 |
| A3_alone | A3 | 100 | 1.01 / 1.03 | 0.96 / 1.02 | 0.99 / 1.04 | 1.00 / 1.06 | 0.98 / 1.06 | 1.07 / 1.09 | 1.06 / 1.03 | 1.11 / 1.07 | 0.95 / 0.88 | 0.87 / 0.81 | 0.89 / 0.87 | 0.95 / 0.98 |
| rest_A3 | idle | 40 | 1.14 / 1.02 | 1.24 / 1.01 | 1.46 / 1.07 | 1.35 / 1.01 | 1.21 / 0.96 | 1.15 / 0.96 | 1.03 / 0.97 | 0.92 / 0.93 | 0.82 / 0.90 | 0.81 / 0.90 | 0.82 / 0.90 | 0.82 / 0.90 |
| A4_alone | A4 | 100 | 1.55 / 1.12 | 1.93 / 1.17 | 2.34 / 1.24 | 2.59 / 1.27 | 2.77 / 1.35 | 2.58 / 1.38 | 2.19 / 1.34 | 1.82 / 1.25 | 1.33 / 1.10 | 1.01 / 0.94 | 1.02 / 0.95 | 1.29 / 1.21 |
| rest_A4 | idle | 40 | 1.00 / 1.01 | 0.83 / 0.93 | 0.77 / 0.85 | 0.81 / 0.87 | 0.79 / 0.80 | 0.78 / 0.81 | 0.83 / 0.84 | 0.85 / 0.89 | 0.95 / 1.01 | 1.22 / 1.29 | 1.19 / 1.27 | 1.17 / 1.25 |
| A1_A2 | A1+A2 | 101 | 1.09 / 1.12 | 1.13 / 1.18 | 1.26 / 1.21 | 1.55 / 1.46 | 1.78 / 1.71 | 1.68 / 1.66 | 1.55 / 1.65 | 1.42 / 1.55 | 1.24 / 1.28 | 1.11 / 0.85 | 1.10 / 0.63 | 1.08 / 0.41 |
| A1_A2_A3 | A1+A2+A3 | 100 | 1.35 / 1.04 | 1.57 / 1.05 | 2.16 / 1.08 | 3.19 / 1.17 | 2.97 / 1.06 | 3.48 / 1.13 | 2.86 / 1.09 | 2.55 / 1.06 | 2.06 / 1.02 | 1.60 / 0.93 | 1.40 / 0.90 | 1.26 / 0.88 |
| A1_A2_A3_A4 | A1+A2+A3+A4 | 100 | 2.52 / 1.09 | 3.80 / 1.14 | 4.31 / 1.13 | 4.24 / 1.13 | 3.89 / 1.14 | 3.21 / 1.11 | 2.43 / 1.05 | 1.90 / 0.99 | 1.32 / 0.91 | 0.86 / 0.85 | 0.67 / 0.83 | 0.74 / 0.94 |
| rest_after_apps | idle | 60 | 1.61 / 1.09 | 1.90 / 0.97 | 1.97 / 0.91 | 1.93 / 0.92 | 1.77 / 0.92 | 1.59 / 0.95 | 1.39 / 0.99 | 1.25 / 1.01 | 1.15 / 1.07 | 1.26 / 1.27 | 1.44 / 1.47 | 1.39 / 1.42 |
| full_load | burn4 | 120 | 1.83 / 1.00 | 2.78 / 0.93 | 2.94 / 0.88 | 2.95 / 0.81 | 2.77 / 0.77 | 2.39 / 0.74 | 1.87 / 0.72 | 1.55 / 0.71 | 1.16 / 0.71 | 0.85 / 0.75 | 0.73 / 0.81 | 0.67 / 0.93 |
| final_rest | idle | 99 | 1.58 / 1.09 | 2.09 / 1.01 | 2.32 / 0.95 | 2.57 / 0.97 | 2.54 / 0.98 | 2.32 / 1.00 | 1.85 / 0.94 | 1.48 / 0.88 | 1.00 / 0.76 | 0.52 / 0.53 | 0.30 / 0.36 | n/a / n/a |

### Saturday trial set (14 Nov)

Span 1794713718676 to 1794721514454 (ms of the Pi clock), 11 blocks.

QI-1: skill ratio = MAE of the model over MAE of hold-last; the bracket is the bootstrap range of the ratio.

| readings ahead | n | hold-last MAE | v0 MAE | v0 ratio (class) | v0 range | v1 MAE | v1 ratio (class) | v1 range | bootstrap note |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 2597 | 0.363 | 0.622 | 1.716 (loses) | [1.61 to 1.85] | 0.430 | 1.185 (loses) | [1.16 to 1.22] |  |
| 2 | 2596 | 0.372 | 1.019 | 2.737 (loses) | [2.44 to 3.13] | 0.502 | 1.349 (loses) | [1.28 to 1.44] |  |
| 3 | 2595 | 0.432 | 1.403 | 3.250 (loses) | [2.86 to 3.78] | 0.624 | 1.446 (loses) | [1.35 to 1.58] |  |
| 5 | 2593 | 0.478 | 2.027 | 4.244 (loses) | [3.68 to 5.05] | 0.870 | 1.822 (loses) | [1.65 to 2.07] |  |
| 7 | 2591 | 0.550 | 2.492 | 4.528 (loses) | [3.81 to 5.61] | 1.134 | 2.060 (loses) | [1.80 to 2.45] |  |
| 10 | 2588 | 0.646 | 2.974 | 4.603 (loses) | [3.80 to 5.88] | 1.500 | 2.322 (loses) | [1.98 to 2.87] |  |
| 15 | 2583 | 0.838 | 3.426 | 4.086 (loses) | [3.27 to 5.48] | 2.007 | 2.394 (loses) | [1.97 to 3.10] |  |
| 20 | 2578 | 1.022 | 3.651 | 3.571 (loses) | [2.81 to 4.96] | 2.411 | 2.358 (loses) | [1.92 to 3.14] | window crosses blocks: the range is too narrow |
| 30 | 2568 | 1.410 | 3.852 | 2.733 (loses) | [2.23 to 3.63] | 2.993 | 2.123 (loses) | [1.77 to 2.73] | window crosses blocks: the range is too narrow |
| 50 | 2548 | 2.150 | 4.082 | 1.899 (loses) | [1.65 to 2.30] | 3.695 | 1.719 (loses) | [1.51 to 2.06] | window crosses blocks: the range is too narrow |
| 70 | 2528 | 2.842 | 4.328 | 1.523 (loses) | [1.35 to 1.76] | 4.165 | 1.465 (loses) | [1.31 to 1.67] | window crosses blocks: the range is too narrow |
| 100 | 2498 | 3.660 | 4.755 | 1.299 (loses) | [1.09 to 1.53] | 4.786 | 1.307 (loses) | [1.11 to 1.52] | window crosses blocks: the range is too narrow |

QI-2: oracle removed share and leftover ratio, with the label.

| readings ahead | n with oracle | v0 removed | v0 leftover | v0 label | v1 removed | v1 leftover | v1 label |
|---|---|---|---|---|---|---|---|
| 1 | 2597 | 0.01 | 1.707 | formula-limited | 0.00 | 1.180 | formula-limited |
| 2 | 2596 | 0.01 | 2.719 | formula-limited | 0.01 | 1.337 | formula-limited |
| 3 | 2595 | 0.01 | 3.226 | formula-limited | 0.01 | 1.426 | formula-limited |
| 5 | 2593 | 0.01 | 4.210 | formula-limited | 0.02 | 1.783 | formula-limited |
| 7 | 2591 | 0.01 | 4.488 | formula-limited | 0.03 | 1.999 | formula-limited |
| 10 | 2588 | 0.01 | 4.558 | formula-limited | 0.04 | 2.227 | formula-limited |
| 15 | 2583 | 0.01 | 4.036 | formula-limited | 0.06 | 2.261 | formula-limited |
| 20 | 2578 | 0.02 | 3.509 | formula-limited | 0.07 | 2.201 | formula-limited |
| 30 | 2568 | 0.03 | 2.641 | formula-limited | 0.09 | 1.941 | formula-limited |
| 50 | 2548 | 0.08 | 1.743 | formula-limited | 0.14 | 1.483 | formula-limited |
| 70 | 2528 | 0.14 | 1.314 | formula-limited | 0.20 | 1.176 | formula-limited |
| 100 | 2498 | 0.22 | 1.014 | formula-limited | 0.29 | 0.927 | mixed |

QI-3: bias, scatter and lean share, with the label; then the labels in the idle and the cooling regime (F5).

| readings ahead | v0 bias | v0 scatter | v0 lean share | v0 label | v1 bias | v1 scatter | v1 lean share | v1 label | v0 idle | v0 cooling | v1 idle | v1 cooling |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 0.503 | 0.550 | 0.46 | mixed | 0.164 | 0.522 | 0.09 | scatter-dominated | lean-dominated (n=1924) | n/a (n=67) | scatter-dominated (n=1924) | n/a (n=67) |
| 2 | 0.936 | 0.670 | 0.66 | lean-dominated | 0.320 | 0.553 | 0.25 | mixed | lean-dominated (n=1923) | n/a (n=67) | mixed (n=1923) | n/a (n=67) |
| 3 | 1.309 | 0.830 | 0.71 | lean-dominated | 0.468 | 0.635 | 0.35 | mixed | lean-dominated (n=1922) | n/a (n=67) | mixed (n=1922) | n/a (n=67) |
| 5 | 1.905 | 1.085 | 0.76 | lean-dominated | 0.744 | 0.746 | 0.50 | mixed | lean-dominated (n=1920) | n/a (n=67) | lean-dominated (n=1920) | n/a (n=67) |
| 7 | 2.346 | 1.300 | 0.77 | lean-dominated | 0.993 | 0.883 | 0.56 | lean-dominated | lean-dominated (n=1918) | n/a (n=67) | lean-dominated (n=1918) | n/a (n=67) |
| 10 | 2.803 | 1.526 | 0.77 | lean-dominated | 1.322 | 1.062 | 0.61 | lean-dominated | lean-dominated (n=1915) | n/a (n=67) | lean-dominated (n=1915) | n/a (n=67) |
| 15 | 3.224 | 1.753 | 0.77 | lean-dominated | 1.772 | 1.321 | 0.64 | lean-dominated | lean-dominated (n=1910) | n/a (n=67) | lean-dominated (n=1910) | n/a (n=67) |
| 20 | 3.422 | 1.896 | 0.77 | lean-dominated | 2.121 | 1.551 | 0.65 | lean-dominated | lean-dominated (n=1905) | n/a (n=67) | lean-dominated (n=1905) | n/a (n=67) |
| 30 | 3.553 | 2.110 | 0.74 | lean-dominated | 2.603 | 1.945 | 0.64 | lean-dominated | lean-dominated (n=1895) | n/a (n=67) | lean-dominated (n=1895) | n/a (n=67) |
| 50 | 3.576 | 2.544 | 0.66 | lean-dominated | 3.065 | 2.615 | 0.58 | lean-dominated | lean-dominated (n=1875) | n/a (n=67) | lean-dominated (n=1875) | n/a (n=67) |
| 70 | 3.562 | 3.012 | 0.58 | lean-dominated | 3.227 | 3.238 | 0.50 | mixed | lean-dominated (n=1855) | n/a (n=67) | mixed (n=1855) | n/a (n=67) |
| 100 | 3.537 | 3.709 | 0.48 | mixed | 3.284 | 4.127 | 0.39 | mixed | mixed (n=1825) | n/a (n=67) | scatter-dominated (n=1825) | n/a (n=67) |

QI-4: hold-last's MAE against one sensor step (0.538 C); natural change and the 5th and 95th percentile of the signed miss.

| readings ahead | hold-last MAE | step-limited | natural change median | natural change 90th | hold-last 5th / 95th | v0 5th / 95th | v1 5th / 95th |
|---|---|---|---|---|---|---|---|
| 1 | 0.363 | yes | 0.538 | 1.076 | -1.076 / 1.076 | -0.435 / 1.423 | -0.831 / 1.171 |
| 2 | 0.372 | yes | 0.538 | 1.076 | -1.076 / 1.076 | -0.286 / 1.923 | -0.599 / 1.349 |
| 3 | 0.432 | yes | 0.538 | 1.076 | -1.076 / 1.076 | -0.383 / 2.395 | -0.524 / 1.486 |
| 5 | 0.478 | yes | 0.538 | 1.076 | -1.076 / 1.076 | -0.537 / 3.240 | -0.259 / 1.731 |
| 7 | 0.550 | no | 0.538 | 1.076 | -1.076 / 1.076 | -0.606 / 3.759 | -0.341 / 1.956 |
| 10 | 0.646 | no | 0.538 | 1.076 | -1.076 / 1.076 | -0.812 / 4.457 | -0.484 / 2.445 |
| 15 | 0.838 | no | 0.538 | 1.614 | -1.614 / 1.614 | -1.020 / 5.133 | -0.809 / 3.160 |
| 20 | 1.022 | no | 0.538 | 2.690 | -2.690 / 2.690 | -1.067 / 5.445 | -1.073 / 3.664 |
| 30 | 1.410 | no | 0.538 | 4.304 | -4.654 / 4.304 | -1.595 / 5.684 | -1.376 / 5.574 |
| 50 | 2.150 | no | 1.076 | 6.456 | -6.456 / 5.730 | -2.140 / 6.484 | -2.369 / 7.249 |
| 70 | 2.842 | no | 1.614 | 7.532 | -8.070 / 6.806 | -2.881 / 7.407 | -3.637 / 8.433 |
| 100 | 3.660 | no | 2.152 | 8.608 | -9.684 / 7.532 | -4.022 / 7.961 | -4.715 / 9.082 |

Every block's value at every interval (skill ratios v0 / v1) follows; counts and MAEs of every block are in the JSON file.

| block | load | n at 1 | 1 | 2 | 3 | 5 | 7 | 10 | 15 | 20 | 30 | 50 | 70 | 100 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| opening | idle | 100 | 2.34 / 1.32 | 5.87 / 2.11 | 5.90 / 2.12 | 8.90 / 3.34 | 10.26 / 4.13 | 13.45 / 6.01 | 16.33 / 8.52 | 15.00 / 8.83 | 6.61 / 4.60 | 2.17 / 1.86 | 1.04 / 0.99 | 0.46 / 0.50 |
| T01_A1_b1 | A1 | 294 | 1.52 / 1.14 | 2.33 / 1.29 | 2.60 / 1.33 | 3.29 / 1.55 | 3.39 / 1.69 | 3.35 / 1.85 | 2.93 / 1.88 | 2.47 / 1.79 | 1.90 / 1.61 | 1.34 / 1.30 | 1.12 / 1.15 | 1.04 / 1.11 |
| T02_A2_b1 | A2 | 293 | 1.86 / 1.25 | 2.88 / 1.41 | 3.64 / 1.56 | 4.78 / 2.09 | 4.69 / 2.22 | 4.64 / 2.45 | 4.23 / 2.58 | 3.66 / 2.51 | 3.01 / 2.44 | 2.38 / 2.24 | 2.18 / 2.14 | 2.26 / 2.25 |
| T03_A3_b1 | A3 | 140 | 1.96 / 1.20 | 3.71 / 1.50 | 4.24 / 1.59 | 6.67 / 2.48 | 9.39 / 3.78 | 8.83 / 3.96 | 11.12 / 5.80 | 11.42 / 6.72 | 6.05 / 4.32 | 2.59 / 2.25 | 1.45 / 1.37 | 0.85 / 0.86 |
| T04_A4_b1 | A4 | 320 | 1.49 / 1.12 | 2.09 / 1.18 | 2.29 / 1.18 | 2.92 / 1.40 | 2.85 / 1.42 | 2.82 / 1.53 | 2.30 / 1.44 | 1.96 / 1.38 | 1.65 / 1.33 | 1.44 / 1.28 | 1.35 / 1.27 | 1.40 / 1.38 |
| T05_CTL_b1 | control | 141 | 2.33 / 1.31 | 4.08 / 1.61 | 5.58 / 2.00 | 7.49 / 2.77 | 8.66 / 3.46 | 10.70 / 4.77 | 13.45 / 6.95 | 12.85 / 7.50 | 6.76 / 4.75 | 2.52 / 2.18 | 1.43 / 1.35 | 0.86 / 0.87 |
| T06_A4_b2 | A4 | 320 | 1.50 / 1.12 | 1.96 / 1.13 | 2.36 / 1.19 | 2.89 / 1.36 | 2.93 / 1.45 | 2.73 / 1.48 | 2.28 / 1.42 | 1.95 / 1.36 | 1.64 / 1.31 | 1.39 / 1.24 | 1.29 / 1.21 | 1.32 / 1.31 |
| T07_A3_b2 | A3 | 209 | 2.02 / 1.26 | 3.40 / 1.45 | 4.43 / 1.72 | 5.93 / 2.23 | 7.85 / 3.16 | 9.59 / 4.25 | 9.28 / 4.79 | 10.57 / 6.13 | 7.56 / 5.13 | 4.08 / 3.27 | 2.44 / 2.11 | 1.41 / 1.31 |
| T08_A2_b2 | A2 | 320 | 1.61 / 1.18 | 2.77 / 1.41 | 3.04 / 1.43 | 4.09 / 1.80 | 4.48 / 2.09 | 4.73 / 2.45 | 4.00 / 2.42 | 3.47 / 2.37 | 2.60 / 2.11 | 1.75 / 1.68 | 1.41 / 1.44 | 1.22 / 1.28 |
| T09_A1_b2 | A1 | 321 | 1.52 / 1.16 | 2.19 / 1.26 | 2.70 / 1.37 | 3.30 / 1.57 | 3.47 / 1.71 | 3.42 / 1.87 | 2.97 / 1.90 | 2.61 / 1.88 | 2.19 / 1.84 | 1.84 / 1.74 | 1.72 / 1.69 | 1.84 / 1.83 |
| T10_CTL_b2 | control | 139 | 2.12 / 1.27 | 4.08 / 1.64 | 5.29 / 1.89 | 7.41 / 2.77 | 8.68 / 3.45 | 11.14 / 4.93 | 12.67 / 6.53 | 12.63 / 7.34 | 13.56 / 9.29 | 14.73 / 11.76 | 14.41 / 12.15 | 15.23 / 13.16 |

## 4. What could mislead

- QI-1: Heavily overlapping origins; windows cross load changes by construction; the numbers of origins above 50 percent CPU and at 70 C or above are stated in section 1 (Saturday has none above 50 percent CPU if that sentence says so); hold-last's own bias at long intervals is in the lean table, and if it is negative (the temperature rose on average over those windows) a model that leans warm can look better at a long interval through its lean alone; the sensor step helps hold-last at short intervals (QI-4).
- QI-2: The oracle is not a forecast: it uses the CPU realised in the interval, information not available at prediction time. A formula-limited label cannot say whether the intercept, the time constant or the straight line is at fault. The stored one-step tables already show the sessions behaving differently, so a mixed answer is likely.
- QI-3: A wrong time constant produces both lean and scatter, so the split is a description, not two causes. RMSE weights big misses. With a lean that flips sign by regime the overall bias hides it (see the F5 table).
- QI-4: The step explains why differences below one step cannot be seen; it does not explain misses of several C. The share of the error due to quantisation is NOT DECIDABLE because the continuous truth is not observed.
- QI-5: CPU band, starting temperature and time since a load change move together (hot because loaded); strata overlap in time; a stratum with fewer than 100 origins is not evaluable (the numbers of origins at 70 C or above are stated in section 1).

Every other stratum, the natural-change quantiles and every block's counts are in the JSON file. Nothing was tuned; this file states what is consistent or not with the registered statements and no cause.

Amendments: none.
