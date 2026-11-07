# Pi session 1: results of the read-only scoring (run of Tue 2026-10-27)

Written 2026-10-30, after the run, from the files in `notes/_pi_runs/` only. Nothing was run on the Pi, and no file other than this note was created in the repository. **This note makes no accuracy claim.** Plan and criteria: `notes/PI_SESSION1_PLAN_2026-10-13.md` (fixed before the run; this note does not change them).

Tags on every number: **[scorer output]** printed by `scripts/score_pi_session1.py` in this analysis; **[log, recomputed]** computed by me directly from the log files (throwaway scripts under the temp directory), including the printed output of `scripts/analyze_pi_run.py` and `scripts/analyze_accuracy.py`; **[typed by student]** stated in the task brief, not on disk; **[repo path:line]** read from that repository file and line. Times are UTC (`Z`) on the Pi's clock unless said otherwise; an offset `+m:ss` is the time after the sender's first message (seq 0).

**At a glance (details and caveats below).** Scorer, run on NUL-stripped copies of three damaged files: A PASS (both readings); B NOT SCORED (no `ntp check (end)` line); C PASS (both readings); D report only; E NOT SCORED (incomplete, no part failed); M1 to M3 NOT SCORED (no transitions file, as expected). The run did not follow the plan's order (the logger started 3:50 late, the stimulus 15:30 early) [log, recomputed]. The sender and the reference logger left none of their clean end markers. The `get_throttled` value was read while the run was still going [typed by student], and it has bit 19 set (soft temperature limit has occurred) [typed by student; repo notes/PI_TELEMETRY_SPEC_2026-10-11.md:271], which criterion E does not cover [repo scripts/score_pi_session1.py:86-87, 717-719].

## 1. Conditions

- **Run and session.** Run of Tue 2026-10-27 [typed by student]. Receiver log `receiver_20261027T193146Z.jsonl`. Session `c6bd8f160d83efa0` is the only session in the log: 479 `sample` records, all with that id, 1 `start` record and 28 `probe_served` records, the last two kinds carrying no session id [log, recomputed].
- **Sender.** First message (seq 0) sent 19:58:03.304Z, last in the receiver log (seq 478) 20:21:57.305Z: 479 messages, seq 0 to 478 contiguous, 1434.001 s on the Pi clock [log, recomputed]. Interval 3.0 s, Python 3.13.5, from the sender's first stdout line (the address in that line is deliberately not copied here) [log, recomputed]. Receiver started 19:31:46.665Z on its own clock, 26.3 minutes before the first message [log, recomputed].
- **Sender code.** The logs record no commit hash. The `ntp check` line format in `sender_session1.log` first appears in commit 7817f4a (`git log -S "adjtimex rc=" -- pi/pi_sender.py` returns only 7817f4a) [repo pi/pi_sender.py:310-325], so the running sender contained that change or a later one.
- **`ntp check (start)` line.** `adjtimex rc=0 status=0x2001 maxerror_us=113000 -> True; timedatectl -> True` [log, recomputed].
- **Typed by the student (not on disk):** `vcgencmd get_throttled` before the run 0x0; 0x80000 read at about 16:18 EDT (= 20:18Z) while the sender and the logger were STILL RUNNING, and no read exists after they were stopped; `cpuinfo_cur_freq` readable as the normal user: no (Permission denied); `timedatectl` before the run: synchronized yes; network: phone hotspot, wired not used [typed by student]. How the sender, the logger and the Pi were stopped: the brief left the placeholder unfilled, so this is **not recorded** [typed by student].
- **Checks of the typed facts against the logs.** All 609 reference records have `cpuinfo_cur_freq_khz` null with a `PermissionError ... Permission denied` text, which fits "not readable" [log, recomputed]. The `timedatectl -> True` in the start line fits "synchronized yes" [log, recomputed]. 16:18 EDT = 20:18Z lies at +19:57, inside the time in which the sender (to +23:54) and the logger (to +23:58) were writing [log, recomputed], which fits "still running". The hotspot cannot be checked from the logs (no network name is recorded).
- **Files and hashes** (SHA-256 computed by me [log, recomputed]; the eight values are the ones given in the task brief [typed by student]; checked before the analysis and again after the independent review, and all 8 matched both times; a third check after this note was written is in the final report, not here):

| file | SHA-256 |
|---|---|
| scripts/score_pi_session1.py | 1e174b640cff041fc26bc99ed8653cd145a4b7657013873555b63d69dc2e59bb |
| tests/test_score_pi_session1.py | bba6c4b8248b559e7558155a63cf6167089511561b05a32caec762f2b291ef51 |
| notes/_pi_runs/receiver_20261027T193146Z.jsonl | 12a9ae1ce968588aca94547bf13219c11baa6f6d2193d82be53a6e2475b31011 |
| notes/_pi_runs/sender_session1.log | e38fa7766330888c1d0f68e565308870a7956717fd54b4e8f86eba1fa4904017 |
| notes/_pi_runs/sender_session1_stdout.log | 80d48a4995af40f788069fff6ec7ba124948b844277e50458880b9f90d8b1a8e |
| notes/_pi_runs/reference_session1.jsonl | c2e0f2e3bbfcc0d7f1546bbdf3049f4db24c7f90f6cf33f884c294cca894af00 |
| notes/_pi_runs/stimulus_session1.jsonl | 3151dc8e7d610b50de049120f286a4ca0ee40203a8147851e673be0469181bfd |
| notes/_pi_runs/ps_stimulus_session1.txt | d7a78dbc28e2b93c9cc977b04561199a02675ccdd8284bfb6d1a8770542b720b |

## 2. Criteria, verbatim, with verdicts and both readings

The scorer's command, as run on the cleaned copies (section 4), had no `--transitions`: `python -I -B scripts/score_pi_session1.py --receiver notes/_pi_runs/receiver_20261027T193146Z.jsonl --session c6bd8f160d83efa0 --sender-log <copy of sender_session1.log> --reference <copy of reference_session1.jsonl> --stimulus notes/_pi_runs/stimulus_session1.jsonl --throttled-before 0x0 --throttled-after 0x80000 --cpuinfo-readable no`. Its full output is in Appendix A. The receiver log and the stimulus log are the original files; only the sender log and the reference log are copies.

### A

> A. no message with age at send above 100 ms (before the fix: 42 at 258-349 ms);

- Reading 1 (a message counts if ANY of its measurements is above): 0 messages above; all other messages at most 3 ms [scorer output]. **PASS.**
- Reading 2 (only if ALL are above): 0 messages above; all other messages at most 1 ms [scorer output]. **PASS.**
- Messages without any measurement: 0 [scorer output]. The readings agree. Per-message largest age: 1 ms in 24 messages, 2 ms in 453, 3 ms in 2; no single measurement older than 3 ms [log, recomputed].
- Verdict line: `A (reading 1): PASS` [scorer output].

### B

> B. the `ntp check (start)` and `ntp check (end)` lines each show the adjtimex verdict equal to the timedatectl answer; adjtimex None = fail;

- Start line: adjtimex -> True, timedatectl -> True, so that line passes [scorer output].
- End line: 0 present [scorer output]. The criterion needs both lines.
- Verdict line: `B: NOT SCORED (no end line)` [scorer output]. The scorer has one reading of B; there is no second one to report. The start line alone does not fail; the missing end line is why B cannot be completed (section 6 says why the line is missing).

### C

> C. over the sender-only first 10 minutes (about 200 messages, first message excluded): at most 2 cpu_utilization values above 1.0 %, none of them spaced 60-63 s apart, and at most 2 cpu_frequency_khz readings of 1400000 (live run before the fix: 45 values above 1.0 % of 853, of which 42 in the message after a timedatectl run; 1400000 in 47 of 854, of which 42 there; other messages: 3 of 811 and 5 of 812);

- Window: 199 messages after the first, span 597001 ms of 600000 ms, logger start not inside the window (dropped 0) [scorer output]. The window holds sent offsets +0:03 to +9:57 [log, recomputed].
- (i) cpu_utilization above 1.0 %: 0 of 199, limit 2, PASS [scorer output]. In the window the CPU values have median 0.08 and maximum 0.67 % [log, recomputed].
- (ii) pairs spaced 60-63 s: by sent_at_ms inclusive 0 and exclusive 0; by the CPU measured_at_ms inclusive 0 and exclusive 0; PASS [scorer output]. All four readings agree.
- (iii) cpu_frequency_khz == 1400000: **reading 1** (first message excluded) 1 of 199, PASS; **reading 2** (first message included) 2 of 200, PASS; the first message is 1400000: True [scorer output]. The one hit in the window is seq 1 (+0:03) [log, recomputed]; reading 2 adds seq 0. Reading 2 sits exactly at the limit "at most 2".
- Verdict line: `C: PASS`, with no "would differ under" suffix, so none of the scorer's other readings changes the verdict [scorer output].
- **Disclosure, not a verdict.** The plan's window ends at +10:00, but the sender went on alone until the logger started at +13:50 (section 5). Messages seq 226 and 227 (sent +11:18 and +11:21, 78 s after the window ended) have cpu_utilization 13.55 and 10.55 %, cpu_frequency_khz 1400000, and memory_utilization 25.27 % at seq 226 against 22.61 % at seq 225 and 23.56 % at seq 228 [log, recomputed]. The logs do not say what ran then. If the window had been the whole stretch before the logger start (seq 1 to 276, 276 messages), the counts would be: cpu_utilization above 1.0 %: 2 (seq 226 and 227, 3 s apart, so no pair 60-63 s apart); 1400000: 3 excluding the first message (seq 1, 226, 227) and 4 including it, against a limit of 2 [log, recomputed]. The plan did not define that window and its limits were fixed for the first 10 minutes, so I do not score it; I report it because "sender-only" is the point of C.

### D (report only, no verdict)

> D. report only: the logger's own CPU cost (process_time_s per second) and the change in the sender's idle CPU when the logger starts;

- (i) Logger CPU cost, process_time_s per second of wall time: median 0.004, max 0.009 over 608 intervals; whole-run mean 0.004 over 608.012 s [scorer output]. The span includes the 90 s stimulus and about 8 minutes after it, and does not count the `vcgencmd` child processes [scorer output; repo pi/reference_logger.py:43-45].
- (ii) Median cpu_utilization 5 minutes before the logger start: 0.08 (n=100). After, reading 1 (30 s to 5 min after the start): 0.34 (n=90). After, reading 2 (5 full minutes starting 30 s after): 0.34 (n=100). Change: 0.26 under reading 1 and 0.26 under reading 2 [scorer output]. I recomputed the three medians and counts and they match [log, recomputed].
- **Both "after" windows are contaminated by the stimulus** (section 5): the stimulus (90.429 s) lies wholly inside each, and 30 of the 90 messages (reading 1) and 30 of the 100 (reading 2) were sent between the stimulus start and end events [log, recomputed]. The 0.26 therefore cannot be taken as the logger's effect on the sender's idle CPU and must not be quoted as such. The "before" window (+8:50 to +13:50) contains the seq 226 and 227 values above, which a median over 100 values largely absorbs [log, recomputed].

### E

> E. shakedown: workers niced +10 and on different cores, sender delivery uninterrupted during the stimulus, no under-voltage bit in `vcgencmd get_throttled` after the run, and whether cpuinfo_cur_freq is readable as the normal user.

**Workers niced +10 and on different cores.**
- The scorer cannot score the nice value from the log: `NOT SCORABLE FROM LOG: student must check during the run with ps -o pid,ni,psr` [scorer output]. Cores: PASS, pinned_cpus [0, 1, 2, 3] for 4 workers on 4 cpus [scorer output].
- `ps_stimulus_session1.txt` (the student's check) lists the stimulus parent and four workers. The file has **no header line**; I read the columns as pid, ni, psr, a fourth numeric column, command, which is the order `ps -o pid,ni,psr` names in the scorer's text [repo scripts/score_pi_session1.py:615-616]. Under that reading: parent pid 2899 has ni 0 on core 2 with affinity 0-3; the four workers pids 2902, 2903, 2904, 2906 each have ni 10, on cores 0, 1, 2, 3, with affinity lists 0, 1, 2, 3 [log, recomputed]. The cores are confirmed independently by the affinity lines; the nice column rests on the column-order reading. The file records no time; the stimulus processes were alive when it was taken, so it was taken between the stimulus start and end events (inference).
- **So "niced +10 and on different cores" was observed for the four workers**, with that caveat on the column labels. A second, independent hint that the workers ran niced: the reference log's `/proc/stat` nice counter rose from 4 to 4036 (+4032 jiffies; if USER_HZ is 100, 40.3 s, against 4 workers x 50 % x 20 s = 40 s planned for the cpu50 phase) and first moved at +14:31, the stimulus start [log, recomputed]. That shows positive nice, not the value +10.

**Sender delivery uninterrupted during the stimulus.** 30 messages sent between the stimulus start and end events; missing seq none; longest gap in sent_at_ms 3002 ms, in received_at_ms 3008 ms; limit 2 x 3 s = 6000 ms. Reading 1 (sent gap, the verdict) PASS; reading 2 (received gap) PASS; reading 3 (coverage: silence of 2656 ms before the first and 773 ms after the last message) PASS; no edge warning [scorer output]. All three readings agree.

**No under-voltage bit after the run.**
- Scorer: throttled after the run 0x80000: bit 0 False, bit 16 False, reading 1 (neither bit) PASS, reading 2 (bit 0 only) PASS; before the run 0x0 [scorer output].
- **The value was not read after the run.** It was read at about 16:18 EDT while the sender and the logger were still running, and no read exists after they were stopped [typed by student]. That is +19:57, 3:56 after the stimulus ended and 3:57 before the last logged sender message [log, recomputed]. The criterion says "after the run", so as written it is not met; what exists is that no under-voltage bit (bit 0 or bit 16) was set at the mid-run read.
- **0x80000 is bit 19**, which the spec documents as the "has occurred" flag for the soft temperature limit [repo notes/PI_TELEMETRY_SPEC_2026-10-11.md:271]. The scorer tests only bits 0 and 16 [repo scripts/score_pi_session1.py:86-87, 717-719], so its PASS says nothing about bit 19, and the criterion as written does not cover it. It was 0x0 before the run [typed by student], so the flag was set between those two reads, assuming the Pi was not rebooted in between (the reads' clock times and any reboot are not recorded). The logs do not show when. The highest temperature sampled is 59.610 deg C in the reference log (1 Hz, 609 samples) and in the receiver series (3 s), between +15:15 and +15:21 (reference seq 87 and 90, receiver seq 305 and 307), during the stimulus, and no sampled value reaches 60 deg C [log, recomputed]; the spec gives a default soft limit of 60 deg C for this board [repo notes/PI_TELEMETRY_SPEC_2026-10-11.md:270]. No receiver reading of 1200000 kHz exists, the clock the spec gives for the soft limit [log, recomputed]. I do not reconcile these; a peak between samples is possible, and I did not establish the cause.

**cpuinfo_cur_freq readable as the normal user.** No [typed by student]; the reference log agrees (609 of 609 null with a permission error) [log, recomputed]. The scorer reports it as typed [scorer output].

**E verdict.** `E: NOT SCORED (incomplete, no part failed; open: workers niced +10 (needs the student's ps check))` [scorer output]. With the student's ps file the nice item is filled by hand (observed, above), but I do not turn E into a PASS: the throttled part is a mid-run read, not an after-run read.

### M1 to M3

`M1, M2, M3: NOT SCORED: --transitions not given` [scorer output]. `notes/_pi_staleness_transitions.jsonl` does not exist, checked before the run of the scorer [log, recomputed]. Section 7 says how trials are picked.

### Comparison with the pre-fix figures quoted by the plan

The pre-fix figures come from the plan [repo notes/PI_SESSION1_PLAN_2026-10-13.md:26, 30] and the run note [repo notes/PI_RUNS_2026-10-12_DRYRUN_AND_LIVE.md:49, 65, 91, 94, 150]. One run on one device; no cause is established and nothing here says the change "worked".

| quantity | pre-fix live run | this run, plan window | this run, whole session |
|---|---|---|---|
| A: messages with age above 100 ms | 42 of 854, at 258-349 ms [repo plan:26; repo run note:65] | not windowed: A covers all 479 messages | 0 of 479 [scorer output]; largest age 3 ms [log, recomputed] |
| C(i): cpu_utilization above 1.0 % | 45 of 853 [repo plan:30] | 0 of 199 [scorer output] | 21 of 478 [log, recomputed], by period below |
| C(iii): 1400000 kHz, first message excluded | 46 of 853 [repo run note:91, 94: 46 of the 853 messages with a CPU value, plus the first message = 47 of 854] | 1 of 199 [scorer output] | 20 of 478 [log, recomputed] |
| C(iii): 1400000 kHz, first message included | 47 of 854 [repo plan:30] | 2 of 200 [scorer output] | 21 of 479 [log, recomputed] |

- **Not like for like.** The pre-fix figures are over a whole run with the sender alone. This run's whole-session counts include the logger, the stimulus and the unexplained seq 226 and 227. By period (messages sent before the logger start / between the logger start and the stimulus start / between the stimulus start and end / after the stimulus end), the counts above 1.0 % are 2 (seq 226, 227) / 8 (seq 277, 284 to 290) / 9 (seq 291, 301 to 307, 311) / 2 (seq 321, 380), and the 1400000 counts excluding the first message are 3 (seq 1, 226, 227) / 9 / 7 / 1 (seq 321), over 277 / 14 / 30 / 158 messages [log, recomputed]. The spike pattern of the old bug (values spaced 60-63 s apart after a timedatectl run) is absent in the window: 0 pairs [scorer output].
- **Base rate outside the old bug.** The plan gives 3 of 811 CPU values above 1.0 % and 5 of 812 readings of 1400000 (first message included) among the messages not following a timedatectl run [repo plan:30]. With the first message excluded the second is 4 of 811 (46 - 42 of 853 - 42) [repo plan:30 and run note:94, arithmetic mine]. At those rates a 199-message window would be expected to hold about 0.7 CPU values above 1.0 % (199 x 3/811) and about 1.0 readings of 1400000 (199 x 4/811) [arithmetic mine on repo plan:30]. The window's 0 and 1 are in line with that background, so the window cannot show more than "the old 60-63 s pattern did not appear in this one run".

## 3. Passed, failed, not scored

| criterion | outcome | note |
|---|---|---|
| A | **PASS**, both readings [scorer output] | 0 of 479 messages above 100 ms |
| B | **NOT SCORED** (no end line) [scorer output] | start line passes; end line missing |
| C | **PASS**, both readings of (iii) and all four of (ii) [scorer output] | window only; seq 226-227 disclosed in section 2 |
| D | **REPORT ONLY** [scorer output] | (ii) contaminated by the stimulus |
| E | **NOT SCORED**, incomplete, no part failed [scorer output] | delivery PASS (3 readings), cores PASS, under-voltage bits not set at a mid-run read, nice observed in the student's ps file, throttled not read after the run, bit 19 set and uncovered |
| M1, M2, M3 | **NOT SCORED** [scorer output] | no transitions file, no monitor trials |

**Failed:** none. **Passed:** A, C. **Not scored:** B, E, M1 to M3. **Report only:** D. No overall PASS is claimed; the scorer prints none.

## 4. Damaged files and what was done about them

- **Which files.** `sender_session1.log`, `sender_session1_stdout.log` and `reference_session1.jsonl` each end in a run of zero (NUL) bytes. In each, the NULs are the only NULs in the file and follow a complete, newline-terminated last line, so there was no incomplete last line to remove [log, recomputed]. `stimulus_session1.jsonl` and `ps_stimulus_session1.txt` have no NUL bytes [log, recomputed]. The receiver log was not reported as damaged and the scorer read it without error.

| file | original bytes | trailing NUL bytes | copy bytes | SHA-256 original | SHA-256 copy |
|---|---|---|---|---|---|
| sender_session1.log | 181 | 86 | 95 | e38fa7766330888c1d0f68e565308870a7956717fd54b4e8f86eba1fa4904017 | 4c640270a042c7246932faaf830be3e21ce2f3812a1272e65b822a2d0bcbea4c |
| sender_session1_stdout.log | 59433 | 374 | 59059 | 80d48a4995af40f788069fff6ec7ba124948b844277e50458880b9f90d8b1a8e | 6690e173feed0cdbc4aa81f88fa2078bf5b324c42edaeadf36839f2e6a8dda35 |
| reference_session1.jsonl | 884736 | 494 | 884242 | c2e0f2e3bbfcc0d7f1546bbdf3049f4db24c7f90f6cf33f884c294cca894af00 | 96634338d27569e2ebe877e7f1713e28b58807eb4900228d713ef6a88739e677 |

All figures in the table [log, recomputed]. Bytes removed = trailing NULs only. Incomplete-last-line bytes removed: 0 in each file. The copies live under the temp directory; the originals were not touched. The reference file's size, 884736, is exactly 216 x 4096; the other two are not multiples of 4096 [log, recomputed]. I draw no conclusion from that.

- **The scorer on the ORIGINALS exits with an error** (exit status 2, no verdict printed). Verbatim: `ERROR reference log reference_session1.jsonl line 611: not valid JSON (Expecting value)` [scorer output]. Line 611 is the NUL block after the 610 JSON lines [log, recomputed]. The scorer's strict reader refuses any non-JSON line by design [repo scripts/score_pi_session1.py:138-164]. This is a limitation of the scorer on a log that ends uncleanly, not a wrong number; I did not modify the scorer.
- **The scorer on the COPIES** exits 0. **Which input produced each verdict:** the verdicts for A, E (all parts) and the monitor lines come from the original receiver log, the original stimulus log, and the typed values (A and E use no reference or sender-log data); B comes from the **copy** of `sender_session1.log`; C and D come from the **original** receiver log and the **copy** of `reference_session1.jsonl`. No verdict at all came from the originals as a set, because that run stopped at the reference log. As a supplementary check, the scorer on the **original** `sender_session1.log` together with the copy of the reference log printed output identical to the all-copies run [log, recomputed]: the cleaning of the sender log changed no scored output. `sender_session1_stdout.log` is not an input of the scorer; its copy was used only for my own recomputations in section 6.
- **Parser shakedown on the real (original) logs.** `scripts/analyze_pi_run.py` on the receiver log: exit 0, 479 samples, 1 session, 0 unparsable lines (Appendix B). `scripts/analyze_accuracy.py` **requires** `--thresholds` (an argparse-required option), so "no thresholds file" is not possible: without it, it exits 2 with `analyze_accuracy.py: error: the following arguments are required: --thresholds`. I then passed the repository's own all-null template `scripts/accuracy_thresholds.template.json` with `--exploratory` (this creates no thresholds, and every section of its output carries the line `EXPLORATORY: NO PRE-REGISTERED THRESHOLDS`): exit 0, and it reads the damaged reference log with `unparsable lines: reference 1` (the NUL block counted as one bad line) and carries on [log, recomputed]. So the analyzer tolerates the damaged tail that the scorer rejects. Both outputs are in Appendix B; the exploratory output makes no claim and I draw nothing from its error statistics. One fact in it is relevant: reference samples 609, `null cpuinfo_cur_freq: 609`, `vcgencmd records: 61`, stimulus phases used idle_start, cpu50, rest_cpu50, mem100, rest_mem100 [log, recomputed]. Nothing was patched.

## 5. Run order against the plan

The plan: sender alone for 10 minutes; then the logger for 20 minutes next to the sender; then the 90 s shakedown stimulus with both still running; about 60 s after the stimulus, logger stopped with Ctrl+C, then the sender last [repo notes/PI_SESSION1_PLAN_2026-10-13.md:19-22]. So the plan has the logger at +10:00 and the stimulus at +30:00 [repo notes/PI_SESSION1_PLAN_2026-10-13.md:19-22, arithmetic mine; the task brief states the same].

| event | plan | actual offset | time (Pi clock) |
|---|---|---|---|
| sender first message (seq 0) | +0:00 | +0:00 | 19:58:03.304Z |
| logger start (`start` record) | +10:00 | **+13:50.259** (3:50 later) | 20:11:53.563Z |
| stimulus start | +30:00 | **+14:30.345** (15:30 earlier) | 20:12:33.649Z |
| stimulus end (`end` record, reason completed, 5 of 5 phases) | +31:30 | +16:00.774 | 20:14:04.078Z |
| throttled-after read | after the run | about +19:57 (typed 16:18 EDT = 20:18Z) | 20:18Z [typed by student] |
| last sender message in the receiver log (seq 478) | about +32:30 | +23:54.001 | 20:21:57.305Z |
| last reference record (seq 608) | about +32:30 | +23:58.277 | 20:22:01.581Z |

All offsets and times in the table [log, recomputed], except the typed 16:18 EDT; the "plan" column is arithmetic on the plan's steps [repo notes/PI_SESSION1_PLAN_2026-10-13.md:19-22]. The gap between the logger start and the stimulus start was **40.086 s** [log, recomputed] against 20:00 in the plan [repo notes/PI_SESSION1_PLAN_2026-10-13.md:20]; the stimulus ran 90.429 s [log, recomputed]. The stimulus ended 473.227 s before the last sender message in the receiver log and 477.503 s before the last reference record [log, recomputed], against "about 60 s" in the plan [repo notes/PI_SESSION1_PLAN_2026-10-13.md:22]. Both last times come from damaged files (section 6), so they are not stop times.

- **Was the first 10 minutes really sender-only?** As far as the two tools' logs show, yes: the window's messages are at +0:03 to +9:57, the logger started 230 s and the stimulus 270 s after the window ended, and neither the logger nor the stimulus was running in it [log, recomputed]. What the logs cannot show is any other activity on the Pi (a shell, a check, the student's own commands). Seq 226 and 227 (about +11:18, section 2) show extra load of unknown origin after the window and before the logger start; that is not evidence about the window, and it does not show what caused the load.
- **D(ii)'s window after the logger start overlaps the stimulus.** The 5 minutes after the logger start (excluding its first 30 s) run from +14:20 to +18:50 (reading 1) or +19:20 (reading 2); the stimulus runs from +14:30 to +16:01, wholly inside both [log, recomputed]. Any D(ii) figure from those windows, including the 0.26 above, is contaminated. A stretch with the logger running and no stimulus exists in the logs (after the stimulus end), but choosing it now would be a window chosen after seeing the data, which the plan forbids for its pass criteria, so I did not compute a D(ii) from it.

## 6. Run problems

Recomputed from the files (the sender-side texts are checked on the NUL-stripped copies; the NULs hold no text):

| check | result |
|---|---|
| WARN or ERROR lines in `sender_session1.log` (stderr) | none; the file holds 1 non-blank line, the `ntp check (start)` line [log, recomputed] |
| WARN or ERROR lines in `sender_session1_stdout.log` | none among 476 lines [log, recomputed] |
| HTTP 401 | none. The only line in the sender logs containing "401" is the message line for seq 401, whose outcome is `applied` [log, recomputed] |
| receiver status other than `applied` | none: 479 of 479 `applied`, 0 messages with rejected features, `ditto: ok=479 failed=0` [log, recomputed] |
| stdout outcomes | 475 of 475 message lines end `-> applied` [log, recomputed] |
| gap above 5 s between consecutive messages | none: longest sent_at_ms gap 3002 ms (seq 300 to 301); longest received_at_ms gap 3379 ms (seq 458 to 459); none above 3.5 s; longest gap between reference records 1017 ms [log, recomputed] |
| missing seq | none in the receiver log (0 to 478, 479 unique); none in the stdout log (0 to 474) [log, recomputed] |
| last seq, stdout vs receiver | stdout 474 (last line stamped 20:21:45Z); receiver 478. The receiver holds 4 messages the stdout file lacks, seq 475 to 478, sent 20:21:48.305Z to 20:21:57.305Z [log, recomputed] |
| `done:` line | **absent** from `sender_session1_stdout.log` [log, recomputed]. The sender prints it after the run loop and the end check [repo pi/pi_sender.py:655] |
| `ntp check (end)` line | **absent** from `sender_session1.log` and from the stdout log [log, recomputed]. The sender prints it after an interrupt (Ctrl+C), not after SIGTERM [repo pi/pi_sender.py:652; repo notes/PI_SESSION1_PLAN_2026-10-13.md:22] |
| end record in `reference_session1.jsonl` | **absent**: 1 `start` and 609 `sample` records only. The logger writes an `end` record on completion, SIGINT, SIGTERM or SIGHUP [repo pi/reference_logger.py:36, 263] [log, recomputed] |
| end record in `stimulus_session1.jsonl` | present: reason `completed`, 5 of 5 phases, every phase `completed` [log, recomputed] |

- **What the pattern shows and does not show.** Three Pi-side text files lost their ends, one of them (stdout) 12 s before the receiver's last message and 16 s before the reference's last record [log, recomputed], and none of the three clean end markers (`done:`, `ntp check (end)`, the reference `end` record) exists. That fits a stop that did not go through the programs' own exit paths, or a loss of the file tails afterwards. It does not say which. **The cause of the unclean stop is not established**, and the student's account of how things were stopped was not supplied. Because the tails are lost, WARN or ERROR lines written near the end cannot be excluded.
- **Other things worth a reader's attention** (all [log, recomputed] unless tagged): the receiver was started 26.3 minutes before the first message; the first message carries no cpu_utilization (a session's first message has no CPU baseline [repo notes/PI_RUNS_2026-10-12_DRYRUN_AND_LIVE.md:49]); every message carries `ntp_synchronized` true (479 of 479); the departures from the plan's order (section 5); the mid-run throttled read with bit 19 set (section 2, E).

## 7. Monitor trials (read-only code question)

Source: `scripts/score_pi_session1.py`, nothing run on the Pi.

- **Which sessions count as trials.** `score_monitor` [repo scripts/score_pi_session1.py:774-777] takes every session in the receiver log (`list_sessions`, ordered by the earliest `received_at_ms`, ties by first appearance [repo scripts/score_pi_session1.py:232-241]) and defines `trials = sessions[ids.index(session1_id) + 1:]`: **every session that starts after the `--session` one is a trial**, however many there are. Only records of type `sample` form sessions [repo scripts/score_pi_session1.py:207]; `start` and `probe_served` records are ignored. With several sessions in the log and no `--session`, the scorer stops with an error instead of guessing [repo scripts/score_pi_session1.py:263-264].
- **What the transitions file must contain.** JSONL, no blank or malformed line (an error otherwise) [repo scripts/score_pi_session1.py:138-164]; records whose `event` is not `"transition"` are ignored and counted [repo scripts/score_pi_session1.py:756-758]; each transition needs an integer `at_ms` [repo scripts/score_pi_session1.py:760] and a string state under `to`, `to_state`, `new_state` or `state` (or the one field named by `--transition-state-field`); when several of these are present they must agree after trimming and upper-casing, or it is an error [repo scripts/score_pi_session1.py:85, 761-768].
- **How each trial is scored** [repo scripts/score_pi_session1.py:786-803]: M1 = the first `STALE` transition after the trial's last `received_at_ms`, within 13 000 ms (limit at line 81); M3 = the first `SYNCHRONIZED` after the trial's first `received_at_ms`, within 10 000 ms (limit at line 83); M2 = transitions to STALE, NO_LINK, CLOCK_ANOMALY or UNKNOWN between the trial's first `received_at_ms` plus 10 000 ms and its last (lines 82, 84).
- **One short sender session followed by three restarts in ONE fresh receiver log, `--session` set to the first session:** yes, the code scores that as **3 trials**, provided that (a) each restart is a new sender process, which draws a new session id (`secrets.token_hex(8)` [repo pi/pi_sender.py:622]); (b) each restart got at least one message logged as a `sample`; (c) the transitions file has at least one `transition` record; (d) `--session` is the first session's id. The code does not check that the later sessions are restarts: an accidental extra session would be a fourth trial, and the scorer then prints a note that the criteria text refers to 3 trials, dropping nothing [repo scripts/score_pi_session1.py:1026-1027]. M1 to M3 for the first (short) session itself are not scored, because it is the `--session` one.
- **What the code does not settle.** Session times are the receiver's `received_at_ms`, and `at_ms` of a transition is used as given; the scorer does not check that both are on the same clock. The real monitor writes `{"event": "transition", "at_ms": ..., "to": ...}` [repo twin/pi_staleness.py:274], which matches the field names the scorer looks for, but that is from reading the monitor's code; no real transitions file exists, and the scorer's own header says the schema is not verified against data [repo scripts/score_pi_session1.py:29-30].
- **What makes M1 to M3 NOT SCORED.** Any of: no receiver or no session [repo scripts/score_pi_session1.py:1120-1121]; `--transitions` not given [repo scripts/score_pi_session1.py:1122-1123, 1014-1015]; a transitions file with no `transition` record [repo scripts/score_pi_session1.py:778-781]; no session after the `--session` one, i.e. 0 trials [repo scripts/score_pi_session1.py:782-784]. In this analysis the second applies: `M1, M2, M3: NOT SCORED: --transitions not given` [scorer output]. The file `notes/_pi_staleness_transitions.jsonl` does not exist, and there is only one session in the log, so a transitions file would have given 0 trials anyway [log, recomputed].

## 8. NOT DONE / NOT CLAIMED

- **No accuracy claim.** The shakedown stimulus is 90 s with phases too short for a steady state, and the plan says no accuracy figure is to be quoted from it [repo notes/PI_SESSION1_PLAN_2026-10-13.md:14]. The exploratory output of `analyze_accuracy.py` in Appendix B is a parser shakedown only; it was run without thresholds and I draw nothing from it.
- **No claim that the fix "worked", and no claim about the cause of anything**: not of the unclean stop, not of the seq 226 and 227 spike, not of the logger-start and stimulus-start CPU values, not of the bit 19 flag.
- **Hotspot only.** The network was a phone hotspot with the wired connection not used [typed by student]; there is no wired condition in this run.
- **One run, one device, one session.**
- **Not done by the run:** B's end line (missing); the throttled read after the run (not taken); the monitor trials (not run); E not complete; D(ii) unusable because the stimulus overlaps it; the plan's order (logger at +10:00, stimulus at +30:00) not followed.
- **Not established:** how the sender, the logger and the Pi were stopped (not recorded); which commit ran on the Pi beyond "7817f4a or later" (section 1); what caused the extra load at about +11:18; that the network was a hotspot (typed only); whether the Pi's wall clock stepped during the run; every offset here assumes it did not (the sender, the logger and the stimulus all stamp with that clock, and no step was looked for).
- **Not done in this analysis:** nothing on the Pi, nothing with ssh, scp, the cluster, Ditto, Influx or Grafana; no `.env` read; no change to the scorer, its tests, the logs, or the prediction files; no git add, commit or stash. This note is the only file created in the repository.

### Departures from the brief

1. `analyze_accuracy.py` cannot run without `--thresholds`, so I gave it the repository's all-null template with `--exploratory` instead of "no thresholds file" (section 4).
2. The "how the sender, the logger and the Pi were stopped" field was an unfilled placeholder; I recorded it as "not recorded".
3. Content beyond the brief was added: the C disclosure (seq 226 and 227), the bit 19 finding, the supplementary scorer run on the original sender log, and the by-period counts. Each is labelled as not a verdict.
4. Appendix B4 reproduces the exploratory accuracy output verbatim, as the brief asks, although the plan says no accuracy figure is to be quoted from this session; B4 carries a do-not-quote warning and the note draws nothing from it.
5. The review was done by a subagent that could also read the repository files the note cites and ran the scorer itself; it was not given my reasoning (section 9).

## 9. Review and checks

**V1, independent recomputation.** Done by a subagent of the same model family as the author, so independent of my working and code, not of the model. It was given only this note and the logs, not my reasoning; it could also read the repository files the note cites and run the scorer and the two analyzers on its own NUL-stripped copies under the temp directory. It recomputed the [log, recomputed] numbers with its own code, re-ran the scorer and the analyzer runs and diffed them against Appendix A and B, re-opened every citation, and checked section 7 against the scorer code. Result (counts of review items, not measurements): 107 items checked, 101 agree, 6 disagree; 45 of 45 citations right; its NUL-stripped copies were byte-identical to those in section 4 (same SHA-256); no headline number, count, hash or verdict disagreed. What this review does and does not show: the scorer's output is reproducible, and the A, C, D and E counts match an independent recomputation; it does not validate the scorer's design choices.

The six points it raised, and what I did:
1. The temperature maxima fall between +15:15 and +15:21, not +15:15 to +15:17: corrected in section 2 (E).
2. The plan's +10:00 and +30:00 carried a wrong source tag: corrected in section 5.
3. The sentence on seq 226 and 227 in section 5 went beyond the logs: reworded to "extra load of unknown origin".
4. D's 0.26 "is not" the logger's effect was too strong: reworded to "cannot be taken as".
5. Some numbers were untagged, and the note said the hashes had been re-checked before it was written when that check had not yet been done: tags added, the hash sentence in section 1 reworded; a check after the note was written is in the final report.
6. Appendix B4 repeats exploratory error statistics although the plan says to quote no accuracy figure from this session: kept, because the brief asks for results verbatim, with a do-not-quote warning in B4 (departure 4).

**V2, forbidden content.** By my scan and the reviewer's, in this note: IPv4 addresses 0, MAC addresses 0, network names 0, user or account names 0, token or password values 0. Outside this sentence, the words `secrets` and `token` occur once, as the code name `secrets.token_hex` (section 7). The session id and the SHA-256 values are not credentials.

**V3, hashes.** The eight values in section 1 matched before the analysis and again after the review.

**V4, repository state.** `git status --short` showed 18 entries when the analysis began and shows 19 with this note; the note is the only new entry.

## Appendix A. Scorer output, verbatim (cleaned copies of the sender log and the reference log; exit status 0)

```
== Pi session 1 scorer (read-only; written before session 1 had run) ==
Criteria, verbatim from notes/PI_SESSION1_PLAN_2026-10-13.md lines 26-34:
  A. no message with age at send above 100 ms (before the fix: 42 at 258-349 ms);
  B. the `ntp check (start)` and `ntp check (end)` lines each show the adjtimex verdict equal to the timedatectl answer; adjtimex None = fail;
  C. over the sender-only first 10 minutes (about 200 messages, first message excluded): at most 2 cpu_utilization values above 1.0 %, none of them spaced 60-63 s apart, and at most 2 cpu_frequency_khz readings of 1400000 (live run before the fix: 45 values above 1.0 % of 853, of which 42 in the message after a timedatectl run; 1400000 in 47 of 854, of which 42 there; other messages: 3 of 811 and 5 of 812);
  D. report only: the logger's own CPU cost (process_time_s per second) and the change in the sender's idle CPU when the logger starts;
  E. shakedown: workers niced +10 and on different cores, sender delivery uninterrupted during the stimulus, no under-voltage bit in `vcgencmd get_throttled` after the run, and whether cpuinfo_cur_freq is readable as the normal user.
Monitor criteria (not part of the plan):
  M1 In each trial, STALE is printed within 13 s of the last message the receiver logged.
  M2 0 transitions to STALE, NO_LINK, CLOCK_ANOMALY or UNKNOWN while the sender runs normally, ignoring the first 10 s after each restart.
  M3 In each trial, SYNCHRONIZED is printed within 10 s of the first message of the new session.
  (Observations from 3 trials, not a validation.)
Tags: [log, recomputed] = computed here from the input files; [path:line] = taken from that file and line.
Inputs: receiver=receiver_20261027T193146Z.jsonl, sender_log=sender_session1.log, reference=reference_session1.jsonl, stimulus=stimulus_session1.jsonl, transitions=not given
Session c6bd8f160d83efa0: 479 messages kept, 0 duplicate-seq records dropped, statuses {'applied': 479}, first seq 0, 0 messages with rejected features [log, recomputed]

== A. age at send, limit 100 ms, strictly above counts [notes/PI_SESSION1_PLAN_2026-10-13.md:26] ==
reading 1 (any measurement above): 0 messages above; all other messages at most 3 ms [log, recomputed]
reading 2 (all measurements above): 0 messages above; all other messages at most 1 ms [log, recomputed]
messages without any measurement (counted in neither): 0 [log, recomputed]
A (reading 1): PASS
Readings: 1 = a message is above if ANY measurement is; 2 = only if ALL are. The plan's own range for the live run (258-349 ms) is the range of the largest age per message, so reading 1 is the more likely meaning; the verdict follows reading 1. Reading 2's range is of the smallest age per message. [notes/PI_SESSION1_PLAN_2026-10-13.md:26]

== B. ntp check lines [notes/PI_SESSION1_PLAN_2026-10-13.md:28] ==
start line 1: adjtimex -> True, timedatectl -> True => PASS [log, recomputed]
end line: 0 present [log, recomputed]
B: NOT SCORED (no end line)

== C. sender alone, first 10 minutes [notes/PI_SESSION1_PLAN_2026-10-13.md:30] ==
window: 199 messages after the first, span 597001 ms of 600000 ms; logger start inside the window: no (dropped 0) [log, recomputed]
(i) cpu_utilization above 1.0 %: 0 of 199 (limit 2) => PASS; 0 window messages have no cpu_utilization [log, recomputed]
(ii) pairs of those spaced 60-63 s: by sent_at_ms inclusive 0, exclusive 0; by cpu measured_at_ms inclusive 0, exclusive 0 (limit none) => PASS (sent_at_ms, inclusive) [log, recomputed]
(iii) cpu_frequency_khz == 1400000: reading 1 (first message excluded) 1 of 199 => PASS; reading 2 (first message included) 2 of 200 => PASS; first message is 1400000: True [log, recomputed]
C: PASS
Readings: (ii) spacing 60-63 s inclusive or exclusive, by sent_at_ms or by cpu measured_at_ms; the plan says '60-63 s' without a clock, so the verdict follows sent_at_ms, inclusive. (iii) reading 1 leaves the first message out (the window rule); reading 2 counts it. The plan's window text says 'first message excluded', but its own 'before the fix' figure (47 of 854) includes the first message, so the plan is not consistent with itself; the verdict follows reading 1. [notes/PI_SESSION1_PLAN_2026-10-13.md:30]

== D. report only, no verdict [notes/PI_SESSION1_PLAN_2026-10-13.md:32] ==
(i) logger CPU cost, process_time_s per second of wall time: median 0.004, max 0.009 over 608 intervals; whole-run mean 0.004 over 608.012 s [log, recomputed]
(ii) median cpu_utilization 5 min before the logger start: 0.08 (n=100) [log, recomputed]
(ii) median cpu_utilization after, reading 1: 0.34 (n=90) [log, recomputed]
(ii) median cpu_utilization after, reading 2: 0.34 (n=100) [log, recomputed]
(ii) change in median cpu_utilization, after reading 1 minus before: 0.26 [log, recomputed]
(ii) change in median cpu_utilization, after reading 2 minus before: 0.26 [log, recomputed]
Readings of the 'after' window: 1 = from 30 s to 5 min after the logger start (the 5 minutes, less the first 30 s); 2 = 5 full minutes starting 30 s after the start. The wording 'the 5 minutes after, excluding the first 30 s' more likely means reading 1 (the 30 s come out of the 5 minutes), but it can be read as reading 2; both are shown and there is no verdict [notes/PI_SESSION1_PLAN_2026-10-13.md:32]. 'Logger CPU cost' counts the logger process only: the vcgencmd child processes are not in process_time_s [pi/reference_logger.py:43-45].

== E. shakedown [notes/PI_SESSION1_PLAN_2026-10-13.md:34] ==
workers niced +10: NOT SCORABLE FROM LOG: student must check during the run with ps -o pid,ni,psr (pi/stimulus.py logs no nice value; a failed os.nice is ignored) [pi/stimulus.py:291-294]
workers on different cores: PASS (pinned_cpus [0, 1, 2, 3] for 4 workers on 4 cpus) [log, recomputed]
delivery: 30 messages sent between the stimulus start and end events; missing seq none; longest gap in sent_at_ms 3002 ms, in received_at_ms 3008 ms; limit 2 x 3 s = 6000 ms [log, recomputed]
delivery reading 1 (sent gap, the verdict): PASS; reading 2 (received gap): PASS; reading 3 (coverage, silence of 2656 ms before the first and 773 ms after the last message): PASS [log, recomputed]
delivery verdict: PASS
throttled after the run: 0x80000: bit 0 False, bit 16 False => reading 1 (neither) PASS, reading 2 (bit 0 only) PASS [log, recomputed]
throttled before the run: 0x0: bit 0 False, bit 16 False [log, recomputed]
throttled verdict: PASS
cpuinfo_cur_freq readable as the normal user: no (as typed)
E: NOT SCORED (incomplete, no part failed; open: workers niced +10 (needs the student's ps check))
Readings: delivery 1 = longest gap in sent_at_ms (Pi clock, the verdict), 2 = longest gap in received_at_ms, 3 = coverage: reading 1 plus the silence before the first and after the last message inside the stimulus. 'Uninterrupted during the stimulus' arguably means reading 3, but the stated definition is reading 1, which cannot see a sender that goes quiet part-way through; when the readings differ, E is not complete. Throttled 1 = neither bit 0 nor bit 16 set after the run (the plan says 'no under-voltage bit', so this is the more likely meaning; the verdict follows it), 2 = bit 0 only. [notes/PI_SESSION1_PLAN_2026-10-13.md:34]

== Monitor trials (observations, not a validation) ==
M1, M2, M3: NOT SCORED: --transitions not given
```

## Appendix B. Parser shakedown, verbatim

### B1. Scorer on the ORIGINAL files (exit status 2)

```
ERROR reference log reference_session1.jsonl line 611: not valid JSON (Expecting value)
```

### B2. `python -I -B scripts/analyze_pi_run.py notes/_pi_runs/receiver_20261027T193146Z.jsonl` (exit status 0)

```
== Run ==
samples logged: 479  sessions: 1  duration: 1434.073 s  dry-run: False  unparsable lines: 0
== Sequence health ==
applied=479 duplicate=0 stale=0 stale_session=0 missed(gaps)=0
ditto: ok=479 failed=0 skipped=0 disabled=0
== Clock (receiver minus Pi; bound on offset error = delay/2) ==
probes: valid=28 negative-delay(excluded)=0
best probe: offset=-151.0 ms  delay=6 ms
probe delay: n=28 min=6.0 p50=9.0 p95=15.0 p99=19.0 max=19.0 mean=9.6 ms
probe offset spread: n=28 min=-169.5 p50=-140.5 p95=-118.5 p99=-113.5 max=-113.5 mean=-141.8 ms
drift: 25.6 ppm (indicative; positive = the receiver's clock is gaining on the Pi's)
NTP flag on applied messages: {'true': 479, 'false': 0, 'unknown': 0}
== Latency ==
age at send (Pi clock):      n=1915 min=0.0 p50=0.0 p95=2.0 p99=2.0 max=3.0 mean=0.7 ms
network, offset-corrected:   n=479 min=-7.0 p50=18.5 p95=32.0 p99=42.5 max=415.5 mean=19.6 ms
receiver -> Ditto ack:        n=479 min=94.0 p50=114.0 p95=241.0 p99=774.0 max=1892.0 mean=143.6 ms
end to end (per measurement): n=1915 min=107.5 p50=135.0 p95=265.5 p99=967.5 max=1926.5 mean=163.7 ms
  cpu_utilization: n=478 min=109.5 p50=136.0 p95=266.5 p99=969.5 max=1926.5 mean=164.2 ms
  memory_utilization: n=479 min=108.5 p50=135.5 p95=266.5 p99=968.5 max=1925.5 mean=164.2 ms
  cpu_temperature_c: n=479 min=107.5 p50=134.5 p95=265.5 p99=967.5 max=1924.5 mean=163.2 ms
  cpu_frequency_khz: n=479 min=107.5 p50=134.5 p95=265.5 p99=967.5 max=1924.5 mean=163.2 ms
samples using the whole-run best probe (no probe in window): 0; samples with no probe at all: 0
(Ditto -> Mosquitto -> Telegraf -> InfluxDB is not measured by this pipeline.)
== Accuracy ==
not measured (no reference log): accuracy needs an independent reference reading of the same quantity; see spec sections 10.2 and 13
== Detectability ==
silence threshold: 9.0 s  longest gap between messages: 3.379 s  episodes: 0
longest run of consecutive messages missing each feature: {'cpu_utilization': 1, 'memory_utilization': 0, 'cpu_temperature_c': 0, 'cpu_frequency_khz': 0}
== Consistency ==
messages carrying all four measurements: 0.9979
skew between measurements in one message: n=479 min=1.0 p50=2.0 p95=2.0 p99=2.0 max=3.0 mean=2.0 ms
CPU sampling interval:        n=477 min=2997.0 p50=3000.0 p95=3000.0 p99=3000.0 max=3003.0 mean=3000.0 ms
CPU averaging window:         n=478 min=2997.0 p50=3000.0 p95=3000.0 p99=3000.0 max=3002.0 mean=3000.0 ms

Record with these numbers: network = phone hotspot (variable Wi-Fi latency), date/time, how the laptop was connected, any disconnects. Report latency as a distribution under those conditions.
```

### B3. `scripts/analyze_accuracy.py` with `--receiver`, `--reference`, `--stimulus`, `--exploratory` and no `--thresholds` (exit status 2)

```
usage: analyze_accuracy.py [-h] --receiver RECEIVER --reference REFERENCE
                           --stimulus STIMULUS --thresholds THRESHOLDS
                           [--exploratory] [--skip-windows SKIP_WINDOWS]
                           [--json JSON]
analyze_accuracy.py: error: the following arguments are required: --thresholds
```

### B4. The same with `--thresholds scripts/accuracy_thresholds.template.json` (all values null) and `--exploratory` (exit status 0). EXPLORATORY: NO PRE-REGISTERED THRESHOLDS. Makes no claim. Per the plan [repo notes/PI_SESSION1_PLAN_2026-10-13.md:14] no accuracy figure is to be quoted from this session, so nothing in this block (bias, MAE, p95, step response) is to be quoted anywhere.

```
EXPLORATORY: NO PRE-REGISTERED THRESHOLDS
== Run ==
receiver messages applied: 479  dry run: False  clock probes: 28  CPU window: 3000 ms (median of the window_ms in the CPU messages); the first 2 windows (6000 ms) after each phase boundary are excluded
CPU messages without window_ms: 0 (excluded from every CPU comparison)
unparsable lines: reference 1
stimulus phases used: idle_start, cpu50, rest_cpu50, mem100, rest_mem100
reference samples: 609  null /proc/stat: 0  null /proc/meminfo: 0  null cpuinfo_cur_freq: 609  null thermal: 0  vcgencmd records: 61
reference CPU counters: records dropped as outliers: 0  resets: 0 (a window that touches a reset is unusable: 'discontinuity' below)
thresholds file: scripts/accuracy_thresholds.template.json  sha256 b900a9aa4fc427fccd80ada745e6f4a444e89ff47522df2c50f7caba50c57d04
EXPLORATORY: NO PRE-REGISTERED THRESHOLDS
== CPU utilisation ==
sender source: /proc/stat, first cpu line, two reads (the window between them is window_ms)
truth: ground truth by construction for the increase over the preceding idle phase that the stimulus adds (achieved duty measured per worker, minus that of the idle phase); the raw whole-machine CPU also includes background load (the sender, the logger, the kernel) that the achieved duty does not

sender minus reference: /proc/stat counters, interpolated at the window edges
  reference path: SAME file as the sender (/proc/stat), read by independent code with its own timestamps; the sender's CPU definition (spec section 5) is applied to the counters
  edge-gap limit that applies: max_cpu_edge_gap_ms (1 Hz reference)
  phase      n         bias          MAE    p95 |err|  max interpolation gap ms; skipped: no ref / gap / discontinuity / no window
  idle_start   7        0.018        0.097        0.178  1000; 0 / 0 / 0 / 0  [no threshold]
  cpu50      3       -0.153        0.171        0.363  1000; 0 / 0 / 0 / 0  [no threshold]
  rest_cpu50   1       -0.019        0.019        0.019  1000; 0 / 0 / 0 / 0  [no threshold]
  mem100     3       -0.009        0.033        0.063  1000; 0 / 0 / 0 / 0  [no threshold]
  rest_mem100   1        0.041        0.041        0.041  1000; 0 / 0 / 0 / 0  [no threshold]
  largest interpolation gap used: 1000 ms
  units: percentage points

reference versus stimulus truth:
  (the reference is whole-machine CPU: the raw numbers include background load that the achieved duty does not; the increase over the preceding idle phase cancels a steady background)
  idle_start n=  7 increase: N/A (this is the baseline) | raw (includes background load): reference mean 0.378, achieved duty 0.139, nominal 0.000: ref-achieved 0.239, ref-nominal 0.378, achieved-nominal 0.139, sender-achieved 0.257  [basis: raw (an idle phase: the difference is the background load, and the baseline of the others); no threshold]
  cpu50    n=  3 increase over idle_start: reference 49.912, achieved 49.572: difference 0.340 | raw (includes background load): reference mean 50.290, achieved duty 49.711, nominal 50.000: ref-achieved 0.579, ref-nominal 0.290, achieved-nominal -0.289, sender-achieved 0.426  [basis: increase over idle_start; no threshold]
  rest_cpu50 n=  1 increase: N/A (this is the baseline) | raw (includes background load): reference mean 0.359, achieved duty 0.606, nominal 0.000: ref-achieved -0.247, ref-nominal 0.359, achieved-nominal 0.606, sender-achieved -0.266  [basis: raw (an idle phase: the difference is the background load, and the baseline of the others); no threshold]
  mem100   n=  3 increase over rest_cpu50: reference 0.013, achieved -0.499: difference 0.512 | raw (includes background load): reference mean 0.372, achieved duty 0.107, nominal 0.000: ref-achieved 0.266, ref-nominal 0.372, achieved-nominal 0.107, sender-achieved 0.257  [basis: increase over rest_cpu50; no threshold]
  rest_mem100 n=  1 increase: N/A (this is the baseline) | raw (includes background load): reference mean 0.299, achieved duty 0.121, nominal 0.000: ref-achieved 0.178, ref-nominal 0.299, achieved-nominal 0.121, sender-achieved 0.219  [basis: raw (an idle phase: the difference is the background load, and the baseline of the others); no threshold]

note: the sender's CPU value averages the last 3000 ms, so the earliest possible crossing of the midpoint is about 1.5 s after the step; this is a property of the sender, not a defect.
step response (threshold = midpoint between the previous plateau and this plateau; it equals 50 % of the level only when the previous plateau is 0, which it is not exactly for CPU and not at all for memory):
  cpu50    previous plateau (idle_start) 0.396 -> plateau 50.137, threshold 25.266: Pi clock 2641 ms; twin-visible 2816.500 ms  [no threshold]
EXPLORATORY: NO PRE-REGISTERED THRESHOLDS
== Memory utilisation ==
sender source: /proc/meminfo: 100 * (MemTotal - MemAvailable) / MemTotal
truth: ground truth by construction: the stimulus allocation (VmRSS growth of the stimulus process)

sender minus reference: /proc/meminfo raw fields, nearest record
  reference path: SAME file as the sender (/proc/meminfo), read by independent code; the percentage is derived here with the sender's definition
  distance limit that applies: max_instant_distance_1hz_ms (1 Hz reference)
  phase      n         bias          MAE    p95 |err|  max distance ms (median)
  idle_start   8        0.001        0.002        0.004  277 (277.000)  skipped: dist 0, no ref 0  [no threshold]
  cpu50      4       -0.002        0.002        0.002  278 (278.000)  skipped: dist 0, no ref 0  [no threshold]
  rest_cpu50   2       -0.002        0.002        0.004  277 (277.000)  skipped: dist 0, no ref 0  [no threshold]
  mem100     4       -0.001        0.003        0.005  277 (277.000)  skipped: dist 0, no ref 0  [no threshold]
  rest_mem100   2       -0.000        0.001        0.001  277 (277.000)  skipped: dist 0, no ref 0  [no threshold]
  units: percentage points

reference versus stimulus truth:
  mem100   baseline phase rest_cpu50: reference delta 102.060 MiB, VmRSS growth 100.156 MiB, nominal 100.000 MiB: ref-truth 1.904, ref-nominal 2.060  [no threshold]

step response (threshold = midpoint between the previous plateau and this plateau; it equals 50 % of the level only when the previous plateau is 0, which it is not exactly for CPU and not at all for memory):
  mem100   previous plateau (rest_cpu50) 25.235 -> plateau 36.513, threshold 30.874: Pi clock 2609 ms; twin-visible 2775.500 ms  (the stimulus allocation took 214 ms and is inside these times)  [no threshold]
EXPLORATORY: NO PRE-REGISTERED THRESHOLDS
== CPU frequency ==
sender source: scaling_cur_freq (kHz)
truth: none: no ground truth (the stimulus does not control frequency)

sender minus reference: cpuinfo_cur_freq (sysfs, 1 Hz, nearest record)
  reference path: DIFFERENT file from the sender (cpuinfo_cur_freq versus scaling_cur_freq), served by the same cpufreq driver; whether it reads the hardware or a cached value is not verified here. It may be readable by root only.
  distance limit that applies: max_instant_distance_1hz_ms (1 Hz reference)
  phase      n         bias          MAE    p95 |err|  max distance ms (median)
  idle_start   0            -            -            -  - (-)  skipped: dist 0, no ref 8  [no threshold]
  cpu50      0            -            -            -  - (-)  skipped: dist 0, no ref 4  [no threshold]
  rest_cpu50   0            -            -            -  - (-)  skipped: dist 0, no ref 2  [no threshold]
  mem100     0            -            -            -  - (-)  skipped: dist 0, no ref 4  [no threshold]
  rest_mem100   0            -            -            -  - (-)  skipped: dist 0, no ref 2  [no threshold]

sender minus reference: vcgencmd measure_clock arm (firmware, every 10 s, nearest record)
  reference path: DIFFERENT path (firmware via vcgencmd), at 0.1 Hz: the nearest record can be several seconds away, see max_distance_ms. Whether it is independent of the sysfs path is not verified here.
  distance limit that applies: max_instant_distance_10s_ms (10 s reference)
  phase      n         bias          MAE    p95 |err|  max distance ms (median)
  idle_start   8   -25000.000    25000.000   100000.000  4724 (2000.000)  skipped: dist 0, no ref 0  [no threshold]
  cpu50      4  -100000.000   100000.000   400000.000  4723 (2000.000)  skipped: dist 0, no ref 0  [no threshold]
  rest_cpu50   2        0.000        0.000        0.000  3276 (1776.000)  skipped: dist 0, no ref 0  [no threshold]
  mem100     4        0.000        0.000        0.000  4724 (2000.000)  skipped: dist 0, no ref 0  [no threshold]
  rest_mem100   2        0.000        0.000        0.000  3276 (1776.000)  skipped: dist 0, no ref 0  [no threshold]
  units: kHz

step response: not computed (frequency is not controlled by the stimulus, so there is no step to time).
EXPLORATORY: NO PRE-REGISTERED THRESHOLDS
== SoC temperature ==
sender source: thermal_zone0/temp (millidegrees / 1000)
truth: none: no ground truth (the stimulus does not control temperature)

sender minus reference: thermal_zone0/temp (sysfs, 1 Hz, nearest record)
  reference path: SAME file as the sender (thermal_zone0/temp): this checks the read and timestamp path only
  distance limit that applies: max_instant_distance_1hz_ms (1 Hz reference)
  phase      n         bias          MAE    p95 |err|  max distance ms (median)
  idle_start   8        0.000        0.269        0.538  276 (276.000)  skipped: dist 0, no ref 0  [no threshold]
  cpu50      4       -0.269        0.538        1.076  277 (277.000)  skipped: dist 0, no ref 0  [no threshold]
  rest_cpu50   2        0.538        0.538        1.076  276 (276.000)  skipped: dist 0, no ref 0  [no threshold]
  mem100     4        0.135        0.403        1.076  276 (276.000)  skipped: dist 0, no ref 0  [no threshold]
  rest_mem100   2        0.000        0.000        0.000  276 (276.000)  skipped: dist 0, no ref 0  [no threshold]

sender minus reference: vcgencmd measure_temp (firmware, every 10 s, nearest record)
  reference path: DIFFERENT software path to the same sensor, at 0.1 Hz; agreement says nothing about the sensor's absolute accuracy
  distance limit that applies: max_instant_distance_10s_ms (10 s reference)
  phase      n         bias          MAE    p95 |err|  max distance ms (median)
  idle_start   8        0.165        0.290        0.578  4724 (2000.000)  skipped: dist 0, no ref 0  [no threshold]
  cpu50      4        0.499        0.804        2.110  4723 (2000.000)  skipped: dist 0, no ref 0  [no threshold]
  rest_cpu50   2        0.837        0.837        1.106  3276 (1776.000)  skipped: dist 0, no ref 0  [no threshold]
  mem100     4        0.554        0.554        0.554  4724 (2000.000)  skipped: dist 0, no ref 0  [no threshold]
  rest_mem100   2        0.516        0.516        0.516  3276 (1776.000)  skipped: dist 0, no ref 0  [no threshold]
  units: deg C

step response: not computed (temperature is excluded because of thermal inertia).
EXPLORATORY: NO PRE-REGISTERED THRESHOLDS
== What this does not show ==
- Nothing here establishes absolute accuracy: no value is compared with an independent physical measurement. Only CPU (a known duty cycle) and memory (a known allocation) have a ground truth, and only by construction of the stimulus.
- CPU and memory are compared with the same kernel file (/proc/stat, /proc/meminfo) read by independent code: that checks the sender's windowing, timestamps and arithmetic, not the kernel's counters.
- Frequency and temperature are two software paths to the same sensor or driver: they check the sender's read and timestamp path, not the sensor. The vcgencmd references are logged every 10 s and compared at the nearest time, so they cannot resolve faster changes.
- The sender, the reference logger and the stimulus workers all run on the machine being measured. The logger's own CPU cost and its vcgencmd subprocess are unmeasured and are part of the CPU numbers.
- Only steady state is covered: the first windows after each phase boundary are excluded, so transients are not in the error statistics. Step response is measured against the sender's own plateau.
- Temperature is excluded from step response (thermal inertia) and frequency is not controlled by the stimulus, so neither has a step response here.
- All three logs use the Pi's wall clock; a clock step during the run would distort every comparison. The offset to the receiver clock is used only for the twin-visible time and carries the probe's offset error.
- The CPU comparison with the stimulus is reported both as the increase over the preceding idle phase (which cancels background load that is steady between the two phases) and raw (which includes it). The increase does not cancel background that changes between phases (the sender's once-a-minute work, the logger's vcgencmd call, other processes), so a difference is not by itself a reference error; in an idle phase the raw difference IS the background load.
- patched_at is the time Ditto acknowledged the PATCH, not the time the value is visible downstream (Mosquitto, Telegraf, InfluxDB): twin-visible times stop at Ditto's reply.
- The reference counters are sampled at 1 Hz and interpolated linearly. If the load changes within a second the interpolation error is counted as sender error.
- --skip-windows is an analysis option, not part of the pre-registered thresholds file. Use the default and do not change it after seeing data; the value used is printed.
- One device and the phases of one run: nothing here generalises beyond them.
```
