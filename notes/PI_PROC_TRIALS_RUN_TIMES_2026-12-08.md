# Clock times of the Saturday trial set (14-15 Nov 2026), recorded from the raw files

Written 2026-12-08, laptop only. Nothing was run on the Pi. The raw files were read and not changed. The numbers below were produced by a script that reads them, not typed by hand.

## Why this note exists

The raw files are in `notes/_pi_runs/`, which is git-ignored, and `scripts/check_report_draft.py` never reads that folder. The trials report (`notes/PI_PROC_TRIALS_REPORT_2026-11-15.md`) holds no clock times. Before this note, the only tracked statement of when the trial set ran was the date, in the results note `notes/PI_NEXT_VALUE_EVAL_RESULTS_2026-11-20.md` (line 36, "Saturday trial set (14 Nov)"); no tracked file gave a clock time. This note records the times so that a report line can cite a tracked file.

## What is confirmed and by whom

- **Confirmed by the user, from their own memory, on 2026-12-08:** the ten-trial run happened on Saturday 14 Nov 2026. The user did not confirm the clock times in words.
- **From the Pi's clock (machine record):** the clock times below.
- **Not known from any file read:** why the run was on Saturday when the runbook (`notes/PI_PROC_TRIALS_RUNBOOK_2026-11-10.md`, line 1) is titled Thursday 12 Nov 2026. The files keep the prefix `thu_`.
- **Not recorded in these files:** whether the Pi's clock was synchronised. The board has no hardware clock (report section 7.1).

## Source files (git-ignored, read-only)

| file | bytes | sha256 |
|---|---|---|
| `smoke_1.jsonl` | 226944 | `5fc65edc7798f9b49061a116bc2dea28c46dfb640d8200e1dd5292d7f3161c4a` |
| `thu_logger.jsonl` | 3058471 | `6da284e448cafc9f72de671da4eae698102736a797b2af90b535c831f8bd842d` |
| `thu_events.jsonl` | 13722 | `7019462b3def2584166fd0d0b681a8c73956a6032e1c58ee399c5ea5d756d184` |

The hashes of `thu_logger.jsonl` and `thu_events.jsonl` are the same as the ones in the provenance block of `notes/PI_PROC_TRIALS_REPORT_2026-11-15.md` (lines 8 and 10).

## Times

Eastern time is EST (UTC-5) on both dates, because daylight saving ended on 1 Nov 2026. Each time is the `t_epoch_ms` of the record named, from the Pi's clock, cut to the second.

| what | record | UTC | Eastern |
|---|---|---|---|
| smoke test, logger start | `smoke_1.jsonl` `start` | 2026-11-15 03:18:32 | Sat 2026-11-14 22:18:32 |
| smoke test, logger end (`completed`, 200 samples) | `smoke_1.jsonl` `end` | 2026-11-15 03:28:29 | Sat 2026-11-14 22:28:29 |
| trial logger start | `thu_logger.jsonl` `start` | 2026-11-15 03:32:48 | Sat 2026-11-14 22:32:48 |
| runner start (opening idle window begins) | `thu_events.jsonl` `start` | 2026-11-15 03:35:18 | Sat 2026-11-14 22:35:18 |
| runner end (`completed`, 10 of 10 trials) | `thu_events.jsonl` `end` | 2026-11-15 05:45:14 | Sun 2026-11-15 00:45:14 |
| trial logger end (`SIGINT`, 2700 samples) | `thu_logger.jsonl` `end` | 2026-11-15 05:47:47 | Sun 2026-11-15 00:47:47 |

The runner was active for 7796 s (129 min 56 s). The last four trials (T07 to T10) end after midnight, so the set started on Saturday evening and finished on Sunday 15 Nov.

## The ten trials

Eastern time, to the second. `run` is the 300 s window in which the program runs (or nothing, for a control).

| id | trial start | run start | run end | trial end |
|---|---|---|---|---|
| T01_A1_b1 | Sat 2026-11-14 22:40:18 | Sat 2026-11-14 22:41:18 | Sat 2026-11-14 22:46:18 | Sat 2026-11-14 22:55:00 |
| T02_A2_b1 | Sat 2026-11-14 22:55:00 | Sat 2026-11-14 22:56:00 | Sat 2026-11-14 23:01:00 | Sat 2026-11-14 23:09:40 |
| T03_A3_b1 | Sat 2026-11-14 23:09:40 | Sat 2026-11-14 23:10:40 | Sat 2026-11-14 23:15:40 | Sat 2026-11-14 23:16:41 |
| T04_A4_b1 | Sat 2026-11-14 23:16:41 | Sat 2026-11-14 23:17:41 | Sat 2026-11-14 23:22:41 | Sat 2026-11-14 23:32:41 |
| T05_CTL_b1 | Sat 2026-11-14 23:32:41 | Sat 2026-11-14 23:33:41 | Sat 2026-11-14 23:38:41 | Sat 2026-11-14 23:39:42 |
| T06_A4_b2 | Sat 2026-11-14 23:39:42 | Sat 2026-11-14 23:40:42 | Sat 2026-11-14 23:45:42 | Sat 2026-11-14 23:55:42 |
| T07_A3_b2 | Sat 2026-11-14 23:55:42 | Sat 2026-11-14 23:56:42 | Sun 2026-11-15 00:01:42 | Sun 2026-11-15 00:06:11 |
| T08_A2_b2 | Sun 2026-11-15 00:06:12 | Sun 2026-11-15 00:07:12 | Sun 2026-11-15 00:12:12 | Sun 2026-11-15 00:22:12 |
| T09_A1_b2 | Sun 2026-11-15 00:22:12 | Sun 2026-11-15 00:23:12 | Sun 2026-11-15 00:28:12 | Sun 2026-11-15 00:38:13 |
| T10_CTL_b2 | Sun 2026-11-15 00:38:13 | Sun 2026-11-15 00:39:13 | Sun 2026-11-15 00:44:13 | Sun 2026-11-15 00:45:14 |

## Cross-check with the laptop's clock

The files were copied from the Pi to the laptop afterwards. The laptop's modification time of each copy is later than the last record the Pi wrote, by:

| file | laptop modification time (Eastern) | seconds after the Pi's last record |
|---|---|---|
| `smoke_1.jsonl` | Sat 2026-11-14 22:29:07 | 37 |
| `thu_logger.jsonl` | Sun 2026-11-15 00:49:18 | 91 |
| `thu_events.jsonl` | Sun 2026-11-15 00:49:33 | 259 |

This assumes the modification times are the copy times; if they were the Pi's own times they would equal the last records exactly, and they do not. Read this way, the three lags are all positive and under 5 minutes. It is a consistency check, not a proof that either clock was right.

## What this note does not say

- It does not say what the trial set was run for, and it does not say whether the smoke test passed (`scripts/check_proc_smoke.py` was not run for this note).
- It does not say why the run was on Saturday and not on Thursday.
- Every statement about data means: in these recorded files.
