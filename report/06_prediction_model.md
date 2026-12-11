# 6 Temperature Prediction Model

The prediction was evaluated offline only. Live operation and the Ditto path are not tested; the evaluation is a replay of recorded logs. In the blind session the receiver ran in dry run, with no Ditto request. Writing a prediction into Ditto is a design only. Section 6.4 gives the details. <!-- src: NVR:927; FRZ:41; PTD:3 -->

Standing limits for this section. The work is exploratory, and the models are not validated. No p-values are computed. There is one board, one room and one sensor. The blind session is blind to the models and the schedule only. No electrical-draw measurement exists on this board. Every statement about data means "in these recorded sessions". <!-- src: SYN:3; VZERO:3; VONE:110; IRM:40; BRM:87; BRM:88 -->

## 6.1 Parameters

Inputs. Both models predict the temperature of the board from the measured temperature at the origin and from the CPU utilization in percent, held forward from each reading as a piecewise-constant load. A reading is one temperature value, about 3 s apart. Each model has one time constant, tau, in seconds. <!-- src: VZERO:9-10; VONE:23; VONE:32; SYN:25 -->

Form of v0. Model v0 is a first-order forced response with CPU only: `dT/dt = (T_ss - T) / tau`, with `T_ss = a + b * cpu%`. Here T is the temperature; T_ss is the steady temperature that the model approaches while the load stays the same; a is the intercept in C; b is the slope in C per percentage point of CPU utilization; and tau is the time constant. For a load that stays constant, the prediction h seconds after the origin is `T(origin) * exp(-h/tau) + (1 - exp(-h/tau)) * (a + b * cpu%)`. <!-- src: VZERO:9-10; VZERO:15-17 -->

Form of v1. Model v1 is candidate C1 of the v1 design: the form of v0, refitted, written as `T_hat = T0*exp(-dt/tau) + a*W + b*I_cpu(tau)`. Here T0 is the temperature at the origin, dt is the look-ahead in seconds, `W = 1 - exp(-dt/tau)`, and I_cpu is the exponentially weighted integral of the held CPU load over the look-ahead. It has three parameters, a, b and tau, and the constraint `b >= 0`. <!-- src: VONE:24; VONE:32; NVR:28 -->

Inputs not used. Memory utilization is not an input of v0: its memory coefficient is 0.0, and the fit it comes from records "memory effect not identified"; CPU and memory load never ran together in that run. v0 has no CPU frequency or governor input, and the v1 design states that v1 has no knowledge of the clock. The v1 design allowed a memory term only under a strict rule fixed in advance; C1 has CPU as its only load input. <!-- src: VZERO:18; VZERO:56-57; VONE:107; VONE:87; VONE:89; VONE:32 -->

The fitted values, as the evaluation read them from the pinned model files (neither is refitted there): <!-- src: NVR:23 -->

| Model | a (C) | b (C per percentage point) | tau (s) | Source line |
|---|---|---|---|---|
| v0 | 52.843075 | 0.160358 | 20.0 | <!-- src: NVR:27 --> |
| v1 (C1) | 52.159124 | 0.226064 | 60.0 | <!-- src: NVR:28 --> |

The freeze note of v0 gives its values with full digits: a 52.843074666732754, b 0.16035806613933715, tau 20.0 s, and T_ss at 100% CPU 68.87888128066646 C. <!-- src: VZERO:15-17; VZERO:19 -->

Envelope of v0. In run 1, the run v0 was fitted on, the temperature ranged from a minimum of 47.774 C to a maximum of 70.908 C, and nothing reached 75.0 C. The freeze note calls a model statement outside this range an extrapolation. <!-- src: VZERO:34; VZERO:36; VZERO:38 -->

Identification of v0. The freeze note records that tau and the plateau are not well identified. The three best tau values (20, 15 and 30 s) give a plateau at 100% CPU spread over about 1.15 C, more than the 0.54 C margin; the margin is about one sensor step of 0.538 C. The intercept a differed by 0.90 C between the two single-fold fits, one on each of the two training folds R1 and R2. T_ss at 100% CPU is 68.88 C, below the 70.908 C that the same run reached. <!-- src: VZERO:53; VZERO:55; VONE:26; VZERO:41 -->

## 6.2 Data collection

The data of the recorded sessions of Section 7.2 are these files: for run 1 and for Monday, the receiver log and the phases file of the session; for the Saturday trial set, the logger file and its events file; for the blind session, the receiver, stimulus and logger files. The sender's interval is `DEFAULT_INTERVAL_SEC = 3.0`; in run 1 the readings were spaced 2995 to 3005 ms apart. <!-- src: IRM:18-23; BRM:12-14; PRR:98; IRM:35 -->

Run 1, 2026-10-30. The receiver log held 762 sample records, all applied, in one session, with sequence numbers 0 to 761 contiguous, over a span of 2283.001 s. It held 762 temperature readings, from a first value of 48.312 C to a last of 50.464 C, with a minimum of 47.774 C and a maximum of 70.908 C, and 761 CPU readings from 0 to 100 percent; the first sample, seq 0, has no CPU reading. <!-- src: IRM:35; PRR:60-62; PRR:68-69; PRR:74 -->

The stimulus log of run 1 holds 29 phase starts and 29 phase ends, all completed, with total_s 1980, 4 workers on 4 CPUs; the 29 phases have the same names, order, kind, level and duration as the example schedule `pi/stimulus_schedule.example.json`. <!-- src: IRM:35; PRR:83-84; PRR:91 -->

In the four 90 s CPU holds of run 1 the mean CPU utilization was 24.981, 49.505, 74.052 and 98.462 percent in repeat 1, and 24.608, 48.599, 72.73 and 96.731 percent in repeat 2. Of the 151 readings at or above 60 C, 139 were at 1400000 kHz. <!-- src: VZERO:36; VZERO:39-40; VZERO:44-45 -->

Sensor step. The sensor step is the gap between neighbouring distinct temperature values. In run 1 the median gap between consecutive distinct sorted values was 0.538 C, and the smallest and the largest gap were both 0.538 C, over 44 distinct values; differences below one step cannot be seen. <!-- src: PRR:79; IRM:41; IRM:35 -->

The freeze note of v0 states its own limit in these words: "One Pi, one run, one phone-hotspot link." <!-- src: VZERO:58 -->

Roles of the sessions. A session is in-sample for a model if it is among the data the model was fitted on, and out-of-sample otherwise. The Saturday data were opened by the Phase 1 benchmark, and none of these three sessions is blind. <!-- src: IRM:31 -->

| Session | Hold-last | v0 | v1 | Source line |
|---|---|---|---|---|
| run 1 (2026-10-30) | reference | in-sample | in-sample | <!-- src: IRM:35 --> |
| Monday (2026-11-09, second attempt) | reference | out-of-sample | in-sample | <!-- src: IRM:36 --> |
| Saturday trial set (14 Nov) | reference | out-of-sample | out-of-sample | <!-- src: IRM:37 --> |

The model files of v0 and of v1 (candidate C1) were pinned by their hashes in the freeze note of the blind session, which was written before any data of that session existed. <!-- src: FRZ:3; FRZ:19-20 -->

## 6.3 Algorithm and training

Fitting of v0. Model v0 was fitted with the tool `scripts/fit_pi_thermal_formula.py` and its tests on run 1. Its values are the both-fold fit on 2856 pairs; the rules of that fit call it the in-sample reference fit, "never reported as a test". A pair is an origin reading and a later target reading of the same session. <!-- src: VZERO:11; VZERO:28-29; VONE:25 -->

Candidates of v1. The v1 design fixed four candidates before any fit: C1, first order with CPU only, the form of v0 refitted; C2, C1 plus memory; C3, C1 with a piecewise-linear steady state in CPU; and C4, two time constants with CPU as input. <!-- src: VONE:28; VONE:30; VONE:32-35 -->

Fitting of v1. The objective was the sum of squared errors of all training pairs, each pair with weight 1. For every value of tau on a fixed grid the coefficients were solved by least squares, and the grid value with the smallest sum was kept; ties went to the smaller tau. The grid has 16 values for C1, from 10 to 2400 s. A full-data fit with tau on the first or last grid value is flagged as an edge and is not eligible. There is no iterative optimiser, no random start and no seed. <!-- src: VONE:47-49; VONE:52-53 -->

Pairs for fitting and scoring. Every temperature reading is an origin. The horizon is the look-ahead in seconds; the horizons were 15, 30, 60, 120, 240 and 300 s, and the target is the reading nearest to the horizon within +/-1.5 s. Pairs never join two sessions. <!-- src: VONE:25 -->

Cross-validation. In cross-validation a fit is scored on data left out of that fit. The primary scheme was leave-one-phase-out with 44 folds: each fold trains on every pair whose interval does not intersect the held-out phase and scores that phase. A secondary scheme fits on one session's pairs and scores the other session, in both directions. <!-- src: VONE:57; VONE:59 -->

Primary metric. The primary metric, P_free, is the pooled free-run root-mean-square error over the 44 held-out phases. The root-mean-square error is the square root of the mean of the squared errors; free-run means each held-out phase is predicted from its measured first reading. <!-- src: VONE:65 -->

Selection rule. The winner is the simplest eligible candidate whose P_free is within 0.54 C of the best, in the order C1, C2, C3, C4. It is recommended as v1 only if its P_free is lower than v0's pooled 3.070 by more than 0.54 C, its free-run root-mean-square error above 69.0 C is not higher than v0's 5.757, and in each leave-one-session-out direction it is not more than 0.54 C above v0 on that session; otherwise v0 remains the model. <!-- src: VONE:82-84 -->

The evaluation in Section 8 uses as v1 the C1 parameters of the candidate file. The source map records that this file was checked by its hash; for this report I read its selection block. <!-- src: NVR:28; MAP:89; notes/PI_MODEL_V1_CANDIDATE_2026-11-14.json:20279-20287 -->

Acceptance. The candidate file states that C1 was the winner and was adopted under the acceptance rule against v0. Its selection block reads "adopted: C1 is recommended as the v1 candidate", and each acceptance check (a, b and c) is marked as passed. The same file describes itself as a candidate only and not validated, and states that v1 is not wired into the ask tool, the twin, the receiver or the data store. <!-- src: notes/PI_MODEL_V1_CANDIDATE_2026-11-14.json:20280-20281; notes/PI_MODEL_V1_CANDIDATE_2026-11-14.json:20287-20309; notes/PI_MODEL_V1_CANDIDATE_2026-11-14.json:2 -->

Run once. The v1 tool runs on the real data once. A re-run is allowed only after a bug is shown by a new failing test, and "Never to improve a number." <!-- src: VONE:118 -->

I did not read the code of the fitting tools line by line; this section follows the notes that describe them. This is listed as future work (Section 9). <!-- src: MAP:91 -->

How the models are scored. In the evaluations of Section 8 each model holds the CPU reading at the origin forward. The oracle variants are given the CPU realised in the interval; they use information not available at prediction time and are descriptive only. Neither forecasts the load. <!-- src: NVR:925; IRM:44 -->

Per-session fits. The C1 form was also fitted to each session separately (QW-3) and refitted with one session left out (QW-4), on the same grid of time constants and the same horizons. These fits change no existing model; nothing fitted there is saved or used elsewhere. Their results are in Sections 8.2 and 8.4. <!-- src: FRM:3; FRM:11; FRM:34 -->

## 6.4 Integration with the twin

The prediction was evaluated offline only. The evaluation note states: "Live operation and the Ditto path are not tested; this is a replay of recorded logs." In the blind session the receiver ran with `--dry-run`, with no Ditto request. Writing a prediction into Ditto is a design only: nothing was written to Ditto, and the writer script described in that design does not exist. <!-- src: NVR:927; FRZ:41; PTD:3 -->

The question tool. The model runs only in a question tool on the laptop, `scripts/ask_pi_twin.py`. It reads the receiver's log read-only, takes the newest complete sample record that has a temperature, uses the frozen v0, and prints a verdict. It uses no network, no Pi, no Ditto and no Grafana. If the state is older than its stale limit, 9 s by default, it prints that the state is stale and gives no verdict. <!-- src: scripts/ask_pi_twin.py:3-5,18-22 -->

Its prediction holds the load constant for the whole horizon, `T(t) = T_ss + (T_now - T_ss) * exp(-t / tau)` with `T_ss = a + b * cpu_future`, and has no memory term. No file in `twin/` or `pi/` refers to the model files. <!-- src: scripts/ask_pi_twin.py:25-27; MAP:92 -->

The design for storing predictions. The design note weighs options A, B and C. Option A is a separate answers log, already implemented in the question tool (`--answer-log`); nothing touches Ditto, and Grafana cannot show the answer. Option B is a small writer script, run once by a person, that would write one feature, `pi_prediction`, with a PATCH request; it is not written. Option C extends the Thing type and is forbidden by a standing instruction. The note recommends A now and B later, only if the professor asks for the value in the twin and only after a person has reviewed the script. <!-- src: PTD:29; PTD:31; PTD:35; PTD:39; PTD:43 -->

The predictor inside the twin. The only predictor inside `twin/` is a different one: `twin/predictor.py`, a per-feature linear-trend extrapolation over a node's own recent history. `twin/failure_detector.py` calls it and prints the predicted values; nothing in that module or its caller writes anything back to Ditto. It does not cover `pi_0`. <!-- src: twin/predictor.py:4-5; twin/predictor.py:18-19; twin/failure_detector.py:171-178; MAP:224 -->

A model integrated into the twin, with predictions written into Ditto and used live, is listed as future work (Section 9). <!-- src: PTD:3; MAP:92 -->
