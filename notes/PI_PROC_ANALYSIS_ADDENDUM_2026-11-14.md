# Addendum 2026-11-14: per-core and process-count numbers in the offline analysis

Laptop only. Nothing in this addendum was run on the Pi, and no real data was analysed to make it (UNVERIFIED-ON-PI for anything about real runs). The one look at a real-data file was reading the first lines of an existing report to see its label; see "Pre-registration". The file date is the one named in the brief; the session clock said 2026-11-15 when it was written.

Labels: VERIFIED-REPO (file:line), VERIFIED-LAPTOP (a test or a check run on synthetic data on this machine), STATED-IN-BRIEF (told to us, not in a repo file).

## Why

STATED-IN-BRIEF: the professor answered that the main view should be per CPU core, and that "number of applications" should be the total process count, `procs.n_total`.

## What was checked first

- VERIFIED-REPO: before this change `scripts/analyze_pi_proc_trials.py` reported neither. `git show HEAD:scripts/analyze_pi_proc_trials.py` contains no `cores_pct` and no `n_total` (0 matches). Section 5.3 of `notes/PI_PROC_SAMPLER_DESIGN_2026-11-10.md` (lines 231 to 232) lists the secondary metrics: mean `cpu_pct`, `mem_pct`, per-process `cpu_pct` by name, `n_active`, maximum temperature, the first-minute slope. No per-core mean, no `n_total`.
- VERIFIED-REPO: both are already in every logged sample. `cores_pct` is built at `pi/proc_sampler.py:574-580` and written at `:697`; `n_total` at `:660`. Definitions: design note D8 (lines 118 to 120) and D7 (line 111); sample-line table, lines 188 to 189.
- VERIFIED-REPO: `n_total` counts readable non-kernel processes; the sampler itself (`pi/proc_sampler.py:442-443`) and kernel threads (`:459-461`) are not in it, and a process that cannot be read is left out and counted under `skipped`.

## What was added

All in `scripts/analyze_pi_proc_trials.py`; every number is SECONDARY and DESCRIPTIVE.

| New key (per trial, JSON) | Meaning | Lines |
|---|---|---|
| `per_core_busy_pct` | `{core: mean busy %}`, one entry for every core named in the `cores_pct` of any sample of the logger file | 152-163, 292 |
| `mean_n_total`, `min_n_total`, `max_n_total` | over the window of the other secondary metrics | 293, 296-298 |
| `pre_mean_n_total` | mean over the trial's own pre-window | 294-295, 299 |
| `delta_n_total` | `mean_n_total` minus `pre_mean_n_total` | 300-301 |

In the markdown report a new section "Per-core busy % and process count (secondary, descriptive)" sits between the Trials table and the Programs section (lines 490 to 515, called at 552). The docstring at the top of the script describes the metrics (lines 24 to 27).

Definitions:

- Window: `[run_start + 60 s, run_start + run_s]`, closed at both ends, warmup samples left out. This is the existing `sec` window of the other secondary means.
- Pre-window of `n_total`: `[run_start - 60 s, run_start)`, half-open, warmup left out; the same boundaries as the pre-window of `temp_rise_300`.
- A null, absent, non-numeric or boolean reading is skipped. It is never counted as 0. A real 0.0 is a reading.
- A core that is named in the log but has no number in a trial's window is `null` for that trial (key kept, so every trial lists the same cores). It is not 0 and not dropped.
- `delta_n_total` is `null` unless both windows hold at least one count. A change of exactly zero is `0.0`.
- Control trials go through the same code and get the same numbers.

## Choices the brief left open (OUR CHOICE, easy to change)

1. "Run window" for `n_total` was read as the window just named in the brief, `[run_start + 60 s, run_start + run_s]`, not the whole 300 s from `run_start`. Reason: the brief fixes "the same window as the other secondary metrics". One line to change if the professor meant the whole run.
2. No coverage rule (such as the 75 % rule of `temp_rise_300`) is applied. A window with a single line gives a mean from that one line. The number of lines behind each mean is not reported.
3. The core list comes from the whole logger file, not from one trial.
4. `min_n_total` and `max_n_total` are floats in the JSON (for example `90.0`) because the existing helper converts every reading to float; the markdown prints them as whole numbers.

## What did not change

- The primary metric `temp_rise_300`, the claim rule, every hard and soft flag, every window and constant, every existing key, and the existing text of the markdown report are untouched. No new number feeds a flag, a validity decision or a comparison.
- VERIFIED-LAPTOP: the 70 existing tests in `tests/test_analyze_pi_proc_trials.py` pass with that file unedited.
- VERIFIED-LAPTOP: the committed script (HEAD) and the new script were run on five synthetic scenarios, each with and without the new fields planted in the samples. With the new keys and the new section removed, the JSON and the markdown were identical in all ten comparisons.
- The new tests are in `tests/test_analyze_pi_proc_trials_cores.py` (43 tests, synthetic data only, labelled as such). They include a test that wild new-field values move no old output.

## Pre-registration

- The design note's pre-registered content (sections 5.3 to 5.5: the primary metric, the secondary list, the claim rule) is unchanged and was not edited. Nothing was pre-registered differently.
- These new numbers were NOT pre-registered. They were added after the design note, in response to the professor's answer, and they carry no threshold, no hypothesis and no rule.
- An analysis of a real session made with the previous version of the script already exists, untracked: `notes/PI_PROC_TRIALS_REPORT_2026-11-15.md` and `.json` (labelled EXPLORATORY. NOT VALIDATED.). It does not contain these numbers. Only its first lines were looked at to read its label; it was not re-run and was not used here. Any per-core or `n_total` figure later computed from real data is therefore a post-hoc look and should be described that way.

## Not claimed

Nothing here says what a per-core mean or a change in `n_total` means for the temperature. `n_total` counts processes the sampler found; it is one of several candidate meanings of "number of applications" (design note D7), the one the professor chose. No behaviour on the Pi has been observed with these numbers (UNVERIFIED-ON-PI).
