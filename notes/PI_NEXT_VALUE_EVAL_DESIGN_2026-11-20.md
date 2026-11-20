# Pi twin next-value accuracy evaluation: pre-registered design (2026-11-20)

**EXPLORATORY. NOT VALIDATED.** This note is written before any evaluation code exists and before any evaluation run. Nothing in it is a result. The Pi 3 B+ has no power measurement; this work speaks of CPU %, memory % and temperature only.

## 0. Purpose, status, what was already seen

On 2026-11-20 Prof. Siddiqui set the final output goal of Phase 1 (the user's words): "compare predicted value with the real next value that comes in to check accuracy of the model; research to make the prediction more accurate (if the model is currently not accurate, do the best to figure out why it is not accurate)". She also said that a command on the laptop is enough for querying the twin for now.

**Reading used here (an ASSUMPTION, not confirmed by her; the user may override it at GO 1 of this task or later).** "The next real value that comes in" is the next reading of a RECORDED log, replayed offline, with the model given the state at the earlier reading. On 2026-11-06 she accepted offline prediction. A live comparison on the Pi is design-only (section 9).

This note fixes, in numbers, the question, the definitions, the data roles, the models, the metrics, the pass criteria (PROPOSED here, fixed at "GO 2"), the expectations, and what the evaluation cannot show. Its companion for the second half of her goal is `notes/PI_ERROR_DIAGNOSIS_PLAN_2026-11-20.md` (written after this note, committed alone).

**Disclosure: no session is blind.**

* The Phase 1 benchmark opened the Saturday logger and event files (`notes/PI_TWIN_QUERY_BENCHMARK_RESULTS_2026-11-17.md`) and the user has seen its summary.
* Earlier notes already show one-step numbers on run 1 and the Monday session: v0 does not beat hold-last at one step (run 1: 0.796 against 0.794; apps session 2: 0.717 against 0.606; `notes/PI_TEMP_PREDICTION_RESEARCH_2026-11-14.md` line 118) and a pooled one-step RMSE of 0.648 for hold-last against 0.724 for v0 over the 44 phases of both sessions (`notes/PI_MODEL_V1_DESIGN_2026-11-14.md` lines 72-76). Those pair sets are not the pair set of this note (not verified to be equivalent).
* The P0 inventory of this task (2026-11-20, scratch scripts outside the repository, section 10) printed, besides the persistence table, the mean absolute one-step change of the temperature per scored pair, which is the one-step MAE of hold-last: 0.460 (run 1), 0.379 (Monday), 0.363 (Saturday) C. So the pass criteria below were written with the persistence table and that hold-last one-step MAE in view. They were not written with any model output: no model has been run on these pairs by this task.

Frozen and not changed by this work: `notes/PI_MODEL_V0_FROZEN_2026-11-08.json`, `notes/PI_MODEL_V1_CANDIDATE_2026-11-14.json`, and every other file of the frozen list of this task. Nothing here refits, retunes or changes a model.

## 1. The question and the definitions

For consecutive readings k and k+1 of ONE session, can a model that knows the state at reading k name the temperature of reading k+1?

### 1.1 State, timestamps, pairs

* **State at k** = (T_k, cpu_k, mem_k, t_k).
  * Receiver logs (run 1, Monday): `measurements.cpu_temperature_c.value` and its `measured_at_ms` give T_k and t_k; `measurements.cpu_utilization.value` of the SAME sample gives cpu_k; `measurements.memory_utilization.value` gives mem_k. mem_k is read and carried; no predictor uses it.
  * Saturday logger: `temp_c` gives T_k, `t_epoch_ms` gives t_k, `cpu_pct` gives cpu_k, `mem_pct` gives mem_k.
* **Timestamp choice** (P0 finding): the temperature's own Pi-clock stamp, the clock of the phase and event logs; the laptop-clock stamps (`received_at_ms`) are not used (the first probe of run 1 shows an offset of 1489.0 ms). The logger's `t_epoch_ms` is taken right after the `/proc/stat` read and a few ms before the temperature read (`pi/proc_sampler.py:488-489, 526-528`); the difference is not corrected.
* **Elapsed time** dt = (t_(k+1) - t_k) / 1000 s, from the stamps. Never an assumed 3 s.
* **CPU number.** Both formats compute `100 * (d_total - d_idle) / d_total` on the aggregate `/proc/stat` line (total = user+nice+system+idle+iowait+irq+softirq+steal; idle = idle+iowait), rounded to 2 dp, over a window of about 3 s that ENDS at the sample's stamp (receiver: `pi/pi_sender.py:97-128`, `twin/pi_protocol.py:134-161`, `notes/PI_TELEMETRY_SPEC_2026-10-11.md:81, 160, 167`; logger: `pi/proc_sampler.py:237-246, 572-583, 690`). So cpu_k is known at k and describes the 3 s BEFORE t_k; the window midpoint is t_k - 1.5 s (spec line 167). Whether the two numbers agree in practice is **not verified** (no recording has both); the logger's own scan load is 0.547 of its 0.600 % idle mean (Saturday opening, P0), the sender's own load is not measured.
* **Pair (k, k+1) is ELIGIBLE** iff all hold:
  1. t_k >= lo and t_(k+1) <= hi, where [lo, hi] is the scored span: run 1 and Monday, from the first `phase_start` to the `end` record of the phase log; Saturday, from the `start` to the `end` event of `thu_events.jsonl`. Readings outside the span carry no stimulus log (P0: run 1 has 21 readings before and 80 after, Monday 187 before and some after, Saturday 150 s before and after);
  2. T_k, T_(k+1) and cpu_k exist (the first reading of every file has no CPU: receiver seq 0 omits the key, logger seq 0 is `warmup` with `cpu_pct` null; both lie before the span in all three sessions);
  3. 2.5 <= dt <= 3.5 s (inclusive).
  An in-span pair that fails 2 or 3 is **listed and not scored**, with its reason (P0 expectation: 0 per session). A **sensitivity table on ALL pairs** that have cpu_k, anywhere in the file and with any dt (760, 1568 and 2698 pairs: all consecutive temperature pairs, 761, 1569 and 2699, less the first, which has no cpu_k; Monday's 32 gaps of 3.755 to 5.107 s all lie outside the span) is printed as descriptive only.

### 1.2 Predictors (one step)

All use the formula `T_ss = a + b * clamp(cpu, 0, 100)`, `T_pred = T_ss + (T_k - T_ss) * exp(-dt / tau)`. This is the exact solution of `dT/dt = (T_ss - T)/tau` for a constant load over dt, the form of `scripts/query_pi_twin.py` for a constant load; no memory term, no frequency term, no state other than T_k.

| id | role | cpu used | parameters (read from the hash-pinned files at run time) |
|---|---|---|---|
| `hold_last` | reference | none | `T_pred = T_k` |
| `v0` | causal | cpu_k | `a = 52.843074666732754`, `b = 0.16035806613933715`, `tau = 20` s: `notes/PI_MODEL_V0_FROZEN_2026-11-08.json` lines 8-10 |
| `v1` (C1) | causal | cpu_k | `a = 52.15912398828632`, `b = 0.22606361010509693`, `tau = 60` s: `notes/PI_MODEL_V1_CANDIDATE_2026-11-14.json`, `fits.C1.params` (lines 150-154) |
| `v0_oracle`, `v1_oracle` | DESCRIPTIVE ONLY, **uses information not available at prediction time** | cpu_(k+1), the CPU realised in the window that ends at t_(k+1), i.e. during the interval being predicted | same parameters |

The causal predictors are the ones the twin could run live; the held-forward convention (the latest CPU reading at the origin) is the convention of both fits (`notes/PI_MODEL_V1_DESIGN_2026-11-14.md` section 2, "held load"). The oracle variants separate the error of the thermal formula from the error of knowing the load; they are never a verdict.

### 1.3 The sensor grid

* The sensor reports on one lattice for all three sessions: `46.160 + 0.538 * n` (P0: all 60 distinct values of the three sessions, n = 0 to 59, maximum deviation 1.4e-14 C; run 1 n = 3 to 46, Monday n = 4 to 59, Saturday n = 0 to 26; every difference between neighbouring distinct values is 0.538). Constants: `STEP_C = 0.538`, `LATTICE_ANCHOR_C = 46.160`. If a reading is more than 1e-6 steps off the lattice the tool stops without a result (exit 3).
* **Raw error** = T_pred - T_(k+1) (signed, prediction minus actual). **Rounded prediction** = the lattice value nearest to T_pred (`46.160 + 0.538 * floor((T_pred - 46.160)/0.538 + 0.5)`); **rounded error** = rounded prediction - T_(k+1), a whole number of steps. Tables are given for both.
* **Persistence** next to every table: for the same pairs, the counts and shares of the actual change T_(k+1) - T_k in whole steps: unchanged, +1 step, -1 step, up by more, down by more. Hold-last exploits it (its rounded error is 0 exactly when the reading is unchanged), so every model table is read against it.
* All comparisons of a computed number with a threshold or with another computed number are made after `round(x, 9)`; sums use `math.fsum`.

## 2. Data roles (stated in EVERY table; sessions are never pooled)

| session | files | v0 | v1 C1 | hold-last |
|---|---|---|---|---|
| run 1 (2026-10-30) | `receiver_20261030T051323Z.jsonl`, `stimulus_pred1.jsonl` | in-sample (fitted on it) | in-sample | reference |
| Monday (2026-11-09, second attempt) | `receiver_20261110T030822Z.jsonl`, `apps_session_2.jsonl` | out-of-sample (frozen before it existed) | in-sample (fitted after seeing it) | reference |
| Saturday trial set (14 Nov; the files are called `thu_*`) | `thu_logger.jsonl`, `thu_events.jsonl` | out-of-sample | out-of-sample | reference |

**But NO session is blind** (section 0): the Saturday data were opened by the Phase 1 benchmark and its summary is known to the user; run 1 and Monday are the fitting data of C1 and, for run 1, of v0. A result here is a description of recorded data, not evidence of forecasting skill on unseen data.

## 3. Metrics and strata

Per model (and variant), per session, per stratum, on the eligible pairs:

* **n**; raw: **MAE**, **RMSE**, **signed bias** (prediction minus actual), **share within one step** (`round(|e|, 9) <= 0.538`); rounded: the same four and the **share exactly correct** (rounded prediction equal to the reading).
* The persistence classes of section 1.3 for the same pairs.

**Strata** (each pair has one value in each family, decided by the state at k):

| family | strata |
|---|---|
| F0 | all eligible pairs |
| F1 CPU band | cpu_k <= 5 %; 5 < cpu_k <= 50 %; cpu_k > 50 % |
| F2 temperature band | T_k < 50; 50 <= T_k < 60; 60 <= T_k < 70; T_k >= 70 C (no lattice value equals 50, 60 or 70) |
| F3 previous step | up, flat, down: the sign of the lattice change T_k - T_(k-1) from the immediately preceding reading of the file |
| F4 time since a declared load change | "first 60 s": some declared change instant c with 0 <= t_k - c < 60 s; "later": otherwise. **Primary definition**: every declared start or stop. **Second table**: CPU-carrying changes only |
| F5 idle regime (registered for the diagnosis of E1) | cpu_k <= 5 and T_k < 52.0 C ("idle regime"); cpu_k <= 5 and T_k >= 52.0 C ("cooling regime"). 52.0 C is below both models' 0 % levels (52.875 and 52.204 C at 0.2 % CPU), so that a nudge toward them is positive in the first row and nearly absent or negative in the second |

**Declared load changes are dated only from the phase and event logs of the session, never from the temperature or CPU being scored (Pi clock):**

* **Run 1:** the `t_epoch_ms` of every `phase_start` with index >= 1: 28 instants (memory holds included). CPU-carrying: the 16 instants at which the declared CPU level changes (the start and the end of each of the eight `cpu` holds).
* **Monday and Saturday:** the `t_epoch_ms` of every `app_start` and `app_stop` event, sorted, an instant within 2000 ms after the previously kept one dropped (the apps are restarted at the back-to-back boundaries A1_A2, A1_A2_A3, A1_A2_A3_A4 within 1.4 s): 14 instants on Monday, 16 on Saturday (the two control trials have none). CPU-carrying: the same procedure over the events of programs other than A3 only (A3, the memory holder, has a profile of `cpu_pp` 0.8935 against 25.03 or more for the others, `notes/PI_APPS_PROFILES_2026-11-09.json`): 12 and 12 instants.

## 4. Blocks and the paired comparison with hold-last

A **block** is a phase or a trial; a pair belongs to the block that contains t_k.

* Run 1: 29 phases, block i = [`phase_start` i, `phase_start` i+1), the last one up to the `end` record. Monday: the same over its 15 phases. Saturday: 11 blocks: `opening` = [`start`, `trial_start` of T01), then T01 to T10, each [`trial_start`, next `trial_start`), the last one up to the `end` event.
* For every model and variant and every block with at least 5 pairs: the block's raw MAE, and the block's hold-last MAE. The model is **lower** in a block iff `round(MAE_model, 9) < round(MAE_hold_last, 9)` (equal and higher are counted too). **All block values are listed**, with the block's name, load and n. Blocks with fewer than 5 pairs are listed and not counted (P0: block sizes are 9 to 100 pairs in run 1, 40 to 120 on Monday, 100 to 321 on Saturday, so none is expected).
* No p-value is computed over pooled, autocorrelated samples. Blocks are not independent (neighbouring blocks share heat); a count of blocks is a description.

## 5. Secondary, descriptive: longer horizons

* For h in {5, 20, 100} readings (about 15, 60 and 300 s) predict reading k+h from the state at k. Eligible iff every pair from k to k+h is inside the span, cpu_k exists and every step has dt in [2.5, 3.5] s; the elapsed time is t_(k+h) - t_k from the stamps.
* **Causal:** cpu_k held constant over the whole horizon (closed form with the elapsed time). **Oracle** ("uses information not available at prediction time"): step by step, `T_(j+1) = T_ss(cpu_(j+1)) + (T_j - T_ss(cpu_(j+1))) * exp(-dt_j/tau)` with the realised CPU of each interval. Hold-last: `T_pred = T_k`.
* Same metrics, same strata (decided at k), same persistence classes (for T_(k+h) - T_k). No block table and no criterion. These tables connect to the Phase 1 benchmark, which scored constant-load windows of 30 to 300 s; the pairs here cross load changes by construction (E8 of the diagnosis plan).

## 6. Pass criteria (PROPOSED; to be approved or changed by the user at GO 2, then fixed)

Evaluated for each causal model (`v0`, `v1`) and each session SEPARATELY, on raw one-step errors, against `hold_last` on the same pairs. s = 0.538 C (the sensor step).

| id | criterion | reason (and where the number comes from) |
|---|---|---|
| K1 | overall: MAE_model <= MAE_hold_last - 0.1 s (0.0538 C) | 0.1 s is the MAE gain if the model were exactly one sensor step closer than hold-last on 10 % of the pairs (0.1 x 0.538). A smaller gap is, by judgement, not separable from sampling noise with 660 to 2597 autocorrelated pairs |
| K2 | near idle (cpu_k <= 5 %): MAE_model <= MAE_hold_last | where nothing runs, persistence is the best known predictor (45.2, 48.1, 47.0 % of the scored pairs of the three sessions are unchanged, P0); the model must not do worse than it |
| K3 | under load (cpu_k > 5 %): MAE_model <= MAE_hold_last - 0.1 s | the regime where a CPU-driven model is meant to add information; same size as K1 |
| K4 | overall: abs(bias_model) <= 0.5 s (0.269 C) | half a sensor step: a larger bias means the rounded prediction is on average a whole step away |
| K5 | overall: exact_model >= exact_hold_last + 0.1 x (1 - exact_hold_last), where exact is the share exactly correct after rounding (for hold-last it equals the unchanged share) | derived from the persistence rate: the model must name the next lattice value correctly on a net 10 % of the pairs that hold-last gets wrong (+5.2 to +5.5 points at the P0 persistence) |
| K6 | block consistency: the number of blocks with MAE_model < MAE_hold_last >= ceil(2/3 x number of blocks with n >= 5) | a clear majority of blocks; guards against a pooled gain carried by a few blocks |

* **Evidence rule.** K1, K4, K5 need at least 100 eligible pairs; K2 and K3 at least 100 pairs in their stratum; K6 at least 10 blocks with n >= 5. With less, the criterion is **NOT EVALUABLE and counts as not met.** (P0 counts: K2 415 / 515 / 1991 pairs, K3 245 / 725 / 606, blocks 29 / 15 / 11 for run 1 / Monday / Saturday.) The criteria use only strata that all three sessions contain; Saturday has no pair with cpu_k > 50 % and none at 70 C or above (P0), so no verdict criterion is written on those strata.
* **Outcome (mechanical).** A model is SATISFACTORY on a session iff K1-K6 are all met on it. A model is SATISFACTORY for one-step prediction iff it is SATISFACTORY on all three sessions. The one-step answer of the twin is SATISFACTORY iff `v0` or `v1` is; otherwise NOT SATISFACTORY; both are valid results. The report lists, for every model, session and criterion, the value, the threshold and met / not met / NOT EVALUABLE, with the roles of section 2.
* **Descriptive only (no criterion):** the oracle variants, rounded-error tables, the strata other than F0, the CPU band split and F5, the all-pairs sensitivity table, and everything of section 5.
* **Why not the benchmark's N1-N4.** They were set for maxima over 60 to 300 s (MAE 1.076 C, bias 0.54 C, "better than hold-last by 0.54 C"). One step is different: the sensor step is 0.538 C and the one-step MAE of hold-last is about 0.36 to 0.46 C (section 0), so a margin of 0.54 C below it is impossible. The numbers above are derived from the step and the persistence instead.
* If the user wants a shorter verdict, the two criteria I would drop are K6 and K5; the rest are the minimum that separates "better than doing nothing" from "different from doing nothing".

## 7. Expectations, written before any run (arithmetic on the registered parameters only; no recorded data except the P0 numbers named)

Recomputed in the scratch script `p1_arith.py` (section 10); the task text's sanity check agrees with it.

1. **The sanity check.** At cpu 0.2 %, `T_ss` is 52.875 C for v0 and 52.204 C for C1. From T_k = 48.3 C with dt = 3 s: v0 predicts +0.637 C (1.18 steps), C1 predicts +0.190 C (0.35 steps), against a sensor step of 0.538 C. The factor `1 - exp(-dt/tau)` is 0.13929 (v0) and 0.04877 (C1).
2. **Near idle.** At the idle means of the three sessions (run 1 48.440 C at 0.347 % CPU, Monday 49.180 at 0.200, Saturday opening 47.323 at 0.600; P0) both models predict warming: v0 +0.62, +0.52, +0.78 C; C1 +0.19, +0.15, +0.24 C. The gap `T_ss - T_k` is 4.46, 3.70, 5.62 C (v0) and 3.80, 3.02, 4.97 C (C1). The sign flips once T_k exceeds `T_ss` (52.9 and 52.2 C at idle): from 55 C v0 predicts -0.30 C, from 60 C -0.99 C; C1 -0.14 and -0.38 C. So the near-idle stratum mixes a warming nudge (idle regime, F5) and a cooling nudge (cooling regime). Implications that follow from the numbers alone, using the P0 persistence of each session as a stand-in for the idle-regime distribution of actual changes (not verified for the stratum):
   * A constant upward nudge d changes the raw MAE against hold-last by d x (P(change <= 0) - P(change > 0)) for d up to one step (and by the full expression for larger d), because an upward nudge helps only on the pairs that rose and hurts on all others: 73.0, 73.6, 73.3 % of the scored pairs of run 1, Monday, Saturday have change <= 0 and 27.0, 26.5, 26.7 % have change > 0. For C1 (d = +0.19) this is about +0.09 C worse than hold-last; for v0 (d = +0.64) about +0.33 to +0.34 C worse. **I therefore expect both models to have a higher raw MAE than hold-last in the idle regime of all three sessions, v0 by more.**
   * Rounded to the lattice, C1 equals hold-last wherever its nudge is below half a step: at cpu_k = 0.2 % that is T_k above 46.689 C (at 1 % CPU the bound moves by 0.18 C), so **in the idle regime the rounded C1 and hold-last should agree pair by pair**; rounded v0 predicts one step up for 47.082 < T_k <= 50.944 C at cpu_k = 0.2 % (bounds 0.13 C higher at 1 %; the idle means lie in this range), so its share exactly correct there should be near the share of +1-step changes (18.8, 19.2, 20.3 %) against 45 to 48 % for hold-last.
   * In the idle regime the bias of v0 should be positive and of the order of +0.5 to +0.8 C, above the half-step bound of K4 (0.269 C). The idle regime alone then contributes about +0.16, +0.06, +0.58 C to the overall v0 bias of run 1, Monday, Saturday (shares of the idle regime 26, 11, 74 % of the eligible pairs times the nudges above), and about +0.05, +0.02, +0.18 C to the overall C1 bias. I give **no expectation for the cooling regime** (the sign depends on how the board cooled) and none for the overall bias beyond this.
3. **High CPU.** The fixed points `T_ss(cpu)` are 56.85, 60.86, 64.87, 68.88 C (v0) and 57.81, 63.46, 69.11, 74.77 C (C1) at 25, 50, 75, 100 % CPU. At cpu_k = 100 % the predicted one-step change is +1.24 (v0) and +0.72 (C1) at T_k = 60 C, +0.54 and +0.48 at 65 C; v0 predicts a FALL at T_k = 70.908 C (-0.28 C) and at 77.902 C (-1.26 C); C1 predicts +0.19 at 70.908 and -0.15 C at 77.902. So **at cpu_k near 100 % and T_k above 69 C, v0 is built to predict a fall; I expect a negative bias for v0 there** (the registered E1 of the v0 freeze note, `notes/PI_MODEL_V0_FROZEN_2026-11-08.md` section 5, said the same for longer horizons) and **no clear sign for C1**. These strata are thin: run 1 has 5 pairs at T_k >= 70 C, Monday 179, Saturday 0.
4. **Just after load changes.** A reading's CPU describes the 3 s before it (section 1.1), so at a step in load the causal cpu_k is stale or partial for the next interval. The one-step prediction moves by `(1 - exp(-dt/tau)) * b` per percentage point of CPU: 0.0223 C (v0) and 0.0110 C (C1). A 25-point error in cpu_k moves the predicted step by 0.56 C (v0, one sensor step) and 0.28 C (C1, half a step); a 100-point error by 2.23 and 1.10 C. **I expect the causal variants to err more in the first 60 s after a change than later, and the oracle variants to differ from the causal ones mostly in that stratum**, since away from changes cpu_(k+1) is close to cpu_k. I give no expectation for the sign of the error there.
5. **The elapsed time.** dt between 2.5 and 3.5 s changes the factor `1 - exp(-dt/tau)` by -15.6 % to +15.3 % (v0) and -16.3 % to +16.2 % (C1) against dt = 3 s. Small against the items above; the tool uses the actual dt.
6. **Overall.** From items 2 to 4 I expect K2 not met for v0 in at least the sessions where the idle regime dominates (Saturday 1924 of 2597 pairs, run 1 173 of 660, Monday 137 of 1240 are in the idle regime; the rest of the near-idle pairs are in the cooling regime) and K4 not met for v0 on Saturday; for C1 the arithmetic favours K2 not met by about 0.09 C in the idle regime but the cooling regime may offset it. These are expectations, not results; a result that disagrees is reported as a mismatch, not adjusted.

## 8. What this evaluation cannot show

* **No blind session exists** (section 0). Out-of-sample means "not fitted on it", not "unseen".
* **One board, one room, one sensor**; the idle level differed between sessions (48.44, 49.18 and 47.32 C by P0) and ambient temperature was never measured.
* **3 s resolution and a quantisation floor** of 0.538 C: 83 to 87 % of the scored pairs change by at most one step, so differences of less than a step between predictors can only be seen in averages over many pairs, never in one pair.
* **The CPU definitions may differ between logs**: same formula by code reading, not verified in practice (P0); the logger's own scan load is included in its number.
* **The load is read from the same log**: the causal predictors use cpu_k, which lags a load step; the oracle uses the realised next CPU. Neither forecasts the load.
* **Saturday has no pair above 50 % CPU or at 70 C or above**, and only 4 pairs with 60 <= T_k < 70; run 1 has 5 pairs at T_k >= 70 C. The high-load regime rests on Monday and run 1.
* **Live operation is not tested**: latency, staleness, a missed sample and the Ditto path are outside this offline replay; **Ditto is not queried** (it holds only the latest values).
* The models are CPU-only (no memory, no clock). Nothing here says what another board, case or room does. No power is measured.

## 9. Live variant (design only; no code, no files for the Pi)

A laptop-side comparer would follow the tail of the receiver's JSONL run log (`twin/pi_receiver.py` writes one record per sample through `JsonlRunLog`, lines 58-73, and flushes after every record, line 69). At each new `sample` record (a new `seq`) it would (1) compare the held prediction of the previous sample with the temperature just received, using dt from the two `measured_at_ms` values, and write one comparison row; (2) compute and hold the prediction for the next sample from the new state with the pinned parameters. A missing `seq`, a dt outside 2.5 to 3.5 s, a record without CPU or a stale state (older than 9 s, the ask tool's rule) would be skipped and counted, not guessed. It would need a new Pi session with the existing sender running (no change to the sender) and a mixed load schedule such as the existing runners provide, chosen and pre-registered before the session, and it would produce the one thing none of the three sessions can: data that no model or criterion has seen. Whether the receiver log is complete while the receiver runs under load is not verified. Nothing for it is built here.

## 10. Inputs pinned, reader checks, outputs

**Pins** (SHA-256 of the file with CRLF replaced by LF; the data files have no CRLF, raw and LF hashes are equal; checked 2026-11-20):

| file | sha256 |
|---|---|
| `notes/PI_MODEL_V0_FROZEN_2026-11-08.json` | `d0e9890dd93e8a3d2a839e17349589bbef30bcc663d4d2534639e54578f200ce` |
| `notes/PI_MODEL_V1_CANDIDATE_2026-11-14.json` | `fbda9d6900f70b35b11ab4720ae02eaf6f55b13ce82ada4f9dda27a161cfd7bd` |
| `receiver_20261030T051323Z.jsonl` (run 1) | `80542581cbc3ff3f621c8df9861c24d6a213cab699f1304fd23da077989e4104` |
| `stimulus_pred1.jsonl` | `feaea8fbe9d2805e4b57121eeb40db73ecfb6d09ec8afeb403ca301ae3278386` |
| `receiver_20261110T030822Z.jsonl` (Monday) | `bee5ec9d6a6ffb2f231151473365ead30a95197f8e04c7e721382f03c20ebdc0` |
| `apps_session_2.jsonl` | `eec7a6aab6343fc5a978f38d59ff893fb0e16fc645f7672a82e99fe12a10dc95` |
| `thu_logger.jsonl` (Saturday) | `6da284e448cafc9f72de671da4eae698102736a797b2af90b535c831f8bd842d` |
| `thu_events.jsonl` | `7019462b3def2584166fd0d0b681a8c73956a6032e1c58ee399c5ea5d756d184` |

The SHA-256 of this note is pinned inside the tool, not here. The profiles file is not read (the CPU-carrying rule of section 3 is written in terms of program names).

**Reader checks (the P0 inventory, written here before any model runs).** The tool computes these from the files before any model is evaluated and stops without a result (exit 3) if any differs; a difference means a reader bug, and the re-run rule of section 11 applies.

| quantity | run 1 | Monday | Saturday |
|---|---|---|---|
| readings with a temperature / with a CPU | 762 / 761 | 1570 / 1569 | 2700 / 2699 |
| eligible pairs; in-span pairs not scored | 660; 0 | 1240; 0 | 2597; 0 |
| cpu_k <= 5 / 5-50 / > 50 | 415 / 74 / 171 | 515 / 305 / 420 | 1991 / 606 / 0 |
| T_k < 50 / 50-60 / 60-70 / >= 70 | 110 / 399 / 146 / 5 | 100 / 602 / 359 / 179 | 1752 / 841 / 4 / 0 |
| previous step up / flat / down | 178 / 298 / 184 | 329 / 595 / 316 | 694 / 1219 / 684 |
| change instants: all; CPU-carrying | 28; 16 | 14; 12 | 16; 12 |
| pairs in the first 60 s: all; CPU-carrying | 419; 260 | 280; 240 | 320; 240 |
| idle regime / cooling regime (F5) | 173 / 242 | 137 / 378 | 1924 / 67 |
| blocks (all with n >= 5) | 29 | 15 | 11 |
| persistence of eligible pairs: unchanged / +1 / -1 / up more / down more | 298 / 124 / 124 / 54 / 60 | 596 / 238 / 225 / 90 / 91 | 1220 / 528 / 506 / 166 / 177 |

**Commands behind the P0 numbers** (scratch scripts in the session scratchpad, outside the repository, not committed; they only read the logs): `python -I -B p0_inventory.py run1|mon|sat` (sha256 starts 887b7f18), `p0_blocks.py` (8c9cef10), `p0_counts.py` (0950a7f8); the counts of idle regime, cooling regime, CPU-carrying instants and blocks come from an inline script of the same session that imports them. The arithmetic of section 7: `p1_arith.py` (93664bcc).

**Outputs of the later phases** (named here, nothing is written by this note): the tool `scripts/eval_pi_next_value.py` with `tests/test_eval_pi_next_value.py` (P2); `notes/PI_NEXT_VALUE_EVAL_RESULTS_2026-11-20.md` and `.json` (P3), each carrying the line "EXPLORATORY. NOT VALIDATED.". The tool takes no option for a model, a parameter, a window, a threshold, a horizon or a stratum; a test fixes the option list. It refuses to overwrite, refuses paths containing `_pi_runs` or `_formula`, and never writes next to its inputs.

## 11. Run-once rule and amendments

The tool runs once on the real inputs. A re-run is allowed only after a bug shown by a new failing test, with the reason and the diff declared in the result files. Nothing changes after a result is seen. Changes to section 6 made by the user at "GO 2" are made before any code and any run and are not amendments.

**Amendments: none.**
