# Why a Raspberry Pi temperature model misses the next reading, and what public sources suggest: research note (2026-11-20)

**EXPLORATORY. NOT VALIDATED.** Research only: no model is fitted, changed or run here, and nothing is sent to the Pi. The earlier note `notes/PI_TEMP_PREDICTION_RESEARCH_2026-11-14.md` (sha256 starts 6571474d) is not edited; its sources S1-S20 are cited here only by their ids. This note says nothing about what the Pi will or will not do. It is the last step of the task of 2026-11-20: the evaluation of note A (`notes/PI_NEXT_VALUE_EVAL_DESIGN_2026-11-20.md`, results `notes/PI_NEXT_VALUE_EVAL_RESULTS_2026-11-20.md`) and the diagnosis of note B (`notes/PI_ERROR_DIAGNOSIS_PLAN_2026-11-20.md`, results `notes/PI_ERROR_DIAGNOSIS_RESULTS_2026-11-20.md`) found that v0 and v1 C1 do not beat hold-last at one step, and this note asks what the public literature says about each explanation (E1 to E11) and about candidate improvements.

## 0. How the sources were read (read this first)

- All fetches were made on **2026-11-20**. The WebFetch tool is a *summarising* tool: a small model reads the page and returns text, sometimes only the first part verbatim and the rest as its own summary. The fetches were made through the web-fetch helper agent, which stands in for the tool; I took its report as the tool's rendering. **Where a report said a part was only a model summary, I did not rely on that part.** Everything else in this note is my paraphrase, marked as such where it is my reasoning.
- Status words: **FETCHED** = read on the page. **FETCHED-PDF** = the fetch tool could not summarise the PDF but saved the file, and I read the saved pages myself with the Read tool (as page images). **SECONDARY** = fetched, but a mirror or a non-primary page. **SEARCH ONLY** = seen in a search result, or a fetch failed: **not verified, no claim rests on it.**
- At most one short phrase is quoted per source. No claim is taken from a search-result snippet. No query contained anything from this repository (only generic technical words).
- Wording: the quantity that the sources call by another name is called "heat generation" here; this project measures CPU %, memory % and temperature only. Observed rises of our own are worded "followed by a rise of X C relative to the pre-window in these trials on this board" where they appear.
- Facts about our data come from the result files named in section 0 (file given), not from the web.

## 1. Sources

| ID | Source | Read | Status |
|---|---|---|---|
| R1 | "Forecasting: Principles and Practice", chapter 5 page (page title "5 The forecaster's toolbox"; authors and edition are not shown in the text read): https://otexts.com/fpp3/simple-methods.html and https://otexts.com/fpp3/accuracy.html (the same chapter page under two URLs) | verbatim: characters 0-39948 (section 5.2, the naive method) and the part from 39954 (sections 5.8 "Scaled errors" and 5.9 "Scale-free comparisons using skill scores"); the part between was not read | FETCHED |
| R2 | Same book, chapter 7 page (page title "7 Time series regression models"): https://otexts.com/fpp3/forecasting-regression.html | verbatim from character 39940 on; section 7.6, the subsection "Ex-ante versus ex-post forecasts" | FETCHED |
| R3 | Ben Taieb, Bontempi, Atiya, Sorjamaa, "A review and comparison of strategies for multi-step ahead time series forecasting based on the NN5 forecasting competition", arXiv:1108.3259 (submitted 16 Aug 2011; no journal reference shown on the page): https://arxiv.org/abs/1108.3259 | abstract page only; the body was not read | FETCHED (abstract) |
| R4 | Linux kernel source mirror, `drivers/thermal/broadcom/bcm2835_thermal.c` ("Driver for Broadcom BCM2835 SoC temperature sensor"; page footer: linux revision v6.19-rc8-185-g2687c848e578): https://codebrowser.dev/linux/linux/drivers/thermal/broadcom/bcm2835_thermal.c.html | whole file (282 lines) | SECONDARY (a source-code mirror) |
| R5 | Linux kernel documentation, "CPU Performance Scaling" (development docs 7.4.0-rc3; the ondemand, conservative and schedutil sections): https://docs.kernel.org/admin-guide/pm/cpufreq.html | whole page | FETCHED |
| R6 | Diversi, Bartolini, Benini, "Thermal model identification of computing nodes in High Performance Computing systems", IEEE Transactions on Industrial Electronics 67(9):7778-7788, 2020 (the accepted manuscript of the University of Bologna repository): https://cris.unibo.it/bitstream/11585/788553/1/TIE2020.pdf | all 12 pages, read by me as page images (cover pages, text, tables, figures, references) | FETCHED-PDF |
| R7 | Bottegal, Pillonetto, Hjalmarsson, "Bayesian kernel-based system identification with quantized output data", arXiv:1504.06877 (submitted 26 Apr 2015, to IFAC SysId 2015): https://arxiv.org/abs/1504.06877 | abstract page only | FETCHED (abstract) |
| R8 | Zhang, "Thermal Tracking and Estimation for Microprocessors", dissertation, University of Maryland, 2016 (degree name not shown on the page): https://drum.lib.umd.edu/handle/1903/18348 | abstract and metadata only; the PDF was not opened | FETCHED (abstract) |
| R9 | Raspberry Pi kernel tree, `arch/arm/boot/dts/broadcom/bcm283x.dtsi` (branch rpi-6.6.y): https://raw.githubusercontent.com/raspberrypi/linux/rpi-6.6.y/arch/arm/boot/dts/broadcom/bcm283x.dtsi | whole file (12207 characters), through the extraction step | FETCHED (no sensor coefficients found in it; not relied on) |
| E-S | Sources of the earlier note, cited by their ids: S3, S5 (clock readout), S6 (white paper: heat sources), S7 (ISCA 2003 thermal model), S8 (leakage grows with temperature), S9 (Foster and Cauer chains), S15, S16, S19 (time-series cross-checking) | not re-read today | earlier note |

**Search results seen or fetches that failed: SEARCH ONLY, not verified, not relied on.**

- Failed fetches: the MDPI Sensors paper on a Kalman-filter predictor for on-die sensors (HTTP 403); Walker et al., "Accurate and stable run-time power modeling for mobile and embedded CPUs" (IEEE TCAD 2017; the University of Southampton PDF and its record page both answered HTTP 403; the title contains the other word); two documents of the NSF public access repository (`par.nsf.gov/servlets/purl/10316389` and `.../10164163`; both answered "socket hang up" twice each; a search summary described one of them as forecasting a Raspberry Pi 3's temperature 30 s ahead and another as identifying thermal models of a multi-core chip, but I do not know which is which and I read neither); a mailing-list comment and a thread about the 2017 sensor-driver patch (a bot-protection page and HTTP 403); two web views of `bcm283x.dtsi` (HTTP 404 and a page holding only a version sidebar).
- Seen only in search lists: a University of Tilburg page "A generic processor temperature estimation method", student GitHub projects on Raspberry Pi temperature prediction, arXiv:2511.11461 and arXiv:2012.03854 on multi-step strategies.
- **Not found by any fetch:** the slope and the offset that turn the sensor's ADC code into a temperature on this board (section 2, E5). The driver page (R4) shows the conversion but not the numbers.

## 2. Findings, explanation by explanation

Each row: what a fetched source says; what it means for the result of the diagnosis (`notes/PI_ERROR_DIAGNOSIS_RESULTS_2026-11-20.md`); what it does **not** show for this board. "My reading" marks my own inference.

### E1 and E10. The 0 % CPU level above the observed idle level; the idle level moving between sessions

- **R6** identifies thermal models of server CPU cores from measured temperature and heat-generation traces, and handles a varying room temperature by subtracting the measured ambient temperature from the core temperature before identification, so that the model predicts the difference; its experiments had ambient variations of up to 6 C (section VI of R6). Its abstract names "quantization noise on the temperature measurements" and a variable ambient temperature as the conditions it handles.
- **Our result.** E1: v0's 0 % level is 4.5, 3.7 and 5.6 C above the idle levels of run 1, Monday and Saturday, and its idle-regime bias is +0.36, +0.41, +0.61 C (CONSISTENT WITH); v1's run-1 bias is 0.035 C (INCONSISTENT WITH). E10 is NOT DECIDABLE (idle levels 48.440, 49.180 and 47.323 C; the Saturday pre-window means span 0.968 C).
- My reading: R6 treats the baseline as a measured input and models the difference. This project's models fold ambient into the intercept `a` (earlier note, derivation in section 2), and ambient was never measured here (`notes/PI_TEMPERATURE_FACTORS_RESEARCH_2026-11-10.md` line 28).
- **R8** (abstract only) says Kalman-filter-based estimation of chip temperature from noise-corrupted sensor readings, with an extension for a non-linear dependence of leakage on temperature and for time-varying noise statistics. It gives no numbers.
- **Does NOT show for this board:** R6 is an 8-core server CPU with forced cooling, per-core heat-generation measurements and a measured ambient; it never runs a board with a fixed intercept and no ambient sensor. R8 is an abstract without a figure. No source gives an idle level or an intercept for a Pi 3 B+.

### E2. One time constant against a fast part and a slower part

- **R6** (section VI, Table I and Fig. 2): second-order models (two real positive poles) per core passed its residual-whiteness check, and a first-order model did not; the continuous-time constants of the eight cores are about 11.7 to 19.7 s and 0.36 to 0.56 s, at a 2 s sampling time; the paper says that other output-error work found a second order to be required. S9 and S7 of the earlier note describe the same two-layer structure.
- **Our result.** E2: v0 under-predicts the rise between 120 s and 300 s after a load start (errors -0.5 to -3.7 C in 6 of 7 Monday holds and all 6 Saturday windows); v1 is NOT DECIDABLE (errors of both signs).
- My reading: a second constant is standard; what R6 finds is a fast second constant (below the sampling time), not a slower one. The slow continued rise of our data (the earlier note, section 3) is a different feature.
- **Does NOT show for this board:** no minutes-scale component on any board; no value for a Pi 3 B+; R6's data come from a server with a heat sink and fans. The candidate-file C4 fit of this project (a 10 s and a 240 s constant) remains ineligible (earlier diagnosis note).

### E3. Equal CPU, different heating

- **R6** (introduction): heat generation depends on the utilisation, the instruction composition and the operating point (clock and voltage); in its method each core's heat generation is estimated by a regression on the core's active and idle cycles and a CPU-level gauge, not taken from one utilisation number.
- **Our result.** E3: the runbook rule holds (A2 and A4 differ), but v0's predicted changes for the two programs differ by 0.53 C because A4 runs hotter; the per-core rank differences exceed 5 points in block 1 and are under 0.4 in block 2 (NOT DECIDABLE).
- **Does NOT show for this board:** how large the instruction-mix effect is on a Pi; no counter-based model was read (the one candidate, Walker et al., could not be fetched: SEARCH ONLY). The Pi 3 B+ may not expose the counters at all: not verified.

### E4. Clock frequency and the soft limit

- **R5** (ondemand governor): it measures the load, and above its threshold sets the maximum frequency, below it a frequency "proportional to the estimated CPU load"; its sampling period is typically of the order of milliseconds; the page says nothing about how ondemand reacts to a thermal limit, and does not say which governor a board runs by default.
- **R6** (introduction): DVFS and duty-cycled throttling are the two protections, and the paper says DVFS-based thermal control reacts when the chip is already hot.
- **Our result.** E4 is NOT DECIDABLE: only Saturday idle is evaluable, where the bias differs by 0.34 C (v0) and 0.35 C (v1) between 1.4 GHz and 0.6 GHz readings, less than one step; the clock is almost a function of the CPU band (Monday: all readings above 5 % CPU at 1.4 GHz).
- My reading: a governor that decides every few milliseconds makes a 3 s mean CPU % and a spot frequency read two poor descriptions of the average clock of the interval.
- **Does NOT show for this board:** the governor in use; the soft-limit behaviour at 60 or 70 C (the earlier note, section 6, still stands); whether `scaling_cur_freq` is the real clock (S5).

### E5. Sensor quantisation; alignment of the CPU window; its definition

- **R6** treats quantisation of the temperature readings as the reason classical ARX models fail, adds an additive measurement-noise term, and judges a filtered estimate by whether its error lies within the quantisation interval of the readings (94 to 97 % of the filtering errors within one reading step, section VI); its conclusion states that the prediction error stays within the quantisation error of the readings. **R7** (abstract) states that identification from quantised outputs is a research problem with its own methods, and proposes a Bayesian one; it says nothing about thermal systems.
- **R1** (section 5.2): the naive forecast sets every forecast to the last observation, and such methods "serve as benchmarks rather than the method of choice"; (5.8) a scaled error is the error divided by the training mean absolute one-step naive error, below 1 meaning better than that naive forecast; (5.9) a skill score is relative to a benchmark and is negative when the method is worse.
- **R4** (sensor driver): the reading is the offset plus the slope times an integer ADC code of 10 bits, by integer arithmetic, so readings lie on a lattice whose step is the slope. This is *consistent with* the observed lattice of 0.538 C, **but the slope and the offset are not on the page and no fetch found them** (R9 holds no coefficients; four other attempts failed), so the step's origin is not verified. The compatible strings include the BCM2837; whether this board's `thermal_zone0` is served by this driver is not verified.
- **Our result.** E5: 83 to 87 % of the scored pairs change by at most one step (5a CONSISTENT WITH); the causal-minus-oracle difference is under 0.027 C for v1 (5b INCONSISTENT WITH) and 0.043, 0.026, 0.010 C for v0 (NOT DECIDABLE); the logger's own load moves a predicted step by 0.012 and 0.006 C (5c INCONSISTENT WITH).
- My reading: the hold-last comparison of note A is the "naive benchmark" of R1; a scale-free score (the error divided by the naive error, or one minus that ratio) would make the three sessions comparable.
- **Does NOT show for this board:** R1 does not discuss rounded series or very short horizons; R6 identifies from readings that the paper gives a precision of 1 C on either side, on a server, not 0.538 C steps on a Pi; nothing fetched quantifies how much of our error the step explains.

### E6. The logger's own load and background activity

- **R6** (section II): the sampling time was fixed at 2 s so that the monitoring does not interfere with the stress pattern, and the paper says a shorter time makes the monitoring overhead noticeable.
- **Our result.** E6: the logger's own load is 76 % of the CPU number at idle (0.549 of 0.721 pp) and 1.7 % in the 5 to 50 % band; at idle it is the dominant part of the number but moves a predicted step by under 0.013 C.
- **Does NOT show for this board:** the sender's own load on run 1 and Monday (not measured); no source on monitoring overhead on a Pi.

### E7. Memory

- No new source was fetched. The earlier note (S6, section 6) lists RAM as a heat source without a size or a sign; R6 does not model memory.
- **Our result.** E7: v1 INCONSISTENT WITH (the A3 windows differ from the controls by 0.01 and 0.02 C), v0 NOT DECIDABLE.
- **Does NOT show for this board:** anything about memory.

### E8. The constant-load assumption at longer horizons

- **R2** (section 7.6): ex-ante forecasts use only information available in advance and therefore need forecasts of the predictors (by the simple methods, a time-series model, or an outside forecast); ex-post forecasts use the realised predictor values and are "not genuine forecasts"; the page says comparing the two helps to separate the sources of forecast uncertainty.
- **Our result.** The realised-CPU oracle of note A is an ex-post forecast; the causal predictor, which holds cpu_k, is the crudest ex-ante one (predictor forecast = last value). E8: at h = 20 readings both models are CONSISTENT WITH the constant-load explanation (the error with a declared change inside the horizon exceeds the error without one by 1.3 to 3.9 C on run 1 and Monday and the oracle removes most of it); at h = 100 most groups are empty. Note A's h = 100 tables: the oracle reduces v1's MAE from 7.5 to 1.8 C on run 1 and from 6.6 to 1.6 C on Monday.
- **R3** (abstract only): multi-step strategies are compared on one set of 111 series, with "Multiple-Output strategies are the best performing approaches" there; the abstract names no thermal system and does not define the strategies.
- **Does NOT show for this board:** how well a load forecast could be made on a Pi; R2 is regression, not a state model; R3's result is for that benchmark.

### E9. A non-linear steady state `T_ss(cpu)`

- **R8** (abstract): the standard Kalman approach is extended for "leakage-temperature interdependency". S8 of the earlier note says heat generation grows faster than linearly with temperature on the chips it measured.
- **Our result.** E9 came out CONSISTENT WITH, but only through a start-state artefact (the hold `A1_A2_A3` starts at 62.3 C, the end of the previous hold, so its rise is 1.5 C and the second secant slope is negative); I do not read it as support for a convex curve.
- **Does NOT show for this board:** a leakage coefficient for a Pi; a steady state at any CPU level (the holds were 300 to 360 s).

### E11. The fit objective was long-horizon

- **R3** (abstract): the choice among multi-step strategies is a studied question; no result is given for physical models or for a 3 s step.
- **R1** (5.8, 5.9): comparison with a naive benchmark is the standard yardstick.
- **Our result.** E11 is NOT DECIDABLE for both models (only v1 on Monday shows a skill rising from -0.022 C at h = 1 to +0.161 C at h = 100).
- **Does NOT show for this board:** any evidence on whether one-step fitting would help.

## 3. Candidate improvements (a list only; none is fitted or run)

Each would be a new model, labelled "fitted after seeing the benchmark and the diagnosis", with its own pre-registration and new data. "Support" says what the fetched sources give; "my reasoning" is mine.

| # | Candidate | Explanation | Support in the fetched sources | What it would need |
|---|---|---|---|---|
| 1 | A baseline term: a measured ambient or idle reading as an input, or a state estimator that tracks a slowly moving baseline | E1, E10 | R6 subtracts a measured ambient before identification; R8's abstract uses a Kalman estimator on noisy sensors. No Pi result | an ambient reading beside the board (not verified that a sensor is available); idle logs from settled starts |
| 2 | A measurement-noise term for the reading step (an output-error or state-estimator form instead of a plain one-step map) | E5 | R6 shows ARX failing and an additive-noise model passing its checks, on a server; R7 is a general method | a decision on the noise model; the sensor's real step (candidate 8) |
| 3 | A second, slower time constant with bounds | E2 | R6 finds two constants, the second fast; S9 describes the chain | long holds from a settled start; bounds set before fitting |
| 4 | A non-linear steady state or a leakage term | E9 | R8 (abstract), S8 | long holds at fixed levels, the clock logged |
| 5 | A clock or throttle state | E4 | R5 (governor semantics), R6 (DVFS reacts late) | clock and throttle flags read during sustained loads above 60 C |
| 6 | A workload-class gain or a counter-based heat-generation input | E3 | R6 (instruction composition, regression on core activity) | per-core data (the Saturday logger has it); counters: not verified that the board exposes them |
| 7 | A look-ahead load input (a declared application list instead of cpu_k) | E8, E5 | R2: predictors must be forecast in an ex-ante forecast, with a list of ways to do it | the declared-application list of `notes/PI_TWIN_PHASE2_PLAN_2026-11-17.md` section 2.6 |
| 8 | A rounding-aware prediction (return hold-last unless the predicted change exceeds half a step) | E5 | none: this is **my reasoning** (note A section 7 shows rounded C1 already equals hold-last near idle); R6 treats an error inside the reading step as acceptable | a pre-registered rule and a fresh run |
| 9 | Report a scale-free score against hold-last (the naive benchmark) next to the MAE | E5, E11 | R1 (5.8, 5.9) | nothing new: a presentation change to note A's tables, as a new pre-registration |
| 10 | A fit objective that includes the one-step pairs, or one predictor per horizon | E11 | R3: the strategy is a studied choice; no thermal evidence | a pre-registered comparison on new data |

## 4. What this note does not show

- **No source gives a Pi 3 B+ time constant, intercept, leakage coefficient or sensor accuracy.** The sources are a server-CPU identification paper (R6), two abstracts (R7, R8), textbook pages (R1, R2), a kernel driver and kernel documentation (R4, R5), and an abstract on multi-step strategies (R3). They say how such problems are framed, not what this board does.
- **Nothing here is evidence that any candidate would improve the predictions.** The sources describe methods; none reports a result on this board.
- **Retrieval limits:** one fetch tool that summarises; several relevant documents could not be read (section 1); the origin of the 0.538 C step is *consistent with* a 10-bit ADC code through a linear map, with the numbers unfound.
- The diagnosis classes quoted are those of the one registered run; none is changed by this note.

**Amendments: none.**
