# Report skeleton (2026-12-08)

**Skeleton only: no report prose, no numbers.** Each section has one line on what it must show, then the claims it will make, each with a pointer, a status and what is missing. Numbers are inserted later by copy from the pointed line. The report states only what was measured; every "why" question goes to the future-work register at the end.

Report due Tue 15 Dec 2026; this is the version graded this semester (the professor's message of 8 Dec, user-supplied, not opened). The section list comes from the professor's email of 4 Dec, also user-supplied and not opened (SYN:263). The sub-heading wording comes from the student's task text of 2026-12-08; the email's exact wording was not opened. UNKNOWN until the professor replies: the time of day on 15 Dec, the page limit, the file format, the citation style and the submission method. Phase 2 is not part of this report.

## Keys

| Key | File |
|---|---|
| MAP | `notes/REPORT_SOURCE_MAP_2026-12-04.md` |
| UPD | `notes/REPORT_SOURCE_MAP_UPDATE_2026-12-08.md` |
| SYN | `notes/PI_PHASE1_SYNTHESIS_2026-12-07.md` |
| BRM | `notes/PI_BLIND_SESSION_RESULTS_2026-12-06.md` |
| FRM | `notes/PI_SESSION_FITS_RESULTS_2026-12-04.md` |
| IRM | `notes/PI_INTERVAL_CURVE_RESULTS_2026-12-04.md` |
| RDG | `notes/PI_INTERVAL_CURVE_READING_2026-12-04.md` |
| PRE | `notes/PI_PHASE1_PREREG_2026-12-04.md` |
| FRZ | `notes/PI_BLIND_SESSION_FREEZE_2026-12-04.md` |
| RBK | `notes/PI_BLIND_SESSION_RUNBOOK_2026-12-06.md` |
| PLAN | `notes/PI_PHASE1_COMPLETION_PLAN_2026-12-01.md` |
| SES | `notes/PI_SESSION1_RESULTS_2026-10-27.md` (the shakedown session) |
| RUNS | `notes/PI_RUNS_2026-10-12_DRYRUN_AND_LIVE.md` |
| STM | `notes/PI_STALENESS_MONITOR_2026-10-16.md` |
| NVR | `notes/PI_NEXT_VALUE_EVAL_RESULTS_2026-11-20.md` |
| EDR | `notes/PI_ERROR_DIAGNOSIS_RESULTS_2026-11-20.md` |
| SPEC | `notes/PI_TELEMETRY_SPEC_2026-10-11.md` |
| VZERO | `notes/PI_MODEL_V0_FREEZE_2026-11-08.md` |
| VONE | `notes/PI_MODEL_V1_DESIGN_2026-11-14.md` |
| PRR | `notes/PI_PREDICTION_RESULTS_2026-10-30.md` |
| PTD | `notes/PI_PREDICTION_TO_TWIN_DESIGN_2026-11-08.md` |
| SDP | `notes/SYNC_DEFINITION_AND_PURPOSE_2026-10-15.md` (untracked) |
| PBR | `notes/PURPOSE_BRIEF_2026-10-21.md` (untracked) |
| PAS | `notes/PAPER_AND_APP_STUDY_2026-09-25.md` (untracked) |
| DIAG | `notes/REPORT_ARCHITECTURE_DIAGRAM_2026-12-04.mmd` |
| PTWO | `notes/PI_TWIN_PHASE2_PLAN_2026-11-17.md` |

`KEY:n` is line n of that file at HEAD (UPD, pre-flight). Lines cited through MAP were read by MAP on 2026-12-04; no file MAP cites has changed since (UPD, pre-flight, `git diff --name-status 0dcb342..HEAD`).

Status words: **EXISTS** (the repository holds what the claim needs), **PARTIAL** (something exists, not all), **MISSING** (nothing supports it), **UNKNOWN** (no file states it, or only an unverified statement does).

## Standing statements (every section that reports a result carries them)

| Statement | Pointer |
|---|---|
| Exploratory | SYN:3; FRM:3 |
| No p-values | IRM:40; FRM:36 |
| One board, one room, one sensor | BRM:87; PRE:216 |
| The blind session is blind to the models and the schedule only | BRM:88; SYN:3 |
| No electrical-draw measurement exists on this board | SYN:3; BRM:3 |
| Every statement about data means "in these recorded sessions" | SYN:3 |
| Registered vocabulary: CONSISTENT WITH, INCONSISTENT WITH, NOT DECIDABLE, NOT EVALUABLE, NOT TESTABLE | SYN:23; PRE:46; PRE:168 |
| NOT SCORED (used for M1 to M3) | SES:92; SES:117 |
| No explanation of why the results are what they are; "why" questions go to the register | professor, 8 Dec (user-supplied) |

---

## 1 Abstract

**Must show:** what the system is, what was measured, the headline results as labels, and the standing limits, in summary of §4 to §9.

| Id | Claim | Pointer | Status | What is missing |
|---|---|---|---|---|
| c1 | The system: a Pi twin `pi_0` on the OpenTwins stack beside node twins | `README.md:11-18`; `twin/pi_receiver.py:38-40`; `scripts/setup_pi_type.py:32,35-51` (via MAP:35) | EXISTS | The README predates the Pi work (MAP:249) |
| c2 | Headline synchronization result in the recorded sessions | SES:298-336; RUNS:33-47,57-63 (via MAP:36) | EXISTS | M1 to M3 NOT SCORED (SES:92,117); the blind session adds no Ditto sync evidence (FRZ:41; UPD U-8) |
| c3 | Headline prediction result: at one reading ahead both models lose to hold-last in every scored session | SYN:81-96; BRM:44; IRM:91; IRM:197; IRM:289 | EXISTS | none |
| c4 | Interval-curve labels (QI-1 to QI-5) | IRM:51-73; SYN:102-122 | EXISTS | none |
| c5 | Blind-session outcomes (K1 to K6, BP1 to BP5) | BRM:23-38; BRM:63-69 | EXISTS | none |
| c6 | Per-session fits and leave-one-session-out outcomes (QW-3, QW-4) | FRM:180-195 | EXISTS | none |
| c7 | Standing limits | see "Standing statements" | EXISTS | none |
| c8 | Abstract text | none | MISSING | Prose, written after the skeleton |

## 2 Introduction

**Must show:** the motivation, the main goal, the research questions and the contributions, with no result explained.

### 2.1 Motivation

| Id | Claim | Pointer | Status | What is missing |
|---|---|---|---|---|
| c1 | The professor's question that the twin should answer | `scripts/ask_pi_twin.py:12-13` | EXISTS | Quoted in a code docstring; the professor's original message was not opened |
| c2 | The purpose of the twin | PBR:5-14,44 (untracked); SDP:17 | PARTIAL | No purpose has been chosen (SDP:17); PBR lists candidates |

### 2.2 Main goal

| Id | Claim | Pointer | Status | What is missing |
|---|---|---|---|---|
| c1 | The Phase 1 goal | PLAN:9-11 | PARTIAL | No file states a one-sentence goal agreed with the professor (MAP:46; UPD U-10) |

### 2.3 Research questions

| Id | Claim | Pointer | Status | What is missing |
|---|---|---|---|---|
| c1 | Q-INTERVAL and Q-WHY | SYN:29; PLAN:193 | EXISTS | none |
| c2 | The registered cards QI-1 to QI-5, QW-1 to QW-4, K1 to K6, BP1 to BP5 | SYN:31-45; PRE:34-105; PRE:107-199 | PARTIAL | The cards are analysis rules, not worded as report research questions (MAP:47) |

### 2.4 Contributions

| Id | Claim | Pointer | Status | What is missing |
|---|---|---|---|---|
| c1 | Tools and process: pre-registrations, frozen scorers, tests, run-once results | FRZ:5-26; SYN:47-57; PRE:211-216 | PARTIAL | No note states contributions as such (MAP:48) |
| c2 | A recorded negative result: neither model beats hold-last at one reading ahead | NVR:63-66; SYN:96; BRM:65 | EXISTS | none |

## 3 Background and Related Work

**Must show:** what a digital twin is, where twins apply, the platform used, the thermal-modelling and forecasting background, and the board's thermal limits, from opened sources only.

| Id | Claim | Pointer | Status | What is missing |
|---|---|---|---|---|
| c1 | Digital model, shadow and twin by direction of automated data flow | `README.md:11-18`; `twin/README.md:53`; E3 (MAP:304) | EXISTS | The class of `pi_0` is not written in the README; the code shows one-way flow (MAP:180) |
| c2 | Where digital twins apply | PAS:33-41 (untracked); E1 (MAP:302); E4 (MAP:305) | PARTIAL | No survey note beyond these |
| c3 | The platform: Eclipse Ditto and OpenTwins | `README.md:3-9,467`; E2, E5, E6 (MAP:303, MAP:306, MAP:307) | PARTIAL | Deployed versions UNKNOWN (MAP:240) |
| c4 | Thermal modelling of processors and computing nodes | E11, E12 (MAP:312-313); `notes/PI_TEMP_PREDICTION_RESEARCH_2026-11-14.md:20-39`; `notes/PI_TEMP_ACCURACY_RESEARCH_2026-11-20.md:17-25` | PARTIAL | No peer-reviewed thermal model of this board model was found by the search (MAP:319) |
| c5 | A machine-learning temperature predictor on a single-board computer | E10 (MAP:311) | EXISTS | VERIFIED, with caveats: Pi 5, not a 3 B+; preprint. E10 problem reported by the student, not recorded in the source map: STUDENT TO SPECIFY |
| c6 | The naive (hold-last) forecast as the baseline | E13 (MAP:314); NVR:66 | PARTIAL | E13 UNVERIFIED for the year (MAP:314) |
| c7 | The board's thermal limits and throttle flags | E7, E8, E9 (MAP:308-310); SPEC:268-273 | EXISTS | The soft limit is "engaged" on this board (BRM:82); its value on this board is UNKNOWN (SYN:269) |
| c8 | Vendor thermal data | E14 (MAP:315) | UNKNOWN | E14 UNVERIFIED: not opened (MAP:315) |

## 4 Digital Twin Architecture and Design

**Must show:** the as-built architecture of the Pi path and the node path, the Type and Thing model, the design decisions and trust boundaries, with one diagram.

| Id | Claim | Pointer | Status | What is missing |
|---|---|---|---|---|
| c1 | Components of the Pi path (board, sender, protocol module, receiver, Ditto Thing, monitor, offline tools) | MAP:151-165 (B-C1 to B-C13); SPEC:14-30 | EXISTS | B-C11 omits the fits tool (UPD U-20) |
| c2 | Data flow, Pi to twin and onward | MAP:169-182 (B-F1 to B-F12) | PARTIAL | Whether `pi_0` events reach InfluxDB and Grafana is UNKNOWN (MAP:176) |
| c3 | Node path (publisher, aggregator, detector, Ditto, MQTT, Telegraf, InfluxDB, Grafana) | `README.md:64-87,162-171` | EXISTS | The README diagram has no Pi path |
| c4 | Diagram of the as-built system | DIAG | PARTIAL | Mermaid source only: not rendered; no renderer installed (`mmdc` not found, recomputed 2026-12-08); dashed boxes are UNKNOWN (MAP:66) |
| c5 | Type and Thing model (`PiType`, `pi_0`, its features, outside the rack tree) | `scripts/setup_pi_type.py:35-72`; `twin/pi_receiver.py:38-40` | PARTIAL | Whether the live cluster holds exactly these is UNKNOWN (MAP:67) |
| c6 | Design decisions and trust boundaries (the Pi never talks to Ditto; plain HTTP; bearer credential; no TLS) | SPEC:27-30,228-235; `twin/pi_receiver.py:1-13`; `pi/pi_sender.py:601-602` | EXISTS | none |
| c7 | Direction of the flow: Pi to twin only | MAP:180 (B-F10) | EXISTS | Derived from reading the code; no note names `pi_0` a digital shadow |
| c8 | Where a design note and the code disagree; the code decides | MAP:243-252 (B-X1 to B-X6) | EXISTS | none |

## 5 Digital Twin Implementation

**Must show:** how the Pi's parameters are collected, how the physical and virtual entities communicate, how synchronization is kept and checked, and which software is used.
**Status line:** silence-detection measures M1 to M3 are NOT SCORED (SES:92,117); the staleness monitor has never run against a live twin (`twin/pi_staleness.py:51-52`; STM:63-64).

### 5.1 Data collection and monitoring

| Id | Claim | Pointer | Status | What is missing |
|---|---|---|---|---|
| c1 | What the sender reads and how each feature is defined | `pi/pi_sender.py:40-44,69-155`; `twin/pi_protocol.py:31-52,134-205`; SPEC:154-169; MAP:171; MAP:195 | EXISTS | No accuracy check against an independent reference (MAP:75) |
| c2 | Pi-side local instruments (reference logger, load generator, per-process sampler, program runners) | MAP:161 (B-C9) | EXISTS | none |
| c3 | Features and units | MAP:190 (B-M3) | EXISTS | none |

### 5.2 Communication between physical and virtual entity

| Id | Claim | Pointer | Status | What is missing |
|---|---|---|---|---|
| c1 | Message fields, endpoints, authentication, limits, status codes | MAP:188-194 (B-M1 to B-M7); MAP:201-205 (B-P1 to B-P5); SPEC:40-102 | EXISTS | none |
| c2 | Receiver checks, classification by session and sequence, PATCH to Ditto | MAP:173-175 (B-F3 to B-F5) | EXISTS | none |
| c3 | Network condition | SPEC:38,277; SES:193 | PARTIAL | Phone hotspot only; no wired condition recorded (SES:193) |

### 5.3 Synchronization mechanism

| Id | Claim | Pointer | Status | What is missing |
|---|---|---|---|---|
| c1 | Ordering and de-duplication, per-measurement timestamps, clock probe, NTP flag | MAP:206-210 (B-P6 to B-P10) | EXISTS | none |
| c2 | Freshness marker and the staleness rule, states and stated limits | MAP:218-223 (B-S1 to B-S6); `twin/pi_staleness.py:29-51,154-203`; STM:9-22 | PARTIAL | Never run against a live twin (`twin/pi_staleness.py:51-52`; STM:63-64) |
| c3 | Silence-detection measures M1 to M3 | SES:92; SES:117; SES:178-187 | MISSING | NOT SCORED: no transitions file, no monitor trials (SES:117) |
| c4 | A definition of "synchronization" for the report | SDP:11-13,99-122 (untracked) | PARTIAL | Candidates only; no decision recorded |

### 5.4 Software tools

| Id | Claim | Pointer | Status | What is missing |
|---|---|---|---|---|
| c1 | Languages, libraries, cluster, dashboard and database versions where a file states them | MAP:232-239 (B-T1 to B-T8); `requirements.txt` (via MAP:233) | PARTIAL | Versions of Ditto, Mosquitto, Telegraf and the Helm chart UNKNOWN (MAP:240) |
| c2 | Test suite | FRZ:26 (the count of 2026-12-04) | UNKNOWN | The current count is UNKNOWN: tests were added after 2026-12-04 (UPD U-2) and the suite was not re-run |

## 6 Temperature Prediction Model

**Must show:** the model's parameters, the data used to fit and test it, the algorithm and training procedure, and how the model relates to the twin.
**Status line:** the prediction was evaluated offline only. `notes/PI_NEXT_VALUE_EVAL_RESULTS_2026-11-20.md:927` says live operation and the Ditto path are not tested and that it is a replay of recorded logs. The blind session's receiver ran in dry run (FRZ:41). Writing a prediction into Ditto is a design only (PTD:3).

### 6.1 Parameters

| Id | Claim | Pointer | Status | What is missing |
|---|---|---|---|---|
| c1 | Inputs: CPU utilization and current temperature; memory tested and not identified; no clock or governor input | VZERO:9-18,56-57; VONE:87 | EXISTS | none |
| c2 | Model v0: form and fitted values | VZERO:9-19; envelope VZERO:38 | EXISTS | none |
| c3 | Model v1 (candidate C1): fitted values | NVR:25-28 | EXISTS | none |

### 6.2 Data collection

| Id | Claim | Pointer | Status | What is missing |
|---|---|---|---|---|
| c1 | Stimulus schedule, sender, receiver log, sensor step | PRR:47-100; VZERO:21-30,36-47; IRM:41 | EXISTS | One board, one phone-hotspot link (VZERO:58) |
| c2 | Which sessions are in-sample and out-of-sample for each model | IRM:31-37 | EXISTS | none |

### 6.3 Algorithm and training

| Id | Claim | Pointer | Status | What is missing |
|---|---|---|---|---|
| c1 | v0 fitting tool and v1 selection (candidates, fitting, cross-validation, metrics, selection rule, run-once rule) | VZERO:28; VONE:28; VONE:45; VONE:55; VONE:63; VONE:78; VONE:114 | PARTIAL | The tools' code was not read line by line (MAP:91) |
| c2 | Per-session refits and leave-one-session-out refits; nothing fitted there changes or replaces a model | PRE:82-105; FRM:41-195; FRM:34 | EXISTS | none |

### 6.4 Integration with the twin

| Id | Claim | Pointer | Status | What is missing |
|---|---|---|---|---|
| c1 | The model runs offline: a question tool reads the receiver log and the frozen v0 and prints a verdict; no write to Ditto | `scripts/ask_pi_twin.py:3-5,18-28`; MAP:182 | PARTIAL (offline only) | Not wired into `twin/` or `pi/` (MAP:92) |
| c2 | Storing predictions in the twin is designed, not built | PTD:3; PTD:29-43 | MISSING (inside the twin) | The writer script of option B does not exist (PTD:3) |
| c3 | The only predictor inside `twin/` is the node extrapolation, log-only | `twin/predictor.py:1-20`; `twin/failure_detector.py:171-178` | EXISTS | It does not cover `pi_0` (MAP:224) |

## 7 Experimental Setup and Evaluation

**Must show:** the testbed, the recorded sessions and their schedules, and the evaluation method with its registered rules.

### 7.1 Testbed

| Id | Claim | Pointer | Status | What is missing |
|---|---|---|---|---|
| c1 | The board, its OS, kernel, memory, thermal zone and idle clock | SPEC:34; `scripts/setup_pi_type.py:32` | EXISTS | Core count is from the board spec, not read from the device (SPEC:36) |
| c2 | The laptop side | `README.md:7`; SPEC:30 | EXISTS | none |
| c3 | Network: phone hotspot, in every session including the blind sitting | SPEC:38,277; SES:15; SYN:72 (user-supplied) | PARTIAL | No wired condition |
| c4 | Cooling, case and room | PLAN:531; BRM:77; RBK:526 | MISSING | No room thermometer (decision D-8); the room description that RBK:526 asks for is not in any file read (SYN:72-73) |

### 7.2 Scenarios

| Id | Claim | Pointer | Status | What is missing |
|---|---|---|---|---|
| c1 | The first prediction run: CPU holds and repeats | VZERO:39-40,44; PRR:47 | EXISTS | none |
| c2 | The shakedown session | SES:137-155 | EXISTS | It departed from its plan (SES:141-151) |
| c3 | The application session (Monday) and the Saturday trial set | `notes/PI_APPS_SESSION_RESULTS_2026-11-09.md:7-18`; NVR:30-36; `notes/PI_PROC_TRIALS_REPORT_2026-11-15.md` (untracked) | EXISTS | none |
| c4 | The blind session: schedule, frozen scorer, runbook, sitting | PRE:117-141; FRZ:9-20; FRZ:41; BRM:16-19; SYN:72 | EXISTS | Receiver in dry run, not live (FRZ:41) |

### 7.3 Evaluation method

| Id | Claim | Pointer | Status | What is missing |
|---|---|---|---|---|
| c1 | Hold-last as the reference, error, MAE, bias, skill ratio and its classes | SYN:25; PRE:60 | EXISTS | none |
| c2 | Interval rules (QI-1 to QI-5) and uncertainty by block bootstrap | PRE:55-80 | EXISTS | none |
| c3 | Per-session fit and leave-one-session-out rules (QW-3, QW-4) | PRE:94-105 | EXISTS | none |
| c4 | Blind-session criteria and predictions written before the data (K1 to K6, BP1 to BP5, QW-1, QW-2) | PRE:156-188 | EXISTS | none |
| c5 | Run once, amendments, what the registration cannot show | PRE:211-216; SYN:47-57 | EXISTS | "Run once" rests on the notes' statements and the git history (SYN:55) |

## 8 Results and Discussion

**Must show:** what was measured, as labels and copied numbers, under the professor's four headings, with no explanation of why.

### 8.1 Synchronization performance

**Status line:** the blind session ran with the receiver in dry run (FRZ:41; SYN:72), so it adds no new Ditto sync evidence. M1 to M3 stay NOT SCORED (SES:92,117).

| Id | Claim | Pointer | Status | What is missing |
|---|---|---|---|---|
| c1 | Delivery, duplicates, gaps and Ditto acknowledgements in the shakedown session | SES:298-336; MAP:264 (D-1) | EXISTS | One session, phone hotspot |
| c2 | Latency by stage in the shakedown session | SES:313-323; MAP:265 (D-2) | EXISTS | The Ditto-to-InfluxDB hop is not measured (SES:323) |
| c3 | Clock probes: delay and drift | SES:306-312; MAP:266 (D-3) | EXISTS | Offset error bounded by half the delay (`twin/pi_protocol.py:226-235`) |
| c4 | The live run of 2026-10-13 | RUNS:33-47,57-63; MAP:268 (D-5) | EXISTS | Sender before its fix (RUNS:65) |
| c5 | The outage in the dry run of 2026-10-12 | RUNS:106-114; MAP:269 (D-6) | EXISTS | Link-timeout times are user-reported (RUNS:110-112) |
| c6 | Offline replay of the staleness rule on two receiver logs | STM:35-47; MAP:270 (D-7) | PARTIAL | A replay with a simulated poll, not a live monitor (STM:35) |
| c7 | Silence-detection delay M1 to M3 | SES:92; SES:117 | MISSING | NOT SCORED |
| c8 | Receiver logs of later sessions | MAP:272 (D-9) | MISSING | No reported analyzer output; any new number needs a registered rule first (MAP:276) |

### 8.2 Prediction accuracy

| Id | Claim | Pointer | Status | What is missing |
|---|---|---|---|---|
| c1 | One reading ahead, the three earlier sessions | NVR:50-66 | EXISTS | none |
| c2 | Hold-last and both models by interval, per session, never pooled | IRM:91-102; IRM:197-208; IRM:289-300; BRM:44-55; SYN:81-96 | EXISTS | none |
| c3 | Interval-curve labels QI-1 to QI-5 | IRM:51-73; SYN:102-122 | EXISTS | none |
| c4 | Blind session: K1 to K6 per model | BRM:23-38; SYN:127-144 | EXISTS | none |
| c5 | Blind session: BP1 to BP5 | BRM:63-69; SYN:147-157 | EXISTS | none |
| c6 | Leave-one-session-out rules (a) and (b) | FRM:192-195; SYN:184-190 | EXISTS | none |

### 8.3 Actual vs predicted

| Id | Claim | Pointer | Status | What is missing |
|---|---|---|---|---|
| c1 | Tables of predicted against actual by session and interval | IRM:81-368 (via MAP:115); BRM:42-57 | PARTIAL | Numbers only |
| c2 | A chart of actual and predicted temperature traces | MAP:115; UPD section D | MISSING | No such chart in the repository (`git ls-files` for image files, recomputed 2026-12-08) |

### 8.4 Analysis and interpretation

| Id | Claim | Pointer | Status | What is missing |
|---|---|---|---|---|
| c1 | Labels of QI-1, QI-2, QI-3, QI-5 per model | IRM:51-73; SYN:102-122 | EXISTS | Several are NOT DECIDABLE |
| c2 | QW-1: the opening idle level against the earlier levels; the opening window did not settle and was still scored, as registered | BRM:16; BRM:73-77; PRE:153 | EXISTS | Ambient attribution NOT TESTABLE (BRM:77) |
| c3 | QW-2: soft limit engaged; clock effect on the miss NOT EVALUABLE | BRM:81-83 | EXISTS | Per-part counts of the rule not reported (SYN:160) |
| c4 | QW-3: stability of the time constant and the intercept across sessions | FRM:180-190 | EXISTS | none |
| c5 | E items moved off NOT DECIDABLE by Phase 1 | SYN:211-222 | EXISTS | none |
| c6 | Earlier error-diagnosis classes | EDR:8-22; EDR:294 | PARTIAL | Classes, not causes |
| c7 | What the results cannot show | SYN:252-259 | EXISTS | none |

## 9 Limitations and Future Work

**Must show:** the limits of the evidence, and as future work everything not found, to mark the limits of the system's behaviour.
**Status line:** limits plus the future-work register below. Phase 2 is not a section of this report (professor, 8 Dec, user-supplied); it appears only in the register as optional exploration after 15 Dec.

| Id | Claim | Pointer | Status | What is missing |
|---|---|---|---|---|
| c1 | Limits of the synchronization evidence | SES:189-197; `twin/pi_staleness.py:39-51`; SPEC:294-296 | EXISTS | none |
| c2 | Limits of the model and its evaluation | VZERO:49-58; NVR:38; NVR:927; IRM:29-45; BRM:85-89; FRM:32-36; FRM:271-275; PRE:216 | EXISTS | none |
| c3 | Limits of the platform and the node path | `README.md:412-425` | EXISTS | The README section is dated 2026-08-25 and 2026-09-22 (MAP:125) |
| c4 | Prediction written into the twin: designed, not built | PTD:3; PTD:41-43; PTD:57-65 | EXISTS | none |
| c5 | Future work | the register below | PARTIAL | Prose to be written from the register |

## 10 Conclusion

**Must show:** the findings of §8 restated as measured, with no finding that is not in §8 and no explanation.

| Id | Claim | Pointer | Status | What is missing |
|---|---|---|---|---|
| c1 | Conclusions drawn only from §8 | SYN:75-190; SYN:250-275 | PARTIAL | Inputs exist; the text does not (UPD U-5) |

## 11 References

**Must show:** every source cited in the report, in a citation style still UNKNOWN.

| Id | Claim | Pointer | Status | What is missing |
|---|---|---|---|---|
| c1 | Candidate references E1 to E14 and how each was verified | MAP:290-317 | PARTIAL | E13 and E14 UNVERIFIED (MAP:314-315); E10 problem STUDENT TO SPECIFY |
| c2 | Citation style | none | UNKNOWN | Until the professor replies |

## Appendix: How AI was used in this work

**Must show:** at least one page (professor's email of 4 Dec, user-supplied) on how AI tools were used. Facts only below; the prose is not written here.

### AI-use appendix facts (taken only from MAP Part F)

USER MUST CONFIRM WORDING

| Id | Fact | Pointer |
|---|---|---|
| F-1 | No commit message carries an AI or tool trailer. The counts in MAP are out of date; the values recomputed on 2026-12-08 are in UPD U-21 | MAP:329; UPD U-21 |
| F-2 | Shakedown-session results: an independent recomputation by a subagent "of the same model family as the author"; item counts at the pointer | MAP:330; SES:205,209-217 |
| F-3 | Shakedown-session results: tags separate scorer output, recomputation from logs, what the student typed, and repository lines | MAP:331; SES:5,15 |
| F-4 | Shakedown-session results: departures from the brief are listed, including that the review subagent could read the cited files and ran the scorer itself | MAP:332; SES:199-205 |
| F-5 | First prediction run: tool and tests finished, tested, mutation-checked and shakedown-run before the run; an independent reviewer recomputed counts with its own code; a first reviewer was cancelled by a pause of the session | MAP:333; PRR:45,87,363,365,377-378 |
| F-6 | Thermal facts note: a mutation check, the one mutant not caught called equivalent; an independent recomputation by a separate scratch script sharing no code with the tool | MAP:334; `notes/PI_THERMAL_FACTS_2026-10-30.md:202,204` |
| F-7 | Staleness monitor: new tests; deliberate mutations each made tests fail; the module restored byte-identical | MAP:335; STM:51 |
| F-8 | Pipeline check note corrected after an independent review (untracked file) | MAP:336; `notes/PI_PIPELINE_CHECK_2026-10-14.md:3,143` |
| F-9 | Purpose brief: a separate subagent re-opened every cited line, re-ran log recomputations and matched quotes to extracted PDF text; "same model family as the author, so independence is of context, not of model" (untracked file) | MAP:337; PBR:251 |
| F-10 | Blind-session freeze: hand-made mutants on a scratch copy; survivors led to added tests; the scratch driver is not committed, so this cannot be re-run from the repository | MAP:338; FRZ:28 |
| F-11 | Blind-session freeze: new tests on made-up data; the suite count is of 2026-12-04, a later count is UNKNOWN | MAP:339; FRZ:26; UPD U-22 |
| F-12 | Pre-registration practice: rules written and hashed before data; run-once rule; rules signed off by the student and committed alone | MAP:340; FRZ:3; PRE:211; IRM:5-11 |
| F-13 | Meaning of "CC" not stated anywhere: STUDENT TO DEFINE. The term is used in PLAN:15, PLAN:433, SYN:21 and RBK:530 | MAP:341 |
| F-14 | Earlier audits record use of AI browser tooling | MAP:342; `notes/FINAL_READINESS_AUDIT.md:58`; `notes/FINAL_GATE_SUMMARY.md:45,47` |
| F-15 | An earlier audit found citations "wrong or nonsensical"; who produced them is not stated | MAP:343; `notes/HARDWARE_SELECTION_AUDIT.md:54,100` |
| F-16 | Notes that name what was not verified ("NOT DONE / NOT CLAIMED" sections) | MAP:344; SES:189-197; PRR:380 |

---

## Future work register

Every gap and every "why" question above, with the section it feeds. A "why" item is a question for future work, not a claim. Nothing here is planned or scheduled.

| Id | Item | Evidence | Feeds |
|---|---|---|---|
| FW-1 | Why does accuracy differ between sessions? | SYN:81-96; IRM:61-62 (the sign of the lean differs); FRM:180-186 (the intercept is not stable) | §8.4, §9 |
| FW-2 | Model integrated into the twin: predictions written into Ditto and used live | PTD:3; PTD:29-43; MAP:92 | §6.4, §9 |
| FW-3 | Live silence-detection delay, M1 to M3: NOT SCORED; the monitor never ran live | SES:92; SES:117; SES:178-187; `twin/pi_staleness.py:51-52`; STM:63-64 | §5.3, §8.1, §9 |
| FW-4 | Diagram not rendered: no Mermaid renderer is installed; installing one is the student's decision | DIAG; `Get-Command mmdc` (not found, recomputed 2026-12-08) | §4 |
| FW-5 | Reference E13: year UNVERIFIED | MAP:314 | §3, §11 |
| FW-6 | Reference E14: not opened, year not established | MAP:315 | §3, §11 |
| FW-7 | E10 problem reported by the student, not recorded in the source map: STUDENT TO SPECIFY | MAP:311; MAP:319 | §3, §11 |
| FW-8 | Room line for the blind sitting: STUDENT TO FILL IN, in the git-ignored sitting notes | RBK:526; SYN:72-73 | §7.1 |
| FW-9 | Why does the opening idle level differ from the earlier levels, and why did the opening window not settle? Ambient attribution is NOT TESTABLE without a room reading | BRM:16; BRM:73-77; PLAN:531 | §8.4, §9 |
| FW-10 | Soft limit: its value on this board is UNKNOWN; per-part counts of the rule are not reported; the clock effect on the miss is NOT EVALUABLE | SYN:160; SYN:269; BRM:83 | §3, §8.4, §9 |
| FW-11 | Why are QI-1 (v0), QI-2 (v0) and QI-5 NOT DECIDABLE? The Saturday set has no high-CPU origins | IRM:51-57; IRM:70-73; IRM:42 | §8.4, §9 |
| FW-12 | E2 and E9 have no registered Phase 1 result; E4 is NOT EVALUABLE; the data they need is described at the pointer | SYN:211-222 | §8.4, §9 |
| FW-13 | Why do both models lose to hold-last at one reading ahead, and why are leave-one-session-out rules (a) and (b) not met? | SYN:96; BRM:65; FRM:194-195 | §8.4, §9 |
| FW-14 | How much of the error is quantisation: NOT DECIDABLE | RDG:112 | §8.4, §9 |
| FW-15 | Receiver logs of later sessions not analysed for synchronization; a rule must be registered first | MAP:272; MAP:276 | §8.1 |
| FW-16 | Ditto-to-InfluxDB hop not measured; whether `pi_0` events reach InfluxDB and Grafana is UNKNOWN | SES:323; MAP:176 | §4, §5.2, §8.1 |
| FW-17 | Versions of Ditto, Mosquitto, Telegraf and the Helm chart UNKNOWN | MAP:240 | §5.4 |
| FW-18 | Why the link timed out in the dry-run outage, and why the soft-limit-occurred flag was set after the shakedown session | RUNS:114; SES:84 | §8.1, §9 |
| FW-19 | No wired network condition recorded | SES:193 | §5.2, §7.1, §9 |
| FW-20 | No definition of "synchronization" decided for the report; no purpose chosen for the twin | SDP:11-13; SDP:17; SDP:99-122 | §2, §5.3 |
| FW-21 | Chart of actual and predicted traces: MISSING; making one is a new computation and needs the student's decision | MAP:115; UPD section D | §8.3 |
| FW-22 | No accuracy check of the measured features against an independent reference | MAP:75 | §5.1, §9 |
| FW-23 | No electrical-draw measurement exists on this board | SYN:3 | §5.1, §9 |
| FW-24 | Test suite count after the fits tool: UNKNOWN; the last count is of 2026-12-04; not re-run | FRZ:26; UPD U-2 | §5.4 |
| FW-25 | Times of the student's before and after readings of the sitting; which program files and which table the student's "equal" refers to; receiver against logger CPU not compared | SYN:270; SYN:271; SYN:273 | §7.1 |
| FW-26 | One board, one room, one sensor; a generator of the same kind as the first run; the leave-one-session-out scheme is held out by construction, not blind | BRM:87-88; FRM:274; PRE:216 | §9 |
| FW-27 | Live Ditto Thing's exact feature list UNKNOWN; README predates the Pi work | MAP:67; MAP:249; MAP:351 | §4 |
| FW-28 | Model tools' code not read line by line | MAP:91 | §6.3 |
| FW-29 | Main goal sentence and contributions not written in any note | MAP:46; MAP:48 | §2 |
| FW-30 | Report logistics UNKNOWN until the professor replies: time of day on 15 Dec, page limit, file format, citation style, submission method | professor, 8 Dec (user-supplied) | all sections, §11 |
| FW-31 | Phase 2 (real applications, application specs): optional exploration after 15 Dec; not part of the report and not planned here | PTWO:1; professor, 8 Dec (user-supplied) | §9 only |
