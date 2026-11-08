# Pi temperature model v0: frozen before the application-level session (2026-11-08)

**STATUS: FROZEN. EXPLORATORY origin. NOT VALIDATED.** Model v0 is the CPU-only first-order fit of `notes/PI_FORMULA_RESULTS_2026-11-07.md`, fitted on data that had already been analysed. It is frozen here so that the data of the application-level session (planned for Monday 2026-11-09, `notes/PI_APPS_SESSION_RULES_2026-11-08.md`) can serve as a test it has not seen. Nothing here says the Pi will or will not overheat, and nothing here explains the physics.

The machine-readable copy is `notes/PI_MODEL_V0_FROZEN_2026-11-08.json`. This note and that file are frozen by the commit that adds them.

## 1. What v0 is

- **Form.** First-order forced response, CPU only: `dT/dt = (T_ss - T) / tau`, with `T_ss = a + b * cpu%`. One timescale.
- **Prediction.** With `cpu_utilization` held forward as a piecewise-constant load from each reading (rules note section 2), `T_hat(origin + h) = T(origin) * exp(-h/tau) + a * W + b * Icpu`, where `W = 1 - exp(-h/tau)` and `Icpu` is the exact exponentially weighted integral of the held load over the horizon (`notes/PI_FORMULA_RULES_2026-11-07.md` section 5). For a load that stays constant: `T(origin) * exp(-h/tau) + (1 - exp(-h/tau)) * (a + b * cpu%)`.
- **Parameters: the BOTH-FOLD fit** (fit JSON `analysis.fits.both.M1`, 2856 pairs). It is the in-sample REFERENCE fit of the formula run (rules note section 6: "never reported as a test").

| Parameter | Value in the JSON (full digits) | Printed in the results note, section 4 | Match |
|---|---|---|---|
| a (C) | 52.843074666732754 | 52.8431 | yes, same when rounded to the printed digits |
| b (C per percentage point of cpu%) | 0.16035806613933715 | 0.16036 | yes |
| tau (s) | 20.0 | 20 | yes |
| d (memory) | 0.0 (not in the model) | not reported ("memory effect not identified", section 8) | n/a |
| T_ss at 100% CPU (C) | 68.87888128066646 | 68.88 (section 4), 68.879 (section 12) | yes |

## 2. Inputs and provenance

| What | Path | sha256 |
|---|---|---|
| Fit JSON (git-ignored scratch, read-only here) | `notes/_formula/fit_run1_2026-11-07.json` | `3b1549aa49aea72d4c94b0dbe7c74ec1c38e3ce419af93f79e0724c02e04e5e4` |
| Results note (commits 8bd6c65, 60c9e47) | `notes/PI_FORMULA_RESULTS_2026-11-07.md` | `8d5af772701e549162317075b763b2365d3f4562c318b43fbb88f05603af487e` |
| Rules note (commit a04fee7) | `notes/PI_FORMULA_RULES_2026-11-07.md` | `589afb8c2da073d443b7ce16807dd5537cb3a88cfe305a1edf5238901181c5b8` |
| Fit tool (commit 6f519c1, with `tests/test_fit_pi_thermal_formula.py`) | `scripts/fit_pi_thermal_formula.py` | `9b425a717b2b4f91805b4d2ab4e237d30c315c007abe1fd415e38fcd0e05fee7` |
| Receiver log of run 1 (not tracked by git) | `notes/_pi_runs/receiver_20261030T051323Z.jsonl` | `80542581cbc3ff3f621c8df9861c24d6a213cab699f1304fd23da077989e4104` |
| Stimulus log of run 1 (not tracked by git) | `notes/_pi_runs/stimulus_pred1.jsonl` | `feaea8fbe9d2805e4b57121eeb40db73ecfb6d09ec8afeb403ca301ae3278386` |

## 3. The envelope: what the fit saw

A model statement outside this range is an extrapolation.

| Quantity | Observed in run 1 | Source |
|---|---|---|
| Temperature (C) | minimum 47.774, maximum 70.908; nothing reached 75.0 | results note section 2 (anchor Z1) |
| Mean cpu% in the four 90 s CPU holds, repeat 1 | 24.981 / 49.505 / 74.052 / 98.462 | results note section 2 (anchor Z3) |
| Same, repeat 2 | 24.608 / 48.599 / 72.73 / 96.731 | results note section 2 (anchor Z3) |
| Median memory_utilization of the training folds (%) | R1 22.25, R2 22.37, both 22.36 (memory is not a v0 input) | fit JSON `analysis.memory_median_pct` |
| Single cpu_utilization readings (%) | 0.0 to 100.0 (761 readings) | DERIVED, see below |
| Single memory_utilization readings (%) | 20.54 to 57.15 over the whole log (22.14 to 57.15 inside the two folds) | DERIVED, see below |
| Hold length | 90 s | results note sections 5 and 12 |
| CPU frequency | not modelled; 139 of 151 readings at or above 60 C were at 1400000 kHz | results note section 9 |

DERIVED (the two raw-range rows are in neither the fit JSON nor a committed note): `scripts/fit_pi_thermal_formula.py` `load_data()` imported read-only on the two logs of section 2, minimum and maximum of the returned cpu and memory readings, on 2026-11-08. The logs were not modified.

## 4. What v0 is NOT

- **Not validated.** The data it was fitted on was seen before; the held-out scores in the results note are between two repeats of one schedule in one session.
- **Not a forecast.** It is told the CPU load that actually followed the origin. Hold-last is not. "Better than hold-last" means only "closer when given the realised load" (results note section 7).
- **The plateau is the fast part only.** T_ss at 100% CPU is 68.88 C, below the 70.908 C that the same run reached (the 100% holds were still rising at the end of 90 s; results note section 12). A single-timescale model levels off at its plateau by construction.
- **One timescale.** The traces show a fast part (about 20 s) and a slower continued rise; v0 holds only the fast part.
- **tau and the plateau are not well identified.** The three best tau (20, 15, 30 s) give a plateau at 100% CPU spread over about 1.15 C, more than the 0.54 C margin (results note section 5). The intercept a differed by 0.90 C between the two single-fold fits (section 4 and section 6).
- **No memory.** "Memory effect not identified" (results note section 8); CPU and memory never ran together, so their joint behaviour is outside the envelope.
- **No CPU frequency or governor.** b mixes cpu% at different clock speeds.
- **One Pi, one run, one phone-hotspot link.**

## 5. Pre-registered expectations for Monday's data

Written on 2026-11-08, before any application-level data exists. They are expectations, not results; the session rules note fixes how v0 is scored.

- **E1.** v0 will under-predict temperature late in sustained high-load phases once readings exceed about 69 C. (Read as: negative signed bias, prediction minus actual, on pairs whose target reading is above 69.0 C in sustained high-load phases. 69 C is about the fitted plateau of 68.88 C.)
- **E2.** v0 will beat hold-last at long horizons only to the extent that the realised load is known. (v0 is given the realised cpu_utilization of the session, so any gain over hold-last is a what-if with known load, not forecasting skill.)
- **E3.** If any Monday reading exceeds 70.908 C, that reading lies outside the envelope of section 3, and any model statement about it is an extrapolation.

No other expectation is registered. A result that disagrees with E1 to E3 is reported as a mismatch, not adjusted.

## 6. v0 is frozen

No parameter, grid, fold, horizon, margin or scoring rule of v0 changes after the commit that adds this note. Any later model is **v1 or higher** and must be labelled as **fitted after seeing the Monday data**; the Monday data is then no longer an out-of-sample test for that model.
