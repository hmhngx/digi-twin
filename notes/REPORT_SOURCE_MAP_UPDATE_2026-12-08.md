# Report source map: update of out-of-date rows (2026-12-08)

**Inputs for the written report due Tue 15 Dec 2026. This note contains no report prose and no new statistic.** It lists only the rows of `notes/REPORT_SOURCE_MAP_2026-12-04.md` (called MAP) whose status, evidence or "what is missing" text is out of date after the blind session of 2026-12-06, the per-session fits and leave-one-session-out run of 2026-12-06, and the synthesis note of 2026-12-07. MAP itself is not edited; read the two files together. Exploratory throughout; no p-values; one board, one room, one sensor; the blind session is blind to the models and the schedule only (`notes/PI_BLIND_SESSION_RESULTS_2026-12-06.md:87-88`).

**Due date.** MAP:3 and SYN:263 still say Wed 16 Dec 2026. The professor's message of 8 Dec 2026 (user-supplied, not opened) replaces it: the report is due Tue 15 Dec 2026. Neither file is edited.

## Keys

| Key | File |
|---|---|
| MAP | `notes/REPORT_SOURCE_MAP_2026-12-04.md` |
| SYN | `notes/PI_PHASE1_SYNTHESIS_2026-12-07.md` |
| BRM | `notes/PI_BLIND_SESSION_RESULTS_2026-12-06.md` |
| FRM | `notes/PI_SESSION_FITS_RESULTS_2026-12-04.md` |
| IRM | `notes/PI_INTERVAL_CURVE_RESULTS_2026-12-04.md` |
| PRE | `notes/PI_PHASE1_PREREG_2026-12-04.md` |
| FRZ | `notes/PI_BLIND_SESSION_FREEZE_2026-12-04.md` |
| RBK | `notes/PI_BLIND_SESSION_RUNBOOK_2026-12-06.md` |
| PLAN | `notes/PI_PHASE1_COMPLETION_PLAN_2026-12-01.md` |

`KEY:n` is line n of that file at HEAD 0426fd5. [recomputed] marks a read-only command run on 2026-12-08; the command is named.

## Pre-flight record (2026-12-08)

| Check | Result |
|---|---|
| `git status -sb` [recomputed] | `## master...origin/master`, nothing ahead or behind (local remote-tracking ref; no fetch was made); only the 12 untracked notes |
| `git rev-parse HEAD` [recomputed] | `0426fd578819c8d2e95604912e87c25fcdb7f5f4` |
| Six results files against SYN:61-66, CRLF replaced by LF (`sed 's/\r$//' FILE \| sha256sum`) [recomputed] | all six MATCH |
| Files changed since the MAP commit (`git diff --name-status 0dcb342..HEAD`) [recomputed] | added only: the blind results (`.md`, `.json`), the fits results (`.md`, `.json`), SYN, `scripts/fit_pi_session_models.py`, `tests/test_fit_pi_session_models.py`. No file MAP cites was modified, so MAP's line numbers still hold |
| Untracked notes cited by MAP: last modified (`ls -l`) [recomputed] | all before 2026-12-04 |

Not done: nothing on the Pi, no SSH, no cluster call, no Ditto/Influx/Grafana request; `notes/_pi_runs/` not opened; the environment file not read; no scorer, tool or test suite run.

## A. Rows whose status changes

| Id | MAP line | Row | Old status | New status | New evidence |
|---|---|---|---|---|---|
| U-1 | MAP:39 | §1 Blind-session result | MISSING | EXISTS | Scored once: BRM:16-19; K1 to K6: BRM:23-38; interval table: BRM:42-57; BP1 to BP5: BRM:63-69; QW-1: BRM:73-77; QW-2: BRM:81-83; limits: BRM:87-89; plain words: SYN:124-160 |
| U-2 | MAP:81 | §5 Tests of the implementation | EXISTS | UNKNOWN (current count) | The count at MAP:81 is the count of 2026-12-04 (FRZ:26). Commit edecac2 added `tests/test_fit_pi_session_models.py` after it [recomputed, `git diff --name-status 0dcb342..HEAD`]. The suite was not re-run; no file states a later count |
| U-3 | MAP:105 | §7 Blind session (design and data) | EXISTS (design); data MISSING | EXISTS (design and data) | BRM:16-19; receiver in dry run, not live: FRZ:41 and SYN:72 (the sitting facts of SYN:72-73 are user-supplied, not opened) |
| U-4 | MAP:117 | §8 Blind-session results | MISSING | EXISTS | BRM:23-38, BRM:42-57, BRM:63-69; SYN:83-96 and SYN:124-160 |
| U-5 | MAP:133 | §10 Conclusion | MISSING | PARTIAL (inputs exist; no conclusion text) | SYN:75-190 (results in plain words); SYN:250-275 (what the results cannot show, UNKNOWN list) |
| U-6 | MAP:357 | Register: whether the soft limit acts on this board | UNKNOWN | MEASURED: "engaged" | BRM:82 (rule PRE:185). Still UNKNOWN: the limit value on this board (SYN:269) and how many rows meet each part of the rule (SYN:160) |
| U-7 | MAP:353 | Register: whether the professor's email arrived | UNKNOWN | Arrived (user-supplied, not opened) | SYN:263; the 8 Dec message (user-supplied) sets the due date and the scope |

## B. Rows whose status stays, with out-of-date evidence or "what is missing" text

| Id | MAP line | Row | Status (unchanged) | What changes | New evidence |
|---|---|---|---|---|---|
| U-8 | MAP:36 | §1 Headline sync result | EXISTS | "blind session of 6 Dec not yet run" is stale. The session ran with the receiver in dry run, so it adds no Ditto sync evidence. M1 to M3 stay NOT SCORED | FRZ:41; SYN:72; `notes/PI_SESSION1_RESULTS_2026-10-27.md:92,117` |
| U-9 | MAP:37 | §1 Headline prediction result | EXISTS | "in all 3 sessions" becomes all four scored sessions, the blind session included | SYN:83-96; BRM:44; BRM:65 |
| U-10 | MAP:46 | §2 Main goal | PARTIAL | The email has arrived (user-supplied); no file states a one-sentence goal | SYN:263 |
| U-11 | MAP:47 | §2 Research questions | PARTIAL | Add QW-3 and QW-4; the question names are also at PLAN:193 | PRE:82-105; SYN:29-45 |
| U-12 | MAP:58 | §3 Raspberry Pi temperature limits | EXISTS | "Whether the soft limit acts on this board is not established" is replaced by "engaged"; the value stays UNKNOWN | BRM:82; SYN:269 |
| U-13 | MAP:93 | §6 The model's status | EXISTS | Add the blind-session criteria and the leave-one-session-out rules | BRM:23-38 (K4 met, the others not met, per model); BRM:65; FRM:194-195 |
| U-14 | MAP:104 | §7 Scenarios | EXISTS | Add the blind session as a fourth recorded session | PRE:117-141 (schedule); BRM:16-19 |
| U-15 | MAP:106 | §7 Evaluation method | EXISTS | Add the blind-session criteria and the per-session fit and leave-one-session-out rules | PRE:156-161; PRE:82-105; FRM:192-195 |
| U-16 | MAP:113 | §8 Accuracy at one reading ahead | EXISTS | "no blind data yet" is stale | BRM:44; SYN:92 |
| U-17 | MAP:114 | §8 Accuracy by interval | EXISTS | Add the blind session's intervals | BRM:42-57; SYN:77-96 |
| U-18 | MAP:116 | §8 Analysis and interpretation | PARTIAL | Add QW-1, QW-2, QW-3, QW-4 and the E-item count | BRM:73-83; FRM:180-195; SYN:211-222 |
| U-19 | MAP:124 | §9 Limits of the model | EXISTS | Add the limits of the two new results | BRM:85-89; FRM:32-36; FRM:271-275 |
| U-20 | MAP:163 | Part B, B-C11 offline tools | (fact list) | The list omits the fits tool. `twin/` and `pi/` are unchanged since MAP was read | `scripts/fit_pi_session_models.py` [recomputed, `git diff --stat 95b1aaa..HEAD -- twin pi scripts`] |
| U-21 | MAP:329 | Part F, F-1 commit trailers | (fact list) | Out of date: HEAD is now 0426fd5. Recomputed: `git rev-list --count HEAD` gives 115; `git log --format=%B \| grep -ic co-authored-by` gives 0; `git log --format=%B \| grep -ic "claude\|generated with"` gives 0 | [recomputed 2026-12-08] |
| U-22 | MAP:339 | Part F, F-11 test count | (fact list) | The count is of 2026-12-04; a later count is UNKNOWN (see U-2) | FRZ:26 |

## C. Rows out of date for a reason outside the three sources

| Id | MAP line | Row | What changes | Evidence |
|---|---|---|---|---|
| U-23 | MAP:3 | Due date | Wed 16 Dec is replaced by Tue 15 Dec 2026 | The professor's message of 8 Dec (user-supplied, not opened) |
| U-24 | MAP:127 | §9 Future work (Phase 2) | Phase 2 is not part of the report. It may appear only in the future-work register, as optional exploration after 15 Dec | The professor's message of 8 Dec (user-supplied, not opened) |
| U-25 | MAP:311 | Part E, E10 | Status stays VERIFIED with its two caveats (Raspberry Pi 5, not a 3 B+; preprint). The student reports a problem that MAP does not record: STUDENT TO SPECIFY | MAP:311; MAP:319 |

## D. Rows checked and not changed

- MAP:92 (§6 integration with the twin): unchanged. The blind session's receiver ran in dry run (FRZ:41), so no prediction or measurement reached Ditto in it.
- MAP:102 (§7 cooling, case, ambient): still MISSING. No room reading exists (BRM:77). The runbook asks for a description of the room (RBK:526); the sitting facts in SYN:72-73 hold none.
- MAP:115 (§8 actual vs predicted chart): still PARTIAL. `git ls-files | grep -iE "\.(png|svg|pdf)$"` [recomputed] lists only the two `scaling_results` images and their copies under `notes/`.
- MAP:271 (D-8, M1 to M3): still NOT SCORED.
- MAP:272 (D-9, receiver logs): not re-listed. `notes/_pi_runs/` was not opened today, so whether the blind session's logs are there is not checked here.
- MAP:317 (reference counts): unchanged.
