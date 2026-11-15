# Predicting Raspberry Pi 3 B+ temperature from CPU load, memory use and current temperature: research note

Written 2026-11-15 (the file name carries 2026-11-14, the date the task gave). **Research only: no model is fitted or changed here.** Frozen model v0 (`notes/PI_MODEL_V0_FROZEN_2026-11-08.json`, sha256 starts d0e9890d) is untouched. This note says nothing about what the Pi will or will not do. The Pi in this project is a Raspberry Pi 3 Model B+ (`notes/PI_APPS_CHOSEN_2026-11-09.md:24`, per `notes/PI_TEMPERATURE_FACTORS_RESEARCH_2026-11-10.md:3`).

Question: how can the SoC temperature of this board be predicted from CPU load, memory use and the current temperature, and what do public sources say about its limits and throttling?

## 0. How the sources were read (read this first)

- All sources were fetched on **2026-11-15** with WebFetch / WebSearch. WebFetch is a *summarising* tool: a small model reads the page and returns fragments of at most about 125 characters, with "…" where it cut a sentence. It is not a raw download. Fragments below are the tool's wording, kept short; everything else is my paraphrase and is marked as such.
- Status words used in the tables:
  **FETCHED** = read on the page today. **FETCHED-PDF** = the fetch tool could not summarise the PDF but saved the file; I extracted its text locally with `pdftotext` and read it. **SECONDARY** = fetched, but not documentation or a primary paper (encyclopedia, course page, vendor help). **SEARCH ONLY** = I saw it only in a search result: **not verified**, no claim rests on it.
- Where a page was long, the window read is stated. A claim whose sentence the tool truncated says so.
- Wording: this note uses "heat generation" for what the sources call by another name; the project rule is that no quantity of ours is called by that other name (we measure CPU %, memory %, temperature C only). The one place the other word appears is inside a source title.
- The user-side facts come from files in this repository (file:line given) or from the Phase 0 report of this task, which sits in the notes folder of this session group, **outside the repository**. Its numbers can be regenerated with `scripts/eval_pi_v0_baseline.py` (new, not yet committed).

## 1. Sources

| ID | Source (URL) | Read | Status |
|---|---|---|---|
| S1 | Raspberry Pi documentation, hardware page: https://www.raspberrypi.com/documentation/computers/raspberry-pi.html (section "Frequency management and thermal control", "Use DVFS", "Measure temperatures", "Add heatsinks") | characters 0-100000 of 265901, twice (two prompts); 100000-200000 held no thermal text; the last 65901 characters were not read | FETCHED |
| S2 | Raspberry Pi documentation, `config.txt` page: https://www.raspberrypi.com/documentation/computers/config_txt.html (entries `temp_limit`, `temp_soft_limit`; "Monitoring core temperature") | 0-100000 and 100000-end of 133913 | FETCHED |
| S3 | Raspberry Pi documentation, OS page, `vcgencmd`: https://www.raspberrypi.com/documentation/computers/os.html (`get_throttled`, `measure_temp`, `measure_clock`) | one call, no truncation reported | FETCHED |
| S4 | Raspberry Pi launch post for the 3 Model B+: https://www.raspberrypi.com/news/raspberry-pi-3-model-bplus-sale-now-35/ | 0-100000 of 253704 (article body; comments mostly not read). No publication date is shown in the text; the comments are dated from 14 March 2018 | FETCHED |
| S5 | Linux kernel documentation, cpufreq: https://docs.kernel.org/admin-guide/pm/cpufreq.html (`cpuinfo_cur_freq`, `scaling_cur_freq`) | whole attribute entries | FETCHED |
| S6 | Raspberry Pi Ltd white paper "Use-case-specific thermal performance of Raspberry Pi SBCs" (RP-010139-WP, Release 1, build date printed as 12/06/2026): https://pip-assets.raspberrypi.com/categories/685-app-notes-guides-whitepapers/documents/RP-010139-WP-1-Use-case-specific%20thermal%20performance%20of%20Raspberry%20Pi%20SBCs.pdf | whole text (33232 characters extracted) | FETCHED-PDF |
| S7 | Skadron, Stan, Huang, Velusamy, Sankaranarayanan, Tarjan, "Temperature-Aware Microarchitecture", ISCA 2003 (30th ISCA, pp. 2-13). Abstract page: https://www.cs.virginia.edu/~skadron/Papers/hotspot_isca03.abstract.html ; full text: https://eclass.upatras.gr/modules/document/file.php/EE703/LOW%20POWER/Modeling/hotspot_isca03.pdf | abstract page read; full text extracted (130029 characters) | FETCHED + FETCHED-PDF |
| S8 | De Vogeleer, Memmi, Jouvelot, Coelho, "Modeling the Temperature Bias of Power Consumption for Nanometer-Scale CPUs in Application Processors", arXiv:1404.3381: https://ar5iv.labs.arxiv.org/html/1404.3381 | short passages only (abstract not returned in full) | FETCHED |
| S9 | Infineon Application Note AN-PSM-12 V1.0, 8 Aug 2001, "Thermal Network Calculation for Level-3 Compact Models" (author as printed: Peter T?rkes; one character was lost in text extraction): https://www.thierry-lequeu.fr/data/PSM-12.pdf | whole text (15348 characters extracted) | FETCHED-PDF |
| S10 | Wikipedia, "Lumped-element model": https://en.wikipedia.org/wiki/Lumped-element_model | section "Thermal systems" | SECONDARY |
| S11 | Wikipedia, "Time constant": https://en.wikipedia.org/wiki/Time_constant | lead and section "Thermal time constant" | SECONDARY |
| S12 | CBE 30338 course page (Kantor, Dowling, Zartman), "Fitting Step Test Data to Empirical Models": https://ndcbe.github.io/controls/tclab/02.02-Fitting-Step-Test-Data-to-Empirical-Models.html | summary of the page | SECONDARY |
| S13 | MathWorks documentation, `compare`: https://www.mathworks.com/help/ident/ref/compare.html | argument "Prediction Horizon" | SECONDARY (vendor help) |
| S14 | MathWorks documentation, `oe`: https://www.mathworks.com/help/ident/ref/oe.html | model description | SECONDARY (vendor help) |
| S15 | "Forecasting: Principles and Practice", section 5.10 "Time series cross-validation": https://otexts.com/fpp3/tscv.html (authors and edition were not in the text the tool returned: not verified) | section | FETCHED |
| S16 | scikit-learn 1.9.1 documentation, cross-validation: https://scikit-learn.org/stable/modules/cross_validation.html (3.1.2.4.3 Leave One Group Out; 3.1.2.6 Cross validation of time series data) | headings and passages | FETCHED |
| S17 | Bergmeir, Benítez, "On the use of cross-validation for time series predictor evaluation", Information Sciences 191:192-213, 2012. Page: https://research.monash.edu/en/publications/on-the-use-of-cross-validation-for-time-series-predictor-evaluati/ | abstract page: two short excerpts and a summary by the tool; full text not read | FETCHED (abstract only) |
| S18 | Cerqueira, Torgo, Mozetic, "Evaluating time series forecasting models: An empirical study on performance estimation methods", arXiv:1905.11744 (submitted 28 May 2019): https://arxiv.org/abs/1905.11744 . The journal version (Machine Learning, 2020) is known to me only from a search result: not verified | arXiv abstract | FETCHED |
| S19 | Roberts et al., "Cross-validation strategies for data with temporal, spatial, hierarchical, or phylogenetic structure", Ecography 40:913-929, 2017: https://www.biometrie.uni-freiburg.de/mitarbeiter/dormann/roberts-et-al-2017-ecography.pdf (the PDF's embedded metadata names another paper; the extracted text starts with this article's title page) | first 3 pages extracted | FETCHED-PDF |
| S20 | Earlier note of this repository, `notes/PI_TEMPERATURE_FACTORS_RESEARCH_2026-11-10.md` (fetched the Raspberry Pi pages on 2026-11-10) | read in full | repository file |

**Seen in search results only, not fetched, not verified, not relied on:** NXP AN11261 "Using RC Thermal Models" (two fetch attempts timed out or returned no body), Ampleon AN251216, onsemi AND8220, Dynex AN6440, GaN Systems GN007, Coskun, Rosing and Gross "Proactive Temperature Management in MPSoCs" (ISLPED 2008), a Pi 4 thermal-testing news post, and several blog posts on Pi 3 throttling. A search for a measured thermal resistance, heat capacity or time constant of the Pi 3 B+ found none (one search; the result list is not evidence that none exists).

## 2. Lumped first-order thermal models

What the sources say:

- S10 (secondary): a body can be treated as a heat-capacity "reservoir" when conduction inside it is much faster than transfer across its boundary; the check is the Biot number, which "must generally be less than 0.1". Thermal resistance is the analogue of an electrical resistor.
- S11 (secondary): the time constant is "the parameter characterizing the response to a step input of a first-order, linear time-invariant (LTI) system"; the step response reaches 63.2 % (1 - 1/e) of its final value after one time constant. For the thermal example the page gives a formula built from density, heat capacity, volume, heat-transfer coefficient and area, so larger masses respond more slowly.
- S7 (primary paper, ISCA 2003): the thermal model is "an equivalent circuit of thermal resistances and capacitances"; in the body text, the resistances and capacitances "lead to exponential rise and fall times characterized by thermal RC time constants". The paper also warns of "the fallacy that temperature corresponds to instantaneous" heat generation: the thermal capacitance "acts as a low-pass filter" (section 3). Its abstract says that metrics of heat generation are poor predictors of temperature.
- S8 (arXiv): "Such systems can be thought of as RC-circuits, i.e., a low-pass filter"; the paper reports that heat generation grows super-linearly with temperature and says "these currents are temperature-dependent" (the fragment the tool returned does not show which currents; I read them as leakage currents: **not verified**). Its measurements are on phone and development-board chips named in the text (an A9, and an A7 plus A15 on one die); it names no Raspberry Pi.

My reading (derivation, not a quotation): the model `C dT/dt = q(t) - (T - T_amb)/R` with `q` the heat generation, has the solution `dT/dt = (T_ss - T)/tau`, with `tau = R C` and `T_ss = T_amb + R q`. v0 is this form with `q` assumed to be linear in CPU % and `T_amb` absorbed into the intercept `a`. **Not verified by any source I fetched: that heat generation is linear in CPU %.** S8 says it depends on temperature as well, and clock changes (section 6) change it for the same CPU %.

Consequence stated by S7 and visible in our data: temperature follows a smoothed version of the load, so a model must carry the current temperature as state. It cannot be a function of CPU % alone.

## 3. Two time constants (die and board), and why they are hard to identify

- S9 (Infineon, 2001): the most common thermal model of an electronic device takes its parameters directly from measured cooling curves; it is a chain of RC elements with increasing time constants (the figure labels them so); that chain is the "Foster form". The "physical-correct" chain (Cauer form) can be extended with a heat-sink model, but its parameters "cannot be simply extracted from a cooling curve" and need curve fitting or knowledge of the layers. A transformation from Foster to Cauer exists.
- S7: the paper's RC model has "three vertical, conductive layers for the die, heat spreader, and heat sink" plus a sink-to-air layer, for a die against a spreader plate against a fan-cooled heat sink. The heat-sink time constant "is on the order of several minutes", so in their simulations it barely changes. The paper says low-cost chips "often omit the heat spreader and sometimes even the heat sink". This is a different processor and package from the Pi's, so only the idea (layers with different time constants) transfers, not any number.
- Our own data (repository): v0's own freeze note says "the traces show a fast part (about 20 s) and a slower continued rise" (`notes/PI_MODEL_V0_FREEZE_2026-11-08.md` section 4); the 100 % holds "were still rising at their end" (`notes/PI_MODEL_V0_FROZEN_2026-11-08.json:93`). A second, slower timescale is therefore *consistent with* the data. Which physical part of the board it belongs to is **not verified**.
- S6 (Raspberry Pi white paper) describes example curves: a "logarithmic-style climb", "heat soak", and for a sustained load temperature that "stops rising" at about the 60-second mark. The text I extracted does not say which board, cooling or load these example figures show, so they cannot be applied to our board (not verified). Our 360 s full-load phase kept rising to 77.902 C (`notes/PI_APPS_SESSION_RESULTS_2026-11-09.md:127`).
- My reasoning, **no source fetched supports it**: the Pi gives one temperature output. Two exponentials fitted to one output curve are poorly separated when the two time constants are not far apart or the data are short, and the fitted resistances and capacitances need not correspond to parts of the board. S9 itself describes the Foster elements as a fitted "practical" model, not a physical one. Phase 2 should state bounds that prevent the two time constants from swapping or collapsing.

## 4. System identification from step or load data

- S12 (course page, a heater-and-temperature teaching device): for a first-order linear system the gain is estimated from the first and last measurements of a step test (the method for the time constant is not shown in what the tool returned); the page fits a second-order model by least squares with bounds (SciPy `least_squares`). It is a teaching page, not a standard.
- S11 gives the 63.2 % point as the time-constant landmark. My reasoning (no source fetched says it): reading a time constant off that point presupposes a clean step from a steady state. Our logs do not give that for the long holds (heat left from earlier phases is present in every phase after the first, `notes/PI_APPS_SESSION_RESULTS_2026-11-09.md:139`).
- S13 (MathWorks): `compare` can compare a *simulated* response (prediction horizon Inf, the default) or a *predicted* response with a finite horizon; the page says prediction "uses output measurements as well as input measurements", simulation does not. This is the distinction between our two evaluation protocols: one-step (or k-step) prediction from the measured current temperature, and free-run simulation from one origin with only the load as input. The page does not define horizon 1 as one-step-ahead (the tool said so explicitly).
- S14 (MathWorks `oe`): output-error models "represent conventional transfer functions that relate measured inputs to outputs" with white noise as an additive output disturbance. The page, as returned, does not say that estimation minimises the simulation error: **not verified**.
- Not found in any fetched source: a rule for choosing between fitting by one-step error and fitting by free-run error on a thermal system of this kind. Phase 2 must pre-register the choice and report both errors.

## 5. Time-series validation

- S15 (FPP3 5.10): time series cross-validation is "a series of test sets, each consisting of a single observation", where "the corresponding training set consists only of observations that occurred prior"; the page adds that one-step forecasts "may not be as relevant as multi-step forecasts".
- S16 (scikit-learn): ordinary `KFold` and `ShuffleSplit` assume independent, identically distributed samples and "would result in unreasonable correlation between training and testing instances" for time series; `TimeSeriesSplit` makes training sets supersets of earlier ones; `LeaveOneGroupOut` holds out one group and trains on the rest. The page says folds of `TimeSeriesSplit` should cover the same duration so metrics are comparable.
- S17 (Bergmeir and Benítez 2012, abstract excerpts only): "No practical consequences of the theoretical flaws were found"; cross-validation gave "more robust model selection"; the tool's summary says they recommend blocked cross-validation (I did not read the full text, so that recommendation is **second-hand**).
- S18 (Cerqueira et al., arXiv abstract): cross-validation variants "can be applied to stationary time series"; when non-stationary variation is present, "out-of-sample methods that preserve the temporal order" gave the most accurate estimates.
- S19 (Roberts et al. 2017): ignoring dependence in cross-validation gives "serious underestimation of predictive error"; block cross-validation helps, but blocking "may also unwittingly induce extrapolations by restricting the ranges or combinations of predictor variables" in training.

What this means for a leave-one-phase-out rule (my reading): phases are blocks, so leaving one out is the kind of blocked split S19 describes. The S19 warning applies directly: leaving the only 100 % CPU phase of a session out asks the model to extrapolate in load and in temperature, and the reported error then mixes interpolation error with extrapolation error. No source I fetched gives a length for a gap between training and test blocks (an "embargo"): **not verified**.

## 6. Raspberry Pi 3 B+: limits, throttling, and what the documentation says and does not say

What the official pages say (all FETCHED 2026-11-15):

| Topic | What is said | Source |
|---|---|---|
| All models | "All Raspberry Pi models perform a degree of thermal management to avoid overheating under heavy load." The SoC has an internal temperature sensor which GPU software polls (the tool truncated the sentence; it names an 85 C limit "on all models"). | S1 |
| Hard limit | `temp_limit`: "Values over 85 are clamped to 85"; default 85 C, no model restriction stated. Between 80 and 85 C "the Arm cores will be progressively throttled back"; above 85 C the Arm cores and the GPU are. "Hitting the temperature limit is not harmful to the SoC, but it will cause the CPU to throttle." | S1, S2 |
| 3 B+ board | "the PCB technology has been changed to provide better heat dissipation" (tool-truncated); "a soft temperature limit has been introduced". At the soft limit the clock goes "from 1.4 GHz to 1.2 GHz" and the voltage is reduced (tool-truncated). | S1 |
| 3 B+ soft limit value | "By default, the soft limit is 60°C", changeable with `temp_soft_limit`. That sentence names no model; it sits in the 3 B+ paragraph. `config.txt`: "3A+/3B+ only", default 60, "can be raised to a maximum of 70, but this might cause instability". | S1, S2 |
| Launch post | "Below 70°C" the core runs at 1.4 GHz; "Above 70°C, we drop to 1.2GHz"; there is an "80°C thermal throttle". **This conflicts with the 60 C default above** (60 or 70 for the same board). I do not resolve it. | S4 |
| White paper | Soft limit 80 C is stated "On Raspberry Pi 4 Model B"; "hard throttling" at 85 C "On all models", which "can result in a 30-50% reduction in performance". Typical temperatures by cooling type are given (no cooling: idle 50-60 C, load 80-85 C) without naming a model, so they cannot be read as 3 B+ values. Heat sources listed: CPU ("primary heat source"), RAM, the supply-management chip, the Ethernet/USB controller. | S6 |
| Throttled flag, `vcgencmd get_throttled` | Bit 0 `0x1` under-voltage detected; bit 1 `0x2` Arm frequency capped; bit 2 `0x4` currently throttled; bit 3 `0x8` soft temperature limit active; bit 16 `0x10000` under-voltage has occurred; bit 17 `0x20000` Arm frequency capping has occurred; bit 18 `0x40000` throttling has occurred; bit 19 `0x80000` soft temperature limit has occurred. | S3 |
| Under-voltage | A supply dropping below about 4.63 V makes the Pi throttle itself (white paper). The hardware page's supply-warning text was read only on 2026-11-10 (S20) and not re-fetched today. | S6, S20 |
| Temperature readout | "Linux-based temperature measurements can be inaccurate"; `vcgencmd measure_temp` "provides an accurate and instantaneous reading ... as it communicates with the GPU directly". `measure_temp` returns "the temperature of the SoC as measured by its internal temperature sensor". | S1, S3 |
| Clock readout | `cpuinfo_cur_freq` is "obtained from the hardware" and "expected to be the frequency the hardware actually runs at"; `scaling_cur_freq` "may or may not reflect the frequency the CPU is actually running at". | S5 |
| Cooling | "heatsinks are not necessary to prevent overheating damage to the SoC"; a heatsink or small fan "can reduce thermal throttling"; vertical mounting gives "slightly improved heat dissipation". None of these sentences names a model. | S1 |

What the pages I read do **not** say:

- No thermal resistance, heat capacity or time constant of the 3 B+; no steady-state temperature for a given CPU %.
- Which soft limit (60 or 70 C) applies to a board with current firmware; the launch post and the documentation disagree and neither says why.
- How the soft limit behaves: whether it has hysteresis, how quickly the clock returns to 1.4 GHz, and whether the voltage change alters heat generation. (The tool truncated the voltage sentence.)
- Since when "has occurred" is counted in bits 16-19 (since boot, since a reset, or since the flag was read), and whether reading clears them. So the 0x80000 reading before our apps session (`notes/PI_APPS_SESSION_RESULTS_2026-11-09.md:131`, "Not interpreted") is consistent with "the soft limit occurred at some time", but the documentation read does not say when.
- The temperature sensor's resolution and accuracy. Our own logs step in units of 0.538 C (Phase 0 check; also `notes/PI_APPS_SESSION_SCORE_2026-11-09.stdout.txt:81`).
- Any effect of memory use on SoC temperature, in any amount. The white paper lists RAM as a heat source without a number. The telemetry's `memory_utilization` is the share of memory in use (`notes/PI_TELEMETRY_SPEC_2026-10-11.md:161`: `100*(MemTotal - MemAvailable)/MemTotal`), which is not memory traffic; whether the 3 B+'s memory chip shares the SoC package is **not verified** (one search; it confirmed only the SoC model and the memory type).

Where our logs meet these pages (repository facts):

- The sender reads temperature from `/sys/class/thermal/thermal_zone0/temp` and the clock from `scaling_cur_freq` (`pi/pi_sender.py:43-44`), i.e. the two readouts S1 and S5 warn about. We never compared them with `vcgencmd`.
- Readings at or above 60 C were mostly at 1400000 kHz (139 of 151, `notes/PI_MODEL_V0_FROZEN_2026-11-08.json:91`), and `scaling_cur_freq` was 1400000 in all 100 `full_load` readings that reached 77.902 C (`notes/PI_APPS_SESSION_RESULTS_2026-11-09.md:124`). If the soft limit were engaged at 60 C, S1 says the clock would be 1.2 GHz. Either it was not engaged (a different limit, or the limit was raised), or `scaling_cur_freq` does not show it (S5). **This note cannot say which.** Only `vcgencmd measure_clock arm` and `get_throttled` read during a load would settle it. Not done (laptop-only task).

## 7. Our data against these sources (Phase 0 report; outside the repository)

- v0 under-predicts in long, hot holds and over-predicts at idle; one timescale cannot do both (Phase 0 tables). In apps session 2 the highest reading of each of the eight 300 s or 360 s holds was 1.2 to 9.2 C above v0's plateau at that phase's mean CPU % (1.21 for the near-idle A3 hold, 8.22 and 9.15 for the 4-app and full-load holds). This is consistent with the "fast part plus slower rise" reading of section 3 and with the soft-limit and leakage explanations of sections 2 and 6, but the data cannot tell these apart.
- The idle level differs between sessions: 44.43 and 43.75 C in the two 2026-10-12/13 logs against 48.46 to 50.27 C later (Phase 0). Ambient temperature was not measured (`notes/PI_TEMPERATURE_FACTORS_RESEARCH_2026-11-10.md`, section 2). A single intercept `a` therefore carries a between-session offset of unknown cause.
- One-step error is at the scale of the sensor step; v0 does not beat hold-last at one step (run 1: 0.796 against 0.794; apps session 2: 0.717 against 0.606, Phase 0). This is why S15 and S13 matter: one-step scores cannot separate candidates here.
- No memory phase starts from a cool state, so cooling dominates every memory phase (Phase 0 fact 5).

## 8. What this implies for candidate models

These are inferences, not findings. They are inputs to the Phase 2 design.

1. **C1, first-order with tau fitted and `T_ss = a + b*cpu`.** The standard lumped form (S10, S11, S7). Keep it as the reference candidate; it is v0 with tau free. Its known gap in our data is the slow rise and the idle offset.
2. **C2, C1 plus a memory term.** The sources give a qualitative reason (RAM is a heat source, S6) and no size; none describes memory use as the cause of a temperature change. Our logs cannot identify it (phases confounded with cooling). A memory term should be allowed to enter only with a strict, pre-registered improvement threshold and a sign and size check, because even the sign is not supported by any source.
3. **C3, a nonlinear or piecewise `T_ss(cpu)`.** Two published reasons for a bend: the 3 B+ soft limit changes the clock at a temperature (S1, S2, S4 disagree on 60 or 70 C), and S8 reports heat generation rising faster than linearly with temperature (on other chips; the mechanism is not verified from the fragment, leakage is my reading). Neither is shown to apply to this board. The Phase 0 pattern (error sign changes with regime) is a data reason, not a sourced one.
4. **C4, two time constants with CPU as input.** The Foster chain is the usual way to describe a measured cooling or heating curve (S9) and the data show a slow part. Cautions: only one temperature is observed; the elements are fitted, not physical (S9); the hidden state at the first reading of a held-out phase must be set from earlier data only; bounds are needed.
5. **Evaluation.** Report free-run and one-step errors side by side (S13, S15); use blocked or grouped splits (S16, S19); expect leave-one-phase-out to hide extrapolation if a phase holds the only extreme load of its session (S19); report error above 69 C separately. No source fixes an embargo length.
6. **Quantisation.** The 0.538 C sensor step limits what differences between candidates can be told apart at one step. S7 lists sensor imprecision as a general source of error in thermal management.

## 9. What the sources do not answer

1. The thermal resistance, heat capacity and time constants of this board, and whether a second time constant belongs to the die, the board or the case.
2. Whether our Pi's soft limit is 60 or 70 C, whether it was engaged in the 77.902 C run, and what the real clock was during it.
3. Whether memory use changes SoC temperature at all, by how much, and with which sign.
4. How accurate the `thermal_zone0` reading is against `vcgencmd measure_temp` on this board.
5. What caused the idle level to move by 4.0 to 6.5 C between 2026-10-13 and 2026-10-27, and how ambient temperature enters.
6. Whether heat generation is linear in CPU % at a fixed clock on this SoC.
7. How the temperature behaves above 77.902 C and in the throttled region (80-85 C), where our data stop.
8. How long a gap between training and test blocks must be in a time-ordered validation of a thermal system with a slow timescale.
9. Whether anything in this note holds for another board or another room: one board, one cooling arrangement, one phone-hotspot link.
