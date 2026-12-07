# Pi twin Phase 1 synthesis: three registered results and the go/no-go sheet, filled and not answered (2026-12-07)

**EXPLORATORY. This note collects the three registered Phase 1 results and fills the go/no-go sheet of `notes/PI_PHASE1_COMPLETION_PLAN_2026-12-01.md` section 4.2 with measurable values. It answers no go/no-go question, makes no recommendation, states no cause and changes no rule, threshold or registered result.** None of the three existing sessions is blind; the blind session is blind to the models and the schedule only [BRM:3]. No electrical-draw measurement exists on a Pi 3 B+ [PLAN:3]. Every statement about data means "in these recorded sessions".

No registered tool was run for this note and no new statistic was computed. Every number is copied from a results file with its line, rounded to the digits written where the file holds more digits, or marked [recomputed] (a file hash, a weekday, a date or a day count, found by a scratch script outside the repository). The date in the file name is 2026-12-07.

## Keys, labels and conventions

| Key | File |
|---|---|
| PLAN | `notes/PI_PHASE1_COMPLETION_PLAN_2026-12-01.md` |
| PRE | `notes/PI_PHASE1_PREREG_2026-12-04.md` |
| FRZ | `notes/PI_BLIND_SESSION_FREEZE_2026-12-04.md` |
| IRM, IRJ | `notes/PI_INTERVAL_CURVE_RESULTS_2026-12-04.md` and `.json` |
| RDG | `notes/PI_INTERVAL_CURVE_READING_2026-12-04.md` |
| BRM, BRJ | `notes/PI_BLIND_SESSION_RESULTS_2026-12-06.md` and `.json` |
| FRM, FRJ | `notes/PI_SESSION_FITS_RESULTS_2026-12-04.md` and `.json` |
| SMAP | `notes/REPORT_SOURCE_MAP_2026-12-04.md` |
| DGP | `notes/PI_ERROR_DIAGNOSIS_PLAN_2026-11-20.md` (read only; the rules of E2, E4, E9, E10) |

A citation `[KEY:n]` is line n of that file; a JSON line is a line of the pretty-printed file. "user-supplied, not opened by CC" marks a fact the student gave in the task text; no file holding it was opened. In the text copied from the plan, "the user" is the student.

Labels, all registered: CONSISTENT WITH, INCONSISTENT WITH, NOT DECIDABLE (the numbers do not reach the rule), NOT EVALUABLE (fewer than 100 origins, [PRE:46]), NOT TESTABLE (no data can decide it, [PRE:168]), met and not met, stable and not stable, engaged, and "k of 3" (a count of sessions, not a probability). Interval classes: beats, loses, no clear difference [PRE:60]. QI-2 labels: load-limited, formula-limited, mixed [PRE:64]. QI-3 labels: lean-dominated, scatter-dominated, mixed [PRE:66].

Words used. A **reading** is one temperature value, about 3 s apart [PLAN:54]. The **interval** is how many readings ahead a prediction looks. **Hold-last** predicts that the temperature stays at its value at the origin; it is the reference. **Error** is prediction minus actual temperature, in C. **MAE** is the mean absolute error. **Bias** is the mean error. **Skill ratio** is the MAE of a model divided by the MAE of hold-last; below 1 the model misses by less than hold-last. A model **beats** hold-last at an interval if it has at least 100 origins and a skill ratio of 0.95 or less, **loses** if the ratio is 1.05 or more, and shows **no clear difference** in between [PRE:60]. The **sensor step** is 0.538 C [IRM:41]. The **oracle** is a model given the CPU actually realised in the interval; it is descriptive only [IRM:44].

## 1. What was registered and what ran

The Phase 1 questions are Q-INTERVAL (how the error depends on the prediction interval) and Q-WHY (why the models are not accurate) [PLAN:193].

### 1.1 What was registered

| Card | What the registration asks | Registered in |
|---|---|---|
| QI-1 | Does a model overtake hold-last as the interval grows? | [PRE:59-62] |
| QI-2 | Is the error growth with the interval mostly load-limited (gap to the oracle)? | [PRE:64] |
| QI-3 | Does the lean have the same sign in all sessions? | [PRE:66] |
| QI-4 | Hold-last's MAE against one sensor step | [PRE:68] |
| QI-5 | Does the miss depend on CPU level or on starting temperature? | [PRE:70-73] |
| QW-3 | One fit per session: are the time constant and the intercept `a` stable across sessions? | [PRE:94-99] |
| QW-4 | Leave one session out: ratio at 1 reading in 3 of 3 folds, and at 100 readings in at least 2 of 3 folds | [PRE:101-105] |
| K1 to K6 | Mechanical criteria on the blind session, for v0 and v1 | [PRE:156-161] |
| BP1 to BP5 | Five predictions written before the blind data existed | [PRE:170-180] |
| QW-1 | Resting level of the opening idle window against the three earlier levels | [PRE:163-168] |
| QW-2 | Throttle flags and clock on the hot hold | [PRE:182-188] |

### 1.2 What ran

| Cards | Tool and tests | Tool commit | Results commit | Run once | Tool sha256 (LF) |
|---|---|---|---|---|---|
| QI-1 to QI-5 | `scripts/eval_pi_interval_curve.py`, `tests/test_eval_pi_interval_curve.py` | 7156598 | 95b1aaa | yes: "the one registered run" [IRM:1]; "The tool ran once" [RDG:9] | `fadec13595f921d31f0fd14cbbffeaa0a318cf651c37dfe061510b8c4922103a` [IRM:8] |
| Blind session: K1 to K6, BP1 to BP5, QW-1, QW-2 | `scripts/score_pi_blind_session.py`, `tests/test_score_pi_blind_session.py` | 7c2137f | 9af860b | yes: "the one registered scoring" [BRM:1] | `4f1889f41b2a7cfa77ac3c6ce422888ec9a367ff6a25d65de25e1debb83ec1c0` [BRM:7] |
| QW-3, QW-4 | `scripts/fit_pi_session_models.py`, `tests/test_fit_pi_session_models.py` | edecac2 | b5b9996 | yes: "the one registered run" [FRM:1] | `8a5b25115da4595b048becbb106f0feabee409269683ec50b7ab9b13c773eaf9` [FRM:8] |

Each results file has exactly one commit [recomputed from git history]. The repository holds no run log, so "run once" rests on these statements and on that history.

The rules were registered in `PI_PHASE1_PREREG_2026-12-04.md`, commit 01b3f2f, sha256 (LF) `3e2171d383df463ccbd9c77f7e0b270685678c615f4a844d5f28833a875a4e34` [BRM:8]. The blind-session scorer, schedule and tests are commit 7c2137f, the runbook f647c3b and the freeze note 4b0bdb8 [recomputed from git history]. The 12 files of the freeze note match their hashes [FRZ:9-20] [recomputed].

| Results file | sha256 (LF) [recomputed] |
|---|---|
| `notes/PI_INTERVAL_CURVE_RESULTS_2026-12-04.md` | `45085c3af3ea2a74e893d9f9ca8ff2a14036c77370392e941ea25b4083aa5e91` |
| `notes/PI_INTERVAL_CURVE_RESULTS_2026-12-04.json` | `8223201e8821c582bf0664a411978179e73efad7667e7281e99cabe51af21c4b` |
| `notes/PI_BLIND_SESSION_RESULTS_2026-12-06.md` | `0d962436197b1c37879e58495f20a63775efa80c227df86b6dddbbff75009fd5` |
| `notes/PI_BLIND_SESSION_RESULTS_2026-12-06.json` | `9c709b9bb06d60a946aa9fcfc6abc01474a44139bb4856b39e3d69b544e96028` |
| `notes/PI_SESSION_FITS_RESULTS_2026-12-04.md` | `ba8a650888f7cd6930d790832e98d70ff9641f46883379db0ca71b357d5c2c39` |
| `notes/PI_SESSION_FITS_RESULTS_2026-12-04.json` | `2118fad6bcfd42af8f3b98c8ce276dd0d55baa96ba0477d1597f2af082bf625f` |

The hashes of IRM and IRJ equal those quoted in [RDG:7]; the hash of IRJ equals the one the fits run read [FRM:25].

### 1.3 Facts of the blind sitting (user-supplied, not opened by CC)

- Sitting on Sun 2026-12-06 (weekday [recomputed]; date in [BRM:1]). The network was a phone hotspot. The receiver ran in dry run, not live (the planned dry run is in [FRZ:41]).
- Throttle flags and temperature of the Pi: before the blind session 0x0 and 48.312 C; after it 0x80000 and 51.54 C. The time of each reading is not stated; this note makes no comparison between these values and any value in the results files.

## 2. Results in plain words

### 2.1 Hold-last and the two models at 1, 5 and 100 readings ahead

Sessions and roles [IRM:35-37]: run 1 (2026-10-30), v0 and v1 in-sample; Monday (2026-11-09, second attempt), v0 out-of-sample and v1 in-sample; Saturday trial set (14 Nov), both out-of-sample. The blind session of 2026-12-06 is blind to the models and the schedule [BRM:3]. Sessions are never pooled.

| Session | Readings ahead | n | Hold-last MAE (C) | v0 skill ratio (class) | v1 skill ratio (class) | Source |
|---|---|---|---|---|---|---|
| run 1 | 1 | 660 | 0.460 | 1.194 (loses) | 1.059 (loses) | [IRM:91] |
| run 1 | 5 | 656 | 1.242 | 1.321 (loses) | 1.021 (no clear difference) | [IRM:94] |
| run 1 | 100 | 561 | 7.930 | 0.806 (beats) | 0.951 (no clear difference) | [IRM:102] |
| Monday | 1 | 1240 | 0.379 | 1.454 (loses) | 1.059 (loses) | [IRM:197] |
| Monday | 5 | 1236 | 0.714 | 2.234 (loses) | 1.012 (no clear difference) | [IRM:200] |
| Monday | 100 | 1141 | 6.801 | 0.909 (beats) | 0.976 (no clear difference) | [IRM:208] |
| Saturday | 1 | 2597 | 0.363 | 1.716 (loses) | 1.185 (loses) | [IRM:289] |
| Saturday | 5 | 2593 | 0.478 | 4.244 (loses) | 1.822 (loses) | [IRM:292] |
| Saturday | 100 | 2498 | 3.660 | 1.299 (loses) | 1.307 (loses) | [IRM:300] |
| blind session | 1 | 1277 | 0.403 | 1.287 (loses) | 1.066 (loses) | [BRM:44], [BRJ:2186], [BRJ:2194] |
| blind session | 5 | 1273 | 0.795 | 1.821 (loses) | 1.052 (loses) | [BRM:47], [BRJ:5084], [BRJ:5092] |
| blind session | 100 | 1178 | 6.418 | 1.006 (no clear difference) | 1.195 (loses) | [BRM:55], [BRJ:12812], [BRJ:12820] |

In words: at 1 reading ahead both models lose to hold-last in all four sessions. At 5 readings ahead v0 loses in all four; v1 shows no clear difference in run 1 and Monday and loses in Saturday and in the blind session. At 100 readings ahead v0 beats hold-last in run 1 and Monday, loses in Saturday and shows no clear difference in the blind session; v1 shows no clear difference in run 1 and Monday and loses in Saturday and in the blind session. The 12 intervals of each session are in [IRM:91-102], [IRM:197-208], [IRM:289-300] and [BRM:44-55].

### 2.2 The interval curve (cards QI-1 to QI-5, three existing sessions)

The run passed its own reader check: 660, 1240 and 2597 pairs at one reading ahead, equal to the registered counts; 780 stored cells reproduced to 9 decimals, largest absolute difference 0 [IRM:26-27]. The 12 tested intervals are 1, 2, 3, 5, 7, 10, 15, 20, 30, 50, 70 and 100 readings [IRM:10]. The smallest F0 origin count in the 36 session-by-interval cells is 561 (run 1, 100 readings) [IRM:102].

| Card | Statement | v0 | v1 | Source |
|---|---|---|---|---|
| QI-1 | The model overtakes hold-last as the interval grows | NOT DECIDABLE (a crossover in 1 of 3 sessions) | INCONSISTENT WITH (a crossover in 0 of 3 sessions) | [IRM:51-52] |
| QI-2 | Error growth with the interval is mostly load-limited | NOT DECIDABLE | CONSISTENT WITH | [IRM:56-57] |
| QI-3 | The lean has the same sign in all sessions | INCONSISTENT WITH | INCONSISTENT WITH | [IRM:61-62] |
| QI-5 | The miss depends on CPU level | NOT DECIDABLE | NOT DECIDABLE | [IRM:70-71] |
| QI-5 | The miss depends on starting temperature | NOT DECIDABLE | NOT DECIDABLE | [IRM:72-73] |

- **QI-1.** The only crossover is v0 in run 1, at 50 readings; Monday and Saturday have none for v0, and no session has one for v1 [IRM:51-52]. A crossover needs at least 3 tested intervals from the interval on [PRE:61].
- **QI-2.** At the four longest intervals (30, 50, 70, 100) v0 is mostly load-limited in 1 of 3 sessions and mostly formula-limited in 1 of 3 (load-limited and formula-limited intervals of 4: run 1 4 and 0, Monday 1 and 1, Saturday 0 and 4). v1 is mostly load-limited in 2 of 3 sessions and mostly formula-limited in 1 of 3 (run 1 4 and 0, Monday 3 and 0, Saturday 0 and 3) [IRM:56-57]. At 100 readings the share of the model's MAE that the oracle removes is, for v0, 0.75, 0.57 and 0.22 and, for v1, 0.76, 0.76 and 0.29 (run 1, Monday, Saturday) [IRM:119], [IRM:225], [IRM:317]. A formula-limited label does not say which part of the formula is responsible [RDG:79].
- **QI-3.** The sign of the F0 bias differs between sessions at 12 of 12 intervals for both models [IRM:61-62]. Bias in C at 1 and at 100 readings ahead:

| Session | v0 at 1 | v0 at 100 | v1 at 1 | v1 at 100 | Source |
|---|---|---|---|---|---|
| run 1 | 0.144 | 0.464 | 0.088 | 1.541 | [IRM:125], [IRM:136] |
| Monday | -0.280 | -2.484 | -0.034 | -0.954 | [IRM:231], [IRM:242] |
| Saturday | 0.503 | 3.537 | 0.164 | 3.284 | [IRM:323], [IRM:334] |

- **QI-4.** No class beyond "step-limited" [PRE:68]. Hold-last's MAE first reaches 0.538 C at 2 readings ahead in run 1, at 3 in Monday and at 7 in Saturday [IRM:66].
- **QI-5.** For CPU level no interval was counted (0 of 0), so the label is NOT DECIDABLE for both models. For starting temperature the ranking of the bands agrees between run 1 and Monday at 2 of 12 counted intervals for v0 and at 5 of 12 for v1; the rule needs at least half [IRM:70-73], [PRE:72].
- **Model-worse strata** (at least 100 origins and a skill ratio of 1.05 or more for both models), F0, all origins: run 1 at 1, 7, 10, 15, 20 and 30 readings ahead; Monday at 1; Saturday at all 12 intervals [IRM:77-79].

### 2.3 The blind session of 2026-12-06 (scored once)

- **What was scored.** Label: not_settled. The runner's log ended as completed, 19 of 19 registered phases were logged; 1480 readings; 1277 eligible pairs; in-span pairs not scored 0 (share 0.000); 19 blocks, all with 5 pairs or more [BRM:16-19]. The opening idle window did not settle (settle range of the last 300 s 1.614 C; the registered check is 1.076 C, [BRM:73], [PRE:153]); it was labelled and still scored, as registered [PRE:153].
- **K1 to K6** (value and threshold are copied from the results; K4 is the absolute-bias criterion, at most half a sensor step [PLAN:84]):

| Model | Criterion | Outcome | Value | Threshold | n |
|---|---|---|---|---|---|
| v0 | K1 | not met | 0.518 | 0.349 | 1277 |
| v0 | K2 | not met | 0.511 | 0.373 | 646 |
| v0 | K3 | not met | 0.527 | 0.379 | 631 |
| v0 | K4 | met | 0.239 | 0.269 | 1277 |
| v0 | K5 | not met | 0.331 | 0.509 | 1277 |
| v0 | K6 | not met | 5 | 13 | 19 |
| v1 | K1 | not met | 0.429 | 0.349 | 1277 |
| v1 | K2 | not met | 0.410 | 0.373 | 646 |
| v1 | K3 | not met | 0.449 | 0.379 | 631 |
| v1 | K4 | met | 0.032 | 0.269 | 1277 |
| v1 | K5 | not met | 0.435 | 0.509 | 1277 |
| v1 | K6 | not met | 7 | 13 | 19 |

Source: [BRM:24-36]. For each model K4 is met and K1, K2, K3, K5 and K6 are not met.

- **Interval table.** At 1, 5 and 100 readings ahead see 2.1; the 12 intervals are [BRM:44-55]. Hold-last's MAE is step-limited at 1 and 2 readings ahead and not at 3 or more [BRM:44-55]. Neither model has a crossover [BRM:57].
- **BP1 to BP5**, written before the data existed:

| Id | Prediction | Status | Values | Source |
|---|---|---|---|---|
| BP1 | at 1 reading both v0 and v1 lose to hold-last: skill ratio at least 1.05 | met | ratio v0 1.287, v1 1.066 (n 1277) | [BRM:65] |
| BP2 | at 5 readings neither model beats hold-last: skill ratio at least 1.00 for both | met | ratio v0 1.821, v1 1.052 (n 1273) | [BRM:66] |
| BP3 | at 100 readings the oracle removes at least half of the miss: removed share at least 0.5 for both models | met | removed share v0 0.643, v1 0.775 (n 1178) | [BRM:67] |
| BP4 | v0 leans warm when idle: bias in the idle regime at least 0.0538 C at one reading | met | bias 0.198 C (n 189) | [BRM:68] |
| BP5 | at 100 readings v0 beats hold-last: skill ratio at most 0.95 | not met | ratio 1.006 (n 1178) | [BRM:69] |

Four predictions are met and one is not met.

- **QW-1 (resting temperature).** The opening idle level is 51.268 C over 180 readings. The three earlier levels are 48.440, 49.180 and 47.323 C [PRE:166]. The range of the four levels is 3.945 C; the class is CONSISTENT WITH. The class would change from NOT DECIDABLE only below 47.244 C or above 49.259 C [BRM:73-75]. No room reading exists, so attributing any shift to ambient stays NOT TESTABLE [BRM:77].
- **QW-2 (throttle flags and clock on the hot hold).** The logger was given. Hardware rows in the span: 221. Rows at or above 61 C: 67 (usable 67, unreadable 0). Rows showing the soft limit: 67. Soft limit on this board: engaged. Clock effect on the miss: NOT EVALUABLE [BRM:81-83]. The registered rule counts a row as showing the soft limit if bit 3 is set or the arm clock is at or below 1.25 GHz [PRE:185]. The results note does not report how many of the 67 rows meet each part of that rule, and this note does not tabulate the stored rows (they start at [BRJ:13922]).

### 2.4 The per-session fits (cards QW-3 and QW-4, three existing sessions)

None of the three sessions is blind; this is a model fit on sessions that were already seen and it changes no existing model [FRM:34]. The reader checks passed [FRM:27-30].

**QW-3, one fit per session** (best time constant tau, intercept `a`, slope `b` in C per percent CPU; a block-bootstrap range of tau is a rough range, too narrow, [FRM:78]):

| Session | Pairs | Best tau (s) | `a` (C) | `b` | Steady value at 100 percent CPU, `a` plus 100 `b` (C), no label | Spread over the best three taus (C) | Tau range, 5th to 95th percentile (s) | Source |
|---|---|---|---|---|---|---|---|---|
| run 1 | 3711 | 30 | 51.5452 | 0.18223 | 69.768 | 1.849 | 20.0 to 60.0 | [FRM:45-46], [FRM:70], [FRM:74], [FRM:84] |
| Monday | 7191 | 45 | 53.1849 | 0.21978 | 75.163 | 1.051 | 30.0 to 60.0 | [FRM:90-91], [FRM:115], [FRM:119], [FRM:129] |
| Saturday | 15333 | 60 | 48.2080 | 0.31725 | 79.933 | 2.492 | 45.0 to 60.0 | [FRM:135-136], [FRM:160], [FRM:164], [FRM:174] |

No best tau is on an edge of the grid [FRM:46], [FRM:91], [FRM:136]. The registered rule for a pair of sessions: the tau part is stable if the larger best tau is at most 1.5 times the smaller and neither is on an edge, not stable if the ratio is above 2; the `a` part is stable if the two values differ by at most 0.538 C and not stable if by more than 1.076 C; otherwise NOT DECIDABLE [PRE:97].

| Pair | Best taus (s) | Ratio | Tau part | Difference of `a` (C) | `a` part | Source |
|---|---|---|---|---|---|---|
| run 1 and Monday | 30 and 45 | 1.500 | stable | 1.640 | not stable | [FRM:182] |
| run 1 and Saturday | 30 and 60 | 2.000 | NOT DECIDABLE | 3.337 | not stable | [FRM:183] |
| Monday and Saturday | 45 and 60 | 1.333 | stable | 4.977 | not stable | [FRM:184] |

Structure: not stable (2 of 6 parts stable, 3 not stable, 1 not decidable) [FRM:186]. `b` by session, with no rule: run 1 0.18223, Monday 0.21978, Saturday 0.31725 [FRM:188]. The prediction written before the data, that `a` would be "not stable" for at least one pair: met [FRM:190].

**QW-4, leave one session out.** Rule (a), ratio at most 1.05 at 1 reading ahead, needed in 3 of 3 folds: satisfied in 1 of 3 folds (fold i no, ii yes, iii no); not met. Rule (b), ratio at most 0.95 at 100 readings ahead, needed in at least 2 of 3 folds: satisfied in 0 of 3 folds; not met [FRM:194-195].

| Fold | Trained on; tested on | Fitted model (tau s, `a` C, `b`) | Ratio at 1 (n) | Ratio at 5 (n) | Ratio at 100 (n) | Extrapolation listing | Source |
|---|---|---|---|---|---|---|---|
| i | run 1 and Monday; Saturday | 60.000, 52.1591, 0.22606 (read from the stored interval results, not refitted) | 1.185 (2597) | 1.822 (2593) | 1.307 (2498) | not listed | [FRM:202], [FRM:204], [FRM:210], [FRM:213], [FRM:221] |
| ii | Monday and Saturday; run 1 | 90.000, 49.0914, 0.29744 | 1.044 (660) | 0.974 (656) | 1.202 (561) | listed as an extrapolation | [FRM:226], [FRM:228], [FRM:234], [FRM:237], [FRM:245] |
| iii | run 1 and Saturday; Monday | 60.000, 48.7805, 0.26141 | 1.129 (1240) | 1.318 (1236) | 1.138 (1141) | listed as an extrapolation | [FRM:250], [FRM:252], [FRM:258], [FRM:261], [FRM:269] |

## 3. The go/no-go sheet (section 4.2 of the plan), filled with measurable values and not answered

"What measures it" is copied from the plan. Status words: MEASURED (a number in a results file), CALENDAR ARITHMETIC (weekday, date and day count [recomputed]), USER-SUPPLIED (the student's word, not opened by CC), PROFESSOR-ONLY and STUDENT-ONLY (only that person can fill the cell, which is left empty), UNKNOWN. A row with two kinds of evidence lists both statuses. UNVERIFIED is written in the value cell where the plan uses it.

### 3.1 The sheet

| # | Question | What measures it (copied from the plan) | Value found | Source | Status |
|---|---|---|---|---|---|
| Q1 | Which condition is in force: "benchmark satisfactory" (NOT met, [BRS:13]) or "decide after Phase 1" (the user's report)? | the professor's email or a written reply; yes/no | | [PLAN:362] | PROFESSOR-ONLY |
| Q2 | Did Phase 1 answer both questions at the pre-registered level? | QI-1: every session classified; QW cards: how many of E2, E4, E9, E10 moved off NOT DECIDABLE | QI-1: v0 NOT DECIDABLE, v1 INCONSISTENT WITH; a crossover in 1 of 3 sessions for v0 and 0 of 3 for v1; smallest F0 origin count 561. E items under the mapping of 3.2: 1 of 4 moved off NOT DECIDABLE (E10, CONSISTENT WITH); E4: soft limit engaged, clock effect NOT EVALUABLE; E2 and E9: no registered result applies their rule | [PLAN:363], [IRM:51-52], [IRM:102], [BRM:74], [BRM:82-83], 3.2 | MEASURED |
| Q3 | Is the decision day on or before the latest start of section 4.3? | calendar arithmetic | Decision day Tue 8 Dec 2026. Latest start: case A with one retry day Thu 10 Dec; case A with no retry Fri 11 Dec; case B with one retry day Wed 9 Dec; case B with no retry Thu 10 Dec. Days from the decision day to each of these: 2, 3, 1 and 2. Which case applies is UNKNOWN (whether a skeleton was built) | [PLAN:364], [PLAN:379-384], [PLAN:405], [PLAN:527], 3.3 | CALENDAR ARITHMETIC / UNKNOWN |
| Q4 | Is the Pi available for one more sitting no later than Sat 12 Dec? | the loan end confirmed in writing (D-7); the sitting-1 bring-up result | UNVERIFIED. Loan end Fri 18 Dec 2026 is the student's word; no written confirmation is in the files, and the hand-back time is UNKNOWN. Sat 12 Dec is 6 days before Fri 18 Dec. Bring-up of sitting 1: the SHA-256 of the six program files on the Pi equal the repository table (user-supplied); the chain ran 19 of 19 phases with 1480 readings and 221 hardware rows (measured) | [PLAN:365], [PLAN:461], [PLAN:530], [SMAP:354], [BRM:18-19], [BRM:81] | USER-SUPPLIED / MEASURED / CALENDAR ARITHMETIC |
| Q5 | Can a real application run on this board as it is? | desktop and browser facts from the read-only checks of sitting 1 | The Pi boots to a text console (multi-user.target). chromium: found. chromium-browser: not found. firefox: found. libreoffice: not found. soffice: not found. Debian GNU/Linux 13 (trixie), kernel 6.18.50+rpt-rpi-v8. vcgencmd: found. MemTotal 926764 kB; MemAvailable about 735800 kB at that moment. Root disk 14G, 5.6G used, 7.5G available. The SHA-256 of the six program files on the Pi equal the repository table (which six files and which table are not stated; [PRE:25-30] lists six program files and [FRZ:22] speaks of eight files copied to the Pi) | [PLAN:366], [PRE:199]; user-supplied, not opened by CC | USER-SUPPLIED |
| Q6 | Are at least 6 user hours free in the three days around the sitting, including one block of 3 to 4.5 h? | the user's answer (D-3) | | [PLAN:367] | STUDENT-ONLY |
| Q7 | Which sentence of the report would Phase 2 change? | write the sentence first; if none, no-go | | [PLAN:368] | STUDENT-ONLY |
| Q8 | What is cut first? | order proposed: O3, O4, O2, extra applications, a second board, a new model | The plan's proposed order, quoted: "O3, O4, O2, extra applications, a second board, a new model". The cut order is the student's decision | [PLAN:369] | STUDENT-ONLY |
| Q9 | Does what the email asks for need real applications? | the email text | | [PLAN:370] | PROFESSOR-ONLY |
| Q10 | If the sitting fails (guard stop, lost link, bad file), is there a retry day before Sun 13 Dec? | the schedule slots of 5.1 | The plan's schedule names Sat 12 Dec as "retry slot for sitting 2 (or writing)"; its sitting 2 is Thu 10 Dec, the analysis freeze Sun 13 Dec, so Fri 11 Dec and Sat 12 Dec lie between, one of them a named retry slot. Sitting 1 had no fallback day. A Phase 2 sitting of 3 to 4.5 h does not fit a 2 h weekday; it needs a second block, for example Sat 12 Dec (then no retry slot) or Sun 13 Dec, and neither was offered. Hours on Sat 5, Sat 12 and Sun 13 Dec were not stated: UNKNOWN | [PLAN:371], [PLAN:407-410], [PLAN:526], [PLAN:539-540] | CALENDAR ARITHMETIC / UNKNOWN |

### 3.2 Q2 in detail: the E items

Mapping used for the count: an E item counts as moved off NOT DECIDABLE only if a registered Phase 1 result gives CONSISTENT WITH or INCONSISTENT WITH to that item's own rule in `PI_ERROR_DIAGNOSIS_PLAN_2026-11-20.md`. A result that bears on an item by topic only is listed and not counted.

| E item | Label before Phase 1 | Registered Phase 1 result that applies the item's own rule | Label | Counted as moved |
|---|---|---|---|---|
| E10, the idle level moves between sessions | NOT DECIDABLE [PLAN:118] | QW-1: the rule of [DGP:118] with four levels [PRE:166] | CONSISTENT WITH [BRM:74] | yes |
| E4, clock and soft limit | NOT DECIDABLE [PLAN:112] | QW-2, clock effect on the miss: the rule of [DGP:68], [PRE:187] | NOT EVALUABLE [BRM:83]; the other QW-2 statement is engaged [BRM:82] | no |
| E2, one time constant | v0 CONSISTENT WITH (arithmetic only), v1 NOT DECIDABLE [PLAN:110] | none: no registered Phase 1 result applies the rule of [DGP:52] | none | no |
| E9, non-linear steady state | NOT DECIDABLE after the errata [PLAN:117] | none: no registered Phase 1 result applies the rule of [DGP:110] | none | no |

Count: 1 of 4. Results that bear on E2 and E9 by topic only, not counted: QW-3 tau part stable in 2 pairs and NOT DECIDABLE in 1; QW-3 `a` part not stable in 3 of 3 pairs; the steady value at 100 percent CPU carries no label [FRM:70], [FRM:182-184]. The plan itself says E2, E4, E9 and E10 need new data [PLAN:271]. For E2, E4 and E9, [DGP:149] describes that data as holds at fixed CPU levels of at least 20 minutes; the blind schedule has no such hold [PRE:121-141].

### 3.3 Calendar arithmetic (Q3, Q4 and Q10)

Weekdays and dates were recomputed with a scratch script; every weekday name the plan uses for these dates agrees with the recomputation.

| Date (2026) | Weekday | What the plan or the student says | Source |
|---|---|---|---|
| Fri 4 Dec | Fri | the professor's report email received (user-supplied, not opened by CC) | |
| Sun 6 Dec | Sun | the Pi sitting | [PLAN:403] |
| Tue 8 Dec | Tue | decision day: Phase 1 synthesis and the sheet; "decide Go / No-Go / smallest". A meeting at 4:30 pm was proposed by the student; whether it is confirmed is UNKNOWN (user-supplied) | [PLAN:405] |
| Wed 9 Dec | Wed | latest start, case B with one retry day | [PLAN:384] |
| Thu 10 Dec | Thu | latest start, case A with one retry day and case B with no retry; the plan's sitting 2 | [PLAN:379], [PLAN:384], [PLAN:407] |
| Fri 11 Dec | Fri | latest start, case A with no retry; analysis | [PLAN:380], [PLAN:408] |
| Sat 12 Dec | Sat | last sitting day; retry slot | [PLAN:387], [PLAN:409] |
| Sun 13 Dec | Sun | analysis freeze | [PLAN:410] |
| Mon 14 to Wed 16 Dec | Mon to Wed | writing; the report is due Wed 16 Dec | [PLAN:5], [PLAN:411-413] |
| Fri 18 Dec | Fri | Pi loan end, the student's word, UNVERIFIED | [PLAN:530] |

| Case | Rule of the plan | Latest start D | Days from Tue 8 Dec to D |
|---|---|---|---|
| A, one retry day | D plus 3 at most Sun 13 Dec | Thu 10 Dec | 2 |
| A, no retry | D plus 2 at most Sun 13 Dec | Fri 11 Dec | 3 |
| B, one retry day | D plus 4 at most Sun 13 Dec | Wed 9 Dec | 1 |
| B, no retry | D plus 3 at most Sun 13 Dec | Thu 10 Dec | 2 |

Source for the rules: [PLAN:377-384]. The plan notes that its own schedule uses D = Tue 8 Dec, one step earlier than the case B limit [PLAN:385]. Sun 13 Dec is 1 day after Sat 12 Dec, and Wed 16 Dec is 3 days after Sun 13 Dec [recomputed].

## 4. What the results cannot show, and the UNKNOWN list

### 4.1 What the results cannot show (copied from the results and registration notes)

- Blind session: "One board, one room, one sensor with a 0.538 C step. A generator of the same kind as run 1; no new program." "Blind to the models and to the schedule only: the rules were written after three other sessions had been looked at." "The oracle variants use information not available at prediction time and are descriptive only." [BRM:87-89]
- Interval curve: "None of the three sessions is blind." "Overlapping origins are not independent, so no p-value is computed. The bootstrap ranges resample whole blocks and are a rough range, not a test. For intervals of 20 readings or more the windows of an origin cross block boundaries, so the range is too narrow." "Saturday has no origin above 50 percent CPU." "A stratum with fewer than 100 origins is not evaluable." [IRM:31], [IRM:40], [IRM:42], [IRM:43]
- Interval curve: "How much of the error is quantisation is NOT DECIDABLE here: the continuous truth is not observed." [RDG:112]
- Per-session fits: "None of the three sessions is blind. This is a model fit on sessions that were already seen, and it changes no existing model; nothing fitted here is saved or used elsewhere." "Overlapping pairs are not independent, so no p-value is computed." [FRM:34], [FRM:36]
- Per-session fits: "The scheme is held out by construction, not blind: the grid, the form and the metrics were chosen after all three sessions were seen." [FRM:274]
- Registration: "One board, one room, one sensor with a 0.538 C step; three existing sessions that were all looked at; a blind session that is blind to the models and the schedule only; a generator of the same kind as run 1; no new program; an unverified chain (sender, receiver and logger running together has not been tried on this board); no ambient reading; a soft limit that may or may not act on this board." [PRE:216]

### 4.2 UNKNOWN and UNVERIFIED

1. The professor's email beyond what the student supplied. User-supplied, not opened by CC: it lists sections 1 to 11 and an appendix "How AI was used in this work" of at least one page; it is due Wed 16 Dec 2026; it states no page limit, file format, citation style or submission method. Whether its sections need real applications (Q9): UNKNOWN to CC [PLAN:468], [PLAN:527].
2. Which Phase 2 gate is in force, and whether D1 to D10 were answered orally [PLAN:130-131], [PLAN:472].
3. The Pi loan end, Fri 18 Dec: UNVERIFIED; the hand-back time that day is UNKNOWN [PLAN:461], [PLAN:530], [SMAP:354].
4. Whether the meeting of Tue 8 Dec at 4:30 pm is confirmed (user-supplied; the student proposed it).
5. The student's hours: the recorded answer is "at most 2 h on weekdays and one 4 to 5 h block on Sun 6 Dec"; hours on Sat 5, Sat 12 and Sun 13 Dec were not stated and are counted as 0 in the plan [PLAN:526]. Real hours of CC and of the student: all effort figures are estimates [PLAN:479].
6. Whether a Phase 2 skeleton was built under D-4, so whether case A or case B of 3.3 applies [PLAN:527].
7. The temperature at which the throttle flags first appear in the blind session. [BRM:81-82] reports the class "engaged" on rows at or above 61 C; the results notes do not give a lower temperature, so whether the soft limit is 60 or 70 C on this board stays UNKNOWN here [PLAN:473]. [SMAP:357] was written before the sitting. How many of the 67 rows meet the bit-3 part and how many only the clock part of the rule is not reported in the results notes.
8. The time at which the student's readings of the Pi (48.312 C before and 51.54 C after the sitting) were taken (user-supplied).
9. Which six program files, and which repository table, the student's "equal" refers to ([PRE:25-30], [FRZ:22]).
10. The operating temperature range of the Pi 3 B+ [PLAN:474]; the origin of the 0.538 C sensor step [PLAN:475]; whether the board's kernel exposes hardware event counters [PLAN:477].
11. Whether the receiver and logger CPU numbers agree in practice: the sitting recorded both streams [PRE:148], and the blind results note reports no comparison [PLAN:476].
12. No room reading exists; attributing any idle-level shift to ambient stays NOT TESTABLE [BRM:77], [PLAN:531].
13. The facts of Q5 and of 1.3 are the student's word and were not checked.
14. From the source-map register: the versions of Eclipse Ditto, Mosquitto, Telegraf and the Helm chart; whether `pi_0` events reach InfluxDB and Grafana; the silence-detection delay on a live twin; the cause of the dry-run outage and of bit 19 in Session 1 [SMAP:350-356].

Nothing in this note changes a rule, a threshold, a card or a registered result. Amendments: none.
