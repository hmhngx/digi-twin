# 5 Digital Twin Implementation

Status of this section: the silence-detection measures M1 to M3 were NOT SCORED, and the staleness monitor has never run against a live twin. Section 5.3 describes both. <!-- src: SES:92; SES:117; twin/pi_staleness.py:50-51; STM:64 -->

## 5.1 Data collection and monitoring

The sender `pi/pi_sender.py` runs on the Pi and uses the Python standard library only. Each cycle it reads `/proc/stat` twice for CPU, `/proc/meminfo` for memory, the type and temperature files of thermal zone 0, and `scaling_cur_freq` of `cpu0` for the clock. <!-- src: MAP:171; MAP:234; pi/pi_sender.py:40-44 -->

The four features are defined as follows. CPU utilization is the busy share between two reads of `/proc/stat`, where busy is total minus idle minus iowait, in percent. Memory utilization is 100 × (MemTotal − MemAvailable) / MemTotal, in percent. CPU temperature is read from thermal zone 0 only if its type reads `cpu-thermal`, in degrees Celsius. CPU frequency is the value of `scaling_cur_freq`, in kilohertz. A reading that cannot be used is left out of the message, never zeroed. <!-- src: MAP:75; MAP:171; MAP:190; MAP:195; SPEC:160-163 -->

CPU utilization is an average over the window between its reads, not an instantaneous value, and the message carries the window length. The receiver applies sanity ranges, which are not Pi limits: 0 to 100 for the percentages, −50 to 150 for temperature, and at most 10 000 000 kHz for frequency. <!-- src: SPEC:167; MAP:189; MAP:191 -->

Next to the sender, the Pi can run local instruments that use no network: a reference logger that reads raw values independently, a CPU and memory load generator (`pi/stimulus.py`), a per-process sampler (`pi/proc_sampler.py` with `pi/proc_logger.py`), and program runners (`pi/run_apps.py`, `pi/run_trials.py`). <!-- src: MAP:161 -->

No accuracy check of the four features against an independent reference was made. No electrical-draw measurement exists on this board: power draw is not measurable here and is never invented or sent as 0.0. Both are listed as future work (Section 9). <!-- src: MAP:75; SPEC:37; SYN:3 -->

## 5.2 Communication between physical and virtual entity

Each telemetry message is a JSON object. It holds a version field `v` that must equal 1, a session id, a sequence number `seq`, the send time `sent_at_ms`, the NTP flag `ntp_synchronized`, the measurements, and any completed clock probes. The session id is a random 8-byte hex string drawn at each sender start. The sequence number goes up by one per cycle, also when a send fails, and the receiver sees a lost message as a gap. Each measurement carries its value and the time it was read on the Pi (`measured_at_ms`); CPU utilization also carries its window length. Times are epoch UTC milliseconds. <!-- src: MAP:188; MAP:189; MAP:208; SPEC:75 -->

The NTP flag records whether the Pi's kernel reports its clock as synchronized; Section 5.3 says how it is read. <!-- src: MAP:210 -->

The sender sends measurements with `POST /v1/telemetry` and clock probes with `POST /v1/probe`. Requests follow the HTTP/1.0 style, one request per connection, with JSON bodies. Each request carries the header `Authorization: Bearer <shared secret>`: in this report a bearer credential is that shared secret, which the sender presents and the receiver compares with `hmac.compare_digest`. The secret is read from an environment variable on both ends, must be at least 16 printable characters, and is never printed. <!-- src: MAP:172; MAP:178; MAP:201; MAP:202 -->

The receiver limits a body to 8192 bytes, serves at most 64 connections at once, and requires the whole request within 10 s. The status codes in the code are 400, 401, 404, 405, 411, 413, 415 and 500; a processed message gets 200. A sender whose request is answered 401 exits with a non-zero status. <!-- src: MAP:203; MAP:204; MAP:173; MAP:211 -->

The reply to a telemetry message carries `v`, `status`, `received_at_ms`, the Ditto outcome (`ok`, `failed`, `skipped` or `disabled`) and the list of rejected features. It carries no command. <!-- src: MAP:193; MAP:180 -->

The receiver checks a request in a fixed order: method and path, authorization, length, size, content type, then parsing and validation. It classifies each message by session and sequence number as `applied`, `duplicate`, `stale` or `stale_session`, and only an applied message is written to Ditto. The write is one PATCH per applied message to the features of `pi_0`, with the content type `application/merge-patch+json` and a 3.0 s timeout. The body holds each accepted feature as `{"properties": {"value": v}}`, and the feature `link` with the session id, the last sequence number and the receiver's time of receipt, `last_received_epoch_ms`. <!-- src: MAP:173; MAP:174; MAP:175; MAP:194 -->

Network. The Pi reached the laptop over a phone hotspot: the telemetry specification records this, I typed it for the shakedown session, and the synthesis note records it for the sitting of Sun 2026-12-06. The specification treats the hotspot as a recorded condition of every run. No wired condition was recorded; this is listed as future work (Section 9). <!-- src: SPEC:38; SPEC:277; SES:15; SES:193; SYN:72 -->

## 5.3 Synchronization mechanism

An earlier note found no definition in the repository of when the twin counts as synchronized. It lists three candidate definitions: a "Live-link and complete-state definition", an "Age-bound definition" and a "Fidelity-validated definition". I use a working definition, built from the staleness rule of the monitor and given after the monitor's rules below. This section describes the mechanism; Section 8 reports what was measured. <!-- src: SDP:13; SDP:103; SDP:109; SDP:115; notes/REPORT_INPUTS_2026-12-08.md:7 -->

Ordering and de-duplication. The receiver keeps, per session, the last 1024 sequence numbers it has seen, and it remembers 16 sessions, in memory only. Omitted is not fresh: a failed measurement is left out of the message and of the Ditto body, and the old value stays in Ditto. <!-- src: MAP:206; MAP:207; twin/pi_staleness.py:42-44 -->

Timestamps and clock probe. Each measurement carries its own Pi timestamp. A clock probe has four timestamps: the sender stamps t1, the receiver answers with t2 and t3, and the sender stamps t4 on the reply. From them, offset = ((t2 − t1) + (t3 − t4)) / 2 and delay = (t4 − t1) − (t3 − t2); the error of the offset is bounded by half the delay. The sender sends a burst of 5 probes at start and then one every 60 s. <!-- src: MAP:78; MAP:178; MAP:189; MAP:208; MAP:209 -->

NTP flag. The sender reads the kernel clock state in-process through `adjtimex` and judges it by the 16 s maximum-error rule, at most every 60 s; `timedatectl` is used only as a cross-check at start and end. The result travels in every message as `ntp_synchronized`: true, false or null. <!-- src: MAP:210; MAP:188 -->

Freshness marker. The only freshness marker in Ditto is the feature `link`, written with each applied message. Its `last_received_epoch_ms` is stamped by the receiver on the laptop clock. <!-- src: MAP:218; MAP:194 -->

Staleness rule. The monitor `twin/pi_staleness.py` reads `pi_0` with one GET request per poll. It calls the twin stale when the current time minus `link.last_received_epoch_ms` is strictly greater than a tolerance; both times are on the laptop clock. The tolerance defaults to 9 s, the poll interval to 1.0 s and the GET timeout to 3.0 s. The monitor only reads: it prints and logs changes of state, writes them to local files, and writes nothing to Ditto. <!-- src: MAP:219; MAP:220; MAP:222 -->

The monitor reports one of six states, the first that matches in this order: <!-- src: MAP:221 -->

- `UNKNOWN`: Ditto is unreachable, an HTTP error other than 404 came back, or the reply is malformed; this is never reported as stale or synchronized. <!-- src: twin/pi_staleness.py:30-31 -->
- `NO_LINK`: the Thing or its `link` feature does not exist, or is empty or incomplete. <!-- src: twin/pi_staleness.py:32-33 -->
- `CLOCK_ANOMALY`: the age is below 0, and the timestamp is not trusted. <!-- src: twin/pi_staleness.py:34 -->
- `STALE`: the age is strictly greater than the tolerance. <!-- src: twin/pi_staleness.py:35 -->
- `INCOMPLETE`: the link is fresh, but one of the four features is missing or not numeric. <!-- src: twin/pi_staleness.py:36 -->
- `SYNCHRONIZED`: the link is fresh and all four features are present with numeric values. This is the monitor's state name; the working definition below uses the same condition. <!-- src: twin/pi_staleness.py:37; notes/REPORT_INPUTS_2026-12-08.md:7 -->

The module states its own limits. A stopped Pi and a dead receiver look the same. One stale feature among fresh ones cannot be seen: Ditto holds no per-feature timestamp. It cannot verify that all four values come from the current session. The worst-case flag latency is the tolerance plus the poll interval plus the GET time; this is arithmetic, not a measurement. Ditto unreachable is reported as `UNKNOWN`, not stale. <!-- src: twin/pi_staleness.py:39-49; MAP:223 -->

The monitor was tested only against fakes, a loopback fake Ditto and recorded receiver logs. It has never run against a live twin receiving live Pi traffic, and its flag latency on a live twin was never measured. One try of a live read got no answer and reported `UNKNOWN`. <!-- src: twin/pi_staleness.py:50-51; STM:63-64; MAP:225 -->

Working definition of "synchronized". I use the following working definition, built only from the monitor's rules above. At a given time the twin `pi_0` is synchronized when all of these hold: Ditto returns a well-formed reply; the `link` feature holds a session id and a receipt time; the age, the current laptop time minus `link.last_received_epoch_ms`, is at least 0 and not greater than the tolerance, 9 s by default; and all four measured features are present with numeric values. This is the condition of the monitor's `SYNCHRONIZED` state. The definition carries the monitor's stated limits: one stale feature among fresh ones cannot be seen, and it cannot be verified that the four values come from the current session. The monitor that applies the same rule was "Tested only against fakes, a loopback fake Ditto and recorded receiver logs; it has not been validated against a live twin receiving live Pi traffic.", and its flag latency on a live twin was not measured. <!-- src: notes/REPORT_INPUTS_2026-12-08.md:7; twin/pi_staleness.py:30-37; MAP:219-220; twin/pi_staleness.py:42-46; twin/pi_staleness.py:50-51; MAP:225 -->

Silence detection, M1 to M3. These measures were defined for the shakedown session. A trial is a sender session that starts after the first session in the same receiver log. M1 is the first `STALE` transition after a trial's last received message, within 13 000 ms. M3 is the first `SYNCHRONIZED` transition after a trial's first received message, within 10 000 ms. M2 counts transitions to `STALE`, `NO_LINK`, `CLOCK_ANOMALY` or `UNKNOWN` from 10 000 ms after a trial's first received message to its last. <!-- src: SES:182; SES:184 -->

M1 to M3 were NOT SCORED: no transitions file existed, and no monitor trials were run. This is listed as future work (Section 9). <!-- src: SES:92; SES:117 -->

## 5.4 Software tools

Languages. The laptop runs Python 3.12.10 and the Pi runs Python 3.13.5; the Pi-side code is written for Python 3.9 syntax. The Pi side uses the standard library only. <!-- src: MAP:232; MAP:234 -->

Libraries on the laptop, from `requirements.txt`: `psutil==7.2.2`, pinned, for the host telemetry of `node_0`; and `requests>=2.31.0`, `python-dotenv>=1.0.0`, `paho-mqtt>=2.0.0`, `influxdb-client>=1.40.0` and `matplotlib>=3.8.0` as lower bounds. <!-- src: requirements.txt:1-6; MAP:233 -->

Cluster and platform. Minikube v1.38.1 with the docker driver on Windows 11, as of 2026-08-25; Grafana 12.3.0 and InfluxDB v2.7.4, observed on 2026-08-25. Telegraf consumes MQTT on `opentwins/#` with `json_v2` and a flush interval of 10 s. Ditto is reached through `twin/ditto_client.py`, with Basic authentication, the merge-patch content type, and `%3A` encoding of Thing ids. <!-- src: MAP:235; MAP:236; MAP:237; MAP:239 -->

The versions of Eclipse Ditto, Mosquitto, Telegraf and the Helm chart are UNKNOWN: a limited search of the repository found no file that states them. This is listed as future work (Section 9). <!-- src: MAP:240 -->

Test suite. The tests run with `venv\Scripts\python.exe -m pytest tests -q`. The last recorded count is of 2026-12-04: 2632 passed, 20 skipped, 451 subtests passed. Tests were added after that date and the suite was not re-run for this report; the current count is UNKNOWN. This is listed as future work (Section 9). <!-- src: MAP:241; FRZ:26; UPD:40 -->
