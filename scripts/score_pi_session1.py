#!/usr/bin/env python3
"""
Read-only scorer for Pi session 1 (criteria A to E of notes/PI_SESSION1_PLAN_2026-10-13.md, lines 26-34) and
for the staleness-monitor trials (M1 to M3). Standard library only, no network, no subprocess.

    python scripts/score_pi_session1.py --receiver notes/_pi_runs/receiver_<UTC>.jsonl --session <id> \
        --sender-log sender_stderr.txt --reference reference_<name>.jsonl --stimulus stimulus_<name>.jsonl \
        --transitions transitions.jsonl --throttled-before 0x0 --throttled-after 0x0 --cpuinfo-readable yes \
        [--json report.json]

WRITTEN BEFORE SESSION 1 HAD RUN. The behaviour of this file comes from the written criteria (embedded below, checked
against the plan file by a test) and from tests/test_score_pi_session1.py, never from session 1 data. It is not to be
changed after session 1 data has been seen; if it has to change, a new dated note says so.

WHAT IT DOES NOT DO. No overall PASS: one verdict per criterion. A criterion whose input is missing prints
"NOT SCORED: <reason>". Where a criterion can be read two ways, both readings are computed and printed, one is named
the primary (the one the verdict line follows) and a line says when the other would give a different verdict.
Malformed input is a clear error naming the line (exit 2), never a crash and never a silent skip.

WRITES. Nothing, except the optional --json/--out file, which is created exclusively (an existing file is refused) and
never under a directory called _pi_runs. Input files are opened for reading only.

LOG FORMATS (read from the code that writes them, not from session 1 data):
  receiver log   twin/pi_receiver.py:222-236   "sample" records: session_id, seq, status, sent_at_ms (Pi clock),
                 received_at_ms (receiver clock), measurements {name: {value, measured_at_ms[, window_ms]}}
  reference log  pi/reference_logger.py:25-37  "start" (t_epoch_ms), "sample" (t_done_mono_ns, process_time_s)
  stimulus log   pi/stimulus.py:45-60          "start" (n_workers, n_cpus, pinned_cpus), "end"; Pi clock t_epoch_ms
  sender log     pi/pi_sender.py:310-325       "ntp check (start|end): ..." lines on stderr
  transitions    NOT VERIFIED. Only 'event "transition"' and 'at_ms' are given in the task. The field that holds the new
                 state is looked up under TRANSITION_STATE_KEYS in this order, or --transition-state-field.
"""
from __future__ import annotations

import argparse
import bisect
import datetime
import json
import math
import re
import statistics
import sys
from pathlib import Path
from typing import Any, Dict, List, NamedTuple, Optional, Sequence, Tuple

# --------------------------------------------------------------------------
# The criteria, verbatim. A to E are lines 26, 28, 30, 32, 34 of the plan; a test fails if the plan differs.
# --------------------------------------------------------------------------
PLAN_FILE = "notes/PI_SESSION1_PLAN_2026-10-13.md"
PLAN_FIRST_LINE = 26
CRITERIA_A = "A. no message with age at send above 100 ms (before the fix: 42 at 258-349 ms);"
CRITERIA_B = "B. the `ntp check (start)` and `ntp check (end)` lines each show the adjtimex verdict equal to the timedatectl answer; adjtimex None = fail;"
CRITERIA_C = "C. over the sender-only first 10 minutes (about 200 messages, first message excluded): at most 2 cpu_utilization values above 1.0 %, none of them spaced 60-63 s apart, and at most 2 cpu_frequency_khz readings of 1400000 (live run before the fix: 45 values above 1.0 % of 853, of which 42 in the message after a timedatectl run; 1400000 in 47 of 854, of which 42 there; other messages: 3 of 811 and 5 of 812);"
CRITERIA_D = "D. report only: the logger's own CPU cost (process_time_s per second) and the change in the sender's idle CPU when the logger starts;"
CRITERIA_E = "E. shakedown: workers niced +10 and on different cores, sender delivery uninterrupted during the stimulus, no under-voltage bit in `vcgencmd get_throttled` after the run, and whether cpuinfo_cur_freq is readable as the normal user."
PLAN_CRITERIA = (CRITERIA_A, CRITERIA_B, CRITERIA_C, CRITERIA_D, CRITERIA_E)

# The monitor criteria are not part of the plan.
MONITOR_M1 = "M1 In each trial, STALE is printed within 13 s of the last message the receiver logged."
MONITOR_M2 = ("M2 0 transitions to STALE, NO_LINK, CLOCK_ANOMALY or UNKNOWN while the sender runs normally, "
              "ignoring the first 10 s after each restart.")
MONITOR_M3 = "M3 In each trial, SYNCHRONIZED is printed within 10 s of the first message of the new session."
MONITOR_NOTE = "(Observations from 3 trials, not a validation.)"
MONITOR_CRITERIA = (MONITOR_M1, MONITOR_M2, MONITOR_M3, MONITOR_NOTE)

# --------------------------------------------------------------------------
# Decision constants. Each one is mutated by the mutation check; do not change them to fit data.
# --------------------------------------------------------------------------
AGE_LIMIT_MS = 100             # A: a measurement is "above" if its age at send is strictly greater
CPU_LIMIT_PERCENT = 1.0        # C(i): strictly greater
WINDOW_MS = 600_000            # C: sent_at_ms - first.sent_at_ms < WINDOW_MS
PAIR_MIN_MS = 60_000           # C(ii): spacing 60 s ...
PAIR_MAX_MS = 63_000           # ... to 63 s
FREQ_FLAG_KHZ = 1_400_000      # C(iii)
CPU_HIGH_MAX = 2               # C(i): at most
FREQ_FLAG_MAX = 2              # C(iii): at most
DEFAULT_SENDER_INTERVAL_S = 3.0   # pi/pi_sender.py:46
GAP_FACTOR = 2                 # E: longest gap at most GAP_FACTOR x the sender interval
D_EXCLUDE_AFTER_MS = 30_000    # D(ii): first 30 s after the logger start are excluded
D_WINDOW_MS = 300_000          # D(ii): 5 minutes
D_MIN_N = 20                   # D(ii): a window with fewer messages is NOT SCORED
M1_LIMIT_MS = 13_000
M2_IGNORE_MS = 10_000
M3_LIMIT_MS = 10_000
BAD_STATES = ("STALE", "NO_LINK", "CLOCK_ANOMALY", "UNKNOWN")
TRANSITION_STATE_KEYS = ("to", "to_state", "new_state", "state")
THROTTLED_UNDERVOLT_NOW = 0    # vcgencmd get_throttled bit 0: under-voltage detected
THROTTLED_UNDERVOLT_EVER = 16  # bit 16: under-voltage has occurred since boot

PLAN_TAG = "[%s:%d]"


class InputError(Exception):
    """An input file or argument is not acceptable. The message names the file and, where there is one, the line."""


class SessionChoiceError(InputError):
    """The receiver log holds several sessions and --session is missing or wrong. Never guessed."""


# --------------------------------------------------------------------------
# Strict readers
# --------------------------------------------------------------------------
INT_BOUND = 2 ** 63   # integers on the wire stay below this, so no later conversion to float can overflow
MISSING_LIST_CAP = 1000   # most missing seq numbers listed; the count is always exact


def _is_int(x: Any) -> bool:
    return isinstance(x, int) and not isinstance(x, bool) and -INT_BOUND < x < INT_BOUND


def _is_num(x: Any) -> bool:
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        return False
    return -INT_BOUND < x < INT_BOUND if isinstance(x, int) else math.isfinite(x)


def _missing_seqs(present: Any, lo: int, hi: int) -> Tuple[int, List[int]]:
    """(how many integers of [lo, hi] are not in `present`, the first MISSING_LIST_CAP of them). Costs time in
    proportion to len(present) and the cap, not to the width of the range."""
    if hi < lo:
        return 0, []
    have = {s for s in present if lo <= s <= hi}
    total = hi - lo + 1 - len(have)
    wanted = min(total, MISSING_LIST_CAP)
    found: List[int] = []
    k = lo
    while len(found) < wanted:
        if k not in have:
            found.append(k)
        k += 1
    return total, found


def _reject_constant(name: str) -> Any:
    raise ValueError("non-finite number " + name)


def read_jsonl(path: Any, label: str) -> List[Tuple[int, Dict[str, Any]]]:
    """[(line number, object)] for a JSONL file. A blank line, a line that is not valid UTF-8, not JSON or not a JSON
    object is an InputError naming the line. The file is opened for reading only."""
    name = Path(path).name
    try:
        data = Path(path).read_bytes()
    except OSError as exc:
        raise InputError("%s %s: cannot be read (%s)" % (label, name, type(exc).__name__))
    chunks = data.split(b"\n")
    if chunks and chunks[-1] == b"":
        chunks.pop()
    out: List[Tuple[int, Dict[str, Any]]] = []
    for number, raw in enumerate(chunks, 1):
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            raise InputError("%s %s line %d: not valid UTF-8" % (label, name, number))
        if not text.strip():
            raise InputError("%s %s line %d: blank line" % (label, name, number))
        try:
            obj = json.loads(text, parse_constant=_reject_constant)
        except (ValueError, RecursionError) as exc:   # RecursionError: JSON nested thousands deep
            raise InputError("%s %s line %d: not valid JSON (%s)" % (label, name, number, getattr(exc, "msg", exc)))
        if not isinstance(obj, dict):
            raise InputError("%s %s line %d: not a JSON object" % (label, name, number))
        out.append((number, obj))
    return out


def _need_int(rec: Dict[str, Any], key: str, where: str) -> int:
    value = rec.get(key)
    if not _is_int(value):
        raise InputError("%s: %r is missing or not an integer" % (where, key))
    return value


def _record_type(rec: Dict[str, Any], where: str) -> str:
    kind = rec.get("type")
    if not isinstance(kind, str):
        raise InputError("%s: the record has no string 'type'" % where)
    return kind


# --------------------------------------------------------------------------
# Receiver log
# --------------------------------------------------------------------------
class Sample(NamedTuple):
    line: int
    session_id: str
    seq: int
    status: str
    sent_at_ms: int
    received_at_ms: int
    measurements: Dict[str, Dict[str, Any]]
    rejected: int


class SessionInfo(NamedTuple):
    session_id: str
    first_ms: int
    last_ms: int
    count: int


def load_receiver(path: Any) -> List[Sample]:
    name = Path(path).name
    samples: List[Sample] = []
    for number, rec in read_jsonl(path, "receiver log"):
        where = "receiver log %s line %d" % (name, number)
        if _record_type(rec, where) != "sample":
            continue
        session_id = rec.get("session_id")
        if not isinstance(session_id, str) or not session_id:
            raise InputError("%s: 'session_id' is missing or not a non-empty string" % where)
        status = rec.get("status")
        if not isinstance(status, str):
            raise InputError("%s: 'status' is missing or not a string" % where)
        measurements = rec.get("measurements")
        if not isinstance(measurements, dict):
            raise InputError("%s: 'measurements' is missing or not an object" % where)
        for feature, entry in measurements.items():
            if not isinstance(entry, dict):
                raise InputError("%s: measurement %r is not an object" % (where, feature))
            if not _is_int(entry.get("measured_at_ms")):
                raise InputError("%s: measurement %r has no integer 'measured_at_ms'" % (where, feature))
            if not _is_num(entry.get("value")):
                raise InputError("%s: measurement %r has no numeric 'value'" % (where, feature))
        rejected = rec.get("rejected_features")
        samples.append(Sample(number, session_id, _need_int(rec, "seq", where), status,
                              _need_int(rec, "sent_at_ms", where), _need_int(rec, "received_at_ms", where),
                              measurements, len(rejected) if isinstance(rejected, list) else 0))
    return samples


def list_sessions(samples: Sequence[Sample]) -> List[SessionInfo]:
    """One row per session_id, in time order of the first received_at_ms (ties: first appearance in the file)."""
    order: Dict[str, List[int]] = {}
    for s in samples:
        if s.session_id not in order:
            order[s.session_id] = [s.received_at_ms, s.received_at_ms, 0]
        row = order[s.session_id]
        row[0], row[1], row[2] = min(row[0], s.received_at_ms), max(row[1], s.received_at_ms), row[2] + 1
    rows = [SessionInfo(sid, v[0], v[1], v[2]) for sid, v in order.items()]
    return sorted(rows, key=lambda r: r.first_ms)  # sorted() is stable


def iso_utc(ms: int) -> str:
    try:
        return datetime.datetime.fromtimestamp(ms / 1000.0, tz=datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    except (OverflowError, OSError, ValueError):
        return "?"


def choose_session(samples: Sequence[Sample], requested: Optional[str]) -> str:
    sessions = list_sessions(samples)
    if not sessions:
        raise SessionChoiceError("the receiver log holds no session")
    listing = "\n".join("  session %s  first %s (%d)  last %s (%d)  samples %d" % (
        r.session_id, iso_utc(r.first_ms), r.first_ms, iso_utc(r.last_ms), r.last_ms, r.count) for r in sessions)
    if requested is not None:
        if requested not in [r.session_id for r in sessions]:
            raise SessionChoiceError("--session %s is not in the receiver log. Sessions in it:\n%s" % (requested, listing))
        return requested
    if len(sessions) == 1:
        return sessions[0].session_id
    raise SessionChoiceError("the receiver log holds %d sessions and --session is missing; it is not guessed. "
                             "Sessions in it:\n%s" % (len(sessions), listing))


def session_messages(samples: Sequence[Sample], session_id: str) -> Tuple[List[Sample], int]:
    """The session's messages in sender order (by seq). A second record with a seq already seen is a duplicate: the
    first record in the file is kept, the rest are dropped and counted. Every status is kept (a stale message was sent)."""
    seen = set()
    kept: List[Sample] = []
    dropped = 0
    for s in samples:
        if s.session_id != session_id:
            continue
        if s.seq in seen:
            dropped += 1
            continue
        seen.add(s.seq)
        kept.append(s)
    kept.sort(key=lambda s: s.seq)
    return kept, dropped


# --------------------------------------------------------------------------
# A. age at send
# --------------------------------------------------------------------------
def message_ages(m: Sample) -> List[int]:
    """sent_at_ms - measured_at_ms for each measurement: the pooling of scripts/analyze_pi_run.py:164-167."""
    return [m.sent_at_ms - entry["measured_at_ms"] for entry in m.measurements.values()]


def score_a(msgs: Sequence[Sample]) -> Dict[str, Any]:
    rows = []  # (seq, largest age, smallest age) of every message that carries a measurement
    for m in msgs:
        ages = message_ages(m)
        if ages:
            rows.append((m.seq, max(ages), min(ages)))
    if not rows:
        return {"verdict": "NOT SCORED: no message of the session carries a measurement"}
    r1 = [r for r in rows if r[1] > AGE_LIMIT_MS]       # ANY measurement above
    r2 = [r for r in rows if r[2] > AGE_LIMIT_MS]       # ALL measurements above (empty messages never qualify)
    r1_other = [r[1] for r in rows if r[1] <= AGE_LIMIT_MS]
    r2_other = [r[2] for r in rows if r[2] <= AGE_LIMIT_MS]
    verdict1 = "PASS" if not r1 else "FAIL"
    verdict2 = "PASS" if not r2 else "FAIL"
    return {
        "verdict": verdict1,
        "messages": len(msgs),
        "messages_without_measurements": len(msgs) - len(rows),
        "reading1": {"verdict": verdict1, "above": len(r1), "seqs": [r[0] for r in r1],
                     "largest_age_min": min(r[1] for r in r1) if r1 else None,
                     "largest_age_max": max(r[1] for r in r1) if r1 else None,
                     "others_max_largest_age": max(r1_other) if r1_other else None},
        "reading2": {"verdict": verdict2, "above": len(r2), "seqs": [r[0] for r in r2],
                     "smallest_age_min": min(r[2] for r in r2) if r2 else None,
                     "smallest_age_max": max(r[2] for r in r2) if r2 else None,
                     "others_max_smallest_age": max(r2_other) if r2_other else None},
        "readings_disagree": verdict1 != verdict2,
    }


# --------------------------------------------------------------------------
# B. the two "ntp check" lines of the sender's stderr
# --------------------------------------------------------------------------
NTP_LINE = re.compile(
    r"ntp check \((start|end)\): (adjtimex rc=(-?\d+) status=0x([0-9a-fA-F]+) maxerror_us=(-?\d+) -> (True|False|None)"
    r"|adjtimex unavailable -> None); timedatectl -> (True|False|None)\s*$")
_TRISTATE = {"True": True, "False": False, "None": None}


def read_text_lines(path: Any, label: str) -> List[str]:
    name = Path(path).name
    try:
        data = Path(path).read_bytes()
    except OSError as exc:
        raise InputError("%s %s: cannot be read (%s)" % (label, name, type(exc).__name__))
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):  # a Windows PowerShell redirect writes UTF-16
        return data.decode("utf-16", errors="replace").splitlines()
    return data.decode("utf-8", errors="replace").splitlines()


def parse_ntp_lines(lines: Sequence[str], name: str) -> Dict[str, List[Dict[str, Any]]]:
    found: Dict[str, List[Dict[str, Any]]] = {"start": [], "end": []}
    for number, line in enumerate(lines, 1):
        if "ntp check (start)" not in line and "ntp check (end)" not in line:   # the sender only writes these two labels
            continue
        match = NTP_LINE.search(line)
        if match is None:
            raise InputError("sender log %s line %d: an 'ntp check' line that does not have the format written by "
                             "pi/pi_sender.py NtpCrossCheck.report" % (name, number))
        available = match.group(3) is not None
        found[match.group(1)].append({
            "line": number,
            "adjtimex": _TRISTATE[match.group(6)] if available else None,
            "adjtimex_available": available,
            "rc": int(match.group(3)) if available else None,
            "status": "0x" + match.group(4) if available else None,
            "maxerror_us": int(match.group(5)) if available else None,
            "timedatectl": _TRISTATE[match.group(7)],
        })
    return found


def _ntp_row_verdict(row: Dict[str, Any]) -> str:
    if row["adjtimex"] is None:
        return "FAIL"
    return "PASS" if row["adjtimex"] == row["timedatectl"] else "FAIL"


def score_b(found: Dict[str, List[Dict[str, Any]]]) -> Dict[str, Any]:
    starts, ends = found["start"], found["end"]
    result: Dict[str, Any] = {"start_lines": len(starts), "end_lines": len(ends)}
    if len(starts) != 1:
        result["verdict"] = "NOT SCORED (%s)" % ("no start line" if not starts else "%d start lines, one run expected" % len(starts))
    elif len(ends) != 1:
        result["verdict"] = "NOT SCORED (%s)" % ("no end line" if not ends else "%d end lines, one run expected" % len(ends))
    else:
        result["verdict"] = "PASS" if _ntp_row_verdict(starts[0]) == "PASS" and _ntp_row_verdict(ends[0]) == "PASS" else "FAIL"
    result["start"] = dict(starts[0], verdict=_ntp_row_verdict(starts[0])) if len(starts) == 1 else None
    result["end"] = dict(ends[0], verdict=_ntp_row_verdict(ends[0])) if len(ends) == 1 else None
    return result


# --------------------------------------------------------------------------
# Reference log (D) and stimulus log (E)
# --------------------------------------------------------------------------
class Reference(NamedTuple):
    start_ms: List[int]
    samples: List[Tuple[int, int, float]]   # (line, t_done_mono_ns, process_time_s)


def load_reference(path: Any) -> Reference:
    name = Path(path).name
    starts: List[int] = []
    samples: List[Tuple[int, int, float]] = []
    for number, rec in read_jsonl(path, "reference log"):
        where = "reference log %s line %d" % (name, number)
        kind = _record_type(rec, where)
        if kind == "start":
            starts.append(_need_int(rec, "t_epoch_ms", where))
        elif kind == "sample":
            process_time = rec.get("process_time_s")
            if not _is_num(process_time):
                raise InputError("%s: 'process_time_s' is missing or not a number" % where)
            samples.append((number, _need_int(rec, "t_done_mono_ns", where), float(process_time)))
    return Reference(starts, samples)


class StimulusInfo(NamedTuple):
    starts: List[Dict[str, Any]]
    ends: List[Dict[str, Any]]


def load_stimulus(path: Any) -> StimulusInfo:
    name = Path(path).name
    starts: List[Dict[str, Any]] = []
    ends: List[Dict[str, Any]] = []
    for number, rec in read_jsonl(path, "stimulus log"):
        where = "stimulus log %s line %d" % (name, number)
        kind = _record_type(rec, where)
        if kind in ("start", "end"):
            _need_int(rec, "t_epoch_ms", where)
        if kind == "start":
            pinned = rec.get("pinned_cpus")
            if pinned is not None and not (isinstance(pinned, list) and all(_is_int(p) for p in pinned)):
                raise InputError("%s: 'pinned_cpus' is neither null nor a list of integers" % where)
            for key in ("n_workers", "n_cpus"):
                if rec.get(key) is not None and not _is_int(rec[key]):
                    raise InputError("%s: %r is neither null nor an integer" % (where, key))
            starts.append(rec)
        elif kind == "end":
            ends.append(rec)
    return StimulusInfo(starts, ends)


# --------------------------------------------------------------------------
# C. sender alone, first ten minutes
# --------------------------------------------------------------------------
def _count_spaced(times: Sequence[int], inclusive: bool) -> int:
    ordered = sorted(times)
    total = 0
    for t in ordered:
        if inclusive:
            left, right = bisect.bisect_left(ordered, t + PAIR_MIN_MS), bisect.bisect_right(ordered, t + PAIR_MAX_MS)
        else:
            left, right = bisect.bisect_right(ordered, t + PAIR_MIN_MS), bisect.bisect_left(ordered, t + PAIR_MAX_MS)
        total += max(0, right - left)
    return total


def _example_pairs(points: Sequence[Tuple[int, int]], limit: int = 5) -> List[Tuple[int, int, int]]:
    """(seq a, seq b, spacing ms) for the first few pairs spaced PAIR_MIN_MS to PAIR_MAX_MS inclusive,
    points = [(time, seq)]."""
    ordered = sorted(points)
    out: List[Tuple[int, int, int]] = []
    for i, (t, seq) in enumerate(ordered):
        for t2, seq2 in ordered[i + 1:]:
            gap = t2 - t
            if gap > PAIR_MAX_MS:
                break
            if PAIR_MIN_MS <= gap <= PAIR_MAX_MS:
                out.append((seq, seq2, gap))
                if len(out) >= limit:
                    return out
    return out


def _c_verdict(cpu_n: int, pairs: int, freq_n: int) -> str:
    return "PASS" if cpu_n <= CPU_HIGH_MAX and pairs == 0 and freq_n <= FREQ_FLAG_MAX else "FAIL"


def score_c(msgs: Sequence[Sample], logger_start_ms: Optional[int], window_ms: Optional[int] = WINDOW_MS,
            interval_s: float = DEFAULT_SENDER_INTERVAL_S) -> Dict[str, Any]:
    """window_ms=None is the whole run (for the regression test only; main always passes WINDOW_MS)."""
    if not msgs:
        return {"verdict": "NOT SCORED: the session has no message"}
    first, rest = msgs[0], list(msgs[1:])
    window = [m for m in rest if window_ms is None or m.sent_at_ms - first.sent_at_ms < window_ms]
    truncated, dropped = False, 0
    if logger_start_ms is not None:
        if logger_start_ms <= first.sent_at_ms:
            # The plan only says what to do when the logger starts INSIDE the window. Started earlier, the window is not
            # sender-only: no verdict, but the counts over the whole window are shown, labelled as not a verdict.
            out: Dict[str, Any] = {"verdict": "NOT SCORED: the logger was already running when the sender's first message "
                                              "was sent, so there is no sender-only window"}
            whole = score_c(msgs, None, window_ms, interval_s)
            if "cpu" in whole:
                out["informational_full_window"] = {
                    "cpu_above": whole["cpu"]["above_count"], "pairs_sent_inclusive": whole["pairs"]["sent_inclusive"],
                    "freq_reading1": whole["freq"]["reading1_first_excluded"]["count"],
                    "freq_reading2": whole["freq"]["reading2_first_included"]["count"], "would_be": whole["verdict"]}
            return out
        if window_ms is None or logger_start_ms < first.sent_at_ms + window_ms:
            kept = [m for m in window if m.sent_at_ms < logger_start_ms]
            truncated, dropped, window = True, len(window) - len(kept), kept
    if not window:
        return {"verdict": "NOT SCORED: the window holds no message after the first"}
    limit_ms = GAP_FACTOR * interval_s * 1000.0
    if truncated:
        window_end: Optional[int] = logger_start_ms
    else:
        window_end = None if window_ms is None else first.sent_at_ms + window_ms
    head_ms = min(m.sent_at_ms for m in window) - first.sent_at_ms
    tail_ms = None if window_end is None else window_end - max(m.sent_at_ms for m in window)
    covered = head_ms <= limit_ms and (tail_ms is None or tail_ms <= limit_ms)

    cpu_rows = [(m, m.measurements["cpu_utilization"]) for m in window if "cpu_utilization" in m.measurements]
    high = [(m, e) for m, e in cpu_rows if e["value"] > CPU_LIMIT_PERCENT]
    freq_rows = [m for m in window if "cpu_frequency_khz" in m.measurements]
    freq_hit = [m for m in freq_rows if m.measurements["cpu_frequency_khz"]["value"] == FREQ_FLAG_KHZ]
    first_freq = first.measurements.get("cpu_frequency_khz")
    first_hit = first_freq is not None and first_freq["value"] == FREQ_FLAG_KHZ
    # A count of 0 out of 0 is inside every limit but is no evidence: say so instead of passing.
    if not cpu_rows:
        return {"verdict": "NOT SCORED: no message in the window carries cpu_utilization"}
    if not freq_rows:
        return {"verdict": "NOT SCORED: no message in the window carries cpu_frequency_khz"}

    sent_pts = [(m.sent_at_ms, m.seq) for m, _ in high]
    meas_pts = [(e["measured_at_ms"], m.seq) for m, e in high]
    pairs = {
        "sent_inclusive": _count_spaced([t for t, _ in sent_pts], True),
        "sent_exclusive": _count_spaced([t for t, _ in sent_pts], False),
        "measured_inclusive": _count_spaced([t for t, _ in meas_pts], True),
        "measured_exclusive": _count_spaced([t for t, _ in meas_pts], False),
        "examples_sent_inclusive": _example_pairs(sent_pts),
    }
    freq1_n, freq2_n = len(freq_hit), len(freq_hit) + (1 if first_hit else 0)
    primary = _c_verdict(len(high), pairs["sent_inclusive"], freq1_n)
    readings = {
        "pairs_sent_exclusive": _c_verdict(len(high), pairs["sent_exclusive"], freq1_n),
        "pairs_measured_inclusive": _c_verdict(len(high), pairs["measured_inclusive"], freq1_n),
        "pairs_measured_exclusive": _c_verdict(len(high), pairs["measured_exclusive"], freq1_n),
        "freq_first_message_included": _c_verdict(len(high), pairs["sent_inclusive"], freq2_n),
    }
    return {
        "verdict": primary,
        "window": {"messages": len(window), "first_seq": first.seq, "window_ms": window_ms,
                   "span_ms": window[-1].sent_at_ms - first.sent_at_ms,
                   "logger_start_ms": logger_start_ms, "truncated_at_logger_start": truncated,
                   "dropped_by_truncation": dropped, "head_silence_ms": head_ms, "tail_silence_ms": tail_ms,
                   "covered": covered, "silence_limit_ms": limit_ms},
        "cpu": {"with_value": len(cpu_rows), "missing": len(window) - len(cpu_rows), "above_count": len(high),
                "above_seqs": [m.seq for m, _ in high], "verdict": "PASS" if len(high) <= CPU_HIGH_MAX else "FAIL"},
        "pairs": dict(pairs, verdict="PASS" if pairs["sent_inclusive"] == 0 else "FAIL"),
        "freq": {"reading1_first_excluded": {"count": freq1_n, "of": len(freq_rows), "seqs": [m.seq for m in freq_hit],
                                             "verdict": "PASS" if freq1_n <= FREQ_FLAG_MAX else "FAIL"},
                 "reading2_first_included": {"count": freq2_n, "of": len(freq_rows) + (1 if first_freq is not None else 0),
                                             "first_message_is_1400000": first_hit,
                                             "verdict": "PASS" if freq2_n <= FREQ_FLAG_MAX else "FAIL"}},
        "readings": readings,
        "readings_disagree": sorted(k for k, v in readings.items() if v != primary),
    }


# --------------------------------------------------------------------------
# D. report only
# --------------------------------------------------------------------------
def _logger_cost(ref: Reference) -> Dict[str, Any]:
    if len(ref.samples) < 2:
        return {"status": "NOT SCORED: the reference log holds fewer than two sample records"}
    rates: List[float] = []
    for (_, wall0, cpu0), (line, wall1, cpu1) in zip(ref.samples, ref.samples[1:]):
        if wall1 <= wall0 or cpu1 < cpu0:   # D is report only: inconsistent logger data must not hide A, B, C and E
            return {"status": "NOT SCORED: reference log line %d: t_done_mono_ns or process_time_s does not increase" % line}
        rates.append((cpu1 - cpu0) / ((wall1 - wall0) / 1e9))
    span_s = (ref.samples[-1][1] - ref.samples[0][1]) / 1e9
    return {"status": "REPORTED", "intervals": len(rates), "median": statistics.median(rates), "max": max(rates),
            "run_mean": (ref.samples[-1][2] - ref.samples[0][2]) / span_s, "span_s": span_s}


def _window_median(msgs: Sequence[Sample], lo_ms: int, hi_ms: int) -> Dict[str, Any]:
    values = [m.measurements["cpu_utilization"]["value"] for m in msgs
              if lo_ms <= m.sent_at_ms < hi_ms and "cpu_utilization" in m.measurements]
    if len(values) < D_MIN_N:
        return {"status": "NOT SCORED: %d messages with cpu_utilization in the window, fewer than %d" % (len(values), D_MIN_N),
                "n": len(values)}
    return {"status": "REPORTED", "n": len(values), "median": statistics.median(values)}


def _sender_idle(msgs: Sequence[Sample], start_ms: int) -> Dict[str, Any]:
    before = _window_median(msgs, start_ms - D_WINDOW_MS, start_ms)
    after1 = _window_median(msgs, start_ms + D_EXCLUDE_AFTER_MS, start_ms + D_WINDOW_MS)
    after2 = _window_median(msgs, start_ms + D_EXCLUDE_AFTER_MS, start_ms + D_EXCLUDE_AFTER_MS + D_WINDOW_MS)
    out: Dict[str, Any] = {"before": before, "after_reading1": after1, "after_reading2": after2}
    for key, after in (("delta_reading1", after1), ("delta_reading2", after2)):
        if before["status"] == "REPORTED" and after["status"] == "REPORTED":
            out[key] = {"status": "REPORTED", "value": after["median"] - before["median"]}
        else:
            out[key] = {"status": "NOT SCORED: a window has fewer than %d messages" % D_MIN_N}
    return out


def score_d(msgs: Optional[Sequence[Sample]], ref: Optional[Reference]) -> Dict[str, Any]:
    out: Dict[str, Any] = {"verdict": "REPORT ONLY"}
    if ref is None:
        out["logger_cost"] = {"status": "NOT SCORED: --reference not given"}
        out["sender_idle"] = {"status": "NOT SCORED: --reference not given"}
        return out
    out["logger_cost"] = _logger_cost(ref)
    if len(ref.start_ms) != 1:
        out["sender_idle"] = {"status": "NOT SCORED: the reference log holds %d start records, one expected" % len(ref.start_ms)}
    elif msgs is None:
        out["sender_idle"] = {"status": "NOT SCORED: --receiver not given or empty"}
    else:
        out["sender_idle"] = dict(_sender_idle(msgs, ref.start_ms[0]), status="REPORTED", logger_start_ms=ref.start_ms[0])
    return out


# --------------------------------------------------------------------------
# E. shakedown
# --------------------------------------------------------------------------
THROTTLED_RE = re.compile(r"^(?:throttled=)?0[xX]([0-9a-fA-F]{1,8})$")
NICE_NOT_SCORABLE = ("NOT SCORABLE FROM LOG: student must check during the run with ps -o pid,ni,psr "
                     "(pi/stimulus.py logs no nice value; a failed os.nice is ignored) [pi/stimulus.py:291-294]")


def parse_throttled(text: str) -> int:
    match = THROTTLED_RE.match(text.strip())
    if match is None:
        raise argparse.ArgumentTypeError("not a vcgencmd get_throttled value such as 0x0 or 0x50005: %r" % text)
    return int(match.group(1), 16)


def _bit(value: int, bit: int) -> bool:
    return bool((value >> bit) & 1)


def _e_workers(stim: Optional[StimulusInfo]) -> Dict[str, Any]:
    out: Dict[str, Any] = {"nice": NICE_NOT_SCORABLE}
    if stim is None:
        out["cores"] = "NOT SCORED: --stimulus not given"
    elif len(stim.starts) != 1:
        out["cores"] = "NOT SCORED: the stimulus log holds %d start events, one expected" % len(stim.starts)
    else:
        pinned = stim.starts[0].get("pinned_cpus")
        if pinned is None:
            out["cores"] = "NOT SCORABLE FROM LOG: student must check during the run with ps -o pid,ni,psr (the start event records no pinned_cpus)"
        else:
            n_workers, n_cpus = stim.starts[0].get("n_workers"), stim.starts[0].get("n_cpus")
            ok = bool(pinned) and all(p >= 0 for p in pinned) and len(set(pinned)) == len(pinned)
            ok = ok and (n_workers is None or len(pinned) == n_workers)    # one pinned core per worker
            ok = ok and (n_cpus is None or all(p < n_cpus for p in pinned))   # and every core exists
            out["cores"] = "PASS" if ok else "FAIL"
            out["pinned_cpus"], out["n_workers"], out["n_cpus"] = pinned, n_workers, n_cpus
    out["verdict"] = out["cores"] if out["cores"] in ("PASS", "FAIL") else "NOT SCORED"
    return out


def _gaps(values: Sequence[int]) -> Optional[int]:
    ordered = sorted(values)
    return max((b - a for a, b in zip(ordered, ordered[1:])), default=None)


def _e_delivery(stim: Optional[StimulusInfo], msgs: Optional[Sequence[Sample]], interval_s: float) -> Dict[str, Any]:
    if stim is None:
        return {"verdict": "NOT SCORED: --stimulus not given"}
    if msgs is None:
        return {"verdict": "NOT SCORED: --receiver not given or empty"}
    if len(stim.starts) != 1 or len(stim.ends) != 1:
        return {"verdict": "NOT SCORED: the stimulus log holds %d start and %d end events, one of each expected"
                           % (len(stim.starts), len(stim.ends))}
    t0, t1 = stim.starts[0]["t_epoch_ms"], stim.ends[0]["t_epoch_ms"]
    if t1 < t0:
        return {"verdict": "NOT SCORED: the stimulus end event is earlier than its start event"}
    window = [m for m in msgs if t0 <= m.sent_at_ms <= t1]
    limit_ms = GAP_FACTOR * interval_s * 1000.0
    out: Dict[str, Any] = {"stimulus_start_ms": t0, "stimulus_end_ms": t1, "messages": len(window),
                           "limit_ms": limit_ms, "sender_interval_s": interval_s}
    if not window:
        out.update(verdict="FAIL", reason="no message was sent during the stimulus", missing_seqs=None)
        return out
    seqs = {m.seq for m in window}
    missing_count, missing = _missing_seqs(seqs, min(seqs), max(seqs))
    sent_gap, recv_gap = _gaps([m.sent_at_ms for m in window]), _gaps([m.received_at_ms for m in window])
    ok_sent = missing_count == 0 and sent_gap is not None and sent_gap <= limit_ms
    ok_recv = missing_count == 0 and recv_gap is not None and recv_gap <= limit_ms
    # Reading 3 (coverage): the stretches of the stimulus before the first and after the last message are silence too.
    head_ms = min(m.sent_at_ms for m in window) - t0
    tail_ms = t1 - max(m.sent_at_ms for m in window)
    ok_cover = ok_sent and head_ms <= limit_ms and tail_ms <= limit_ms
    # Edge check: a stall that begins inside the window and ends after it is invisible to the gaps above.
    all_seqs = {m.seq for m in msgs}
    before = [m for m in msgs if m.sent_at_ms < t0]
    after = [m for m in msgs if m.sent_at_ms > t1]
    edge: Dict[str, Any] = {}
    if before:
        prev = max(before, key=lambda m: m.sent_at_ms)
        edge["gap_before_ms"] = min(m.sent_at_ms for m in window) - prev.sent_at_ms
        edge["missing_before_count"], edge["missing_before"] = _missing_seqs(all_seqs, prev.seq, min(seqs) - 1)
    if after:
        nxt = min(after, key=lambda m: m.sent_at_ms)
        edge["gap_after_ms"] = nxt.sent_at_ms - max(m.sent_at_ms for m in window)
        edge["missing_after_count"], edge["missing_after"] = _missing_seqs(all_seqs, max(seqs) + 1, nxt.seq - 1)
    edge["flag"] = (edge.get("gap_before_ms", 0) > limit_ms or edge.get("gap_after_ms", 0) > limit_ms
                    or edge.get("missing_before_count", 0) > 0 or edge.get("missing_after_count", 0) > 0)
    if sent_gap is None:
        out["reason"] = "only one message in the window, so no gap can be measured and delivery cannot be shown uninterrupted"
    out.update(verdict="PASS" if ok_sent else "FAIL", missing_seqs=missing, missing_count=missing_count,
               longest_sent_gap_ms=sent_gap, longest_received_gap_ms=recv_gap,
               head_silence_ms=head_ms, tail_silence_ms=tail_ms,
               reading1_sent_gap={"verdict": "PASS" if ok_sent else "FAIL"},
               reading2_received_gap={"verdict": "PASS" if ok_recv else "FAIL"},
               reading3_coverage={"verdict": "PASS" if ok_cover else "FAIL"},
               readings_disagree=len({ok_sent, ok_recv, ok_cover}) > 1, edge=edge)
    return out


def _e_throttled(after: Optional[int], before: Optional[int]) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    if before is not None:   # reported even when the value after the run is missing
        out.update(before=before, before_bit0=_bit(before, THROTTLED_UNDERVOLT_NOW),
                   before_bit16=_bit(before, THROTTLED_UNDERVOLT_EVER))
    if after is None:
        return dict(out, verdict="NOT SCORED: --throttled-after not given")
    bit0, bit16 = _bit(after, THROTTLED_UNDERVOLT_NOW), _bit(after, THROTTLED_UNDERVOLT_EVER)
    reading1 = "FAIL" if bit0 or bit16 else "PASS"
    reading2 = "FAIL" if bit0 else "PASS"
    out.update(verdict=reading1, after=after, after_bit0=bit0, after_bit16=bit16,
               reading1_neither_bit=reading1, reading2_bit0_only=reading2, readings_disagree=reading1 != reading2)
    if before is not None:
        out["bit16_already_set_before"] = out["before_bit16"] and bit16
    return out


def score_e(stim: Optional[StimulusInfo], msgs: Optional[Sequence[Sample]], interval_s: float,
            throttled_after: Optional[int], throttled_before: Optional[int], cpuinfo: Optional[str]) -> Dict[str, Any]:
    parts = {"workers": _e_workers(stim), "delivery": _e_delivery(stim, msgs, interval_s),
             "throttled": _e_throttled(throttled_after, throttled_before),
             "cpuinfo": ({"status": "REPORTED", "readable": cpuinfo == "yes"} if cpuinfo is not None
                         else {"status": "NOT SCORED: --cpuinfo-readable not given"})}
    verdicts = [parts["workers"]["verdict"], parts["delivery"]["verdict"], parts["throttled"]["verdict"]]
    if "FAIL" in verdicts:
        overall = "FAIL"
    else:  # the nice values are never in the log, so E is never complete here and never PASS
        open_parts = ["workers niced +10 (needs the student's ps check)"]
        open_parts += [name for name, v in (("workers on different cores", parts["workers"]["verdict"]),
                                           ("delivery", parts["delivery"]["verdict"]),
                                           ("throttled", parts["throttled"]["verdict"])) if v != "PASS"]
        if parts["delivery"].get("readings_disagree"):
            open_parts.append("delivery readings disagree (sent gap, received gap, coverage: see delivery)")
        overall = "NOT SCORED (incomplete, no part failed; open: %s)" % "; ".join(open_parts)
    return dict(parts, verdict=overall)


# --------------------------------------------------------------------------
# Monitor trials M1 to M3
# --------------------------------------------------------------------------
def load_transitions(path: Any, state_field: Optional[str]) -> Tuple[List[Tuple[int, str]], int]:
    """([(at_ms, STATE)] sorted by time, number of records of any other event that were ignored)."""
    name = Path(path).name
    out: List[Tuple[int, str]] = []
    ignored = 0
    for number, rec in read_jsonl(path, "transitions file"):
        if rec.get("event") != "transition":
            ignored += 1
            continue
        where = "transitions file %s line %d" % (name, number)
        at_ms = _need_int(rec, "at_ms", where)
        keys = (state_field,) if state_field else TRANSITION_STATE_KEYS
        found = [rec[k].strip().upper() for k in keys if isinstance(rec.get(k), str)]
        if not found:
            raise InputError("%s: the transition record has no string state under %s; pass --transition-state-field"
                             % (where, "/".join(keys)))
        if len(set(found)) > 1:   # several candidate fields that disagree: not guessed
            raise InputError("%s: the transition record has several state fields that disagree (%s); pass "
                             "--transition-state-field" % (where, "/".join(k for k in keys if isinstance(rec.get(k), str))))
        out.append((at_ms, found[0]))
    out.sort(key=lambda t: t[0])
    return out, ignored


def score_monitor(samples: Sequence[Sample], session1_id: str, transitions: List[Tuple[int, str]]) -> Dict[str, Any]:
    sessions = list_sessions(samples)
    ids = [s.session_id for s in sessions]
    trials = sessions[ids.index(session1_id) + 1:]
    if not transitions:   # silence in the file is not the same as "no bad transition": do not let M2 pass on nothing
        reason = ("NOT SCORED: the transitions file holds no record with event 'transition' (wrong file, or another "
                  "event name?)")
        return {"trials": [], "n_trials": len(trials), "M1": {"verdict": reason}, "M2": {"verdict": reason}, "M3": {"verdict": reason}}
    if not trials:
        reason = "NOT SCORED: the receiver log holds no session after the session 1 session (0 trials)"
        return {"trials": [], "n_trials": 0, "M1": {"verdict": reason}, "M2": {"verdict": reason}, "M3": {"verdict": reason}}
    rows = []
    for t in trials:
        stale = [at for at, st in transitions if st == "STALE" and at > t.last_ms]
        sync = [at for at, st in transitions if st == "SYNCHRONIZED" and at > t.first_ms]
        bad = [(at, st) for at, st in transitions if st in BAD_STATES and t.first_ms + M2_IGNORE_MS <= at <= t.last_ms]
        rows.append({"session_id": t.session_id, "first_received_ms": t.first_ms, "last_received_ms": t.last_ms,
                     "samples": t.count,
                     "m1_detection_ms": (min(stale) - t.last_ms) if stale else None,
                     "m3_recovery_ms": (min(sync) - t.first_ms) if sync else None,
                     "m2_bad_transitions": len(bad), "m2_states": [st for _, st in bad]})

    def verdict(values: List[Optional[int]], limit: int) -> str:
        return "PASS" if all(v is not None and v <= limit for v in values) else "FAIL"

    return {
        "trials": rows, "n_trials": len(rows),
        "M1": {"verdict": verdict([r["m1_detection_ms"] for r in rows], M1_LIMIT_MS)},
        "M2": {"verdict": "PASS" if all(r["m2_bad_transitions"] == 0 for r in rows) else "FAIL"},
        "M3": {"verdict": verdict([r["m3_recovery_ms"] for r in rows], M3_LIMIT_MS)},
    }


# --------------------------------------------------------------------------
# Report
# --------------------------------------------------------------------------
LOG = "[log, recomputed]"
PLAN_A, PLAN_B, PLAN_C, PLAN_D, PLAN_E = (PLAN_TAG % (PLAN_FILE, PLAN_FIRST_LINE + 2 * i) for i in range(5))

READING_NOTES = {
    "A": "Readings: 1 = a message is above if ANY measurement is; 2 = only if ALL are. The plan's own range for the "
         "live run (258-349 ms) is the range of the largest age per message, so reading 1 is the more likely meaning; "
         "the verdict follows reading 1. Reading 2's range is of the smallest age per message. "
         "[notes/PI_SESSION1_PLAN_2026-10-13.md:26]",
    "C": "Readings: (ii) spacing 60-63 s inclusive or exclusive, by sent_at_ms or by cpu measured_at_ms; the plan says "
         "'60-63 s' without a clock, so the verdict follows sent_at_ms, inclusive. (iii) reading 1 leaves the first "
         "message out (the window rule); reading 2 counts it. The plan's window text says 'first message excluded', "
         "but its own 'before the fix' figure (47 of 854) includes the first message, so the plan is not "
         "consistent with itself; the verdict follows reading 1. [notes/PI_SESSION1_PLAN_2026-10-13.md:30]",
    "D": "Readings of the 'after' window: 1 = from 30 s to 5 min after the logger start (the 5 minutes, less the first "
         "30 s); 2 = 5 full minutes starting 30 s after the start. The wording 'the 5 minutes after, excluding the first "
         "30 s' more likely means reading 1 (the 30 s come out of the 5 minutes), but it can be read as reading 2; both "
         "are shown and there is no verdict [notes/PI_SESSION1_PLAN_2026-10-13.md:32]. 'Logger CPU cost' counts the "
         "logger process only: the vcgencmd child processes are not in process_time_s [pi/reference_logger.py:43-45].",
    "E": "Readings: delivery 1 = longest gap in sent_at_ms (Pi clock, the verdict), 2 = longest gap in received_at_ms, "
         "3 = coverage: reading 1 plus the silence before the first and after the last message inside the stimulus. "
         "'Uninterrupted during the stimulus' arguably means reading 3, but the stated definition is reading 1, which "
         "cannot see a sender that goes quiet part-way through; when the readings differ, E is not complete. "
         "Throttled 1 = neither bit 0 nor bit 16 set after the run (the plan says 'no under-voltage bit', so this is the "
         "more likely meaning; the verdict follows it), 2 = bit 0 only. [notes/PI_SESSION1_PLAN_2026-10-13.md:34]",
}


def _n(x: Any) -> str:
    if x is None:
        return "none"
    if isinstance(x, float):
        return ("%.3f" % x).rstrip("0").rstrip(".")
    return str(x)


def _seqs(seqs: Sequence[int], total: Optional[int] = None, limit: int = 12) -> str:
    """The first `limit` numbers and, when there are more, how many there are in all."""
    total = len(seqs) if total is None else total
    return ",".join(str(s) for s in seqs[:limit]) + (" ... (%d in all)" % total if total > limit else "")


def render_text(rep: Dict[str, Any]) -> str:
    out: List[str] = []
    add = out.append
    add("== Pi session 1 scorer (read-only; written before session 1 had run) ==")
    add("Criteria, verbatim from %s lines %d-%d:" % (PLAN_FILE, PLAN_FIRST_LINE, PLAN_FIRST_LINE + 8))
    for text in PLAN_CRITERIA:
        add("  " + text)
    add("Monitor criteria (not part of the plan):")
    for text in MONITOR_CRITERIA:
        add("  " + text)
    add("Tags: [log, recomputed] = computed here from the input files; [path:line] = taken from that file and line.")
    add("Inputs: " + ", ".join("%s=%s" % (k, v) for k, v in rep["inputs"].items()))
    ses = rep["session"]
    if ses is None:
        add("Session: none (%s)" % rep["session_note"])
    else:
        add("Session %s: %s messages kept, %s duplicate-seq records dropped, statuses %s, first seq %s, "
            "%s messages with rejected features %s" % (ses["id"], ses["messages"], ses["duplicates_dropped"],
                                                      ses["status_counts"], ses["first_seq"], ses["with_rejected"], LOG))

    a = rep["A"]
    add("")
    add("== A. age at send, limit %s ms, strictly above counts %s ==" % (AGE_LIMIT_MS, PLAN_A))
    if "reading1" not in a:
        add("A: " + a["verdict"])
    else:
        r1, r2 = a["reading1"], a["reading2"]
        add("reading 1 (any measurement above): %s messages above%s; all other messages at most %s ms %s" % (
            r1["above"], "; largest age per message %s-%s ms" % (r1["largest_age_min"], r1["largest_age_max"]) if r1["above"] else "",
            _n(r1["others_max_largest_age"]), LOG))
        add("reading 2 (all measurements above): %s messages above%s; all other messages at most %s ms %s" % (
            r2["above"], "; smallest age per message %s-%s ms" % (r2["smallest_age_min"], r2["smallest_age_max"]) if r2["above"] else "",
            _n(r2["others_max_smallest_age"]), LOG))
        add("messages without any measurement (counted in neither): %s %s" % (a["messages_without_measurements"], LOG))
        if r1["above"]:
            add("flagged seq (reading 1): %s %s" % (_seqs(r1["seqs"]), LOG))
        add("A (reading 1): %s" % a["verdict"] + ("   [reading 2 gives %s]" % r2["verdict"] if a["readings_disagree"] else ""))
        add(READING_NOTES["A"])

    b = rep["B"]
    add("")
    add("== B. ntp check lines %s ==" % PLAN_B)
    if "start_lines" not in b:
        add("B: " + b["verdict"])
    else:
        for when in ("start", "end"):
            row = b[when]
            if row is None:
                add("%s line: %s present %s" % (when, b[when + "_lines"], LOG))
            else:
                add("%s line %s: adjtimex -> %s, timedatectl -> %s => %s %s" % (
                    when, row["line"], row["adjtimex"], row["timedatectl"], row["verdict"], LOG))
        add("B: " + b["verdict"])
        if b["verdict"].startswith("NOT SCORED") and b["start"] is not None and b["start"]["verdict"] == "FAIL":
            add("note: the start line alone already shows a FAIL; the missing end line does not change that.")

    c = rep["C"]
    add("")
    add("== C. sender alone, first 10 minutes %s ==" % PLAN_C)
    if "window" not in c:
        add("C: " + c["verdict"])
        if "informational_full_window" in c:
            i = c["informational_full_window"]
            add("for information only, NOT a verdict (the window is not sender-only): over the whole window cpu_utilization above "
                "%s %%: %s; pairs spaced 60-63 s (sent_at_ms, inclusive): %s; %s readings: %s (first message excluded), %s "
                "(included); the verdict would have been %s %s" % (CPU_LIMIT_PERCENT, i["cpu_above"], i["pairs_sent_inclusive"],
                                                                  FREQ_FLAG_KHZ, i["freq_reading1"], i["freq_reading2"], i["would_be"], LOG))
    else:
        w = c["window"]
        add("window: %s messages after the first, span %s ms of %s ms; logger start inside the window: %s (dropped %s) %s" % (
            w["messages"], w["span_ms"], _n(w["window_ms"]), "YES, window truncated at the logger start" if w["truncated_at_logger_start"] else "no",
            w["dropped_by_truncation"], LOG))
        if w["first_seq"] != 0:
            add("NOTE: the session's first logged seq is %s, not 0, so the receiver log may have started mid-run; 'first message' "
                "means the first one logged, and that one is left out of the counts %s" % (w["first_seq"], LOG))
        if not w["covered"]:
            add("WINDOW NOT FULLY COVERED by messages: %s ms of silence at the start and %s ms at the end of the window "
                "(limit %s ms = %s x the sender interval): the counts below rest on fewer messages than the plan's 'about 200' %s" % (
                    w["head_silence_ms"], _n(w["tail_silence_ms"]), _n(w["silence_limit_ms"]), GAP_FACTOR, LOG))
        cpu, pr, fq = c["cpu"], c["pairs"], c["freq"]
        add("(i) cpu_utilization above %s %%: %s of %s (limit %s) => %s; %s window messages have no cpu_utilization %s" % (
            CPU_LIMIT_PERCENT, cpu["above_count"], cpu["with_value"], CPU_HIGH_MAX, cpu["verdict"], cpu["missing"], LOG))
        add("(ii) pairs of those spaced 60-63 s: by sent_at_ms inclusive %s, exclusive %s; by cpu measured_at_ms "
            "inclusive %s, exclusive %s (limit none) => %s (sent_at_ms, inclusive) %s" % (
                pr["sent_inclusive"], pr["sent_exclusive"], pr["measured_inclusive"], pr["measured_exclusive"], pr["verdict"], LOG))
        if pr["examples_sent_inclusive"]:
            add("    first pairs (seq, seq, ms): %s %s" % (pr["examples_sent_inclusive"], LOG))
        f1, f2 = fq["reading1_first_excluded"], fq["reading2_first_included"]
        add("(iii) cpu_frequency_khz == %s: reading 1 (first message excluded) %s of %s => %s; reading 2 (first message "
            "included) %s of %s => %s; first message is %s: %s %s" % (
                FREQ_FLAG_KHZ, f1["count"], f1["of"], f1["verdict"], f2["count"], f2["of"], f2["verdict"], FREQ_FLAG_KHZ,
                f2["first_message_is_1400000"], LOG))
        add("C: %s" % c["verdict"] + ("   [would differ under: %s]" % ", ".join(c["readings_disagree"]) if c["readings_disagree"] else ""))
        add(READING_NOTES["C"])

    d = rep["D"]
    add("")
    add("== D. report only, no verdict %s ==" % PLAN_D)
    lc, si = d["logger_cost"], d["sender_idle"]
    if lc["status"] != "REPORTED":
        add("(i) logger CPU cost: " + lc["status"])
    else:
        add("(i) logger CPU cost, process_time_s per second of wall time: median %s, max %s over %s intervals; whole-run "
            "mean %s over %s s %s" % (_n(lc["median"]), _n(lc["max"]), lc["intervals"], _n(lc["run_mean"]), _n(lc["span_s"]), LOG))
    if "before" not in si:
        add("(ii) sender idle CPU: " + si["status"])
    else:
        for key, label in (("before", "5 min before the logger start"), ("after_reading1", "after, reading 1"),
                           ("after_reading2", "after, reading 2")):
            w = si[key]
            add("(ii) median cpu_utilization %s: %s (n=%s) %s" % (
                label, _n(w["median"]) if w["status"] == "REPORTED" else w["status"], w["n"], LOG))
        for key, label in (("delta_reading1", "after reading 1 minus before"), ("delta_reading2", "after reading 2 minus before")):
            add("(ii) change in median cpu_utilization, %s: %s %s" % (
                label, _n(si[key]["value"]) if si[key]["status"] == "REPORTED" else si[key]["status"], LOG))
    add(READING_NOTES["D"])

    e = rep["E"]
    add("")
    add("== E. shakedown %s ==" % PLAN_E)
    wk, dl, th, ci = e["workers"], e["delivery"], e["throttled"], e["cpuinfo"]
    add("workers niced +10: " + wk["nice"])
    add("workers on different cores: %s%s" % (wk["cores"], (" (pinned_cpus %s for %s workers on %s cpus) %s" % (
        wk["pinned_cpus"], _n(wk["n_workers"]), _n(wk["n_cpus"]), LOG)) if "pinned_cpus" in wk else ""))
    if "messages" not in dl:
        add("delivery: " + dl["verdict"])
    else:
        add("delivery: %s messages sent between the stimulus start and end events; missing seq %s; longest gap in sent_at_ms "
            "%s ms, in received_at_ms %s ms; limit %s x %s s = %s ms %s" % (
                dl["messages"], _seqs(dl["missing_seqs"], dl["missing_count"]) if dl["missing_seqs"] else "none",
                _n(dl.get("longest_sent_gap_ms")), _n(dl.get("longest_received_gap_ms")), GAP_FACTOR, _n(dl["sender_interval_s"]),
                _n(dl["limit_ms"]), LOG))
        if "reading1_sent_gap" in dl:
            add("delivery reading 1 (sent gap, the verdict): %s; reading 2 (received gap): %s; reading 3 (coverage, silence of "
                "%s ms before the first and %s ms after the last message): %s %s" % (
                    dl["reading1_sent_gap"]["verdict"], dl["reading2_received_gap"]["verdict"], dl["head_silence_ms"],
                    dl["tail_silence_ms"], dl["reading3_coverage"]["verdict"], LOG))
            if dl["edge"]["flag"]:
                add("EDGE WARNING: the messages just outside the window show a gap or missing seq next to it: %s %s" % (dl["edge"], LOG))
        else:
            add("delivery: %s" % dl.get("reason", ""))
        if dl.get("reason") and "reading1_sent_gap" in dl:
            add("delivery: " + dl["reason"])
        add("delivery verdict: %s" % dl["verdict"])
    if "after" not in th:
        add("throttled: " + th["verdict"])
        if "before" in th:
            add("throttled before the run: 0x%x: bit 0 %s, bit 16 %s %s" % (th["before"], th["before_bit0"], th["before_bit16"], LOG))
    else:
        add("throttled after the run: 0x%x: bit 0 %s, bit 16 %s => reading 1 (neither) %s, reading 2 (bit 0 only) %s %s" % (
            th["after"], th["after_bit0"], th["after_bit16"], th["reading1_neither_bit"], th["reading2_bit0_only"], LOG))
        if "before" in th:
            add("throttled before the run: 0x%x: bit 0 %s, bit 16 %s %s" % (th["before"], th["before_bit0"], th["before_bit16"], LOG))
            if th["bit16_already_set_before"]:
                add("note: bit 16 was already set before the run, so it does not show that the run caused an under-voltage.")
        add("throttled verdict: %s" % th["verdict"])
    add("cpuinfo_cur_freq readable as the normal user: %s (as typed)" % (("yes" if ci["readable"] else "no") if ci["status"] == "REPORTED" else ci["status"]))
    add("E: %s" % e["verdict"])
    add(READING_NOTES["E"])

    m = rep["monitor"]
    add("")
    add("== Monitor trials (observations, not a validation) ==")
    if m is None:
        add("M1, M2, M3: NOT SCORED: " + rep["monitor_note"])
    else:
        info = rep["transitions_info"]
        add("transitions file: %s transition records read, %s records of other events ignored %s" % (
            info["transition_records"], info["other_records"], LOG))
        add("trials: n=%s %s" % (m["n_trials"], LOG))
        for i, r in enumerate(m["trials"], 1):
            add("trial %d session %s: M1 detection %s ms, M3 recovery %s ms, M2 bad transitions %s %s %s" % (
                i, r["session_id"], _n(r["m1_detection_ms"]), _n(r["m3_recovery_ms"]), r["m2_bad_transitions"], r["m2_states"], LOG))
        for key in ("M1", "M2", "M3"):
            add("%s: %s" % (key, m[key]["verdict"]))
        if m["trials"] and len(m["trials"]) != 3:
            add("note: the criteria text refers to 3 trials; this log has %d, and none were dropped or added." % len(m["trials"]))
    return "\n".join(out)


# --------------------------------------------------------------------------
# Command line
# --------------------------------------------------------------------------
def _positive(text: str) -> float:
    try:
        value = float(text)
    except ValueError:
        raise argparse.ArgumentTypeError("not a number: %r" % text)
    if not (math.isfinite(value) and value > 0):
        raise argparse.ArgumentTypeError("must be a finite number greater than 0")
    return value


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="score_pi_session1", description="Read-only scorer for Pi session 1 (criteria A to E) "
                                "and the staleness-monitor trials. One verdict per criterion, no overall PASS.")
    p.add_argument("--receiver", help="receiver log (JSONL)")
    p.add_argument("--session", help="session id in the receiver log; required if the log holds several")
    p.add_argument("--sender-log", help="the sender's stderr (holds the two 'ntp check' lines)")
    p.add_argument("--reference", help="reference logger log (JSONL)")
    p.add_argument("--stimulus", help="stimulus log (JSONL)")
    p.add_argument("--transitions", help="monitor transitions file (JSONL, event 'transition', at_ms)")
    p.add_argument("--transition-state-field", help="name of the field holding the new state (default: first of %s)"
                   % "/".join(TRANSITION_STATE_KEYS))
    p.add_argument("--throttled-before", type=parse_throttled, help="vcgencmd get_throttled before the run, e.g. 0x0")
    p.add_argument("--throttled-after", type=parse_throttled, help="vcgencmd get_throttled after the last stage, e.g. 0x0")
    p.add_argument("--cpuinfo-readable", choices=("yes", "no"), help="whether cpuinfo_cur_freq was readable as the normal user")
    p.add_argument("--sender-interval-s", type=_positive, default=DEFAULT_SENDER_INTERVAL_S,
                   help="sender interval for the delivery limit (default %s, pi/pi_sender.py:46)" % DEFAULT_SENDER_INTERVAL_S)
    p.add_argument("--json", "--out", dest="json_out", help="also write the full result here; created exclusively, never overwritten")
    return p


def _check_out_path(raw: Optional[str]) -> Optional[Path]:
    if raw is None:
        return None
    path = Path(raw)
    if path.exists():
        raise InputError("the --json/--out file exists and will not be overwritten: %s" % path.name)
    if "_pi_runs" in [part for part in path.resolve().parts]:
        raise InputError("the scorer never writes under a _pi_runs directory")
    if not path.resolve().parent.is_dir():
        raise InputError("the directory of the --json/--out file does not exist: %s" % path.name)
    return path


def build_report(args: argparse.Namespace) -> Dict[str, Any]:
    given = {k: Path(v).name for k, v in (("receiver", args.receiver), ("sender_log", args.sender_log),
                                         ("reference", args.reference), ("stimulus", args.stimulus),
                                         ("transitions", args.transitions)) if v}
    inputs = {k: given.get(k, "not given") for k in ("receiver", "sender_log", "reference", "stimulus", "transitions")}
    samples = load_receiver(args.receiver) if args.receiver else None
    ntp = parse_ntp_lines(read_text_lines(args.sender_log, "sender log"), Path(args.sender_log).name) if args.sender_log else None
    ref = load_reference(args.reference) if args.reference else None
    stim = load_stimulus(args.stimulus) if args.stimulus else None
    transitions, ignored = load_transitions(args.transitions, args.transition_state_field) if args.transitions else (None, 0)

    session: Optional[Dict[str, Any]] = None
    session_note = "--receiver not given"
    msgs: Optional[List[Sample]] = None
    session_id: Optional[str] = None
    if samples is not None:
        if not samples:
            session_note = "the receiver log holds no sample record"
        else:
            session_id = choose_session(samples, args.session)
            msgs, dropped = session_messages(samples, session_id)
            counts: Dict[str, int] = {}
            for m in msgs:
                counts[m.status] = counts.get(m.status, 0) + 1
            session = {"id": session_id, "messages": len(msgs), "duplicates_dropped": dropped, "status_counts": counts,
                       "first_seq": msgs[0].seq, "with_rejected": sum(1 for m in msgs if m.rejected)}
    no_session = "NOT SCORED: " + session_note

    rep: Dict[str, Any] = {"criteria": {"plan_file": PLAN_FILE, "plan_first_line": PLAN_FIRST_LINE,
                                        "A_to_E": list(PLAN_CRITERIA), "monitor": list(MONITOR_CRITERIA)},
                           "inputs": inputs, "session": session, "session_note": session_note}
    rep["A"] = score_a(msgs) if msgs is not None else {"verdict": no_session}
    rep["B"] = score_b(ntp) if ntp is not None else {"verdict": "NOT SCORED: --sender-log not given"}
    if msgs is None:
        rep["C"] = {"verdict": no_session}
    elif ref is None:
        rep["C"] = {"verdict": "NOT SCORED: --reference not given (the window cannot be shown to be sender-only)"}
    elif len(ref.start_ms) != 1:
        rep["C"] = {"verdict": "NOT SCORED: the reference log holds %d start records, one expected" % len(ref.start_ms)}
    else:
        rep["C"] = score_c(msgs, ref.start_ms[0], WINDOW_MS, args.sender_interval_s)
    rep["D"] = score_d(msgs, ref)
    rep["E"] = score_e(stim, msgs, args.sender_interval_s, args.throttled_after, args.throttled_before, args.cpuinfo_readable)
    if samples is None or session_id is None:
        rep["monitor"], rep["monitor_note"] = None, session_note
    elif transitions is None:
        rep["monitor"], rep["monitor_note"] = None, "--transitions not given"
    else:
        rep["monitor"], rep["monitor_note"] = score_monitor(samples, session_id, transitions), ""
    rep["transitions_info"] = None if transitions is None else {"transition_records": len(transitions), "other_records": ignored}
    return rep


def _emit(text: str, stream: Any) -> None:
    """print() that cannot crash on a terminal whose encoding lacks a character of the text (a file name, say)."""
    try:
        print(text, file=stream)
    except UnicodeEncodeError:
        encoding = getattr(stream, "encoding", None) or "ascii"
        print(text.encode(encoding, "replace").decode(encoding), file=stream)


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        out_path = _check_out_path(args.json_out)
        report = build_report(args)
        text = render_text(report)
        if out_path is not None:
            try:
                with open(out_path, "x", encoding="utf-8") as handle:
                    json.dump(report, handle, indent=2, sort_keys=True)
            except FileExistsError:
                raise InputError("the --json/--out file exists and will not be overwritten: %s" % out_path.name)
            except OSError as exc:   # no such directory, permission denied, invalid name
                raise InputError("the --json/--out file cannot be created: %s (%s)" % (out_path.name, type(exc).__name__))
    except InputError as exc:
        _emit("ERROR " + str(exc), sys.stderr)
        return 2
    _emit(text, sys.stdout)
    return 0


if __name__ == "__main__":
    sys.exit(main())
