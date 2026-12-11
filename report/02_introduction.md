# 2 Introduction

## 2.1 Motivation

The repository sorts digital counterparts of a physical object by the direction of automated data flow: a digital model has no automated flow, a digital shadow has a one-way flow from the physical object to the digital one, and a digital twin has a flow both ways (Section 3). The physical object of this work is a Raspberry Pi 3 B+ single-board computer, and its digital counterpart is the Thing `pi_0` in Eclipse Ditto, called the twin in the project. In the code, data flow from the Pi to the twin only; no note names the class of `pi_0`. <!-- src: README.md:13; MAP:153; MAP:157; MAP:180; SYN:1 -->

The professor's question, as quoted in the docstring of the question tool `scripts/ask_pi_twin.py`, is: "Will running Grafana on the Pi now result in overheating? The Pi should be able to use the current data on the cpu load, memory, current temp, etc. together with the prediction model to answer such a question." <!-- src: scripts/ask_pi_twin.py:12-13 -->

No single purpose has been chosen for the twin. An earlier note lists candidate purposes: monitoring and alerting, prediction, what-if load planning, and a reference method for checking the twin against the board. <!-- src: SDP:17; PBR:11 -->

## 2.2 Main goal

I set out to build an Eclipse Ditto twin of a Raspberry Pi 3 B+ that receives the Pi's measured features through a laptop receiver, and to compare temperature models v0 and v1 with a hold-last reference by evaluating their predictions of the Pi's temperature 1 to 100 readings ahead using recorded sessions. <!-- src: notes/REPORT_INPUTS_2026-12-08.md:11 -->

The plan for this part of the work, called Phase 1 in the project notes, included a tool on the laptop that applies the interval cards QI-1 to QI-5 to the existing logs; two fits on the laptop, QW-3 and QW-4; and one sitting with the Pi on Sun 6 Dec, the blind session. A card is a rule registered in a committed note. For the blind session the rules were frozen before any data of the session existed; the data of the three earlier sessions had already been recorded and looked at. <!-- src: PLAN:1; PLAN:11; FRZ:3; FRM:274; IRM:31; BRM:88 -->

## 2.3 Research questions

Terms. A reading is one temperature value, about 3 s apart. The interval is how many readings ahead a prediction looks. Hold-last predicts that the temperature stays at its value at the origin, the reading from which the prediction is made; it is the reference. MAE, the mean absolute error, is the mean of the absolute differences between prediction and actual temperature. The skill ratio is the MAE of a model divided by the MAE of hold-last. The oracle is a model given the CPU actually realised in the interval; it is descriptive only. The lean of a model is its bias, the mean of prediction minus actual temperature. The sensor step is 0.538 C. <!-- src: SYN:25; IRM:44 -->

The overall question is Q-INTERVAL: how the error of the two temperature models, v0 and v1, depends on the prediction interval. Research questions RQ1 to RQ11 each come from one registered card and each asks about what was measured. One further descriptive question, which has no registered card, covers Section 8.1. <!-- src: SYN:29; SYN:31-45 -->

- RQ1 (QI-1). Does a model overtake hold-last as the interval grows? <!-- src: SYN:35 -->
- RQ2 (QI-2). Is the growth of a model's error with the interval mostly load-limited, measured by the gap between the model and its oracle? The labels name a comparison between error measures, not a cause. <!-- src: SYN:36; IRM:54; IRM:56-57; PRE:42; PRE:45; PRE:64 -->
- RQ3 (QI-3). Does the lean of a model have the same sign in all sessions? <!-- src: SYN:37 -->
- RQ4 (QI-4). At which interval does hold-last's MAE reach one sensor step? <!-- src: SYN:38; IRM:64 -->
- RQ5 (QI-5). Does the miss of a model depend on the CPU level or on the starting temperature? <!-- src: SYN:39 -->
- RQ6 (QW-3). When one model of the same form is fitted to each session separately, are the time constant and the intercept stable across sessions? <!-- src: SYN:40 -->
- RQ7 (QW-4). When the model is fitted on two sessions and scored on the session left out, is its skill ratio 1.05 or less at one reading ahead in 3 of 3 folds, and 0.95 or less at 100 readings ahead in at least 2 of 3 folds? <!-- src: SYN:41; PRE:103-105 -->
- RQ8 (K1 to K6). In the blind session, at one reading ahead, does each model meet the criteria K1 to K6? In the words of the evaluation note: "K1 overall skill against hold-last of at least 0.1 step; K2 near idle not worse than hold-last; K3 under load skill of at least 0.1 step; K4 absolute bias at most half a step; K5 exact share gain of at least a tenth of hold-last's misses; K6 lower MAE than hold-last in at least two thirds of the blocks." <!-- src: SYN:42; NVR:61 -->
- RQ9 (BP1 to BP5). In the blind session, are the five predictions written before its data existed met? <!-- src: SYN:43 -->
- RQ10 (QW-1). Is the resting temperature of the blind session, the mean temperature of its opening idle window, consistent with a shift of the baseline: do the four idle levels, the three earlier ones and this one, span a range of at least 0.538 C and at least twice 0.968 C, the range of the Saturday pre-window means? <!-- src: SYN:44; PRE:163; PRE:165-166 -->
- RQ11 (QW-2). On the hot hold of the blind session, does the soft limit engage on this board, judged from the throttle flags and the arm clock in the logger's hardware readings at 61 C or more, and is there a clock effect on the miss of a model? <!-- src: SYN:45; PRE:182; PRE:184-185; PRE:187 -->

A descriptive question for Section 8.1. This question has no registered card: of the messages the sender sent, how many did the receiver apply, how many were missed, and how long did a message take from the Pi to the Ditto acknowledgement? <!-- src: SES:302; SES:304; SES:305; SES:317; RUNS:35; RUNS:38; RUNS:39; RUNS:40; RUNS:62 -->

The plan also named a second question, Q-WHY, about why the models miss. It is not one of the research questions above: it is open and is listed as future work (Section 9.3). <!-- src: SYN:29; PLAN:193; notes/REPORT_SKELETON_2026-12-08.md:348; notes/REPORT_SKELETON_2026-12-08.md:352 -->

## 2.4 Contributions

This work contributes: <!-- src: MAP:48 -->

- The Pi path of the twin: a sender on the Pi that measures four features and sends them over HTTP; a protocol module shared by sender and receiver; a receiver on the laptop that validates, orders and de-duplicates messages and writes them into the Ditto Thing `pi_0`, created from the Type `PiType`; and a read-only staleness monitor. <!-- src: MAP:154; MAP:155; MAP:156; MAP:157; MAP:160 -->
- The temperature models v0, which is frozen, and v1, which is a candidate only; and an offline question tool on the laptop that reads a receiver log and the frozen v0 and writes nothing to Ditto. <!-- src: scripts/ask_pi_twin.py:3-5; VZERO:1; VZERO:3; notes/PI_MODEL_V1_CANDIDATE_2026-11-14.json:2; MAP:182 -->
- The registered tools and checks: rules registered in a committed note, before the data existed for the blind session only; three tools with their tests, for the interval cards, for the blind session and for the per-session fits; a scorer, schedule, criteria and runbook for the blind session, tested and hashed before the sitting; and a rule that each tool runs once on the real inputs. <!-- src: SYN:51-53; FRZ:3; PRE:213; IRM:31; BRM:88 -->
- The recorded results of Section 8, including the result at one reading ahead: both v0 and v1 lose to hold-last in each of the four scored sessions. <!-- src: SYN:96; IRM:91; IRM:197; IRM:289; BRM:44 -->
