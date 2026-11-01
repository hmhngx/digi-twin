#!/usr/bin/env python3
"""
Read-only scorer of the Pi thermal session. Standard library plus twin/predictor.py (imported, unmodified, for method B).
No network, no subprocess, no write except the optional --json file.

    python -I -B scripts/score_pi_thermal_session.py --receiver notes/_pi_runs/receiver_<UTC>.jsonl \
        --stimulus-cpu notes/_pi_runs/stimulus_thermal_cpu.jsonl --stimulus-mem notes/_pi_runs/stimulus_thermal_mem.jsonl \
        [--rules notes/PI_THERMAL_RULES_2026-10-31.md] [--json result.json]

IMPLEMENTS notes/PI_THERMAL_RULES_2026-10-31.md as amended (A1 to A6) and nothing else, section by section (cited as
"rules S<n>"). Written and frozen BEFORE any thermal-session data exists; it was tested only on synthetic fixtures. The
rules are fixed: this file never changes them. --rules checks the SHA-256 of the rules note against the hash this scorer
was written for; the result is printed first and a difference is a warning, never a stop.

WRITES. Nothing, except --json, which is created exclusively (an existing file is refused) and never under a directory
called _pi_runs. Every input is opened for reading only. NUL padding is stripped IN MEMORY and counted; no original is
rewritten, and every input's SHA-256 is of its original bytes.

EXIT. 0 scored; 2 an input or argument is not acceptable (a malformed line, a missing file, an existing --json, ...).

LOG FORMATS (read from the code that writes them [pi/stimulus.py "EVENT LOG", twin/pi_receiver.py], not from any
number in a thermal-session log - none exists):
  receiver log   "sample" records: session_id, seq, sent_at_ms (Pi clock), measurements {name: {value, measured_at_ms}};
                 other record types ("start", "probe_served") are ignored and counted.
  stimulus log   start (order, n_workers, n_cpus, pinned_cpus, ...), phase_start (name, duration_s, t_epoch_ms),
                 phase_end (name, status, mem_alloc_wall_s, ..., t_epoch_ms), phase_refused, warning, end (reason).
                 All times are the Pi clock.

WHERE THE RULES ARE AMBIGUOUS the scorer implements the most literal reading and lists it in the output header
(AMBIGUITIES below is that list; tests/test_score_pi_thermal_session.py pins each one).
"""
from __future__ import annotations

import argparse
import bisect
import datetime
import hashlib
import json
import math
import re
import statistics
import sys
from fractions import Fraction
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, NamedTuple, Optional, Sequence, Tuple

ROOT = Path(__file__).resolve().parents[1]

# --------------------------------------------------------------------------
# The rules, as constants. Do not change them to fit data. tests/ compares each with the text of the rules note.
# --------------------------------------------------------------------------
RULES_FILE = "notes/PI_THERMAL_RULES_2026-10-31.md"
RULES_SHA256 = "ed02047f116465d4462488a90744f184c42cd8b1e63febdf794161de67fdad83"          # after the amendments A1 to A6
PREDICTOR_FILE = "twin/predictor.py"
PREDICTOR_SHA256 = "c54351b5e22e92d04ab3e2afdbc85c7f7ef25073512123970cfb11f48f9b7c78"      # rules S0
FEATURE = "cpu_temperature_c"                       # rules S2
CPU_FEATURE = "cpu_utilization"                     # rules S2
MEM_FEATURE = "memory_utilization"                  # rules S2
OVERHEAT_C = 75.0                                   # rules S2: overheat = cpu_temperature_c >= 75.0 C, unrounded
TIE_MARGIN_C = 0.54                                 # rules S2: a difference is a tie unless strictly greater, after rounding
ROUND_PLACES = 9                                    # rules S2: "after rounding to 9 decimals"
EPISODE_LOW_C = round(OVERHEAT_C - TIE_MARGIN_C, ROUND_PLACES)    # 74.46, rules S2
EPISODE_GAP_S = 300                                 # rules S2: "more than 300 s have passed since the previous reading >= 75.0"
MIN_HISTORY = 10                                    # rules S5: origins from the 10th reading on; method B's history
HORIZON_S = 300                                     # rules S5, S6: the lookahead
GRID_S = tuple(range(3, HORIZON_S + 1, 3))          # rules S5: h = 3, 6, ..., 300 s (100 points)
TAU_GRID_S = (10, 15, 20, 30, 45, 60, 90, 120, 180, 240, 360, 480, 720, 1080, 1620, 2400)     # rules S5
NODE_ID = "backtest:pi"                             # rules S5: "the same fixed node id string as run 1" [backtest_pi_prediction.NODE_ID]
LOAD_TRIM_S = 6                                     # rules S4 rule 5 and S5 (origin at least 6 s after the segment start)
JOINT_SLACK_S = 15                                  # rules S4 rule 3: the joint window is at least duration_s minus 15 s long
MISALIGNED_GAP_S = 15                               # rules S4 rule 4
GAP_PROBLEM_MS = 10_000                             # rules S8: a gap over 10 s between messages is a run problem
BUCKET_EDGES_S = (60, 120, 180, 240)                # rules S2: [0,60) [60,120) [120,180) [180,240) [240,300]
BUCKET_LABELS = ("0-60", "60-120", "120-180", "180-240", "240-300")
TRAIN_GROUPS = tuple(range(13))                     # rules S7: h00 to h12
TEST_GROUPS = (13, 14)                              # rules S7: h13 and h14
LAST_GROUP = 14
MEMORY_PAIRS = (("h02_c0_m400", "h00_c0_m0"), ("h05_c25_m400", "h03_c25_m0"), ("h07_c50_m400", "h08_c50_m0"),
                ("h09_c75_m400", "h10_c75_m0"), ("h14_c100_m400", "h12_c100_m0"))      # rules S7 "Memory"
HEAT_LEVELS_C = (70.0, 75.0, 80.0)                  # rules S8
METHODS = ("A", "B", "C")
METHOD_NAMES = {"A": "hold-last", "B": "twin/predictor.py", "C": "load-aware first-order model"}
NO_RELATION_TEXT = "no relation between memory held (resident) and temperature is shown by this session"   # rules S7
INT_BOUND = 2 ** 63

HOLD_RE = re.compile(r"^h(\d\d)_c(\d+)_m(\d+)$")
REST_RE = re.compile(r"^rest_h(\d\d)$")


class InputError(Exception):
    """An input file or argument is not acceptable. The message names the file and, where there is one, the line."""


# --------------------------------------------------------------------------
# Names of the phases of the thermal schedule
# --------------------------------------------------------------------------
def group_of(name: Any) -> Optional[int]:
    """The group of a phase: the number in hNN_cX_mY (a hold) or rest_hNN (the rest after it). None for any other name,
    so that a rehearsal log (x01_c25_m100, ...) is not taken for the real session."""
    if not isinstance(name, str):
        return None
    match = HOLD_RE.match(name) or REST_RE.match(name)
    if match is None:
        return None
    group = int(match.group(1))
    return group if group <= LAST_GROUP else None


def kind_of(name: Any) -> Optional[str]:
    if not isinstance(name, str) or group_of(name) is None:
        return None
    return "hold" if HOLD_RE.match(name) else "rest"


# --------------------------------------------------------------------------
# Bytes in, NUL padding out (counted, in memory), strict JSONL
# --------------------------------------------------------------------------
def _is_int(x: Any) -> bool:
    return isinstance(x, int) and not isinstance(x, bool) and -INT_BOUND < x < INT_BOUND


def _is_num(x: Any) -> bool:
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        return False
    return -INT_BOUND < x < INT_BOUND if isinstance(x, int) else math.isfinite(x)


def strip_nul(data: bytes) -> Tuple[bytes, int]:
    """(data without any NUL byte, how many were removed). The original bytes are never rewritten."""
    return data.replace(b"\x00", b""), data.count(b"\x00")


def _reject_constant(name: str) -> Any:
    raise ValueError("non-finite number " + name)


class RawLog(NamedTuple):
    name: str
    sha256: str            # of the ORIGINAL bytes, NULs included
    size: int
    nul_bytes: int
    records: List[Tuple[int, Dict[str, Any]]]


def read_log(path: Any, label: str) -> RawLog:
    """[(line number, object)] of a JSONL file read as bytes (opened for reading only). A blank line (after stripping
    the NUL bytes), invalid UTF-8, invalid JSON or a line that is not an object is an InputError naming the line."""
    name = Path(path).name
    try:
        data = Path(path).read_bytes()
    except OSError as exc:
        raise InputError("%s %s: cannot be read (%s)" % (label, name, type(exc).__name__))
    clean, nul = strip_nul(data)
    chunks = clean.split(b"\n")
    if chunks and chunks[-1] == b"":
        chunks.pop()
    records: List[Tuple[int, Dict[str, Any]]] = []
    for number, raw in enumerate(chunks, 1):
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            raise InputError("%s %s line %d: not valid UTF-8" % (label, name, number))
        if not text.strip():
            raise InputError("%s %s line %d: blank line" % (label, name, number))
        try:
            obj = json.loads(text, parse_constant=_reject_constant)
        except (ValueError, RecursionError) as exc:
            raise InputError("%s %s line %d: not valid JSON (%s)" % (label, name, number, getattr(exc, "msg", exc)))
        if not isinstance(obj, dict):
            raise InputError("%s %s line %d: not a JSON object" % (label, name, number))
        records.append((number, obj))
    return RawLog(name, hashlib.sha256(data).hexdigest(), len(data), nul, records)


def sha256_file(path: Any) -> str:
    try:
        return hashlib.sha256(Path(path).read_bytes()).hexdigest()
    except OSError as exc:
        raise InputError("%s: cannot be read (%s)" % (Path(path).name, type(exc).__name__))


def _need_int(rec: Dict[str, Any], key: str, where: str) -> int:
    value = rec.get(key)
    if not _is_int(value):
        raise InputError("%s: %r is missing or not an integer" % (where, key))
    return value


# --------------------------------------------------------------------------
# The receiver log (rules S2: a real reading, the time axis)
# --------------------------------------------------------------------------
class Reading(NamedTuple):
    t_ms: int          # Pi clock: measurements[feature].measured_at_ms
    value: float


class Point(NamedTuple):
    """One real temperature reading with the loads of its own sample (None where that sample has no real reading)."""
    t_ms: int
    temp: float
    cpu: Optional[float]
    mem: Optional[float]
    seq: int


class Receiver(NamedTuple):
    name: str
    sha256: str
    size: int
    nul_bytes: int
    session_id: str
    sample_count: int
    seq_first: int
    seq_last: int
    missing_seqs: int
    status_counts: Dict[str, int]
    ignored: Dict[str, int]
    points: List[Point]                      # real temperature readings, in seq order (= time order)
    cpu_readings: List[Reading]              # every real cpu_utilization reading
    mem_readings: List[Reading]              # every real memory_utilization reading
    absent: Dict[str, int]                   # samples where the feature is not in "measurements"
    unusable: Dict[str, int]                 # present but not a real reading
    gaps: List[Tuple[int, int, int]]         # (seq before, seq after, gap in ms of sent_at_ms) strictly above 10 s
    max_gap_ms: int
    sent_first_ms: int
    sent_last_ms: int


def _real(entry: Any) -> Optional[Reading]:
    """rules S2: a reading is real if its entry exists, its value is a finite number and its measured_at_ms is an integer."""
    if not isinstance(entry, dict):
        return None
    if not _is_int(entry.get("measured_at_ms")) or not _is_num(entry.get("value")):
        return None
    return Reading(entry["measured_at_ms"], float(entry["value"]))


def load_receiver(path: Any) -> Receiver:
    raw = read_log(path, "receiver log")
    name = raw.name
    ignored: Dict[str, int] = {}
    samples: List[Tuple[int, int, str, Dict[str, Any]]] = []          # (seq, sent_at_ms, status, measurements)
    sessions = set()
    for number, rec in raw.records:
        if rec.get("type") != "sample":
            kind = rec.get("type") if isinstance(rec.get("type"), str) else "?"
            ignored[kind] = ignored.get(kind, 0) + 1
            continue
        where = "receiver log %s line %d" % (name, number)
        session = rec.get("session_id")
        if not isinstance(session, str) or not session:
            raise InputError("%s: 'session_id' is missing or not a non-empty string" % where)
        sessions.add(session)
        measurements = rec.get("measurements")
        if not isinstance(measurements, dict):
            raise InputError("%s: 'measurements' is missing or not an object" % where)
        status = rec.get("status")
        samples.append((_need_int(rec, "seq", where), _need_int(rec, "sent_at_ms", where),
                        status if isinstance(status, str) else "?", measurements))
    if not samples:
        raise InputError("receiver log %s: no sample record" % name)
    if len(sessions) != 1:
        raise InputError("receiver log %s holds %d session ids; exactly one is required (the rules do not say how to join "
                         "sessions, so it is not guessed)" % (name, len(sessions)))
    samples.sort(key=lambda s: s[0])
    seqs = [s[0] for s in samples]
    repeated = sorted({q for q, nxt in zip(seqs, seqs[1:]) if q == nxt})
    if repeated:
        raise InputError("receiver log %s: repeated seq, first %s" % (name, repeated[:5]))
    features = (FEATURE, CPU_FEATURE, MEM_FEATURE)
    absent = {f: 0 for f in features}
    unusable = {f: 0 for f in features}
    points: List[Point] = []
    cpu_readings: List[Reading] = []
    mem_readings: List[Reading] = []
    status_counts: Dict[str, int] = {}
    gaps: List[Tuple[int, int, int]] = []
    max_gap = 0
    for index, (seq, sent, status, measurements) in enumerate(samples):
        status_counts[status] = status_counts.get(status, 0) + 1
        if index:
            gap = sent - samples[index - 1][1]
            max_gap = max(max_gap, gap)
            if gap > GAP_PROBLEM_MS:
                gaps.append((samples[index - 1][0], seq, gap))
        real: Dict[str, Optional[Reading]] = {}
        for feature in features:
            if feature not in measurements:
                absent[feature] += 1
                real[feature] = None
                continue
            real[feature] = _real(measurements[feature])
            if real[feature] is None:
                unusable[feature] += 1
        if real[CPU_FEATURE] is not None:
            cpu_readings.append(real[CPU_FEATURE])
        if real[MEM_FEATURE] is not None:
            mem_readings.append(real[MEM_FEATURE])
        temp = real[FEATURE]
        if temp is not None:
            if points and temp.t_ms <= points[-1].t_ms:
                raise InputError("receiver log %s: %s measured_at_ms is not strictly increasing at seq %d" % (name, FEATURE, seq))
            points.append(Point(temp.t_ms, temp.value, real[CPU_FEATURE].value if real[CPU_FEATURE] else None,
                                real[MEM_FEATURE].value if real[MEM_FEATURE] else None, seq))
    return Receiver(name, raw.sha256, raw.size, raw.nul_bytes, next(iter(sessions)), len(samples), seqs[0], seqs[-1],
                    (seqs[-1] - seqs[0] + 1) - len(seqs), status_counts, ignored, points, cpu_readings, mem_readings,
                    absent, unusable, gaps, max_gap, samples[0][1], samples[-1][1])


# --------------------------------------------------------------------------
# The stimulus logs
# --------------------------------------------------------------------------
class StimPhase(NamedTuple):
    name: str
    index: Any
    kind: Any
    level: Any
    duration_s: Any
    start_ms: int
    end_ms: Optional[int]
    status: Optional[str]
    end_event: Optional[Dict[str, Any]]


class StimLog(NamedTuple):
    name: str
    sha256: str
    size: int
    nul_bytes: int
    start: Optional[Dict[str, Any]]
    phases: List[StimPhase]                  # in log order = time order
    order: List[str]                         # the planned order of phase names (the start event), else the log order
    end_reason: Optional[str]
    end_ms: Optional[int]
    phases_completed: Any
    warnings: List[Dict[str, Any]]
    refused: List[Dict[str, Any]]
    other: Dict[str, int]
    last_event_ms: Optional[int]


def load_stimulus(path: Any, label: str) -> StimLog:
    raw = read_log(path, label)
    name = raw.name
    start: Optional[Dict[str, Any]] = None
    starts: Dict[str, Dict[str, Any]] = {}
    ends: Dict[str, Dict[str, Any]] = {}
    order_seen: List[str] = []
    end_event: Optional[Dict[str, Any]] = None
    warnings: List[Dict[str, Any]] = []
    refused: List[Dict[str, Any]] = []
    other: Dict[str, int] = {}
    last_event: Optional[int] = None
    last_start = None
    for number, rec in raw.records:
        where = "%s %s line %d" % (label, name, number)
        kind = rec.get("type")
        if _is_int(rec.get("t_epoch_ms")):
            last_event = rec["t_epoch_ms"] if last_event is None else max(last_event, rec["t_epoch_ms"])
        if kind in ("phase_start", "phase_end"):
            at = _need_int(rec, "t_epoch_ms", where)
            phase = rec.get("name")
            if not isinstance(phase, str):
                raise InputError("%s: 'name' is missing or not a string" % where)
            if group_of(phase) is None:
                raise InputError("%s: the phase name %r is neither a hold (hNN_cX_mY) nor a rest (rest_hNN) of the thermal "
                                 "schedule; a rehearsal log or another run's log is not accepted" % (where, phase))
            if kind == "phase_start":
                if phase in starts:
                    raise InputError("%s: a second phase_start for %s" % (where, phase))
                if last_start is not None and at < last_start:
                    raise InputError("%s: phase_start of %s is earlier than the one before it" % (where, phase))
                last_start = at
                starts[phase] = rec
                order_seen.append(phase)
            else:
                if phase not in starts:
                    raise InputError("%s: phase_end of %s has no phase_start before it" % (where, phase))
                if phase in ends:
                    raise InputError("%s: a second phase_end for %s" % (where, phase))
                if not isinstance(rec.get("status"), str):
                    raise InputError("%s: 'status' is missing or not a string" % where)
                ends[phase] = rec
        elif kind == "start":
            if start is not None:
                raise InputError("%s: a second start event" % where)
            start = rec
        elif kind == "end":
            if end_event is not None:
                raise InputError("%s: a second end event" % where)
            _need_int(rec, "t_epoch_ms", where)
            if not isinstance(rec.get("reason"), str):
                raise InputError("%s: the end event has no string 'reason'" % where)
            end_event = rec
        elif kind == "warning":
            warnings.append(rec)
        elif kind == "phase_refused":
            refused.append(rec)
        else:
            key = kind if isinstance(kind, str) else "?"
            other[key] = other.get(key, 0) + 1
    phases = []
    for phase in order_seen:
        s, e = starts[phase], ends.get(phase)
        phases.append(StimPhase(phase, s.get("index"), s.get("kind"), s.get("level"), s.get("duration_s"), s["t_epoch_ms"],
                                e["t_epoch_ms"] if e else None, e["status"] if e else None, e))
    planned = start.get("order") if start else None
    order = list(planned) if isinstance(planned, list) and all(isinstance(n, str) for n in planned) else list(order_seen)
    return StimLog(name, raw.sha256, raw.size, raw.nul_bytes, start, phases, order,
                   end_event["reason"] if end_event else None, end_event["t_epoch_ms"] if end_event else None,
                   end_event.get("phases_completed") if end_event else None, warnings, refused, other, last_event)


# --------------------------------------------------------------------------
# Rules S4: joint windows, joint-valid phases, the start gap, the interrupted-instance rule
# --------------------------------------------------------------------------
class JointPhase(NamedTuple):
    name: str
    kind: str                                # hold | rest
    group: int
    duration_s: Optional[float]              # from the CPU log's phase_start
    s_c: Optional[int]                       # CPU log: phase_start and phase_end (Pi clock, ms)
    e_c: Optional[int]
    s_m: Optional[int]                       # memory log
    e_m: Optional[int]
    a_m: float                               # mem_alloc_wall_s of the memory log's phase_end, 0 if absent (seconds)
    status_c: Optional[str]
    status_m: Optional[str]
    start_ms: Optional[float]                # the joint window [start_ms, end_ms); None if a start or end is missing
    end_ms: Optional[float]
    length_s: Optional[float]
    gap_s: Optional[float]                   # s_m - s_c, signed
    gap_change_s: Optional[float]            # this gap minus the gap of the phase before it that has one
    valid: bool
    reasons: List[str]                       # why the phase is not joint-valid; empty when valid


class Alignment(NamedTuple):
    phases: List[JointPhase]
    first_phase: Optional[str]
    first_gap_s: Optional[float]
    misaligned: bool
    misaligned_reason: str
    cpu_interrupted_from: Optional[str]
    mem_log_given: bool
    cpu_end_reason: Optional[str]
    mem_end_reason: Optional[str]


def _alloc_seconds(phase: Optional[StimPhase], label: str) -> float:
    if phase is None or phase.end_event is None:
        return 0.0
    value = phase.end_event.get("mem_alloc_wall_s")
    if value is None:
        return 0.0
    if not _is_num(value):
        raise InputError("%s: phase_end of %s: 'mem_alloc_wall_s' is not a number" % (label, phase.name))
    return float(value)


def _duration(phase: Optional[StimPhase]) -> Optional[float]:
    if phase is not None and _is_num(phase.duration_s):
        return float(phase.duration_s)
    return None


def align(cpu: StimLog, mem: Optional[StimLog]) -> Alignment:
    """rules S4. For each phase name: the joint window [max(s_c, s_m + a_m), min(e_c, e_m)); joint-valid (rule 3) only with
    a start and an end in both logs, both statuses completed, and a window at least duration_s minus 15 s long; rule 6: if
    the CPU log did not end `completed`, every phase from the interrupted one on is not joint-valid."""
    cpu_by = {p.name: p for p in cpu.phases}
    mem_by = {p.name: p for p in mem.phases} if mem is not None else {}
    names = list(cpu.order)
    for source in ((mem.order if mem is not None else []), [p.name for p in cpu.phases],
                   [p.name for p in (mem.phases if mem is not None else [])]):
        for n in source:
            if n not in names:
                names.append(n)
    interrupted: Optional[str] = None
    if cpu.end_reason != "completed":
        for p in cpu.phases:
            if p.status != "completed":
                interrupted = p.name
                break
    interrupted_pos = names.index(interrupted) if interrupted is not None else None
    phases: List[JointPhase] = []
    prev_gap_ms: Optional[int] = None
    for pos, name in enumerate(names):
        pc, pm = cpu_by.get(name), mem_by.get(name)
        reasons: List[str] = []
        if pc is None:
            reasons.append("no phase_start in the CPU log")
        elif pc.end_ms is None:
            reasons.append("no phase_end in the CPU log")
        if mem is None:
            reasons.append("no memory log given")
        elif pm is None:
            reasons.append("no phase_start in the memory log")
        elif pm.end_ms is None:
            reasons.append("no phase_end in the memory log")
        if pc is not None and pc.end_ms is not None and pc.status != "completed":
            reasons.append("CPU phase_end status is %s" % pc.status)
        if pm is not None and pm.end_ms is not None and pm.status != "completed":
            reasons.append("memory phase_end status is %s" % pm.status)
        if interrupted_pos is not None and pos >= interrupted_pos:
            reasons.append("from the interrupted phase on (the CPU log ended: %s)" % cpu.end_reason)
        duration = _duration(pc)
        if pc is not None and duration is None:
            reasons.append("no numeric duration_s in the CPU log")
        a_m = _alloc_seconds(pm, "memory stimulus log")
        gap_ms = (pm.start_ms - pc.start_ms) if (pc is not None and pm is not None) else None
        start = end = length = None
        if pc is not None and pm is not None and pc.end_ms is not None and pm.end_ms is not None:
            start = max(pc.start_ms, pm.start_ms + round(a_m * 1000.0, 6))
            end = min(pc.end_ms, pm.end_ms)
            length = (end - start) / 1000.0
            if duration is not None and round(length, ROUND_PLACES) < round(duration - JOINT_SLACK_S, ROUND_PLACES):
                reasons.append("joint window %.3f s is shorter than duration_s - %d s = %.3f s" % (length, JOINT_SLACK_S, duration - JOINT_SLACK_S))
        change = None
        if gap_ms is not None:
            if prev_gap_ms is not None:
                change = (gap_ms - prev_gap_ms) / 1000.0
            prev_gap_ms = gap_ms
        phases.append(JointPhase(name, kind_of(name) or "?", group_of(name) if group_of(name) is not None else -1, duration,
                                 pc.start_ms if pc else None, pc.end_ms if pc else None, pm.start_ms if pm else None,
                                 pm.end_ms if pm else None, a_m, pc.status if pc else None, pm.status if pm else None,
                                 start, end, length, gap_ms / 1000.0 if gap_ms is not None else None, change,
                                 not reasons, reasons))
    first = cpu.phases[0].name if cpu.phases else None
    first_gap = next((p.gap_s for p in phases if p.name == first), None) if first is not None else None
    reason = ""
    if mem is None:
        reason = "no memory stimulus log was given"
    elif first is None:
        reason = "the CPU log has no phase"
    elif first_gap is None:
        reason = "the first phase %s is not in both logs, so there is no start gap" % first
    elif round(abs(first_gap), ROUND_PLACES) > MISALIGNED_GAP_S:
        reason = "the first-phase start gap %.3f s is above %d s" % (first_gap, MISALIGNED_GAP_S)
    return Alignment(phases, first, first_gap, bool(reason), reason, interrupted, mem is not None, cpu.end_reason,
                     mem.end_reason if mem is not None else None)


def window_load_means(rx: Receiver, start_ms: float, end_ms: float) -> Tuple[Optional[float], Optional[float], int, int]:
    """rules S4 rule 5: loads come only from readings with measured_at_ms in [start + 6 s, end). Returns the mean
    cpu_utilization and the mean memory_utilization of those readings (None where there is none) and their counts."""
    lo = start_ms + LOAD_TRIM_S * 1000
    cpu = [r.value for r in rx.cpu_readings if lo <= r.t_ms < end_ms]
    mem = [r.value for r in rx.mem_readings if lo <= r.t_ms < end_ms]
    return (math.fsum(cpu) / len(cpu) if cpu else None, math.fsum(mem) / len(mem) if mem else None, len(cpu), len(mem))


# --------------------------------------------------------------------------
# Rules S5: the three methods
# --------------------------------------------------------------------------
def alarm(values: Optional[Sequence[float]]) -> bool:
    """rules S5: alarm = the largest forecast over the grid is >= 75.0 C (unrounded)."""
    return bool(values) and max(values) >= OVERHEAT_C


def method_a_values(t_origin: float) -> List[float]:
    """Method A, hold-last: T_hat(h) = T_o for every h."""
    return [t_origin] * len(GRID_S)


class PredictorLog:
    """What twin.predictor.predict did (rules S5 method B). calls = calls made; failures = origins for which method B had no
    forecast because predict raised or returned no usable number for the feature (a result, never fixed)."""

    def __init__(self) -> None:
        self.calls = 0
        self.failures = 0
        self.first_failure: Optional[str] = None

    def as_dict(self) -> Dict[str, Any]:
        return {"calls": self.calls, "failures": self.failures, "first_failure": self.first_failure}


def load_predictor_module() -> Any:
    """twin.predictor as it is (twin/__init__.py is one comment line)."""
    sys.path.insert(0, str(ROOT))
    from twin import predictor
    return predictor


def load_predictor() -> Callable[..., Dict[str, float]]:
    return load_predictor_module().predict


def method_b_values(points: Sequence[Point], i: int, predict: Callable[..., Any], log: PredictorLog) -> Optional[List[float]]:
    """Method B at origin points[i]: predict(history, now, node_id) with history = the last 10 real temperature readings
    (the origin's own included) as [(t_seconds, {"cpu_temperature_c": value})], now = origin time + h, NODE_ID, exactly as
    scripts/backtest_pi_prediction.py calls it. None if there are fewer than 10 readings or predict gives no usable value."""
    if i < MIN_HISTORY - 1:
        return None
    history = b_history(points, i)
    origin_s = points[i].t_ms / 1000.0
    out: List[float] = []
    for h in GRID_S:
        value = predict_value(predict, history, origin_s + h, log)
        if value is None:
            return None
        out.append(value)
    return out


def b_history(points: Sequence[Point], i: int) -> List[Tuple[float, Dict[str, float]]]:
    """The last 10 real temperature readings up to and including points[i], as run 1's backtest passes them."""
    return [(p.t_ms / 1000.0, {FEATURE: p.temp}) for p in points[i - MIN_HISTORY + 1:i + 1]]


def predict_value(predict: Callable[..., Any], history: list, now_s: float, log: PredictorLog) -> Optional[float]:
    """One call of predict(history, now, NODE_ID); the number for the feature, or None (counted in the log) if predict
    raises or returns no finite number for it."""
    log.calls += 1
    try:
        returned = predict(history, now_s, NODE_ID)
    except Exception as exc:        # whatever it does is the result: counted and reported, never fixed
        log.failures += 1
        if log.first_failure is None:
            log.first_failure = "%s: %s" % (type(exc).__name__, exc)
        return None
    value = returned.get(FEATURE) if isinstance(returned, dict) else None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        log.failures += 1
        if log.first_failure is None:
            log.first_failure = "predict returned no usable %s: %r" % (FEATURE, returned)
        return None
    return float(value)


def c_forecast(t_origin: float, c: float, m: float, a: float, b: float, d: float, tau: float, h: float) -> float:
    """Method C: T_ss = a + b*c + d*m; T_hat(h) = T_ss + (T_o - T_ss) * exp(-h / tau)."""
    t_ss = a + b * c + d * m
    return t_ss + (t_origin - t_ss) * math.exp(-h / tau)


class Fit(NamedTuple):
    usable: bool
    a: Optional[float]
    b: Optional[float]
    d: Optional[float]
    tau: Optional[float]
    sse: Optional[float]
    n_pairs: int
    edge: Optional[str]            # "first" or "last" if tau* is the first or last value of the grid
    reason: str                    # why the model is not fitted; empty when it is


def c_values(t_origin: float, c: float, m: float, fit: Fit) -> Optional[List[float]]:
    if not fit.usable:
        return None
    return [c_forecast(t_origin, c, m, fit.a, fit.b, fit.d, fit.tau, h) for h in GRID_S]


# ---- the fit (rules S5): pairs, tau grid, 3x3 normal equations
Pair = Tuple[float, float, float, float, float]       # (h in s, T_o, T_k, c_o, m_o)


def build_pairs(points: Sequence[Point], start_ms: float, end_ms: float) -> List[Pair]:
    """rules S5: every (o, k) of two real readings inside the segment [start, end), both samples carrying all three
    features, the origin at least 6 s after the segment start, 0 < t_k - t_o <= 300 s."""
    times = [p.t_ms for p in points]
    lo, hi = bisect.bisect_left(times, start_ms), bisect.bisect_left(times, end_ms)
    seg = [p for p in points[lo:hi] if p.cpu is not None and p.mem is not None]
    first_origin = start_ms + LOAD_TRIM_S * 1000
    pairs: List[Pair] = []
    for a, origin in enumerate(seg):
        if origin.t_ms < first_origin:
            continue
        for b in range(a + 1, len(seg)):
            dt = seg[b].t_ms - origin.t_ms
            if dt > HORIZON_S * 1000:
                break
            pairs.append((dt / 1000.0, origin.temp, seg[b].temp, origin.cpu, origin.mem))
    return pairs


def training_pairs(rx: Receiver, alignment: Alignment) -> Dict[int, List[Pair]]:
    """The pairs of every joint-valid segment (hold or rest) of a training group, by group (groups with no pair are absent)."""
    by_group: Dict[int, List[Pair]] = {}
    for jp in alignment.phases:
        if jp.valid and jp.group in TRAIN_GROUPS:
            pairs = build_pairs(rx.points, jp.start_ms, jp.end_ms)
            if pairs:
                by_group.setdefault(jp.group, []).extend(pairs)
    return by_group


def collinear(points: Iterable[Tuple[float, float]]) -> bool:
    """True if the points lie on one line (or are one or two points): the affine span has dimension below 2. Exact (the
    floats are taken as the exact numbers they are); no tolerance."""
    distinct = sorted(set(points))
    if len(distinct) < 3:
        return True
    x0, y0 = Fraction(distinct[0][0]), Fraction(distinct[0][1])
    dx, dy = Fraction(distinct[1][0]) - x0, Fraction(distinct[1][1]) - y0
    for x, y in distinct[2:]:
        if dx * (Fraction(y) - y0) - dy * (Fraction(x) - x0) != 0:
            return False
    return True


def solve3(matrix: Sequence[Sequence[float]], rhs: Sequence[float]) -> Optional[List[float]]:
    """Gauss elimination with partial pivoting. None if a pivot is exactly zero or the solution is not finite."""
    m = [[float(v) for v in matrix[r]] + [float(rhs[r])] for r in range(3)]
    for col in range(3):
        pivot = max(range(col, 3), key=lambda r: abs(m[r][col]))
        if m[pivot][col] == 0.0:
            return None
        m[col], m[pivot] = m[pivot], m[col]
        for r in range(col + 1, 3):
            factor = m[r][col] / m[col][col]
            for k in range(col, 4):
                m[r][k] -= factor * m[col][k]
    x = [0.0, 0.0, 0.0]
    for r in (2, 1, 0):
        x[r] = (m[r][3] - sum(m[r][k] * x[k] for k in range(r + 1, 3))) / m[r][r]
    if not all(math.isfinite(v) for v in x):
        return None
    return x


def select_tau(sse_by_tau: Iterable[Tuple[float, float]]) -> Optional[float]:
    """The tau with the smallest SSE; ties go to the smaller tau (rules S5)."""
    best: Optional[Tuple[float, float]] = None
    for tau, sse in sorted(sse_by_tau):
        if best is None or sse < best[1]:
            best = (tau, sse)
    return best[0] if best else None


def _unfitted(n_pairs: int, reason: str) -> Fit:
    return Fit(False, None, None, None, None, None, n_pairs, None, reason)


class FitData:
    """The training pairs by group, and fits over any set of groups. The normal-equation sums of a (group, tau) are cached,
    so the 14 fits (all training, 13 leave-one-group-out) share them."""

    def __init__(self, pairs_by_group: Dict[int, List[Pair]]) -> None:
        self.pairs = pairs_by_group
        self._sums: Dict[Tuple[int, float], Tuple[float, ...]] = {}

    def _group_sums(self, group: int, tau: float) -> Tuple[float, ...]:
        key = (group, tau)
        if key not in self._sums:
            s00 = s01 = s02 = s11 = s12 = s22 = b0 = b1 = b2 = 0.0
            for h, t_o, t_k, c, m in self.pairs[group]:
                phi = math.exp(-h / tau)
                w = 1.0 - phi
                y = t_k - phi * t_o
                ww = w * w
                wy = w * y
                s00 += ww
                s01 += ww * c
                s02 += ww * m
                s11 += ww * c * c
                s12 += ww * c * m
                s22 += ww * m * m
                b0 += wy
                b1 += wy * c
                b2 += wy * m
            self._sums[key] = (s00, s01, s02, s11, s12, s22, b0, b1, b2)
        return self._sums[key]

    def fit(self, groups: Sequence[int]) -> Fit:
        groups = [g for g in groups if g in self.pairs]
        n = sum(len(self.pairs[g]) for g in groups)
        if n < 3:
            return _unfitted(n, "fewer than 3 pairs (%d)" % n)
        if collinear((p[3], p[4]) for g in groups for p in self.pairs[g]):
            return _unfitted(n, "singular normal matrix: the loads (cpu_utilization, memory_utilization) of the pairs lie on one line or one point")
        candidates: Dict[float, Tuple[float, Tuple[float, float, float]]] = {}       # tau -> (sse, (a, b, d))
        for tau in TAU_GRID_S:
            parts = [self._group_sums(g, tau) for g in groups]
            s = [math.fsum(part[k] for part in parts) for k in range(9)]
            solution = solve3([[s[0], s[1], s[2]], [s[1], s[3], s[4]], [s[2], s[4], s[5]]], [s[6], s[7], s[8]])
            if solution is None:
                continue
            a, b, d = solution
            sse = 0.0
            for g in groups:
                for h, t_o, t_k, c, m in self.pairs[g]:
                    phi = math.exp(-h / tau)
                    r = (t_k - phi * t_o) - (1.0 - phi) * (a + b * c + d * m)
                    sse += r * r
            candidates[tau] = (sse, (a, b, d))
        tau = select_tau((t, v[0]) for t, v in candidates.items())
        if tau is None:
            return _unfitted(n, "singular normal matrix at every tau")
        sse, (a, b, d) = candidates[tau]
        edge = "first" if tau == TAU_GRID_S[0] else "last" if tau == TAU_GRID_S[-1] else None
        return Fit(True, a, b, d, float(tau), sse, n, edge, "")


def fit_pairs(pairs: List[Pair]) -> Fit:
    return FitData({0: pairs}).fit([0])


def fit_all(pairs_by_group: Dict[int, List[Pair]]) -> Tuple[Fit, Dict[int, Fit]]:
    """The all-training fit and the 13 leave-one-group-out fits (rules S5, A1). A group with no pair has the all-training
    fit as its leave-out fit."""
    data = FitData(pairs_by_group)
    keys = sorted(pairs_by_group)
    everything = data.fit(keys)
    logo = {g: (data.fit([k for k in keys if k != g]) if g in pairs_by_group else everything) for g in TRAIN_GROUPS}
    return everything, logo


# --------------------------------------------------------------------------
# Rules S2 (episodes) and S6 (Q1)
# --------------------------------------------------------------------------
class Episode(NamedTuple):
    onset_idx: int               # index into the temperature readings
    onset_ms: int
    peak: float
    peak_ms: int
    indices: List[int]           # the readings >= 75.0 that belong to it
    n_readings: int


def find_episodes(points: Sequence[Point]) -> List[Episode]:
    """rules S2. The readings >= 75.0 in time order. The first starts episode 1. A later one starts a new episode only if
    BOTH hold: more than 300 s have passed since the previous reading >= 75.0, AND a reading strictly below 74.46 C lies
    between them. Otherwise it belongs to the current episode."""
    groups: List[List[int]] = []
    previous: Optional[int] = None
    for i, p in enumerate(points):
        if p.temp < OVERHEAT_C:
            continue
        if previous is None:
            new = True
        else:
            new = (p.t_ms - points[previous].t_ms > EPISODE_GAP_S * 1000
                   and any(q.temp < EPISODE_LOW_C for q in points[previous + 1:i]))
        if new:
            groups.append([i])
        else:
            groups[-1].append(i)
        previous = i
    out: List[Episode] = []
    for idx in groups:
        top = max(idx, key=lambda k: (points[k].temp, -k))
        out.append(Episode(idx[0], points[idx[0]].t_ms, points[top].temp, points[top].t_ms, idx, len(idx)))
    return out


def episode_of_index(episodes: Sequence[Episode]) -> Dict[int, int]:
    return {k: n for n, e in enumerate(episodes) for k in e.indices}


def first_event_index(points: Sequence[Point], i: int) -> Optional[int]:
    """rules S6: the first real reading k with t_o < t_k <= t_o + 300 s and T_k >= 75.0, else None."""
    t_o = points[i].t_ms
    for k in range(i + 1, len(points)):
        if points[k].t_ms - t_o > HORIZON_S * 1000:
            return None
        if points[k].temp >= OVERHEAT_C:
            return k
    return None


def has_event(points: Sequence[Point], i: int) -> bool:
    return first_event_index(points, i) is not None


class Interval(NamedTuple):
    name: str
    group: int
    start_ms: int
    end_ms: int            # exclusive


def phase_intervals(cpu: StimLog) -> List[Interval]:
    """rules S6 (A1): the group of an origin is the group of the phase of the CPU log that contains its time: from that
    phase's phase_start to the next phase_start; for the last phase started, to the end event (if the log has none, to its
    last timestamp)."""
    starts = [(p.name, p.start_ms) for p in cpu.phases]
    final = cpu.end_ms if cpu.end_ms is not None else cpu.last_event_ms
    out: List[Interval] = []
    for k, (name, start) in enumerate(starts):
        end = starts[k + 1][1] if k + 1 < len(starts) else (final if final is not None else start)
        out.append(Interval(name, group_of(name), start, end))
    return out


def locate(t_ms: int, intervals: Sequence[Interval]) -> Tuple[str, Optional[Interval]]:
    """("in", interval), ("before", None) before the first phase_start, ("after", None) from the end of the last phase on."""
    if not intervals or t_ms < intervals[0].start_ms:
        return "before", None
    starts = [iv.start_ms for iv in intervals]
    iv = intervals[bisect.bisect_right(starts, t_ms) - 1]
    if t_ms >= iv.end_ms and iv is intervals[-1]:
        return "after", None
    return "in", iv


class OriginRecord(NamedTuple):
    index: int
    t_ms: int
    temp: float
    where: str                              # in | before | after (relative to the CPU log's phases)
    group: Optional[int]
    phase: Optional[str]
    split: str                              # test | training (ungrouped origins stay in training)
    scored: bool                            # has its full 300 s lookahead
    own_below: bool                         # its own reading is below 75.0
    event: bool
    alarms: Dict[str, Optional[bool]]       # None = the method has no forecast at this origin
    maxima: Dict[str, Optional[float]]      # the largest forecast over the grid


class Q1Result(NamedTuple):
    summary: Dict[str, Any]
    records: List[OriginRecord]
    blog: PredictorLog


VIEWS = ("all", "own_below_75")
SPLITS = ("test", "training")
NO_WINNER_TEXT = ("No winner is declared for Q1: the counts are shown side by side; with so few independent episodes (possibly none) "
                  "a ranking would claim more than the data holds. No method can foresee a change of load: none of A, B or C reads "
                  "the schedule, and C assumes that the load of the origin's own sample persists over the horizon, so a miss at a load "
                  "step is expected for A, B and C alike and is not evidence against C (A3).")


def _bucket(seconds: float) -> int:
    return bisect.bisect_right(BUCKET_EDGES_S, seconds)


def q1_analyse(rx: Receiver, cpu: StimLog, fits: Tuple[Fit, Dict[int, Fit]], predict: Callable[..., Any],
               blog: Optional[PredictorLog] = None) -> Q1Result:
    """rules S6. Origins: every temperature reading from the 10th on (its own reading in the history). Scored: its full
    lookahead, t_o + 300 s <= the last temperature reading. Alarms of A, B, C over the grid 3..300 s; an event is a reading
    >= 75.0 in (t_o, t_o + 300 s]. Four cells: {test, training} x {all, own reading < 75.0}."""
    blog = PredictorLog() if blog is None else blog
    points = rx.points
    everything, logo = fits
    intervals = phase_intervals(cpu)
    last_ms = points[-1].t_ms if points else 0
    episodes = find_episodes(points)
    ep_of = episode_of_index(episodes)
    records: List[OriginRecord] = []
    without_load = 0
    for i in range(MIN_HISTORY - 1, len(points)):
        p = points[i]
        where, iv = locate(p.t_ms, intervals)
        group = iv.group if iv is not None else None
        split = "test" if (group is not None and group in TEST_GROUPS) else "training"
        scored = p.t_ms + HORIZON_S * 1000 <= last_ms
        values: Dict[str, Optional[List[float]]] = {"A": method_a_values(p.temp), "B": method_b_values(points, i, predict, blog), "C": None}
        if p.cpu is None or p.mem is None:
            without_load += 1
        else:
            fit = logo[group] if (group is not None and group in TRAIN_GROUPS) else everything
            values["C"] = c_values(p.temp, p.cpu, p.mem, fit)
        records.append(OriginRecord(i, p.t_ms, p.temp, where, group, iv.name if iv is not None else None, split, scored,
                                    p.temp < OVERHEAT_C, has_event(points, i),
                                    {k: (alarm(v) if v is not None else None) for k, v in values.items()},
                                    {k: (max(v) if v is not None else None) for k, v in values.items()}))
    by_index = {r.index: r for r in records}

    def zero_cell() -> Dict[str, Any]:
        return {"origins": 0, "scored": 0, "event_origins": 0, "independent_episodes": 0,
                "methods": {m: {"hits": 0, "misses": 0, "false_alarms": 0, "correct_negatives": 0, "no_forecast": 0} for m in METHODS}}

    cells = {s: {v: zero_cell() for v in VIEWS} for s in SPLITS}
    episode_sets = {s: {v: set() for v in VIEWS} for s in SPLITS}
    max_forecast: Dict[str, Optional[float]] = {m: None for m in METHODS}
    for r in records:
        for view in VIEWS:
            if view == "own_below_75" and not r.own_below:
                continue
            cell = cells[r.split][view]
            cell["origins"] += 1
            if not r.scored:
                continue
            cell["scored"] += 1
            if r.event:
                cell["event_origins"] += 1
                episode_sets[r.split][view].add(ep_of[first_event_index(points, r.index)])
            for m in METHODS:
                counts = cell["methods"][m]
                a = r.alarms[m]
                if a is None:
                    counts["no_forecast"] += 1
                elif a and r.event:
                    counts["hits"] += 1
                elif r.event:
                    counts["misses"] += 1
                elif a:
                    counts["false_alarms"] += 1
                else:
                    counts["correct_negatives"] += 1
        if r.scored:
            for m in METHODS:
                top = r.maxima[m]
                if top is not None and (max_forecast[m] is None or top > max_forecast[m]):
                    max_forecast[m] = top
    for s in SPLITS:
        for v in VIEWS:
            cells[s][v]["independent_episodes"] = len(episode_sets[s][v])

    ungrouped = {w: {"origins": sum(1 for r in records if r.where == w), "full_lookahead": sum(1 for r in records if r.where == w and r.scored)}
                 for w in ("before", "after")}
    hold_of = {iv.group: iv.name for iv in intervals if kind_of(iv.name) == "hold"}
    ep_out: List[Dict[str, Any]] = []
    for n, e in enumerate(episodes):
        where, iv = locate(e.onset_ms, intervals)
        methods: Dict[str, Any] = {}
        for m in METHODS:
            caught, lead = False, None
            j = e.onset_idx - 1
            last = by_index.get(j)
            if last is not None and last.alarms[m] is True and last.t_ms >= e.onset_ms - EPISODE_GAP_S * 1000:
                caught = True
                first = j
                while (first - 1) in by_index and by_index[first - 1].alarms[m] is True \
                        and by_index[first - 1].t_ms >= e.onset_ms - EPISODE_GAP_S * 1000:
                    first -= 1
                lead = min(float(HORIZON_S), (e.onset_ms - by_index[first].t_ms) / 1000.0)
            methods[m] = {"caught": caught, "lead_s": lead}
        buckets = [{"label": BUCKET_LABELS[b], "origins": 0, "alarmed": {m: 0 for m in METHODS}, "no_forecast": {m: 0 for m in METHODS}}
                   for b in range(len(BUCKET_LABELS))]
        for j in range(MIN_HISTORY - 1, e.onset_idx):
            r = by_index[j]
            tto = (e.onset_ms - r.t_ms) / 1000.0
            if tto > HORIZON_S:
                continue
            bucket = buckets[_bucket(tto)]
            bucket["origins"] += 1
            for m in METHODS:
                if r.alarms[m] is True:
                    bucket["alarmed"][m] += 1
                elif r.alarms[m] is None:
                    bucket["no_forecast"][m] += 1
        group = iv.group if iv is not None else None
        ep_out.append({"number": n + 1, "onset_idx": e.onset_idx, "onset_ms": e.onset_ms, "peak": e.peak, "peak_ms": e.peak_ms,
                       "n_readings": e.n_readings, "where": where, "phase": iv.name if iv is not None else None, "group": group,
                       "hold": hold_of.get(group) if group is not None else None,
                       "split": "test" if (group is not None and group in TEST_GROUPS) else "training",
                       "methods": methods, "buckets": buckets})
    incomplete = cpu.end_reason != "completed"
    label = "training cells: method C is scored with the fit that leaves out the origin's own group (leave-one-group-out, A1), so they are not in-sample"
    if incomplete:
        label += "; the CPU instance did not complete (A2), so they are secondary evidence beside the primary cell"
    summary = {
        "origins": {"total": len(records), "scored": sum(1 for r in records if r.scored), "unscored": sum(1 for r in records if not r.scored),
                    "first_index": MIN_HISTORY - 1, "without_load": without_load, "readings": len(points)},
        "ungrouped": ungrouped, "cells": cells, "episodes": ep_out, "max_forecast": max_forecast,
        "no_winner": True, "no_winner_text": NO_WINNER_TEXT, "any_event": bool(episodes),
        "test_region_empty": cells["test"]["all"]["origins"] == 0, "cpu_instance_incomplete": incomplete, "training_label": label,
        "primary_cell": "test origins whose own reading is below 75.0 C",
    }
    return Q1Result(summary, records, blog)


# --------------------------------------------------------------------------
# Rules S7: Q2, the decision rules, the memory relation
# --------------------------------------------------------------------------
HOLD_NAMES = ("h00_c0_m0", "h01_c0_m200", "h02_c0_m400", "h03_c25_m0", "h04_c25_m200", "h05_c25_m400", "h06_c50_m200", "h07_c50_m400",
              "h08_c50_m0", "h09_c75_m400", "h10_c75_m0", "h11_c75_m200", "h12_c100_m0", "h13_c100_m200", "h14_c100_m400")    # rules S3


def beats_at_hold(abs_x: float, abs_y: float) -> bool:
    """rules S7: at one hold, X beats Y if |error of Y| - |error of X| is strictly greater than 0.54 C (rounded to 9 decimals)."""
    return round(abs_y - abs_x, ROUND_PLACES) > TIE_MARGIN_C


def beats_over_set(xs: Sequence[float], ys: Sequence[float]) -> Dict[str, Any]:
    """rules S7: over a set of holds, X beats Y if (i) the mean absolute error of Y minus that of X is strictly greater than
    0.54 C AND (ii) X has the smaller absolute error at a strict majority of the holds (equal absolute errors count for
    neither). xs and ys are the absolute errors at the same holds."""
    n = len(xs)
    if n == 0:
        return {"available": False, "n": 0, "mae_x": None, "mae_y": None, "diff": None, "x_smaller": 0, "y_smaller": 0,
                "majority": False, "beats": False}
    mae_x, mae_y = math.fsum(xs) / n, math.fsum(ys) / n
    diff = round(mae_y - mae_x, ROUND_PLACES)
    x_smaller = sum(1 for x, y in zip(xs, ys) if round(y - x, ROUND_PLACES) > 0)
    y_smaller = sum(1 for x, y in zip(xs, ys) if round(x - y, ROUND_PLACES) > 0)
    majority = 2 * x_smaller > n
    return {"available": True, "n": n, "mae_x": mae_x, "mae_y": mae_y, "diff": diff, "x_smaller": x_smaller, "y_smaller": y_smaller,
            "majority": majority, "beats": diff > TIE_MARGIN_C and majority}


def compare_methods(sets: Dict[str, Dict[str, List[Optional[float]]]]) -> Dict[str, Any]:
    """rules S7: three sets (train = the leave-one-out holds, test = the held-out holds, all = pooled). X beats Y overall only
    if it does in all three; a method wins only if it beats both others overall. A set with no hold is not available. Only
    the holds where both methods have a prediction are compared."""
    pairs: Dict[str, Any] = {}
    for x in METHODS:
        for y in METHODS:
            if x == y:
                continue
            entry: Dict[str, Any] = {}
            for name in ("train", "test", "all"):
                both = [(a, b) for a, b in zip(sets[name][x], sets[name][y]) if a is not None and b is not None]
                entry[name] = beats_over_set([a for a, _ in both], [b for _, b in both])
            entry["available"] = all(entry[n]["available"] for n in ("train", "test", "all"))
            entry["overall"] = all(entry[n]["beats"] for n in ("train", "test", "all"))
            pairs["%s>%s" % (x, y)] = entry
    winner = None
    for x in METHODS:
        if all(pairs["%s>%s" % (x, y)]["overall"] for y in METHODS if y != x):
            winner = x
    return {"pairs": pairs, "winner": winner}


def memory_relation(t_end_by_hold: Dict[str, Optional[float]]) -> Dict[str, Any]:
    """rules S7 "Memory": a relation between memory held (resident) and temperature is stated only if, for all five CPU
    levels, T_end of the 400 MiB hold minus T_end of the 0 MiB hold has the same sign and an absolute value greater than
    0.54 C in all five pairs. Otherwise the note says it is not shown."""
    pairs = []
    for high, low in MEMORY_PAIRS:
        a, b = t_end_by_hold.get(high), t_end_by_hold.get(low)
        pairs.append({"high": high, "low": low, "t_end_high": a, "t_end_low": b, "diff": (a - b) if (a is not None and b is not None) else None})
    diffs = [p["diff"] for p in pairs]
    stated = (all(d is not None for d in diffs) and all(round(abs(d), ROUND_PLACES) > TIE_MARGIN_C for d in diffs)
              and (all(d > 0 for d in diffs) or all(d < 0 for d in diffs)))
    sign = None if not stated else ("+" if diffs[0] > 0 else "-")
    text = NO_RELATION_TEXT if not stated else (
        "T_end of the 400 MiB hold minus T_end of the 0 MiB hold is %s and larger than %g C in absolute value at all five CPU levels. "
        "Even so, this is an association inside this session; the rotation of the memory order lessens, and does not remove, the "
        "carry-over of heat from the previous hold. The fitted coefficient d is printed and not interpreted." % (
            "positive" if sign == "+" else "negative", TIE_MARGIN_C))
    return {"stated": stated, "sign": sign, "pairs": pairs, "text": text}


def predicted_reach(t0: float, predicted_t_end: float) -> bool:
    """rules S7: predicted-reach = max(T0, predicted T_end) >= 75.0."""
    return max(t0, predicted_t_end) >= OVERHEAT_C


def fit_dict(fit: Fit) -> Dict[str, Any]:
    return dict(fit._asdict())


def q2_analyse(rx: Receiver, alignment: Alignment, fits: Tuple[Fit, Dict[int, Fit]], predict: Callable[..., Any],
               blog: PredictorLog) -> Dict[str, Any]:
    """rules S7. For each joint-valid hold: the joint window, the mean loads x_j, y_j from 6 s in, T0 (first temperature
    reading at or after the window start), T_end (last before its end), H_j (at most 300 s), the real values, the three
    predictions of T_end and their errors (prediction minus real). Method C uses the leave-one-group-out fit for a training
    hold and the all-training fit for a test hold."""
    everything, logo = fits
    points = rx.points
    times = [p.t_ms for p in points]
    jp_by = {p.name: p for p in alignment.phases}
    names = list(HOLD_NAMES) + [p.name for p in alignment.phases if p.kind == "hold" and p.name not in HOLD_NAMES]
    scored = not alignment.misaligned
    reason = "" if scored else "the session is misaligned (%s): Q2 is reported and not scored" % alignment.misaligned_reason
    holds: List[Dict[str, Any]] = []
    for name in names:
        group = group_of(name)
        jp = jp_by.get(name)
        rec: Dict[str, Any] = {
            "name": name, "group": group, "split": "train" if (group is not None and group in TRAIN_GROUPS) else "test",
            "valid": False, "reasons": list(jp.reasons) if jp is not None else ["never started in either log"],
            "j_start_ms": jp.start_ms if jp is not None else None, "j_end_ms": jp.end_ms if jp is not None else None,
            "length_s": jp.length_s if jp is not None else None, "x": None, "y": None, "n_x": 0, "n_y": 0,
            "t0": None, "t0_ms": None, "t_end": None, "t_end_ms": None, "h_s": None, "highest": None, "reached_75": None,
            "t_end_ge_75": None, "pred": {m: None for m in METHODS}, "err": {m: None for m in METHODS},
            "abs_err": {m: None for m in METHODS}, "pred_reach": {m: None for m in METHODS}, "fit_used": None}
        holds.append(rec)
        if not scored or jp is None or not jp.valid:
            continue
        lo, hi = bisect.bisect_left(times, jp.start_ms), bisect.bisect_left(times, jp.end_ms)
        if lo >= hi:
            rec["reasons"].append("no temperature reading in the joint window")
            continue
        i0, i1 = lo, hi - 1
        t0, t_end = points[i0].temp, points[i1].temp
        h_s = min((points[i1].t_ms - points[i0].t_ms) / 1000.0, float(HORIZON_S))
        x, y, n_x, n_y = window_load_means(rx, jp.start_ms, jp.end_ms)
        highest = max(p.temp for p in points[i0:hi])
        rec.update(valid=True, reasons=[], x=x, y=y, n_x=n_x, n_y=n_y, t0=t0, t0_ms=points[i0].t_ms, t_end=t_end,
                   t_end_ms=points[i1].t_ms, h_s=h_s, highest=highest, reached_75=highest >= OVERHEAT_C, t_end_ge_75=t_end >= OVERHEAT_C)
        preds: Dict[str, Optional[float]] = {"A": t0, "B": None, "C": None}
        if i0 >= MIN_HISTORY - 1:
            preds["B"] = predict_value(predict, b_history(points, i0), points[i1].t_ms / 1000.0, blog)
        training = group is not None and group in TRAIN_GROUPS
        fit = logo[group] if training else everything
        rec["fit_used"] = ("leave-one-group-out, group %02d left out" % group) if training else "all training segments"
        if fit.usable and x is not None and y is not None:
            t_ss = fit.a + fit.b * x + fit.d * y
            preds["C"] = t_ss + (t0 - t_ss) * math.exp(-h_s / fit.tau)
        for m in METHODS:
            if preds[m] is not None:
                rec["pred"][m] = preds[m]
                rec["err"][m] = preds[m] - t_end
                rec["abs_err"][m] = abs(preds[m] - t_end)
                rec["pred_reach"][m] = predicted_reach(t0, preds[m])
    used = [h for h in holds if h["valid"]]
    set_members = {"train": [h for h in used if h["split"] == "train"], "test": [h for h in used if h["split"] == "test"], "all": used}
    abs_sets = {s: {m: [h["abs_err"][m] for h in members] for m in METHODS} for s, members in set_members.items()}
    sets_out: Dict[str, Any] = {}
    for s, members in set_members.items():
        errs = {m: [v for v in abs_sets[s][m] if v is not None] for m in METHODS}
        sets_out[s] = {"holds": [h["name"] for h in members], "n": {m: len(errs[m]) for m in METHODS},
                       "mae": {m: (math.fsum(errs[m]) / len(errs[m]) if errs[m] else None) for m in METHODS}}
    return {"scored": scored, "not_scored_reason": reason, "holds": holds, "sets": sets_out, "comparison": compare_methods(abs_sets),
            "memory": memory_relation({h["name"]: h["t_end"] for h in holds}),
            "fits": {"all_training": fit_dict(everything), "logo": {str(g): fit_dict(f) for g, f in sorted(logo.items())}},
            "reached_any": any(h["reached_75"] for h in holds if h["reached_75"] is not None)}


# --------------------------------------------------------------------------
# Rules S8 and S9: descriptives, run problems, the "75 C never reached" branch
# --------------------------------------------------------------------------
def phase_name_at(t_ms: int, intervals: Sequence[Interval]) -> str:
    where, iv = locate(t_ms, intervals)
    if where == "in" and iv is not None:
        return iv.name
    return "before the first phase_start" if where == "before" else "after the end event"


def describe_temps(points: Sequence[Point], intervals: Sequence[Interval]) -> Dict[str, Any]:
    """rules S8: the highest reading, when and in which hold or rest, 75.0 minus it if below 75.0; the readings >= 70.0,
    >= 75.0 and >= 80.0 with the estimated minutes (readings times the median spacing)."""
    if not points:
        return {"highest": None, "median_spacing_s": None, "counts": []}
    top = max(range(len(points)), key=lambda i: (points[i].temp, -i))
    value = points[top].temp
    spacings = [(b.t_ms - a.t_ms) / 1000.0 for a, b in zip(points, points[1:])]
    median = statistics.median(spacings) if spacings else None
    counts = []
    for level in HEAT_LEVELS_C:
        n = sum(1 for p in points if p.temp >= level)
        counts.append({"level": level, "readings": n, "minutes": (n * median / 60.0) if median is not None else None})
    return {"highest": {"value": value, "t_ms": points[top].t_ms, "phase": phase_name_at(points[top].t_ms, intervals),
                        "below_75_by": (OVERHEAT_C - value) if value < OVERHEAT_C else None},
            "median_spacing_s": median, "counts": counts}


def stimulus_facts(log: StimLog) -> Dict[str, Any]:
    """rules S8: the facts read from a stimulus log."""
    start = log.start or {}
    phases = []
    for p in log.phases:
        e = p.end_event or {}
        phases.append({"name": p.name, "status": p.status, "wall_s": e.get("wall_s"),
                       "achieved_total_percent": e.get("achieved_total_percent"), "worker_duty": e.get("worker_duty"),
                       "mem_alloc_wall_s": e.get("mem_alloc_wall_s"), "mem_available_kib_at_start": e.get("mem_available_kib_at_start"),
                       "vmrss_kib_mid": e.get("vmrss_kib_mid")})
    return {"name": log.name, "end_reason": log.end_reason, "phases_completed": log.phases_completed, "end_ms": log.end_ms,
            "n_cpus": start.get("n_cpus"), "n_workers": start.get("n_workers"), "pinned_cpus": start.get("pinned_cpus"),
            "total_s": start.get("total_s"), "warnings": [w.get("message") for w in log.warnings],
            "refused": [{"name": r.get("name"), "reason": r.get("reason")} for r in log.refused], "other_events": log.other,
            "phases": phases}


def run_problems(rx: Receiver, cpu: StimLog, mem: Optional[StimLog], alignment: Alignment) -> List[Dict[str, str]]:
    """rules S8: a gap over 10 s between messages, a thermal-guard stop (80 C), a start gap, a refused mem phase, one
    instance ending before the other, warnings. What this scorer cannot see is listed as not checked."""
    out: List[Dict[str, str]] = []
    for before, after, gap_ms in rx.gaps:
        out.append({"kind": "gap", "text": "a gap of %.3f s between messages seq %d and seq %d (sent_at_ms)" % (gap_ms / 1000.0, before, after)})
    if cpu.end_reason == "thermal-limit":
        out.append({"kind": "thermal_guard", "text": "the CPU instance ended with thermal-limit: the thermal guard stopped it (80 C)"})
    if alignment.misaligned:
        out.append({"kind": "start_gap", "text": "misaligned: %s" % alignment.misaligned_reason})
    for label, log in (("CPU", cpu), ("memory", mem)):
        if log is None:
            continue
        for r in log.refused:
            out.append({"kind": "phase_refused", "text": "the %s instance refused phase %s: %s" % (label, r.get("name"), r.get("reason"))})
        for w in log.warnings:
            out.append({"kind": "warning", "text": "the %s instance logged a warning: %s" % (label, w.get("message"))})
    if mem is not None:
        ends = (cpu.end_reason, mem.end_reason)
        if ends != ("completed", "completed"):
            diff = ((mem.end_ms - cpu.end_ms) / 1000.0) if (cpu.end_ms is not None and mem.end_ms is not None) else None
            out.append({"kind": "instance_ended_before_the_other",
                        "text": "the instances did not both end completed: CPU end reason %s, memory end reason %s%s" % (
                            cpu.end_reason or "no end event", mem.end_reason or "no end event",
                            "; the memory end event is %.3f s after the CPU end event" % diff if diff is not None else "")})
    out.append({"kind": "not_checked", "text": "a throttled value showing under-voltage (0x1 or 0x10000) is read by vcgencmd into the state files, "
                                               "which are not an input of this scorer: not checked here"})
    out.append({"kind": "not_checked", "text": "a dropped connection is seen here only as a gap over 10 s between messages (listed above if any)"})
    return out


THRESHOLD_TEXT = ("The session's data are not used to move the 75 C threshold, to run more holds, or to lower the threshold \"to get an event\" "
                  "(rules S9).")


def never_reached_block(rx: Receiver, descriptives: Dict[str, Any], q1: Dict[str, Any], q2: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """rules S9. None if some reading reached 75.0 C."""
    if any(p.temp >= OVERHEAT_C for p in rx.points):
        return None
    top = descriptives["highest"]
    text = ("No reading reached 75.0 C in this session; the highest was %.3f C (%.3f C below), in %s, with this schedule, this starting "
            "temperature and this room" % (top["value"], top["below_75_by"], top["phase"]))
    q1_text = ("Q1 has no event: hits and misses are 0 for every method and every cell, episodes 0, no lead times. What remains is false "
               "alarms and correct negatives per method, and the highest value any method's forecast reached. Q1 could not test whether a "
               "method warns in time, only whether it stays quiet.")
    false_predictions = [{"hold": h["name"], "method": m} for h in q2["holds"] if h["valid"] for m in METHODS if h["pred_reach"][m]]
    if q2["scored"]:
        q2_text = ("Q2 is still scored for T_end; 'reached 75' is no for every hold, and a method that predicts a reach at some hold has "
                   "made a false prediction there (%d such predictions, listed)." % len(false_predictions))
    else:
        q2_text = "Q2 is not scored (%s); 'reached 75' is not evaluated." % q2["not_scored_reason"]
    return {"text": text, "q1_text": q1_text, "q2_text": q2_text, "threshold_text": THRESHOLD_TEXT,
            "max_forecast": q1["max_forecast"], "false_predictions": false_predictions}


# --------------------------------------------------------------------------
# The ambiguities of the rules, and the reading implemented in each (printed at the top of every run)
# --------------------------------------------------------------------------
AMBIGUITIES = [
    "NUL padding: every NUL byte of a log is removed in memory and counted (not only trailing ones); a line left blank by that, or an "
    "incomplete last line, is a malformed line (exit 2). No original is rewritten; each SHA-256 is of the original bytes.",
    "Receiver log: the rules do not say how to join two sender sessions, so more than one session id, a repeated seq, or a "
    "cpu_temperature_c time that does not strictly increase in seq order is exit 2; a gap in seq is allowed and counted. Gaps are "
    "measured on sent_at_ms (the time axis of the readings is measured_at_ms).",
    "Phase names: a name that is neither hNN_cX_mY nor rest_hNN (NN = 00 to 14) is exit 2, so a rehearsal log is refused. Group = NN.",
    "Start gap (rule 4): the absolute value of s_m - s_c of the first phase is compared with 15 s (a memory instance that started 20 s "
    "BEFORE the CPU instance is also misaligned); a missing memory log, or a first phase absent from either log, is misaligned too.",
    "Joint-valid (rule 3): duration_s is the one in the CPU log's phase_start; a_m is mem_alloc_wall_s of the memory phase_end (0 if null or "
    "absent), converted to ms and rounded to 6 decimals only to remove floating-point noise; lengths are compared after rounding to 9 decimals.",
    "Interrupted instance (rule 6): the interrupted phase is the first phase of the CPU log whose phase_end status is not completed (or that "
    "has no phase_end); a CPU log with no end event counts as not completed; if the end reason is not completed but every started phase "
    "completed, no phase is invalidated.",
    "Loads (rule 5, S7): x_j and y_j are the means of the cpu_utilization readings and of the memory_utilization readings (each over its "
    "own readings) with measured_at_ms in [joint start + 6 s, joint end).",
    "H_j (S7): t(T_end) - t(T0) is capped at 300 s (\"at most 300 s\" read as a cap); T0 and T_end must lie inside the joint window.",
    "Singular fit (S5): exactly singular only - fewer than 3 pairs, loads of the pairs on one line or one point (decided exactly on the "
    "floats), or a zero pivot; a nearly singular matrix is fitted. SSE ties are decided on the computed floating-point SSE, exactly "
    "(the smaller tau wins an exact tie).",
    "Method B: the history is the last 10 real temperature readings (readings that exist, in seq order); an origin or a hold with fewer than "
    "10 has no B forecast; a predict() that raises or returns no finite number gives no forecast and is counted.",
    "Q1 group of an origin: the CPU-log phase containing its time; with no end event the last phase runs to the log's last timestamp. "
    "Test origins = origins in groups 13 and 14; ungrouped origins (before the first phase_start, after the end event) stay in the "
    "training cells and are scored by method C with the all-training fit.",
    "Q1 episodes, lead times and the time-to-onset buckets use every origin (the 10th reading on), scored or not; the last origin before "
    "an onset must itself be within 300 s of it; an origin with no method C forecast is not alarmed, breaks a run of alarms and cannot catch.",
    "Q1 independent episodes of a cell: the number of distinct episodes that contain the first reading >= 75.0 after at least one scored "
    "event origin of the cell.",
    "Q1 time-to-onset: origins strictly before the onset and at most 300 s before it; 300 s itself is in the last bucket.",
    "Q2 comparison: for a pair of methods only the holds where both have a prediction are used (means, majority and counts); the strict "
    "majority is of those holds; a method with no prediction anywhere in a set cannot beat or be beaten there.",
    "Q2 sets: train = joint-valid holds h00-h12, test = joint-valid holds h13-h14, pooled = both; Q2 is not scored at all when the session "
    "is misaligned (Q1 is still scored, and method C is fitted only from joint-valid segments, so it may be 'not fitted').",
    "Memory relation (S7): the five pairs are those of the rules; a pair with a hold that is not joint-valid makes the relation not stated.",
    "--stimulus-mem is optional (the memory instance may refuse to start and leave no log): without it every phase is not joint-valid, the "
    "session is misaligned, Q2 is not scored and method C is not fitted.",
    "Highest reading, minutes: if several readings are equal and highest, the first is the one reported; the phase of a reading is the "
    "CPU-log phase containing its time; minutes = readings x the median spacing of consecutive temperature readings / 60 (an estimate, S8).",
]


# --------------------------------------------------------------------------
# The whole scorer
# --------------------------------------------------------------------------
def _file_facts(path: Any, log: Any) -> Dict[str, Any]:
    return {"name": log.name, "sha256": log.sha256, "bytes": log.size, "nul_bytes": log.nul_bytes}


def check_rules(path: Optional[Any]) -> Dict[str, Any]:
    target = Path(path) if path else ROOT / RULES_FILE
    out = {"name": target.name, "expected": RULES_SHA256, "sha256": None, "readable": True, "matches": False}
    try:
        out["sha256"] = sha256_file(target)
    except InputError:
        out["readable"] = False
        return out
    out["matches"] = out["sha256"] == RULES_SHA256
    return out


def score(receiver: Any, stimulus_cpu: Any, stimulus_mem: Optional[Any] = None, rules: Optional[Any] = None,
          predict: Optional[Callable[..., Any]] = None) -> Dict[str, Any]:
    """Reads the three logs (for reading only) and applies the rules. Returns the whole result as a JSON-serialisable dict."""
    rules_check = check_rules(rules)
    predictor_sha = sha256_file(ROOT / PREDICTOR_FILE)
    rx = load_receiver(receiver)
    cpu = load_stimulus(stimulus_cpu, "cpu stimulus log")
    mem = load_stimulus(stimulus_mem, "memory stimulus log") if stimulus_mem else None
    if not rx.points:
        raise InputError("receiver log %s: no real %s reading" % (rx.name, FEATURE))
    alignment = align(cpu, mem)
    fits = fit_all(training_pairs(rx, alignment))
    predict_fn = predict if predict is not None else load_predictor()
    blog = PredictorLog()
    q1 = q1_analyse(rx, cpu, fits, predict_fn, blog)
    q2 = q2_analyse(rx, alignment, fits, predict_fn, blog)
    intervals = phase_intervals(cpu)
    descriptives = describe_temps(rx.points, intervals)
    return {
        "tool": {"path": "scripts/score_pi_thermal_session.py", "sha256": sha256_file(Path(__file__))},
        "rules": rules_check,
        "predictor": {"path": PREDICTOR_FILE, "sha256": predictor_sha, "expected": PREDICTOR_SHA256, "matches": predictor_sha == PREDICTOR_SHA256,
                      "log": blog.as_dict()},
        "inputs": {"receiver": _file_facts(receiver, rx), "stimulus_cpu": _file_facts(stimulus_cpu, cpu),
                   "stimulus_mem": _file_facts(stimulus_mem, mem) if mem is not None else None},
        "ambiguities": list(AMBIGUITIES),
        "data": {"session_id": rx.session_id, "samples": rx.sample_count, "seq_first": rx.seq_first, "seq_last": rx.seq_last,
                 "missing_seqs": rx.missing_seqs, "status_counts": rx.status_counts, "ignored": rx.ignored, "absent": rx.absent,
                 "unusable": rx.unusable, "readings": len(rx.points), "first_ms": rx.points[0].t_ms, "last_ms": rx.points[-1].t_ms,
                 "gaps": [{"seq_from": a, "seq_to": b, "gap_ms": g} for a, b, g in rx.gaps], "max_gap_ms": rx.max_gap_ms},
        "stimulus": {"cpu": stimulus_facts(cpu), "mem": stimulus_facts(mem) if mem is not None else None},
        "alignment": {"first_phase": alignment.first_phase, "first_gap_s": alignment.first_gap_s, "misaligned": alignment.misaligned,
                      "misaligned_reason": alignment.misaligned_reason, "cpu_interrupted_from": alignment.cpu_interrupted_from,
                      "mem_log_given": alignment.mem_log_given, "cpu_end_reason": alignment.cpu_end_reason,
                      "mem_end_reason": alignment.mem_end_reason, "phases": [dict(p._asdict()) for p in alignment.phases]},
        "q1": q1.summary, "q2": q2, "descriptives": descriptives,
        "reached_75": any(p.temp >= OVERHEAT_C for p in rx.points),
        "never_reached": never_reached_block(rx, descriptives, q1.summary, q2),
        "run_problems": run_problems(rx, cpu, mem, alignment),
    }


# --------------------------------------------------------------------------
# The text report
# --------------------------------------------------------------------------
def _f(x: Any, nd: int = 3) -> str:
    if x is None:
        return "n/a"
    if isinstance(x, bool):
        return str(x)
    if isinstance(x, (int, float)):
        return ("%.*f" % (nd, x))
    return str(x)


def _yn(x: Any) -> str:
    return "n/a" if x is None else ("yes" if x else "no")


def rules_line(rules: Dict[str, Any]) -> str:
    if not rules["readable"]:
        return ("RULES CHECK: WARNING - the rules file %s could not be read; its hash was not checked (this scorer was written against %s); "
                "it runs anyway" % (rules["name"], rules["expected"]))
    if rules["matches"]:
        return "RULES CHECK: MATCHES - %s has SHA-256 %s, the hash this scorer was written against" % (rules["name"], rules["sha256"])
    return ("RULES CHECK: WARNING - DIFFERS - %s has SHA-256 %s but this scorer was written against %s; it runs anyway, and the result is not "
            "the result of the rules as frozen" % (rules["name"], rules["sha256"], rules["expected"]))


def _utc(ms: int) -> str:
    stamp = datetime.datetime(1970, 1, 1, tzinfo=datetime.timezone.utc) + datetime.timedelta(milliseconds=ms)
    return stamp.strftime("%Y-%m-%dT%H:%M:%S.") + "%03dZ" % (ms % 1000)


def render(rep: Dict[str, Any]) -> str:
    out: List[str] = []
    add = out.append
    add(rules_line(rep["rules"]))
    add("Pi thermal session scorer. An observation, not a validation: one Pi, one session, one room, one link. Nothing here explains a number.")
    add("scorer: %s  sha256 %s" % (rep["tool"]["path"], rep["tool"]["sha256"]))
    p = rep["predictor"]
    add("predictor: %s  sha256 %s (%s the %s the rules were written against; imported, unmodified)" % (
        p["path"], p["sha256"], "equals" if p["matches"] else "WARNING: DIFFERS from", p["expected"][:12] + "..."))
    add("")
    add("INPUTS (read for reading only; NUL padding is stripped in memory and counted; each SHA-256 is of the original bytes)")
    for label, key in (("receiver log", "receiver"), ("cpu stimulus log", "stimulus_cpu"), ("memory stimulus log", "stimulus_mem")):
        f = rep["inputs"][key]
        if f is None:
            add("- %s: not given" % label)
        else:
            add("- %s: %s  sha256 %s  bytes %d  NUL bytes stripped: %d" % (label, f["name"], f["sha256"], f["bytes"], f["nul_bytes"]))
    add("")
    add("AMBIGUITIES in the rules (in each the most literal reading was implemented; tests/test_score_pi_thermal_session.py pins them)")
    for n, item in enumerate(rep["ambiguities"], 1):
        add("%2d. %s" % (n, item))
    add("")
    d = rep["data"]
    add("DATA")
    add("- session %s: %d samples, seq %d..%d (%d missing), %d real cpu_temperature_c readings, first %s, last %s" % (
        d["session_id"], d["samples"], d["seq_first"], d["seq_last"], d["missing_seqs"], d["readings"], _utc(d["first_ms"]), _utc(d["last_ms"])))
    add("- samples where a feature is absent: %s; present but not a real reading: %s; records ignored: %s" % (d["absent"], d["unusable"], d["ignored"] or "none"))
    add("- gaps over 10 s between messages: %d (largest %s ms)" % (len(d["gaps"]), d["max_gap_ms"]))
    add("")
    al = rep["alignment"]
    add("ALIGNMENT (rules S4: joint window, joint-valid, start gap)")
    add("- first phase %s, first-phase start gap %s s: %s" % (al["first_phase"], _f(al["first_gap_s"]),
                                                          "MISALIGNED - " + al["misaligned_reason"] if al["misaligned"] else "not misaligned (limit 15 s)"))
    add("- CPU log end reason %s, memory log end reason %s; first interrupted CPU phase: %s" % (al["cpu_end_reason"], al["mem_end_reason"], al["cpu_interrupted_from"] or "none"))
    add("| phase | start gap s | change s | joint window s | joint-valid | reason |")
    add("|---|---:|---:|---:|---|---|")
    for ph in al["phases"]:
        add("| %s | %s | %s | %s | %s | %s |" % (ph["name"], _f(ph["gap_s"]), _f(ph["gap_change_s"]), _f(ph["length_s"]), _yn(ph["valid"]), "; ".join(ph["reasons"])))
    add("")
    q2 = rep["q2"]
    add("FITS of method C (rules S5, A1): T_ss = a + b*cpu + d*mem; T_hat(h) = T_ss + (T_o - T_ss) * exp(-h / tau)")
    f = q2["fits"]["all_training"]
    add("- all-training fit (serves the test origins, the test holds and the ungrouped origins): %s" % (
        "a %s b %s d %s tau %s s, SSE %s over %d pairs%s" % (_f(f["a"], 6), _f(f["b"], 6), _f(f["d"], 6), _f(f["tau"], 0), _f(f["sse"], 6), f["n_pairs"],
                                                      "; tau is at the edge of the grid (%s value)" % f["edge"] if f["edge"] else "")
        if f["usable"] else "not fitted (%s); %d pairs" % (f["reason"], f["n_pairs"])))
    add("- leave-one-group-out fits (each training origin and training hold uses the fit that leaves out its own group):")
    add("| group left out | tau s | a | b | d | pairs | SSE | edge / reason |")
    add("|---:|---:|---:|---:|---:|---:|---:|---|")
    for g, fit in sorted(q2["fits"]["logo"].items(), key=lambda kv: int(kv[0])):
        add("| %02d | %s | %s | %s | %s | %d | %s | %s |" % (int(g), _f(fit["tau"], 0), _f(fit["a"], 4), _f(fit["b"], 5), _f(fit["d"], 5), fit["n_pairs"],
                                                          _f(fit["sse"], 4), fit["edge"] or fit["reason"] or ""))
    add("")
    q1 = rep["q1"]
    o = q1["origins"]
    add("Q1 - FORECAST (rules S6): does a method that sees only the readings so far warn that a reading >= 75.0 C will arrive within 300 s?")
    add("- origins (the 10th reading on): %d, scored (full 300 s lookahead) %d, not scored %d; origins without a load feature (no method C forecast): %d" % (
        o["total"], o["scored"], o["unscored"], o["without_load"]))
    u = q1["ungrouped"]
    add("- ungrouped origins (A1; they stay in the training cells and method C scores them with the all-training fit): before the first phase_start %d "
        "(%d with the full 300 s lookahead), after the end event %d (%d with the full lookahead)" % (
            u["before"]["origins"], u["before"]["full_lookahead"], u["after"]["origins"], u["after"]["full_lookahead"]))
    if q1["test_region_empty"]:
        add("- the test region is EMPTY (h13 never started); the split is not reassigned")
    if q1["cpu_instance_incomplete"]:
        add("- the CPU instance did not complete (A2): the primary cell is reported as it is, empty or partial")
    add("- %s" % q1["training_label"])
    add("- the primary cell is: %s" % q1["primary_cell"])
    for split, view in (("test", "own_below_75"), ("test", "all"), ("training", "own_below_75"), ("training", "all")):
        cell = q1["cells"][split][view]
        title = "%s origins, %s" % ("TEST" if split == "test" else "TRAINING (leave-one-group-out)",
                                    "own reading < 75.0 C" if view == "own_below_75" else "all scored origins")
        add("")
        add("%s%s: origins %d, scored %d, with an event %d, independent episodes %d" % (
            title, " (primary cell)" if (split, view) == ("test", "own_below_75") else "", cell["origins"], cell["scored"], cell["event_origins"], cell["independent_episodes"]))
        add("| method | hits | misses | false alarms | correct negatives | no forecast |")
        add("|---|---:|---:|---:|---:|---:|")
        for m in METHODS:
            c = cell["methods"][m]
            add("| %s %s | %d | %d | %d | %d | %d |" % (m, METHOD_NAMES[m], c["hits"], c["misses"], c["false_alarms"], c["correct_negatives"], c["no_forecast"]))
    add("")
    add("highest value any method's forecast reached (scored origins): " + "; ".join("%s %s" % (m, _f(q1["max_forecast"][m])) for m in METHODS))
    add("independent episodes (rules S2) in the whole session: %d" % len(q1["episodes"]))
    for e in q1["episodes"]:
        add("")
        add("episode %d: onset %s (reading %d), peak %s C at %s, %d readings >= 75.0, started in %s (group hold %s, %s)" % (
            e["number"], _utc(e["onset_ms"]), e["onset_idx"], _f(e["peak"]), _utc(e["peak_ms"]), e["n_readings"], e["phase"] or e["where"], e["hold"] or "none", e["split"]))
        for m in METHODS:
            r = e["methods"][m]
            add("  %s: %s" % (m, ("caught, lead time %s s" % _f(r["lead_s"], 1)) if r["caught"] else "not caught (no lead time)"))
        add("  origins of the 300 s before the onset, alarmed by time to onset:")
        add("  | bucket s | origins | A | B | C | B no forecast | C no forecast |")
        add("  |---|---:|---:|---:|---:|---:|---:|")
        for b in e["buckets"]:
            add("  | %s | %d | %d | %d | %d | %d | %d |" % (b["label"], b["origins"], b["alarmed"]["A"], b["alarmed"]["B"], b["alarmed"]["C"], b["no_forecast"]["B"], b["no_forecast"]["C"]))
    add("")
    add(q1["no_winner_text"])
    add("")
    add("Q2 - WHAT-IF (rules S7): hold-end temperature after 300 s; x and y are the measured means of the same hold (A4: not a free what-if)")
    if not q2["scored"]:
        add("- Q2 is NOT SCORED: %s" % q2["not_scored_reason"])
    add("| hold | split | joint-valid | T0 | T_end | highest | reached 75 | x cpu % | y mem % | H s | A pred / err | B pred / err | C pred / err |")
    add("|---|---|---|---:|---:|---:|---|---:|---:|---:|---|---|---|")
    for h in q2["holds"]:
        cells = ["%s / %s" % (_f(h["pred"][m]), _f(h["err"][m])) for m in METHODS]
        add("| %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
            h["name"], h["split"], _yn(h["valid"]), _f(h["t0"]), _f(h["t_end"]), _f(h["highest"]), _yn(h["reached_75"]), _f(h["x"]), _f(h["y"]),
            _f(h["h_s"], 1), cells[0], cells[1], cells[2]))
    for h in q2["holds"]:
        if not h["valid"]:
            add("  not used: %s: %s" % (h["name"], "; ".join(h["reasons"]) or "not scored"))
    add("predicted reach (max(T0, predicted T_end) >= 75.0): " + "; ".join(
        "%s: %s" % (h["name"], "".join(m for m in METHODS if h["pred_reach"][m])) for h in q2["holds"] if h["valid"] and any(h["pred_reach"][m] for m in METHODS)) if any(
        h["valid"] and any(h["pred_reach"][m] for m in METHODS) for h in q2["holds"]) else "predicted reach (max(T0, predicted T_end) >= 75.0): none")
    add("")
    add("mean absolute errors (C) and number of holds, by set: train = leave-one-out holds h00-h12, test = held-out holds h13-h14, pooled")
    add("| set | holds | MAE A | MAE B | MAE C | n A / B / C |")
    add("|---|---|---:|---:|---:|---|")
    for name in ("train", "test", "all"):
        st = q2["sets"][name]
        add("| %s | %s | %s | %s | %s | %d / %d / %d |" % (name, ",".join(x[:3] for x in st["holds"]) or "none", _f(st["mae"]["A"]), _f(st["mae"]["B"]), _f(st["mae"]["C"]),
                                                          st["n"]["A"], st["n"]["B"], st["n"]["C"]))
    add("")
    add("Decision rules (fixed): at one hold X beats Y if |error of Y| - |error of X| > 0.54 C; over a set X beats Y if the mean absolute error of Y minus "
        "that of X > 0.54 C AND X has the smaller absolute error at a strict majority of the holds; X beats Y overall only if it does in all three sets. "
        "A method wins only if it beats both others overall; otherwise: no clear winner. No confidence interval or significance test is computed.")
    for key, pair in q2["comparison"]["pairs"].items():
        x, y = key.split(">")
        add("- %s beats %s: train %s, test %s, pooled %s -> overall %s%s" % (
            x, y, _yn(pair["train"]["beats"]), _yn(pair["test"]["beats"]), _yn(pair["all"]["beats"]), _yn(pair["overall"]),
            "" if pair["available"] else " (a set has no hold: not available)"))
        for name in ("train", "test", "all"):
            s = pair[name]
            if s["available"]:
                add("    %s: n %d, MAE %s %s vs %s %s, difference %s, %s smaller at %d, %s smaller at %d" % (
                    name, s["n"], x, _f(s["mae_x"]), y, _f(s["mae_y"]), _f(s["diff"]), x, s["x_smaller"], y, s["y_smaller"]))
    add("Q2 winner: %s" % (q2["comparison"]["winner"] or "no clear winner"))
    add("")
    mem = q2["memory"]
    add("MEMORY (rules S7): T_end of the 400 MiB hold minus T_end of the 0 MiB hold, five CPU levels")
    for pr in mem["pairs"]:
        add("- %s minus %s: %s" % (pr["high"], pr["low"], _f(pr["diff"])))
    add("Note: %s." % mem["text"].rstrip("."))
    add("The fitted coefficient d of the all-training fit is %s (printed, not interpreted)." % _f(f["d"], 6))
    add("")
    ds = rep["descriptives"]
    add("DESCRIPTIVES (rules S8)")
    hi = ds["highest"]
    add("- highest reading of the session: %s C at %s, in %s%s" % (_f(hi["value"]), _utc(hi["t_ms"]), hi["phase"],
                                                                 "; 75.0 minus it = %s C" % _f(hi["below_75_by"]) if hi["below_75_by"] is not None else ""))
    add("- readings >= 70.0 / 75.0 / 80.0 C (estimated minutes = readings x median spacing %s s): %s" % (
        _f(ds["median_spacing_s"], 1), "; ".join("%d (%s min)" % (c["readings"], _f(c["minutes"], 2)) for c in ds["counts"])))
    for label, key in (("CPU", "cpu"), ("memory", "mem")):
        sf = rep["stimulus"][key]
        if sf is None:
            add("- %s instance: no log given" % label)
            continue
        add("- %s instance %s: end reason %s, phases completed %s, n_cpus %s, n_workers %s, pinned_cpus %s; warnings %s; refused phases %s" % (
            label, sf["name"], sf["end_reason"], sf["phases_completed"], sf["n_cpus"], sf["n_workers"], sf["pinned_cpus"], sf["warnings"] or "none", sf["refused"] or "none"))
        add("  | phase | status | wall s | achieved_total_percent | worker_duty min..max | mem_alloc_wall_s | mem_available_kib_at_start | vmrss_kib_mid |")
        add("  |---|---|---:|---:|---|---:|---:|---:|")
        for ph in sf["phases"]:
            duty = ph["worker_duty"]
            add("  | %s | %s | %s | %s | %s | %s | %s | %s |" % (
                ph["name"], ph["status"], _f(ph["wall_s"]), _f(ph["achieved_total_percent"]),
                ("%s..%s" % (_f(min(duty), 4), _f(max(duty), 4))) if isinstance(duty, list) and duty else "n/a",
                _f(ph["mem_alloc_wall_s"]), ph["mem_available_kib_at_start"] if ph["mem_available_kib_at_start"] is not None else "n/a",
                ph["vmrss_kib_mid"] if ph["vmrss_kib_mid"] is not None else "n/a"))
    add("")
    nr = rep["never_reached"]
    add("DID THE PI REACH 75 C? (rules S9)")
    if nr is None:
        add("- yes: %d episode(s) of readings >= 75.0 C (listed under Q1); the highest reading was %s C" % (len(q1["episodes"]), _f(hi["value"])))
    else:
        add("- " + nr["text"])
        add("- " + nr["q1_text"])
        add("- " + nr["q2_text"])
        for fp in nr["false_predictions"]:
            add("  false prediction: method %s predicts a reach at %s, which did not reach 75.0" % (fp["method"], fp["hold"]))
        add("- " + nr["threshold_text"])
    add("")
    add("RUN PROBLEMS (rules S8)")
    for pr in rep["run_problems"]:
        add("- [%s] %s" % (pr["kind"], pr["text"]))
    add("")
    add("NOT CLAIMED (rules S11): no cause (not the heat sink, case, ambient temperature, power supply, clock speed, throttling, nor the room); nothing about "
        "another Pi, room, link or day, or the twin's accuracy; nothing about memory held (resident) unless the test above passes; no steady-state temperature; "
        "no validation of method C (a hypothesis scored on at most 15 holds and a few episodes); no significance test or confidence interval. "
        "Nothing predicted is written to the twin.")
    return "\n".join(out)


# --------------------------------------------------------------------------
# Command line
# --------------------------------------------------------------------------
def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="score_pi_thermal_session", description="Read-only scorer of the Pi thermal session "
                                "(notes/PI_THERMAL_RULES_2026-10-31.md, amendments A1 to A6).")
    p.add_argument("--receiver", required=True, help="receiver log (JSONL) of the session")
    p.add_argument("--stimulus-cpu", required=True, help="stimulus log (JSONL) of the CPU instance (the _2 log if the idle start was restarted)")
    p.add_argument("--stimulus-mem", help="stimulus log (JSONL) of the memory instance; without it Q2 is not scored")
    p.add_argument("--rules", help="the rules note; its SHA-256 is checked and a difference is a warning (default: %s in the repository)" % RULES_FILE)
    p.add_argument("--json", dest="json_out", help="also write the full result here; created exclusively, never overwritten")
    return p


def _check_out_path(raw: Optional[str]) -> Optional[Path]:
    if raw is None:
        return None
    path = Path(raw)
    if path.exists():
        raise InputError("the --json file exists and will not be overwritten: %s" % path.name)
    if "_pi_runs" in path.resolve().parts:
        raise InputError("the scorer never writes under a _pi_runs directory")
    if not path.resolve().parent.is_dir():
        raise InputError("the directory of the --json file does not exist: %s" % path.name)
    return path


def _emit(text: str, stream: Any) -> None:
    """print() that cannot crash on a terminal whose encoding lacks a character of the text."""
    try:
        print(text, file=stream)
    except UnicodeEncodeError:
        encoding = getattr(stream, "encoding", None) or "ascii"
        print(text.encode(encoding, "replace").decode(encoding), file=stream)


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        out_path = _check_out_path(args.json_out)
        report = score(args.receiver, args.stimulus_cpu, args.stimulus_mem, args.rules)
        text = render(report)
        if out_path is not None:
            try:
                with open(out_path, "x", encoding="utf-8") as handle:
                    json.dump(report, handle, indent=2, sort_keys=True)
            except FileExistsError:
                raise InputError("the --json file exists and will not be overwritten: %s" % out_path.name)
            except OSError as exc:
                raise InputError("the --json file cannot be created: %s (%s)" % (out_path.name, type(exc).__name__))
    except InputError as exc:
        _emit("ERROR " + str(exc), sys.stderr)
        return 2
    _emit(text, sys.stdout)
    return 0


if __name__ == "__main__":
    sys.exit(main())
