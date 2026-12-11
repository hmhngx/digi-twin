# 4 Digital Twin Architecture and Design

This section describes the system as it is built: the Pi path, the node path, the Type and Thing model, and the design decisions. I took the facts from Part B of the source map, which was read from the code at commit 95b1aaa; `twin/` and `pi/` have not changed since then. Where a design note and the code disagree, both are given and the code decides what the system does. <!-- src: MAP:147; MAP:17; UPD:63 -->

The figure below will show the as-built system. Its source is a Mermaid file in which every box and every arrow carries an id of Part B, and dashed boxes and arrows mark UNKNOWN items. It is not rendered: no Mermaid renderer is installed, and installing one is my decision. This is listed as future work (Section 9). <!-- src: MAP:5; MAP:66; notes/REPORT_SKELETON_2026-12-08.md:128; notes/REPORT_SKELETON_2026-12-08.md:355 -->

[FIGURE 1: architecture diagram, rendered from notes/REPORT_ARCHITECTURE_DIAGRAM_2026-12-04.mmd, pending]

The components of the Pi path and of the laptop side are listed below with their ids from Part B. <!-- src: MAP:149; MAP:151 -->

| Id | Component | What it is or does |
|---|---|---|
| B-C1 | The board | Raspberry Pi 3 Model B Plus Rev 1.3, the physical entity; runs Python 3.13.5 on Debian 13 <!-- src: MAP:153 --> |
| B-C2 | `pi/pi_sender.py` | Measures and sends JSON to the receiver; standard library only; holds the shared secret and no Ditto credential <!-- src: MAP:154 --> |
| B-C3 | `twin/pi_protocol.py` | Wire format, parsers and offset arithmetic, shared by sender and receiver <!-- src: MAP:155 --> |
| B-C4 | `twin/pi_receiver.py` | HTTP listener on the laptop (default port 8765, `--bind` required); validates, orders and de-duplicates messages, writes them to Ditto with PATCH, and writes a JSONL run log <!-- src: MAP:156 --> |
| B-C5 | Ditto Thing `pi_0` | Thing of Type `PiType` with five features (`cpu_utilization`, `memory_utilization`, `cpu_temperature_c`, `cpu_frequency_khz`, `link`); not linked under any rack <!-- src: MAP:157 --> |
| B-C6 | Ditto access | Ditto's HTTP interface through a port-forward on the laptop (default port 8081); Extended API on 8080 <!-- src: MAP:158 --> |
| B-C7 | Platform | Minikube and the Helm release `opentwins`: Ditto, Extended API, Mosquitto, Telegraf, InfluxDB v2, Grafana <!-- src: MAP:159 --> |
| B-C8 | `twin/pi_staleness.py` | Read-only monitor of `pi_0`, GET requests only <!-- src: MAP:160 --> |
| B-C9 | Pi-side instruments | Local tools with no network: reference logger, CPU and memory load generator, per-process sampler, program runners <!-- src: MAP:161 --> |
| B-C10 | Node path | `twin/publisher.py`, `twin/aggregator.py`, `twin/failure_detector.py`, `twin/predictor.py` on the laptop <!-- src: MAP:162 --> |
| B-C11 | Offline tools | Analysis and scoring tools in `scripts/`, not part of the running twin; the list in Part B omits the later fits tool `scripts/fit_pi_session_models.py` <!-- src: MAP:163; UPD:63 --> |
| B-C12 | Grafana dashboard | Four panels (per-node CPU, per-rack CPU, cluster CPU, node table); no panel reads `pi_0` <!-- src: MAP:164 --> |
| B-C13 | Local files | Run logs and monitor outputs under `notes/_*`, git-ignored <!-- src: MAP:165 --> |

Pi to receiver. On the Pi, the sender reads `/proc/stat` (two reads for CPU), `/proc/meminfo`, the type and temperature of thermal zone 0, and the current clock of `cpu0` (B-F1). Every 3.0 s by default it builds one message and sends it with an HTTP POST request to `/v1/telemetry` on the laptop, over plain HTTP with a bearer credential in the `Authorization` header (B-F2); Section 5.2 defines the credential. It also sends clock probes to `/v1/probe`, and completed probes ride in the next telemetry message, at most 8 (B-F8). <!-- src: MAP:171; MAP:172; MAP:178 -->

Receiver to Ditto. The receiver checks method and path, authorization, length, size and content type, then parses and validates the message, and replies 200 with the outcome; the reply carries status fields only (B-F3). It classifies each message by session id and sequence number as `applied`, `duplicate`, `stale` or `stale_session`, and only an applied message is passed on (B-F4). For each applied message it sends one PATCH to the features of `pi_0`, with a 3.0 s timeout, unless it runs with `--dry-run` (B-F5). It also appends one JSON record per sample to a local run log (B-F7). <!-- src: MAP:173; MAP:174; MAP:175; MAP:177 -->

Onward from Ditto. For the node twins, the platform path runs from Ditto to Mosquitto, Telegraf, InfluxDB and Grafana (B-F6). Whether `pi_0` events travel this path is UNKNOWN: it was not checked. This is listed as future work (Section 9). <!-- src: MAP:176 -->

Monitor and offline tools. A staleness monitor on the laptop reads `pi_0` with one HTTP GET request per poll and logs changes of state (B-F9); Section 5.3 describes it. The prediction path is offline only: `scripts/ask_pi_twin.py` reads the newest sample of a receiver log and the frozen model v0 and prints a verdict, with no write to Ditto (B-F12). <!-- src: MAP:179; MAP:182 -->

Direction of the flow. Data flow from the Pi to the twin only. The reply to the Pi carries status fields only, and no code path sends an instruction from the twin to the Pi (B-F10). This was derived from reading the code; no counter-example was found. <!-- src: MAP:180 -->

The node path. Beside the Pi path, the laptop runs the node path on the same stack. `twin/publisher.py` writes `node_0` from real host telemetry and `node_1` to `node_9` from synthetic values; `twin/aggregator.py` reads the node values and writes the racks, then the cluster from the racks only; `twin/failure_detector.py` reads the nodes and logs predictions to a local state file, never to Ditto. The README's diagram shows this path and does not show the Pi path. <!-- src: README.md:64-87; MAP:162; MAP:181; MAP:249 -->

For the node twins, Ditto reaches Mosquitto through a Ditto Connectivity target connection inside the cluster; the connection does not survive a cluster restart and is re-created by a script. Telegraf reads the MQTT topics `opentwins/#` with `json_v2` and a flush interval of 10 s, and writes to InfluxDB v2, measurement `mqtt_consumer`; Grafana reads InfluxDB. <!-- src: README.md:162-169; README.md:84-86 -->

Type and Thing model. `scripts/setup_pi_type.py` creates the Twin Type `PiType` and the Thing `pi_0` from it. The Type declares five features, `cpu_utilization`, `memory_utilization`, `cpu_temperature_c`, `cpu_frequency_khz` and `link`, with empty properties on purpose: a Pi that has never reported must not look as if it measured 0.0. `pi_0` is deliberately not linked under any rack: it sits outside the rack tree. Whether the live cluster holds exactly this Type and Thing is UNKNOWN; it was not queried. This is listed as future work (Section 9). <!-- src: scripts/setup_pi_type.py:2,9,48-50; MAP:157; MAP:67 -->

Design decisions and trust boundaries. The Pi never talks to Ditto and never holds a Ditto credential; the Ditto credential stays on the laptop. The receiver is the only new network listener and the only holder of both secrets. The Pi needs three files and the Python standard library only. The link is plain HTTP without TLS: the bearer credential and every measurement are visible to anyone on the same network, and the sender refuses an `https://` address. The credential shows that the sender knows the secret; it does not authenticate the Pi hardware. <!-- src: SPEC:27-30; SPEC:230; SPEC:235; twin/pi_receiver.py:6; pi/pi_sender.py:601-602 -->

Where a design note and the code disagree (B-X1). An early design note of 2026-10-04 describes a transmitter `twin/pi_transmitter.py`, leaves the transport open (HTTP, MQTT or Bluetooth), and has the receiver import `patch_node` from the publisher. The code has `pi/pi_sender.py` and `twin/pi_receiver.py`, uses plain HTTP with a bearer credential, and calls `ditto()` and `enc()` from `twin/ditto_client.py`. The code follows the telemetry specification, which lists the corrections; the design note carries a header saying it is partly superseded. <!-- src: MAP:247 -->

Where a code header and the record disagree (B-X2). The header of `pi/pi_sender.py` says it has not been run on the Pi yet. Later notes record the live run of 2026-10-13 (854 messages) and the shakedown session of 2026-10-27 (479 messages), in these recorded sessions. The header is stale: the sender has run. The file belongs to the frozen set and was not edited. <!-- src: MAP:248; RUNS:1; RUNS:35-38; SES:11; SES:302 -->

Where the README and the code disagree (B-X3). The README's repository map and topology list only the node path. The Pi files (`twin/pi_receiver.py`, `twin/pi_protocol.py`, `twin/pi_staleness.py`, `pi/`, `scripts/setup_pi_type.py`) exist and are not in the README, which is dated 2026-08-25 and 09-22. The code decides. <!-- src: MAP:249 -->

In the remaining cases (B-X4 to B-X6) the note and the code agree: the dashboard panels filter on `node_`, the failure detector polls the node ids only, and the Type declares five features. <!-- src: MAP:250; MAP:251; MAP:252 -->
