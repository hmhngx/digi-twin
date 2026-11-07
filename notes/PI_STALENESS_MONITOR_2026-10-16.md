# pi_0 staleness monitor, 2026-10-16

Offline build, nothing committed. Files: `twin/pi_staleness.py`, `tests/test_pi_staleness.py`, this note. Why: `notes/SYNC_DEFINITION_AND_PURPOSE_2026-10-15.md` sections B and D1 found that nothing on the twin side marks `pi_0` stale; the only freshness marker is the `link` feature, and nothing reads it. The monitor applies the rule already stated in `notes/PI_TELEMETRY_SPEC_2026-10-11.md` (silence section): stale when `now - link.last_received_epoch_ms > FAILURE_TOLERANCE_SEC` (default 9 s, `twin/config.py:25`, not a new threshold).

## What it does

One read-only `GET` of the `<namespace>:pi_0` Thing per poll (default every 1.0 s) through `twin/ditto_client.py`; classifies it; prints and logs **transitions only** plus a "session changed" event. It never writes to Ditto (no PATCH/PUT/POST/DELETE, no Extended API); the professor has not decided whether derived flags may enter the twin. Local outputs, both git-ignored (`git check-ignore -v` confirmed rule `notes/_*` for both): `notes/_pi_staleness_state.json` (latest verdict, rewritten each poll) and `notes/_pi_staleness_transitions.jsonl` (append-only; no session ids, no exception text).

| State | Meaning (first match wins, in this order) |
|---|---|
| UNKNOWN | Ditto unreachable, HTTP error other than 404, malformed reply. Never reported as STALE or SYNCHRONIZED. |
| NO_LINK | Thing or `link` missing/empty, or `link` lacks `session_id` / `last_received_epoch_ms`. |
| CLOCK_ANOMALY | age < 0: not trusted. |
| STALE | age > tolerance, strictly (age == tolerance is fresh; +1 ms is stale). |
| INCOMPLETE | link fresh, but one of the four features is missing or non-numeric (named in the reason). |
| SYNCHRONIZED | link fresh and `cpu_utilization`, `memory_utilization`, `cpu_temperature_c`, `cpu_frequency_khz` all present and numeric. |

`now` is the laptop clock (`pi_protocol.now_ms`), read after the reply; `last_received_epoch_ms` was stamped by the receiver with the same function on the same machine: one clock domain, no Pi clock.

## Limits (as in the module docstring)

(a) A stopped Pi and a dead receiver look identical. (b) One stale feature while the others keep arriving cannot be seen: Ditto holds no per-feature timestamp, so the monitor checks presence, not freshness. (c) It cannot verify that all four values come from the current session. (d) Worst-case flag latency = tolerance + poll interval + GET time [arithmetic, not measured]; with the defaults, 9 + 1 s plus up to the 3 s GET timeout. (e) Ditto unreachable is UNKNOWN, not stale. (f) Tested only against fakes, a loopback fake Ditto and recorded logs.

## Run

```
python twin/pi_staleness.py --once                         # one read; exit 0 SYNCHRONIZED, 1 otherwise, 2 usage error
python twin/pi_staleness.py --interval 1 --duration 600    # transitions only; Ctrl+C to stop
python twin/pi_staleness.py --tolerance 20                 # override the 9 s default
python -m unittest tests.test_pi_staleness                 # the new tests
```

## Replay of the two real receiver logs (read-only)

Each record's `received_at_ms` stands in for the Ditto `link` timestamp (the dry run sent nothing to Ditto), with a simulated 1.0 s poll from the first message. Features accumulate the way the receiver's merge-patch would leave them. It ignores the PATCH delay (live median 110 ms), so a real monitor would see each message about that much later. [log, recomputed with `tests/test_pi_staleness.py::replay`]

| | Dry run (384 msgs, 1172.9 s) | Live run (854 msgs, 2558.8 s) |
|---|---|---|
| STALE episodes | **1** | **0** |
| Episode | starts +189.0 s, ends +207.0 s (18 STALE polls); last message before it at +179.767 s | none |
| Detection delay (flag time minus last message) | 9.233 s; 9.033 to 9.933 s over ten poll phases (0 to 900 ms) | none |
| Recovery (first fresh poll minus next message) | 0.614 s | none |
| Gap seen by the monitor / by `analyze_pi_run.py` at 9 s | 26.619 s / 26.619 s | none / none |
| Polls by state | SYNCHRONIZED 1152, STALE 18, INCOMPLETE 3 | SYNCHRONIZED 2556, INCOMPLETE 3 |
| First SYNCHRONIZED | +3.0 s (seq 0 has no CPU, so INCOMPLETE until seq 1) | +3.0 s |

Both expectations held (dry one episode, live zero), checked at ten poll phases and at 0.25 s polling. A gap only slightly over the tolerance can be missed by a 1 s poll (synthetic test: a 9.5 s gap is seen at one of four phases); the real gaps here were far from that edge (live max 3.928 s, dry outage 26.619 s).

## Tests and checks

New: 75 tests (classify, precedence, boundary, loop with fake client and clock, session change, Ditto failure, CLI exit codes, read-only guarantee including an AST check of the source and a wire test through the real client against a loopback fake, replay). Full suite (`python -m unittest discover -s tests -t .`, Windows, Python 3.12.10): before 451 ran, 0 failed, 10 skipped; after 526 ran, 0 failed, 10 skipped (451 + 75). The new tests passed on three consecutive runs (system Python twice, the repo venv once). Four deliberate mutations of the module (boundary `>=`, `PATCH` instead of `GET`, unreachable mapped away from UNKNOWN, anomaly threshold) each made tests fail; the module was restored byte-identical. Replay tests skip with a reason if the git-ignored logs are absent.

## Deviations and decisions the design left open

- One `GET` of the whole Thing (the call `failure_detector.snapshot_node` and the pipeline check already use), parsing only `link` and the four values; no `fields=` selector, which nothing in this repo uses.
- `link` without `session_id` or `last_received_epoch_ms` is NO_LINK; those fields with the wrong type are UNKNOWN (malformed).
- `--once` writes the state file but appends no transition line. A failed output write prints one WARN and never stops the monitor. CLI rejects non-positive or non-finite values with exit 2.
- A 3.0 s GET timeout constant (a network timeout, not a synchronization threshold).
- Importing `twin.config` loads `.env` through python-dotenv like every `twin/` module; the monitor and I never opened or printed it.

## NOT DONE / NOT CLAIMED

- **Live read: not checked.** One `--once` was tried; nothing answered (`UNKNOWN`, `GET failed (ConnectionError)`, exit 1). That also shows UNKNOWN is not reported as STALE. I deleted the state file it wrote.
- No live validation, no run against a live twin with live Pi traffic, no measured flag latency.
- No Pi involvement, no receiver or cluster change, no port-forward started.
- No Grafana panel, no alert, no write-back to Ditto; no per-feature freshness; no receiver heartbeat.
- Not committed or staged.
