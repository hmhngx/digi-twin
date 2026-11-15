# Pi temperature model v1: pre-registered design (written BEFORE any fitting)

Written 2026-11-15 (file name carries 2026-11-14, the date the task gave). **STATUS: PRE-REGISTERED, NOT RUN.** No candidate described here has been fitted. Frozen model v0 (`notes/PI_MODEL_V0_FROZEN_2026-11-08.json`, sha256 starts d0e9890d) is not touched. Nothing here says what the Pi will or will not do.

This note fixes the candidates, the data pool, the folds, the fitting method, the metrics, the selection rule and the memory-term rule. After the commit that adds it, no grid, bound, fold, horizon, margin or threshold changes. A change needs a dated AMENDMENT section (section 12) written before the fitting tool is run on real data. The fitting tool runs on the real data once (section 10), as in `notes/PI_FORMULA_RULES_2026-11-07.md`.

Where a number comes from: a repository file and line, a command named beside it, the Phase 0 report of this task (in the notes folder of this session group, outside the repository), or a **[convention]** tag, which means I chose it and give the reason. Conventions are for your approval; the memory-term rule (section 8) is the one you approve explicitly with GO 3.

## 1. Data: the pool, the folds, what is excluded

- **Pool** (inputs pinned by sha256 in `scripts/eval_pi_v0_baseline.py` `REGISTRY`; hashes of the pool's four files: receiver `80542581...e4104` and stimulus `feaea8fb...386` for run 1; receiver `bee5ec9d...dc0` and runner log `eec7a6aa...dc95` for apps session 2):
  - **Run 1** (2026-10-30): `receiver_20261030T051323Z.jsonl` with `stimulus_pred1.jsonl`, 29 phases. This is the data v0 was fitted on.
  - **Apps session 2** (2026-11-09/10): `receiver_20261110T030822Z.jsonl` with `apps_session_2.jsonl`, 15 phases, including `idle_baseline` **[convention]**: the apps scorer excluded origins in `idle_baseline` because that phase was the baseline (`scripts/score_pi_apps_session.py`, whole-session span); no test role is left for this session, so its idle data is used.
  - **Labels:** apps session 2 was v0's test set; any model fitted on it is "fitted after seeing the Monday data" (`notes/PI_MODEL_V0_FREEZE_2026-11-08.md` section 6). Run 1 is in-sample for v0, so v0 is flattered on run 1 and v1 is not.
- **Folds:** one fold per phase, 29 + 15 = **44 folds** (Phase 0 tool, `phases` of the two datasets).
- **Scored readings, free-run protocol** (the Phase 0 definition): in each phase the origin is the first reading with a cpu reading before it; every later reading in the phase is a target; the origin is not scored. Pool: 1857 scored readings (632 in run 1, 1225 in apps session 2); 213 of them have a target above 69.0 C (18 and 195). Per phase 9 to 119 scored readings (Phase 0 JSON; command in section 11).
- **Excluded from fitting and from CV, reported only** (reasons in the Phase 0 report): the 2026-10-12/13 idle logs (idle level 4.0 to 6.5 C colder than later logs), session 1 (one 20 s CPU hold, 6 readings), the 2026-11-02 idle log (purpose not verified, no phase log), the aborted apps attempt (stalled data path, 58 gaps above 3.5 s, `notes/PI_APPS_SESSION_RESULTS_2026-11-09.md` section 2), the four 5-sample logs, `reference_session1.jsonl`.
- **Holdout:** the Thursday files (`smoke_1.jsonl`, `thu_logger.jsonl`, `thu_events.jsonl`, `notes/PI_PROC_TRIALS_REPORT_2026-11-15.{md,json}`) stay unopened until you accept Phase 3. The fitting tool refuses them by name. It is blind only to me: you have seen its summary, and per your brief its programs run at about 25 % CPU (not checked by me), so it cannot test the regime above 69 C.

## 2. Conventions shared by all candidates

- Temperature `T` = `cpu_temperature_c`. Inputs: `cpu` = `cpu_utilization` (%), `mem` = `memory_utilization` (%, `100*(MemTotal - MemAvailable)/MemTotal`, `notes/PI_TELEMETRY_SPEC_2026-10-11.md:161`). Time axis `measured_at_ms`, Pi clock.
- **Held load, as in v0:** the input at time `t` is the latest reading with `measured_at_ms <= t` (`scripts/fit_pi_thermal_formula.py` `LoadSeries`, lines 252-279). The known lag (a cpu reading is a mean over the 3 s before its timestamp, spec line 167) is kept, not corrected, so v1 stays comparable with v0 **[convention]**.
- **Prediction from an origin** at `t0` with measured temperature `T0` to a target at `t1`, `dt = (t1 - t0)/1000` s, actual elapsed time: `W(tau) = 1 - exp(-dt/tau)` and `I_x(tau) = (1/tau) * integral over [0, dt] of exp(-(dt - s)/tau) * x(s) ds`, exact for the held input, segment by segment (`weighted_integral`, lines 282-292). For a constant input `I_x = x * W`.
- **Pairs** (training and horizon scoring): every temperature reading is an origin; horizons 15, 30, 60, 120, 240, 300 s (`HORIZONS_S`, line 53); target = nearest reading within +/-1.5 s (`TARGET_TOLERANCE_MS`, line 54); origin and target inside the same session's scored span (first phase start to the end record); the load must be defined at the origin; pairs never join two sessions.
- Sign: error = prediction minus actual. Margin: `0.54 C` (`MARGIN_C`, line 55; about one sensor step, 0.538 C, Phase 0 command and `notes/PI_APPS_SESSION_SCORE_2026-11-09.stdout.txt:81`).

## 3. Candidates

Parameter counts count the time constants and the discrete choices. All four are linear in their coefficients once the time constants (and the knot) are fixed, so each is fitted exactly by least squares on a grid (section 4). No candidate uses a random number.

**C1, first order, CPU only (v0's form, refitted).** `T_hat = T0*exp(-dt/tau) + a*W + b*I_cpu(tau)`. Parameters a, b, tau (3). `T_ss = a + b*cpu`. Constraint: `b >= 0`.
**C2, C1 plus memory.** `T_hat = ... + c*I_mem(tau)`. Parameters a, b, c, tau (4). `c` is unconstrained so that the sign check of section 8 means something; absolute memory %, not centred (`a` absorbs the level).
**C3, C1 with a piecewise-linear steady state in CPU.** `T_ss = a + b*cpu + b2*max(0, cpu - k)`, i.e. `+ b2*I_ex` with `x(s) = max(0, cpu(s) - k)`. Parameters a, b, b2, tau and a knot `k` from {25, 50, 75} (5). Constraint `b >= 0`; `b2` unconstrained, flagged if `b + b2 < 0`. The knot values are the CPU levels of the run-1 stimulus (`cpu25`, `cpu50`, `cpu75`, `cpu100` in `stimulus_pred1.jsonl`) **[convention]**; `k` is chosen inside each fit by the smallest training SSE.
**C4, two time constants, CPU as input.** `T = a + y1 + y2`, `dy_i/dt = (g_i*cpu - y_i)/tau_i`. Only the sum is observed, so the slow part is rebuilt from the CPU history of the session and the fast part is anchored to the measured `T0`:
`T_hat = T0*exp(-dt/tau1) + a*W(tau1) + g1*I_cpu(tau1) + g2*[ I_cpu(tau2) - F2(t0)*(exp(-dt/tau1) - exp(-dt/tau2)) ]`,
where `F2(t0)` is the unit-gain `tau2`-filter of the held CPU series from the first cpu reading of the session up to `t0` (recursion `F2_next = F2*exp(-D/tau2) + (1 - exp(-D/tau2))*cpu_held` over each reading gap `D`; start value = the first cpu reading). Derivation: `y2(t0) = g2*F2(t0)`, `y1(t0) = T0 - a - y2(t0)`, each `y_i` then moves as a first-order response. With `g2 = 0` it is C1. Parameters a, g1, g2, tau1, tau2 (5). Constraints `g1 >= 0`, `g2 >= 0`; `tau1` from the grid values up to 120 s; `tau2 >= 3*tau1` and `tau2 >= 30 s` **[convention: ratio 3 keeps the two exponentials from collapsing into one; no source gives a ratio]**. The filter history uses the **inputs** of all phases, including the held-out one (inputs are known in the what-if); it never uses a temperature of the held-out phase except `T0` at the origin.

**Changes against the task text, and why.**
1. C4 is a fast state plus a slow filter of the input, not two free hidden states: the Pi gives one temperature, so a second hidden state would have no data to fix its start value (research note section 3; my reasoning).
2. C3's knot is chosen from three values so the fit stays linear; this makes the steady state a function of CPU only. It therefore **cannot** represent the dependence of the maximum on hold length seen in the data (apps holds of 300-360 s end 1.2 to 9.2 C above v0's plateau, run-1 holds of 90 s end between 4.8 C below and 2.6 C above it; Phase 0 command `phase0_extras.py`, fact 3). C3 is kept because the task named it; the selection rule decides.
3. Two reference rows are added to every table: **hold-last** (predict the origin temperature) and **v0 as frozen**, not refitted. C1 is the refit of v0's form, which separates "v0's numbers" from "v0's form".
4. The primary metric is free-run, not one-step (section 6), because Phase 0 showed that v0's one-step RMSE does not beat hold-last (0.724 against 0.648 over these 44 phases, command in section 11).

## 4. Fitting method and objective

- **Objective:** the sum of squared errors of all training pairs, each pair with weight 1 (v0's convention, `fit_model` lines 421-452). Pooled least squares weights long horizons more and treats the noisy, 0.54 C-quantised origin temperature as exact (`notes/PI_FORMULA_RULES_2026-11-07.md` line 104); both are accepted again.
- **Method:** for every grid point (below) solve the normal equations by `ols` of the committed fit tool (partial pivoting; singular if a pivot is not above `1e-10` times the largest entry, `SINGULAR_REL_TOL`, line 57); keep the grid point with the smallest SSE; ties go to the smaller `tau` (smaller `tau1`, then smaller `tau2`). The fit tool's `ols`, `LoadSeries`, `weighted_integral` and `build_pairs` are imported read-only, as the apps scorer does. The target of each regression is `T1 - T0*exp(-dt/tau)` (or `tau1` for C4).
- **Grids:** `tau` in `TAU_GRID_S = (10, 15, 20, 30, 45, 60, 90, 120, 180, 240, 360, 480, 720, 1080, 1620, 2400)` s (line 52): 16 values for C1 and C2, 48 (with the 3 knots) for C3. C4: `tau1` in the 8 grid values from 10 to 120 and `tau2` in the grid with `tau2 >= 3*tau1` and `tau2 >= 30`: **74** pairs (command in section 11). The shortest value is about 3 readings (median spacing 3.0 s, Phase 0); 2400 s is the grid's top (run 1 lasts 2283 s, apps session 2 4770 s).
- **Non-negativity** (C1 `b`; C3 `b`; C4 `g1`, `g2`): fit unconstrained; if a constrained coefficient comes out negative, refit with it fixed at 0 (all subsets tried; 3 coefficients at most). A candidate whose constrained coefficients all end at 0 is degenerate and ineligible.
- **Flags, reported not enforced:** `a` outside the range of training temperatures; `T_ss` at 100 % CPU; the three best `tau` values (for C4 the three best pairs) differing in `T_ss` at 100 % CPU by more than 0.54 C ("not well identified", the existing rule, `identifiability`, lines 525-540); parameter range over the 44 fold fits.
- **Edge rule:** a full-data fit with `tau` (C4: `tau1` or `tau2`) on the first or last grid value is flagged "edge", and the candidate is **ineligible** for selection (its CV row is still reported).
- No iterative optimiser, no random start, no seed: the result is a function of the data and this note.

## 5. Cross-validation

- **Primary: leave-one-phase-out (LOPO), 44 folds.** For fold `f` with interval `[start_f, end_f]` (stimulus phase times; for the apps session `start` to the stop request): train on every pair of the pool whose interval `[origin, target]` does **not** intersect `[start_f, end_f]` (closed intervals). **Change against the Phase 0 proposal**, which dropped only pairs with origin or target inside the held-out phase: a pair that begins before and ends after the phase has a target shaped by the held-out phase's response, so it is dropped too. Then score the held-out phase with the primary metric.
- **Sensitivity: leave-neighbours-out.** The same, but also drop pairs touching the phase before and the phase after in log order. Reported; used in the memory rule (M6).
- **Secondary: leave-one-session-out (LOSO).** Fit on one session's pairs, score all phases of the other, both directions.
- A full-data fit on all 44 phases gives the parameters written to the candidate file. It is not a test.
- Caution from the research note (`notes/PI_TEMP_PREDICTION_RESEARCH_2026-11-14.md` section 5, source S19, Roberts et al. 2017): leaving the only 100 % phase of a session out forces an extrapolation. Folds that are the only holders of their load or temperature range are listed in the output (`full_load`, `A1_A2_A3_A4`, `cpu100_r1`, `cpu100_r2`) so that error there is read as extrapolation error.

## 6. Metrics

- **Primary, P_free:** pooled free-run RMSE over the 44 held-out phases, `sqrt(sum of squared errors / sum of n)`, with the origin of each phase from its measured first reading (the Phase 0 definition). Pooled, not the mean of per-fold RMSE, because folds hold 9 to 119 scored readings.
- **Reported with it:** `P_free` per session; per phase kind (idle, cpu, mem, apps); per phase; the per-phase range of RMSE; the signed mean error.
- **Error above 69.0 C, always separate:** the same RMSE and mean error over scored readings with an actual temperature strictly above 69.0 C (n = 213 in free-run; E1, `notes/PI_MODEL_V0_FREEZE_2026-11-08.md` section 5, `scripts/score_pi_apps_session.py:66`).
- **Secondary, one-step:** pooled one-step RMSE (origin and target both in the held-out phase), printed beside hold-last. **Not used for selection.**
- **Secondary, horizon pairs out of fold** (comparable with the 5.119 C figure): for each fold, test pairs are those whose target lies in the held-out phase; origin earlier or inside. Report pooled mean error and RMSE per horizon and over the six horizons, and the same for targets above 69.0 C. v0's own value on apps session 2 is -5.119285773495423 (n 1182, Phase 0 reproduction).
- **Reference values known before any fit** (v0 as frozen, hold-last; command in section 11, no fitting):

| | pooled free-run RMSE (n 1857) | free-run above 69 C (n 213) | one-step RMSE (n 1857) |
|---|---|---|---|
| hold-last | 8.118 | 14.343 (mean error -13.036) | 0.648 |
| v0 as frozen | 3.070 | 5.757 (mean error -5.338) | 0.724 |
| v0, run 1 / apps session 2 | 2.408 / 3.361 | 1.421 / 6.002 | 0.749 / 0.711 |

## 7. Selection rule (fixed in advance)

1. **Eligible** candidates: every fit (full data and all 44 folds) usable (no singular matrix); no edge flag; not degenerate; the memory rule of section 8 passed, for C2.
2. **Rank** eligible candidates by `P_free` (LOPO, primary).
3. **Winner = the simplest eligible candidate whose `P_free` is within 0.54 C of the best.** Simplicity order C1, C2, C3, C4 (parameter count 3, 4, 5, 5; C3 before C4 because it keeps one time constant). So a more complex candidate wins only if it is better than every simpler eligible one by more than 0.54 C.
4. **Acceptance against v0.** The winner is recommended as v1 only if all hold: (a) its `P_free` is lower than v0's pooled 3.070 by more than 0.54 C (strictly); (b) its free-run RMSE above 69.0 C is not higher than v0's 5.757; (c) in each LOSO direction its pooled free-run RMSE on the held-out session is not more than 0.54 C above v0's on that session (2.408 on run 1, 3.361 on apps session 2). Note on (c): v0 is in-sample on run 1, and a model fitted on run 1 alone has seen no reading above 70.908 C, so the run-1-to-apps direction tests extrapolation.
5. If step 4 fails, **v0 remains the model**; the output says "no candidate adopted" and still reports every row, including the ones that lost.
6. One-step RMSE, the horizon-pair figures, LOSO and leave-neighbours-out are reported; they enter the rule only where stated (4c, M4, M6).

## 8. MEMORY-TERM RULE (for your approval with GO 3)

Why strict: the earlier analysis found "memory effect not identified" (`notes/PI_MODEL_V0_FROZEN_2026-11-08.json:12`). The earlier gate passed on sign agreement and a lower MAE at 4 of 6 horizons with no margin (`notes/PI_FORMULA_RULES_2026-11-07.md` section 7). Since then we know that no memory phase starts from a cool state (Phase 0 fact 5), that no source quantifies a memory effect (research note sections 6 and 9), and that a memory coefficient can stand in for slow dynamics the model lacks. The memory term (C2, and `c` generally) is kept **only if all six hold**; otherwise C2 is ineligible and the result is reported as "memory effect not identified":

| # | Check | Number | Where the number comes from |
|---|---|---|---|
| M1 | Pooled LOPO free-run RMSE of C2 is lower than C1's by at least | **0.54 C** (strictly more than, with the 9-decimal rounding guard of the fit tool) | `MARGIN_C`, line 55; one sensor step |
| M2 | The same improvement in each session separately, by at least | **0.27 C** in run 1 **and** in apps session 2 | half a sensor step **[convention]**; stops one session carrying the pooled number |
| M3 | Free-run RMSE above 69.0 C of C2 is not higher than C1's | **0 C** worse | the target regime of the whole exercise |
| M4 | In both LOSO directions C2's pooled free-run RMSE on the held-out session is not higher than C1's | **0 C** worse | memory contrast must generalise across sessions |
| M5 | Sign and size of `c`: in the full-data fit **and in all 44 LOPO training fits** (45 fits), `0 < c <= b` of the same fit | sign positive in 45 of 45; `c` at most `b` | sign: RAM is listed as a heat source and no source says memory use cools (research note section 6); size cap **[convention]**: a percentage point of memory in use may not raise the steady state more than a percentage point of CPU. `b` of v0 is 0.160358 C per point. Over the pool's memory range 20.54-57.15 % (`...FROZEN_2026-11-08.json:86`, 36.61 points) `c = b` would mean 5.87 C |
| M6 | M1 also holds under leave-neighbours-out | **0.54 C** | the memory gain must not depend on adjacent phases |

Reading of the numbers: M1 is deliberately hard to pass. If you want a lower bar, the alternative I can defend is M1 = 0.27 C (half a step) with M2 unchanged; I do not recommend it, because it would pass a memory coefficient that mostly absorbs unmodelled slow dynamics. M5 requires the sign in all 45 fits because a sign that flips when one phase is left out means the effect rests on that phase. What none of M1-M6 can exclude: a memory coefficient that proxies for time in session or for heat history. C4 is the control; if C4 beats C1 by more than C2 does, say so in the results.

## 9. What v1 cannot claim, and the test it needs

v1 cannot claim, whatever its CV numbers:
- **One board, one cooling arrangement, one room range.** The pool has two sessions whose idle levels (48.46 and 49.24 C, Phase 0) differ by 0.78 C; the 2026-10-12/13 logs sat 4.0 to 6.5 C lower and are not in the pool. Ambient was never measured; a different room, case or board is outside the data.
- **Only the CPU levels, holds and programs seen:** stress workers at 25, 50, 75 and 100 % for 90 s; four programs, their combinations and four busy loops for 300 to 360 s; one 100 % hold of 360 s. Nothing longer, nothing above 77.902 C (`notes/PI_APPS_SESSION_RESULTS_2026-11-09.md:127`), nothing in the 80-85 C range where the documentation says throttling grows.
- **No knowledge of the clock.** `scaling_cur_freq` read 1400000 kHz up to 77.9 C; whether the soft limit (60 or 70 C, research note section 6) was engaged is unknown. A coefficient fitted over a changing clock mixes regimes.
- **Memory:** nothing about memory unless M1-M6 pass, and even then only for memory held while CPU is low or in the programs of apps session 2.
- **Known load:** every score is a what-if with the realised CPU (and memory) given; it is not a forecast. A forecast also needs future load.
- **Not validated.** The pool was seen; leave-one-phase-out guards against overfitting a phase, not against a shift to another session. The only untouched tests are the Thursday data (low and mid regime only) and a run that does not exist yet.

**A separate high-load Pi run is needed for a fair test above 69 C.** What it should hold (laptop-only task: nothing here starts it): full-load holds longer than the 360 s of apps session 2, repeated, from a cool start; the runner's thermal guard unchanged at 80.0 C (`notes/PI_APPS_SESSION_RESULTS_2026-11-09.md:13`); `vcgencmd measure_clock arm` and `get_throttled` read during each hold; room temperature logged; the v1 candidate file frozen and hashed before the run.

## 10. Phase 3 outputs and run-once rule

- `scripts/fit_pi_temp_model_v1.py` with `tests/test_fit_pi_temp_model_v1.py`, tests first, synthetic data only (a series generated by each candidate must be recovered; the fold partition must not leak: changing a held-out temperature must not change that fold's training fit; the holdout names must be refused; selection rule on fixed tables; determinism; no write into `notes/_pi_runs` or `notes/_formula`; no overwrite). It imports `scripts/eval_pi_v0_baseline.py` (uncommitted so far, to be committed with the Phase 3 files) and the fit tool read-only.
- `notes/PI_MODEL_V1_CANDIDATE_2026-11-14.json`: parameters of every candidate (full-data fit), the sha256 of every input file and of this design note and of the tool, the CV tables (LOPO, leave-neighbours-out, LOSO) for **every** candidate including the ones that lost, the flags, the memory-rule table M1-M6 with pass or fail, and the selection outcome ("no candidate adopted" is a valid outcome). v0's frozen hash is checked and written.
- The tool runs on the real data once. A re-run is allowed only after a bug is shown by a new failing test; the reason and the diff are then written in the output. Never to improve a number.
- Nothing is wired into `scripts/ask_pi_twin.py`, the twin, the receiver or Ditto. The Thursday files are not opened.

## 11. Commands behind the numbers in this note

- Fold and reading counts, reference rows: `phase2_reference_numbers.py` and the Phase 0 JSON (both in the notes folder of this session group; the scripts import `scripts/eval_pi_v0_baseline.py` read-only). Output lines: pool free-run n 1857, v0 3.070, hold-last 8.118; one-step n 1857, v0 0.724, hold-last 0.648; above 69 C n 213, v0 5.757, hold-last 14.343; per session as in the table of section 6.
- Grid sizes: a three-line script over `TAU_GRID_S`: 8 fast values, 74 C4 pairs, 48 C3 points, 16 for C1 and C2.
- Frozen v0 hash: `sha256sum notes/PI_MODEL_V0_FROZEN_2026-11-08.json` = `d0e9890dd93e8a3d2a839e17349589bbef30bcc663d4d2534639e54578f200ce`.

## 12. Known weaknesses accepted, and amendments

- The pool is dominated by apps session 2 in pair count (more readings and longer phases); equal weight per pair is kept.
- The slow filter of C4 starts from the first cpu reading of a session, so any heat the board held before logging is unmodelled.
- The grid is coarse (ratios of 1.3 to 1.5 between neighbours); v0's own `tau` was "not well identified" (`notes/PI_MODEL_V0_FREEZE_2026-11-08.md` section 4).
- A phase with a single extreme load makes its fold an extrapolation (section 5); the pooled number mixes interpolation and extrapolation error, and the per-phase table is the only way to separate them.
- The 44 folds are not independent (neighbouring phases share heat), so a difference of 0.54 C is a rule, not a significance test.
- **Amendments:** none.
