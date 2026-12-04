# Pi twin: plan to finish Phase 1 and prepare the Phase 2 decision (2026-12-01)

**DRAFT. EXPLORATORY.** This is a plan. It contains no code and no new result. Nothing was run, fitted or changed to write it: no Pi, no SSH, no cluster, no network except reading public Raspberry Pi pages (three were read; a fourth, the product brief, could not be). The Pi 3 B+ has no electrical-draw measurement; this note speaks of CPU %, memory % and temperature only. Wording for every statement about data: "in these recorded sessions".

Today is Tuesday 2026-12-01. The Pi is OFF. The final deliverable is a written report due Wednesday 2026-12-16. The professor's email that says what the report must cover has NOT arrived; nothing here guesses its content.

## One-screen summary

1. Status: DRAFT, EXPLORATORY plan. Nothing run, fitted or changed. All 10 input files matched their expected SHA-256 (section 7).
2. Where things stand (stored numbers, in these recorded sessions): at one step (about 3 s) hold-last ("same as now") has the lowest error in all 3 sessions and both models lose to it. At 100 readings (about 300 s) v0 beats hold-last in 2 of 3 sessions, never on the Saturday set. Knowing the real CPU (oracle) removes most long-interval error in 2 sessions, not on Saturday.
3. Recommended path: (A) one new laptop tool answers Q-INTERVAL on the existing logs (cards QI-1 to QI-5); (B) two laptop fits probe Q-WHY (QW-3 per-session fits, QW-4 leave-one-session-out); (C) ONE combined Pi sitting on Sun 6 Dec: blind session, hot hold with clock and throttle flags, idle windows, read-only Pi facts; (D) Phase 1 write-up and the go/no-go sheet on Tue 8 Dec; (E) analysis freeze Sun 13 Dec; writing Mon 14 to Wed 16 Dec.
4. Dropped: programs at the same CPU % (already tested, E3), a memory term (already tested, E7), and "the baseline's error equals the natural change" as a test (it is an identity, no testable prediction; it is used only as a scale).
5. Five biggest unknowns: (1) the professor's email; (2) the user's hours per day; (3) the Pi loan end (Fri 18 Dec per the user, UNVERIFIED; first said 19 Dec) and the Pi's state after weeks off; (4) what "prediction interval" means (assumed: how far ahead); (5) whether the soft temperature limit (60 or 70 C, the Raspberry Pi pages disagree) acts on this board. Also open: which Phase 2 gate is in force.
6. Decisions needed from the user (section 6, D-1 to D-10): meaning of "prediction interval"; Pi sitting yes or no; hours per day; CC time spent on Phase 2 preparation before the gate; which models go into the blind run; Phase 2 options O2 to O4 out of scope; Pi return date; room thermometer; writing reserve; cut order if the email changes the scope.
7. Effort in hours (my estimates; the repository holds no timing records): Phase 1 CC 32 to 45, user 9 to 12. Smallest useful Phase 2 (only if Go) CC 22 to 30, user 6 to 9. Writing CC 10 to 14, user 8 to 10. Total CC 64 to 89, user 23 to 31.
8. Critical path: answers to D-1 to D-10 (Tue 1) -> pre-registration signed off (Wed 2) -> blind scorer frozen and hashed (Fri 4) -> Pi sitting (Sun 6) -> scored once (Mon 7) -> go/no-go (Tue 8) -> if Go: Phase 2 pre-registration (Wed 9), sitting (Thu 10), analysis (Fri 11), retry slot (Sat 12) -> analysis freeze (Sun 13) -> writing (Mon 14 to Wed 16).
9. Phase 2 window (smallest useful version, section 4.3): earliest start Mon 7 Dec; latest Thu 10 Dec with a pre-built skeleton and one retry day (Wed 9 Dec if nothing is pre-built). The schedule uses Tue 8 Dec. The Pi return date is UNVERIFIED.
10. Blocked on the professor's email: the report outline, whether Phase 2 appears in it, any new required analysis. Everything else proceeds.
11. Added 2026-12-04: all ten decisions are recorded in section 8. The stated hours (D-3) leave no fallback day for the Sun 6 sitting and no 3 to 4.5 h block for a Phase 2 sitting on Thu 10 Dec; see 8.2.

## 1. How to read this note

**Status words.** READ: I saw it in the file (file and line given). INFERRED: my reasoning from named facts. UNKNOWN: not checked or not checkable. UNVERIFIED-INPUT: a claim from an input file whose SHA-256 did not match; none was needed (all matched).

**Citations** use `[KEY:line]` or `[KEY:a-b]`. Keys:

| Key | File |
|---|---|
| DES | `notes/PI_NEXT_VALUE_EVAL_DESIGN_2026-11-20.md` |
| RES | `notes/PI_NEXT_VALUE_EVAL_RESULTS_2026-11-20.md` (the stored JSON of the same name is cited by key path) |
| DGP | `notes/PI_ERROR_DIAGNOSIS_PLAN_2026-11-20.md` |
| DGR | `notes/PI_ERROR_DIAGNOSIS_RESULTS_2026-11-20.md` |
| ERR | `notes/PI_ERROR_DIAGNOSIS_ERRATA_2026-11-20.md` |
| RSR | `notes/PI_TEMP_ACCURACY_RESEARCH_2026-11-20.md` |
| INT | `notes/PI_ACCURACY_BY_INTERVAL_2026-11-29.md` |
| P2P | `notes/PI_TWIN_PHASE2_PLAN_2026-11-17.md` |
| BRS | `notes/PI_TWIN_QUERY_BENCHMARK_RESULTS_2026-11-17.md` |
| R14 | `notes/PI_TEMP_PREDICTION_RESEARCH_2026-11-14.md` |
| V1D | `notes/PI_MODEL_V1_DESIGN_2026-11-14.md` |
| V0J | `notes/PI_MODEL_V0_FROZEN_2026-11-08.json` |
| TRR | `notes/PI_PROC_TRIALS_REPORT_2026-11-15.md` (untracked; read only) |
| APR | `notes/PI_APPS_SESSION_RUNBOOK_2026-11-08.md` |
| TRB | `notes/PI_PROC_TRIALS_RUNBOOK_2026-11-10.md` |
| RUN | `pi/run_apps.py` |
| SND | `pi/pi_sender.py` |
| LOG | `pi/proc_logger.py` |
| SMP | `pi/proc_sampler.py` |
| EVT | `scripts/eval_pi_next_value.py` |
| PRG | `notes/PROGRESS_REPORT_2026-10-13.md` (untracked; read only) |

**Terms** (each explained once):

* **Reading**: one temperature value from the Pi, about every 3 s. The sensor reports on a ladder of steps of 0.538 C (the "sensor step") [DES:54].
* **Interval** or **horizon** h: how many readings ahead a prediction looks. h = 1 is about 3 s; h = 100 is about 300 s. In this note "prediction interval" means this (assumption, decision D-1). It is not the statistical "uncertainty band".
* **Hold-last**: the do-nothing predictor: the next temperature equals the last one. Its miss at horizon h is exactly the natural change of the temperature over h readings.
* **Miss**: prediction minus actual. **MAE**: mean absolute miss in C. **Bias**: mean signed miss; positive means predicted too warm. **RMSE**: square root of the mean squared miss; big misses count more.
* **v0**, **v1**: the two frozen models, one time constant and a straight-line steady state `T_ss = a + b * CPU` [DES:46-47]. **Oracle**: the same model given the real CPU of the interval, which is information not available at prediction time; descriptive only [DES:48].
* **In-sample**: the session was used to fit that model. **Blind**: nobody had looked at the session before the test. No session is blind [DES:67].
* **Block**: a phase or trial of a session [DES:96-97]. **Pre-registration**: writing the rules and thresholds in numbers, hashing them and committing them before running anything.
* **E1 to E11**: the eleven candidate explanations of the diagnosis plan [DGP:22-34]. Classes: CONSISTENT WITH, INCONSISTENT WITH, NOT DECIDABLE (the numbers do not reach the rule). "Consistent with" is never "caused by" [DGP:12].
* **Soft limit**: a temperature at which the firmware lowers the clock. **Hard limit**: the temperature at which throttling becomes strong. **Throttled flags**: the bits printed by `vcgencmd get_throttled` [R14:94].

## 2. Step 2: what is established

All ten input files matched their expected hash (section 7), so no claim below is marked UNVERIFIED-INPUT.

### 2.1 Sessions, models, roles

| # | Claim | File and line | Status |
|---|---|---|---|
| S1 | Three recorded sessions. Run 1 (2026-10-30, receiver log): 762 readings with temperature, 660 scored pairs. Monday (2026-11-09, second attempt, receiver log): 1570 readings, 1240 pairs. Saturday trial set (14 Nov; the files are called `thu_*`, logger): 2700 readings, 2597 pairs | [RES:44-48], [DES:63-65] | READ |
| S2 | v0: `a` 52.843, `b` 0.16036 C per CPU point, tau 20 s; frozen 2026-11-08; its fit sources are the run-1 logs only | [V0J:8-10], [V0J:53-62] | READ |
| S3 | v1 (candidate C1, same form refitted): `a` 52.159, `b` 0.22606, tau 60 s; fitted after seeing run 1 and the Monday session (44 phases, leave-one-phase-out) | [DES:47], [DES:63-65], [V1D:57] | READ |
| S4 | Data roles: run 1 in-sample for both; Monday out-of-sample for v0, in-sample for v1; Saturday out-of-sample for both | [DES:63-65] | READ |
| S5 | No session is blind. The Saturday files were meant to stay closed [V1D:18] but the Phase 1 benchmark opened them and the user has seen its summary [DES:15] | as cited | READ |
| S6 | The only untouched test left is a run that does not exist yet | [V1D:110] | READ |
| S7 | The reading "next real value = next reading of a recorded log, replayed offline" is an assumption of the 2026-11-20 design, never confirmed | [DES:9] | READ (the assumption), UNKNOWN (whether it was confirmed) |

### 2.2 One-step results

| # | Claim | File and line | Status |
|---|---|---|---|
| O1 | At one step hold-last has the lowest MAE in every session. MAE hold-last / v0 / v1: run 1 0.460 / 0.549 / 0.487; Monday 0.379 / 0.551 / 0.401; Saturday 0.363 / 0.622 / 0.430 C | [RES:100], [RES:124], [RES:148]; [RES:395], [RES:419], [RES:443]; [RES:676], [RES:700], [RES:724] | READ |
| O2 | Mechanical outcome of the registered criteria K1 to K6: NOT SATISFACTORY for both models on all three sessions. K4 (absolute bias at most half a step) is met by v1 in all three sessions and by v0 on run 1 only | [RES:54-59], [RES:63-66] | READ |
| O3 | Oracle at one step: v0 0.516 / 0.542 / 0.619 and v1 0.470 / 0.397 / 0.428 C (run 1 / Monday / Saturday). Barely below the causal numbers and still above hold-last | [RES:172], [RES:196], [RES:467], [RES:491], [RES:748], [RES:772] | READ |
| O4 | 45.2, 48.1 and 47.0 % of scored pairs are unchanged; 82.7, 85.4 and 86.8 % change by at most one sensor step | [RES:76], [RES:371], [RES:652]; [DGR:173] | READ |

### 2.3 Interval (horizon) results

The stored intervals are 1, 5, 20 and 100 readings only [DES:102], [DES:188].

| # | Claim | File and line | Status |
|---|---|---|---|
| I1 | Hold-last MAE rises with the interval. Run 1: 0.460, 1.242, 3.068, 7.930 C. Monday: 0.379, 0.714, 2.165, 6.801. Saturday: 0.363, 0.478, 1.022, 3.660 | [INT:28-39] | READ |
| I2 | Lowest MAE: hold-last at 1 and 5 readings in all sessions; v1 at 20 readings on Monday only; v0 at 100 readings on run 1 and Monday; hold-last at all four intervals on Saturday | [INT:28-39] (column "lowest MAE") | READ |
| I3 | The sign of the models' lean differs by session. v0 bias at 1, 5, 20, 100 readings: run 1 +0.144, +0.540, +0.912, +0.464; Monday -0.280, -1.065, -1.968, -2.484; Saturday +0.503, +1.905, +3.422, +3.537 C | [INT:28-39] | READ |
| I4 | On Saturday the oracle does not remove the lean: v0 oracle bias equals v0 bias at 5, 20, 100 readings (1.905, 3.422, 3.537); oracle MAE 2.011, 3.587, 3.711 against 2.027, 3.651, 4.755; hold-last 3.660 at 100 readings | [RES:825], [RES:855], [RES:885] | READ |
| I5 | On run 1 and Monday the oracle removes most of the long-interval error at 100 readings: v1 7.542 to 1.845 (run 1) and 6.639 to 1.579 (Monday); v0 6.388 to 1.620 and 6.185 to 2.674 | [RES:327], [RES:608]; [RSR:91] | READ |
| I6 | The stored JSON holds MAE, RMSE, bias and within-one-step share at horizons 5, 20 and 100 for every stratum (key path `sessions.<s>.horizons.<h>.variants.<variant>.<stratum>.raw`). So lean against scatter can be split from stored numbers | `notes/PI_NEXT_VALUE_EVAL_RESULTS_2026-11-20.json` | READ (key names listed on 2026-12-01) |
| I7 | Strata stored at every horizon: all pairs, CPU band, temperature band, first 60 s after a declared load change against later. Saturday has no origin above 50 % CPU or at 70 C or above, and only 4 origins at 60 to 70 C | [RES:886-894] | READ |
| I8 | "Prediction interval" appears in the notes only as "readings ahead / about s" of the 2026-11-29 table. The statistical meaning is used nowhere | [INT:26] | INFERRED (so D-1) |

### 2.4 The E1 to E11 classes and the errata

Classes of the one registered run [DGR:10-37]. The right-hand column is the reading after the errata.

| E | Classes of the registered run | Reading after errata and notes |
|---|---|---|
| E1 idle level below the models' 0 % level | v0 CONSISTENT WITH; v1 INCONSISTENT WITH | v0 idle-regime bias +0.364, +0.405, +0.607 C; v1 run-1 bias 0.035 C, under the 0.0538 C threshold [DGR:67-83] |
| E2 one time constant | v0 CONSISTENT WITH; v1 NOT DECIDABLE | v0's class is close to arithmetic from tau = 20 s, not independent evidence [ERR:43] |
| E3 equal CPU, different heating | both models and the per-core part NOT DECIDABLE | the runbook rule says the programs differ (4.761 C) [DGR:126] |
| E4 clock and soft limit | v0 and v1 NOT DECIDABLE | [DGR:129-167] |
| E5 sensor step, window | 5a CONSISTENT WITH; 5b v0 NOT DECIDABLE, v1 INCONSISTENT WITH; 5c INCONSISTENT WITH; 5d NOT TESTABLE | [DGR:169-186] |
| E6 logger's own load | at idle CONSISTENT WITH (76 % of the idle CPU number); under load INCONSISTENT WITH (1.7 %); 6b v0 NOT DECIDABLE, v1 INCONSISTENT WITH | [DGR:188-213] |
| E7 memory | v0 NOT DECIDABLE; v1 INCONSISTENT WITH | [DGR:215-233] |
| E8 constant load at long intervals | v0 and v1 NOT DECIDABLE overall | at 20 readings both CONSISTENT WITH; at 100 readings v0 INCONSISTENT WITH and v1 NOT DECIDABLE, most groups empty [DGR:235-252] |
| E9 non-linear steady state | 9a CONSISTENT WITH by the rule | a start-state artefact; the correct reading is NOT DECIDABLE [ERR:37] |
| E10 idle level moves between sessions | NOT DECIDABLE | range 1.856 C, 3.45 steps [DGR:272-277] |
| E11 fit objective was long-horizon | v0 and v1 NOT DECIDABLE | [DGR:279-292] |

The research note's line 98 calls the negative secant slope "second"; it is the first [ERR:51]. What can be settled now and what needs new data: [DGP:130-144].

### 2.5 Gate wording

| # | Claim | File and line | Status |
|---|---|---|---|
| G1 | Phase 1 goal, in the professor's words as the user reported them on 2026-11-20: compare the predicted value with the real next value; research to make the prediction more accurate; if the model is not accurate, find out why | [DES:7] | READ (second-hand) |
| G2 | The professor's condition for Phase 2 was "if the benchmark is satisfactory". The benchmark outcome is NOT SATISFACTORY. The Phase 2 plan was therefore prepared in advance and "whether to start" is decision D1 | [P2P:9-10], [P2P:133], [BRS:13] | READ |
| G3 | The 2026-12-01 account: Phase 1 means (1) find why the models are not accurate and (2) work out the relationship between the prediction interval and the higher error; Phase 2 is decided after Phase 1; report due Wed 16 Dec | no file | UNKNOWN (the user's report in the task text, not verified) |
| G4 | Which Phase 2 gate is in force, G2 or G3 | none | UNKNOWN |
| G5 | The Phase 2 decisions D1 to D10 are open in the 2026-11-17 plan. The seven notes written after it (2026-11-20 to 2026-11-29) mention neither Phase 2 nor D1 to D10 (search count 0 in each) | [P2P:131-142] | READ for the text; UNKNOWN whether any was answered orally |

### 2.6 What the logs record (field names only)

Rule applied: only the field names of the first record of each log file were printed. No value, no count, no statistic. Every first record is a run header, so no per-sample field name can be listed from the logs under this rule. Per-sample fields come from code and notes (READ).

| File | Field names of the first record |
|---|---|
| `receiver_20261030T051323Z.jsonl` (run 1) and `receiver_20261110T030822Z.jsonl` (Monday) | `type`, `started_at_ms`, `protocol`, `thing_id`, `dry_run` |
| `stimulus_pred1.jsonl` (run 1 phases) | `type`, `format`, `seed`, `order`, `n_workers`, `n_cpus`, `pinned_cpus`, `total_s`, `reserve_mib`, `max_temp_c`, `vmrss_kib_baseline`, `t_epoch_ms`, `t_mono_ns` |
| `apps_session_2.jsonl` (Monday phases) | `type`, `format`, `order`, `apps_defined` (per program: `argv`, `env_keys`, `mem_estimate_mib`), `total_s`, `n_cpus`, `reserve_mib`, `max_temp_c`, `temp_c_at_start`, `mem_available_kib_at_start`, `apps_sha256`, `schedule_sha256`, `t_epoch_ms`, `t_mono_ns` |
| `thu_logger.jsonl` (Saturday samples) | `schema_version`, `type`, `t_utc`, `t_epoch_ms`, `t_mono_ns`, `interval_s`, `top_n`, `t_active`, `hw`, `hw_every_s`, `exclude_comms`, `exclude_pids`, `roots_default`, `n_cores`, `mem_total_kib`, `clk_tck`, `page_size`, `pid`, `vcgencmd_found`, `python`, `source_sha256` (`proc_sampler.py`, `proc_logger.py`) |
| `thu_events.jsonl` (Saturday events) | `type`, `format`, `own_pid`, `n_cpus`, `max_temp_c`, `max_mem_pct`, `reserve_mib`, `guard_blind_limit`, `opening_s`, `pre_s`, `run_s`, `rest_stable_s`, `rest_cap_s`, `rest_band_c`, `n_trials`, `order`, `worst_case_s`, `programs` (per program: `argv`, `env_keys`, `mem_estimate_mib`, `expected_comm`, `kind`, `expected_peak_mem_pct`), `temp_c_at_start`, `mem_pct_at_start`, `mem_available_kib_at_start`, `apps_sha256`, `schedule_sha256`, `t_epoch_ms`, `t_mono_ns` |

Does anything relate to throttling or CPU frequency?

| # | Claim | File and line | Status |
|---|---|---|---|
| L1 | In the first records only the Saturday logger header has fields about it: `hw` and `hw_every_s` (hardware readings on and their period) and `vcgencmd_found`. The `max_temp_c` fields are the runner's safety stop, not a throttle record | field names above | READ |
| L2 | The sender reads a CPU-clock value into every receiver sample (`cpu_frequency_khz`). The diagnosis counted clock values for run 1 and Monday | [SND:154], [DGR:137-142] | READ |
| L3 | The sender code has no throttle-flag read: the word `throttled` appears in the Pi code only in the logger files | search of `pi/*.py` | INFERRED (no throttle flag in run 1 and Monday) |
| L4 | The Saturday logger records the reported clock in every sample and, with `--hw`, the arm clock and the raw throttle value every 15 s (480 rows) | [DGP:66], [LOG:348], [SMP:325-327], [SMP:363-364] | READ |
| L5 | Saturday flag counts: 0x0 in 173 rows, 0x80000 in 307 rows; the first non-zero at 59.61 C, 2937 s into the session; 12 rows at 59 C or above, all with an arm clock near 1.4 GHz; the hottest Saturday reading was 60.148 C | [DGR:167], [P2P:62] | READ |
| L6 | Bit 3 (0x8, soft limit active now) and bit 19 (0x80000, soft limit has occurred) per the documentation read on 2026-11-15; since when "has occurred" counts is unresolved | [R14:94], [R14:105] | READ |
| L7 | A flag value of 0x80000 first seen at 59.61 C, with a hottest reading of 60.148 C, is consistent with a soft limit near 60 C having been crossed briefly; bit 3 never appeared and the clock stayed near 1.4 GHz in the 12 hot rows. It does not decide anything | from L5 and L6 | INFERRED |
| L8 | Never recorded: room temperature; a comparison of the sysfs temperature with `vcgencmd measure_temp`; the sender's own load on run 1 and Monday | [DGP:116], [R14:111], [R14:138], [DGP:79-80] | READ |

### 2.7 Raspberry Pi documentation against the 80 C wording

Fetched on 2026-12-01 with the web-fetch helper (this session has no direct fetch tool): three Raspberry Pi pages were read (the `config.txt` documentation, the hardware documentation and the 3 B+ launch post); the fourth address, the product brief PDF, was not read. The fetch tool summarises long pages: only part was returned word for word, so most of the rest is a model summary and is marked "summary". The same facts were found in the earlier note of 2026-11-15 [R14:88-92].

| Topic | What the Raspberry Pi pages say | Status |
|---|---|---|
| Soft limit, 3 B+ | default 60 C; applies to the 3A+ and 3B+ only; raisable to 70 C with `temp_soft_limit`; at the limit the clock drops from 1.4 to 1.2 GHz [R14:90-91] | FETCHED, summary |
| Soft limit, launch post | 1.4 GHz below 70 C and 1.2 GHz above 70 C (word for word in the fetch) | FETCHED |
| Hard limit | 85 C (`temp_limit`, clamped at 85); between 80 and 85 C the Arm cores are throttled progressively; above 85 C the Arm cores and the GPU [R14:89] | FETCHED, summary |
| "80 C thermal throttle" | the launch post uses this wording (word for word in the fetch) | FETCHED |
| Operating temperature range of the 3 B+ | NOT FOUND: the product brief PDF was not read (two redirects to other hosts; the helper stopped) | UNKNOWN |
| Throttle-flag bit meanings | not on the pages read on 2026-12-01; known from the 2026-11-15 fetch [R14:94] | READ (earlier note) |

Comparison with the code: `pi/run_apps.py` says the guard stops everything at 80 C by default and that "80 C is where the Pi 3 B+ starts progressive throttling" [RUN:35-37].

* **No direct conflict** with the pages: the 80 C wording matches the 80 to 85 C band for the Arm cores and the launch-post wording.
* **One gap**: the wording says nothing about the 60 C soft limit that the documentation lists for the 3 B+. The guard sits above it, so hot holds between 60 and 80 C are not stopped and, if the documentation applies, lie in the soft-limit region.
* **Conflicts between the Raspberry Pi pages themselves**: soft limit 60 C (documentation) against 70 C (launch post); hard limit 85 C (documentation) against "80 C thermal throttle" (launch post). Unresolved, as in [R14:92], [R14:103].
* **Our data**: no reading in the fitting pool is above 77.902 C [V1D:106], so the 80 C guard cannot have fired there (INFERRED); the reported clock was 1.4 GHz in all 100 `full_load` readings, which reached 77.902 C [R14:112]. Whether the soft limit acted is UNKNOWN.

### 2.8 Where notes contradict each other, or the documentation

| # | Contradiction or gap | Where | Weight |
|---|---|---|---|
| X1 | Soft limit 60 C against 70 C, hard limit 85 C against "80 C thermal throttle" | Raspberry Pi documentation against launch post | open; decides how E4 can be read |
| X2 | Phase 2 gate: "if the benchmark is satisfactory" (not met) against the 2026-12-01 account (decide after Phase 1) | [P2P:10], [BRS:13] against the user's report | which gate is in force is UNKNOWN |
| X3 | `run_apps.py` states the throttle start at 80 C and omits the 60 C soft limit | [RUN:35-37] | wording gap, not a conflict (2.7) |
| X4 | The Saturday files were to stay closed until Phase 3 [V1D:18]; they were opened by the benchmark [DES:15] | | superseded; the Saturday set is not a holdout |
| X5 | Idle range of the three sessions 1.857 C in the plan against 1.856 C in the results | [DGP:119], [DGR:276] | rounding only |
| X6 | Saturday idle level 47.323 C (diagnosis, from 60 s after the start to the end of the opening) against "opening baseline 47.400 C" in the trial report | [DGR:276], [TRR:16] | INFERRED: different windows |
| X7 | The research note of 2026-11-20 calls the negative slope "second" | [RSR:98] against [ERR:51] | corrected in the errata, note unedited |
| X8 | "Prediction interval" is not in the 2026-11-20 goal; it first appears as a table column on 2026-11-29 | [DES:7], [INT:26] | assumption, D-1 |

## 3. Step 3: Phase 1 completion plan

Two questions: **Q-INTERVAL** (how does the error depend on the prediction interval, and why does it grow) and **Q-WHY** (why are the models not accurate).

### 3.0 Rules shared by every card

* **Reference** everywhere: hold-last. **Sessions are never pooled**; roles as in [DES:63-65]. Eligibility, timestamps and the sensor ladder as in [DES:30-57].
* **Everything on the three existing sessions is EXPLORATORY**, because every session has been looked at [DES:13-17], [DES:67]. A card on new Pi data can be CONFIRMATORY only if its rule is written and hashed before the run.
* **Pre-registration before any run.** One note with all rules in numbers is committed alone; then the tool is built test-first; then it is run once on the real logs with the re-run rule of [DES:192]. A tool takes no option for a threshold or an interval [DES:188]. The frozen tools are imported read-only, never edited; the pinned logs are only read [EVT:61], [EVT:73-75].
* **Minimum evidence**: a cell needs at least 100 origins, else NOT EVALUABLE [DES:119]. Thresholds in C come from the sensor step s = 0.538 C [DGP:14]. Relative thresholds (a 5 % margin on a ratio) are my judgement; no source gives them, and the pre-registration says so.
* **How uncertainty would be estimated.** Neighbouring pairs are not independent samples [INT:14], so no p-value is computed over pooled pairs [DES:98].
  1. List every block's value, as the 2026-11-20 design did [DES:96-98].
  2. Give a rough range by block bootstrap: resample whole blocks with replacement (29, 15 and 11 blocks; [DES:96-97]), 1000 resamples, seed fixed in the pre-registration, 5th to 95th percentile of the session's MAE difference. It is a range, not a test. For intervals of 20 readings or more an origin's window crosses several blocks, so the range is too narrow; say so beside every range.
  3. Count agreement across sessions as "k of 3". It is not a probability.
  4. Scale of the problem: at 100 readings the sessions hold only about 6, 12 and 26 non-overlapping 300 s windows (pairs x 3 s / 300 s: 660, 1240, 2597 pairs; arithmetic on stored counts, not an analysis).

### 3.1 The seed candidates, evaluated

| Seed | Already tested by | Verdict | Card |
|---|---|---|---|
| Error at many more intervals than the stored four | E11 and E8 used 1, 5, 20, 100 only [DGP:98-104], [DGP:122-128] | adopt | QI-1 |
| Baseline error = natural change over the interval | none | **rejected as a test**: it is an identity (hold-last's miss is the natural change), so it has no testable prediction. Kept as a scale inside QI-1 | none |
| Gap to the oracle by interval | E8 at 20 and 100 readings [DGP:98-104]; E5b at one step [DGP:77] | adopt, extend | QI-2 |
| Constant lean against scatter by interval | none (E1 uses idle-regime bias only [DGP:43]) | adopt | QI-3 |
| Sensor step as a floor | E5a at one step [DGP:77-78], [DGR:173] | adopt, extend (cheap) | QI-4 |
| Strata by CPU level and starting temperature | partly E1 (F5), E4, E9 | adopt (stored numbers) | QI-5 |
| Resting temperature moving between sessions | E10 and E1 [DGP:44], [DGP:118] | adopt on new data; the existing data are exhausted | QW-1 |
| Do the logs record throttling | E4 [DGP:68], [DGR:167] | adopt on new data | QW-2 |
| Time constant fitted per session | none (candidate fits are pooled) | adopt | QW-3 |
| Steady-value line fitted per session | E9 compares levels only [DGP:110] | adopt, with QW-3 | QW-3 |
| Differences between programs at the same CPU % | E3 [DGP:60], [DGR:114-127] | **drop**: tested; the cause needs counters not verified on this board [DGP:150] | none |
| A memory term | E7 [DGP:94], [DGR:215-233]; the candidate file's memory rule did not pass ("memory effect not identified", [DGP:92]) | **drop**: tested, no effect found | none |
| Unknown future CPU load | E8 [DGP:102] | merged into QI-2 (the oracle is the test) | QI-2 |
| Leave one session out and re-fit | none (the v1 design lists a one-session fit as a secondary check [V1D:59]) | adopt (scheme only) | QW-4 |

### 3.2 Q-INTERVAL cards

**QI-1. Dense interval curve, natural change and skill ratio**
* *Question*: how do hold-last, v0 and v1 miss as the interval grows, and from which interval (if any) does a model beat hold-last?
* *Data*: existing sessions, logs read only. Adds 2, 3, 7, 10, 15, 30, 50 and 70 readings to the stored 1, 5, 20, 100: twelve intervals, about 3 s to 300 s. The grid is fixed in the pre-registration.
* *Method*: same pairs and predictors as [DES:30-57], [DES:100-104], run by a new tool that imports the old readers. Per session and interval: n, MAE, RMSE, bias, share unchanged, for hold-last, v0, v1 and both oracles; the ratio MAE_model / MAE_hold-last (the "skill ratio"; below 1 beats doing nothing; [RSR:122]); the median and the 90th percentile of the natural change |T(k+h) - T(k)|; the 5th and 95th percentile of the signed miss (half-covers D-1 option b).
* *Decision rule (before any run)*: a model "beats hold-last" at an interval in a session iff n >= 100 and ratio <= 0.95; "loses" iff ratio >= 1.05; else "no clear difference". The crossover is the smallest tested interval from which the model beats hold-last at every longer tested interval (at least 3 tested values). "The model overtakes hold-last as the interval grows" is CONSISTENT WITH iff a crossover exists in at least 2 of 3 sessions for the same model; INCONSISTENT WITH iff in none; else NOT DECIDABLE.
* *What could mislead*: heavily overlapping origins (3.0, item 4); windows cross load changes by construction [DES:104]; Saturday has no origin above 50 % CPU or at 70 C or above [RES:888], [RES:892]; hold-last's own bias is negative at long intervals on run 1 and Monday (-0.835, -0.828 C; [INT:31], [INT:35]); my reading is that the temperature rose on average over those windows, so a model that leans warm could "win" by lean alone; the sensor step helps hold-last at short intervals (QI-4).
* *Type*: EXPLORATORY. *Needs the Pi*: no.
* *Effort*: CC 6 h (tool and tests 4, run and table 1, note 1); user 0.5 h. QI-2 to QI-5 reuse this tool.

**QI-2. Gap to the oracle by interval**
* *Question*: at each interval, how much of the miss goes away if the real CPU of the interval is known, and what is left?
* *Data*: same tool, oracle columns.
* *Method*: removed share = (MAE_causal - MAE_oracle) / MAE_causal; leftover ratio = MAE_oracle / MAE_hold-last; per model, session and interval.
* *Decision rule*: "load-limited" iff removed share >= 0.5 and leftover ratio <= 0.95; "formula-limited" iff removed share < 0.25 or leftover ratio >= 1.05; else "mixed". "Error growth with the interval is mostly load-limited" is CONSISTENT WITH iff the label is load-limited at 3 of the 4 longest tested intervals in at least 2 sessions; INCONSISTENT WITH iff formula-limited at those intervals in at least 2 sessions; else NOT DECIDABLE.
* *What could mislead*: the oracle is not a forecast (it uses the realised CPU; it is an "ex-post" forecast, [RSR:90]); a formula-limited label cannot say whether the intercept, the time constant or the straight line is at fault (that is QW-3); the stored table already shows the sessions behave differently (I4, I5), so a mixed answer is likely.
* *Type*: EXPLORATORY. *Pi*: no. *Effort*: CC +1.5 h (inside the QI-1 tool); user 0.

**QI-3. Constant lean against scatter by interval**
* *Question*: is the miss mostly a steady lean (always too warm or always too cold) or scatter around zero?
* *Data*: stored RMSE and bias at 1, 5, 20, 100 readings (I6) suffice for a first table; the dense version is columns of QI-1.
* *Method*: scatter = sqrt(RMSE^2 - bias^2); lean share = bias^2 / RMSE^2. Also split the idle regime from the cooling regime (stratum F5), because opposite leans cancel in the overall bias [DGP:43], [DGR:71-83].
* *Decision rule*: "lean-dominated" iff lean share >= 0.5; "scatter-dominated" iff <= 0.2; else "mixed". "The lean has the same sign in all sessions" is INCONSISTENT WITH iff the sign of the overall bias differs between sessions at the same interval (the stored table already shows this for v0, I3), else CONSISTENT WITH.
* *What could mislead*: a wrong time constant produces both lean and scatter, so the split is a description, not two causes; RMSE weights big misses; with a lean that flips sign by regime the overall bias hides it.
* *Type*: EXPLORATORY. *Pi*: no. *Effort*: CC 1 h; user 0.

**QI-4. The sensor step as a floor**
* *Question*: at which intervals is the 0.538 C step large enough to hide differences between predictors?
* *Data*: stored MAE of hold-last by interval and the stored rounded tables [RES:265-346].
* *Method*: compare hold-last's MAE at each interval with one step.
* *Decision rule*: "step-limited" at an interval iff hold-last's MAE there is below 0.538 C; otherwise "not step-limited". The stored numbers suggest step-limited at 1 reading in all sessions and at 5 readings on Saturday (0.478 C; [INT:37]); this is a reading of stored numbers, not a result.
* *What could mislead*: the step explains why differences below a step cannot be seen; it does not explain misses of several C. The share of the error "due to" quantisation is NOT DECIDABLE because the continuous truth is not observed [DGP:78].
* *Type*: EXPLORATORY. *Pi*: no. *Effort*: CC 0.5 h; user 0.

**QI-5. Strata by CPU level and starting temperature**
* *Question*: does the miss at a given interval depend on the CPU level and on the temperature at the origin?
* *Data*: stored strata at 5, 20, 100 readings (I7) and the dense tool.
* *Method*: skill ratio per stratum as in QI-1, only cells with at least 100 origins.
* *Decision rule*: a stratum is "model-worse" iff the ratio is >= 1.05 for both models in the same session. "The miss depends on CPU level" is CONSISTENT WITH iff the ordering of the ratios across the three CPU bands is the same in run 1 and Monday (Saturday has no band above 50 %); else NOT DECIDABLE. Same for temperature bands.
* *What could mislead*: CPU band, starting temperature and time since a load change move together (hot because loaded); run 1 has only 5 origins at 70 C or above (not evaluable); strata overlap in time.
* *Type*: EXPLORATORY. *Pi*: no. *Effort*: CC 1.5 h; user 0.

### 3.3 Q-WHY cards

Where Q-WHY stands: E1 (v0), E5a and E8 (20 readings) are CONSISTENT WITH; E2 and E9 carry artefacts [ERR:37], [ERR:43]; E3, E4, E7 (v0), E10 and E11 are NOT DECIDABLE [DGR:10-37]. The existing data cannot go further on E2, E4, E9, E10: they need new data [DGP:146-154].

**QW-1. The resting (idle) temperature moving between sessions**
* *Question*: does the idle level move by more than one sensor step between sessions, and does that lean carry into the miss?
* *Data*: existing: idle levels 48.440, 49.180 and 47.323 C (range 3.45 steps) and the Saturday pre-window means 47.397 to 48.366 C [DGR:276-277]. New: the opening idle window and the closing rest window of the Pi sitting (two more settled idle levels on one day), and a room reading beside the board if a thermometer exists (D-8).
* *Method*: mean of the last 5 minutes of each settled idle window.
* *Decision rule*: reuse [DGP:118] unchanged: CONSISTENT WITH a baseline shift iff the range of the idle levels is at least 1 step and at least twice the range of repeats inside one session; INCONSISTENT WITH iff the range is below 0.5 step; else NOT DECIDABLE. Attribution to ambient: reported only as a count of window pairs where idle level and room temperature move the same way; NOT DECIDABLE with fewer than 5 windows.
* *What could mislead*: heat left from earlier loads; board position; the sysfs sensor may differ from `vcgencmd measure_temp` [R14:111] (log both if possible).
* *Type*: new part CONFIRMATORY if the rule is hashed before the sitting; old part exploratory. *Pi*: yes, inside the sitting (no extra sitting). *Effort*: CC 1 h; user 0.25 h extra.

**QW-2. Throttling and clock: what the logs record, and one hot hold**
* *Question*: does the clock drop when the board is hot, and does the model's miss change when it does?
* *Data*: existing: only 12 Saturday rows at 59 C or above and no hold above 60.148 C on that session [DGR:167]; run 1 and Monday have the clock but no throttle flag (L2, L3). New: one hot hold above 61 C, held at least 10 minutes, under the 80 C guard (Monday's full load reached 77.902 C, [V1D:106], [R14:112]), with the logger's `--hw` readings every 15 s.
* *Method*: for rows with T at or above 61 C, tabulate bit 3 (0x8), bit 2 (0x4) and the arm clock; then the model's miss split by clock cell as in E4 (cells of at least 100 pairs).
* *Decision rule (before the run)*: "soft limit engaged on this board" iff at least 3 such rows show bit 3 set or an arm clock at or below 1.25 GHz; "not engaged" iff at least 10 such rows all show bit 3 unset and an arm clock of 1.39 GHz or more; else NOT DECIDABLE. If engaged, a clock effect on the miss is CONSISTENT WITH iff two cells of at least 100 pairs differ in bias by at least 1 step [DGP:68].
* *What could mislead*: "has occurred" bits (16 to 19) stay set and the documentation does not say since when [R14:105], so only the current bits 2 and 3 are used; the arm clock is a spot value every 15 s; the sysfs clock may not be the real clock [R14:97], [R14:111].
* *Type*: CONFIRMATORY for the written rule. *Pi*: yes, 0.5 to 0.75 h inside the sitting (hold plus cool-down; Saturday rests ran up to the 600 s cap in 4 of 10 trials, [TRR:68-71]). *Effort*: CC 2 h; user 0.5 h extra.

**QW-3. Time constant and steady-state line per session**
* *Question*: do the three sessions agree on the time constant and on the straight line `T_ss = a + b * CPU`? If the structure were right they would.
* *Data*: existing sessions, one fit per session with the same grid and objective as the candidate fits [V1D:45-50], imported read-only from the fit tool. A fit is a model fit, allowed only after the rules are frozen; it changes no existing model.
* *Method*: for each session alone, find (a, b, tau) with the smallest squared miss over its origin-target pairs; report the whole profile of the miss against tau, not only the best tau, because tau and the plateau trade off (three best taus gave a plateau at 100 % CPU of 74.77, 74.14, 73.42 C, [DGP:108]).
* *Decision rule*: "stable" iff the three best taus are within a factor of 1.5 of each other and the three values of `a` within 1 step; "not stable" iff the best taus differ by more than a factor of 2 or `a` differs by more than 2 steps in at least one pair of sessions; else NOT DECIDABLE. Both numbers are judgement. Prediction written now: `a` will be "not stable", because the idle levels already differ by 3.45 steps (E10); the new information is in tau and `b`.
* *What could mislead*: Saturday has no origin above 50 % CPU [RES:888] and its programs average 25 to 28 % [TRR:23-32], so `b` is poorly pinned there; run 1 holds last 90 s, so a slow part cannot show [DGP:103], [V0J:92]; Monday holds start from different temperatures [ERR:33-35]; error bars from autocorrelated pairs are too small (use the profile and the block bootstrap); the sessions were already used to fit v0 and v1.
* *Type*: EXPLORATORY. *Pi*: no. *Effort*: CC 5 h; user 0.25 h.

**QW-4. Leave one session out and re-fit (scheme only)**
* *Question*: fitted on two sessions, does the C1 form beat hold-last on the third?
* *Scheme*: three folds. (i) Train on run 1 and Monday, test Saturday: this is v1 itself, already in the stored results [RES:28], [DES:65]. (ii) Train on Monday and Saturday, test run 1. (iii) Train on run 1 and Saturday, test Monday. Same grid, objective and eligibility as [V1D:45-52]; nothing chosen after seeing a fold; scored at the dense intervals of QI-1. Two folds are new.
* *Why this scheme*: each fit never sees its test session. It is still EXPLORATORY: the grid, the form and the metrics were chosen after all three sessions were seen [V1D:110]. It is "held out by construction, not blind".
* *Decision rule*: (a) one step: ratio <= 1.05 in 3 of 3 folds; (b) 100 readings: ratio <= 0.95 in at least 2 of 3 folds. Reported separately, each as "k of 3".
* *What could mislead*: a fold whose training pool holds the only high-load data of the other sessions forces extrapolation [V1D:61]; Saturday as training adds almost no high-CPU information.
* *Type*: EXPLORATORY. *Pi*: no. *Effort*: CC 3 h (reuses QW-3); user 0.

### 3.4 Recommended ordered subset

| Order | What | Why now | CC h | User h |
|---|---|---|---|---|
| 1 | QI-1 to QI-5, one tool | answers the user's question (2) on the existing data, cheap, needs only existing logs; first figure for the report | 10.5 | 0.5 |
| 2 | One combined Pi sitting: QW-1, QW-2 and the blind session (3.5) | longest lead time (rules, scorer, user presence); the only way to move E2, E4, E9, E10 and to get a test nobody has seen | 9 (scorer 6, QW-1 and QW-2 evaluation 3; the shared pre-registration is counted once, in 5.5) | 4.5 to 6 |
| 3 | QW-3 per-session fits | runs on the laptop while the sitting is prepared | 5 | 0.25 |
| 4 | QW-4 leave-one-session-out | optional; first to cut if time is short | 3 | 0 |

**Dropped and why**: programs at equal CPU % (tested, needs counters not verified here), memory term (tested, no effect found), the identity as a test (no testable prediction), a second board (D8 of the Phase 2 plan, no time), any new model fitted before the blind session (it could not be tested blind without a second sitting).

### 3.5 UNREGISTERED outline of the minimal blind Pi session

Not a run procedure. Everything below must be decided and written before it is real.

* **Frozen models**: v0 and C1 exactly as pinned (hashes in [DES:160-161]), plus hold-last. No refit before the sitting.
* **A load schedule not seen before**: new levels and hold lengths, not the 90 s holds at 25/50/75/100 % of run 1 and not the Monday or Saturday programs; includes several back-to-back changes, one long near-idle stretch and one hot hold for QW-2; length about 60 to 75 minutes (the Monday run took about 62 minutes, [APR:23]). Built from the existing runners; the schedule file is hashed before the sitting.
* **Recorded**: the receiver log (temperature, CPU, memory, clock) and, at the same time, the Saturday logger with `--hw` (per-core, process count, arm clock, throttle flags every 15 s). That gives the first recording that holds both CPU numbers (the open E5 gap, [DGP:151]); the logger's own load is about 0.5 CPU points [DGR:194]. Plus the runner's event log and, if a thermometer exists, a room reading.
* **Written down before the run**: model files and their hashes; the scored span; eligibility; metrics; the pass rule (the K1 to K6 criteria of [DES:108-120] unchanged for one step, and the QI-1 ratio rule for longer intervals); the QW-1 and QW-2 rules above; the start state (a settled cool start, the start temperature recorded); the guard (80 C, can only be lowered); what counts as an aborted session and what is then scored; the scorer's hash. The scorer is built and frozen before the data exist, as the earlier scorers were. One scoring run only.
* **The user's hours**: about 4 to 5 h in one block (setup 0.5, rehearsal 0.25 [APR:297], run 1.0 to 1.25, hot hold and rest 0.75, idle windows 0.5, read-only Pi facts 0.25, shutdown and file hashing 0.5); up to 6 h if something has to be repeated.
* **Prerequisites**: the Pi available and switched on by the user; a bring-up check (it boots, time is synchronised, the sender on the Pi matches the repository copy by hash); the laptop awake with sleep off for the whole run (a sleeping laptop loses readings, [APR:23]); the network as in the earlier sessions (state UNKNOWN today); SD card space; both scripts and models hashed; decisions D-2, D-3, D-5, D-7, D-8 answered.
* **Read-only Pi facts to collect in the same sitting (for the Phase 2 gate)**: whether a desktop and any browser or office program is installed, as asked in [APR:50] and left unanswered [P2P:52-53].
* **Not claimed**: one board, one room; blind to the models, not to the analyst who wrote the rules; any model changed after seeing the result needs its own new session.

## 4. Step 4: Phase 2 task inventory and go/no-go framework

Source: [P2P] and the notes it cites. Pi time for trials uses the plan's own arithmetic: (2N + 2) trials of 450 s (best) to 990 s (worst) each for N applications [P2P:38]. The Saturday schedule's totals are 4500 s and 9900 s for 10 trials [TRB:27]; 4 of its 10 trials ended with an incomplete rest [TRR:68-71], so plan for the worst case. Decision status: all of D1 to D10 are OPEN (G5).

### 4.1 Task inventory

| # | Task | Depends on | Pi h | User h | CC h | What could go wrong | Decision (status) |
|---|---|---|---|---|---|---|---|
| T0 | Decide D1 to D5 in a meeting [P2P:146] | none | 0 | 1 to 2 | 0.5 | no answer in time | D1 to D5 OPEN |
| T1 | Fix the application, its command line and workload [P2P:35] | T0 | 0 | 1 to 2 | 1 | a name has no meaning without one workload | D4, D5 OPEN |
| T2 | Pre-register: new apps, spec and schedule files with hashes [P2P:36] | T1 | 0 | 0.5 | 3 | files must be new; old ones are never edited | D4 OPEN |
| T3 | Smoke run: 10 minutes with the new program started by hand [P2P:37], [TRB:27] | T2; the Pi on | 0.25 to 0.5 | 1 | 0.5 | desktop and browsers unknown [P2P:52-53]; process names unknown; a guard stop ends the session | D5, D9 OPEN |
| T4 | Measured trials, N = 1: 4 trials = 0.5 to 1.1 h (N = 3: 8 trials = 1.0 to 2.2 h) [P2P:38] | T3 | 0.5 to 1.1 | 2.5 to 3.5 (sitting) | 0.5 | memory guard at 75 % of 905 MiB [P2P:60]; changed baseline [P2P:61]; clock and soft limit [P2P:62]; incomplete rests | D4, D6, D9 OPEN |
| T5 | New laptop tool for profiles (pre-window, std, n) [P2P:39] | formats only; can be built on synthetic data first | 0 | 0 | 5 to 7 | window definitions; the old profiles file is never edited | none |
| T6 | New query-tool version with the alias (pinned files cannot be edited) [P2P:40] | T5 | 0 | 0.5 | 3 to 4 | the pins of the benchmark runner [P2P:111] | D2 OPEN |
| T7 | Group-by-name file for a multi-process application [P2P:46] | T3 names | 0 | 0 | 1 to 2 | names are not verified for any browser or office program | D4 OPEN |
| T8 | O1: laptop-side recorder of "application X declared running from T" and its use [P2P:118], [P2P:123] | D3, D7 | 0 | 1 | 6 to 8 | an operator typing the truth; the rule for using the list needs its own pre-registration with numbers (+3 h) [P2P:127] | D3, D7 OPEN |
| T9 | O2: protocol version 2 with `apps` in the run log only [P2P:91-106] | D7; lifting the freeze on `pi/pi_sender.py` (listed as frozen in this task) | 1 to 1.5 | 3 | 10 to 16 | a version mismatch costs telemetry; the Pi copy must be replaced with hash checks [P2P:119], [P2P:112] | D3, D7 OPEN |
| T10 | O3: a Ditto feature for the list [P2P:120] | T9; human-run Ditto checks (not verified) | 1 | 3 | 8 to 12 | policy, input checks and the data pipeline may refuse a list | D3, D7 OPEN |
| T11 | O4: live top processes in the telemetry [P2P:121] | D3 | 1 | 2 | 10 | load on the Pi perturbs what is predicted | D3 OPEN |
| T12 | New, separately pre-registered evaluation on the new applications [P2P:149] | T4, T5, T6 | 0 | 1 | 10 to 12 | small n (2 replicates, 2 controls); never blind; never replaces the Phase 1 result | D2, D6 OPEN |
| T13 | Write-up of Phase 2 in the report | T12 | 0 | 1 to 2 | 3 | depends on what the email asks | none |
| T14 | A new model before Phase 2 [P2P:142] | a new pre-registration and new data | 0 | 0.5 | 8 or more | cannot be tested blind in the same sitting | D10 OPEN |

Two size choices for the smallest useful Phase 2:

* **P2-min(a)**: T0, T1, T2, T3, T4 with N = 1, T5, T6, T12, T13. Pi 0.75 to 1.6 h in one sitting; user 6 to 9 h; CC 22 to 30 h.
* **P2-min(L)**, laptop only: T0, T8 with the use rule, a replay on the existing Monday and Saturday logs (declared lists are in the event logs), T13. Pi 0; user about 3 h; CC 16 to 22 h. Weaker: no new application, not blind.

### 4.2 Go/no-go questions to answer AFTER Phase 1 (not answered here)

| # | Question | How it is measured |
|---|---|---|
| Q1 | Which condition is in force: "benchmark satisfactory" (NOT met, [BRS:13]) or "decide after Phase 1" (the user's report)? | the professor's email or a written reply; yes/no |
| Q2 | Did Phase 1 answer both questions at the pre-registered level? | QI-1: every session classified; QW cards: how many of E2, E4, E9, E10 moved off NOT DECIDABLE |
| Q3 | Is the decision day on or before the latest start of section 4.3? | calendar arithmetic |
| Q4 | Is the Pi available for one more sitting no later than Sat 12 Dec? | the loan end confirmed in writing (D-7); the sitting-1 bring-up result |
| Q5 | Can a real application run on this board as it is? | desktop and browser facts from the read-only checks of sitting 1 |
| Q6 | Are at least 6 user hours free in the three days around the sitting, including one block of 3 to 4.5 h? | the user's answer (D-3) |
| Q7 | Which sentence of the report would Phase 2 change? | write the sentence first; if none, no-go |
| Q8 | What is cut first? | order proposed: O3, O4, O2, extra applications, a second board, a new model |
| Q9 | Does what the email asks for need real applications? | the email text |
| Q10 | If the sitting fails (guard stop, lost link, bad file), is there a retry day before Sun 13 Dec? | the schedule slots of 5.1 |

### 4.3 Earliest and latest start of the smallest useful Phase 2 (P2-min(a))

Assumptions: each gate costs one calendar day if the user answers the same day (a late answer moves every date below one day earlier); the analysis freeze is the end of Sun 13 Dec (5.4); the writing reserve is Mon 14 to Wed 16 Dec; the Pi return date is **UNVERIFIED** (the user says Fri 18 Dec, corrected from 19 Dec on 2026-12-01; the repository has no loan document, only "borrowed" with no date, [PRG:236]).

Case A, skeleton and tools pre-built (D-4): D = Go day and pre-registration frozen; D+1 sitting; D+2 analysis run once and results note. A failed sitting is retried on D+2 and analysed on D+3.

* **Latest start, one retry day, case A**: D+3 <= Sun 13 Dec, so D <= **Thu 10 Dec**.
* **Latest start, no retry, case A**: D+2 <= Sun 13 Dec, so D <= Fri 11 Dec.

Case B, nothing pre-built: D = Go day; D+1 pre-registration frozen (the tools, about 15 CC hours at about 5 hours per calendar day, are built in parallel and ready on D+3); D+2 sitting; D+3 analysis. A failed sitting is retried on D+3 and analysed on D+4.

* **Latest start, one retry day, case B**: D+4 <= Sun 13 Dec, so D <= **Wed 9 Dec**. Without a retry day: D <= Thu 10 Dec.
* The schedule in 5.1 uses D = Tue 8 Dec, one step earlier than the case B limit, so the retry sitting on Sat 12 Dec can still be analysed on Sun 13 Dec.
* **Earliest start**: the day the Phase 1 numbers exist. With the Pi sitting on Sun 6 Dec and scoring on Mon 7 Dec: **Mon 7 Dec**. Without a Phase 1 sitting: Sun 6 Dec.
* **Pi return**: the chain needs the Pi until Sat 12 Dec. If it goes back earlier than that, P2-min(a) is not feasible and only P2-min(L) is left. UNVERIFIED. On the stated Fri 18 Dec the loan ends two days after the report is due, so it does not limit the schedule; the limit is the last sitting day, Sat 12 Dec, which keeps the retry slot and the freeze. A last-resort extra sitting on Mon 14 or Tue 15 Dec is possible in principle but would use the writing reserve; it is not planned.
* **Sensitivity**: each day the user answers late moves the latest D one day earlier; a Phase 1 sitting later than Mon 7 Dec removes the retry day.

## 5. Step 5: schedule, Tuesday 1 to Wednesday 16 December 2026

Efficiency here means order, reuse and parallel work. Reuse: the frozen evaluation tool's readers (imported read-only; its input list is at [EVT:73-75]), the diagnosis helpers, the fit tool, `scripts/tabulate_pi_interval_accuracy.py` as a pattern for stored-number tables; the existing runners and the Saturday logger with `--hw`. Parallel: while the user prepares or sits, CC writes tests and notes; **no heavy laptop job runs during the sitting**, because the receiver runs on the same laptop and a stall would lose readings.

### 5.1 Day-by-day

| Date | CC block (h) | User block (h) | Gate: what must be true before the next block |
|---|---|---|---|
| Tue 1 Dec | this plan (done) | read it; answer D-1 to D-10 (0.5 to 1) | G0: D-1, D-2, D-3 answered |
| Wed 2 Dec | pre-registration note for QI-1 to QI-5, QW-3, QW-4 and the blind-session rules, committed alone (4) | sign off the numbers (0.5 to 1) | G1: rules in numbers, hashed, committed before any tool |
| Thu 3 Dec | build the QI tool test-first (6); start the blind scorer tests | confirm Pi availability and the loan end; check the email (0.25) | tool compiles; synthetic tests pass |
| Fri 4 Dec | finish the tool, mutation checks, run once on the logs, write the QI results note (5); build and freeze the blind scorer (3) | sign off the run; confirm the sitting day (0.5) | G2: scorer, schedule and criteria frozen and hashed; sitting day fixed |
| Sat 5 Dec | build the QW-3 tool test-first (5) | sign off the QW-3 run (0.25) | G2b: QW-3 tool tested; it runs only after the user's sign-off |
| Sun 6 Dec | QW-3 run once before the sitting starts; QW-4 built after it (3); no heavy job during the sitting | **Pi sitting (4 to 5, up to 6)** | G3: bring-up check passed; hashes match; guard 80 C; laptop awake. Fallback days: Sat 5 or Mon 7 evening |
| Mon 7 Dec | hash the new files; score the blind session once; evaluate QW-1 and QW-2 by their rules (3); QW-4 run (1) | review (0.5) | G4: files hashed before scoring; rules unchanged |
| Tue 8 Dec | Phase 1 synthesis note and the go/no-go sheet filled with measurable values, not answered (4) | read; **decide Go / No-Go / smallest (1)** | G5: decision written down |
| Wed 9 Dec | if Go: Phase 2 pre-registration frozen (3). If No-Go: report skeleton | review (0.5 to 1) | G6: Phase 2 rules hashed |
| Thu 10 Dec | if Go: Phase 2 tools finalised (6) | **sitting 2 (3 to 4.5)** | G7: bring-up check passed |
| Fri 11 Dec | if Go: analysis run once, results note (3) | review (0.5) | G8: results committed |
| Sat 12 Dec | retry slot for sitting 2 (or writing) | retry only if needed | last day the Pi is needed |
| Sun 13 Dec | **analysis freeze**: every number in the report comes from a committed note; citations check (3) | read (1) | G9: freeze |
| Mon 14 Dec | assemble report version 1 from the notes (5) | review (2 to 3) | the report outline matches the email |
| Tue 15 Dec | revise; fix citations; apply email-driven changes (4) | review and edit (3 to 4) | no new analysis |
| Wed 16 Dec | final proofread (1) | final read and submit (1 to 2) | delivered |

### 5.2 The part blocked on the professor's email

Blocked: the report outline, which results are featured, whether Phase 2 appears, any new required analysis. Not blocked: sections 3.2 to 3.5, the Pi sitting, the Phase 1 write-up.

* Email by Mon 7 Dec: re-plan within one hour of receipt; no loss.
* Email Tue 8 to Fri 11 Dec: adapt the writing plan; at most 4 CC h of new analysis; drop QW-4 first.
* Email after Sat 12 Dec: only reordering and writing; no new analysis.

### 5.3 Writing reserve: 3 days (Mon 14 to Wed 16 Dec)

Why 3: (1) the scope is unknown until the email arrives, so two days after the freeze must absorb scope changes; (2) most content already exists as committed notes, so writing is assembly and plain-language rewriting (my estimate: CC 10 to 14 h, user review 8 to 10 h); (3) 3 days at an assumed 4 h per day give 12 user hours, a little more than the 8 to 10 needed, and the last day is for delivery only; (4) two days would put the freeze on Mon 14 Dec and remove the retry slot for sitting 2. The 4 h per day is an assumption (the user's hours are UNKNOWN).

### 5.4 Critical path

G0 -> G1 (Wed 2) -> G2 blind scorer frozen (Fri 4) -> sitting 1 (Sun 6) -> scoring (Mon 7) -> G5 decision (Tue 8) -> [if Go: G6 (Wed 9) -> sitting 2 (Thu 10) -> analysis (Fri 11) -> retry slot (Sat 12)] -> G9 freeze (Sun 13) -> writing. Slack: with No-Go, four free days (Wed 9 to Sat 12) between G5 and the freeze; with Go, no spare day remains once the Sat 12 retry slot is counted.

### 5.5 Effort table (hours; my estimates)

Method of estimate: size by analogy with earlier tools (the evaluation tool is 1034 lines and the diagnosis tool 1161 lines, each with tests and mutation checks; the table tool is 160 lines). No timings are recorded in the repository: the real figures are UNKNOWN.

| Block | CC | User |
|---|---|---|
| G0 plan review and decisions | 0 | 1 |
| Pre-registration note | 4 | 1 |
| QI tool, QI-1 to QI-5, run and note | 10.5 | 0.5 |
| QW-3 | 5 | 0.25 |
| QW-4 | 3 | 0 |
| Blind scorer, test-first, frozen | 6 | 0.5 |
| Pi sitting 1 (QW-1, QW-2, blind) incl. evaluation | 3.5 | 4.5 |
| Scoring and results note | 3 | 0.5 |
| Phase 1 synthesis and go/no-go sheet | 4 | 1 |
| **Phase 1 total** (range) | **39 (32 to 45)** | **9.25 (9 to 12)** |
| Phase 2 smallest useful, only if Go (range) | 22 to 30 | 6 to 9 |
| Writing (range) | 10 to 14 | 8 to 10 |
| **All** (range) | **64 to 89** | **23 to 31** |

## 6. Step 6: decisions for the user (at most 10)

| # | Decision | Options | Recommended default | Cost of getting it wrong |
|---|---|---|---|---|
| D-1 | What does "prediction interval" mean? | (a) how far ahead; (b) a statistical uncertainty band; (c) both | (a), and QI-1 also stores the 5th and 95th percentile of the miss per interval (+1 h), which half-covers (b) | the QI cards answer the wrong question; reworking (b) is about 6 to 8 CC h and 1 to 2 calendar days if found late |
| D-2 | A Pi sitting in Phase 1? | (a) one combined sitting; (b) no Pi; (c) two sittings | (a), on Sun 6 Dec | (a) fails: 4 to 5 user hours lost; (b): E2, E4, E9, E10 stay NOT DECIDABLE and the report still has no unseen test |
| D-3 | Your hours: per weekday and per weekend day; days that are impossible | free text | tell CC; until then the plan assumes at most 2 h on weekdays and one 4 to 5 h block on Sun 6 Dec (placeholders, UNKNOWN) | every user hour on the critical path that is missing costs about a calendar day |
| D-4 | Spend CC hours on Phase 2 preparation before the gate? | none / skeleton and profile tool (about 8 h) / everything | skeleton and profile tool | wasted CC hours if No-Go (no user hours); benefit: the latest start moves one step later (Wed 9 to Thu 10 Dec) and the schedule gains margin |
| D-5 | Models in the blind session | v0 and C1 unchanged; or also a Phase 1 candidate | v0 and C1 unchanged | a candidate fitted after Phase 1 results cannot be frozen before Sun 6 Dec; it would need sitting 2, which Phase 2 also wants |
| D-6 | Phase 2 options O2, O3, O4 out of scope before 16 Dec; the freeze on `pi/` stays | in / out | out | O2 needs 10 to 16 CC h, a Pi copy replacement and lifting the freeze; it does not fit with P2-min |
| D-7 | Pi return date, confirmed in writing; last day the Pi may be used | date | assume Sat 12 Dec as the last sitting day; confirm with the owner this week | a return before Sat 12 Dec loses sitting 2; the stated Fri 18 Dec is UNVERIFIED and the hand-back time that day is UNKNOWN |
| D-8 | A room thermometer beside the board | yes / no | yes if one is at hand | without it, attributing the idle shift to ambient stays NOT TESTABLE |
| D-9 | Writing reserve | 3 days (freeze Sun 13) / 2 days (freeze Mon 14) | 3 days | 2 days removes the retry slot; 3 days may be more than needed |
| D-10 | Cut order if the email widens the scope | list | QW-4, then QW-3, then QI-5; keep QI-1 to QI-3 and the sitting | cutting the wrong block loses the answer to either question |

### 6.1 Everything I could not check (UNKNOWN)

1. The content of the professor's email, and whether the 2026-12-01 account of the meeting is exact (user-reported).
2. The user's hours per day.
3. The Pi loan end (Fri 18 Dec per the user, first said 19 Dec, UNVERIFIED; no loan document in the repository, only "borrowed" without a date [PRG:236]).
4. The Pi's state after weeks off: whether it boots, whether the sender copy matches the repository, whether time sync and the network chain work, whether a desktop or any browser is installed [P2P:52-53].
5. Which Phase 2 gate is in force (G4), and whether D1 to D10 were answered orally.
6. Whether the soft limit is 60 or 70 C on this board, whether it ever acted, and what the sysfs clock hides [R14:112].
7. The operating temperature range of the 3 B+ (the product brief was not read).
8. The origin of the 0.538 C sensor step; the slope and offset were not found [RSR:71].
9. Whether the receiver and logger CPU numbers agree in practice [DES:32].
10. Whether the board's kernel exposes hardware event counters [DGP:150].
11. Whether a room thermometer is available.
12. Real CC and user hours: all effort figures are estimates.
13. Whether the receiver log is complete while the receiver runs under load [DES:152].

## 7. Verification log

**Step 1, input hashes** (SHA-256 of the file with CRLF replaced by LF, first 8 characters; computed 2026-12-01; all 10 matched):

| File | Expected | Got |
|---|---|---|
| `PI_NEXT_VALUE_EVAL_DESIGN_2026-11-20.md` | eb26c3db | eb26c3db |
| `PI_NEXT_VALUE_EVAL_RESULTS_2026-11-20.md` | e39b582e | e39b582e |
| `PI_NEXT_VALUE_EVAL_RESULTS_2026-11-20.json` | 82583e66 | 82583e66 |
| `PI_ERROR_DIAGNOSIS_PLAN_2026-11-20.md` | e41a3a65 | e41a3a65 |
| `PI_ERROR_DIAGNOSIS_RESULTS_2026-11-20.md` | 03babfab | 03babfab |
| `PI_ERROR_DIAGNOSIS_RESULTS_2026-11-20.json` | a7b08c42 | a7b08c42 |
| `PI_ERROR_DIAGNOSIS_ERRATA_2026-11-20.md` | 3f3b1035 | 3f3b1035 |
| `PI_TEMP_ACCURACY_RESEARCH_2026-11-20.md` | 122f0a4c | 122f0a4c |
| `PI_ACCURACY_BY_INTERVAL_2026-11-29.md` | f074475f | f074475f |
| `PI_TWIN_PHASE2_PLAN_2026-11-17.md` | 4577a0cb | 4577a0cb |

**Read for this note** (no hash needed): the benchmark results (top 70 lines) and the benchmark design (gate wording), the proc-trials report and addendum, both runbooks (time figures only), the frozen v0 file, the v1 design (sections 1 to 9), the 2026-11-14 research note (sections 6 to 9), `twin/config.py`, `pi/run_apps.py` (lines 28 to 43), the sender and logger code (search for clock and throttle fields).

**Logs**: only the field names of the first record of six files in `notes/_pi_runs` were printed (2.6). No value, no count, no statistic. Nothing was written there.

**Web**: three Raspberry Pi pages read through the web-fetch helper (2.7); a fourth address, the product brief, was not read. The tool summarises long pages; word-for-word text exists only for part of each page.

**Repository searches**: loan or return date (no loan document); mentions of Phase 2 or D1 to D10 in the seven notes written after 2026-11-17 (none); the stored JSON key layout of the evaluation results (to confirm that RMSE is stored at horizons).

**Rules**: no Pi, SSH, firewall, credentials, receiver, cluster, kubectl, helm or minikube; no `.env` read; no existing file edited; the two frozen run-once tools and the benchmark were not run; no model fitted. The only git actions are status, log, diff, add of this one file, and one commit; nothing is pushed.

**Self-check before the commit** (run on 2026-12-01 after the last edit of the text above):

* **Citations**: a script listed the cited line of every distinct `[KEY:line]` citation: 181 distinct citations, 0 out of range, 0 empty lines. I read every cited line against the claim and corrected four citations that were wrong or too loose (the memory-rule source, the table tool wrongly cited as the evaluation tool, and two attributions of the 77.902 C and clock readings). 37 numbers quoted in the tables (the one-step, oracle and interval MAE values, the 7.930, 6.801 and 0.478 interval values, 1.856, 77.902, 59.61, 0x80000, 4500 and the gate wording) were also matched by script against their cited lines.
* **Banned words, names, addresses**: a case-insensitive search for the four words the brief bans (and their longer forms), for the professor's and the user's names, for account, mail and network-name strings, and for IP-like and hardware-address-like numbers found none after two edits (one sentence with a longer form of a banned word and one with the word for a credential were reworded).
* **Tests**: `python -m pytest tests -q -p no:cacheprovider` run twice with this note present and untracked: exit code 0 both times; second run, with totals: 2527 passed, 20 skipped, 451 subtests passed in 125.52 s. No hash-pin test tripped.
* **git status**: no tracked file changed (`git diff --stat` empty); this note is the only new file to be staged; none of the twelve untracked notes of the brief is staged.

## 8. Decisions recorded (added 2026-12-04, after the first commit)

Recorded from the user's replies: D-1, D-4, D-5, D-6, D-9 and D-10 on 2026-12-01; D-2, D-3, D-7 and D-8 on 2026-12-04. Nothing in sections 1 to 7 was rewritten for them.

### 8.1 The ten answers

| # | Answer (as given) | Note |
|---|---|---|
| D-1 | (a) how far ahead; keep the 5th and 95th percentile addition | QI-1 keeps the 5th and 95th percentile of the signed miss per interval |
| D-2 | (a) one combined Pi sitting | the date is the block named in D-3, Sun 6 Dec |
| D-3 | "at most 2 h on weekdays and one 4 to 5 h block on Sun 6 Dec" | hours on Sat 5, Sat 12 and Sun 13 were not stated: UNKNOWN, counted as 0 below |
| D-4 | none until the professor's email arrives; if it has not arrived by Fri 4 Dec, build the skeleton | whether the email had arrived on Fri 4 Dec is UNKNOWN to CC when this section is written; nothing is built under D-4 until the user says so |
| D-5 | v0 and C1 unchanged | |
| D-6 | out of scope | O2, O3 and O4 are out; the freeze on `pi/` stays |
| D-7 | "Fri 18 Dec" | UNVERIFIED. Not stated: whether this is the last day of use or the hand-back day, the hand-back time, and whether it is confirmed in writing. Section 4.3 keeps Sat 12 Dec as the last sitting day; that is the plan's own choice and does not depend on this date |
| D-8 | No | no room thermometer: the room reading is dropped from QW-1 and from the sitting; attributing the idle shift to ambient stays NOT TESTABLE |
| D-9 | 3 days | writing Mon 14 to Wed 16 Dec; freeze Sun 13 Dec |
| D-10 | as proposed | cut order QW-4, then QW-3, then QI-5; keep QI-1 to QI-3 and the sitting |

### 8.2 What the answers change (my reading; section 5 is not rewritten)

1. **The first three rows of section 5.1 were not started.** Pre-registration, the QI tool and the blind scorer waited for the answers; the last of them came on Fri 4 Dec, the day those rows were planned to finish.
2. **The Sun 6 sitting still needs gate G2 first** (scorer, schedule and criteria frozen and hashed). G2 now needs the pre-registration, its sign-off, the scorer and its sign-off in about two days, with user sign-offs inside the 2 h weekday limit on Fri 4 and inside the start of the Sunday block (Sat 5 hours were not stated). The QI tool (10.5 CC h) is not a gate for the sitting and can move after it.
3. **The sitting has no fallback day.** The fallbacks of section 5.1 were Sat 5 or Mon 7 evening; Mon 7 is a weekday (2 h at most) and Sat 5 was not stated. The block is 4 to 5 h at most, so the "up to 6 h if something has to be repeated" of section 3.5 is not available: the sitting plan must fit 5 h.
4. **A Phase 2 sitting (3 to 4.5 h, section 4.1 T4, section 5.1 Thu 10 Dec) does not fit a 2 h weekday.** It needs a second block, for example Sat 12 Dec (then analysis on Sun 13 Dec and no retry slot) or Sun 13 Dec; neither was offered.
5. **Writing review, Mon 14 to Wed 16 Dec:** section 5.1 plans 6 to 9 user hours; at 2 h a day the cap is 6 h. The "assumed 4 h per day" of section 5.3 is not available.
6. **Hours, supply against demand** (arithmetic on the 5.5 figures). Supply from Fri 4 to Wed 16 Dec: 9 weekdays x 2 h plus the Sun 6 block = 22 to 23 h (Sat 5, Sat 12 and Sun 13 counted as 0). Demand still ahead: Phase 1 about 8 to 11 h (the 5.5 total less the 1 h of decisions already spent) plus writing 8 to 10 h = 16 to 21 h, which fits. With the smallest useful Phase 2 (6 to 9 h more) the demand is 22 to 30 h, which fits only at the very bottom of the range.
7. These feed the go/no-go (section 4.2, Q6) and a re-plan of section 5.1. No row of section 5 was changed.

Amendments: the Pi loan date was corrected in the commit after the first one (Fri 18 Dec, user-reported); section 8 and summary item 11 were added on 2026-12-04. No rule, threshold, card or citation of sections 1 to 7 was changed.
