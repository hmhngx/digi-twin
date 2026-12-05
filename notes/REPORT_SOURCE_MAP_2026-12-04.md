# Report source map (prepared 2026-12-04)

**Inputs for the written report due Wednesday 2026-12-16. This note contains no report prose.** Every claim below traces to a repository file and line, to a command whose output I recomputed on 2026-12-04, or to a web page I opened on 2026-12-04 (Part E). A gap is marked MISSING or UNKNOWN; nothing is filled from memory. Exploratory wording throughout: "in these recorded sessions". No electrical-draw measurement exists on a Pi 3 B+; every quantity here is CPU %, memory %, temperature, a clock value or a time.

**Companion file:** `notes/REPORT_ARCHITECTURE_DIAGRAM_2026-12-04.mmd` (Mermaid; every box and arrow carries an id of Part B).

## How to read this note

| Mark | Meaning |
|---|---|
| `path:line` | Read in the repository on 2026-12-04. Ranges are inclusive. A line number in a note is a line of that note as it stands now. |
| EXISTS | The repository holds what the report needs, with the cited evidence. |
| PARTIAL | Something exists but not all of what the section needs; the last column says what. |
| MISSING | Nothing in the repository supports it. |
| UNKNOWN | No file states it, or only an unverified statement does. |
| [recomputed] | I ran a read-only command on 2026-12-04; the command is named where used. |
| **Code wins** | Where a design note and the code disagree, both are reported and the code decides what the system does (the README says the same, `README.md:438`). |

**Not done by this work:** nothing was run on the Pi, no SSH, no cluster call, no Ditto/Influx/Grafana request; no scorer or evaluation script was run as a program; `notes/_pi_runs/` was listed and not opened; the environment file was not read; no existing file was edited.

## Pre-flight record (2026-12-04)

| Check | Result |
|---|---|
| `git status -sb` [recomputed] | `master...origin/master [ahead 9]` (re-checked later); the 12 untracked notes (the list given in the task), plus this new file once written, and nothing else |
| HEAD [recomputed, re-checked later on 2026-12-04] | `cb52d73` (`git log --oneline -4`: cb52d73, 95b1aaa, 7156598, 4b0bdb8); 110 commits. A first draft of this table said 95b1aaa and ahead 8; the later recomputation shows cb52d73 and ahead 9, so that first line was wrong or out of date |
| 12 frozen hashes of `notes/PI_BLIND_SESSION_FREEZE_2026-12-04.md:9-20`, CRLF replaced by LF [recomputed] | all 12 MATCH |

---

## 1 Abstract

| Fact or claim needed | Evidence (file:line) | Status | What is missing |
|---|---|---|---|
| What the system is: one real node (`node_0`) plus synthetic nodes on the OpenTwins stack, and a separate Raspberry Pi 3 B+ twin `pi_0` | `README.md:11-18`; `twin/pi_receiver.py:38-40`; `scripts/setup_pi_type.py:32,35-51` | EXISTS | README predates the Pi work (see B-X3); the Pi path is only in code and spec |
| Headline sync result in these recorded sessions (delivery, gaps, latency distribution) | `notes/PI_SESSION1_RESULTS_2026-10-27.md:298-336`; `notes/PI_RUNS_2026-10-12_DRYRUN_AND_LIVE.md:33-47,57-63` | EXISTS | Silence-detection measures M1-M3 NOT SCORED (`PI_SESSION1_RESULTS_2026-10-27.md:92,117`); blind session of 6 Dec not yet run |
| Headline prediction result: at one step both models lose to hold-last in all 3 sessions | `notes/PI_NEXT_VALUE_EVAL_RESULTS_2026-11-20.md:50-66` | EXISTS | Exploratory; no session is blind (`:38`) |
| Interval-curve result (QI-1 to QI-5) | `notes/PI_INTERVAL_CURVE_RESULTS_2026-12-04.md:47-73` | EXISTS | Same limits (`:29-45`) |
| Blind-session result | `notes/PI_PHASE1_PREREG_2026-12-04.md:107-199` (rules only) | MISSING | The session is planned for Sun 2026-12-06 (`notes/PI_BLIND_SESSION_FREEZE_2026-12-04.md:3`); nothing is scored yet |

## 2 Introduction

| Fact or claim needed | Evidence | Status | What is missing |
|---|---|---|---|
| Motivation: a twin that mirrors a physical machine and answers a question about it | `scripts/ask_pi_twin.py:3-5,12-13` (the professor's question as quoted there); `notes/PURPOSE_BRIEF_2026-10-21.md:5-14,44` (untracked, readable) | PARTIAL | No chosen purpose recorded: `notes/SYNC_DEFINITION_AND_PURPOSE_2026-10-15.md:17` says none has been chosen; `notes/PURPOSE_BRIEF_2026-10-21.md` lists candidates |
| Main goal | `notes/PI_PHASE1_COMPLETION_PLAN_2026-12-01.md:9-11` (Phase 1 completion path) | PARTIAL | I found no one-sentence goal agreed with the professor in the files I read; whether the professor's email arrived is UNKNOWN (`PI_PHASE1_COMPLETION_PLAN_2026-12-01.md:527`) |
| Research questions | Registered analysis questions: `notes/PI_PHASE1_PREREG_2026-12-04.md:34-73` (QI-1 to QI-5), `:107-199` (QW-1, QW-2); question names Q-INTERVAL and Q-WHY at `PI_PHASE1_COMPLETION_PLAN_2026-12-01.md:11` | PARTIAL | These are analysis cards, not worded as report research questions; no note words the questions for the report |
| Contributions | Tools and process: pre-registrations, frozen scorers, tests (`notes/PI_BLIND_SESSION_FREEZE_2026-12-04.md:5-26`) | PARTIAL | No note states contributions as such; a negative result (models do not beat hold-last at one step) is recorded at `PI_NEXT_VALUE_EVAL_RESULTS_2026-11-20.md:63-66` |

## 3 Background and Related Work

| Fact or claim needed | Evidence | Status | What is missing |
|---|---|---|---|
| What a digital twin is (model / shadow / twin by direction of automated data flow) and how this repo classifies its nodes | `README.md:11-18`; `twin/README.md:53`; source paper in Part E (E3) | EXISTS | The classification of `pi_0` itself is not written in the README; from code the flow is one-way Pi to twin (B-F3, B-F10) |
| Where digital twins apply | Study of a healthcare digital-twin paper: `notes/PAPER_AND_APP_STUDY_2026-09-25.md:33-41`; survey in Part E (E4) | PARTIAL | No survey note of applications beyond this; E4 is a candidate only |
| The platform: Eclipse Ditto, OpenTwins | `README.md:3-9,467`; Part E (E2, E5, E6) | PARTIAL | Citable platform text: opened pages only (Part E); the deployed Ditto/Mosquitto/Telegraf/chart versions are UNKNOWN (B-T9) |
| Relevant research on thermal modelling and prediction for small boards | `notes/PI_TEMP_PREDICTION_RESEARCH_2026-11-14.md:20-39` (source list S1-S20); `notes/PI_TEMP_ACCURACY_RESEARCH_2026-11-20.md:17-25` (R1-R9); Part E (E10-E12) | PARTIAL | Those notes' sources were read by a fetch tool, not all re-opened; only the entries of Part E are verified. No peer-reviewed paper on a Pi 3 B+ thermal model was found (Part E note) |
| Raspberry Pi temperature limits and throttling | `notes/PI_TELEMETRY_SPEC_2026-10-11.md:268-273`; re-opened 2026-12-04 in Part E (E7-E9) | EXISTS | The plan note says the Raspberry Pi pages disagree on 60 or 70 C (`PI_PHASE1_COMPLETION_PLAN_2026-12-01.md:13`); the pages I opened on 2026-12-04 (E7, E8) state a default of 60 and a settable maximum of 70, and I did not find a contradiction between them. Whether the soft limit acts on this board is not established: bit 19 ("soft limit has occurred") was read as set after Session 1 while the highest sampled temperature was 59.610 C, and the logs do not show when (`PI_SESSION1_RESULTS_2026-10-27.md:84`) |

## 4 Digital Twin Architecture and Design

| Fact or claim needed | Evidence | Status | What is missing |
|---|---|---|---|
| Full system architecture of the Pi path (Pi, receiver, Ditto Thing, monitor) | Part B (B-C1 to B-C13, B-F1 to B-F12); `notes/PI_TELEMETRY_SPEC_2026-10-11.md:14-30` (ASCII diagram) | EXISTS | Spec diagram shows Pi, receiver and Ditto only; the onward Ditto-to-Influx hop for `pi_0` is UNKNOWN (B-F6) |
| Architecture of the node path (publisher, aggregator, detector, Ditto, MQTT, Telegraf, Influx, Grafana) | `README.md:64-87` (Mermaid), `:162-171` | EXISTS | README diagram has no Pi path |
| Diagram of the as-built system | `notes/REPORT_ARCHITECTURE_DIAGRAM_2026-12-04.mmd` (new) | EXISTS (new file) | Boxes marked UNKNOWN are dashed in it |
| Type and Thing model (`PiType`, `pi_0`, five features, outside the rack tree) | `scripts/setup_pi_type.py:35-72`, `:9`; `twin/pi_receiver.py:38-40` | EXISTS | Whether the live cluster holds exactly these is UNKNOWN (not queried; `notes/PI_PREDICTION_TO_TWIN_DESIGN_2026-11-08.md:49` asks a human to check) |
| Design decisions and trust boundaries (Pi never talks to Ditto; plain HTTP; bearer credential) | `notes/PI_TELEMETRY_SPEC_2026-10-11.md:27-30,228-235`; `twin/pi_receiver.py:1-13` | EXISTS | TLS not supported by design (`pi/pi_sender.py:601-602`) |
| Node-twin tree (cluster, 2 racks, 10 nodes) | `README.md:93-133`; `twin/config.py:34-44` | EXISTS | |

## 5 Digital Twin Implementation

| Fact or claim needed | Evidence | Status | What is missing |
|---|---|---|---|
| Data collection and monitoring of system parameters on the Pi (four features, formulas, ranges) | `pi/pi_sender.py:40-44,69-155`; `twin/pi_protocol.py:31-52,134-205`; `notes/PI_TELEMETRY_SPEC_2026-10-11.md:154-169` | EXISTS | Accuracy against an independent reference: only an exploratory parser shakedown exists (`PI_SESSION1_RESULTS_2026-10-27.md:348`, marked do-not-quote); no accuracy claim is available |
| Communication between physical and virtual entity (wire protocol, endpoints, codes) | B-P1 to B-P12; `notes/PI_TELEMETRY_SPEC_2026-10-11.md:40-102` | EXISTS | Behaviour over a wired link not recorded (`PI_SESSION1_RESULTS_2026-10-27.md:193`) |
| Direction of the flow (one-way) | `twin/pi_receiver.py:238-244` (replies carry status fields only); `pi/pi_sender.py:498-507` (the sender only reads `status` and `ditto`) | EXISTS | Derived from code reading; no note states "digital shadow" for `pi_0` |
| Synchronization mechanism (session/seq ordering, per-measurement timestamps, four-timestamp clock probe, NTP flag, `link` freshness marker, staleness monitor) | B-P6 to B-P12, B-S1 to B-S9 | EXISTS | The sync definition for the report: `notes/SYNC_DEFINITION_AND_PURPOSE_2026-10-15.md:11-13,99-122` found none in the repo and lists candidates; no decision recorded |
| Silence/staleness detection on the twin side | `twin/pi_staleness.py:29-51,154-203`; `notes/PI_STALENESS_MONITOR_2026-10-16.md:9-22` | PARTIAL | Never run against a live twin with live Pi traffic (`twin/pi_staleness.py:51-52`; `PI_STALENESS_MONITOR_2026-10-16.md:63-64`) |
| Software tools and technologies | B-T1 to B-T10 | PARTIAL | Ditto, Mosquitto, Telegraf, Helm chart versions UNKNOWN |
| Tests of the implementation | `notes/PI_BLIND_SESSION_FREEZE_2026-12-04.md:26` (2632 passed, 20 skipped, 451 subtests on 2026-12-04); 49 files in `tests/` [recomputed, `ls tests`] | EXISTS | The count is as stated by the note; I did not re-run the suite |

## 6 Temperature Prediction Model

| Fact or claim needed | Evidence | Status | What is missing |
|---|---|---|---|
| Parameters used (inputs): CPU %, current temperature; memory tested and not identified; no clock/governor | `notes/PI_MODEL_V0_FREEZE_2026-11-08.md:9-18,56-57`; v1 memory-term rule `notes/PI_MODEL_V1_DESIGN_2026-11-14.md:87` | EXISTS | |
| Model v0 form and values (first-order: dT/dt = (Tss - T)/tau, Tss = a + b*cpu; a 52.843, b 0.16036, tau 20 s) | `PI_MODEL_V0_FREEZE_2026-11-08.md:9-19`; frozen JSON hash `notes/PI_BLIND_SESSION_FREEZE_2026-12-04.md:19` | EXISTS | Fitted on run 1 only; envelope: 47.774 to 70.908 C (`PI_MODEL_V0_FREEZE_2026-11-08.md:38`) |
| Model v1 candidate C1 (a 52.159, b 0.2261, tau 60 s) and how it was chosen | `PI_NEXT_VALUE_EVAL_RESULTS_2026-11-20.md:25-28`; design: candidates `PI_MODEL_V1_DESIGN_2026-11-14.md:28`, fitting `:45`, cross-validation `:55`, metrics `:63`, selection rule `:78` | EXISTS | The v1 selection output file itself (`notes/PI_MODEL_V1_CANDIDATE_2026-11-14.json`, hash at `PI_BLIND_SESSION_FREEZE_2026-12-04.md:20`) was hash-checked, not read here |
| Data collection method for training and test (stimulus schedule, sender, receiver log, sensor step 0.538 C) | `notes/PI_PREDICTION_RESULTS_2026-10-30.md:47-100` (run facts); `PI_MODEL_V0_FREEZE_2026-11-08.md:21-30,36-47`; `PI_INTERVAL_CURVE_RESULTS_2026-12-04.md:41` | EXISTS | One Pi, one phone-hotspot link (`PI_MODEL_V0_FREEZE_2026-11-08.md:58`) |
| Prediction algorithm and training procedure | Tools: `scripts/fit_pi_thermal_formula.py` (v0; named at `PI_MODEL_V0_FREEZE_2026-11-08.md:28`), `scripts/fit_pi_temp_model_v1.py`; run-once rule `PI_MODEL_V1_DESIGN_2026-11-14.md:114` | PARTIAL | I did not read the tools' code line by line; the notes describe them |
| Integration of the model with the digital twin | The only predictor inside `twin/` is the node extrapolation `twin/predictor.py:1-20` (log-only; `twin/failure_detector.py:171-178`). The Pi model lives offline: `scripts/ask_pi_twin.py:3-10,18-28` (reads the receiver log, frozen v0). Writing a prediction into Ditto is a design only: `notes/PI_PREDICTION_TO_TWIN_DESIGN_2026-11-08.md:3,29-43`. No reference to the model files in `twin/` or `pi/` [recomputed: Grep for the model file names, 0 matches] | **PARTIAL (offline only; MISSING inside the twin)** | The model is not wired into `twin/` or `pi/`; the writer script of option B does not exist (`PI_PREDICTION_TO_TWIN_DESIGN_2026-11-08.md:3`). The word "integrated" in the report would need this stated |
| The model's status | `PI_NEXT_VALUE_EVAL_RESULTS_2026-11-20.md:63-66`; `PI_ERROR_DIAGNOSIS_RESULTS_2026-11-20.md:8-22` | EXISTS | Both models NOT SATISFACTORY against hold-last at one step in all 3 sessions |

## 7 Experimental Setup and Evaluation

| Fact or claim needed | Evidence | Status | What is missing |
|---|---|---|---|
| The real testbed: Raspberry Pi 3 Model B Plus Rev 1.3, aarch64, Debian 13 kernel 6.18.50+rpt-rpi-v8, Python 3.13.5, 926764 kB memory, thermal zone `cpu-thermal`, no hardware clock, idle 600000 kHz | `notes/PI_TELEMETRY_SPEC_2026-10-11.md:34`; `scripts/setup_pi_type.py:32` | EXISTS | Four cores is from the board spec, not read from the device (`:36`) |
| Network and conditions | Phone hotspot (`PI_TELEMETRY_SPEC_2026-10-11.md:38,277`; typed by the student at `PI_SESSION1_RESULTS_2026-10-27.md:15`) | PARTIAL | No wired condition; hotspot name not recorded (by design) |
| Laptop side | Python 3.12.10 venv, Windows 11 (`README.md:7`; spec `:30`) | EXISTS | |
| Cooling, case, ambient temperature | Not read: no room thermometer (`PI_PHASE1_COMPLETION_PLAN_2026-12-01.md:531`); heat-sink/case not described in the lines read | MISSING | Ambient is NOT TESTABLE per the plan |
| Experimental scenarios: run 1 (4 CPU holds of 90 s near 25/50/75/98 %, two repeats) | `PI_MODEL_V0_FREEZE_2026-11-08.md:39-40,44`; `PI_PREDICTION_RESULTS_2026-10-30.md:47` | EXISTS | |
| Scenarios: shakedown (Session 1), application-level session (Monday), Saturday trial set | `PI_SESSION1_RESULTS_2026-10-27.md:137-155`; `notes/PI_APPS_SESSION_RESULTS_2026-11-09.md:7-18`; `PI_NEXT_VALUE_EVAL_RESULTS_2026-11-20.md:30-36` (roles); `notes/PI_PROC_TRIALS_REPORT_2026-11-15.md` (untracked, readable) | EXISTS | Session 1 departed from its plan: the logger started 3:50 late and the stimulus 15:30 early, 40.086 s after the logger start (`PI_SESSION1_RESULTS_2026-10-27.md:141-151`) |
| Blind session (19 phases, 3835 s) and its frozen scorer and runbook | `PI_BLIND_SESSION_FREEZE_2026-12-04.md:16-17`; `PI_PHASE1_PREREG_2026-12-04.md:107-199` | EXISTS (design); data MISSING | Sitting is Sun 2026-12-06; the Pi loan end of Fri 18 Dec is the user's word and unverified (`PI_PHASE1_COMPLETION_PLAN_2026-12-01.md:530`) |
| Evaluation method (hold-last baseline, strata, registered rules, bootstrap by block) | `PI_NEXT_VALUE_EVAL_RESULTS_2026-11-20.md:50-61`; `PI_INTERVAL_CURVE_RESULTS_2026-12-04.md:5-45` | EXISTS | |

## 8 Results and Discussion

| Fact or claim needed | Evidence | Status | What is missing |
|---|---|---|---|
| Synchronization performance | Part D | PARTIAL | See Part D |
| Temperature prediction accuracy (one step) | `PI_NEXT_VALUE_EVAL_RESULTS_2026-11-20.md:50-66`; one-step tables by model `:96-167` (run 1), `:391-462` (Monday), `:672-743` (Saturday) | EXISTS | Exploratory; no blind data yet |
| Accuracy by interval | `notes/PI_ACCURACY_BY_INTERVAL_2026-11-29.md:1-24`; `PI_INTERVAL_CURVE_RESULTS_2026-12-04.md:47-73` | EXISTS | QI-5 NOT DECIDABLE (`:68-73`) |
| Comparison of actual and predicted temperatures (numbers) | `PI_INTERVAL_CURVE_RESULTS_2026-12-04.md:81-368` (tables by session) | PARTIAL | No chart of actual vs predicted traces found: `ls notes` shows only `scaling_results.png/.svg` (a Ditto scaling bench) and no file under `scripts/`, `twin/` or `pi/` mentions matplotlib [recomputed, grep] |
| Analysis and interpretation | `notes/PI_ERROR_DIAGNOSIS_RESULTS_2026-11-20.md:8-22,294`; `notes/PI_TEMP_ACCURACY_RESEARCH_2026-11-20.md:3` | PARTIAL | Classes are "consistent with / not decidable", not causes; many NOT DECIDABLE |
| Blind-session results | none yet | MISSING | After 2026-12-06 and its scoring |

## 9 Limitations and Future Work

| Fact or claim needed | Evidence | Status | What is missing |
|---|---|---|---|
| Limits of the sync evidence | `PI_SESSION1_RESULTS_2026-10-27.md:189-197`; `twin/pi_staleness.py:39-51`; `notes/PI_TELEMETRY_SPEC_2026-10-11.md:294-296` | EXISTS | |
| Limits of the model | `PI_MODEL_V0_FREEZE_2026-11-08.md:49-58`; `PI_NEXT_VALUE_EVAL_RESULTS_2026-11-20.md:38`; `PI_INTERVAL_CURVE_RESULTS_2026-12-04.md:29-45` | EXISTS | |
| Limits of the platform and the node path (single instance, SPOFs, synthetic nodes) | `README.md:412-425` | EXISTS | Dated 2026-08-25 / 09-22 |
| Prediction written into the twin: designed, not built | `PI_PREDICTION_TO_TWIN_DESIGN_2026-11-08.md:41-43,57-65` | EXISTS | |
| Future work (Phase 2: real applications, application specs) | `notes/PI_TWIN_PHASE2_PLAN_2026-11-17.md:1-18`; `PI_PHASE1_COMPLETION_PLAN_2026-12-01.md:329`; decision D-6 (O2-O4 out of scope) `:529` | PARTIAL | Whether Phase 2 appears in the report depends on the professor's requirements (`:18`) |

## 10 Conclusion

| Fact or claim needed | Evidence | Status | What is missing |
|---|---|---|---|
| Conclusions follow from section 8 | none yet | MISSING | Depends on the blind session and the professor's required scope; nothing to cite today |

## 11 References

See Part E (14 candidates, 12 VERIFIED by the rule stated there, 2 UNVERIFIED).

## Appendix: How AI was used in this work

See Part F (facts only; the appendix is not written here).

---

# Part B. As-built facts (sections 4 and 5)

Read from the code at HEAD `95b1aaa`. Each fact has an id used by the diagram. Where the code does not say, the entry is UNKNOWN. Credentials, addresses and the namespace string are not written here; the settings are named by file and line.

## B.1 Components

| Id | Component | Evidence |
|---|---|---|
| B-C1 | Raspberry Pi 3 Model B Plus Rev 1.3 (the physical entity); runs Python 3.13.5, Debian 13 | `scripts/setup_pi_type.py:32`; `notes/PI_TELEMETRY_SPEC_2026-10-11.md:34` |
| B-C2 | `pi/pi_sender.py`: measures and POSTs JSON; standard library only; holds the shared secret, no Ditto credential | `pi/pi_sender.py:2-4,40-44`; `twin/pi_receiver.py:3-5` |
| B-C3 | `twin/pi_protocol.py`: wire format, parsers, offset math, shared by sender and receiver | `twin/pi_protocol.py:1-14` |
| B-C4 | `twin/pi_receiver.py`: HTTP listener on the laptop (default port 8765, `--bind` required); validates, orders, de-duplicates, PATCHes Ditto, writes the JSONL run log | `twin/pi_receiver.py:42,508-518,129-260` |
| B-C5 | Eclipse Ditto Thing `<namespace>:pi_0` of Type `<namespace>:PiType`, five features (`cpu_utilization`, `memory_utilization`, `cpu_temperature_c`, `cpu_frequency_khz`, `link`), not linked under any rack | `twin/pi_receiver.py:38-40`; `scripts/setup_pi_type.py:35-55,9` |
| B-C6 | Ditto HTTP reached through a port-forward on the laptop (default port 8081); Extended API on 8080 | `twin/config.py:12-13`; `README.md:228-229` |
| B-C7 | Minikube + Helm release `opentwins`: Ditto, Extended API, Mosquitto, Telegraf, InfluxDB v2, Grafana | `README.md:5,89` |
| B-C8 | `twin/pi_staleness.py`: read-only monitor of `pi_0` (GET only) | `twin/pi_staleness.py:14-21` |
| B-C9 | Pi-side local instruments (no network): `pi/reference_logger.py` (independent raw reader), `pi/stimulus.py` (CPU and memory load generator), `pi/proc_sampler.py` + `pi/proc_logger.py` (per-process sampler), `pi/run_apps.py`, `pi/run_trials.py` (program runners) | `pi/reference_logger.py:2-9`; `pi/stimulus.py:2-18`; `pi/proc_logger.py:2-9`; `pi/run_apps.py:2-12`; `pi/run_trials.py:2-9` |
| B-C10 | Node path on the laptop: `twin/publisher.py` (`node_0` real host telemetry, `node_1..9` synthetic), `twin/aggregator.py`, `twin/failure_detector.py`, `twin/predictor.py` | `twin/publisher.py:4-14`; `twin/aggregator.py:1-6`; `twin/failure_detector.py:1-30`; `twin/predictor.py:1-20` |
| B-C11 | Offline analysis and scoring tools in `scripts/` (not part of the running twin): `analyze_pi_run.py`, `score_pi_*`, `eval_pi_*`, `ask_pi_twin.py` | `scripts/analyze_pi_run.py:1-12`; `scripts/eval_pi_next_value.py:2-24`; `scripts/ask_pi_twin.py:2-16` |
| B-C12 | Grafana dashboard JSON (4 panels: per-node CPU, per-rack CPU, cluster CPU, node table; each is a Flux query on measurement `mqtt_consumer`, [recomputed, JSON parsed]); every panel filters on `node_`, `rack_` or `main_cluster` names; no panel reads `pi_0` | `grafana/dashboard.json:62,104,146,220`; `notes/PI_TELEMETRY_SPEC_2026-10-11.md:213`; 0 matches for `pi_0` or `cpu_temperature` in the file [recomputed, grep] |
| B-C13 | Local run logs and monitor outputs, git-ignored (`notes/_*`) | `.gitignore:13` [recomputed, `git check-ignore -v`]; `twin/pi_receiver.py:76-79`; `twin/pi_staleness.py:83-84` |

## B.2 Data flow, Pi to twin and onward

| Id | Step | Evidence |
|---|---|---|
| B-F1 | Sender reads `/proc/stat` (two reads for CPU), `/proc/meminfo`, thermal zone 0 type and temperature, cpu0 `scaling_cur_freq` | `pi/pi_sender.py:40-44,97-155` |
| B-F2 | Every 3.0 s by default the sender builds one message and POSTs it to `/v1/telemetry` over plain HTTP with a bearer credential in the `Authorization` header | `pi/pi_sender.py:46,344-359,475-511,580-593` |
| B-F3 | Receiver checks method/path, authorization, length, size, content type, then parses and validates; replies 200 with the outcome; the reply carries status fields only (no command) | `twin/pi_receiver.py:439-474,238-244` |
| B-F4 | Receiver classifies by (session id, seq): applied / duplicate / stale / stale_session; only `applied` is sent on | `twin/pi_receiver.py:177-201,203-216` |
| B-F5 | Receiver PATCHes `/api/2/things/<pi_0>/features` with `application/merge-patch+json`, one request per applied message, 3.0 s timeout; unless `--dry-run` | `twin/pi_receiver.py:43,85-108,249-260,511-512` |
| B-F6 | Ditto to Mosquitto to Telegraf to InfluxDB to Grafana is the platform path for the node twins (connection target, topic template, `json_v2`, flush every 10 s, org/bucket/measurement). Whether `pi_0` events travel it: UNKNOWN (not checked) | `README.md:162-171`; `notes/PI_RUNS_2026-10-12_DRYRUN_AND_LIVE.md:133`; `notes/PI_TELEMETRY_SPEC_2026-10-11.md:213,296` |
| B-F7 | Receiver appends one JSONL record per sample (status, times, measurements, probes with offset and delay) | `twin/pi_receiver.py:58-79,222-236` |
| B-F8 | Clock probe: sender POSTs `/v1/probe` (t1), receiver answers t2 and t3, sender stamps t4; completed probes ride in the next telemetry message (at most 8) | `pi/pi_sender.py:361-385,436-456`; `twin/pi_receiver.py:169-171,465-469`; `twin/pi_protocol.py:28,226-235` |
| B-F9 | Monitor: one GET of `pi_0` per poll, classifies, prints and logs state transitions | `twin/pi_staleness.py:209-227,237-284` |
| B-F10 | Direction: Pi to twin only. No code path sends an instruction from the twin to the Pi | `twin/pi_receiver.py:238-244`; `pi/pi_sender.py:498-507` (derived from reading; no counter-example found) |
| B-F11 | Node path: publisher PATCHes node features; aggregator GETs node values and PATCHes racks, then cluster from racks only; failure detector GETs nodes and logs predictions (log-only: the predicted values go to a local state file, never to Ditto; no PATCH, `twin/failure_detector.py:20-27` is quoted in `notes/PI_PREDICTION_TO_TWIN_DESIGN_2026-11-08.md:11`) | `twin/publisher.py:156-190`; `twin/aggregator.py:27-107`; `twin/failure_detector.py:79-92,171-200` |
| B-F12 | Prediction path: offline only. `scripts/ask_pi_twin.py` reads the newest sample of a receiver log and frozen model v0 and prints a verdict; no write to Ditto | `scripts/ask_pi_twin.py:3-5,18-23,25-28`; `notes/PI_PREDICTION_TO_TWIN_DESIGN_2026-11-08.md:3,11` |

## B.3 Message fields

| Id | Field | Evidence |
|---|---|---|
| B-M1 | Telemetry message: `v` (must be 1), `session_id` (`[A-Za-z0-9_-]{8,64}`; random 8-byte hex per sender start), `seq` (integer, +1 per cycle even when a send fails), `sent_at_ms`, `ntp_synchronized` (true / false / null), `measurements`, `probes` | `twin/pi_protocol.py:24,57,299-343`; `pi/pi_sender.py:478-487,622` |
| B-M2 | Each measurement: `value`, `measured_at_ms`; `window_ms` for `cpu_utilization` only | `twin/pi_protocol.py:282-296`; `pi/pi_sender.py:124-128` |
| B-M3 | Features and units: `cpu_utilization` percent, `memory_utilization` percent, `cpu_temperature_c` degrees Celsius, `cpu_frequency_khz` kilohertz | `twin/pi_protocol.py:31-43` |
| B-M4 | Sanity ranges (not Pi limits): percent 0-100, temperature -50 to 150, frequency upper bound 10 000 000 kHz (the lower bound was not read) | `twin/pi_protocol.py:45-52` |
| B-M5 | Probe: `t1`..`t4` integers; at most 8 per message | `twin/pi_protocol.py:264-279,317-324` |
| B-M6 | Reply to telemetry: `v`, `status`, `received_at_ms`, `ditto` (`ok` / `failed` / `skipped` / `disabled`), `rejected_features` | `twin/pi_receiver.py:238-244,207,213,249-260` |
| B-M7 | Ditto body: each accepted feature as `{"properties": {"value": v}}`, plus `link` with `session_id`, `last_seq`, `last_received_epoch_ms` (receiver clock) | `twin/pi_receiver.py:99-108` |
| B-M8 | Definitions: CPU busy = total - idle - iowait over a delta of two `/proc/stat` reads; memory = 100*(MemTotal-MemAvailable)/MemTotal; temperature from the thermal zone only if its type reads `cpu-thermal`; an unusable read is omitted, never zeroed | `twin/pi_protocol.py:55,134-205,9-13` |

## B.4 Protocol

| Id | Fact | Evidence |
|---|---|---|
| B-P1 | HTTP/1.0 style, one request per connection, JSON bodies | `twin/pi_receiver.py:336`; `twin/pi_protocol.py:25-26` |
| B-P2 | Authentication: `Authorization: Bearer <shared secret>`, compared with `hmac.compare_digest`; secret read from an environment variable on both ends, at least 16 printable characters, never printed | `twin/pi_receiver.py:415-418,51,46,527-532`; `pi/pi_sender.py:47,610-616` |
| B-P3 | Limits: body at most 8192 bytes; 64 concurrent connections; whole request within 10 s | `twin/pi_protocol.py:27`; `twin/pi_receiver.py:48-49,448` |
| B-P4 | Status codes in code: 400, 401, 404, 405, 411, 413, 415, 500 | `twin/pi_receiver.py:442,444,447,449,452,462,473,405,435` |
| B-P5 | TLS is not supported (the sender refuses `https://`); a warning is printed when binding to all interfaces | `pi/pi_sender.py:601-602`; `twin/pi_receiver.py:520-524` |
| B-P6 | Ordering and de-duplication per (session, seq): last 1024 seq values per session, 16 sessions remembered, state in memory only | `twin/pi_receiver.py:44-45,114-127,177-201` |
| B-P7 | Omitted is not fresh: failed measurements are left out of the message and of the Ditto body | `twin/pi_protocol.py:9-13`; `pi/pi_sender.py:70-72` |
| B-P8 | Clock model: epoch UTC milliseconds; offset = ((t2 - t1) + (t3 - t4)) / 2, delay = (t4 - t1) - (t3 - t2); offset error bounded by delay/2 | `twin/pi_protocol.py:226-235` |
| B-P9 | Probe schedule defaults: burst of 5 at start, then every 60 s | `pi/pi_sender.py:590-591` |
| B-P10 | NTP flag: read in-process through `adjtimex` (judged by the 16 s maximum-error rule), at most every 60 s, with `timedatectl` only as a start and end cross-check | `pi/pi_sender.py:48-49,244-266,297-327` |
| B-P11 | A sender whose request is answered 401 exits non-zero | `pi/pi_sender.py:442-443,493-494,646-648` |
| B-P12 | Receiver `--dry-run` accepts and logs without any Ditto request | `twin/pi_receiver.py:211-213,511-512` |

## B.5 Staleness and silence detection

| Id | Fact | Evidence |
|---|---|---|
| B-S1 | The only freshness marker in Ditto is the `link` feature written with each applied message | `twin/pi_staleness.py:7-12`; `twin/pi_receiver.py:99-108` |
| B-S2 | Rule: STALE when `now - link.last_received_epoch_ms` is strictly greater than the tolerance; both stamps are on the laptop clock | `twin/pi_staleness.py:192-197,23-28` |
| B-S3 | Tolerance default = `FAILURE_TOLERANCE_SEC` = 9 s; poll interval 1.0 s; GET timeout 3.0 s | `twin/config.py:25`; `twin/pi_staleness.py:79-81,365-368` |
| B-S4 | Six states in precedence: UNKNOWN, NO_LINK, CLOCK_ANOMALY, STALE, INCOMPLETE, SYNCHRONIZED | `twin/pi_staleness.py:29-37,159-203` |
| B-S5 | Read-only: GET only; prints and logs transitions only; local files `notes/_pi_staleness_state.json` and `notes/_pi_staleness_transitions.jsonl` | `twin/pi_staleness.py:14-21,83-84,265-284` |
| B-S6 | Stated limits: a stopped Pi and a dead receiver look the same; one stale feature among fresh ones cannot be seen; current-session values not verified; worst-case flag latency is tolerance + interval + GET time (arithmetic, not measured); Ditto unreachable is UNKNOWN; tested only against fakes and recorded logs | `twin/pi_staleness.py:39-51` |
| B-S7 | `failure_detector.py` does not cover `pi_0`: it loops over `NODE_IDS`; a successful GET refreshes liveness for an unpaused node, so a silent publisher is not marked failed | `twin/failure_detector.py:124,148`; `twin/config.py:40`; `twin/README.md:69` |
| B-S8 | Flag latency measured on a live twin: UNKNOWN (no run) | `twin/pi_staleness.py:51-52`; `notes/PI_STALENESS_MONITOR_2026-10-16.md:63-64` |
| B-S9 | Node path: `FAILED` after 9 s without a successful poll of a paused node; prediction is log-only | `twin/failure_detector.py:164-178`; `twin/config.py:25` |

## B.6 Software tools and technologies (versions only where a file states them)

| Id | Item | Evidence |
|---|---|---|
| B-T1 | Python 3.12.10 on the laptop; Python 3.13.5 on the Pi; Pi-side code written for Python 3.9 syntax | `README.md:7`; `notes/PI_TELEMETRY_SPEC_2026-10-11.md:30,34`; `twin/pi_protocol.py:5` |
| B-T2 | `psutil==7.2.2` (pinned; `node_0` host telemetry); `requests>=2.31.0`, `python-dotenv>=1.0.0`, `paho-mqtt>=2.0.0`, `influxdb-client>=1.40.0`, `matplotlib>=3.8.0` (lower bounds) | `requirements.txt:1-6` |
| B-T3 | Pi side uses the standard library only | `pi/pi_sender.py:3-4`; `twin/pi_protocol.py:5-6` |
| B-T4 | Minikube v1.38.1, docker driver, Windows 11 (as of 2026-08-25) | `README.md:7` |
| B-T5 | Grafana 12.3.0 and InfluxDB v2.7.4 (observed 2026-08-25) | `README.md:230-231` |
| B-T6 | Telegraf: MQTT consumer on `opentwins/#`, `data_format = "json_v2"`, `flush_interval = "10s"` | `README.md:165` |
| B-T7 | Ditto Connectivity target connection to Mosquitto in-cluster; must be re-created after a cluster restart | `README.md:162-169` |
| B-T8 | Ditto access through `twin/ditto_client.py` (Basic authentication, merge-patch content type, `%3A` encoding of Thing ids) | `twin/ditto_client.py:16-48` |
| B-T9 | Versions of Eclipse Ditto, Mosquitto, Telegraf, the Helm chart: UNKNOWN (no file states them in a limited search: a version-number pattern next to the product names, run over `README.md`, `twin/`, `scripts/` and two notes, gave no match) | [recomputed, grep 2026-12-04] |
| B-T10 | Test runner: `venv\Scripts\python.exe -m pytest tests -q`; suite size as the freeze note states it (2632 passed, 20 skipped, 451 subtests on 2026-12-04; not re-run here) | `notes/PI_BLIND_SESSION_FREEZE_2026-12-04.md:26` |

## B.7 Where a design note and the code disagree (both reported; the code decides)

| Id | Note says | Code says | Which the code follows |
|---|---|---|---|
| B-X1 | `notes/PI_SYNC_DESIGN_2026-10-04.md:10-24`: a transmitter `twin/pi_transmitter.py`; transport open (HTTP / MQTT / Bluetooth); `:27` receiver imports `patch_node` from the publisher; `:33-37` recommends a new Type | `pi/pi_sender.py` and `twin/pi_receiver.py`; plain HTTP with a bearer credential; receiver calls `ditto()` and `enc()` from `twin/ditto_client.py`; new `PiType` and `pi_0` | The spec `notes/PI_TELEMETRY_SPEC_2026-10-11.md` (`:3,286-292`, section 14 lists the corrections). The design note carries a header saying it is partly superseded (`PI_SYNC_DESIGN_2026-10-04.md:1`) |
| B-X2 | `pi/pi_sender.py:14`: "It has NOT been run on the Pi yet." | Later notes record live runs: 854 messages (`notes/PI_RUNS_2026-10-12_DRYRUN_AND_LIVE.md:35-38`), 479 messages (`PI_SESSION1_RESULTS_2026-10-27.md:11-12`) | The header is stale; the sender has run (this file may not be edited: frozen set) |
| B-X3 | `README.md` repo map and topology (`:64-87,200-220`) list only the node path | `twin/pi_receiver.py`, `pi_protocol.py`, `pi_staleness.py`, `pi/`, `scripts/setup_pi_type.py` exist and are not in the README | Code; README is dated 2026-08-25 / 09-22 (`:7,13`) |
| B-X4 | Spec `:213` says dashboard panels filter on `node_` and `pi_0` would not appear | `grafana/dashboard.json:62,220` filter `node_` | Agree |
| B-X5 | Spec `:225`: detector polls `NODE_IDS` only; Pi silence by `link` and the analyzer | `twin/failure_detector.py:124`; monitor added later `twin/pi_staleness.py` | Agree; the monitor is the live check, the analyzer the offline one |
| B-X6 | `notes/PI_PREDICTION_TO_TWIN_DESIGN_2026-11-08.md:9`: Type declares five features | `scripts/setup_pi_type.py:50` | Agree |

---

# Part D. Synchronization performance evidence

Nothing is computed here. Numbers are copied from the cited notes and tagged with how the note says they were produced.

## D.1 What exists

| Id | Evidence | Where | What it shows (as stated there) | Limit |
|---|---|---|---|---|
| D-1 | Session 1, 2026-10-27, 479 messages, 1434 s | `notes/PI_SESSION1_RESULTS_2026-10-27.md:298-336` (analyzer output pasted); `:11-12` | 479 applied, 0 duplicate, 0 stale, 0 missed; Ditto acknowledgements ok 479, failed 0; longest gap 3.379 s; 0 silence episodes at 9 s | One session, phone hotspot, sender with the logger and the stimulus partly running |
| D-2 | Latency stages in Session 1 (ms) | `PI_SESSION1_RESULTS_2026-10-27.md:313-323` | age at send p50 0.0 / p95 2.0 / max 3.0; network (offset-corrected) p50 18.5 / p95 32.0; receiver-to-Ditto acknowledgement p50 114 / p95 241 / p99 774 / max 1892; end to end p50 135 / p95 265.5 / p99 967.5 / max 1926.5 | The Ditto-to-Influx hop is not measured (`:323`) |
| D-3 | Clock probes in Session 1 | `PI_SESSION1_RESULTS_2026-10-27.md:306-312` | 28 valid probes, delay p50 9.0 / p95 15.0 / max 19.0 ms; drift 25.6 ppm (indicative) | Offset error bounded by delay/2 (`twin/pi_protocol.py:226-235`) |
| D-4 | Criterion A, C of Session 1 (sender fix) | `PI_SESSION1_RESULTS_2026-10-27.md:36-61,110-119` | A PASS (0 of 479 messages above 100 ms age at send); C PASS in the first 10 minutes; B and E NOT SCORED | Plan criteria, not accuracy |
| D-5 | Live run 2026-10-13, 854 messages, 2558.8 s | `notes/PI_RUNS_2026-10-12_DRYRUN_AND_LIVE.md:33-47,57-63` | 854 of 854 applied; Ditto ok 854; longest gap 3.928 s; end-to-end p95 401.5 ms before the sender fix, 168.5 ms without 42 artifact messages | Pre-fix sender (`:65`) |
| D-6 | Dry run 2026-10-12: one outage, 6 messages, 26.619 s | `PI_RUNS_2026-10-12_DRYRUN_AND_LIVE.md:106-114` | Delivery resumed in the second the Pi's Wi-Fi re-associated; the link-timeout and re-association times are user-reported, not on disk (`:110-112`) | Cause of the link timeout UNKNOWN (`:114`) |
| D-7 | Offline replay of the staleness rule on the two real receiver logs | `notes/PI_STALENESS_MONITOR_2026-10-16.md:35-47` | Dry run: 1 STALE episode, detection delay 9.233 s (9.033 to 9.933 over ten poll phases), recovery 0.614 s; live run: 0 episodes | A replay with a simulated poll, not a live monitor (`:35`) |
| D-8 | Silence-detection measures M1 to M3 on restarts | `PI_SESSION1_RESULTS_2026-10-27.md:92,117,178-187` | **NOT SCORED** (no transitions file; no trials) | No measurement exists |
| D-9 | Receiver logs that exist in `notes/_pi_runs/` (listed, not opened) | 10 logs of 12-13 Oct, 5 of 27 Oct, 2 of 30 Oct, 2 of 2 Nov, 2 of 10 Nov [recomputed, `ls`] | Material for D.2 | No note found reporting the analyzer's output for the logs of 2 Nov and 10 Nov (`grep -l analyze_pi_run notes/*.md`, [recomputed]) |

## D.2 What could be computed read-only from existing logs (options; none chosen)

Any new number is a new measurement and needs its own pre-registered rule first (the freeze note's rules do not cover it). Costs are my estimates in effort, labelled as estimates.

| Option | Read-only input | Output | Cost (estimate) | Needs a rule first |
|---|---|---|---|---|
| R1 | `scripts/analyze_pi_run.py` on each receiver log not yet reported (2 Nov, 10 Nov, the 30 Oct run) | per-session delivery, gap, latency, clock tables | minutes to run; 1 to 2 h to review and write | yes |
| R2 | The same tool's detectability section over all receiver logs | silence episodes and longest gaps pooled by session | same as R1 | yes (threshold, pooling) |
| R3 | Replay of the staleness rule on every receiver log (the replay helper of `tests/test_pi_staleness.py`, named at `PI_STALENESS_MONITOR_2026-10-16.md:35`) | detection delay and recovery per episode | 1 to 2 h | yes |
| R4 | Clock offset and drift from probe records, per session | offset spread and drift in ppm | part of R1 | yes |
| R5 | Receiver-to-Ditto acknowledgement distribution per session | p50 / p95 / p99 | part of R1 | yes |

Not read-only (listed for completeness): M1 to M3 need sender restarts against a live monitor (a Pi sitting); the Ditto-to-Influx hop and the Grafana view need the live stack; per-feature freshness needs new instrumentation. I choose none of these options.

---

# Part E. Candidate references

**Web tools were available** (a search tool and the built-in browser pane). A candidate is **VERIFIED** only if I opened a page on 2026-12-04 and its title, authors and year match what is written here. Three adaptations, flagged so you can object:

- **VERIFIED-DOC**: a documentation page has an organisation as author and no publication year; I opened it, the title and publisher match, and the year is written as "none on page (opened 2026-12-04)".
- **VERIFIED via record**: the publisher page showed a robot check (I did not complete it), so title, authors and year were matched on a different page that holds the record (a university repository, or the Crossref record), and the page used is named.
- **UNVERIFIED**: not opened, or the opened page did not show all three.

Authors of published works are written here as citation data and nowhere else in this note. Leads that a search returned and I did not open are not listed.

| Id | Authors | Title | Venue, year | URL | Relevance | Status |
|---|---|---|---|---|---|---|
| E1 | Leonardo Micelli, Sara Montagna | Human Digital Twin for Healthcare Applications: a White Label Digital Twin Implementation | GoodIT '25 (International Conference on Information Technology for Social Good), Antwerp, 2025, pp. 90-98 | https://doi.org/10.1145/3748699.3749778 | The paper studied in `notes/PAPER_AND_APP_STUDY_2026-09-25.md:33`; a framework and proof-of-concept for twin data acquisition and standardisation | **VERIFIED**: ACM page and page 1 of the PDF (read-only copy in Downloads) show the same title, authors, venue, September 2025 conference, pages and DOI as the citation at `PAPER_AND_APP_STUDY_2026-09-25.md:33` |
| E2 | Julia Robles, Cristian Martín, Manuel Díaz | OpenTwins: An open-source framework for the development of next-gen compositional digital twins | Computers in Industry 152, 104007, 2023 | https://doi.org/10.1016/j.compind.2023.104007 (record page: https://riuma.uma.es/entities/publication/e2a086bc-4df0-407b-a1ef-b4cf108323b0) | The platform this repository builds on (`README.md:467`; `twin/predictor.py:4-7`) | **VERIFIED via record**: first pass, the University of Malaga repository page (title, three authors, date 2023-11, volume 152, article 104007); second pass, the Crossref record (https://api.crossref.org/works/10.1016/j.compind.2023.104007: same title, the three authors with first names, journal, volume 152, article 104007, 2023-11). On the second pass the repository page did not open (navigation denied or failed). The ScienceDirect page showed a robot check |
| E3 | Werner Kritzinger, Matthias Karner, Georg Traar, Jan Henjes, Wilfried Sihn | Digital Twin in manufacturing: A categorical literature review and classification | IFAC-PapersOnLine 51(11), pp. 1016-1022, 2018 | https://doi.org/10.1016/j.ifacol.2018.08.474 | Source of the model / shadow / twin split used at `README.md:13` | **VERIFIED via record**: the Crossref record (https://api.crossref.org/works/10.1016/j.ifacol.2018.08.474) gives the same title, five authors, journal, volume 51, issue 11, pages and year 2018. The ScienceDirect page showed a robot check and the Fraunhofer repository page refused automated access |
| E4 | Aidan Fuller, Zhong Fan, Charles Day, Chris Barlow | Digital Twin: Enabling Technologies, Challenges and Open Research | IEEE Access, 2020 (arXiv v5, last revised 18 Jun 2020) | https://arxiv.org/abs/1911.01276 | Survey: definition of a digital twin as data integration between a physical and a virtual machine, applications in manufacturing, healthcare and smart cities | **VERIFIED**: arXiv page shows the title, the four authors, "accepted for publication in IEEE Access", the DOI `10.1109/ACCESS.2020.2998358` and the 2020 revision. Volume and pages are not on that page and are not stated here |
| E5 | Eclipse Ditto project | What is Eclipse Ditto? (documentation, overview) | none on page (opened 2026-12-04); page offers versions up to 3.9 | https://eclipse.dev/ditto/intro-overview.html | Overview of Eclipse Ditto, the layer the receiver PATCHes over its HTTP API | **VERIFIED-DOC** (which Ditto version the cluster runs is UNKNOWN, B-T9) |
| E6 | ERTIS Research group | OpenTwins project site and repository README | none on page (opened 2026-12-04); Apache-2.0; README warning (re-read 2026-12-04): the platform is under development and its use in production environments is not recommended | https://ertis-research.github.io/opentwins/ ; https://github.com/ertis-research/opentwins | OpenTwins documentation entry point and its list of publications | **VERIFIED-DOC** |
| E7 | Raspberry Pi Ltd | Raspberry Pi computer hardware, section "Frequency management and thermal control" | none on page (opened 2026-12-04) | https://www.raspberrypi.com/documentation/computers/raspberry-pi.html | States: hard limit 85 C, Arm cores progressively throttled from 80 C to 85 C, soft limit on the 3 B+ default 60 C (clock 1.4 to 1.2 GHz), changeable with `temp_soft_limit` | **VERIFIED-DOC** |
| E8 | Raspberry Pi Ltd | config.txt documentation (`temp_soft_limit`) | none on page (opened 2026-12-04) | https://www.raspberrypi.com/documentation/computers/config_txt.html | `temp_soft_limit`: 3A+/3B+ only, defaults to 60, can be raised to a maximum of 70 | **VERIFIED-DOC** |
| E9 | Raspberry Pi Ltd | Raspberry Pi OS documentation, `vcgencmd get_throttled` | none on page (opened 2026-12-04) | https://www.raspberrypi.com/documentation/computers/os.html | Bit meanings: 0x1 under-voltage, 0x2 Arm frequency capped, 0x4 currently throttled, 0x8 soft temperature limit active, and the "has occurred" bits 0x10000 to 0x80000 (Session 1 read 0x80000, `PI_SESSION1_RESULTS_2026-10-27.md:84`) | **VERIFIED-DOC** |
| E10 | Abdallah Ghazal, Fazal Hameed, Elshafey Elshafey, Mohammad Awadallah, Alhasan Emam | Machine-Learning-Assisted Hybrid Cooling of a Raspberry Pi 5 | arXiv:2611.32047, submitted 24 Nov 2026 (preprint) | https://arxiv.org/abs/2611.32047 | A Random Forest regression model trained on measured CPU temperature predicts future CPU temperature and drives a fan on a hybrid heat sink; tested on a Raspberry Pi 5 (not a 3 B+) at about 99 percent CPU utilization; a preprint (arXiv page: "Submitted on 24 Nov 2026") | **VERIFIED** |
| E11 | K. Skadron, M. R. Stan, W. Huang, S. Velusamy, K. Sankaranarayanan, D. Tarjan | Temperature-Aware Microarchitecture | 30th International Symposium on Computer Architecture (ISCA), pp. 2-13, San Diego, June 2003 | https://www.cs.virginia.edu/~skadron/Papers/hotspot_isca03.abstract.html | Equivalent-circuit (thermal resistance and capacitance) model of a processor; background for first-order thermal models such as v0 | **VERIFIED** (author page; authors given as initials there) |
| E12 | Roberto Diversi, Andrea Bartolini, Luca Benini | Thermal Model Identification of Computing Nodes in High-Performance Computing Systems | IEEE Transactions on Industrial Electronics 67(9), pp. 7778-7788, 2020 | https://doi.org/10.1109/TIE.2019.2945277 | System identification of thermal models of computing nodes (not a single-board computer) | **VERIFIED via record**: Crossref record (query result of 2026-12-04) matches title, authors, venue, volume, issue, pages, year; the paper page itself was not opened |
| E13 | Rob J Hyndman, George Athanasopoulos | Forecasting: Principles and Practice, 3rd edition | OTexts (online book) | https://otexts.com/fpp3/ ; naive-forecast section: https://otexts.com/fpp3/simple-methods.html, which on 2026-12-04 redirected to https://otexts.com/fpp3/toolbox.html#sec-simple-methods (chapter 5, "The forecaster's toolbox") | Defines the naive (last observation) forecast, the hold-last baseline of the evaluation (`PI_NEXT_VALUE_EVAL_RESULTS_2026-11-20.md:66`) | **UNVERIFIED** for the year: the page shows title, both authors, "3rd ed" and "2012-2026", "modified 03 December 2026", not the edition's year |
| E14 | Raspberry Pi Ltd | Use-case-specific thermal performance of Raspberry Pi SBCs (white paper RP-010139) | year not established | https://pip-assets.raspberrypi.com/categories/685-app-notes-guides-whitepapers/documents/RP-010139-WP-1-Use-case-specific%20thermal%20performance%20of%20Raspberry%20Pi%20SBCs.pdf | Vendor thermal data; named in `notes/PI_TEMP_PREDICTION_RESEARCH_2026-11-14.md:25` | **UNVERIFIED**: not opened. The browser pane showed a save dialog for this PDF address; nothing was saved and I did not retry. The research note records "Release 1, build date printed as 12/06/2026" (`notes/PI_TEMP_PREDICTION_RESEARCH_2026-11-14.md:25`; day and month order not stated) |

Status counts: VERIFIED 4 (E1, E4, E10, E11), VERIFIED via record 3 (E2, E3, E12), VERIFIED-DOC 5 (E5-E9), UNVERIFIED 2 (E13, E14). Total 14 (limit 15).

**What the search found about the topic "thermal prediction for small single-board computers":** the only close match opened is E10 (a Pi 5 cooling study). No peer-reviewed paper on a thermal model of a Pi 3 B+ was found; this is a statement about my search, not about the literature.

---

# Part F. AI-use facts recorded in the repository

Neutral list. Each fact is what a file says; who did what beyond that is not stated here. The appendix of the report is not written here.

| Id | Fact | Evidence |
|---|---|---|
| F-1 | No commit message in the repository carries an AI or tool trailer: 110 commits at HEAD cb52d73; 0 contain a co-author line; 0 contain "claude" or "generated with" | [recomputed] `git rev-list --count HEAD`; `git log --format=%B` filtered |
| F-2 | Session 1 results: an independent recomputation by a subagent "of the same model family as the author"; given only the note and the logs; 107 items checked, 101 agree, 6 disagree; 45 of 45 citations right; the six points and their handling are listed | `notes/PI_SESSION1_RESULTS_2026-10-27.md:205,209-217` |
| F-3 | Session 1 results: tags separate what the scorer printed, what was recomputed from logs, what was typed by the student, and repository lines | `notes/PI_SESSION1_RESULTS_2026-10-27.md:5,15` |
| F-4 | Session 1 results: departures from the brief are listed, including that the review subagent could read the cited files and ran the scorer itself | `notes/PI_SESSION1_RESULTS_2026-10-27.md:199-205` |
| F-5 | Prediction run 1 results: tool and tests "finished, tested, mutation-checked and shakedown-run" before the run; 92 new tests; a mutation check with 65 of 65 deliberate bugs caught; an independent reviewer recomputed counts with its own code; a first reviewer was cancelled by a pause of the session | `notes/PI_PREDICTION_RESULTS_2026-10-30.md:45,87,363,365,377-378` |
| F-6 | Thermal facts note: mutation check with 42 deliberate bugs, 41 caught, the one not caught called an equivalent mutant; an independent recomputation by a separate scratch script sharing no code with the tool | `notes/PI_THERMAL_FACTS_2026-10-30.md:202,204` |
| F-7 | Staleness monitor note: 75 new tests; four deliberate mutations each made tests fail; module restored byte-identical | `notes/PI_STALENESS_MONITOR_2026-10-16.md:51` |
| F-8 | Pipeline check note: corrected after an independent review; section 9 records what changed (untracked file) | `notes/PI_PIPELINE_CHECK_2026-10-14.md:3,143` |
| F-9 | Purpose brief: a separate subagent was given only the note path and the repository, re-opened every cited path:line, re-ran log recomputations and matched quotes to locally extracted PDF text; "same model family as the author, so independence is of context, not of model" (untracked file) | `notes/PURPOSE_BRIEF_2026-10-21.md:251` |
| F-10 | Blind-session freeze: 51 hand-made mutants applied to a scratch copy; 47 caught by the first test run, 4 survived and 4 tests were added; the scratch driver is not committed, so this line cannot be re-run from the repository | `notes/PI_BLIND_SESSION_FREEZE_2026-12-04.md:28` |
| F-11 | Blind-session freeze: 105 new tests (32 module, 60 scorer, 13 runbook) on made-up data; whole suite 2632 passed, 20 skipped, 451 subtests on 2026-12-04 | `notes/PI_BLIND_SESSION_FREEZE_2026-12-04.md:26` |
| F-12 | Pre-registration practice: rules written and hashed before data; run-once rule; rules "signed off by the user and committed alone" | `notes/PI_BLIND_SESSION_FREEZE_2026-12-04.md:3`; `notes/PI_PHASE1_PREREG_2026-12-04.md:211`; `notes/PI_INTERVAL_CURVE_RESULTS_2026-12-04.md:5-11` |
| F-13 | Plan note labels effort as "CC" hours versus user hours (what "CC" stands for is not stated in the lines read: UNKNOWN); it also says no timings are recorded in the repository | `notes/PI_PHASE1_COMPLETION_PLAN_2026-12-01.md:15,433` |
| F-14 | Earlier audits record use of AI browser tooling: an attempt to cross-check in a desktop browser through an extension that was not connected; a note describing zero panel content seen in an embedded browser tool | `notes/FINAL_READINESS_AUDIT.md:58`; `notes/FINAL_GATE_SUMMARY.md:45,47` |
| F-15 | An earlier audit found citations that were "wrong or nonsensical" (an unrelated language-model benchmarking site cited for a hardware claim); who produced those citations is not stated in the lines read | `notes/HARDWARE_SELECTION_AUDIT.md:54,100` |
| F-16 | Notes that treat tool output as data and name what was not verified: "NOT DONE / NOT CLAIMED" sections | `notes/PI_SESSION1_RESULTS_2026-10-27.md:189-197`; `notes/PI_PREDICTION_RESULTS_2026-10-30.md:380` |

---

# UNKNOWN and UNVERIFIED register

- Versions of Eclipse Ditto, Mosquitto, Telegraf, the Helm chart (B-T9).
- Whether `pi_0` events reach InfluxDB and Grafana (B-F6); the live Ditto Thing's exact feature list.
- Silence-detection delay on a live twin (B-S8, D-8).
- Whether the professor's requirements email arrived (`notes/PI_PHASE1_COMPLETION_PLAN_2026-12-01.md:527`).
- Pi loan end of Fri 18 Dec (`:530`).
- Meaning of "CC" in the plan note (F-13).
- Cause of the dry-run outage (`notes/PI_RUNS_2026-10-12_DRYRUN_AND_LIVE.md:114`); cause of bit 19 in Session 1 (`PI_SESSION1_RESULTS_2026-10-27.md:84`).
- Whether the soft limit acts on this board (the plan note, `PI_PHASE1_COMPLETION_PLAN_2026-12-01.md:13`, says the pages disagree on 60 vs 70; E7 and E8 as I read them on 2026-12-04 do not contradict each other; no measurement settles it).
- Part E: E13 year, E14 not opened.
