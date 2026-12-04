#!/usr/bin/env python3
"""
SCORER of the blind Pi session of 2026-12-06, exactly as pre-registered in notes/PI_PHASE1_PREREG_2026-12-04.md (section 4). It scores the
new session ONCE and writes ONE new report (markdown and JSON). Standard library only. No network, no subprocess, no Pi. It tunes nothing:
there is no option for a model, a parameter, a window, a threshold, an interval or a stratum; every number that decides something is a
constant of this file (or of scripts/pi_interval_stats.py) written from the note.

    python -I -B scripts/score_pi_blind_session.py --receiver RECEIVER.jsonl --stimulus STIMULUS.jsonl [--logger LOGGER.jsonl] \
        --out-md notes/PI_BLIND_SESSION_RESULTS_2026-12-06.md --out-json notes/PI_BLIND_SESSION_RESULTS_2026-12-06.json

STATUS: the rules are registered before the data exist. The session is blind to the models and to the schedule; it is NOT blind to the
analyst who wrote the rules after seeing three other sessions. One board, one room. The Pi 3 B+ has no electrical-draw measurement: only
CPU %, memory % and temperature are used.

WHAT IT READS (opened for reading only, hashed before scoring and again after, never changed): the two model files and the pre-registration
note (each pinned by its SHA-256 with CRLF replaced by LF), and the new files named on the command line: the receiver log and the load
runner's event log (the primary, scored stream) and, if given, the logger file (read only for the hardware rows of QW-2).

WHAT IT WRITES. Only --out-md and --out-json, each created with open(path, "x"): an existing file is refused, a path containing _pi_runs
or _formula is refused, an output may not be an input and may not sit in the folder of an input.

CHOICES THE NOTE LEFT OPEN (declared here and in the freeze note; each is the smallest reading of the note):
  * A schedule that differs from the registered table, a session that ended early, a session with more than 5 % ineligible in-span pairs
    and an opening window that did not settle are LABELLED in the report and still scored; nothing is thrown away.
  * A stimulus log with no end record is closed at its last stamp and labelled; the span is then not the runner's own.
  * The oracle removed share and the leftover ratio use the origins that have an oracle (all of them unless a CPU value is missing).
  * One bootstrap draw set per interval (a fresh random.Random(20261204) for each interval; the same block draws for both models).
  * QW-1 level window: from 60 s after the start of the opening phase to the start of the next phase (half-open).
  * QW-2 rows: the logger's hardware rows whose sample time lies inside the scored span; a row without a readable clock or flag value is
    listed and not counted.
  * The clock effect of QW-2 is looked at on the origins of the hot-hold phase only, with the clock value of the receiver sample.

EXIT CODES. 0 done; 2 bad input or arguments; 3 a refusal (a pinned file differs, a reading is off the sensor lattice).
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import math
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

ROOT = Path(__file__).resolve().parents[1]

# --------------------------------------------------------------------------
# Pins (SHA-256 of the file with CRLF replaced by LF)
# --------------------------------------------------------------------------
PIN_EVAL_TOOL = "bb985ff5af3515096f3cfef673fb53884085fe1eb64809e425b1bca5e82cc715"
PIN_STATS = "810a2767c1a74533c53f9fd25d2404b23a7901861b54bb9470e3318897b7dc17"
PIN_PREREG = "3e2171d383df463ccbd9c77f7e0b270685678c615f4a844d5f28833a875a4e34"
PREREG_PATH = "notes/PI_PHASE1_PREREG_2026-12-04.md"


class InputError(Exception):
    """An input file or argument is not acceptable (messages name files by their base name only)."""


class RefusalError(Exception):
    """A refusal (exit 3)."""


class PinError(RefusalError):
    """A pinned file is not the pinned one."""


def sha256_lf(path: Any) -> str:
    with open(path, "rb") as handle:
        data = handle.read()
    return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()


def _load_pinned(name: str, module_name: str, pin: str) -> Any:
    path = ROOT / "scripts" / name
    if sha256_lf(path) != pin:
        raise PinError("%s differs from the pinned file" % name)
    spec = importlib.util.spec_from_file_location(module_name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


S = _load_pinned("pi_interval_stats.py", "pi_interval_stats_for_blind_scorer", PIN_STATS)
EV = S.EV

# --------------------------------------------------------------------------
# Constants fixed by the note (section 4). Do not change them to fit data.
# --------------------------------------------------------------------------
FORMAT = 1
STATUS_LINE = ("BLIND SESSION RESULT. Rules registered in " + PREREG_PATH + ". Blind to the models and the schedule, not to the analyst. "
               "No electrical-draw measurement exists on a Pi 3 B+.")
PROTECTED = ("_pi_runs", "_formula")
STEP_C = EV.STEP_C
ROUND = EV.ROUND

# The registered schedule (section 4.3): name, kind, level in percent, seconds.
SCHEDULE: Tuple[Tuple[str, str, int, int], ...] = (
    ("open_idle", "idle", 0, 600), ("p01", "cpu", 35, 150), ("p02", "cpu", 85, 40), ("p03", "cpu", 10, 120), ("p04", "cpu", 60, 240),
    ("p05", "cpu", 100, 25), ("p06", "idle", 0, 90), ("p07", "cpu", 20, 200), ("p08", "cpu", 70, 60), ("p09", "cpu", 45, 180),
    ("p10", "cpu", 95, 120), ("p11", "cpu", 5, 60), ("p12", "idle", 0, 360), ("p13", "cpu", 55, 30), ("p14", "cpu", 30, 270),
    ("p15", "cpu", 80, 90), ("p16", "idle", 0, 300), ("hot_hold", "cpu", 100, 300), ("close_rest", "idle", 0, 600))
OPEN_PHASE, HOT_PHASE = "open_idle", "hot_hold"

# Section 4.5, 4.10
SETTLE_WINDOW_MS = 300_000
SETTLE_RANGE_C = 2 * STEP_C                       # two sensor steps
DEGRADED_SHARE = 0.05

# Section 4.7 (QW-1)
IDLE_FROM_MS = 60_000
OLD_IDLE_LEVELS_C = {"run1": 48.440, "monday": 49.180, "saturday": 47.323}      # [DGR:276]
PREWINDOW_RANGE_C = 0.968                                                        # [DGR:277]
SHIFT_MIN_C = STEP_C                                                              # "at least one step"
SHIFT_FACTOR = 2.0                                                                # "at least twice the repeat range"
SHIFT_NONE_BELOW_C = 0.5 * STEP_C

# Section 4.9 (QW-2)
HOT_C = 61.0
ENGAGED_ROWS = 3
NOT_ENGAGED_ROWS = 10
CLOCK_ENGAGED_MAX_HZ = 1.25e9
CLOCK_FULL_MIN_HZ = 1.39e9
BIT_SOFT_ACTIVE = 0x8
BIT_THROTTLED_NOW = 0x4
CLOCK_EFFECT_C = STEP_C                                                           # "at least 0.538 C"

# Section 4.8 (predictions)
BP1_MIN_RATIO = 1.05
BP2_MIN_RATIO = 1.00
BP3_MIN_REMOVED = 0.5
BP4_MIN_BIAS_C = 0.1 * STEP_C
BP5_MAX_RATIO = 0.95


def _r(x: float) -> float:
    return round(x, ROUND)


# --------------------------------------------------------------------------
# Schedule and labels
# --------------------------------------------------------------------------
def check_schedule(records: Sequence[Mapping[str, Any]]) -> Dict[str, Any]:
    starts = sorted((r for r in records if r.get("type") == "phase_start" and EV._is_int(r.get("index"))), key=lambda r: r["index"])
    mismatches: List[str] = []
    for i, rec in enumerate(starts):
        if i >= len(SCHEDULE):
            mismatches.append("phase %d (%s) is beyond the registered schedule" % (i, rec.get("name")))
            continue
        name, kind, level, secs = SCHEDULE[i]
        ok = (rec.get("name") == name and rec.get("kind") == kind and EV._is_num(rec.get("level")) and EV._is_num(rec.get("duration_s"))
              and float(rec["level"]) == float(level) and abs(float(rec["duration_s"]) - secs) < 1e-9 and rec["index"] == i)
        if not ok:
            mismatches.append("phase %d: logged (%s, %s, %s, %s) against registered (%s, %s, %s, %s)" % (
                i, rec.get("name"), rec.get("kind"), rec.get("level"), rec.get("duration_s"), name, kind, level, secs))
    return {"registered": len(SCHEDULE), "logged": len(starts), "mismatches": mismatches, "matches": not mismatches}


def end_reason(records: Sequence[Mapping[str, Any]]) -> Tuple[Optional[str], Optional[int]]:
    ends = [r for r in records if r.get("type") == "end"]
    if not ends:
        return None, None
    last = ends[-1]
    return (last.get("reason") if isinstance(last.get("reason"), str) else None), (last.get("phases_completed") if EV._is_int(last.get("phases_completed")) else None)


def close_if_unfinished(records: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], bool]:
    """A stimulus log with no end record is closed at its last stamp (labelled); otherwise unchanged."""
    if any(r.get("type") == "end" for r in records):
        return records, False
    stamps = [r["t_epoch_ms"] for r in records if EV._is_int(r.get("t_epoch_ms"))]
    if not stamps:
        return records, False
    return records + [{"type": "end", "reason": "no end record", "t_epoch_ms": max(stamps)}], True


# --------------------------------------------------------------------------
# QW-1 (section 4.7)
# --------------------------------------------------------------------------
def qw1_idle_level(readings: Sequence[Any], phases: Sequence[Any], end_ms: int) -> Dict[str, Any]:
    t0 = phases[0].t_ms
    t1 = phases[1].t_ms if len(phases) > 1 else end_ms
    window = [r.temp for r in readings if t0 + IDLE_FROM_MS <= r.t_ms < t1]
    last = [r.temp for r in readings if max(t0, t1 - SETTLE_WINDOW_MS) <= r.t_ms < t1]
    rng = (max(last) - min(last)) if last else None
    out: Dict[str, Any] = {"phase": phases[0].name, "window_ms": [t0 + IDLE_FROM_MS, t1], "n_readings": len(window),
                           "l_open_c": (math.fsum(window) / len(window)) if window else None, "settle_range_c": rng,
                           "settled": (rng is not None and _r(rng) <= _r(SETTLE_RANGE_C)), "old_levels_c": dict(OLD_IDLE_LEVELS_C)}
    if out["l_open_c"] is None:
        out.update({"class": "NOT EVALUABLE", "range_c": None})
        return out
    levels = list(OLD_IDLE_LEVELS_C.values()) + [out["l_open_c"]]
    rng4 = max(levels) - min(levels)
    twice = SHIFT_FACTOR * PREWINDOW_RANGE_C
    if _r(rng4) >= _r(SHIFT_MIN_C) and _r(rng4) >= _r(twice):
        cls = "CONSISTENT WITH"
    elif _r(rng4) < _r(SHIFT_NONE_BELOW_C):
        cls = "INCONSISTENT WITH"
    else:
        cls = "NOT DECIDABLE"
    old = list(OLD_IDLE_LEVELS_C.values())
    out.update({"class": cls, "range_c": rng4, "thresholds_c": {"at_least": SHIFT_MIN_C, "twice_repeat_range": twice, "none_below": SHIFT_NONE_BELOW_C},
                "class_changes_if_below_c": max(old) - twice, "class_changes_if_above_c": min(old) + twice})
    return out


# --------------------------------------------------------------------------
# QW-2 (section 4.9)
# --------------------------------------------------------------------------
def _hz(x: Any) -> Optional[float]:
    if EV._is_num(x):
        return float(x)
    if isinstance(x, str):
        try:
            v = float(x)
        except ValueError:
            return None
        return v if math.isfinite(v) else None
    return None


def _flags(x: Any) -> Optional[int]:
    if isinstance(x, str) and x.lower().startswith("0x"):
        try:
            return int(x, 16)
        except ValueError:
            return None
    return None


def hw_rows(records: Sequence[Mapping[str, Any]], span: Tuple[int, int]) -> List[Dict[str, Any]]:
    rows = []
    for rec in records:
        if rec.get("type") != "sample" or not isinstance(rec.get("hw"), dict) or not EV._is_int(rec.get("t_epoch_ms")) or not EV._is_num(rec.get("temp_c")):
            continue
        t = rec["t_epoch_ms"]
        if not span[0] <= t <= span[1]:
            continue
        hw = rec["hw"]
        rows.append({"t_ms": t, "temp_c": float(rec["temp_c"]), "clock_hz": _hz(hw.get("arm_clock_hz")), "flags": _flags(hw.get("throttled_hex")),
                     "throttled_hex": hw.get("throttled_hex")})
    return rows


def qw2_soft_limit(rows: Sequence[Mapping[str, Any]]) -> Dict[str, Any]:
    hot = [r for r in rows if _r(r["temp_c"]) >= _r(HOT_C)]
    usable = [r for r in hot if r["clock_hz"] is not None and r["flags"] is not None]
    engaged = [r for r in usable if (r["flags"] & BIT_SOFT_ACTIVE) or r["clock_hz"] <= CLOCK_ENGAGED_MAX_HZ]
    all_full = all(not (r["flags"] & BIT_SOFT_ACTIVE) and r["clock_hz"] >= CLOCK_FULL_MIN_HZ for r in usable)
    if len(engaged) >= ENGAGED_ROWS:
        cls = "engaged"
    elif len(usable) >= NOT_ENGAGED_ROWS and all_full:
        cls = "not engaged"
    else:
        cls = "NOT DECIDABLE"
    return {"class": cls, "n_hw_rows": len(rows), "n_hot_rows": len(hot), "n_usable_hot_rows": len(usable), "n_unreadable_hot_rows": len(hot) - len(usable),
            "n_engaged_rows": len(engaged), "bit2_rows": sum(1 for r in usable if r["flags"] & BIT_THROTTLED_NOW),
            "hot_rows": [{"t_ms": r["t_ms"], "temp_c": r["temp_c"], "clock_hz": r["clock_hz"], "throttled_hex": r["throttled_hex"]} for r in hot[:200]]}


def frequency_by_time(records: Sequence[Mapping[str, Any]]) -> Dict[int, float]:
    out: Dict[int, float] = {}
    for rec in records:
        if rec.get("type") != "sample" or not isinstance(rec.get("measurements"), dict):
            continue
        ms = rec["measurements"]
        te, fr = ms.get("cpu_temperature_c"), ms.get("cpu_frequency_khz")
        if isinstance(te, dict) and EV._is_int(te.get("measured_at_ms")) and isinstance(fr, dict) and EV._is_num(fr.get("value")):
            out[te["measured_at_ms"]] = float(fr["value"])
    return out


def qw2_clock_effect(pairs: Sequence[Any], models: Sequence[Any], freq: Mapping[int, float], hot_span: Optional[Tuple[int, int]]) -> Dict[str, Any]:
    if hot_span is None:
        return {"class": "NOT EVALUABLE", "reason": "no hot-hold phase"}
    cells: Dict[float, List[Any]] = {}
    for p in pairs:
        if hot_span[0] <= p.a.t_ms < hot_span[1] and p.a.t_ms in freq:
            cells.setdefault(freq[p.a.t_ms], []).append(p)
    big = {f: ps for f, ps in cells.items() if len(ps) >= EV.MIN_EVIDENCE}
    out: Dict[str, Any] = {"cells": {str(int(f)): len(ps) for f, ps in cells.items()}, "cells_with_100_pairs": len(big), "models": {}}
    if len(big) < 2:
        out["class"] = "NOT EVALUABLE"
        return out
    verdicts = []
    for m in models:
        bias = {f: math.fsum(EV.predict(m, p.a.temp, p.a.cpu, p.dt_s) - p.b.temp for p in ps) / len(ps) for f, ps in big.items()}
        spread = max(bias.values()) - min(bias.values())
        out["models"][m.id] = {"bias_by_clock_khz": {str(int(f)): b for f, b in bias.items()}, "spread_c": spread}
        verdicts.append(_r(spread) >= _r(CLOCK_EFFECT_C))
    out["class"] = "CONSISTENT WITH" if any(verdicts) else "NOT DECIDABLE"
    return out


# --------------------------------------------------------------------------
# Predictions (section 4.8)
# --------------------------------------------------------------------------
def _f0(table: Mapping[int, Mapping[str, Any]], h: int, stratum: str = "F0:all") -> Mapping[str, Any]:
    return table[h]["cells"][stratum]


def _pred(pid: str, text: str, evaluable: bool, met: bool, values: Mapping[str, Any]) -> Dict[str, Any]:
    status = "NOT EVALUABLE" if not evaluable else ("met" if met else "not met")
    return {"id": pid, "text": text, "status": status, "values": dict(values)}


def predictions(table: Mapping[int, Mapping[str, Any]]) -> List[Dict[str, Any]]:
    out = []
    c1 = _f0(table, 1)
    r1 = {m: c1["derived"][m]["ratio"] for m in S.CAUSAL}
    ev1 = c1["n"] >= S.MIN_EVIDENCE and all(v is not None for v in r1.values())
    out.append(_pred("BP1", "at 1 reading both v0 and v1 lose to hold-last: skill ratio >= 1.05", ev1,
                     ev1 and all(_r(v) >= BP1_MIN_RATIO for v in r1.values()), {"n": c1["n"], "ratio": r1}))
    c5 = _f0(table, 5)
    r5 = {m: c5["derived"][m]["ratio"] for m in S.CAUSAL}
    ev5 = c5["n"] >= S.MIN_EVIDENCE and all(v is not None for v in r5.values())
    out.append(_pred("BP2", "at 5 readings neither model beats hold-last: skill ratio >= 1.00 for both", ev5,
                     ev5 and all(_r(v) >= BP2_MIN_RATIO for v in r5.values()), {"n": c5["n"], "ratio": r5}))
    c100 = _f0(table, 100)
    rem = {m: c100["derived"][m]["removed_share"] for m in S.CAUSAL}
    n_or = {m: c100["derived"][m]["n_oracle"] for m in S.CAUSAL}
    ev3 = all(rem[m] is not None and n_or[m] >= S.MIN_EVIDENCE for m in S.CAUSAL)
    out.append(_pred("BP3", "at 100 readings the oracle removes at least half of the miss: removed share >= 0.5 for both models", ev3,
                     ev3 and all(_r(v) >= BP3_MIN_REMOVED for v in rem.values()), {"n_oracle": n_or, "removed_share": rem}))
    f5 = _f0(table, 1, "F5:idle_regime")
    bias = f5["variants"]["v0"]["bias"]
    ev4 = f5["n"] >= S.MIN_EVIDENCE and bias is not None
    out.append(_pred("BP4", "v0 leans warm when idle: bias in the idle regime >= 0.0538 C at one reading", ev4, ev4 and _r(bias) >= _r(BP4_MIN_BIAS_C),
                     {"n": f5["n"], "bias_c": bias}))
    r100 = c100["derived"]["v0"]["ratio"]
    ev5b = c100["n"] >= S.MIN_EVIDENCE and r100 is not None
    out.append(_pred("BP5", "at 100 readings v0 beats hold-last: skill ratio <= 0.95", ev5b, ev5b and _r(r100) <= S.BEAT_RATIO, {"n": c100["n"], "ratio_v0": r100}))
    return out


# --------------------------------------------------------------------------
# The session
# --------------------------------------------------------------------------
def score(receiver_records: Sequence[Mapping[str, Any]], stimulus_records: Sequence[Mapping[str, Any]],
          logger_records: Optional[Sequence[Mapping[str, Any]]], models: Sequence[Any]) -> Dict[str, Any]:
    readings = EV.readings_from_receiver(receiver_records)
    EV.validate_lattice(readings)
    stim, closed = close_if_unfinished(list(stimulus_records))
    pl = EV.parse_phase_log(stim)
    span = EV.span_of_phase_log(pl)
    ia, ic = EV.instants_run1(pl)
    blocks = EV.blocks_from_phases(pl)
    starts = [b.start_ms for b in blocks]
    schedule = check_schedule(stim)
    reason, completed = end_reason(stim)
    pairs, unscored = EV.eligible_pairs(readings, span)
    in_span = len(pairs) + len(unscored)
    share = (len(unscored) / in_span) if in_span else None
    one = EV.evaluate_one_step(pairs, models, ia, ic, blocks)
    crit = {m: EV.evaluate_criteria(m, one) for m in S.CAUSAL}
    table = S.interval_table(readings, span, models, ia, ic, starts)
    classes = S.f0_classes(table)
    qw1 = qw1_idle_level(readings, pl.phases, pl.end_ms)
    rows = hw_rows(logger_records, span) if logger_records is not None else []
    qw2 = qw2_soft_limit(rows)
    qw2["logger_given"] = logger_records is not None
    hot = [(b.start_ms, nxt) for b, nxt in zip(blocks, [x.start_ms for x in blocks[1:]] + [pl.end_ms]) if b.name == HOT_PHASE]
    qw2["clock_effect"] = (qw2_clock_effect(pairs, models, frequency_by_time(receiver_records), hot[0] if hot else None)
                           if qw2["class"] == "engaged" else {"class": "not applicable (the soft limit is not engaged)"})
    labels = {"partial": (reason != "completed" or schedule["logged"] < schedule["registered"] or completed is not None and completed < schedule["registered"]),
              "end_record_missing": closed, "schedule_mismatch": not schedule["matches"],
              "degraded": share is not None and share > DEGRADED_SHARE, "not_settled": not qw1["settled"]}
    return {"format": FORMAT, "status": STATUS_LINE, "labels": labels, "end_reason": reason, "phases_completed": completed, "schedule": schedule,
            "span_ms": list(span), "counts": {"readings": len(readings), "eligible_pairs": len(pairs), "in_span_pairs_not_scored": len(unscored),
                                              "in_span_ineligible_share": share, "blocks": len(blocks),
                                              "blocks_with_5_pairs": sum(1 for c in EV.assign_blocks(pairs, blocks) if c >= EV.MIN_BLOCK_PAIRS)},
            "unscored": unscored, "one_step": one, "criteria": crit, "satisfactory": {m: EV.session_verdict(c) for m, c in crit.items()},
            "intervals": {str(h): table[h] for h in S.GRID}, "classes": classes, "predictions": predictions(table), "qw1": qw1, "qw2": qw2,
            "oracle_label": EV.ORACLE_LABEL}


# --------------------------------------------------------------------------
# Report
# --------------------------------------------------------------------------
def _f(x: Any, nd: int = 3) -> str:
    if x is None:
        return "n/a"
    if isinstance(x, bool):
        return "yes" if x else "no"
    if isinstance(x, int):
        return str(x)
    return ("%." + str(nd) + "f") % x


def _table(head: Sequence[str], rows: Sequence[Sequence[Any]]) -> List[str]:
    lines = ["| " + " | ".join(head) + " |", "|" + "|".join("---" for _ in head) + "|"]
    lines += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return lines


def render_markdown(rep: Mapping[str, Any]) -> str:
    L: List[str] = ["# Blind Pi session of 2026-12-06: results of the one registered scoring", "", "**" + rep["status"] + "**", ""]
    L += ["## 0. What was scored", "",
          "- scorer sha256 (LF): `%s`" % rep["scorer_sha256_lf"], "- pre-registration note sha256 (LF): `%s`" % rep["prereg_sha256_lf"], ""]
    L += _table(["input", "sha256 (LF)"], [[k, "`%s`" % v] for k, v in rep["inputs"].items()]) + [""]
    lab = rep["labels"]
    L += ["Labels: " + (", ".join(k for k, v in lab.items() if v) or "none"), "",
          "- end of the runner's log: %s; phases completed: %s; phases logged: %s of %s registered" % (
              rep["end_reason"], _f(rep["phases_completed"]), rep["schedule"]["logged"], rep["schedule"]["registered"])]
    for m in rep["schedule"]["mismatches"]:
        L.append("- SCHEDULE MISMATCH: " + m)
    c = rep["counts"]
    L += ["- readings %s; eligible pairs %s; in-span pairs not scored %s (share %s); blocks %s (with 5 pairs or more: %s)" % (
        c["readings"], c["eligible_pairs"], c["in_span_pairs_not_scored"], _f(c["in_span_ineligible_share"]), c["blocks"], c["blocks_with_5_pairs"]), ""]
    L += ["## 1. K1 to K6 (section 4.6 of the note; mechanical)", ""]
    rows = []
    for m in S.CAUSAL:
        for k, v in rep["criteria"][m].items():
            rows.append([m, k, ("met" if v["met"] else ("NOT EVALUABLE" if not v["evaluable"] else "not met")), _f(v["value"]), _f(v["threshold"]), v["n"]])
    L += _table(["model", "criterion", "outcome", "value", "threshold", "n"], rows) + [""]
    L += ["- v0 satisfactory on this session: %s; v1: %s. Hold-last is the reference and cannot be the answer." % (
        _f(rep["satisfactory"]["v0"]), _f(rep["satisfactory"]["v1"])), ""]
    L += ["## 2. Interval table, all pairs (F0), raw errors in C", ""]
    rows = []
    for h in S.GRID:
        cell = rep["intervals"][str(h)]["cells"]["F0:all"]
        v = cell["variants"]
        d = cell["derived"]
        cl = rep["classes"]["models"]
        bs = rep["intervals"][str(h)]["bootstrap_f0"]
        rows.append([h, cell["n"], _f(v["hold_last"]["mae"]),
                     "%s (%s) [%s to %s]" % (_f(v["v0"]["mae"]), cl["v0"]["beats"][h], _f(bs["v0"]["p5"], 2), _f(bs["v0"]["p95"], 2)),
                     "%s (%s) [%s to %s]" % (_f(v["v1"]["mae"]), cl["v1"]["beats"][h], _f(bs["v1"]["p5"], 2), _f(bs["v1"]["p95"], 2)),
                     _f(d["v0"]["removed_share"], 2), _f(d["v1"]["removed_share"], 2), _f(d["v0"]["lean_share"], 2), _f(d["v1"]["lean_share"], 2),
                     _f(rep["classes"]["step_limited"][h])])
    L += _table(["readings ahead", "n", "hold-last MAE", "v0 MAE (class) [bootstrap ratio range]", "v1 MAE (class) [bootstrap ratio range]",
                 "v0 removed share", "v1 removed share", "v0 lean share", "v1 lean share", "step-limited"], rows) + [""]
    L += ["Crossover (the smallest tested interval from which the model beats hold-last at every longer tested one): v0 %s, v1 %s." % (
        _f(rep["classes"]["models"]["v0"]["crossover"]), _f(rep["classes"]["models"]["v1"]["crossover"])),
          "The bootstrap ranges resample whole blocks (seed 20261204); for 20 readings or more an origin's window crosses blocks, so the range is too narrow.",
          "Every other stratum, the 5th and 95th percentile of the miss and the natural-change quantiles are in the JSON file.", ""]
    L += ["## 3. Predictions written before the data existed (section 4.8)", ""]
    L += _table(["id", "prediction", "status", "values"], [[p["id"], p["text"], p["status"], json.dumps(p["values"], sort_keys=True)] for p in rep["predictions"]]) + [""]
    q = rep["qw1"]
    L += ["## 4. QW-1, the resting temperature (section 4.7)", "",
          "- opening idle level `L_open` = %s C over %s readings; settle range of the last 300 s %s C (settled: %s)" % (
              _f(q["l_open_c"]), q["n_readings"], _f(q["settle_range_c"]), _f(q["settled"])),
          "- range of the four idle levels %s C; class **%s**" % (_f(q.get("range_c")), q["class"]),
          "- the class would change from NOT DECIDABLE only below %s C or above %s C" % (_f(q.get("class_changes_if_below_c")), _f(q.get("class_changes_if_above_c"))), "",
          "No room reading exists, so attributing any shift to ambient stays NOT TESTABLE.", ""]
    w = rep["qw2"]
    L += ["## 5. QW-2, throttling and clock on the hot hold (section 4.9)", "",
          "- logger given: %s; hardware rows in the span %s; rows at or above 61 C: %s (usable %s, unreadable %s); rows showing the soft limit: %s" % (
              _f(w["logger_given"]), w["n_hw_rows"], w["n_hot_rows"], w["n_usable_hot_rows"], w["n_unreadable_hot_rows"], w["n_engaged_rows"]),
          "- soft limit on this board: **%s**" % w["class"], "- clock effect on the miss: **%s**" % w["clock_effect"]["class"], ""]
    L += ["## 6. What this cannot show", "",
          "- One board, one room, one sensor with a 0.538 C step. A generator of the same kind as run 1; no new program.",
          "- Blind to the models and to the schedule only: the rules were written after three other sessions had been looked at.",
          "- The oracle variants use information not available at prediction time and are descriptive only.", "", "Amendments: none.", ""]
    return "\n".join(L)


def build_report(result: Dict[str, Any], digests: Mapping[str, str], scorer_sha: str) -> Dict[str, Any]:
    rep = dict(result)
    rep["inputs"] = dict(digests)
    rep["scorer_sha256_lf"] = scorer_sha
    rep["prereg_sha256_lf"] = PIN_PREREG
    return rep


# --------------------------------------------------------------------------
# Command line
# --------------------------------------------------------------------------
def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Score the blind Pi session once, exactly as pre-registered (no tuning).", allow_abbrev=False)
    p.add_argument("--receiver", required=True, help="the receiver log of the session (read only)")
    p.add_argument("--stimulus", required=True, help="the load runner's event log of the session (read only)")
    p.add_argument("--logger", default=None, help="the logger file of the session, for the hardware rows of QW-2 (read only)")
    p.add_argument("--out-md", required=True, help="new markdown report (must not exist)")
    p.add_argument("--out-json", required=True, help="new JSON report (must not exist)")
    return p


def _check_outputs(out_md: Path, out_json: Path, inputs: Sequence[Path]) -> None:
    resolved_inputs, input_dirs = set(), set()
    for p in inputs:
        try:
            resolved_inputs.add(p.resolve())
            input_dirs.add(p.resolve().parent)
        except OSError:
            pass
    seen = []
    for out in (out_md, out_json):
        text = str(out)
        try:
            text += " " + str(out.resolve())
        except OSError:
            pass
        if any(bad in text for bad in PROTECTED):
            raise InputError("%s: a path containing _pi_runs or _formula is refused" % out.name)
        try:
            r = out.resolve()
        except OSError:
            r = out
        if r in resolved_inputs:
            raise InputError("%s: an output may not be an input" % out.name)
        if r.parent in input_dirs:
            raise InputError("%s: an output may not sit in the folder of an input" % out.name)
        if out.exists():
            raise InputError("%s: already exists and is never overwritten" % out.name)
        if not out.parent.is_dir():
            raise InputError("%s: the folder does not exist" % out.name)
        seen.append(r)
    if seen[0] == seen[1]:
        raise InputError("the two outputs must be different files")


def _verify_pins(root: Path, pins: Mapping[str, str]) -> None:
    files = {"v0": root / EV.FILES["v0"], "v1": root / EV.FILES["v1"], "prereg": root / PREREG_PATH}
    for key, path in files.items():
        try:
            digest = sha256_lf(path)
        except OSError:
            raise InputError("%s: cannot be read" % path.name)
        if digest != pins[key]:
            raise PinError("%s differs from the pinned file" % path.name)


def _run(args: argparse.Namespace, root: Path, pins: Mapping[str, str]) -> int:
    receiver, stimulus = Path(args.receiver), Path(args.stimulus)
    logger = Path(args.logger) if args.logger else None
    out_md, out_json = Path(args.out_md), Path(args.out_json)
    inputs = {"receiver": receiver, "stimulus": stimulus}
    if logger is not None:
        inputs["logger"] = logger
    _check_outputs(out_md, out_json, list(inputs.values()))
    for key, path in inputs.items():
        if not path.is_file():
            raise InputError("%s: cannot be read" % path.name)
    _verify_pins(root, pins)                                              # before anything is read
    digests = {k: sha256_lf(p) for k, p in inputs.items()}
    for k, d in digests.items():
        print("input %s %s sha256_lf %s" % (k, inputs[k].name, d))      # recorded before any look at the contents
    models = EV.load_models(root)
    rx, bad1 = EV.read_jsonl(receiver)
    st, bad2 = EV.read_jsonl(stimulus)
    lg, bad3 = EV.read_jsonl(logger) if logger is not None else (None, 0)
    result = score(rx, st, lg, models)
    result["bad_lines"] = {"receiver": bad1, "stimulus": bad2, "logger": bad3}
    after = {k: sha256_lf(p) for k, p in inputs.items()}
    if after != digests:
        raise PinError("an input changed during the run")
    report = build_report(result, {k: digests[k] for k in digests}, sha256_lf(Path(__file__)))
    md = render_markdown(report)
    js = json.dumps(report, indent=2) + "\n"
    try:
        with open(out_md, "x", encoding="utf-8", newline="\n") as handle:
            handle.write(md)
        with open(out_json, "x", encoding="utf-8", newline="\n") as handle:
            handle.write(js)
    except FileExistsError:
        raise InputError("an output appeared during the run and is never overwritten")
    print("wrote %s and %s: labels %s" % (out_md.name, out_json.name, ", ".join(k for k, v in report["labels"].items() if v) or "none"))
    return 0


PINS = {"v0": EV.PINS["v0"], "v1": EV.PINS["v1"], "prereg": PIN_PREREG}


def main(argv: Optional[Sequence[str]] = None, *, root: Optional[Path] = None, pins: Optional[Mapping[str, str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return _run(args, ROOT if root is None else Path(root), PINS if pins is None else pins)
    except (InputError, EV.InputError) as exc:
        print("ERROR: %s" % exc, file=sys.stderr)
        return 2
    except (RefusalError, EV.RefusalError, S.PinError) as exc:
        print("REFUSED: %s" % exc, file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())
