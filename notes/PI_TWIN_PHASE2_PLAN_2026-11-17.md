# Pi twin, Phase 2 plan (2026-11-17): real applications and application specs while they run

**EXPLORATORY. NOT VALIDATED.** This is a plan. It contains no code, it was written without touching the Pi, and nothing in it has been run. No power is measured on a Pi 3 B+; wherever the professor's wording says power or consumption, this plan means CPU %, memory % and temperature.

Facts are marked with their source (file and line, or the command that gave them). Anything not checked is marked **not verified**. Observed rises are worded as "followed by a rise of X C relative to the pre-window in these trials on this board".

## 0. Where Phase 1 left things

* The offline benchmark ran once on 2026-11-17 (`notes/PI_TWIN_QUERY_BENCHMARK_RESULTS_2026-11-17.{md,json}`, commit `c1becf7`). **The outcome is NOT SATISFACTORY** for both v0 and the v1 candidate C1, by the criteria the design note fixed before the run.
* The professor's condition for Phase 2 was "if the benchmark is satisfactory". It is not. So this plan is prepared in advance; whether to start is decision D1 in section 3.
* Facts from the run that shape Phase 2 (all from the results files):
  * On TEST (10 completed trials: A1 to A4 twice, plus two controls) the per-app baseline, which only remembers Monday's measured rise of each application, had MAE 1.08 C on the predicted maximum; v0 had 2.85 C and C1 had 2.19 C. The baseline cannot answer a sum of applications or a new one.
  * Near idle both models predict warming toward their 0 % CPU levels (52.84 and 52.16 C) while the board idled near 48.3 C on Saturday (TEST near-idle bias +4.08 C for v0, +2.81 C for C1).
  * The ask tool's own state rule double-counts load at the back-to-back Monday transitions (descriptive table S1 in the report). An application list from the Pi would be one way to define "the load that is already there" correctly (section 2.6).
  * The memory holder (A3) used about 2.2 memory points more in trial T07 than its Monday profile says (one point; cause not investigated).
  * The idle level moved between sessions (48.44 C in run 1, 49.18 C on Monday, about 47.2 to 48.3 C at the start of the Saturday trials).

## 1. Part (a): real applications, measured with the existing logger

I read "a monitor" in the professor's wording as the process monitor, that is the existing logger `pi/proc_logger.py`. If she means a physical display attached to the Pi, that is an extra requirement (section 1.5 and D5).

### 1.1 What exists

| Item | What it gives | Source |
|---|---|---|
| `pi/proc_logger.py` with `pi/proc_sampler.py` | local JSONL on the Pi every 3.0 s: overall `cpu_pct`, `mem_pct`, `temp_c`, per-core busy %, the top 5 (at most 20) processes with `pid`, sanitised `name` (15 characters), `cpu_pct`, `rss_pct`, and one `other` entry (`n`, `cpu_pct`, no names, no rss); with `--hw`: `arm_clock_hz` and `throttled_hex` every 15 s | `notes/PI_PROC_SAMPLER_DESIGN_2026-11-10.md` D5 to D10, lines 70-71, 124, 136-142 |
| `pi/run_trials.py` | runs one program at a time in a fixed order, with a 60 s pre-window, a 300 s run window, a rest until the temperature is back within a band, controls, and safety guards at 80 C and 75 % memory used (both can only be lowered) | `pi/run_trials.py:15-29` |
| `scripts/analyze_pi_proc_trials.py` | per trial: mean temperature rise, mean overall cpu % and memory % over `[run_start + 60 s, run_start + run_s]`, per-name cpu % (a lower bound), hard and soft flags, the claim rule of thumb | `scripts/analyze_pi_proc_trials.py:16-37` |
| The profile definition | `cpu_pp` and `mem_pp` are the mean over `[phase start + 60 s, stop]` minus the mean of the idle baseline over the same kind of window; the file also holds the standard deviation and n | `scripts/score_pi_apps_session.py:61, 524-581` |

The logger, the runner, the analyzer and every file in the frozen list stay as they are. Everything below that needs new behaviour is a new file.

### 1.2 Measuring the profile of a real application by name

1. **Fix what "the application" is.** A profile belongs to one command line and one workload, as it did for A1 (one ffmpeg command line) and as the benchmark's section 9 says. For a browser or an office program this means a fixed start command, a fixed page or document, and a fixed script of actions (or none, if the application is only left open). Without that, a name has no stable meaning. Who writes this is decision D4.
2. **Pre-register before measuring**, as the Saturday trials were: a new apps file with `expected_comm` for each program and a new spec and schedule file, each with its SHA-256, committed before the Pi session. The old files are never edited.
3. **Smoke run first** (the ten-minute smoke test of `notes/PI_PROC_TRIALS_RUNBOOK_2026-11-10.md`, with the new program started by hand once). Its purpose is to read the real process names the application shows in the top lists. These names are **not verified** for any browser or office program on this Pi; they are written into the apps file only after the smoke run, never guessed.
4. **Measured trials**, with the existing runner and logger: for each new application two replicates in two blocks and two controls, as in `pi/proc_trials_schedule_2026-11-10.json`. The Saturday schedule had 10 trials with a planned best case of 4500 s and worst case of 9900 s (`pi/proc_trials_schedule_2026-11-10.json`), that is 450 s and 990 s per trial. By that arithmetic N new applications (2N program trials plus 2 controls) take about `(2N + 2) * 450` s at best and `(2N + 2) * 990` s at worst: three applications are 8 trials, 60 min to 2 h 12 min.
5. **Compute the profile** over the window `[run_start + 60 s, run_start + run_s]` minus the trial's own pre-window `[run_start - 60 s, run_start)`, for overall `cpu_pct` and `mem_pct`, as the standard deviation of the readings and n, per replicate. The analyzer prints the first of these means but not the pre-window cpu and memory, so a small new laptop-side tool is needed (not written here). Its output is a NEW profiles file with its own name and hash; `notes/PI_APPS_PROFILES_2026-11-09.json` is never edited.
6. **Make the name usable.** Aliases live in `ALIASES` of `scripts/query_pi_twin.py` (`scripts/query_pi_twin.py:86-93`). That file and the coverage file are pinned by the benchmark runner (`scripts/run_pi_twin_benchmark.py`, `PINS`), so a new alias is a new tool version (a new file), not an edit, or the registered run could no longer be reproduced.
7. **Rerun nothing from Phase 1.** A real application added later does not change the registered result; it adds rows to a new, separately pre-registered evaluation.

### 1.3 Applications made of many processes (a browser)

* The logger lists processes one by one (a `pid` and a `name` each, 15 characters at most, outside `[A-Za-z0-9._+:-]` replaced by `_`), keeps the top 5 by default and at most 20, and folds the rest into `other` with a count and a cpu share but no names and no resident size (`notes/PI_PROC_SAMPLER_DESIGN_2026-11-10.md:70-71, 124`). A browser with more than 20 processes is therefore only partly visible.
* **Grouping by name.** Add the `cpu_pct` of all listed entries that share a name within one sample; this is what the analyzer does for the per-name means, and it is a lower bound because a name missing from a sample's list counts as 0 (`scripts/analyze_pi_proc_trials.py:22-23, 308-309`). The names that belong to one application are listed in a group file written after the smoke run and hashed before the measured trials: `{"browser": ["<name>", "<name>", ...]}` with real names only.
* **Memory is not summed from processes.** Resident sizes count shared pages in every process that maps them, so their sum is never reported as memory used; the overall `mem_pct` stays the authoritative number (`notes/PI_PROC_SAMPLER_DESIGN_2026-11-10.md:101-102`).
* **So the profile is system-level**, as the existing profiles are. The name groups only serve two purposes: showing that the application really ran (the analyzer's name check) and exposing unrelated background activity. They do not define `cpu_pp` or `mem_pp`.

### 1.4 Things that are **not verified**

* Whether this Pi has a desktop. On 2026-10-11 it "boots to a text console (no desktop)" (`notes/PI_BRINGUP_RUNBOOK_2026-10-11.md:28`); no later note says it changed.
* Whether any browser or office program is installed. The apps session runbook asks for `which ... chromium chromium-browser firefox ...` (`notes/PI_APPS_SESSION_RUNBOOK_2026-11-08.md:50`), but no committed note records the answer. The programs known to be installed are ffmpeg 7.1.5 and xz 5.8.1 (`notes/PI_APPS_CHOSEN_2026-11-09.md`, the Pi facts line: Debian 13, aarch64, Python 3.13.5, 905 MiB RAM).
* Whether `pi/run_trials.py` can start a graphical program (it spawns an argv program in its own process group; it has no display or session environment of its own). Not tested.
* The process names of any browser or office program on this Pi.
* The cost of the logger on a desktop-loaded board (the self-overhead was measured on the Saturday trials only through `self.cpu_pct`; I did not analyse it for this plan).

### 1.5 Risks specific to real applications on this board

* **Memory.** The Pi has 905 MiB. The runner's memory guard stops a session at 75 % memory used by default and can only be lowered; its pre-start check wants 200 MiB free after the estimate (`pi/run_trials.py:21-29`, `notes/PI_APPS_CHOSEN_2026-11-09.md`). A desktop plus a browser may reach that. A guard stop ends the whole session.
* **A different baseline.** A desktop session or a display attached changes the idle CPU, the idle memory and probably the idle temperature. Every profile must be measured against that same baseline, and the models were fitted on a console-only board.
* **Frequency and the soft limit are not constant.** In the Saturday logger the arm clock took values from 600 to 1400 MHz (480 `--hw` readings), and `throttled_hex` read `0x0` for the first 173 readings and `0x80000` for all 307 later ones, the first of them at 59.61 C, 2937 s into the session (the largest temperature of that run was 60.148 C). Bit 19 means "soft temperature limit has occurred" in the documentation read for `notes/PI_TEMP_PREDICTION_RESEARCH_2026-11-14.md`; whether it is counted since boot is unresolved there, and the 60 C or 70 C soft limit question stays open. The 12 `--hw` readings at 59 C and above still show 1.4 GHz. Neither model has a frequency term.
* **The load is not constant.** A browser or an office program changes its load while it runs. A profile is a mean from 60 s on; the benchmark's constant-load assumption (design note section 9) applies and is not tested by anything in this plan.
* **A display.** If the professor wants a display attached (D5), the same board is then in a different configuration from every dataset so far; a profile measured with the display attached is not comparable with the Monday profiles.

## 2. Part (b): sending application specs to the twin while an application runs

### 2.1 What a "spec" is (to be decided, D3)

Two different things can be meant: (i) **the declared spec**, the stored profile (`cpu_pp`, `mem_pp`) of an application the operator says is running, or (ii) **a live measurement** of what runs now (Stage B of the logger design: processes by name with their cpu and memory). Recommended fields for (i), kept small:

| Field | Type and rule | Why |
|---|---|---|
| `apps` | list of at most 8 entries; an absent key means "not reported", an empty list means "nothing declared running" | "omitted is not fresh" is the rule of the whole protocol (`twin/pi_protocol.py:11-13`) |
| `apps[].name` | string, 1 to 32 characters of `[A-Za-z0-9 _.+-]`, a profile label or alias | the number comes from the hash-pinned profile file on the laptop, not from the Pi |
| `apps[].since_ms` | non-negative integer, Pi epoch ms | lets the twin see how long an application has been running (profiles start 60 s after the start) |
| `apps[].hypothetical` | optional boolean, with `cpu_pp` and `mem_pp` as numbers only when true | an application with no stored profile can still be declared; it is then flagged, never guessed |

Names only on the wire is a recommendation, not a fact about what the professor wants. It keeps the message small and stops a typing error on the Pi from creating a fake specification.

### 2.2 What the wire does today (verified in the repository)

* `PROTOCOL_VERSION = 1` (`twin/pi_protocol.py:24`); `_check_version` rejects any other value, so a version 2 sender gets HTTP 400 from today's receiver (`twin/pi_protocol.py:255-261`; `notes/PI_TELEMETRY_SPEC_2026-10-11.md:283`).
* `MAX_BODY_BYTES = 8192`; a larger `Content-Length` gets HTTP 413 before the body is read, which drops the whole message including its measurements (`twin/pi_protocol.py:27`, `twin/pi_receiver.py:448-449`).
* **Unknown top-level keys are ignored silently and never logged** (`twin/pi_protocol.py:299-343`; stated in `notes/PI_PROC_SAMPLER_DESIGN_2026-11-10.md:34`). So an `apps` key sent to today's receiver would vanish without any error.
* Names inside `measurements` that are not in `FEATURES` go to `rejected_features` and are reported in the reply and the run log (`twin/pi_protocol.py:31-36, 326-333`).
* The Ditto update sends exactly the measurements that passed the checks, each as `{"properties": {"value": v}}`, plus the `link` feature (`session_id`, `last_seq`, `last_received_epoch_ms`), as a merge-patch (`twin/pi_receiver.py:85-108`). The Thing `pi_0` was created with those five features declared (`scripts/setup_pi_type.py:50`).
* The sender builds the message at `pi/pi_sender.py:478-487` (`v`, `session_id`, `seq`, `ntp_synchronized`, `measurements`, `probes`, `sent_at_ms`). A synthetic message of that shape is 419 bytes without probes and 1042 bytes with the 8 probes allowed (computed on 2026-11-17 from made-up values of the right shape, not measured on the Pi); an `apps` entry of the shape above adds about 82 bytes, so 8 entries add about 650 bytes (1699 bytes in total) and 16 entries about 1300 bytes (2347 bytes).
* `scripts/ask_pi_twin.py` reads only `type`, `received_at_ms`, `measurements`, `seq` and `ntp_synchronized` of a log record (`scripts/ask_pi_twin.py:216-234`), so an extra field in the run log does not disturb it.

### 2.3 The exact change for option O2 (new field, run log only)

| Item | Today | Change |
|---|---|---|
| `PROTOCOL_VERSION` (`twin/pi_protocol.py:24`) | 1 | the sender that sends `apps` uses version 2. The receiver accepts versions 1 and 2 (a set, not one number) so the sender already on the Pi keeps working |
| Reply version | the receiver replies with `v` equal to its own constant (`twin/pi_receiver.py:171, 239`), and the sender's `validate_probe_reply` requires the reply version to equal its own (`twin/pi_protocol.py:272-279`) | the receiver must echo the version of the request, or a version 2 sender rejects every probe reply |
| `MAX_BODY_BYTES` (`:27`) | 8192 | unchanged. A new constant `MAX_APPS = 8` bounds the list; the sender never sends more |
| Unknown keys | ignored silently | `apps` becomes a known key, checked and logged. Other unknown keys stay ignored (the rule is not widened) |
| Rejected features | unknown names in `measurements` are listed in `rejected_features` | `apps` is a separate top-level key, **not** a measurement and **not** an entry of `FEATURES`. An `apps` value that fails validation is reported by adding the word `apps` to `rejected_features` and the measurements of the same message are still accepted (a bad list must not cost a good temperature) |
| `Telemetry` tuple (`:77-84`) | no apps field | one new field, checked in `validate_telemetry` (`:299-343`) |
| Run log record (`twin/pi_receiver.py:222-236`) | measurements only | one new field `apps` (the checked list, or `null`) |
| Ditto update (`twin/pi_receiver.py:99-108`) | the four features and `link` | **none** under O2. A test must prove that no PATCH body ever contains `apps`, as the logger design asked for Stage B (`notes/PI_PROC_SAMPLER_DESIGN_2026-11-10.md:170`) |
| Sender (`pi/pi_sender.py:478-487`) | no apps | reads the declared list from a small local file each cycle and adds `apps` only when the file is valid and recent; how the file is written on the Pi (a wrapper that starts an application, or an operator command) is a new Pi-side file, not written here |
| Spec note | version 1 | a new section for version 2 in `notes/PI_TELEMETRY_SPEC_2026-10-11.md` (the note is edited, as the spec has been before) |

Tests that would have to be written first (TDD) cover: version 1 and version 2 messages both accepted; a version 3 refused; the reply echoing the version; `apps` of every bad shape (not a list, too many entries, a bad name, a negative `since_ms`, a `hypothetical` without numbers) rejected without losing the measurements; an oversize body still 413; no PATCH containing `apps`; the ask tool unchanged on a log with the new field.

### 2.4 Which files would change, and which frozen ones

* **None of the 20 frozen files would change** under O1, O2 or O3: the files that change are `twin/pi_protocol.py`, `twin/pi_receiver.py`, `pi/pi_sender.py`, their five test files (`tests/test_pi_protocol.py`, `test_pi_receiver_core.py`, `test_pi_receiver_http.py`, `test_pi_sender.py`, `test_pi_ditto_patch.py`) and the spec note. `scripts/setup_pi_type.py` changes only under O3, and it must never be run with `--apply` (standing rule).
* **Files pinned elsewhere that must not be edited**: `scripts/query_pi_twin.py` and `notes/PI_QUERY_COVERAGE_2026-11-17.json` are pinned by `scripts/run_pi_twin_benchmark.py`; `scripts/ask_pi_twin.py`, the profiles, the v0 file and the v1 candidate are pinned by both. Anything new that reads the apps list belongs in new files with new names.
* **The sender copy on the Pi** would have to be replaced, with its hash checked before and after; that is Pi access and is outside this plan.

### 2.5 Options, risks and recommendation

| Option | What | Risks | Needs |
|---|---|---|---|
| **O1** | no protocol change; a laptop-side command records "application X declared running from time T" in a laptop JSONL; the query tool reads it | it depends on an operator typing the truth; it is not "sent by the Pi while the application runs" | a new laptop tool and tests; no Pi, no Ditto |
| **O2** | version 2 with `apps` in the telemetry body, checked and written to the run log only | a protocol change on a deployed receiver and sender; a version mismatch costs telemetry; the Pi copy must be replaced | section 2.3; Pi access for the sender copy |
| **O3** | O2 plus a Ditto feature (`apps` or a flat set of properties) | policy, validation and the MQTT, Telegraf and Influx pipeline may refuse a list or a string; **not verified** (`notes/PI_PREDICTION_TO_TWIN_DESIGN_2026-11-08.md:19-25`); how this Ditto's merge-patch treats a list is not verified (the merge-patch standard named by the content type replaces a list as a whole); a stale list looks fresh in Ditto because Ditto keeps the last value (`notes/PI_TELEMETRY_SPEC_2026-10-11.md:191`) | the human-run checks of that design note, section 5 |
| **O4** | the logger's Stage B: live top processes in the telemetry (about 1.7 KB more) | more load on the Pi, which perturbs what is being predicted; it measures instead of declaring, which may not be what "spec" means; the Pi-side cost is **not verified** | the professor's answer to D3 |

**Recommendation.** Start with O1 inside Phase 2, because it risks nothing that is deployed and gives the query tool a way to know what is already running. Design O2 (run log only) as the first protocol step if the professor wants the Pi itself to send the list. Do not do O3 until someone has run the Ditto checks by hand. Do not do O4 until D3 is answered.

### 2.6 How the list would be used (open, needs its own pre-registered rule)

The Phase 1 results show why a list matters: at the back-to-back transitions the unchanged ask rule counted the previous phase's applications twice (MON7: `cpu_now` 40.07 %, MON8: `cpu_now` 53.93 % and `mem_now` 54.74 %). With a list the twin could say "these are already running", but how to turn that into the background load is not decided: subtract the stored profiles of the running applications from the current state, or keep an idle reference as the benchmark did. Each has a failure mode (a profile that is wrong, an application that is not on the list). The rule must be written, with its numbers, before any real data is used.

## 3. Part (c): decisions the professor must make

| # | Decision | Why it matters | My recommendation |
|---|---|---|---|
| D1 | Start Phase 2 although the benchmark is NOT SATISFACTORY? | her own condition is not met | do not start measuring real applications until D2 is answered; the benchmark says what fails, not that the idea fails |
| D2 | What should "answer by name" be built from: the CPU and memory model (it generalises, and failed the criteria), a library of measured responses per application (best on TEST, but only for measured applications and one command line each), or both | the benchmark's strict criteria, the baseline's result and the product she wants point in different directions | decide the product first; then write the criteria for it before measuring, as Phase 1 did |
| D3 | What is an "application spec": a declared profile, a live measurement, or both | fixes the fields of section 2.1 and the choice between O1 to O4 | declared profile first (names only on the wire) |
| D4 | Which real applications, with which command line and workload, and who defines the workload | a name has no meaning without one workload (section 1.2) | at most three, each with a script written and hashed before the session |
| D5 | "A monitor": the logger, or a display attached to the Pi | a display or desktop changes the board's baseline and may exceed the memory guard | the logger (already built); a display only if the applications need one, and then the baseline is re-measured |
| D6 | Which temperature limits matter | the benchmark could only discriminate between 52 and 70 C; 75 and 80 C had no decision cells on TEST; the documentation's soft limit is 60 or 70 C | name the limits she cares about; do not use 75 C as the headline |
| D7 | Accept a change of the deployed receiver and sender (O2), or stay laptop-only (O1) | O2 touches code that runs now | O1 first |
| D8 | Another board or only this one | every result is one board in one room; the idle level moved between sessions | say so in any claim; a second board only if the claim is to be general |
| D9 | The amount of Pi time | section 1.2 step 4: about 1 to 2 h per three applications, plus the smoke run | agree it before booking the board |
| D10 | Whether the model may be revised before Phase 2 (a new pre-registered candidate, labelled as fitted after seeing the benchmark) | C1 missed on fast rises and warmed too much near idle; v0 missed at high load | only through a new pre-registration, never by editing a frozen file |

## 4. Suggested order of work, each step ending at a stop for the user

1. Decide D1 to D5 (a meeting, not code).
2. If an application list is wanted: write the pre-registered design for the O1 laptop tool and its use (section 2.6), then build it test-first.
3. For each real application: workload file and group file, hashed; smoke run; measured trials; the new profile tool; a new profiles file.
4. A new, separately pre-registered evaluation on the new applications, in the style of the Phase 1 design note. It never replaces the registered Phase 1 result.
5. Only after that, and only if D7 says yes, the O2 design, test-first, and the Pi copy replacement under the Pi-access rules.

## 5. What this plan does not do

It does not touch the Pi, Ditto, the receiver, the cluster or any frozen file; it contains no code; and it does not say that any real application is measurable on this Pi. Sizes in section 2.2 are computed on made-up messages, not measured. Section 1.4 lists what is not verified.
