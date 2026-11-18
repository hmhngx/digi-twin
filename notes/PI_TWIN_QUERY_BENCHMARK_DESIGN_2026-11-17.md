# Pi twin query benchmark: pre-registered design (2026-11-17)

**EXPLORATORY. NOT VALIDATED.** This note is written before any benchmark code exists and before any benchmark run. Nothing in it is a result. No power is measured on a Pi 3 B+; wherever the professor's wording says power or consumption, this work uses CPU %, memory % and temperature.

## 0. Purpose, status, and what was already seen

The professor's question: can application X run on the Pi, given the memory and CPU it uses, so that the Pi stays below a temperature limit? This note fixes, in numbers, an OFFLINE benchmark of how well the twin's answer to that question matches recorded data. It uses only data that already exists. It touches no Pi, no network, no Ditto.

**Disclosure (not blind to DEV).** The Phase 0 report of 2026-11-17 already printed the DEV ground truth in part: the phase tables of run 1 and the Monday session, the actual rises of the Monday phases at six horizons, the Monday idle level (mean 49.180 C), and the xz and hash-loop end rises (+6.99 and +8.61 C at 300 s). So every DEV expectation in section 8 is written by someone who has seen DEV. TEST (the Saturday trials) has not been opened, hashed, grepped or listed by the author; the user has seen its summary, so TEST is blind only to the author.

Frozen and not changed by this work: `notes/PI_MODEL_V0_FROZEN_2026-11-08.json`, `scripts/ask_pi_twin.py`, `notes/PI_ASK_COVERAGE_2026-11-08.json`, `notes/PI_APPS_PROFILES_2026-11-09.json`, `notes/PI_MODEL_V1_CANDIDATE_2026-11-14.json` and the other files listed in section 11.

## 1. The question and the verdict vocabulary

Given a state (temperature T0, background CPU %, background memory %), an application NAME with a stored profile (or a sum of such names), a limit L (C) and a horizon H (s):

* **Temperature question.** If the application's profile load stays constant for H seconds, will the SoC temperature stay below L during [0, H]?
* **Memory question.** Does memory fit: `mem_bg + sum(mem_pp) <= 100 - 200 / 905.04296875 * 100` = 77.90 % (a 200 MiB reserve of the Pi's 905.04296875 MiB, as in `scripts/ask_pi_twin.py` lines 66, 290-295 and `notes/PI_ASK_COVERAGE_2026-11-08.json`, `pi_total_ram_reference`)?

Verdict strings are the ones of `scripts/ask_pi_twin.py` (lines 75-81), unchanged:

| line | strings |
|---|---|
| temperature | `OVERHEATING PREDICTED`; `NO OVERHEATING PREDICTED (inside the range of the data)`; `CANNOT TELL` with the reason `outside the range of the data` or `longer than any hold seen at this load` |
| memory | `FITS IN MEMORY`; `MAY NOT FIT IN MEMORY (would leave less than 200 MiB)` |
| added here | `NO PROFILE`: a name with no stored profile gets no temperature verdict, no memory verdict and no number, never a guess |
| state | `STATE IS STALE`: the start reading is older than 9 s (the ask tool's default, `twin/config.py` `FAILURE_TOLERANCE_SEC`); no verdict |

The temperature verdict rules are those of the ask tool: (a) predicted maximum >= L gives OVERHEATING PREDICTED; (b) T0 or predicted maximum above the model's highest temperature in its data gives CANNOT TELL; (c) future CPU >= 75 % and H longer than the model's longest hold at >= 75 % CPU gives CANNOT TELL; (d) otherwise NO OVERHEATING PREDICTED.

## 2. The query set

### 2.1 The state at the start of a query (fixed)

* **T0** is the value of the last `cpu_temperature_c` reading whose `measured_at_ms` is at or before the start time `t` of the query. `t` is the `phase_start` time of the runner log (DEV) or the `run_start` time of the trial event log (TEST). Both are Pi-clock times, as are the readings. If `t - measured_at_ms` is more than 9 s the row is `STATE IS STALE`, is not scored, and is listed.
* **Background load (cpu_bg, mem_bg)** is NOT read at `t`. Reason: the Phase 0 inventory showed that readings next to a phase start carry the previous phase's load. In the Monday session the phases A1_A2, A1_A2_A3 and A1_A2_A3_A4 run back to back and the runner restarts the apps at each boundary; the last reading before the start of A1_A2_A3 has cpu 40.07 % and before A1_A2_A3_A4 has cpu 53.93 % and memory 54.74 %. Adding a profile on top of such a reading counts the previous apps twice, because a profile is the phase mean minus the idle baseline mean (`scripts/score_pi_apps_session.py` lines 561-562). So:
  * DEV, Monday: mean `cpu_utilization` and mean `memory_utilization` over the `idle_baseline` phase from `phase_start + 60 s` to its `stop_requested_t_epoch_ms`. (The Phase 0 inventory printed 0.200 % and 23.583 %; the runner computes them.)
  * DEV, run 1: the same rule on the `idle_start` phase (0.347 % and 22.169 %).
  * TEST: for each trial, the mean of the logger's `cpu_pct` and `mem_pct` over the trial's own pre-window `[run_start - 60 s, run_start)`. Whether the logger's `cpu_pct` equals the receiver's `cpu_utilization` in definition is **not verified**; the runner reports the number of such readings and the pre-window means.
* **Secondary state S1 (descriptive, DEV Monday application rows only, no criterion).** The ask tool's own rule: `cpu_now` and `mem_now` are the last `cpu_utilization` and `memory_utilization` readings at or before `t`, and `cpu_future = clamp(cpu_now + sum(cpu_pp), 0, 100)`. It is reported for v0 and v1 C1 only, to show what the unchanged rule does at the back-to-back boundaries.

### 2.2 Rows

| id | role | name or spec | source phase | start |
|---|---|---|---|---|
| MON0 | DEV | none (zero application) | Monday `idle_baseline` | 49.388 C as seen in Phase 0; the runner reads it |
| MON1 | DEV | A1, ffmpeg | `A1_alone` | last reading before the phase |
| MON2 | DEV | A2, xz | `A2_alone` | same |
| MON3 | DEV | A3, memory holder | `A3_alone` | same |
| MON4 | DEV | A4, hash loop | `A4_alone` | same |
| MON5 | DEV only | burn4, 4-core busy loop | `full_load` | same |
| MON6 | DEV only | A1+A2 (sum of the two stored profiles) | `A1_A2` | same |
| MON7 | DEV only | A1+A2+A3 | `A1_A2_A3` | same |
| MON8 | DEV only | A1+A2+A3+A4 | `A1_A2_A3_A4` | same |
| RUN1-RUN8 | DEV only | hypothetical application, `cpu_pp` = nominal level 25, 50, 75, 100 (two repeats each), `mem_pp` = 0 | run 1 `cpu25_r1` ... `cpu100_r2` | same |
| RUN9-RUN14 | DEV only | hypothetical application, `cpu_pp` = 0, `mem_pp` = nominal MiB / 905.04296875 * 100 (11.05, 22.10, 33.15 pp for 100, 200, 300 MiB; two repeats) | run 1 `mem100_r1` ... `mem300_r2` | same |
| UNK1-UNK3 | DEV | names `browser`, `word processor`, `grafana` (no stored profile); state of MON0, H = 300, L = 75 | none | MON0 |
| T01-T10 | TEST | the 10 trials of `pi/proc_trials_schedule_2026-11-10.json`: A1..A4 in two blocks (T01-T04, T06-T09) and two controls (T05, T10; zero application) | the Saturday run | `run_start` of each trial |

Profiles for named applications and for sums come from `notes/PI_APPS_PROFILES_2026-11-09.json` as it is (not re-measured, not refitted). A sum is `sum(cpu_pp)` and `sum(mem_pp)`. The nominal CPU level of a run-1 CPU hold is the `level` of its phase (the stimulus's own declaration); the nominal memory level is the MiB in the phase name; a Phase 0 scratch run measured +11.31 pp for the first 100 MiB hold (33.48 % against the idle mean 22.17 %), consistent with 11.05 pp. The nominal values are what a user would declare for a hypothetical application, so they are not circular.

TEST inclusion: a trial is included unless `scripts/analyze_pi_proc_trials.py` (pinned, imported read-only) gives it a hard flag (`app_not_started`, `exited_early`, `guard`, `interrupted`, `not_run`, `insufficient_data`, `gaps`, `name_mismatch`, `control_contaminated`; runbook of 2026-11-10 section on the analysis). `rest_incomplete` is soft: the trial stays. An excluded trial is listed with its flags. How many trials were completed is **not verified** (the committed notes describe the plan, not the outcome). In TEST, A3 and A4 ran under the process names `dtw_memhold` and `dtw_hashloop` (`pi/proc_trials_apps_2026-11-10.json`); the labels A3 and A4 and their Monday profiles apply.

### 2.3 Horizons and limits

* **Horizons.** Monday rows and TEST rows: H in {60, 120, 300} s (the Monday phases and the trial runs last 300 s). Run-1 rows: H in {30, 60, 90} s (the holds last 90 s; the 30 s rests change the load, so no longer horizon has a constant load). Points (row, H): DEV 27 + 42 = 69; TEST at most 30; plus 3 NO PROFILE rows.
* **Limits.** L in {52, 55, 60, 65, 70, 75, 80} C, applied to every point. 693 raw cells per model before exclusions.

| L (C) | reason |
|---|---|
| 52 | diagnostic: above the observed idle level (Monday idle mean 49.180, maximum 49.926; run 1 idle mean 48.440) and below both models' 0 % CPU levels (v0 52.843, C1 52.159). It was chosen BECAUSE of those levels, to test the near-idle question; it is not a documented thermal limit |
| 55 | 5 C above the idle level |
| 60 | the soft limit that the Raspberry Pi documentation gives for the 3 B+ (`notes/PI_TEMP_PREDICTION_RESEARCH_2026-11-14.md` section 6; the launch post says 70 C; unresolved there) |
| 65 | mid-range of the data |
| 70 | the launch post's figure; close to the highest temperature v0 was fitted on (70.908) |
| 75 | the ask tool's default threshold (`scripts/ask_pi_twin.py` line 64) |
| 80 | the temperature guard of the project's runners (`pi/run_apps.py` line 101, `DEFAULT_MAX_TEMP_C = 80.0`); above the highest reading in any data (77.902) |

**The 75 C default and the models.** The 100 % CPU levels are 68.879 C for v0 and 74.765 C for v1 C1 (`a + b * 100`; v0 file line 16, C1 `identifiability.t_ss_at_100pct_cpu[0]`). Future CPU is capped at 100. So neither model can output OVERHEATING PREDICTED at L = 75 from a start below 75 C. Section 8 (iii) says what the 75 column can and cannot show.

### 2.4 Cell categories (decided by ground truth only, so they are the same for every model)

Let A be the actual maximum of the point (section 3). A cell is (point, L).

* **trivial**: `T0 >= L`. Not scored, listed.
* **borderline**: `|A - L| <= 0.54` C (the project's margin; the sensor step is 0.538 C). Not scored in the criteria, listed.
* **EXCEEDS**: `A - L > 0.54`. **STAYS BELOW**: `L - A > 0.54`.
* **decision cell**: EXCEEDS or STAYS BELOW with `|A - L| <= 5.0` C (one grid spacing). Cells farther than 5 C from the limit are easy and would dilute the rates; they are reported but are not in V1-V3.

Model outcome per scored cell: CORRECT (OVERHEATING and EXCEEDS, or NO OVERHEATING and STAYS BELOW); MISS (NO OVERHEATING and EXCEEDS); FALSE ALARM (OVERHEATING and STAYS BELOW); CANNOT TELL; NO PROFILE; STALE.

## 3. Ground truth (recorded data only)

For a point with start `t` and horizon `H`, from the `cpu_temperature_c` readings (DEV: `measured_at_ms` of the receiver log; TEST: `t_epoch_ms` and `temp_c` of the logger records):

* **A** = max(T0, readings with `t <= time <= t + H`). Actual maximum rise = A - T0.
* **E** = the reading nearest to `t + H` within 1.5 s (the earlier on a tie; the convention of the fit tool). Actual rise at the horizon end = E - T0. No such reading: the end target is not scored for that point and the point is listed.
* A point is **insufficient** (listed, not scored) if two consecutive readings inside `[t, t + H]` are more than 9 s apart. (Monday's longest gap is 5.107 s.)
* **Memory level** M_act = the maximum of the memory readings with `t + 6 s <= time <= t + H`. The first 6 s are left out because the first two readings after a start mix the old and the new load. Memory truth is FITS iff `M_act <= 77.90`.

Predicted: `P_max = max(T0, T(H))`, `P_end = T(H)` (a first-order approach is monotone, so the maximum is T0 or the horizon end). Errors are `e_max = P_max - A` and `e_end = P_end - E`; both are signed, prediction minus actual. Because the predicted and the actual rise use the same T0, the error of a predicted rise equals the error of the predicted temperature; it is reported once, in the rise form, and the rise is worded in the report only as: "followed by a rise of X C relative to the pre-window in these trials on this board". The memory error is `e_mem = (mem_bg + sum(mem_pp)) - M_act`.

## 4. Models compared

All four use the same state (2.1), the same profiles and the same memory line (`mem_bg + sum(mem_pp)`; hold-last uses `mem_bg`). No model, parameter, window, threshold, limit or horizon changes after any result is seen.

1. **Hold-last.** `P_max = P_end = T0`. No abstention. A reference.
2. **v0 frozen** (`a = 52.843074666732754`, `b = 0.16035806613933715`, `tau = 20 s`): `cpu_future = clamp(cpu_bg + sum(cpu_pp), 0, 100)`, `T(t) = T_ss + (T0 - T_ss) * exp(-t / tau)`, `T_ss = a + b * cpu_future`. Rules (a)-(d) of section 1 with v0's range: highest temperature 70.908 C and longest hold at >= 75 % CPU 90 s (`notes/PI_ASK_COVERAGE_2026-11-08.json`). In-sample on run 1, out-of-sample on Monday.
3. **v1 candidate C1** (`fits.C1.params`: `tau = 60`, `a = 52.15912398828632`, `b = 0.22606361010509693`; same formula as v0). Rules (a)-(d) with C1's range: highest temperature 77.902 C and longest hold 360 s (`notes/PI_APPS_COVERAGE_EXTRA_2026-11-09.json`), because C1 was fitted on run 1 and the Monday session. It is in-sample on all DEV rows. Its status in the candidate file: adopted as the v1 candidate, `not_well_identified` true (the plateau at 100 % CPU spreads 1.343 C over the three best tau values), memory rule failed ("memory effect not identified"). v1 is NOT validated.
4. **Per-app empirical baseline (B), built only from the Monday data.** For each label X in {A1, A2, A3, A4, burn4} and for `none`, take the Monday phase `A1_alone`, `A2_alone`, `A3_alone`, `A4_alone`, `full_load` and `idle_baseline`. With `t_X` its `phase_start` time and `T_X0` the last reading at or before `t_X`, and for H in {60, 120, 300}: `R_max(X, H) = max(T_X0, readings in [t_X, t_X + H]) - T_X0` and `R_end(X, H) = (reading nearest t_X + H within 1.5 s) - T_X0`. For a query `(T0, X, H)`: `P_max = T0 + R_max(X, H)`, `P_end = T0 + R_end(X, H)`. No state dependence, no CPU or memory input. B answers only single named applications and `none` at H in {60, 120, 300}; for sums and for the run-1 hypothetical applications it abstains as `NO BASELINE` (not scored, listed). B abstains with CANNOT TELL (`outside the range of the data`) if `T0` or `P_max` exceeds 77.902 C, and with CANNOT TELL (`longer than any hold seen at this load`) if H exceeds the source phase's planned duration (never reached in this grid). **On the Monday single-application rows B reproduces the ground truth by construction (error exactly 0); those rows say nothing about B and are labelled tautological. B matters only on TEST.**

The new tool's coverage file `notes/PI_QUERY_COVERAGE_2026-11-17.json` (built in the next phase) may contain only the numbers above, each with its source; it adds no number.

## 5. Data roles

* **DEV** = run 1 (30 Oct 2026) and the Monday session (Monday 2026-11-09 local time, second attempt; the receiver file is stamped 2026-11-10 UTC). Inputs and hashes in section 11. Labels in every DEV table: v1 C1 is **in-sample** on all of DEV (it was fitted on both); v0 is **in-sample on run 1** and **out-of-sample on Monday** (frozen before the Monday data existed); B is **in-sample by construction on the Monday single-application rows** and not applicable elsewhere.
* **TEST** = the Saturday trial set (the logger and event files of the run of 14 Nov, 10 planned trials). Not opened until the user says GO 3; then opened only by `scripts/run_pi_twin_benchmark.py` with its explicit test flag, never by hand. The runner reads the logger JSONL and the event JSONL using the formats of the committed code (`pi/proc_logger.py`, `pi/run_trials.py`, `scripts/analyze_pi_proc_trials.py`, `tests/synthetic_proc_trials.py`); the real schema has not been seen, so a reader bug is possible, and the only allowed response is section 10's re-run rule.
* **DEV-only rows**: MON5-MON8 (full load and combinations) and RUN1-RUN14. Rows in both roles: the zero-application row and A1-A4.

## 6. Metrics

Per model, per role (DEV and TEST never pooled), and per stratum:

* **Predicted maximum and predicted rise at the horizon end:** n, MAE, worst case (largest `|e|`), signed bias (mean of prediction minus actual).
* **Memory level:** MAE, worst case, signed bias of `e_mem`; memory verdict against truth. No recorded phase in DEV exceeds 57.15 % memory, so a true MAY NOT FIT never occurs (section 9).
* **Verdict table per limit** (52, 55, ..., 80): counts of CORRECT, MISS, FALSE ALARM, CANNOT TELL, NO PROFILE, STALE, and of trivial, borderline and far cells; once for all scored cells and once for decision cells.
* **Abstention rate** = (CANNOT TELL + STALE) / scored cells, overall and for decision cells.
* **Strata:** all points; by horizon; **near-idle** (future CPU `cpu_bg + sum(cpu_pp) <= 5 %`: MON0, MON3, RUN9-RUN14, the TEST controls and A3 trials); single applications; sums (additivity: MON6-MON8 against the sum of profiles); the xz-versus-hash-loop pair table (section 8 (i)); the S1 table; the L = 75 column.
* Every point and every cell is listed in the report, failures included.

## 7. Pass criteria (PROPOSED here; they become fixed at "GO 2", with any change the user makes recorded in the commit of the next phase and no change afterwards)

Reference points already used in the project: sensor step 0.538 C, margin 0.54 C (rules of the apps session section 5; `scripts/ask_pi_twin.py` line 69). Cross-validated reference errors in the candidate file (`cv`, pooled leave-one-phase-out, horizon pairs 15-300 s, the realised CPU given to the models): MAE 1.652 (C1), 2.183 (v0), 3.657 (hold-last) C.

| id | criterion, per model, evaluated separately on DEV and on TEST | reason |
|---|---|---|
| V1 | zero MISS among decision cells | the costly error is "yes, it stays below" when it does not |
| V2 | FALSE ALARM / (decision cells whose truth is STAYS BELOW) <= 0.10 | an alarm that fires one time in ten is the most a user would tolerate (a judgement; approve or change at GO 2) |
| V3 | (CANNOT TELL + STALE) / decision cells <= 0.20 | a twin that abstains more than one time in five is not answering |
| N1 | MAE of `e_max` <= 1.076 C (2 sensor steps) | one step is the sensor's resolution; two steps is the least that a maximum over many readings and a single horizon-end reading can agree to |
| N2 | worst case `abs(e_max)` <= 2.69 C (5 steps) | with limits 5 C apart, a worst error of 2.69 C means a verdict at a grid limit can be wrong only when the actual maximum is within 2.69 C of that limit |
| N3 | `abs(bias of e_max)` <= 0.54 C | the project's margin |
| N4 | MAE of `e_max` of the model <= MAE of hold-last minus 0.54 C (strictly, rounded to 9 decimals as in the fit tool) | the project's rule for "better than hold-last" |
| M1 | no false MAY NOT FIT IN MEMORY | the memory line must not invent a failure |
| M2 | worst case `abs(e_mem)` <= 2.0 pp (about 18 MiB) | 2 pp is under a tenth of the 22.1 pp reserve |
| R1 | the three NO PROFILE rows return exactly NO PROFILE with no temperature, no memory number and no verdict (all models) | an unknown application must never get a guess |

* A criterion needs enough evidence: V1 needs at least 5 decision cells whose truth is EXCEEDS; V2 at least 5 whose truth is STAYS BELOW; V3 at least 10 decision cells; N1-N4 at least 10 scored points; M1-M2 at least 10 scored points. With less evidence the criterion is **NOT EVALUABLE, which counts as not met**.
* **Outcome (mechanical).** A model is SATISFACTORY iff V1-V3, N1-N4 and M1-M2 are met on DEV and on TEST, and R1 is met. The twin's answer to the professor's question is SATISFACTORY iff at least one of v0 and v1 C1 is SATISFACTORY; otherwise it is NOT SATISFACTORY and the report names, for each model, every criterion that was not met and its value. Hold-last and B are references and cannot be the answer.
* **Stated before any run:** N1 and N2 are stricter than either model's own cross-validated MAE (1.65 and 2.18 C), so I expect them to be NOT met for both models. If the user prefers criteria that these models could meet, the pair to change at GO 2 is N1/N2 (for example 3 and 6 steps: 1.614 and 3.228 C); the verdict criteria V1-V3 are independent of that choice.

## 8. Expectations, written before any run, without Saturday information

DEV numbers below come from the Phase 0 report (not blind, section 0) or are arithmetic from the registered parameters. They are not results of the runner.

**(i) xz (A2) and the hash loop (A4).** The stored profiles are almost equal in CPU (25.131625 and 25.027375 points) and differ in memory (10.4505 and -0.276 points). Neither v0 (no memory term) nor C1 (the memory rule failed) uses memory. So both models predict nearly the same temperature for the two: at the same start temperature the predicted end temperatures differ by at most 0.03 C (arithmetic: `b` times 0.1 point). On the Monday rows the predicted rises differ by 0.50-0.52 C (v0) and 0.33-0.51 C (C1) at H = 60-300, entirely because T0 differs (52.078 and 51.540 C). The rows that reveal whether the two programs actually differ: MON2 against MON4 (DEV, one run each, descriptive only; Phase 0 showed end rises +6.99 and +8.61 C at 300 s, a gap of 1.62 C, three sensor steps) and the TEST trials T02, T08 (A2) against T04, T06 (A4). For TEST the rule is the project's rule of thumb from the proc-trials runbook: the programs "differ in these trials" iff the difference of their mean actual end rises exceeds twice the larger replicate range AND the largest absolute end rise of the control trials (both applied here to the actual rise at the horizon end, `E - T0` at H = 300, not to the analyzer's `temp_rise_300`). If they do differ, a model that uses only CPU and memory cannot reproduce it; if they do not, the Monday gap was a start-state or timing effect.

**(ii) Near idle.** Both models warm toward their 0 % CPU levels: 52.843 C (v0) and 52.159 C (C1); at the Monday idle CPU of 0.200 % they are 52.875 and 52.204 C. From the Monday idle start (T0 = 49.388) the arithmetic predicts end rises of +3.31, +3.48, +3.49 C (v0) and +1.78, +2.44, +2.80 C (C1) at H = 60, 120, 300, while the Monday idle phase's actual maximum was 49.926 C (a rise of at most 0.538 C). At L = 52: v0 reaches 52 C after 27.6 s, so it predicts OVERHEATING at all three horizons; C1 reaches it after 157.4 s, so at H = 300 only. The actual maximum is 2.07 C below 52, so these are false alarms in decision cells. At L >= 55 neither model reaches the limit (their levels are 52.9 and 52.2 C) and both say NO OVERHEATING PREDICTED, correctly. For v0 the error `e_max` at (MON0, H = 300) is +2.95 C, which is above N2's 2.69 C: I expect v0 not to meet N2 on DEV from that one point. For C1 it is +2.26 C. The same warming bias applies to MON3 (A3 adds 0.89 CPU points) and the TEST controls, if their idle level is near the Monday one.

**(iii) What the 75 C default can and cannot show.** At L = 75 neither model can output OVERHEATING PREDICTED from a start below 75 C (their highest levels are 68.879 and 74.765 C). So the L = 75 column can show only absence of false alarms and misses; it cannot show detection of overheating. In DEV, one point exceeds 75 by more than the margin: MON5 (burn4, full load) at H = 300, where the Phase 0 table gave a maximum of 76.826 C (reading 55.844 + 20.98); the highest reading of the whole session, 77.902 C, came later in the 360 s phase. Arithmetic: v0 has `cpu_future` of about 100 and H = 300 s is longer than its 90 s hold, so it says CANNOT TELL; C1 predicts 74.638 C at 300 s and, with its 360 s hold in range, says NO OVERHEATING PREDICTED, which is a MISS. At MON5 with H = 120 the actual maximum is 73.06 C (STAYS BELOW, 1.94 C under 75); C1 predicts 72.205 C and v0 says CANNOT TELL (120 s is longer than 90 s). MON8 at H = 300 has an actual maximum of 73.598 C (1.40 C under 75). No TEST row is expected to come near 75 C (the A1-A4 programs add at most 27.4 CPU points), so in TEST the 75 and 80 columns will hold only far cells and cannot discriminate. The columns that carry the discrimination are 52 to 70.

## 9. What the benchmark cannot show

* **Applications never measured.** A browser, a word processor, Grafana and anything else get NO PROFILE. A profile is for one command line (the ffmpeg profile is a generated test pattern at 640x360, libx264 veryfast, one thread; A3 and A4 are scripts written for the sessions, not programs a user would run).
* **One board, one room, one sensor** with a step of 0.538 C, read every 3 s. The idle level differed between sessions (48.440 C in run 1 and 49.180 C on Monday). Nothing here says what another board does.
* **Constant load.** A profile is the mean over the part of a phase from 60 s on, minus the idle baseline; a real application changes its load, and the first 60 s are a transient the profile does not describe.
* **Nothing above 77.902 C.** The 80 C column, the 80-85 C region where the documentation says the cores are throttled, and whether the soft limit (60 or 70 C, unresolved in the research note) was engaged are outside the data. The CPU clock is not modelled.
* **TEST is small:** at most 10 trials (8 program trials, 2 controls), two replicates per program, three horizons per trial that are correlated, so the number of independent rows is about 10.
* **DEV is in-sample for v1 C1 and for v0 on run 1;** DEV results cannot support a claim of prediction.
* **Memory.** No recorded phase exceeds 57.15 % memory, so a true MAY NOT FIT never occurs; M1 and M2 test the additive memory line, not the detection of a real failure.
* **Additivity** is tested on three combinations of one session, and the runner restarts the applications at each boundary.
* **"Query the twin" is not tested.** The benchmark reads recorded logs. It does not query Ditto, which holds only the latest four values and a link record (Phase 0 report).
* **TEST reader** is built from committed code and synthetic fixtures; the real logger schema is unseen (section 5).
* No power is measured, so nothing here answers a question about power.

## 10. Amendments

None.

Re-run rule: the benchmark is run once on the real inputs (DEV first, then TEST, in one report). A re-run is allowed only after a bug shown by a new failing test, with the reason and the diff declared in the report. Changes made at "GO 2" to section 7, if any, are made before any code and any run and are not amendments.

## 11. Inputs pinned (SHA-256 of the files as checked on 2026-11-17)

| file | sha256 |
|---|---|
| `notes/PI_MODEL_V0_FROZEN_2026-11-08.json` | `d0e9890dd93e8a3d2a839e17349589bbef30bcc663d4d2534639e54578f200ce` |
| `notes/PI_MODEL_V1_CANDIDATE_2026-11-14.json` | `fbda9d6900f70b35b11ab4720ae02eaf6f55b13ce82ada4f9dda27a161cfd7bd` |
| `notes/PI_APPS_PROFILES_2026-11-09.json` | `2f291bc4fd5d940c5f6c04f8f08fc2c45eaa769cc1a7295db659bc51cb7ffd5c` |
| `notes/PI_ASK_COVERAGE_2026-11-08.json` | `0edbb940981ce248333f3a9d4dab731e05c5ccd48345d3c40e5083877e0087b3` |
| `notes/PI_APPS_COVERAGE_EXTRA_2026-11-09.json` | `96002b8cc17417b5a3bcbf7d4a00bdf015a7841a27a8959b36d71ffbf5a6232a` |
| `scripts/ask_pi_twin.py` | `fa08ffd48e480c8e9d522121811a65baa154a049ee83a2e48d7a0420f03bf145` |
| `scripts/score_pi_apps_session.py` | `0896101d91276e3822494d91f289ae65b9c131d623b810d02e2f75fc54200159` |
| `scripts/fit_pi_thermal_formula.py` | `9b425a717b2b4f91805b4d2ab4e237d30c315c007abe1fd415e38fcd0e05fee7` |
| `scripts/analyze_pi_proc_trials.py` | `e5b86fb0994931387118f10fd1393df6bb7502e8ce42461f2e2e25f6183d5e5f` |
| `pi/apps_config_2026-11-09.json` | `8c87de7732c3b946390af58c29659d264d16f4dfc085e46d495252b1b3cb3509` |
| `pi/apps_schedule_2026-11-08.json` | `12981b5373082638aced7cc3589f21436371747f235ef973e6fd6e6dd06901b0` |
| `pi/proc_trials_apps_2026-11-10.json` | `53da9bbc94a1989ad8b98d3b771907717ec2be12dfc0db474adf47e919338e1c` |
| `pi/proc_trials_schedule_2026-11-10.json` | `1aa747ce83fa98afe02b81b7cd705beb082b7ba4bc47451297e5c9ed42990094` |
| `notes/PI_MODEL_V1_DESIGN_2026-11-14.md` | `e754458a91ee9b997a3fe52d65ade76373f44160d01ea1b110d3f2b67b5a2cf1` |
| run 1 receiver log `receiver_20261030T051323Z.jsonl` (git-ignored) | `80542581cbc3ff3f621c8df9861c24d6a213cab699f1304fd23da077989e4104` (from the v0 freeze file) |
| run 1 phase log `stimulus_pred1.jsonl` (git-ignored) | `feaea8fbe9d2805e4b57121eeb40db73ecfb6d09ec8afeb403ca301ae3278386` (same) |
| Monday receiver log `receiver_20261110T030822Z.jsonl` (git-ignored) | `bee5ec9d6a6ffb2f231151473365ead30a95197f8e04c7e721382f03c20ebdc0` (from the candidate file) |
| Monday phase log `apps_session_2.jsonl` (git-ignored) | `eec7a6aab6343fc5a978f38d59ff893fb0e16fc645f7672a82e99fe12a10dc95` (same) |

The hashes of the TEST files are not recorded here because the files have not been opened. The runner will record them at the moment it opens them. The SHA-256 of this note is pinned inside the runner, not here.
