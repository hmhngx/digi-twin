# PI THERMAL FACTS - cpu_temperature_c in Pi prediction run 1 (2026-10-30)

Facts about the Pi's CPU temperature in the 30 Oct run, computed by `scripts/analyze_pi_thermal.py` (tests: `tests/test_analyze_pi_thermal.py`) from four files and nothing else. One run, one device. An observation, not a validation, and **not an explanation**: this note says what the files contain and what the stated rules give. It says nothing about causes (heat sink, case, ambient, clock speed), and the tables are the tool's output, pasted unchanged.

Nothing was written to the Pi, the twin, Ditto, Influx or Grafana; the Pi, SSH, the firewall, the token, the receiver and the cluster were not touched; nothing in `notes/_pi_runs/` was changed (hashes before and after under Checks); `.env` was not read; nothing was committed.

Source tags on every number: **[R]** receiver log `receiver_20261030T051323Z.jsonl` (sample records only; `receiver_20261030T051057Z.jsonl` was not used), **[S]** stimulus log `stimulus_pred1.jsonl`, **[RU]** `PI_PREDICTION_RULES_2026-10-29.md`, **[RN]** `PI_PREDICTION_RESULTS_2026-10-30.md`, **[TEST]** output of the unit-test runner, **[HASH]** output of `sha256sum`, **[SRC]** a line of the repository source named in the text. A tag in a table header applies to every number in that column.

Tool: `scripts/analyze_pi_thermal.py` sha256 `c9d47b9d5cecc852f720d6c0fbcad861095807920955790efcaf49477fc501c1`

## Summary (copied from the sections below)

- Hold-last, all origins: the mean of |later reading - origin reading| is 0.749 C for later readings 0-15 s ahead, 1.490 C for 15-30 s, 2.291 C for 30-60 s, 3.217 C for 60-120 s and 4.916 C for 120-240 s [R]. n is 3064, 3754, 7409, 14431 and 28215 [R]. All 5 n and all 5 means equal the hold-last column of the results note at 3 decimals [R vs RN]; so do all 10 first-half / second-half cells.
- The highest reading is 70.908 C [R]. No reading is at or above 75 C or 80 C [R].
- Readings at or above 55 / 60 / 65 / 70 C: 267 / 151 / 53 / 5 [R], which is an estimated 13.35 / 7.55 / 2.65 / 0.25 minutes (readings x the 3000 ms median spacing [R]).
- Separate episodes at 55 / 60 / 65 / 70 C: raw 6 / 13 / 2 / 1, debounced (new episode only after a reading below the level minus 0.54 C) 5 / 10 / 2 / 1 [R].
- Per phase (29 phases [S]): see section 3. The temperature change over the last 15 s of a phase is between -2.152 C and +1.076 C [R].

## Inputs

- [R] receiver log: `receiver_20261030T051323Z.jsonl` sha256 `80542581cbc3ff3f621c8df9861c24d6a213cab699f1304fd23da077989e4104`, 428890 bytes
  - NUL bytes stripped: 0
  - malformed lines: 0
  - blank lines: 0
  - JSON objects by type: probe_served 43, sample 762, start 1
  - sample records: 762
- [S] stimulus log: `stimulus_pred1.jsonl` sha256 `feaea8fbe9d2805e4b57121eeb40db73ecfb6d09ec8afeb403ca301ae3278386`, 17190 bytes
  - NUL bytes stripped: 0
  - malformed lines: 0
  - blank lines: 0
  - JSON objects by type: end 1, phase_end 29, phase_start 29, start 1
- [RU] rules note: `PI_PREDICTION_RULES_2026-10-29.md` sha256 `71bab657c85c34dc30ca1d675812377c514c088bf9896d897eeb702dacabbee2`, 2211 bytes
- [RN] results note: `PI_PREDICTION_RESULTS_2026-10-30.md` sha256 `7b807dbf6b8eb88d5f7322debe85b9f8a7d2f6bee3bad81602234ee3ecf1722f`, 42233 bytes

Readings per feature [R] (a sample lacking a feature is left out of that feature only):

| feature | real readings [R] | absent in seq [R] | unusable in seq [R] | out of time order in file [R] |
|---|---:|---|---|---:|
| cpu_temperature_c | 762 | none | none | 0 |
| cpu_utilization | 761 | [0] | none | 0 |
| memory_utilization | 762 | none | none | 0 |

- cpu_temperature_c readings [R]: first 2026-10-30T05:17:42.388Z, last 2026-10-30T05:55:45.389Z (Pi clock, measured_at_ms); spacing ms min / median / max 2995 / 3000.0 / 3005 [R]
- cpu_temperature_c value first / last / min / max [R]: 48.312 / 50.464 / 47.774 / 70.908
- cpu_utilization window_ms values in the entries [R]: [2995, 2999, 3000, 3001, 3005]

## 1. cpu_temperature_c: mean |later reading - origin reading| by horizon

Origins: every reading from the 10-th on [RU], 753 origins [R]. Targets: later readings up to 240 s ahead [RU]. Buckets (s ahead) 0-15, 15-30, 30-60, 60-120, 120-240 [RU], left-closed [0,15) [15,30) [30,60) [60,120) [120,240] as in the results note (implementation choice 5) [RN]. The result of this section is the hold-last method of the results note (the error of repeating the origin reading).

All origins (hold-last column of 'cpu_temperature_c, view: all origins, all MAE / n' in [RN]):

| bucket (s ahead) [RU] | n [R] | mean abs diff C [R] | n [RN] | hold-last MAE C [RN] | n equal | MAE equal at 3 decimals |
|---|---:|---:|---:|---:|:--:|:--:|
| 0-15 | 3064 | 0.749407 | 3064 | 0.749 | yes | yes |
| 15-30 | 3754 | 1.489890 | 3754 | 1.490 | yes | yes |
| 30-60 | 7409 | 2.291492 | 7409 | 2.291 | yes | yes |
| 60-120 | 14431 | 3.217039 | 14431 | 3.217 | yes | yes |
| 120-240 | 28215 | 4.916021 | 28215 | 4.916 | yes | yes |

Buckets where both n and MAE equal the note: 5 of 5 [R vs RN].

Halves (first half = origins before the start of cpu25_r2 at 2026-10-30T05:37:45.188Z [S], second half = from then on; compared with the first-half and second-half columns of [RN]):

| bucket (s ahead) [RU] | half | n [R] | mean abs diff C [R] | n [RN] | hold-last MAE C [RN] | n equal | MAE equal at 3 decimals |
|---|---|---:|---:|---:|---:|:--:|:--:|
| 0-15 | first | 1605 | 0.739121 | 1605 | 0.739 | yes | yes |
| 0-15 | second | 1459 | 0.760722 | 1459 | 0.761 | yes | yes |
| 15-30 | first | 1976 | 1.436754 | 1976 | 1.437 | yes | yes |
| 15-30 | second | 1778 | 1.548944 | 1778 | 1.549 | yes | yes |
| 30-60 | first | 3941 | 2.227765 | 3941 | 2.228 | yes | yes |
| 30-60 | second | 3468 | 2.363911 | 3468 | 2.364 | yes | yes |
| 60-120 | first | 7828 | 3.113981 | 7828 | 3.114 | yes | yes |
| 60-120 | second | 6603 | 3.339218 | 6603 | 3.339 | yes | yes |
| 120-240 | first | 15947 | 4.889535 | 15947 | 4.890 | yes | yes |
| 120-240 | second | 12268 | 4.950451 | 12268 | 4.950 | yes | yes |

Half cells where both n and MAE equal the note: 10 of 10 [R vs RN].

Sensitivity, not compared with the note: right-closed buckets (0,15] (15,30] (30,60] (60,120] (120,240], all origins:

| bucket (s ahead) [RU] | n [R] | mean abs diff C [R] |
|---|---:|---:|
| 0-15 | 3688 | 0.740188 |
| 15-30 | 3700 | 1.542024 |
| 30-60 | 7350 | 2.342972 |
| 60-120 | 14489 | 3.258411 |
| 120-240 | 27646 | 4.960221 |

## 2. cpu_temperature_c at or above fixed levels

Minutes = readings at or above x median spacing of the series (3000.0 ms [R]) / 60 000 ms: each reading stands for one spacing; the sensor is sampled, not integrated, so this is an estimate of the time above the level, not a measurement of it. Raw episode = a run of consecutive readings at or above the level. Debounced episode = readings at or above the level stay in one episode until a reading is strictly below level - 0.54 C; the next reading at or above the level then starts a new episode.

| level C | readings at or above [R] | minutes [R] | peak C [R] | raw episodes [R] | debounced episodes [R] |
|---:|---:|---:|---:|---:|---:|
| 55 | 267 | 13.35 | 70.908 | 6 | 5 |
| 60 | 151 | 7.55 | 70.908 | 13 | 10 |
| 65 | 53 | 2.65 | 70.908 | 2 | 2 |
| 70 | 5 | 0.25 | 70.908 | 1 | 1 |
| 75 | 0 | 0.00 | none | 0 | 0 |
| 80 | 0 | 0.00 | none | 0 | 0 |

Debounced episodes at or above 55 C (times in s after the first cpu_temperature_c reading [R]; phase = the stimulus phase [S] containing the first reading of the episode):

| # | start s [R] | last reading at or above s [R] | readings [R] | peak C [R] | phase at start [S] |
|---:|---:|---:|---:|---:|---|
| 1 | 489.0 | 579.0 | 31 | 60.148 | cpu50_r1 |
| 2 | 603.0 | 885.0 | 93 | 69.832 | cpu75_r1 |
| 3 | 1326.0 | 1425.0 | 34 | 60.686 | cpu50_r2 |
| 4 | 1446.0 | 1767.0 | 108 | 70.908 | cpu75_r2 |
| 5 | 1806.0 | 1806.0 | 1 | 55.306 | mem200_r2 |

Debounced episodes at or above 60 C (times in s after the first cpu_temperature_c reading [R]; phase = the stimulus phase [S] containing the first reading of the episode):

| # | start s [R] | last reading at or above s [R] | readings [R] | peak C [R] | phase at start [S] |
|---:|---:|---:|---:|---:|---|
| 1 | 552.0 | 552.0 | 1 | 60.148 | cpu50_r1 |
| 2 | 558.0 | 561.0 | 2 | 60.148 | cpu50_r1 |
| 3 | 606.0 | 696.0 | 31 | 64.452 | cpu75_r1 |
| 4 | 726.0 | 825.0 | 34 | 69.832 | cpu100_r1 |
| 5 | 1344.0 | 1344.0 | 1 | 60.148 | cpu50_r2 |
| 6 | 1356.0 | 1371.0 | 5 | 60.148 | cpu50_r2 |
| 7 | 1380.0 | 1386.0 | 2 | 60.148 | cpu50_r2 |
| 8 | 1392.0 | 1413.0 | 7 | 60.686 | cpu50_r2 |
| 9 | 1449.0 | 1539.0 | 31 | 64.990 | cpu75_r2 |
| 10 | 1566.0 | 1674.0 | 37 | 70.908 | cpu100_r2 |

Debounced episodes at or above 65 C (times in s after the first cpu_temperature_c reading [R]; phase = the stimulus phase [S] containing the first reading of the episode):

| # | start s [R] | last reading at or above s [R] | readings [R] | peak C [R] | phase at start [S] |
|---:|---:|---:|---:|---:|---|
| 1 | 741.0 | 813.0 | 25 | 69.832 | cpu100_r1 |
| 2 | 1575.0 | 1656.0 | 28 | 70.908 | cpu100_r2 |

Debounced episodes at or above 70 C (times in s after the first cpu_temperature_c reading [R]; phase = the stimulus phase [S] containing the first reading of the episode):

| # | start s [R] | last reading at or above s [R] | readings [R] | peak C [R] | phase at start [S] |
|---:|---:|---:|---:|---:|---|
| 1 | 1641.0 | 1653.0 | 5 | 70.908 | cpu100_r2 |

## 3. Per phase (stimulus phases [S], readings [R])

A reading is in a phase if phase start <= measured_at_ms < phase end. 'Change last 15 s' = last temperature minus the earlier temperature of the phase nearest 15 s before the last one (only if within 1.5 s of that time); cpu_utilization is the measured value in the receiver log, not the stimulus level. Its entries carry a window_ms field (values listed under Inputs); this report does not check what span a value averages over, so the first samples of a phase may include time from the previous phase.

| phase [S] | kind [S] | level [S] | temp first C [R] | temp last C [R] | temp max C [R] | change last 15 s C [R] | span s [R] | mean cpu_utilization % [R] | mean memory_utilization % [R] | memory min - max % [R] | samples [R] |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|
| idle_start | idle | 0 | 48.850 | 48.312 | 49.388 | +0.000 | 15.000 | 0.38 | 22.16 | 22.13 - 22.20 | 100 |
| cpu25_r1 | cpu | 25 | 49.388 | 51.540 | 52.078 | +0.538 | 15.000 | 24.98 | 22.19 | 22.18 - 22.19 | 30 |
| rest_cpu25_r1 | idle | 0 | 51.540 | 49.388 | 51.540 | +0.000 | 15.000 | 1.41 | 22.20 | 22.18 - 22.21 | 10 |
| cpu50_r1 | cpu | 50 | 52.078 | 59.072 | 60.148 | +0.000 | 15.000 | 49.51 | 22.21 | 22.20 - 22.26 | 30 |
| rest_cpu50_r1 | idle | 0 | 57.996 | 53.154 | 57.996 | -1.076 | 15.000 | 2.57 | 22.25 | 22.25 - 22.25 | 10 |
| cpu75_r1 | cpu | 75 | 56.382 | 64.452 | 64.452 | +1.076 | 15.000 | 74.05 | 22.26 | 22.25 - 22.28 | 30 |
| rest_cpu75_r1 | idle | 0 | 62.300 | 54.768 | 62.300 | -2.152 | 15.000 | 3.83 | 22.25 | 22.25 - 22.25 | 10 |
| cpu100_r1 | cpu | 100 | 59.072 | 69.832 | 69.832 | +0.538 | 15.000 | 98.46 | 22.24 | 22.24 - 22.24 | 30 |
| rest_cpu100_r1 | idle | 0 | 66.604 | 57.996 | 66.604 | -2.152 | 15.000 | 5.10 | 22.23 | 22.23 - 22.23 | 10 |
| mem100_r1 | mem | 100 | 57.996 | 53.692 | 58.534 | -0.538 | 15.000 | 0.40 | 33.48 | 33.46 - 33.51 | 30 |
| rest_mem100_r1 | idle | 0 | 54.230 | 52.616 | 54.230 | -1.076 | 15.000 | 0.35 | 22.58 | 22.56 - 22.74 | 10 |
| mem200_r1 | mem | 200 | 53.692 | 52.078 | 53.692 | +0.000 | 15.000 | 0.46 | 44.78 | 44.72 - 45.17 | 30 |
| rest_mem200_r1 | idle | 0 | 52.078 | 51.540 | 52.616 | -0.538 | 15.000 | 0.41 | 22.25 | 22.14 - 22.83 | 10 |
| mem300_r1 | mem | 300 | 52.078 | 50.464 | 52.078 | +0.000 | 15.000 | 0.49 | 56.13 | 56.00 - 56.89 | 30 |
| rest_mem300_r1 | idle | 0 | 51.002 | 51.540 | 52.078 | +0.000 | 15.000 | 0.40 | 22.50 | 22.36 - 23.04 | 10 |
| cpu25_r2 | cpu | 25 | 51.002 | 53.692 | 53.692 | +0.000 | 15.000 | 24.61 | 22.35 | 22.35 - 22.38 | 30 |
| rest_cpu25_r2 | idle | 0 | 53.692 | 51.540 | 53.692 | -0.538 | 15.000 | 2.67 | 22.36 | 22.34 - 22.37 | 10 |
| cpu50_r2 | cpu | 50 | 51.540 | 60.148 | 60.686 | -0.538 | 15.000 | 48.60 | 22.35 | 22.33 - 22.37 | 30 |
| rest_cpu50_r2 | idle | 0 | 60.148 | 53.692 | 60.148 | -2.152 | 15.000 | 5.15 | 22.33 | 22.32 - 22.34 | 10 |
| cpu75_r2 | cpu | 75 | 53.692 | 64.990 | 64.990 | +0.000 | 15.000 | 72.73 | 22.36 | 22.34 - 22.40 | 30 |
| rest_cpu75_r2 | idle | 0 | 64.452 | 56.382 | 64.452 | -1.614 | 15.000 | 7.49 | 22.38 | 22.38 - 22.39 | 10 |
| cpu100_r2 | cpu | 100 | 56.920 | 70.370 | 70.908 | +0.538 | 15.000 | 96.73 | 22.34 | 22.33 - 22.35 | 30 |
| rest_cpu100_r2 | idle | 0 | 70.908 | 59.072 | 70.908 | -2.152 | 15.000 | 9.98 | 22.35 | 22.33 - 22.36 | 10 |
| mem100_r2 | mem | 100 | 59.072 | 54.768 | 59.072 | -1.076 | 15.000 | 0.39 | 33.30 | 27.55 - 33.64 | 31 |
| rest_mem100_r2 | idle | 0 | 54.768 | 53.692 | 54.768 | -1.076 | 15.000 | 0.38 | 22.87 | 22.86 - 22.87 | 10 |
| mem200_r2 | mem | 200 | 55.306 | 52.616 | 55.306 | -0.538 | 15.000 | 0.53 | 44.58 | 44.52 - 44.63 | 30 |
| rest_mem200_r2 | idle | 0 | 52.078 | 52.616 | 52.616 | +0.000 | 15.000 | 0.42 | 22.38 | 22.34 - 22.39 | 10 |
| mem300_r2 | mem | 300 | 53.154 | 51.540 | 53.154 | +0.000 | 15.000 | 0.47 | 56.20 | 56.08 - 57.15 | 30 |
| rest_mem300_r2 | idle | 0 | 52.616 | 52.078 | 52.616 | +0.538 | 15.000 | 0.44 | 22.77 | 22.77 - 22.77 | 10 |

- Phases where the cpu_utilization or memory_utilization reading count differs from the temperature count [R]: none
- Temperature readings in some phase [R]: 661 of 762; outside every phase (before the first start, after the last end, or between phases) [R, S]: 101
- Largest difference between a phase_end time and the next phase_start time [S]: 16 ms

## 4. Code that derives a change or a rate of cpu_temperature_c (searched by hand; file:line)

Searched: `twin/`, `pi/`, `scripts/`, `grafana/`. Patterns (case-insensitive, text files): `cpu_temperature_c`; `temperature|temp_c|cpu_temp|thermal`; `deriv|slope|gradient|\brate\b|rate_of|per_second|per_sec|d/dt|delta|polyfit|trend|velocity|\bdiff\(|difference|increase\(|non_negative|moving_|rolling|ewma|linregress|regress`. Every hit was read in context (the whole of `twin/predictor.py`, the lines around each of the others). All four directories exist and could be searched. Not searched: the compiled `__pycache__` files (binary; 14 in `twin/`, 3 in `pi/`, 5 in `scripts/` [SRC]; they are copies of sources that were searched), and everything outside the four directories (`tests/`, `notes/`, the repository root), which was not asked. `grafana/` holds one file, `dashboard.json`.

**Hits (code that computes a change between readings, or a slope, of this feature when it is given cpu_temperature_c):**

1. `scripts/backtest_pi_prediction.py:228` and `:243`: `hold = window[-1].value` and `abs(hold - actual)`. The hold-last error is the absolute difference between the latest reading and a later reading of the scored feature; `cpu_temperature_c` is its headline feature (`:69`). A difference between two readings, not divided by time.
2. `twin/predictor.py:81-89`: ordinary least-squares slope of value against timestamp (`slope = num / den` at `:87`), used only to evaluate the line (`slope * t + intercept`, `:89`); the slope is not returned or stored. Applied to every feature of the last history sample (`:137`, `:146-148`), so to `cpu_temperature_c` whenever a caller passes it. The caller in `twin/` is `twin/failure_detector.py:172`, and its features are `FEATURES = ("cpu", "mem", "conns", "latency")` (`:50`, `:99`, `:128`), which do not include the Pi feature. The Pi feature reaches it only through the offline `scripts/backtest_pi_prediction.py:230` and `:242` (history of `[(seconds, {feature: value})]`, so the slope is in value per second). This is the only code in the four directories that computes a rate-like quantity from a series of any feature; it names no feature itself.
3. `scripts/analyze_pi_thermal.py:296` (`abs(target.value - origin.value)`) and `:394` (`last.value - ref.value`, the change over about 15 s): this task's tool.

**No hit:** no code in the four directories divides a change of `cpu_temperature_c` by a time interval and keeps or displays the result; `pi/` and `grafana/` have none of the three kinds above. `grafana/dashboard.json` has 4 panels [SRC], all on CPU-utilization fields (`value_cpu_utilization_properties_value`, `value_avg_cpu_utilization_properties_value`) with `aggregateWindow`; no temperature field, no derivative or difference function.

**Looked at and not hits (they involve temperature or a difference, but not a change of the temperature over time):**
- Name, unit, plausible range (-50 to 150 C), parsing: `twin/pi_protocol.py:34`, `:41`, `:50`, `:184`. Reading the sensor file: `pi/pi_sender.py:151-152`, `pi/reference_logger.py:217` (raw millidegrees).
- Thermal guard: `pi/stimulus.py:476-477` compares the absolute temperature with the limit (`temp >= self.max_temp_c`); no change or rate.
- Accuracy against a reference: `scripts/analyze_accuracy.py:77`, `:295-305`, `:687-698` compare the sender's temperature with a reference temperature at the nearest time; `:94-95` and `:829` say temperature is excluded from the step response.
- Other deltas and slopes, none of temperature: memory `scripts/analyze_accuracy.py:527-530`; cpu_utilization medians `scripts/score_pi_session1.py:582-592`; clock offset `scripts/analyze_pi_run.py:126-145`; CPU time `pi/stimulus.py:14`.

## 5. Checks and reproduction

- New tests: 59 in `tests/test_analyze_pi_thermal.py`, all pass [TEST]. They cover NUL padding (trailing, leading, inside a record, a line of only NULs; the original file's hash unchanged), a malformed line (truncated JSON, not JSON, not an object, invalid UTF-8, a torn last line after padding), a missing feature (a sample without cpu_utilization or cpu_temperature_c, unusable values), an empty window (fewer than 10 readings, a phase without readings, a phase with one reading, an empty file, no sample records), bucket edges on both sides, the threshold and re-arm comparisons (including a floating-point case), phase boundaries, the parse of the rules note and of the results note, and that the tool imports only the standard library and has no write call. Answers in the tests were worked out by hand.
- Mutation check (copies of the tool outside the repository, tests pointed at them by `PI_THERMAL_PATH`): 42 deliberate bugs, 41 caught. The one not caught replaces `break` by `continue` in the horizon loop; that changes speed only (the later pairs are rejected by the bucket function anyway), so it is an equivalent mutant. The control run (unmutated copy) is green.
- Full suite, `python -I -B -m unittest discover -s tests -t .`: 883 tests, OK, 10 skipped [TEST]. The results note records 824 tests, 10 skipped before this work [RN]; 824 + 59 = 883.
- Independent recomputation: a separate scratch script outside the repository, sharing no code with the tool and using other algorithms (brute-force pair loops, run grouping and merging for the debounced episodes, an index offset of 5 readings for the 15 s change, bisect for phase membership), re-derived the hold-last cells, the threshold table and its episode tables and the 29 phase rows from [R] and [S] and compared them with the tool's printed report: 475 comparisons, 0 mismatches. It reports a mismatch for each of 4 numbers I altered in a copy of the report, so it can fail.
- Reproduction of the results note: of the numbers I was asked to compare, the 30 values (n and MAE for the 5 all-origins buckets, and for the 10 first-half / second-half cells) are all equal to [RN] at 3 decimals; none could not be reproduced. Not attempted: the transition-origin view, the window-mean and predictor columns and the two utilization features of [RN], and every other number in it.
- The equality depends on the bucket convention. [RU] does not say on which side of an edge a pair lies; the left-closed choice is the one written in [RN] (implementation choice 5) and was used. With right-closed buckets the n of the first bucket is 3688 instead of 3064 [R] (full table in section 1).
- Input files unchanged [HASH], identical at the start and the end of the work:
  - `receiver_20261030T051323Z.jsonl` `80542581cbc3ff3f621c8df9861c24d6a213cab699f1304fd23da077989e4104`
  - `stimulus_pred1.jsonl` `feaea8fbe9d2805e4b57121eeb40db73ecfb6d09ec8afeb403ca301ae3278386`
  - `PI_PREDICTION_RULES_2026-10-29.md` `71bab657c85c34dc30ca1d675812377c514c088bf9896d897eeb702dacabbee2`
  - `PI_PREDICTION_RESULTS_2026-10-30.md` `7b807dbf6b8eb88d5f7322debe85b9f8a7d2f6bee3bad81602234ee3ecf1722f`
- The code that produced the tables [HASH]: `scripts/analyze_pi_thermal.py` `c9d47b9d5cecc852f720d6c0fbcad861095807920955790efcaf49477fc501c1`; `tests/test_analyze_pi_thermal.py` `ce0cc53d3b581b36f8b01a82c197881e94eef20ee0c0a92260ce617717a56846`. The tables above are the output of that tool version (its own hash is printed at the top of them).
- Command (from the repository root):

```
python -I -B scripts/analyze_pi_thermal.py --receiver notes/_pi_runs/receiver_20261030T051323Z.jsonl --stimulus notes/_pi_runs/stimulus_pred1.jsonl --rules notes/PI_PREDICTION_RULES_2026-10-29.md --results notes/PI_PREDICTION_RESULTS_2026-10-30.md
```

## Seen in the tables, not explained

- `mem100_r2` has 31 temperature readings; every other 90 s phase has 30 [R, S].
- `mem100_r2` has a memory_utilization range of 27.55 to 33.64 %; `mem100_r1` has 33.46 to 33.51 % [R].

## Not verified

- **Steady state.** Nothing here shows that the temperature had settled at the end of any phase. The longest phases are the 300 s idle start and the 90 s load phases [S]; the table gives the change over the last 15 s, and 15 s of readings cannot show a steady state in either direction.
- **Ambient temperature.** Not in any input. The first reading, 48.312 C [R], is a reading of the SoC sensor, not of the room.
- **Case, heat sink, fan, enclosure, placement, power supply.** Not recorded in any input. Nothing in this note says how they affected the readings.
- **Whether the clock dropped to 1.2 GHz, or to any other speed.** Not examined: the tool does not read `cpu_frequency_khz`, so the note says nothing about it. The receiver log does carry that feature in each sample (the first two values, seen when I looked at the file's shape, are 1 400 000 kHz [R]), so the file could be asked; it was outside this brief. A frequency reading every 3 s [R] would not show a dip between two readings, and [RN] states that no throttled value is in any file.
- **That the highest reading is the highest temperature.** The readings are one instant every 3 s [R]; a peak between two readings is not in the data. "Peak" in section 2 means the highest reading. Minutes in section 2 are an estimate (readings x median spacing), not a measurement of the time above a level.
- **Sensor accuracy.** The sensor moves in steps of 0.538 C (44 distinct values in the run, per [RN]); the temperature in these inputs was not compared with any other thermometer.
- **The clock.** [R] and [S] timestamps are both taken to be the Pi's wall clock and not to have stepped during the run, as in [RN]; no input shows it. Phase membership rests on it.
- **cpu_utilization at a phase edge.** Its entries carry a `window_ms` field (values listed under Inputs); this note does not check what span a value averages over, so the first samples of a phase may include time from the previous phase.
- **The episode counts depend on the rule.** The debounce level (0.54 C, the brief's value and about one sensor step per [RU]) was not varied.
- **Student-reported facts** in [RN] (throttle flags, clock synchronization, the starting temperature, the hotspot link) are not in any file and were not used.
- **That this equals the hold-last method of the results note in general.** It equals its printed cells on this run; it does not show the convention is the right one.
- **One run, one device.** Nothing here says how another run or another Pi would look.
