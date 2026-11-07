# Pi temperature formula from CPU load and memory: rules, written BEFORE any fit (2026-11-07)

**STATUS: EXPLORATORY.** The 30 Oct run-1 data (`receiver_20261030T051323Z.jsonl` + `stimulus_pred1.jsonl`) was already analysed in earlier notes, so a fit on it is not a blind test and validates nothing. A real out-of-sample test needs data collected after the formula is frozen. This note never says "validated" of a result, and never says the Pi will or will not overheat.

This note is complete before any model number exists. From the moment it is committed it is frozen. The tool that implements it is `scripts/fit_pi_thermal_formula.py`; the results go to `notes/PI_FORMULA_RESULTS_2026-11-07.md`.

Tags used in this note: `(fixed here)` marks a detail the instruction left open and that I fixed now, before any result. They are listed together in section 12, and any of them may be objected to there.

## 1. Status and inputs

- Written 2026-11-07 at repository HEAD `3c04427` (branch master). Nothing in the working copy was modified when it was written except untracked notes.
- Receiver log `notes/_pi_runs/receiver_20261030T051323Z.jsonl`, sha256 `80542581cbc3ff3f621c8df9861c24d6a213cab699f1304fd23da077989e4104`.
- Stimulus log `notes/_pi_runs/stimulus_pred1.jsonl`, sha256 `feaea8fbe9d2805e4b57121eeb40db73ecfb6d09ec8afeb403ca301ae3278386`.
- Imported read-only by the tool: `scripts/backtest_pi_prediction.py` (sha256 prefix `149dcc7bd6ebc821`, committed in b09f256) for the log reader and the hold-last scoring used in anchor Z2. `scripts/score_pi_thermal_session.py` (sha256 prefix `58e2e7e375d78d75`) is the source of the tau grid; the tool keeps its own copy of the grid and a test compares the two.
- What was done before this note (read-only study, B0): the code of `twin/predictor.py`, the backtest tool, the scorer (Method C: grid, `load_receiver`, `build_pairs`, `fit_pairs`) and the 30 Oct results note were read; the record types and key names of both logs were listed; readings were counted; the timing of the receiver log against the stimulus log was checked; the mean `cpu_utilization` inside each CPU hold was printed (anchor Z3); readings at or above 60 C were counted by `cpu_frequency_khz`; the temperature at the start of each memory hold was compared with the `idle_start` range. **No fit, no residual, no MAE of any model and no coefficient had been computed.**
- Facts from that study that fix definitions below: every sample except the first carries `cpu_utilization` (the first has none); `cpu_utilization` carries `window_ms` between 2995 and 3005 (a trailing window mean); `memory_utilization` and `cpu_temperature_c` carry none; temperature readings are 2995 to 3005 ms apart; within one sample the CPU and memory readings are stamped 0 to 2 ms before the temperature reading; the receiver log starts about 61 s before the first stimulus record and ends about 239 s after the stimulus `end` record.

## 2. Data

- Temperature = `cpu_temperature_c` (degrees C). Load inputs = `cpu_utilization` (%) and `memory_utilization` (%) as measured in the receiver samples. Time axis = each reading's `measured_at_ms` (the Pi clock). The stimulus phase times (`t_epoch_ms`) are on the same Pi clock.
- Piecewise-constant load: the value of a reading is held from its `measured_at_ms` until the next reading of the same feature. For the last reading it is held to the end of the data. Formally L(t) = value of the latest reading with `measured_at_ms` <= t. Before the first reading of a feature L is undefined and a pair needing it is skipped (fixed here; it cannot occur inside either fold).
- Frequency (`cpu_frequency_khz`) is NOT a model input. Confound, stated now: readings at or above 60 C were mostly at 1400000 kHz, so cpu% at different clock speeds is mixed into the coefficients.

## 3. Folds

- Fold R1 = from the `phase_start` time of `cpu25_r1` to the `phase_end` time of `rest_mem300_r1`.
- Fold R2 = from the `phase_start` time of `cpu25_r2` to the end of the run. **"End of the run" = the `t_epoch_ms` of the `end` record of the stimulus log (fixed here).** The receiver log runs about 239 s beyond that record; those readings belong to no fold. The other reading (end of the receiver log) is in section 12.
- Both spans are closed at both ends (a time equal to an end is inside) (fixed here).
- The 300 s `idle_start` phase is excluded from all fitting and scoring, as is everything before `cpu25_r1` and after the end of R2.
- A (origin, horizon) pair belongs to a fold only if BOTH the origin time and the target time lie inside that fold's span. Pairs that straddle R1 and R2 belong to neither.

## 4. Pairs

- Every temperature reading is an origin. Horizons h in {15, 30, 60, 120, 240, 300} s.
- The target is the temperature reading nearest to origin + h within +/- 1.5 s; the limit is inclusive (1.500 s is accepted). If two readings are equally near, the earlier one is taken (fixed here). If there is none, the pair is skipped.
- The horizon label (15 ... 300) names the group. The model uses the actual elapsed time, target time minus origin time (fixed here).
- Pairs with exactly 300.000 s between origin and target are included (inclusive boundary).

## 5. Models

Forced response of a first-order system with the realised load treated as known: dT/dt = (T_ss(t) - T) / tau, T_ss(t) = a + b*cpu(t) [+ d*mem(t)]. With piecewise-constant load the predicted target is exactly linear in (a, b, d) for fixed tau:

```
y = T_target - T_origin * exp(-h/tau) = a*W + b*Icpu + d*Imem,   W = 1 - exp(-h/tau)
Icpu = integral over [origin, origin+h] of exp(-(origin+h-s)/tau)/tau * cpu(s) ds   (exact, segment by segment)
Imem = the same with mem(s)
prediction  T_hat = T_origin*exp(-h/tau) + a*W + b*Icpu + d*Imem
```

For a segment [s0, s1] (seconds after the origin) with load v, its contribution to I is v*(exp(-(h-s1)/tau) - exp(-(h-s0)/tau)). The segments are the stretches between consecutive reading times of that feature inside (origin, target), the first one taking L(origin).

- Fit by ordinary least squares for each tau in the same 16-value grid as Method C: **G = (10, 15, 20, 30, 45, 60, 90, 120, 180, 240, 360, 480, 720, 1080, 1620, 2400) seconds.** Choose the tau with the smallest training sum of squared errors, SSE = sum over training pairs of (y - fitted)^2, all horizons pooled with equal weight per pair (fixed here). Ties: the smaller tau. A singular normal matrix makes that tau unusable (a pivot not above 1e-10 times the largest entry of the normal matrix) (fixed here). If tau* is the first or last value of G the fit is reported "at the edge of the grid". No regularisation, no clamping.
- **M0 hold-last:** predict T_origin.
- **M1 CPU-only:** (a, b, tau), d = 0.
- **M2 CPU+memory:** (a, b, d, tau).
- A negative b is never hidden: it is flagged ANOMALOUS in every output that shows the fit (a hotter steady state at lower load is physically odd), and `predict_trajectory` refuses it unless the caller passes `allow_anomalous=True`, in which case the output carries the flag.

## 6. Evaluation

- Fit on R1, score on R2 ("R1->R2"). Fit on R2, score on R1 ("R2->R1"). Also fit on both folds once as an in-sample REFERENCE, scored on both folds' pairs; it is labelled REFERENCE and is never reported as a test.
- Metrics per model, per horizon, per direction: n, MAE, signed bias (prediction minus actual), and the paired MAE difference gap = MAE(M0) - MAE(model) on the identical pairs (positive means the model is closer than hold-last) (sign fixed here).
- A model is called **better than hold-last** at a horizon only if the gap EXCEEDS 0.54 C in BOTH directions (strictly greater; 0.54 C is the margin already pre-registered for the thermal session). Otherwise the verdict for that horizon is exactly "no difference claimed". No verdict of "worse" is defined.
- M0, M1 and M2 are scored on the same pairs. The model sees the realised load after the origin and hold-last does not; this is a what-if with known load, not a forecast (section 12).

## 7. Memory gate (parameter-free)

Report the memory coefficient d and M2 as a result only if BOTH hold:
(i) the sign of d is the same in the R1-fit and the R2-fit of M2 (a d of exactly 0 has no sign and fails);
(ii) M2 has a lower held-out MAE than M1 in both directions at the majority of horizons (at least 4 of the 6; "lower" means strictly lower, no margin).
Otherwise the results note must say exactly: **"memory effect not identified"**, and shows no M2 number. The tool keeps M2 in its JSON for audit but prints it only when the gate passes. Reason to expect this: CPU and memory never ran together, only 2 of 6 memory holds follow a rest after a CPU hold, all six started above idle temperature, and each hold was only 90 s.

## 8. Identifiability disclosure (mandatory)

- Print the training SSE for every tau on the grid, for each M1 fit (R1, R2, both folds). For M2 the same table is printed only if the memory gate passes.
- Report T_ss at 100% CPU (and, for M2, at the median training-fold memory) for the three best tau values. If the largest difference between them exceeds 0.54 C (my reading of "materially", fixed here), say "tau and T_ss are not well identified".
- Holds are 90 s, likely shorter than tau, so a, b and tau trade off.

## 9. Extrapolation disclosure (mandatory on every output of the tool)

Every output (text report, JSON file, `predict_trajectory` result) carries: "EXTRAPOLATION: the highest temperature in the data is 70.908 C and nothing reached 75.0 C, so any statement about 75 C is an extrapolation beyond the observed range."

## 10. Anchors (must reproduce BEFORE any model number; any mismatch = STOP, the tool is not adapted)

- **Z1 data.** 762 temperature readings; (last - first) `measured_at_ms` = 2283.001 s; min 47.774, max 70.908, first 48.312, last 50.464.
- **Z2 hold-last MAE, all origins**, by the backtest tool's own functions (`score_series` then `aggregate` without split or boundaries, view "all origins", half "all"), to 4 decimals and n exactly: bucket 0-15 s 0.7494 (n 3064); 15-30 s 1.4899 (3754); 30-60 s 2.2915 (7409); 60-120 s 3.2170 (14431); 120-240 s 4.9160 (28215).
- **Z3 alignment.** Mean `cpu_utilization` over the readings with `measured_at_ms` in [phase_start, phase_end) of each CPU hold: expected 25.0 / 49.5 / 74.1 / 98.5 for cpu25 / cpu50 / cpu75 / cpu100; tolerance 3 percentage points per phase, in both repeats (8 phases) (window fixed here). A note on the label used when this anchor was set: 25.0 / 49.5 / 74.1 / 98.5 are the measured receiver means of repeat 1; the stimulus log's own `achieved_total_percent` for repeat 1 is different (49.89, 74.80, 99.77 for the last three).
- **Z4 origin counts.** Origins are all 762 temperature readings. Origins with at least L s of later data (last temperature reading time minus origin time >= L s, inclusive): L=300: 662, L=120: 722, L=240: 682; none of them has any reading >= 75.0 C within the following L s. (Strict "more than 300 s" would give 661; the tool uses ">=" and also prints the strict count.)
- **Z5 phase structure.** 29 phases (8 cpu, 6 mem, 15 idle) in this order: idle_start, cpu25_r1, rest_cpu25_r1, cpu50_r1, rest_cpu50_r1, cpu75_r1, rest_cpu75_r1, cpu100_r1, rest_cpu100_r1, mem100_r1, rest_mem100_r1, mem200_r1, rest_mem200_r1, mem300_r1, rest_mem300_r1, cpu25_r2, rest_cpu25_r2, cpu50_r2, rest_cpu50_r2, cpu75_r2, rest_cpu75_r2, cpu100_r2, rest_cpu100_r2, mem100_r2, rest_mem100_r2, mem200_r2, rest_mem200_r2, mem300_r2, rest_mem300_r2 (the rests are named rest_<previous hold>; "rest" in the instruction is shorthand).

## 11. Deliverables, forbidden claims, re-run rule

- Deliverables: this note (committed alone, frozen); the tool and its tests (committed together before the real run); `notes/_formula/fit_run1_2026-11-07.json` (git-ignored scratch); `notes/PI_FORMULA_RESULTS_2026-11-07.md` (committed alone).
- Forbidden claims: "validated"; that the Pi will or will not overheat; that memory raises temperature; any causal claim about the cooling carried over between phases; any claim about 75 C other than as an extrapolation.
- The tool runs on the real data once. A re-run is allowed only after a bug is demonstrated by a new failing test; the diff and the reason are then written in the results note. Never to improve a number. No threshold, grid, fold, horizon or margin is changed after seeing results.

## 12. Decisions fixed here, and open objections

Fixed here where the instruction was silent: R2 ends at the stimulus `end` record; closed fold spans; L(t) = latest reading at or before t and pairs skipped if undefined; nearest-reading ties go to the earlier reading; the model uses the actual elapsed time of a pair; equal weight per pair in the SSE; singular-matrix tolerance 1e-10 relative; gap = MAE(M0) - MAE(model); "materially" = more than 0.54 C; Z3 window [phase_start, phase_end); memory "typical" value = median of the training-fold memory readings.

Open objections (kept as written by the instruction; none substituted):
1. **End of the run.** I read "to the end of the run" as the stimulus `end` record, which is 85 ms after the last `phase_end`. The other reading is the last receiver reading, 239 s later, adding about 80 readings of an unprescribed idle tail with no counterpart in R1. I chose the first so the folds are made of stimulus phases only. If the second was meant, that is a new exploratory run, not an edit of this one.
2. **Not a forecast.** M1 and M2 see the load held after the origin; hold-last does not. Beating hold-last under this rule shows that load explains temperature changes within this run, not forecasting skill. A forecast would need the future load, which nobody knows.
3. **Held-forward CPU reading.** A `cpu_utilization` reading is a mean over the 3 s before its `measured_at_ms`; holding it forward lags the true load by about one reading (3 s). That is small against the smallest tau (10 s) but not against h = 15 s.
4. **Pooled least squares** weights long horizons more, since their residuals are larger. The origin temperature is a noisy, 0.54 C-quantised measurement used as a regressor, which biases a and b a little. Both are accepted as written; neither is corrected.
5. **Two folds are two repeats of one schedule in one session**; heat carried from one phase into the next is common to both, so the swap test is weaker than two independent runs.
6. **Memory identifiability** (section 7) and **tau at the grid edge** are likely; both are reported, not fixed.
