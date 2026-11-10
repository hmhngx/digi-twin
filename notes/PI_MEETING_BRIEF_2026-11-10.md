# Meeting brief: Prof. Siddiqui, Tuesday 10 Nov 2026, 4:30 PM

Speak from this page. Short sentences. Only what is traced to a file or a log. Anything shown from Monday is **recorded**, and I say so. Exploratory work: one Pi, one session.

## 1. The four items from the Friday 6 Nov plan

1. **Prediction model.** Model v0 is built and frozen. It was scored once on the new Monday data. It under-predicts.
2. **Factors that raise the temperature.** Research note written: `notes/PI_TEMPERATURE_FACTORS_RESEARCH_2026-11-10.md`.
3. **Synchronise under different workloads.** The Monday session: 15 phases, 14 app starts and stops. The 80 C guard did not trip.
4. **A simple interface.** A command-line tool, `scripts/ask_pi_twin.py`. It is not a user interface with windows.

## 2. Which apps were used

- **A1: ffmpeg** encoding a generated test pattern. A real program.
- **A2: xz** compressing random bytes. A real program.
- **A3:** a Python script that holds 150 MiB and touches it once a second. A scripted workload, **not** a real application.
- **A4:** a Python script that hashes a buffer in a loop. A scripted workload, **not** a real application.
- **burn4:** four busy loops, one per core, for the full-load phase.
- **Grafana was NOT measured.**

## 3. Two attempts

- **Attempt 1** was aborted during `A2_alone`, because the data path stalled. The cause is not established. Logs are kept. It was not scored.
- **Attempt 2** completed: 15 of 15 phases.

## 4. Results (Monday, attempt 2)

- 1570 samples, numbered 0 to 1569, no gaps, no duplicates.
- Peak **77.902 C**, one reading, in the full-load phase.
- **55** readings above 75.0 C. **54** of them were in full load. **None** at or above 80.0 C.
- In full load the temperature first went above 75 C at 180.2 s (75.212 C). It had not levelled off at 360 s: the 30-second averages over the last 150 s rose 75.212, 75.535, 76.127, 76.611, 77.041 C.
- **v0 under-predicts.** Bias (prediction minus reading): -1.3 to -2.6 C over the whole session; -2.6 to -5.3 C in full load and final rest; -5.119 C (n 1182) for readings above 69.0 C.
- v0 beat the "hold the last reading" baseline only at 120 s and longer. At 15, 30 and 60 s the baseline had the lower error.
- Is it a fair test? Only as a what-if: the scorer gives v0 the realised CPU load; the baseline gets no such help.
- No accuracy criterion was set in advance, so I give the errors and no pass or fail. No claim about overheating.

## 5. What the tool does and does not do

- It reads the **newest sample from the receiver's log file**. It does not read the twin. Read-only, no network.
- It says **CANNOT TELL** outside the data: above 70.908 C, or a load of 75 % CPU or more held longer than 90 s.
- Memory is judged on **its own line**. Memory is not in the temperature formula.
- "(inside the range of the data)" covers only temperature and hold length, **not memory**. In v0's data memory ran from 20.54 % to 57.15 % (single readings), and memory and CPU were never raised together (`notes/PI_MODEL_V0_FROZEN_2026-11-08.json`, lines 86 and 90).
- Until now it has only been run on recorded logs and test data, **never on a live feed**. If the live demo works, that is its first live run.

## 6. Storing predictions

- Predictions are kept in a **separate answers log** (`--answer-log`), one line per answer.
- Writing them into the twin is **designed** (option B of `notes/PI_PREDICTION_TO_TWIN_DESIGN_2026-11-08.md`) but **not written and not tested**.
- The design note's recommendation: "Do A now (it is done) and B later, only if the professor asks for the value in the twin, and only after a human has reviewed the script." Its reason for not writing B before today: nothing about B can be tested without the live stack, and the live stack must not be disturbed before a demo.
- Do not say it needed a structure change. Option B adds one new feature with a call the repo already uses. Whether the live Ditto accepts it is not verified.

## 7. Synchronisation: what supports it

- On Monday the receiver logged Ditto's answer as **ok for 1569 of 1570** samples. The one failure is seq 1453, cause not established. It fell after the runner had finished.
- That is what supports "synchronised". The InfluxDB and Grafana legs were **not verified**.
- The repo's Grafana dashboard file has **no pi_0 panel** (searched: no match; its four panels are about the cluster nodes).

## 8. One correction to tell him

The Sun 8 Nov email said the session was planned for "Monday morning". It actually ran **Monday night**: 22:21 to 23:23 on Mon 9 Nov (UTC-05:00), from the runner's log.

## 9. Likely questions and honest answers

**Why can't the tool answer the heavy case, when you ran it Monday?** Its default range is the 30 Oct data, on purpose: that is what v0 was fitted on, and Monday is the test it was not fitted on. By the tool's own rules, adding Monday's range would make it say NO OVERHEATING PREDICTED for a load where the real Pi reached 77.902 C and v0's maximum is 68.86 C.

**How accurate is v0?** It under-predicts: -1.3 to -2.6 C bias over the session, -2.6 to -5.3 C in full load, -5.119 C above 69 C. It beat the baseline only at 120 s and longer, and that is a what-if. I do not call it accurate.

**Why is there a "101.56 % used" line?** The tool adds the program's memory points to the memory in use now and does not cap the sum at 100. Over 100 % means the program would not fit. In that rehearsal the recorded state was 21.56 % and the question added 80 points. It is how the tool prints, not a reading.

**Why wasn't Grafana measured?** It was a candidate in the apps runbook ("if a binary for this Pi's architecture exists"), but not one of the four chosen. I have no recorded reason. The tool can still answer a what-if for any program if we describe its CPU and memory use.

**Does the twin store predictions?** No. They go to a separate answers log. Storing them in the twin is designed, not written, not tested.

**Is the twin synchronised live?** On Monday, Ditto answered ok for 1569 of 1570 samples. I did not verify InfluxDB or Grafana. Today it depends on how the receiver is started: in dry-run mode nothing goes to Ditto.

**Did the Pi throttle?** I do not know. The sender logs `scaling_cur_freq`, which the Linux kernel docs say may not reflect the real clock; it read 1.4 GHz in all 100 full-load readings, which does not settle it. Reading `vcgencmd measure_clock arm` during a load would; not done. The official pages also disagree on the soft limit (60 C or 70 C); see the research note.

**What if the Pi is already hot when you ask?** The tool says OVERHEATING PREDICTED, because its predicted maximum includes the current reading. I saw this on a cut copy of the Monday log at the 77.902 C reading.

**What is v1?** A possible refit on the Monday data, scored on a new run. Not done, not promised for today.
