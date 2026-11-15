#!/usr/bin/env python3
"""
Offline analysis of the per-program trials (notes/PI_PROC_SAMPLER_DESIGN_2026-11-10.md, sections 5.3 to 5.5). Standard library
only, no network. It READS two files from the Pi and writes nothing unless asked:

    python scripts/analyze_pi_proc_trials.py --logger proc_<name>.jsonl --events trials_<name>.jsonl
           [--receiver receiver_<utc>.jsonl] [--out-md report.md] [--out-json report.json]

  --logger   the local file of pi/proc_logger.py          --events   the event log of pi/run_trials.py
  --receiver optional: a receiver run log, used only to cross-check the temperature against the logger

Inputs are opened read-only, hashed before and after, and never changed. Outputs are created exclusively (never overwritten) and
are refused inside any folder named _pi_runs (the folder of recorded runs is read-only) and on top of an input. The report is
printed and, if asked, written as markdown and JSON.

METRICS (all fixed beforehand; times are the Pi clock, t_epoch_ms of the runner's run_start event is the trial's zero):
  temp_rise_300   mean temperature over [run_start + run_s - 60 s, run_start + run_s]  minus  the mean over [run_start - 60 s, run_start)
                  A FIXED-TIME measure, not a steady-state value. The pre-window is half-open (the program starts at run_start),
                  the last minute closed. A window is usable if it holds at least 75 % of the samples expected for its length.
  slope           least-squares slope of temperature over the first 60 s of the run, degrees C per minute (at least 15 readings)
  secondary       over [run_start + 60 s, run_start + run_s]: mean overall cpu %, memory %, active processes, the sampler's own
                  share, the unattributed share, and the mean cpu % by process name. The logger lists only the top processes of
                  each sample, so a name missing from a sample's list counts as 0 there: these per-name means are lower bounds.
  per core and    also secondary and descriptive, over the same window (warmup samples left out): the mean busy % of each CPU core named
  process count   anywhere in the logger file (cores_pct), and for procs.n_total the mean, minimum and maximum, plus the mean over the
                  window minus the mean over the trial's own pre-window [run_start - 60 s, run_start). A null or missing reading is
                  skipped, never counted as 0; a core or count with no reading in a window is null. No flag and no rule uses these.
  ground truth    the most frequent top process over [run_start + 10 s, run_start + run_s] must be the program's expected name
                  (by cpu % for a cpu program, by resident memory among the listed processes for a memory program); a control
                  must not show any trial program as its top process.

FLAGS. Hard (the trial is left out of the claim rule and listed): app_not_started, exited_early, guard, interrupted, not_run,
insufficient_data, gaps, name_mismatch, control_contaminated. Soft (the trial stays in, marked): rest_incomplete.

CLAIM RULE (a rule of thumb we chose, NOT a statistical test). A difference between two programs is reported only if the
difference of their mean temp_rise_300 exceeds twice the larger of their replicate ranges AND exceeds the control drift (the
largest absolute temp_rise_300 among the valid control trials). Otherwise: "no difference detectable at this sample size".

No curve is fitted and the frozen model is not read or changed. Nothing here has been run on real data.
"""
from __future__ import annotations

import argparse
import bisect
import hashlib
import json
import math
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

REPORT_FORMAT = 1
LOGGER_SCHEMA = 1
EVENTS_FORMAT = 1
PRE_S = 60                  # pre-window length
LAST_S = 60                 # the last minute of the run window
SLOPE_S = 60                # the first minute of the run window
OFFSET_S = 60               # secondary means start this long after run_start (Monday's offset)
GROUND_SKIP_S = 10          # the name check starts this long after run_start
MIN_SHARE = 0.75
SLOPE_MIN_READINGS = 15
GAP_FACTOR = 2.5
RANGE_FACTOR = 2.0
SENSOR_STEP_C = 0.538       # the sensor's step, as in scripts/score_pi_apps_session.py: printed for context, not part of the rule
ROUND = 9                   # float-fuzz guard for the claim-rule comparisons
PROTECTED_DIR = "_pi_runs"
TOP_NAMES = 5

LABEL_REAL = "EXPLORATORY. NOT VALIDATED."
LABEL_SYNTHETIC = "SYNTHETIC DATA. NOT A RESULT. Made by a test; never cite or commit this output as a finding."

RUNNER_HARD = ("app_not_started", "exited_early", "guard", "interrupted")
RUNNER_SOFT = ("rest_incomplete",)
HARD_ORDER = ("not_run", "app_not_started", "exited_early", "guard", "interrupted", "insufficient_data", "gaps", "name_mismatch",
              "control_contaminated")
CORES_HEADING = "## Per-core busy % and process count (secondary, descriptive)"
NO_DIFFERENCE = "no difference detectable at this sample size"
WORDING = "followed by a rise of X C relative to the pre-window in these trials on this board"


class InputError(Exception):
    """An input file or argument is not acceptable. Messages name files by base name only."""


# --------------------------------------------------------------------------
# Reading
# --------------------------------------------------------------------------
def _is_num(x: Any) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _reject_constant(name: str) -> Any:
    raise ValueError("non-finite constant %s" % name)


def read_jsonl(path: Any, label: str) -> Tuple[List[Dict[str, Any]], List[int], str]:
    """([records], [numbers of the lines that are not a JSON object], sha256 of the bytes). Blank lines are ignored."""
    try:
        with open(path, "rb") as handle:
            raw = handle.read()
    except OSError as exc:
        raise InputError("%s %s: cannot be read (%s)" % (label, Path(path).name, type(exc).__name__))
    records: List[Dict[str, Any]] = []
    bad: List[int] = []
    for number, line in enumerate(raw.split(b"\n"), 1):
        line = line.strip()
        if not line:
            continue
        try:
            rec = json.loads(line.decode("utf-8"), parse_constant=_reject_constant)
        except (UnicodeDecodeError, ValueError):
            bad.append(number)
            continue
        if not isinstance(rec, dict):
            bad.append(number)
            continue
        records.append(rec)
    return records, bad, hashlib.sha256(raw).hexdigest()


def _mean(values: Sequence[float]) -> Optional[float]:
    return math.fsum(values) / len(values) if values else None


def _slope_per_second(points: Sequence[Tuple[float, float]]) -> Optional[float]:
    n = len(points)
    if n < 2:
        return None
    mx = math.fsum(x for x, _ in points) / n
    my = math.fsum(y for _, y in points) / n
    sxx = math.fsum((x - mx) ** 2 for x, _ in points)
    if sxx == 0:
        return None
    return math.fsum((x - mx) * (y - my) for x, y in points) / sxx


class _Samples:
    """Logger samples in time order, with closed or half-open windows."""

    def __init__(self, samples: List[Dict[str, Any]]):
        self.rows = sorted(samples, key=lambda r: r["t_epoch_ms"])
        self.times = [r["t_epoch_ms"] for r in self.rows]

    def window(self, lo: int, hi: int, closed_hi: bool = True) -> List[Dict[str, Any]]:
        i = bisect.bisect_left(self.times, lo)
        j = bisect.bisect_right(self.times, hi) if closed_hi else bisect.bisect_left(self.times, hi)
        return self.rows[i:j]


def _core_order(name: str) -> Tuple[int, int, str]:
    return (0, int(name), name) if name.isascii() and name.isdigit() else (1, 0, name)


def _core_ids(rows: Sequence[Mapping[str, Any]]) -> List[str]:
    """Every core named in the cores_pct of any logger sample (whatever its value), in numeric order."""
    seen = set()
    for r in rows:
        cores = r.get("cores_pct")
        if isinstance(cores, dict):
            seen.update(k for k in cores if isinstance(k, str))
    return sorted(seen, key=_core_order)


def _temps(rows: Sequence[Mapping[str, Any]]) -> List[Tuple[int, float]]:
    return [(r["t_epoch_ms"], float(r["temp_c"])) for r in rows if _is_num(r.get("temp_c"))]


def _field(rows: Sequence[Mapping[str, Any]], getter) -> List[float]:
    out = []
    for r in rows:
        try:
            value = getter(r)
        except (KeyError, TypeError):
            continue
        if _is_num(value):
            out.append(float(value))
    return out


# --------------------------------------------------------------------------
# The analysis
# --------------------------------------------------------------------------
def _runner_view(events: Sequence[Mapping[str, Any]]) -> Dict[str, Any]:
    start = next((e for e in events if e.get("type") == "start"), None)
    if start is None or start.get("format") != EVENTS_FORMAT:
        raise InputError("the runner log has no start record of format %d" % EVENTS_FORMAT)
    trials: Dict[int, Dict[str, Any]] = {}
    guard_stops, warnings = [], 0
    baseline, end_reason, completed = None, None, None
    for e in events:
        kind, idx = e.get("type"), e.get("index")
        if kind == "trial_start" and isinstance(idx, int):
            trials[idx] = {"id": e.get("id"), "index": idx, "kind": e.get("kind"), "program": e.get("program"), "events": {}}
        elif kind in ("run_start", "run_end", "rest_start", "rest_end", "trial_end", "app_start", "app_stop", "app_skipped") and idx in trials:
            trials[idx]["events"].setdefault(kind, e)
        elif kind == "guard_stop":
            guard_stops.append({k: e.get(k) for k in ("reason", "phase", "program", "id", "reading", "limit")})
        elif kind == "warning":
            warnings += 1
        elif kind == "opening_end":
            baseline = e.get("baseline_c")
        elif kind == "end":
            end_reason, completed = e.get("reason"), e.get("trials_completed")
    if not trials and not start.get("order"):
        raise InputError("the runner log has no trials")
    return {"start": start, "trials": trials, "guard_stops": guard_stops, "warnings": warnings, "baseline": baseline,
            "end_reason": end_reason, "completed": completed}


def _ground_truth(rows: Sequence[Mapping[str, Any]], kind: Optional[str]) -> Tuple[Optional[str], Optional[float], int]:
    names: List[str] = []
    for r in rows:
        if r.get("warmup") or not isinstance(r.get("top"), list) or not r["top"]:
            continue
        entries = [e for e in r["top"] if isinstance(e, dict) and isinstance(e.get("name"), str)]
        if not entries:
            continue
        if kind == "mem":
            entries = [e for e in entries if _is_num(e.get("rss_pct"))]
            if not entries:
                continue
            best = sorted(entries, key=lambda e: (-e["rss_pct"], -(e["cpu_pct"] if _is_num(e.get("cpu_pct")) else 0.0), e["name"]))[0]
        else:
            best = entries[0]
        names.append(best["name"])
    if not names:
        return None, None, 0
    counts = Counter(names)
    name = sorted(counts, key=lambda n: (-counts[n], n))[0]
    return name, counts[name] / len(names), len(names)


def _trial_metrics(tr: Dict[str, Any], samples: _Samples, interval_ms: float, info: Mapping[str, Any],
                   expected_all: set, rx: Optional[_Samples]) -> Dict[str, Any]:
    ev = tr["events"]
    rs_ev = ev.get("run_start")
    trial_end = ev.get("trial_end") or {}
    rest_end = ev.get("rest_end") or {}
    flags_runner = list(trial_end.get("flags") or [])
    hard = [f for f in flags_runner if f not in RUNNER_SOFT]
    soft = [f for f in flags_runner if f in RUNNER_SOFT]
    out: Dict[str, Any] = {"id": tr["id"], "index": tr["index"], "position": tr["index"], "kind": tr["kind"], "program": tr["program"],
                           "block": _block(tr["id"]), "rest_s": rest_end.get("rest_s"), "rest_incomplete": bool(rest_end.get("rest_incomplete")),
                           "expected_comm": None}
    program_info = info.get(tr["program"]) if tr["program"] else None
    if program_info:
        out["expected_comm"] = program_info.get("expected_comm")
    metrics: Dict[str, Any] = {k: None for k in ("start_temp_c", "pre_mean_c", "last60_mean_c", "temp_rise_300", "slope_c_per_min", "max_temp_c",
                                                 "mean_cpu_pct", "mean_mem_pct", "mean_n_active", "mean_self_cpu_pct",
                                                 "mean_unattributed_pct", "top_name", "top_name_share", "mean_n_total", "min_n_total",
                                                 "max_n_total", "pre_mean_n_total", "delta_n_total")}
    metrics["per_name_cpu_pct"] = {}
    metrics["per_core_busy_pct"] = {}
    metrics["throttled_hex_seen"] = []
    analysis_flags: List[str] = []
    if rs_ev is None:
        analysis_flags.append("not_run")
    else:
        rs = rs_ev["t_epoch_ms"]
        run_ms = int(round(rs_ev.get("run_s", 300) * 1000))
        pre = _temps(samples.window(rs - PRE_S * 1000, rs, closed_hi=False))
        last = _temps(samples.window(rs + run_ms - LAST_S * 1000, rs + run_ms))
        need_pre = math.ceil(MIN_SHARE * PRE_S * 1000 / interval_ms - 1e-9)
        need_last = math.ceil(MIN_SHARE * LAST_S * 1000 / interval_ms - 1e-9)
        pre_mean = _mean([v for _, v in pre]) if len(pre) >= need_pre else None
        last_mean = _mean([v for _, v in last]) if len(last) >= need_last else None
        metrics["pre_mean_c"], metrics["last60_mean_c"], metrics["start_temp_c"] = pre_mean, last_mean, pre_mean
        if pre_mean is not None and last_mean is not None:
            metrics["temp_rise_300"] = last_mean - pre_mean
        else:
            analysis_flags.append("insufficient_data")
        first = _temps(samples.window(rs, rs + SLOPE_S * 1000))
        if len(first) >= SLOPE_MIN_READINGS:
            slope = _slope_per_second([((t - rs) / 1000.0, v) for t, v in first])
            metrics["slope_c_per_min"] = None if slope is None else slope * 60.0
        whole = _temps(samples.window(rs, rs + run_ms))
        metrics["max_temp_c"] = max((v for _, v in whole), default=None)
        # gaps: the logger must have covered [run_start - 60 s, run_start + run_s] without a hole over 2.5 intervals
        lo, hi = rs - PRE_S * 1000, rs + run_ms
        points = [lo] + [r["t_epoch_ms"] for r in samples.window(lo, hi)] + [hi]
        if max(b - a for a, b in zip(points, points[1:])) > GAP_FACTOR * interval_ms:
            analysis_flags.append("gaps")
        sec = [r for r in samples.window(rs + OFFSET_S * 1000, rs + run_ms) if not r.get("warmup")]
        metrics["mean_cpu_pct"] = _mean(_field(sec, lambda r: r["cpu_pct"]))
        metrics["mean_mem_pct"] = _mean(_field(sec, lambda r: r["mem_pct"]))
        metrics["mean_n_active"] = _mean(_field(sec, lambda r: r["procs"]["n_active"]))
        metrics["mean_self_cpu_pct"] = _mean(_field(sec, lambda r: r["self"]["cpu_pct"]))
        metrics["mean_unattributed_pct"] = _mean(_field(sec, lambda r: r["unattributed_cpu_pct"]))
        # per core and total process count: secondary and descriptive, the same window; a null or missing reading is skipped
        metrics["per_core_busy_pct"] = {c: _mean(_field(sec, lambda r, c=c: r["cores_pct"][c])) for c in _core_ids(samples.rows)}
        run_totals = _field(sec, lambda r: r["procs"]["n_total"])
        pre_totals = _field([r for r in samples.window(rs - PRE_S * 1000, rs, closed_hi=False) if not r.get("warmup")],
                            lambda r: r["procs"]["n_total"])
        metrics["mean_n_total"] = _mean(run_totals)
        metrics["min_n_total"] = min(run_totals, default=None)
        metrics["max_n_total"] = max(run_totals, default=None)
        metrics["pre_mean_n_total"] = _mean(pre_totals)
        if run_totals and pre_totals:
            metrics["delta_n_total"] = metrics["mean_n_total"] - metrics["pre_mean_n_total"]
        per_name: Dict[str, List[float]] = {}
        with_top = [r for r in sec if isinstance(r.get("top"), list)]
        sums: Dict[str, float] = {}
        for r in with_top:
            row_sum: Dict[str, float] = {}
            for e in r["top"]:
                if isinstance(e, dict) and isinstance(e.get("name"), str) and _is_num(e.get("cpu_pct")):
                    row_sum[e["name"]] = row_sum.get(e["name"], 0.0) + float(e["cpu_pct"])
            for name, v in row_sum.items():
                sums.setdefault(name, 0.0)
                per_name.setdefault(name, []).append(v)
        if with_top:
            means = {n: math.fsum(v) / len(with_top) for n, v in per_name.items()}
            best = sorted(means, key=lambda n: (-means[n], n))[:TOP_NAMES]
            metrics["per_name_cpu_pct"] = {n: round(means[n], 4) for n in best}
        wide = samples.window(rs - PRE_S * 1000, rs + run_ms)
        metrics["throttled_hex_seen"] = sorted({r["hw"]["throttled_hex"] for r in wide
                                               if isinstance(r.get("hw"), dict) and isinstance(r["hw"].get("throttled_hex"), str)})
        # ground truth
        if "app_not_started" not in flags_runner:
            kind = program_info.get("kind") if program_info else None
            truth_rows = samples.window(rs + GROUND_SKIP_S * 1000, rs + run_ms)
            name, share, n_rows = _ground_truth(truth_rows, kind)
            metrics["top_name"], metrics["top_name_share"] = name, share
            if n_rows == 0:
                if "insufficient_data" not in analysis_flags:
                    analysis_flags.append("insufficient_data")
            elif tr["kind"] == "control":
                if name in expected_all:
                    analysis_flags.append("control_contaminated")
            elif program_info and name != program_info.get("expected_comm"):
                analysis_flags.append("name_mismatch")
        if rx is not None:
            window = rx.window(rs + run_ms - LAST_S * 1000, rs + run_ms)
            vals = [r["_temp"] for r in window]
            mean = _mean(vals)
            out["receiver_check"] = {"n": len(vals), "mean_c": mean,
                                     "minus_logger_c": None if mean is None or last_mean is None else mean - last_mean}
    if out["rest_incomplete"] and "rest_incomplete" not in soft:       # the rest event is as good a source as the trial's flag list
        soft.append("rest_incomplete")
    hard_all = [f for f in HARD_ORDER if f in hard or f in analysis_flags] + [f for f in hard if f not in HARD_ORDER]
    out.update(metrics)
    out["hard_flags"] = hard_all
    out["soft_flags"] = soft
    out["flags"] = hard_all + soft
    out["valid"] = not hard_all and out["temp_rise_300"] is not None
    return out


def _block(trial_id: Any) -> Optional[int]:
    m = re.search(r"_b(\d+)$", trial_id) if isinstance(trial_id, str) else None
    return int(m.group(1)) if m else None


def _program_summaries(trials: List[Dict[str, Any]], info: Mapping[str, Any], drift: Optional[float]) -> List[Dict[str, Any]]:
    names: List[str] = []
    for t in trials:
        if t["kind"] == "program" and t["program"] and t["program"] not in names:
            names.append(t["program"])
    out = []
    for name in names:
        mine = [t for t in trials if t["program"] == name]
        valid = [t for t in mine if t["valid"]]
        rises = [t["temp_rise_300"] for t in valid]
        mean = _mean(rises)
        rng = (max(rises) - min(rises)) if len(rises) >= 2 else None
        above = None if mean is None or drift is None else bool(round(mean, ROUND) > round(drift, ROUND))
        if mean is None:
            statement = "%s: no valid trial (see the flags)" % name
        else:
            spread = "range %.2f C" % rng if rng is not None else "range n/a (one valid replicate)"
            statement = ("%s: followed by a rise of %.2f C relative to the pre-window in these trials on this board "
                         "(n=%d valid of %d, %s)" % (name, mean, len(valid), len(mine), spread))
            if drift is not None:
                statement += "; control drift %.2f C: %s it" % (drift, "above" if above else "not above")
        out.append({"program": name, "expected_comm": (info.get(name) or {}).get("expected_comm"), "kind": (info.get(name) or {}).get("kind"),
                    "n_trials": len(mine), "n_valid": len(valid), "rises": rises, "mean_rise": mean, "range": rng,
                    "start_temps_c": [t["start_temp_c"] for t in valid], "rest_incomplete_count": sum(1 for t in mine if t["rest_incomplete"]),
                    "above_control_drift": above, "statement": statement})
    return out


def _pairs(programs: List[Dict[str, Any]], drift: Optional[float]) -> List[Dict[str, Any]]:
    out = []
    ordered = sorted(programs, key=lambda p: p["program"])
    for i, a in enumerate(ordered):
        for b in ordered[i + 1:]:
            reasons = []
            for p in (a, b):
                if p["n_valid"] < 2:
                    reasons.append("needs 2 valid replicates of %s (has %d)" % (p["program"], p["n_valid"]))
            if drift is None:
                reasons.append("needs a valid control trial (has none)")
            entry: Dict[str, Any] = {"a": a["program"], "b": b["program"], "difference": None, "twice_larger_range": None,
                                     "control_drift": drift, "claim": False}
            if reasons:
                entry["text"] = "%s vs %s: cannot be evaluated: %s; %s" % (a["program"], b["program"], "; ".join(reasons), NO_DIFFERENCE)
            else:
                diff = abs(a["mean_rise"] - b["mean_rise"])
                thr = RANGE_FACTOR * max(a["range"], b["range"])
                entry.update(difference=diff, twice_larger_range=thr)
                entry["claim"] = bool(round(diff, ROUND) > round(thr, ROUND) and round(diff, ROUND) > round(drift, ROUND))
                hi, lo = (a, b) if a["mean_rise"] >= b["mean_rise"] else (b, a)
                if entry["claim"]:
                    entry["text"] = ("%s followed by a rise of %.2f C and %s by %.2f C relative to the pre-window in these trials on this board; "
                                     "the difference of %.2f C exceeds twice the larger replicate range (%.2f C) and the control drift (%.2f C)"
                                     % (hi["program"], hi["mean_rise"], lo["program"], lo["mean_rise"], diff, thr, drift))
                else:
                    entry["text"] = ("%s vs %s: %s (difference %.2f C; twice the larger replicate range %.2f C; control drift %.2f C)"
                                     % (a["program"], b["program"], NO_DIFFERENCE, diff, thr, drift))
            out.append(entry)
    return out


def analyse(log_records: Sequence[Mapping[str, Any]], event_records: Sequence[Mapping[str, Any]],
            receiver_records: Optional[Sequence[Mapping[str, Any]]] = None,
            provenance: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    log_start = next((r for r in log_records if r.get("type") == "start"), None)
    if log_start is None or log_start.get("schema_version") != LOGGER_SCHEMA:
        raise InputError("the logger file has no start record of schema version %d" % LOGGER_SCHEMA)
    rows = [dict(r) for r in log_records if r.get("type") == "sample" and isinstance(r.get("t_epoch_ms"), int)]
    if not rows:
        raise InputError("the logger file has no samples")
    samples = _Samples(rows)
    interval_s = log_start.get("interval_s")
    if _is_num(interval_s) and interval_s > 0:
        interval_ms = float(interval_s) * 1000.0
    elif len(samples.times) >= 2:
        diffs = sorted(b - a for a, b in zip(samples.times, samples.times[1:]))
        interval_ms = float(diffs[len(diffs) // 2])
    else:
        raise InputError("the logger interval cannot be determined")
    runner = _runner_view(list(event_records))
    start = runner["start"]
    info = start.get("programs") or {}
    expected_all = {v.get("expected_comm") for v in info.values() if isinstance(v, dict)}
    rx = None
    if receiver_records is not None:
        recv_rows = []
        for r in receiver_records:
            m = (r.get("measurements") or {}).get("cpu_temperature_c") if r.get("type") == "sample" else None
            if isinstance(m, dict) and _is_num(m.get("value")) and isinstance(m.get("measured_at_ms"), int):
                recv_rows.append({"t_epoch_ms": m["measured_at_ms"], "_temp": float(m["value"])})
        rx = _Samples(recv_rows)

    trials = [_trial_metrics(runner["trials"][i], samples, interval_ms, info, expected_all, rx) for i in sorted(runner["trials"])]
    started = {t["id"] for t in trials}
    order = [x for x in (start.get("order") or []) if isinstance(x, str)]
    for position, trial_id in enumerate(order):
        if trial_id not in started:
            trials.append({"id": trial_id, "index": position, "position": position, "kind": None, "program": None, "block": _block(trial_id),
                           "rest_s": None, "rest_incomplete": False, "expected_comm": None, "temp_rise_300": None, "start_temp_c": None,
                           "hard_flags": ["not_run"], "soft_flags": [], "flags": ["not_run"], "valid": False, "per_name_cpu_pct": {},
                           "per_core_busy_pct": {}, "throttled_hex_seen": []})
    trials.sort(key=lambda t: t["position"])

    controls = [t for t in trials if t["kind"] == "control"]
    control_rises = [t["temp_rise_300"] for t in controls if t["valid"]]
    drift = max(abs(r) for r in control_rises) if control_rises else None
    programs = _program_summaries(trials, info, drift)
    synthetic = bool(log_start.get("synthetic") is True or start.get("synthetic") is True)
    first_zero = [t for t in runner["trials"].values() if "run_start" in t["events"]]
    return {
        "report_format": REPORT_FORMAT,
        "synthetic": synthetic,
        "label": LABEL_SYNTHETIC if synthetic else LABEL_REAL,
        "provenance": dict(provenance or {}, logger_schema_version=LOGGER_SCHEMA, interval_s=interval_ms / 1000.0, n_samples=len(rows)),
        "constants": {"pre_s": PRE_S, "last_s": LAST_S, "slope_s": SLOPE_S, "offset_s": OFFSET_S, "ground_truth_skip_s": GROUND_SKIP_S,
                      "min_share": MIN_SHARE, "slope_min_readings": SLOPE_MIN_READINGS, "gap_factor": GAP_FACTOR,
                      "range_factor": RANGE_FACTOR, "sensor_step_c": SENSOR_STEP_C},
        "session": {"baseline_c": runner["baseline"], "end_reason": runner["end_reason"], "trials_completed": runner["completed"],
                    "trials_planned": len(order) or len(runner["trials"]), "trials_run": len(first_zero),
                    "guard_stops": runner["guard_stops"], "warnings": runner["warnings"],
                    "max_temp_c_limit": start.get("max_temp_c"), "max_mem_pct_limit": start.get("max_mem_pct")},
        "trials": trials,
        "programs": programs,
        "control": {"n_trials": len(controls), "n_valid": len(control_rises), "rises": control_rises, "drift": drift},
        "pairs": _pairs(programs, drift),
    }


# --------------------------------------------------------------------------
# The report
# --------------------------------------------------------------------------
def _f(x: Any, nd: int = 2) -> str:
    return "-" if x is None else ("%.*f" % (nd, x) if isinstance(x, float) else str(x))


def _cores_and_counts_section(rep: Mapping[str, Any]) -> List[str]:
    trials = rep["trials"]
    cores = sorted({c for t in trials for c in (t.get("per_core_busy_pct") or {})}, key=_core_order)
    L = [CORES_HEADING, "",
         "- Secondary and descriptive. Over [run_start + 60 s, run_start + run_s], the window of the other secondary metrics, warmup lines left out.",
         "- A missing or null reading is skipped, never counted as 0. A core with no number in a trial's window shows `-`.",
         "- Core columns: the mean busy % of each CPU core named anywhere in the logger file, over the lines that have a number for that core.",
         "- n_total: the processes counted by the sampler (design note D7). Its mean, minimum and maximum over the window, and the mean over the "
         "window minus the mean over the trial's own pre-window [run_start - 60 s, run_start).",
         "- These numbers are not part of the claim rule and carry no flag.", ""]
    head = "| %d | %s | %s | %s |"
    if cores:
        L += ["| # | id | kind | program | %s |" % " | ".join("core %s" % c for c in cores), "|---|---|---|---|" + "---|" * len(cores)]
        for t in trials:
            per = t.get("per_core_busy_pct") or {}
            L.append((head % (t["position"] + 1, t["id"], t["kind"] or "-", t["program"] or "-")) + " " +
                     " | ".join(_f(per.get(c)) for c in cores) + " |")
    else:
        L.append("- no per-core readings in the logger file")
    L += ["", "| # | id | kind | program | n_total mean | min | max | pre-window mean | mean minus pre-window mean |", "|---|---|---|---|---|---|---|---|---|"]
    for t in trials:
        L.append((head % (t["position"] + 1, t["id"], t["kind"] or "-", t["program"] or "-")) + " " + " | ".join([
            _f(t.get("mean_n_total")), _f(t.get("min_n_total"), 0), _f(t.get("max_n_total"), 0), _f(t.get("pre_mean_n_total")),
            _f(t.get("delta_n_total"))]) + " |")
    L.append("")
    return L


def render_markdown(rep: Mapping[str, Any]) -> str:
    L: List[str] = []
    if rep["synthetic"]:
        title = "# SYNTHETIC DATA. NOT A RESULT. Per-process trials: analysis"
    else:
        title = "# Per-process trials: analysis (%s)" % rep["label"]
    L += [title, "", "**%s**" % rep["label"], ""]
    prov = rep["provenance"]
    L += ["## Provenance", ""]
    for key in ("logger_file", "logger_sha256", "events_file", "events_sha256", "receiver_file", "receiver_sha256"):
        if prov.get(key):
            L.append("- %s: `%s`" % (key, prov[key]))
    L.append("- logger schema version %s, interval %s s, %d samples" % (prov["logger_schema_version"], _f(prov["interval_s"], 3), prov["n_samples"]))
    bad = prov.get("unparseable_lines")
    if bad:
        L.append("- lines that are not JSON objects: logger %d, events %d, receiver %d" % (len(bad.get("logger", [])), len(bad.get("events", [])),
                                                                                          len(bad.get("receiver", []))))
    s = rep["session"]
    L += ["", "## Session", "",
          "- opening baseline: %s C; end reason: %s; trials run %s of %s planned; completed %s" % (
              _f(s["baseline_c"], 3), s["end_reason"], s["trials_run"], s["trials_planned"], s["trials_completed"]),
          "- guard limits: %s C, %s %% memory used; warnings logged: %d" % (_f(s["max_temp_c_limit"]), _f(s["max_mem_pct_limit"]), s["warnings"])]
    for g in s["guard_stops"]:
        L.append("- GUARD STOP: %s during %s (program %s), reading %s, limit %s" % (g.get("reason"), g.get("phase"), g.get("program"), g.get("reading"), g.get("limit")))
    L += ["", "## Trials", "", "| # | id | kind | program | start C | rise_300 C | slope C/min | max C | cpu % | mem % | active | top process (share) | rest s | flags |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for t in rep["trials"]:
        top = "-" if t.get("top_name") is None else "%s (%s)" % (t["top_name"], _f(t["top_name_share"], 2))
        L.append("| %d | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
            t["position"] + 1, t["id"], t["kind"] or "-", t["program"] or "-", _f(t.get("start_temp_c")), _f(t.get("temp_rise_300")),
            _f(t.get("slope_c_per_min")), _f(t.get("max_temp_c")), _f(t.get("mean_cpu_pct")), _f(t.get("mean_mem_pct")),
            _f(t.get("mean_n_active")), top, _f(t.get("rest_s"), 1), ", ".join(t["flags"]) or "none"))
    L += ["", "The start temperature is the mean of each trial's own pre-window, a covariate: a trial that begins above the session baseline is not "
          "corrected, only marked. `rise_300` is a FIXED-TIME measure (last minute of the 300 s run minus the pre-window), not a steady-state value.", ""]
    L += _cores_and_counts_section(rep)
    L += ["## Programs", "", "| program | expected process | kind | valid / trials | mean rise C | range C | rest_incomplete |", "|---|---|---|---|---|---|---|"]
    for p in rep["programs"]:
        L.append("| %s | %s | %s | %d / %d | %s | %s | %d |" % (p["program"], p["expected_comm"], p["kind"], p["n_valid"], p["n_trials"],
                                                                _f(p["mean_rise"]), _f(p["range"]), p["rest_incomplete_count"]))
    L.append("")
    for p in rep["programs"]:
        L.append("- " + p["statement"])
    c = rep["control"]
    L += ["", "## Control drift", "",
          "- valid control trials: %d of %d; their rises: %s C" % (c["n_valid"], c["n_trials"], ", ".join(_f(r) for r in c["rises"]) or "none"),
          "- drift (the largest absolute control rise): %s C" % _f(c["drift"]), ""]
    L += ["## Comparisons", ""]
    for p in rep["pairs"]:
        L.append("- " + p["text"])
    if not rep["pairs"]:
        L.append("- fewer than two programs: nothing to compare")
    L += ["", "For context only, the temperature sensor's step is %s C; it is not part of the rule." % SENSOR_STEP_C, "", "## Flags", ""]
    flagged = [t for t in rep["trials"] if t["flags"]]
    for t in flagged:
        L.append("- %s: %s%s" % (t["id"], ", ".join(t["flags"]), "" if t["hard_flags"] else " (soft: the trial stays in the rule)"))
    if not flagged:
        L.append("- none")
    L += ["", "## Wording and limits", "",
          "- Any result is worded: **%s**. It describes what followed in these trials; it says nothing about why, and nothing about other boards or programs." % WORDING,
          "- The claim rule is a rule of thumb we chose, not a statistical test: a difference between two programs is reported only if it exceeds "
          "twice the larger replicate range AND the control drift. Otherwise: \"%s\". With two replicates a range is the gap between two numbers." % NO_DIFFERENCE,
          "- Trials with a hard flag are left out of the rule and listed above. A soft flag (rest_incomplete) keeps the trial in and marks it.",
          "- The logger lists only the top processes of each sample, so per-name means are lower bounds and the memory-program name check can only see "
          "processes that were listed.",
          "- One board, one session, a fixed trial order interleaved to spread drift; heat left from earlier trials is recorded as the start temperature, not removed.",
          "- No curve is fitted and the frozen model is untouched. The raw throttled values seen are listed in the JSON, not interpreted.", ""]
    return "\n".join(L)


# --------------------------------------------------------------------------
# Command line
# --------------------------------------------------------------------------
def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="analyze_pi_proc_trials", description="Offline analysis of the per-program trials (reads two files, changes nothing).")
    p.add_argument("--logger", required=True, help="the local file of pi/proc_logger.py")
    p.add_argument("--events", required=True, help="the event log of pi/run_trials.py")
    p.add_argument("--receiver", default=None, help="optional receiver run log, used only for a temperature cross-check")
    p.add_argument("--out-md", default=None, help="write the markdown report here (created exclusively)")
    p.add_argument("--out-json", default=None, help="write the JSON report here (created exclusively)")
    return p


def _check_out(raw: Optional[str], inputs: Sequence[Path]) -> Optional[Path]:
    if raw is None:
        return None
    path = Path(raw)
    resolved = path.resolve()
    if PROTECTED_DIR in resolved.parts:
        raise InputError("refusing to write into a %s folder (the recorded runs are read-only): %s" % (PROTECTED_DIR, path.name))
    if any(resolved == i.resolve() for i in inputs):
        raise InputError("an output file may not be one of the inputs: %s" % path.name)
    if path.exists():
        raise InputError("the output file exists and will not be overwritten: %s" % path.name)
    return path


def _write_new(path: Path, text: str) -> None:
    try:
        with open(path, "xb") as handle:
            handle.write(text.encode("utf-8"))
    except FileExistsError:
        raise InputError("the output file exists and will not be overwritten: %s" % path.name)
    except OSError as exc:
        raise InputError("cannot create %s (%s)" % (path.name, type(exc).__name__))


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    inputs = [Path(args.logger), Path(args.events)] + ([Path(args.receiver)] if args.receiver else [])
    try:
        out_md = _check_out(args.out_md, inputs)
        out_json = _check_out(args.out_json, inputs)
        log, bad_log, sha_log = read_jsonl(args.logger, "logger file")
        events, bad_events, sha_events = read_jsonl(args.events, "events file")
        receiver, bad_rx, sha_rx = (read_jsonl(args.receiver, "receiver file") if args.receiver else (None, [], None))
        provenance: Dict[str, Any] = {"logger_file": Path(args.logger).name, "logger_sha256": sha_log, "events_file": Path(args.events).name,
                                      "events_sha256": sha_events, "unparseable_lines": {"logger": bad_log, "events": bad_events, "receiver": bad_rx}}
        if args.receiver:
            provenance.update(receiver_file=Path(args.receiver).name, receiver_sha256=sha_rx)
        report = analyse(log, events, receiver, provenance)
        text = render_markdown(report)
        json_text = json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n"
        if out_md is not None:
            _write_new(out_md, text)
        if out_json is not None:
            _write_new(out_json, json_text)
        for path, sha in zip(inputs, [sha_log, sha_events] + ([sha_rx] if args.receiver else [])):
            if read_jsonl(path, "input")[2] != sha:
                raise InputError("an input file changed while it was being analysed: %s" % path.name)
    except InputError as exc:
        print("ERROR " + str(exc), file=sys.stderr)
        return 2
    sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
