PI PREDICTION RUN 1 - RULES FIXED BEFORE THE RUN (written 2026-10-29, before any data from this run exists)

Purpose: observe how well simple forecasts of the Pi's real readings hold up under load. One run, one device, phone hotspot. An observation, not a validation.

Data: the receiver log of this run (sample records) and the stimulus log of this run (phase times).
Load: pi/stimulus_schedule.example.json, unchanged, no shuffle (1980 s, 29 phases).

Headline feature: cpu_temperature_c. Also reported, not headline: cpu_utilization, memory_utilization. cpu_frequency_khz is not scored (3 distinct values on 27 Oct).

Methods (each uses only real readings received before the forecast origin):
 1. hold-last: the latest real reading.
 2. window mean: the mean of the last 10 real readings.
 3. the existing predictor, twin/predictor.py, unmodified, used as it is. If it cannot handle the Pi feature names, that is reported as a result.

Scoring: every real sample is a forecast origin once 10 real readings exist. A forecast is compared only with real readings that arrive later, up to 240 s ahead. Error = absolute difference. Horizon buckets (seconds ahead): 0-15, 15-30, 30-60, 60-120, 120-240. Metric: mean absolute error (MAE) per method per bucket, with the number of scored pairs.

Two views, always both reported: (a) all origins; (b) only origins within 30 s before or after a stimulus phase boundary (from the stimulus log).

Halves: first half = origins before the start of phase cpu25_r2; second half = origins from that start on. The second half starts with a warmer Pi, so the halves are not independent replicates.

"Beats": method A beats B in a bucket only if A has the lower MAE in that bucket in both halves and in the all-origins view. Otherwise: "no clear winner". A difference smaller than one sensor step (about 0.54 C for temperature) is a tie.

Not allowed: changing these rules after seeing the data; dropping a bucket or view; writing forecasts into the twin; using forecasts to test the twin.

Run problems are reported, not hidden: a gap over 10 s between messages, a thermal-guard stop (80 C), a throttled value showing under-voltage (0x1 or 0x10000), a dropped connection.
