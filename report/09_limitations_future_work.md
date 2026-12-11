# 9 Limitations and Future Work

This section gives the limits of the evidence (Section 9.1) and of the system as built (Section 9.2), and lists as future work what was not found, not measured or not tested (Section 9.3). A question of why a result is what it is appears only as an open question (Sections 8.4 and 9.3). <!-- src: notes/REPORT_SKELETON_2026-12-08.md:289; notes/REPORT_SKELETON_2026-12-08.md:348 -->

## 9.1 Limits of the evidence

The work is exploratory. No p-values are computed: overlapping origins are not independent, and the bootstrap ranges are a rough range, not a test. There is one board, one room and one sensor, with a step of 0.538 C. The blind session is blind to the models and the schedule only: the rules were written after three other sessions had been looked at. No electrical-draw measurement exists on this board. Every statement about data means "in these recorded sessions". <!-- src: SYN:3; IRM:40; BRM:87; BRM:88 -->

Synchronization. The measurements of Section 8.1 come from one receiver log each, with one sender session in each log: the dry run of 2026-10-12, the live run of 2026-10-13 and the shakedown session. The Pi reached the laptop over a phone hotspot; no wired condition was recorded. The blind session ran with the receiver in dry run and adds no evidence about synchronization with Ditto. The silence-detection measures M1 to M3 are NOT SCORED, and the staleness monitor was tested only against fakes, a loopback fake Ditto and recorded receiver logs. The replay of the staleness rule used a simulated poll of 1.0 s, not a live monitor. <!-- src: RUNS:1; RUNS:35; SES:298; SES:302; SES:193; SPEC:277; FRZ:41; SES:117; twin/pi_staleness.py:50-51; STM:35 -->

The telemetry specification lists as open or unverified, among other items: whether `pi_0` events reach InfluxDB and Grafana; the laptop's clock synchronization state; the core count measured directly; and the accuracy of the temperature sensor. The stimulus log of run 1 records 4 CPUs (Section 7.1). <!-- src: SPEC:296; PRR:84 -->

Prediction. The prediction was evaluated offline only, as a replay of recorded logs; live operation and the Ditto path are not tested. None of the three earlier sessions is blind: the Saturday data were opened by the Phase 1 benchmark, and run 1 and Monday are fitting data of v1 and, for run 1, of v0. The evaluation note states that such a result "describes recorded data; it is not evidence of forecasting skill on unseen data". <!-- src: NVR:927; IRM:31; NVR:38 -->

The oracle variants use information not available at prediction time and are descriptive only. Saturday has no origin above 50 percent CPU. At one reading ahead the origins at 70 C or above number 5 in run 1, 179 in Monday and 0 in Saturday, and a stratum with fewer than 100 origins is not evaluable. For intervals of 20 readings or more the bootstrap range is too narrow. <!-- src: BRM:89; IRM:42; IRM:43; IRM:40 -->

The per-session fits and the leave-one-session-out refits use sessions that had already been seen, and they change no existing model. In the words of their results file: "The scheme is held out by construction, not blind: the grid, the form and the metrics were chosen after all three sessions were seen." <!-- src: FRM:34; FRM:274 -->

Model v0 was fitted on one run; its freeze note states "One Pi, one run, one phone-hotspot link." v0 has one time constant, no CPU frequency or governor input, and no memory term, with the memory effect recorded as "not identified"; its time constant and its plateau are not well identified. The freeze note lists v0 as "Not validated." The file of v1 describes it as a candidate only. <!-- src: VZERO:58; VZERO:54; VZERO:57; VZERO:56; VZERO:55; VZERO:51; notes/PI_MODEL_V1_CANDIDATE_2026-11-14.json:2 -->

The registration of the blind session lists what it cannot show, among other items: a generator of the same kind as run 1 and no new program; an unverified chain, in which sender, receiver and logger had not run together on this board; and no ambient reading. <!-- src: PRE:216 -->

Testbed. The facts of the room, the case and the kit in Section 7.1 are my statements, not measurements. No room temperature reading exists, so attributing any shift to ambient stays NOT TESTABLE. The case model was not recorded, and whether I fitted a heatsink myself was not recorded. <!-- src: notes/REPORT_INPUTS_2026-12-08.md:1-4; BRM:77; PLAN:531 -->

## 9.2 Limits of the system as built

The temperature model is not part of the running twin. It runs only in an offline question tool on the laptop, which reads a receiver log and the frozen v0 and writes nothing to Ditto; no file in `twin/` or `pi/` refers to the model files. Writing a prediction into Ditto is a design only: nothing was written to Ditto, and the writer script described in that design does not exist. <!-- src: scripts/ask_pi_twin.py:3-5; MAP:182; MAP:92; PTD:3 -->

The staleness monitor states its own limits. A stopped Pi and a dead receiver look the same. One stale feature among fresh ones cannot be seen: Ditto holds no per-feature timestamp. It cannot verify that all four values come from the current session. Its worst-case flag latency is arithmetic, not measured. The working definition of "synchronized" in Section 5.3 carries the same limits. <!-- src: twin/pi_staleness.py:40-48; twin/pi_staleness.py:30-37; MAP:219-220; twin/pi_staleness.py:42-46; twin/pi_staleness.py:50-51; MAP:225; notes/REPORT_INPUTS_2026-12-08.md:7 -->

The link from the Pi to the laptop is plain HTTP without TLS: the bearer credential and every measurement are visible to anyone on the same network. The credential shows that the sender knows the shared secret; it does not authenticate the Pi hardware. <!-- src: SPEC:230; SPEC:235 -->

Whether `pi_0` events travel the platform path from Ditto through Mosquitto and Telegraf to InfluxDB and Grafana is UNKNOWN, and no Grafana panel reads `pi_0`. <!-- src: MAP:176; MAP:164 -->

For the node path, the README of the repository lists known gaps, some marked as of 2026-09-16 or 2026-09-22. The failure detector logs its predictions and does not write them to Ditto. The publisher and the aggregator exit on a Ditto outage. Port-forwards die silently over long Windows sessions. The components on Minikube run as single instances, "Not a production topology". Only `node_0` is real; `node_1` to `node_9` are synthetic. <!-- src: README.md:415; README.md:417-418; README.md:422; README.md:424 -->

The OpenTwins project README states that the platform is under development and that its use in production environments is not recommended. <!-- src: MAP:307 -->

## 9.3 Future work

Each item below was not found, not measured or not tested, and names the finding it limits. An item that asks why a result is what it is, is an open question; no answer to it is given here. <!-- src: notes/REPORT_SKELETON_2026-12-08.md:348 -->

### Synchronization

- Silence detection on a live twin. The measures M1 to M3 were NOT SCORED: no transitions file existed, and no monitor trials were run. The staleness monitor has never run against a live twin receiving live Pi traffic, and its flag latency on a live twin was not measured. This limits Section 5.3 and Section 8.1. <!-- src: SES:92; SES:117; twin/pi_staleness.py:50-51; STM:64; notes/REPORT_SKELETON_2026-12-08.md:354 -->
- The working definition of "synchronized" in Section 5.3 was applied only by a monitor tested against fakes, not on a live twin, and no purpose has been chosen for the twin. This limits Section 5.3. <!-- src: notes/REPORT_INPUTS_2026-12-08.md:7; twin/pi_staleness.py:37; twin/pi_staleness.py:50-51; SDP:17; notes/REPORT_SKELETON_2026-12-08.md:371 -->
- Receiver logs of later sessions, of 2 November and 10 November, were not analysed for synchronization; any number from them needs its own rule, registered before that number is computed. This limits Section 8.1. <!-- src: MAP:272; MAP:276; notes/REPORT_SKELETON_2026-12-08.md:366 -->
- The hop from Ditto through Mosquitto and Telegraf to InfluxDB was not measured, and whether `pi_0` events reach InfluxDB and Grafana is UNKNOWN. This limits the latency tables of Section 8.1. <!-- src: SES:323; MAP:176; notes/REPORT_SKELETON_2026-12-08.md:367 -->
- No wired network condition was recorded; the Pi reached the laptop over a phone hotspot. This limits Section 7.1 and Section 8.1. <!-- src: SES:193; SPEC:277; notes/REPORT_SKELETON_2026-12-08.md:370 -->
- Open question: what caused the outage in the dry run of 2026-10-12? Its cause is UNKNOWN. User-reported, not on disk: the Pi's NetworkManager logged "link timed out" (a supplicant timeout) at 22:33:18Z and re-associated at 22:33:20Z. The log shows no messages from 22:32:54.3Z, about 24 s before the logged time of the link timeout. This limits the outage finding of Section 8.1. <!-- src: RUNS:1; RUNS:110; RUNS:112; RUNS:114; notes/REPORT_SKELETON_2026-12-08.md:369 -->

### Measurements and testbed

- No accuracy check of the four measured features against an independent reference was made. This limits Section 5.1 and every measured value in Section 8. <!-- src: MAP:75; notes/REPORT_SKELETON_2026-12-08.md:373 -->
- No electrical-draw measurement exists on this board. This limits Section 5.1: power draw is not among the features. <!-- src: SYN:3; SPEC:37; notes/REPORT_SKELETON_2026-12-08.md:374 -->
- No room temperature reading exists; the case model and whether I fitted a heatsink myself were not recorded. This limits Section 7.1 and QW-1 in Section 8.4, where attributing any shift to ambient stays NOT TESTABLE. <!-- src: BRM:77; PLAN:531; notes/REPORT_INPUTS_2026-12-08.md:3-4; notes/REPORT_SKELETON_2026-12-08.md:360 -->
- For the blind sitting, the times of my readings of the Pi's temperature and throttle flags before and after the sitting were not stated; which program files and which table my statement that their SHA-256 values were equal refers to is not stated; and the CPU values of the receiver and of the logger were not compared. This limits the record of the blind session in Section 7.2. <!-- src: SYN:270; SYN:271; SYN:273; notes/REPORT_SKELETON_2026-12-08.md:376 -->
- Open question: why was the soft-limit "has occurred" flag, bit 19 (0x80000), set at the read taken during the shakedown session, when the flags read 0x0 before the run? When it was set is not recorded. This limits the record of the shakedown session in Section 7.2. <!-- src: SES:82-84; notes/REPORT_SKELETON_2026-12-08.md:369 -->

### Model and twin

- The model is not integrated into the twin: no prediction is written into Ditto or used live. This limits Section 6.4; every prediction result of Section 8 comes from an offline replay. <!-- src: PTD:3; MAP:92; NVR:927; notes/REPORT_SKELETON_2026-12-08.md:353 -->
- I did not read the code of the fitting tools line by line. This limits the description of the algorithm and training in Section 6.3. <!-- src: MAP:91; notes/REPORT_SKELETON_2026-12-08.md:379 -->

### Open questions about the prediction results (not tested)

- Why does accuracy differ between sessions? This bears on the per-session tables of Section 8.2, on QI-3, where the sign of the bias differs between sessions at 12 of 12 intervals for each model, and on QW-3, where the intercept part is not stable for each pair of sessions. <!-- src: SYN:96; IRM:61-62; FRM:182-184; notes/REPORT_SKELETON_2026-12-08.md:352 -->
- Why does the opening idle level of the blind session, 51.268 C, differ from the earlier idle levels, and why did its opening window not settle? Attributing any shift to ambient is NOT TESTABLE: no room reading exists. This limits QW-1 in Section 8.4. <!-- src: BRM:16; BRM:73; BRM:77; notes/REPORT_SKELETON_2026-12-08.md:360 -->
- The value of the soft limit on this board is UNKNOWN; how many of the 67 rows at or above 61 C meet each part of the soft-limit rule is not reported; and the effect of the clock on the miss is NOT EVALUABLE. This limits QW-2 in Section 8.4. <!-- src: SYN:269; SYN:160; BRM:81; BRM:83; notes/REPORT_SKELETON_2026-12-08.md:361 -->
- Why are QI-1 for v0, QI-2 for v0 and QI-5 for both models NOT DECIDABLE? This limits the interval-curve findings of Section 8.4. <!-- src: IRM:51; IRM:56; IRM:70-73; notes/REPORT_SKELETON_2026-12-08.md:362 -->
- Why do both models lose to hold-last at one reading ahead in all four sessions, and why are the leave-one-session-out rules (a) and (b) not met? This limits the results at one reading ahead and QW-4 in Section 8.2. <!-- src: SYN:96; BRM:65; FRM:194-195; notes/REPORT_SKELETON_2026-12-08.md:364 -->
- How much of the error is quantisation is NOT DECIDABLE: "the continuous truth is not observed". This limits every MAE and skill ratio in Sections 8.2 and 8.3. <!-- src: RDG:112; notes/REPORT_SKELETON_2026-12-08.md:365 -->
- The explanations of differences between sessions that were registered before Phase 1, each with its own rule in the error-diagnosis plan of 2026-11-20, were not all tested. The idle-level item (QW-1) has a result. For one time constant for the whole curve and for a non-linear steady-state relation there is no registered result; for the effect of the clock and the soft limit the result is NOT EVALUABLE. For the one time constant, the non-linear steady state and the clock effect, whose results are as stated above, the data they would need are holds at fixed CPU levels of at least 20 minutes; the plan for the diagnosis states that they need new data, and the blind schedule has no such hold. This limits Section 8.4. <!-- src: SYN:211-222; PLAN:271; notes/REPORT_SKELETON_2026-12-08.md:363 -->

### Software and documentation

- The versions of Eclipse Ditto, Mosquitto, Telegraf and the Helm chart are UNKNOWN. This limits Section 5.4. <!-- src: MAP:240; notes/REPORT_SKELETON_2026-12-08.md:368 -->
- The number of tests passing today is UNKNOWN: the last recorded count is of 2026-12-04, 2632 passed, 20 skipped and 451 subtests passed, and the suite was not re-run. This limits Section 5.4. <!-- src: FRZ:26; UPD:40; UPD:65 -->
- Whether the live cluster holds exactly the Type and Thing of Section 4 is UNKNOWN: the cluster was not queried. The README of the repository does not describe the Pi path. This limits Section 4. <!-- src: MAP:67; MAP:249; MAP:351; notes/REPORT_SKELETON_2026-12-08.md:378 -->
- The architecture diagram of Section 4 is not rendered: no Mermaid renderer is installed. This limits Section 4. <!-- src: MAP:66; notes/REPORT_SKELETON_2026-12-08.md:355; notes/REPORT_SKELETON_2026-12-08.md:355 -->
- No chart of actual and predicted temperature traces exists in the repository; Section 8.3 gives numbers only. <!-- src: MAP:115; notes/REPORT_SKELETON_2026-12-08.md:372 -->

### Later phase

- A later phase of the project, which would test the twin with real applications and with the specifications of those applications while they run on the Pi, was planned on 2026-11-17 and not carried out. <!-- src: PTWO:1-3; notes/REPORT_SKELETON_2026-12-08.md:382 -->
