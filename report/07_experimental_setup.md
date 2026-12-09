# 7 Experimental Setup and Evaluation

Standing limits for this section and for every result in this report. The work is exploratory. No p-values are computed. There is one board, one room and one sensor. The blind session (Section 7.2) is blind to the models and the schedule only. No electrical-draw measurement exists on this board. Every statement about data means "in these recorded sessions". <!-- src: SYN:3; FRM:3; IRM:40; FRM:36; BRM:87; BRM:88; PRE:216 -->

## 7.1 Testbed

The board is a Raspberry Pi 3 Model B Plus Rev 1.3, aarch64, running Debian 13 with kernel 6.18.50+rpt-rpi-v8 and Python 3.13.5, with MemTotal 926764 kB. It has no hardware clock. Its temperature comes from the thermal zone of type `cpu-thermal`, and its clock read 600000 kHz at idle. These facts come from a capture of 2026-10-11. Four cores is from the board specification, not read from the device. <!-- src: SPEC:34; SPEC:36; scripts/setup_pi_type.py:32 -->

The laptop runs Windows 11 and Python 3.12.10 in a virtual environment. The receiver runs on the laptop, and the platform runs in Minikube on the laptop, reached through port-forwards. <!-- src: README.md:5; README.md:7; SPEC:30; twin/pi_receiver.py:2 -->

Network. The Pi reached the laptop over a phone hotspot. For the shakedown session I typed this, and that the wired connection was not used; for the blind sitting the synthesis note records it. No wired condition was recorded; this is listed as future work (Section 9). <!-- src: SPEC:38; SES:15; SYN:72 -->

Room, case and cooling. The blind-session runbook asks me to write down the room: door, window, fan, where the Pi lies, and the case if any. These are my statements, not measurements. In the notes I wrote at the blind sitting of 2026-12-06, I recorded that the door was closed, the window was closed, no fan was turned on, and the Pi lay on the table. From memory, the Pi was in the case from the kit, with the lid off; the sitting notes say only that the Pi had a case. I checked the labels and manuals of the Raspberry Pi 3 B+ kit I borrowed: it contained a case, no fan and no heatsinks. <!-- src: RBK:526; notes/REPORT_INPUTS_2026-12-08.md:2-4 -->

Still MISSING from the record: any room temperature reading, the case model, and whether I fitted a heatsink myself. There was no room thermometer, and the room reading was dropped from the plan; attributing any shift to ambient stays NOT TESTABLE. These gaps are listed as future work (Section 9). <!-- src: notes/REPORT_SKELETON_2026-12-08.md:217; PLAN:531; BRM:77; SYN:72-73; notes/REPORT_INPUTS_2026-12-08.md:3-4 -->

## 7.2 Scenarios

The data of this report come from the recorded sessions below, in date order. <!-- src: notes/REPORT_SKELETON_2026-12-08.md:219-226 -->

Shakedown session, Tue 2026-10-27. The plan was the sender alone for 10 minutes, then the reference logger for 20 minutes beside it, then the 90 s shakedown stimulus with both still running. The run departed from this plan: the logger started 3:50 later than planned and the stimulus 15:30 earlier, 40.086 s after the logger start. The receiver logged 479 messages, all in one sender session. Section 8 reports its synchronization measurements. <!-- src: SES:11; SES:139; SES:144-145; SES:151 -->

First prediction run (run 1), 2026-10-30. A CPU load schedule of 29 phases and 1980 s in total, with four CPU holds of 90 s near 25, 50, 75 and 98 percent, in two repeats; the receiver logged 762 messages. Model v0 was fitted on this run only, and the run is in-sample for both models. <!-- src: MAP:103; PRR:60; PRR:83-84; VZERO:44; MAP:88; NVR:34 -->

Application session (Monday), 2026-11-09, second attempt. A pre-registered schedule of 15 phases, 3720 s planned, ran programs and workloads: A1, ffmpeg encoding a generated test pattern, and A2, xz compressing random bytes, both real programs; A3, a Python script that allocates 150 MiB and touches every 4096th byte once a second, and A4, a Python script that hashes a buffer in a loop, both scripted workloads written for this session; and burn4, four busy-loop processes for the `full_load` phase. A first attempt was aborted and is not scored. Monday is out-of-sample for v0 and in-sample for v1. <!-- src: notes/PI_APPS_SESSION_RESULTS_2026-11-09.md:9-10,17-18; NVR:35 -->

Saturday trial set, 14 Nov. In the evaluation it is out-of-sample for both models. The Saturday trial set was ten controlled trials on the Pi, run on the evening of Saturday 14 November: each of the four programs of the Monday session twice, plus two idle controls, with a per-process logger running beside them. It was run to record how CPU, memory and temperature change as different programs run, and which program a temperature rise follows. By the Pi's clock, the runner started at 22:35 Eastern time on Saturday 14 November and ended at 00:45 on Sunday 15 November. <!-- src: NVR:36; notes/PI_PROC_TRIALS_RUNBOOK_2026-11-10.md:1,27; notes/PI_PROC_SAMPLER_DESIGN_2026-11-10.md:18,20; notes/PI_PROC_TRIALS_RUN_TIMES_2026-12-08.md:35-36 -->

Blind session, Sun 2026-12-06. In this report a blind session is one whose models and schedule were fixed before its data existed; it is blind to the models and the schedule only, not to the analyst, who wrote the rules after three other sessions had been looked at. <!-- src: SYN:72; BRM:88; FRZ:3 -->

The registered schedule had 19 phases and 3835 s in total, CPU and idle phases only, run by `pi/stimulus.py` with four workers and the default thermal guard of 80 C. It opened with 600 s of idle and closed with a 300 s hot hold at 100 percent followed by 600 s of rest. The scorer, the schedule, the tests and the runbook were hashed and frozen before the sitting. <!-- src: FRZ:16; PRE:119; PRE:123; PRE:140-141; FRZ:3; FRZ:9-20 -->

At the sitting the receiver ran in dry run (`--dry-run`), not live: it accepted and logged messages without any Ditto request, and the session adds no new Ditto evidence. A runbook step required a start temperature of 52.0 C or less, and no restart was allowed. The runner's log ended completed, with 19 of 19 registered phases logged. <!-- src: FRZ:41; SYN:72; MAP:212; BRM:18 -->

## 7.3 Evaluation method

Terms. A reading is one temperature value, about 3 s apart. The interval is how many readings ahead a prediction looks; the per-session fits state the look-ahead in seconds and call it the horizon. Hold-last predicts that the temperature stays at its value at the origin, the reading from which the prediction is made; it is the reference. Error is prediction minus actual temperature, in C. MAE, the mean absolute error, is the mean of the absolute errors. Bias is the mean error. The skill ratio is the MAE of a model divided by the MAE of hold-last; below 1 the model misses by less than hold-last. <!-- src: SYN:25; PRE:91 -->

Classes. At a given interval a model beats hold-last if it has at least 100 origins and a skill ratio of 0.95 or less, loses if the ratio is 1.05 or more, and shows no clear difference in between. A cell with fewer than 100 origins is NOT EVALUABLE and gets no class. The sensor step is 0.538 C; differences below one step cannot be seen. <!-- src: PRE:46; PRE:60; IRM:41 -->

Registered labels. Each rule ends in a registered label. CONSISTENT WITH and INCONSISTENT WITH mean that the data meet the condition the rule names for that label. NOT DECIDABLE means the numbers do not reach the rule; NOT EVALUABLE means fewer than 100 origins; NOT TESTABLE means no data can decide it. NOT SCORED marks a measure the scorer had no input for; it is used for M1 to M3. The blind-session predictions are reported as met, not met or NOT EVALUABLE; the soft-limit rule as engaged, not engaged or NOT DECIDABLE; the fit parts as stable, not stable or NOT DECIDABLE; and agreement across sessions as "k of 3", a count and not a probability. <!-- src: SYN:23; PRE:168; SES:92; PRE:172; PRE:185; PRE:97 -->

Every rule is applied for each model separately, session by session; sessions are never pooled. The tested intervals were 1, 2, 3, 5, 7, 10, 15, 20, 30, 50, 70 and 100 readings ahead. <!-- src: PRE:57; PRE:43 -->

Interval rules (QI-1 to QI-5). QI-1 asks whether a model overtakes hold-last as the interval grows. The crossover of a model in a session is the smallest tested interval from which the model beats hold-last at every longer tested interval, with at least 3 tested intervals from there on. The claim is CONSISTENT WITH if a crossover exists in at least 2 of 3 sessions for that model, INCONSISTENT WITH if in none, and NOT DECIDABLE otherwise. <!-- src: PRE:59-62 -->

QI-2 compares each model with an oracle, a model given the CPU actually realised in the interval; the oracle is descriptive only. QI-3 splits the error into a lean part, from the bias, and a scatter part. QI-4 asks at which intervals the MAE of hold-last is below the sensor step. QI-5 asks whether the miss depends on the CPU level or on the temperature band. <!-- src: SYN:25; PRE:64; PRE:66; PRE:68; PRE:72-73 -->

Uncertainty. Neighbouring pairs are not independent, and no p-value is computed. Each block's value is listed; the blocks are the phases of run 1 and Monday and the trials of Saturday, 29, 15 and 11 blocks. A bootstrap range is a rough range made by resampling whole blocks with replacement, 1000 resamples with seed 20261204, and reporting the 5th and 95th percentile of the skill ratio; it is a range, not a test. For intervals of 20 readings or more an origin's window crosses blocks, and the range is too narrow. <!-- src: PRE:77-79 -->

Per-session fits (QW-3). One model of the C1 form (Section 6) was fitted to each session separately. For each of the 3 pairs of sessions, the fitted time constant and the fitted intercept were compared; each part is stable, not stable or NOT DECIDABLE by registered thresholds. <!-- src: PRE:96-98 -->

Leave-one-session-out (QW-4). In this method a model is fitted on two sessions and scored on the session left out, in three folds. Rule (a) asks for a skill ratio of 1.05 or less at one reading in 3 of 3 folds; rule (b) asks for 0.95 or less at 100 readings in at least 2 of 3 folds. Nothing fitted here changes or replaces an existing model. <!-- src: PRE:86; PRE:103-105 -->

Blind-session criteria. The scored span runs from the first phase start to the end record of the runner's log, with its 19 phases as blocks. The scorer applied K1 to K6, the criteria of the earlier evaluation design, with thresholds from the 0.538 C step and an evidence rule of at least 100 pairs, to v0 and v1 separately; hold-last is the reference and cannot be the answer. It also applied the interval table and its classes to this session alone, and the block bootstrap. <!-- src: PRE:158-161 -->

Predictions BP1 to BP5 were written before the data existed; each is reported as met, not met or NOT EVALUABLE, and none is a pass or fail of the twin. QW-1 compares the opening idle level with the three earlier idle levels. QW-2 asks whether the soft limit engages on this board during the hot hold: it uses the logger's hardware readings at or above 61 C, and counts the soft limit as engaged if at least 3 such rows show bit 3 (0x8) of the throttle flags set or an arm clock at or below 1.25 GHz. <!-- src: PRE:172; PRE:167; PRE:184-185 -->

Run once and amendments. Each tool runs once on the real inputs. A re-run is allowed only after a bug shown by a new failing test, with the reason and the diff declared in the results files; nothing changes after a result is seen. The registration lists no amendments. Each results file has exactly one commit; the repository holds no run log, and "run once" rests on the notes' statements and on that history. <!-- src: PRE:213-214; SYN:55 -->

What the registration cannot show: one board, one room, one sensor with a 0.538 C step; three existing sessions that were all looked at; a blind session that is blind to the models and the schedule only; a generator of the same kind as run 1 and no new program; an unverified chain, in which sender, receiver and logger had not run together on this board; no ambient reading; and a soft limit that may or may not act on this board. <!-- src: PRE:216 -->
