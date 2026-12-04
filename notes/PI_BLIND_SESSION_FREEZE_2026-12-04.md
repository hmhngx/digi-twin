# Blind Pi session: freeze note (2026-12-04)

**FROZEN before any data of the session exists.** Gate G2 of `notes/PI_PHASE1_COMPLETION_PLAN_2026-12-01.md`: the scorer, the schedule, the criteria and the runbook are written, tested and hashed before the sitting of Sunday 2026-12-06. The rules are those of `notes/PI_PHASE1_PREREG_2026-12-04.md` (section 4), signed off by the user and committed alone as `01b3f2f`. This note adds no rule. Nothing here was run on real data: the scorer has seen only made-up logs. No electrical-draw measurement exists on a Pi 3 B+.

## 1. What is frozen (SHA-256 of the file with CRLF replaced by LF)

| File | SHA-256 (LF) | Role |
|---|---|---|
| `notes/PI_PHASE1_PREREG_2026-12-04.md` | `3e2171d383df463ccbd9c77f7e0b270685678c615f4a844d5f28833a875a4e34` | the registered rules (pinned inside the scorer) |
| `scripts/pi_interval_stats.py` | `810a2767c1a74533c53f9fd25d2404b23a7901861b54bb9470e3318897b7dc17` | pure functions of the interval table (pinned inside the scorer) |
| `scripts/score_pi_blind_session.py` | `4f1889f41b2a7cfa77ac3c6ce422888ec9a367ff6a25d65de25e1debb83ec1c0` | the scorer; runs once on the session |
| `tests/blind_fakes.py` | `f5dfcf7712f65e6f52d422d3a7d1bd24c0c594496d4476a2ca081051174ed2a3` | made-up logs for the tests |
| `tests/test_pi_interval_stats.py` | `6592cec9bdb291c7c4308f12599d6740209908e37a6dfd127248d33c312819ab` | tests of the module |
| `tests/test_score_pi_blind_session.py` | `aec4f5740df4ce9b8e77ba3ff0c16d23d214facf5a15137e54da909081d5f1fe` | tests of the scorer |
| `tests/test_blind_session_runbook.py` | `674996b9945e0cd2ae3a16e2cb0c5accced40e77accabe8ade9b99778a2fdac7` | tests that the runbook agrees with the files |
| `pi/stimulus_schedule.blind_2026-12-06.json` | `303f6bf3a505faa6cff6b0da4dd1b991f55342e4133f8e867a8b1a512c03a40e` | the registered schedule, 19 phases, 3835 s |
| `notes/PI_BLIND_SESSION_RUNBOOK_2026-12-06.md` | `56513470fcae5c0eeb65ba2e389b0db1648232b525e9442890424c36e87b3fea` | the user's runbook for the sitting |
| `scripts/eval_pi_next_value.py` | `bb985ff5af3515096f3cfef673fb53884085fe1eb64809e425b1bca5e82cc715` | the frozen evaluation tool the module imports read-only (pinned) |
| `notes/PI_MODEL_V0_FROZEN_2026-11-08.json` | `d0e9890dd93e8a3d2a839e17349589bbef30bcc663d4d2534639e54578f200ce` | model v0 (pinned) |
| `notes/PI_MODEL_V1_CANDIDATE_2026-11-14.json` | `fbda9d6900f70b35b11ab4720ae02eaf6f55b13ce82ada4f9dda27a161cfd7bd` | model v1, candidate C1 (pinned) |

The runbook's own table holds the hashes of the eight files copied to the Pi (the bytes on disk). A file whose hash differs from this table after today is a changed file; the scorer refuses a changed model file, a changed pre-registration or a changed module (exit 3).

## 2. What was checked

* **Tests**: the whole `tests/` directory passes with these files in place: 2632 passed, 20 skipped, 451 subtests passed on 2026-12-04 (2527 passed before the 105 new tests). The new files hold 32 tests of the module, 60 of the scorer and 13 of the runbook, all on made-up data; no line of the recorded logs was read.
* **Reader equality**: the module's origin lists reproduce the frozen evaluation tool's one-step and horizon numbers exactly (count, MAE, RMSE, bias, share within one step, every registered stratum, every variant) on a made-up session with gaps and missing CPU values; the unchanged-share column equals that tool's persistence table.
* **Mutation check**: 51 hand-made mutants (changed thresholds, comparison signs, windows, pins, rule gates and the interval arithmetic) were applied one at a time to a scratch copy outside the repository. 47 were caught by the first run of the tests; 4 survived (the evidence gate of the load and lean labels, the half-step line of QW-1, and rows with one unreadable hardware value). Four tests were added for them and all four are now caught. The scratch driver is not committed, so this line cannot be re-run from the repository.
* **Pins**: the scorer checks the two model files and the pre-registration against their hashes before it reads any new file, and loads the module and the evaluation tool only if their hashes match; a test holds each pin equal to the file on disk.
* **Inputs and outputs**: the scorer prints each input's hash before it looks at the contents, hashes them again after the run and refuses if one changed, never overwrites, refuses output paths with `_pi_runs` or `_formula`, and refuses an output that is an input or sits in an input's folder.

## 3. Choices the registration left open (declared here; the user may object before the sitting)

1. A schedule that differs from the registered table, a run that ended early, a session with more than 5 % ineligible in-span pairs and an opening window that did not settle are **labelled and still scored**. Nothing is thrown away.
2. A load-runner log with no end record (for example a killed process) is closed at its last stamp and labelled `end_record_missing`; the span is then not the runner's own.
3. The oracle's removed share and leftover ratio use the origins that have an oracle (all of them unless a CPU value is missing).
4. The bootstrap uses a fresh `random.Random(20261204)` for each interval and the same block draws for both models.
5. QW-1: the level window is half-open, from 60 s after the start of the opening phase up to the start of the next phase.
6. QW-2: rows are the logger's hardware rows whose sample time lies inside the scored span; a row with an unreadable clock or flag value is listed and not counted. Bit 2 (throttled now) is counted and reported but is not part of the class rule, which uses bit 3 and the clock as registered.
7. QW-2 clock effect: looked at only if the soft limit is engaged, on the origins of the hot-hold phase, with the clock value of the receiver sample.
8. The runbook: the receiver runs with `--dry-run` (no Ditto; the report says "not live"); the rehearsal runs the whole chain (receiver, sender, logger, load runner) and has a go / no-go table; the operational start criterion is a temperature of 52.0 C or less (a runbook step, not a scoring rule); the real session must start no later than 3 hours into the block; there is no allowed restart.
9. The load runner's guard stays at 80 C. The hot hold is the last load phase, so a guard stop there loses only the closing rest.

## 4. What is not built yet, and what is untested

* The **interval tool** (`scripts/eval_pi_interval_curve.py`) and the **per-session fit tool** (`scripts/fit_pi_session_models.py`) are not built. They are not needed for the sitting; sections 2 and 3 of the registration are unchanged and they are built after it.
* **Never run together**: the sender, the receiver, the logger with `--hw` and the load runner on this Pi. The rehearsal of the runbook is the first time. If the logger cannot run beside the sender the session is scored without the hardware rows (QW-2 is then NOT DECIDABLE).
* The scorer has read only logs made up from the field lists of the real programs' own documentation (`pi/stimulus.py`, `pi/proc_sampler.py`, `twin/pi_receiver.py`); the receiver and load-runner readers it uses are the frozen tool's, which read the three real sessions without error. The real logger's hardware rows are read as the diagnosis tool read them.
* The Pi loan end of Fri 18 Dec is the user's word and is unverified; the sitting is on Sun 6 Dec, the only block the user gave, and has no fallback day.

Amendments: none.
