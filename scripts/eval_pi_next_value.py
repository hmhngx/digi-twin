#!/usr/bin/env python3
"""
EVALUATOR of one-step (and longer-horizon) temperature predictions of the Pi twin models against the next recorded reading, exactly as
pre-registered in notes/PI_NEXT_VALUE_EVAL_DESIGN_2026-11-20.md. It runs the registered evaluation ONCE on the three recorded sessions and
writes ONE new report (markdown and JSON). Standard library only. No network, no subprocess, no Pi, no Ditto. It tunes nothing: there is
no option for a model, a parameter, a window, a threshold, a stratum or a horizon; every number that decides something is a constant of
this file written from the note.

    python -I -B scripts/eval_pi_next_value.py --runs-dir notes/_pi_runs --out-md notes/PI_NEXT_VALUE_EVAL_RESULTS_2026-11-20.md \
        --out-json notes/PI_NEXT_VALUE_EVAL_RESULTS_2026-11-20.json

STATUS: EXPLORATORY. NOT VALIDATED. Every score is a comparison with recorded data of one board. No session is blind. The Pi 3 B+ has no
power measurement: only CPU %, memory % and temperature are used.

WHAT IT READS (opened for reading only, hashed before and after, never changed): the design note, the two model files, and the six
recorded files of the three sessions (each pinned by the SHA-256 of the file with CRLF replaced by LF). A pinned file that differs, a
registered count of the inventory that is not reproduced, or a reading off the sensor lattice stops the tool before any result is written.

WHAT IT WRITES. Only --out-md and --out-json, each created with open(path, "x"): an existing file is refused, a path containing
_pi_runs or _formula is refused, an output that is also an input is refused.

EXIT CODES. 0 done (the outcome may be NOT SATISFACTORY: that is a valid result); 2 bad input or arguments; 3 a refusal (a pinned file
differs, a registered count is not reproduced, a reading is off the lattice).
"""
from __future__ import annotations

import argparse
import bisect
import hashlib
import json
import math
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, NamedTuple, Optional, Sequence, Tuple

ROOT = Path(__file__).resolve().parents[1]

# --------------------------------------------------------------------------
# Constants fixed by the design note. Do not change them to fit data.
# --------------------------------------------------------------------------
FORMAT = 1
STATUS_LINE = "EXPLORATORY. NOT VALIDATED."
STEP_C = 0.538                                    # section 1.3: the sensor step
LATTICE_ANCHOR_C = 46.160                         # section 1.3: all readings are 46.160 + 0.538 * n
LATTICE_TOL_STEPS = 1e-6
HORIZONS = (5, 20, 100)                           # section 5, in readings (about 15, 60 and 300 s)
DT_MIN_MS, DT_MAX_MS = 2500, 3500                 # section 1.1, inclusive
MERGE_GAP_MS = 2000                               # section 3: change instants within 2 s of the last kept one are merged
FIRST_WINDOW_MS = 60_000                          # section 3, F4
NEAR_IDLE_CPU_PCT = 5.0                           # section 3, F1
MID_CPU_PCT = 50.0
T_BANDS_C = (50.0, 60.0, 70.0)                    # section 3, F2
COOLING_T_C = 52.0                                # section 3, F5
MIN_BLOCK_PAIRS = 5                               # section 4
MIN_EVIDENCE = 100                                # section 6
MIN_BLOCKS = 10                                   # section 6
SKILL_STEPS = 0.1                                 # section 6, K1 and K3: 0.1 of a sensor step
BIAS_STEPS = 0.5                                  # section 6, K4: half a sensor step
EXACT_GAIN = 0.1                                  # section 6, K5: a tenth of the pairs hold-last gets wrong
ROUND = 9                                         # float-fuzz guard
PROTECTED = ("_pi_runs", "_formula")
CPU_FREE_PROGRAM = "A3"                           # section 3: the memory holder, left out of the CPU-carrying change list

STRATA_ORDER = ("F0:all", "F1:cpu<=5", "F1:5<cpu<=50", "F1:cpu>50", "F1:cpu>5", "F2:T<50", "F2:50<=T<60", "F2:60<=T<70", "F2:T>=70",
                "F3:up", "F3:flat", "F3:down", "F3:none", "F4a:first60s", "F4a:later", "F4b:first60s", "F4b:later",
                "F5:idle_regime", "F5:cooling_regime")
CRITERIA = ("K1", "K2", "K3", "K4", "K5", "K6")
SESSIONS = ("run1", "monday", "saturday")
CAUSAL = ("v0", "v1")

FILES = {"design_note": "notes/PI_NEXT_VALUE_EVAL_DESIGN_2026-11-20.md", "v0": "notes/PI_MODEL_V0_FROZEN_2026-11-08.json",
         "v1": "notes/PI_MODEL_V1_CANDIDATE_2026-11-14.json"}
RUN_FILES = {"run1_receiver": "receiver_20261030T051323Z.jsonl", "run1_phases": "stimulus_pred1.jsonl",
             "monday_receiver": "receiver_20261110T030822Z.jsonl", "monday_phases": "apps_session_2.jsonl",
             "saturday_logger": "thu_logger.jsonl", "saturday_events": "thu_events.jsonl"}
SESSION_FILES = {"run1": ("run1_receiver", "run1_phases"), "monday": ("monday_receiver", "monday_phases"),
                 "saturday": ("saturday_logger", "saturday_events")}
SESSION_LABELS = {"run1": "run 1 (2026-10-30)", "monday": "Monday (2026-11-09, second attempt)", "saturday": "Saturday trial set (14 Nov)"}

# SHA-256 of each file with CRLF replaced by LF, as checked on 2026-11-20 (design note section 10).
PINS = {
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

# The registered inventory (design note section 10, reader checks). Order of the lists: cpu bands (<=5, 5-50, >50); temperature bands
# (<50, 50-60, 60-70, >=70); previous step (up, flat, down); F5 (idle regime, cooling regime); persistence (unchanged, +1, -1, up more,
# down more).
EXPECTED: Dict[str, Dict[str, Any]] = {
    "run1": {"readings_temp": 762, "readings_cpu": 761, "eligible_pairs": 660, "unscored_in_span": 0, "cpu_bands": [415, 74, 171],
             "t_bands": [110, 399, 146, 5], "prev": [178, 298, 184], "instants_all": 28, "instants_cpu": 16, "first60_all": 419,
             "first60_cpu": 260, "f5": [173, 242], "blocks": 29, "persistence": [298, 124, 124, 54, 60]},
    "monday": {"readings_temp": 1570, "readings_cpu": 1569, "eligible_pairs": 1240, "unscored_in_span": 0, "cpu_bands": [515, 305, 420],
               "t_bands": [100, 602, 359, 179], "prev": [329, 595, 316], "instants_all": 14, "instants_cpu": 12, "first60_all": 280,
               "first60_cpu": 240, "f5": [137, 378], "blocks": 15, "persistence": [596, 238, 225, 90, 91]},
    "saturday": {"readings_temp": 2700, "readings_cpu": 2699, "eligible_pairs": 2597, "unscored_in_span": 0, "cpu_bands": [1991, 606, 0],
                 "t_bands": [1752, 841, 4, 0], "prev": [694, 1219, 684], "instants_all": 16, "instants_cpu": 12, "first60_all": 320,
                 "first60_cpu": 240, "f5": [1924, 67], "blocks": 11, "persistence": [1220, 528, 506, 166, 177]},
}

ROLES = {"run1": {"hold_last": "reference", "v0": "in-sample", "v1": "in-sample"},
         "monday": {"hold_last": "reference", "v0": "out-of-sample", "v1": "in-sample"},
         "saturday": {"hold_last": "reference", "v0": "out-of-sample", "v1": "out-of-sample"}}
ORACLE_LABEL = "uses information not available at prediction time"


class InputError(Exception):
    """An input file or argument is not acceptable (messages name files by their base name only)."""


class RefusalError(Exception):
    """A refusal (exit 3)."""


class PinError(RefusalError):
    """A pinned file is not the pinned one."""


class ReaderCheckError(RefusalError):
    """A registered count of the inventory is not reproduced."""


class LatticeError(RefusalError):
    """A reading is off the sensor lattice."""


class Reading(NamedTuple):
    t_ms: int
    temp: float
    cpu: Optional[float]
    mem: Optional[float]


class Model(NamedTuple):
    id: str
    a: float
    b: float
    tau: float


class Block(NamedTuple):
    name: str
    start_ms: int
    load: str


class Pair(NamedTuple):
    i: int
    a: Reading
    b: Reading
    dt_s: float
    prev: str


class PhaseStart(NamedTuple):
    index: int
    name: str
    kind: str
    level: Any
    apps: List[str]
    t_ms: int


class AppEvent(NamedTuple):
    type: str
    name: str
    t_ms: int


class PhaseLog(NamedTuple):
    phases: List[PhaseStart]
    end_ms: int
    app_events: List[AppEvent]


class EventLog(NamedTuple):
    start_ms: int
    end_ms: int
    trial_starts: List[Tuple[str, int]]
    app_events: List[AppEvent]
    programs: Dict[str, Optional[str]]


class SessionData(NamedTuple):
    name: str
    readings: List[Reading]
    span: Tuple[int, int]
    instants_all: List[int]
    instants_cpu: List[int]
    blocks: List[Block]
    bad_lines: int


# --------------------------------------------------------------------------
# Files (read_jsonl and sha256_lf are copies of the frozen runner's; a test holds them equal)
# --------------------------------------------------------------------------
def _is_num(x: Any) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _is_int(x: Any) -> bool:
    return isinstance(x, int) and not isinstance(x, bool)


def sha256_lf(path: Any) -> str:
    with open(path, "rb") as handle:
        data = handle.read()
    return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()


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


# --------------------------------------------------------------------------
# The sensor lattice and the predictors (sections 1.2 and 1.3)
# --------------------------------------------------------------------------
def lattice_index(temp_c: float) -> int:
    x = (temp_c - LATTICE_ANCHOR_C) / STEP_C
    n = round(x)
    if abs(x - n) > LATTICE_TOL_STEPS:
        raise LatticeError("a reading is off the sensor lattice (%.6f steps from the nearest lattice value)" % abs(x - n))
    return int(n)


def nearest_index(value_c: float) -> int:
    """The lattice index nearest to value_c; an exact half goes up."""
    return int(math.floor(round((value_c - LATTICE_ANCHOR_C) / STEP_C, ROUND) + 0.5))


def index_to_temp(n: int) -> float:
    return LATTICE_ANCHOR_C + STEP_C * n


def predict(model: Model, temp_c: float, cpu_pct: float, dt_s: float) -> float:
    """T_ss = a + b * clamp(cpu, 0, 100); T_pred = T_ss + (T - T_ss) * exp(-dt / tau)."""
    t_ss = model.a + model.b * min(100.0, max(0.0, cpu_pct))
    return t_ss + (temp_c - t_ss) * math.exp(-dt_s / model.tau)


def rounded_error_steps(model: Model, a: Reading, b: Reading, dt_s: float) -> int:
    return nearest_index(predict(model, a.temp, a.cpu, dt_s)) - lattice_index(b.temp)


def validate_lattice(readings: Sequence[Reading]) -> None:
    for r in readings:
        lattice_index(r.temp)


# --------------------------------------------------------------------------
# Readers (section 1.1)
# --------------------------------------------------------------------------
def _value(entry: Any) -> Optional[float]:
    if isinstance(entry, dict) and _is_num(entry.get("value")):
        return float(entry["value"])
    return None


def _check_increasing(rows: Sequence[Reading], what: str) -> None:
    for x, y in zip(rows, rows[1:]):
        if y.t_ms <= x.t_ms:
            raise InputError("%s: temperature stamps are not strictly increasing" % what)


def readings_from_receiver(records: Sequence[Mapping[str, Any]]) -> List[Reading]:
    """The temperature stamp and value of each sample, with the CPU and memory value of the SAME sample."""
    out: List[Reading] = []
    for rec in records:
        if rec.get("type") != "sample" or not isinstance(rec.get("measurements"), dict):
            continue
        ms = rec["measurements"]
        te = ms.get("cpu_temperature_c")
        if not (isinstance(te, dict) and _is_num(te.get("value")) and _is_int(te.get("measured_at_ms"))):
            continue
        out.append(Reading(te["measured_at_ms"], float(te["value"]), _value(ms.get("cpu_utilization")), _value(ms.get("memory_utilization"))))
    _check_increasing(out, "receiver log")
    return out


def readings_from_logger(records: Sequence[Mapping[str, Any]]) -> List[Reading]:
    out: List[Reading] = []
    for rec in records:
        if rec.get("type") != "sample" or not _is_int(rec.get("t_epoch_ms")) or not _is_num(rec.get("temp_c")):
            continue
        cpu = float(rec["cpu_pct"]) if _is_num(rec.get("cpu_pct")) else None
        mem = float(rec["mem_pct"]) if _is_num(rec.get("mem_pct")) else None
        out.append(Reading(rec["t_epoch_ms"], float(rec["temp_c"]), cpu, mem))
    _check_increasing(out, "logger log")
    return out


def parse_phase_log(records: Sequence[Mapping[str, Any]]) -> PhaseLog:
    starts: Dict[int, PhaseStart] = {}
    end_ms: Optional[int] = None
    events: List[AppEvent] = []
    for rec in records:
        kind = rec.get("type")
        if kind == "phase_start" and _is_int(rec.get("index")) and _is_int(rec.get("t_epoch_ms")) and isinstance(rec.get("name"), str):
            apps = rec.get("apps") if isinstance(rec.get("apps"), list) else []
            starts[rec["index"]] = PhaseStart(rec["index"], rec["name"], str(rec.get("kind")), rec.get("level"), [str(a) for a in apps],
                                              rec["t_epoch_ms"])
        elif kind == "end" and _is_int(rec.get("t_epoch_ms")):
            end_ms = rec["t_epoch_ms"]
        elif kind in ("app_start", "app_stop") and isinstance(rec.get("name"), str) and _is_int(rec.get("t_epoch_ms")):
            events.append(AppEvent(kind, rec["name"], rec["t_epoch_ms"]))
    if not starts:
        raise InputError("phase log: no phase_start record")
    if end_ms is None:
        raise InputError("phase log: no end record")
    return PhaseLog([starts[i] for i in sorted(starts)], end_ms, events)


def parse_events(records: Sequence[Mapping[str, Any]]) -> EventLog:
    start_ms: Optional[int] = None
    end_ms: Optional[int] = None
    trials: List[Tuple[str, int]] = []
    events: List[AppEvent] = []
    programs: Dict[str, Optional[str]] = {}
    for rec in records:
        kind = rec.get("type")
        if not _is_int(rec.get("t_epoch_ms")):
            continue
        if kind == "start" and start_ms is None:
            start_ms = rec["t_epoch_ms"]
        elif kind == "end":
            end_ms = rec["t_epoch_ms"]
        elif kind == "trial_start" and isinstance(rec.get("id"), str):
            trials.append((rec["id"], rec["t_epoch_ms"]))
        elif kind in ("app_start", "app_stop") and isinstance(rec.get("program"), str):
            events.append(AppEvent(kind, rec["program"], rec["t_epoch_ms"]))
        elif kind == "run_start" and isinstance(rec.get("id"), str):
            programs[rec["id"]] = rec["program"] if isinstance(rec.get("program"), str) else None
    if start_ms is None:
        raise InputError("event log: no start record")
    if end_ms is None:
        raise InputError("event log: no end record")
    return EventLog(start_ms, end_ms, trials, events, programs)


def span_of_phase_log(pl: PhaseLog) -> Tuple[int, int]:
    return (pl.phases[0].t_ms, pl.end_ms)


def span_of_events(el: EventLog) -> Tuple[int, int]:
    return (el.start_ms, el.end_ms)


# --------------------------------------------------------------------------
# Declared load changes and blocks (sections 3 and 4): dated only from the phase and event logs
# --------------------------------------------------------------------------
def merge_instants(times: Sequence[int], gap_ms: int = MERGE_GAP_MS) -> List[int]:
    out: List[int] = []
    for t in sorted(times):
        if out and t - out[-1] <= gap_ms:
            continue
        out.append(t)
    return out


def _declared_cpu(p: PhaseStart) -> float:
    return float(p.level) if p.kind == "cpu" and _is_num(p.level) and p.level > 0 else 0.0


def instants_run1(pl: PhaseLog) -> Tuple[List[int], List[int]]:
    """(every phase start after the first, the starts at which the declared CPU level changes)."""
    every = [p.t_ms for p in pl.phases[1:]]
    cpu: List[int] = []
    prev = _declared_cpu(pl.phases[0])
    for p in pl.phases[1:]:
        level = _declared_cpu(p)
        if level != prev:
            cpu.append(p.t_ms)
        prev = level
    return every, cpu


def instants_apps(events: Sequence[AppEvent]) -> Tuple[List[int], List[int]]:
    return (merge_instants([e.t_ms for e in events]), merge_instants([e.t_ms for e in events if e.name != CPU_FREE_PROGRAM]))


def blocks_from_phases(pl: PhaseLog) -> List[Block]:
    out = []
    for p in pl.phases:
        if p.apps:
            load = "+".join(p.apps)
        elif p.kind in ("cpu", "mem") and _is_num(p.level) and p.level > 0:
            load = "%s %g" % (p.kind, p.level)
        else:
            load = "idle"
        out.append(Block(p.name, p.t_ms, load))
    return out


def blocks_from_events(el: EventLog) -> List[Block]:
    out = [Block("opening", el.start_ms, "idle")]
    for tid, t in sorted(el.trial_starts, key=lambda x: x[1]):
        out.append(Block(tid, t, el.programs.get(tid) or "control"))
    return out


# --------------------------------------------------------------------------
# Pairs and strata (sections 1.1 and 3)
# --------------------------------------------------------------------------
def _direction(prev_temp: float, temp: float) -> str:
    d = lattice_index(temp) - lattice_index(prev_temp)
    return "up" if d > 0 else ("down" if d < 0 else "flat")


def eligible_pairs(readings: Sequence[Reading], span: Tuple[int, int]) -> Tuple[List[Pair], List[Dict[str, Any]]]:
    lo, hi = span
    pairs: List[Pair] = []
    unscored: List[Dict[str, Any]] = []
    for i in range(len(readings) - 1):
        a, b = readings[i], readings[i + 1]
        if not (a.t_ms >= lo and b.t_ms <= hi):
            continue
        lattice_index(a.temp)
        lattice_index(b.temp)
        dms = b.t_ms - a.t_ms
        if a.cpu is None:
            unscored.append({"i": i, "t_ms": a.t_ms, "dt_s": dms / 1000.0, "reason": "no cpu_k"})
            continue
        if not DT_MIN_MS <= dms <= DT_MAX_MS:
            unscored.append({"i": i, "t_ms": a.t_ms, "dt_s": dms / 1000.0, "reason": "dt outside 2.5 to 3.5 s"})
            continue
        prev = "none" if i == 0 else _direction(readings[i - 1].temp, a.temp)
        pairs.append(Pair(i, a, b, dms / 1000.0, prev))
    return pairs, unscored


def _first_window(t_ms: int, instants: Sequence[int]) -> bool:
    j = bisect.bisect_right(instants, t_ms) - 1
    return j >= 0 and t_ms - instants[j] < FIRST_WINDOW_MS


def strata_of(pair: Pair, instants_all: Sequence[int], instants_cpu: Sequence[int]) -> List[str]:
    cpu, temp = pair.a.cpu, pair.a.temp
    s = ["F0:all"]
    if cpu <= NEAR_IDLE_CPU_PCT:
        s.append("F1:cpu<=5")
    elif cpu <= MID_CPU_PCT:
        s += ["F1:5<cpu<=50", "F1:cpu>5"]
    else:
        s += ["F1:cpu>50", "F1:cpu>5"]
    if temp < T_BANDS_C[0]:
        s.append("F2:T<50")
    elif temp < T_BANDS_C[1]:
        s.append("F2:50<=T<60")
    elif temp < T_BANDS_C[2]:
        s.append("F2:60<=T<70")
    else:
        s.append("F2:T>=70")
    s.append("F3:" + pair.prev)
    s.append("F4a:first60s" if _first_window(pair.a.t_ms, instants_all) else "F4a:later")
    s.append("F4b:first60s" if _first_window(pair.a.t_ms, instants_cpu) else "F4b:later")
    if cpu <= NEAR_IDLE_CPU_PCT:
        s.append("F5:idle_regime" if temp < COOLING_T_C else "F5:cooling_regime")
    return s


# --------------------------------------------------------------------------
# Metrics (section 3)
# --------------------------------------------------------------------------
def metrics_of(rows: Sequence[Tuple[float, int]]) -> Dict[str, Any]:
    """rows: (raw error in C, rounded error in whole steps), errors being prediction minus actual."""
    n = len(rows)
    if n == 0:
        return {"n": 0, "raw": {"mae": None, "rmse": None, "bias": None, "within1": None},
                "rounded": {"mae": None, "rmse": None, "bias": None, "within1": None, "exact": None}}
    raw = [r for r, _ in rows]
    st = [s for _, s in rows]
    return {
        "n": n,
        "raw": {"mae": math.fsum(abs(e) for e in raw) / n, "rmse": math.sqrt(math.fsum(e * e for e in raw) / n),
                "bias": math.fsum(raw) / n, "within1": sum(1 for e in raw if round(abs(e), ROUND) <= STEP_C) / n},
        "rounded": {"mae": math.fsum(abs(s) for s in st) * STEP_C / n, "rmse": math.sqrt(math.fsum(s * s for s in st) / n) * STEP_C,
                    "bias": math.fsum(st) * STEP_C / n, "within1": sum(1 for s in st if abs(s) <= 1) / n,
                    "exact": sum(1 for s in st if s == 0) / n}}


def persistence_row(changes: Sequence[int]) -> Dict[str, int]:
    return {"n": len(changes), "unchanged": sum(1 for c in changes if c == 0), "up1": sum(1 for c in changes if c == 1),
            "down1": sum(1 for c in changes if c == -1), "up_more": sum(1 for c in changes if c > 1),
            "down_more": sum(1 for c in changes if c < -1)}


class _Acc:
    def __init__(self, variants: Sequence[str]):
        self.rows = {v: {s: [] for s in STRATA_ORDER} for v in variants}
        self.changes: Dict[str, List[int]] = {s: [] for s in STRATA_ORDER}

    def add(self, strata: Sequence[str], change: int, errs: Mapping[str, Tuple[float, int]]) -> None:
        for s in strata:
            self.changes[s].append(change)
            for v, e in errs.items():
                self.rows[v][s].append(e)

    def result(self) -> Tuple[Dict[str, Dict[str, Any]], Dict[str, Dict[str, int]]]:
        return ({v: {s: metrics_of(r) for s, r in by.items()} for v, by in self.rows.items()},
                {s: persistence_row(c) for s, c in self.changes.items()})


def variant_names(models: Sequence[Model]) -> List[str]:
    return ["hold_last"] + [m.id for m in models] + [m.id + "_oracle" for m in models]


def _one_step_errors(p: Pair, models: Sequence[Model]) -> Tuple[Dict[str, Tuple[float, int]], bool]:
    """(errors per variant, whether the oracle variants were skipped for this pair)."""
    ia, ib = lattice_index(p.a.temp), lattice_index(p.b.temp)
    errs: Dict[str, Tuple[float, int]] = {"hold_last": (p.a.temp - p.b.temp, ia - ib)}
    for m in models:
        c = predict(m, p.a.temp, p.a.cpu, p.dt_s)
        errs[m.id] = (c - p.b.temp, nearest_index(c) - ib)
    skipped = p.b.cpu is None
    if not skipped:
        for m in models:
            o = predict(m, p.a.temp, p.b.cpu, p.dt_s)
            errs[m.id + "_oracle"] = (o - p.b.temp, nearest_index(o) - ib)
    return errs, skipped


def count_blocks(blocks: Sequence[Mapping[str, Any]], variant: str) -> Dict[str, int]:
    lower = equal = higher = counted = 0
    for b in blocks:
        if not b["counted"] or b["mae"].get(variant) is None or b["mae"].get("hold_last") is None:
            continue
        counted += 1
        m, h = round(b["mae"][variant], ROUND), round(b["mae"]["hold_last"], ROUND)
        if m < h:
            lower += 1
        elif m == h:
            equal += 1
        else:
            higher += 1
    return {"lower": lower, "equal": equal, "higher": higher, "counted": counted, "listed": len(blocks)}


def evaluate_one_step(pairs: Sequence[Pair], models: Sequence[Model], instants_all: Sequence[int], instants_cpu: Sequence[int],
                      blocks: Sequence[Block]) -> Dict[str, Any]:
    ia, ic = sorted(instants_all), sorted(instants_cpu)
    names = variant_names(models)
    acc = _Acc(names)
    ordered = sorted(blocks, key=lambda b: b.start_ms)
    starts = [b.start_ms for b in ordered]
    per_block: List[Dict[str, List[float]]] = [{v: [] for v in names} for _ in ordered]
    n_in_block = [0] * len(ordered)
    oracle_skipped = 0
    for p in pairs:
        errs, skipped = _one_step_errors(p, models)
        oracle_skipped += 1 if skipped else 0
        change = lattice_index(p.b.temp) - lattice_index(p.a.temp)
        acc.add(strata_of(p, ia, ic), change, errs)
        j = bisect.bisect_right(starts, p.a.t_ms) - 1
        if j >= 0:
            n_in_block[j] += 1
            for v, e in errs.items():
                per_block[j][v].append(abs(e[0]))
    variants, persistence = acc.result()
    rows = []
    for b, errs_abs, n in zip(ordered, per_block, n_in_block):
        rows.append({"name": b.name, "load": b.load, "start_ms": b.start_ms, "n": n, "counted": n >= MIN_BLOCK_PAIRS,
                     "mae": {v: (math.fsum(x) / len(x) if x else None) for v, x in errs_abs.items()}})
    return {"n_pairs": len(pairs), "variants": variants, "persistence": persistence, "blocks": rows,
            "block_counts": {v: count_blocks(rows, v) for v in names if v != "hold_last"}, "oracle_skipped": oracle_skipped}


def evaluate_horizon(readings: Sequence[Reading], span: Tuple[int, int], h: int, models: Sequence[Model], instants_all: Sequence[int],
                     instants_cpu: Sequence[int]) -> Dict[str, Any]:
    lo, hi = span
    ia, ic = sorted(instants_all), sorted(instants_cpu)
    acc = _Acc(variant_names(models))
    n_pairs = 0
    oracle_skipped = 0
    for k in range(len(readings) - h):
        a = readings[k]
        window = readings[k:k + h + 1]
        if a.cpu is None or window[0].t_ms < lo or window[-1].t_ms > hi:
            continue
        if any(not DT_MIN_MS <= y.t_ms - x.t_ms <= DT_MAX_MS for x, y in zip(window, window[1:])):
            continue
        target = window[-1]
        ia_k, ib = lattice_index(a.temp), lattice_index(target.temp)
        prev = "none" if k == 0 else _direction(readings[k - 1].temp, a.temp)
        pair = Pair(k, a, target, (target.t_ms - a.t_ms) / 1000.0, prev)
        elapsed = pair.dt_s
        errs: Dict[str, Tuple[float, int]] = {"hold_last": (a.temp - target.temp, ia_k - ib)}
        for m in models:
            c = predict(m, a.temp, a.cpu, elapsed)
            errs[m.id] = (c - target.temp, nearest_index(c) - ib)
        if all(r.cpu is not None for r in window[1:]):
            for m in models:
                t = a.temp
                for x, y in zip(window, window[1:]):
                    t = predict(m, t, y.cpu, (y.t_ms - x.t_ms) / 1000.0)      # the CPU realised in the interval (t_x, t_y]
                errs[m.id + "_oracle"] = (t - target.temp, nearest_index(t) - ib)
        else:
            oracle_skipped += 1
        n_pairs += 1
        acc.add(strata_of(pair, ia, ic), ib - ia_k, errs)
    variants, persistence = acc.result()
    return {"h": h, "n_pairs": n_pairs, "variants": variants, "persistence": persistence, "oracle_skipped": oracle_skipped}


def sensitivity_all_pairs(readings: Sequence[Reading], models: Sequence[Model]) -> Dict[str, Any]:
    """Descriptive: every consecutive pair with cpu_k anywhere in the file, any dt, no span (design note section 1.1)."""
    acc = _Acc(variant_names(models))
    n = 0
    for i in range(len(readings) - 1):
        a, b = readings[i], readings[i + 1]
        if a.cpu is None:
            continue
        p = Pair(i, a, b, (b.t_ms - a.t_ms) / 1000.0, "none")
        errs, _ = _one_step_errors(p, models)
        acc.add(["F0:all"], lattice_index(b.temp) - lattice_index(a.temp), errs)
        n += 1
    variants, persistence = acc.result()
    return {"n_pairs": n, "variants": {v: {"F0:all": by["F0:all"]} for v, by in variants.items()}, "persistence": {"F0:all": persistence["F0:all"]}}


# --------------------------------------------------------------------------
# Pass criteria (section 6)
# --------------------------------------------------------------------------
def _crit(cid: str, met: bool, evaluable: bool, value: Any, threshold: Any, n: int) -> Dict[str, Any]:
    return {"id": cid, "met": bool(met and evaluable), "evaluable": bool(evaluable), "value": value, "threshold": threshold, "n": n}


def _pair_of(one_step: Mapping[str, Any], model_id: str, stratum: str) -> Tuple[Dict[str, Any], Dict[str, Any], int]:
    h = one_step["variants"]["hold_last"][stratum]
    m = one_step["variants"][model_id][stratum]
    return h, m, min(h["n"], m["n"])


def evaluate_criteria(model_id: str, one_step: Mapping[str, Any]) -> Dict[str, Dict[str, Any]]:
    out: Dict[str, Dict[str, Any]] = {}

    def skill(cid: str, stratum: str, margin_steps: float) -> None:
        h, m, n = _pair_of(one_step, model_id, stratum)
        ok = n >= MIN_EVIDENCE and h["raw"]["mae"] is not None and m["raw"]["mae"] is not None
        thr = None if h["raw"]["mae"] is None else h["raw"]["mae"] - margin_steps * STEP_C
        met = ok and round(m["raw"]["mae"], ROUND) <= round(thr, ROUND)
        out[cid] = _crit(cid, met, ok, m["raw"]["mae"], thr, n)

    skill("K1", "F0:all", SKILL_STEPS)
    skill("K2", "F1:cpu<=5", 0.0)
    skill("K3", "F1:cpu>5", SKILL_STEPS)
    h, m, n = _pair_of(one_step, model_id, "F0:all")
    ok = n >= MIN_EVIDENCE and m["raw"]["bias"] is not None
    bound = BIAS_STEPS * STEP_C
    out["K4"] = _crit("K4", ok and round(abs(m["raw"]["bias"]), ROUND) <= round(bound, ROUND), ok,
                      None if m["raw"]["bias"] is None else abs(m["raw"]["bias"]), bound, n)
    ok = n >= MIN_EVIDENCE and h["rounded"]["exact"] is not None and m["rounded"]["exact"] is not None
    thr = None if h["rounded"]["exact"] is None else h["rounded"]["exact"] + EXACT_GAIN * (1.0 - h["rounded"]["exact"])
    out["K5"] = _crit("K5", ok and round(m["rounded"]["exact"], ROUND) >= round(thr, ROUND), ok, m["rounded"]["exact"], thr, n)
    bc = one_step["block_counts"][model_id]
    needed = (2 * bc["counted"] + 2) // 3
    ok = bc["counted"] >= MIN_BLOCKS
    out["K6"] = _crit("K6", ok and bc["lower"] >= needed, ok, bc["lower"], needed, bc["counted"])
    return out


def session_verdict(criteria: Mapping[str, Mapping[str, Any]]) -> bool:
    return all(c["met"] for c in criteria.values())


def overall_outcome(crit: Mapping[str, Mapping[str, Mapping[str, Mapping[str, Any]]]]) -> Dict[str, Any]:
    sessions = list(crit)
    models = list(crit[sessions[0]]) if sessions else []
    out: Dict[str, Any] = {"models": {}}
    for m in models:
        per = {s: session_verdict(crit[s][m]) for s in sessions}
        out["models"][m] = {"satisfactory": all(per.values()), "sessions": per}
    out["twin_one_step"] = "SATISFACTORY" if any(v["satisfactory"] for v in out["models"].values()) else "NOT SATISFACTORY"
    return out


# --------------------------------------------------------------------------
# Inventory and the registered reader checks (section 10)
# --------------------------------------------------------------------------
def assign_blocks(pairs: Sequence[Pair], blocks: Sequence[Block]) -> List[int]:
    ordered = sorted(blocks, key=lambda b: b.start_ms)
    starts = [b.start_ms for b in ordered]
    counts = [0] * len(ordered)
    for p in pairs:
        j = bisect.bisect_right(starts, p.a.t_ms) - 1
        if j >= 0:
            counts[j] += 1
    return counts


def inventory(readings: Sequence[Reading], span: Tuple[int, int], instants_all: Sequence[int], instants_cpu: Sequence[int],
              blocks: Sequence[Block]) -> Dict[str, Any]:
    pairs, unscored = eligible_pairs(readings, span)
    ia, ic = sorted(instants_all), sorted(instants_cpu)
    tally: Dict[str, int] = {}
    changes: List[int] = []
    for p in pairs:
        for s in strata_of(p, ia, ic):
            tally[s] = tally.get(s, 0) + 1
        changes.append(lattice_index(p.b.temp) - lattice_index(p.a.temp))
    pers = persistence_row(changes)

    def g(*names: str) -> List[int]:
        return [tally.get(x, 0) for x in names]

    return {"readings_temp": len(readings), "readings_cpu": sum(1 for r in readings if r.cpu is not None), "eligible_pairs": len(pairs),
            "unscored_in_span": len(unscored), "cpu_bands": g("F1:cpu<=5", "F1:5<cpu<=50", "F1:cpu>50"),
            "t_bands": g("F2:T<50", "F2:50<=T<60", "F2:60<=T<70", "F2:T>=70"), "prev": g("F3:up", "F3:flat", "F3:down"),
            "instants_all": len(instants_all), "instants_cpu": len(instants_cpu), "first60_all": tally.get("F4a:first60s", 0),
            "first60_cpu": tally.get("F4b:first60s", 0), "f5": g("F5:idle_regime", "F5:cooling_regime"),
            "blocks": sum(1 for c in assign_blocks(pairs, blocks) if c >= MIN_BLOCK_PAIRS),
            "persistence": [pers["unchanged"], pers["up1"], pers["down1"], pers["up_more"], pers["down_more"]]}


def check_inventory(session: str, computed: Mapping[str, Any], expected: Mapping[str, Any]) -> None:
    diffs = ["%s: computed %s, registered %s" % (k, computed.get(k), v) for k, v in expected.items() if computed.get(k) != v]
    if diffs:
        raise ReaderCheckError("%s: the registered inventory is not reproduced (%s)" % (session, "; ".join(diffs)))


# --------------------------------------------------------------------------
# Loading
# --------------------------------------------------------------------------
def load_session(name: str, runs_dir: Any) -> SessionData:
    runs = Path(runs_dir)
    first, second = SESSION_FILES[name]
    recs1, bad1 = read_jsonl(runs / RUN_FILES[first])
    recs2, bad2 = read_jsonl(runs / RUN_FILES[second])
    if name == "saturday":
        readings = readings_from_logger(recs1)
        el = parse_events(recs2)
        span, (ia, ic), blocks = span_of_events(el), instants_apps(el.app_events), blocks_from_events(el)
    else:
        readings = readings_from_receiver(recs1)
        pl = parse_phase_log(recs2)
        span, blocks = span_of_phase_log(pl), blocks_from_phases(pl)
        ia, ic = instants_run1(pl) if name == "run1" else instants_apps(pl.app_events)
    validate_lattice(readings)
    return SessionData(name, readings, span, ia, ic, blocks, bad1 + bad2)


def load_models(root: Path) -> List[Model]:
    try:
        v0 = json.loads((root / FILES["v0"]).read_text(encoding="utf-8"))
        v1 = json.loads((root / FILES["v1"]).read_text(encoding="utf-8"))
        p1 = v1["fits"]["C1"]["params"]
        models = [Model("v0", float(v0["a"]), float(v0["b"]), float(v0["tau_s"])), Model("v1", float(p1["a"]), float(p1["b"]), float(p1["tau"]))]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise InputError("a model file is not readable or lacks its parameters (%s)" % type(exc).__name__)
    for m in models:
        if not all(math.isfinite(x) for x in (m.a, m.b, m.tau)) or m.tau <= 0:
            raise InputError("model %s has an unusable parameter" % m.id)
    return models


def _input_paths(root: Path, runs: Path) -> Dict[str, Path]:
    paths = {k: root / v for k, v in FILES.items()}
    paths.update({k: runs / v for k, v in RUN_FILES.items()})
    return paths


def verify_pins(paths: Mapping[str, Path], pins: Mapping[str, str]) -> None:
    for key, path in paths.items():
        try:
            digest = sha256_lf(path)
        except OSError:
            raise InputError("%s: cannot be read" % Path(path).name)
        if digest != pins[key]:
            raise PinError("%s differs from the pinned file" % Path(path).name)


# --------------------------------------------------------------------------
# Report
# --------------------------------------------------------------------------
def evaluate_session(sd: SessionData, models: Sequence[Model]) -> Dict[str, Any]:
    pairs, unscored = eligible_pairs(sd.readings, sd.span)
    one = evaluate_one_step(pairs, models, sd.instants_all, sd.instants_cpu, blocks=sd.blocks)
    crit = {m: evaluate_criteria(m, one) for m in CAUSAL}
    counts = inventory(sd.readings, sd.span, sd.instants_all, sd.instants_cpu, sd.blocks)
    counts["blocks_listed"] = len(sd.blocks)
    return {"label": SESSION_LABELS[sd.name], "span_ms": list(sd.span), "counts": counts, "bad_lines": sd.bad_lines, "unscored": unscored,
            "one_step": one, "criteria": crit, "satisfactory": {m: session_verdict(c) for m, c in crit.items()},
            "horizons": {str(h): evaluate_horizon(sd.readings, sd.span, h, models, sd.instants_all, sd.instants_cpu) for h in HORIZONS},
            "sensitivity_all_pairs": sensitivity_all_pairs(sd.readings, models)}


def _f(x: Any, nd: int = 3) -> str:
    if x is None:
        return "n/a"
    if isinstance(x, bool):
        return "yes" if x else "no"
    if isinstance(x, int):
        return str(x)
    return ("%." + str(nd) + "f") % x


def _table(head: Sequence[str], rows: Sequence[Sequence[Any]]) -> List[str]:
    out = ["| " + " | ".join(head) + " |", "|" + "|".join("---" for _ in head) + "|"]
    for r in rows:
        out.append("| " + " | ".join(str(c) for c in r) + " |")
    return out


def _share(c: Mapping[str, int], key: str) -> str:
    return "n/a" if c["n"] == 0 else "%.3f" % (c[key] / c["n"])


def render_markdown(report: Mapping[str, Any]) -> str:
    L: List[str] = []
    L += ["# Pi twin next-value accuracy evaluation: results of the one registered run", "",
          "**%s** One run of `scripts/eval_pi_next_value.py` on the recorded sessions, as pre-registered in `%s`. Nothing was tuned. "
          "No electrical-draw measurement exists on a Pi 3 B+; CPU %%, memory %% and temperature only." % (STATUS_LINE, report["design_note"]["path"]), ""]
    L += ["## 0. What was run", "", "- design note sha256 (LF): `%s`" % report["design_note"]["sha256_lf"],
          "- tool sha256 (LF): `%s`" % report["tool_sha256_lf"], "", "Inputs (each hashed before and after the run, unchanged):", ""]
    L += _table(["input", "file", "sha256 (LF)"], [[k, "`%s`" % v["name"], "`%s`" % v["sha256_lf"]] for k, v in report["inputs"].items()])
    L += ["", "Models (parameters read from the pinned files; none is refitted):", ""]
    L += _table(["model", "a", "b", "tau (s)", "source"], [[k, _f(v["a"], 6), _f(v["b"], 6), _f(v["tau_s"], 1), "`%s`" % v["source"]] for k, v in report["models"].items()])
    L += ["", "## 1. Data roles", ""]
    L += _table(["session", "hold-last", "v0", "v1 (C1)"], [[SESSION_LABELS[s], r["hold_last"], r["v0"], r["v1"]] for s, r in report["roles"].items()])
    L += ["", "No session is blind: the Saturday data were opened by the Phase 1 benchmark, and run 1 and Monday are fitting data of C1 "
          "(run 1 also of v0). A result here describes recorded data; it is not evidence of forecasting skill on unseen data. Sessions are never pooled.", ""]
    L += ["## 2. Reader check", "", "The registered inventory of the design note (section 10) was reproduced exactly for all three sessions before any model ran.", ""]
    rows = []
    for s in SESSIONS:
        c = report["sessions"][s]["counts"]
        rows.append([SESSION_LABELS[s], c["readings_temp"], c["readings_cpu"], c["eligible_pairs"], c["unscored_in_span"], c["blocks"]])
    L += _table(["session", "readings with T", "with CPU", "eligible pairs", "in-span pairs not scored", "blocks with n >= 5"], rows)
    L += ["", "## 3. Outcome (mechanical, section 6 of the design note)", ""]
    rows = []
    for m in CAUSAL:
        for s in SESSIONS:
            c = report["sessions"][s]["criteria"][m]
            cells = []
            for k in CRITERIA:
                x = c[k]
                cells.append("%s (%s vs %s, n=%s)" % ("met" if x["met"] else ("NOT EVALUABLE" if not x["evaluable"] else "not met"), _f(x["value"]), _f(x["threshold"]), x["n"]))
            rows.append([m, SESSION_LABELS[s], report["roles"][s][m], "SATISFACTORY" if report["sessions"][s]["satisfactory"][m] else "not satisfactory"] + cells)
    L += _table(["model", "session", "role", "session verdict"] + list(CRITERIA), rows)
    L += ["", "K1 overall skill against hold-last of at least 0.1 step; K2 near idle not worse than hold-last; K3 under load skill of at least 0.1 step; "
          "K4 absolute bias at most half a step; K5 exact share gain of at least a tenth of hold-last's misses; K6 lower MAE than hold-last in at least "
          "two thirds of the blocks. A value is the model's number, the second number the threshold it was held to.", ""]
    for m in CAUSAL:
        o = report["outcome"]["models"][m]
        L.append("- %s: %s on all three sessions (%s)" % (m, "SATISFACTORY" if o["satisfactory"] else "NOT SATISFACTORY",
                                                          ", ".join("%s %s" % (s, "yes" if v else "no") for s, v in o["sessions"].items())))
    L += ["", "**One-step outcome of the twin: %s.** Hold-last is the reference and cannot be the answer." % report["outcome"]["twin_one_step"], ""]
    for s in SESSIONS:
        L += _render_session(s, report["sessions"][s], report["roles"][s])
    L += ["## 9. What this evaluation cannot show", "",
          "- No blind session exists. One board, one room, one sensor with a step of 0.538 C read every 3 s; the idle level differed between sessions.",
          "- The CPU numbers of the receiver and of the logger have the same formula by code reading; their agreement in practice is not verified.",
          "- The causal predictors use cpu_k, which lags a load step; the oracle variants use the CPU realised in the interval (%s). Neither forecasts the load." % ORACLE_LABEL,
          "- Saturday has no pair above 50 % CPU or at 70 C or above; the high-load regime rests on run 1 and Monday.",
          "- Live operation and the Ditto path are not tested; this is a replay of recorded logs. No electrical-draw measurement exists.", "",
          "Amendments: none. Re-run rule: only after a bug shown by a new failing test, with the reason and the diff declared.", ""]
    return "\n".join(L)


def _stratum_rows(variants: Mapping[str, Any], persistence: Mapping[str, Any], names: Sequence[str]) -> List[List[Any]]:
    rows = []
    for st in names:
        m = variants[st]
        r, d = m["raw"], m["rounded"]
        rows.append([st, m["n"], _f(r["mae"]), _f(r["rmse"]), _f(r["bias"]), _f(r["within1"]), _f(d["mae"]), _f(d["rmse"]), _f(d["bias"]),
                     _f(d["within1"]), _f(d["exact"])])
    return rows


def _render_session(s: str, data: Mapping[str, Any], roles: Mapping[str, str]) -> List[str]:
    one = data["one_step"]
    L = ["## 4. %s" % SESSION_LABELS[s], "", "Span %s to %s (Pi clock, ms); eligible pairs %d; in-span pairs not scored %d; roles: hold-last %s, v0 %s, v1 %s." % (
        data["span_ms"][0], data["span_ms"][1], one["n_pairs"], len(data["unscored"]), roles["hold_last"], roles["v0"], roles["v1"]), ""]
    if data["unscored"]:
        L += ["In-span pairs listed and not scored:", ""] + _table(["reading", "t (ms)", "dt (s)", "reason"], [[u["i"], u["t_ms"], _f(u["dt_s"]), u["reason"]] for u in data["unscored"]]) + [""]
    L += ["### Persistence of the actual change (hold-last's exploit), by stratum", ""]
    L += _table(["stratum", "n", "unchanged", "+1 step", "-1 step", "up more", "down more"],
                [[st, c["n"], _share(c, "unchanged"), _share(c, "up1"), _share(c, "down1"), _share(c, "up_more"), _share(c, "down_more")] for st, c in one["persistence"].items()])
    head = ["stratum", "n", "raw MAE", "raw RMSE", "raw bias", "raw within 1 step", "rounded MAE", "rounded RMSE", "rounded bias", "rounded within 1 step", "rounded exact"]
    for v, by in one["variants"].items():
        L += ["", "### One-step, %s%s" % (v, " (%s; descriptive only)" % ORACLE_LABEL if v.endswith("_oracle") else ""), ""]
        L += _table(head, _stratum_rows(by, one["persistence"], STRATA_ORDER))
    L += ["", "### Blocks: raw MAE of each model against hold-last", ""]
    names = [v for v in one["variants"]]
    L += _table(["block", "load", "n", "counted"] + names, [[b["name"], b["load"], b["n"], b["counted"]] + [_f(b["mae"].get(v)) for v in names] for b in one["blocks"]])
    L += ["", "Blocks with MAE lower than hold-last (strict, 9 decimals) / equal / higher / counted / listed:", ""]
    L += _table(["variant", "lower", "equal", "higher", "counted", "listed"], [[v, c["lower"], c["equal"], c["higher"], c["counted"], c["listed"]] for v, c in one["block_counts"].items()])
    L += ["", "Oracle variants skipped for %d pair(s) without the next CPU." % one["oracle_skipped"], ""]
    shown = ["F0:all", "F1:cpu<=5", "F1:5<cpu<=50", "F1:cpu>50", "F2:T<50", "F2:50<=T<60", "F2:60<=T<70", "F2:T>=70", "F4a:first60s", "F4a:later"]
    for h, hd in data["horizons"].items():
        L += ["### Horizon %s readings (about %d s), descriptive only; oracle variants %s" % (h, int(h) * 3, ORACLE_LABEL), "", "n = %d origins." % hd["n_pairs"], ""]
        vs = list(hd["variants"])
        rows = []
        for st in shown:
            rows.append([st, hd["variants"]["hold_last"][st]["n"], _share(hd["persistence"][st], "unchanged")] +
                        ["%s / %s" % (_f(hd["variants"][v][st]["raw"]["mae"]), _f(hd["variants"][v][st]["raw"]["bias"])) for v in vs])
        L += _table(["stratum", "n", "unchanged"] + ["%s raw MAE / bias" % v for v in vs], rows) + [""]
        rows = [[st, hd["variants"]["hold_last"][st]["n"]] + ["%s / %s" % (_f(hd["variants"][v][st]["rounded"]["mae"]), _f(hd["variants"][v][st]["rounded"]["exact"])) for v in vs] for st in shown]
        L += _table(["stratum", "n"] + ["%s rounded MAE / exact" % v for v in vs], rows) + [""]
    sens = data["sensitivity_all_pairs"]
    L += ["### Sensitivity: all pairs with cpu_k anywhere in the file, any dt (descriptive only)", "", "n = %d pairs." % sens["n_pairs"], ""]
    vs = list(sens["variants"])
    L += _table(["variant", "raw MAE", "raw bias", "rounded exact"], [[v, _f(sens["variants"][v]["F0:all"]["raw"]["mae"]), _f(sens["variants"][v]["F0:all"]["raw"]["bias"]),
                                                                  _f(sens["variants"][v]["F0:all"]["rounded"]["exact"])] for v in vs])
    L += [""]
    return L


def build_report(models: Sequence[Model], sessions: Mapping[str, Dict[str, Any]], inputs: Mapping[str, Mapping[str, str]], digests: Mapping[str, str],
                 tool_sha: str) -> Dict[str, Any]:
    crit = {s: sessions[s]["criteria"] for s in SESSIONS}
    return {"format": FORMAT, "status": STATUS_LINE, "design_note": {"path": FILES["design_note"], "sha256_lf": digests["design_note"]},
            "tool_sha256_lf": tool_sha, "inputs": inputs,
            "models": {m.id: {"a": m.a, "b": m.b, "tau_s": m.tau, "source": FILES[m.id] + (" (fits.C1.params)" if m.id == "v1" else "")} for m in models},
            "roles": ROLES, "no_session_is_blind": True, "oracle_label": ORACLE_LABEL, "sessions": {s: sessions[s] for s in SESSIONS},
            "outcome": overall_outcome(crit)}


# --------------------------------------------------------------------------
# Command line
# --------------------------------------------------------------------------
def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Score one-step temperature predictions against the next recorded reading (pre-registered; no tuning).",
                                allow_abbrev=False)
    p.add_argument("--runs-dir", required=True, help="folder holding the six recorded files of the three sessions (read only)")
    p.add_argument("--out-md", required=True, help="new markdown report (must not exist)")
    p.add_argument("--out-json", required=True, help="new JSON report (must not exist)")
    return p


def _check_outputs(out_md: Path, out_json: Path, inputs: Sequence[Path]) -> None:
    resolved_inputs = set()
    for p in inputs:
        try:
            resolved_inputs.add(p.resolve())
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
        if out.exists():
            raise InputError("%s: already exists and is never overwritten" % out.name)
        if not out.parent.is_dir():
            raise InputError("%s: the folder does not exist" % out.name)
        seen.append(r)
    if seen[0] == seen[1]:
        raise InputError("the two outputs must be different files")


def _run(args: argparse.Namespace, root: Path, pins: Mapping[str, str], expected: Mapping[str, Mapping[str, Any]]) -> int:
    runs = Path(args.runs_dir)
    out_md, out_json = Path(args.out_md), Path(args.out_json)
    paths = _input_paths(root, runs)
    _check_outputs(out_md, out_json, list(paths.values()))
    if not runs.is_dir():
        raise InputError("%s: not a folder" % runs.name)
    for key, path in paths.items():
        if not path.is_file():
            raise InputError("%s: cannot be read" % path.name)
    verify_pins(paths, pins)                                   # before anything is read
    digests = {k: sha256_lf(p) for k, p in paths.items()}
    models = load_models(root)
    data = {s: load_session(s, runs) for s in SESSIONS}
    for s in SESSIONS:
        check_inventory(s, inventory(data[s].readings, data[s].span, data[s].instants_all, data[s].instants_cpu, data[s].blocks), expected[s])
    sessions = {s: evaluate_session(data[s], models) for s in SESSIONS}
    verify_pins(paths, pins)                                   # after: no input changed during the run
    inputs = {k: {"name": (FILES[k] if k in FILES else RUN_FILES[k]), "sha256_lf": digests[k]} for k in paths if k != "design_note"}
    report = build_report(models, sessions, inputs, digests, sha256_lf(Path(__file__)))
    md = render_markdown(report)
    js = json.dumps(report, indent=2) + "\n"
    try:
        with open(out_md, "x", encoding="utf-8", newline="\n") as handle:
            handle.write(md)
        with open(out_json, "x", encoding="utf-8", newline="\n") as handle:
            handle.write(js)
    except FileExistsError:
        raise InputError("an output appeared during the run and is never overwritten")
    print("wrote %s and %s: one-step outcome %s" % (out_md.name, out_json.name, report["outcome"]["twin_one_step"]))
    return 0


def main(argv: Optional[Sequence[str]] = None, *, root: Optional[Path] = None, pins: Optional[Mapping[str, str]] = None,
         expected: Optional[Mapping[str, Mapping[str, Any]]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return _run(args, ROOT if root is None else Path(root), PINS if pins is None else pins, EXPECTED if expected is None else expected)
    except InputError as exc:
        print("ERROR: %s" % exc, file=sys.stderr)
        return 2
    except RefusalError as exc:
        print("REFUSED: %s" % exc, file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())
