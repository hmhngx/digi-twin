# Pi application-level session: results (session of Monday 2026-11-09)

**STATUS: EXPLORATORY. NOT VALIDATED.** Frozen model v0 was scored as it is; nothing was refitted or tuned. Written 2026-11-10 after the scorer's one run on the real data (repository HEAD 6875ba6). The rules are `notes/PI_APPS_SESSION_RULES_2026-11-08.md` (pre-registered, unchanged). This note makes no claim that the Pi will or will not overheat, that memory raises temperature, or that the four programs are representative.

Where a number comes from is named beside it. `stdout:L<n>` = line n of `notes/PI_APPS_SESSION_SCORE_2026-11-09.stdout.txt` (the scorer's output, saved unchanged). `facts` = read-only scripts run on 2026-11-10 over the receiver log, the runner log and the sender logs (the scripts are not in the repository; their output was shown in the working session). Times are the Pi clock unless stated.

## 1. What was run

- Pre-registered schedule `pi/apps_schedule_2026-11-08.json`: 15 phases, 3720 s planned (runner start record `total_s` 3720; facts). Runner start to end record: 3725.965 s (facts).
- Programs (`notes/PI_APPS_CHOSEN_2026-11-09.md`, config `pi/apps_config_2026-11-09.json`): **A1** ffmpeg encoding a generated test pattern; **A2** xz compressing random bytes; both are real programs. **A3** a Python script that allocates 150 MiB and touches every 4096th byte once a second; **A4** a Python script that hashes a buffer in a loop; both are scripted workloads written for this session. **burn4**: four busy-loop processes, one per core, for the `full_load` phase.
- The memory estimates in the config (A1 100, A2 120, A3 150, A4 20 MiB) are **guesses**, not measurements. The runner uses them only for its pre-start memory check. The measured footprints are in section 4.
- Provenance: `apps_sha256` and `schedule_sha256` in the runner's start record match the committed files (stdout:L31). Frozen model v0 hash matches (stdout:L2). The scorer's tests (81 of 81) and the ask tool's tests (71 of 71) passed before the scoring run (`python -m unittest`).
- The runner's thermal guard was 80.0 C (start record, facts). Guard tripped: False; phases not run: none; partial session: False (stdout:L32).

## 2. The two attempts (declared)

- **Attempt 1: ABORTED, not scored, not analysed.** Files `notes/_pi_runs/apps_session.jsonl` (sha256 `cd1e1cdb65a178ee1873aeee6a4386816961b00efa7174b70afcdd396eaf4f12`) and `notes/_pi_runs/receiver_20261110T024333Z.jsonl` (sha256 `f297b9ed580891881a8031bee227b6864c7f98711dc3b903ac0c3ec0dd54e660`), kept. Its runner log has 3 completed phases and ends with reason SIGINT during `A2_alone` (phase status interrupted, 129.5 s of wall time); its receiver log holds 131 samples, seq 0 to 130 (facts, record counts only). Per the operator, it was aborted because the data path stalled; that reason is not in the logs and **the cause of the stall is not established**.
- **Attempt 2: completed, 15 of 15 phases.** Files `apps_session_2.jsonl` (sha256 `eec7a6aab6343fc5a978f38d59ff893fb0e16fc645f7672a82e99fe12a10dc95`) and `receiver_20261110T030822Z.jsonl` (sha256 `bee5ec9d6a6ffb2f231151473365ead30a95197f8e04c7e721382f03c20ebdc0`). End record: reason completed, phases_completed 15; every phase_end status completed; no app skipped (facts). All 14 app stops were `stopped_by` duration (stdout:L17 to L30). Everything below is attempt 2.

## 3. Data integrity

All from `facts` unless a stdout line is given.

- **Receiver log:** 1570 `sample` records, seq 0 to 1569, 1570 distinct seqs, 0 duplicates, 0 gaps, `missed` sum 0 (stdout:L12). The log also holds 1 `start` and 84 `probe_served` records; they are not samples and are not counted (the scorer keeps only `type == sample`, `scripts/score_pi_apps_session.py` line 226). All 1570 samples have status `applied` and `ntp_synchronized` true.
- **Where the samples fall:** 187 before the runner's start (seq 0 to 186), **1241 inside the scored span** (seq 187 to 1427), 142 after the runner's end record (seq 1428 to 1569).
- **The one sample with `ditto` = failed (stdout:L13): seq 1453.** status applied, missed 0, no rejected features, `patched_at_ms` empty. It was measured 75.027 s **after the runner's end record**, inside no phase. The scorer tallies the `ditto` value but does not filter on it; the scored pairs need origin and target inside the span (`scripts/score_pi_apps_session.py` line 476), so this sample is in no phase statistic and no scored pair. The other 1569 samples have `ditto` ok.
- **Receive lag** (`received_at_ms` minus `sent_at_ms`, p95 by nearest rank): whole log, n 1570: p95 443 ms, max 584 ms (seq 1218). Scored span, n 1241: p95 441 ms, max 584 ms. The lag is the laptop clock minus the Pi clock, so it includes the offset between the two clocks; the receiver's own probes logged `offset_ms` between 348.5 and 430.5 (median 398.8, n 84). It is not a transit time.
- **Spacing of readings:** 3.000 s median; 32 gaps longer than 3.5 s (largest 5.107 s), **none inside the scored span**.
- **Sender against receiver** (counts only; `sender_apps2_stdout.log`, `sender_apps2_stderr.log`):

| Count | Value |
|---|---|
| seqs the sender logged as applied (seq 28 to 1569) | 1539 |
| `send failed ... TimeoutError` lines (distinct seqs; seq 0 to 27, 1565 to 1567, 1570 to 1637) | 99 |
| sender's closing line | "1539 sent ok, 99 failed" |
| seqs the sender attempted (0 to 1637, no gaps) | 1638 |
| seqs both applied and timed out | 0 |
| logged by the receiver but not "applied" at the sender | 31 (all 31 had a timeout line: seq 0 to 27 and 1565 to 1567) |
| applied at the sender but not logged by the receiver | 0 |
| attempted by the sender but never logged by the receiver | 68 (seq 1570 to 1637, all with a timeout line; the receiver recorded nothing after its seq 1569) |
| timeout lines inside the scored span | 0 |

- **Sender-side timeouts did not mean data loss:** the 31 timed-out sends in the receiver's range are in the receiver log, with a lag of 373 to 475 ms (median 386). Whether the 68 sends after seq 1569 arrived cannot be told from the receiver log. The sender also logged one warning that the receiver reported a Ditto update failure; it carries no seq and was not matched to seq 1453.

## 4. Scorer results (copied from the output)

Scorer: `scripts/score_pi_apps_session.py`, run once, exit code 0, nothing on stderr. Report `notes/PI_APPS_SESSION_SCORE_2026-11-09.json`; profiles `notes/PI_APPS_PROFILES_2026-11-09.json`. All input files unchanged after the run (stdout:L4 to L8). **The only pre-registered decision rule is the 0.54 C margin against hold-last** (rules section 5): "better than hold-last" if the gap (MAE of hold-last minus MAE of v0) is above 0.54 C, otherwise "no difference claimed"; no verdict of "worse" is defined. There is **no pre-registered criterion** for how small an absolute error must be, so the errors are given without a verdict. v0 is given the CPU load that actually happened; hold-last is not (stdout:L1).

**Footprints** (percentage points, mean over the app phase minus mean over `idle_baseline`, both from 60 s after the start; stdout:L54 to L58). Baseline cpu mean 0.200, memory mean 23.583 (n 80).

| App | cpu_pp (sd of readings) | mem_pp |
|---|---|---|
| A1 | 27.431 (0.170) | 4.735 |
| A2 | 25.132 (0.068) | 10.451 |
| A3 | 0.893 (0.299) | 17.076 |
| A4 | 25.027 (0.071) | -0.276 |
| burn4 (full_load, n 100) | 99.800 (0.000) | -0.289 |

Every single-app and multi-app phase has a higher mean cpu than the baseline (stdout:L34). `idle_baseline` temperature range 48.312 to 49.926 C, n 100 (stdout:L33).

**Phases** (stdout:L37 to L51; readings from 60 s after the phase start to the stop request; temperature in C, cpu in %):

| Phase | Level | n | Temp mean | Temp max | cpu mean |
|---|---|---|---|---|---|
| idle_baseline | 0 | 80 | 49.180 | 49.926 | 0.20 |
| A1_alone | 1 | 80 | 58.689 | 60.148 | 27.63 |
| rest_A1 | 0 | 20 | 52.616 | 53.692 | 0.17 |
| A2_alone | 1 | 80 | 58.722 | 60.148 | 25.33 |
| rest_A2 | 0 | 20 | 53.154 | 53.692 | 0.15 |
| A3_alone | 1 | 80 | 53.127 | 54.230 | 1.09 |
| rest_A3 | 0 | 20 | 51.002 | 51.540 | 0.17 |
| A4_alone | 1 | 80 | 59.987 | 60.686 | 25.23 |
| rest_A4 | 0 | 20 | 53.262 | 53.692 | 0.19 |
| A1_A2 | 2 | 80 | 61.849 | 63.376 | 52.78 |
| A1_A2_A3 | 3 | 80 | 63.497 | 64.452 | 53.57 |
| A1_A2_A3_A4 | 4 | 80 | 71.675 | 73.598 | 78.43 |
| rest_after_apps | 0 | 40 | 57.229 | 59.610 | 0.18 |
| full_load | burn4 | 100 | 74.572 | 77.902 | 100.00 |
| final_rest | 0 | 80 | 57.054 | 61.224 | 0.21 |

**Whole session** (stdout:L61 to L67): 6591 pairs; 255 skipped because the target was outside the span. Errors in C; bias = prediction minus actual.

| h (s) | n | v0 MAE | v0 bias | hold-last MAE | hold-last bias | gap | scorer verdict |
|---|---|---|---|---|---|---|---|
| 15 | 1136 | 1.487 | -1.315 | 0.729 | -0.005 | -0.758 | no difference claimed |
| 30 | 1131 | 2.129 | -1.944 | 1.216 | -0.003 | -0.914 | no difference claimed |
| 60 | 1121 | 2.582 | -2.399 | 2.222 | 0.009 | -0.360 | no difference claimed |
| 120 | 1101 | 2.740 | -2.559 | 4.056 | 0.035 | 1.316 | better than hold-last |
| 240 | 1061 | 2.787 | -2.600 | 6.257 | 0.044 | 3.470 | better than hold-last |
| 300 | 1041 | 2.797 | -2.607 | 6.611 | -0.064 | 3.814 | better than hold-last |

**Full load and final rest** (stdout:L70 to L76): 1065 pairs, same 255 skipped.

| h (s) | n | v0 MAE | v0 bias | hold-last MAE | hold-last bias | gap | scorer verdict |
|---|---|---|---|---|---|---|---|
| 15 | 215 | 2.611 | -2.588 | 0.978 | 0.173 | -1.633 | no difference claimed |
| 30 | 210 | 3.859 | -3.859 | 1.686 | 0.461 | -2.173 | no difference claimed |
| 60 | 200 | 4.867 | -4.867 | 3.196 | 1.200 | -1.671 | no difference claimed |
| 120 | 180 | 5.349 | -5.349 | 6.244 | 3.076 | 0.895 | better than hold-last |
| 240 | 140 | 5.348 | -5.348 | 12.508 | 8.404 | 7.160 | better than hold-last |
| 300 | 120 | 5.081 | -5.081 | 15.046 | 11.576 | 9.965 | better than hold-last |

In plain words: at h = 15, 30 and 60 s the gap is negative (hold-last has the lower MAE) and the rules give no verdict for that; at h = 120, 240 and 300 s the gap is above 0.54 C in both sets. The sign of v0's bias is negative at every horizon in both sets (v0 predicted lower than the readings). Descriptive checks, no decision rule (stdout:L79 to L80): v0 signed bias on whole-session pairs whose target is above 69.0 C: n 1182, -5.119 C; readings above 70.908 C: 146; session maximum 77.902 C. The sensor step is 0.538 C (stdout:L81).

## 5. Descriptive facts (no causal claim)

`cpu_frequency_khz` and the maximum temperature per phase, from the receiver samples (facts). Interval A is the scorer's (60 s after the phase start to the stop request); interval B is the whole phase including its first 60 s. The interval-A maxima equal the scorer's table for all 15 phases.

| Phase | n (A) | cpu_frequency_khz min / median / max (A) | Temp max, A | Temp max, B |
|---|---|---|---|---|
| idle_baseline | 80 | 600000 / 600000 / 1400000 (2 readings at 1400000) | 49.926 | 49.926 |
| A1_alone | 80 | 1400000 / 1400000 / 1400000 | 60.148 | 60.148 |
| rest_A1 | 20 | 600000 / 600000 / 600000 | 53.692 | 58.534 |
| A2_alone | 80 | 1400000 / 1400000 / 1400000 | 60.148 | 60.148 |
| rest_A2 | 20 | 600000 / 600000 / 600000 | 53.692 | 57.996 |
| A3_alone | 80 | 600000 / 1400000 / 1400000 (14 at 600000, 2 at 700000, 64 at 1400000) | 54.230 | 54.230 |
| rest_A3 | 20 | 600000 / 600000 / 600000 | 51.540 | 53.154 |
| A4_alone | 80 | 1400000 / 1400000 / 1400000 | 60.686 | 60.686 |
| rest_A4 | 20 | 600000 / 600000 / 600000 | 53.692 | 59.072 |
| A1_A2 | 80 | 1400000 / 1400000 / 1400000 | 63.376 | 63.376 |
| A1_A2_A3 | 80 | 1400000 / 1400000 / 1400000 | 64.452 | 64.452 |
| A1_A2_A3_A4 | 80 | 1400000 / 1400000 / 1400000 | 73.598 | 73.598 |
| rest_after_apps | 40 | 600000 / 600000 / 600000 | 59.610 | 70.908 |
| full_load | 100 | 1400000 / 1400000 / 1400000 | 77.902 | 77.902 |
| final_rest | 80 | 600000 / 600000 / 1400000 (2 readings at 1400000) | 61.224 | 76.826 |

**Peak of the session (facts):** 77.902 C, one reading (seq 1326), in `full_load`, 354.152 s into that phase (3419.990 s after the runner's first phase start). The maximum over all 1570 samples is the same value. It is above 75 C and below the runner's 80 C guard; 55 readings inside the span were above 75.0 C and none was at or above 80.0 C. (75 C is the "overheat" figure the student relayed from the professor, `notes/PI_THERMAL_RULES_2026-10-31.md`. Rules section 10 of the session forbids claims about 75 C other than as an extrapolation, written when no data had reached it; this paragraph only counts readings against two numbers and says nothing about overheating.)

## 6. The Pi's throttled flag

`throttled=0x80000` was read before attempt 2 (`pi_state_apps_before_real_2.txt`) and after it (`pi_state_apps_after_real_2.txt`); the two earlier state files of that night (before the rehearsal, before attempt 1) read the same (facts). Per the operator it was set before the session by a short pre-test, so it says nothing about the run. Not interpreted.

## 7. Limits

- **Frozen model v0, nothing refitted.** One scoring run; no threshold, margin or horizon changed. A model fitted on this data would be v1 and is not made here.
- **Memory is not in the model** (v0 has no memory term); the effect of memory on temperature is not identified.
- **v0 is known to under-predict late in sustained load** (expectation E1 in the freeze note). The scorer's signed biases above are all negative; this note does not say why.
- **A what-if, not a forecast:** v0 is given the realised CPU load; hold-last is not. Neighbouring pairs share most of their horizon, so n overstates the information, and the 0.54 C margin is a rule, not a test.
- **One Pi, one session, fixed phase order, one phone-hotspot link.** Heat left from earlier phases is present in every phase after the first and is not separated out. The four programs are a convenience sample.
- **Outside the data of run 1:** the session reached 77.902 C and a 360 s hold at full CPU; v0 was fitted up to 70.908 C and 90 s holds. `notes/PI_APPS_COVERAGE_EXTRA_2026-11-09.json` records these two numbers as the observed range only. Observed is not validated; whether v0 is good enough in that range is decided from the error numbers in section 4, not here.

## 8. Not verified

- Whether Ditto-to-Grafana worked after the cold restart.
- The cause of the stall that ended attempt 1, and why the receiver recorded nothing after its seq 1569 while the sender kept sending until seq 1637.
- Whether the 68 sends after seq 1569 reached the receiver.
- Whether the sender's one Ditto warning belongs to seq 1453.
- The clock offset of about 0.4 s between the Pi and the laptop (probe `offset_ms`, section 3) is reported as logged; its cause is not looked at.
- The coverage-extra file was run once offline on the last logged sample of the session log (stale-limit flag raised, the state age printed in the output), never on a live state; the verdict of that run is not interpreted.
- What the pre-test did before the session, and what the throttled flag meant.

## Files and hashes

The scorer ran on Windows and wrote its three outputs with CRLF line ends; git stores them with LF (`core.autocrlf` is true here). Removing the CRs from the written files gives exactly the committed bytes (checked). So each of those three files has two hashes: the one of the file as written (this checkout) and the one of the committed blob (an LF checkout). The coverage-extra file has LF only.

| File | sha256 as written (CRLF) | sha256 of the committed blob (LF) |
|---|---|---|
| `notes/PI_APPS_SESSION_SCORE_2026-11-09.json` | `a8da0f2127b86fed80fde209482afcd0d0cbb25c059398d05bce111605807c1c` | `7af31a77551c25c867173438cee7d999dd54490591cd24679da895d4378faeb2` |
| `notes/PI_APPS_SESSION_SCORE_2026-11-09.stdout.txt` | `109356a63c6ffa1077aeface7de66603808fcda23534387b834b9455147ff999` | `61203fb9b92bd621f8ca9f7c29249457516d70bc8f3e8e0e46ae7b4cb44ac5b0` |
| `notes/PI_APPS_PROFILES_2026-11-09.json` | `2f291bc4fd5d940c5f6c04f8f08fc2c45eaa769cc1a7295db659bc51cb7ffd5c` | `a4b47055301790e60a44f940d2702c5d96f292ccf6c02df3aa0e3a0d48751a44` |
| `notes/PI_APPS_COVERAGE_EXTRA_2026-11-09.json` | `96002b8cc17417b5a3bcbf7d4a00bdf015a7841a27a8959b36d71ffbf5a6232a` | same |
