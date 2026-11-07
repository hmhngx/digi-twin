"""
Read-only staleness monitor for the pi_0 Thing.

    python twin/pi_staleness.py --once
    python twin/pi_staleness.py --interval 1 --duration 600 --tolerance 9

Why it exists. Nothing on the twin side marks pi_0 stale when updates stop: Ditto
keeps the last values, and the only freshness marker is the `link` feature that
twin/pi_receiver.py writes with every applied message (session_id, last_seq,
last_received_epoch_ms). This process reads that feature and applies the rule the
telemetry spec states (notes/PI_TELEMETRY_SPEC_2026-10-11.md, silence section):
stale when now - last_received_epoch_ms > FAILURE_TOLERANCE_SEC.

What it does. Each poll is ONE read-only GET of the pi_0 Thing through the repo's
own twin/ditto_client.py. It never writes to Ditto, never calls the Extended API,
and does not touch the Pi, the receiver or the cluster. It prints and logs state
TRANSITIONS only (plus a "session changed" event), and keeps two local files, both
under notes/ with a leading underscore so that git ignores them:
    notes/_pi_staleness_state.json         latest verdict, rewritten each poll
    notes/_pi_staleness_transitions.jsonl  append-only: transitions and session changes
A transition line never contains a session id, an address or exception text.

Clock domain. `now` is the laptop clock (twin.pi_protocol.now_ms, read AFTER the
reply arrives). last_received_epoch_ms was stamped by the receiver with the same
function on the same machine, so no Pi clock and no cross-device offset enters.
Reading `now` after the reply makes the age slightly too large (by the GET time),
never too small, so a fresh message cannot produce a negative age.

States, in precedence order (first match wins):
    UNKNOWN        Ditto unreachable, HTTP error other than 404, or a malformed reply.
                   We cannot tell, so it is never reported as STALE or SYNCHRONIZED.
    NO_LINK        the Thing or its link feature does not exist, or is empty/incomplete
                   (no session_id, no last_received_epoch_ms).
    CLOCK_ANOMALY  age < 0: the timestamp is in the future, so it cannot be trusted.
    STALE          age > tolerance (strictly greater; age == tolerance is fresh).
    INCOMPLETE     link fresh, but one of the four features is missing or non-numeric.
    SYNCHRONIZED   link fresh and all four features present with numeric values.

Honest limits, none of them softened:
  (a) A stopped Pi and a dead receiver look identical: when the receiver dies, `link`
      stops updating too (spec, silence section).
  (b) One stale feature while the others keep arriving cannot be seen. Ditto holds no
      per-feature timestamp and "omitted is not fresh" means the old value stays; the
      monitor can only check that each feature is PRESENT, not that it is fresh.
  (c) It cannot verify that all four values come from the CURRENT session. After a Pi
      restart the old session's values stay until the new session overwrites them.
  (d) Worst-case flag latency = tolerance + poll interval + GET time [arithmetic, not
      measured].
  (e) Ditto unreachable is UNKNOWN, not stale.
  (f) Tested only against fakes, a loopback fake Ditto and recorded receiver logs; it
      has not been validated against a live twin receiving live Pi traffic.

Importing twin.config loads the repo's .env through python-dotenv, as every other
module in twin/ does. This module never opens, reads or prints it.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, NamedTuple, Optional

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from twin import pi_protocol as pp  # noqa: E402
from twin.config import FAILURE_TOLERANCE_SEC, thing  # noqa: E402
from twin.ditto_client import ditto, enc  # noqa: E402

PI_THING_ID = thing("pi_0")
LINK_FEATURE = "link"                          # same name twin/pi_receiver.py writes (a test checks)
LINK_FIELDS = ("session_id", "last_received_epoch_ms")
FEATURE_NAMES = tuple(pp.FEATURES)

DEFAULT_TOLERANCE_S = FAILURE_TOLERANCE_SEC    # the repo's value; not a new threshold
DEFAULT_INTERVAL_S = 1.0
GET_TIMEOUT_SEC = 3.0                          # network timeout of one GET (the receiver uses 3 s for its Ditto call)

DEFAULT_STATE_PATH = ROOT / "notes" / "_pi_staleness_state.json"
DEFAULT_LOG_PATH = ROOT / "notes" / "_pi_staleness_transitions.jsonl"

SYNCHRONIZED = "SYNCHRONIZED"
STALE = "STALE"
INCOMPLETE = "INCOMPLETE"
NO_LINK = "NO_LINK"
UNKNOWN = "UNKNOWN"
CLOCK_ANOMALY = "CLOCK_ANOMALY"


class Snapshot(NamedTuple):
    """What one GET of pi_0 returned, already stripped of transport details.

    kind: "ok" (features holds the Thing's `features` object), "no_thing" (HTTP 404),
    "unreachable" (no reply, or an HTTP error other than 404) or "malformed"."""

    kind: str
    detail: str = ""
    features: Any = None


class Verdict(NamedTuple):
    state: str
    reason: str
    age_s: Optional[float]


# --------------------------------------------------------------------------
# Pure classification (no I/O)
# --------------------------------------------------------------------------
def _is_number(value: Any) -> bool:
    if isinstance(value, bool):
        return False
    if isinstance(value, int):
        return True
    return isinstance(value, float) and math.isfinite(value)


def _link_properties(features: Any) -> Optional[Mapping]:
    """The link feature's properties if features is shaped like a Thing's features, else None."""
    if not isinstance(features, Mapping):
        return None
    link = features.get(LINK_FEATURE)
    if not isinstance(link, Mapping):
        return None
    props = link.get("properties")
    return props if isinstance(props, Mapping) else None


def _session_of(snapshot: Snapshot) -> Optional[str]:
    if snapshot.kind != "ok":
        return None
    props = _link_properties(snapshot.features)
    session = props.get("session_id") if props is not None else None
    return session if isinstance(session, str) and session else None


def _feature_problems(features: Mapping) -> List[str]:
    problems = []
    for name in FEATURE_NAMES:
        entry = features.get(name)
        props = entry.get("properties") if isinstance(entry, Mapping) else None
        value = props.get("value") if isinstance(props, Mapping) else None
        if value is None:
            problems.append("%s (missing)" % name)
        elif not _is_number(value):
            problems.append("%s (non-numeric)" % name)
    return problems


def classify(snapshot: Snapshot, now_ms: Any, tolerance_s: Any) -> Verdict:
    """State of pi_0 at `now_ms` (laptop epoch ms) for a tolerance in seconds. Pure."""
    if (isinstance(tolerance_s, bool) or not isinstance(tolerance_s, (int, float))
            or not math.isfinite(tolerance_s) or tolerance_s < 0):
        raise ValueError("tolerance_s must be a finite number >= 0")
    if snapshot.kind in ("unreachable", "malformed"):
        return Verdict(UNKNOWN, "cannot tell: " + (snapshot.detail or snapshot.kind), None)
    if snapshot.kind == "no_thing":
        return Verdict(NO_LINK, "pi_0 Thing not found" + (" (%s)" % snapshot.detail if snapshot.detail else ""), None)
    if snapshot.kind != "ok":
        return Verdict(UNKNOWN, "cannot tell: unrecognised snapshot kind", None)

    features = snapshot.features
    if features is None or (isinstance(features, Mapping) and not features):
        return Verdict(NO_LINK, "Thing has no features", None)
    if not isinstance(features, Mapping):
        return Verdict(UNKNOWN, "cannot tell: features is not an object", None)
    link = features.get(LINK_FEATURE)
    if link is None:
        return Verdict(NO_LINK, "no link feature", None)
    if not isinstance(link, Mapping):
        return Verdict(UNKNOWN, "cannot tell: link feature is not an object", None)
    props = link.get("properties")
    if props is None or (isinstance(props, Mapping) and not props):
        return Verdict(NO_LINK, "link feature has no properties", None)
    if not isinstance(props, Mapping):
        return Verdict(UNKNOWN, "cannot tell: link properties is not an object", None)
    session = props.get("session_id")
    if session is None or session == "":
        return Verdict(NO_LINK, "link has no session_id", None)
    if not isinstance(session, str):
        return Verdict(UNKNOWN, "cannot tell: link.session_id is not a string", None)
    received = props.get("last_received_epoch_ms")
    if received is None:
        return Verdict(NO_LINK, "link has no last_received_epoch_ms", None)
    if not _is_number(received):
        return Verdict(UNKNOWN, "cannot tell: link.last_received_epoch_ms is not a number", None)

    age_ms = now_ms - received
    age_s = age_ms / 1000.0
    if age_ms < 0:
        return Verdict(CLOCK_ANOMALY, "receipt time is %.3f s in the future" % -age_s, age_s)
    if age_ms > round(tolerance_s * 1000.0, 6):     # round: 1.1 * 1000 is 1100.0000000000002
        return Verdict(STALE, "no update for %.3f s (tolerance %.3f s)" % (age_s, tolerance_s), age_s)
    problems = _feature_problems(features)
    if problems:
        return Verdict(INCOMPLETE, "link age %.3f s is within tolerance, but missing or non-numeric: %s"
                       % (age_s, ", ".join(problems)), age_s)
    return Verdict(SYNCHRONIZED, "link age %.3f s within tolerance %.3f s, all four features present"
                   % (age_s, tolerance_s), age_s)


# --------------------------------------------------------------------------
# The one read: GET the Thing
# --------------------------------------------------------------------------
def read_snapshot(ditto_fn: Callable[..., Any], thing_id: str, timeout: float = GET_TIMEOUT_SEC) -> Snapshot:
    """One GET of the Thing. Never raises; a failure is a Snapshot that classifies as UNKNOWN."""
    path = "/api/2/things/" + enc(thing_id)
    try:
        reply = ditto_fn("GET", path, timeout=timeout)
    except Exception as exc:   # no reply of any kind: say which kind of error, never its text (it can hold an address)
        return Snapshot("unreachable", "GET failed (%s)" % type(exc).__name__)
    status = reply.status_code
    if status == 404:
        return Snapshot("no_thing", "HTTP 404")
    if status != 200:
        return Snapshot("unreachable", "HTTP %s" % status)
    try:
        body = reply.json()
    except ValueError:
        return Snapshot("malformed", "reply is not JSON")
    if not isinstance(body, dict):
        return Snapshot("malformed", "reply is not a JSON object")
    return Snapshot("ok", features=body.get("features"))


# --------------------------------------------------------------------------
# Monitor: poll, remember, print and log transitions only
# --------------------------------------------------------------------------
def _stamp(ms: int) -> str:
    return time.strftime("%H:%M:%SZ", time.gmtime(ms / 1000.0))


class Monitor:
    def __init__(
        self,
        ditto_fn: Callable[..., Any],
        thing_id: str = PI_THING_ID,
        tolerance_s: float = DEFAULT_TOLERANCE_S,
        clock_ms: Callable[[], int] = pp.now_ms,
        emit: Callable[[str], None] = print,
        state_path: Optional[Path] = None,
        log_path: Optional[Path] = None,
        timeout: float = GET_TIMEOUT_SEC,
    ):
        self.ditto_fn = ditto_fn
        self.thing_id = thing_id
        self.tolerance_s = tolerance_s
        self.clock_ms = clock_ms
        self.emit = emit
        self.state_path = state_path
        self.log_path = log_path
        self.timeout = timeout
        self.state: Optional[str] = None
        self.state_since_ms: Optional[int] = None
        self.checked_at_ms: Optional[int] = None
        self.polls = 0
        self.session_changes = 0
        self._last_session: Optional[str] = None
        self._io_warned = False

    def poll(self) -> Verdict:
        snapshot = read_snapshot(self.ditto_fn, self.thing_id, self.timeout)
        now = self.clock_ms()                      # after the reply: see the module docstring
        verdict = classify(snapshot, now, self.tolerance_s)
        self.polls += 1
        self.checked_at_ms = now
        if verdict.state != self.state:
            previous, self.state, self.state_since_ms = self.state, verdict.state, now
            self.emit("%s %s -> %s: %s" % (_stamp(now), previous or "start", verdict.state, verdict.reason))
            self._log({"event": "transition", "at_ms": now, "from": previous, "to": verdict.state,
                       "reason": verdict.reason, "age_s": verdict.age_s})
        session = _session_of(snapshot)
        if session is not None:
            if self._last_session is not None and session != self._last_session:
                self.session_changes += 1
                self.emit("%s session changed" % _stamp(now))
                self._log({"event": "session_changed", "at_ms": now})
            self._last_session = session
        self._write_state(verdict)
        return verdict

    # -- local outputs: a failure to write never stops the monitor ---------------
    def _log(self, record: Dict[str, Any]) -> None:
        if self.log_path is None:
            return
        try:
            with open(self.log_path, "a", encoding="utf-8", newline="\n") as handle:
                handle.write(json.dumps(record, separators=(",", ":")) + "\n")
        except OSError as exc:
            self._io_problem(exc)

    def _write_state(self, verdict: Verdict) -> None:
        if self.state_path is None:
            return
        body = {
            "state": verdict.state,
            "reason": verdict.reason,
            "age_s": verdict.age_s,
            "checked_at_ms": self.checked_at_ms,
            "state_since_ms": self.state_since_ms,
            "tolerance_s": self.tolerance_s,
            "polls": self.polls,
            "session_changes": self.session_changes,
        }
        tmp = self.state_path.with_name(self.state_path.name + ".tmp")
        try:
            tmp.write_text(json.dumps(body, indent=2), encoding="utf-8")
            os.replace(tmp, self.state_path)
        except OSError as exc:
            self._io_problem(exc)

    def _io_problem(self, exc: OSError) -> None:
        if not self._io_warned:
            self._io_warned = True
            self.emit("WARN cannot write the monitor's output files (%s); continuing without them" % type(exc).__name__)


def run(
    monitor: Monitor,
    interval_s: float = DEFAULT_INTERVAL_S,
    duration_s: Optional[float] = None,
    monotonic: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
) -> None:
    """Poll on a fixed grid until `duration_s` has passed (forever if None). A poll that overruns its slot
    makes the next one start at once; missed grid points are skipped, not replayed."""
    start = monotonic()
    next_poll = start
    while duration_s is None or monotonic() - start < duration_s:
        monitor.poll()
        next_poll += interval_s
        if duration_s is not None and next_poll - start >= duration_s:
            break
        remaining = next_poll - monotonic()
        if remaining > 0:
            sleep(remaining)
        else:
            next_poll = monotonic()


# --------------------------------------------------------------------------
# Command line
# --------------------------------------------------------------------------
def _positive_finite(value: str) -> float:
    try:
        number = float(value)
    except ValueError:
        number = 0.0
    if not (math.isfinite(number) and number > 0):
        raise argparse.ArgumentTypeError("must be a finite number greater than 0")
    return number


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        prog="pi_staleness",
        description="Read-only staleness monitor for the pi_0 Thing: one GET per poll, prints and logs "
                    "state transitions, never writes to Ditto. Exit code with --once: 0 SYNCHRONIZED, "
                    "1 anything else, 2 usage error.",
    )
    p.add_argument("--interval", type=_positive_finite, default=DEFAULT_INTERVAL_S,
                   help="seconds between polls (default %g)" % DEFAULT_INTERVAL_S)
    p.add_argument("--tolerance", type=_positive_finite, default=DEFAULT_TOLERANCE_S,
                   help="seconds without an update before STALE (default FAILURE_TOLERANCE_SEC = %g)" % DEFAULT_TOLERANCE_S)
    p.add_argument("--duration", type=_positive_finite, default=None,
                   help="stop after this many seconds (default: until Ctrl+C)")
    p.add_argument("--once", action="store_true",
                   help="one read: print the state and exit (writes the state file, appends no transition)")
    return p.parse_args(argv)


def main(
    argv: Optional[List[str]] = None,
    *,
    ditto_fn: Optional[Callable[..., Any]] = None,
    clock_ms: Optional[Callable[[], int]] = None,
    emit: Callable[[str], None] = print,
    state_path: Optional[Path] = DEFAULT_STATE_PATH,
    log_path: Optional[Path] = DEFAULT_LOG_PATH,
    monotonic: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
) -> int:
    args = parse_args(argv)
    ditto_fn = ditto_fn if ditto_fn is not None else ditto
    clock_ms = clock_ms if clock_ms is not None else pp.now_ms
    if args.once:
        monitor = Monitor(ditto_fn, PI_THING_ID, args.tolerance, clock_ms, emit=lambda line: None,
                          state_path=state_path, log_path=None)
        verdict = monitor.poll()
        emit("%s %s: %s" % (_stamp(monitor.checked_at_ms), verdict.state, verdict.reason))
        return 0 if verdict.state == SYNCHRONIZED else 1
    monitor = Monitor(ditto_fn, PI_THING_ID, args.tolerance, clock_ms, emit=emit,
                      state_path=state_path, log_path=log_path)
    try:
        run(monitor, args.interval, args.duration, monotonic, sleep)
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
