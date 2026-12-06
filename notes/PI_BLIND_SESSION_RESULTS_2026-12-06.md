# Blind Pi session of 2026-12-06: results of the one registered scoring

**BLIND SESSION RESULT. Rules registered in notes/PI_PHASE1_PREREG_2026-12-04.md. Blind to the models and the schedule, not to the analyst. No electrical-draw measurement exists on a Pi 3 B+.**

## 0. What was scored

- scorer sha256 (LF): `4f1889f41b2a7cfa77ac3c6ce422888ec9a367ff6a25d65de25e1debb83ec1c0`
- pre-registration note sha256 (LF): `3e2171d383df463ccbd9c77f7e0b270685678c615f4a844d5f28833a875a4e34`

| input | sha256 (LF) |
|---|---|
| receiver | `ddba80e7ec54bcafaa30aec5b1c9aa6aaeaa93556661de887ad4f9a3223e9226` |
| stimulus | `5a6b6a08e42efa82bc2e3e65657d5318aa0e12eea30c6144aa40b57e1fd44749` |
| logger | `5f03b595f82357a6fa902747beab6a96a26a453f996cf2a941bb8e7cc1476cd2` |

Labels: not_settled

- end of the runner's log: completed; phases completed: 19; phases logged: 19 of 19 registered
- readings 1480; eligible pairs 1277; in-span pairs not scored 0 (share 0.000); blocks 19 (with 5 pairs or more: 19)

## 1. K1 to K6 (section 4.6 of the note; mechanical)

| model | criterion | outcome | value | threshold | n |
|---|---|---|---|---|---|
| v0 | K1 | not met | 0.518 | 0.349 | 1277 |
| v0 | K2 | not met | 0.511 | 0.373 | 646 |
| v0 | K3 | not met | 0.527 | 0.379 | 631 |
| v0 | K4 | met | 0.239 | 0.269 | 1277 |
| v0 | K5 | not met | 0.331 | 0.509 | 1277 |
| v0 | K6 | not met | 5 | 13 | 19 |
| v1 | K1 | not met | 0.429 | 0.349 | 1277 |
| v1 | K2 | not met | 0.410 | 0.373 | 646 |
| v1 | K3 | not met | 0.449 | 0.379 | 631 |
| v1 | K4 | met | 0.032 | 0.269 | 1277 |
| v1 | K5 | not met | 0.435 | 0.509 | 1277 |
| v1 | K6 | not met | 7 | 13 | 19 |

- v0 satisfactory on this session: no; v1: no. Hold-last is the reference and cannot be the answer.

## 2. Interval table, all pairs (F0), raw errors in C

| readings ahead | n | hold-last MAE | v0 MAE (class) [bootstrap ratio range] | v1 MAE (class) [bootstrap ratio range] | v0 removed share | v1 removed share | v0 lean share | v1 lean share | step-limited |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 1277 | 0.403 | 0.518 (loses) [1.21 to 1.36] | 0.429 (loses) [1.04 to 1.09] | 0.03 | 0.02 | 0.13 | 0.00 | yes |
| 2 | 1276 | 0.486 | 0.753 (loses) [1.39 to 1.67] | 0.516 (loses) [1.01 to 1.11] | 0.06 | 0.05 | 0.20 | 0.01 | yes |
| 3 | 1275 | 0.606 | 0.997 (loses) [1.46 to 1.79] | 0.618 (no clear difference) [0.97 to 1.07] | 0.09 | 0.08 | 0.22 | 0.01 | no |
| 5 | 1273 | 0.795 | 1.449 (loses) [1.58 to 2.04] | 0.837 (loses) [0.97 to 1.13] | 0.13 | 0.14 | 0.23 | 0.01 | no |
| 7 | 1271 | 1.006 | 1.835 (loses) [1.56 to 2.07] | 1.078 (loses) [0.98 to 1.16] | 0.17 | 0.20 | 0.22 | 0.01 | no |
| 10 | 1268 | 1.303 | 2.282 (loses) [1.49 to 2.01] | 1.447 (loses) [1.00 to 1.23] | 0.21 | 0.28 | 0.21 | 0.01 | no |
| 15 | 1263 | 1.778 | 2.798 (loses) [1.35 to 1.82] | 2.042 (loses) [1.03 to 1.28] | 0.27 | 0.37 | 0.19 | 0.01 | no |
| 20 | 1258 | 2.212 | 3.168 (loses) [1.23 to 1.66] | 2.590 (loses) [1.05 to 1.31] | 0.31 | 0.45 | 0.17 | 0.01 | no |
| 30 | 1248 | 3.051 | 3.803 (loses) [1.09 to 1.44] | 3.632 (loses) [1.07 to 1.35] | 0.41 | 0.57 | 0.13 | 0.01 | no |
| 50 | 1228 | 4.331 | 4.689 (loses) [0.96 to 1.25] | 5.093 (loses) [1.07 to 1.33] | 0.51 | 0.67 | 0.10 | 0.01 | no |
| 70 | 1208 | 5.284 | 5.360 (no clear difference) [0.89 to 1.16] | 6.159 (loses) [1.07 to 1.30] | 0.57 | 0.72 | 0.08 | 0.01 | no |
| 100 | 1178 | 6.418 | 6.459 (no clear difference) [0.87 to 1.14] | 7.670 (loses) [1.06 to 1.32] | 0.64 | 0.77 | 0.06 | 0.01 | no |

Crossover (the smallest tested interval from which the model beats hold-last at every longer tested one): v0 n/a, v1 n/a.
The bootstrap ranges resample whole blocks (seed 20261204); for 20 readings or more an origin's window crosses blocks, so the range is too narrow.
Every other stratum, the 5th and 95th percentile of the miss and the natural-change quantiles are in the JSON file.

## 3. Predictions written before the data existed (section 4.8)

| id | prediction | status | values |
|---|---|---|---|
| BP1 | at 1 reading both v0 and v1 lose to hold-last: skill ratio >= 1.05 | met | {"n": 1277, "ratio": {"v0": 1.2873255088331608, "v1": 1.0658086507712197}} |
| BP2 | at 5 readings neither model beats hold-last: skill ratio >= 1.00 for both | met | {"n": 1273, "ratio": {"v0": 1.8212436539163022, "v1": 1.051844123436801}} |
| BP3 | at 100 readings the oracle removes at least half of the miss: removed share >= 0.5 for both models | met | {"n_oracle": {"v0": 1178, "v1": 1178}, "removed_share": {"v0": 0.6432141411334705, "v1": 0.7745125906346406}} |
| BP4 | v0 leans warm when idle: bias in the idle regime >= 0.0538 C at one reading | met | {"bias_c": 0.19768492731628287, "n": 189} |
| BP5 | at 100 readings v0 beats hold-last: skill ratio <= 0.95 | not met | {"n": 1178, "ratio_v0": 1.0063126657866748} |

## 4. QW-1, the resting temperature (section 4.7)

- opening idle level `L_open` = 51.268 C over 180 readings; settle range of the last 300 s 1.614 C (settled: no)
- range of the four idle levels 3.945 C; class **CONSISTENT WITH**
- the class would change from NOT DECIDABLE only below 47.244 C or above 49.259 C

No room reading exists, so attributing any shift to ambient stays NOT TESTABLE.

## 5. QW-2, throttling and clock on the hot hold (section 4.9)

- logger given: yes; hardware rows in the span 221; rows at or above 61 C: 67 (usable 67, unreadable 0); rows showing the soft limit: 67
- soft limit on this board: **engaged**
- clock effect on the miss: **NOT EVALUABLE**

## 6. What this cannot show

- One board, one room, one sensor with a 0.538 C step. A generator of the same kind as run 1; no new program.
- Blind to the models and to the schedule only: the rules were written after three other sessions had been looked at.
- The oracle variants use information not available at prediction time and are descriptive only.

Amendments: none.
