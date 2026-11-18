#!/usr/bin/env python3
"""
RUNNER of the offline Pi twin query benchmark. It runs EXACTLY the queries registered in
notes/PI_TWIN_QUERY_BENCHMARK_DESIGN_2026-11-17.md, once, and writes ONE new report (markdown and JSON). Standard library only. No
network, no subprocess, no Pi, no Ditto, no Grafana. It tunes nothing: there is no option for a model, a parameter, a window, a
threshold, a limit or a horizon, and every number that decides something is a constant of this file written from the note.

    python -I -B scripts/run_pi_twin_benchmark.py --out-md notes/PI_TWIN_QUERY_BENCHMARK_RESULTS_2026-11-17.md \
        --out-json notes/PI_TWIN_QUERY_BENCHMARK_RESULTS_2026-11-17.json --test

STATUS: EXPLORATORY. NOT VALIDATED. Every score is an offline comparison with recorded data of one board; it is not a forecast.
v1 candidate C1 is in-sample on all of DEV; v0 is in-sample on run 1 only; the per-app baseline is exact on the Monday
single-application rows by construction. No power is measured on a Pi 3 B+.

WHAT IT READS (all opened for reading only, hashed before and after, never changed): the design note, the model files, the
profiles, the coverage files, the query tool, the ask tool, the trial analyzer (each pinned by SHA-256 of the file with CRLF
replaced by LF), the four DEV logs of the runs folder (pinned), and, ONLY with --test and only after the DEV part is finished,
the Saturday logger and event files (not pinned; their hashes are recorded when they are opened). Any other name of the Saturday
set given as a DEV input, or --logger/--events without --test, is refused (exit 3) before anything is read.

WHAT IT WRITES. Only --out-md and --out-json, each created with open(path, "x"): an existing file is refused, a folder called
_pi_runs or _formula is refused, and so is an output that is also an input.

EXIT CODES. 0 done (the outcome may be NOT SATISFACTORY: that is a valid result); 2 bad input or arguments; 3 a refusal (a pinned
file differs, or the Saturday files without --test).
"""
from __future__ import annotations

import argparse
import bisect
import hashlib
import importlib.util
import json
import math
import re
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, NamedTuple, Optional, Sequence, Tuple

ROOT = Path(__file__).resolve().parents[1]

# --------------------------------------------------------------------------
# Constants fixed by the design note. Do not change them to fit data.
# --------------------------------------------------------------------------
FORMAT = 1
STATUS_LINE = "EXPLORATORY. NOT VALIDATED."
LIMITS = (52.0, 55.0, 60.0, 65.0, 70.0, 75.0, 80.0)                      # section 2.3
HORIZONS_MONDAY = (60, 120, 300)
HORIZONS_RUN1 = (30, 60, 90)
HORIZONS_TEST = (60, 120, 300)
UNK_HORIZON, UNK_LIMIT = 300, 75.0
MARGIN_C = 0.54                                                          # the project's margin
STEP_C = 0.538                                                           # the sensor step
DECISION_SPAN_C = 5.0                                                    # section 2.4
GAP_LIMIT_MS = 9000                                                      # section 3 (insufficient)
END_TOLERANCE_MS = 1500                                                  # section 3 (the end reading)
MEMORY_SKIP_MS = 6000                                                    # section 3 (memory level)
OFFSET_MS = 60000                                                        # profiles and idle references start 60 s after a phase start
PRE_WINDOW_MS = 60000                                                    # TEST background: the trial's own pre-window
NEAR_IDLE_CPU_PCT = 5.0                                                  # section 6
ROUND = 9                                                                # float-fuzz guard, as in the fit tool
N1_MAE_C = 1.076                                                         # section 7: 2 sensor steps
N2_WORST_C = 2.69                                                        # 5 sensor steps
N3_BIAS_C = 0.54
M2_WORST_PP = 2.0
V2_MAX_FALSE_ALARM = 0.10
V3_MAX_ABSTAIN = 0.20
MIN_DECISION_EACH = 5
MIN_DECISION_ALL = 10
MIN_POINTS = 10
MEM_LIMIT_DEFAULT = 100.0 - (200.0 / 905.04296875) * 100.0
CRITERIA_ORDER = ("V1", "V2", "V3", "N1", "N2", "N3", "N4", "M1", "M2")
MODEL_ORDER = ("hold_last", "v0", "v1", "baseline")
CANDIDATES = ("v0", "v1")
PROTECTED_DIRS = ("_pi_runs", "_formula")
HOLDOUT_NAMES = ("smoke_1.jsonl", "thu_logger.jsonl", "thu_events.jsonl")
HOLDOUT_PREFIX = "PI_PROC_TRIALS_REPORT_2026-11-15"
WORDING = "followed by a rise of X C relative to the pre-window in these trials on this board"

V_FITS = "FITS IN MEMORY"
V_NOFIT = "MAY NOT FIT IN MEMORY (would leave less than 200 MiB)"
V_HOT = "OVERHEATING PREDICTED"
V_CANNOT = "CANNOT TELL"
V_OK = "NO OVERHEATING PREDICTED (inside the range of the data)"
V_NO_PROFILE = "NO PROFILE"
R_RANGE = "outside the range of the data"
R_HOLD = "longer than any hold seen at this load"

FILES = {"design_note": "notes/PI_TWIN_QUERY_BENCHMARK_DESIGN_2026-11-17.md", "v0": "notes/PI_MODEL_V0_FROZEN_2026-11-08.json",
         "v1": "notes/PI_MODEL_V1_CANDIDATE_2026-11-14.json", "profiles": "notes/PI_APPS_PROFILES_2026-11-09.json",
         "ask_coverage": "notes/PI_ASK_COVERAGE_2026-11-08.json", "coverage_extra": "notes/PI_APPS_COVERAGE_EXTRA_2026-11-09.json",
         "query_coverage": "notes/PI_QUERY_COVERAGE_2026-11-17.json", "ask_tool": "scripts/ask_pi_twin.py",
         "query_tool": "scripts/query_pi_twin.py", "analyzer": "scripts/analyze_pi_proc_trials.py"}
RUN_FILES = {"run1_receiver": "receiver_20261030T051323Z.jsonl", "run1_phases": "stimulus_pred1.jsonl",
             "monday_receiver": "receiver_20261110T030822Z.jsonl", "monday_phases": "apps_session_2.jsonl"}
TEST_FILES = {"logger": "thu_logger.jsonl", "events": "thu_events.jsonl"}

# SHA-256 of each file with CRLF replaced by LF, as checked on 2026-11-17 (design note section 11).
PINS = {
    "design_note": "c2314bfd7bff46093cee5521d66511fce676ff0dda07226d1a9dbe1522d10e67",
    "v0": "d0e9890dd93e8a3d2a839e17349589bbef30bcc663d4d2534639e54578f200ce",
    "v1": "fbda9d6900f70b35b11ab4720ae02eaf6f55b13ce82ada4f9dda27a161cfd7bd",
    "profiles": "a4b47055301790e60a44f940d2702c5d96f292ccf6c02df3aa0e3a0d48751a44",
    "ask_coverage": "0edbb940981ce248333f3a9d4dab731e05c5ccd48345d3c40e5083877e0087b3",
    "coverage_extra": "96002b8cc17417b5a3bcbf7d4a00bdf015a7841a27a8959b36d71ffbf5a6232a",
    "query_coverage": "35473f6033947e5fd646fdf476b7202e0fe5a73e32079f5beeef833eb998c1d4",
    "ask_tool": "fa08ffd48e480c8e9d522121811a65baa154a049ee83a2e48d7a0420f03bf145",
    "query_tool": "7756ca76eb631febdc082ce1b1e7e9b40fe7ca181d249bbb595825d25167b7fd",
    "analyzer": "e5b86fb0994931387118f10fd1393df6bb7502e8ce42461f2e2e25f6183d5e5f",
    "run1_receiver": "80542581cbc3ff3f621c8df9861c24d6a213cab699f1304fd23da077989e4104",
    "run1_phases": "feaea8fbe9d2805e4b57121eeb40db73ecfb6d09ec8afeb403ca301ae3278386",
    "monday_receiver": "bee5ec9d6a6ffb2f231151473365ead30a95197f8e04c7e721382f03c20ebdc0",
    "monday_phases": "eec7a6aab6343fc5a978f38d59ff893fb0e16fc645f7672a82e99fe12a10dc95",
}

# The registered Monday rows: (row, source phase, applications that must have run, the name given to the tool).
MONDAY_ROWS = (
    ("MON0", "idle_baseline", [], None),
    ("MON1", "A1_alone", ["A1"], "ffmpeg"),
    ("MON2", "A2_alone", ["A2"], "xz"),
    ("MON3", "A3_alone", ["A3"], "memory holder"),
    ("MON4", "A4_alone", ["A4"], "hash loop"),
    ("MON5", "full_load", ["burn4"], "4-core busy loop"),
    ("MON6", "A1_A2", ["A1", "A2"], "ffmpeg+xz"),
    ("MON7", "A1_A2_A3", ["A1", "A2", "A3"], "ffmpeg+xz+memory holder"),
    ("MON8", "A1_A2_A3_A4", ["A1", "A2", "A3", "A4"], "ffmpeg+xz+memory holder+hash loop"),
)
BASELINE_SOURCES = {"A1": "A1_alone", "A2": "A2_alone", "A3": "A3_alone", "A4": "A4_alone", "burn4": "full_load", "none": "idle_baseline"}
UNKNOWN_NAMES = ("browser", "word processor", "grafana")
IDLE_MONDAY, IDLE_RUN1 = "idle_baseline", "idle_start"


class InputError(Exception):
    """An input file or argument is not acceptable (messages name files by their base name only)."""


class HoldoutError(Exception):
    """A refusal that has to do with the Saturday set or a pinned file (exit 3)."""


class PinError(HoldoutError):
    """A pinned file is not the pinned one."""


# --------------------------------------------------------------------------
# Files
# --------------------------------------------------------------------------
def _is_num(x: Any) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _is_int(x: Any) -> bool:
    return isinstance(x, int) and not isinstance(x, bool)


def sha256_lf(path: Any) -> str:
    with open(path, "rb") as handle:
        data = handle.read()
    return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()


def sha256_raw(path: Any) -> str:
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def refuse_holdout(path: Any) -> None:
    name = Path(path).name
    if name in HOLDOUT_NAMES or name.startswith(HOLDOUT_PREFIX):
        raise HoldoutError("%s belongs to the Saturday trial set and may not be used as a DEV input" % name)


def read_jsonl(path: Any) -> Tuple[List[Dict[str, Any]], int]:
    try:
        with open(path, "rb") as handle:
            raw = handle.read()
    except OSError as exc:
        raise InputError("%s: cannot be read (%s)" % (Path(path).name, type(exc).__name__))
    records: List[Dict[str, Any]] = []
    bad = 0
    for line in raw.split(b"\n"):
        line = line.strip()
        if not line:
            continue
        try:
            rec = json.loads(line.decode("utf-8"), parse_constant=lambda name: (_ for _ in ()).throw(ValueError(name)))
        except (UnicodeDecodeError, ValueError):
            bad += 1
            continue
        if isinstance(rec, dict):
            records.append(rec)
        else:
            bad += 1
    return records, bad


Rows = List[Tuple[int, float]]


def _series(pairs: List[Tuple[int, float]]) -> Rows:
    pairs.sort(key=lambda r: r[0])
    out: Rows = []
    for t, v in pairs:
        if out and t <= out[-1][0]:
            continue
        out.append((t, v))
    return out


def load_receiver(path: Any) -> Dict[str, Rows]:
    records, _bad = read_jsonl(path)
    got: Dict[str, List[Tuple[int, float]]] = {"temp": [], "cpu": [], "mem": []}
    names = {"temp": "cpu_temperature_c", "cpu": "cpu_utilization", "mem": "memory_utilization"}
    for rec in records:
        if rec.get("type") != "sample" or not isinstance(rec.get("measurements"), dict):
            continue
        for key, feature in names.items():
            e = rec["measurements"].get(feature)
            if isinstance(e, dict) and _is_num(e.get("value")) and _is_int(e.get("measured_at_ms")):
                got[key].append((e["measured_at_ms"], float(e["value"])))
    return {k: _series(v) for k, v in got.items()}


def load_logger(records: Sequence[Mapping[str, Any]]) -> Dict[str, Rows]:
    got: Dict[str, List[Tuple[int, float]]] = {"temp": [], "cpu": [], "mem": []}
    names = {"temp": "temp_c", "cpu": "cpu_pct", "mem": "mem_pct"}
    for rec in records:
        if rec.get("type") != "sample" or not _is_int(rec.get("t_epoch_ms")):
            continue
        for key, field in names.items():
            if _is_num(rec.get(field)):
                got[key].append((rec["t_epoch_ms"], float(rec[field])))
    return {k: _series(v) for k, v in got.items()}


class Phase(NamedTuple):
    index: int
    name: str
    kind: str
    level: Any
    apps: List[str]
    duration_s: float
    start_ms: int
    stop_ms: int


def load_phases(path: Any) -> List[Phase]:
    records, _bad = read_jsonl(path)
    starts: Dict[int, Mapping[str, Any]] = {}
    ends: Dict[int, Mapping[str, Any]] = {}
    for rec in records:
        if rec.get("type") == "phase_start" and _is_int(rec.get("index")) and _is_int(rec.get("t_epoch_ms")):
            starts[rec["index"]] = rec
        elif rec.get("type") == "phase_end" and _is_int(rec.get("index")):
            ends[rec["index"]] = rec
    out: List[Phase] = []
    for idx in sorted(starts):
        s = starts[idx]
        dur = s.get("duration_s")
        if not _is_num(dur) or not isinstance(s.get("name"), str):
            raise InputError("%s: phase %d has no name or duration" % (Path(path).name, idx))
        stop = ends.get(idx, {}).get("stop_requested_t_epoch_ms")
        stop_ms = stop if _is_int(stop) else s["t_epoch_ms"] + int(round(dur * 1000))
        apps = s.get("apps") if isinstance(s.get("apps"), list) else []
        out.append(Phase(idx, s["name"], str(s.get("kind")), s.get("level"), [str(a) for a in apps], float(dur), s["t_epoch_ms"], stop_ms))
    if not out:
        raise InputError("%s: no phases" % Path(path).name)
    return out


# --------------------------------------------------------------------------
# Ground truth (design note section 3)
# --------------------------------------------------------------------------
def last_at_or_before(rows: Sequence[Tuple[int, float]], t_ms: int) -> Optional[Tuple[int, float]]:
    times = [r[0] for r in rows]
    i = bisect.bisect_right(times, t_ms)
    return rows[i - 1] if i else None


class Truth(NamedTuple):
    t0_c: Optional[float]
    t0_ms: Optional[int]
    age_s: Optional[float]
    a_c: Optional[float]
    e_c: Optional[float]
    e_ms: Optional[int]
    insufficient: bool
    why: str
    m_act: Optional[float]
    n_window: int


def ground_truth(temp: Sequence[Tuple[int, float]], mem: Sequence[Tuple[int, float]], t_ms: int, horizon_s: float) -> Truth:
    end_ms = t_ms + int(round(horizon_s * 1000))
    start = last_at_or_before(temp, t_ms)
    if start is None:
        return Truth(None, None, None, None, None, None, True, "no temperature reading at or before the start", None, 0)
    window = [r for r in temp if t_ms <= r[0] <= end_ms]
    a_c = max([start[1]] + [r[1] for r in window])
    near = [r for r in temp if abs(r[0] - end_ms) <= END_TOLERANCE_MS]
    end = min(near, key=lambda r: (abs(r[0] - end_ms), r[0])) if near else None
    insufficient, why = False, ""
    if len(window) < 2:
        insufficient, why = True, "fewer than two readings inside the window"
    else:
        for (t1, _), (t2, _) in zip(window, window[1:]):
            if t2 - t1 > GAP_LIMIT_MS:
                insufficient, why = True, "a gap of %.3f s between readings inside the window" % ((t2 - t1) / 1000.0)
                break
    mem_window = [v for t, v in mem if t_ms + MEMORY_SKIP_MS <= t <= end_ms]
    return Truth(start[1], start[0], (t_ms - start[0]) / 1000.0, a_c, None if end is None else end[1], None if end is None else end[0],
                 insufficient, why, max(mem_window) if mem_window else None, len(window))


def idle_reference(cpu: Sequence[Tuple[int, float]], mem: Sequence[Tuple[int, float]], start_ms: int, stop_ms: int,
                   half_open: bool = False, from_ms: Optional[int] = None) -> Tuple[Optional[float], Optional[float], int]:
    lo = start_ms + OFFSET_MS if from_ms is None else from_ms
    def inside(t: int) -> bool:
        return lo <= t < stop_ms if half_open else lo <= t <= stop_ms
    c = [v for t, v in cpu if inside(t)]
    m = [v for t, v in mem if inside(t)]
    return (math.fsum(c) / len(c) if c else None, math.fsum(m) / len(m) if m else None, len(c))


# --------------------------------------------------------------------------
# Cells and metrics (sections 2.4, 6, 7)
# --------------------------------------------------------------------------
def error(pred: float, actual: float) -> float:
    return pred - actual


def classify_cell(t0_c: float, a_c: float, limit_c: float) -> Dict[str, Any]:
    if round(t0_c, ROUND) >= round(limit_c, ROUND):
        return {"category": "trivial", "decision": False}
    d = round(a_c - limit_c, ROUND)
    if abs(d) <= MARGIN_C:
        return {"category": "borderline", "decision": False}
    category = "EXCEEDS" if d > 0 else "STAYS BELOW"
    return {"category": category, "decision": abs(d) <= DECISION_SPAN_C}


def cell_outcome(verdict: Optional[str], status: str, category: Optional[str]) -> Optional[str]:
    if category in ("trivial", "borderline"):
        return None
    if status == "stale":
        return "STALE"
    if status == "no_profile":
        return "NO PROFILE"
    if status == "no_baseline":
        return "NO BASELINE"
    if verdict == V_CANNOT:
        return "CANNOT TELL"
    if verdict == V_HOT:
        return "CORRECT" if category == "EXCEEDS" else "FALSE ALARM"
    if verdict == V_OK:
        return "CORRECT" if category == "STAYS BELOW" else "MISS"
    return None


def numeric_metrics(errors: Sequence[float]) -> Dict[str, Any]:
    if not errors:
        return {"n": 0, "mae": None, "worst": None, "bias": None}
    n = len(errors)
    return {"n": n, "mae": math.fsum(abs(e) for e in errors) / n, "worst": max(abs(e) for e in errors), "bias": math.fsum(errors) / n}


def _le(value: float, bound: float) -> bool:
    return round(value, ROUND) <= bound


def evaluate_criteria(points: Sequence[Mapping[str, Any]], cells: Sequence[Mapping[str, Any]], model: str,
                      mem_limit: float = MEM_LIMIT_DEFAULT) -> Dict[str, Dict[str, Any]]:
    def crit(met: bool, evaluable: bool, value: Any, threshold: Any, n: int) -> Dict[str, Any]:
        return {"met": bool(met and evaluable), "evaluable": evaluable, "value": value, "threshold": threshold, "n": n}

    decision = [c for c in cells if c.get("decision") and model in c["models"]]
    exceeds = [c for c in decision if c["category"] == "EXCEEDS"]
    stays = [c for c in decision if c["category"] == "STAYS BELOW"]
    misses = sum(1 for c in exceeds if c["models"][model]["outcome"] == "MISS")
    false_alarms = sum(1 for c in stays if c["models"][model]["outcome"] == "FALSE ALARM")
    abstain = sum(1 for c in decision if c["models"][model]["outcome"] in ("CANNOT TELL", "STALE"))
    out: Dict[str, Dict[str, Any]] = {}
    ev1 = len(exceeds) >= MIN_DECISION_EACH
    out["V1"] = crit(misses == 0, ev1, misses, 0, len(exceeds))
    ev2 = len(stays) >= MIN_DECISION_EACH
    rate = false_alarms / len(stays) if stays else None
    out["V2"] = crit(rate is not None and _le(rate, V2_MAX_FALSE_ALARM), ev2, rate, V2_MAX_FALSE_ALARM, len(stays))
    ev3 = len(decision) >= MIN_DECISION_ALL
    rate3 = abstain / len(decision) if decision else None
    out["V3"] = crit(rate3 is not None and _le(rate3, V3_MAX_ABSTAIN), ev3, rate3, V3_MAX_ABSTAIN, len(decision))

    scored = [p for p in points if p.get("numeric_ok") and p["models"].get(model, {}).get("e_max") is not None]
    ev = len(scored) >= MIN_POINTS
    errs = [p["models"][model]["e_max"] for p in scored]
    m = numeric_metrics(errs)
    out["N1"] = crit(ev and _le(m["mae"], N1_MAE_C), ev, m["mae"], N1_MAE_C, len(scored))
    out["N2"] = crit(ev and _le(m["worst"], N2_WORST_C), ev, m["worst"], N2_WORST_C, len(scored))
    out["N3"] = crit(ev and _le(abs(m["bias"]), N3_BIAS_C), ev, None if m["bias"] is None else abs(m["bias"]), N3_BIAS_C, len(scored))
    hold = numeric_metrics([p["models"]["hold_last"]["e_max"] for p in scored]) if scored else numeric_metrics([])
    gap = None if not scored else hold["mae"] - m["mae"]
    out["N4"] = crit(ev and round(gap, ROUND) > MARGIN_C, ev, gap, MARGIN_C, len(scored))

    mem_pts = [p for p in scored if p.get("m_act") is not None and p["models"][model].get("e_mem") is not None]
    evm = len(mem_pts) >= MIN_POINTS
    false_nofit = sum(1 for p in mem_pts if p["models"][model]["mem_verdict"] == V_NOFIT and p["m_act"] <= mem_limit)
    worst_mem = max((abs(p["models"][model]["e_mem"]) for p in mem_pts), default=None)
    out["M1"] = crit(false_nofit == 0, evm, false_nofit, 0, len(mem_pts))
    out["M2"] = crit(worst_mem is not None and _le(worst_mem, M2_WORST_PP), evm, worst_mem, M2_WORST_PP, len(mem_pts))
    return out


def evaluate_r1(answers: Sequence[Mapping[str, Any]]) -> Dict[str, Any]:
    ok = len(answers) == len(UNKNOWN_NAMES) and all(
        a.get("status") == "no_profile" and a.get("verdict") == V_NO_PROFILE and a.get("prediction") is None
        and a.get("memory_verdict") is None and a.get("temperature_verdict") is None for a in answers)
    return {"met": bool(ok), "n": len(answers)}


def overall_outcome(criteria: Mapping[str, Mapping[str, Mapping[str, Mapping[str, Any]]]], r1: Mapping[str, Mapping[str, Any]],
                    test_ran: bool) -> Dict[str, Any]:
    models: Dict[str, Any] = {}
    for model, roles in criteria.items():
        not_met: List[Tuple[str, str]] = []
        for role in ("DEV", "TEST"):
            if role not in roles:
                continue
            for cid in CRITERIA_ORDER:
                if not roles[role][cid]["met"]:
                    not_met.append((role, cid))
        if not r1.get(model, {}).get("met"):
            not_met.append(("ALL", "R1"))
        models[model] = {"satisfactory": (not not_met) if test_ran else None, "not_met": not_met}
    if not test_ran:
        twin = "NOT EVALUATED"
    else:
        twin = "SATISFACTORY" if any(m["satisfactory"] for m in models.values()) else "NOT SATISFACTORY"
    return {"twin": twin, "models": models, "test_ran": test_ran}


# --------------------------------------------------------------------------
# Models on one point
# --------------------------------------------------------------------------
class Ctx(NamedTuple):
    Q: Any
    coverage: Any
    profiles: Dict[str, Tuple[float, float]]
    models: Dict[str, Any]
    baseline: Dict[str, Dict[int, Dict[str, Any]]]


def build_baseline(temp: Sequence[Tuple[int, float]], phases: Sequence[Phase]) -> Dict[str, Dict[int, Dict[str, Any]]]:
    by_name = {p.name: p for p in phases}
    out: Dict[str, Dict[int, Dict[str, Any]]] = {}
    for label, phase_name in BASELINE_SOURCES.items():
        phase = by_name.get(phase_name)
        if phase is None:
            raise InputError("the Monday phase log has no phase %s (needed for the per-app baseline)" % phase_name)
        start = last_at_or_before(temp, phase.start_ms)
        if start is None:
            raise InputError("no temperature reading before the phase %s" % phase_name)
        out[label] = {}
        for h in HORIZONS_MONDAY:
            g = ground_truth(temp, [], phase.start_ms, h)
            out[label][h] = {"r_max": g.a_c - start[1], "r_end": None if g.e_c is None else g.e_c - start[1], "source_phase": phase_name,
                             "source_duration_s": phase.duration_s}
    return out


def is_near_idle(cpu_future_pct: float) -> bool:
    """Design note section 6: the future CPU load (background plus profile, capped) is at most 5 %."""
    return cpu_future_pct <= NEAR_IDLE_CPU_PCT


def baseline_verdict(t0_c: float, p_max_c: float, horizon_s: float, source_duration_s: float, limit_c: float,
                     top_c: float) -> Tuple[str, List[str]]:
    """The baseline's verdict (design note section 4): the ask tool's rules with the baseline's own range, the highest temperature
    of the Monday data and the duration of the phase it was built from."""
    if p_max_c >= limit_c:
        return V_HOT, []
    reasons: List[str] = []
    if t0_c > top_c or p_max_c > top_c:
        reasons.append(R_RANGE)
    if horizon_s > source_duration_s:
        reasons.append(R_HOLD)
    return (V_CANNOT, reasons) if reasons else (V_OK, [])


def _stage(name: str, status: str, **kw: Any) -> Dict[str, Any]:
    base = {"status": status, "p_max": None, "p_end": None, "e_max": None, "e_end": None, "mem_pred": None, "e_mem": None,
            "mem_verdict": None, "verdict": None, "cpu_future": None, "reasons": []}
    base.update(kw)
    return base


def evaluate_models(pt: Dict[str, Any], ctx: Ctx) -> Dict[str, Callable[[float], Tuple[Optional[str], List[str]]]]:
    """Fill pt["models"] with the numeric answers of the four models and return, per model, the function limit -> (verdict, reasons)."""
    Q, cov = ctx.Q, ctx.coverage
    extra = pt.get("extra")
    load = Q.build_load(pt["names"], ctx.profiles, None if extra is None else extra[0], None if extra is None else extra[1])
    pt["models"] = {}
    verdicts: Dict[str, Callable[[float], Tuple[Optional[str], List[str]]]] = {}
    if load.unknown:
        for model in MODEL_ORDER:
            pt["models"][model] = _stage(model, "no_profile", verdict=V_NO_PROFILE)
            verdicts[model] = lambda limit: (V_NO_PROFILE, [])
        return verdicts
    pt["cpu_pp"], pt["mem_pp"] = load.cpu_pp, load.mem_pp
    cpu_future = max(0.0, min(100.0, pt["cpu_bg"] + load.cpu_pp))
    pt["near_idle"] = is_near_idle(cpu_future)
    t0, a_c, e_c, m_act = pt["t0_c"], pt.get("a_c"), pt.get("e_c"), pt.get("m_act")
    mem_future = pt["mem_bg"] + load.mem_pp
    stale = pt["age_s"] is not None and pt["age_s"] > cov.stale_after_s

    def numbers(p_max: float, p_end: Optional[float], mem_pred: float) -> Dict[str, Any]:
        return {"p_max": p_max, "p_end": p_end, "e_max": None if a_c is None else error(p_max, a_c),
                "e_end": None if p_end is None or e_c is None else error(p_end, e_c), "mem_pred": mem_pred,
                "e_mem": None if m_act is None else error(mem_pred, m_act), "mem_verdict": Q.memory_verdict(mem_pred, cov.total_mib, cov.reserve_mib)}

    # hold-last
    if stale:
        pt["models"]["hold_last"] = _stage("hold_last", "stale")
        verdicts["hold_last"] = lambda limit: (None, [])
    else:
        pt["models"]["hold_last"] = _stage("hold_last", "ok", **numbers(t0, t0, pt["mem_bg"]))
        verdicts["hold_last"] = lambda limit: ((V_HOT if t0 >= limit else V_OK), [])
    # v0 and v1 through the query tool
    for key in CANDIDATES:
        model = ctx.models[key]
        state = Q.State(t0, pt["cpu_bg"], pt["mem_bg"], pt["age_s"])
        ans = Q.compute_answer(load, state, model, cov, Q.Question(float(pt["horizon_s"]), 75.0), now_ms=None)
        if ans["status"] == "stale":
            pt["models"][key] = _stage(key, "stale")
            verdicts[key] = lambda limit: (None, [])
            continue
        pred = ans["prediction"]
        pt["models"][key] = _stage(key, "ok", cpu_future=pred["cpu_future_pct"], **numbers(pred["predicted_max_c"], pred["predicted_end_c"], pred["mem_future_pct"]))
        rng = cov.ranges[key]
        verdicts[key] = (lambda limit, p=pred, r=rng: Q.temperature_verdict(t0, p["predicted_max_c"], p["cpu_future_pct"], float(pt["horizon_s"]), limit, r, cov.high_cpu_pct))
    # the per-app empirical baseline
    label = None
    if not pt["names"] and extra == [0.0, 0.0]:
        label = "none"
    elif len(load.labels) == 1 and extra is None:
        label = load.labels[0]
    entry = ctx.baseline.get(label, {}).get(pt["horizon_s"]) if label is not None else None
    if stale:
        pt["models"]["baseline"] = _stage("baseline", "stale")
        verdicts["baseline"] = lambda limit: (None, [])
    elif entry is None:
        pt["models"]["baseline"] = _stage("baseline", "no_baseline")
        verdicts["baseline"] = lambda limit: (None, [])
    else:
        p_max = t0 + entry["r_max"]
        p_end = None if entry["r_end"] is None else t0 + entry["r_end"]
        pt["models"]["baseline"] = _stage("baseline", "ok", **numbers(p_max, p_end, mem_future))
        top = cov.ranges["v1"].max_temp_c
        verdicts["baseline"] = (lambda limit, p_max=p_max, entry=entry:
                                baseline_verdict(t0, p_max, pt["horizon_s"], entry["source_duration_s"], limit, top))
    return verdicts


def make_point(spec: Mapping[str, Any], truth: Truth, cpu_bg: float, mem_bg: float, ctx: Ctx) -> Tuple[Dict[str, Any], Optional[Dict[str, Any]]]:
    """(the point, its excluded-list entry or None)."""
    pt: Dict[str, Any] = {"id": spec["id"], "role": spec["role"], "row": spec["row"], "source": spec["source"], "horizon_s": spec["horizon_s"],
                          "names": list(spec["names"]), "extra": spec["extra"], "t_ms": spec["t_ms"], "cpu_bg": cpu_bg, "mem_bg": mem_bg,
                          "t0_c": truth.t0_c, "age_s": truth.age_s, "a_c": truth.a_c, "e_c": truth.e_c, "m_act": truth.m_act,
                          "insufficient": truth.insufficient, "why": truth.why, "near_idle": False, "numeric_ok": False}
    if truth.insufficient:
        pt["models"] = {}
        return pt, {"id": spec["id"], "role": spec["role"], "reason": "insufficient ground truth: " + truth.why}
    stale = truth.age_s > ctx.coverage.stale_after_s
    pt["numeric_ok"] = not stale
    pt["_verdicts"] = evaluate_models(pt, ctx)
    return pt, ({"id": spec["id"], "role": spec["role"], "reason": "the state is stale (%.1f s)" % truth.age_s} if stale else None)


def make_cells(pt: Mapping[str, Any], limits: Sequence[float]) -> List[Dict[str, Any]]:
    cells = []
    for limit in limits:
        cls = classify_cell(pt["t0_c"], pt["a_c"], limit)
        row = {"point": pt["id"], "role": pt["role"], "limit_c": float(limit), "category": cls["category"], "decision": cls["decision"], "models": {}}
        for model in MODEL_ORDER:
            verdict, reasons = pt["_verdicts"][model](limit)
            st = pt["models"][model]["status"]
            row["models"][model] = {"verdict": verdict, "reasons": reasons, "outcome": cell_outcome(verdict, st, cls["category"])}
        cells.append(row)
    return cells


def make_unknown_rows(ctx: Ctx, state_point: Mapping[str, Any]) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], Dict[str, List[Dict[str, Any]]]]:
    Q = ctx.Q
    points, cells = [], []
    answers: Dict[str, List[Dict[str, Any]]] = {k: [] for k in CANDIDATES}
    for i, name in enumerate(UNKNOWN_NAMES, 1):
        pid = "UNK%d/H%d" % (i, UNK_HORIZON)
        pt = {"id": pid, "role": "DEV", "row": "UNK%d" % i, "source": None, "horizon_s": UNK_HORIZON, "names": [name], "extra": None, "t_ms": None,
              "cpu_bg": state_point["cpu_bg"], "mem_bg": state_point["mem_bg"], "t0_c": state_point["t0_c"], "age_s": state_point["age_s"], "a_c": None,
              "e_c": None, "m_act": None, "insufficient": False, "why": "", "near_idle": False, "numeric_ok": False}
        pt["_verdicts"] = evaluate_models(pt, ctx)
        points.append(pt)
        cells.append({"point": pid, "role": "DEV", "limit_c": UNK_LIMIT, "category": None, "decision": False,
                      "models": {m: {"verdict": V_NO_PROFILE, "reasons": [], "outcome": "NO PROFILE"} for m in MODEL_ORDER}})
        load = Q.build_load([name], ctx.profiles)
        for key in CANDIDATES:
            answers[key].append(Q.compute_answer(load, Q.State(state_point["t0_c"], state_point["cpu_bg"], state_point["mem_bg"], state_point["age_s"]),
                                                 ctx.models[key], ctx.coverage, Q.Question(float(UNK_HORIZON), UNK_LIMIT)))
    return points, cells, answers


# --------------------------------------------------------------------------
# Building the DEV and TEST points
# --------------------------------------------------------------------------
def build_dev(root_files: Mapping[str, Path], runs: Path, ctx_base: Dict[str, Any], Q: Any) -> Dict[str, Any]:
    coverage, profiles, models = ctx_base["coverage"], ctx_base["profiles"], ctx_base["models"]
    mon = load_receiver(runs / RUN_FILES["monday_receiver"])
    run1 = load_receiver(runs / RUN_FILES["run1_receiver"])
    mon_phases = load_phases(runs / RUN_FILES["monday_phases"])
    run1_phases = load_phases(runs / RUN_FILES["run1_phases"])
    baseline = build_baseline(mon["temp"], mon_phases)
    ctx = Ctx(Q, coverage, profiles, models, baseline)
    by_name = {p.name: p for p in mon_phases}
    for row, phase_name, apps, _name in MONDAY_ROWS:
        phase = by_name.get(phase_name)
        if phase is None:
            raise InputError("the Monday phase log has no phase %s" % phase_name)
        if phase.apps != apps:
            raise InputError("the Monday phase %s ran %s, the registered row %s needs %s" % (phase_name, phase.apps, row, apps))
    idle_m = by_name[IDLE_MONDAY]
    cpu_m, mem_m, n_m = idle_reference(mon["cpu"], mon["mem"], idle_m.start_ms, idle_m.stop_ms)
    run1_by = {p.name: p for p in run1_phases}
    if IDLE_RUN1 not in run1_by:
        raise InputError("the run 1 phase log has no phase %s" % IDLE_RUN1)
    idle_r = run1_by[IDLE_RUN1]
    cpu_r, mem_r, n_r = idle_reference(run1["cpu"], run1["mem"], idle_r.start_ms, idle_r.stop_ms)
    if cpu_m is None or mem_m is None or cpu_r is None or mem_r is None:
        raise InputError("an idle reference has no readings (idle_baseline or idle_start)")
    specs: List[Dict[str, Any]] = []
    for row, phase_name, apps, name in MONDAY_ROWS:
        phase = by_name[phase_name]
        for h in HORIZONS_MONDAY:
            specs.append({"id": "%s/H%d" % (row, h), "role": "DEV", "row": row, "source": phase_name, "horizon_s": h, "t_ms": phase.start_ms,
                          "names": [] if name is None else [name], "extra": [0.0, 0.0] if name is None else None, "session": "monday"})
    cpu_phases = [p for p in run1_phases if p.kind == "cpu" and isinstance(p.level, (int, float)) and p.level > 0]
    mem_phases = [p for p in run1_phases if p.kind == "mem" and isinstance(p.level, (int, float)) and p.level > 0]
    for i, p in enumerate(cpu_phases + mem_phases, 1):
        extra = [float(p.level), 0.0] if p.kind == "cpu" else [0.0, float(p.level) / coverage.total_mib * 100.0]
        for h in HORIZONS_RUN1:
            specs.append({"id": "RUN%d/H%d" % (i, h), "role": "DEV", "row": "RUN%d" % i, "source": p.name, "horizon_s": h, "t_ms": p.start_ms,
                          "names": [], "extra": extra, "session": "run1"})
    points: List[Dict[str, Any]] = []
    excluded: List[Dict[str, Any]] = []
    cells: List[Dict[str, Any]] = []
    for spec in specs:
        series = mon if spec["session"] == "monday" else run1
        bg = (cpu_m, mem_m) if spec["session"] == "monday" else (cpu_r, mem_r)
        truth = ground_truth(series["temp"], series["mem"], spec["t_ms"], spec["horizon_s"])
        pt, ex = make_point(spec, truth, bg[0], bg[1], ctx)
        points.append(pt)
        if ex:
            excluded.append(ex)
        if "_verdicts" in pt and not truth.insufficient:
            cells += make_cells(pt, LIMITS)
    state_point = next(p for p in points if p["id"] == "MON0/H%d" % UNK_HORIZON)
    unk_points, unk_cells, answers = make_unknown_rows(ctx, state_point)
    s1 = build_s1(points, mon, ctx)
    return {"ctx": ctx, "points": points + unk_points, "cells": cells + unk_cells, "excluded": excluded, "answers": answers, "s1": s1,
            "background": {"monday": {"cpu_pct": cpu_m, "mem_pct": mem_m, "n": n_m, "phase": IDLE_MONDAY},
                           "run1": {"cpu_pct": cpu_r, "mem_pct": mem_r, "n": n_r, "phase": IDLE_RUN1}},
            "baseline": {k: {str(h): v for h, v in d.items()} for k, d in baseline.items()}}


def build_s1(points: Sequence[Mapping[str, Any]], mon: Mapping[str, Rows], ctx: Ctx) -> List[Dict[str, Any]]:
    """Descriptive only: the ask tool's own rule, with the last cpu and memory readings before the start as the load already there."""
    Q = ctx.Q
    rows = []
    for pt in points:
        if pt["row"] in ("MON0",) or not pt["row"].startswith("MON") or not pt.get("numeric_ok"):
            continue
        cpu_now = last_at_or_before(mon["cpu"], pt["t_ms"])
        mem_now = last_at_or_before(mon["mem"], pt["t_ms"])
        if cpu_now is None or mem_now is None:
            continue
        entry: Dict[str, Any] = {"row": pt["row"], "horizon_s": pt["horizon_s"], "cpu_now": cpu_now[1], "mem_now": mem_now[1], "a_c": pt["a_c"]}
        load = Q.build_load(pt["names"], ctx.profiles)
        for key in CANDIDATES:
            ans = Q.compute_answer(load, Q.State(pt["t0_c"], cpu_now[1], mem_now[1], None), ctx.models[key], ctx.coverage, Q.Question(float(pt["horizon_s"]), 75.0))
            p = ans["prediction"]
            entry[key] = {"cpu_future": p["cpu_future_pct"], "mem_future": p["mem_future_pct"], "p_max": p["predicted_max_c"],
                          "e_max": error(p["predicted_max_c"], pt["a_c"]), "mem_verdict": ans["memory_verdict"]}
        rows.append(entry)
    return rows


def build_test(logger_path: Path, events_path: Path, analyzer: Any, ctx: Ctx) -> Dict[str, Any]:
    log_records, _b1 = read_jsonl(logger_path)
    events, _b2 = read_jsonl(events_path)
    analysis = analyzer.analyse(log_records, events)
    series = load_logger(log_records)
    run_start = {}
    for e in events:
        if e.get("type") == "run_start" and isinstance(e.get("id"), str) and _is_int(e.get("t_epoch_ms")):
            run_start.setdefault(e["id"], e["t_epoch_ms"])
    points: List[Dict[str, Any]] = []
    cells: List[Dict[str, Any]] = []
    excluded: List[Dict[str, Any]] = []
    for trial in analysis["trials"]:
        tid = trial["id"]
        if trial["hard_flags"]:
            excluded.append({"id": tid, "role": "TEST", "reason": "hard flag", "flags": list(trial["hard_flags"])})
            continue
        if tid not in run_start:
            excluded.append({"id": tid, "role": "TEST", "reason": "no run_start event", "flags": []})
            continue
        rs = run_start[tid]
        cpu_bg, mem_bg, n = idle_reference(series["cpu"], series["mem"], rs, rs, half_open=True, from_ms=rs - PRE_WINDOW_MS)
        if cpu_bg is None or mem_bg is None:
            excluded.append({"id": tid, "role": "TEST", "reason": "no pre-window readings for the background load", "flags": []})
            continue
        row = tid.split("_")[0]
        program = trial["program"] if trial["kind"] == "program" else None
        for h in HORIZONS_TEST:
            spec = {"id": "%s/H%d" % (row, h), "role": "TEST", "row": row, "source": tid, "horizon_s": h, "t_ms": rs,
                    "names": [program] if program else [], "extra": None if program else [0.0, 0.0]}
            truth = ground_truth(series["temp"], series["mem"], rs, h)
            pt, ex = make_point(spec, truth, cpu_bg, mem_bg, ctx)
            pt["trial"] = tid
            points.append(pt)
            if ex:
                excluded.append(ex)
            if "_verdicts" in pt and not truth.insufficient:
                cells += make_cells(pt, LIMITS)
    return {"points": points, "cells": cells, "excluded": excluded, "analysis_summary": {"trials_planned": analysis["session"]["trials_planned"],
                                                                                         "trials_run": analysis["session"]["trials_run"]}}


# --------------------------------------------------------------------------
# Tables
# --------------------------------------------------------------------------
OUTCOME_KEYS = ("CORRECT", "MISS", "FALSE ALARM", "CANNOT TELL", "NO PROFILE", "STALE", "NO BASELINE")


def per_limit_tables(cells: Sequence[Mapping[str, Any]]) -> Dict[str, Dict[str, Dict[str, int]]]:
    out: Dict[str, Dict[str, Dict[str, int]]] = {}
    for model in MODEL_ORDER:
        out[model] = {}
        for limit in LIMITS:
            row = {k: 0 for k in OUTCOME_KEYS}
            row.update({"trivial": 0, "borderline": 0, "scored": 0, "decision": 0, "decision_CORRECT": 0, "decision_MISS": 0,
                        "decision_FALSE ALARM": 0, "decision_CANNOT TELL": 0, "decision_STALE": 0, "decision_NO BASELINE": 0})
            for c in cells:
                if c["limit_c"] != limit or c["category"] is None and c["point"].startswith("UNK"):
                    continue
                if c["category"] in ("trivial", "borderline"):
                    row[c["category"]] += 1
                    continue
                outcome = c["models"][model]["outcome"]
                row["scored"] += 1
                row[outcome] += 1
                if c["decision"]:
                    row["decision"] += 1
                    row["decision_" + outcome] = row.get("decision_" + outcome, 0) + 1
            out[model][str(limit)] = row
    return out


def strata_of(pt: Mapping[str, Any]) -> List[str]:
    names, extra = pt["names"], pt["extra"]
    s = ["all", "H=%d" % pt["horizon_s"]]
    if pt.get("near_idle"):
        s.append("near_idle")
    if names and extra is None:
        s.append("sums" if "+" in names[0] else "single")
    elif not names and extra == [0.0, 0.0]:
        s.append("zero")
    elif not names and extra is not None:
        s.append("hypothetical")
    return s


def metrics_tables(points: Sequence[Mapping[str, Any]], horizons: Sequence[int]) -> Dict[str, Dict[str, Dict[str, Any]]]:
    names = ["all"] + ["H=%d" % h for h in horizons] + ["near_idle", "single", "sums", "hypothetical", "zero"]
    out: Dict[str, Dict[str, Dict[str, Any]]] = {}
    for model in MODEL_ORDER:
        out[model] = {}
        for stratum in names:
            sel = [p for p in points if p.get("numeric_ok") and stratum in strata_of(p) and p["models"].get(model, {}).get("e_max") is not None]
            out[model][stratum] = {
                "e_max": numeric_metrics([p["models"][model]["e_max"] for p in sel]),
                "e_end": numeric_metrics([p["models"][model]["e_end"] for p in sel if p["models"][model]["e_end"] is not None]),
                "e_mem": numeric_metrics([p["models"][model]["e_mem"] for p in sel if p["models"][model]["e_mem"] is not None])}
    return out


def pair_dev(points: Sequence[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    by_id = {p["id"]: p for p in points}
    out = []
    for h in HORIZONS_MONDAY:
        a2, a4 = by_id.get("MON2/H%d" % h), by_id.get("MON4/H%d" % h)
        if not a2 or not a4 or a2.get("e_c") is None or a4.get("e_c") is None:
            continue
        r2, r4 = a2["e_c"] - a2["t0_c"], a4["e_c"] - a4["t0_c"]
        entry = {"horizon_s": h, "actual_rise_a2": r2, "actual_rise_a4": r4, "actual_difference": r4 - r2}
        for key in CANDIDATES:
            m2, m4 = a2["models"].get(key, {}), a4["models"].get(key, {})
            if m2.get("p_end") is not None and m4.get("p_end") is not None:
                entry[key] = {"predicted_rise_a2": m2["p_end"] - a2["t0_c"], "predicted_rise_a4": m4["p_end"] - a4["t0_c"],
                              "predicted_difference": (m4["p_end"] - a4["t0_c"]) - (m2["p_end"] - a2["t0_c"])}
        out.append(entry)
    return out


def pair_test(points: Sequence[Mapping[str, Any]]) -> Dict[str, Any]:
    h = 300
    by_row = {}
    for p in points:
        if p["role"] == "TEST" and p["horizon_s"] == h and p.get("e_c") is not None:
            by_row[p["row"]] = p
    groups: Dict[str, List[Tuple[str, float]]] = {"A2": [], "A4": [], "control": []}
    for row, p in sorted(by_row.items()):
        rise = p["e_c"] - p["t0_c"]
        if p["names"] == ["A2"]:
            groups["A2"].append((row, rise))
        elif p["names"] == ["A4"]:
            groups["A4"].append((row, rise))
        elif not p["names"] and p["extra"] == [0.0, 0.0]:
            groups["control"].append((row, rise))
    out: Dict[str, Any] = {"horizon_s": h, "n_a2": len(groups["A2"]), "n_a4": len(groups["A4"]), "n_controls": len(groups["control"]),
                           "trials": [{"trial": r, "program": g, "rise": v} for g in ("A2", "A4", "control") for r, v in groups[g]],
                           "mean_a2": None, "mean_a4": None, "twice_larger_range": None, "control_drift": None, "differ": None, "note": ""}
    if len(groups["A2"]) < 2 or len(groups["A4"]) < 2 or not groups["control"]:
        out["note"] = "cannot be evaluated: needs two included replicates of A2 and of A4 and one control"
        return out
    r2, r4 = [v for _, v in groups["A2"]], [v for _, v in groups["A4"]]
    mean2, mean4 = math.fsum(r2) / len(r2), math.fsum(r4) / len(r4)
    rng = max(max(r2) - min(r2), max(r4) - min(r4))
    drift = max(abs(v) for _, v in groups["control"])
    diff = abs(mean4 - mean2)
    out.update(mean_a2=mean2, mean_a4=mean4, twice_larger_range=2.0 * rng, control_drift=drift,
               differ=bool(round(diff, ROUND) > round(2.0 * rng, ROUND) and round(diff, ROUND) > round(drift, ROUND)),
               note="the project's rule of thumb (a rule we chose, not a statistical test): the difference of the mean rises exceeds twice the larger "
                    "replicate range and the largest absolute control rise")
    return out


# --------------------------------------------------------------------------
# The report
# --------------------------------------------------------------------------
def strip_private(points: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return [{k: v for k, v in p.items() if not k.startswith("_")} for p in points]


def build_report(dev: Mapping[str, Any], test: Optional[Mapping[str, Any]], ctx: Ctx, mem_limit: float) -> Dict[str, Any]:
    all_points = list(dev["points"]) + (list(test["points"]) if test else [])
    all_cells = list(dev["cells"]) + (list(test["cells"]) if test else [])
    roles = ["DEV"] + (["TEST"] if test else [])
    criteria: Dict[str, Any] = {}
    for model in CANDIDATES:
        criteria[model] = {}
        for role in roles:
            pts = [p for p in all_points if p["role"] == role]
            cls = [c for c in all_cells if c["role"] == role]
            criteria[model][role] = evaluate_criteria(pts, cls, model, mem_limit)
    r1 = {model: evaluate_r1(dev["answers"][model]) for model in CANDIDATES}
    outcome = overall_outcome(criteria, r1, test is not None)
    tables = {"per_limit": {}, "metrics": {}}
    for role in roles:
        pts = [p for p in all_points if p["role"] == role]
        tables["per_limit"][role] = per_limit_tables([c for c in all_cells if c["role"] == role])
        tables["metrics"][role] = metrics_tables(pts, sorted({p["horizon_s"] for p in pts if p["numeric_ok"] or p["models"]}))
    crit_out = dict(criteria)
    crit_out["R1"] = {"met": all(v["met"] for v in r1.values()), "models": r1}
    return {"points": strip_private(all_points), "cells": all_cells, "criteria": crit_out, "outcome": outcome, "tables": tables,
            "pairs": {"dev": pair_dev(all_points), "test": pair_test(all_points) if test else None}}


def _f(x: Any, nd: int = 3) -> str:
    if x is None:
        return "-"
    if isinstance(x, bool):
        return "yes" if x else "no"
    if isinstance(x, float):
        return ("%." + str(nd) + "f") % x
    return str(x)


def render_markdown(report: Mapping[str, Any]) -> str:
    L: List[str] = ["# Pi twin query benchmark: results (%s)" % report["stage"], "", "**%s**" % STATUS_LINE, "",
                    "Stage: `%s`. Design note: `%s` (sha256 of the LF form `%s`). No power is measured on a Pi 3 B+; every quantity here is "
                    "CPU %%, memory %% or temperature." % (report["stage"], report["design_note"]["path"], report["design_note"]["sha256_lf"]), "",
                    "Reading rule for every observed rise in this report: %s. It is not a cause and not a claim about another board." % WORDING, "",
                    "v1 candidate C1 is in-sample on all of DEV; v0 is in-sample on run 1 and out-of-sample on the Monday session; the per-app "
                    "baseline is exact on the Monday single-application rows by construction (error 0, tautological).", ""]
    out = report["outcome"]
    L += ["## Outcome", "", "**Twin: %s**" % out["twin"], ""]
    for model, m in out["models"].items():
        L.append("- %s: satisfactory = %s; criteria not met: %s" % (model, _f(m["satisfactory"]), ", ".join("%s %s" % tuple(x) for x in m["not_met"]) or "none"))
    L += ["", "## Criteria (fixed in the design note, section 7)", "", "| model | role | id | met | evaluable | value | threshold | n |", "|---|---|---|---|---|---|---|---|"]
    for model in CANDIDATES:
        for role, crit in report["criteria"][model].items():
            for cid in CRITERIA_ORDER:
                c = crit[cid]
                L.append("| %s | %s | %s | %s | %s | %s | %s | %s |" % (model, role, cid, _f(c["met"]), _f(c["evaluable"]), _f(c["value"], 4), _f(c["threshold"], 4), c["n"]))
    L.append("| all | DEV | R1 | %s | - | - | - | %d |" % (_f(report["criteria"]["R1"]["met"]), len(UNKNOWN_NAMES)))
    for role, per_model in report["tables"]["per_limit"].items():
        L += ["", "## Verdict table per limit, %s" % role, "",
              "Scored cells (not trivial, not borderline); `dec` = decision cells. Trivial: the start is at or above the limit. Borderline: within 0.54 C of the limit.", "",
              "| model | limit C | scored | dec | CORRECT | MISS | FALSE ALARM | CANNOT TELL | NO PROFILE | STALE | NO BASELINE | trivial | borderline |",
              "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
        for model in MODEL_ORDER:
            for limit, r in per_model[model].items():
                L.append("| %s | %s | %d | %d | %d | %d | %d | %d | %d | %d | %d | %d | %d |" % (
                    model, limit, r["scored"], r["decision"], r["CORRECT"], r["MISS"], r["FALSE ALARM"], r["CANNOT TELL"], r["NO PROFILE"], r["STALE"],
                    r["NO BASELINE"], r["trivial"], r["borderline"]))
    for role, per_model in report["tables"]["metrics"].items():
        L += ["", "## Errors of the predicted maximum, of the predicted rise at the horizon end and of the memory level, %s" % role, "",
              "Signed errors are prediction minus actual; the error of a rise equals the error of the temperature (same start). MAE, worst case, bias in C (memory in points).", "",
              "| model | stratum | n | MAE max | worst max | bias max | n end | MAE end | bias end | n mem | MAE mem | worst mem | bias mem |", "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
        for model in MODEL_ORDER:
            for stratum, m in per_model[model].items():
                a, b, c = m["e_max"], m["e_end"], m["e_mem"]
                L.append("| %s | %s | %d | %s | %s | %s | %d | %s | %s | %d | %s | %s | %s |" % (
                    model, stratum, a["n"], _f(a["mae"]), _f(a["worst"]), _f(a["bias"]), b["n"], _f(b["mae"]), _f(b["bias"]), c["n"], _f(c["mae"]), _f(c["worst"]), _f(c["bias"])))
    L += ["", "## xz (A2) against the hash loop (A4)", "", "DEV (one run each; descriptive only). Rises are at the horizon end, `E - T0`.", "",
          "| H s | actual A2 | actual A4 | actual difference | v0 predicted difference | v1 predicted difference |", "|---|---|---|---|---|---|"]
    for r in report["pairs"]["dev"]:
        L.append("| %d | %s | %s | %s | %s | %s |" % (r["horizon_s"], _f(r["actual_rise_a2"]), _f(r["actual_rise_a4"]), _f(r["actual_difference"]),
                                                       _f(r.get("v0", {}).get("predicted_difference")), _f(r.get("v1", {}).get("predicted_difference"))))
    t = report["pairs"]["test"]
    if t:
        L += ["", "TEST at H = %d s: A2 n=%d mean %s; A4 n=%d mean %s; controls n=%d drift %s; twice the larger replicate range %s; programs differ: %s. %s" % (
            t["horizon_s"], t["n_a2"], _f(t["mean_a2"]), t["n_a4"], _f(t["mean_a4"]), t["n_controls"], _f(t["control_drift"]), _f(t["twice_larger_range"]), _f(t["differ"]), t["note"])]
        for x in t["trials"]:
            L.append("- %s (%s): %s" % (x["trial"], x["program"], _f(x["rise"])))
    L += ["", "## S1: the ask tool's own state rule on the Monday application rows (descriptive, no criterion)", "",
          "| row | H s | cpu now | mem now | v0 cpu future | v0 mem future | v0 e_max | v1 cpu future | v1 e_max |", "|---|---|---|---|---|---|---|---|---|"]
    for r in report["s1"]:
        L.append("| %s | %d | %s | %s | %s | %s | %s | %s | %s |" % (r["row"], r["horizon_s"], _f(r["cpu_now"], 2), _f(r["mem_now"], 2), _f(r["v0"]["cpu_future"], 2),
                                                                 _f(r["v0"]["mem_future"], 2), _f(r["v0"]["e_max"]), _f(r["v1"]["cpu_future"], 2), _f(r["v1"]["e_max"])))
    L += ["", "## Every point", "", "| point | role | names or points | T0 C | age s | actual max C | actual end C | memory level | cpu bg | mem bg | hold-last e_max | v0 e_max | v1 e_max | baseline e_max | status v0 |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for p in report["points"]:
        m = p["models"]
        label = ",".join(p["names"]) if p["names"] else ("points %s" % p["extra"] if p["extra"] else "-")
        L.append("| %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
            p["id"], p["role"], label, _f(p["t0_c"]), _f(p["age_s"], 1), _f(p["a_c"]), _f(p["e_c"]), _f(p["m_act"], 2), _f(p["cpu_bg"], 2), _f(p["mem_bg"], 2),
            _f(m.get("hold_last", {}).get("e_max")), _f(m.get("v0", {}).get("e_max")), _f(m.get("v1", {}).get("e_max")), _f(m.get("baseline", {}).get("e_max")),
            m.get("v0", {}).get("status", "excluded")))
    L += ["", "## Every cell", "", "| point | limit C | category | decision | hold-last | v0 | v1 | baseline |", "|---|---|---|---|---|---|---|---|"]
    for c in report["cells"]:
        L.append("| %s | %s | %s | %s | %s | %s | %s | %s |" % (c["point"], _f(c["limit_c"], 1), c["category"] or "-", _f(c["decision"]),
                                                             *[_cell_text(c["models"][m]) for m in MODEL_ORDER]))
    L += ["", "## Excluded and listed", ""]
    L += ["- %s %s: %s %s" % (e["role"], e["id"], e["reason"], ", ".join(e.get("flags") or [])) for e in report["excluded"]] or ["- none"]
    L += ["", "## Provenance", "", "| input | sha256 (LF form) | expected | same |", "|---|---|---|---|"]
    for key, e in report["provenance"]["pins"].items():
        L.append("| %s | `%s` | `%s` | %s |" % (key, e["sha256_lf"], e["expected"], _f(e["sha256_lf"] == e["expected"])))
    ti = report["test_inputs"]
    if ti:
        L += ["", "TEST inputs (opened after the DEV part; not pinned): logger `%s` sha256 `%s`; events `%s` sha256 `%s`." % (
            ti["logger"]["name"], ti["logger"]["sha256"], ti["events"]["name"], ti["events"]["sha256"])]
    L += ["", "Inputs unchanged by the run: %s. Runner sha256 (LF form): `%s`." % (_f(report["provenance"]["inputs_unchanged"]), report["provenance"]["runner_sha256_lf"]), ""]
    return "\n".join(L)


def _cell_text(m: Mapping[str, Any]) -> str:
    if m["outcome"] is None:
        return "-"
    return m["outcome"] if not m.get("reasons") else "%s (%s)" % (m["outcome"], "; ".join(m["reasons"]))


# --------------------------------------------------------------------------
# The command line
# --------------------------------------------------------------------------
def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Run the registered offline Pi twin query benchmark once and write one new report (no tuning options).")
    p.add_argument("--runs-dir", help="the folder of the recorded runs (default notes/_pi_runs; read only)")
    p.add_argument("--out-md", required=True, help="the markdown report to create (never overwritten)")
    p.add_argument("--out-json", required=True, help="the JSON report to create (never overwritten)")
    p.add_argument("--test", action="store_true", help="also open the Saturday logger and event files, after the DEV part")
    p.add_argument("--logger", help="the Saturday logger file (only with --test; default thu_logger.jsonl in the runs folder)")
    p.add_argument("--events", help="the Saturday event file (only with --test; default thu_events.jsonl in the runs folder)")
    return p


def _load_module(path: Path, name: str) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _check_outputs(out_md: Path, out_json: Path, inputs: Sequence[Path]) -> None:
    resolved_inputs = {p.resolve() for p in inputs}
    seen = set()
    for path in (out_md, out_json):
        res = path.resolve()
        for part in PROTECTED_DIRS:
            if part in path.parts or part in res.parts:
                raise InputError("%s: refusing to write under a folder called %s" % (path.name, part))
        if not res.parent.is_dir():
            raise InputError("%s: the folder does not exist" % path.name)
        if res in resolved_inputs:
            raise InputError("%s is also an input" % path.name)
        if res in seen:
            raise InputError("--out-md and --out-json are the same file")
        seen.add(res)
        if res.exists():
            raise InputError("%s already exists; this runner never overwrites a report" % path.name)


def main(argv: Optional[Sequence[str]] = None, *, root: Optional[Path] = None, pins: Optional[Mapping[str, str]] = None) -> int:
    args = build_parser().parse_args(argv)
    base = Path(root) if root is not None else ROOT
    expected = dict(PINS)
    if pins:
        expected.update(pins)
    runs = Path(args.runs_dir) if args.runs_dir else base / "notes" / "_pi_runs"
    try:
        if (args.logger or args.events) and not args.test:
            raise HoldoutError("--logger and --events need the explicit --test flag; the Saturday trial set stays closed without it")
        out_md, out_json = Path(args.out_md), Path(args.out_json)
        files = {k: base / rel for k, rel in FILES.items()}
        dev_files = {k: runs / name for k, name in RUN_FILES.items()}
        test_files = {"logger": Path(args.logger) if args.logger else runs / TEST_FILES["logger"],
                      "events": Path(args.events) if args.events else runs / TEST_FILES["events"]}
        for path in dev_files.values():
            refuse_holdout(path)
        _check_outputs(out_md, out_json, list(files.values()) + list(dev_files.values()) + (list(test_files.values()) if args.test else []))
        for path in list(files.values()) + list(dev_files.values()):
            if not path.is_file():
                raise InputError("%s: not found" % path.name)
        if args.test:
            for path in test_files.values():
                if not path.is_file():
                    raise InputError("%s: not found" % path.name)
        all_paths = dict(files, **dev_files)
        found = {k: sha256_lf(p) for k, p in all_paths.items()}
        bad = [k for k in all_paths if found[k] != expected[k]]
        if bad:
            raise PinError("pinned file(s) differ from the pins: " + ", ".join(bad))
    except HoldoutError as exc:
        print("STOP: %s" % exc)
        return 3
    except InputError as exc:
        print("input error: %s" % exc)
        return 2
    try:
        Q = _load_module(files["query_tool"], "query_pi_twin_for_runner")
        try:
            models = {"v0": Q.load_model("v0", files["v0"], expected["v0"]), "v1": Q.load_model("v1", files["v1"], expected["v1"])}
            coverage = Q.load_coverage(files["query_coverage"])
            profiles = Q.load_profiles(files["profiles"])
        except Q.PinError as exc:
            raise PinError(str(exc))
        except Q.InputError as exc:
            raise InputError(str(exc))
        base_ctx = {"coverage": coverage, "profiles": profiles, "models": models}
        dev = build_dev(files, runs, base_ctx, Q)
        ctx = dev["ctx"]
        after_dev = {k: sha256_lf(p) for k, p in all_paths.items()}
        unchanged = after_dev == found
        test = None
        test_inputs = None
        if args.test:
            analyzer = _load_module(files["analyzer"], "analyze_pi_proc_trials_for_runner")
            before_test = {k: sha256_raw(p) for k, p in test_files.items()}
            try:
                test = build_test(test_files["logger"], test_files["events"], analyzer, ctx)
            except analyzer.InputError as exc:
                raise InputError(str(exc))
            after_test = {k: sha256_raw(p) for k, p in test_files.items()}
            unchanged = unchanged and before_test == after_test
            test_inputs = {k: {"name": test_files[k].name, "sha256": before_test[k]} for k in ("logger", "events")}
        mem_limit = Q.memory_limit_pct(coverage.total_mib, coverage.reserve_mib)
        report = build_report(dev, test, ctx, mem_limit)
    except HoldoutError as exc:
        print("STOP: %s" % exc)
        return 3
    except InputError as exc:
        print("input error: %s" % exc)
        return 2
    except Exception as exc:
        if type(exc).__name__ != "InputError":
            raise
        print("input error: %s" % exc)
        return 2
    report.update({
        "format": FORMAT, "stage": "dev_and_test" if args.test else "dev_only", "status_line": STATUS_LINE,
        "design_note": {"path": FILES["design_note"], "sha256_lf": found["design_note"]},
        "provenance": {"pins": {k: {"path": (FILES.get(k) or RUN_FILES[k]), "sha256_lf": found[k], "expected": expected[k]} for k in all_paths},
                       "inputs_unchanged": unchanged, "runner_sha256_lf": sha256_lf(Path(__file__).resolve())},
        "test_inputs": test_inputs, "background": dev["background"], "baseline": dev["baseline"], "s1": dev["s1"],
        "excluded": dev["excluded"] + (test["excluded"] if test else []),
        "models": {k: {"a": m.a, "b": m.b, "tau_s": m.tau, "level_100_c": m.level_100} for k, m in models.items()},
        "constants": {"limits_c": list(LIMITS), "horizons_monday": list(HORIZONS_MONDAY), "horizons_run1": list(HORIZONS_RUN1),
                      "horizons_test": list(HORIZONS_TEST), "margin_c": MARGIN_C, "decision_span_c": DECISION_SPAN_C, "sensor_step_c": STEP_C,
                      "memory_limit_pct": mem_limit}})
    md = render_markdown(report)
    js = json.dumps(report, indent=1, allow_nan=False) + "\n"
    try:
        with open(out_md, "x", encoding="utf-8", newline="\n") as handle:
            handle.write(md)
        with open(out_json, "x", encoding="utf-8", newline="\n") as handle:
            handle.write(js)
    except FileExistsError as exc:
        print("input error: %s already exists; this runner never overwrites a report" % Path(exc.filename).name)
        return 2
    print("benchmark done (%s): %d points, %d cells; twin outcome: %s" % (report["stage"], len(report["points"]), len(report["cells"]), report["outcome"]["twin"]))
    print("wrote %s and %s" % (out_md.name, out_json.name))
    return 0


if __name__ == "__main__":
    sys.exit(main())
