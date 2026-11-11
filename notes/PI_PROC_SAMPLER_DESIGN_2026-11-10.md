# Pi per-process and per-core load sampler: design note (2026-11-10)

**STATUS: DESIGN ONLY.** No code has been written for this work, nothing has run on the Pi, and no data from it exists. Every definition below is fixed before any data. After the first Pi run these definitions are not edited; a change is a new dated note that says what changed and why.

Labels used for every claim about code, `/proc` or the Pi:

| Label | Meaning |
|---|---|
| **VERIFIED-REPO** `file:line` | read in this repository on 2026-11-10 |
| **VERIFIED-LAPTOP** | a command run on the laptop on 2026-11-10 inside WSL2 (Linux 6.6, x86_64, Python 3.14.4). It shows how Linux behaves there. It says nothing certain about the Pi's kernel. |
| **UNVERIFIED-ON-PI** | nothing is known until the user returns smoke-test output from the Pi |
| **OUR CHOICE** | a number or rule we picked. It is not derived from anything and is not a statistical result. |

## 1. What this serves

The four questions are kept in their original, ambiguous wording. This note does not decide what "program", "app" or "processor" means.

- **Q1** How do CPU, memory and temperature change as different programs run?
- **Q2** Can the Pi report how many programs run and which (names)?
- **Q3** Which program is FOLLOWED BY a temperature rise?
- **Q4** The professor asked for consumption per "processor" instead of only overall. "Processor" may mean per process or per core, so both are implemented.

Out of scope: electrical consumption. A Pi 3 B+ has no sensor for it, so nothing here measures it, and no field, column or sentence in this work is named after it. "Consumption" in Q4 can only mean CPU time share and resident memory.

## 2. Evidence this design stands on

| Fact | Source |
|---|---|
| Overall cpu%: aggregate `cpu` line of `/proc/stat`, first 8 columns (user nice system idle iowait irq softirq steal); `total` = their sum, `idle` = idle + iowait; `cpu% = round(100 * (d_total - d_idle) / d_total, 2)`; guest columns excluded | VERIFIED-REPO `twin/pi_protocol.py:134-161` |
| Overall memory%: `round(100 * (MemTotal - MemAvailable) / MemTotal, 2)`, no MemFree fallback | VERIFIED-REPO `twin/pi_protocol.py:164-181` |
| The sender's cpu window is measured on `time.monotonic()` between two `/proc/stat` reads; a bad cycle gives no value, never 0 | VERIFIED-REPO `pi/pi_sender.py:97-128` |
| The sender paces on a monotonic grid and never catches up after a late cycle | VERIFIED-REPO `pi/pi_sender.py:539-544` |
| Protocol version 1, body limit 8192 bytes | VERIFIED-REPO `twin/pi_protocol.py:24,27` |
| Unknown top-level keys are ignored; unknown names inside `measurements` go to `rejected_features`; only validated measurements reach the receiver log and Ditto | VERIFIED-REPO `twin/pi_protocol.py:299-343`, `twin/pi_receiver.py:99-108,222-236` |
| `pi/run_apps.py` is frozen. Its events carry `t_epoch_ms` (`time.time_ns()//10^6`) and `t_mono_ns` (`time.monotonic_ns`) | VERIFIED-REPO `pi/run_apps.py:426-427,469-472` |
| Its temperature guard is 80.0 C, can only be lowered, is read about once a second, and a trip stops everything and ends the schedule | VERIFIED-REPO `pi/run_apps.py:101,104,488-499,653` |
| Its memory check is **only before each app starts** (MemAvailable minus the app's estimate must leave 200 MiB). There is no check during a run and no percent threshold | VERIFIED-REPO `pi/run_apps.py:319-327,502-514` |
| `pi/reference_logger.py` already exists (raw counters, `vcgencmd` every 10 s, fails soft). The new logger is a different tool with a different job | VERIFIED-REPO `pi/reference_logger.py:3-48,157-175,277-291` |
| Session 1 reference log had 61 `vcgencmd` records; `cpuinfo_cur_freq` was unreadable as the normal user in all 609 records. Whether the `vcgencmd` fields parsed was not checked here | VERIFIED-REPO `notes/PI_SESSION1_RESULTS_2026-10-27.md:15-16,357` |
| `scaling_cur_freq` may not reflect the real clock | VERIFIED-REPO `notes/PI_MEETING_BRIEF_2026-11-10.md:76` |
| Monday: 4 cpus; idle baseline temp 49.180 C, mem 23.583%; footprints A1 +27.431 pp cpu / +4.735 pp mem, A2 +25.132 / +10.451, A3 +0.893 / +17.076, A4 +25.027 / -0.276; rest_A1 mean 52.616 C (did not return to idle) | VERIFIED-REPO `notes/PI_APPS_SESSION_RESULTS_2026-11-09.md` section 4; the start record of `notes/_pi_runs/apps_session_2.jsonl` |
| The sensor step is 0.538 C | VERIFIED-REPO `scripts/score_pi_apps_session.py:65` |
| Monday's statistics start 60 s after a phase start | VERIFIED-REPO `scripts/score_pi_apps_session.py:61` |
| Test command: `python -m unittest` from the repo root, 1609 tests, OK, 19 skipped | VERIFIED-LAPTOP (Windows, Python 3.12.10) |

## 3. Definitions

### D1 Per-process cpu_pct (share of the WHOLE machine)

```
cpu_pct = delta(utime + stime ticks) / (clk_tck * dt_s) / n_cores * 100
```

- `utime` and `stime` are fields 14 and 15 of `/proc/PID/stat`. `clk_tck` is `os.sysconf("SC_CLK_TCK")`, read once at start. `n_cores` is the number of `cpuN` lines in the same cycle's `/proc/stat` read.
- `dt_s` is the **measured** monotonic time between the stamps taken right after two consecutive `/proc/stat` reads. It is never the nominal 3.0 s. This is the same window rule as the sender (`pi/pi_sender.py:115`).
- One busy core of four reads as 25.00. A process can reach 100.00 only by keeping every core busy.
- The result is rounded to 2 decimals and never clamped. A value that is not credible is not written: if `delta_ticks > 1.2 * n_cores * clk_tck * dt_s + 2` the process is left out of the list and the sums and counted in `skipped.implausible`.
- `cutime` and `cstime` are not used. Time of children that exited between two cycles therefore lands in `unattributed_cpu_pct` (D5).
- The line also carries the raw `n_cores`, `clk_tck`, `dt_s` and `d_total_ticks` (the sum of the first 8 columns of the aggregate line, differenced). The analysis can then compute `tick_ratio = d_total_ticks / (n_cores * clk_tck * dt_s)` and see how well the nominal denominator matches the kernel's own tick total. In WSL the ratio was 0.9997 over 5.0 s (VERIFIED-LAPTOP); on the Pi it is UNVERIFIED-ON-PI. The sender divides by `d_total` instead; we follow your D1 and keep the raw numbers so the other denominator can always be recomputed. Nothing is renormalised.
- The first cycle has no baseline: its line is written with `warmup: true` and every cpu field null (same rule as the sender, `pi/pi_sender.py:113-114`).
- `/proc/PID/stat` reports process-wide totals, threads included. VERIFIED-LAPTOP: two GIL-free hashing threads gave 1.99 cores' worth of ticks over 3.0 s. UNVERIFIED-ON-PI.
- Skew inside one scan is bounded by `scan_ms`, which the line records. Every process uses the cycle's single `dt_s`.

### D2 Process identity

A process is the pair `(pid, starttime)` with `starttime` = field 22 of `/proc/PID/stat`. A pid seen again with a different `starttime` is a new process (pid reuse): the old entry is dropped and the new one starts fresh. A key not present in the previous scan is new; its delta is its full `utime + stime` at first sight, subject to the plausibility rule in D1. A key that disappears is an exited process; its last ticks are lost to `unattributed_cpu_pct`.

### D3 Name

- Read the whole `/proc/PID/stat` as bytes, decode with `errors="replace"`, take `comm` as the text between the **first** "(" and the **last** ")", and parse the remaining fields after that last ")". VERIFIED-LAPTOP: names containing a space, parentheses (`a b)c(d`) and even a newline were recovered correctly this way, and WSL's pid 2 has the real comm `init-systemd(Ub` (an unbalanced "(").
- Sanitise: every character outside `[A-Za-z0-9._+:-]` becomes "_"; at most 15 characters (the kernel truncates a 23-character name to 15, VERIFIED-LAPTOP); an empty result becomes "_". Example: `kworker/u8:2` would be written `kworker_u8:2`.
- **Never read** `cmdline`, `environ`, `exe`, `cwd`, `maps`, `fd`, `status`, or anything under `task/`. Argument strings never enter the program or any file.
- The complete allow-list of reads is:
  - `<proc_root>/stat`, `<proc_root>/meminfo`, `<proc_root>/loadavg`, `<proc_root>/self/stat`, `<proc_root>/<pid>/stat`, `<proc_root>/<pid>/statm`;
  - `<sys_root>/class/thermal/thermal_zone0/type` and `.../temp`, and `<sys_root>/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq`;
  - a directory listing of `<proc_root>` for numeric names;
  - with `--hw` only: the `vcgencmd` binary with two fixed argument lists, never through a shell.
- Every file access goes through one small injected object (`read(path)`, `listdir(path)`) that refuses a path outside the list. The Phase 2 test uses a recording version of it.

### D4 Kernel threads

A process whose stat flags (field 9) include `PF_KTHREAD = 0x00200000` is a kernel thread. It is left out of the process list and its ticks are summed into one `kernel_threads_cpu_pct`. UNVERIFIED-ON-PI: WSL hides kernel threads (pid 2 there is WSL's init), so the flag's meaning could only be tested on fake trees. The field position itself was confirmed in WSL (VERIFIED-LAPTOP: field 4 equals the real parent pid, fields 14 and 15 behave as ticks).

Every line records two raw counts, `n_kthreads` (flagged) and `n_ppid2` (processes whose parent is pid 2). On a real kernel the expected relation is `n_kthreads` = `n_ppid2` + 1 (the +1 is pid 2 itself), give or take a race. The smoke test checks this. If it fails, the documented fallback is to classify "pid 2 or parent pid 2" as kernel thread, as a one-constant change in a new dated note.

### D5 Unattributed share

```
unattributed_cpu_pct = cpu_pct_overall
    - ( sum of cpu_pct over ALL non-kernel processes, listed or folded into other
      + kernel_threads_cpu_pct
      + self.cpu_pct + self.children_cpu_pct )
```

`cpu_pct_overall` is the sender-definition value from the same `/proc/stat` read. The result can be negative; it is **never clamped, hidden or renormalised**. Expected contents: children that exited between cycles, interrupt and steal time that no process is charged, rounding, tick skew. UNVERIFIED-ON-PI.

### D6 Per-process memory

`rss_pct = statm field 2 (resident pages) * os.sysconf("SC_PAGE_SIZE") / (MemTotal * 1024) * 100`, with `MemTotal` from the same cycle's `/proc/meminfo`. A zombie has all-zero `statm` (VERIFIED-LAPTOP) and gets 0.0.

- Resident sizes count shared pages in every process that maps them, so their **sum is never reported and never called memory used**. The `other` entry therefore carries no rss.
- The overall `mem_pct` (sender definition) stays the authoritative memory number.
- VERIFIED-LAPTOP: `/proc/PID/stat` field 24 equals `statm` field 2 for 31 of 31 processes. Reading `stat` alone would halve the per-process file reads. Decision 2 in section 10 asks whether to use it; the default is `statm`, as you specified.

### D7 "Number of apps": all of these, none of them "the" definition

The professor has not defined "app". Each line records every candidate. Self (the sampler) is excluded from all of them, because self is reported separately.

| Field | Definition |
|---|---|
| `n_total` | non-kernel processes found in the scan, zombies included |
| `n_active` | non-kernel processes with `cpu_pct * n_cores >= t_active`. `t_active` is in **percent of one core**, default 1.0 (OUR CHOICE); the conversion is explicit because `cpu_pct` is a share of the whole machine. Pids in `--exclude-pid` and comms in `--exclude-comm` are not counted (the runner is excluded this way) |
| `n_distinct_names_active` | distinct sanitised names among the active ones |
| `n_state_R` | non-kernel processes in state "R" at read time, self excluded (the sampler is always "R" while it reads) |
| `n_zombie` | non-kernel processes in state "Z" |
| `loadavg` | the first three fields of `/proc/loadavg`, as numbers |

### D8 Per-core busy%

`cores_pct` maps core number to the busy percent from that core's `cpuN` line, with the sender's definition (first 8 columns, busy = total - idle - iowait). It is `null` for a core whose `d_total` is 0 or negative. The overall value is the tick-weighted mean of the cores, not their plain mean. The keys are core numbers, so a core that goes offline does not shift the others.

### D9 Bounded payload

Top `N` = 5 non-kernel processes (self excluded) sorted by the key `(-cpu_pct, -rss_pct, name, pid)`, using the rounded values as written; `pid` as the last key makes the order total and therefore deterministic. Each entry: `pid`, `name`, `cpu_pct`, `rss_pct`, `state`. Everything else is folded into one `other` entry: `{n, cpu_pct}`.

**Maximum line size** (VERIFIED-LAPTOP: the schema in section 4 built with every field at its widest value, 4 cores, hardware readings on):

| `--top-n` | maximum bytes per line, newline included |
|---|---|
| 5 (default) | 1674 |
| 10 | 2099 |
| 20 (the CLI maximum) | 2949 |

Each core beyond four adds about 10 bytes. This is a bound, not a typical size. At 3.0 s that is at most 2.0 MB per hour, about 8 MB for a 4-hour session.

### D10 Optional hardware readings

Behind `--hw` (off by default): `vcgencmd measure_clock arm` and `vcgencmd get_throttled`.

- Taken at a lower rate than the main loop: every `--hw-every` seconds, default 15.0 (OUR CHOICE), on the first cycle at least that long after the last one. They are taken **after** the cycle's main readings are stamped, so a slow subprocess cannot age them. Each call has a 3 s timeout (as in `pi/reference_logger.py:278`); a hung call delays at most the next cycle, which re-anchors without catching up.
- Stored raw: `arm_clock_hz` is the integer printed after "="; `throttled_hex` is the `0x...` token as printed. **No bit is decoded anywhere in code.** Decoding is written later from the official documentation.
- Each reading fails soft: value `null` plus a reason code from a fixed vocabulary (`not_found`, `timeout`, `exit_nonzero`, `unparsable`, `denied`, and `error` for anything unexpected). It never blocks or aborts sampling.
- The subprocess's own CPU appears in `self.children_cpu_pct`.
- Availability on this Pi is UNVERIFIED-ON-PI (see the Session 1 row in section 2).

### D11 Time on every line

`t_utc` (ISO 8601, milliseconds, "Z"), `t_epoch_ms` (`time.time_ns()//10^6`), `t_mono_ns` (`time.monotonic_ns()`) and `schema_version`. The stamps are taken immediately after the `/proc/stat` read, the same convention as `pi/reference_logger.py:28`. The epoch and monotonic names and sources match the frozen runner (`pi/run_apps.py:426-427`), so logger lines and runner events join on either clock. That the two share one clock in practice is UNVERIFIED-ON-PI.

### D12 Self-overhead

Every sample carries `self.cpu_pct` (utime + stime of the sampler from `/proc/self/stat`, D1 units) and `self.children_cpu_pct` (cutime + cstime, which is where a finished `vcgencmd` shows up). `scan_ms` is the duration of the process scan. Nothing about the cost on a Pi 3 B+ is known today (UNVERIFIED-ON-PI); the smoke test measures it.

### D13 Stage A and Stage B

**Stage A (this week): a standalone local logger.** No network, no token, no firewall rule, no receiver, no Ditto.

| Item | Design |
|---|---|
| `pi/proc_sampler.py` | pure functions and one `Sampler` class. All file access through the injected object of D3, time through an injected clock, `clk_tck` and page size through an injected `SysInfo`. No Linux-only import at module top level (`os.sysconf` is called inside one function). Standard library only, Python 3.9 syntax like the other Pi files |
| `pi/proc_logger.py` | CLI: `--interval` (3.0), `--out`, `--duration`, `--top-n` (5, 1 to 20), `--t-active` (1.0), `--hw`, `--proc-root` (`/proc`), `--selftest`. Small additions listed in section 10: `--sys-root` (`/sys`), `--hw-every`, `--exclude-pid`, `--exclude-comm` |
| Output | JSONL, created exclusively (never overwritten), flushed per line, fsync every 10 lines. Records `start`, `sample`, `end`. `start` holds the options, `n_cores`, `clk_tck`, page size, `MemTotal`, own pid, whether `vcgencmd` was found, the Python version and the sha256 of the two source files |
| Stop | Ctrl+C, SIGTERM, SIGHUP: an `end` record with the reason |
| `--selftest` | builds a fake tree in a temp directory, runs one cycle through the real code path, prints OK or the failure. It never opens the real `/proc`. Its purpose is to prove on the Pi's Python that the files import and parse |
| Independence | It does not import `twin/` or `pi_sender`. A test feeds the same fixtures to it and to `twin.pi_protocol` and requires identical overall cpu% and mem%. The Pi needs only the two new files |
| Self-naming | The logger and the new runner try `prctl(PR_SET_NAME)` to call themselves `dtw_logger` and `dtw_runner`. Failure is ignored (the logger still excludes itself by pid) |

The Phase 2 tests are the list in your brief, with fake `/proc` trees under a temp directory. They run on Windows.

**Stage B (not this week unless you say "GO 6").** An optional field added to the sender payload. From section 2: unknown top-level keys are silently ignored by today's receiver and never logged, so the receiver must change first (validate and log the field), then the protocol file, then the sender. The field must sit outside `FEATURES` and outside `build_patch_body`, with a receiver test proving it is never in a Ditto PATCH. The body limit of 8192 bytes leaves room: a compact summary of the line in section 4 is well under 2 KB. No design beyond this is made now.

## 4. The sample line (schema_version 1)

Field order is not significant. Numbers are JSON numbers; absent hardware fields mean "not taken this cycle".

| Field | Type | Meaning |
|---|---|---|
| `schema_version`, `type` | int, string | 1, "sample" |
| `seq` | int | 0, 1, 2, ... |
| `t_utc`, `t_epoch_ms`, `t_mono_ns` | string, int, int | D11 |
| `dt_s`, `scan_ms`, `warmup` | number or null, number, bool | D1, D12 |
| `n_cores`, `clk_tck`, `d_total_ticks` | int, int, int or null | raw inputs of D1 |
| `cpu_pct` | number or null | overall busy %, sender definition |
| `mem_pct`, `mem_total_kib`, `mem_avail_kib` | number or null, int, int | sender definition, with the raw inputs |
| `temp_c` | number or null | `thermal_zone0/temp` / 1000, only if the zone type reads `cpu-thermal` (the sender's rule) |
| `freq_khz_reported` | int or null | `scaling_cur_freq`. The name says "reported" on purpose |
| `loadavg` | 3 numbers or null | D7 |
| `cores_pct` | object | D8 |
| `procs` | object | `n_total`, `n_active`, `n_distinct_names_active`, `n_state_R`, `n_zombie`, `n_kthreads`, `n_ppid2` |
| `kernel_threads_cpu_pct`, `unattributed_cpu_pct` | number or null | D4, D5 |
| `top` | list | D9 |
| `other` | object | `n`, `cpu_pct` |
| `self` | object | `cpu_pct`, `children_cpu_pct` (D12) |
| `skipped` | object | `gone`, `denied`, `unparsable`, `implausible`: processes skipped this cycle and why |
| `hw` | object, optional | `arm_clock_hz`, `arm_clock_err`, `throttled_hex`, `throttled_err` (D10) |
| `errors` | object, optional | feature name to reason code, for any reading that failed |

Reconciliation can be done from one line: `cpu_pct` = sum of `top[].cpu_pct` + `other.cpu_pct` + `kernel_threads_cpu_pct` + `self.cpu_pct` + `self.children_cpu_pct` + `unattributed_cpu_pct`.

A reading that fails is `null` and named in `errors`; it is never 0 and never carried over (the sender's rule, `twin/pi_protocol.py:11-13`).

## 5. Trial design (D14)

Everything in this section marked OUR CHOICE is a choice, not a finding.

### 5.1 One trial

| Step | Length | Notes |
|---|---|---|
| pre-window | 60 s (OUR CHOICE) | nothing launched; the trial's own baseline |
| run window | exactly 300 s (OUR CHOICE) | the program runs. Fixed at 300 s so that the name `temp_rise_300` is true. A control trial has the identical timeline and launches nothing |
| rest | until the temperature has stayed within 1.0 C of the session-start baseline for 60 consecutive 1-second checks (OUR CHOICE), capped at 600 s (OUR CHOICE) | hitting the cap sets the flag `rest_incomplete` |

- **Session-start baseline:** the mean temperature of an opening idle window of 300 s (OUR CHOICE, the length of Monday's `idle_baseline`), using readings from 60 s after its start (Monday's convention). It is used only for the rest rule.
- **Never assume the next trial starts at baseline.** Each trial uses its own pre-window as its baseline, and the start temperature is recorded as a covariate. Monday's rests did not return to idle: `rest_A1` mean 52.616 C against idle 49.180 C (VERIFIED-REPO), so `rest_incomplete` may well occur. Whether 600 s is enough is UNVERIFIED-ON-PI.
- **One trial: best case 60 + 300 + 60 = 420 s; worst case 60 + 300 + 600 = 960 s (16 min).**

### 5.2 Order

Programs `P`, `R` replicates each, plus one control trial after every replicate block, so at least 2 controls when `R >= 2`. Blocks alternate direction so that program order does not line up with elapsed time, for example for four programs and R = 2:

`P1 P2 P3 P4 CTL | P4 P3 P2 P1 CTL`

The schedule is generated deterministically from a small spec by a script, written to a file, its sha256 printed, and **not edited afterwards**.

### 5.3 Metrics (all defined here, before data)

Times are the trial's `run_start` (the runner's event, on the Pi clock) and the logger's `t_epoch_ms`.

- **Primary, `temp_rise_300`** = mean `temp_c` over `[run_start + 240 s, run_start + 300 s]` minus mean `temp_c` over `[run_start - 60 s, run_start]`. It is a **fixed-time** measure, not a steady-state value: on Monday the session maximum (77.902 C) fell 354.152 s into the 360 s full-load phase, so that load was still rising when it was stopped (VERIFIED-REPO, results section 5).
- **Secondary** (over `[run_start + 60 s, run_start + 300 s]`, Monday's offset): mean `cpu_pct`, mean `mem_pct`, mean per-process `cpu_pct` by name, mean `n_active`; max `temp_c` over the whole run window; the slope of `temp_c` against time over `[run_start, run_start + 60 s]` by ordinary least squares (degrees C per minute), reported only when at least 15 readings fall in that window.
- **Covariates, always shown:** start temperature (mean of the pre-window), `rest_incomplete`, position in the session.
- A control trial gets the same numbers computed at the same offsets from its nominal `run_start`.

### 5.4 Claim rule (a rule of thumb we chose, NOT a statistical test)

Report a difference between two programs only if **both** hold:

1. the difference of their mean `temp_rise_300` exceeds 2 times the larger of the two within-program replicate ranges (range = max minus min of `temp_rise_300` over that program's valid replicates); and
2. it exceeds the control drift (the largest absolute `temp_rise_300` among the control trials).

Otherwise write: **"no difference detectable at this sample size"**. With R = 2 a "range" is the gap between two numbers; the rule is crude and is described as such. The sensor step (0.538 C) is printed beside every comparison for context; it is not part of the rule. Trials with a hard flag (guard trip, name mismatch, missing logger data inside a window, program exited early) are excluded from the rule and listed. `rest_incomplete` is a soft flag: the trial stays in and is marked.

Wording of any result: **"followed by a rise of X C relative to the pre-window in these trials on this board."** Never "causes". No general claim about other boards or programs.

### 5.5 Ground-truth check

For each program trial the logger's own process list must show the launched program. The expected name is written in the apps file. For a CPU program ("kind cpu") the most frequent rank-1 name by `cpu_pct` over `[run_start + 10 s, run_start + 300 s]` must equal the expected name. For the memory holder ("kind mem") rank 1 is taken by `rss_pct` instead, because Monday measured it at only +0.893 pp cpu and it will not lead by cpu. A mismatch flags the trial (hard flag). Decision 4 in section 10 asks you to confirm this reading of your rule.

### 5.6 Guards of the new runner (Phase 3)

The frozen runner cannot do these, so a new runner is needed; it reuses nothing by editing.

- Temperature at or above 80 C (maximum, can only be lowered): stop every program, end the session, exit non-zero. Read once a second.
- **Memory at or above 75% by the sender's definition** (`mem_pct`, from `/proc/meminfo`): same action. About 679 MiB used of a derived MemTotal of about 905 MiB (VERIFIED-LAPTOP arithmetic from Monday's start record and the nearest receiver sample; approximate).
- The frozen pre-start check is kept as it is (MemAvailable minus estimate must leave 200 MiB).
- If either reading is unreadable for 10 consecutive seconds the session stops (OUR CHOICE; the frozen runner only warns once and then runs blind). Stricter is allowed; weaker is not.
- Hard cap on a whole schedule: 14400 s (OUR CHOICE; the frozen runner's cap is 7200 s).
- The runner stamps its events with `t_epoch_ms` and `t_mono_ns`, like the frozen one, and logs trial start, run start, run end, rest end, `rest_incomplete`, guard trips and its own pid.

## 6. Unique names for the programs (D15)

VERIFIED-LAPTOP (x86_64 WSL kernel; the kernel code that sets `comm` is generic, but this is UNVERIFIED-ON-PI):

| Way of starting | `comm` seen |
|---|---|
| a symlink named `dtw_hashloop` to the interpreter, started by that name | `dtw_hashloop` |
| an executable script with a `#!` line | the script's file name |
| `sh -c 'exec sleep 3'` | `sleep` (the exec'd file's name) |
| `python3 -c '...'` | the name the interpreter was started under (WSL showed `python3.14` because I started it by its real file name; started as `python3` it is `python3`, which is why Monday's A3, A4 and burn4 were all `python3`) |
| `prctl(PR_SET_NAME)` through `ctypes` | the name set; truncated to 15 characters |
| a child forked after `prctl` | inherits the name |

**Primary:** real programs keep their own binary name (ffmpeg, xz, sysbench, stress-ng). The two interpreter workloads A3 and A4 are started through a symlink with a unique name (`dtw_memhold`, `dtw_hashloop`, both within 15 characters), so their source text stays byte-identical to Monday's and the cross-session comparison is kept. One setup line on the Pi creates each link.

**Fallback:** if the smoke test shows the link does not give the name, put a `prctl` call (through `ctypes`) in the first lines of the script in a new apps file with its own hash. The smoke test checks the name the sampler actually sees for every program before the Thursday run.

## 7. Program table (D16): you choose, availability on the Pi is UNVERIFIED until you run the check

Mem peak = Monday's idle baseline 23.583% plus the footprint. All stated peaks are below 60% (about 543 MiB).

| ID | What | Expected `comm` | Kind | Load on the machine | Expected peak `mem_pct` | Evidence | Tier |
|---|---|---|---|---|---|---|---|
| A1 | ffmpeg, libx264 `veryfast`, 1 thread, generated test pattern to a null output (Monday's argv unchanged) | `ffmpeg` | cpu | +27.4 pp cpu | 28.3% | measured Monday, VERIFIED-REPO | 1 |
| A2 | `xz -6 -T1` on random bytes, started as `sh -c "exec xz ..."` (Monday's argv) | `xz` | cpu | +25.1 pp cpu | 34.0% | measured Monday | 1 |
| A3 | memory holder: allocates 150 MiB, touches every 4096th byte once a second (Monday's source, via the symlink) | `dtw_memhold` | mem | +0.9 pp cpu, +17.1 pp mem | 40.7% | measured Monday | 1 |
| A4 | sha256 loop (Monday's source, via the symlink) | `dtw_hashloop` | cpu | +25.0 pp cpu | 23.3% | measured Monday | 1 |
| S1 | `sysbench cpu`, 1 thread | `sysbench` | cpu | about +25 pp (estimate) | about 25% (estimate) | UNVERIFIED-ON-PI; check `apt-cache policy sysbench` | 2 |
| G1 | `stress-ng`, memory mode, 200 MiB cap, self-ending after 420 s. **A LOAD GENERATOR**, not an application: results say nothing about real programs. No disk stressors, to protect the SD card | `stress-ng` and workers named `stress-ng-...` | mem and cpu | about +25 pp cpu (estimate), +22.1 pp mem | about 45.7% (estimate) | UNVERIFIED-ON-PI; check `apt-cache policy stress-ng` | 2 |

Not in the first tier:

- **Grafana:** never measured; it is a long-running service rather than a program that holds a flat load; it likely needs an aarch64 build and a third-party repository (UNVERIFIED-ON-PI).
- **`openssl speed`:** it ends by itself after a fixed time per block size, which would need workarounds.

Availability of ffmpeg, xz and python3 on the Pi is supported by Monday: all 14 app starts succeeded and no app was skipped (VERIFIED-REPO, results section 2).

### Session length by choice of programs (VERIFIED-LAPTOP arithmetic)

Total = 300 s opening window + trials x (60 + 300 + rest). Rest is 60 s at best and 600 s at worst.

| Programs | Replicates | Controls | Trials | Best case | **Worst case** |
|---|---|---|---|---|---|
| 3 | 2 | 2 | 8 | 61 min | **133 min (2 h 13)** |
| 4 (A1 to A4) | 2 | 2 | 10 | 75 min | **165 min (2 h 45)** |
| 5 | 2 | 2 | 12 | 89 min | **197 min (3 h 17)** |
| 6 | 2 | 2 | 14 | 103 min | **229 min (3 h 49)** |
| 4 | 3 | 3 | 15 | 110 min | **245 min (4 h 05)** |

The recommendation (Decision 1) is the 4-program, R = 2 row: Monday's four programs, comparable with Monday, worst case 2 h 45 min.

## 8. Smoke test pass/fail criteria, fixed now (all thresholds OUR CHOICE)

A 10-minute run on the Pi, as the normal user, with the logger and a few manual workloads. The runbook (Phase 5) turns this into commands. Pass means all of these hold; a fail means the Thursday run does not go ahead and the output comes back first.

1. **Names seen.** While A4 (through its symlink) runs, the top name by `cpu_pct` is `dtw_hashloop` in at least 90% of samples after the first 10 s. While A3 runs, `dtw_memhold` is rank 1 by `rss_pct` in the same share of samples. While ffmpeg runs, the top name is `ffmpeg`.
2. **Kernel threads.** The median of `n_kthreads - (n_ppid2 + 1)` is within 2 of zero, `n_kthreads` is at least 1, and no `top` entry name starts with `kworker`, `ksoftirqd`, `migration` or `rcu`.
3. **Unattributed.** At idle, median absolute `unattributed_cpu_pct` is at most 0.5 pp and the maximum at most 3.0 pp. Under A4, the median absolute difference between `cpu_pct` and the sum of its parts (the reconciliation in section 4) is at most 3.0 pp.
4. **Tick ratio.** The median of `d_total_ticks / (n_cores * clk_tck * dt_s)` lies in 0.95 to 1.05.
5. **Self-overhead.** The median of `self.cpu_pct + self.children_cpu_pct` is at most 1.0 pp of the machine with `--hw` on and the default 3.0 s interval.
6. **Hardware readings.** With `--hw`, every `hw` object has each reading either a value or `null` with a reason code, at the cadence set; no sample line is missing because of it.
7. **Cadence and size.** The median `dt_s` is within 0.05 of 3.0 and the longest line is at most 1700 bytes at `--top-n 5`.
8. **Always present.** `temp_c` and `freq_khz_reported` are non-null in at least 99% of samples.

## 9. Files this plan will add (names provisional until their phase)

`pi/proc_sampler.py`, `pi/proc_logger.py`, `tests/test_proc_sampler.py`; a new runner and its spec, apps and generated schedule files under `pi/`, with tests; `scripts/analyze_pi_proc_trials.py` and its tests; `notes/PI_PROC_TRIALS_RUNBOOK_2026-11-10.md`. Frozen files are not edited: `pi/run_apps.py`, `pi/apps_config_2026-11-09.json`, `pi/apps_schedule_2026-11-08.json` and the evidence files in the brief. The analysis reads `notes/_pi_runs/` read-only, does no curve fitting and does not touch model v0. Its tests use synthetic data labelled SYNTHETIC, and synthetic output is never committed as a result.

## 10. Decisions for you

1. **Program set and replicates.** Recommended: Tier 1 (A1 to A4), R = 2, 2 controls (10 trials, worst case 2 h 45 min). Add S1 or G1 only after you have confirmed they exist on the Pi and accept a longer session.
2. **D6 source of resident size.** Default: `statm` field 2, as you specified. `stat` field 24 is equal on 31 of 31 processes in WSL and halves per-process file reads. Recommended: keep `statm`, and switch only if the smoke test fails criterion 5.
3. **Opening idle window** of 300 s and the rest baseline built from it (OUR CHOICE).
4. **Ground truth for the memory holder** uses rank by `rss_pct` instead of by `cpu_pct` (section 5.5). Please confirm this is what "top process" should mean for it.
5. **Blind guard** stops the session after 10 unreadable seconds (stricter than the frozen runner).
6. **The sender does not run during Thursday's trials.** The Thursday run needs no token, no firewall rule and no receiver, and the sender would add load. Confirm.
7. **Additions to your D-list**, all small: raw `n_cores`, `clk_tck`, `d_total_ticks` so the tick ratio can be recomputed; a `warmup` first line; a `skipped.implausible` counter; sha256 of the two source files in the `start` record; the CLI options `--sys-root`, `--hw-every`, `--exclude-pid`, `--exclude-comm`; self-naming by `prctl`; all counts exclude the sampler itself; `pid` as the last sort key.
8. **This note is not committed.** Phase 1 did not say to commit. If you want it fixed in git before any code, say so and it becomes its own docs commit.

## 11a. Clarifications found while building Phase 2 (2026-11-11)

None of these changes a definition above. They fix details that the text left open, so the code and this note agree. Phase 2 was built on the defaults of section 10 ("GO 2" was the answer; decisions 1, 3 to 6 concern Phase 3 and later).

- **`warmup`** is true exactly when there was no earlier valid baseline: the first line, and the line after a failed `/proc/stat` read. A bad window (`errors.window = "bad_window"`, window under 1 ms or backwards) is not a warmup: rates are null, `dt_s` shows the measured value, and that line becomes the next baseline.
- **`unattributed_cpu_pct`** is null whenever the overall figure or the sampler's own share is unavailable, because it cannot be computed honestly without them.
- **`errors`** appears only when something failed. Keys: `stat`, `cores`, `self`, `meminfo`, `temp`, `freq`, `loadavg`, `scan`, `window`. Reason codes: `read_failed`, `unparsable`, `not_credible`, `type_mismatch`, `bad_window`, `no_cores`. When `/proc/stat` cannot be read, `n_cores` is null for that line.
- **`other`** in a line without rates counts every ordinary process in `n` and has `cpu_pct` null. Processes skipped as `implausible` stay in `n_total` but are left out of the list, the folded entry and every sum.
- **Process counts and `n_ppid2`** are over the processes that could be read; unreadable ones are in `skipped`.
- **`--duration`** runs the cycles whose scheduled start lies inside the duration (10 s at 3.0 s gives 4 samples). The cycle in progress is never cut short.
- **Hardware reason code `error`** was added to the vocabulary of D10.

### Found while building Phase 3 (2026-11-11)

- **The last row of the session-length table in section 7 (4 programs, 3 replicates, 3 controls, 15 trials, worst case 4 h 05) is over the 4-hour hard cap of section 5.6.** The generator refuses it (a test caught this). The largest allowed designs are 5 programs with 2 replicates (3 h 17) and 6 programs with 2 replicates (3 h 49); 3 programs with 3 replicates (12 trials, 3 h 17) is also allowed. Raising the cap is a decision for you, not a default.
- **Opening baseline:** the readings used are those from `min(60 s, opening / 2)` after the window's start (60 s for the real 300 s window, Monday's convention), and at least half of the one-per-second readings expected in that part must be usable, otherwise the session ends with reason `no_baseline`.
- **The rest band is two-sided:** a reading more than the band below the baseline does not count as settled either.
- **A program that cannot be started** (low memory or a failed start) does not end the session. The trial runs its timeline with nothing launched and is flagged `app_not_started` in `trial_end`, so the analysis excludes it from the claim rule.
- **Blind sensors:** the warning is logged once per sensor per session (as in `pi/run_apps.py`); ten consecutive unreadable checks of either sensor end the session with `guard_stop` and reason `guard_blind`.
- **The smoke-test criteria of section 8 are implemented in `scripts/check_proc_smoke.py`** (an addition to the file list of the brief), with the same thresholds; it finds each workload by its name in the process list, so nothing has to be timed by hand. Eight criteria give eleven PASS or FAIL lines (three name checks, two attribution checks). Two notes on it: (a) the second half of criterion 3 (under load, the parts add up to the overall figure) is satisfied almost by construction, because the unattributed share is defined as the remainder, so the checker also prints the median absolute unattributed share under load, which is the informative number; (b) a hardware reading that is null WITH a reason passes (it means "unavailable here"), a null without one fails, and a run started without `--hw` fails.
- **Where the files are:** the spec, the generated schedule and the apps file are `pi/proc_trials_spec_2026-11-10.json`, `pi/proc_trials_schedule_2026-11-10.json` and `pi/proc_trials_apps_2026-11-10.json`. The schedule is generated by `python3 pi/run_trials.py --spec ... --make-schedule ...` (which prints its sha256) and must not be edited afterwards; a test regenerates it from the spec and compares the bytes.

## 11. What this design does not claim

- Nothing here has run on the Pi. Every statement about the Pi's behaviour is UNVERIFIED-ON-PI until smoke-test output comes back.
- No causal claim, no claim about other boards or programs, no change to frozen model v0, no curve fitting.
- "Number of apps" and "processor" are not defined by this note; every candidate is recorded.
- The WSL checks show how Linux behaves on the laptop (x86_64). They do not prove anything about the Pi's kernel, page size or `CLK_TCK`.
