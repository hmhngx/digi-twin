# PI THERMAL SESSION - RULES FIXED BEFORE THE RUN (written 2026-10-31)

**No new-session data exists yet.** This note is written before the session is run. Everything below is fixed now; nothing may be changed after any number from the new session has been seen. The only data that exists is the 30 Oct run (Pi prediction run 1), which was used only to size the schedule (section 10), never to set a threshold or a method. Amended before the run (A1 to A6): the old and the new text of every change are in the Amendments section at the end.

An observation, not a validation. One Pi, one session, one room, one link. Nothing here explains a number.

## 0. Status and inputs

- Written: 2026-10-31. Not run. The Pi, SSH, the firewall, the receiver, the cluster and the twin were not touched; no existing file was changed; nothing in `notes/_pi_runs/` was written; nothing was committed.
- Relayed by the student from the professor, not in any file: (1) "overheat" = 75 C; (2) a model that uses CPU load and memory held (resident) to compute temperature is allowed for now (the professor's own wording, as relayed, is quoted in A6); (3) forecast horizons up to 300 s are fine; (4) predicted values are never written into the twin's features; they are kept in a separate log.
- Written against these file versions (SHA-256):
  - `pi/stimulus.py` `78b4da796cab8543cfb869acb774f371b333fdf160f4a0e76a1d705696a7ebb8` (unchanged; tracked by git)
  - `twin/predictor.py` `c54351b5e22e92d04ab3e2afdbc85c7f7ef25073512123970cfb11f48f9b7c78` (same as in the results note of run 1)
  - `pi/stimulus_schedule.example.json` `db9cad8c0fca6eec0c779ea4cf363fd321c2b8d65790c78bc23a00c31610b989`
  - `pi/stimulus_schedule.thermal_cpu.json` `39c805a6e404930771f52cec09b6dad7fce04891460a645da80cf72a24d9341e`
  - `pi/stimulus_schedule.thermal_mem.json` `3cc12f1649380921c05dc25d5354e22ed034fe945c8e0f122e59b8364a09a376`
  - `notes/PI_PREDICTION_RULES_2026-10-29.md` `71bab657c85c34dc30ca1d675812377c514c088bf9896d897eeb702dacabbee2`
  - `notes/PI_PREDICTION_RESULTS_2026-10-30.md` `7b807dbf6b8eb88d5f7322debe85b9f8a7d2f6bee3bad81602234ee3ecf1722f`
  - `notes/PI_THERMAL_FACTS_2026-10-30.md` `7c8b634bbbf60cec11c6d9f6fca2b1b2272b1304f884a4e791a3dfda61b1efb6`
- Checked by `tests/test_thermal_schedules.py`: both schedule files parse with the project's own `parse_schedule`, the durations add up, the files are aligned, and the table in section 3 equals the files.

## 1. Questions

- **Q1 (forecast).** At a moment in the session, does a method that sees only the readings so far warn that a real `cpu_temperature_c` reading of 75 C or more will arrive within the next 300 s?
- **Q2 (what-if).** If the CPU were held at x percent and memory at y percent for 300 s, what temperature would the Pi reach, and does a model that uses x and y get it right? (A4: as scored, x and y are the measured means of the same hold whose end temperature is predicted; see section 7.)
- Behind both: does the Pi reach 75 C in this session, and how do CPU load and memory held (resident) relate to the temperature?

## 2. Fixed definitions

- Feature: `cpu_temperature_c`, the SoC sensor, from the receiver log of the session. Also read: `cpu_utilization` and `memory_utilization` (percent). `cpu_frequency_khz` is not used.
- Time axis: each reading at its own `measured_at_ms` (the Pi clock), as in run 1. A reading is real if its entry exists, its value is a finite number and its `measured_at_ms` is an integer.
- **Overheat = `cpu_temperature_c` >= 75.0 C.** Compared on the unrounded value; a reading of exactly 75.0 counts.
- Bucket edges are left-closed, right-open: [a,b). The last bucket of a list is closed at its upper end. Lead-time and time-to-onset buckets (seconds): [0,60) [60,120) [120,180) [180,240) [240,300].
- Tie margin: 0.54 C (about one sensor step; the observed step in run 1 is 0.538 C). A difference is a tie unless it is strictly greater than 0.54 C after rounding to 9 decimals.
- Episode (independent episode): the readings >= 75.0 C taken in time order. The first starts episode 1. A later reading >= 75.0 starts a new episode only if BOTH hold: more than 300 s have passed since the previous reading >= 75.0, AND at least one reading strictly below 74.46 C (75.0 minus the tie margin) lies between them. Otherwise it belongs to the current episode. The onset of an episode is its first reading >= 75.0. Origins whose 300 s windows overlap share their events, so the number of independent episodes, not the number of origins, is the size of the evidence.
- Joint window of a phase (section 4): defined from the two stimulus logs. Segment: the joint window of one hold or one rest.
- Group: a hold together with the rest that follows it (h00 has no rest). Training and test are split by group (section 7).

## 3. The schedule (timeline of every CPU x memory combination)

Two files, run by two instances of `pi/stimulus.py` started within a few seconds of each other:

- `pi/stimulus_schedule.thermal_cpu.json`: cpu and idle phases only. CPU level = percent per worker, 4 workers pinned one per core, so the percent of total capacity on the 4-core Pi.
- `pi/stimulus_schedule.thermal_mem.json`: mem and idle phases only. Memory level = MiB held resident.

Same phase names, same order, same durations, same start offset (the first phase of both is the 300 s idle start `h00_c0_m0`). A combination with CPU 0 is an `idle` phase in the CPU file; a combination with memory 0 is an `idle` phase in the memory file. Every phase is marked `fixed`, so a `--shuffle-seed` cannot reorder either file. Every rest is idle in both files.

Design, fixed now:
- 5 CPU levels (0, 25, 50, 75, 100) x 3 memory levels (0, 200, 400 MiB) = 15 holds, each exactly once. The first of the 15 is the idle start (0, 0).
- Hold 300 s (equal to the forecast horizon). Rest after each hold 120 s, except the rest after the last hold, 300 s. Total 6360 s = 106 min, under the 7200 s hard cap of `pi/stimulus.py`.
- CPU level ascending, so that an early stop of the CPU instance (80 C guard) loses only the hotter holds. Inside each CPU group the memory order is rotated (25: 0, 200, 400; 50: 200, 400, 0; 75: 400, 0, 200) so that no memory level is always first or last; this lessens, and does not remove, the confusion of memory with the heat left over from the previous hold. Groups 0 and 100 are ascending.
- **The hottest hold is last: h14, 100 % CPU and 400 MiB.** "Hottest" is by design (highest CPU, highest memory, latest, warmest start). Whether it is the hottest is a result, not an assumption.
- The 300 s rest after h14 is there so that every origin inside h14 has its full 300 s lookahead.
- Memory: 400 MiB is the largest level. The largest request the 200 MiB reserve allows, at the lowest MemAvailable seen in run 1 (714868 KiB, phase `mem200_r2` in the run-1 stimulus log), is 698.1 - 200 = 498.1 MiB; 400 MiB leaves about 98 MiB of slack against a lower MemAvailable. Expected `memory_utilization` while holding 400 MiB: about 67 % (linear from run 1: +11.3 percentage points per 100 MiB over a baseline near 22 %; not verified).

| hold | CPU % | memory MiB | hold start s | hold end s | rest after s | split |
|---|---:|---:|---:|---:|---:|---|
| h00_c0_m0 | 0 | 0 | 0 | 300 | 0 | train |
| h01_c0_m200 | 0 | 200 | 300 | 600 | 120 | train |
| h02_c0_m400 | 0 | 400 | 720 | 1020 | 120 | train |
| h03_c25_m0 | 25 | 0 | 1140 | 1440 | 120 | train |
| h04_c25_m200 | 25 | 200 | 1560 | 1860 | 120 | train |
| h05_c25_m400 | 25 | 400 | 1980 | 2280 | 120 | train |
| h06_c50_m200 | 50 | 200 | 2400 | 2700 | 120 | train |
| h07_c50_m400 | 50 | 400 | 2820 | 3120 | 120 | train |
| h08_c50_m0 | 50 | 0 | 3240 | 3540 | 120 | train |
| h09_c75_m400 | 75 | 400 | 3660 | 3960 | 120 | train |
| h10_c75_m0 | 75 | 0 | 4080 | 4380 | 120 | train |
| h11_c75_m200 | 75 | 200 | 4500 | 4800 | 120 | train |
| h12_c100_m0 | 100 | 0 | 4920 | 5220 | 120 | train |
| h13_c100_m200 | 100 | 200 | 5340 | 5640 | 120 | test |
| h14_c100_m400 | 100 | 400 | 5760 | 6060 | 300 | test |

Times are nominal seconds after the start of the CPU instance. Rests are the phases `rest_h01` ... `rest_h14` (named after the hold they follow). Laptop `--print-plan` of both files: 29 phases, total 6360 s (106.0 min), exit 0; the memory check is "unavailable here" on the laptop and the CPU line prints the laptop's CPU count, not the Pi's.

## 4. Two instances: what the analysis assumes and how it tolerates the start gap

Read from `pi/stimulus.py` (never run with two instances; the Pi behaviour is NOT verified):
- The instances share nothing: no lock, no pid file, no shared log. Each needs its own `--out` (`pi/stimulus.py:617-631`; the file is created exclusively and never overwritten).
- The memory instance has no cpu phase, so it makes no worker pool (`:537-538`), reads no temperature (`:452`, `:511`) and has no thermal guard; its start event nevertheless records `max_temp_c` 80.0 (`:544`). The guard of the CPU instance reads the temperature about once a second only during its own cpu phases and stops its own run at 80 C (`:470-479`, `:511`).
- If the CPU instance ends on the 80 C stop (`:477`, `:547-552`, `:562`), the memory instance does not notice and goes on to the end of its schedule. A mem phase refused by the reserve check (`:484-490`) stops only the memory instance.
- A mem phase lasts its `duration_s` PLUS the allocation time (the hold starts after the allocation, `:49-50`, `:505-511`); in run 1 that was 0.20 s (100 MiB), 0.37 s (200 MiB), 0.55 s (300 MiB). The memory instance therefore drifts later than the CPU instance by about 0.4 s (200 MiB) or 0.7 s (400 MiB, extrapolated) per mem hold: about 5.5 s over the 10 mem holds, on top of the start gap.

Rules, fixed now:
1. All times come from the two stimulus logs and the receiver log, all on the Pi clock. The nominal table in section 3 is not used for any computation except to name phases.
2. For each phase name present in both logs: CPU log start `s_c`, end `e_c`; memory log start `s_m`, end `e_m`, and `a_m` = `mem_alloc_wall_s` of the memory log's `phase_end` (0 if absent). **Joint window** = [max(s_c, s_m + a_m), min(e_c, e_m)).
3. A phase is **joint-valid** only if it has start and end in both logs, both `phase_end` statuses are `completed`, and the joint window is at least `duration_s` minus 15 s long. Otherwise it is listed with the reason and used nowhere: not for training, not for Q2.
4. The start gap `s_m - s_c` of every phase and its change from phase to phase are printed. A first-phase gap above 15 s makes the whole session "misaligned"; it is then reported and Q2 is not scored.
5. Loads are taken only from readings with `measured_at_ms` in [joint start + 6 s, joint end): two reading windows (each reading averages 3 s) after the later of the two starts, so no reading mixes the previous phase.
6. If the CPU log ends with a reason other than `completed` (for example `thermal-limit`), every phase from the interrupted one on is not joint-valid, even if the memory log shows it as completed. The interrupted hold's readings still count for Q1 and for "was 75 C reached".
7. Q1 uses the schedule for one thing only: the cut between training and test origins, taken from the CPU log (section 7). A few seconds of start gap cannot change which origin is on which side except for origins within those seconds of the cut; this is accepted.
8. What the operator should do (not required for the analysis): start the CPU instance first and the memory instance at once after, in two ordinary SSH windows (A5: the Pi has no tmux and nothing in these rules depends on one; the code installs a SIGHUP handler even under `nohup`, `:645-646`, so `nohup` does not protect against a dropped session; this is read from the code, not tested).

## 5. Methods

All use only real readings with `measured_at_ms` at or before the origin. Origins: every `cpu_temperature_c` reading from the 10th on, including the origin's own reading in the history (as run 1). A scored origin has its full lookahead: origin time + 300 s is at or before the last temperature reading of the receiver log. Other origins are counted and not scored.

Forecast grid: h = 3, 6, ..., 300 s (100 points). Each method gives a predicted temperature T_hat(h) for each h. **Alarm** = the largest T_hat(h) over the grid is >= 75.0 C.

- **A, hold-last:** T_hat(h) = T_o for every h. Alarm iff T_o >= 75.0.
- **B, the existing predictor:** `twin/predictor.py`, unmodified, called as in run 1: `predict(history, now, node_id)` with `history` = the last 10 real temperature readings as `[(t_seconds, {"cpu_temperature_c": value})]`, `now` = origin time + h, and the same fixed node id string as run 1. Alarm iff the largest returned value >= 75.0. No clamp applies to this feature name (run 1 result note).
- **C, load-aware model (a HYPOTHESIS to test, not a fact).** First-order response toward a steady-state temperature that is linear in the load; the current load is assumed to persist over the horizon:

```
c, m   = cpu_utilization (%), memory_utilization (%) of the origin's own sample
T_ss   = a + b*c + d*m
T_hat(h) = T_ss + (T_o - T_ss) * exp(-h / tau)          h in seconds
```

  The four numbers (a, b, d, tau) are fitted only on the training segments, by least squares (A1: the all-training fit is made once and serves the test origins and the test holds; each training origin and each training hold is scored with the fit that leaves out its own group, see sections 6 and 7):

```
G = (10, 15, 20, 30, 45, 60, 90, 120, 180, 240, 360, 480, 720, 1080, 1620, 2400)   seconds
pairs = every (o, k) of two real readings inside the same training segment, both samples carrying all three
        features, origin o at least 6 s after the segment start, 0 < t_k - t_o <= 300 s
for each tau in G:
    for each pair:  h = t_k - t_o,  phi = exp(-h/tau),  y = T_k - phi*T_o,  z = (1 - phi) * (1, c_o, m_o)
    (a, b, d) = ordinary least squares of y on z, with no other intercept (3x3 normal equations)
    SSE(tau)  = sum over pairs of (y - z.(a, b, d))^2
tau* = the tau in G with the smallest SSE (ties: the smaller tau);  (a, b, d) = the solution at tau*
```

  A singular normal matrix makes that tau unusable; if none is usable the model is reported "not fitted" and is left out. If tau* is the first or last value of G it is reported as "at the edge of the grid". The fit is not regularized, not clamped, and uses no data outside the training segments. For Q1 training origins and for Q2 training holds the model is refitted with the origin's or hold's own group removed (sections 6 and 7); the same 13 leave-one-group-out fits serve both (A1).

## 6. Q1: the forecast

Event at an origin o: some real temperature reading k with t_o < t_k <= t_o + 300 s has T_k >= 75.0.

For each method, in each of four cells, count (origin level): **hits** (alarm, event), **misses** (no alarm, event), **false alarms** (alarm, no event), **correct negatives** (no alarm, no event). The four cells: {test origins, training origins} x {all scored origins, only origins whose own reading is < 75.0}. The test cut is in section 7. The primary cell is test origins with own reading < 75.0 (the origins where the latest reading does not already show the event); the other three are shown beside it. For method C a training origin is scored with the fit that leaves out the origin's own group (leave-one-group-out, as in section 7), so the training cells are not in-sample; a test origin is scored with the all-training fit (A1). The group of an origin is the group of the phase of the CPU stimulus log that contains the origin's time (from that phase's `phase_start` to the next `phase_start`; for the last phase started, to the `end` event). An origin outside every phase (before the first `phase_start`, or after the `end` event) has no group of its own: method C scores it with the all-training fit, it stays in the training cells, and its number is printed as ungrouped (A1). If the CPU instance does not complete, see section 7 (A2).

Per episode (section 2), for each method: **caught** if the method alarms at the last origin before the onset; its **lead time** is the onset time minus the time of the first origin of the unbroken run of alarmed origins that ends at that last origin, capped at 300 s (origins earlier than onset - 300 s are not looked at). An episode not caught has no lead time. Also printed: onset time, peak, which hold it started in, and for each of the five time-to-onset buckets how many origins of the 300 s before onset each method alarmed at.

Reported: the number of independent episodes in each view, the number of origins and of scored origins, and (for method C) the origins left out because a sample lacks a load feature. **No winner is declared for Q1.** The counts are shown side by side; with so few independent episodes (possibly none) a ranking would claim more than the data holds. No method can foresee a change of load: none of A, B or C reads the schedule, and C assumes that the load of the origin's own sample persists over the horizon. A miss at a load step is therefore expected for A, B and C alike and is not evidence against C (A3).

## 7. Q2: the what-if, and the split

**Split by group, fixed now.** Training groups: h00 to h12 (the idle start and groups h01-h12, each a hold with its rest). Test groups: h13 and h14. Rationale: the test groups are the last two in time (the fit never sees the future) and the two holds where the Pi is hottest by design; h12 (100 %, 0 MiB) is in training so that the fit has seen 100 % CPU, and the test holds differ in memory (200 and 400 MiB). The test region for Q1 begins at the `phase_start` of `h13_c100_m200` in the CPU stimulus log. If h13 never starts, the test region is empty and is reported as such; the split is not reassigned.

**If the CPU instance does not complete (A2).** If the CPU instance ends on the 80 C stop (end reason `thermal-limit`) or in any other way than `completed` (a signal, a refused phase, an error), the split is not reassigned: the test region is whatever part of h13, h14 and their rests was started, and the primary Q1 cell is reported empty or partial as it is, with its number of origins. The leave-one-group-out training cells (A1) are reported beside it as secondary evidence and are labelled so. No hold is re-run, and no threshold, level, split, method or definition is changed to get events. Interrupted holds: in Q1 their readings count like any other (their origins are scored when they have their lookahead, their readings can be events, and they count for "was 75 reached"); in Q2 a hold that did not end `completed` in both logs is not joint-valid (section 4, rules 3 and 6), is listed with the reason, is not scored and is used in no fit. A set of holds with no joint-valid hold is "not available" (below).

For each joint-valid hold j (both logs `completed`):
- Joint window [J_start, J_end). `x_j`, `y_j` = the mean `cpu_utilization` and `memory_utilization` of the readings in [J_start + 6 s, J_end). The nominal labels (CPU %, MiB) are the names of the combination; the measured means are the inputs of method C. (A4) Because x_j and y_j are measured in the same hold whose T_end is predicted, Q2 checks the model on this session's holds: it is not a free what-if. No load that was not held is asked about, and a load that was not reached as named is used as it was measured.
- `T0` = the first temperature reading at or after J_start; `T_end` = the last temperature reading before J_end; H_j = t(T_end) - t(T0), at most 300 s.
- **Real:** `T_end`, the highest reading in the window, and **reached 75** = any reading in [J_start, J_end) >= 75.0 (also shown: `T_end` >= 75.0).
- **Predictions of T_end** (A, B, C): A = T0. B = `predict` on the 10 readings up to and including T0, `now` = t(T_end) in seconds. C = T_ss(x_j, y_j) + (T0 - T_ss) * exp(-H_j / tau). Predicted-reach = max(T0, predicted T_end) >= 75.0.
- C is fitted on the training segments of every group except the group of hold j (leave-one-group-out) when j is a training hold, and on all training segments when j is a test hold. "Fitted on other phases" means this. The Q1 training origins use the same fits (A1).
- Error = predicted - real, in C (signed), and its absolute value.

Decision rules (fixed): at one hold, method X beats Y if |error of Y| - |error of X| is strictly greater than 0.54 C. Over a set of holds, X beats Y if (i) the mean absolute error of Y minus that of X is strictly greater than 0.54 C AND (ii) X has the smaller absolute error at a strict majority of the holds of the set (equal absolute errors count for neither). Three sets: the leave-one-out holds (training, h00-h12), the held-out holds (test, h13-h14), and all of them pooled. **X beats Y overall only if it does in all three sets**; otherwise "no clear winner" for that pair. A method wins only if it beats both others overall. A set with no joint-valid hold is "not available" and then X cannot beat Y overall. No confidence interval or significance test is computed; with at most 15 holds none would mean much.

Also printed: a table of all 15 holds (T0, T_end, highest reading, reached 75, x_j, y_j, the three predictions and errors); the fitted (a, b, d, tau) of the all-training fit with its number of pairs and SSE, and the 13 leave-one-group-out fits; the mean absolute errors of each set.

**Memory.** A relation between memory held (resident) and temperature is stated only if, for all five CPU levels (0, 25, 50, 75, 100), `T_end` of the 400 MiB hold minus `T_end` of the 0 MiB hold has the same sign and an absolute value greater than 0.54 C in all five pairs (h02 and h00, h05 and h03, h07 and h08, h09 and h10, h14 and h12). Otherwise the note on the result says: "no relation between memory held (resident) and temperature is shown by this session". Even when it is stated, it is an association inside this session; the rotation of the memory order lessens, and does not remove, the carry-over of heat from the previous hold. The fitted coefficient d is printed and not interpreted.

## 8. Other things reported (descriptive)

- Highest reading of the session, when, in which hold or rest, and 75.0 minus it if it is below 75.0.
- Readings >= 70.0, >= 75.0 and >= 80.0 C, with the estimated minutes (readings times the median spacing, an estimate, as in the thermal facts note).
- Stimulus facts from the logs: `achieved_total_percent`, `worker_duty`, `mem_alloc_wall_s`, `mem_available_kib_at_start`, `vmrss_kib_mid`, `pinned_cpus`, `n_cpus`, every `warning` and `phase_refused`, and the `end` reason of each instance.
- Run problems as in line 25 of the run-1 rules: a gap over 10 s between messages, a thermal-guard stop (80 C), a throttled value showing under-voltage (0x1 or 0x10000), a dropped connection; plus: a start gap, a refused mem phase, one instance ending before the other.

## 9. If 75 C is never reached

- The answer to "does the Pi reach 75 C" is reported as: "No reading reached 75.0 C in this session; the highest was X C (Y C below), in <phase>, with this schedule, this starting temperature and this room".
- Q1 has no event: hits and misses are 0 for every method and every cell, episodes 0, no lead times. What remains is false alarms and correct negatives per method, and the highest value any method's forecast reached. The note then says Q1 could not test whether a method warns in time, only whether it stays quiet.
- Q2 is still scored for T_end; "reached 75" is "no" for every hold, and a method that predicts a reach at some hold has made a false prediction there, reported as such.
- The session's data are not used to move the 75 C threshold, to run more holds, or to lower the threshold "to get an event".

## 10. Sizing: what run 1 shows, and the assumptions it forces

Run 1 (30 Oct): one run, one device, 90 s load phases, 30 s rests, phone hotspot. The numbers are descriptive, computed from the receiver log and the stimulus log of run 1 (`notes/_pi_runs/receiver_20261030T051323Z.jsonl`, `notes/_pi_runs/stimulus_pred1.jsonl`) by a scratch script outside the repository. The sensor moves in steps of 0.538 C and a reading is one instant every 3 s.

Rise in the load phases (from the first reading of the phase; the second repetition starts warmer):

| phase | start C | rise in first 30 s, C | rate first 30 s, C/s | rate last 30 s, C/s | total rise in 90 s, C |
|---|---:|---:|---:|---:|---:|
| cpu25_r1 | 49.388 | 1.076 | 0.036 | 0.000 | 2.152 |
| cpu50_r1 | 52.078 | 6.994 | 0.233 | 0.000 | 6.994 |
| cpu75_r1 | 56.382 | 5.380 | 0.179 | 0.036 | 8.070 |
| cpu100_r1 | 59.072 | 7.532 | 0.251 | 0.036 | 10.760 |
| cpu25_r2 | 51.002 | 2.152 | 0.072 | 0.018 | 2.690 |
| cpu50_r2 | 51.540 | 7.532 | 0.251 | 0.000 | 8.608 |
| cpu75_r2 | 53.692 | 8.608 | 0.287 | 0.054 | 11.298 |
| cpu100_r2 | 56.920 | 10.760 | 0.359 | 0.036 | 13.450 |

Fall in the 30 s rests (27 s between the first and last reading; first 15 s, last 15 s; negative = falling):

| rest after | start C | end C | fall, C | rate first 15 s, C/s | rate last 15 s, C/s |
|---|---:|---:|---:|---:|---:|
| 100 % (r1 / r2) | 66.604 / 70.908 | 57.996 / 59.072 | 8.608 / 11.836 | -0.502 / -0.681 | -0.090 / -0.135 |
| 75 % (r1 / r2) | 62.300 / 64.452 | 54.768 / 56.382 | 7.532 / 8.070 | -0.359 / -0.466 | -0.179 / -0.090 |
| 50 % (r1 / r2) | 57.996 / 60.148 | 53.154 / 53.692 | 4.842 / 6.456 | -0.251 / -0.359 | -0.090 / -0.090 |
| 25 % (r1 / r2) | 51.540 / 53.692 | 49.388 / 51.540 | 2.152 / 2.152 | -0.108 / -0.144 | -0.045 / 0.000 |

Return to the idle start: the idle start of run 1 ended at 48.312 C (its last reading; the 300 s idle phase ranged 47.774 to 49.388 C); within one sensor step means <= 48.850 C. **No reading at or below 48.850 C occurs after the first load phase began.** After the last 100 % phase the series passed 59.1 C at +30 s, 54.8 C at +120 s, 52.6 C at +240 s and 50.464 C at +480 s, and stayed at 50.464 C until the end of the log, about 630 s after the end of that 100 % phase (238.7 s after the last phase): 2.152 C (four sensor steps) above the idle start, still not back. That stretch was not strictly idle: after the first 30 s it was memory phases and rests, with a mean cpu_utilization of 0.35 to 0.53 % per phase.

What this forces:
- **Hold 300 s.** In 90 s, 70 % (r1) and 80 % (r2) of the rise at 100 % came in the first 30 s, but the last 30 s still rose 0.036 C/s in both, about one sensor step per 15 s, so 90 s is not a steady state and the data cannot say when one is reached. ASSUMPTION: 300 s is long enough for a slower part to show and equals the 300 s horizon; it is NOT known to settle. The end-of-hold value is "the temperature after 300 s", not a steady state.
- **Rest 120 s.** The fast part of a fall (5 to 12 C) happens in the first 30 s; after 120 s the Pi was still 5.9 C (r1) and 6.5 C (r2) above the idle start. The data show that no rest of a few minutes returns the Pi to its starting temperature. ASSUMPTION: 120 s removes the fast part and leaves a carry-over; therefore every hold starts at a different temperature, method C starts from the real start temperature, and the CPU order is ascending. Not verified that 120 s is enough for anything.
- **Does 75 C get reached?** Run 1 peaked at 70.908 C (cpu100_r2, 90 s). Nothing in run 1 says whether 300 s at 100 % reaches 75 C. This is the thing the session tests.
- **Risk.** If the Pi reaches 80 C the CPU instance stops by design (guard) and the later aligned phases are lost; the hottest holds are last for this reason.

## 11. Not claimed

- No cause: not the heat sink, case, ambient temperature, power supply, clock speed, throttling, nor the room.
- Nothing about another Pi, another room, another link, another day, or the twin's accuracy.
- Nothing about memory held (resident) unless the test of section 7 passes. The stimulus only HOLDS resident memory (one write per page, then idle); it does not exercise memory traffic, so "memory held (resident)" is not memory activity and nothing here is about memory traffic (A6).
- No steady-state temperature: a 300 s end-of-hold value is not one.
- No validation of method C; it is a hypothesis scored on at most 15 holds and a few episodes.
- No significance test or confidence interval.

## 12. Nothing predicted is written to the twin

No forecast or what-if value from A, B or C is written to Ditto, Influx, Grafana, the receiver or any twin feature, now or by the scorer later. The scorer, to be written and frozen before the data, will open the receiver log and the two stimulus logs for reading, import only `twin/predictor.py` from the repository, contain no network or subprocess code, and write one result file of its own, created exclusively, outside the twin. Forecasts are scored only against real readings that arrive later. A prediction is never used to test the twin.

## 13. Run notes for the student (the session is NOT run by this work)

- Start the sender and receiver as in run 1 at least 60 s before the stimulus, and keep them running until at least 5 minutes after the last phase of the longer instance ends.
- Start the CPU instance first, then the memory instance within a few seconds. Each with its own `--out` name; do not use the default name (two starts in the same second would collide and the second would be refused).
- If one instance stops, stop the other; a half-aligned session is reported, not repaired.
- Do not edit this note, the two schedule files or `tests/test_thermal_schedules.py` after the session starts.

## Amendments

Made on 2026-10-31, about 16:27 UTC (12:27 local, UTC-4), **before any new-session data exists. No new-session data exists**: no receiver log, stimulus log or sender log of the thermal session has been created, opened or listed by this work. The only data that exists is the 30 Oct run (run 1), used only for sizing (section 10). The body above was edited in place at the spots marked (A1) to (A6); this section records the old and the new text of each change.

File hash (SHA-256):
- before these amendments: `b05e699aab2905606c10e765c1790c35551d5d23093d8032a00ef34879ed019c`;
- after: a file cannot contain its own hash, so the new hash is not written here. It is in the hash table of `notes/PI_THERMAL_SESSION_RUNBOOK_2026-10-31.md` and in the report of this work, computed after the last edit.

The student's answers of 2026-10-31 to six questions, kept without any change of text: holds of 300 s, rests of 120 s, 106 min in all (1); top memory level 400 MiB (2); the fit uses this session's data only, and run 1 is not used for fitting (4; section 5 already says the fit uses no data outside the training segments of the session); h13 and h14 stay the primary test cut, plus the changes below (5). Answer 3 (memory is held, not used) keeps the stimulus as it is and changes a wording (A6). Answer 6 (the student starts the two instances by hand) is in the runbook. The thresholds (75.0 C, 0.54 C), the horizon grid, methods A and B, the two real schedule files and the table of section 3 are not changed.

New files that go with these amendments: `pi/stimulus_schedule.thermal_rehearsal_cpu.json` and `pi/stimulus_schedule.thermal_rehearsal_mem.json` (a two-minute rehearsal of the pair; their data are never used for any result), `notes/PI_THERMAL_SESSION_RUNBOOK_2026-10-31.md`, `tests/test_thermal_rehearsal_schedules.py`.

### A1. Q1: method C for training origins is fitted leave-one-group-out

Old text (three places):
> Section 5: "The four numbers (a, b, d, tau) are fitted once, only on the training segments, by least squares:"
> Section 5, last sentence of the method C paragraph: "For Q2 the model is refitted with the left-out group removed (section 7)."
> Section 6: "Training-origin cells are labelled in-sample for method C."

New text:
> Section 5: "The four numbers (a, b, d, tau) are fitted only on the training segments, by least squares (A1: the all-training fit is made once and serves the test origins and the test holds; each training origin and each training hold is scored with the fit that leaves out its own group, see sections 6 and 7):"
> Section 5: "For Q1 training origins and for Q2 training holds the model is refitted with the origin's or hold's own group removed (sections 6 and 7); the same 13 leave-one-group-out fits serve both (A1)."
> Section 6: "For method C a training origin is scored with the fit that leaves out the origin's own group (leave-one-group-out, as in section 7), so the training cells are not in-sample; a test origin is scored with the all-training fit (A1). The group of an origin is the group of the phase of the CPU stimulus log that contains the origin's time (from that phase's `phase_start` to the next `phase_start`; for the last phase started, to the `end` event). An origin outside every phase (before the first `phase_start`, or after the `end` event) has no group of its own: method C scores it with the all-training fit, it stays in the training cells, and its number is printed as ungrouped (A1). If the CPU instance does not complete, see section 7 (A2)."
> Section 7 (after the sentence on leave-one-group-out): "The Q1 training origins use the same fits (A1)."

Time: 2026-10-31, about 16:27 UTC (12:27 local, UTC-4).

### A2. If the CPU instance ends on the 80 C stop or in any other way than completed

Old text: none. Section 7 said only "If h13 never starts, the test region is empty and is reported as such; the split is not reassigned.", and section 4 rule 6 said that the interrupted hold's readings still count for Q1 and for "was 75 C reached". Nothing said what is reported for Q1 and Q2 when the CPU instance ends early.

New text (a paragraph added to section 7, after the split paragraph):
> "**If the CPU instance does not complete (A2).** If the CPU instance ends on the 80 C stop (end reason `thermal-limit`) or in any other way than `completed` (a signal, a refused phase, an error), the split is not reassigned: the test region is whatever part of h13, h14 and their rests was started, and the primary Q1 cell is reported empty or partial as it is, with its number of origins. The leave-one-group-out training cells (A1) are reported beside it as secondary evidence and are labelled so. No hold is re-run, and no threshold, level, split, method or definition is changed to get events. Interrupted holds: in Q1 their readings count like any other (their origins are scored when they have their lookahead, their readings can be events, and they count for "was 75 reached"); in Q2 a hold that did not end `completed` in both logs is not joint-valid (section 4, rules 3 and 6), is listed with the reason, is not scored and is used in no fit. A set of holds with no joint-valid hold is "not available" (below)."

Time: 2026-10-31, about 16:27 UTC (12:27 local, UTC-4).

### A3. A change of load cannot be foreseen

Old text: none (the sentence is new). Section 6 ended: "... a ranking would claim more than the data holds."

New text (added at the end of that paragraph):
> "No method can foresee a change of load: none of A, B or C reads the schedule, and C assumes that the load of the origin's own sample persists over the horizon. A miss at a load step is therefore expected for A, B and C alike and is not evidence against C (A3)."

Time: 2026-10-31, about 16:27 UTC (12:27 local, UTC-4).

### A4. Q2 checks the model on this session's holds

Old text:
> Section 1: "... and does a model that uses x and y get it right?"
> Section 7: "... the measured means are the inputs of method C."

New text:
> Section 1: "... and does a model that uses x and y get it right? (A4: as scored, x and y are the measured means of the same hold whose end temperature is predicted; see section 7.)"
> Section 7: "... the measured means are the inputs of method C. (A4) Because x_j and y_j are measured in the same hold whose T_end is predicted, Q2 checks the model on this session's holds: it is not a free what-if. No load that was not held is asked about, and a load that was not reached as named is used as it was measured."

Time: 2026-10-31, about 16:27 UTC (12:27 local, UTC-4).

### A5. Section 4, rule 8: two ordinary SSH windows

Old text:
> "... in two terminal-multiplexer windows (the code installs a SIGHUP handler even under `nohup`, `:645-646`, so `nohup` does not protect against a dropped session; this is read from the code, not tested)."

New text:
> "... in two ordinary SSH windows (A5: the Pi has no tmux and nothing in these rules depends on one; the code installs a SIGHUP handler even under `nohup`, `:645-646`, so `nohup` does not protect against a dropped session; this is read from the code, not tested)."

Time: 2026-10-31, about 16:27 UTC (12:27 local, UTC-4).

### A6. "memory use" is written "memory held (resident)" (the student's answer 3)

Old text (four places):
> Section 0: "(2) a model that uses CPU load and memory use to compute temperature is allowed for now;" (the professor's wording, as relayed by the student)
> Section 1: "... how do CPU load and memory use relate to the temperature?"
> Section 7, Memory: "A relation between memory use and temperature is stated only if ..." and "no relation between memory use and temperature is shown by this session"
> Section 11: "Nothing about memory use unless the test of section 7 passes. ... so "memory use" here means memory held, not memory activity."

New text:
> Section 0: "(2) a model that uses CPU load and memory held (resident) to compute temperature is allowed for now (the professor's own wording, as relayed, is quoted in A6);"
> Section 1: "... how do CPU load and memory held (resident) relate to the temperature?"
> Section 7, Memory: "A relation between memory held (resident) and temperature is stated only if ..." and "no relation between memory held (resident) and temperature is shown by this session"
> Section 11: "Nothing about memory held (resident) unless the test of section 7 passes. ... so "memory held (resident)" is not memory activity and nothing here is about memory traffic (A6)."

The feature name `memory_utilization` (percent of memory in use on the Pi, read by the sender) is a feature name and is not changed.

Time: 2026-10-31, about 16:27 UTC (12:27 local, UTC-4).
