# 8 Results and Discussion

Standing limits for this section. The work is exploratory. No p-values are computed. There is one board, one room and one sensor, with a step of 0.538 C. The blind session is blind to the models and the schedule only, not to the analyst. No electrical-draw measurement exists on this board. The models are not validated. The prediction was evaluated offline only, as a replay of recorded logs. Every statement about data means "in these recorded sessions". This section reports labels and copied numbers; it gives no reason for any result. <!-- src: SYN:3; IRM:40; BRM:3; BRM:87; BRM:88; VZERO:3; VONE:110; notes/PI_MODEL_V1_CANDIDATE_2026-11-14.json:2; NVR:927 -->

## 8.1 Synchronization performance

The blind session ran with the receiver in dry run, with no Ditto request, and it adds no new evidence about synchronization with Ditto. The silence-detection measures M1 to M3 stay NOT SCORED: no transitions file existed, and no monitor trials were run. <!-- src: FRZ:41; SYN:72; SES:92; SES:117 -->

The measurements below were printed by the analyzer `scripts/analyze_pi_run.py` from one receiver log each: the shakedown session of Tue 2026-10-27, the dry run of 2026-10-12 and the live run of 2026-10-13. Each log holds one session. The shakedown session ran over a phone hotspot, and in it the reference logger and the stimulus ran beside the sender for part of the time. <!-- src: SES:298; SES:11; RUNS:1; RUNS:7; MAP:264 -->

Terms. The receiver classifies each message by session id and sequence number as applied, duplicate, stale or stale_session, and only an applied message is sent on to Ditto. A missed message is a gap in the sequence numbers. The Ditto acknowledgements are the analyzer's counts of the receiver's writes to Ditto, as ok or failed. A silence episode is a gap between messages longer than the silence threshold of 9.0 s. p50, p95 and p99 are percentiles, computed nearest-rank as in the analyzer: p95 is the value that 95 percent of the measurements do not exceed. <!-- src: MAP:174; SES:304-305; SES:327; RUNS:8; SES:309 -->

| Quantity | Shakedown, 2026-10-27 | Dry run, 2026-10-12 | Live run, 2026-10-13 | Source lines |
|---|---|---|---|---|
| Messages logged / sessions | 479 / 1 | 384 / 1 | 854 / 1 | <!-- src: SES:302; RUNS:35 --> |
| Duration | 1434.073 s | 1172.949 s | 2558.81 s | <!-- src: SES:302; RUNS:37 --> |
| Applied / duplicate / stale / stale_session | 479 / 0 / 0 / 0 | 384 / 0 / 0 / 0 | 854 / 0 / 0 / 0 | <!-- src: SES:304; RUNS:38 --> |
| Missed (sequence gaps) | 0 | 6 | 0 | <!-- src: SES:304; RUNS:39 --> |
| Ditto acknowledgements | ok 479, failed 0 | not applicable (dry run) | ok 854, failed 0 | <!-- src: SES:305; RUNS:40 --> |
| Messages with the NTP flag true | 479 | 384 of 384 | 854 of 854 | <!-- src: SES:312; RUNS:41 --> |
| Longest gap between messages / silence episodes over 9 s | 3.379 s / 0 | 26.619 s / 1 | 3.928 s / 0 | <!-- src: SES:327; RUNS:42 --> |
| Messages carrying all four measurements | 0.9979 | 0.9974 | 0.9988 | <!-- src: SES:330; RUNS:43 --> |
| Clock probes valid | 28 | 23 | 47 | <!-- src: SES:307; RUNS:44 --> |
| Probe delay, min / p50 / p95 / max (ms) | 6.0 / 9.0 / 15.0 / 19.0 | 6.0 / 7.0 / 9.0 / 10.0 | 5.0 / 8.0 / 14.0 / 19.0 | <!-- src: SES:309; RUNS:45 --> |
| Drift, indicative | 25.6 ppm | +35.3 ppm | +28.3 ppm | <!-- src: SES:311; RUNS:47 --> |

Clock. The offset is the receiver's clock minus the Pi's clock, and its error is bounded by half the probe delay. In the shakedown session the best probe gave an offset of -151.0 ms with a delay of 6 ms, and the offsets of the 28 probes ranged from -169.5 to -113.5 ms. Drift is the rate at which the receiver's clock gains on the Pi's clock, in parts per million (ppm); the analyzer marks it as indicative. <!-- src: SES:306; SES:308; SES:310-311 -->

Latency in the shakedown session, in ms. The stages are defined in the telemetry specification. Age at send is the send time minus the measurement time, on the Pi's clock only. The network stage is the receive time minus the send time minus the offset estimate. Receiver to Ditto is the time of the receiver's PATCH minus the receive time, on the receiver's clock. End to end is the time of the PATCH minus the sum of the measurement time and the offset, which equals age at send plus network plus receiver to Ditto. <!-- src: SPEC:243-248; SES:314-317 -->

| Stage | n | min | p50 | p95 | p99 | max | mean | Source line |
|---|---|---|---|---|---|---|---|---|
| Age at send (Pi clock) | 1915 | 0.0 | 0.0 | 2.0 | 2.0 | 3.0 | 0.7 | <!-- src: SES:314 --> |
| Network, offset-corrected | 479 | -7.0 | 18.5 | 32.0 | 42.5 | 415.5 | 19.6 | <!-- src: SES:315 --> |
| Receiver to Ditto acknowledgement | 479 | 94.0 | 114.0 | 241.0 | 774.0 | 1892.0 | 143.6 | <!-- src: SES:316 --> |
| End to end, per measurement | 1915 | 107.5 | 135.0 | 265.5 | 967.5 | 1926.5 | 163.7 | <!-- src: SES:317 --> |

The hop from Ditto through Mosquitto and Telegraf to InfluxDB is not measured by this pipeline. This is listed as future work (Section 9). <!-- src: SES:323 -->

Latency in the live run of 2026-10-13, in ms. In 42 of 854 messages the sender stamped the send time 258 to 349 ms after reading the measurements; the other 812 were sent 1 to 2 ms after. The last row leaves out those 42 messages. <!-- src: RUNS:1; RUNS:57; RUNS:65 -->

| Stage | n | min | p50 | p95 | p99 | max | Source line |
|---|---|---|---|---|---|---|---|
| Age at send (Pi clock only) | 3415 | 0.0 | 1.0 | 2.0 | 331.0 | 349.0 | <!-- src: RUNS:59 --> |
| Network, offset-corrected | 854 | 3.5 | 15.5 | 28.0 | 96.5 | 1022.5 | <!-- src: RUNS:60 --> |
| Receiver to Ditto acknowledgement | 854 | 82.0 | 110.0 | 137.0 | 198.0 | 251.0 | <!-- src: RUNS:61 --> |
| End to end, as the analyzer prints it | 3415 | 95.5 | 128.0 | 401.5 | 467.5 | 1141.5 | <!-- src: RUNS:62 --> |
| End to end, without the 42 messages | 3248 | 95.5 | 127.0 | 168.5 | 231.5 | 1141.5 | <!-- src: RUNS:63 --> |

The outage in the dry run of 2026-10-12. Sequence numbers 61 to 66 do not appear in the receiver log: 6 messages were missed, in a gap of 26.619 s, which is one silence episode. The cause of the outage is UNKNOWN; this is listed as future work (Section 9). <!-- src: RUNS:1; RUNS:108; RUNS:114 -->

Offline replay of the staleness rule. The staleness rule of Section 5.3 was replayed on the two receiver logs of 2026-10-12 and 2026-10-13, with a simulated poll every 1.0 s; this is a replay, not a live monitor. The detection delay is the time at which the state is flagged `STALE` minus the time of the last message. <!-- src: STM:33; STM:35; STM:41; RUNS:1 -->

| Replay | Dry run (384 msgs, 1172.9 s) | Live run (854 msgs, 2558.8 s) | Source line |
|---|---|---|---|
| `STALE` episodes | 1 | 0 | <!-- src: STM:37; STM:39 --> |
| Detection delay | 9.233 s; 9.033 to 9.933 s over ten poll phases (0 to 900 ms) | none | <!-- src: STM:41 --> |
| Recovery (first fresh poll minus next message) | 0.614 s | none | <!-- src: STM:42 --> |

Receiver logs of later sessions exist, but no note reports the analyzer's output for the logs of 2 Nov and 10 Nov. Any new number from them is a new measurement and needs its own pre-registered rule beforehand. This is listed as future work (Section 9). <!-- src: MAP:272; MAP:276 -->

## 8.2 Prediction accuracy

The terms of Section 7.3 apply: reading, interval, hold-last, MAE, skill ratio, the classes beats, loses and no clear difference, and the bootstrap range. Sessions are never pooled. <!-- src: SYN:25; IRM:39 -->

One reading ahead, the three earlier sessions. The earlier evaluation applied criteria K1 to K6 to each model and session. In its own words: "K1 overall skill against hold-last of at least 0.1 step; K2 near idle not worse than hold-last; K3 under load skill of at least 0.1 step; K4 absolute bias at most half a step; K5 exact share gain of at least a tenth of hold-last's misses; K6 lower MAE than hold-last in at least two thirds of the blocks." In each cell the first number is the model's value and the second the threshold. <!-- src: IRM:31; NVR:61 -->

| Model | Session | K1 | K2 | K3 | K4 | K5 | K6 | Source line |
|---|---|---|---|---|---|---|---|---|
| v0 | run 1 (2026-10-30) | not met (0.549 vs 0.406, n=660) | not met (0.524 vs 0.421, n=415) | not met (0.591 vs 0.471, n=245) | met (0.144 vs 0.269, n=660) | not met (0.359 vs 0.506, n=660) | not met (14 vs 20, n=29) | <!-- src: NVR:54 --> |
| v0 | Monday (2026-11-09, second attempt) | not met (0.551 vs 0.325, n=1240) | not met (0.525 vs 0.383, n=515) | not met (0.569 vs 0.322, n=725) | not met (0.280 vs 0.269, n=1240) | not met (0.308 vs 0.533, n=1240) | not met (2 vs 10, n=15) | <!-- src: NVR:55 --> |
| v0 | Saturday trial set (14 Nov) | not met (0.622 vs 0.309, n=2597) | not met (0.669 vs 0.365, n=1991) | not met (0.468 vs 0.301, n=606) | not met (0.503 vs 0.269, n=2597) | not met (0.243 vs 0.523, n=2597) | not met (0 vs 8, n=11) | <!-- src: NVR:56 --> |
| v1 | run 1 (2026-10-30) | not met (0.487 vs 0.406, n=660) | not met (0.440 vs 0.421, n=415) | not met (0.566 vs 0.471, n=245) | met (0.088 vs 0.269, n=660) | not met (0.427 vs 0.506, n=660) | not met (11 vs 20, n=29) | <!-- src: NVR:57 --> |
| v1 | Monday (2026-11-09, second attempt) | not met (0.401 vs 0.325, n=1240) | not met (0.414 vs 0.383, n=515) | not met (0.392 vs 0.322, n=725) | met (0.034 vs 0.269, n=1240) | not met (0.467 vs 0.533, n=1240) | not met (4 vs 10, n=15) | <!-- src: NVR:58 --> |
| v1 | Saturday trial set (14 Nov) | not met (0.430 vs 0.309, n=2597) | not met (0.438 vs 0.365, n=1991) | not met (0.402 vs 0.301, n=606) | met (0.164 vs 0.269, n=2597) | not met (0.467 vs 0.523, n=2597) | not met (0 vs 8, n=11) | <!-- src: NVR:59 --> |

One reading ahead, the blind session. The scorer applied the same criteria to the blind session; each cell gives the value, the threshold and n. <!-- src: BRM:21; BRM:23 -->

| Model | K1 | K2 | K3 | K4 | K5 | K6 | Source lines |
|---|---|---|---|---|---|---|---|
| v0 | not met (0.518 vs 0.349, n 1277) | not met (0.511 vs 0.373, n 646) | not met (0.527 vs 0.379, n 631) | met (0.239 vs 0.269, n 1277) | not met (0.331 vs 0.509, n 1277) | not met (5 vs 13, n 19) | <!-- src: BRM:25-30 --> |
| v1 | not met (0.429 vs 0.349, n 1277) | not met (0.410 vs 0.373, n 646) | not met (0.449 vs 0.379, n 631) | met (0.032 vs 0.269, n 1277) | not met (0.435 vs 0.509, n 1277) | not met (7 vs 13, n 19) | <!-- src: BRM:31-36 --> |

Skill ratio by interval. The tables below give, for 1, 5 and 100 readings ahead, the number of origins n, the skill ratio of each model with its class, and the bootstrap range of the ratio, one table per session. For intervals of 20 readings or more an origin's window crosses blocks, and the bootstrap range is too narrow. <!-- src: IRM:89; IRM:91; IRM:94; IRM:102; IRM:40; BRM:58 -->

Run 1 (2026-10-30): <!-- src: IRM:35 -->

| Readings ahead | n | v0 skill ratio (class) | v0 range | v1 skill ratio (class) | v1 range | Source line |
|---|---|---|---|---|---|---|
| 1 | 660 | 1.194 (loses) | [1.00 to 1.41] | 1.059 (loses) | [1.00 to 1.12] | <!-- src: IRM:91 --> |
| 5 | 656 | 1.321 (loses) | [0.96 to 1.78] | 1.021 (no clear difference) | [0.91 to 1.16] | <!-- src: IRM:94 --> |
| 100 | 561 | 0.806 (beats) | [0.69 to 0.93] | 0.951 (no clear difference) | [0.75 to 1.16] | <!-- src: IRM:102 --> |

Monday (2026-11-09, second attempt): <!-- src: IRM:36 -->

| Readings ahead | n | v0 skill ratio (class) | v0 range | v1 skill ratio (class) | v1 range | Source line |
|---|---|---|---|---|---|---|
| 1 | 1240 | 1.454 (loses) | [1.26 to 1.64] | 1.059 (loses) | [1.03 to 1.09] | <!-- src: IRM:197 --> |
| 5 | 1236 | 2.234 (loses) | [1.74 to 2.66] | 1.012 (no clear difference) | [0.93 to 1.11] | <!-- src: IRM:200 --> |
| 100 | 1141 | 0.909 (beats) | [0.76 to 1.09] | 0.976 (no clear difference) | [0.87 to 1.10] | <!-- src: IRM:208 --> |

Saturday trial set (14 Nov): <!-- src: IRM:37 -->

| Readings ahead | n | v0 skill ratio (class) | v0 range | v1 skill ratio (class) | v1 range | Source line |
|---|---|---|---|---|---|---|
| 1 | 2597 | 1.716 (loses) | [1.61 to 1.85] | 1.185 (loses) | [1.16 to 1.22] | <!-- src: IRM:289 --> |
| 5 | 2593 | 4.244 (loses) | [3.68 to 5.05] | 1.822 (loses) | [1.65 to 2.07] | <!-- src: IRM:292 --> |
| 100 | 2498 | 1.299 (loses) | [1.09 to 1.53] | 1.307 (loses) | [1.11 to 1.52] | <!-- src: IRM:300 --> |

Blind session (Sun 2026-12-06). The results file of the blind session gives each model's class and the bootstrap range of its skill ratio, not the ratio itself, in its interval table. <!-- src: BRM:1; BRM:42 --> The full tables for 12 intervals of each of the four sessions are in Appendix A. <!-- src: SYN:96 -->

| Readings ahead | n | v0 class | v0 range | v1 class | v1 range | Source line |
|---|---|---|---|---|---|---|
| 1 | 1277 | loses | [1.21 to 1.36] | loses | [1.04 to 1.09] | <!-- src: BRM:44 --> |
| 5 | 1273 | loses | [1.58 to 2.04] | loses | [0.97 to 1.13] | <!-- src: BRM:47 --> |
| 100 | 1178 | no clear difference | [0.87 to 1.14] | loses | [1.06 to 1.32] | <!-- src: BRM:55 --> |

Predictions written before the blind data existed. Each is reported as met, not met or NOT EVALUABLE; none is a pass or fail of the twin. The removed share is the part of a model's miss that the oracle removes. <!-- src: PRE:172; BRM:61; SYN:111 -->

| Id | Prediction | Status | Values | Source line |
|---|---|---|---|---|
| BP1 | at 1 reading both v0 and v1 lose to hold-last: skill ratio >= 1.05 | met | n 1277; ratio v0 1.2873255088331608, v1 1.0658086507712197 | <!-- src: BRM:65 --> |
| BP2 | at 5 readings neither model beats hold-last: skill ratio >= 1.00 for both | met | n 1273; ratio v0 1.8212436539163022, v1 1.051844123436801 | <!-- src: BRM:66 --> |
| BP3 | at 100 readings the oracle removes at least half of the miss: removed share >= 0.5 for both models | met | n_oracle v0 1178, v1 1178; removed share v0 0.6432141411334705, v1 0.7745125906346406 | <!-- src: BRM:67 --> |
| BP4 | v0 leans warm when idle: bias in the idle regime >= 0.0538 C at one reading | met | bias 0.19768492731628287 C, n 189 | <!-- src: BRM:68 --> |
| BP5 | at 100 readings v0 beats hold-last: skill ratio <= 0.95 | not met | n 1178; ratio v0 1.0063126657866748 | <!-- src: BRM:69 --> |

Leave one session out (QW-4). Rule (a), a skill ratio of 1.05 or less at 1 reading ahead in 3 of 3 folds, was satisfied in 1 of 3 folds (fold i no, ii yes, iii no): not met. Rule (b), a skill ratio of 0.95 or less at 100 readings ahead in at least 2 of 3 folds, was satisfied in 0 of 3 folds: not met. <!-- src: FRM:194-195 -->

## 8.3 Actual vs predicted

The MAE is the mean distance between predicted and actual temperature, in C. The tables below copy, for 1, 5 and 100 readings ahead, the MAE of hold-last, v0 and v1, one table per session, from the same lines as Section 8.2. <!-- src: SYN:25; IRM:89; IRM:91; IRM:94; IRM:102; BRM:42 -->

Run 1 (2026-10-30): <!-- src: IRM:35 -->

| Readings ahead | n | Hold-last MAE (C) | v0 MAE (C) | v1 MAE (C) | Source line |
|---|---|---|---|---|---|
| 1 | 660 | 0.460 | 0.549 | 0.487 | <!-- src: IRM:91 --> |
| 5 | 656 | 1.242 | 1.640 | 1.267 | <!-- src: IRM:94 --> |
| 100 | 561 | 7.930 | 6.388 | 7.542 | <!-- src: IRM:102 --> |

Monday (2026-11-09, second attempt): <!-- src: IRM:36 -->

| Readings ahead | n | Hold-last MAE (C) | v0 MAE (C) | v1 MAE (C) | Source line |
|---|---|---|---|---|---|
| 1 | 1240 | 0.379 | 0.551 | 0.401 | <!-- src: IRM:197 --> |
| 5 | 1236 | 0.714 | 1.595 | 0.722 | <!-- src: IRM:200 --> |
| 100 | 1141 | 6.801 | 6.185 | 6.639 | <!-- src: IRM:208 --> |

Saturday trial set (14 Nov): <!-- src: IRM:37 -->

| Readings ahead | n | Hold-last MAE (C) | v0 MAE (C) | v1 MAE (C) | Source line |
|---|---|---|---|---|---|
| 1 | 2597 | 0.363 | 0.622 | 0.430 | <!-- src: IRM:289 --> |
| 5 | 2593 | 0.478 | 2.027 | 0.870 | <!-- src: IRM:292 --> |
| 100 | 2498 | 3.660 | 4.755 | 4.786 | <!-- src: IRM:300 --> |

Blind session (Sun 2026-12-06): <!-- src: BRM:1 -->

| Readings ahead | n | Hold-last MAE (C) | v0 MAE (C) | v1 MAE (C) | Source line |
|---|---|---|---|---|---|
| 1 | 1277 | 0.403 | 0.518 | 0.429 | <!-- src: BRM:44 --> |
| 5 | 1273 | 0.795 | 1.449 | 0.837 | <!-- src: BRM:47 --> |
| 100 | 1178 | 6.418 | 6.459 | 7.670 | <!-- src: BRM:55 --> |

The other tested intervals of each session are in the results files: run 1, Monday and Saturday in the interval-curve results, and the blind session in its own results. These results are numbers only; the repository holds no chart of actual and predicted temperature traces. <!-- src: SYN:96; MAP:115 -->

## 8.4 Analysis and interpretation

This section lists the findings in the registered labels. "k of 3" is a count of sessions, not a probability. <!-- src: SYN:23; IRM:39 -->

- QI-1, "The model overtakes hold-last as the interval grows". v0: NOT DECIDABLE, a crossover in 1 of 3 sessions (run 1, at 50 readings). v1: INCONSISTENT WITH, a crossover in 0 of 3 sessions. In the blind session neither model has a crossover. <!-- src: IRM:51-52; BRM:57 -->
- QI-2, "Error growth with the interval is mostly load-limited", at intervals 30, 50, 70 and 100. v0: NOT DECIDABLE, mostly load-limited in 1 of 3 sessions and mostly formula-limited in 1 of 3. v1: CONSISTENT WITH, mostly load-limited in 2 of 3 sessions and mostly formula-limited in 1 of 3. Per model, session and interval, each model is compared with its oracle variant, the same model given the CPU realised in the interval step by step (`MAE_oracle`) in place of the CPU of the origin held over the interval (`MAE_causal`): the label is load-limited if the removed share `(MAE_causal - MAE_oracle) / MAE_causal` is at least 0.5 and the leftover ratio `MAE_oracle / MAE_hold_last` is at most 0.95, formula-limited if the removed share is below 0.25 or the leftover ratio is at least 1.05, and mixed otherwise. These are labels of a comparison between error measures, not causes. <!-- src: IRM:54; IRM:56-57; PRE:42; PRE:45; PRE:64 -->
- QI-3, "The lean has the same sign in all sessions". v0 and v1: INCONSISTENT WITH; the sign of the bias differs between sessions at 12 of 12 intervals for each model. <!-- src: IRM:61-62 -->
- QI-4. The first interval at which hold-last's MAE reaches one sensor step of 0.538 C is 2 readings in run 1, 3 in Monday and 7 in Saturday. <!-- src: IRM:64; IRM:66 -->
- QI-5, "The miss depends on CPU level": NOT DECIDABLE for v0 and v1, with 0 of 0 counted intervals. "The miss depends on starting temperature": NOT DECIDABLE for v0, same ranking at 2 of 12 counted intervals, and for v1, at 5 of 12. <!-- src: IRM:68; IRM:70-73 -->
- QW-1, the resting temperature. The opening idle level of the blind session was 51.268 C over 180 readings; the settle range of its last 300 s was 1.614 C, against the registered check of at most 1.076 C; the session is labelled "not settled" and was still scored, as registered. The range of the four idle levels was 3.945 C; class CONSISTENT WITH. Attributing any shift to ambient is NOT TESTABLE: no room reading exists. <!-- src: BRM:16; BRM:73-74; PRE:153; BRM:77 -->
- QW-2, throttling on the hot hold. Its rows are the logger's hardware rows of the whole scored span, one every 15 s: 221 rows, of which 67 were at or above 61 C, and all 67 showed the soft limit: soft limit engaged. The effect of the clock on the miss is NOT EVALUABLE. How many of the 67 rows meet each part of the rule is not reported. <!-- src: BRM:81-83; SYN:160; PRE:158; PRE:184 -->
- QW-3, stability across sessions of the per-session fits. <!-- src: FRM:180 -->

| Pair of sessions | Best taus (s) | Ratio larger / smaller | Tau part | Difference of a (C) | a part | Source line |
|---|---|---|---|---|---|---|
| run 1 and Monday | 30 and 45 | 1.500 | stable | 1.640 | not stable | <!-- src: FRM:182 --> |
| run 1 and Saturday | 30 and 60 | 2.000 | NOT DECIDABLE | 3.337 | not stable | <!-- src: FRM:183 --> |
| Monday and Saturday | 45 and 60 | 1.333 | stable | 4.977 | not stable | <!-- src: FRM:184 --> |

Overall structure: not stable, with 2 of 6 parts stable, 3 not stable and 1 not decidable. The slope b by session, with no rule: run 1 0.18223, Monday 0.21978, Saturday 0.31725. The prediction written before the fit and after the three earlier sessions had been looked at, that a would be "not stable" for at least one pair of sessions, was met. <!-- src: FRM:186; FRM:188; FRM:190; PRE:3; PRE:99 -->

What these results cannot show, in the words of the results files: "One board, one room, one sensor with a 0.538 C step. A generator of the same kind as run 1; no new program." "Blind to the models and to the schedule only: the rules were written after three other sessions had been looked at." "The oracle variants use information not available at prediction time and are descriptive only." For the per-session fits: "The scheme is held out by construction, not blind: the grid, the form and the metrics were chosen after all three sessions were seen." <!-- src: BRM:87-89; FRM:274 -->

Questions these results raise and do not answer: why accuracy differs between sessions; why the opening idle level of the blind session differs from the earlier levels, and why its opening window did not settle; why QI-1 for v0, QI-2 for v0 and QI-5 are NOT DECIDABLE; why both models lose to hold-last at one reading ahead, and why leave-one-session-out rules (a) and (b) are not met; how much of the error is quantisation, which is NOT DECIDABLE here; and the value of the soft limit on this board and the effect of the clock on the miss. These questions are future work (Section 9). <!-- src: SYN:96; IRM:61-62; FRM:186; BRM:16; BRM:73-77; IRM:51-57; IRM:70-73; BRM:65; FRM:194-195; RDG:112; SYN:269; BRM:83 -->
