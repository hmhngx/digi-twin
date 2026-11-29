# Pi twin temperature accuracy by interval: hold_last, v0 and v1

**exploratory; in these recorded sessions; not a blind test**

- source file: `PI_NEXT_VALUE_EVAL_RESULTS_2026-11-20.json`
- source sha256 (CRLF replaced by LF): `82583e668d0f54499cb3acf2a04c62d7f85800881541516f0065d9c6d4107b0f`
- made by `scripts/tabulate_pi_interval_accuracy.py`, which copies stored numbers. It runs no model and computes no new error; it rounds for display and names the smallest of the three stored MAE values.

## How to read the table

- All scored pairs (stratum `F0:all`), raw errors: predictions are not rounded to the sensor step. MAE and bias are in C.
- Bias is signed, prediction minus actual: a positive value means the predictions were on average warmer than the readings.
- hold_last predicts that the last reading stays. v0 and v1 use the CPU % known at prediction time and hold it for the whole interval. One reading is about 3 s.
- n is the number of scored pairs, the same for the three methods in a row. Neighbouring pairs are not independent samples.
- "lowest MAE" compares the stored values before display rounding. It is a ranking, not a test of whether a gap is larger than sampling noise.
- Sessions are not pooled. The oracle variants of the source, which use information not available at prediction time, are left out.

Data roles recorded in the source (in-sample: the session was used to fit that model, so the score there is not a score on unseen data; out-of-sample sessions are still not blind):

- run 1 (2026-10-30): v0 in-sample, v1 in-sample
- Monday (2026-11-09, second attempt): v0 out-of-sample, v1 in-sample
- Saturday trial set (14 Nov): v0 out-of-sample, v1 out-of-sample

## Table

| session | readings ahead | about s | n | hold_last MAE | v0 MAE | v1 MAE | hold_last bias | v0 bias | v1 bias | lowest MAE |
|---|---|---|---|---|---|---|---|---|---|---|
| run 1 (2026-10-30) | 1 | 3 | 660 | 0.460 | 0.549 | 0.487 | -0.005 | +0.144 | +0.088 | hold_last |
| run 1 (2026-10-30) | 5 | 15 | 656 | 1.242 | 1.640 | 1.267 | -0.023 | +0.540 | +0.399 | hold_last |
| run 1 (2026-10-30) | 20 | 60 | 641 | 3.068 | 3.513 | 3.454 | -0.105 | +0.912 | +1.124 | hold_last |
| run 1 (2026-10-30) | 100 | 300 | 561 | 7.930 | 6.388 | 7.542 | -0.835 | +0.464 | +1.541 | v0 |
| Monday (2026-11-09, second attempt) | 1 | 3 | 1240 | 0.379 | 0.551 | 0.401 | -0.004 | -0.280 | -0.034 | hold_last |
| Monday (2026-11-09, second attempt) | 5 | 15 | 1236 | 0.714 | 1.595 | 0.722 | -0.020 | -1.065 | -0.156 | hold_last |
| Monday (2026-11-09, second attempt) | 20 | 60 | 1221 | 2.165 | 3.098 | 2.070 | -0.088 | -1.968 | -0.460 | v1 |
| Monday (2026-11-09, second attempt) | 100 | 300 | 1141 | 6.801 | 6.185 | 6.639 | -0.828 | -2.484 | -0.954 | v0 |
| Saturday trial set (14 Nov) | 1 | 3 | 2597 | 0.363 | 0.622 | 0.430 | -0.000 | +0.503 | +0.164 | hold_last |
| Saturday trial set (14 Nov) | 5 | 15 | 2593 | 0.478 | 2.027 | 0.870 | -0.002 | +1.905 | +0.744 | hold_last |
| Saturday trial set (14 Nov) | 20 | 60 | 2578 | 1.022 | 3.651 | 2.411 | -0.004 | +3.422 | +2.121 | hold_last |
| Saturday trial set (14 Nov) | 100 | 300 | 2498 | 3.660 | 4.755 | 4.786 | -0.031 | +3.537 | +3.284 | hold_last |
