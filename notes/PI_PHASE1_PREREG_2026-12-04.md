# Pi twin Phase 1: pre-registration of the analyses and the blind session (2026-12-04)

**DRAFT. PROPOSED until the user signs it off. EXPLORATORY** for every analysis of the three existing sessions; **CONFIRMATORY** only for the rules of section 4 (the new Pi session), and only once this note is signed off, committed alone and hashed before the sitting. Nothing here was run: no code exists, no log was opened, no Pi was touched. No electrical-draw measurement exists on a Pi 3 B+; this note speaks of CPU %, memory % and temperature only. Numbers changed by the user before any code is written are not amendments.

## 0. Purpose, status, disclosure

This note fixes, in numbers, the rules of the cards QI-1 to QI-5, QW-1 to QW-4 and the blind session of `notes/PI_PHASE1_COMPLETION_PLAN_2026-12-01.md` (called the plan note below, cited by section). It uses the decisions recorded in section 8 of the plan note: D-1 "how far ahead" with the 5th and 95th percentile of the miss kept; D-2 one combined Pi sitting; D-3 at most 2 h on weekdays and one 4 to 5 h block on Sun 6 Dec; D-5 v0 and C1 unchanged; D-6 O2 to O4 out of scope; D-7 loan end Fri 18 Dec (unverified); D-8 no room thermometer; D-9 three writing days.

**Disclosure.** I wrote this after reading the stored four-interval tables, the diagnosis results and the errata. The thresholds below (the ratios 0.95 and 1.05, the shares 0.5, 0.25 and 0.2, the factors 1.5 and 2, the 5 % margins) are my judgement and no source gives them; they were set with those stored tables in view. No dense-interval number, no per-session fit and no blind-session number exists yet. The predictions of 4.8 are written knowing the stored numbers of three sessions; they are predictions for a session that does not exist yet. No session of the existing three is blind [DES:67]; sessions are never pooled for scoring.

Source keys: DES `notes/PI_NEXT_VALUE_EVAL_DESIGN_2026-11-20.md`; RES `notes/PI_NEXT_VALUE_EVAL_RESULTS_2026-11-20.md`; V1D `notes/PI_MODEL_V1_DESIGN_2026-11-14.md`; DGP `notes/PI_ERROR_DIAGNOSIS_PLAN_2026-11-20.md`; DGR `notes/PI_ERROR_DIAGNOSIS_RESULTS_2026-11-20.md`; INT `notes/PI_ACCURACY_BY_INTERVAL_2026-11-29.md`; EVT `scripts/eval_pi_next_value.py`; STM `pi/stimulus.py`; TRR `notes/PI_PROC_TRIALS_REPORT_2026-11-15.md` (untracked, read only); APR `notes/PI_APPS_SESSION_RUNBOOK_2026-11-08.md`.

## 1. Pinned inputs

SHA-256 of the file with CRLF replaced by LF, computed 2026-12-04 for files in the repository. The recorded logs are pinned by the hashes of [DES:160-167].

| File | SHA-256 (LF) |
|---|---|
| `scripts/eval_pi_next_value.py` (frozen, imported read-only) | `bb985ff5af3515096f3cfef673fb53884085fe1eb64809e425b1bca5e82cc715` |
| `scripts/fit_pi_temp_model_v1.py` (frozen, imported read-only) | `f0e8cbcee76ad5042b5adbe7db1d82133f473194be72f620ec5ff3531c44c597` |
| `notes/PI_NEXT_VALUE_EVAL_DESIGN_2026-11-20.md` | `eb26c3db9b19fd25f923338a70ad312fa6acb6ee291ec9950a82678bc232ffae` |
| `notes/PI_NEXT_VALUE_EVAL_RESULTS_2026-11-20.json` (stored numbers used as a reader check) | `82583e668d0f54499cb3acf2a04c62d7f85800881541516f0065d9c6d4107b0f` |
| `notes/PI_MODEL_V0_FROZEN_2026-11-08.json` | `d0e9890dd93e8a3d2a839e17349589bbef30bcc663d4d2534639e54578f200ce` |
| `notes/PI_MODEL_V1_CANDIDATE_2026-11-14.json` | `fbda9d6900f70b35b11ab4720ae02eaf6f55b13ce82ada4f9dda27a161cfd7bd` |
| `pi/stimulus.py` (the load runner) | `78b4da796cab8543cfb869acb774f371b333fdf160f4a0e76a1d705696a7ebb8` |
| `pi/pi_sender.py` | `7be5f14cc3b6e5bc2c68587f269dba4e2f7d456d5e3d12173e45d8f62fbb8cee` |
| `pi/proc_logger.py` | `c698f9b4cb17a610eeb0ce7bd52692c55206aba2681c44084dcd20f040b29e34` |
| `pi/proc_sampler.py` | `5f69ef4e9e367cf37c827a6f16ea1ec009ff05b99b3f96adc9d6b79a5fe9800b` |
| `twin/pi_receiver.py` | `9d1b5b948f967ce8d01b4bf4b9b5dc65e617f0835ecbe8d499f27c6f8a1cc0d9` |
| `twin/pi_protocol.py` | `3b512bc5c09d758acf5e6835371f8081ad2c37f0837c5bf2982d10a36361b32c` |

The SHA-256 of this note is pinned inside each tool built from it, not here. None of these files is edited by this work.

## 2. The dense interval tool (cards QI-1 to QI-5)

### 2.1 What it is

A new tool `scripts/eval_pi_interval_curve.py` with `tests/test_eval_pi_interval_curve.py` (tests first, synthetic data only). It imports the readers, eligibility, predictors, strata and metrics of the frozen evaluation tool read-only [EVT:292-319], [EVT:436], [EVT:491], [EVT:594]. It takes no option for a model, a parameter, a window, a threshold, an interval or a stratum [DES:188]. It refuses to overwrite, refuses an output path that contains `_pi_runs` or `_formula`, and never writes next to its inputs. It runs once on the real logs [DES:192]. Outputs: `notes/PI_INTERVAL_CURVE_RESULTS_2026-12-04.md` and `.json`.

### 2.2 Definitions (unchanged from the evaluation design unless stated)

* Sessions, files, roles, eligibility (timestamps, 2.5 to 3.5 s steps, the scored span), the sensor ladder, predictors `hold_last`, `v0`, `v1` (causal: the CPU of the origin held over the interval) and the two oracle variants (the realised CPU, step by step) are those of [DES:30-57], [DES:100-104]. Parameters are read from the pinned model files.
* **Intervals** (readings ahead, one reading is about 3 s): h in {1, 2, 3, 5, 7, 10, 15, 20, 30, 50, 70, 100}. h = 1 is the one-step pair set (660, 1240, 2597 pairs). For h of 2 or more an origin is eligible iff every step from k to k+h is inside the span, has a step of 2.5 to 3.5 s, and the CPU of the origin exists [DES:102].
* **Strata** (decided at the origin): F0 all; F1 CPU bands (<= 5, 5 to 50, > 50, > 5); F2 temperature bands (< 50, 50 to 60, 60 to 70, >= 70 C); F4a first 60 s after a declared load change against later (primary definition of the change instants); F5 idle regime (CPU <= 5 and T < 52.0 C) against cooling regime (CPU <= 5 and T >= 52.0 C) [DES:76-85]. F3 is not computed.
* **Per cell** (session, interval, stratum, variant): n; raw MAE, RMSE, bias (prediction minus actual), share within one step, share unchanged; the ratio `MAE_model / MAE_hold_last` (the skill ratio); for the oracle variants the removed share `(MAE_causal - MAE_oracle) / MAE_causal` and the leftover ratio `MAE_oracle / MAE_hold_last`; scatter `sqrt(max(0, RMSE^2 - bias^2))` and lean share `bias^2 / RMSE^2`; the median and the 90th percentile of the natural change `|T(k+h) - T(k)|`; the 5th and 95th percentile of the signed miss of hold-last, v0 and v1 (decision D-1).
* **Percentile rule**: sort the values, take position `p * (n - 1)`, linear interpolation between the two neighbours. All comparisons after `round(x, 9)`; sums with `math.fsum`. A cell with fewer than 100 origins is NOT EVALUABLE and gets no class.

### 2.3 Reader check (the tool stops without a result, exit 3, if any line fails)

1. The eligible pairs at h = 1 are 660, 1240 and 2597 [RES:44-48].
2. For h in {1, 5, 20, 100}, every stratum and variant that the stored JSON holds (`sessions.<s>.one_step` and `sessions.<s>.horizons.<h>`, keys `raw.mae`, `raw.rmse`, `raw.bias`, `raw.within1`, `n`) is reproduced to 9 decimals.

A difference means a reader bug, and the re-run rule of 6 applies.

### 2.4 Decision rules

For every model (v0, v1) separately, session by session, never pooled.

**QI-1 (does a model overtake hold-last as the interval grows).**
* At an interval a model **beats** hold-last iff n >= 100 and the skill ratio (F0) is <= 0.95; **loses** iff >= 1.05; otherwise "no clear difference".
* The **crossover** of a model in a session is the smallest tested interval from which the model beats hold-last at every longer tested interval, with at least 3 tested intervals from there on.
* "The model overtakes hold-last as the interval grows" is CONSISTENT WITH iff a crossover exists in at least 2 of 3 sessions for that model; INCONSISTENT WITH iff in none; else NOT DECIDABLE.

**QI-2 (gap to the oracle).** Per model, session and interval: **load-limited** iff removed share >= 0.5 and leftover ratio <= 0.95; **formula-limited** iff removed share < 0.25 or leftover ratio >= 1.05; else **mixed**. "Error growth with the interval is mostly load-limited" is CONSISTENT WITH iff the label is load-limited at 3 of the 4 longest tested intervals (30, 50, 70, 100) in at least 2 sessions; INCONSISTENT WITH iff the label is formula-limited at those intervals in at least 2 sessions; else NOT DECIDABLE.

**QI-3 (lean against scatter).** **Lean-dominated** iff lean share >= 0.5; **scatter-dominated** iff <= 0.2; else **mixed**. Reported for F0 and for F5 (idle regime and cooling regime separately). "The lean has the same sign in all sessions" is INCONSISTENT WITH iff the sign of the F0 bias of a model differs between two sessions at the same interval, at at least 3 of the 12 intervals; else CONSISTENT WITH.

**QI-4 (sensor step as a floor).** **Step-limited** at an interval in a session iff the F0 MAE of hold-last there is below 0.538 C; otherwise not step-limited. The tool also prints the interval at which hold-last's MAE first reaches 0.538 C in each session. No class beyond this.

**QI-5 (strata).**
* A stratum is **model-worse** in a session iff n >= 100 and the skill ratio is >= 1.05 for both models.
* "The miss depends on CPU level" is CONSISTENT WITH iff, at at least half of the tested intervals where all three CPU-band cells reach 100 origins in both run 1 and Monday, the ranking of the three ratios (lowest to highest) is the same in both sessions for the same model; otherwise NOT DECIDABLE. There is no INCONSISTENT class.
* The same rule for temperature bands, using only the bands that reach 100 origins in both sessions.

### 2.5 Uncertainty

Neighbouring pairs are not independent [INT:14], so no p-value is computed [DES:98].
1. Every block's value is listed (blocks = the phases of run 1 and Monday and the trials of Saturday, 29, 15 and 11 blocks; an origin belongs to the block that holds its time) [DES:96-97].
2. A rough range by block bootstrap: resample whole blocks with replacement, 1000 resamples, seed 20261204 with `random.Random(seed)` using only `.random()` (block index = `int(u * number_of_blocks)`); per resample the skill ratio of each model and interval; report the 5th and 95th percentile. It is a range, not a test. For intervals of 20 readings or more an origin's window crosses blocks, so the range is too narrow; the tool prints this beside every such range.
3. Agreement across sessions is counted as "k of 3". It is not a probability.

## 3. Per-session fits and leave-one-session-out (cards QW-3 and QW-4)

### 3.1 What it is

A new tool `scripts/fit_pi_session_models.py` with `tests/test_fit_pi_session_models.py` (tests first, synthetic data only). It imports the helpers of the frozen fit tool read-only, as the v1 design did [V1D:48], and the Saturday logger reader of the evaluation tool. It fits no model that is saved or used anywhere else. Same file rules as 2.1. Outputs: `notes/PI_SESSION_FITS_RESULTS_2026-12-04.md` and `.json`. This is a model fit on sessions that were already seen: EXPLORATORY, and it changes no existing model.

### 3.2 The fit

* **Form**: the C1 form only, `T_hat = T0 * exp(-dt/tau) + a * W + b * I_cpu(tau)`, held load, with `b >= 0` (if `b` comes out negative, refit with `b = 0` and flag it) [V1D:32], [V1D:50].
* **Pairs**: every temperature reading is an origin; horizons 15, 30, 60, 120, 240 and 300 s; the target is the nearest reading within 1.5 s; origin and target in the same session's scored span; the load is defined at the origin; pairs never join two sessions [V1D:25].
* **Grid and objective**: `tau` in (10, 15, 20, 30, 45, 60, 90, 120, 180, 240, 360, 480, 720, 1080, 1620, 2400) s; sum of squared misses with weight 1 on every pair; at equal sum the smaller `tau`; a best `tau` on the first (10 s) or last (2400 s) grid value is flagged "edge" [V1D:47-52].

### 3.3 QW-3 (one fit per session)

* Per session: the whole profile (the sum of squared misses at each of the 16 `tau`), the best `(a, b, tau)`, the steady value at 100 % CPU for the best three `tau`, and a block bootstrap (1000 resamples, seed 20261204, whole blocks, full refit per resample) with the 5th and 95th percentile of `a`, `b` and the best `tau`.
* For each of the 3 pairs of sessions: the tau part is **stable** iff the ratio of the larger best `tau` to the smaller is <= 1.5 and neither is edge; **not stable** iff that ratio is > 2 and neither is edge; else NOT DECIDABLE. The `a` part is **stable** iff the two values of `a` differ by <= 0.538 C; **not stable** iff by > 1.076 C; else NOT DECIDABLE.
* The structure is **stable** iff all 3 pairs are stable in both parts; **not stable** iff at least one pair is not stable in at least one part; else NOT DECIDABLE. `b` is reported, with no rule.
* **Prediction written now**: `a` will be "not stable" for at least one pair, because the idle levels already differ by 3.45 steps [DGR:276].

### 3.4 QW-4 (leave one session out)

* Three folds. (i) Train on run 1 and Monday, test Saturday: this is v1 itself and is read from the interval tool (no refit). (ii) Train on Monday and Saturday, test run 1. (iii) Train on run 1 and Saturday, test Monday. The pairs of the two training sessions are pooled for the fit only.
* Each fitted model is scored on the held-out session at the 12 intervals of 2.2 with the same eligibility, causal prediction and metrics.
* **Rule**: (a) at one reading, the skill ratio is <= 1.05 in 3 of 3 folds; (b) at 100 readings, the ratio is <= 0.95 in at least 2 of 3 folds. Each is reported as "k of 3". A fold whose training pool holds the only high-load data of the other sessions is listed as an extrapolation [V1D:61].

## 4. The Pi sitting: blind session, QW-1 and QW-2

### 4.1 Status and roles

One sitting on Sun 2026-12-06 in the single block of D-3 (4 to 5 h, no repeat). The user runs every command on the Pi and on the laptop; CC runs nothing on the Pi and sees the files only afterwards. A runbook for the user is a separate note written before the sitting; it is not part of this registration. Blind means: blind to the models and to the schedule (written once, before the data exist); it is not blind to the analyst who wrote these rules after seeing three other sessions.

### 4.2 What is frozen before the sitting (gate G2)

The models v0 and C1 (hashes in section 1), hold-last, the schedule file `pi/stimulus_schedule.blind_2026-12-06.json` (a transcription of 4.3), the scorer `scripts/score_pi_blind_session.py` with its tests, the runbook, and this note. A short freeze note lists the SHA-256 of each; it is committed before the sitting. The scorer imports the readers and metrics of the frozen evaluation tool read-only, reads the new files through paths given on its command line, prints each input's SHA-256 before scoring, refuses to overwrite, and runs once on the real files.

### 4.3 The schedule (CPU and idle phases only, no memory phases)

Run by `pi/stimulus.py` without a shuffle seed, so the order is as written [STM:196]; four workers; the default thermal guard of 80 C, which can only be lowered [STM:35]; a CPU level is a percent of all cores [STM:155]. Total 3835 s (63.9 min), under the runner's cap of 7200 s [STM:90]. The levels 5, 10, 20, 30, 35, 45, 55, 60, 70, 80, 85 and 95 % were not used in the earlier sessions, whose CPU holds were 25, 50, 75 and 100 % for 90 s [V1D:106]; the two 100 % phases (25 s and 300 s) have new lengths. It tests a new schedule made by the same kind of generator as run 1, not new programs.

| # | Name | Kind | Level % | Seconds |
|---|---|---|---|---|
| 1 | open_idle | idle | 0 | 600 |
| 2 | p01 | cpu | 35 | 150 |
| 3 | p02 | cpu | 85 | 40 |
| 4 | p03 | cpu | 10 | 120 |
| 5 | p04 | cpu | 60 | 240 |
| 6 | p05 | cpu | 100 | 25 |
| 7 | p06 | idle | 0 | 90 |
| 8 | p07 | cpu | 20 | 200 |
| 9 | p08 | cpu | 70 | 60 |
| 10 | p09 | cpu | 45 | 180 |
| 11 | p10 | cpu | 95 | 120 |
| 12 | p11 | cpu | 5 | 60 |
| 13 | p12 | idle | 0 | 360 |
| 14 | p13 | cpu | 55 | 30 |
| 15 | p14 | cpu | 30 | 270 |
| 16 | p15 | cpu | 80 | 90 |
| 17 | p16 | idle | 0 | 300 |
| 18 | hot_hold | cpu | 100 | 300 |
| 19 | close_rest | idle | 0 | 600 |

The hot hold is the last load phase on purpose: if the guard stops the schedule there, every earlier phase is still scored. It follows a 300 s idle phase so it starts from a cooler board. The long near-idle stretch is phase 13 (360 s).

### 4.4 Streams and files

* **Primary stream** (scored): the receiver log written on the laptop by `twin/pi_receiver.py` from the sender's 3 s samples, plus the runner's event log (`--out`): the same two-file format as run 1 [DES:63].
* **Secondary stream**: the Saturday logger `pi/proc_logger.py` with `--hw`, started before the schedule and stopped after it, with the settings of the Saturday session (samples every 3.0 s, hardware readings every 15 s). It is used for QW-2 and for a descriptive comparison of the two CPU numbers (the open E5 gap, [DGP:151]); not for K1 to K6. The logger's own load is about 0.5 CPU points [DGR:194]; it is inside both CPU numbers.
* New files go to the git-ignored run folder, are never edited, and their SHA-256 is computed and written down before anyone opens them.

### 4.5 Start state and time budget

* The Pi is switched on at least 30 minutes before `open_idle` starts and left idle. The settle check is reported, not used to exclude anything: the temperature range over the last 300 s of `open_idle` is at most 1.076 C (2 steps); otherwise the session is labelled "not settled" and still scored.
* Time budget inside the 5 h block (my estimates; the earlier runbooks give the rehearsal and run lengths [APR:297]): bring-up and hash checks 0.5 h; rehearsal at most 0.25 h plus a settle wait of 0.25 h; schedule 1.07 h; a 5 minute tail 0.1 h; read-only facts 0.25 h; shutdown and file hashing 0.5 h. Planned 2.9 h, reserve 2.1 h. **Hard stop at 5 h from the start of the block; the schedule is never restarted.**

### 4.6 What is scored on the blind session

* Scored span: the first `phase_start` to the `end` record of the runner's log; blocks: its 19 phases; eligibility as [DES:33-37].
* **K1 to K6** exactly as in [DES:108-120] (thresholds from the 0.538 C step, evidence rule of at least 100 pairs, K6 on at least 10 blocks with 5 pairs), for v0 and v1 separately, mechanical outcome only. Hold-last is the reference and cannot be the answer.
* The interval table of 2.2 for this session alone (cells of at least 100 origins), with the same classes of 2.4 applied to the one session, and the oracle variants as descriptive only.
* The block bootstrap of 2.5 for this session.

### 4.7 QW-1 (resting temperature)

* New level `L_open` = the mean temperature from 60 s after the start of `open_idle` to its end (the definition of [DGP:38]). The closing rest follows a hot hold and is not settled, so it gives no idle level (Saturday rests reached the 600 s cap in 4 of 10 trials [TRR:68-71]).
* Rule of [DGP:118], with four levels: CONSISTENT WITH a baseline shift iff the range of the four idle levels (48.440, 49.180, 47.323 C and `L_open`) is at least 0.538 C and at least twice 0.968 C, the range of the Saturday pre-window means [DGR:277]; INCONSISTENT WITH iff the range is below 0.269 C; else NOT DECIDABLE.
* Arithmetic on the stored levels: the three old levels span 1.856 C, below 1.936 C, so the class changes from NOT DECIDABLE only if `L_open` is at or above 49.259 C or at or below 47.244 C.
* No room reading exists (D-8), so attributing any shift to ambient stays NOT TESTABLE.

### 4.8 Predictions written before the data exist

Each is reported as met, not met or NOT EVALUABLE (fewer than 100 origins). None is a pass or fail of the twin.

| # | Prediction for the blind session | Why this is the prediction |
|---|---|---|
| BP1 | at 1 reading both v0 and v1 lose to hold-last: skill ratio >= 1.05 | in all three stored sessions both ratios are above 1.05 (the smallest is about 1.058, v1) [RES:100], [RES:124], [RES:148], [RES:395], [RES:419], [RES:443], [RES:676], [RES:700], [RES:724] |
| BP2 | at 5 readings neither model beats hold-last: skill ratio >= 1.00 for both | stored ratios are above 1.00 in all three sessions (the smallest is about 1.011, v1) [INT:29], [INT:33], [INT:37] |
| BP3 | at 100 readings the oracle removes at least half of the miss: removed share >= 0.5 for both models | the stored share is about 0.57 to 0.76 on run 1 and Monday and 0.22 to 0.29 on Saturday; this schedule changes load inside almost every 300 s window, like run 1 and Monday [RES:327], [RES:608], [RES:885] |
| BP4 | v0 leans warm when idle: bias in stratum F5 idle regime >= 0.0538 C (0.1 step) with at least 100 origins | the stored v0 idle-regime bias is +0.364, +0.405 and +0.607 C [DGR:73-75] |
| BP5 | at 100 readings v0 beats hold-last: skill ratio <= 0.95 | v0 did on run 1 and Monday (about 0.81 and 0.91), not on Saturday [INT:31], [INT:35], [INT:39] |

### 4.9 QW-2 (throttling and clock) on the hot hold

* Rows: the logger's `--hw` readings (every 15 s) whose sample temperature is at or above 61 C (the temperature of the sample that carries the reading).
* **Soft limit engaged on this board** iff at least 3 such rows show bit 3 (0x8) set or an arm clock at or below 1.25 GHz. **Not engaged** iff at least 10 such rows all show bit 3 unset and an arm clock of 1.39 GHz or more. Otherwise NOT DECIDABLE.
* Only the current bits 2 and 3 are used: "has occurred" bits stay set and the documentation does not say since when (plan note, section 2.6, row L6).
* If engaged: a clock effect on the miss is CONSISTENT WITH iff two clock cells of the primary stream with at least 100 pairs each differ in bias by at least 0.538 C [DGP:68]; with 100 pairs in a 300 s hold this is probably NOT EVALUABLE.
* If fewer than 10 rows reach 61 C, the class is NOT DECIDABLE and the table is printed.

### 4.10 Partial and aborted sessions

* If the runner ends early (guard stop, signal, error), the scored span ends at its `end` record, completed phases are scored, the session is labelled "partial", and nothing is restarted.
* If more than 5 % of in-span pairs are ineligible (gaps), the session is labelled "degraded" and still scored; every ineligible pair is listed.
* If the logger cannot run beside the sender, the primary stream is scored and QW-2 is NOT DECIDABLE with "no hardware rows".
* If the sender, receiver or runner fails so that fewer than 100 eligible pairs exist, nothing is scored and the sitting's results are only the facts below.

### 4.11 Read-only facts to record (not scored)

(1) whether the Pi boots to a text console; (2) which of chromium, chromium-browser and firefox are installed (the list of [APR:50]) and whether any office program is installed (not in that list); (3) the operating system and kernel versions; (4) whether `vcgencmd` is found; (5) free memory and disk space; (6) the SHA-256 of the files of section 1 as they are on the Pi, against the repository table. These feed the Phase 2 gate (plan note, section 4.2, Q5).

## 5. Differences from the plan note (sections 3.2 to 3.5)

1. **QW-1 gets one new idle level, not two**: the closing rest is not settled (4.7). The room reading is dropped (D-8).
2. **The hot hold is 300 s, not "at least 10 minutes"**: the rule needs at least 10 hardware rows at or above 61 C (at least 150 s) and a longer hold from the sitting's cooler start risks the 80 C guard. The hold is the last load phase (4.3).
3. **The load generator is `pi/stimulus.py`** (CPU and idle phases of arbitrary level and length), so the session tests a new schedule, not new programs (4.3).
4. **The scored stream is the receiver log** (what the twin sees); the logger is secondary (4.4).
5. **Five predictions are registered** (4.8); the plan note listed none.
6. **A runbook for the user is needed** and is not in the effort table of the plan note (section 5.5): about 3 CC hours (my estimate), written before the sitting.
7. **The QI tool is smaller than planned** where the frozen evaluation tool already has `evaluate_horizon` for any interval [EVT:594]; no change of the 10.5 CC hours is made here.

## 6. Run-once rule, amendments, what this cannot show

* **Run once.** Each tool runs once on the real inputs. A re-run is allowed only after a bug shown by a new failing test, with the reason and the diff declared in the results files. Nothing changes after a result is seen.
* **Amendments**: none so far. Changes by the user before any code are not amendments.
* **New files only.** Created by this work: the two tools and their tests (2.1, 3.1), the scorer and its tests (4.2), the schedule file `pi/stimulus_schedule.blind_2026-12-06.json`, the runbook, the freeze note, and the results notes. No frozen file is edited: `scripts/eval_pi_next_value.py`, `scripts/diagnose_pi_errors.py`, `scripts/fit_pi_temp_model_v1.py`, `twin/config.py`, `twin/failure_detector.py`, everything else in `pi/`, the model files, and every note dated 2026-11-08, 2026-11-17 or 2026-11-20.
* **What this cannot show.** One board, one room, one sensor with a 0.538 C step; three existing sessions that were all looked at; a blind session that is blind to the models and the schedule only; a generator of the same kind as run 1; no new program; an unverified chain (sender, receiver and logger running together has not been tried on this board); no ambient reading; a soft limit that may or may not act on this board.

## 7. What the user signs off

Reply "sign off" or give changes to any of these numbers before any code: the interval grid (2.2); the ratio margins 0.95 and 1.05 (2.4); the shares 0.5, 0.25, 0.2 (2.4); the bootstrap (1000 resamples, seed 20261204); the fit grid and the factors 1.5 and 2 (3.3); the schedule table and the 80 C guard (4.3); the 5 h hard stop (4.5); the five predictions (4.8); the QW-2 counts 3 and 10 and the 61 C line (4.9); the differences of section 5.

Amendments: none.
