# Factors that influence and raise the Raspberry Pi's temperature (note of 2026-11-10)

For the student to read before the 4:30 PM meeting. The professor's item 2: research the factors that influence and increase the Pi's temperature. **Exploratory.** This note says nothing about what the Pi will do, and it gives no advice on hardware. The Pi in this project is a Raspberry Pi 3 Model B+ Rev 1.3 (`notes/PI_APPS_CHOSEN_2026-11-09.md:24`).

**How the pages were read.** Every page was fetched on 2026-11-10 with a summarising fetch tool: a small model reads the page and returns quote fragments of about 125 characters. It is not a raw download. I asked for each sentence more than once, with the sentences before and after it, and read the long hardware page in windows (offsets 0, 68000, 100000, 200000 of 266518 characters). One short quote per source; everything else is paraphrase. Status words: **VERIFIED-TODAY** (read on an official page today), **SECONDARY** (not documentation), **UNVERIFIED**.

## 1. The claims C1 to C7

| # | Claim | Page (URL as returned by search or fetch) | What I saw | Status |
|---|---|---|---|---|
| C1 | 3 B+ soft limit 60 C; clock 1.4 to 1.2 GHz | https://www.raspberrypi.com/documentation/computers/raspberry-pi.html (section "Frequency management and thermal control"); https://www.raspberrypi.com/documentation/computers/config_txt.html | Hardware page: "By default, the soft limit is 60°C", and when it is reached the clock goes from 1.4 GHz to 1.2 GHz with slightly lower voltage; `temp_soft_limit` changes it. The sentence names no model. The `config.txt` page names it: the `temp_soft_limit` entry is limited to the 3A+ and 3B+, says 1400 to 1200 MHz, and adds "Defaults to `60`, can be raised to a maximum of `70`, but this might cause instability." | VERIFIED-TODAY |
| C2 | 80 to 85 C progressive throttle; 85 C hard limit | hardware page, same section | Between 80 and 85 C the Arm cores are progressively throttled; at 85 C the Arm cores and the GPU are; 85 C is the limit on all models. That paragraph names no model. | VERIFIED-TODAY |
| C3 | heatsinks not needed to prevent damage; they can reduce throttling | hardware page, section "Add heatsinks" | Built-in throttling means heatsinks are not necessary to prevent overheating damage to the SoC; a heatsink or small fan can reduce thermal throttling and improve performance. The paragraph names **no** Raspberry Pi model (your belief was right). | VERIFIED-TODAY |
| C4 | Launch post, 3 B+: 70 C, 1.4 to 1.2 GHz, 80 C throttle, 2.5 A | https://www.raspberrypi.com/news/raspberry-pi-3-model-bplus-sale-now-35/ | "Above 70°C, we drop to 1.2GHz". Below 70 C the core runs at 1.4 GHz; the post speaks of an 80 C thermal throttle and strongly encourages a high-quality 2.5 A supply. The page text has no byline date; the earliest comment is stamped 14th March 2018, 7:02 am (so the post is no later than that; 14 March 2018 is consistent, not independently confirmed). | VERIFIED-TODAY (page text); **conflicts with C1, see section 4** |
| C5 | `scaling_cur_freq` may not be the real clock; `cpuinfo_cur_freq` is the hardware value | https://docs.kernel.org/admin-guide/pm/cpufreq.html | `scaling_cur_freq` is usually the last P-state the scaling driver requested, "which may or may not reflect the frequency the CPU is actually running at". `cpuinfo_cur_freq` is "obtained from the hardware", expected to be the frequency the hardware actually runs at, and absent if it cannot be determined. Our sender reads `scaling_cur_freq` (`pi/pi_sender.py:44`, used at `:154`). | VERIFIED-TODAY |
| C6 | Query commands `vcgencmd measure_temp`, `measure_clock arm`, `get_config temp_soft_limit` | https://www.raspberrypi.com/documentation/raspbian/applications/vcgencmd.md; hardware page, section "Measure temperatures"; `config.txt` page | vcgencmd page: `measure_temp` returns the SoC temperature from its internal sensor; `measure_clock` takes a clock name, example `vcgencmd measure_clock arm`; `get_config <item>` shows one setting. The setting name `temp_soft_limit` is not on the vcgencmd page; the `config.txt` page shows the form `vcgencmd get_config <config>` with `arm_freq` as its example. Hardware page: Linux-based temperature readings can be inaccurate, `vcgencmd` gives an accurate instantaneous reading because it asks the GPU. Not run by me. What `get_config temp_soft_limit` prints when the setting is not in `config.txt`: UNVERIFIED. | VERIFIED-TODAY (the three commands); one combination UNVERIFIED |
| C7 | A weak supply or under-voltage lowers the clock | hardware page, section "Power supply warnings"; vcgencmd page; the launch post (a comment) | Official: low-voltage detection circuitry notes when the supply drops below 4.63 V (plus or minus 5 %) and writes a kernel-log entry; the docs read today do **not** say the clock is lowered. The vcgencmd page lists under-voltage detected (0x1) and Arm frequency capped (0x2) as separate bits of `get_throttled`. The only sentence tying voltage to CPU speed is a comment under the launch post, shown as written by Eben Upton, 14th March 2018: a voltage throttle drops the CPU speed at about 4.6 V. Official white paper RP-010139-WP (`pip-assets.raspberrypi.com`) was returned by search, but its text could not be read here. | Detection: VERIFIED-TODAY. Clock link: **SECONDARY** (a comment). White paper: UNVERIFIED |

## 2. Factors, and whether we varied them

| Factor | What the source says | Source status | Did WE vary it? |
|---|---|---|---|
| CPU load | No sentence on this verified today. The launch post shows a temperature graph during an eight-minute quad-core CPU test (graph not examined). | UNVERIFIED as documentation | **YES.** Idle, four programs, and a full-load phase (four busy loops, 360 s): `notes/PI_APPS_SESSION_RESULTS_2026-11-09.md:65-79`. |
| Clock limits (soft 60 C on the 3 B+, 80 to 85 C, hard 85 C) | C1, C2 | VERIFIED-TODAY | NO. The limit setting of our Pi was not read. |
| Cooling (heatsink or small fan) | C3: can reduce throttling | VERIFIED-TODAY | NO. Held fixed (the case "as it was on Monday", `notes/PI_LIVE_DEMO_RUNBOOK_2026-11-10.md:19`). What cooling it has: UNVERIFIED. |
| Mounting and airflow | Vertical mounting gives slightly better heat dissipation (hardware page) | VERIFIED-TODAY | NO. |
| Board design | The 3 B+ changed its PCB technology to dissipate heat better (hardware page) | VERIFIED-TODAY | NO. One board. |
| Ambient (room) temperature | No source checked today. | UNVERIFIED | NO. Not measured: "a room nobody has measured" (`notes/PI_LIVE_DEMO_RUNBOOK_2026-11-10.md:111`). |
| Power supply and its voltage | C7 | Detection VERIFIED-TODAY; clock link SECONDARY | NO. Supply voltage was not measured. |
| Memory use | Not stated in any page read today. | UNVERIFIED | **Varied, but confounded.** A3 added 17.076 memory points and 0.893 cpu points (`:55`); its phase mean was 53.127 C against 49.180 C at idle (`:70`, `:65`). The results note says the memory effect is not identified (`:136`) and that heat left from earlier phases is not separated out (`:139`). No claim here. |

## 3. Our own data, descriptive only

- **Frozen model v0** (`notes/PI_MODEL_V0_FROZEN_2026-11-08.json`): T_ss = a + b x cpu%, a = 52.843075 C (`:8`), b = 0.160358 C per cpu point (`:9`), tau = 20 s (`:10`). At 100 % CPU the plateau is 68.879 C (`:16`). The memory coefficient d is 0 (`:11`): memory is not in the model.
- **Monday, full-load phase** (attempt 2): peak 77.902 C, one reading, 354.152 s into the phase; 55 readings above 75.0 C in the session, none at or above 80.0 C (`notes/PI_APPS_SESSION_RESULTS_2026-11-09.md:127`).
- **Recomputed today** from the two recorded logs, read-only (temperature `measured_at_ms` minus the phase's `phase_start`, Pi clock): of the 55 readings above 75.0 C, 54 are in `full_load` and 1 in `final_rest`. In `full_load` the first reading above 75.0 C is at 180.2 s (75.212 C) and the last reading at or below 75.0 C is at 216.2 s (74.674 C); the 47 readings after it are all above 75.0 C. Mean of each 30 s bin over the last 150 s (10 readings each): 75.212, 75.535, 76.127, 76.611, 77.041 C. The bin means rise at every step; on these bins the temperature had not levelled off by 360 s. The script is a scratch script and is not committed; the method is the one stated here.
- **Clock readings in `full_load`:** `cpu_frequency_khz` (the `scaling_cur_freq` value, C5) is 1400000 in all 100 readings (`notes/PI_APPS_SESSION_RESULTS_2026-11-09.md:124`).
- **Temperature source:** the sender reads `/sys/class/thermal/thermal_zone0/temp` (`pi/pi_sender.py:43`), a Linux-based reading (see C6).

## 4. Conflicts and unknowns

1. **60 C or 70 C.** The hardware page and the `config.txt` page give a default soft limit of 60 C for the 3 B+ (C1). The 14 March 2018 launch post gives 70 C for the same board (C4). I do **not** resolve this. Which one applies to our Pi is **UNKNOWN**: we never read the `temp_soft_limit` setting or the firmware version, and `notes/PI_TELEMETRY_SPEC_2026-10-11.md:273` lists "whether the board throttles at 60 C in practice" as not measured.
2. **`scaling_cur_freq` against the real clock.** The sender logs `scaling_cur_freq`, which the kernel documents as possibly not the real clock (C5). Whether the clock was capped on Monday is **UNKNOWN**. What would settle it: `vcgencmd measure_clock arm` during a load (C6). Not done.
3. **The throttled flag `0x80000`.** The vcgencmd page documents bit 19 (`0x80000`) as meaning that the soft temperature limit has occurred (documented meaning only). The flag was read before and after attempt 2 and in the two earlier state files of that night; all four read the same, and per the operator it was set before the session by a short pre-test, so it says nothing about the run; the results note leaves it "Not interpreted" (`notes/PI_APPS_SESSION_RESULTS_2026-11-09.md:131`).
4. **Accuracy of our temperature readings.** Linux-based readings can be inaccurate (C6). We never compared them with `vcgencmd measure_temp`. The size of any difference is UNKNOWN.
5. **Power supply.** Whether the supply was adequate on Monday was not measured (C7).

## 5. What we did not test

- Any change of cooling, mounting, case, room temperature or power supply.
- The `temp_soft_limit` value and the real clock during a load (`measure_clock`).
- A comparison of the Linux temperature reading with `vcgencmd measure_temp`.
- Memory on its own, separate from CPU load and from heat left by earlier phases.
- Holds longer than 360 s, and any repeat of the full-load phase.
- Any other Pi board.
