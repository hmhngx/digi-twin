#!/usr/bin/env python3
"""
Read-only backtest of simple forecasts of the Pi's real readings, for Pi prediction run 1. Standard library plus
twin/predictor.py (imported, unmodified). No network, no subprocess.

    python -I -B scripts/backtest_pi_prediction.py --receiver notes/_pi_runs/receiver_<UTC>.jsonl \
        --stimulus notes/_pi_runs/stimulus_<name>.jsonl --out-json notes/_pi_prediction_<name>.json [--label NAME]

IMPLEMENTS notes/PI_PREDICTION_RULES_2026-10-29.md (cited as "rules line N") and nothing else. The rules are fixed:
this file never changes them, and tests/test_backtest_pi_prediction.py checks each constant below against the text of
the rules file. Forecasts are scored ONLY against later REAL readings. Nothing here writes to the twin, Ditto, Influx
or Grafana; the only repo module imported is twin.predictor.

WRITES. Nothing, except the optional --out-json file, which is created exclusively (an existing file is refused) and
never under a directory called _pi_runs. Input files are opened for reading only.

LOG FORMATS (read from the code that writes them, and from the key names of the logs, not from any number in them):
  receiver log   "sample" records: session_id, seq, status, sent_at_ms (Pi clock), received_at_ms (receiver clock),
                 measurements {name: {value, measured_at_ms[, window_ms]}}   [scripts/score_pi_session1.py:24-25].
                 "start" and "probe_served" records are ignored (counted).
  stimulus log   "phase_start" and "phase_end" records with name and t_epoch_ms (Pi clock)   [pi/stimulus.py:45-60]

IMPLEMENTATION CHOICES where the rules are silent (the results note repeats them, written before the first run):
  1. Time axis: measurements[feature].measured_at_ms, the Pi clock, one per reading. Not received_at_ms (the laptop's
     clock). sent_at_ms (also the Pi clock, one per message) is used only to find gaps between messages.
  2. The history at an origin includes the origin's own reading (the forecast is issued when it arrives); targets are
     strictly later. The first origin of a feature is its 10th real reading.
  3. "Real reading" = the measurement exists, its value is a finite number and measured_at_ms is an integer. The last
     10 real readings of a feature skip messages where it is missing.
  4. Method 3 gets those same 10 readings as [(seconds, {feature: value})] and now = the target's time in seconds, one
     call per (origin, target) pair, node id a fixed string; a second call with the other clamp set's node id is only
     compared. Seconds, because twin/predictor.py works in seconds (its window floor is 1.0).
  5. Horizon = target_ms - origin_ms (integers). Buckets [0,15) [15,30) [30,60) [60,120) in seconds and [120,240]
     closed at 240 s; horizon 0 and negative horizons are never scored; later than 240 s is not scored.
  6. All "sample" records of the single session are used whatever their status; a repeated or missing seq stops the run.
  7. A gap is the difference of sent_at_ms between consecutive messages; listed when strictly above 5 s.
  8. Boundaries are the t_epoch_ms of every phase_start and phase_end record (not of the log's start and end records).
     A transition origin is within 30 s inclusive of the nearest boundary. A pair belongs to its origin's half.
  9. The "beats" test is applied to each view separately (that view's first half, second half and pooled origins).
     The rules name "the all-origins view" for the third comparison; for view (a) it is that, for view (b) the pooled
     transition origins.
 10. A difference of two MAEs is rounded to 9 decimals; A has the lower MAE only if B - A is above 0 and at least the
     margin (0.54 for cpu_temperature_c, 0 for the other features, where equal MAEs beat nothing). An empty cell
     (n = 0) cannot beat or be beaten.
 11. MAE = fsum of the absolute errors of all pooled pairs / their number. Not a mean of per-origin means.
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
from pathlib import Path
from typing import Any, Callable, Dict, List, NamedTuple, Optional, Sequence, Tuple

ROOT = Path(__file__).resolve().parents[1]

# --------------------------------------------------------------------------
# The rules, as constants. Do not change them to fit data.
# --------------------------------------------------------------------------
RULES_FILE = "notes/PI_PREDICTION_RULES_2026-10-29.md"
PREDICTOR_FILE = "twin/predictor.py"
FAILURE_DETECTOR_FILE = "twin/failure_detector.py"
HEADLINE = "cpu_temperature_c"                                    # rules line 8
FEATURES = (HEADLINE, "cpu_utilization", "memory_utilization")    # rules line 8; cpu_frequency_khz is not scored
PERCENT_FEATURES = ("cpu_utilization", "memory_utilization")      # physical range 0-100, only to count forecasts outside it
METHODS = ("hold_last", "window_mean", "predictor")               # rules lines 11-13
WINDOW = 10                                                       # rules lines 12 and 15
MAX_HORIZON_MS = 240_000                                          # rules line 15
BUCKET_EDGES_MS = (15_000, 30_000, 60_000, 120_000)               # rules line 15; implementation choice 5
BUCKET_LABELS = ("0-15", "15-30", "30-60", "60-120", "120-240")
BOUNDARY_WINDOW_MS = 30_000                                       # rules line 17
HALF_PHASE = "cpu25_r2"                                           # rules line 19
TIE_MARGIN = {HEADLINE: 0.54}                                     # rules line 21; no margin is defined for the others
GAP_REPORT_MS = 5_000                                             # listed gaps (the brief); implementation choice 7
GAP_PROBLEM_MS = 10_000                                           # rules line 25: a gap over 10 s is a run problem
VIEWS = ("all_origins", "transition_origins")                     # rules line 17: (a) and (b)
HALVES = ("first_half", "second_half", "all")
NODE_ID = "backtest:pi"                                           # selects twin.predictor's noise-node clamp set
ALT_NODE_ID = "backtest:node_0"                                   # ends in ":node_0": selects the real-host clamp set
ROUND_PLACES = 9
VIEW_LABELS = {"all_origins": "all origins",
               "transition_origins": "only origins within %d s before or after a phase boundary (inclusive)"
                                     % (BOUNDARY_WINDOW_MS // 1000)}
HALF_LABELS = {"first_half": "first half", "second_half": "second half", "all": "all"}
INT_BOUND = 2 ** 63


class InputError(Exception):
    """An input file or argument is not acceptable. The message names the file and, where there is one, the line."""


class Reading(NamedTuple):
    t_ms: int        # Pi clock: measurements[feature].measured_at_ms
    value: float


class Pair(NamedTuple):
    origin_ms: int
    target_ms: int
    horizon_ms: int
    bucket: int
    hold_last: float                  # absolute errors; predictor is None where method 3 gave no usable value
    window_mean: float
    predictor: Optional[float]


class Score(NamedTuple):
    origins_ms: List[int]
    pairs: List[Pair]


# --------------------------------------------------------------------------
# Buckets, halves, boundaries
# --------------------------------------------------------------------------
def bucket_index(horizon_ms: int) -> Optional[int]:
    """Index of the horizon bucket: [0,15) [15,30) [30,60) [60,120) s and [120,240] s. None = not scored."""
    if horizon_ms <= 0 or horizon_ms > MAX_HORIZON_MS:
        return None
    return bisect.bisect_right(BUCKET_EDGES_MS, horizon_ms)


def half_of(origin_ms: int, split_ms: int) -> str:
    """First half = origins before the start of phase cpu25_r2; second half = from that start on (rules line 19)."""
    return "first_half" if origin_ms < split_ms else "second_half"


def in_transition_window(origin_ms: int, boundaries_ms: Sequence[int]) -> bool:
    """True if the origin is within BOUNDARY_WINDOW_MS (inclusive) of the nearest boundary. boundaries_ms is sorted."""
    i = bisect.bisect_left(boundaries_ms, origin_ms)
    near = []
    if i < len(boundaries_ms):
        near.append(boundaries_ms[i] - origin_ms)
    if i > 0:
        near.append(origin_ms - boundaries_ms[i - 1])
    return bool(near) and min(near) <= BOUNDARY_WINDOW_MS


# --------------------------------------------------------------------------
# Method 3: twin.predictor.predict, used as it is
# --------------------------------------------------------------------------
class PredictorLog:
    """What twin.predictor.predict did with the Pi feature names (rules line 13: if it cannot handle them, that is a
    result). calls = pairs for which predict() was called (with NODE_ID); each also gets one call with ALT_NODE_ID,
    which is only compared. key_sets counts the keys of the dict returned to the NODE_ID call."""

    def __init__(self) -> None:
        self.calls = 0
        self.exceptions = 0
        self.first_exception: Optional[str] = None
        self.missing = 0              # the returned dict had no value for the feature
        self.nonfinite = 0            # the value was not a finite number
        self.below_0 = 0              # percent features only: forecasts outside the physical range 0-100
        self.above_100 = 0
        self.node_id_mismatch = 0     # the two node ids gave different values
        self.key_sets: Dict[str, int] = {}
        self.example: Optional[Dict[str, Any]] = None

    def as_dict(self) -> Dict[str, Any]:
        return {"calls": self.calls, "exceptions": self.exceptions, "first_exception": self.first_exception,
                "missing": self.missing, "nonfinite": self.nonfinite, "below_0": self.below_0, "above_100": self.above_100,
                "node_id_mismatch": self.node_id_mismatch, "key_sets": dict(self.key_sets), "example": self.example}


def load_predictor_module() -> Any:
    """twin.predictor as it is. Importing it runs twin/__init__.py (one comment line) and imports math."""
    sys.path.insert(0, str(ROOT))
    from twin import predictor
    return predictor


def load_predictor() -> Callable[..., Dict[str, float]]:
    return load_predictor_module().predict


def _call_predictor(predict: Callable[..., Any], history: list, now_s: float, feature: str, log: PredictorLog,
                    origin_ms: int, target_ms: int) -> Optional[float]:
    log.calls += 1
    try:
        out = predict(history, now_s, NODE_ID)
        alt = predict(history, now_s, ALT_NODE_ID)
    except Exception as exc:   # whatever it does is the result: counted and reported, never fixed
        log.exceptions += 1
        if log.first_exception is None:
            log.first_exception = "%s: %s" % (type(exc).__name__, exc)
        return None
    keys = ",".join(sorted(out)) if isinstance(out, dict) else "<%s>" % type(out).__name__
    log.key_sets[keys] = log.key_sets.get(keys, 0) + 1
    if log.example is None:
        log.example = {"feature": feature, "origin_ms": origin_ms, "target_ms": target_ms,
                       "returned": dict(out) if isinstance(out, dict) else repr(out)}
    value = out.get(feature) if isinstance(out, dict) else None
    if value is None:
        log.missing += 1
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        log.nonfinite += 1
        return None
    if not isinstance(alt, dict) or alt.get(feature) != value:
        log.node_id_mismatch += 1
    if feature in PERCENT_FEATURES:
        if value < 0:
            log.below_0 += 1
        if value > 100:
            log.above_100 += 1
    return float(value)


# --------------------------------------------------------------------------
# Scoring
# --------------------------------------------------------------------------
def score_series(series: Sequence[Reading], feature: str, predict: Optional[Callable[..., Any]] = None,
                 log: Optional[PredictorLog] = None) -> Score:
    """Every real reading is a forecast origin once WINDOW real readings exist (rules line 15). The forecast is compared
    only with real readings that arrive LATER, up to 240 s ahead. Error = absolute difference."""
    log = PredictorLog() if log is None else log
    origins: List[int] = []
    pairs: List[Pair] = []
    count = len(series)
    for i in range(WINDOW - 1, count):
        origin = series[i]
        window = series[i - WINDOW + 1:i + 1]
        hold = window[-1].value
        mean = math.fsum(r.value for r in window) / WINDOW
        history = [(r.t_ms / 1000.0, {feature: r.value}) for r in window] if predict is not None else []
        origins.append(origin.t_ms)
        for j in range(i + 1, count):
            horizon = series[j].t_ms - origin.t_ms
            if horizon > MAX_HORIZON_MS:
                break
            bucket = bucket_index(horizon)
            if bucket is None:
                continue
            actual = series[j].value
            forecast = None
            if predict is not None:
                forecast = _call_predictor(predict, history, series[j].t_ms / 1000.0, feature, log, origin.t_ms, series[j].t_ms)
            pairs.append(Pair(origin.t_ms, series[j].t_ms, horizon, bucket, abs(hold - actual), abs(mean - actual),
                              None if forecast is None else abs(forecast - actual)))
    return Score(origins, pairs)


def aggregate(score: Score, split_ms: Optional[int], boundaries_ms: Optional[Sequence[int]]) -> Dict[str, Any]:
    """{"origins": {view: {half: count}}, "cells": {view: {half: {bucket: {method: {"n", "mae"}}}}}}. Without a
    split there is only the pooled half "all"; without boundaries there is only the view "all_origins"."""
    views = VIEWS if boundaries_ms is not None else VIEWS[:1]
    halves = HALVES if split_ms is not None else HALVES[2:]
    where: Dict[int, Tuple[Optional[str], bool]] = {}
    origins = {view: {half: 0 for half in halves} for view in views}
    for origin in score.origins_ms:
        half = half_of(origin, split_ms) if split_ms is not None else None
        near = in_transition_window(origin, boundaries_ms) if boundaries_ms is not None else False
        where[origin] = (half, near)
        for view in views:
            if view == "all_origins" or near:
                if half is not None:
                    origins[view][half] += 1
                origins[view]["all"] += 1
    errors: Dict[Tuple[str, str, int, str], List[float]] = {}
    for p in score.pairs:
        half, near = where[p.origin_ms]
        for view in views:
            if view == "transition_origins" and not near:
                continue
            for method in METHODS:
                err = getattr(p, method)
                if err is not None:
                    errors.setdefault((view, half or "all", p.bucket, method), []).append(err)
    cells: Dict[str, Any] = {}
    for view in views:
        cells[view] = {}
        for half in halves:
            cells[view][half] = {}
            for bucket, label in enumerate(BUCKET_LABELS):
                cells[view][half][label] = {}
                for method in METHODS:
                    if half == "all" and split_ms is not None:
                        errs = errors.get((view, "first_half", bucket, method), []) + errors.get((view, "second_half", bucket, method), [])
                    else:
                        errs = errors.get((view, half, bucket, method), [])
                    cells[view][half][label][method] = {"n": len(errs), "mae": math.fsum(errs) / len(errs) if errs else None}
    return {"origins": origins, "cells": cells}


# --------------------------------------------------------------------------
# "Beats", ties, winners (rules line 21)
# --------------------------------------------------------------------------
def tie_margin(feature: str) -> float:
    """0.54 C for the temperature (one sensor step); the rules define none for the other features, so zero."""
    return TIE_MARGIN.get(feature, 0.0)


def beats(mae_a: Optional[float], mae_b: Optional[float], margin: float) -> bool:
    """A has the lower MAE: B - A (rounded to 9 decimals) is above 0 and not smaller than the margin. A difference
    smaller than the margin is a tie. An empty cell cannot beat or be beaten."""
    if mae_a is None or mae_b is None:
        return False
    gap = round(mae_b - mae_a, ROUND_PLACES)
    return gap > 0 and gap >= margin


def compare_methods(maes: Dict[str, Dict[str, Optional[float]]], margin: float) -> Dict[str, Any]:
    """maes[method][half] for half in first_half, second_half, all. A beats B only if A has the lower MAE in both halves
    and overall; the winner of a bucket is the method that beats BOTH others, else None ("no clear winner")."""
    pairwise: Dict[str, Dict[str, bool]] = {}
    for a in METHODS:
        for b in METHODS:
            if a != b:
                flags = {half: beats(maes[a].get(half), maes[b].get(half), margin) for half in HALVES}
                pairwise["%s>%s" % (a, b)] = dict(flags, beats=all(flags.values()))
    winner = None
    for a in METHODS:
        if all(pairwise["%s>%s" % (a, b)]["beats"] for b in METHODS if b != a):
            winner = a
    return {"pairwise": pairwise, "winner": winner}


# --------------------------------------------------------------------------
# Strict readers
# --------------------------------------------------------------------------
def _is_int(x: Any) -> bool:
    return isinstance(x, int) and not isinstance(x, bool) and -INT_BOUND < x < INT_BOUND


def _is_num(x: Any) -> bool:
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        return False
    return -INT_BOUND < x < INT_BOUND if isinstance(x, int) else math.isfinite(x)


def _reject_constant(name: str) -> Any:
    raise ValueError("non-finite number " + name)


def read_jsonl(path: Any, label: str) -> List[Tuple[int, Dict[str, Any]]]:
    """[(line number, object)]. A blank line, invalid UTF-8, invalid JSON or a non-object is an InputError naming the
    line. The file is opened for reading only."""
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
        except (ValueError, RecursionError) as exc:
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


def sha256_file(path: Any) -> str:
    try:
        return hashlib.sha256(Path(path).read_bytes()).hexdigest()
    except OSError as exc:
        raise InputError("%s: cannot be read (%s)" % (Path(path).name, type(exc).__name__))


def utc_text(ms: int) -> str:
    stamp = datetime.datetime(1970, 1, 1, tzinfo=datetime.timezone.utc) + datetime.timedelta(milliseconds=ms)
    return stamp.strftime("%Y-%m-%dT%H:%M:%S.") + "%03dZ" % (ms % 1000)


# --------------------------------------------------------------------------
# Receiver log
# --------------------------------------------------------------------------
class Run(NamedTuple):
    session_id: str
    sample_count: int
    seq_first: int
    seq_last: int
    status_counts: Dict[str, int]
    sent_first_ms: int
    sent_last_ms: int
    series: Dict[str, List[Reading]]
    absent: Dict[str, List[int]]          # seq of messages where the feature is not in "measurements"
    unusable: Dict[str, List[int]]        # seq of messages where it is there but its value or time cannot be used
    gaps: List[Tuple[int, int, int]]      # (seq before, seq after, gap in ms of sent_at_ms), strictly above GAP_REPORT_MS
    max_sent_gap_ms: int
    ignored: Dict[str, int]               # records that are not "sample", by type


def _reading(entry: Any) -> Optional[Reading]:
    if not isinstance(entry, dict):
        return None
    if not _is_int(entry.get("measured_at_ms")) or not _is_num(entry.get("value")):
        return None
    return Reading(entry["measured_at_ms"], float(entry["value"]))


def load_run(path: Any) -> Run:
    name = Path(path).name
    ignored: Dict[str, int] = {}
    samples: List[Tuple[int, str, str, int, Dict[str, Any]]] = []     # (seq, session, status, sent_at_ms, measurements)
    for number, rec in read_jsonl(path, "receiver log"):
        if rec.get("type") != "sample":
            kind = rec.get("type") if isinstance(rec.get("type"), str) else "?"
            ignored[kind] = ignored.get(kind, 0) + 1
            continue
        where = "receiver log %s line %d" % (name, number)
        session = rec.get("session_id")
        if not isinstance(session, str) or not session:
            raise InputError("%s: 'session_id' is missing or not a non-empty string" % where)
        status = rec.get("status")
        if not isinstance(status, str):
            raise InputError("%s: 'status' is missing or not a string" % where)
        measurements = rec.get("measurements")
        if not isinstance(measurements, dict):
            raise InputError("%s: 'measurements' is missing or not an object" % where)
        samples.append((_need_int(rec, "seq", where), session, status, _need_int(rec, "sent_at_ms", where), measurements))
    if not samples:
        raise InputError("receiver log %s: no sample record" % name)
    sessions = {s[1] for s in samples}
    if len(sessions) != 1:
        raise InputError("receiver log %s holds %d sessions; exactly one is required (it is not guessed)" % (name, len(sessions)))
    seqs = sorted(s[0] for s in samples)
    repeated = sorted({q for q, nxt in zip(seqs, seqs[1:]) if q == nxt})
    if repeated:
        raise InputError("receiver log %s: repeated seq, first %s" % (name, repeated[:5]))
    missing = sorted(set(range(seqs[0], seqs[-1] + 1)) - set(seqs))
    if missing:
        raise InputError("receiver log %s: seq is not contiguous, %d missing, first %s" % (name, len(missing), missing[:5]))
    samples.sort(key=lambda s: s[0])
    gaps: List[Tuple[int, int, int]] = []
    max_gap = 0
    for before, after in zip(samples, samples[1:]):
        gap = after[3] - before[3]
        if gap < 0:
            raise InputError("receiver log %s: sent_at_ms goes backwards between seq %d and %d" % (name, before[0], after[0]))
        max_gap = max(max_gap, gap)
        if gap > GAP_REPORT_MS:
            gaps.append((before[0], after[0], gap))
    series: Dict[str, List[Reading]] = {f: [] for f in FEATURES}
    absent: Dict[str, List[int]] = {f: [] for f in FEATURES}
    unusable: Dict[str, List[int]] = {f: [] for f in FEATURES}
    for seq, _, _, _, measurements in samples:
        for feature in FEATURES:
            if feature not in measurements:
                absent[feature].append(seq)
                continue
            reading = _reading(measurements[feature])
            if reading is None:
                unusable[feature].append(seq)
                continue
            if series[feature] and reading.t_ms <= series[feature][-1].t_ms:
                raise InputError("receiver log %s: %s measured_at_ms is not strictly increasing at seq %d"
                                 % (name, feature, seq))
            series[feature].append(reading)
    status_counts: Dict[str, int] = {}
    for s in samples:
        status_counts[s[2]] = status_counts.get(s[2], 0) + 1
    return Run(next(iter(sessions)), len(samples), seqs[0], seqs[-1], status_counts, samples[0][3], samples[-1][3],
               series, absent, unusable, gaps, max_gap, ignored)


# --------------------------------------------------------------------------
# Stimulus log
# --------------------------------------------------------------------------
class Stimulus(NamedTuple):
    boundaries_ms: List[int]              # sorted t_epoch_ms of every phase_start and phase_end
    split_ms: int                         # t_epoch_ms of the phase_start named HALF_PHASE
    phase_starts: int
    phase_ends: int
    end_statuses: Dict[str, int]
    end_reason: Optional[str]
    phases_completed: Optional[int]
    seed: Any
    total_s: Any
    n_workers: Any
    n_cpus: Any
    pinned_cpus: Any
    first_phase_start_ms: int
    last_phase_end_ms: int
    other_events: Dict[str, int]          # warning, phase_refused, ... by type


def load_stimulus(path: Any) -> Stimulus:
    name = Path(path).name
    boundaries: List[int] = []
    starts: List[Tuple[str, int]] = []
    ends: List[int] = []
    statuses: Dict[str, int] = {}
    other: Dict[str, int] = {}
    first: Dict[str, Any] = {}
    last: Dict[str, Any] = {}
    for number, rec in read_jsonl(path, "stimulus log"):
        where = "stimulus log %s line %d" % (name, number)
        kind = rec.get("type")
        if kind in ("phase_start", "phase_end"):
            at = _need_int(rec, "t_epoch_ms", where)
            if not isinstance(rec.get("name"), str):
                raise InputError("%s: 'name' is missing or not a string" % where)
            boundaries.append(at)
            if kind == "phase_start":
                starts.append((rec["name"], at))
            else:
                ends.append(at)
                status = str(rec.get("status"))
                statuses[status] = statuses.get(status, 0) + 1
        elif kind == "start":
            first = rec
        elif kind == "end":
            last = rec
        else:
            key = kind if isinstance(kind, str) else "?"
            other[key] = other.get(key, 0) + 1
    split = [at for phase, at in starts if phase == HALF_PHASE]
    if len(split) != 1:
        raise InputError("stimulus log %s: %d phase_start records named %s, exactly one is required" % (name, len(split), HALF_PHASE))
    if not starts or not ends:
        raise InputError("stimulus log %s: no phase_start or no phase_end record" % name)
    return Stimulus(sorted(boundaries), split[0], len(starts), len(ends), statuses, last.get("reason"),
                    last.get("phases_completed"), first.get("seed"), first.get("total_s"), first.get("n_workers"),
                    first.get("n_cpus"), first.get("pinned_cpus"), min(at for _, at in starts), max(ends), other)


# --------------------------------------------------------------------------
# Small facts
# --------------------------------------------------------------------------
HISTORY_WINDOW_RE = re.compile(r"^HISTORY_WINDOW\s*=\s*(\d+)", re.MULTILINE)


def read_history_window(text: str) -> Tuple[int, int]:
    """(value, 1-based line) of the HISTORY_WINDOW assignment in the source text of twin/failure_detector.py, found by
    regex; that module is not imported (rules line 12 and the brief)."""
    match = HISTORY_WINDOW_RE.search(text)
    if match is None:
        raise InputError("%s: no line starting with HISTORY_WINDOW = <integer>" % FAILURE_DETECTOR_FILE)
    return int(match.group(1)), text.count("\n", 0, match.start()) + 1


def sensor_step(values: Sequence[float]) -> Dict[str, Any]:
    """Median gap between consecutive DISTINCT sorted values: a sanity check of the 0.54 C constant, not a rule."""
    distinct = sorted(set(values))
    gaps = [b - a for a, b in zip(distinct, distinct[1:])]
    return {"distinct": len(distinct), "median_gap": statistics.median(gaps) if gaps else None,
            "min_gap": min(gaps) if gaps else None, "max_gap": max(gaps) if gaps else None}


def _spacing(series: Sequence[Reading]) -> Dict[str, Any]:
    diffs = [b.t_ms - a.t_ms for a, b in zip(series, series[1:])]
    return {"min": min(diffs), "median": statistics.median(diffs), "max": max(diffs)} if diffs else {"min": None, "median": None, "max": None}


# --------------------------------------------------------------------------
# The report
# --------------------------------------------------------------------------
def build_data(run: Run) -> Dict[str, Any]:
    features: Dict[str, Any] = {}
    for feature in FEATURES:
        series = run.series[feature]
        values = [r.value for r in series]
        features[feature] = {
            "readings": len(series),
            "first_ms": series[0].t_ms if series else None, "last_ms": series[-1].t_ms if series else None,
            "first_value": values[0] if values else None, "last_value": values[-1] if values else None,
            "min": min(values) if values else None, "max": max(values) if values else None,
            "spacing_ms": _spacing(series)}
    return {
        "session_id": run.session_id, "sample_count": run.sample_count, "seq_first": run.seq_first, "seq_last": run.seq_last,
        "seq_contiguous": True,       # load_run stops otherwise
        "status_counts": run.status_counts, "ignored_records": run.ignored,
        "first_sample_sent_ms": run.sent_first_ms, "last_sample_sent_ms": run.sent_last_ms,
        "first_sample_sent_utc": utc_text(run.sent_first_ms), "last_sample_sent_utc": utc_text(run.sent_last_ms),
        "span_s": (run.sent_last_ms - run.sent_first_ms) / 1000.0,
        "time_axis": "measurements[<feature>].measured_at_ms (the Pi clock)",
        "features": features,
        "excluded": {f: {"absent": len(run.absent[f]), "absent_seqs": run.absent[f][:20],
                         "unusable": len(run.unusable[f]), "unusable_seqs": run.unusable[f][:20]} for f in FEATURES},
        "gaps_over_5s": [{"seq_from": a, "seq_to": b, "gap_ms": g} for a, b, g in run.gaps],
        "gaps_over_10s": sum(1 for _, _, g in run.gaps if g > GAP_PROBLEM_MS),
        "max_sent_gap_ms": run.max_sent_gap_ms,
    }


def build_stimulus(stim: Stimulus, run: Run) -> Dict[str, Any]:
    first_sample_ms = run.series[HEADLINE][0].t_ms if run.series[HEADLINE] else run.sent_first_ms
    last_sample_ms = run.series[HEADLINE][-1].t_ms if run.series[HEADLINE] else run.sent_last_ms
    return {
        "phase_starts": stim.phase_starts, "phase_ends": stim.phase_ends, "phase_end_statuses": stim.end_statuses,
        "end_reason": stim.end_reason, "phases_completed": stim.phases_completed, "seed": stim.seed, "total_s": stim.total_s,
        "n_workers": stim.n_workers, "n_cpus": stim.n_cpus, "pinned_cpus": stim.pinned_cpus, "other_events": stim.other_events,
        "boundaries": len(stim.boundaries_ms), "split_phase": HALF_PHASE, "split_ms": stim.split_ms, "split_utc": utc_text(stim.split_ms),
        "split_after_first_reading_s": (stim.split_ms - first_sample_ms) / 1000.0,
        "first_phase_start_ms": stim.first_phase_start_ms, "last_phase_end_ms": stim.last_phase_end_ms,
        "first_phase_start_after_first_reading_s": (stim.first_phase_start_ms - first_sample_ms) / 1000.0,
        "last_reading_after_last_phase_end_s": (last_sample_ms - stim.last_phase_end_ms) / 1000.0,
    }


def analyse(run: Run, stim: Optional[Stimulus], predict: Callable[..., Any]) -> Dict[str, Any]:
    split = stim.split_ms if stim is not None else None
    boundaries = stim.boundaries_ms if stim is not None else None
    results: Dict[str, Any] = {}
    for feature in FEATURES:
        log = PredictorLog()
        score = score_series(run.series[feature], feature, predict, log)
        agg = aggregate(score, split, boundaries)
        margin = tie_margin(feature)
        res: Dict[str, Any] = {
            "tie_margin": margin,
            "tie_rule": ("a difference smaller than %g C is a tie (rules line 21)" % margin if feature == HEADLINE
                         else "secondary; no tie rule defined; zero margin applied"),
            "origins": agg["origins"], "pairs_scored": len(score.pairs), "cells": agg["cells"],
            "predictor_log": log.as_dict()}
        if split is not None:
            res["comparison"] = {
                view: {label: compare_methods({m: {h: agg["cells"][view][h][label][m]["mae"] for h in HALVES} for m in METHODS}, margin)
                       for label in BUCKET_LABELS}
                for view in agg["cells"]}
        results[feature] = res
    return results


def build_report(run: Run, stim: Optional[Stimulus], predictor_module: Any, meta: Dict[str, Any]) -> Dict[str, Any]:
    clamp_keys = sorted(set(getattr(predictor_module, "HOST_NODE_CLAMPS", {})) | set(getattr(predictor_module, "NOISE_NODE_CLAMPS", {})))
    report = dict(meta)
    report["constants"] = {
        "features": list(FEATURES), "methods": list(METHODS), "window": WINDOW, "max_horizon_ms": MAX_HORIZON_MS,
        "bucket_labels": list(BUCKET_LABELS), "bucket_edges_ms": list(BUCKET_EDGES_MS), "boundary_window_ms": BOUNDARY_WINDOW_MS,
        "half_phase": HALF_PHASE, "tie_margin": TIE_MARGIN, "gap_report_ms": GAP_REPORT_MS, "gap_problem_ms": GAP_PROBLEM_MS}
    report["data"] = build_data(run)
    report["stimulus"] = build_stimulus(stim, run) if stim is not None else None
    report["sensor_step"] = sensor_step([r.value for r in run.series[HEADLINE]])
    report["results"] = analyse(run, stim, predictor_module.predict)
    report["predictor"] = {"source": PREDICTOR_FILE, "clamp_keys": clamp_keys,
                           "pi_features_with_a_clamp": [f for f in FEATURES if f in clamp_keys],
                           "node_ids_compared": [NODE_ID, ALT_NODE_ID]}
    return report


# --------------------------------------------------------------------------
# Text report (Markdown)
# --------------------------------------------------------------------------
def _mae(x: Optional[float]) -> str:
    return "n/a" if x is None else "%.3f" % x


def _v(x: Any) -> str:
    return "none" if x is None else ("%.3f" % x).rstrip("0").rstrip(".") if isinstance(x, float) else str(x)


def _counts(counts: Dict[str, int]) -> str:
    return ", ".join("%s %d" % (key, counts[key]) for key in sorted(counts)) or "none"


def _render_feature(feature: str, res: Dict[str, Any]) -> List[str]:
    out: List[str] = []
    if feature == HEADLINE:
        out.append("### %s (HEADLINE; tie margin %g C)" % (feature, res["tie_margin"]))
    else:
        out.append("### %s (%s)" % (feature, res["tie_rule"]))
    out.append("pairs scored (all origins, all buckets): %d" % res["pairs_scored"])
    for view, cells in res["cells"].items():
        halves = list(cells)
        out.append("")
        out.append("#### view: %s" % VIEW_LABELS[view])
        out.append("origins: " + "; ".join("%s %d" % (HALF_LABELS[h], res["origins"][view][h]) for h in halves))
        out.append("")
        comparison = res.get("comparison", {}).get(view)
        header = ["bucket (s ahead)", "method"]
        for h in halves:
            header += ["%s MAE" % HALF_LABELS[h], "n"]
        out.append("| " + " | ".join(header + ["decision"]) + " |")
        out.append("|---|---|" + "---:|---:|" * len(halves) + "---|")
        for label in BUCKET_LABELS:
            if comparison is None:
                decision = "not available (no stimulus log)"
            elif comparison[label]["winner"] is None:
                decision = "no clear winner"
            else:
                decision = "winner: %s" % comparison[label]["winner"]
            for k, method in enumerate(METHODS):
                row = [label if k == 0 else "", method]
                for h in halves:
                    cell = cells[h][label][method]
                    row += [_mae(cell["mae"]), str(cell["n"])]
                out.append("| " + " | ".join(row + [decision if k == 0 else ""]) + " |")
        if comparison is not None:
            out.append("")
            out.append("Pairs where A beats B (lower MAE by at least the margin in the first half, the second half and overall):")
            for label in BUCKET_LABELS:
                held = [key for key, flags in comparison[label]["pairwise"].items() if flags["beats"]]
                out.append("- %s s: %s" % (label, ", ".join(held) if held else "none"))
    return out


def render_report(rep: Dict[str, Any]) -> str:
    out: List[str] = []
    add = out.append
    data, stim = rep["data"], rep["stimulus"]
    add("# Pi prediction backtest (read-only; forecasts are scored only against later real readings)")
    if rep.get("label"):
        add("label: %s" % rep["label"])
    add("")
    add("## Rules and code")
    add("- rules: %s  sha256 %s" % (rep["rules"]["path"], rep["rules"]["sha256"]))
    add("- tool: %s  sha256 %s" % (rep["tool"]["path"], rep["tool"]["sha256"]))
    for path, sha in rep["code"].items():
        add("- code: %s  sha256 %s (%s)" % (path, sha, "imported, unmodified" if path == PREDICTOR_FILE else "read by regex, not imported"))
    hw = rep["history_window"]
    add("- HISTORY_WINDOW = %d (%s line %d); the rules' window is %d" % (hw["value"], FAILURE_DETECTOR_FILE, hw["line"], WINDOW))
    add("- receiver log: %s  sha256 %s" % (rep["inputs"]["receiver"]["name"], rep["inputs"]["receiver"]["sha256"]))
    if rep["inputs"]["stimulus"] is not None:
        add("- stimulus log: %s  sha256 %s" % (rep["inputs"]["stimulus"]["name"], rep["inputs"]["stimulus"]["sha256"]))
    else:
        add("- stimulus log: none given")
    add("")
    add("## Data")
    add("- session id: %s (one session; asserted)" % data["session_id"])
    add("- sample records: %d (status: %s); records ignored: %s" % (data["sample_count"], _counts(data["status_counts"]), _counts(data["ignored_records"])))
    add("- seq %d..%d, contiguous (asserted: none missing, none repeated)" % (data["seq_first"], data["seq_last"]))
    add("- first sample sent_at_ms %d (%s); last %d (%s); span %s s" % (
        data["first_sample_sent_ms"], data["first_sample_sent_utc"], data["last_sample_sent_ms"], data["last_sample_sent_utc"], _v(data["span_s"])))
    add("- time axis: %s. It is the Pi's own timestamp of each reading (age at send = sent_at_ms - measured_at_ms, "
        "scripts/analyze_pi_run.py:164-167), so it carries no transport delay and not the laptop's arrival time "
        "(received_at_ms); sent_at_ms is used only for message gaps." % data["time_axis"])
    add("- cpu_frequency_khz is not scored (rules line 8)")
    add("")
    add("| feature | real readings | first reading (UTC) | last reading (UTC) | spacing ms min / median / max | value first / last / min / max |")
    add("|---|---:|---|---|---|---|")
    for feature in FEATURES:
        f = data["features"][feature]
        if f["readings"]:
            add("| %s | %d | %s | %s | %s / %s / %s | %s / %s / %s / %s |" % (
                feature, f["readings"], utc_text(f["first_ms"]), utc_text(f["last_ms"]), _v(f["spacing_ms"]["min"]),
                _v(f["spacing_ms"]["median"]), _v(f["spacing_ms"]["max"]), _v(f["first_value"]), _v(f["last_value"]), _v(f["min"]), _v(f["max"])))
        else:
            add("| %s | 0 | | | | |" % feature)
    add("")
    add("Excluded samples (a sample with no usable reading of a feature is left out of that feature only):")
    for feature in FEATURES:
        e = data["excluded"][feature]
        add("- %s: %d absent (seq %s), %d unusable (seq %s)" % (feature, e["absent"], e["absent_seqs"] or "none", e["unusable"], e["unusable_seqs"] or "none"))
    if data["gaps_over_5s"]:
        add("Gaps above %d s between messages (sent_at_ms): %d" % (GAP_REPORT_MS // 1000, len(data["gaps_over_5s"])))
        for g in data["gaps_over_5s"]:
            add("- between seq %d and %d: %s ms" % (g["seq_from"], g["seq_to"], g["gap_ms"]))
    else:
        add("Gaps above %d s between messages (sent_at_ms): none; the largest gap is %d ms" % (GAP_REPORT_MS // 1000, data["max_sent_gap_ms"]))
    add("Gaps above %d s (a run problem, rules line 25): %d" % (GAP_PROBLEM_MS // 1000, data["gaps_over_10s"]))
    step = rep["sensor_step"]
    add("Temperature sensor step, a sanity check and not a rule: median gap between consecutive distinct sorted values = %s C "
        "(min %s, max %s, %d distinct values); the tie constant in the rules is %g C" % (
            _v(step["median_gap"]), _v(step["min_gap"]), _v(step["max_gap"]), step["distinct"], TIE_MARGIN[HEADLINE]))
    add("")
    add("## Stimulus")
    if stim is None:
        add("No stimulus log given: the halves and the transition view are not available.")
    else:
        add("- phase_start records %d, phase_end records %d (status: %s); end reason %s; phases completed %s" % (
            stim["phase_starts"], stim["phase_ends"], _counts(stim["phase_end_statuses"]), stim["end_reason"], stim["phases_completed"]))
        add("- seed %s, total_s %s, workers %s, cpus %s, pinned %s; warning / refused records: %s" % (
            stim["seed"], stim["total_s"], stim["n_workers"], stim["n_cpus"], stim["pinned_cpus"], _counts(stim["other_events"])))
        add("- boundaries (every phase_start and phase_end time): %d" % stim["boundaries"])
        add("- half split: phase_start of %s at %d (%s), %s s after the first reading of %s" % (
            stim["split_phase"], stim["split_ms"], stim["split_utc"], _v(stim["split_after_first_reading_s"]), HEADLINE))
        add("- first phase_start %s s after the first reading; the last reading is %s s after the last phase_end" % (
            _v(stim["first_phase_start_after_first_reading_s"]), _v(stim["last_reading_after_last_phase_end_s"])))
    add("")
    add("## Results")
    add("Note: overlapping windows are not independent, so n is not a sample size for any confidence claim.")
    if stim is None:
        add("First half, second half and the transition view: not available (no stimulus log). Winners need both halves: not available.")
    for feature in FEATURES:
        add("")
        out.extend(_render_feature(feature, rep["results"][feature]))
    add("")
    add("## Predictor (method 3: %s, imported, unmodified)" % PREDICTOR_FILE)
    pr = rep["predictor"]
    add("- clamp tables in the predictor are keyed: %s; Pi features with a clamp: %s" % (", ".join(pr["clamp_keys"]), ", ".join(pr["pi_features_with_a_clamp"]) or "none"))
    add("- every call is repeated with a second node id (%s and %s, the two clamp sets); differences are counted below" % tuple(pr["node_ids_compared"]))
    for feature in FEATURES:
        log = rep["results"][feature]["predictor_log"]
        line = "- %s: %d calls, %d exceptions%s, %d returned no value for the feature, %d non-finite, %d node-id differences, returned keys %s" % (
            feature, log["calls"], log["exceptions"], " (first: %s)" % log["first_exception"] if log["first_exception"] else "",
            log["missing"], log["nonfinite"], log["node_id_mismatch"], log["key_sets"] or "none")
        if feature in PERCENT_FEATURES:
            line += "; forecasts below 0: %d, above 100: %d" % (log["below_0"], log["above_100"])
        add(line)
        if log["example"] is not None:
            ex = log["example"]
            add("  first call: origin %d, target %d, returned %s" % (ex["origin_ms"], ex["target_ms"], ex["returned"]))
    return "\n".join(out)


# --------------------------------------------------------------------------
# Command line
# --------------------------------------------------------------------------
def open_new(path: Any):
    """Create the file; raises FileExistsError instead of overwriting."""
    return open(path, "x", encoding="utf-8")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="backtest_pi_prediction", description="Read-only backtest of forecasts of the Pi's real "
                                "readings against later real readings (notes/PI_PREDICTION_RULES_2026-10-29.md).")
    p.add_argument("--receiver", required=True, help="receiver log (JSONL) of one session")
    p.add_argument("--stimulus", help="stimulus log (JSONL) of the same run; without it the halves and the transition view are not available")
    p.add_argument("--out-json", help="write the full result here; created exclusively, never overwritten")
    p.add_argument("--label", help="free text copied into the report")
    return p


def _check_out_path(raw: Optional[str]) -> Optional[Path]:
    if raw is None:
        return None
    path = Path(raw)
    if path.exists():
        raise InputError("the --out-json file exists and will not be overwritten: %s" % path.name)
    if "_pi_runs" in path.resolve().parts:
        raise InputError("the tool never writes under a _pi_runs directory")
    if not path.resolve().parent.is_dir():
        raise InputError("the directory of the --out-json file does not exist: %s" % path.name)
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
        out_path = _check_out_path(args.out_json)
        detector_text = (ROOT / FAILURE_DETECTOR_FILE).read_text(encoding="utf-8") if (ROOT / FAILURE_DETECTOR_FILE).is_file() else ""
        history_window, history_line = read_history_window(detector_text)
        if history_window != WINDOW:
            raise InputError("%s keeps HISTORY_WINDOW = %d real samples but the rules use %d" % (FAILURE_DETECTOR_FILE, history_window, WINDOW))
        meta: Dict[str, Any] = {
            "tool": {"path": "scripts/backtest_pi_prediction.py", "sha256": sha256_file(Path(__file__))},
            "label": args.label,
            "rules": {"path": RULES_FILE, "sha256": sha256_file(ROOT / RULES_FILE)},
            "code": {PREDICTOR_FILE: sha256_file(ROOT / PREDICTOR_FILE), FAILURE_DETECTOR_FILE: sha256_file(ROOT / FAILURE_DETECTOR_FILE)},
            "history_window": {"value": history_window, "line": history_line, "source": FAILURE_DETECTOR_FILE},
            "inputs": {"receiver": {"name": Path(args.receiver).name, "sha256": sha256_file(args.receiver)},
                       "stimulus": ({"name": Path(args.stimulus).name, "sha256": sha256_file(args.stimulus)} if args.stimulus else None)}}
        run = load_run(args.receiver)
        stim = load_stimulus(args.stimulus) if args.stimulus else None
        report = build_report(run, stim, load_predictor_module(), meta)
        text = render_report(report)
        if out_path is not None:
            try:
                with open_new(out_path) as handle:
                    json.dump(report, handle, indent=2)
            except FileExistsError:
                raise InputError("the --out-json file exists and will not be overwritten: %s" % out_path.name)
            except OSError as exc:
                raise InputError("the --out-json file cannot be created: %s (%s)" % (out_path.name, type(exc).__name__))
    except InputError as exc:
        _emit("ERROR " + str(exc), sys.stderr)
        return 2
    _emit(text, sys.stdout)
    return 0


if __name__ == "__main__":
    sys.exit(main())
