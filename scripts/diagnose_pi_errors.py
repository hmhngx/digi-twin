#!/usr/bin/env python3
"""
DIAGNOSIS of why the Pi twin one-step predictions are not accurate: it runs EXACTLY the tests of notes/PI_ERROR_DIAGNOSIS_PLAN_2026-11-20.md
(note B), once, on the recorded sessions, and writes ONE new report (markdown and JSON). Standard library only. No network, no
subprocess, no Pi, no Ditto. There is no fitting and no new model: only descriptive statistics and the frozen predictors of
notes/PI_NEXT_VALUE_EVAL_DESIGN_2026-11-20.md (note A), read from scripts/eval_pi_next_value.py, and the trial analysis of
scripts/analyze_pi_proc_trials.py. Both are imported read-only after their SHA-256 matches the pinned one. Every threshold is a constant of
this file written from note B; there is no option for a model, a parameter, a window, a threshold or a test.

    python -I -B scripts/diagnose_pi_errors.py --runs-dir notes/_pi_runs --out-md notes/PI_ERROR_DIAGNOSIS_RESULTS_2026-11-20.md \
        --out-json notes/PI_ERROR_DIAGNOSIS_RESULTS_2026-11-20.json

STATUS: EXPLORATORY. NOT VALIDATED. "Consistent with" is never "caused by": the sessions hold no controlled contrast beyond the
program pairs of E3 and the Saturday controls. No session is blind. Only CPU %, memory % and temperature are used.

WHERE NOTE B LEAVES A CASE OPEN, this file fixes the reading BEFORE the run (they are listed in the report as "readings of note B"):
 1. A case that satisfies neither the CONSISTENT clause nor the INCONSISTENT clause of a rule is NOT DECIDABLE.
 2. E3 (3c): the two pairs of replicates are block 1 (A2 against A4 of block 1) and block 2; "no more than 1 point" is also required in both.
 3. E4 (4b) and E6 (6b): the sub-cells of a cell are the values (clock, n_total) with at least 100 pairs; the difference is the largest
    one among them; a cell with fewer than two such sub-cells is not evaluable.
 4. E5 (5a) has no inconsistent clause: a share under 80 % in some session is NOT DECIDABLE.
 5. E6 (6a): its two clauses address different bands, so the class is given for the idle band (CONSISTENT iff share >= 20 %, else NOT
    DECIDABLE) and for the bands above 5 % (INCONSISTENT iff all evaluable shares < 5 %, CONSISTENT iff any >= 20 %, else NOT DECIDABLE).
 6. E8: each model gets one class per horizon (20 and 100 readings) and an overall class: CONSISTENT / INCONSISTENT iff both horizons agree.
 7. A hold's start reading is the last reading at or before the declared start (phase start, run start); the instants and windows are
    measured from the declared start time; a hold's end is its declared start plus its declared duration.
 8. E1/E10 idle window: from 60 s after the declared start to the declared end of the first idle phase (opening: 300 s).
 9. E7 (7b) compares the reading at the last time at or before the hold's end with the start reading.

EXIT CODES. 0 done; 2 bad input or arguments; 3 a refusal (a pinned file differs, the registered inventory is not reproduced, the results
file of note A does not match the recomputed pairs, or a reading is off the sensor lattice).
"""
from __future__ import annotations

import argparse
import bisect
import hashlib
import importlib.util
import json
import math
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

ROOT = Path(__file__).resolve().parents[1]

# --------------------------------------------------------------------------
# Constants fixed by note B. Do not change them to fit data.
# --------------------------------------------------------------------------
FORMAT = 1
STATUS_LINE = "EXPLORATORY. NOT VALIDATED."
STEP_C = 0.538                           # the sensor step, "1 s" in note B
T01 = 0.1 * STEP_C                       # "0.1 s"
T05 = 0.5 * STEP_C                       # "0.5 s"
T005 = 0.05 * STEP_C                     # "0.05 s"
MIN_N = 100                              # the minimum count of a cell
ROUND = 9
CONSISTENT = "CONSISTENT WITH"
INCONSISTENT = "INCONSISTENT WITH"
NOT_DECIDABLE = "NOT DECIDABLE"
NOT_TESTABLE = "NOT TESTABLE"
COOLING_T_C = 52.0                       # note A, F5
NEAR_IDLE_CPU_PCT = 5.0
IDLE_OFFSET_MS = 60_000                  # the idle level is taken from 60 s after the start of the first idle phase
LATE_INSTANTS_S = (120, 300)             # E2
LAST_WINDOW_MS = 60_000                  # E9: the last 60 s of a hold
PRE_WINDOW_MS = 60_000                   # E10: a trial's pre-window
RESOLUTION_SHARE = 0.80                  # E5a
OWN_LOAD_SHARE_HIGH, OWN_LOAD_SHARE_LOW = 20.0, 5.0   # E6a, percent
CORE_BIG_PP, CORE_SMALL_PP = 5.0, 1.0    # E3c
NEED_MONDAY, NEED_SATURDAY, NEED_RUN1 = 5, 4, 5       # E2 and E7: majorities of 7, 6 and 6
HORIZONS_E8 = (20, 100)
SKILL_HORIZONS = (1, 5, 20, 100)
PROTECTED = ("_pi_runs", "_formula")
SESSIONS = ("run1", "monday", "saturday")
CAUSAL = ("v0", "v1")
BANDS = ("F1:cpu<=5", "F1:5<cpu<=50", "F1:cpu>50")
MONDAY_HOLDS = ("A1_alone", "A2_alone", "A4_alone", "A1_A2", "A1_A2_A3", "A1_A2_A3_A4", "full_load")
SATURDAY_PROGRAMS = ("A1", "A2", "A4")
LEVELS = (("A1_alone", "A2_alone", "A4_alone"), ("A1_A2", "A1_A2_A3"), ("A1_A2_A3_A4",), ("full_load",))

FILES = {"note_b": "notes/PI_ERROR_DIAGNOSIS_PLAN_2026-11-20.md", "eval_results_json": "notes/PI_NEXT_VALUE_EVAL_RESULTS_2026-11-20.json",
         "design_note": "notes/PI_NEXT_VALUE_EVAL_DESIGN_2026-11-20.md", "v0": "notes/PI_MODEL_V0_FROZEN_2026-11-08.json",
         "v1": "notes/PI_MODEL_V1_CANDIDATE_2026-11-14.json"}
RUN_FILES = {"run1_receiver": "receiver_20261030T051323Z.jsonl", "run1_phases": "stimulus_pred1.jsonl",
             "monday_receiver": "receiver_20261110T030822Z.jsonl", "monday_phases": "apps_session_2.jsonl",
             "saturday_logger": "thu_logger.jsonl", "saturday_events": "thu_events.jsonl"}
PIN_EVAL_TOOL = "bb985ff5af3515096f3cfef673fb53884085fe1eb64809e425b1bca5e82cc715"
PIN_ANALYZER = "e5b86fb0994931387118f10fd1393df6bb7502e8ce42461f2e2e25f6183d5e5f"
PINS = {
    "note_b": "e41a3a6502a3deac0184fa59cbfb257fd156e900d39d32325c43e97ffc684ebf",
    "eval_results_json": "82583e668d0f54499cb3acf2a04c62d7f85800881541516f0065d9c6d4107b0f",
    "design_note": "eb26c3db9b19fd25f923338a70ad312fa6acb6ee291ec9950a82678bc232ffae",
    "v0": "d0e9890dd93e8a3d2a839e17349589bbef30bcc663d4d2534639e54578f200ce",
    "v1": "fbda9d6900f70b35b11ab4720ae02eaf6f55b13ce82ada4f9dda27a161cfd7bd",
    "run1_receiver": "80542581cbc3ff3f621c8df9861c24d6a213cab699f1304fd23da077989e4104",
    "run1_phases": "feaea8fbe9d2805e4b57121eeb40db73ecfb6d09ec8afeb403ca301ae3278386",
    "monday_receiver": "bee5ec9d6a6ffb2f231151473365ead30a95197f8e04c7e721382f03c20ebdc0",
    "monday_phases": "eec7a6aab6343fc5a978f38d59ff893fb0e16fc645f7672a82e99fe12a10dc95",
    "saturday_logger": "6da284e448cafc9f72de671da4eae698102736a797b2af90b535c831f8bd842d",
    "saturday_events": "7019462b3def2584166fd0d0b681a8c73956a6032e1c58ee399c5ea5d756d184",
}
READINGS_OF_NOTE_B = [
    "A case that satisfies neither the CONSISTENT clause nor the INCONSISTENT clause of a rule is NOT DECIDABLE.",
    "E3 (3c): the two pairs of replicates are block 1 (A2 against A4) and block 2; 'no more than 1 point' is also required in both pairs.",
    "E4 (4b) and E6 (6b): the sub-cells of a cell are the values with at least 100 pairs; the difference is the largest among them; a cell "
    "with fewer than two such sub-cells is not evaluable.",
    "E5 (5a) has no inconsistent clause: a share under 80 % in some session is NOT DECIDABLE.",
    "E6 (6a): the class is given for the idle band (CONSISTENT iff share >= 20 %, else NOT DECIDABLE) and for the bands above 5 % "
    "(INCONSISTENT iff all evaluable shares are under 5 %, CONSISTENT iff any is 20 % or more, else NOT DECIDABLE).",
    "E8: one class per model and horizon (20 and 100 readings); the overall class is CONSISTENT or INCONSISTENT iff both horizons agree.",
    "A hold's start reading is the last reading at or before its declared start; instants and windows are measured from the declared start; "
    "its end is the declared start plus the declared duration.",
    "E1 and E10: the idle level is the mean temperature from 60 s after the declared start of the first idle phase to its declared end.",
]


class InputError(Exception):
    """An input file or argument is not acceptable (messages name files by their base name only)."""


class RefusalError(Exception):
    """A refusal (exit 3)."""


class PinError(RefusalError):
    """A pinned file is not the pinned one."""


class ReaderCheckError(RefusalError):
    """A registered count or the results file of note A is not reproduced."""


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


EV = _load_pinned("eval_pi_next_value.py", "pi_eval_for_diagnosis", PIN_EVAL_TOOL)
AN = _load_pinned("analyze_pi_proc_trials.py", "pi_analyzer_for_diagnosis", PIN_ANALYZER)


# --------------------------------------------------------------------------
# Comparison helpers (nine decimals, as everywhere else)
# --------------------------------------------------------------------------
def _r(x: float) -> float:
    return round(x, ROUND)


def ge(a: float, b: float) -> bool:
    return _r(a) >= _r(b)


def gt(a: float, b: float) -> bool:
    return _r(a) > _r(b)


def le(a: float, b: float) -> bool:
    return _r(a) <= _r(b)


def lt(a: float, b: float) -> bool:
    return _r(a) < _r(b)


def _mean(xs: Sequence[float]) -> Optional[float]:
    return math.fsum(xs) / len(xs) if xs else None


def _count(xs: Sequence[float], test) -> int:
    return sum(1 for x in xs if test(x))


# --------------------------------------------------------------------------
# The rules of note B, one function each. A result is one of CONSISTENT, INCONSISTENT, NOT_DECIDABLE.
# --------------------------------------------------------------------------
def classify_e1(gaps: Mapping[str, float], biases: Mapping[str, Tuple[Optional[float], int]]) -> str:
    consistent = (len(gaps) == 3 and len(biases) == 3 and all(g is not None and ge(g, STEP_C) for g in gaps.values())
                  and all(b is not None and n >= MIN_N and ge(b, T01) for b, n in biases.values()))
    if consistent:
        return CONSISTENT
    if any(b is not None and n >= MIN_N and lt(abs(b), T01) for b, n in biases.values()):
        return INCONSISTENT
    return NOT_DECIDABLE


def classify_e2(actual: Mapping[str, Sequence[float]], errors: Mapping[str, Sequence[float]]) -> str:
    need = {"monday": NEED_MONDAY, "saturday": NEED_SATURDAY}
    consistent = all(_count(actual.get(s, ()), lambda x: ge(x, STEP_C)) >= need[s] and _count(errors.get(s, ()), lambda x: le(x, -STEP_C)) >= need[s]
                     for s in need)
    if consistent:
        return CONSISTENT
    if all(_count(actual.get(s, ()), lambda x: lt(x, T05)) >= need[s] for s in need):
        return INCONSISTENT
    return NOT_DECIDABLE


def classify_e3_phenomenon(claim: Optional[bool], pred_diff: Optional[float]) -> str:
    if claim is None:
        return NOT_DECIDABLE
    if not claim:
        return INCONSISTENT
    if pred_diff is not None and lt(abs(pred_diff), T01):
        return CONSISTENT
    return NOT_DECIDABLE


def classify_e3_cores(rank_diffs: Sequence[Sequence[float]]) -> str:
    if len(rank_diffs) < 2 or any(not d for d in rank_diffs):
        return NOT_DECIDABLE
    if all(gt(max(d), CORE_BIG_PP) for d in rank_diffs):
        return CONSISTENT
    if all(le(max(d), CORE_SMALL_PP) for d in rank_diffs):
        return INCONSISTENT
    return NOT_DECIDABLE


def classify_cells(cells: Sequence[Mapping[str, Any]]) -> str:
    """E4 (b) and E6 (b): sub-cells with at least MIN_N pairs; the difference of a cell is the largest difference of their biases."""
    diffs = []
    for c in cells:
        biases = [v["bias"] for v in c["values"].values() if v["n"] >= MIN_N and v["bias"] is not None]
        if len(biases) >= 2:
            diffs.append(max(biases) - min(biases))
    if any(ge(d, STEP_C) for d in diffs):
        return CONSISTENT
    if diffs and all(lt(d, T01) for d in diffs):
        return INCONSISTENT
    return NOT_DECIDABLE


def classify_e5a(shares: Mapping[str, float]) -> str:
    return CONSISTENT if len(shares) == 3 and all(ge(s, RESOLUTION_SHARE) for s in shares.values()) else NOT_DECIDABLE


def classify_e5b(first: Mapping[str, float], later: Mapping[str, float]) -> str:
    good = [s for s in first if ge(first[s], T01) and lt(later[s], 0.5 * first[s])]
    if len(good) >= 2:
        return CONSISTENT
    if len(first) == 3 and all(lt(v, T005) for v in first.values()):
        return INCONSISTENT
    return NOT_DECIDABLE


def classify_e5c(effects: Mapping[str, float]) -> str:
    return INCONSISTENT if effects and all(lt(v, T01) for v in effects.values()) else NOT_DECIDABLE


def classify_e6a(bands: Mapping[str, Tuple[Optional[float], int]]) -> Dict[str, str]:
    idle_share, idle_n = bands.get("F1:cpu<=5", (None, 0))
    at_idle = CONSISTENT if idle_n >= MIN_N and idle_share is not None and ge(idle_share, OWN_LOAD_SHARE_HIGH) else NOT_DECIDABLE
    above = [bands[b] for b in ("F1:5<cpu<=50", "F1:cpu>50") if b in bands and bands[b][1] >= MIN_N and bands[b][0] is not None]
    if any(ge(s, OWN_LOAD_SHARE_HIGH) for s, _ in above):
        under = CONSISTENT
    elif above and all(lt(s, OWN_LOAD_SHARE_LOW) for s, _ in above):
        under = INCONSISTENT
    else:
        under = NOT_DECIDABLE
    return {"at_idle": at_idle, "under_load": under}


def classify_e7(a3_errors: Sequence[float], control_errors: Sequence[float], hold_errors: Sequence[float]) -> str:
    if len(a3_errors) < 2 or len(control_errors) < 2:
        return NOT_DECIDABLE
    ref = math.fsum(control_errors) / len(control_errors)
    diffs = [e - ref for e in a3_errors[:2]]
    if all(le(d, -T05) for d in diffs) and _count(hold_errors, lambda x: le(x, -T05)) >= NEED_RUN1:
        return CONSISTENT
    if all(lt(abs(d), T01) for d in diffs):
        return INCONSISTENT
    return NOT_DECIDABLE


def classify_e8_horizon(per_session: Mapping[str, Optional[Mapping[str, Mapping[str, Any]]]]) -> str:
    excess = []
    for s in per_session.values():
        if not s:
            continue
        no, wi = s["no_change"], s["with_change"]
        if no["n"] < MIN_N or wi["n"] < MIN_N:
            continue
        ec = wi["mae_causal"] - no["mae_causal"]
        eo = wi["mae_oracle"] - no["mae_oracle"]
        excess.append((ec, eo))
    if _count([1 for ec, eo in excess if ge(ec, STEP_C) and le(eo, 0.5 * ec)], lambda x: True) >= 2:
        return CONSISTENT
    if excess and all(lt(ec, T05) for ec, _ in excess):
        return INCONSISTENT
    return NOT_DECIDABLE


def classify_e8(per_horizon: Mapping[str, str]) -> str:
    values = list(per_horizon.values())
    if values and all(v == CONSISTENT for v in values):
        return CONSISTENT
    if values and all(v == INCONSISTENT for v in values):
        return INCONSISTENT
    return NOT_DECIDABLE


def classify_e9(levels: Sequence[Mapping[str, float]], saturday_rise: Optional[float]) -> str:
    if len(levels) != 4 or any(lv is None for lv in levels):
        return NOT_DECIDABLE
    slopes = []
    for a, b in zip(levels, levels[1:]):
        if b["cpu"] == a["cpu"]:
            return NOT_DECIDABLE
        slopes.append((b["rise"] - a["rise"]) / (b["cpu"] - a["cpu"]))
    if lt(slopes[0], slopes[1]) and lt(slopes[1], slopes[2]) and saturday_rise is not None and le(abs(saturday_rise - levels[0]["rise"]), STEP_C):
        return CONSISTENT
    per25 = [25.0 * s for s in slopes]
    if lt(max(per25) - min(per25), T01):
        return INCONSISTENT
    return NOT_DECIDABLE


def classify_e10(levels: Mapping[str, float], pre_means: Sequence[float]) -> str:
    if len(levels) != 3:
        return NOT_DECIDABLE
    rng = max(levels.values()) - min(levels.values())
    if len(pre_means) >= 2 and ge(rng, STEP_C) and ge(rng, 2.0 * (max(pre_means) - min(pre_means))):
        return CONSISTENT
    if lt(rng, T05):
        return INCONSISTENT
    return NOT_DECIDABLE


def classify_e11(skills: Mapping[str, Mapping[int, float]]) -> str:
    def qualifies(sk: Mapping[int, float]) -> bool:
        seq = [sk[h] for h in SKILL_HORIZONS]
        return lt(sk[1], T01) and ge(sk[100], T01) and all(le(a, b) for a, b in zip(seq, seq[1:]))

    if sum(1 for sk in skills.values() if qualifies(sk)) >= 2:
        return CONSISTENT
    if len(skills) == 3 and all(ge(sk[1], T01) or lt(sk[100], T01) for sk in skills.values()):
        return INCONSISTENT
    return NOT_DECIDABLE


# --------------------------------------------------------------------------
# Extraction helpers
# --------------------------------------------------------------------------
def nearest_reading(readings: Sequence[Any], t_ms: int) -> int:
    """The index of the reading nearest to t_ms; the earlier one on a tie."""
    times = [r.t_ms for r in readings]
    j = bisect.bisect_left(times, t_ms)
    if j == 0:
        return 0
    if j == len(times):
        return len(times) - 1
    return j - 1 if t_ms - times[j - 1] <= times[j] - t_ms else j


def last_at_or_before(readings: Sequence[Any], t_ms: int) -> Optional[int]:
    times = [r.t_ms for r in readings]
    j = bisect.bisect_right(times, t_ms)
    return j - 1 if j else None


def idle_level(readings: Sequence[Any], start_ms: int, end_ms: int) -> Dict[str, Any]:
    lo = start_ms + IDLE_OFFSET_MS
    rows = [r for r in readings if lo <= r.t_ms <= end_ms]
    return {"temp": _mean([r.temp for r in rows]), "cpu": _mean([r.cpu for r in rows if r.cpu is not None]), "n": len(rows)}


def t_ss(model: Any, cpu: float) -> float:
    return model.a + model.b * min(100.0, max(0.0, cpu))


def _in_regime(pair: Any, regime: str) -> bool:
    if pair.a.cpu > NEAR_IDLE_CPU_PCT:
        return False
    return pair.a.temp < COOLING_T_C if regime == "idle" else pair.a.temp >= COOLING_T_C


def regime_stats(pairs: Sequence[Any], model: Any, regime: str) -> Dict[str, Any]:
    rows = [p for p in pairs if _in_regime(p, regime)]
    if not rows:
        return {"n": 0, "mean_pred_change": None, "mean_actual_change": None, "bias": None}
    pc = [EV.predict(model, p.a.temp, p.a.cpu, p.dt_s) - p.a.temp for p in rows]
    ac = [p.b.temp - p.a.temp for p in rows]
    return {"n": len(rows), "mean_pred_change": math.fsum(pc) / len(rows), "mean_actual_change": math.fsum(ac) / len(rows),
            "bias": (math.fsum(pc) - math.fsum(ac)) / len(rows)}


def free_run_path(model: Any, readings: Sequence[Any], i0: int, i_end: int) -> Optional[List[float]]:
    """The model stepped from reading i0 to reading i_end with the CPU realised in each interval (the reading that ends it)."""
    t = readings[i0].temp
    path = [t]
    for j in range(i0, i_end):
        x, y = readings[j], readings[j + 1]
        if y.cpu is None:
            return None
        t = EV.predict(model, t, y.cpu, (y.t_ms - x.t_ms) / 1000.0)
        path.append(t)
    return path


def late_rise(readings: Sequence[Any], models: Sequence[Any], t0_ms: int) -> Optional[Dict[str, Any]]:
    i0 = last_at_or_before(readings, t0_ms)
    if i0 is None:
        return None
    ia = nearest_reading(readings, t0_ms + LATE_INSTANTS_S[0] * 1000)
    ib = nearest_reading(readings, t0_ms + LATE_INSTANTS_S[1] * 1000)
    if not (i0 < ia < ib):
        return None
    actual = readings[ib].temp - readings[ia].temp
    pred, err = {}, {}
    for m in models:
        path = free_run_path(m, readings, i0, ib)
        if path is None:
            return None
        pred[m.id] = path[ib - i0] - path[ia - i0]
        err[m.id] = pred[m.id] - actual
    return {"i0": i0, "i120": ia, "i300": ib, "actual": actual, "pred": pred, "error": err}


def hold_level(readings: Sequence[Any], t0_ms: int, t1_ms: int) -> Optional[Dict[str, float]]:
    i0 = last_at_or_before(readings, t0_ms)
    if i0 is None:
        return None
    last = [r.temp for r in readings if t1_ms - LAST_WINDOW_MS <= r.t_ms <= t1_ms]
    cpu = [r.cpu for r in readings if t0_ms <= r.t_ms <= t1_ms and r.cpu is not None]
    if not last or not cpu:
        return None
    return {"rise": math.fsum(last) / len(last) - readings[i0].temp, "cpu": math.fsum(cpu) / len(cpu)}


def horizon_origins(readings: Sequence[Any], span: Tuple[int, int], h: int, models: Sequence[Any]) -> List[Dict[str, Any]]:
    """The origins and per-origin raw errors of the horizon evaluation of note A (the same eligibility as the evaluator's)."""
    lo, hi = span
    out = []
    for k in range(len(readings) - h):
        a = readings[k]
        window = readings[k:k + h + 1]
        if a.cpu is None or window[0].t_ms < lo or window[-1].t_ms > hi:
            continue
        if any(not EV.DT_MIN_MS <= y.t_ms - x.t_ms <= EV.DT_MAX_MS for x, y in zip(window, window[1:])):
            continue
        target = window[-1]
        elapsed = (target.t_ms - a.t_ms) / 1000.0
        errs = {"hold_last": a.temp - target.temp}
        for m in models:
            errs[m.id] = EV.predict(m, a.temp, a.cpu, elapsed) - target.temp
        if all(r.cpu is not None for r in window[1:]):
            for m in models:
                t = a.temp
                for x, y in zip(window, window[1:]):
                    t = EV.predict(m, t, y.cpu, (y.t_ms - x.t_ms) / 1000.0)
                errs[m.id + "_oracle"] = t - target.temp
        out.append({"k": k, "t_k": a.t_ms, "t_target": target.t_ms, "errors": errs})
    return out


def phase_windows(records: Sequence[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    out = []
    for rec in records:
        if rec.get("type") == "phase_start" and EV._is_int(rec.get("t_epoch_ms")) and isinstance(rec.get("name"), str) and EV._is_num(rec.get("duration_s")):
            t0 = rec["t_epoch_ms"]
            out.append({"name": rec["name"], "kind": str(rec.get("kind")), "level": rec.get("level"), "t0": t0,
                        "t1": t0 + int(round(rec["duration_s"] * 1000)), "index": rec.get("index")})
    out.sort(key=lambda w: (w["index"] if EV._is_int(w["index"]) else 0, w["t0"]))
    return out


def trial_windows(records: Sequence[Mapping[str, Any]]) -> Dict[str, Dict[str, Any]]:
    starts: Dict[str, Dict[str, Any]] = {}
    ends: Dict[str, int] = {}
    for rec in records:
        if not EV._is_int(rec.get("t_epoch_ms")) or not isinstance(rec.get("id"), str):
            continue
        if rec.get("type") == "run_start":
            run_s = rec.get("run_s") if EV._is_num(rec.get("run_s")) else 300
            starts[rec["id"]] = {"program": rec["program"] if isinstance(rec.get("program"), str) else None, "run_start": rec["t_epoch_ms"], "run_s": run_s}
        elif rec.get("type") == "run_end":
            ends[rec["id"]] = rec["t_epoch_ms"]
    return {tid: {"program": s["program"], "run_start": s["run_start"], "run_end": ends.get(tid, s["run_start"] + int(round(s["run_s"] * 1000)))}
            for tid, s in starts.items()}


def freq_map_receiver(records: Sequence[Mapping[str, Any]]) -> Dict[int, Optional[float]]:
    out: Dict[int, Optional[float]] = {}
    for rec in records:
        if rec.get("type") != "sample" or not isinstance(rec.get("measurements"), dict):
            continue
        ms = rec["measurements"]
        te = ms.get("cpu_temperature_c")
        if not (isinstance(te, dict) and EV._is_num(te.get("value")) and EV._is_int(te.get("measured_at_ms"))):
            continue
        fr = ms.get("cpu_frequency_khz")
        out[te["measured_at_ms"]] = fr["value"] if isinstance(fr, dict) and EV._is_num(fr.get("value")) else None
    return out


def logger_extras(records: Sequence[Mapping[str, Any]]) -> Dict[str, Any]:
    freq: Dict[int, Optional[float]] = {}
    self_cpu: Dict[int, Optional[float]] = {}
    n_total: Dict[int, Optional[int]] = {}
    hw: List[Dict[str, Any]] = []
    for rec in records:
        if rec.get("type") != "sample" or not EV._is_int(rec.get("t_epoch_ms")) or not EV._is_num(rec.get("temp_c")):
            continue
        t = rec["t_epoch_ms"]
        freq[t] = rec["freq_khz_reported"] if EV._is_num(rec.get("freq_khz_reported")) else None
        s = rec.get("self")
        self_cpu[t] = s["cpu_pct"] if isinstance(s, dict) and EV._is_num(s.get("cpu_pct")) else None
        p = rec.get("procs")
        n_total[t] = p["n_total"] if isinstance(p, dict) and EV._is_num(p.get("n_total")) else None
        if isinstance(rec.get("hw"), dict):
            hw.append({"t_ms": t, "temp": rec["temp_c"], "arm_clock_hz": rec["hw"].get("arm_clock_hz"), "throttled_hex": rec["hw"].get("throttled_hex")})
    return {"freq": freq, "self_cpu": self_cpu, "n_total": n_total, "hw": hw}


# --------------------------------------------------------------------------
# The tests of note B, explanation by explanation
# --------------------------------------------------------------------------
def _band_of(cpu: float) -> str:
    return "F1:cpu<=5" if cpu <= NEAR_IDLE_CPU_PCT else ("F1:5<cpu<=50" if cpu <= 50.0 else "F1:cpu>50")


def _stat(values: Sequence[float]) -> Dict[str, Any]:
    return {"n": len(values), "mean": _mean(values)}


class Ctx:
    """Everything the tests read, prepared once."""

    def __init__(self, models, data, pairs, raw, p3, candidate, analysis, analysis_error):
        self.models, self.data, self.pairs, self.raw, self.p3, self.candidate = models, data, pairs, raw, p3, candidate
        self.analysis, self.analysis_error = analysis, analysis_error
        self.phase_windows = {s: phase_windows(raw["phase_records"][s]) for s in ("run1", "monday")}
        self.trials = trial_windows(raw["event_records"])
        opening = next((r for r in raw["event_records"] if r.get("type") == "opening_start" and EV._is_int(r.get("t_epoch_ms"))), None)
        opening_end = next((r for r in raw["event_records"] if r.get("type") == "opening_end" and EV._is_int(r.get("t_epoch_ms"))), None)
        self.opening = None
        if opening is not None:
            end = opening["t_epoch_ms"] + int(round(opening["opening_s"] * 1000)) if EV._is_num(opening.get("opening_s")) else (
                opening_end["t_epoch_ms"] if opening_end else opening["t_epoch_ms"] + 300_000)
            self.opening = (opening["t_epoch_ms"], end)

    def idle_window(self, session: str) -> Optional[Tuple[int, int]]:
        if session == "saturday":
            return self.opening
        name = "idle_start" if session == "run1" else "idle_baseline"
        w = next((w for w in self.phase_windows[session] if w["name"] == name), None)
        return None if w is None else (w["t0"], w["t1"])

    def idle_levels(self) -> Dict[str, Dict[str, Any]]:
        out = {}
        for s in SESSIONS:
            win = self.idle_window(s)
            out[s] = idle_level(self.data[s].readings, win[0], win[1]) if win else {"temp": None, "cpu": None, "n": 0}
        return out


def e1(ctx: Ctx) -> Dict[str, Any]:
    levels = ctx.idle_levels()
    models: Dict[str, Any] = {}
    for m in ctx.models:
        per = {}
        for s in SESSIONS:
            st = regime_stats(ctx.pairs[s], m, "idle")
            lv = levels[s]
            gap = None if lv["temp"] is None or lv["cpu"] is None else t_ss(m, lv["cpu"]) - lv["temp"]
            per[s] = {"idle_level_c": lv["temp"], "idle_cpu_pct": lv["cpu"], "idle_n_readings": lv["n"], "t_ss_at_idle_cpu": None if lv["cpu"] is None else t_ss(m, lv["cpu"]),
                      "gap_c": gap, "gap_steps": None if gap is None else gap / STEP_C, "n_idle": st["n"], "mean_pred_change": st["mean_pred_change"],
                      "mean_actual_change": st["mean_actual_change"], "bias": st["bias"]}
        cls = classify_e1({s: per[s]["gap_c"] for s in SESSIONS}, {s: (per[s]["bias"], per[s]["n_idle"]) for s in SESSIONS})
        models[m.id] = {"class": cls, "sessions": per}
    return {"title": "The 0 % CPU levels against the observed idle levels", "models": models, "classes": {m: models[m]["class"] for m in models}}


def e2(ctx: Ctx) -> Dict[str, Any]:
    holds: Dict[str, List[Dict[str, Any]]] = {"monday": [], "saturday": []}
    skipped: List[str] = []
    for w in ctx.phase_windows["monday"]:
        if w["name"] in MONDAY_HOLDS:
            if w["t1"] - w["t0"] < LATE_INSTANTS_S[1] * 1000:
                skipped.append("%s (declared duration under 300 s)" % w["name"])
                continue
            lr = late_rise(ctx.data["monday"].readings, ctx.models, w["t0"])
            (holds["monday"].append(dict(lr, name=w["name"])) if lr else skipped.append("%s (instants outside the data or no CPU)" % w["name"]))
    for tid, w in ctx.trials.items():
        if w["program"] in SATURDAY_PROGRAMS:
            lr = late_rise(ctx.data["saturday"].readings, ctx.models, w["run_start"])
            (holds["saturday"].append(dict(lr, name=tid)) if lr else skipped.append("%s (instants outside the data or no CPU)" % tid))
    actual = {s: [h["actual"] for h in holds[s]] for s in holds}
    classes, models = {}, {}
    for m in ctx.models:
        errors = {s: [h["error"][m.id] for h in holds[s]] for s in holds}
        classes[m.id] = classify_e2(actual, errors)
        models[m.id] = {"class": classes[m.id], "errors": errors}
    c = ctx.candidate
    g = lambda *p: _dig(c, p)
    quoted = {"c4_sse": g("fits", "C4", "sse"), "c1_sse": g("fits", "C1", "sse"), "c4_edge": g("fits", "C4", "edge"), "c4_eligible": g("eligibility", "C4", "eligible"),
              "c4_rmse": g("cv", "C4", "lopo", "pooled", "free_run", "rmse"), "c1_rmse": g("cv", "C1", "lopo", "pooled", "free_run", "rmse")}
    quoted["rmse_gain_c1_minus_c4"] = None if quoted["c4_rmse"] is None or quoted["c1_rmse"] is None else quoted["c1_rmse"] - quoted["c4_rmse"]
    return {"title": "One time constant against a fast and a slower part", "holds": {s: [{k: v for k, v in h.items() if k != "error"} | {"error": h["error"]} for h in holds[s]] for s in holds},
            "skipped": skipped, "actual_late_rise": actual, "models": models, "classes": classes, "quoted_2b": quoted}


def _dig(obj: Any, path: Sequence[str]) -> Any:
    for p in path:
        if not isinstance(obj, dict) or p not in obj:
            return None
        obj = obj[p]
    return obj


def e3(ctx: Ctx) -> Dict[str, Any]:
    sat = ctx.pairs["saturday"]
    per_program: Dict[str, Dict[str, List[float]]] = {}
    windows = {}
    for tid, w in ctx.trials.items():
        if w["program"] not in ("A2", "A4"):
            continue
        rows = [p for p in sat if p.a.t_ms >= w["run_start"] and p.b.t_ms <= w["run_end"]]
        windows[tid] = {"program": w["program"], "n": len(rows), "mean_actual_change": _mean([p.b.temp - p.a.temp for p in rows]),
                        "mean_pred_change": {m.id: _mean([EV.predict(m, p.a.temp, p.a.cpu, p.dt_s) - p.a.temp for p in rows]) for m in ctx.models}}
        for m in ctx.models:
            per_program.setdefault(w["program"], {}).setdefault(m.id, []).extend([EV.predict(m, p.a.temp, p.a.cpu, p.dt_s) - p.a.temp for p in rows])
    pred_diff = {}
    for m in ctx.models:
        a2, a4 = _mean(per_program.get("A2", {}).get(m.id, [])), _mean(per_program.get("A4", {}).get(m.id, []))
        pred_diff[m.id] = None if a2 is None or a4 is None else a2 - a4
    claim, runbook = None, None
    rank_diffs: List[List[float]] = []
    if ctx.analysis is not None:
        entry = next((p for p in ctx.analysis["pairs"] if {p["a"], p["b"]} == {"A2", "A4"}), None)
        if entry is not None and entry.get("difference") is not None:
            claim = bool(entry["claim"])
            runbook = {"difference_c": entry["difference"], "twice_larger_range_c": entry["twice_larger_range"], "control_drift_c": entry["control_drift"]}
        by = {(t["program"], t.get("block")): t for t in ctx.analysis["trials"]}
        for block in (1, 2):
            a, b = by.get(("A2", block)), by.get(("A4", block))
            if not a or not b or not a.get("per_core_busy_pct") or not b.get("per_core_busy_pct"):
                continue
            va = sorted((v for v in a["per_core_busy_pct"].values() if v is not None), reverse=True)
            vb = sorted((v for v in b["per_core_busy_pct"].values() if v is not None), reverse=True)
            if len(va) == len(vb) and va:
                rank_diffs.append([abs(x - y) for x, y in zip(va, vb)])
    classes = {"phenomenon_" + m.id: classify_e3_phenomenon(claim, pred_diff[m.id]) for m in ctx.models}
    classes["cores"] = classify_e3_cores(rank_diffs)
    programs = [] if ctx.analysis is None else [{"program": p["program"], "rises": p["rises"], "mean_rise": p["mean_rise"], "range": p["range"]} for p in ctx.analysis["programs"]]
    return {"title": "Equal CPU, different heating", "windows": windows, "mean_pred_change_a2_minus_a4": pred_diff, "runbook_claim_a2_vs_a4": claim, "runbook": runbook,
            "programs": programs, "per_core_rank_differences_pp": rank_diffs, "analysis_error": ctx.analysis_error, "classes": classes}


def e4(ctx: Ctx) -> Dict[str, Any]:
    freq_maps = {"run1": ctx.raw["freq"]["run1"], "monday": ctx.raw["freq"]["monday"], "saturday": ctx.raw["logger"]["freq"]}
    confounding: Dict[str, Any] = {}
    cells: Dict[str, List[Dict[str, Any]]] = {m.id: [] for m in ctx.models}
    detail: Dict[str, Any] = {}
    for s in SESSIONS:
        fm = freq_maps[s]
        shares: Dict[str, Dict[str, int]] = {}
        for p in ctx.pairs[s]:
            shares.setdefault(_band_of(p.a.cpu), {}).setdefault(str(fm.get(p.a.t_ms)), 0)
            shares[_band_of(p.a.cpu)][str(fm.get(p.a.t_ms))] += 1
        confounding[s] = shares
        for m in ctx.models:
            for band in BANDS:
                groups: Dict[Any, List[float]] = {}
                for p in ctx.pairs[s]:
                    if _band_of(p.a.cpu) == band:
                        groups.setdefault(fm.get(p.a.t_ms), []).append(EV.predict(m, p.a.temp, p.a.cpu, p.dt_s) - p.b.temp)
                values = {str(f): {"n": len(e), "bias": _mean(e), "mae": _mean([abs(x) for x in e])} for f, e in groups.items() if f is not None}
                cells[m.id].append({"session": s, "band": band, "values": values})
        detail[s] = {m.id: [c for c in cells[m.id] if c["session"] == s] for m in ctx.models}
    hw = ctx.raw["logger"]["hw"]
    hot = [h for h in hw if h["temp"] >= 59.0]
    flags: Dict[str, int] = {}
    for h in hw:
        flags[str(h["throttled_hex"])] = flags.get(str(h["throttled_hex"]), 0) + 1
    first_flag = next((h for h in hw if h["throttled_hex"] not in (None, "0x0")), None)
    hw_summary = {"n_hw_rows": len(hw), "n_rows_at_or_above_59_c": len(hot), "arm_clock_hz_at_or_above_59_c": _tally([h["arm_clock_hz"] for h in hot]),
                  "throttled_hex_counts": flags, "first_nonzero_flag": None if first_flag is None else {"temp_c": first_flag["temp"], "hex": first_flag["throttled_hex"],
                                                                                                    "s_after_first_reading": (first_flag["t_ms"] - ctx.data["saturday"].readings[0].t_ms) / 1000.0}}
    classes = {m.id: classify_cells(cells[m.id]) for m in ctx.models}
    return {"title": "Clock frequency and the soft-limit flag", "confounding_4a": confounding, "cells_4b": detail, "hw_4c": hw_summary, "classes": classes}


def _tally(values: Sequence[Any]) -> Dict[str, int]:
    out: Dict[str, int] = {}
    for v in values:
        out[str(v)] = out.get(str(v), 0) + 1
    return out


def e5(ctx: Ctx) -> Dict[str, Any]:
    shares = {}
    for s in SESSIONS:
        changes = [EV.lattice_index(p.b.temp) - EV.lattice_index(p.a.temp) for p in ctx.pairs[s]]
        shares[s] = (sum(1 for c in changes if abs(c) <= 1) / len(changes)) if changes else 0.0
    diffs: Dict[str, Dict[str, Dict[str, float]]] = {}
    classes: Dict[str, str] = {"5a": classify_e5a(shares)}
    for m in ctx.models:
        first, later = {}, {}
        for s in SESSIONS:
            v = ctx.p3["sessions"][s]["one_step"]["variants"]
            first[s] = v[m.id]["F4a:first60s"]["raw"]["mae"] - v[m.id + "_oracle"]["F4a:first60s"]["raw"]["mae"]
            later[s] = v[m.id]["F4a:later"]["raw"]["mae"] - v[m.id + "_oracle"]["F4a:later"]["raw"]["mae"]
        diffs[m.id] = {"first60s": first, "later": later}
        classes["5b_" + m.id] = classify_e5b(first, later)
    win = ctx.opening
    self_cpu = [ctx.raw["logger"]["self_cpu"].get(r.t_ms) for r in ctx.data["saturday"].readings if win and win[0] + IDLE_OFFSET_MS <= r.t_ms <= win[1]]
    self_pp = _mean([x for x in self_cpu if x is not None])
    effects = {m.id: None if self_pp is None else (1.0 - math.exp(-3.0 / m.tau)) * m.b * self_pp for m in ctx.models}
    classes["5c"] = classify_e5c({k: v for k, v in effects.items() if v is not None}) if all(v is not None for v in effects.values()) else NOT_DECIDABLE
    classes["5d"] = NOT_TESTABLE
    return {"title": "Sensor quantisation; alignment and definition of the CPU window", "within_one_step_share_5a": shares, "causal_minus_oracle_mae_5b": diffs,
            "logger_own_load_pp_5c": self_pp, "effect_on_predicted_step_c_5c": effects, "classes": classes}


def e6(ctx: Ctx) -> Dict[str, Any]:
    ex = ctx.raw["logger"]
    bands: Dict[str, Tuple[Optional[float], int]] = {}
    detail: Dict[str, Any] = {}
    for band in BANDS:
        rows = [p for p in ctx.pairs["saturday"] if _band_of(p.a.cpu) == band]
        both = [(ex["self_cpu"].get(p.a.t_ms), p.a.cpu) for p in rows if ex["self_cpu"].get(p.a.t_ms) is not None]
        mean_self, mean_cpu = _mean([a for a, _ in both]), _mean([b for _, b in both])
        share = None if not both or not mean_cpu else 100.0 * mean_self / mean_cpu
        bands[band] = (share, len(both))
        detail[band] = {"n": len(both), "mean_self_cpu_pct": mean_self, "mean_cpu_pct": mean_cpu, "share_pct": share}
    classes = {"6a_at_idle": None, "6a_under_load": None}
    part = classify_e6a(bands)
    classes["6a_at_idle"], classes["6a_under_load"] = part["at_idle"], part["under_load"]
    totals = [v for v in ex["n_total"].values() if v is not None]
    groups: Dict[str, Any] = {}
    for m in ctx.models:
        by: Dict[Any, List[float]] = {}
        for p in ctx.pairs["saturday"]:
            nt = ex["n_total"].get(p.a.t_ms)
            if _in_regime(p, "idle") and nt is not None:
                by.setdefault(nt, []).append(EV.predict(m, p.a.temp, p.a.cpu, p.dt_s) - p.b.temp)
        values = {str(int(k)): {"n": len(v), "bias": _mean(v)} for k, v in sorted(by.items())}
        groups[m.id] = values
        classes["6b_" + m.id] = classify_cells([{"values": values}])
    return {"title": "The logger's own load and background activity", "own_load_6a": detail, "n_total_range": [min(totals), max(totals)] if totals else None,
            "idle_regime_bias_by_n_total_6b": groups, "classes": classes}


def e7(ctx: Ctx) -> Dict[str, Any]:
    sat = ctx.pairs["saturday"]
    win: Dict[str, Dict[str, Any]] = {}
    for tid, w in ctx.trials.items():
        if w["program"] not in ("A3", None):
            continue
        rows = [p for p in sat if p.a.t_ms >= w["run_start"] and p.b.t_ms <= w["run_end"]]
        win[tid] = {"program": w["program"], "n": len(rows), "mean_actual_change": _mean([p.b.temp - p.a.temp for p in rows]),
                    "mean_error": {m.id: _mean([EV.predict(m, p.a.temp, p.a.cpu, p.dt_s) - p.b.temp for p in rows]) for m in ctx.models}}
    holds = []
    run1 = ctx.data["run1"].readings
    for w in ctx.phase_windows["run1"]:
        if w["kind"] == "mem" and EV._is_num(w["level"]) and w["level"] > 0:
            i0, i1 = last_at_or_before(run1, w["t0"]), last_at_or_before(run1, w["t1"])
            if i0 is None or i1 is None or i1 <= i0:
                continue
            row = {"name": w["name"], "actual_change": run1[i1].temp - run1[i0].temp, "error": {}}
            ok = True
            for m in ctx.models:
                path = free_run_path(m, run1, i0, i1)
                if path is None:
                    ok = False
                    break
                row["error"][m.id] = (path[-1] - path[0]) - row["actual_change"]
            if ok:
                holds.append(row)
    classes, models = {}, {}
    for m in ctx.models:
        a3 = [v["mean_error"][m.id] for k, v in sorted(win.items()) if v["program"] == "A3" and v["mean_error"][m.id] is not None]
        ctrl = [v["mean_error"][m.id] for k, v in sorted(win.items()) if v["program"] is None and v["mean_error"][m.id] is not None]
        classes[m.id] = classify_e7(a3, ctrl, [h["error"][m.id] for h in holds])
        models[m.id] = {"class": classes[m.id], "a3_window_errors": a3, "control_window_errors": ctrl, "run1_hold_errors": [h["error"][m.id] for h in holds]}
    return {"title": "Memory", "saturday_windows_7a": win, "run1_holds_7b": [{"name": h["name"], "actual_change": h["actual_change"]} for h in holds], "models": models, "classes": classes}


def e8(ctx: Ctx) -> Dict[str, Any]:
    detail: Dict[str, Any] = {}
    classes: Dict[str, str] = {}
    for m in ctx.models:
        per_h: Dict[str, str] = {}
        detail[m.id] = {}
        for h in HORIZONS_E8:
            per_session: Dict[str, Optional[Dict[str, Any]]] = {}
            for s in SESSIONS:
                sd = ctx.data[s]
                inst = sorted(sd.instants_all)
                groups: Dict[str, List[Tuple[float, float]]] = {"no_change": [], "with_change": []}
                for o in horizon_origins(sd.readings, sd.span, h, ctx.models):
                    if m.id + "_oracle" not in o["errors"]:
                        continue
                    j = bisect.bisect_right(inst, o["t_k"])
                    has = j < len(inst) and inst[j] <= o["t_target"]
                    groups["with_change" if has else "no_change"].append((abs(o["errors"][m.id]), abs(o["errors"][m.id + "_oracle"])))
                per_session[s] = {g: {"n": len(v), "mae_causal": _mean([a for a, _ in v]), "mae_oracle": _mean([b for _, b in v])} for g, v in groups.items()}
            detail[m.id][str(h)] = per_session
            per_h[str(h)] = classify_e8_horizon({s: (per_session[s] if all(per_session[s][g]["n"] > 0 for g in per_session[s]) else None) for s in per_session})
        classes[m.id] = classify_e8(per_h)
        detail[m.id]["horizon_classes"] = per_h
    return {"title": "The constant-load assumption at longer horizons", "groups": detail, "classes": classes}


def e9(ctx: Ctx) -> Dict[str, Any]:
    holds: Dict[str, Optional[Dict[str, float]]] = {}
    for w in ctx.phase_windows["monday"]:
        if w["name"] in MONDAY_HOLDS:
            holds[w["name"]] = hold_level(ctx.data["monday"].readings, w["t0"], w["t1"])
    levels: List[Optional[Dict[str, float]]] = []
    for group in LEVELS:
        got = [holds[n] for n in group if holds.get(n)]
        levels.append({"cpu": _mean([g["cpu"] for g in got]), "rise": _mean([g["rise"] for g in got]), "holds": len(got)} if got else None)
    sat = []
    for tid, w in ctx.trials.items():
        if w["program"] in SATURDAY_PROGRAMS:
            lv = hold_level(ctx.data["saturday"].readings, w["run_start"], w["run_end"])
            if lv:
                sat.append(dict(lv, name=tid))
    sat_rise = _mean([x["rise"] for x in sat])
    c = ctx.candidate
    quoted = {"c3_sse": _dig(c, ("fits", "C3", "sse")), "c1_sse": _dig(c, ("fits", "C1", "sse")), "c3_rmse": _dig(c, ("cv", "C3", "lopo", "pooled", "free_run", "rmse")),
              "c1_rmse": _dig(c, ("cv", "C1", "lopo", "pooled", "free_run", "rmse"))}
    quoted["rmse_c3_minus_c1"] = None if quoted["c3_rmse"] is None or quoted["c1_rmse"] is None else quoted["c3_rmse"] - quoted["c1_rmse"]
    slopes = []
    if all(levels) and len(levels) == 4:
        slopes = [(b["rise"] - a["rise"]) / (b["cpu"] - a["cpu"]) if b["cpu"] != a["cpu"] else None for a, b in zip(levels, levels[1:])]
    return {"title": "A non-linear steady state T_ss(cpu)", "monday_holds": holds, "levels": levels, "secant_slopes_c_per_cpu_point": slopes,
            "saturday_windows": sat, "saturday_mean_rise_c": sat_rise, "quoted_9b": quoted, "classes": {"9a": classify_e9(levels, sat_rise)}}


def e10(ctx: Ctx, idle: Mapping[str, Mapping[str, Any]], e1r: Mapping[str, Any]) -> Dict[str, Any]:
    levels = {s: idle[s]["temp"] for s in SESSIONS if idle[s]["temp"] is not None}
    pre = {}
    for tid, w in ctx.trials.items():
        rows = [r.temp for r in ctx.data["saturday"].readings if w["run_start"] - PRE_WINDOW_MS <= r.t_ms < w["run_start"]]
        if rows:
            pre[tid] = math.fsum(rows) / len(rows)
    rng_l = None if len(levels) != 3 else max(levels.values()) - min(levels.values())
    rng_p = None if len(pre) < 2 else max(pre.values()) - min(pre.values())
    biases = {m: {s: e1r["models"][m]["sessions"][s]["bias"] for s in SESSIONS} for m in e1r["models"]}
    return {"title": "The idle level moves between sessions", "idle_levels_c": levels, "range_of_levels_c": rng_l, "range_of_levels_steps": None if rng_l is None else rng_l / STEP_C,
            "saturday_pre_window_means_c": pre, "range_of_pre_window_means_c": rng_p, "idle_regime_bias_10b": biases,
            "classes": {"10": classify_e10(levels, list(pre.values())) if len(levels) == 3 else NOT_DECIDABLE}}


def e11(ctx: Ctx) -> Dict[str, Any]:
    models: Dict[str, Any] = {}
    classes: Dict[str, str] = {}
    for m in ctx.models:
        skills: Dict[str, Dict[int, float]] = {}
        for s in SESSIONS:
            sess = ctx.p3["sessions"][s]
            one = sess["one_step"]["variants"]
            sk = {1: one["hold_last"]["F0:all"]["raw"]["mae"] - one[m.id]["F0:all"]["raw"]["mae"]}
            for h in (5, 20, 100):
                v = sess["horizons"][str(h)]["variants"]
                sk[h] = v["hold_last"]["F0:all"]["raw"]["mae"] - v[m.id]["F0:all"]["raw"]["mae"]
            skills[s] = sk
        classes[m.id] = classify_e11(skills)
        models[m.id] = {"class": classes[m.id], "skills": {s: {str(h): v for h, v in sk.items()} for s, sk in skills.items()}}
    return {"title": "The fit objective was long-horizon, the comparison here is one step", "models": models, "classes": classes}


def run_all(ctx: Ctx) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    out["E1"] = e1(ctx)
    out["E2"] = e2(ctx)
    out["E3"] = e3(ctx)
    out["E4"] = e4(ctx)
    out["E5"] = e5(ctx)
    out["E6"] = e6(ctx)
    out["E7"] = e7(ctx)
    out["E8"] = e8(ctx)
    out["E9"] = e9(ctx)
    out["E10"] = e10(ctx, ctx.idle_levels(), out["E1"])
    out["E11"] = e11(ctx)
    return out


# --------------------------------------------------------------------------
# Output and the command line
# --------------------------------------------------------------------------
def check_outputs(out_md: Path, out_json: Path, inputs: Sequence[Path]) -> None:
    resolved = set()
    for p in inputs:
        try:
            resolved.add(p.resolve())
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
        if r in resolved:
            raise InputError("%s: an output may not be an input" % out.name)
        if out.exists():
            raise InputError("%s: already exists and is never overwritten" % out.name)
        if not out.parent.is_dir():
            raise InputError("%s: the folder does not exist" % out.name)
        seen.append(r)
    if seen[0] == seen[1]:
        raise InputError("the two outputs must be different files")


def verify_pins(paths: Mapping[str, Path], pins: Mapping[str, str]) -> None:
    for key, path in paths.items():
        try:
            digest = sha256_lf(path)
        except OSError:
            raise InputError("%s: cannot be read" % Path(path).name)
        if digest != pins[key]:
            raise PinError("%s differs from the pinned file" % Path(path).name)


def _f(x: Any, nd: int = 3) -> str:
    if x is None:
        return "n/a"
    if isinstance(x, bool):
        return "yes" if x else "no"
    if isinstance(x, int):
        return str(x)
    if isinstance(x, float):
        return "%.*f" % (nd, x)
    return str(x)


def _table(head: Sequence[str], rows: Sequence[Sequence[Any]]) -> List[str]:
    out = ["| " + " | ".join(head) + " |", "|" + "|".join("---" for _ in head) + "|"]
    for r in rows:
        out.append("| " + " | ".join(str(c) for c in r) + " |")
    return out


def summary_rows(expl: Mapping[str, Any]) -> List[List[str]]:
    rows = []
    for eid in ["E%d" % i for i in range(1, 12)]:
        for part, cls in expl[eid]["classes"].items():
            rows.append([eid, part, cls])
    return rows


def render_markdown(report: Mapping[str, Any]) -> str:
    X = report["explanations"]
    L: List[str] = ["# Pi twin error diagnosis: results of the one registered run", "",
                    "**%s** One run of `scripts/diagnose_pi_errors.py` on the recorded sessions, running exactly the tests of `%s`. No fitting and no new model; "
                    "nothing was tuned. No electrical-draw measurement exists on a Pi 3 B+; CPU %%, memory %% and temperature only. \"Consistent with\" is "
                    "not a statement of cause: these sessions hold no controlled contrast beyond the program pairs of E3 and the Saturday controls. No session is blind." % (
                        STATUS_LINE, report["note_b"]["path"]), "",
                    "- note B sha256 (LF): `%s`" % report["note_b"]["sha256_lf"], "- tool sha256 (LF): `%s`" % report["tool_sha256_lf"], "",
                    "## 0. Summary of the classes", ""]
    L += _table(["explanation", "part", "class"], summary_rows(X))
    L += ["", "## 1. Readings of note B fixed before the run", ""] + ["- " + t for t in report["readings_of_note_b"]] + [""]
    L += ["## 2. Inputs", ""] + _table(["input", "file", "sha256 (LF)"], [[k, "`%s`" % v["name"], "`%s`" % v["sha256_lf"]] for k, v in report["inputs"].items()]) + [""]
    L += ["## 3. Explanations", ""]
    e = X["E1"]
    L += ["### E1. %s" % e["title"], ""]
    for m, mv in e["models"].items():
        L += ["Model %s: **%s**" % (m, mv["class"]), ""]
        L += _table(["session", "idle level (C)", "idle CPU (%)", "T_ss at idle CPU", "gap (C)", "gap (steps)", "idle-regime pairs", "mean predicted change", "mean actual change", "bias"],
                    [[s, _f(v["idle_level_c"]), _f(v["idle_cpu_pct"]), _f(v["t_ss_at_idle_cpu"]), _f(v["gap_c"]), _f(v["gap_steps"], 2), v["n_idle"], _f(v["mean_pred_change"]),
                      _f(v["mean_actual_change"]), _f(v["bias"])] for s, v in mv["sessions"].items()]) + [""]
    e = X["E2"]
    L += ["### E2. %s" % e["title"], "", "Classes: %s" % ", ".join("%s **%s**" % (m, c) for m, c in e["classes"].items()), ""]
    for s, hs in e["holds"].items():
        L += ["Late rise T(start+300 s) - T(start+120 s), %s (error = predicted late rise - actual late rise):" % s, ""]
        L += _table(["hold", "actual late rise (C)"] + ["error %s (C)" % m for m in e["classes"]], [[h["name"], _f(h["actual"])] + [_f(h["error"][m]) for m in e["classes"]] for h in hs]) + [""]
    if e["skipped"]:
        L += ["Not evaluable: " + "; ".join(e["skipped"]), ""]
    q = e["quoted_2b"]
    L += ["Quoted, not recomputed (2b): training SSE C4 %s against C1 %s; pooled leave-one-phase-out free-run RMSE C4 %s against C1 %s (gain %s C); C4 edge `%s`, eligible %s." % (
        _f(q["c4_sse"], 1), _f(q["c1_sse"], 1), _f(q["c4_rmse"]), _f(q["c1_rmse"]), _f(q["rmse_gain_c1_minus_c4"]), q["c4_edge"], _f(q["c4_eligible"])), ""]
    e = X["E3"]
    L += ["### E3. %s" % e["title"], "", "Classes: %s" % ", ".join("%s **%s**" % (k, c) for k, c in e["classes"].items()), ""]
    L += _table(["run window", "program", "pairs", "mean actual change (C)"] + ["mean predicted change %s" % m for m in e["mean_pred_change_a2_minus_a4"]],
                [[t, w["program"], w["n"], _f(w["mean_actual_change"])] + [_f(w["mean_pred_change"][m]) for m in e["mean_pred_change_a2_minus_a4"]] for t, w in e["windows"].items()]) + [""]
    L += ["Predicted one-step change, A2 minus A4 (pooled windows): " + ", ".join("%s %s C" % (m, _f(v)) for m, v in e["mean_pred_change_a2_minus_a4"].items()) + ".",
          "Runbook rule A2 against A4: claim %s; %s." % (_f(e["runbook_claim_a2_vs_a4"]), "n/a" if e["runbook"] is None else "difference %s C, twice the larger replicate range %s C, control drift %s C" % (
              _f(e["runbook"]["difference_c"]), _f(e["runbook"]["twice_larger_range_c"]), _f(e["runbook"]["control_drift_c"]))), "Per-core rank differences A2 against A4 per block (pp): %s." % (
              e["per_core_rank_differences_pp"] if e["per_core_rank_differences_pp"] else "n/a")]
    if e["analysis_error"]:
        L.append("Trial analysis unavailable: %s." % e["analysis_error"])
    L.append("")
    e = X["E4"]
    L += ["### E4. %s" % e["title"], "", "Classes: %s" % ", ".join("%s **%s**" % (m, c) for m, c in e["classes"].items()), "", "(4a) pairs by CPU band and recorded clock (kHz):", ""]
    rows = []
    for s, bands in e["confounding_4a"].items():
        for b, fr in bands.items():
            rows.append([s, b, ", ".join("%s: %d" % (k, v) for k, v in sorted(fr.items()))])
    L += _table(["session", "band", "pairs by clock"], rows) + ["", "(4b) bias (prediction minus actual) by clock within each band:", ""]
    rows = []
    for s, per in e["cells_4b"].items():
        for m, cl in per.items():
            for c in cl:
                if c["values"]:
                    rows.append([s, m, c["band"], ", ".join("%s: n %d bias %s" % (k, v["n"], _f(v["bias"])) for k, v in sorted(c["values"].items()))])
    L += _table(["session", "model", "band", "clock cells"], rows) + [""]
    h = e["hw_4c"]
    L += ["(4c) Saturday `--hw` rows: %d; rows at 59 C or above: %d, arm clock counts %s; throttled flag counts %s; first nonzero flag %s." % (
        h["n_hw_rows"], h["n_rows_at_or_above_59_c"], h["arm_clock_hz_at_or_above_59_c"], h["throttled_hex_counts"], h["first_nonzero_flag"]), ""]
    e = X["E5"]
    L += ["### E5. %s" % e["title"], "", "Classes: %s" % ", ".join("%s **%s**" % (k, c) for k, c in e["classes"].items()), "",
          "(5a) share of eligible pairs with an actual change of at most one step: " + ", ".join("%s %s" % (s, _f(v)) for s, v in e["within_one_step_share_5a"].items()), "",
          "(5b) raw MAE, causal minus oracle (C):", ""]
    L += _table(["model", "session", "first 60 s", "later"], [[m, s, _f(v["first60s"][s]), _f(v["later"][s])] for m, v in e["causal_minus_oracle_mae_5b"].items() for s in SESSIONS]) + [""]
    L += ["(5c) the logger's own load at idle: %s pp; effect on the predicted step: %s." % (_f(e["logger_own_load_pp_5c"]), ", ".join("%s %s C" % (m, _f(v, 4)) for m, v in e["effect_on_predicted_step_c_5c"].items())), ""]
    e = X["E6"]
    L += ["### E6. %s" % e["title"], "", "Classes: %s" % ", ".join("%s **%s**" % (k, c) for k, c in e["classes"].items()), ""]
    L += _table(["band", "pairs", "mean own load (pp)", "mean cpu_pct", "share (%)"], [[b, v["n"], _f(v["mean_self_cpu_pct"]), _f(v["mean_cpu_pct"]), _f(v["share_pct"], 1)] for b, v in e["own_load_6a"].items()]) + [""]
    L += ["n_total range over the session: %s. Idle-regime bias by n_total (6b):" % (e["n_total_range"],), ""]
    L += _table(["model", "n_total", "pairs", "bias"], [[m, k, v["n"], _f(v["bias"])] for m, g in e["idle_regime_bias_by_n_total_6b"].items() for k, v in g.items()]) + [""]
    e = X["E7"]
    L += ["### E7. %s" % e["title"], "", "Classes: %s" % ", ".join("%s **%s**" % (m, c) for m, c in e["classes"].items()), ""]
    L += _table(["Saturday window", "program", "pairs", "mean actual change"] + ["mean error %s" % m for m in e["classes"]],
                [[t, w["program"] or "control", w["n"], _f(w["mean_actual_change"])] + [_f(w["mean_error"][m]) for m in e["classes"]] for t, w in e["saturday_windows_7a"].items()]) + [""]
    L += _table(["run 1 hold", "actual change (C)"] + ["error %s (C)" % m for m in e["classes"]], [[h["name"], _f(h["actual_change"])] + [_f(e["models"][m]["run1_hold_errors"][i]) for m in e["classes"]]
                                                                                              for i, h in enumerate(e["run1_holds_7b"])]) + [""]
    e = X["E8"]
    L += ["### E8. %s" % e["title"], "", "Classes: %s" % ", ".join("%s **%s**" % (m, c) for m, c in e["classes"].items()), ""]
    rows = []
    for m, per_h in e["groups"].items():
        for h, per_s in per_h.items():
            if h == "horizon_classes":
                continue
            for s, g in per_s.items():
                rows.append([m, h, s, g["no_change"]["n"], _f(g["no_change"]["mae_causal"]), _f(g["no_change"]["mae_oracle"]), g["with_change"]["n"], _f(g["with_change"]["mae_causal"]),
                             _f(g["with_change"]["mae_oracle"]), per_h["horizon_classes"][h] if s == "run1" else ""])
    L += _table(["model", "h", "session", "no change n", "MAE causal", "MAE oracle", "with change n", "MAE causal", "MAE oracle", "horizon class"], rows) + [""]
    e = X["E9"]
    L += ["### E9. %s" % e["title"], "", "Classes: %s" % ", ".join("%s **%s**" % (k, c) for k, c in e["classes"].items()), ""]
    L += _table(["Monday hold", "late level minus start reading (C)", "mean CPU (%)"], [[n, _f(v and v["rise"]), _f(v and v["cpu"])] for n, v in e["monday_holds"].items()]) + [""]
    L += ["Levels (mean cpu, mean rise): %s. Secant slopes (C per CPU point): %s. Saturday windows mean rise: %s C." % (
        [None if lv is None else (_f(lv["cpu"], 1), _f(lv["rise"], 2)) for lv in e["levels"]], [_f(s) for s in e["secant_slopes_c_per_cpu_point"]], _f(e["saturday_mean_rise_c"])), ""]
    q = e["quoted_9b"]
    L += ["Quoted, not recomputed (9b): C3 SSE %s against C1 %s; pooled free-run RMSE C3 %s against C1 %s." % (_f(q["c3_sse"], 1), _f(q["c1_sse"], 1), _f(q["c3_rmse"]), _f(q["c1_rmse"])), ""]
    e = X["E10"]
    L += ["### E10. %s" % e["title"], "", "Classes: %s" % ", ".join("%s **%s**" % (k, c) for k, c in e["classes"].items()), "",
          "Idle levels (C): %s; range %s C (%s steps)." % ({s: _f(v) for s, v in e["idle_levels_c"].items()}, _f(e["range_of_levels_c"]), _f(e["range_of_levels_steps"], 2)),
          "Saturday trial pre-window means (C): %s; range %s C." % ({k: _f(v) for k, v in e["saturday_pre_window_means_c"].items()}, _f(e["range_of_pre_window_means_c"])), ""]
    e = X["E11"]
    L += ["### E11. %s" % e["title"], "", "Classes: %s" % ", ".join("%s **%s**" % (m, c) for m, c in e["classes"].items()), "", "Skill = MAE hold-last minus MAE model (C), raw, all eligible pairs:", ""]
    L += _table(["model", "session", "h = 1", "h = 5", "h = 20", "h = 100"], [[m, s] + [_f(sk[str(h)]) for h in SKILL_HORIZONS] for m, mv in e["models"].items() for s, sk in mv["skills"].items()]) + [""]
    L += ["## 4. What this cannot show", "",
          "- A class is a statement about recorded data only: it says whether the numbers agree with an explanation, never what caused an error.",
          "- Three sessions, none blind; the Saturday set holds 10 trials (two per program, two controls); one board, one room.",
          "- Where an explanation needs a controlled contrast (E3's cause beyond core distribution, E4's clock effect, E7, E9), the plan lists the new data it needs.",
          "- The per-core, `n_total`, clock and own-load numbers are post-hoc looks at the Saturday logger.", "", "Amendments: none.", ""]
    return "\n".join(L)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Run the pre-registered diagnosis tests of note B once on the recorded sessions (no fitting).", allow_abbrev=False)
    p.add_argument("--runs-dir", required=True, help="folder holding the six recorded files of the three sessions (read only)")
    p.add_argument("--out-md", required=True, help="new markdown report (must not exist)")
    p.add_argument("--out-json", required=True, help="new JSON report (must not exist)")
    return p


def _read(path: Path) -> List[Dict[str, Any]]:
    return EV.read_jsonl(path)[0]


def _run(args: argparse.Namespace, root: Path, pins: Mapping[str, str], expected: Mapping[str, Mapping[str, Any]]) -> int:
    runs = Path(args.runs_dir)
    out_md, out_json = Path(args.out_md), Path(args.out_json)
    paths = {k: root / v for k, v in FILES.items()}
    paths.update({k: runs / v for k, v in RUN_FILES.items()})
    check_outputs(out_md, out_json, list(paths.values()))
    if not runs.is_dir():
        raise InputError("%s: not a folder" % runs.name)
    for path in paths.values():
        if not path.is_file():
            raise InputError("%s: cannot be read" % path.name)
    verify_pins(paths, pins)                                   # before anything is read
    digests = {k: sha256_lf(p) for k, p in paths.items()}
    ctx = build_ctx(root, runs, expected)
    explanations = run_all(ctx)
    verify_pins(paths, pins)                                   # after: no input changed during the run
    inputs = {k: {"name": (FILES[k] if k in FILES else RUN_FILES[k]), "sha256_lf": digests[k]} for k in paths if k != "note_b"}
    report = {"format": FORMAT, "status": STATUS_LINE, "note_b": {"path": FILES["note_b"], "sha256_lf": digests["note_b"]}, "tool_sha256_lf": sha256_lf(Path(__file__)),
              "inputs": inputs, "models": {m.id: {"a": m.a, "b": m.b, "tau_s": m.tau} for m in ctx.models}, "readings_of_note_b": READINGS_OF_NOTE_B,
              "explanations": explanations, "summary": [{"explanation": r[0], "part": r[1], "class": r[2]} for r in summary_rows(explanations)]}
    md = render_markdown(report)
    js = json.dumps(report, indent=2) + "\n"
    try:
        with open(out_md, "x", encoding="utf-8", newline="\n") as handle:
            handle.write(md)
        with open(out_json, "x", encoding="utf-8", newline="\n") as handle:
            handle.write(js)
    except FileExistsError:
        raise InputError("an output appeared during the run and is never overwritten")
    print("wrote %s and %s" % (out_md.name, out_json.name))
    return 0


def build_ctx(root: Path, runs: Path, expected: Mapping[str, Mapping[str, Any]]) -> Ctx:
    models = EV.load_models(root)
    data = {s: EV.load_session(s, runs) for s in SESSIONS}
    pairs: Dict[str, List[Any]] = {}
    for s in SESSIONS:
        sd = data[s]
        EV.check_inventory(s, EV.inventory(sd.readings, sd.span, sd.instants_all, sd.instants_cpu, sd.blocks), expected[s])
        pairs[s] = EV.eligible_pairs(sd.readings, sd.span)[0]
    try:
        p3 = json.loads((root / FILES["eval_results_json"]).read_text(encoding="utf-8"))
        candidate = json.loads((root / FILES["v1"]).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise InputError("a results or model file is not readable JSON")
    for s in SESSIONS:
        one = p3["sessions"][s]["one_step"]
        hold = math.fsum(abs(p.a.temp - p.b.temp) for p in pairs[s]) / len(pairs[s])
        if one["n_pairs"] != len(pairs[s]) or abs(one["variants"]["hold_last"]["F0:all"]["raw"]["mae"] - hold) > 1e-9:
            raise ReaderCheckError("%s: the results file of note A does not match the recomputed pairs" % s)
    raw = {"phase_records": {"run1": _read(runs / RUN_FILES["run1_phases"]), "monday": _read(runs / RUN_FILES["monday_phases"])},
           "event_records": _read(runs / RUN_FILES["saturday_events"]),
           "freq": {"run1": freq_map_receiver(_read(runs / RUN_FILES["run1_receiver"])), "monday": freq_map_receiver(_read(runs / RUN_FILES["monday_receiver"]))},
           "logger": logger_extras(_read(runs / RUN_FILES["saturday_logger"]))}
    analysis, analysis_error = None, None
    try:
        analysis = AN.analyse(_read(runs / RUN_FILES["saturday_logger"]), raw["event_records"])
    except (AN.InputError, KeyError, TypeError, ValueError, IndexError) as exc:
        analysis_error = type(exc).__name__
    return Ctx(models, data, pairs, raw, p3, candidate, analysis, analysis_error)


def main(argv: Optional[Sequence[str]] = None, *, root: Optional[Path] = None, pins: Optional[Mapping[str, str]] = None,
         expected: Optional[Mapping[str, Mapping[str, Any]]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return _run(args, ROOT if root is None else Path(root), PINS if pins is None else pins, EV.EXPECTED if expected is None else expected)
    except (InputError, EV.InputError) as exc:
        print("ERROR: %s" % exc, file=sys.stderr)
        return 2
    except (RefusalError, EV.RefusalError) as exc:
        print("REFUSED: %s" % exc, file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())
