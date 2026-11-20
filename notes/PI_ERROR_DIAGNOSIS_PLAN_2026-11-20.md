# Pi twin error diagnosis plan (2026-11-20): why are the predictions not accurate?

**EXPLORATORY. NOT VALIDATED.** This is a plan. It contains no code and was written before any diagnosis run. Nothing in it is a result. The Pi 3 B+ has no power measurement; this plan speaks of CPU %, memory % and temperature only.

## 0. Purpose, rules, disclosure

Second half of Prof. Siddiqui's goal of 2026-11-20: "if the model is currently not accurate, do the best to figure out why it is not accurate". The first half is `notes/PI_NEXT_VALUE_EVAL_DESIGN_2026-11-20.md` (commit `aa5165d`), whose tables (the evaluation of one-step and longer-horizon predictions) several tests below read.

Rules of this plan:

* **Recorded data only.** Every test runs on the three existing sessions (run 1, Monday, Saturday; roles and the "no session is blind" statement as in note A, sections 0 and 2). **No fitting, no new model, no parameter changed.** The only computations are descriptive statistics, the frozen predictors of note A, and substitutions that use a number recorded in the data (named where they occur).
* For each explanation: the exact source in the project files; the exact test; what result counts as **CONSISTENT WITH**, **INCONSISTENT WITH** or **NOT DECIDABLE**; the sample-size limit. "Consistent with" is never "caused by": a controlled comparison would be needed for that, and none exists in these data.
* **NOT DECIDABLE** is also the result of any test whose evidence count (the minimum n of its rule) is not reached.
* Thresholds come from the sensor step s = 0.538 C: 0.1 s = 0.0538 C, 0.5 s = 0.269 C, 1 s = 0.538 C; the minimum count is 100 pairs per cell (the rule of note A section 6) unless a test says otherwise. They are fixed here, before the diagnosis script exists.
* **Disclosure.** The writer has seen the P0 inventory (idle means 48.440, 49.180 and 47.323 C; persistence; the hold-last one-step MAE of 0.36 to 0.46 C), the Phase 1 benchmark results, and the Saturday trial report (`notes/PI_PROC_TRIALS_REPORT_2026-11-15.md`, untracked, read for its numbers). The thresholds of E10 and E3 were written knowing those numbers. P0 also printed the Saturday clock-frequency counts and the first soft-limit flag reading. No error has been split by clock state, `n_total` or program, and the per-core values of the Saturday trials have not been looked at.
* The diagnosis (P4) is run once, by a new script with new tests (new files, named in section 6).

## 1. Candidate explanations

E1 to E9 are the list given with the task; **E10 and E11 are added** (reasons in the table). None is dropped: each has a source in the project files, listed below. Sources are given as file and line.

| id | explanation (as it would be stated) | added or kept |
|---|---|---|
| E1 | the models' 0 % CPU levels (v0 52.843 C, C1 52.159 C) are above the idle levels observed, which also differ between sessions; there is no baseline term | kept |
| E2 | one time constant against a fast part and a slower part | kept |
| E3 | equal CPU, different heating (xz against the hash loop) | kept |
| E4 | clock frequency and the soft-limit flag; the models have no frequency term | kept |
| E5 | sensor quantisation; alignment and definition of the CPU window | kept |
| E6 | the logger's own load and background activity (`n_total`) | kept |
| E7 | memory (the earlier memory rule failed) | kept |
| E8 | the constant-load assumption at longer horizons | kept |
| E9 | a non-linear steady state `T_ss(cpu)` | kept |
| E10 | the idle level moves between sessions (ambient, board position): a baseline shift that no model term can follow | **added**: it is the part of E1 that is about sessions rather than about the intercept; separating them keeps E1 testable (research note line 117 and section 9.5) |
| E11 | the fits were pooled over horizons of 15 to 300 s and used the 3 s step as one of many, so "better than hold-last at one step" is the hardest comparison for them | **added**: documented in the formula rules (lines 34-36, 104) and the v1 design (line 43) and bears on how the first half of the goal is read |

## 2. The explanations: source, test, rule, limit

Notation: "idle level of a session" L = the mean temperature over the first idle window: run 1 `idle_start`, Monday `idle_baseline`, Saturday `opening`, each from 60 s after its start to its end (80, 80 and 80 readings; P0). `T_ss(M, c)` = `a + b * clamp(c, 0, 100)` of model M. Strata F1-F5, "eligible pairs", "idle regime" and "cooling regime" are those of note A (sections 1.1 and 3).

### E1. The 0 % CPU levels against the observed idle levels

* **Source.** `notes/PI_TWIN_QUERY_BENCHMARK_DESIGN_2026-11-17.md` line 158 (section 8 (ii): both models warm toward 52.843 and 52.159 C, 52.875 and 52.204 C at the Monday idle CPU) and line 71 (the idle levels: Monday mean 49.180 C, run 1 mean 48.440 C); the benchmark results lines 200 and 209 (TEST near-idle bias of the predicted maximum +4.081 C for v0 and +2.814 C for v1, 12 points); `notes/PI_MODEL_V0_FROZEN_2026-11-08.json` line 8; `notes/PI_MODEL_V1_CANDIDATE_2026-11-14.json` lines 150-154; `notes/PI_TEMP_PREDICTION_RESEARCH_2026-11-14.md` line 117 (the intercept carries a between-session offset of unknown cause).
* **Tests.** (1a) `gap(M, session) = T_ss(M, mean CPU of the idle window) - L`, for both models and the three sessions. (1b) In the idle regime (F5) of each session: the mean predicted one-step change of M, the mean actual change, and the signed bias of M (these satisfy bias = mean predicted change - mean actual change).
* **Rule.** CONSISTENT WITH iff, for the model, `gap >= 1 s` in all three sessions AND the idle-regime bias is `>= 0.1 s` in all three. INCONSISTENT WITH iff the idle-regime bias of some session with at least 100 idle-regime pairs has `abs(bias) < 0.1 s`. Otherwise NOT DECIDABLE. Reported per model.
* **Limit.** Idle regime pairs: 173 (run 1), 137 (Monday), 1924 (Saturday); each idle level rests on 80 readings of one window; three sessions. This tests whether the offset exists and is carried into the error, not why `a` is high (E2, E9 and E10 are the candidates for that; the C4 fit of the candidate file puts `a` at 50.818 C, `fits.C4.params`, line 976 onward).
* **Status.** TESTABLE NOW (the offset and its size). Its cause: see E2, E9, E10.

### E2. One time constant against a fast and a slower part

* **Source.** `notes/PI_MODEL_V0_FREEZE_2026-11-08.md` lines 53-54 ("The traces show a fast part (about 20 s) and a slower continued rise; v0 holds only the fast part"); `notes/PI_FORMULA_RESULTS_2026-11-07.md` lines 222-224 (cpu100_r1: 63.914 C at 10 s, 65.528 C at 20 s, 69.832 C at 90 s; "the 90 s holds cannot show where the slow rise ends"); `notes/PI_MODEL_V1_CANDIDATE_2026-11-14.json`: C4 (two time constants) `fits.C4`, line 974, with `edge: "first"` (tau 10 s is the first grid value; line 987) and `eligibility.C4.eligible` false (line 20211); `notes/PI_TEMP_PREDICTION_RESEARCH_2026-11-14.md` line 116 and line 128.
* **Tests.** (2a) Late rise in constant-load holds. Holds: Monday `A1_alone`, `A2_alone`, `A4_alone`, `A1_A2`, `A1_A2_A3`, `A1_A2_A3_A4` (300 s) and `full_load` (360 s), 7 holds; Saturday run windows of A1, A2, A4 (300 s), 6 windows. For each hold, from the reading at its start: the actual late rise `T(start + 300 s) - T(start + 120 s)` (readings nearest the instants), and the free-run prediction of v0 and v1 from the start reading with the realised CPU path (the oracle convention of note A section 5), at the same two instants. The prediction error of the late rise = predicted late rise - actual late rise. (2b) The existing C4 numbers, read from the candidate file without recomputation: training SSE (`fits.C4.sse` against `fits.C1.sse`: 30963 against 46393) and the pooled leave-one-phase-out free-run RMSE (`cv.C4` against `cv.C1`: 1.890 against 2.400 C).
* **Rule.** (2a) CONSISTENT WITH a missing slow part, for a model, iff the actual late rise is `>= 1 s` in at least 5 of the 7 Monday holds and 4 of the 6 Saturday windows AND the model's late-rise error is `<= -1 s` in at least the same numbers. INCONSISTENT WITH iff the actual late rise is `< 0.5 s` in at least 5 of 7 and 4 of 6. Otherwise NOT DECIDABLE. (2b) is quoted: the selection rule of the v1 design (line 82) passes over a candidate within 0.54 C of the best for a simpler one; C4's pooled RMSE gain over C1 is 0.51 C and it sits at a grid edge (ineligible). It is recorded as such and does not decide.
* **Limit.** 7 + 6 holds, each a single trace with a different start state; the Monday holds are in-sample for C1; the hold lengths (300 s) bound what a "slow part" can be told from a slow transient; the same late rise would follow from E9 or E4 (section 3).
* **Status.** TESTABLE NOW as a description of the late rise; separating E2 from E9 and E4 NEEDS NEW DATA (section 4).

### E3. Equal CPU, different heating

* **Source.** `notes/PI_TWIN_QUERY_BENCHMARK_DESIGN_2026-11-17.md` line 156 (the profiles of xz and the hash loop are 25.13 and 25.03 CPU points and differ in memory, 10.45 and -0.28 points; neither model uses memory; on Monday the rises at 300 s, taken relative to the reading before each phase and not to a pre-window, differ by 1.62 C, three sensor steps); `notes/PI_PROC_TRIALS_REPORT_2026-11-15.md` lines 24, 26, 28, 30 and 41-48 (Saturday: A2 followed by a rise of 6.86 C and A4 by 11.62 C relative to the pre-window in these trials on this board, at 25.6 and 25.5 % CPU); per-core data exist only in the Saturday logger (`cores_pct`: `pi/proc_sampler.py:574-580, 697`; `notes/PI_PROC_ANALYSIS_ADDENDUM_2026-11-14.md` lines 13-15).
* **Tests.** (3a) The phenomenon: the models' predicted one-step change for a given state depends on cpu_k only, so for the two programs it differs by at most `b` times the CPU difference; compute, over the A2 and A4 run windows (Saturday T02, T08; T04, T06), the mean predicted and actual change per window. (3b) The Saturday trials: mean rise of A2 against A4 by the rule of the trials runbook (the programs "differ in these trials" iff the difference of the means exceeds twice the larger replicate range and the largest control rise). (3c) Per-core mean busy % over `[run_start + 60 s, run_end]` for each of the four trials, cores sorted from the busiest.
* **Rule.** (3a)+(3b): the phenomenon is CONSISTENT WITH iff the programs differ by the runbook rule AND the two models' mean predicted changes for A2 and A4 differ by less than `0.1 s`; INCONSISTENT WITH iff they do not differ by the rule. (3c) The per-core distribution is CONSISTENT WITH being the difference iff the sorted per-core means of A2 and A4 differ by more than 5 percentage points at some rank in both pairs of replicates (5 points is one fifth of the 25-point load); INCONSISTENT WITH iff they differ by no more than 1 point at every rank; otherwise NOT DECIDABLE.
* **Limit.** Two replicates per program (Saturday), one run per program on Monday; the programs also differ in memory (E7) and in instruction mix, which no log records; the per-core numbers are a post-hoc look (not pre-registered anywhere).
* **Status.** The phenomenon is TESTABLE NOW. Its cause beyond per-core distribution NEEDS NEW DATA.

### E4. Clock frequency and the soft-limit flag

* **Source.** `notes/PI_MODEL_V0_FREEZE_2026-11-08.md` line 57 ("No CPU frequency or governor. b mixes cpu% at different clock speeds"); `notes/PI_TEMP_PREDICTION_RESEARCH_2026-11-14.md` lines 90-98 (soft limit 60 or 70 C, unresolved; the flag bits) and 111-112 (`scaling_cur_freq` may not show the real clock; 1400000 kHz in all 100 `full_load` readings up to 77.902 C); `notes/PI_APPS_SESSION_RESULTS_2026-11-09.md` lines 118-125 (600000 kHz in the rests, 1400000 kHz in the holds); the Saturday logger records `freq_khz_reported` in every sample (`pi/proc_sampler.py:535-541, 695`) and `--hw` readings (`arm_clock_hz`, `throttled_hex`) every 15 s (480 rows; `notes/PI_TWIN_PHASE2_PLAN_2026-11-17.md` line 62); the receiver logs carry `cpu_frequency_khz` (`pi/pi_sender.py:44, 154`).
* **Tests.** (4a) Confounding: in each session, the share of readings at each recorded frequency within each CPU band F1. (4b) Within a CPU band, one-step signed bias and MAE of v0 and v1 (note A definitions) split by the frequency recorded at k, for cells with at least 100 pairs each. (4c) Saturday `--hw` rows: the arm clock at readings with T >= 59 C and the `throttled_hex` values, as counts.
* **Rule.** (4b) CONSISTENT WITH iff, in some session and band, both frequency cells have at least 100 pairs and the biases differ by `>= 1 s`; INCONSISTENT WITH iff all such cells (at least one) differ by `< 0.1 s`; otherwise NOT DECIDABLE. (4a) and (4c) are reported without a class (they show whether (4b) can be evaluated at all).
* **Limit.** `scaling_cur_freq` is a spot value, not a mean over the 3 s window, and the documentation read says it may not show the real clock (research note line 97); frequency and CPU band are expected to be confounded; Saturday never exceeded 60.148 C (4 pairs between 60 and 70 C), so the soft-limit region is almost absent; neither `vcgencmd` reading was compared with sysfs on a loaded board.
* **Status.** The confounding is TESTABLE NOW; the effect itself NEEDS NEW DATA (clock and throttle flags read during sustained loads above 60 C; section 4).

### E5. Sensor quantisation; alignment and definition of the CPU window

Four parts, reported separately.

* **Source.** Quantisation: `notes/PI_TEMP_PREDICTION_RESEARCH_2026-11-14.md` lines 106 and 130 (step 0.538 C limits what can be told apart at one step). Window: `notes/PI_TELEMETRY_SPEC_2026-10-11.md` lines 81, 160 and 167 (the CPU window ends at the stamp; its midpoint is 1.5 s earlier); `notes/PI_MODEL_V1_DESIGN_2026-11-14.md` line 23 (the lag is kept, not corrected). Definition between logs: `pi/pi_sender.py:97-128`, `pi/proc_sampler.py:237-246, 690`. Sensor path: research note line 111 (sysfs `thermal_zone0`, never compared with `vcgencmd`).
* **Tests.** (5a) Resolution: the share of eligible pairs with `abs(actual change) <= 1 step` per session (hold-last within-one-step share, note A section 3). (5b) Alignment: from the evaluation of note A, for each causal model and session, the raw-MAE difference causal minus oracle in the stratum "first 60 s after a change" and in "later" (F4). (5c) Definition: the effect on the predicted step of the logger's own load (0.547 pp at idle, P0) = `(1 - exp(-3/tau)) * b * 0.547` for each model. (5d) none computable.
* **Rule.** (5a) CONSISTENT WITH a resolution limit iff the share is `>= 80 %` in all three sessions (a statement about the step, not about the share of model error it explains, which is NOT DECIDABLE because the continuous truth is unobserved). (5b) CONSISTENT WITH iff in at least two sessions the difference is `>= 0.1 s` in the first-60-s stratum and less than half of that in "later"; INCONSISTENT WITH iff it is `< 0.05 s` in the first-60-s stratum of all three; otherwise NOT DECIDABLE. (5c) INCONSISTENT WITH being a main cause at idle iff the effect is `< 0.1 s` for both models (arithmetic: 0.012 and 0.006 C). (5d) NOT TESTABLE.
* **Limit.** 5b rests on the 14 to 28 declared change instants per session; (5c) is the logger only, the sender's own load is not measured and no recording has both numbers.
* **Status.** (5a), (5b), (5c) TESTABLE NOW. The sensor path (5d) and the equality of the two CPU numbers in practice NEED NEW DATA (an overlapping recording; `vcgencmd measure_temp` beside sysfs; `vcgencmd` was found on the Pi by the logger, `thu_logger.jsonl` start record `vcgencmd_found` true).

### E6. The logger's own load and background activity (`n_total`)

* **Source.** `notes/PI_PROC_ANALYSIS_ADDENDUM_2026-11-14.md` lines 13-15 (`n_total` and `cores_pct` in every logged sample); `pi/proc_sampler.py:660, 703-704` (`n_total`; the sampler's own `self.cpu_pct`); `notes/PI_TWIN_PHASE2_PLAN_2026-11-17.md` line 56 (the self-overhead was not analysed).
* **Tests (Saturday logger only).** (6a) The sampler's own share: mean `self.cpu_pct` against mean `cpu_pct` in each CPU band F1. (6b) `n_total` (range over the session) and the idle-regime pairs grouped by `n_total` at k: signed bias of v0 and v1 per group with at least 100 pairs.
* **Rule.** (6a) INCONSISTENT WITH the logger's own load being a material part of the load under load iff its share of `cpu_pct` is `< 5 %` in the bands above 5 %; CONSISTENT WITH iff it is `>= 20 %` in any band with at least 100 pairs; otherwise NOT DECIDABLE. (6b) CONSISTENT WITH iff two groups with at least 100 pairs differ in bias by `>= 1 s`; INCONSISTENT WITH iff all such groups differ by `< 0.1 s`; otherwise NOT DECIDABLE.
* **Limit.** One session of one logger; run 1 and Monday have no per-process data; `n_total` counts processes, not their load, and is a post-hoc look.
* **Status.** TESTABLE NOW for the logger on Saturday; the sender's own load on run 1 and Monday is NOT TESTABLE (not measured).

### E7. Memory

* **Source.** `notes/PI_MODEL_V1_CANDIDATE_2026-11-14.json` line 20218 (`memory_rule`: passed false; statement "memory effect not identified"); `notes/PI_MODEL_V1_DESIGN_2026-11-14.md` lines 87-100 (the six checks M1-M6); `notes/PI_TEMP_PREDICTION_RESEARCH_2026-11-14.md` lines 119 (no memory phase starts from a cool state), 126 and 136; the Saturday report lines 25, 27, 29 and 32 (A3, the memory holder, at 38.9 % memory and 1.45 to 1.68 % CPU, followed by a rise of 0.24 C and 0.78 C relative to the pre-window in these trials on this board; the two controls followed by -0.16 C and -0.27 C).
* **Tests.** (7a) Saturday A3 run windows (T03, T07) against the control windows (T05, T10): the mean signed one-step error of v0 and v1 and the mean actual change inside `[run_start, run_end]`. (7b) Run 1 memory holds (100, 200, 300 MiB, two repeats, CPU about 0.15 %): the actual temperature change inside each hold and the models' prediction from the start reading with the realised CPU.
* **Rule.** CONSISTENT WITH a memory effect iff in both A3 windows the mean error of the model is `<= -0.5 s` more than the mean of the two controls' errors AND in at least 5 of the 6 run-1 holds the actual change exceeds the prediction by `>= 0.5 s`; INCONSISTENT WITH iff the A3 windows differ from the controls by `< 0.1 s` in both. Otherwise NOT DECIDABLE.
* **Limit.** Two A3 trials and two controls; A3 also adds about 0.9 CPU points (profile `cpu_pp` 0.8935); run 1's memory holds begin warm and are dominated by cooling. **I expect NOT DECIDABLE.**
* **Status.** NEEDS NEW DATA (section 4); the tests show why it cannot be decided now.

### E8. The constant-load assumption at longer horizons

* **Source.** `notes/PI_TWIN_QUERY_BENCHMARK_DESIGN_2026-11-17.md` line 166 (a profile is a mean from 60 s on; a real application changes its load); `notes/PI_MODEL_V1_DESIGN_2026-11-14.md` section 2 (held load); note A section 5 (longer horizons that cross load changes by construction).
* **Tests.** From the horizon tables of note A (h = 20 and 100 readings), split the eligible pairs of each session into "no declared load change in (t_k, t_(k+h)]" and "at least one", using the change instants of note A section 3; for each causal model and group: MAE and bias, and the causal minus oracle MAE difference.
* **Rule.** CONSISTENT WITH iff in at least two sessions with at least 100 pairs in each group the causal MAE of the "with change" group exceeds that of the "no change" group by `>= 1 s` AND the oracle removes at least half of that excess. INCONSISTENT WITH iff the excess is `< 0.5 s` in every session where both groups reach 100 pairs. Otherwise NOT DECIDABLE.
* **Limit.** At h = 100 (about 300 s) a "no change" group exists only where phases are at least 300 s long (Monday, Saturday); run 1 has 90 s holds, so its groups are empty at that horizon (NOT EVALUABLE there).
* **Status.** TESTABLE NOW.

### E9. A non-linear steady state `T_ss(cpu)`

* **Source.** `notes/PI_TEMP_PREDICTION_RESEARCH_2026-11-14.md` line 127 (reasons for a bend: the soft limit, heat generation rising faster than linearly with temperature on other chips; "not shown to apply to this board") and line 139 (whether heat generation is linear in CPU % on this SoC is unanswered); `notes/PI_MODEL_V0_FREEZE_2026-11-08.md` line 53 (T_ss at 100 % is 68.88 C, below the 70.908 C that run 1 reached); `notes/PI_MODEL_V1_DESIGN_2026-11-14.md` lines 34 and 41 (C3 has a knot but one time constant, and cannot represent the dependence of the maximum on hold length); `notes/PI_MODEL_V1_CANDIDATE_2026-11-14.json`: C3 `fits.C3` (SSE 45995 against 46393 for C1, `cv.C3` free-run RMSE 2.683 against 2.400 C) and `fits.C1.identifiability` (plateau at 100 % CPU 74.77, 74.14, 73.42 C for the three best taus).
* **Tests.** (9a) Late level against CPU: for the Monday holds above and the Saturday run windows, the mean temperature of the last 60 s of the hold minus the start reading, against the mean CPU of the hold, and the secant slope (C per CPU point) between consecutive level groups: L1 = the three single-program holds (A1, A2, A4 alone, about 25 to 27 %), L2 = `A1_A2` and `A1_A2_A3` (about 53 %), L3 = `A1_A2_A3_A4` (about 78 %), L4 = `full_load` (about 100 %), each level the mean of its holds; the Saturday 25 % windows are compared with L1. (9b) The two C3 numbers above, quoted.
* **Rule.** (9a) CONSISTENT WITH a convex `T_ss(cpu)` iff the secant slope increases at each of the three consecutive level steps AND the Saturday 25 % windows lie within 1 s of the Monday 25 % holds. INCONSISTENT WITH iff the three secant slopes are within 0.1 s per 25 CPU points of each other. Otherwise NOT DECIDABLE. (9b) C3 does not beat C1 by more than 0.54 C in the file; it is recorded and does not decide.
* **Limit.** The late levels are not steady states (the slow rise has not ended, E2); hold lengths differ (300 and 360 s) and so do start states; one hold per level on Monday. **I expect NOT DECIDABLE.**
* **Status.** NEEDS NEW DATA (long holds at fixed levels from a settled start, clock logged; section 4).

### E10. The idle level moves between sessions

* **Source.** `notes/PI_TEMP_PREDICTION_RESEARCH_2026-11-14.md` line 117 and line 138 (idle level differs between sessions; what caused the 4.0 to 6.5 C shift between 2026-10-13 and 2026-10-27 is unknown); `notes/PI_MODEL_V1_DESIGN_2026-11-14.md` line 105 (two sessions' idle levels, 48.46 and 49.24 C, differ by 0.78 C); `notes/PI_TEMPERATURE_FACTORS_RESEARCH_2026-11-10.md` line 28 (ambient not measured).
* **Tests.** (10a) The idle level L of each session, the range of the three (in steps), and the pre-window means of the Saturday trials and controls (each trial's `[run_start - 60 s, run_start)`) with their range. (10b) The idle-regime signed bias of each model per session (as in E1) against L.
* **Rule.** CONSISTENT WITH a baseline shift between sessions iff the range of the three L is `>= 1 step` AND at least twice the range of the Saturday trial pre-window means. INCONSISTENT WITH iff the range of the three L is `< 0.5 step`. Otherwise NOT DECIDABLE. Attribution to ambient is NOT TESTABLE.
* **Limit.** Three sessions; at P0 the three L are 48.440, 49.180 and 47.323 C (range 1.857 C, 3.45 steps) and the Saturday opening differs from the two control pre-windows (48.204 and 48.366 C) by about one C, so this test may well be NOT DECIDABLE; ambient, case position and the board's state at the start were never recorded.
* **Status.** The shift is TESTABLE NOW; its cause NEEDS NEW DATA (an ambient reading beside the board).

### E11. The fit objective was long-horizon, the comparison here is one step

* **Source.** `notes/PI_FORMULA_RULES_2026-11-07.md` lines 34-36 (horizons 15, 30, 60, 120, 240, 300 s; the model uses the actual elapsed time) and 104 (pooled least squares weights long horizons more); `notes/PI_MODEL_V1_DESIGN_2026-11-14.md` line 43 and lines 72-76 (the primary metric is free-run because v0's one-step RMSE does not beat hold-last); `notes/PI_TEMP_PREDICTION_RESEARCH_2026-11-14.md` line 118.
* **Test.** From the evaluation of note A: for each causal model and session, the skill `MAE_hold_last - MAE_model` (raw, all eligible pairs) at h = 1, 5, 20 and 100 readings.
* **Rule.** CONSISTENT WITH iff in at least two sessions the skill is `< 0.1 s` at h = 1 and `>= 0.1 s` at h = 100 and non-decreasing across the four horizons; INCONSISTENT WITH iff the skill at h = 1 is `>= 0.1 s` or the skill at h = 100 is `< 0.1 s` in all three sessions; otherwise NOT DECIDABLE.
* **Limit.** The horizon cells differ in pair count and cross load changes (E8); this tests the pattern, not the fitting procedure.
* **Status.** TESTABLE NOW.

## 3. Summary of what can be settled

| id | TESTABLE NOW | NEEDS NEW DATA | NOT TESTABLE |
|---|---|---|---|
| E1 | the offset and that it reaches the error | what sets `a` (E2, E9, E10) | |
| E2 | the shape of the late rise in 13 holds | its separation from E9 and E4 | |
| E3 | that the CPU-only models cannot tell xz from the hash loop; per-core split | the cause beyond core distribution | |
| E4 | the confounding of clock and CPU band | the effect of the clock and of the soft limit | |
| E5 | resolution limit; alignment (causal against oracle); logger-side definition effect | the sysfs against `vcgencmd` path; equality of the two CPU numbers | share of model error due to quantisation |
| E6 | the logger's own load and `n_total` (Saturday) | | the sender's own load on run 1 and Monday |
| E7 | why it is not decidable | memory effect | |
| E8 | with and without a declared change inside the horizon | | |
| E9 | why it is not decidable | the shape of `T_ss(cpu)` | |
| E10 | the shift between sessions | its cause (ambient) | attribution to ambient on the existing data |
| E11 | the skill against horizon pattern | | |

## 4. What new Pi data would separate them (text only; nothing is generated for the Pi, nothing is run)

* **E10, E1.** A room-temperature reading beside the board (not verified that a sensor is available), idle logs from a settled cool start on several days.
* **E2, E9, E4.** Holds at fixed CPU levels (for example 25, 50, 75, 100 %) lasting at least 20 minutes each from a settled start, repeated, with the clock (`vcgencmd measure_clock arm`) and `get_throttled` read during every hold. The logger's `--hw` mode reads every 15 s (`hw_every_s` in the Saturday start record); a shorter interval is not verified to be supported.
* **E3.** Programs with equal CPU and different instruction mix, pinned to chosen cores, with per-core data (the Saturday logger has them). Hardware event counters: **not verified that this board's kernel supports them.**
* **E5.** `vcgencmd measure_temp` logged next to the sysfs reading; a recording with the receiver and the logger running at once, to compare the two CPU numbers.
* **E6.** The sender's own load, from the per-process lists of a logger run that includes the sender.
* **E7.** Memory holds (several sizes, and one bandwidth-heavy variant) from a settled cool start with CPU held near idle, repeated.
* **A blind run.** A pre-registered schedule, the models and the criteria of note A frozen and hashed before it, and the live comparer of note A section 9 following the receiver log.

## 5. Candidate improvements (a list only; none is fitted or implemented here)

Each needs its own pre-registration and new data, and would be labelled "fitted after seeing the benchmark and these diagnoses". All are NOT fitted here.

1. A baseline term anchored to a measured idle level, or to the first minutes of the session (E1, E10).
2. A second, slower time constant with bounds set from long-hold data (E2; C4 was ineligible at the grid edge).
3. A non-linear `T_ss(cpu)` from steady-state levels (E9).
4. A clock or soft-limit state in the model (E4).
5. A workload-class term, for example a per-core or per-program gain (E3).
6. A rounding-aware prediction: a dead band that returns hold-last when the predicted change is under half a step (E5; arithmetic of note A section 7 shows rounded C1 already equals hold-last at idle).
7. A load input that looks ahead (a declared application list, `notes/PI_TWIN_PHASE2_PLAN_2026-11-17.md` section 2.6) instead of the lagging cpu_k (E5, E8).
8. A fit objective that includes the one-step pairs, or a separate predictor per horizon (E11).
9. A memory term, only after new data (E7).

## 6. What P4 does

After "GO 4": a new script `scripts/diagnose_pi_errors.py` with `tests/test_diagnose_pi_errors.py` (tests first, synthetic data only, mutation-checked), which pins this note and the P3 result JSON, imports the P2 tool read-only, reads the recorded sessions read-only, runs exactly the tests of section 2 once, and writes `notes/PI_ERROR_DIAGNOSIS_RESULTS_2026-11-20.md` and `.json` with, for every explanation, its test, the numbers, and the class. No threshold, rule or horizon changes after a result is seen; a re-run is allowed only after a bug shown by a new failing test, with the reason and the diff declared. Changes to this note made by the user at "GO 2" are made before any code and are not amendments.

## 7. What this plan cannot do

It cannot say what is **causing** an error: the sessions have no controlled contrast beyond the program pairs of E3 and the controls of Saturday. It runs on one board, one room, three sessions, none blind, with a Saturday set of 10 trials (two per program, two controls). It does not change a model and does not say what another board does. No power is measured.

**Amendments: none.**
