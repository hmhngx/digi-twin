#!/usr/bin/env python3
"""
OFFLINE scorer for the Pi application-level session. Standard library only. No network, no subprocess, no Pi.
Implements sections 4, 5, 6 and 7 of notes/PI_APPS_SESSION_RULES_2026-11-08.md ("rules section N") and nothing else.

    python -I -B scripts/score_pi_apps_session.py --receiver notes/_pi_runs/receiver_<UTC>.jsonl \
        --runlog notes/_pi_runs/apps_<UTC>.jsonl --model notes/PI_MODEL_V0_FROZEN_2026-11-08.json \
        --out notes/_apps/apps_session_report.json [--profiles-out notes/_apps/profiles.json] \
        [--apps-config PATH_TO_COMMITTED_MONDAY_CONFIG] [--schedule pi/apps_schedule_2026-11-08.json]

STATUS: EXPLORATORY. Frozen model v0 is scored as it is, NOT VALIDATED. v0 is told the CPU load that actually happened
(a what-if with known load, not a forecast); hold-last is not. Nothing here says the Pi will or will not overheat.

IT FITS NOTHING. The parameters a, b and tau come from the frozen JSON and are used as they are. No grid, no least
squares, no search, no tuning. (A test proves by reading this file's syntax tree that none of the fit tool's solving
functions is referenced.)

WHAT IT READS. The receiver log (JSONL, `sample` records), the runner log of pi/run_apps.py (JSONL), the frozen model
JSON, and optionally the committed Monday apps config and the schedule file (only for their sha256, rules section 7).
All are opened for reading only. The pair building and the held-load integral are those of scripts/fit_pi_thermal_formula.py,
imported read-only from the committed file (its sha256 is checked); nothing of the fit tool is edited.

REFUSALS. The sha256 of the frozen JSON must equal FROZEN_MODEL_SHA256 and the fit tool's must equal FIT_TOOL_SHA256;
otherwise the tool prints why and stops (exit 3) before it reads any log. Neither notes/PI_MODEL_V0_FREEZE_2026-11-08.md
nor the rules note records the JSON's own sha256 (checked 2026-11-08); the constant below was DERIVED on 2026-11-08 from
the blob at commit 566e286 (which added the file) and from the file at HEAD 0bc739b: both give the same value.

WRITES. Only --out (and --profiles-out), each created with open(path, "x"): an existing file is refused, and a folder
called _pi_runs or _formula is refused. Inputs are hashed before and after the run and the report says if one changed.

EXIT CODES. 0 done (anomalies in the logs are REPORTED, never repaired); 2 bad input or bad arguments; 3 a frozen input
(model JSON, fit tool) is not the frozen one.
"""
from __future__ import annotations

import argparse
import bisect
import hashlib
import importlib.util
import json
import math
import statistics
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, NamedTuple, Optional, Sequence, Tuple

ROOT = Path(__file__).resolve().parents[1]

# --------------------------------------------------------------------------
# Constants fixed by the rules note (and nowhere else). Do not change them to fit data.
# --------------------------------------------------------------------------
RULES_NOTE = "notes/PI_APPS_SESSION_RULES_2026-11-08.md"
DEFAULT_SCHEDULE = "pi/apps_schedule_2026-11-08.json"
FIT_TOOL = "scripts/fit_pi_thermal_formula.py"
FIT_TOOL_SHA256 = "9b425a717b2b4f91805b4d2ab4e237d30c315c007abe1fd415e38fcd0e05fee7"      # freeze note section 2
FROZEN_MODEL_SHA256 = "d0e9890dd93e8a3d2a839e17349589bbef30bcc663d4d2534639e54578f200ce"  # DERIVED, see the module text
FROZEN_MODEL_COMMIT = "566e286"
BASELINE_PHASE = "idle_baseline"      # rules section 3
FULL_LOAD_PHASE = "full_load"
FINAL_REST_PHASE = "final_rest"
OFFSET_MS = 60_000                    # rules section 4: footprints and phase statistics start 60 s after the phase start
NEAREST_TOL_MS = 1500                 # rules section 4 (nearest reading to a phase start/end) and section 5 (pairs)
MARGIN_C = 0.54                       # rules section 5, strictly exceeded
ROUND_PLACES = 9                      # float-fuzz guard for the margin test (same as scripts/fit_pi_thermal_formula.py)
SENSOR_STEP_C = 0.538                 # rules section 4
E1_TARGET_ABOVE_C = 69.0              # rules section 5 (descriptive E1)
E3_ENVELOPE_MAX_C = 70.908            # rules section 5 (descriptive E3)
VERDICT_BETTER = "better than hold-last"
VERDICT_NONE = "no difference claimed"
HEADLINE = "cpu_temperature_c"
CPU_FEATURE = "cpu_utilization"
MEM_FEATURE = "memory_utilization"
FEATURES = (HEADLINE, CPU_FEATURE, MEM_FEATURE)
PROTECTED_DIRS = ("_pi_runs", "_formula")
STATUS_TEXT = ("EXPLORATORY. Frozen model v0 is scored as it is and is NOT VALIDATED. v0 is given the CPU load that actually "
               "happened (a what-if with known load, not a forecast); hold-last is not. Nothing is fitted. Nothing here says "
               "the Pi will or will not overheat.")


def _load_fit_module() -> Any:
    """The committed fit tool, imported by path and used read-only (pairs, held load, metrics). Never its solvers."""
    path = ROOT / FIT_TOOL
    spec = importlib.util.spec_from_file_location("fit_pi_thermal_formula_for_apps_scorer", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


fit = _load_fit_module()
HORIZONS_S = tuple(fit.HORIZONS_S)


# What the rules left open, and the literal reading taken. Printed in the report and listed in the results note.
INTERPRETATIONS: List[Tuple[str, str]] = [
    ("4", "Standard deviation: the SAMPLE standard deviation (n-1) of the readings, statistics.stdev; None for fewer than 2 readings."),
    ("4", "Footprints are computed for every phase that lists exactly one app, so also for burn4 in full_load (reported with role "
          "full_load); the rules name only A1 to A4 explicitly."),
    ("4", "A single-app phase that was cut short (status interrupted: guard or signal) gets a footprint over its shortened interval, "
          "flagged with phase_status; an empty interval gives no footprint."),
    ("4", "A phase with no phase_end has no phase end, so its interval statistics and 'reading nearest the phase end' are not computed."),
    ("4", "Levels: the level of a phase is len(apps_started) of its phase_end (apps that ran); rests after single apps are not levels."),
    ("5", "Margin test: the gap is rounded to 9 decimals before 'strictly greater than 0.54' (float-fuzz guard, as in the fit tool)."),
    ("5", "Memory is not a model input; pairs are built with the CPU series standing in for the memory series, so a missing memory "
          "reading cannot remove a pair."),
    ("5", "Origins inside idle_baseline are excluded by requiring origin >= stop_requested_t_epoch_ms of its phase_end (an origin "
          "exactly at that instant counts). With no idle_baseline phase, or no end record, the pairs are not computed."),
    ("5", "Full-load set: from the phase_start of full_load to the stop_requested time of final_rest; if final_rest never ran "
          "(guard trip) it ends at the t_epoch_ms of the end record, the rule 6 span end."),
    ("5", "E1 check: all whole-session pairs with target reading > 69.0 C pooled over the six horizons (and per horizon); the freeze "
          "note's 'sustained high-load phases' wording is not applied. E3 counts readings strictly above 70.908 C inside the session span."),
    ("5", "Signed bias is prediction minus actual for v0 and for hold-last."),
    ("7", "'Missed samples' is given two ways: the sum of the `missed` field and the number implied by gaps in `seq`; 'first and last "
          "measured_at_ms' is given for the temperature series and for all features."),
    ("7", "Range of the idle_baseline temperature: over the whole phase [start, stop request]; the section 4 descriptor (from 60 s) is in the phase table."),
    ("7", "The CPU-above-baseline check covers single-app and multi-app phases; full_load is listed too, flagged as outside that set."),
    ("7", "Lines that are not JSON objects are counted and reported, not repaired; a reading whose measured_at_ms does not exceed the "
          "previous one of the same feature is skipped and counted."),
    ("7", "Provenance (apps_sha256, schedule_sha256) is checked only if --apps-config is given; the schedule defaults to the committed file."),
]


class InputError(Exception):
    """An input file or argument is not acceptable. The message names the file (its base name only)."""


class Model(NamedTuple):
    model_id: str
    a: float
    b: float
    tau: float


# --------------------------------------------------------------------------
# Small helpers
# --------------------------------------------------------------------------
def _is_int(x: Any) -> bool:
    return isinstance(x, int) and not isinstance(x, bool)


def _is_num(x: Any) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _reject_constant(name: str) -> Any:
    raise ValueError("non-finite constant %s" % name)


def sha256_file(path: Any) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def read_jsonl(path: Any, label: str) -> Tuple[List[Dict[str, Any]], List[int]]:
    """([records], [numbers of the lines that are not a JSON object]). Blank lines are ignored."""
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
    return records, bad


class Series:
    """Readings of one feature, strictly increasing in time, with closed-interval windows."""

    def __init__(self, readings: Sequence[Any]) -> None:
        self.readings = list(readings)
        self.times = [r.t_ms for r in self.readings]

    def window(self, lo_ms: int, hi_ms: int) -> List[Any]:
        i = bisect.bisect_left(self.times, lo_ms)
        j = bisect.bisect_right(self.times, hi_ms)
        return self.readings[i:j]

    def nearest(self, t_ms: int) -> Optional[Dict[str, Any]]:
        idx = fit.nearest_index(self.times, t_ms, NEAREST_TOL_MS)
        if idx is None:
            return None
        r = self.readings[idx]
        return {"t_ms": r.t_ms, "offset_ms": r.t_ms - t_ms, "value": r.value}


def stats(values: Sequence[float]) -> Dict[str, Any]:
    n = len(values)
    if n == 0:
        return {"n": 0, "mean": None, "sd": None, "min": None, "max": None}
    return {"n": n, "mean": math.fsum(values) / n, "sd": statistics.stdev(values) if n > 1 else None,
            "min": min(values), "max": max(values)}


# --------------------------------------------------------------------------
# The receiver log
# --------------------------------------------------------------------------
class Receiver(NamedTuple):
    temp: Series
    cpu: Series
    mem: Series
    anchors: Dict[str, Any]


def load_receiver(path: Any) -> Receiver:
    records, bad = read_jsonl(path, "receiver log")
    type_counts: Dict[str, int] = {}
    for rec in records:
        kind = rec.get("type") if isinstance(rec.get("type"), str) else "?"
        type_counts[kind] = type_counts.get(kind, 0) + 1
    samples = [rec for rec in records if rec.get("type") == "sample"]
    readings: Dict[str, List[Any]] = {f: [] for f in FEATURES}
    absent = {f: 0 for f in FEATURES}
    unusable = {f: 0 for f in FEATURES}
    non_increasing = {f: 0 for f in FEATURES}
    ditto: Dict[str, int] = {}
    status: Dict[str, int] = {}
    sessions: List[str] = []
    seqs: List[Tuple[Optional[int], Optional[str]]] = []
    missed_sum = 0
    all_times: List[int] = []
    ntp_false = 0
    for rec in samples:
        seqs.append((rec.get("seq") if _is_int(rec.get("seq")) else None, rec.get("session_id") if isinstance(rec.get("session_id"), str) else None))
        if isinstance(rec.get("session_id"), str) and rec["session_id"] not in sessions:
            sessions.append(rec["session_id"])
        key = str(rec.get("ditto"))
        ditto[key] = ditto.get(key, 0) + 1
        skey = str(rec.get("status"))
        status[skey] = status.get(skey, 0) + 1
        if _is_int(rec.get("missed")):
            missed_sum += rec["missed"]
        if rec.get("ntp_synchronized") is False:
            ntp_false += 1
        meas = rec.get("measurements") if isinstance(rec.get("measurements"), dict) else {}
        for feature in FEATURES:
            if feature not in meas:
                absent[feature] += 1
                continue
            entry = meas[feature]
            if not isinstance(entry, dict) or not _is_int(entry.get("measured_at_ms")) or not _is_num(entry.get("value")):
                unusable[feature] += 1
                continue
            t_ms = entry["measured_at_ms"]
            all_times.append(t_ms)
            if readings[feature] and t_ms <= readings[feature][-1].t_ms:
                non_increasing[feature] += 1
                continue
            readings[feature].append(fit.Reading(t_ms, float(entry["value"])))
    gaps = 0
    missing = 0
    session_changes = 0
    non_monotonic = 0
    for (s0, id0), (s1, id1) in zip(seqs, seqs[1:]):
        if s0 is None or s1 is None:
            continue
        if id0 != id1:
            session_changes += 1
        elif s1 == s0 + 1:
            continue
        elif s1 > s0 + 1:
            gaps += 1
            missing += s1 - s0 - 1
        else:
            non_monotonic += 1
    int_seqs = [s for s, _ in seqs if s is not None]
    temp_times = [r.t_ms for r in readings[HEADLINE]]
    anchors = {
        "record_type_counts": type_counts, "unparseable_lines": bad, "n_samples": len(samples),
        "seq_first": int_seqs[0] if int_seqs else None, "seq_last": int_seqs[-1] if int_seqs else None,
        "seq_contiguous": bool(samples) and gaps == 0 and non_monotonic == 0 and session_changes == 0 and len(int_seqs) == len(samples),
        "seq_gaps": gaps, "seq_missing_by_gaps": missing, "seq_non_monotonic": non_monotonic, "session_changes": session_changes,
        "missed_field_sum": missed_sum, "distinct_session_ids": len(sessions),
        "ditto_counts": ditto, "status_counts": status, "samples_with_ntp_synchronized_false": ntp_false,
        "temperature_first_measured_at_ms": temp_times[0] if temp_times else None,
        "temperature_last_measured_at_ms": temp_times[-1] if temp_times else None,
        "all_features_first_measured_at_ms": min(all_times) if all_times else None,
        "all_features_last_measured_at_ms": max(all_times) if all_times else None,
        "readings": {f: len(readings[f]) for f in FEATURES}, "absent": absent, "unusable": unusable,
        "skipped_non_increasing": non_increasing,
    }
    return Receiver(Series(readings[HEADLINE]), Series(readings[CPU_FEATURE]), Series(readings[MEM_FEATURE]), anchors)


# --------------------------------------------------------------------------
# The runner log (pi/run_apps.py)
# --------------------------------------------------------------------------
class PhaseRec:
    __slots__ = ("index", "name", "kind", "level_listed", "apps", "duration_s", "start_ms", "has_end", "status",
                 "apps_started", "apps_skipped", "stop_ms", "end_ms")

    def __init__(self, rec: Mapping[str, Any]) -> None:
        self.index = rec.get("index")
        self.name = rec["name"]
        self.kind = rec.get("kind")
        apps = rec.get("apps")
        self.apps = list(apps) if isinstance(apps, list) else []
        self.level_listed = len(self.apps)
        self.duration_s = rec.get("duration_s")
        self.start_ms = rec["t_epoch_ms"]
        self.has_end = False
        self.status = None
        self.apps_started = None
        self.apps_skipped = None
        self.stop_ms = None
        self.end_ms = None

    def apply_end(self, rec: Mapping[str, Any]) -> None:
        self.has_end = True
        self.status = rec.get("status")
        started, skipped = rec.get("apps_started"), rec.get("apps_skipped")
        self.apps_started = list(started) if isinstance(started, list) else []
        self.apps_skipped = list(skipped) if isinstance(skipped, list) else []
        self.stop_ms = rec.get("stop_requested_t_epoch_ms") if _is_int(rec.get("stop_requested_t_epoch_ms")) else None
        self.end_ms = rec.get("t_epoch_ms") if _is_int(rec.get("t_epoch_ms")) else None

    @property
    def level_ran(self) -> Optional[int]:
        return None if self.apps_started is None else len(self.apps_started)

    @property
    def role(self) -> str:
        if self.name == BASELINE_PHASE:
            return "baseline"
        if self.name == FULL_LOAD_PHASE:
            return "full_load"
        if self.kind == "apps":
            return "single" if self.level_listed == 1 else "multi"
        return "rest"


class RunLog(NamedTuple):
    start: Optional[Dict[str, Any]]
    end: Optional[Dict[str, Any]]
    n_starts: int
    n_ends: int
    phases: List[PhaseRec]
    app_starts: List[Dict[str, Any]]
    app_skips: List[Dict[str, Any]]
    app_stops: List[Dict[str, Any]]
    guard_stops: List[Dict[str, Any]]
    warnings: List[Dict[str, Any]]
    bad_lines: List[int]
    anomalies: List[str]

    def phase(self, name: str) -> Optional[PhaseRec]:
        for p in self.phases:
            if p.name == name:
                return p
        return None


def load_runlog(path: Any) -> RunLog:
    records, bad = read_jsonl(path, "runner log")
    start = end = None
    n_starts = n_ends = 0
    phases: List[PhaseRec] = []
    app_starts: List[Dict[str, Any]] = []
    app_skips: List[Dict[str, Any]] = []
    app_stops: List[Dict[str, Any]] = []
    guard_stops: List[Dict[str, Any]] = []
    warnings: List[Dict[str, Any]] = []
    anomalies: List[str] = []
    for rec in records:
        kind = rec.get("type")
        if kind == "start":
            n_starts += 1
            start = start or rec
        elif kind == "end":
            n_ends += 1
            end = end or rec
        elif kind == "phase_start":
            if not isinstance(rec.get("name"), str) or not _is_int(rec.get("t_epoch_ms")):
                anomalies.append("a phase_start record has no usable name or t_epoch_ms")
                continue
            if any(p.name == rec["name"] for p in phases):
                anomalies.append("phase %s starts twice (the first start is used)" % rec["name"])
            phases.append(PhaseRec(rec))
        elif kind == "phase_end":
            name = rec.get("name")
            target = next((p for p in phases if p.name == name and not p.has_end), None)
            if target is None:
                anomalies.append("a phase_end for %r has no open phase_start" % (name,))
            else:
                target.apply_end(rec)
                if target.stop_ms is None:
                    anomalies.append("phase %s: phase_end has no stop_requested_t_epoch_ms" % name)
        elif kind == "app_start":
            app_starts.append(rec)
        elif kind == "app_skipped":
            app_skips.append(rec)
        elif kind == "app_stop":
            app_stops.append(rec)
        elif kind == "guard_stop":
            guard_stops.append(rec)
        elif kind == "warning":
            warnings.append(rec)
    if n_starts > 1:
        anomalies.append("%d start records (the first is used)" % n_starts)
    if n_ends > 1:
        anomalies.append("%d end records (the first is used)" % n_ends)
    return RunLog(start, end, n_starts, n_ends, phases, app_starts, app_skips, app_stops, guard_stops, warnings, bad, anomalies)


# --------------------------------------------------------------------------
# The frozen model (used as it is)
# --------------------------------------------------------------------------
def load_model(path: Any) -> Model:
    try:
        with open(path, "rb") as handle:
            obj = json.loads(handle.read().decode("utf-8"), parse_constant=_reject_constant)
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        raise InputError("model %s: cannot be read as JSON (%s)" % (Path(path).name, type(exc).__name__))
    if not isinstance(obj, dict):
        raise InputError("model %s: not a JSON object" % Path(path).name)
    if obj.get("model_id") != "v0" or obj.get("frozen") is not True:
        raise InputError("model %s: not the frozen model v0 (model_id %r, frozen %r)" % (Path(path).name, obj.get("model_id"), obj.get("frozen")))
    for key in ("a", "b", "tau_s"):
        if not _is_num(obj.get(key)):
            raise InputError("model %s: %s is missing or not a finite number" % (Path(path).name, key))
    if obj["tau_s"] <= 0:
        raise InputError("model %s: tau_s must be positive" % Path(path).name)
    if obj.get("d", 0.0) != 0.0:
        raise InputError("model %s: v0 has no memory term (d must be 0)" % Path(path).name)
    return Model(obj["model_id"], float(obj["a"]), float(obj["b"]), float(obj["tau_s"]))


def predict_v0(model: Model, pair: Any) -> float:
    """T_hat(origin + h) = T(origin) * exp(-h/tau) + a * W + b * Icpu  (freeze note section 1; no memory term)."""
    w, icpu, _ = pair.features(model.tau)
    return pair.t_origin * math.exp(-pair.dt_s / model.tau) + model.a * w + model.b * icpu


def hold_last(pair: Any) -> float:
    return pair.t_origin


# --------------------------------------------------------------------------
# Scoring (rules section 5)
# --------------------------------------------------------------------------
def verdict_for_gap(gap: Optional[float]) -> str:
    """'better than hold-last' only if the gap is strictly greater than 0.54 C; otherwise exactly 'no difference claimed'."""
    if gap is None or not round(gap, ROUND_PLACES) > MARGIN_C:
        return VERDICT_NONE
    return VERDICT_BETTER


def score_pairs(pairs: Sequence[Any], model: Model) -> Dict[str, Any]:
    v0 = fit.horizon_metrics(pairs, lambda p: predict_v0(model, p))
    hl = fit.horizon_metrics(pairs, hold_last)
    per_horizon: Dict[str, Any] = {}
    for h in HORIZONS_S:
        gap = None if v0[h]["mae"] is None or hl[h]["mae"] is None else hl[h]["mae"] - v0[h]["mae"]
        per_horizon[str(h)] = {"n": v0[h]["n"], "mae_v0": v0[h]["mae"], "bias_v0": v0[h]["bias"],
                               "mae_hold_last": hl[h]["mae"], "bias_hold_last": hl[h]["bias"],
                               "gap": gap, "verdict": verdict_for_gap(gap)}
    return {"n_pairs": len(pairs), "horizons": per_horizon}


def build_session_pairs(temp: Series, cpu: Series, lo_ms: int, hi_ms: int) -> Tuple[List[Any], Dict[str, int]]:
    """Pairs whose origin AND target lie in the closed span [lo_ms, hi_ms]; every temperature reading in it is an origin;
    horizons, +/-1.5 s inclusive, earlier reading on a tie, actual elapsed time (all in the fit tool's build_pairs)."""
    load = fit.LoadSeries(cpu.readings)
    return fit.build_pairs(temp.readings, load, load, (lo_ms, hi_ms), fit.HORIZONS_S, NEAREST_TOL_MS, "apps")


def e1_check(pairs: Sequence[Any], model: Model) -> Dict[str, Any]:
    above = [p for p in pairs if p.t_target > E1_TARGET_ABOVE_C]
    errs = [predict_v0(model, p) - p.t_target for p in above]
    per_h: Dict[str, Any] = {}
    for h in HORIZONS_S:
        e = [predict_v0(model, p) - p.t_target for p in above if p.horizon_s == h]
        per_h[str(h)] = {"n": len(e), "bias_v0": math.fsum(e) / len(e) if e else None}
    return {"target_above_c": E1_TARGET_ABOVE_C, "n": len(errs), "bias_v0": math.fsum(errs) / len(errs) if errs else None,
            "per_horizon": per_h, "sign_convention": "prediction minus actual; no decision rule"}


# --------------------------------------------------------------------------
# The analysis (pure: parsed inputs in, report out)
# --------------------------------------------------------------------------
def _phase_table(run: RunLog, rx: Receiver) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for p in run.phases:
        row: Dict[str, Any] = {"name": p.name, "role": p.role, "kind": p.kind, "apps_listed": p.apps, "level_listed": p.level_listed,
                               "apps_started": p.apps_started, "apps_skipped": p.apps_skipped, "level_ran": p.level_ran,
                               "status": p.status, "has_phase_end": p.has_end, "start_ms": p.start_ms, "stop_requested_ms": p.stop_ms,
                               "duration_s_planned": p.duration_s}
        if p.stop_ms is None:
            row["temperature"] = None
            row["cpu_utilization"] = None
            row["memory_utilization"] = None
        else:
            lo, hi = p.start_ms + OFFSET_MS, p.stop_ms
            row["interval_from_60s_ms"] = [lo, hi]
            row["reading_nearest_start"] = rx.temp.nearest(p.start_ms)
            row["reading_nearest_end"] = rx.temp.nearest(p.stop_ms)
            row["temperature"] = stats([r.value for r in rx.temp.window(lo, hi)])
            row["cpu_utilization"] = stats([r.value for r in rx.cpu.window(lo, hi)])
            row["memory_utilization"] = stats([r.value for r in rx.mem.window(lo, hi)])
        rows.append(row)
    return rows


def _record_view(rec: Mapping[str, Any]) -> Dict[str, Any]:
    keep = ("type", "phase", "name", "reason", "detail", "returncode", "stopped_by", "t_epoch_ms", "reading_c", "max_temp_c")
    return {k: rec[k] for k in keep if k in rec}


def _footprints(run: RunLog, rx: Receiver) -> Dict[str, Any]:
    base = run.phase(BASELINE_PHASE)
    base_stats_cpu = base_stats_mem = None
    base_note = None
    if base is None:
        base_note = "no idle_baseline phase in the runner log"
    elif base.stop_ms is None:
        base_note = "idle_baseline has no phase_end"
    else:
        lo, hi = base.start_ms + OFFSET_MS, base.stop_ms
        base_stats_cpu = stats([r.value for r in rx.cpu.window(lo, hi)])
        base_stats_mem = stats([r.value for r in rx.mem.window(lo, hi)])
        if base_stats_cpu["n"] == 0 and base_stats_mem["n"] == 0:
            base_note = "no readings from 60 s after the start to the end of idle_baseline (baseline shorter than 60 s?)"
    baseline_usable = base_note is None
    out: Dict[str, Any] = {}
    for p in run.phases:
        if p.kind != "apps" or p.level_listed != 1:
            continue
        app = p.apps[0]
        entry: Dict[str, Any] = {"app": app, "phase": p.name, "role": p.role, "phase_status": p.status}
        skips = [r for r in run.app_skips if r.get("phase") == p.name and r.get("name") == app]
        early = [r for r in run.app_stops if r.get("phase") == p.name and r.get("name") == app and r.get("stopped_by") == "exited_early"]
        if skips:
            entry.update(status="skipped", records=[_record_view(r) for r in skips])
        elif early:
            entry.update(status="exited_early", records=[_record_view(r) for r in early])
        elif not p.has_end or p.stop_ms is None:
            entry.update(status="no_phase_end")
        elif app not in (p.apps_started or []):
            entry.update(status="not_started")
        elif not baseline_usable:
            entry.update(status="no_baseline", detail=base_note)
        else:
            lo, hi = p.start_ms + OFFSET_MS, p.stop_ms
            a_cpu = stats([r.value for r in rx.cpu.window(lo, hi)])
            a_mem = stats([r.value for r in rx.mem.window(lo, hi)])
            cpu_pp = None if a_cpu["n"] == 0 or base_stats_cpu["n"] == 0 else a_cpu["mean"] - base_stats_cpu["mean"]
            mem_pp = None if a_mem["n"] == 0 or base_stats_mem["n"] == 0 else a_mem["mean"] - base_stats_mem["mean"]
            entry.update(status="footprint" if (cpu_pp is not None or mem_pp is not None) else "no_readings",
                         cpu_pp=cpu_pp, mem_pp=mem_pp,
                         app_interval={"cpu_utilization": a_cpu, "memory_utilization": a_mem},
                         baseline_interval={"cpu_utilization": base_stats_cpu, "memory_utilization": base_stats_mem},
                         sd_kind="sample (n-1)")
        out[app] = entry
    return out


def _profiles(footprints: Mapping[str, Any]) -> Dict[str, Any]:
    """{app: {cpu_pp, cpu_sd, mem_pp, mem_sd, n}} for the apps with both footprints; n = cpu readings in the app interval."""
    out: Dict[str, Any] = {}
    for app, f in footprints.items():
        if f.get("status") != "footprint" or f.get("cpu_pp") is None or f.get("mem_pp") is None:
            continue
        out[app] = {"cpu_pp": f["cpu_pp"], "cpu_sd": f["app_interval"]["cpu_utilization"]["sd"],
                    "mem_pp": f["mem_pp"], "mem_sd": f["app_interval"]["memory_utilization"]["sd"],
                    "n": f["app_interval"]["cpu_utilization"]["n"]}
    return out


def _cpu_vs_baseline(phase_rows: Sequence[Mapping[str, Any]]) -> Dict[str, Any]:
    base = next((r for r in phase_rows if r["name"] == BASELINE_PHASE), None)
    base_mean = None if base is None or not base.get("cpu_utilization") else base["cpu_utilization"]["mean"]
    rows = []
    for r in phase_rows:
        if r["role"] not in ("single", "multi", "full_load"):
            continue
        mean = None if not r.get("cpu_utilization") else r["cpu_utilization"]["mean"]
        higher = None if mean is None or base_mean is None else mean > base_mean
        rows.append({"phase": r["name"], "role": r["role"], "in_rules_set": r["role"] in ("single", "multi"),
                     "mean_cpu": mean, "baseline_mean_cpu": base_mean, "higher_than_baseline": higher})
    literal = [x for x in rows if x["in_rules_set"]]
    return {"rows": rows, "all_higher_in_rules_set": bool(literal) and all(x["higher_than_baseline"] is True for x in literal),
            "not_higher": [x["phase"] for x in literal if x["higher_than_baseline"] is False],
            "not_evaluated": [x["phase"] for x in literal if x["higher_than_baseline"] is None]}


def analyse(rx: Receiver, run: RunLog, model: Model, provenance: Mapping[str, Any]) -> Dict[str, Any]:
    phase_rows = _phase_table(run, rx)
    footprints = _footprints(run, rx)
    base = run.phase(BASELINE_PHASE)
    fl = run.phase(FULL_LOAD_PHASE)
    fr = run.phase(FINAL_REST_PHASE)
    end_ms = run.end["t_epoch_ms"] if run.end is not None and _is_int(run.end.get("t_epoch_ms")) else None
    order = run.start.get("order") if run.start is not None and isinstance(run.start.get("order"), list) else None
    started_names = [p.name for p in run.phases]
    not_run = [n for n in order if n not in started_names] if order is not None else []
    guard = {"tripped": bool(run.guard_stops), "guard_stop_records": [_record_view(r) for r in run.guard_stops],
             "end_reason": None if run.end is None else run.end.get("reason"),
             "phases_not_run": not_run,
             "phases_not_completed": [p.name for p in run.phases if p.status != "completed"],
             "partial_session": bool(not_run) or any(p.status != "completed" for p in run.phases)
             or (run.end is not None and run.end.get("reason") != "completed") or run.end is None,
             "rule": "rules section 6: scored as it is; no phase re-run; no threshold changed"}
    scoring: Dict[str, Any] = {"model": {"model_id": model.model_id, "a": model.a, "b": model.b, "tau_s": model.tau, "d": 0.0,
                                         "fitted_here": False},
                               "horizons_s": list(HORIZONS_S), "margin_c": MARGIN_C, "sensor_step_c": SENSOR_STEP_C}
    whole_pairs: List[Any] = []
    if base is None or base.stop_ms is None:
        scoring["whole_session"] = {"computed": False, "reason": "no idle_baseline phase_end: the end of the baseline is undefined"}
    elif end_ms is None:
        scoring["whole_session"] = {"computed": False, "reason": "the runner log has no end record: the session span is undefined"}
    else:
        span = (base.stop_ms, end_ms)
        whole_pairs, skipped = build_session_pairs(rx.temp, rx.cpu, span[0], span[1])
        scoring["whole_session"] = {"computed": True, "span_ms": {"origin_from": span[0], "to": span[1],
                                                                  "session_start": base.start_ms},
                                    "skipped": skipped, **score_pairs(whole_pairs, model)}
    if fl is None:
        scoring["full_load_and_final_rest"] = {"computed": False, "reason": "full_load never started"}
    elif end_ms is None:
        scoring["full_load_and_final_rest"] = {"computed": False, "reason": "the runner log has no end record"}
    else:
        hi = fr.stop_ms if fr is not None and fr.stop_ms is not None else end_ms
        pairs, skipped = build_session_pairs(rx.temp, rx.cpu, fl.start_ms, hi)
        scoring["full_load_and_final_rest"] = {"computed": True, "span_ms": {"from": fl.start_ms, "to": hi},
                                               "final_rest_ran": fr is not None and fr.stop_ms is not None,
                                               "skipped": skipped, **score_pairs(pairs, model)}
    checks: Dict[str, Any] = {}
    if scoring["whole_session"]["computed"]:
        checks["e1"] = e1_check(whole_pairs, model)
    else:
        checks["e1"] = {"computed": False}
    session_lo = None if base is None else base.start_ms
    in_span = [r.value for r in rx.temp.window(session_lo, end_ms)] if session_lo is not None and end_ms is not None else []
    checks["e3"] = {"envelope_max_c": E3_ENVELOPE_MAX_C, "readings_in_session_span": len(in_span),
                    "n_above_envelope_max": sum(1 for v in in_span if v > E3_ENVELOPE_MAX_C),
                    "session_max_c": max(in_span) if in_span else None,
                    "n_above_envelope_max_whole_log": sum(1 for r in rx.temp.readings if r.value > E3_ENVELOPE_MAX_C),
                    "whole_log_max_c": max((r.value for r in rx.temp.readings), default=None)}
    base_row = next((r for r in phase_rows if r["name"] == BASELINE_PHASE), None)
    base_range = None
    if base is not None and base.stop_ms is not None:
        v = [r.value for r in rx.temp.window(base.start_ms, base.stop_ms)]
        base_range = {"n": len(v), "min": min(v) if v else None, "max": max(v) if v else None}
    runner = {"has_start": run.start is not None, "has_end": run.end is not None,
              "end_reason": None if run.end is None else run.end.get("reason"),
              "end_status": None if run.end is None else run.end.get("status"),
              "phases_completed_field": None if run.end is None else run.end.get("phases_completed"),
              "phases_started": started_names,
              "started_phases_without_phase_end": [p.name for p in run.phases if not p.has_end],
              "app_skipped": [_record_view(r) for r in run.app_skips],
              "app_stop": [_record_view(r) for r in run.app_stops],
              "warnings": [_record_view(r) for r in run.warnings],
              "unparseable_lines": run.bad_lines, "anomalies": run.anomalies}
    levels = [{"phase": r["name"], "role": r["role"], "level_listed": r["level_listed"], "level_ran": r["level_ran"],
               "status": r["status"]} for r in phase_rows if r["role"] != "rest"]
    return {"status": STATUS_TEXT, "interpretations": [{"rules_section": s, "reading": t} for s, t in INTERPRETATIONS],
            "receiver_anchors": rx.anchors, "runner_anchors": runner, "provenance": dict(provenance),
            "idle_baseline_temperature": {"whole_phase": base_range,
                                          "from_60s": None if base_row is None else base_row.get("temperature")},
            "cpu_vs_baseline": _cpu_vs_baseline(phase_rows), "guard": guard, "phases": phase_rows, "levels": levels,
            "footprints": footprints, "scoring": scoring, "descriptive_checks": checks}


# --------------------------------------------------------------------------
# Output
# --------------------------------------------------------------------------
def _f(x: Any, nd: int = 3) -> str:
    if x is None:
        return "n/a"
    return "%.*f" % (nd, x) if isinstance(x, float) else str(x)


def render_text(rep: Mapping[str, Any]) -> str:
    L: List[str] = []
    for name, i in rep["inputs"].items():
        L.append("input %-10s %-44s sha256 before %s after %s %s" % (name, i["name"], i["sha256_before"], i["sha256_after"],
                                                                      "unchanged" if i["unchanged"] else "CHANGED"))
    m = rep["scoring"]["model"]
    L.append("model %s: a %s b %s tau %s s (frozen JSON sha256 matched FROZEN_MODEL_SHA256; nothing fitted)" % (m["model_id"], m["a"], m["b"], m["tau_s"]))
    r = rep["receiver_anchors"]
    L += ["", "== RECEIVER (rules section 7) ==",
          "samples %s; seq %s..%s contiguous %s (gaps %s, missing by gaps %s, session changes %s); missed field sum %s" % (
              r["n_samples"], r["seq_first"], r["seq_last"], r["seq_contiguous"], r["seq_gaps"], r["seq_missing_by_gaps"],
              r["session_changes"], r["missed_field_sum"]),
          "ditto %s; first/last temperature measured_at_ms %s / %s; unparseable lines %s" % (
              json.dumps(r["ditto_counts"], sort_keys=True), r["temperature_first_measured_at_ms"], r["temperature_last_measured_at_ms"],
              r["unparseable_lines"] or "none")]
    q = rep["runner_anchors"]
    L += ["", "== RUNNER ==", "start %s end %s end.reason %s; started phases without phase_end: %s" % (
        q["has_start"], q["has_end"], q["end_reason"], q["started_phases_without_phase_end"] or "none")]
    for rec in q["app_skipped"] + q["app_stop"]:
        L.append("  %s phase=%s app=%s %s" % (rec.get("type"), rec.get("phase"), rec.get("name"), rec.get("reason") or rec.get("stopped_by")))
    if q["anomalies"]:
        L.append("  anomalies: " + "; ".join(q["anomalies"]))
    pv = rep["provenance"]
    words = {None: "not checked", True: "MATCH", False: "MISMATCH"}
    L.append("provenance: apps_sha256 %s; schedule_sha256 %s" % (words[pv["apps_match"]], words[pv["schedule_match"]]))
    g = rep["guard"]
    L.append("guard tripped: %s; phases not run: %s; partial session: %s" % (g["tripped"], g["phases_not_run"] or "none", g["partial_session"]))
    b = rep["idle_baseline_temperature"]["whole_phase"]
    L.append("idle_baseline temperature range: %s" % ("n/a" if b is None else "%s to %s (n %s)" % (_f(b["min"]), _f(b["max"]), b["n"])))
    c = rep["cpu_vs_baseline"]
    L.append("single/multi-app phases with higher mean cpu than the baseline: %s%s" % (
        "all" if c["all_higher_in_rules_set"] else "NOT ALL", "" if c["all_higher_in_rules_set"] else
        " (not higher: %s; not evaluated: %s)" % (c["not_higher"] or "none", c["not_evaluated"] or "none")))
    L += ["", "== PHASES (readings from 60 s after the start to the stop request; temperature C) =="]
    for p in rep["phases"]:
        t = p.get("temperature")
        if not t:
            L.append("  %-16s %-9s level ran %s: no phase end, no statistics" % (p["name"], p["role"], p["level_ran"]))
            continue
        ns, ne = p["reading_nearest_start"], p["reading_nearest_end"]
        L.append("  %-16s %-9s level %s/%s %-11s start %s end %s min %s max %s mean %s n %s | cpu %s mem %s" % (
            p["name"], p["role"], _f(p["level_ran"]), p["level_listed"], p["status"], _f(None if ns is None else ns["value"]),
            _f(None if ne is None else ne["value"]), _f(t["min"]), _f(t["max"]), _f(t["mean"]), t["n"],
            _f(p["cpu_utilization"]["mean"], 2), _f(p["memory_utilization"]["mean"], 2)))
    L += ["", "== FOOTPRINTS (mean over the app phase minus mean over the idle_baseline, both from 60 s; percentage points) =="]
    if not rep["footprints"]:
        L.append("  none (no single-app phase)")
    for app, f in rep["footprints"].items():
        if f["status"] == "footprint":
            ai, bi = f["app_interval"], f["baseline_interval"]
            L.append("  %-6s %-14s cpu_pp %s (app mean %s sd %s n %s; base mean %s sd %s n %s)  mem_pp %s (app mean %s sd %s; base mean %s sd %s)" % (
                app, f["phase"], _f(f["cpu_pp"]), _f(ai["cpu_utilization"]["mean"]), _f(ai["cpu_utilization"]["sd"]), ai["cpu_utilization"]["n"],
                _f(bi["cpu_utilization"]["mean"]), _f(bi["cpu_utilization"]["sd"]), bi["cpu_utilization"]["n"], _f(f["mem_pp"]),
                _f(ai["memory_utilization"]["mean"]), _f(ai["memory_utilization"]["sd"]), _f(bi["memory_utilization"]["mean"]),
                _f(bi["memory_utilization"]["sd"])))
        else:
            L.append("  %-6s %-14s NO FOOTPRINT: %s %s" % (app, f["phase"], f["status"], json.dumps(f.get("records", ""))))
    for key, title in (("whole_session", "WHOLE SESSION"), ("full_load_and_final_rest", "FULL LOAD AND FINAL REST")):
        s = rep["scoring"][key]
        L += ["", "== SCORING OF v0: %s ==" % title]
        if not s["computed"]:
            L.append("  not computed: " + s["reason"])
            continue
        L.append("  pairs %s (skipped %s). gap = MAE(hold-last) - MAE(v0); better only if gap > %s C" % (s["n_pairs"], json.dumps(s["skipped"]), MARGIN_C))
        for h in HORIZONS_S:
            x = s["horizons"][str(h)]
            L.append("  h=%3d n %5s  v0 MAE %s bias %s | hold MAE %s bias %s | gap %s -> %s" % (
                h, x["n"], _f(x["mae_v0"]), _f(x["bias_v0"]), _f(x["mae_hold_last"]), _f(x["bias_hold_last"]), _f(x["gap"]), x["verdict"]))
    e1, e3 = rep["descriptive_checks"]["e1"], rep["descriptive_checks"]["e3"]
    L += ["", "== DESCRIPTIVE CHECKS (no decision rule) ==",
          "E1: v0 signed bias on whole-session pairs with target > %s C: %s" % (
              E1_TARGET_ABOVE_C, "not computed" if e1.get("computed") is False else "n %s, bias %s" % (e1["n"], _f(e1["bias_v0"]))),
          "E3: readings above %s C in the session: %s; session maximum %s C" % (e3["envelope_max_c"], e3["n_above_envelope_max"], _f(e3["session_max_c"])),
          "sensor step %s C: a difference smaller than one step is not a difference." % SENSOR_STEP_C, "", "READINGS TAKEN WHERE THE RULES WERE SILENT:"]
    for item in rep["interpretations"]:
        L.append("  [section %s] %s" % (item["rules_section"], item["reading"]))
    return "\n".join(L)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="OFFLINE scorer of the Pi application-level session (frozen model v0, nothing fitted).")
    p.add_argument("--receiver", required=True, help="receiver JSONL log of the session")
    p.add_argument("--runlog", required=True, help="runner log (pi/run_apps.py --out)")
    p.add_argument("--model", required=True, help="the frozen model JSON (notes/PI_MODEL_V0_FROZEN_2026-11-08.json)")
    p.add_argument("--out", required=True, help="report JSON to create (an existing file is refused; never under _pi_runs or _formula)")
    p.add_argument("--profiles-out", help="profiles JSON {app: {cpu_pp, cpu_sd, mem_pp, mem_sd, n}} for ask_pi_twin.py (created, never overwritten)")
    p.add_argument("--apps-config", help="the committed Monday apps config, only to compare its sha256 with the runner's start record")
    p.add_argument("--schedule", help="schedule file for the same comparison (default: %s)" % DEFAULT_SCHEDULE)
    return p


def check_out(raw: Optional[str], label: str, inputs: Sequence[Path]) -> Optional[Path]:
    if raw is None:
        return None
    path = Path(raw)
    resolved = path.resolve()
    for part in PROTECTED_DIRS:
        if part in path.parts or part in resolved.parts:
            raise InputError("%s: refusing to write under a directory called %s" % (label, part))
    if path.exists():
        raise InputError("%s: %s exists; an existing file is never overwritten" % (label, path.name))
    if not resolved.parent.is_dir():
        raise InputError("%s: the folder of %s does not exist" % (label, path.name))
    for other in inputs:
        if other.resolve() == resolved:
            raise InputError("%s: %s is also an input" % (label, path.name))
    return path


def _write_new(path: Path, text: str) -> None:
    with open(path, "x", encoding="utf-8") as handle:
        handle.write(text)


def main(argv: Optional[Sequence[str]] = None, *, expected_model_sha256: Optional[str] = None,
         expected_fit_tool_sha256: Optional[str] = None, fit_tool_path: Optional[Any] = None) -> int:
    args = build_parser().parse_args(argv)
    expected_model = FROZEN_MODEL_SHA256 if expected_model_sha256 is None else expected_model_sha256
    expected_fit = FIT_TOOL_SHA256 if expected_fit_tool_sha256 is None else expected_fit_tool_sha256
    fit_path = ROOT / FIT_TOOL if fit_tool_path is None else Path(fit_tool_path)
    schedule_path = Path(args.schedule) if args.schedule else ROOT / DEFAULT_SCHEDULE
    named = {"receiver": Path(args.receiver), "runlog": Path(args.runlog), "model": Path(args.model)}
    optional_inputs = {}
    if args.apps_config:
        optional_inputs["apps_config"] = Path(args.apps_config)
    optional_inputs["schedule"] = schedule_path
    try:
        out_path = check_out(args.out, "--out", list(named.values()) + list(optional_inputs.values()))
        profiles_path = check_out(args.profiles_out, "--profiles-out", list(named.values()) + list(optional_inputs.values()) + [Path(args.out)])
    except InputError as exc:
        print("input error: %s" % exc)
        return 2
    print(STATUS_TEXT)
    try:
        model_sha = sha256_file(named["model"])
        fit_sha = sha256_file(fit_path)
    except OSError as exc:
        print("input error: a frozen input cannot be read (%s)" % type(exc).__name__)
        return 2
    print("frozen model JSON sha256 %s, expected %s: %s" % (model_sha, expected_model, "MATCH" if model_sha == expected_model else "MISMATCH"))
    print("fit tool sha256 %s, expected %s: %s" % (fit_sha, expected_fit, "MATCH" if fit_sha == expected_fit else "MISMATCH"))
    if model_sha != expected_model:
        print("STOP: the model JSON is not the frozen one (its sha256 is not the one recorded in this tool); nothing was read or computed")
        return 3
    if fit_sha != expected_fit:
        print("STOP: the fit tool is not the one named in the freeze note; nothing was read or computed")
        return 3
    try:
        hashes_before = {k: sha256_file(v) for k, v in {**named, **optional_inputs}.items() if v.exists()}
        for key in ("receiver", "runlog"):
            if key not in hashes_before:
                raise InputError("%s %s: cannot be read" % (key, named[key].name))
        model = load_model(named["model"])
        rx = load_receiver(named["receiver"])
        run = load_runlog(named["runlog"])
    except (InputError, OSError) as exc:
        print("input error: %s" % exc)
        return 2
    start = run.start or {}
    apps_sha_log, schedule_sha_log = start.get("apps_sha256"), start.get("schedule_sha256")
    provenance = {
        "apps_sha256_in_runner_start": apps_sha_log, "apps_config_sha256": hashes_before.get("apps_config"),
        "apps_match": None if "apps_config" not in hashes_before else apps_sha_log == hashes_before["apps_config"],
        "schedule_sha256_in_runner_start": schedule_sha_log, "schedule_file_sha256": hashes_before.get("schedule"),
        "schedule_match": None if "schedule" not in hashes_before else schedule_sha_log == hashes_before["schedule"],
        "apps_config_given": "apps_config" in hashes_before,
        "note": "apps_match is None when --apps-config was not given (not checked)"}
    rep = analyse(rx, run, model, provenance)
    rules_sha = sha256_file(ROOT / RULES_NOTE) if (ROOT / RULES_NOTE).exists() else None
    inputs: Dict[str, Any] = {}
    for key, path in {**named, **optional_inputs}.items():
        if key not in hashes_before:
            continue
        after = sha256_file(path)
        inputs[key] = {"name": path.name, "sha256_before": hashes_before[key], "sha256_after": after,
                       "unchanged": hashes_before[key] == after, "bytes": path.stat().st_size}
    rep["inputs"] = inputs
    rep["frozen_inputs"] = {"model_sha256": model_sha, "model_expected_sha256": expected_model, "model_commit": FROZEN_MODEL_COMMIT,
                            "fit_tool_sha256": fit_sha, "fit_tool_expected_sha256": expected_fit, "rules_note": RULES_NOTE,
                            "rules_note_sha256": rules_sha, "this_tool_sha256": sha256_file(__file__)}
    profiles = _profiles(rep["footprints"])
    rep["profiles_omitted"] = sorted(a for a in rep["footprints"] if a not in profiles)
    try:
        text = json.dumps(rep, indent=2, allow_nan=False, sort_keys=False)
        if out_path is not None:
            _write_new(out_path, text)
        if profiles_path is not None:
            _write_new(profiles_path, json.dumps(profiles, indent=2, allow_nan=False))
    except FileExistsError:
        print("input error: an output file exists; it is never overwritten")
        return 2
    except (OSError, ValueError) as exc:
        print("input error: the report cannot be written (%s)" % type(exc).__name__)
        return 2
    print(render_text(rep))
    changed = [k for k, v in inputs.items() if not v["unchanged"]]
    if changed:
        print("WARNING: an input changed while the tool ran: %s" % ", ".join(changed))
    return 0


if __name__ == "__main__":
    sys.exit(main())
