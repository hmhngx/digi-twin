# Pi application-level session: rules, written BEFORE the schedule file and before any data (2026-11-08)

**STATUS: PRE-REGISTERED and EXPLORATORY.** This note is complete before the schedule file, the example config or the runbook exist, and before any application-level data exists. From the moment it is committed it is frozen. It never says "validated" of a result, never says the Pi will or will not overheat, and makes no causal claim about the physical mechanism behind a temperature. The session is planned for Monday 2026-11-09. The tool that runs it is `pi/run_apps.py`; the results go to a new note, not into this one.

Tags used: `(fixed here)` marks a detail the instruction left open and that I fixed now, before any result. They are collected in section 11.

## 1. Status and inputs

- Written 2026-11-08 at repository HEAD `04beb4a` (branch master). Nothing tracked was modified when it was written.
- Runner: `pi/run_apps.py` (commit 04beb4a, sha256 `52251e4d00bb87e292145d9450a74a452226360c5fcaa962249072a28b877000`) with `tests/test_run_apps.py`. Its log format is described in the module text of the runner (record types `start`, `phase_start`, `app_start`, `app_skipped`, `app_stop`, `guard_stop`, `warning`, `phase_end`, `end`). Nothing in it has run on the Pi.
- Model under test: **v0**, frozen in `notes/PI_MODEL_V0_FREEZE_2026-11-08.md` and `notes/PI_MODEL_V0_FROZEN_2026-11-08.json` (commit 566e286). Its expectations E1 to E3 are written there and are not repeated or changed here.
- Scoring pairs, hold-last and the 0.54 C margin follow `notes/PI_FORMULA_RULES_2026-11-07.md` (commit a04fee7, sha256 `589afb8c2da073d443b7ce16807dd5537cb3a88cfe305a1edf5238901181c5b8`), sections 2, 4 and 6, with the changes stated in section 5 below.
- The receiver log of the session and the runner log are produced on 2026-11-09 and do not exist yet.

## 2. Purpose

The professor asked for "different levels of CPU load and memory usage which can be done by running a varied number of applications". This session answers that with four questions, in this order of importance:

- (a) Measure the **CPU and memory footprint** of each chosen application on the Pi.
- (b) Record the **temperature at several load levels**, where a level is defined by the NUMBER of applications running (0, 1, 2, 3 or 4).
- (c) Include **one heavy full-load phase** (4 busy-loop processes, one per core).
- (d) Give an **out-of-sample test of frozen model v0**: it was fitted on run 1 (30 Oct) and has not seen this data.

It is not a measurement of the sensors' accuracy, not a thermal model of the Pi, and not a forecast test: v0 is told the CPU load that actually happened.

## 3. Schedule

All durations in seconds. Nominal times count from the `phase_start` record of the first phase; each stop takes a fraction of a second to a few seconds, so real times drift a little (the log has the real ones). Total **3720 s = 62.0 min**.

| # | Phase name | Apps running | Duration | Nominal start | Nominal end |
|---|---|---|---|---|---|
| 1 | idle_baseline | none | 300 | 0 | 300 |
| 2 | A1_alone | A1 | 300 | 300 | 600 |
| 3 | rest_A1 | none | 120 | 600 | 720 |
| 4 | A2_alone | A2 | 300 | 720 | 1020 |
| 5 | rest_A2 | none | 120 | 1020 | 1140 |
| 6 | A3_alone | A3 | 300 | 1140 | 1440 |
| 7 | rest_A3 | none | 120 | 1440 | 1560 |
| 8 | A4_alone | A4 | 300 | 1560 | 1860 |
| 9 | rest_A4 | none | 120 | 1860 | 1980 |
| 10 | A1_A2 | A1, A2 | 300 | 1980 | 2280 |
| 11 | A1_A2_A3 | A1, A2, A3 | 300 | 2280 | 2580 |
| 12 | A1_A2_A3_A4 | A1, A2, A3, A4 | 300 | 2580 | 2880 |
| 13 | rest_after_apps | none | 180 | 2880 | 3060 |
| 14 | full_load | burn4 | 360 | 3060 | 3420 |
| 15 | final_rest | none | 300 | 3420 | 3720 |

Arithmetic, checked: 300 (baseline) + 4 x 300 (single apps) + 4 x 120 (their rests) = 1980; + 3 x 300 (multi-app phases, no rests between them) = 2880; + 180 + 360 + 300 = **3720**. There are 15 phases. The three multi-app phases follow each other directly; the 120 s rest after A4 precedes the first of them.

`burn4` is an entry of the apps config: four busy-loop processes, one per core (pinned where the system allows it), each ending by itself after 420 s as a second safeguard. Its exact text is in `pi/apps_config.example.json` and must be copied unchanged into the Monday config. The phase order is fixed (not shuffled); see section 11.

The runner enforces: the hard cap of 7200 s, a thermal guard at 80 C (it can only be lowered), a memory check before each app starts, and an exclusive log file (module text of `pi/run_apps.py`).

## 4. Pre-registered definitions (fixed here)

All times are the Pi clock: `t_epoch_ms` of the runner log and `measured_at_ms` of the receiver readings. All intervals are closed at both ends.

- **Phase start** = `t_epoch_ms` of the phase's `phase_start` record. **Phase end** = `stop_requested_t_epoch_ms` of its `phase_end` record: the instant SIGTERM was sent, which is the phase start plus `duration_s` unless the phase was cut short. The `t_epoch_ms` of `phase_end` itself is later by the time the apps took to stop and is not used for intervals.
- **Footprint of an application** = (mean `cpu_utilization` over the interval from 60 s after the start to the end of its single-app phase) minus (the same mean over the interval from 60 s after the start to the end of the initial `idle_baseline`); and the same for `memory_utilization`. Reported with n (number of readings) and the standard deviation of the readings in each of the two intervals, and the two means themselves. The standard deviation is descriptive: readings are 3 s window means and neighbours are not independent, so no confidence interval is claimed.
- **An app that was skipped (low memory, or could not be started) or exited early** is reported as such, with its log records, and no footprint is computed for it. Its phase is **not repeated**. "Exited early" means any `app_stop` with `stopped_by` `exited_early`, whenever in the phase it happened.
- **Levels** = the number of applications running: 0 is the initial `idle_baseline`; 1 is each of the four single-app phases, reported separately and not pooled; 2 is `A1_A2`; 3 is `A1_A2_A3`; 4 is `A1_A2_A3_A4`; `burn4` is the full-load level (`full_load`). The level of a phase counts the apps that actually ran (`apps_started` in its `phase_end`), not the apps listed.
- **Temperature per phase**, reported for every phase and level, descriptively: the reading nearest the phase start and the reading nearest the phase end (each within 1.5 s, else "none"), the minimum, maximum and mean over the interval from 60 s after the start to the end, and n. No threshold, no test.
- The temperature sensor moves in steps of **0.538 C** (results note `notes/PI_FORMULA_RESULTS_2026-11-07.md` section 12). A difference smaller than one step is not a difference.

## 5. Scoring of v0 on the session's data (no refit)

v0 is used exactly as frozen: `a`, `b`, `tau` and the prediction formula of the freeze note. No parameter is fitted, changed or tuned on the session data, and no grid, horizon or margin is changed.

- **Session span** (fixed here) = from the `phase_start` of `idle_baseline` to the `t_epoch_ms` of the runner's `end` record, closed at both ends.
- **Pairs** = as in the formula rules, section 4: every temperature reading is an origin; horizons h in {15, 30, 60, 120, 240, 300} s; the target is the temperature reading nearest to origin + h within +/- 1.5 s, inclusive, the earlier one if two are equally near, and the pair is skipped if there is none; the model uses the actual elapsed time of a pair. A pair counts only if **both the origin and the target lie inside the session span**, and **origins inside the `idle_baseline` are excluded** (an origin must be at or after the end of the baseline, as defined in section 4). Targets may lie in any phase after the origin.
- **Forcing** = the realised, piecewise-constant system `cpu_utilization`: L(t) = the value of the latest reading with `measured_at_ms` <= t (formula rules section 2). This is a what-if with known load, not a forecast.
- **Metrics**, per horizon: n, MAE and signed bias (prediction minus actual) for v0 and for hold-last (predict the origin temperature) on the **identical** pairs; gap = MAE(hold-last) minus MAE(v0).
- **"v0 better than hold-last at a horizon"** only if the gap **exceeds 0.54 C** (strictly greater). Otherwise the verdict is exactly "no difference claimed". No verdict of "worse" is defined. The formula rules asked for the margin in both directions of a swap test; here there is one held-out set, so there is one gap per horizon.
- **Two reporting sets**, each with the metrics above: (i) the **whole session** (the pairs just defined); (ii) the **full-load phase and its following rest**: the pairs whose origin and target both lie in the interval from the start of `full_load` to the end of `final_rest`.
- **Descriptive checks of E1 and E3** (no decision rule): the signed bias of v0 on the pairs of (i) whose target reading is above 69.0 C, with n; and the number of readings above 70.908 C and the maximum reading of the session.
- v0 and hold-last are scored on the same pairs by the same code; the tool that does it is written and tested before the data is read (section 10).

## 6. If the guard trips

If the temperature reaches the guard limit (80 C by default, or the lowered limit used in the sitting) the runner stops every app, writes `guard_stop` and ends the whole schedule. The data up to that point is scored as it is: the session span ends at the `end` record, phases that never started are reported as not run. **No phase is re-run to get a better result and no threshold is changed.** A partial session is reported as partial.

## 7. Anchors and sanity checks, run on arrival of the logs

Reported as observed; a failure is reported, not repaired, and no cause is diagnosed here.

- Receiver log: number of `sample` records; whether `seq` is contiguous (first, last, number of gaps); number of missed samples; counts of each value of the `ditto` field (`ok`, `failed`, `disabled`); the first and last `measured_at_ms`.
- Runner log: has a `start` and an `end` record; `end.reason`; every started phase has a `phase_end`; the list of `app_skipped` and `app_stop` records with their `stopped_by`.
- Provenance: `apps_sha256` in the runner's `start` record equals the sha256 of the committed Monday config, and `schedule_sha256` equals the sha256 of `pi/apps_schedule_2026-11-08.json`.
- The temperature range (minimum, maximum) of the `idle_baseline`.
- That every single-app and multi-app phase shows a higher mean `cpu_utilization` over its interval (section 4) than the `idle_baseline` does. If one does not, that is reported as it is.
- The sha256 of every file, before and after, as in earlier sessions.

## 8. What this session cannot show

- **One Pi, one session, one phone-hotspot link.** Nothing generalises to other boards, cases, rooms or networks.
- **Heat left from earlier phases is present** in every phase after the first and is not separated out; the order is fixed.
- **CPU frequency and governor are not modelled.** Readings at high temperature in run 1 were mostly at 1400000 kHz.
- **The effect of memory on temperature is not identified** (results note section 8). A memory-holding application changes more than memory.
- **The applications are a small convenience sample** (four, chosen by availability on the Pi). Their footprints say nothing about other programs.
- **The number of applications is not a measure of load**: four light applications and one heavy one are different levels of the same label. The levels are named by count because that is what was asked; the measured `cpu_utilization` is the load.
- Nothing is learned about holds longer than 360 s or about readings above 70.908 C except as an extrapolation of v0.

## 9. Choices fixed ONLY on Monday morning, before the sitting

- The four application commands **A1 to A4** and any app-specific setup. They are chosen on the Pi from what is installed and runs there, by availability and by running time alone: each must keep running for at least the 300 s of its phase (a loop or a server, not a finite job), because an app that exits early gets no footprint and is not repeated. They are not chosen, changed or dropped on the basis of any temperature or load number.
- They are written into one config file (`{"apps": {...}}`, the format of `pi/apps_config.example.json`, keeping `burn4` unchanged), **committed** before the sitting, and its **sha256 is written into the session record BEFORE the schedule starts**. After that the config cannot change; the runner logs the sha256 of the file it read, and section 7 compares the two.
- The rehearsal (two harmless apps, a lowered guard, never analysed) comes before the real run and is not part of any result.

## 10. Deliverables, forbidden claims, re-run rule

- Deliverables: this note (committed alone, frozen); the example config, the schedule file and the runbook; on Monday the committed config; later, an offline tool that computes sections 4, 5 and 7 and its tests (committed before the data is read), and a results note.
- **Forbidden claims:** "validated"; that the Pi will or will not overheat; that memory raises temperature; any causal claim about the physical mechanism or about heat carried over between phases; any claim about 75 C other than as an extrapolation; any claim that the four applications are representative.
- The tool that scores the session runs on the real data once. A re-run is allowed only after a bug is demonstrated by a new failing test, with the diff and the reason written in the results note; never to improve a number. No threshold, margin, horizon or definition is changed after seeing results. A model fitted after seeing the data is v1 or higher and is labelled so.

## 11. Decisions fixed here, and open objections

Fixed here where the instruction was silent: the session span and its end (the runner's `end` record); the phase end for intervals (`stop_requested_t_epoch_ms`); closed intervals; the level counts the apps that ran; no footprint for an app that was skipped or exited early; the standard deviation is that of the readings; the full-load reporting set (from the start of `full_load` to the end of `final_rest`); the descriptive E1 and E3 checks; the selection rule for A1 to A4 (running time and availability only); `burn4` ends by itself after 420 s.

Open objections, kept as written; none substituted:

1. **Fixed order.** The phases are not shuffled. Level is confounded with position in the session and with accumulated heat; the 4-application phase and the full-load phase come late and warm. A shuffled order would need a longer session.
2. **The 60 s offset** assumes an application settles within a minute of starting. A browser or a database may not; this is not checked, and the standard deviation shows only how much the readings vary.
3. **One baseline.** The idle baseline is at the start only; the rests are not baselines, because the Pi is still warm.
4. **Held-forward CPU reading.** A `cpu_utilization` reading is a mean over the 3 s before its time; holding it forward lags the true load by about one reading, which matters most at h = 15 s.
5. **Pairs are not independent.** Neighbouring origins share most of their horizon, so n overstates the information; the 0.54 C margin is a rule, not a test.
6. **v0 is given the realised load**, hold-last is not: a gain over hold-last is a what-if with known load.
7. **A guard trip or a skipped app changes what the session contains**, and the scoring then covers less than the plan.
