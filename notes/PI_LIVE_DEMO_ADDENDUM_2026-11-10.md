# Addendum to the live demo runbook (2026-11-10)

`notes/PI_LIVE_DEMO_RUNBOOK_2026-11-10.md` is **not edited**; this file lists what in it is stale or wrong, as of 2026-11-10 (the day of the meeting). Line numbers are those of the runbook as committed (re-read in full today). Every item says CONFIRMED, REJECTED or UNVERIFIED and gives its evidence.

**Evidence tags.** **[R1a]** = the ask tool run today, single shot, on the recorded Monday receiver log (`notes\_pi_runs\receiver_20261110T030822Z.jsonl`), with the default coverage file and `--stale-after 1000000000`; recorded data, never live. **[R1b]** = the same on truncated copies of that log. **[RES:n]** = `notes/PI_APPS_SESSION_RESULTS_2026-11-09.md` line n. **[ASK:n]** = `scripts/ask_pi_twin.py` line n. **[REC:n]** = `twin/pi_receiver.py` line n.

## Section 4 against the tool's real output [R1a]

| Row (runbook line) | What the runbook says you should see | The tool printed | Result |
|---|---|---|---|
| light (84) | `TEMPERATURE: NO OVERHEATING PREDICTED (inside the range of the data)`, `MEMORY: FITS IN MEMORY` | both strings, the memory line continues `(22.56 % used after the app; ...` | MATCH (the runbook string is the start of the line) |
| heavy 5 min (85) | `TEMPERATURE: CANNOT TELL, reason: longer than any hold seen at this load` | identical | MATCH |
| lowered limit (86) | `TEMPERATURE: OVERHEATING PREDICTED` | identical | MATCH |
| memory (87) | `MEMORY: MAY NOT FIT IN MEMORY (would leave less than 200 MiB)` | that text, then `(101.56 % used after the app; the limit is 77.90 % ...` | MATCH (start of the line); see A11-d |
| stale (88) | `STATE IS STALE (age n s): no verdict` | `STATE IS STALE (age 41037.8 s): no verdict` | MATCH (`n` is a placeholder) |
| heavy, `--horizon 60` (90) | NO OVERHEATING PREDICTED | `TEMPERATURE: NO OVERHEATING PREDICTED (inside the range of the data)` | MATCH |

## A1. Section 0, line 11: the model description understates the under-prediction. CONFIRMED

- **Current text (shortened):** "Model v0 is **frozen, fitted on one run, ...**. It levels off at 68.88 C at 100 % CPU, below temperatures the same run reached, so it under-predicts late in sustained high load."
- **Why it understates:** the scorer found negative bias at every horizon, not only late: whole session -1.315 to -2.607 C (h = 15 to 300 s) [RES:85-90]; full load and final rest -2.588 to -5.349 C [RES:96-101]; for targets above 69.0 C, bias -5.119 C, n 1182 [RES:103]. v0 is "better than hold-last" only at h = 120, 240 and 300 s; at 15, 30 and 60 s hold-last has the lower error and the rules give no verdict [RES:85-90, 96-101, 103].
- **Correct text:** "Model v0 is frozen and was fitted on one run (30 Oct). Scored once on the Monday session it predicted lower than the readings at every horizon: bias (prediction minus reading) -1.3 to -2.6 C over the whole session, -2.6 to -5.3 C in full load and final rest, and -5.119 C (n 1182) for readings above 69.0 C. It beat hold-last only at horizons of 120 s and longer; at 15, 30 and 60 s hold-last had the lower error. This is a what-if: the scorer gives v0 the realised CPU load, hold-last gets no such help [RES:47, 138]. Exploratory; one Pi, one session."

## A2. Section 3.3, lines 51 and 55: "nothing is echoed". UNVERIFIED here; change recommended

- **Current text:** line 51 `$env:PI_SHARED_TOKEN = Read-Host "Paste the token"`; line 55 "paste it, nothing is echoed."
- **Evidence:** I could not type into a prompt from this non-interactive shell, so I cannot show whether `Read-Host` without `-AsSecureString` echoes the typed text under Windows PowerShell 5.1: UNVERIFIED. Nothing in the repo shows that the current line masks input either, so "nothing is echoed" is an unsupported statement. The same line is in three other runbooks (apps 163, bring-up 59, thermal 110).
- **Correct text (masked form):** `$s = Read-Host "Paste the token" -AsSecureString ; $env:PI_SHARED_TOKEN = [System.Net.NetworkCredential]::new('', $s).Password`. **Untested as typed input on this laptop.** What I did run: the conversion half with a dummy string (not a token) printed that string back in Windows PowerShell 5.1.26100.9711 and in PowerShell 7.6.9. The masking half (asterisks while typing) is untested.
- Also on line 55: the generator command prints the token in clear in the window; run it out of view.

## A3. Section 3.3, line 52: `--dry-run` is a decision, not the default. CONFIRMED (the prose of line 55 already says "decide before you start")

- **Current text:** the code block shows only `... --bind <LAPTOP_IP> --dry-run`.
- **Receiver's own help text for `--dry-run`:** "accept and log samples but make no Ditto request at all" [REC:511-512]. I read the code and did not run the receiver. In dry-run mode an applied sample is not sent to Ditto; its `ditto` field is `disabled` [REC:211-213, 231], and the console line ends `ditto=disabled` [REC:237]. The start line says `DRY RUN (no Ditto requests)` or `live Ditto PATCH` [REC:559-560].
- **Correct text:** show both forms and say what each supports. Dry run: `... --bind <LAPTOP_IP> --dry-run` (no cluster needed; the run log's `ditto` field reads `disabled`, so it supports **no** "the twin is synchronised" statement). Live: `... --bind <LAPTOP_IP>` (needs the Ditto stack and port-forwards). Monday's receiver ran live: its start record has `dry_run` false and 1569 of 1570 samples have `ditto` ok [RES:26].

## A4. Section 3.5 (line 68) says 30 seconds, section 6 (line 100) says 2 minutes. CONFIRMED

- **Current text:** "If nothing arrives after 30 seconds, go to section 6." / "If W1 shows no lines after 2 minutes ... stop trying".
- **Recommendation (a judgement, not a measurement):** use **2 minutes in both places**. Nothing here measures how long a first line takes on the office hotspot (the runbook marks it UNVERIFIED, lines 66 and 76), and 30 s would drop a start that is merely slow; set-up has 10 minutes planned (line 28). Correct text for 3.5: "If nothing arrives after 2 minutes, go to section 6."

## A5. Section 4 and 3.6: `--profiles/--app` cannot be combined with `--app-cpu-pp/--app-mem-pp`. CONFIRMED

- **Evidence:** a deliberate combined run exited **2** with `input error: use either --profiles with --app, or --app-cpu-pp with --app-mem-pp, not both` [R1a; ASK:482-483].
- **Current text:** line 73 contains `--app-cpu-pp 10 --app-mem-pp 1 --watch 3`; line 80 says "or use `--profiles <PROFILES_JSON> --app <APP>`".
- **Correct text:** when using `--profiles`, **remove `--app-cpu-pp 10 --app-mem-pp 1`** from the 3.6 command and add `--profiles <PROFILES_JSON> --app <APP>`; keep `--watch 3` and `--answer-log`. The reverse also holds: after the common part of 3.6, a row re-gives `--app-cpu-pp`/`--app-mem-pp`, and the **last** occurrence wins (a run with `10 1 80 6` used 80 and 6) [R1a].

## A6. Section 4 row 2, line 85: "The model only saw 90-second holds at that load". CONFIRMED for the default file; add the explanation

- **True for the default coverage file:** `notes/PI_ASK_COVERAGE_2026-11-08.json` key `longest_hold_ge_75pct_cpu_s`, `value` 90 (line 15). But Monday's full-load phase held 360 s: `notes/PI_APPS_COVERAGE_EXTRA_2026-11-09.json` key `longest_hold_ge_75pct_s` = 360 (line 6), highest temperature 77.902 C (line 5).
- **Add this to the "what to say":** "The default range is the 30 Oct data on purpose: that is what v0 was fitted on, and Monday is the test it was not fitted on. I do not add Monday's range with `--coverage-extra`, because the tool would then stop saying CANNOT TELL for heavy loads and say NO OVERHEATING PREDICTED, while the real Pi reached 77.902 C in full load [RES:127] against a v0 maximum of 68.86 C."
- **The 68.86 C:** verified. The burn4 profile run [R1a] prints `Predicted maximum over the horizon: 68.86 C (v0 plateau at this load 68.86 C)` (from the last recorded state, 51.002 C).
- **The verdict under `--coverage-extra`: UNVERIFIED by running.** I did not run it: the instructions for this work both forbade `--coverage-extra` with the tool anywhere and asked for a throwaway diagnostic run with it, and I kept the stricter instruction. From the code: with coverage (77.902 C, 360 s) and a predicted maximum of 68.86 C, rule (a) does not fire, the range and hold rules do not fire (68.86 <= 77.902; 300 s <= 360 s) and the result is NO OVERHEATING PREDICTED [ASK:298-309, 171-197]. The extra file's own caution says the same in words (line 27).

## A7. Section 4 row 3, line 86 (lowered limit). CONFIRMED; add the Monday maximum

- **Current text (shortened):** "With the real 75 C limit, v0's plateau at 100 % CPU is 68.88 C, so v0 cannot reach it. That is a limit of v0, ...".
- **Add:** "On Monday the real Pi reached 77.902 C in the full-load phase [RES:127], while v0's plateau at 100 % CPU is 68.879 C (`notes/PI_MODEL_V0_FROZEN_2026-11-08.json:16`). The rule firing at 55 C is a demonstration; the model does not reach what the Pi reached."

## A8. Section 5, line 95: "measure that case on the Pi ... and refit as a new model v1". CONFIRMED

- **Evidence:** no model v1 exists and none is promised for today [RES:135]; Monday already measured a 360 s hold at full CPU and 77.902 C [RES:140].
- **Correct text:** "A possible next step, not done and not promised for today: fit a model v1 on the Monday data and score it on a new run."

## A9. Section 6, line 106: the age is in "days". CONFIRMED (the tool prints seconds)

- **Evidence:** `Inputs (newest sample seq 1569, age 41036.6 s on the laptop clock; ...)` [R1a]; the age is `(now - received_at_ms) / 1000` [ASK:323, 368-372].
- **Age at 4:30 PM:** the newest sample was received at 1794285028369 ms = 2026-11-10 04:30:28.369 UTC. 4:30 PM on 2026-11-10 in the laptop's time zone (Eastern Standard Time, UTC-05:00; the meeting's time zone is assumed to be the same, UNVERIFIED) = 21:30:00 UTC. 21:30:00 minus 04:30:28.369 = 17 h minus 28.369 s = **61171.6 s = 16.99 h** (16 h 59 min 32 s).
- **Correct text:** "the printed `age` (in seconds; about 61,000 s, about 17 hours, at 4:30 PM) is the proof that it is recorded."

## A10. Section 6, line 106: "[UNVERIFIED] until the Monday logs exist". CONFIRMED stale

- **`<MONDAY_RECEIVER_LOG>`** = `notes\_pi_runs\receiver_20261110T030822Z.jsonl` (sha256 `bee5ec9d...ebdc0`, the same as [RES:18]). **`<PROFILES_JSON>`** = `notes\PI_APPS_PROFILES_2026-11-09.json` (sha256 as written `2f291bc4...d5c`, [RES:160]). **`<APP>`** is one of `A1`, `A2`, `A3`, `A4`, `burn4` (the keys of that file).
- **Tested offline today** with the line-103 command [R1a]: all five exit 0. A1 to A4 print NO OVERHEATING PREDICTED (predicted maximum 57.25, 56.89, 53.00, 56.87 C from the 51.002 C state); **burn4 prints CANNOT TELL, reason: longer than any hold seen at this load** (68.86 C). Replace "[UNVERIFIED] until the Monday logs exist" with "tested offline on 2026-11-10; the live feed is still untested".

## A11. Other stale or wrong items found

- **a. Line 3, "Not run."** True for the live feed. The tool has since been run on recorded data (this addendum, [R1a]; [RES:149] for an earlier offline run).
- **b. Line 3 placeholder list** omits `<PI_HOST>` (used on line 34) and `<MONDAY_RECEIVER_LOG>` (line 103). Add them or use `<PI_IP>` on line 34.
- **c. Line 76, "age 1.x s".** The age is the time since the newest sample arrived; samples come about every 3 s (median spacing 3.000 s, [RES:28]), so expect 0 to about 3 s. `1.x` is a guess; UNVERIFIED live.
- **d. Line 87 (memory row).** The tool prints a percentage above 100: `memory 101.56 %` and `(101.56 % used after the app; ...` [R1a]. Cause: memory after the app is current memory plus the added points with no cap, while the CPU is capped to 0 to 100 [ASK:337-338, 385, 388-390]. Add to "what to say": "Over 100 % means the program would not fit at all."
- **e. Line 90**, "[UNVERIFIED] that each line looks as written": all six rows were matched against the tool's output on recorded data (table above). Keep UNVERIFIED for a live feed.
- **f. Not in the runbook: a hot state.** When the newest reading is itself at or above the limit, the tool prints OVERHEATING PREDICTED, because the predicted maximum includes the current reading [ASK:300, 341]. On a truncated copy cut at the 77.902 C reading, both the light and the heavy row print OVERHEATING PREDICTED with `Predicted maximum over the horizon: 77.90 C` [R1b]. With `--threshold 80` the heavy row prints `CANNOT TELL, reason: outside the range of the data; longer than any hold seen at this load` [R1b]. On a copy cut at 70.37 C (inside the range) both rows print CANNOT TELL, reason: longer than any hold seen at this load [R1b]. These are truncated copies of recorded data.
