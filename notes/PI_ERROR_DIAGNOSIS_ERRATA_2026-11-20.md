# Errata to the Pi twin error diagnosis results (2026-11-20)

**EXPLORATORY. NOT VALIDATED.** This file corrects how two classes of `notes/PI_ERROR_DIAGNOSIS_RESULTS_2026-11-20.md` must be read. It changes no result, no registered rule, no threshold and no tool. The results files and the tool are unchanged and are not edited by this file. No electrical-draw measurement exists on a Pi 3 B+; CPU %, memory % and temperature only. "Consistent with" is not a statement of cause.

Files referred to (sha256 of the LF-normalised text, as recorded when this file was written):

| file | sha256 (LF) |
|---|---|
| `notes/PI_ERROR_DIAGNOSIS_RESULTS_2026-11-20.md` (called R below, cited by line) | `03babfab67eb8fcdc26221e787e57f03ed0bd896d85a41b35994647eb5844e23` |
| `notes/PI_ERROR_DIAGNOSIS_RESULTS_2026-11-20.json` | `a7b08c4203d926c5d6800f45e44e4e16612d0c196a013839b4905981faa65677` |
| `notes/PI_ERROR_DIAGNOSIS_PLAN_2026-11-20.md` (note B, the registered rules, cited by line) | `e41a3a6502a3deac0184fa59cbfb257fd156e900d39d32325c43e97ffc684ebf` |
| `scripts/diagnose_pi_errors.py` | `b9ee24e9a51b77e079ff0c95469fbc8c43099abdde18c1ae009a3c09d80b52aa` |

## 1. E9, test 9a: CONSISTENT WITH is a start-state artefact; the reading is NOT DECIDABLE

**What R says.** R line 34 and line 256: E9, 9a, **CONSISTENT WITH**. R lines 258 to 266 give, per Monday hold, "late level minus start reading" and mean CPU; R line 268 gives the four level means, `(mean cpu, mean rise)` = (26.0, 8.64), (53.1, 5.80), (78.2, 8.93), (99.2, 20.98), and the three secant slopes (C per CPU point) **-0.105, 0.125, 0.574**, and the Saturday windows' mean rise, 9.052 C.

**The registered rule (note B line 110), unchanged.** 9a is CONSISTENT WITH iff the secant slope increases at each of the three consecutive level steps AND the Saturday 25 % windows lie within 1 s (0.538 C, note B line 14) of the Monday 25 % holds. Both clauses are met by the numbers in R: -0.105 < 0.125 < 0.574; and 9.052 - 8.644 = 0.408 C, under 0.538 C (8.644 is the unrounded level-1 rise, `explanations.E9.levels[0].rise` in the JSON). The class in R is the correct output of the rule as registered.

**What the measured quantity mixes.** The quantity is the mean temperature of the last 60 s of a hold minus the reading at the hold's start (R line 47: the last reading at or before the declared start). The start readings differ a great deal between holds. They are not in R; they were read once, read-only, with the tool's own helpers (`last_at_or_before`, `hold_level`) on the Monday receiver recording. The "late level minus start" column reproduces R lines 260 to 266 to three decimals; the CPU column is R's.

| Monday hold | start reading (C) | late level (C) | late level minus start (C) | mean CPU (%) |
|---|---|---|---|---|
| A1_alone | 49.388 | 59.556 | 10.168 | 27.629 |
| A2_alone | 52.078 | 59.260 | 7.182 | 25.230 |
| A4_alone | 51.540 | 60.121 | 8.581 | 25.104 |
| A1_A2 | 52.616 | 62.703 | 10.087 | 52.511 |
| A1_A2_A3 | **62.300** | 63.806 | **1.506** | 53.594 |
| A1_A2_A3_A4 | 63.914 | 72.845 | 8.931 | 78.187 |
| full_load | 55.844 | 76.826 | 20.982 | 99.184 |

- The start readings span 49.388 to 63.914 C (14.526 C).
- `A1_A2_A3` starts at 62.300 C and its late level is 63.806 C; its rise is 1.506 C (R line 264). In the results JSON its start reading is reading index 947, which is also the index of the 300 s reading of `A1_A2` (`explanations.E2.holds.monday`, fields `i0` and `i300`): the hold began where the previous hold ended.
- Level 2 (R line 268, 53.1 % CPU) is the mean of 10.087 C and 1.506 C = 5.80 C. It lies below level 1 (8.64 C at 26.0 % CPU), so the first secant slope is negative (-0.105). The mean rise is not monotone in the CPU level: 8.64, 5.80, 8.93, 20.98. What is monotone is the sequence of the three slopes, which is all that clause 1 of the rule tests.
- Sizing only, arithmetic on R's numbers, not a registered test, and no class changes: if level 2 used `A1_A2` alone (10.087 C at 52.511 %), the three secant slopes would be 0.054, -0.045 and 0.574, which do not increase at each step. With `A1_A2_A3` in, they do.

**Reading.** The 9a class is met through this start-state artefact: a rise measured from a start reading that is already close to the late level (62.300 against 63.806 C) lowers level 2 and makes the first slope negative. It is **not** to be read as support for a convex `T_ss(cpu)`. The correct reading of 9a is **NOT DECIDABLE**. Note B had already written this before the run (line 111: "the late levels are not steady states", "hold lengths differ ... and so do start states", "I expect NOT DECIDABLE"); the rule as registered has no clause on start states, so its mechanical output was CONSISTENT WITH. The registered rule is unchanged, R is unchanged, and this errata changes no result. 9b (C3 against C1, quoted at R line 270) is recorded and does not decide (note B line 110).

## 2. E2, test 2a, model v0: CONSISTENT WITH is close to an arithmetic consequence of tau = 20 s

**What R says.** R line 14: E2, v0, **CONSISTENT WITH**; R line 15: E2, v1, **NOT DECIDABLE**. The tables are R lines 89 to 99 (Monday, 7 holds) and lines 101 to 110 (Saturday, 6 windows). The rule is note B line 52: the actual late rise `T(start+300 s) - T(start+120 s)` is at least 1 s (0.538 C) in at least 5 of 7 Monday holds and 4 of 6 Saturday windows, and the model's late-rise error is at most -1 s in at least the same numbers. Counts from R's tables: the actual late rise is at least 0.538 C in 5 of 7 Monday holds (A4_alone and A1_A2_A3_A4 are 0.000; `A1_A2_A3`, at 0.538, is exactly one step) and in 6 of 6 Saturday windows (smallest 1.076 C); the v0 error is at most -0.538 C in 6 of 7 Monday holds and 6 of 6 Saturday windows. The class in R is the correct output of the rule as registered.

**Why the class is not independent evidence.** In the free run of note B test 2a, the model starts from the start reading and uses the realised CPU path. The frozen v0 has tau = 20 s (`models.v0.tau_s` in the JSON), so at 120 s the share of an initial gap to its steady state that is left is exp(-120/20) = 0.0025. For a hold whose CPU stays roughly constant after the first two minutes, the predicted late rise is therefore close to zero by construction, and the error is close to minus the actual late rise. This is what the tables show: the predicted late rise of v0 (the JSON field `explanations.E2.holds.*.pred.v0`, equal to actual plus error in R) is within 0.12 C of zero in 11 of the 13 holds (largest of the 11: -0.111 C). The two exceptions are `A1_A2` (-0.264 C) and `A1_A2_A3_A4` (-0.543 C); their realised CPU paths were not examined for this errata. So for v0, CONSISTENT WITH says that the recorded temperature kept rising by at least one sensor step after 120 s in most holds while a 20 s model predicts about none. That is a description of the recorded late rise, which note B line 54 already stated ("TESTABLE NOW as a description of the late rise"). It does not separate a missing slow part from E9 or E4: note B line 53 ("the same late rise would follow from E9 or E4") and line 54 ("separating E2 from E9 and E4 NEEDS NEW DATA").

**Model v1 (tau = 60 s, `models.v1.tau_s`).** The errors are mixed, not one-sided: 8 of the 13 are positive and 5 negative (R lines 93 to 99 and 105 to 110), from -1.313 C (`full_load`) to +0.832 C (`A4_alone`). The error is at most -0.538 C in 1 of 7 Monday holds (`full_load`) and 1 of 6 Saturday windows (`T01_A1_b1`, -0.784 C); the actual late rise is under 0.269 C in 2 of 7 Monday holds and 0 of 6 Saturday windows. Neither clause of the rule is met, so the class is NOT DECIDABLE, as in R. Note B line 53 also records that the Monday holds are in-sample for C1.

## 3. Wording in another committed note (not edited)

`notes/PI_TEMP_ACCURACY_RESEARCH_2026-11-20.md` quotes these classes and is not edited by this file.

- Line 98 says the hold `A1_A2_A3` has a negative "second secant slope". The negative slope is the **first** one (-0.105, R line 268); the second is 0.125. The same line reads E9 as not supporting a convex curve, which agrees with section 1 above.
- Lines 49 and 116 (E2 for v0, and the candidate "a second, slower time constant") are to be read with section 2: the E2 v0 class describes the recorded late rise and is close to a consequence of tau = 20 s.

## 4. What this errata does not do

- It does not re-run the tool, change a rule, a threshold, a class in R, or any number in R. A re-run is allowed only after a bug shown by a new failing test; none was found.
- The seven start readings and the late levels in section 1 were read once, read-only, from the recorded Monday session with the tool's own helpers; they are not in R and were not part of the registered run. The sizing line in section 1 is post-hoc arithmetic on R's numbers.
- It does not say that `T_ss(cpu)` is linear or convex. The holds (300 to 360 s) are not shown to reach a steady state at any CPU level (note B line 111); a decision on E9 needs the new data listed in note B section 4.

Registered notes and results files: each carries the line "EXPLORATORY. NOT VALIDATED." and "Amendments: none" (note A `notes/PI_NEXT_VALUE_EVAL_DESIGN_2026-11-20.md`, lines 3 and 194; note B, lines 3 and 178; the evaluation results `notes/PI_NEXT_VALUE_EVAL_RESULTS_2026-11-20.md`, lines 3 and 929; R, lines 3 and 301). This errata is a separate file; it is not an amendment to any of them.

Amendments: none.
