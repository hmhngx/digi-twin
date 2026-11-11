# Runbook: per-process logging, smoke test and the controlled trials on the Pi (Thursday 12 Nov 2026)

**Written 2026-11-11 for you to follow. NOTHING in it has run on the Pi.** Where something was tried at all, it was tried on the laptop's own Linux (WSL), which is not the Pi; those facts are labelled VERIFIED-LAPTOP. Everything about the Pi itself is UNVERIFIED-ON-PI until you bring the smoke-test output back.

The design behind this is `notes/PI_PROC_SAMPLER_DESIGN_2026-11-10.md`. This runbook is Stage A only: **no token, no firewall rule, no receiver, no sender, no Ditto.** The sender does not run during any of this. Nothing here ever asks for a password or a token; if a step seems to, stop.

## 0. How to type the commands

- **Every command below is one line.** Paste ONE line, press Enter, wait for the prompt, then the next. Never paste several lines at once: PowerShell runs a pasted block as it arrives.
- On Windows, clicking inside a console window can pause it until you press Enter (QuickEdit). Do not click in a window that is running something, or switch QuickEdit off in the window's properties first.
- `<COPY_METHOD>` stands for the file-copy tool you normally use between the laptop and the Pi. It is not named here on purpose. `<PI_USER>`, `<PI_HOST>` and `<PI_DIR>` stand for your login on the Pi, its address and an empty folder you create for this work. Replace them yourself; never write the real values into a file in the repository.
- Three kinds of window: **Laptop** (PowerShell, in the repository folder), **Window L** (an SSH session to the Pi, for the logger) and **Window W** (a second SSH session, for the work). A third Pi window **M** is for looking around during the long run.

## 1. What was and was not tried

| Fact | Status |
|---|---|
| All unit tests (1900-odd in the repository) pass on Windows; the new ones also pass under Linux's Python 3.14 | VERIFIED-LAPTOP |
| The logger run against the laptop's real `/proc`: processes found, names with spaces and parentheses handled, shares add up to the overall figure, window ratio 0.9992 to 1.0001, Ctrl+C / SIGTERM / SIGHUP each end the run with an end record, an existing output file is refused | VERIFIED-LAPTOP |
| The runner and the logger together on the laptop's Linux: the burner named `dtw_hashloop` is the top process in every sample of its run window and in none of the control's; the program is stopped with SIGTERM; both logs share the wall clock | VERIFIED-LAPTOP |
| A real run is refused (exit code 3, no file) when the temperature cannot be read | VERIFIED-LAPTOP |
| The two one-line workloads of section 5 run under bash; `timeout` exits with code 124 | VERIFIED-LAPTOP |
| Everything about the Pi: the `PF_KTHREAD` flag, tick accounting, `vcgencmd`, the cost of scanning `/proc`, the symlink names, whether `ffmpeg`, `xz` and `python3` are as on Monday, how long the rests take | UNVERIFIED-ON-PI |

## 2. Before you start (5 minutes, laptop)

1. The design note's section 10 lists eight decisions. This runbook uses the defaults: the four Monday programs (A1 ffmpeg, A2 xz, A3 memory holder, A4 hash loop), two replicates, two controls, 10 trials. **Worst case 9900 s = 2 h 45 min, best case 4500 s = 75 min**, plus the 10-minute smoke test. If you want a different set, say so before Thursday: it needs a new spec and a new schedule file, not an edit of the frozen one.
2. Nothing else may run on the Pi during the trials, and the board must stay where it is. Do not touch it, change its cooling, or open other sessions that load it.
3. Check that the laptop is on the commit you expect (the files below must exist):

```ps1
git log --oneline -6
```

4. Hash the six files you will copy. This is the hash of the **working-tree** files you are about to copy. A checkout with `core.autocrlf` may have turned line ends into CRLF, so its hashes can differ from the git blob and from the table in section 13; what matters is that the laptop's hashes equal the Pi's after the copy.

```ps1
Get-FileHash -Algorithm SHA256 pi\proc_sampler.py, pi\proc_logger.py, pi\run_trials.py, pi\run_apps.py, pi\proc_trials_apps_2026-11-10.json, pi\proc_trials_schedule_2026-11-10.json | ForEach-Object { $_.Hash.ToLower() + '  ' + (Split-Path $_.Path -Leaf) }
```

## 3. Copy the files to the Pi

They all go flat into one folder, because the programs import each other from their own folder. First create the folder (Window W):

```bash
mkdir -p <PI_DIR> && cd <PI_DIR> && pwd
```

Then, on the Laptop:

```ps1
<COPY_METHOD> pi\proc_sampler.py pi\proc_logger.py pi\run_trials.py pi\run_apps.py pi\proc_trials_apps_2026-11-10.json pi\proc_trials_schedule_2026-11-10.json <PI_USER>@<PI_HOST>:<PI_DIR>/
```

Back in Window W, hash what arrived and compare each line with the laptop's. **They must be identical; if one differs, copy that file again.**

```bash
sha256sum proc_sampler.py proc_logger.py run_trials.py run_apps.py proc_trials_apps_2026-11-10.json proc_trials_schedule_2026-11-10.json
```

Open Window L and go to the same folder:

```bash
cd <PI_DIR> && pwd
```

## 4. Set up and look around (Window W, 10 minutes)

The unique program names come from symbolic links to the Python interpreter (design note, D15). Create them and check they run:

```bash
mkdir -p dtw_bin && ln -sfn "$(readlink -f "$(command -v python3)")" dtw_bin/dtw_memhold && ln -sfn "$(readlink -f "$(command -v python3)")" dtw_bin/dtw_hashloop && ls -l dtw_bin
```

```bash
./dtw_bin/dtw_hashloop -c "print('hashloop link works')" && ./dtw_bin/dtw_memhold -c "print('memhold link works')"
```

Which tools exist? Monday ran ffmpeg, xz and python3 here, so these three should be found. `vcgencmd` is optional (the logger records a reason if it is missing).

```bash
for t in python3 ffmpeg xz vcgencmd; do command -v $t || echo "MISSING $t"; done
```

```bash
python3 --version
```

The logger's own offline self-test (it reads a made-up tree, never the real `/proc`). Expect `selftest: OK (15 checks)`:

```bash
python3 proc_logger.py --selftest
```

The plan (starts nothing). Expect `10 trials (4 programs, 2 controls)`, `worst case 9900 s (2 h 45 min)`, no `PLACEHOLDERS`, and real numbers after `now:` for temperature and memory. If either says `unavailable here`, **stop**:

```bash
python3 run_trials.py --apps proc_trials_apps_2026-11-10.json --schedule proc_trials_schedule_2026-11-10.json --print-plan
```

Nothing else may be running. This should print nothing:

```bash
pgrep -af "pi_sender|run_apps|run_trials|proc_logger|ffmpeg|xz|dtw_"
```

Write down the raw throttled value now, for the record (it is not interpreted anywhere):

```bash
vcgencmd get_throttled
```

## 5. The 10-minute smoke test

**Purpose:** to find out, before the long run, whether the logger sees the programs by their names, whether kernel threads are separated, whether the shares add up, whether the logger is cheap enough, and whether the hardware readings work. A single FAIL means the Thursday run does not go ahead.

**Window L**, start the logger for exactly 600 s with the hardware readings on (it creates the file; if `smoke_1.jsonl` exists the logger refuses, so use `smoke_2.jsonl`):

```bash
python3 proc_logger.py --out smoke_1.jsonl --interval 3.0 --duration 600 --hw
```

**Window W**, with a clock beside you. Times count from the moment the logger starts. The checker finds each program by its name, so the minutes need not be exact, but keep an idle gap before and between the programs.

| When | What | Command |
|---|---|---|
| 0:00 to 2:00 | nothing. Hands off. | |
| about 2:00 | the hash loop, 90 s, then it ends by itself | the first line below |
| about 4:00 | the memory holder, 90 s (150 MiB), then it ends by itself | the second line below |
| about 6:00 | ffmpeg for 60 s (`timeout` ends it; the exit code 124 is normal) | the third line below |
| 7:00 to 10:00 | nothing. The logger ends itself at 10:00. | |

```bash
./dtw_bin/dtw_hashloop -c $'import hashlib,time\nd=b"x"*65536\nend=time.monotonic()+90\nwhile time.monotonic()<end: hashlib.sha256(d).digest()'
```

```bash
./dtw_bin/dtw_memhold -c $'import time\nb=bytearray(150*1024*1024)\nend=time.monotonic()+90\nwhile time.monotonic()<end:\n    for i in range(0,len(b),4096): b[i]=1\n    time.sleep(1)'
```

```bash
timeout 60 ffmpeg -nostdin -hide_banner -loglevel error -f lavfi -i testsrc2=size=640x360:rate=30 -t 100000 -c:v libx264 -preset veryfast -threads 1 -f null -
```

When Window L prints `proc_logger finished: completed (200 samples)`, note the hash and the size, and the raw throttled value again:

```bash
sha256sum smoke_1.jsonl && ls -l smoke_1.jsonl
```

```bash
vcgencmd get_throttled
```

**Copy it back** (Laptop). `notes\_pi_runs\` is git-ignored and is where the recorded runs live; the checker and the analysis only ever read from it:

```ps1
<COPY_METHOD> <PI_USER>@<PI_HOST>:<PI_DIR>/smoke_1.jsonl notes\_pi_runs\
```

```ps1
Get-FileHash -Algorithm SHA256 notes\_pi_runs\smoke_1.jsonl | ForEach-Object { $_.Hash.ToLower() }
```

That hash must equal the Pi's `sha256sum` of `smoke_1.jsonl`. Then the checks:

```ps1
python scripts\check_proc_smoke.py --logger notes\_pi_runs\smoke_1.jsonl
```

### Reading the result

Eleven lines, each PASS or FAIL, then `OVERALL`. Exit code 0 means all pass. Every threshold is our choice (design note, section 8), not derived from anything.

| Line | A FAIL most likely means | What to do |
|---|---|---|
| `names_dtw_hashloop`, `names_ffmpeg` | the program was not first by CPU, or never appeared (a wrong link, or the program did not start) | stop; bring the output back |
| `names_dtw_memhold` | the holder was not the largest resident process among the listed ones, or was never listed (the logger lists only the top 5 by CPU) | stop; this decides whether the memory program can be checked at all |
| `kernel_threads` | the kernel-thread flag does not behave as assumed on this kernel, or kernel-looking names leak into the list | stop; the fallback rule needs a new dated note |
| `unattributed_idle` | a lot of CPU time at idle belongs to no listed process | stop; bring the output back |
| `reconciliation_load` | under load the parts do not add up to the overall figure | stop |
| `tick_ratio` | the kernel's tick total differs from cores x tick rate x window | stop; the share definition (D1) needs a look |
| `self_overhead` | the logger itself costs more than 1 pp of the machine | stop; the cheaper variant in the design note (decision 2) is the next step |
| `hardware` | a reading is null with no reason, or too few readings. Null WITH a reason (for example `not_found`) passes and is reported; it only means that reading is unavailable. | read the detail line |
| `cadence_and_size` | the window is not 3 s, or a line exceeds 1700 bytes | stop |
| `always_present` | temperature or frequency missing in more than 1 % of samples | stop |

**If everything passes, go on. If anything fails, do NOT start Thursday's run; bring the full checker output (and `smoke_1.jsonl` if asked) back.**

## 6. The Thursday run

Preconditions: the smoke test passed; the Pi has been idle for at least 10 minutes; the board has not been moved. Check there is room on the SD card (the logger writes at most about 2 MB per hour) and that nothing is running:

```bash
df -h .
```

```bash
pgrep -af "pi_sender|run_apps|run_trials|proc_logger|ffmpeg|xz|dtw_"
```

Optional but wise: run the two commands inside `tmux` so a dropped connection does not end the session. If `command -v tmux` finds nothing, use two ordinary SSH windows; a dropped window then ends its program cleanly (it writes an end record) but the session is incomplete.

```bash
command -v tmux
```

**Window L**: start the logger first and let it run alone for 30 s. No `--duration`: you stop it yourself at the end. It refuses to overwrite, so a second attempt needs new names (`thu2_...`).

```bash
python3 proc_logger.py --out thu_logger.jsonl --interval 3.0 --hw
```

**Window W**: start the runner. It prints nothing until it ends. It writes the event log, stops everything at 80 C or 75 % memory used, and names itself `dtw_runner` so the logger can tell it from other python3 processes.

```bash
python3 run_trials.py --apps proc_trials_apps_2026-11-10.json --schedule proc_trials_schedule_2026-11-10.json --out thu_events.jsonl
```

**Window M** (optional, to look, never to act): the last event, the temperature in millidegrees, the memory.

```bash
tail -n 1 thu_events.jsonl | cut -c1-200
```

```bash
cat /sys/class/thermal/thermal_zone0/temp
```

```bash
free -m
```

**When Window W prints `run_trials finished: completed`:** wait one more minute, then press Ctrl+C in Window L. It prints `proc_logger finished: SIGINT (...)`; exit code 1 after a Ctrl+C is normal. Then:

```bash
tail -n 1 thu_events.jsonl | cut -c1-200
```

The last line must be the `end` record with `"reason":"completed"` and `"trials_completed":10`. Then no program may be left, and the raw throttled value again:

```bash
pgrep -af "ffmpeg|xz|dtw_"
```

```bash
vcgencmd get_throttled
```

## 7. When to stop

| Situation | What to do |
|---|---|
| The runner prints `REFUSED` or ends at once | nothing was started; read the message (usually: the temperature or memory could not be read) |
| `guard_stop` in the event log, or `run_trials finished: guard_stop` | the runner stopped everything itself (80 C or 75 % memory used, or a sensor unreadable for 10 checks). Do not restart in the same session: copy the files back as they are |
| Temperature above 78 C in Window M | Ctrl+C in Window W, wait for `finished`, then Ctrl+C in Window L |
| You need the Pi for anything else | the same |
| SSH is lost and does not come back within a few minutes | the runner and logger stop cleanly when the session ends; if the Pi itself does not answer, switch it off and on at the plug as you normally would. Files already written stay. |
| A program is still running after the runner ended | `pkill -x ffmpeg`, `pkill -x xz`, `pkill -f "dtw_bin/dtw_"` (each only if `pgrep` showed it) |

A partial session is still data: copy it back, say so, and do not rerun into the same file names.

## 8. Copy the logs back and hash them

On the Pi, once, for the record (Window W):

```bash
sha256sum thu_logger.jsonl thu_events.jsonl && ls -l thu_logger.jsonl thu_events.jsonl
```

On the Laptop (this puts them in the read-only run folder; never edit them afterwards):

```ps1
<COPY_METHOD> <PI_USER>@<PI_HOST>:<PI_DIR>/thu_logger.jsonl <PI_USER>@<PI_HOST>:<PI_DIR>/thu_events.jsonl notes\_pi_runs\
```

```ps1
Get-FileHash -Algorithm SHA256 notes\_pi_runs\thu_logger.jsonl, notes\_pi_runs\thu_events.jsonl | ForEach-Object { $_.Hash.ToLower() + '  ' + (Split-Path $_.Path -Leaf) }
```

Both hashes must equal the Pi's. Keep all four numbers (two files, two hashes) in your notes.

## 9. The analysis (once)

Run it once on the real files and read the output before deciding anything. It prints the report and writes it; it refuses to overwrite and refuses to write into `_pi_runs`. Change the date in the names if you run it on another day.

```ps1
python scripts\analyze_pi_proc_trials.py --logger notes\_pi_runs\thu_logger.jsonl --events notes\_pi_runs\thu_events.jsonl --out-md notes\PI_PROC_TRIALS_REPORT_2026-11-12.md --out-json notes\PI_PROC_TRIALS_REPORT_2026-11-12.json
```

How to read it:

- The first line says **EXPLORATORY. NOT VALIDATED.** (a report from test data says SYNTHETIC instead; there is none in the repository).
- `rise_300` is the mean temperature of the last minute of the 300 s run minus the mean of the trial's own 60 s pre-window. It is a fixed-time measure, not a steady-state value.
- A trial with a hard flag (`app_not_started`, `exited_early`, `guard`, `interrupted`, `not_run`, `insufficient_data`, `gaps`, `name_mismatch`, `control_contaminated`) is listed and left out of the comparison. `rest_incomplete` (the rest hit its 600 s cap) is soft: the trial stays in and is marked, and the next trial's start temperature shows the heat left over.
- A difference between two programs is reported only if it exceeds twice the larger replicate range AND the control drift. That is **a rule of thumb we chose, not a statistical test.** Otherwise the report says "no difference detectable at this sample size".
- **Wording you may use:** "followed by a rise of X C relative to the pre-window in these trials on this board." Do not write that a program causes a rise, do not generalise to other boards or programs, and do not call any of it validated.
- The logger lists only the top 5 processes by CPU. The memory holder's name check and the per-name means depend on that.

## 10. Clean up

Only after the files are copied back and the hashes match. On the Pi, in `<PI_DIR>` (Window W):

```bash
rm -f smoke_1.jsonl thu_logger.jsonl thu_events.jsonl
```

```bash
rm -f dtw_bin/dtw_memhold dtw_bin/dtw_hashloop && rmdir dtw_bin
```

```bash
rm -rf __pycache__ && rm -f proc_sampler.py proc_logger.py run_trials.py run_apps.py proc_trials_apps_2026-11-10.json proc_trials_schedule_2026-11-10.json
```

Nothing else on the Pi was touched: no sender, no token, no firewall rule, no service. There is nothing to shut down because of this work. On the laptop, `notes/_pi_runs/` is git-ignored; do not commit it.

## 11. If something goes wrong

| Message or symptom | Likely cause |
|---|---|
| `ModuleNotFoundError: proc_sampler` or `run_apps` | the files are not all in the folder you are running from (section 3) |
| `ERROR the output file exists and will not be overwritten` | use a new file name; nothing was changed |
| `REFUSED the SoC temperature cannot be read` | the thermal file is not readable by this user; stop and report |
| `FileNotFoundError` for `./dtw_bin/...` in the event log (`app_skipped`, `spawn_failed`) | you are not in `<PI_DIR>`, or the links were not made (section 4) |
| `ffmpeg: command not found` | it is not installed; do not install anything on the day: report it |
| The checker's `names_...` fails but the program ran | the link name is not what the kernel reports; send the output back |

## 12. After the run

Bring back: the analysis report (both files), the four hashes, the raw throttled values from before and after, and anything odd you saw. The design note's section 11 lists what this work does not claim; the report repeats the main limits.

## 13. Hashes of the files at the time of writing

Of the working-tree files on the laptop that wrote this runbook (line ends LF; the git blobs are the same here). A checkout that converts line ends will show different hashes for the same content; then the laptop-to-Pi comparison of section 3 is the one that counts.

| File | sha256 |
|---|---|
| `pi/proc_sampler.py` | `5f69ef4e9e367cf37c827a6f16ea1ec009ff05b99b3f96adc9d6b79a5fe9800b` |
| `pi/proc_logger.py` | `c698f9b4cb17a610eeb0ce7bd52692c55206aba2681c44084dcd20f040b29e34` |
| `pi/run_trials.py` | `2c099fa50bc276e23290b7044fa70a5383aa85ba0d6dc760ee3a303e0ba92df2` |
| `pi/run_apps.py` (frozen, imported, never edited) | `52251e4d00bb87e292145d9450a74a452226360c5fcaa962249072a28b877000` |
| `pi/proc_trials_apps_2026-11-10.json` | `53da9bbc94a1989ad8b98d3b771907717ec2be12dfc0db474adf47e919338e1c` |
| `pi/proc_trials_schedule_2026-11-10.json` (frozen, generated from the spec) | `1aa747ce83fa98afe02b81b7cd705beb082b7ba4bc47451297e5c9ed42990094` |
| `scripts/check_proc_smoke.py` (laptop) | `d4069a6384b3f2dd51faa1b5a42fa61d1a79d81bca3f2c76987ae0ecba26226e` |
| `scripts/analyze_pi_proc_trials.py` (laptop) | `5391a6fd8565ee3e7ec856715b11170af7e501c1663b747c5ad836d5b0170ea6` |

The runner records the sha256 of the schedule and of the apps file it was given in the first line of its event log, and the analysis prints them, so the run can always be tied to these files.
