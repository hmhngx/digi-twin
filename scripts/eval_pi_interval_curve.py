#!/usr/bin/env python3
"""
DENSE INTERVAL TOOL (cards QI-1 to QI-5) of the Pi twin, exactly as pre-registered in notes/PI_PHASE1_PREREG_2026-12-04.md (section 2). It reads
the three recorded sessions ONCE and writes ONE new report (markdown and JSON). Standard library only. No network, no other program started, no Pi, no clock.
It tunes nothing: there is no option for a model, a parameter, a window, a threshold, an interval or a stratum; every number that decides
something is a constant of this file or of scripts/pi_interval_stats.py written from the note.

    python -I -B scripts/eval_pi_interval_curve.py --runs-dir notes/_pi_runs --run-date YYYY-MM-DD \
        --out-md notes/PI_INTERVAL_CURVE_RESULTS_2026-12-04.md --out-json notes/PI_INTERVAL_CURVE_RESULTS_2026-12-04.json

STATUS: EXPLORATORY. All three sessions were looked at before the rules were written; none is blind. One board, one room, one sensor with a
0.538 C step. The Pi 3 B+ has no electrical-draw measurement: only CPU %, memory % and temperature are used.

WHAT IT REUSES. The pure functions of scripts/pi_interval_stats.py (loaded through the SHA-256 pin of that file, which in turn loads the frozen
evaluation tool through its pin): the origins of any interval, the cell metrics, the percentile rule, the class labels of the note, the block
bootstrap and the per-session labels. The scorer of the blind session applies the same functions, so the two cannot drift. This file adds only
what spans sessions (the "k of 3" rules, the rank-equality rule), the listing of every block's value, the reader check and the files.

WHAT IT READS (opened for reading only, hashed before anything is read and again after the run, never changed): the six recorded files of the
folder given by --runs-dir, the two model files, the design note of the frozen evaluation tool, the registration note and the stored results of
the frozen evaluation tool (each pinned by its SHA-256 with CRLF replaced by LF).

WHAT IT WRITES. Only --out-md and --out-json, each created with open(path, "x"): an existing file is refused, a path containing _pi_runs or
_formula is refused, an output may not sit in the folder of the recorded files, and both outputs must carry the registered names. The run date is
typed on the command line (the tool never reads a clock) and is written inside both files; the names keep the registered date.

READER CHECK (section 2.3; exit 3 and no output file if a line fails): (1) the pairs at one reading are 660, 1240 and 2597; (2) for the
intervals 1, 5, 20 and 100, every variant and every REGISTERED stratum that the stored results hold is reproduced to 9 decimals (n, MAE, RMSE,
bias, share within one step). The strata F3 and F4b of the stored file are not computed by this tool (section 2.2) and are listed, not checked.

CHOICES THE NOTE LEFT OPEN (declared here and in the commit that adds this file; each is the smallest reading of the note):
  * QI-2 INCONSISTENT WITH: "formula-limited at those intervals in at least 2 sessions" is read like the load side: at 3 of the 4 longest.
  * QI-3 sign rule: the sign of the bias is taken after round(x, 9); zero is its own sign; a cell with fewer than 100 origins takes no part.
  * QI-4: the step label needs the 100-origin minimum of section 2.2 as well.
  * QI-5 rank rule: tied ratios share a rank; "at least half" is 2 * agreeing >= counted intervals; no counted interval is NOT DECIDABLE; for
    temperature bands an interval counts when at least 2 bands reach 100 origins in both run 1 and Monday; "both sessions" is run 1 and Monday.
  * Every block is listed for every interval with its origin count; there is no counting rule for blocks.

EXIT CODES. 0 done; 2 bad input or arguments; 3 a refusal (an input differs from its pinned hash, a reading is off the sensor lattice, the reader
check fails). A statistics module or evaluation tool that differs from its pin is refused earlier, when this file is loaded: an error naming the
file and a non-zero exit, before any input is read, exactly as in the scorer of the blind session.
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import importlib.util
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

ROOT = Path(__file__).resolve().parents[1]

# --------------------------------------------------------------------------
# Pins (SHA-256 of the file with CRLF replaced by LF)
# --------------------------------------------------------------------------
PIN_STATS = "810a2767c1a74533c53f9fd25d2404b23a7901861b54bb9470e3318897b7dc17"
PIN_PREREG = "3e2171d383df463ccbd9c77f7e0b270685678c615f4a844d5f28833a875a4e34"
PIN_STORED = "82583e668d0f54499cb3acf2a04c62d7f85800881541516f0065d9c6d4107b0f"
PREREG_PATH = "notes/PI_PHASE1_PREREG_2026-12-04.md"
STORED_PATH = "notes/PI_NEXT_VALUE_EVAL_RESULTS_2026-11-20.json"


class InputError(Exception):
    """An input file or argument is not acceptable (messages name files by their base name only)."""


class RefusalError(Exception):
    """A refusal (exit 3)."""


class PinError(RefusalError):
    """A pinned file is not the pinned one."""


class ReaderCheckError(RefusalError):
    """A line of the reader check (section 2.3) fails."""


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


S = _load_pinned("pi_interval_stats.py", "pi_interval_stats_for_interval_curve", PIN_STATS)
EV = S.EV
PINS = dict(EV.PINS, prereg=PIN_PREREG, stored=PIN_STORED)

# --------------------------------------------------------------------------
# Constants fixed by the note (sections 2.2 to 2.5). Do not change them to fit data.
# --------------------------------------------------------------------------
FORMAT = 1
REGISTERED_DATE = "2026-12-04"
OUT_MD_NAME = "PI_INTERVAL_CURVE_RESULTS_2026-12-04.md"
OUT_JSON_NAME = "PI_INTERVAL_CURVE_RESULTS_2026-12-04.json"
PROTECTED = ("_pi_runs", "_formula")
SESSIONS = EV.SESSIONS
STATUS_LINE = ("EXPLORATORY. Interval curve of the three existing sessions, rules registered in " + PREREG_PATH + " (section 2). "
               "None of the three sessions is blind. No electrical-draw measurement exists on a Pi 3 B+.")
CON, INC, NOT = "CONSISTENT WITH", "INCONSISTENT WITH", "NOT DECIDABLE"

CROSSOVER_MIN_SESSIONS = 2                                  # QI-1: a crossover in at least 2 of 3 sessions
LONGEST = (30, 50, 70, 100)                                 # QI-2: the 4 longest tested intervals
QI2_MIN_INTERVALS = 3                                       # QI-2: 3 of the 4
QI2_MIN_SESSIONS = 2                                        # QI-2: in at least 2 sessions
SIGN_MIN_INTERVALS = 3                                      # QI-3: the sign differs at at least 3 of the 12 intervals
F5_STRATA = ("F5:idle_regime", "F5:cooling_regime")         # QI-3
RANK_SESSIONS = ("run1", "monday")                          # QI-5
CPU_BANDS = ("F1:cpu<=5", "F1:5<cpu<=50", "F1:cpu>50")      # QI-5 (F1:cpu>5 is their union, not a band)
T_BANDS = ("F2:T<50", "F2:50<=T<60", "F2:60<=T<70", "F2:T>=70")
T_MIN_BANDS = 2                                             # QI-5: a ranking needs two bands
CROSSES_BLOCKS_FROM = 20                                    # section 2.5: from 20 readings a window crosses blocks
READER_H = (1, 5, 20, 100)                                  # section 2.3
EXPECTED_PAIRS_H1 = {"run1": 660, "monday": 1240, "saturday": 2597}
READER_DECIMALS = 9


def _r(x: float) -> float:
    return round(x, EV.ROUND)


# --------------------------------------------------------------------------
# Per-session labels (reused from the statistics module; the F5 lean labels and the gated step label are the only additions)
# --------------------------------------------------------------------------
def step_classes(table: Mapping[int, Mapping[str, Any]], grid: Sequence[int] = S.GRID) -> Dict[str, Any]:
    """QI-4: hold-last's F0 MAE against one sensor step, with the 100-origin minimum, and the first interval at which it reaches the step."""
    mae: Dict[int, Optional[float]] = {}
    limited: Dict[int, Optional[bool]] = {}
    first: Optional[int] = None
    for h in grid:
        cell = table[h]["cells"]["F0:all"]
        mae[h] = cell["variants"]["hold_last"]["mae"]
        limited[h] = S.step_limited(mae[h]) if cell["n"] >= S.MIN_EVIDENCE else None
        if first is None and limited[h] is False:
            first = h
    return {"hold_last_mae": mae, "step_limited": limited, "first_reach": first}


def session_classes(table: Mapping[int, Mapping[str, Any]]) -> Dict[str, Any]:
    base = S.f0_classes(table)
    models: Dict[str, Any] = {}
    for m in S.CAUSAL:
        src = base["models"][m]
        f5 = {st: {h: (S.lean_label(table[h]["cells"][st]["derived"][m]["lean_share"]) if table[h]["cells"][st]["n"] >= S.MIN_EVIDENCE else None)
                   for h in S.GRID} for st in F5_STRATA}
        models[m] = {"beats": src["beats"], "crossover": src["crossover"], "load": src["load"], "lean": src["lean"], "lean_f5": f5}
    return {"models": models, "step": step_classes(table)}


# --------------------------------------------------------------------------
# QI-1: "the model overtakes hold-last as the interval grows"
# --------------------------------------------------------------------------
def qi1_verdict(crossovers: Mapping[str, Optional[int]]) -> Dict[str, Any]:
    k = sum(1 for h in crossovers.values() if h is not None)
    cls = CON if k >= CROSSOVER_MIN_SESSIONS else (INC if k == 0 else NOT)
    return {"class": cls, "k": k, "of": len(crossovers), "crossover": dict(crossovers)}


# --------------------------------------------------------------------------
# QI-2: "error growth with the interval is mostly load-limited"
# --------------------------------------------------------------------------
def qi2_session(labels: Mapping[int, Optional[str]]) -> Dict[str, Any]:
    load = sum(1 for h in LONGEST if labels.get(h) == "load-limited")
    form = sum(1 for h in LONGEST if labels.get(h) == "formula-limited")
    return {"load_limited": load, "formula_limited": form, "of": len(LONGEST), "mostly_load": load >= QI2_MIN_INTERVALS,
            "mostly_formula": form >= QI2_MIN_INTERVALS}


def qi2_verdict(per_session: Mapping[str, Mapping[str, Any]]) -> Dict[str, Any]:
    k_load = sum(1 for c in per_session.values() if c["mostly_load"])
    k_form = sum(1 for c in per_session.values() if c["mostly_formula"])
    cls = CON if k_load >= QI2_MIN_SESSIONS else (INC if k_form >= QI2_MIN_SESSIONS else NOT)
    return {"class": cls, "sessions_mostly_load": k_load, "sessions_mostly_formula": k_form, "of": len(per_session),
            "per_session": {s: dict(c) for s, c in per_session.items()}}


# --------------------------------------------------------------------------
# QI-3: "the lean has the same sign in all sessions"
# --------------------------------------------------------------------------
def sign_of(x: Optional[float]) -> Optional[int]:
    if x is None:
        return None
    v = _r(x)
    return 1 if v > 0 else (-1 if v < 0 else 0)


def qi3_sign_rule(cells: Mapping[str, Mapping[int, Tuple[int, Optional[float]]]]) -> Dict[str, Any]:
    """cells[session][h] = (n origins, F0 bias of one model). INCONSISTENT WITH iff the sign differs between two sessions at at least 3 intervals."""
    per: Dict[int, Dict[str, Optional[int]]] = {}
    differ: List[int] = []
    for h in S.GRID:
        signs: Dict[str, Optional[int]] = {}
        for s, by_h in cells.items():
            item = by_h.get(h)
            signs[s] = sign_of(item[1]) if item is not None and item[0] >= S.MIN_EVIDENCE else None
        per[h] = signs
        if len({v for v in signs.values() if v is not None}) > 1:
            differ.append(h)
    return {"class": INC if len(differ) >= SIGN_MIN_INTERVALS else CON, "n_intervals_differ": len(differ), "intervals_differ": differ, "per_interval": per}


# --------------------------------------------------------------------------
# QI-5: strata
# --------------------------------------------------------------------------
def model_worse(cell: Mapping[str, Any]) -> bool:
    """A stratum is model-worse iff n >= 100 and the skill ratio is >= 1.05 for both models."""
    return all(S.beats_label(cell["n"], cell["derived"][m]["ratio"]) == "loses" for m in S.CAUSAL)


def model_worse_table(table: Mapping[int, Mapping[str, Any]]) -> Dict[str, Dict[int, bool]]:
    return {st: {h: model_worse(table[h]["cells"][st]) for h in S.GRID} for st in S.REGISTERED_STRATA}


def rank_vector(values: Sequence[float]) -> Tuple[int, ...]:
    """Ranks from lowest to highest after round(x, 9); tied values share the lowest rank (1, 1, 3)."""
    r = [_r(v) for v in values]
    return tuple(1 + sum(1 for y in r if y < x) for x in r)


def band_ratio_table(table: Mapping[int, Mapping[str, Any]], bands: Sequence[str], model: str) -> Dict[int, Dict[str, Tuple[int, Optional[float]]]]:
    return {h: {b: (table[h]["cells"][b]["n"], table[h]["cells"][b]["derived"][model]["ratio"]) for b in bands} for h in S.GRID}


def _usable(entry: Any) -> bool:
    return entry is not None and entry[0] >= S.MIN_EVIDENCE and entry[1] is not None


def qi5_rank_rule(ratios: Mapping[str, Mapping[int, Mapping[str, Tuple[int, Optional[float]]]]], bands: Sequence[str], min_bands: int,
                  sessions: Sequence[str] = RANK_SESSIONS) -> Dict[str, Any]:
    """One model. At an interval the usable bands are those with 100 origins and a ratio in every session of `sessions`; the interval counts
    when at least `min_bands` are usable; it agrees when the ranking of the ratios (lowest to highest) is the same in the sessions."""
    per: Dict[int, Dict[str, Any]] = {}
    counted: List[int] = []
    agree: List[int] = []
    for h in S.GRID:
        usable = [b for b in bands if all(_usable(ratios.get(s, {}).get(h, {}).get(b)) for s in sessions)]
        if len(usable) < min_bands:
            per[h] = {"bands": usable, "counted": False}
            continue
        ranks = {s: rank_vector([ratios[s][h][b][1] for b in usable]) for s in sessions}
        order = {s: [usable[i] for i in sorted(range(len(usable)), key=lambda i, s=s: (ranks[s][i], i))] for s in sessions}
        same = len(set(ranks.values())) == 1
        per[h] = {"bands": usable, "counted": True, "ranks": {s: list(v) for s, v in ranks.items()}, "order": order, "same": same}
        counted.append(h)
        if same:
            agree.append(h)
    cls = CON if counted and 2 * len(agree) >= len(counted) else NOT
    return {"class": cls, "n_counted": len(counted), "n_agree": len(agree), "counted": counted, "agree": agree, "per_interval": per}


# --------------------------------------------------------------------------
# The decisions of all five cards
# --------------------------------------------------------------------------
def decisions(analyses: Mapping[str, Mapping[str, Any]]) -> Dict[str, Any]:
    tables = {s: analyses[s]["table"] for s in SESSIONS}
    classes = {s: session_classes(tables[s]) for s in SESSIONS}
    out: Dict[str, Any] = {}
    out["QI-1"] = {"statement": "The model overtakes hold-last as the interval grows",
                   "models": {m: qi1_verdict({s: classes[s]["models"][m]["crossover"] for s in SESSIONS}) for m in S.CAUSAL}}
    out["QI-2"] = {"statement": "Error growth with the interval is mostly load-limited", "intervals": list(LONGEST),
                   "models": {m: qi2_verdict({s: qi2_session(classes[s]["models"][m]["load"]) for s in SESSIONS}) for m in S.CAUSAL}}
    out["QI-3"] = {"statement": "The lean has the same sign in all sessions",
                   "sign_rule": {m: qi3_sign_rule({s: {h: (tables[s][h]["cells"]["F0:all"]["n"], tables[s][h]["cells"]["F0:all"]["variants"][m]["bias"])
                                                       for h in S.GRID} for s in SESSIONS}) for m in S.CAUSAL}}
    out["QI-4"] = {"statement": "Hold-last's F0 MAE against one sensor step (0.538 C)",
                   "first_reach": {s: classes[s]["step"]["first_reach"] for s in SESSIONS},
                   "step_limited": {s: classes[s]["step"]["step_limited"] for s in SESSIONS}}
    out["QI-5"] = {"statement_cpu": "The miss depends on CPU level", "statement_temperature": "The miss depends on starting temperature",
                   "model_worse": {s: model_worse_table(tables[s]) for s in SESSIONS},
                   "cpu_rank": {m: qi5_rank_rule({s: band_ratio_table(tables[s], CPU_BANDS, m) for s in SESSIONS}, CPU_BANDS, len(CPU_BANDS)) for m in S.CAUSAL},
                   "temperature_rank": {m: qi5_rank_rule({s: band_ratio_table(tables[s], T_BANDS, m) for s in SESSIONS}, T_BANDS, T_MIN_BANDS)
                                        for m in S.CAUSAL}}
    return out


# --------------------------------------------------------------------------
# Blocks and one session
# --------------------------------------------------------------------------
def crosses_blocks(h: int) -> bool:
    return h >= CROSSES_BLOCKS_FROM


def block_values(origins: Sequence[Any], blocks: Sequence[Any]) -> Dict[str, Any]:
    """Every block's value at one interval: the origins that fall in it (an origin belongs to the block that holds its time), the MAE of
    hold-last, v0 and v1 and the two skill ratios. Origins before the first block are counted, not assigned."""
    groups: List[List[Any]] = [[] for _ in blocks]
    outside = 0
    for o in origins:
        if 0 <= o.block < len(blocks):
            groups[o.block].append(o)
        else:
            outside += 1
    rows = []
    for blk, group in zip(blocks, groups):
        c = S.cell(group)
        v = c["variants"]
        rows.append({"name": blk.name, "load": blk.load, "start_ms": blk.start_ms, "n": c["n"], "hold_last_mae": v["hold_last"]["mae"],
                     "v0_mae": v["v0"]["mae"], "v1_mae": v["v1"]["mae"], "v0_ratio": c["derived"]["v0"]["ratio"], "v1_ratio": c["derived"]["v1"]["ratio"]})
    return {"blocks": rows, "origins_outside_blocks": outside}


def analyse_session(sd: Any, models: Sequence[Any]) -> Dict[str, Any]:
    ordered = sorted(sd.blocks, key=lambda b: b.start_ms)
    starts = [b.start_ms for b in ordered]
    table = S.interval_table(sd.readings, sd.span, models, sd.instants_all, sd.instants_cpu, starts)
    blocks = {h: block_values(S.build_origins(sd.readings, sd.span, h, models, sd.instants_all, sd.instants_cpu, starts), ordered) for h in S.GRID}
    return {"table": table, "blocks": blocks, "span_ms": list(sd.span), "n_blocks": len(ordered), "bad_lines": sd.bad_lines,
            "block_list": [{"name": b.name, "load": b.load, "start_ms": b.start_ms} for b in ordered]}


# --------------------------------------------------------------------------
# Reader check (section 2.3)
# --------------------------------------------------------------------------
def reader_check(tables: Mapping[str, Mapping[int, Mapping[str, Any]]], stored: Any, expected_h1: Mapping[str, int] = EXPECTED_PAIRS_H1) -> Dict[str, Any]:
    problems: List[str] = []
    pairs: Dict[str, Dict[str, int]] = {}
    for s in SESSIONS:
        n = tables[s][1]["n_origins"]
        pairs[s] = {"computed": n, "registered": expected_h1[s]}
        if n != expected_h1[s]:
            problems.append("%s: %d eligible pairs at one reading, registered %d" % (s, n, expected_h1[s]))
    compared = skipped = 0
    max_diff = 0.0
    not_computed = set()
    for s in SESSIONS:
        for h in READER_H:
            try:
                session = stored["sessions"][s]
                part = session["one_step"] if h == 1 else session["horizons"][str(h)]
                variants = part["variants"]
                items = [(v, st, cell) for v, by_st in variants.items() for st, cell in by_st.items()]
            except (KeyError, TypeError, AttributeError):
                raise ReaderCheckError("the stored results do not hold session %s at interval %d" % (s, h))
            for v, st, scell in items:
                if st not in S.REGISTERED_STRATA:
                    not_computed.add(st)
                    skipped += 1
                    continue
                if v not in S.VARIANTS:
                    problems.append("%s h=%d: the stored results hold the variant %s, which is not registered" % (s, h, v))
                    continue
                mine = tables[s][h]["cells"][st]["variants"][v]
                compared += 1
                try:
                    if scell["n"] != mine["n"]:
                        problems.append("%s h=%d %s %s: n %s stored, %s computed" % (s, h, v, st, scell["n"], mine["n"]))
                    for key in ("mae", "rmse", "bias", "within1"):
                        a, b = scell["raw"][key], mine[key]
                        if a is None or b is None:
                            if a is not b:
                                problems.append("%s h=%d %s %s: %s stored %s, computed %s" % (s, h, v, st, key, a, b))
                            continue
                        max_diff = max(max_diff, abs(a - b))
                        if round(a, READER_DECIMALS) != round(b, READER_DECIMALS):
                            problems.append("%s h=%d %s %s: %s stored %.12f, computed %.12f" % (s, h, v, st, key, a, b))
                except (KeyError, TypeError):
                    raise ReaderCheckError("%s h=%d %s %s: the stored cell is not in the expected form" % (s, h, v, st))
    if problems:
        raise ReaderCheckError("reader check failed (%d differences; first: %s)" % (len(problems), "; ".join(problems[:5])))
    return {"pairs_h1": pairs, "cells_compared": compared, "cells_not_computed": skipped, "strata_not_computed": sorted(not_computed),
            "max_abs_diff": max_diff, "decimals": READER_DECIMALS, "intervals": list(READER_H)}


# --------------------------------------------------------------------------
# Report
# --------------------------------------------------------------------------
def build_report(analyses: Mapping[str, Mapping[str, Any]], models: Sequence[Any], digests: Mapping[str, str], reader: Mapping[str, Any],
                 run_date: str, tool_sha: str) -> Dict[str, Any]:
    sessions: Dict[str, Any] = {}
    for s in SESSIONS:
        a = analyses[s]
        sessions[s] = {"label": EV.SESSION_LABELS[s], "span_ms": a["span_ms"], "n_blocks": a["n_blocks"], "blocks": a["block_list"],
                       "bad_lines": a["bad_lines"], "classes": session_classes(a["table"]),
                       "intervals": {str(h): {"n_origins": a["table"][h]["n_origins"], "window_crosses_blocks": crosses_blocks(h),
                                              "cells": a["table"][h]["cells"], "bootstrap_f0": a["table"][h]["bootstrap_f0"],
                                              "block_values": a["blocks"][h]} for h in S.GRID}}
    names = dict(EV.FILES)
    names.update(EV.RUN_FILES)
    names["stored"] = STORED_PATH
    inputs = {k: {"name": names[k], "sha256_lf": digests[k]} for k in names if k != "prereg"}
    return {"format": FORMAT, "status": STATUS_LINE, "registered_note": {"path": PREREG_PATH, "sha256_lf": digests["prereg"]},
            "registered_date": REGISTERED_DATE, "run_date": run_date, "tool_sha256_lf": tool_sha, "stats_sha256_lf": sha256_lf(ROOT / "scripts" / "pi_interval_stats.py"),
            "inputs": inputs, "models": {m.id: {"a": m.a, "b": m.b, "tau_s": m.tau} for m in models}, "roles": EV.ROLES, "no_session_is_blind": True,
            "oracle_label": EV.ORACLE_LABEL, "grid": list(S.GRID), "bootstrap": {"resamples": S.BOOT_N, "seed": S.BOOT_SEED, "percentiles": list(S.BOOT_PCT)},
            "reader_check": reader, "sessions": sessions, "decisions": decisions(analyses)}


def saturday_cpu_sentence(n: int) -> str:
    if n == 0:
        return "Saturday has no origin above 50 percent CPU."
    return "Saturday has %d origin%s above 50 percent CPU at one reading ahead." % (n, "" if n == 1 else "s")


def hot_origin_sentence(counts: Mapping[str, int]) -> str:
    return ("At one reading ahead the origins at 70 C or above number: run 1 %d, Monday %d, Saturday %d. "
            "A stratum with fewer than 100 origins is not evaluable." % (counts["run1"], counts["monday"], counts["saturday"]))


HAZARDS = (
    ("QI-1", "Heavily overlapping origins; windows cross load changes by construction; the numbers of origins above 50 percent CPU and at 70 C or above "
             "are stated in section 1 (Saturday has none above 50 percent CPU if that sentence says so); hold-last's own bias at long intervals is in "
             "the lean table, and if it is negative (the temperature rose on average over those windows) a model that leans warm can look better at "
             "a long interval through its lean alone; the sensor step helps hold-last at short intervals (QI-4)."),
    ("QI-2", "The oracle is not a forecast: it uses the CPU realised in the interval, information not available at prediction time. A "
             "formula-limited label cannot say whether the intercept, the time constant or the straight line is at fault. The stored one-step "
             "tables already show the sessions behaving differently, so a mixed answer is likely."),
    ("QI-3", "A wrong time constant produces both lean and scatter, so the split is a description, not two causes. RMSE weights big misses. "
             "With a lean that flips sign by regime the overall bias hides it (see the F5 table)."),
    ("QI-4", "The step explains why differences below one step cannot be seen; it does not explain misses of several C. The share of the error "
             "due to quantisation is NOT DECIDABLE because the continuous truth is not observed."),
    ("QI-5", "CPU band, starting temperature and time since a load change move together (hot because loaded); strata overlap in time; a stratum "
             "with fewer than 100 origins is not evaluable (the numbers of origins at 70 C or above are stated in section 1)."),
)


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


def _of(v: Mapping[str, Any]) -> str:
    return "%d of %d sessions" % (v["k"], v["of"])


def render_markdown(rep: Mapping[str, Any]) -> str:
    grid = [str(h) for h in rep["grid"]]
    L: List[str] = ["# Pi twin interval curve: results of the one registered run", "", "**" + rep["status"] + "**", ""]
    L += ["## 0. What was run", "",
          "- registration note `%s`, sha256 (LF) `%s`" % (rep["registered_note"]["path"], rep["registered_note"]["sha256_lf"]),
          "- tool sha256 (LF) `%s`; statistics module sha256 (LF) `%s`" % (rep["tool_sha256_lf"], rep["stats_sha256_lf"]),
          "- run date, as typed on the command line: %s. The names of the output files keep the registered date %s." % (rep["run_date"], rep["registered_date"]),
          "- grid of intervals, in readings ahead (one reading is about 3 s): %s" % ", ".join(grid),
          "- bootstrap: %d resamples of whole blocks, seed %d, 5th and 95th percentile" % (rep["bootstrap"]["resamples"], rep["bootstrap"]["seed"]), ""]
    L += _table(["input", "name", "sha256 (LF)"], [[k, v["name"], "`%s`" % v["sha256_lf"]] for k, v in rep["inputs"].items()]) + [""]
    rc = rep["reader_check"]
    L += ["Reader check (section 2.3): passed. Pairs at one reading: " + ", ".join("%s %d (registered %d)" % (s, p["computed"], p["registered"])
                                                                                    for s, p in rc["pairs_h1"].items()) + ".",
          "%d stored cells reproduced to %d decimals (largest absolute difference %.3g); %d stored cells of the strata %s are not computed by this "
          "tool and were not checked." % (rc["cells_compared"], rc["decimals"], rc["max_abs_diff"], rc["cells_not_computed"], ", ".join(rc["strata_not_computed"])), ""]
    L += ["## 1. Roles and limits", "",
          "None of the three sessions is blind. The Saturday data were opened by the Phase 1 benchmark; run 1 and Monday are the fitting data of v1 and, "
          "for run 1, of v0.", ""]
    L += _table(["session", "hold-last", "v0", "v1"], [[rep["sessions"][s]["label"], rep["roles"][s]["hold_last"], rep["roles"][s]["v0"], rep["roles"][s]["v1"]]
                                                     for s in rep["sessions"]]) + [""]
    sat1 = rep["sessions"]["saturday"]["intervals"]["1"]["cells"]["F1:cpu>50"]["n"]
    L += ["- Sessions are never pooled. All rules are applied session by session and then counted as \"k of 3 sessions\"; a count is not a probability.",
          "- Overlapping origins are not independent, so no p-value is computed. The bootstrap ranges resample whole blocks and are a rough range, not a test. "
          "For intervals of 20 readings or more the windows of an origin cross block boundaries, so the range is too narrow.",
          "- The sensor step is 0.538 C; differences below one step cannot be seen.",
          "- " + saturday_cpu_sentence(sat1),
          "- " + hot_origin_sentence({s: rep["sessions"][s]["intervals"]["1"]["cells"]["F2:T>=70"]["n"] for s in SESSIONS}),
          "- The oracle variants (each model given the CPU realised in the interval) are descriptive only: each %s." % rep["oracle_label"],
          "- Labels used: CONSISTENT WITH, INCONSISTENT WITH, NOT DECIDABLE (section 2.4). A cell with fewer than 100 origins is not evaluable and gets no class.", ""]
    d = rep["decisions"]
    L += ["## 2. Decisions of the registered rules", ""]
    L += ["### QI-1: \"%s\"" % d["QI-1"]["statement"], ""]
    for m, v in d["QI-1"]["models"].items():
        L.append("- %s: **%s** (a crossover exists in %s; crossover interval by session: %s)" % (
            m, v["class"], _of(v), ", ".join("%s %s" % (s, _f(h)) for s, h in v["crossover"].items())))
    L += ["", "### QI-2: \"%s\" (intervals %s)" % (d["QI-2"]["statement"], ", ".join(str(h) for h in d["QI-2"]["intervals"])), ""]
    for m, v in d["QI-2"]["models"].items():
        L.append("- %s: **%s** (mostly load-limited in %d of %d sessions, mostly formula-limited in %d of %d sessions; load-limited / formula-limited intervals of 4: %s)" % (
            m, v["class"], v["sessions_mostly_load"], v["of"], v["sessions_mostly_formula"], v["of"],
            ", ".join("%s %d / %d" % (s, c["load_limited"], c["formula_limited"]) for s, c in v["per_session"].items())))
    L += ["", "### QI-3: \"%s\"" % d["QI-3"]["statement"], ""]
    for m, v in d["QI-3"]["sign_rule"].items():
        L.append("- %s: **%s** (the sign of the F0 bias differs between sessions at %d of 12 intervals: %s)" % (
            m, v["class"], v["n_intervals_differ"], ", ".join(str(h) for h in v["intervals_differ"]) or "none"))
    L += ["", "### QI-4: %s" % d["QI-4"]["statement"], ""]
    L += ["- first interval at which hold-last's MAE reaches 0.538 C: " + ", ".join("%s %s" % (s, _f(h) if h is not None else "not reached") for s, h in d["QI-4"]["first_reach"].items()), ""]
    L += ["### QI-5: \"%s\" and \"%s\"" % (d["QI-5"]["statement_cpu"], d["QI-5"]["statement_temperature"]), ""]
    for key, label in (("cpu_rank", "CPU bands"), ("temperature_rank", "temperature bands")):
        for m, v in d["QI-5"][key].items():
            L.append("- %s, %s: **%s** (the ranking is the same in run 1 and Monday at %d of %d counted intervals; counted: %s; same: %s)" % (
                m, label, v["class"], v["n_agree"], v["n_counted"], ", ".join(str(h) for h in v["counted"]) or "none",
                ", ".join(str(h) for h in v["agree"]) or "none"))
    L += ["", "Model-worse strata (n of at least 100 and a skill ratio of at least 1.05 for both models), by session and stratum, with the intervals:", ""]
    for s in rep["sessions"]:
        items = ["%s: %s" % (st, ", ".join(h for h, flag in by_h.items() if flag)) for st, by_h in d["QI-5"]["model_worse"][s].items() if any(by_h.values())]
        L.append("- %s: %s" % (rep["sessions"][s]["label"], "; ".join(items) if items else "none"))
    L.append("")
    L += ["## 3. Tables by session (F0, all origins; errors in C, prediction minus actual)", ""]
    for s, ses in rep["sessions"].items():
        cl = ses["classes"]["models"]
        L += ["### %s" % ses["label"], "", "Span %s to %s (ms of the Pi clock), %d blocks." % (ses["span_ms"][0], ses["span_ms"][1], ses["n_blocks"]), ""]
        L += ["QI-1: skill ratio = MAE of the model over MAE of hold-last; the bracket is the bootstrap range of the ratio.", ""]
        rows = []
        for h in grid:
            iv = ses["intervals"][h]
            c = iv["cells"]["F0:all"]
            v, dv, bs = c["variants"], c["derived"], iv["bootstrap_f0"]
            rows.append([h, c["n"], _f(v["hold_last"]["mae"]), _f(v["v0"]["mae"]), "%s (%s)" % (_f(dv["v0"]["ratio"]), cl["v0"]["beats"][h]),
                         "[%s to %s]" % (_f(bs["v0"]["p5"], 2), _f(bs["v0"]["p95"], 2)), _f(v["v1"]["mae"]),
                         "%s (%s)" % (_f(dv["v1"]["ratio"]), cl["v1"]["beats"][h]), "[%s to %s]" % (_f(bs["v1"]["p5"], 2), _f(bs["v1"]["p95"], 2)),
                         "window crosses blocks: the range is too narrow" if iv["window_crosses_blocks"] else ""])
        L += _table(["readings ahead", "n", "hold-last MAE", "v0 MAE", "v0 ratio (class)", "v0 range", "v1 MAE", "v1 ratio (class)", "v1 range", "bootstrap note"], rows) + [""]
        L += ["QI-2: oracle removed share and leftover ratio, with the label.", ""]
        rows = []
        for h in grid:
            dv = ses["intervals"][h]["cells"]["F0:all"]["derived"]
            rows.append([h, dv["v0"]["n_oracle"]] + sum(([_f(dv[m]["removed_share"], 2), _f(dv[m]["leftover_ratio"]), cl[m]["load"][h] or "n/a"] for m in ("v0", "v1")), []))
        L += _table(["readings ahead", "n with oracle", "v0 removed", "v0 leftover", "v0 label", "v1 removed", "v1 leftover", "v1 label"], rows) + [""]
        L += ["QI-3: bias, scatter and lean share, with the label; then the labels in the idle and the cooling regime (F5).", ""]
        rows = []
        for h in grid:
            c = ses["intervals"][h]["cells"]
            cells = c["F0:all"]
            f5 = ["%s (n=%d)" % (cl[m]["lean_f5"][st][h] or "n/a", c[st]["n"]) for m in ("v0", "v1") for st in ("F5:idle_regime", "F5:cooling_regime")]
            rows.append([h] + sum(([_f(cells["variants"][m]["bias"]), _f(cells["derived"][m]["scatter"]), _f(cells["derived"][m]["lean_share"], 2), cl[m]["lean"][h] or "n/a"]
                                   for m in ("v0", "v1")), []) + f5)
        L += _table(["readings ahead", "v0 bias", "v0 scatter", "v0 lean share", "v0 label", "v1 bias", "v1 scatter", "v1 lean share", "v1 label",
                     "v0 idle", "v0 cooling", "v1 idle", "v1 cooling"], rows) + [""]
        L += ["QI-4: hold-last's MAE against one sensor step (0.538 C); natural change and the 5th and 95th percentile of the signed miss.", ""]
        rows = []
        st = ses["classes"]["step"]
        for h in grid:
            c = ses["intervals"][h]["cells"]["F0:all"]
            v = c["variants"]
            rows.append([h, _f(v["hold_last"]["mae"]), _f(st["step_limited"][h]), _f(c["natural_change"]["median"]), _f(c["natural_change"]["p90"]),
                         "%s / %s" % (_f(v["hold_last"]["p5"]), _f(v["hold_last"]["p95"])), "%s / %s" % (_f(v["v0"]["p5"]), _f(v["v0"]["p95"])),
                         "%s / %s" % (_f(v["v1"]["p5"]), _f(v["v1"]["p95"]))])
        L += _table(["readings ahead", "hold-last MAE", "step-limited", "natural change median", "natural change 90th", "hold-last 5th / 95th",
                     "v0 5th / 95th", "v1 5th / 95th"], rows) + [""]
        L += ["Every block's value at every interval (skill ratios v0 / v1) follows; counts and MAEs of every block are in the JSON file.", ""]
        rows = []
        for i, blk in enumerate(ses["blocks"]):
            first = ses["intervals"][grid[0]]["block_values"]["blocks"][i]
            rows.append([blk["name"], blk["load"], first["n"]] + ["%s / %s" % (_f(ses["intervals"][h]["block_values"]["blocks"][i]["v0_ratio"], 2),
                                                                           _f(ses["intervals"][h]["block_values"]["blocks"][i]["v1_ratio"], 2)) for h in grid])
        L += _table(["block", "load", "n at 1"] + grid, rows) + [""]
    L += ["## 4. What could mislead", ""]
    L += ["- %s: %s" % (q, text) for q, text in HAZARDS] + [""]
    L += ["Every other stratum, the natural-change quantiles and every block's counts are in the JSON file. Nothing was tuned; this file states what is consistent "
          "or not with the registered statements and no cause.", "", "Amendments: none.", ""]
    return "\n".join(L)


# --------------------------------------------------------------------------
# Command line
# --------------------------------------------------------------------------
def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Dense interval table of the three recorded Pi sessions, once, exactly as pre-registered (no tuning).", allow_abbrev=False)
    p.add_argument("--runs-dir", required=True, help="folder holding the six recorded files of the three sessions (read only)")
    p.add_argument("--run-date", required=True, help="the date of this run, YYYY-MM-DD, written inside both files (no clock is read)")
    p.add_argument("--out-md", required=True, help="new markdown report, named " + OUT_MD_NAME + " (must not exist)")
    p.add_argument("--out-json", required=True, help="new JSON report, named " + OUT_JSON_NAME + " (must not exist)")
    return p


def _check_run_date(text: str) -> str:
    if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", text) is None:
        raise InputError("the run date must be a date written YYYY-MM-DD")
    try:
        datetime.date.fromisoformat(text)
    except ValueError:
        raise InputError("the run date must be a real date written YYYY-MM-DD")
    return text


def _check_outputs(out_md: Path, out_json: Path, input_dir: Path) -> None:
    try:
        input_folder = input_dir.resolve()
    except OSError:
        input_folder = input_dir
    for out, registered in ((out_md, OUT_MD_NAME), (out_json, OUT_JSON_NAME)):
        text = str(out)
        try:
            text += " " + str(out.resolve())
        except OSError:
            pass
        if any(bad in text.lower() for bad in PROTECTED):                    # a file system that ignores case reaches the same folder
            raise InputError("%s: a path containing _pi_runs or _formula is refused" % out.name)
        if out.name != registered:
            raise InputError("%s: the output must carry the registered name %s" % (out.name, registered))
        try:
            resolved = out.resolve()
        except OSError:
            resolved = out
        if resolved.parent == input_folder:
            raise InputError("%s: an output may not sit in the folder of an input" % out.name)
        if out.exists():
            raise InputError("%s: already exists and is never overwritten" % out.name)
        if not out.parent.is_dir():
            raise InputError("%s: the folder does not exist" % out.name)


def _write_outputs(out_md: Path, out_json: Path, md: str, js: str) -> None:
    created: List[Path] = []
    try:
        with open(out_md, "x", encoding="utf-8", newline="\n") as handle:
            created.append(out_md)
            handle.write(md)
        with open(out_json, "x", encoding="utf-8", newline="\n") as handle:
            created.append(out_json)
            handle.write(js)
    except FileExistsError:
        for path in created:
            path.unlink()
        raise InputError("an output appeared during the run and is never overwritten")
    except OSError:
        for path in created:
            path.unlink()
        raise InputError("an output could not be written")
    except BaseException:                                                      # any other failure: no half result is left behind
        for path in created:
            path.unlink()
        raise


def _run(args: argparse.Namespace, root: Path, pins: Mapping[str, str], expected_pairs: Mapping[str, int]) -> int:
    run_date = _check_run_date(args.run_date)
    runs = Path(args.runs_dir)
    out_md, out_json = Path(args.out_md), Path(args.out_json)
    _check_outputs(out_md, out_json, runs)
    if not runs.is_dir():
        raise InputError("%s: not a folder" % runs.name)
    paths = EV._input_paths(root, runs)
    paths["prereg"] = root / PREREG_PATH
    paths["stored"] = root / STORED_PATH
    for path in paths.values():
        if not path.is_file():
            raise InputError("%s: cannot be read" % path.name)
    EV.verify_pins(paths, pins)                                              # before anything is read
    digests = {k: sha256_lf(p) for k, p in paths.items()}
    for k, p in paths.items():
        print("input %s %s sha256_lf %s" % (k, p.name, digests[k]))          # recorded before any look at the contents
    models = EV.load_models(root)
    try:
        stored = json.loads(paths["stored"].read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise InputError("%s: not readable as JSON" % paths["stored"].name)
    data = {s: EV.load_session(s, runs) for s in SESSIONS}
    analyses = {s: analyse_session(data[s], models) for s in SESSIONS}
    EV.verify_pins(paths, pins)                                              # after: no input changed during the run
    reader = reader_check({s: analyses[s]["table"] for s in SESSIONS}, stored, expected_pairs)
    report = build_report(analyses, models, digests, reader, run_date, sha256_lf(Path(__file__)))
    js = json.dumps(report, indent=2, allow_nan=False) + "\n"
    md = render_markdown(json.loads(js))
    _write_outputs(out_md, out_json, md, js)
    print("wrote %s and %s" % (out_md.name, out_json.name))
    return 0


def main(argv: Optional[Sequence[str]] = None, *, root: Optional[Path] = None, pins: Optional[Mapping[str, str]] = None,
         expected_pairs: Optional[Mapping[str, int]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return _run(args, ROOT if root is None else Path(root), PINS if pins is None else pins,
                    EXPECTED_PAIRS_H1 if expected_pairs is None else expected_pairs)
    except (InputError, EV.InputError) as exc:
        print("ERROR: %s" % exc, file=sys.stderr)
        return 2
    except (RefusalError, EV.RefusalError, S.PinError) as exc:
        print("REFUSED: %s" % exc, file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())
