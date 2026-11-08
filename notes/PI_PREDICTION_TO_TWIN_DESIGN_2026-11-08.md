# Storing the Pi's predictions in the twin: a design note (2026-11-08)

**DESIGN ONLY. Read-only study. Nothing was written to Ditto, nothing was run against the stack, and the writer script described in option B does not exist.** The study read `twin/pi_protocol.py`, `twin/pi_receiver.py`, `twin/ditto_client.py`, `twin/aggregator.py`, `twin/failure_detector.py`, `twin/publisher.py`, `twin/pi_staleness.py`, `scripts/setup_pi_type.py` and, for the names of its settings only, `twin/config.py`. No network was used. Tags: **[CODE file:line]** read in the repository on 2026-11-08; **[UNVERIFIED]** only the live Ditto, the live Grafana pipeline or a test on them can say. No claim here is "validated", and nothing says what the Pi will or will not do.

The professor said the predictions may be stored in the twin ("for now, the twin itself should be ok"). This note asks only: how, and at what risk.

## 1. What the code shows

1. **The Type of `pi_0` declares five features and no more.** `setup_pi_type.py` builds the type body with one empty-property entry for each name in `pp.FEATURES` plus `link` [CODE scripts/setup_pi_type.py:50]; the four names are `cpu_utilization`, `memory_utilization`, `cpu_temperature_c`, `cpu_frequency_khz` [CODE twin/pi_protocol.py:31-36]; `link` is `PI_LINK_FEATURE` [CODE twin/pi_receiver.py:40]. The Thing is created from the type by `POST /api/types/<type>/create/<thing>` [CODE scripts/setup_pi_type.py:58-72]. Nothing in the repository forbids Ditto from holding another feature on that Thing; whether Ditto accepts one is not decided by this code.
2. **`pi_receiver` drops unknown names that arrive from the Pi.** A measurement whose name is not in `FEATURES` is not validated and is collected in `rejected` [CODE twin/pi_protocol.py:329-331]; the receiver records the list as `rejected_features` in its run log [CODE twin/pi_receiver.py:234, 243]. The Ditto body is built only from the validated measurements plus `link` [CODE twin/pi_receiver.py:99-107] and sent as a merge-patch to `/api/2/things/<id>/features` [CODE twin/pi_receiver.py:85-96]. So a `pi_prediction` value sent by the Pi in its POST would be dropped. That is a statement about the Pi to receiver path only. A writer that talks to Ditto itself is not on that path, and the receiver's patch names only the features it knows: under merge-patch rules the other features of the Thing are left alone **[UNVERIFIED on this Ditto]**.
3. **`failure_detector` does NOT write predictions into the twin.** Its header says the prediction is "LOG-ONLY ... nothing is written back to Ditto" [CODE twin/failure_detector.py:20-27] and it prints "log-only prediction, no Ditto write-back" [CODE twin/failure_detector.py:117]. Its only Ditto call is a GET [CODE twin/failure_detector.py:80]; the predicted values go to a local file, `STATE_FILE`, under the key `predicted` for the nodes it tracks [CODE twin/failure_detector.py:180-197]. The predictor module says the same [CODE twin/predictor.py:19]. So there is **no precedent** for a prediction stored in Ditto, for `node_0` to `node_9` or for `pi_0`.
4. **The nearest precedents** are other things written into Ditto that are not Pi measurements: the `link` feature that the receiver writes with every applied message (`session_id`, `last_seq`, `last_received_epoch_ms`) [CODE twin/pi_receiver.py:99-107], the rack and cluster aggregates [CODE twin/aggregator.py:34-43], and the node features [CODE twin/publisher.py:156-165]. All three use one call shape: `PATCH /api/2/things/<id>/features` with content type `application/merge-patch+json`, through `twin/ditto_client.py` `ditto()` [CODE twin/ditto_client.py:34-42]. `link` was declared in the type before it was written; no feature has ever been added to a live Thing afterwards.
5. **Readers of `pi_0` are tolerant of an extra feature.** The staleness monitor reads the `link` feature and checks that the four named features are present and numeric; it says INCOMPLETE only when one of those four is missing [CODE twin/pi_staleness.py:36, 200]. An extra feature does not change that check. Ditto holds no per-feature timestamp, so an old value of an extra feature would stay after the Pi stops (the spec's "omitted is not fresh" and the monitor's limit (b), `notes/PI_TELEMETRY_SPEC_2026-10-11.md` section 6).
6. **Settings (names only, from `twin/config.py`):** the Ditto address, user and password; the Extended API address; the policy id; the namespace; the node, rack and cluster ids and types; the intervals; the failure tolerance; the MQTT and Influx settings. `ditto_client` reads them through `twin.config`, which loads the project's `.env`; **a writer built on it inherits that**, so it must never print its settings.
7. **The standing instruction** of the project owner forbids running `scripts/setup_pi_type.py --apply` again. The script is a dry run by default and makes no request without the flag [CODE scripts/setup_pi_type.py:5-6, 107]; it was only read, never run, for this note.

## 2. Could a new feature on `pi_0` be written WITHOUT `setup_pi_type.py --apply`?

**Probably yes, with the call shape the repository already uses**; **[UNVERIFIED]**, because only the live Ditto can say. What the code tells us is that nothing on the laptop side blocks it. What could reject it:

- **The policy.** The Thing is governed by the policy named in the type body [CODE scripts/setup_pi_type.py:42]. If the policy grants the `ditto` user write on `/features` as a whole (what the receiver's PATCH already needs), a new feature name is covered; if it lists feature names, it is not. **[UNVERIFIED]**
- **Validation in Ditto.** Newer Ditto versions can validate features against a model; this stack's configuration is not in the repository. **[UNVERIFIED]**
- **The type mechanism of the Extended API.** Instances are created from a type; whether the Extended API later compares an instance with its type is not visible here. **[UNVERIFIED]**
- **The downstream pipeline.** Ditto events go on to MQTT, the collector and InfluxDB (settings above); a new feature produces new events, and a string property (the verdict) may be stored, ignored or refused depending on that configuration. A refused or conflicting field type is not something to find out during a meeting. **[UNVERIFIED]**
- **Rate.** The receiver already patches `pi_0` every 3 s. A writer must not add a second stream at that rate.

## 3. Three options

**A. A separate answers log only.** Already implemented in the question tool: `--answer-log` appends one JSON line per answer (`answered_at_ms`, the question, the state with its age, the prediction, the verdicts, the model id); earlier lines are never rewritten; nothing touches Ditto. Cost: the twin does not hold the answer, so Grafana cannot show it.

**B. A small separate writer script, human-run once.** Not written in this prompt. Design:

- Name `scripts/write_pi_prediction.py`; reads **the newest line of an answers log** (it does not recompute, so there is one source of truth) and refuses unless that answer has `status` `ok` and is not older than a `--max-age` (default 30 s) on the laptop clock.
- **Dry run by default**: prints the exact request (method, path, body) and sends nothing. `--really-write` is the only flag that sends, and it sends **once** (no loop, no `--watch`).
- It writes **one feature**, `pi_prediction`, with the properties `predicted_max_temp_c`, `horizon_s`, `verdict`, `model_id`, `state_age_s`, `computed_at_ms` (all from the answer line), as `PATCH /api/2/things/<NAMESPACE>:pi_0/features` with `{"pi_prediction": {"properties": {...}}}` and `application/merge-patch+json`: the proven call shape of section 1, point 4. It touches no other feature and never calls the Extended API.
- It prints no setting, no credential, no address. Rollback is part of the same script: `--delete-feature` (with `--really-write`) sends the same call with `{"pi_prediction": null}` (merge-patch removes a key set to null **[UNVERIFIED on this Ditto]**).
- Its tests would use a fake `ditto` function; nothing in them reaches a network.

**C. Extend the Thing type through `setup_pi_type.py`.** Add `pi_prediction` to the five declared features and re-run the script. The script creates the type with PUT and the Thing with POST [CODE scripts/setup_pi_type.py:58-72]; adding a feature to a Thing that already exists would at least mean re-creating `pi_0`, which risks its history and the receiver's state. **Forbidden today** by the standing instruction, and not needed for A or B.

## 4. Recommendation

**Do A now (it is done) and B later, only if the professor asks for the value in the twin, and only after a human has reviewed the script.** Reasons: A has no risk; B writes one narrow feature through a call shape this repository has used for every write so far, with a dry-run default, a single shot and a built-in rollback; C is forbidden and heavier than the need. Do **not** write B before the Tuesday meeting: nothing about it can be tested without the live stack, and the live stack is exactly what must not be disturbed before a demo. At the meeting, say that the predictions are kept in an answers log and that storing them in the twin is designed and gated on a rehearsal.

## 5. The human-run rehearsal and the rollback (for option B, after it exists and has been reviewed)

Nothing here is run now. Placeholders only; the human types nothing secret into a file.

1. **Before.** Port-forwards up. Run the read-only staleness monitor once (`python twin/pi_staleness.py --once`) and save its state line. Save a read-only snapshot of the feature names of `pi_0` (a GET, by the human, for example with the monitor's own reader). Write the list down: it must be the five names of section 1, point 1.
2. **Review.** Read the script's diff and its tests. Run its tests. Run it **without** `--really-write` and read the printed request: one `PATCH` to the `features` path of `pi_0`; one key, `pi_prediction`; six property names; no setting printed.
3. **Make an answer.** Run the question tool once with `--answer-log` on a small program (a light one, so that the verdict is not CANNOT TELL for a reason you did not intend).
4. **Write once.** Run the writer with `--really-write`. Expect one HTTP status line, 200 or 204 **[UNVERIFIED]**; any 4xx is a stop: write it down and do not retry with other options.
5. **Look.** A GET of the feature `pi_prediction` shows the six properties. Ten seconds later, the four measurement features and `link` still update (the receiver is running) and `pi_prediction` is still there (the receiver's patches did not remove it). Run the staleness monitor again: the state is the same as before. Look at the collector's log for parse errors and at InfluxDB for new series **[UNVERIFIED]**.
6. **Rollback.** Run the writer with `--delete-feature --really-write`. A GET of `pi_prediction` must give 404, and the five features of step 1 must be unchanged. If the feature stays, delete it by hand with the Ditto API (a `DELETE` of that one feature) and write down that the script's rollback failed.
7. **Decide.** Only after step 6 passed, decide whether to write again.

## 6. Risks

- **A stale value looks fresh.** Ditto keeps the last value; after the Pi or the receiver stops, `pi_prediction` still shows the old verdict. `computed_at_ms` and `state_age_s` are the only freshness markers, and a reader must use them. Never read the feature without them.
- **A verdict can be taken for a fact.** The properties carry `model_id` (v0) and the verdict string, but not the words "frozen, not validated"; any display of the feature must show that status next to it.
- **Policy or validation may refuse the write** (section 2). Cost: a 4xx and a note; no harm.
- **The pipeline may choke on a string property** or create new series (section 2). Cost: noise in InfluxDB or Telegraf errors; reversible by the rollback, but the stored series would stay.
- **Credentials.** The writer would load the project's settings through `twin.config`. It must never print them and must never be run with output pasted into a chat.
- **Scope creep.** A writer that loops would double the write rate on `pi_0` and make a stored prediction look like a live feed. B is one shot by design; a repeated writer is a separate decision with its own note.
- **None of this changes what v0 is**: frozen, fitted on one run, not validated, blind to anything outside the range recorded in `notes/PI_ASK_COVERAGE_2026-11-08.json`.
