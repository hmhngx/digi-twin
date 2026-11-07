# PI PREDICTION RUN 1 - RESULTS (2026-10-30)

The backtest defined by `notes/PI_PREDICTION_RULES_2026-10-29.md`, run ONCE on the log of Pi prediction run 1 with `scripts/backtest_pi_prediction.py`. An observation, not a validation. The tables are what the tool printed; this note adds no explanation of them.

## Purpose

Observe how well simple forecasts of the Pi's real readings hold up under load: hold-last, the mean of the last 10 real readings, and the existing predictor `twin/predictor.py` as it is (rules lines 3 and 10-13). One run, one device, phone hotspot (rules line 3).

Directive (relayed): predicted data must not be used to test the digital twin. The forecasts here are scored ONLY against later REAL readings. The tool writes no forecast anywhere: it opens files for reading and creates one JSON result file exclusively; its only repo import is `twin.predictor` (a test checks the imports); it contains no network, subprocess, Ditto, Influx or Grafana code. Nothing was written to the twin.

## Rules

- File: `notes/PI_PREDICTION_RULES_2026-10-29.md`
- SHA-256: `71bab657c85c34dc30ca1d675812377c514c088bf9896d897eeb702dacabbee2`
- Checked identical to the value in the task brief at the start of the work, before the parser shakedown, immediately before the single run, after this note was written, and again after the overnight pause of the session (11:14 local time). The same check covered 15 other input files (the logs, the predictor, the failure detector and the Pi-side sources); all were identical each time.
- rules unchanged

Provenance printed by the tool at the run (verbatim):

- rules: notes/PI_PREDICTION_RULES_2026-10-29.md  sha256 71bab657c85c34dc30ca1d675812377c514c088bf9896d897eeb702dacabbee2
- tool: scripts/backtest_pi_prediction.py  sha256 149dcc7bd6ebc8214147e6b3a586b23a9a93b3da022daafdd55122c0e196754c
- code: twin/predictor.py  sha256 c54351b5e22e92d04ab3e2afdbc85c7f7ef25073512123970cfb11f48f9b7c78 (imported, unmodified)
- code: twin/failure_detector.py  sha256 ab875fe0789ebc2b91a8a735ba6d2808804788e52870cb9f0a9ed7c770934fb6 (read by regex, not imported)
- HISTORY_WINDOW = 10 (twin/failure_detector.py line 57); the rules' window is 10
- receiver log: receiver_20261030T051323Z.jsonl  sha256 80542581cbc3ff3f621c8df9861c24d6a213cab699f1304fd23da077989e4104
- stimulus log: stimulus_pred1.jsonl  sha256 feaea8fbe9d2805e4b57121eeb40db73ecfb6d09ec8afeb403ca301ae3278386

## Implementation choices made before the run

The rules are silent on the points below. Each choice was made, written into the header of the tool (`scripts/backtest_pi_prediction.py` lines 23-45) and tested before the first run on tonight's log. The tool that ran has SHA-256 `149dcc7bd6ebc8214147e6b3a586b23a9a93b3da022daafdd55122c0e196754c`, the same as in the shakedown output printed before the run. None was added or changed after seeing a number from tonight's log.

1. **Time axis.** Each reading is placed at its own `measurements[<feature>].measured_at_ms`, the Pi clock (the age at send, `sent_at_ms - measured_at_ms`, is computed from it in `scripts/analyze_pi_run.py:164-167`). Not `received_at_ms`, the laptop's clock, which would add network delay and clock offset. `sent_at_ms` (also the Pi clock, one per message) is used to find gaps between messages and for the first and last sample time and the span that the tool prints (the printed line below, "used only for message gaps", is looser than that). The stamp is taken from `pp.now_ms` right after the source file is read (`pi/pi_sender.py:77`, `:100`, `:133`; `pp.now_ms` is `time_ns() // 1_000_000`, `twin/pi_protocol.py:114-115`), and the stimulus log's `t_epoch_ms` is `time.time_ns() // 1_000_000` (`pi/stimulus.py:399`): the same wall clock of the Pi, as the task brief also states, as long as it did not step during the run.
2. **Origin and history.** The forecast is issued when a reading arrives, so the history at an origin includes the origin's own reading; targets are readings strictly later by `measured_at_ms`. The first origin of a feature is its 10th real reading (rules line 15, "once 10 real readings exist"). The 2026-09-22 backtest (section heading `notes/PREDICTOR_VALIDATION.md:204`) also used the last 10 real samples at each point and predicted every later real sample up to 240 s ahead (`:236-237`).
3. **Real reading.** The entry exists in `measurements`, its `value` is a finite number and its `measured_at_ms` an integer. Each feature has its own series, so a message that lacks one feature (the first message has no `cpu_utilization`, by design: the sender needs two reads, `pi/pi_sender.py:71-72` and `:113-114`) is left out of that feature only, and the "last 10 real readings" of a feature skip it.
4. **Method 3 call.** `predict(history, now, node_id)` is called once per (origin, target) pair with `history` = the last 10 real readings of that one feature as `[(t_seconds, {feature: value})]`, `t_seconds = measured_at_ms / 1000.0`, and `now` = the target reading's time in seconds: `predict` evaluates its fitted line at `now`, capped at `last_t + window` (`twin/predictor.py:140-144`), and is called by the failure detector with `time.time()` seconds (`twin/failure_detector.py:123`, `:161`, `:172`); its window floor is 1.0 (line 140). The history length is `HISTORY_WINDOW` (`twin/failure_detector.py:57`, read by regex, the module is not imported; the tool refuses to run if it is not 10), which is what the failure detector passes to `predict` (`twin/failure_detector.py:111` and `:172`). One feature per call, so a missing reading of one feature cannot change another feature's window. The node id is a fixed string; a second call with a node id that selects the other clamp set is only compared (it changed no value; see Results). The predictor was not changed or worked around.
5. **Horizon buckets.** horizon = `target_ms - origin_ms` (integers). Buckets in seconds ahead: [0,15) [15,30) [30,60) [60,120) and [120,240], left-closed and right-open except the last, which is closed at 240 s. A horizon of 0 or less is never scored; later than 240 s is not scored.
6. **Records used.** All `sample` records of the single session (fields as described in `scripts/score_pi_session1.py:24-25`), whatever their `status`; `start` and `probe_served` records are ignored (and counted). A second session, a repeated seq or a missing seq stops the run with an error (none occurred).
7. **Gaps.** A gap is the difference of `sent_at_ms` between consecutive messages in seq order. The brief asks for every gap above 5 s to be printed; rules line 25 names a gap over 10 s as a run problem. Both are reported.
8. **Boundaries and halves.** Boundaries are the `t_epoch_ms` of every `phase_start` and every `phase_end` record (event format in `pi/stimulus.py:45-59`; the log's own `start` and `end` records are not boundaries). An origin is in view (b) if it is within 30 s, inclusive, of the nearest boundary. A pair belongs to the half and the view of its origin. The split is the `phase_start` named `cpu25_r2` (exactly one is required); an origin at that very time is in the second half.
9. **"Beats".** Rules line 21 says "in both halves and in the all-origins view". The tool applies it to each view separately: that view's first half, its second half, and that view's pooled origins. For view (a) the third comparison is literally the all-origins view; for view (b) it is the pooled transition origins. Both views are shown.
10. **Tie arithmetic.** The difference of two MAEs is rounded to 9 decimals; A has the lower MAE only if B - A is above 0 and at least the margin (a difference smaller than the margin is a tie, rules line 21). The margin is 0.54 for `cpu_temperature_c` (the constant as written in the rules) and 0 for `cpu_utilization` and `memory_utilization`, for which the rules define none: there equal MAEs beat nothing, and those results are labelled "secondary; no tie rule defined". A cell with no pairs cannot beat or be beaten. The winner of a bucket is the method that beats both others.
11. **MAE.** The sum of the absolute errors of all pooled pairs divided by their number (not a mean of per-origin means), summed with `math.fsum`. Tables print 3 decimals; the JSON keeps full precision.
12. **Features.** Named as the Pi sender names them (`twin/pi_protocol.py:31-36`). Not scored: `cpu_frequency_khz` (rules line 8).
13. **Structure only before the run.** Before the single run the logs were opened for structure only (record types, key names, counts, seq contiguity, time ordering, the smallest and largest gap between messages, session count, phase names) by a throw-away script that prints no reading and no error. The last 3 lines of `sender_pred1_stdout.log`, which show the last readings, were also read. No forecast, error or MAE of tonight's log was seen before the run.
14. **Freeze.** The tool and its tests were finished, tested, mutation-checked and shakedown-run on the idle 13 Oct log before the run (counts under Not verified).

## Run facts FROM FILES

Command (relative paths; run from the repository root):

```
python -I -B scripts/backtest_pi_prediction.py --receiver notes/_pi_runs/receiver_20261030T051323Z.jsonl --stimulus notes/_pi_runs/stimulus_pred1.jsonl --out-json notes/_pi_prediction_pred1_2026-10-30.json --label pred1
```

Exit code 0, empty stderr. The JSON it wrote (`notes/_pi_prediction_pred1_2026-10-30.json`) has SHA-256 `28398fab6702df32219eeaf5f0df06b3281affc80f9ee649cf4432757bb4bd31`.

### Receiver log (tool output, verbatim)

- session id: a6430c38ec11717b (one session; asserted)
- sample records: 762 (status: applied 762); records ignored: probe_served 43, start 1
- seq 0..761, contiguous (asserted: none missing, none repeated)
- first sample sent_at_ms 1793337462388 (2026-10-30T05:17:42.388Z); last 1793339745389 (2026-10-30T05:55:45.389Z); span 2283.001 s
- time axis: measurements[<feature>].measured_at_ms (the Pi clock). It is the Pi's own timestamp of each reading (age at send = sent_at_ms - measured_at_ms, scripts/analyze_pi_run.py:164-167), so it carries no transport delay and not the laptop's arrival time (received_at_ms); sent_at_ms is used only for message gaps.
- cpu_frequency_khz is not scored (rules line 8)

| feature | real readings | first reading (UTC) | last reading (UTC) | spacing ms min / median / max | value first / last / min / max |
|---|---:|---|---|---|---|
| cpu_temperature_c | 762 | 2026-10-30T05:17:42.388Z | 2026-10-30T05:55:45.389Z | 2995 / 3000 / 3005 | 48.312 / 50.464 / 47.774 / 70.908 |
| cpu_utilization | 761 | 2026-10-30T05:17:45.387Z | 2026-10-30T05:55:45.387Z | 2995 / 3000 / 3005 | 0.17 / 0.34 / 0 / 100 |
| memory_utilization | 762 | 2026-10-30T05:17:42.387Z | 2026-10-30T05:55:45.388Z | 2995 / 3000 / 3005 | 20.54 / 20.8 / 20.54 / 57.15 |

Excluded samples (a sample with no usable reading of a feature is left out of that feature only):
- cpu_temperature_c: 0 absent (seq none), 0 unusable (seq none)
- cpu_utilization: 1 absent (seq [0]), 0 unusable (seq none)
- memory_utilization: 0 absent (seq none), 0 unusable (seq none)

Gaps above 5 s between messages (sent_at_ms): none; the largest gap is 3004 ms
Gaps above 10 s (a run problem, rules line 25): 0
Temperature sensor step, a sanity check and not a rule: median gap between consecutive distinct sorted values = 0.538 C (min 0.538, max 0.538, 44 distinct values); the tie constant in the rules is 0.54 C

### Stimulus log (tool output, verbatim)

- phase_start records 29, phase_end records 29 (status: completed 29); end reason completed; phases completed 29
- seed None, total_s 1980, workers 4, cpus 4, pinned [0, 1, 2, 3]; warning / refused records: none
- boundaries (every phase_start and phase_end time): 58
- half split: phase_start of cpu25_r2 at 1793338665188 (2026-10-30T05:37:45.188Z), 1202.8 s after the first reading of cpu_temperature_c
- first phase_start 61.257 s after the first reading; the last reading is 238.707 s after the last phase_end (these two offsets are measured against the first and last reading of `cpu_temperature_c`; against `cpu_utilization` they are 58.258 s and 238.705 s, against `memory_utilization` 61.258 s and 238.706 s, as the independent reviewer computed them)

### Schedule (checked after the run, read directly)

- The 29 `phase_start` records of the stimulus log have the same names, order, `kind`, `level` and `duration_s` as the 29 phases of `pi/stimulus_schedule.example.json` (SHA-256 `db9cad8c0fca6eec0c779ea4cf363fd321c2b8d65790c78bc23a00c31610b989`; tracked by git; not in the task's hash list). Total 1980 s; seed none, so no shuffle (rules line 6). All 29 `phase_end` records have status `completed`; their `wall_s` add up to 1982.3 s.

### Sender logs (read directly)

- `notes/_pi_runs/sender_pred1_stdout.log`: 764 lines = 1 header line + 762 message lines (`seq=...`) + 1 final line; no warning line. Last line: `05:55:46Z done: 762 sent ok, 0 failed`.
- `notes/_pi_runs/sender_pred1.log`: 94 bytes, 1 line: `ntp check (start): adjtimex rc=0 status=0x2001 maxerror_us=41500 -> True; timedatectl -> True`. It has 1 `ntp check (start)` line and **0 `ntp check (end)` lines**.
- Where those lines come from in `pi/pi_sender.py`: the format is written at `:310-327`; the start line by the first call of `run()` (`:520-521`); the end line only by `final_check()` (`:465-472`, `report("end")` at `:472`), which `main()` calls at `:651-652` after `run()` returns or after a KeyboardInterrupt, and which the docstring (`:466-468`) and the comment at `:652` say is not reached after SIGTERM. The `done:` line is printed at `:655`, after `final_check()`. The files do not show why the end line is absent while the `done:` line is present; I did not investigate (no Pi access), and the `pi_sender.py` that ran on the Pi is not hashed in any log.
- Sender interval: `DEFAULT_INTERVAL_SEC = 3.0` (`pi/pi_sender.py:46`); the readings' spacing in the table above is 2995-3005 ms.

### Run problems named in rules line 25

- A gap over 10 s between messages: none (largest gap 3004 ms, `sent_at_ms`).
- A thermal-guard stop (80 C): the stimulus ended with reason `completed`; the highest `cpu_temperature_c` reading is 70.908 C.
- A throttled value showing under-voltage (0x1 or 0x10000): no throttled value is in any file; see the student-reported facts below.
- A dropped connection: none visible in the files (`0 failed` sends in the sender's last line; receiver seq 0..761 contiguous).

## Facts REPORTED BY THE STUDENT, not verifiable from files

These were given to me in the task; no file in this repository records them.

- `vcgencmd get_throttled` read `0x0` before the run and `0x80000` after it. (`0x80000` contains neither of the bits named in rules line 25, `0x1` and `0x10000`.)
- The clock was synchronized by `timedatectl` before the run. (For comparison only: the sender's own start check in `sender_pred1.log` reads `timedatectl -> True`.)
- The Pi was at 48.3 C at the start. (For comparison only: the first `cpu_temperature_c` reading in the receiver log is 48.312.)
- The link was a phone hotspot; a wired connection was not used.

## Results

Rows are feature x view x bucket x method; columns are the first half, the second half and all. MAE is in the unit of the feature (C for the temperature, percentage points for the two utilizations); n is the number of scored (origin, target) pairs. "winner" and "no clear winner" follow rules line 21 exactly as stated in the implementation choices (9, 10): lower MAE in the first half, the second half and overall, by at least 0.54 C for the temperature and by any amount for the secondary features ("secondary; no tie rule defined"). Overlapping windows are not independent, so n is not a sample size for any confidence claim.

### Decision per bucket (generated from the JSON)

| feature | view | 0-15 s | 15-30 s | 30-60 s | 60-120 s | 120-240 s |
|---|---|---|---|---|---|---|
| cpu_temperature_c (HEADLINE; margin 0.54 C) | (a) all origins | no clear winner | no clear winner | no clear winner | no clear winner | no clear winner |
| cpu_temperature_c (HEADLINE; margin 0.54 C) | (b) within 30 s of a phase boundary | no clear winner | hold_last | no clear winner | no clear winner | no clear winner |
| cpu_utilization (secondary; no tie rule defined) | (a) all origins | hold_last | hold_last | hold_last | window_mean | hold_last |
| cpu_utilization (secondary; no tie rule defined) | (b) within 30 s of a phase boundary | hold_last | hold_last | hold_last | window_mean | hold_last |
| memory_utilization (secondary; no tie rule defined) | (a) all origins | hold_last | hold_last | hold_last | predictor | hold_last |
| memory_utilization (secondary; no tie rule defined) | (b) within 30 s of a phase boundary | hold_last | hold_last | hold_last | predictor | hold_last |

### Tables (tool output, verbatim)

Note: overlapping windows are not independent, so n is not a sample size for any confidence claim.

#### cpu_temperature_c (HEADLINE; tie margin 0.54 C)
pairs scored (all origins, all buckets): 56873

##### view: all origins
origins: first half 392; second half 361; all 753

| bucket (s ahead) | method | first half MAE | n | second half MAE | n | all MAE | n | decision |
|---|---|---:|---:|---:|---:|---:|---:|---|
| 0-15 | hold_last | 0.739 | 1605 | 0.761 | 1459 | 0.749 | 3064 | no clear winner |
|  | window_mean | 1.332 | 1605 | 1.445 | 1459 | 1.386 | 3064 |  |
|  | predictor | 1.075 | 1605 | 1.155 | 1459 | 1.113 | 3064 |  |
| 15-30 | hold_last | 1.437 | 1976 | 1.549 | 1778 | 1.490 | 3754 | no clear winner |
|  | window_mean | 1.882 | 1976 | 2.019 | 1778 | 1.947 | 3754 |  |
|  | predictor | 2.150 | 1976 | 2.376 | 1778 | 2.257 | 3754 |  |
| 30-60 | hold_last | 2.228 | 3941 | 2.364 | 3468 | 2.291 | 7409 | no clear winner |
|  | window_mean | 2.540 | 3941 | 2.724 | 3468 | 2.626 | 7409 |  |
|  | predictor | 2.366 | 3941 | 2.543 | 3468 | 2.449 | 7409 |  |
| 60-120 | hold_last | 3.114 | 7828 | 3.339 | 6603 | 3.217 | 14431 | no clear winner |
|  | window_mean | 3.192 | 7828 | 3.420 | 6603 | 3.296 | 14431 |  |
|  | predictor | 3.144 | 7828 | 3.370 | 6603 | 3.248 | 14431 |  |
| 120-240 | hold_last | 4.890 | 15947 | 4.950 | 12268 | 4.916 | 28215 | no clear winner |
|  | window_mean | 5.094 | 15947 | 5.238 | 12268 | 5.157 | 28215 |  |
|  | predictor | 5.088 | 15947 | 5.229 | 12268 | 5.149 | 28215 |  |

Pairs where A beats B (lower MAE by at least the margin in the first half, the second half and overall):
- 0-15 s: hold_last>window_mean
- 15-30 s: hold_last>predictor
- 30-60 s: none
- 60-120 s: none
- 120-240 s: none

##### view: only origins within 30 s before or after a phase boundary (inclusive)
origins: first half 240; second half 220; all 460

| bucket (s ahead) | method | first half MAE | n | second half MAE | n | all MAE | n | decision |
|---|---|---:|---:|---:|---:|---:|---:|---|
| 0-15 | hold_last | 0.984 | 997 | 0.995 | 905 | 0.989 | 1902 | no clear winner |
|  | window_mean | 1.819 | 997 | 1.967 | 905 | 1.890 | 1902 |  |
|  | predictor | 1.493 | 997 | 1.598 | 905 | 1.543 | 1902 |  |
| 15-30 | hold_last | 2.052 | 1216 | 2.167 | 1108 | 2.107 | 2324 | winner: hold_last |
|  | window_mean | 2.635 | 1216 | 2.783 | 1108 | 2.706 | 2324 |  |
|  | predictor | 3.145 | 1216 | 3.380 | 1108 | 3.257 | 2324 |  |
| 30-60 | hold_last | 3.049 | 2408 | 3.120 | 2201 | 3.083 | 4609 | no clear winner |
|  | window_mean | 3.488 | 2408 | 3.568 | 2201 | 3.527 | 4609 |  |
|  | predictor | 3.282 | 2408 | 3.430 | 2201 | 3.353 | 4609 |  |
| 60-120 | hold_last | 3.760 | 4762 | 3.809 | 4373 | 3.784 | 9135 | no clear winner |
|  | window_mean | 3.874 | 4762 | 3.918 | 4373 | 3.895 | 9135 |  |
|  | predictor | 3.787 | 4762 | 3.834 | 4373 | 3.809 | 9135 |  |
| 120-240 | hold_last | 5.497 | 9775 | 5.121 | 8914 | 5.317 | 18689 | no clear winner |
|  | window_mean | 5.809 | 9775 | 5.484 | 8914 | 5.654 | 18689 |  |
|  | predictor | 5.800 | 9775 | 5.474 | 8914 | 5.644 | 18689 |  |

Pairs where A beats B (lower MAE by at least the margin in the first half, the second half and overall):
- 0-15 s: hold_last>window_mean
- 15-30 s: hold_last>window_mean, hold_last>predictor
- 30-60 s: none
- 60-120 s: none
- 120-240 s: none

#### cpu_utilization (secondary; no tie rule defined; zero margin applied)
pairs scored (all origins, all buckets): 56918

##### view: all origins
origins: first half 391; second half 361; all 752

| bucket (s ahead) | method | first half MAE | n | second half MAE | n | all MAE | n | decision |
|---|---|---:|---:|---:|---:|---:|---:|---|
| 0-15 | hold_last | 3.508 | 1566 | 3.558 | 1434 | 3.532 | 3000 | winner: hold_last |
|  | window_mean | 8.886 | 1566 | 9.515 | 1434 | 9.187 | 3000 |  |
|  | predictor | 8.268 | 1566 | 8.832 | 1434 | 8.538 | 3000 |  |
| 15-30 | hold_last | 9.520 | 1955 | 9.621 | 1770 | 9.568 | 3725 | winner: hold_last |
|  | window_mean | 13.272 | 1955 | 14.016 | 1770 | 13.625 | 3725 |  |
|  | predictor | 18.961 | 1955 | 20.286 | 1770 | 19.590 | 3725 |  |
| 30-60 | hold_last | 15.851 | 3910 | 16.156 | 3465 | 15.994 | 7375 | winner: hold_last |
|  | window_mean | 18.103 | 3910 | 18.695 | 3465 | 18.381 | 7375 |  |
|  | predictor | 20.990 | 3910 | 22.057 | 3465 | 21.491 | 7375 |  |
| 60-120 | hold_last | 21.447 | 7820 | 21.510 | 6630 | 21.476 | 14450 | winner: window_mean |
|  | window_mean | 20.867 | 7820 | 20.949 | 6630 | 20.904 | 14450 |  |
|  | predictor | 21.027 | 7820 | 21.104 | 6630 | 21.063 | 14450 |  |
| 120-240 | hold_last | 29.270 | 16027 | 27.406 | 12341 | 28.459 | 28368 | winner: hold_last |
|  | window_mean | 30.395 | 16027 | 28.905 | 12341 | 29.747 | 28368 |  |
|  | predictor | 30.343 | 16027 | 28.836 | 12341 | 29.687 | 28368 |  |

Pairs where A beats B (lower MAE by at least the margin in the first half, the second half and overall):
- 0-15 s: hold_last>window_mean, hold_last>predictor, predictor>window_mean
- 15-30 s: hold_last>window_mean, hold_last>predictor, window_mean>predictor
- 30-60 s: hold_last>window_mean, hold_last>predictor, window_mean>predictor
- 60-120 s: window_mean>hold_last, window_mean>predictor, predictor>hold_last
- 120-240 s: hold_last>window_mean, hold_last>predictor, predictor>window_mean

##### view: only origins within 30 s before or after a phase boundary (inclusive)
origins: first half 240; second half 220; all 460

| bucket (s ahead) | method | first half MAE | n | second half MAE | n | all MAE | n | decision |
|---|---|---:|---:|---:|---:|---:|---:|---|
| 0-15 | hold_last | 5.622 | 962 | 5.709 | 880 | 5.664 | 1842 | winner: hold_last |
|  | window_mean | 14.403 | 962 | 15.443 | 880 | 14.900 | 1842 |  |
|  | predictor | 13.375 | 962 | 14.310 | 880 | 13.822 | 1842 |  |
| 15-30 | hold_last | 15.422 | 1200 | 15.396 | 1100 | 15.409 | 2300 | winner: hold_last |
|  | window_mean | 21.560 | 1200 | 22.493 | 1100 | 22.006 | 2300 |  |
|  | predictor | 30.786 | 1200 | 32.548 | 1100 | 31.629 | 2300 |  |
| 30-60 | hold_last | 21.075 | 2400 | 21.261 | 2200 | 21.164 | 4600 | winner: hold_last |
|  | window_mean | 24.766 | 2400 | 25.278 | 2200 | 25.011 | 4600 |  |
|  | predictor | 29.448 | 2400 | 30.556 | 2200 | 29.978 | 4600 |  |
| 60-120 | hold_last | 24.182 | 4800 | 23.376 | 4400 | 23.796 | 9200 | winner: window_mean |
|  | window_mean | 23.244 | 4800 | 22.549 | 4400 | 22.912 | 9200 |  |
|  | predictor | 23.505 | 4800 | 22.782 | 4400 | 23.159 | 9200 |  |
| 120-240 | hold_last | 31.307 | 9838 | 27.272 | 8965 | 29.383 | 18803 | winner: hold_last |
|  | window_mean | 33.147 | 9838 | 29.352 | 8965 | 31.338 | 18803 |  |
|  | predictor | 33.063 | 9838 | 29.257 | 8965 | 31.248 | 18803 |  |

Pairs where A beats B (lower MAE by at least the margin in the first half, the second half and overall):
- 0-15 s: hold_last>window_mean, hold_last>predictor, predictor>window_mean
- 15-30 s: hold_last>window_mean, hold_last>predictor, window_mean>predictor
- 30-60 s: hold_last>window_mean, hold_last>predictor, window_mean>predictor
- 60-120 s: window_mean>hold_last, window_mean>predictor, predictor>hold_last
- 120-240 s: hold_last>window_mean, hold_last>predictor, predictor>window_mean

#### memory_utilization (secondary; no tie rule defined; zero margin applied)
pairs scored (all origins, all buckets): 56872

##### view: all origins
origins: first half 392; second half 361; all 753

| bucket (s ahead) | method | first half MAE | n | second half MAE | n | all MAE | n | decision |
|---|---|---:|---:|---:|---:|---:|---:|---|
| 0-15 | hold_last | 1.020 | 1604 | 1.034 | 1463 | 1.027 | 3067 | winner: hold_last |
|  | window_mean | 2.482 | 1604 | 2.655 | 1463 | 2.564 | 3067 |  |
|  | predictor | 2.352 | 1604 | 2.505 | 1463 | 2.425 | 3067 |  |
| 15-30 | hold_last | 2.410 | 1959 | 2.678 | 1774 | 2.537 | 3733 | winner: hold_last |
|  | window_mean | 3.579 | 1959 | 3.956 | 1774 | 3.758 | 3733 |  |
|  | predictor | 5.002 | 1959 | 5.426 | 1774 | 5.204 | 3733 |  |
| 30-60 | hold_last | 4.263 | 3931 | 4.825 | 3477 | 4.527 | 7408 | winner: hold_last |
|  | window_mean | 5.041 | 3931 | 5.697 | 3477 | 5.349 | 7408 |  |
|  | predictor | 5.697 | 3931 | 6.350 | 3477 | 6.004 | 7408 |  |
| 60-120 | hold_last | 6.086 | 7829 | 7.267 | 6622 | 6.627 | 14451 | winner: predictor |
|  | window_mean | 6.097 | 7829 | 7.290 | 6622 | 6.644 | 14451 |  |
|  | predictor | 6.076 | 7829 | 7.249 | 6622 | 6.614 | 14451 |  |
| 120-240 | hold_last | 7.795 | 15973 | 10.369 | 12240 | 8.912 | 28213 | winner: hold_last |
|  | window_mean | 8.158 | 15973 | 10.837 | 12240 | 9.320 | 28213 |  |
|  | predictor | 8.144 | 15973 | 10.819 | 12240 | 9.305 | 28213 |  |

Pairs where A beats B (lower MAE by at least the margin in the first half, the second half and overall):
- 0-15 s: hold_last>window_mean, hold_last>predictor, predictor>window_mean
- 15-30 s: hold_last>window_mean, hold_last>predictor, window_mean>predictor
- 30-60 s: hold_last>window_mean, hold_last>predictor, window_mean>predictor
- 60-120 s: hold_last>window_mean, predictor>hold_last, predictor>window_mean
- 120-240 s: hold_last>window_mean, hold_last>predictor, predictor>window_mean

##### view: only origins within 30 s before or after a phase boundary (inclusive)
origins: first half 240; second half 220; all 460

| bucket (s ahead) | method | first half MAE | n | second half MAE | n | all MAE | n | decision |
|---|---|---:|---:|---:|---:|---:|---:|---|
| 0-15 | hold_last | 1.648 | 991 | 1.661 | 908 | 1.655 | 1899 | winner: hold_last |
|  | window_mean | 4.009 | 991 | 4.265 | 908 | 4.132 | 1899 |  |
|  | predictor | 3.796 | 991 | 4.023 | 908 | 3.904 | 1899 |  |
| 15-30 | hold_last | 3.917 | 1203 | 4.293 | 1104 | 4.097 | 2307 | winner: hold_last |
|  | window_mean | 5.818 | 1203 | 6.341 | 1104 | 6.068 | 2307 |  |
|  | predictor | 8.126 | 1203 | 8.696 | 1104 | 8.399 | 2307 |  |
| 30-60 | hold_last | 5.647 | 2408 | 6.202 | 2210 | 5.912 | 4618 | winner: hold_last |
|  | window_mean | 6.913 | 2408 | 7.569 | 2210 | 7.227 | 4618 |  |
|  | predictor | 7.983 | 2408 | 8.595 | 2210 | 8.276 | 4618 |  |
| 60-120 | hold_last | 7.135 | 4782 | 7.824 | 4383 | 7.464 | 9165 | winner: predictor |
|  | window_mean | 7.150 | 4782 | 7.859 | 4383 | 7.489 | 9165 |  |
|  | predictor | 7.118 | 4782 | 7.798 | 4383 | 7.443 | 9165 |  |
| 120-240 | hold_last | 9.199 | 9772 | 10.276 | 8896 | 9.712 | 18668 | winner: hold_last |
|  | window_mean | 9.789 | 9772 | 10.920 | 8896 | 10.328 | 18668 |  |
|  | predictor | 9.767 | 9772 | 10.896 | 8896 | 10.305 | 18668 |  |

Pairs where A beats B (lower MAE by at least the margin in the first half, the second half and overall):
- 0-15 s: hold_last>window_mean, hold_last>predictor, predictor>window_mean
- 15-30 s: hold_last>window_mean, hold_last>predictor, window_mean>predictor
- 30-60 s: hold_last>window_mean, hold_last>predictor, window_mean>predictor
- 60-120 s: hold_last>window_mean, predictor>hold_last, predictor>window_mean
- 120-240 s: hold_last>window_mean, hold_last>predictor, predictor>window_mean

### Method 3 on the Pi feature names: what `twin/predictor.py` did (tool output, verbatim)

The clamp tables are keyed `cpu`, `mem`, `conns`, `latency` (`twin/predictor.py:46-57`) and a feature's clamp is looked up by its own name (`:151-155`), so none applies to `cpu_temperature_c`, `cpu_utilization` or `memory_utilization`; the features predicted are the keys of the last history sample (`:137`). The predictor was not changed.

- clamp tables in the predictor are keyed: conns, cpu, latency, mem; Pi features with a clamp: none
- every call is repeated with a second node id (backtest:pi and backtest:node_0, the two clamp sets); differences are counted below
- cpu_temperature_c: 56873 calls, 0 exceptions, 0 returned no value for the feature, 0 non-finite, 0 node-id differences, returned keys {'cpu_temperature_c': 56873}
  first call: origin 1793337489389, target 1793337492389, returned {'cpu_temperature_c': 48.204400435090065}
- cpu_utilization: 56918 calls, 0 exceptions, 0 returned no value for the feature, 0 non-finite, 0 node-id differences, returned keys {'cpu_utilization': 56918}; forecasts below 0: 1912, above 100: 596
  first call: origin 1793337492387, target 1793337495387, returned {'cpu_utilization': 0.4386666640639305}
- memory_utilization: 56872 calls, 0 exceptions, 0 returned no value for the feature, 0 non-finite, 0 node-id differences, returned keys {'memory_utilization': 56872}; forecasts below 0: 159, above 100: 17
  first call: origin 1793337489388, target 1793337492388, returned {'memory_utilization': 20.54}

## Parser shakedown on the idle log, no claim

The same tool was run on `notes/_pi_runs/receiver_20261013T044037Z.jsonl` (SHA-256 `30faf4039c1b1dc104977f468a9ba2853de46520c61b3dd9138c098c3983fc8a`) with no stimulus log, to see that the parser works on an older log. No claim is made; its MAE tables are not reproduced and are not used anywhere in this note. The run exited 0 with empty stderr and wrote its JSON outside the repository. What the parse found (tool output, verbatim):

- session id: dd924cbe656f7e0a (one session; asserted)
- sample records: 854 (status: applied 854); records ignored: probe_served 47, start 1
- seq 0..853, contiguous (asserted: none missing, none repeated)
- first sample sent_at_ms 1791866511110 (2026-10-13T04:41:51.110Z); last 1791869069854 (2026-10-13T05:24:29.854Z); span 2558.744 s
- time axis: measurements[<feature>].measured_at_ms (the Pi clock). It is the Pi's own timestamp of each reading (age at send = sent_at_ms - measured_at_ms, scripts/analyze_pi_run.py:164-167), so it carries no transport delay and not the laptop's arrival time (received_at_ms); sent_at_ms is used only for message gaps.
- cpu_frequency_khz is not scored (rules line 8)

| feature | real readings | first reading (UTC) | last reading (UTC) | spacing ms min / median / max | value first / last / min / max |
|---|---:|---|---|---|---|
| cpu_temperature_c | 854 | 2026-10-13T04:41:50.852Z | 2026-10-13T05:24:29.854Z | 2998 / 3000 / 3002 | 41.856 / 44.008 / 41.318 / 45.084 |
| cpu_utilization | 853 | 2026-10-13T04:41:53.852Z | 2026-10-13T05:24:29.852Z | 3000 / 3000 / 3000 | 2.34 / 0.08 / 0 / 3.18 |
| memory_utilization | 854 | 2026-10-13T04:41:50.852Z | 2026-10-13T05:24:29.853Z | 2999 / 3000 / 3001 | 19.57 / 20.18 / 19.44 / 20.22 |

Excluded samples (a sample with no usable reading of a feature is left out of that feature only):
- cpu_temperature_c: 0 absent (seq none), 0 unusable (seq none)
- cpu_utilization: 1 absent (seq [0]), 0 unusable (seq none)
- memory_utilization: 0 absent (seq none), 0 unusable (seq none)

Gaps above 5 s between messages (sent_at_ms): none; the largest gap is 3347 ms
Gaps above 10 s (a run problem, rules line 25): 0
Temperature sensor step, a sanity check and not a rule: median gap between consecutive distinct sorted values = 0.538 C (min 0.538, max 0.538, 8 distinct values); the tie constant in the rules is 0.54 C

Stimulus and winners for that log (tool output, verbatim):

No stimulus log given: the halves and the transition view are not available.

First half, second half and the transition view: not available (no stimulus log). Winners need both halves: not available.

## Limits

- One run, one device, one phone-hotspot link (rules line 3). Nothing here says how another run or another Pi would look.
- The second half starts with a warmer Pi, so the halves are not independent replicates (rules line 19).
- Overlapping windows are not independent: successive origins share 9 of their 10 history readings and most of their targets. n counts pairs, not independent observations. No confidence interval, standard error or significance test is computed or implied.
- The temperature sensor moves in steps: 44 distinct values in the run, median gap between consecutive distinct sorted values 0.538 C (min 0.538, max 0.538). The tie margin of 0.54 C is the rules' constant; the observed gap is only a sanity check.
- Bucket edges and the 3 s grid. Readings arrive every 3000 ms (spacing 2995-3005 ms for all three features), so horizons of 5, 10, 20, 40 and 80 readings are 15, 30, 60, 120 and 240 s to within a few ms, which is where the bucket edges are. The rules do not say on which side of an edge a pair lies; the left-closed choice was made before the run. Scored pairs whose horizon is EXACTLY 15 000, 30 000, 60 000, 120 000 and 240 000 ms: cpu_temperature_c 15 s: 624, 30 s: 570, 60 s: 511, 120 s: 569, 240 s: 419; cpu_utilization 15 s: 743, 30 s: 738, 60 s: 728, 120 s: 708, 240 s: 668; memory_utilization 15 s: 618, 30 s: 607, 60 s: 550, 120 s: 567, 240 s: 417 (counted by a separate script on the raw log, and with the same result by the independent reviewer's own code). With the choice made they are in 15-30, 30-60, 60-120, 120-240 and (for 240 000 ms) 120-240. For cpu_temperature_c that is 16.6% of the pairs in the 15-30 s bucket, 7.7% of 30-60 s, 3.5% of 60-120 s, and 2.0% (exactly 120 000 ms) plus 1.5% (exactly 240 000 ms) of 120-240 s. The effect of the other convention (right-closed buckets) is in the sensitivity bullet below.
- View (b) keeps 460 of the 753 temperature origins (460 of 752 for cpu_utilization); it is a large part of the run, not a small subset.
- Sensitivity to choices the rules leave open. Computed after the run, twice (by the independent reviewer's script and by my own scratch code on top of the tool's functions; the two agree). These are NOT results: none of these readings was adopted, and the tables above are the pre-declared conventions. (1) Buckets right-closed (a,b] instead of [a,b): 2 of the 30 decisions change, both memory_utilization at 60-120 s (predictor wins -> no clear winner); the 10 cpu_temperature_c decisions do not change; for cpu_temperature_c in view (a), n becomes 3688, 3700, 7350, 14489 and 27646 for the five buckets (from 3064, 3754, 7409, 14431 and 28215) and the pooled hold_last MAE moves by 0.009 to 0.052 C. (2) The origin's own reading left out of the history (strictly "received before the origin"): 2 of 30 decisions change, both in the boundary view of cpu_temperature_c (0-15 s: no clear winner -> hold_last; 15-30 s: hold_last -> no clear winner); for cpu_temperature_c in view (a) the pooled hold_last MAE rises by 0.040 to 0.168 C. (3) The third comparison of view (b) taken from view (a)'s pooled origins instead of view (b)'s: 1 of 30 changes, cpu_temperature_c boundary view at 15-30 s (hold_last -> no clear winner). Under implementation choice 9 the pooled comparison never changes a decision: every method has the same n in a cell, so the pooled difference is the n-weighted mean of the two half differences and cannot fall short of the margin when both halves reach it. Reading "and in the all-origins view" as a separate condition on view (a) is what (3) tests. (4) Temperature margin 0.538 C (the observed step) instead of 0.54 C: 0 of 30 change. (5) Margin 0.01 for the two secondary features: 1 of 30 changes, memory_utilization at 60-120 s in view (a) (predictor -> no clear winner). So the one headline win (hold_last, 15-30 s, boundary view) does not survive (2) or (3), while cpu_temperature_c in view (a) stays "no clear winner" in all five buckets under every variant listed.
- How close the decisions are to their thresholds (computed from the unrounded MAEs in the JSON by a separate script; not printed by the tool). Headline: 5 "beats" relations hold in all (both views). The only winner, hold_last at 15-30 s in view (b), beats window_mean by at least 0.582 C (0.042 C above the 0.54 C margin) and predictor by at least 1.092 C. In view (a) at 0-15 s hold_last beats window_mean by at least 0.593 C, but hold_last and predictor are within the margin there, so there is no winner. Secondary features, zero margin: for cpu_utilization the smallest difference that any holding relation rests on is 0.052 (predictor over window_mean, 120-240 s, view (a)); for memory_utilization it is 0.0098 (predictor over hold_last, 60-120 s, view (a)), 8 of its 30 holding relations rest on a smallest difference below 0.05, and its two wins by predictor (60-120 s, views (a) and (b)) rest on gaps of 0.0098 and 0.0171 to the runner-up.
- Method 3 was used as it is on names its clamps do not cover. The counts of its forecasts outside 0-100 for the two utilizations are in the tool output above. That is a fact about what it returned; its effect on the MAE was not computed.
- This is not a validation of the twin. The predictor was called offline as a function on real readings; its output was scored against later real readings and went nowhere else.
- Times of the stimulus log and of the readings come from the same wall-clock source on the Pi (`time_ns() // 1_000_000`, see implementation choice 1) and are compared as if the Pi's clock did not step during the run. No file shows that it did not: the sender's start check reads `timedatectl -> True`, and the Stimulus block shows the stimulus lying inside the run (the first phase_start is after the first reading and the last phase_end before the last reading).

## Not verified

- The student-reported facts above.
- Which version of `pi/pi_sender.py` (and of the stimulus) ran on the Pi, and why `sender_pred1.log` has no `ntp check (end)` line while the sender printed its `done:` line.
- The load the stimulus really applied (`achieved_total_percent`, `worker_duty` in the stimulus log): the tool does not read them.
- The receiver log's record format was taken from the description in `scripts/score_pi_session1.py:24-25`, from `pi/stimulus.py:45-59` and from the key names in the logs themselves; `twin/pi_receiver.py`, which writes the receiver log, was not read. (The tool's header says the formats were "read from the code that writes them"; that wording is looser than what was done.)
- Checks run on the tool. They show that the tool does what the rules say on synthetic data whose answers were worked out by hand; they say nothing about the Pi. 92 new tests in `tests/test_backtest_pi_prediction.py`; a mutation check in which the control run is green and 65 of 65 deliberate bugs (bucket edges, window length, `>` versus `>=`, half boundary, tie margin, wrong baselines, a forecast scored on a past reading, signs, time units, exclusive-write mode and others) are caught by those tests; the full suite, `python -I -B -m unittest discover -s tests -t .`, ran 824 tests, OK, 10 skipped (732 before the new tests); the parser shakedown on the idle 13 Oct log ran to completion.
- Independent review of the tables and citations (V1). A first reviewer was started and cancelled by the pause of the session before it reported, and the harness would not resume it; its saved numbers (615 items from its own code: pairs, origins, every n and MAE of every cell, every decision and `beats` list, the first predictor call) agree with the JSON, which I checked myself. A second, fresh reviewer was given only the two raw logs, the rules file, the printed tables, a plain-text list of the conventions (my statement of the implementation choices above, not the tool's code) and a list of 30 citations; not the tool, the tests, the JSON or this note. It recomputed everything with its own code and compared 812 items (the 270 MAE and 270 n cells, 30 decisions, 30 `beats` lists, origins, pairs scored, the predictor counts and first calls, the Data and Stimulus facts): **0 disagreements**. Its comparison was shown to be able to fail: 33 of 33 value alterations and 4 of 4 structural edits of copies of the tables were caught, 3 of 3 harmless changes were not flagged (its first harness run reported 29 of 30 because of a bug in the harness, which it fixed and said so). It re-opened all 30 citations: 30 confirmed, none with wrong lines (four precision remarks; the ones that touched a citation in this note were applied above). Its count of pairs exactly on a bucket edge equals mine. Citations added or corrected after its list was fixed (`pi/pi_sender.py:71-72, 77, 100, 113-114, 133`, `twin/pi_protocol.py:114-115`, `pi/stimulus.py:399`, `twin/failure_detector.py:123, 161`, `notes/PREDICTOR_VALIDATION.md:204`, and the schedule file) were checked by me, not by a reviewer. The review checks numbers and citations; it does not make the conventions right (see the sensitivity bullet under Limits). Its scripts and outputs are in the session's scratch folder, outside the repository.

## NOT DONE / NOT CLAIMED

- No test or validation of the digital twin. No forecast was written to the twin, Ditto, Influx or Grafana. The Pi, the cluster, the firewall and the receiver were not touched in any way; `.env` was not read; nothing under `superpowers/` was touched; `notes/_pi_runs` was only read.
- No explanation of any number. No claim that a method is better or worse in general: the decision columns say only what the stated rule gives on this run.
- No confidence interval, p-value or significance test.
- No analysis by phase type (cpu versus memory), by load level or by time within a phase; `cpu_frequency_khz` is not used.
- The predictor was not fixed, clamped, re-tuned or compared with another predictor.
- No second run. The rules, buckets, methods, windows and margins were not changed after seeing any number.
- No `git add`, commit or stash. `notes/_pi_prediction_pred1_2026-10-30.json` matches `.gitignore:13` (`notes/_*`), so `git status` does not list it.
