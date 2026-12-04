#!/usr/bin/env python3
"""
INTERVAL STATISTICS of the Pi twin models: the pure functions behind the pre-registered interval table (notes/PI_PHASE1_PREREG_2026-12-04.md,
section 2). Standard library only. No file is opened, no network, no subprocess. It tunes nothing: every number that decides something is a
constant of this file written from the note.

It imports the frozen evaluation tool (scripts/eval_pi_next_value.py) READ-ONLY, after checking that file against its pinned SHA-256, and
reuses its readers' output types, predictor, sensor ladder and strata. It adds only: the list of origins for any interval h (the same
eligibility and the same causal and oracle predictions as that tool's evaluate_horizon, with the individual misses kept), the metrics of a
cell, the percentile rule, the class labels of the note, and the block bootstrap.

STATUS: EXPLORATORY on the three existing sessions; used by scripts/score_pi_blind_session.py under the rules of section 4 of the note.
Every score is a comparison with recorded data of one board. The Pi 3 B+ has no electrical-draw measurement: only CPU %, memory % and
temperature are used.
"""
from __future__ import annotations

import bisect
import hashlib
import importlib.util
import math
import random
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, NamedTuple, Optional, Sequence, Tuple

ROOT = Path(__file__).resolve().parents[1]

# SHA-256 (CRLF replaced by LF) of the frozen evaluation tool, as pinned in notes/PI_PHASE1_PREREG_2026-12-04.md section 1.
PIN_EVAL_TOOL = "bb985ff5af3515096f3cfef673fb53884085fe1eb64809e425b1bca5e82cc715"


class PinError(Exception):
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


EV = _load_pinned("eval_pi_next_value.py", "pi_eval_for_interval_stats", PIN_EVAL_TOOL)

# --------------------------------------------------------------------------
# Constants fixed by the note (sections 2.2 and 2.4). Do not change them to fit data.
# --------------------------------------------------------------------------
GRID = (1, 2, 3, 5, 7, 10, 15, 20, 30, 50, 70, 100)       # readings ahead; one reading is about 3 s
CAUSAL = ("v0", "v1")
VARIANTS = ("hold_last", "v0", "v1", "v0_oracle", "v1_oracle")
REGISTERED_STRATA = ("F0:all", "F1:cpu<=5", "F1:5<cpu<=50", "F1:cpu>50", "F1:cpu>5", "F2:T<50", "F2:50<=T<60", "F2:60<=T<70", "F2:T>=70",
                     "F4a:first60s", "F4a:later", "F5:idle_regime", "F5:cooling_regime")
ROUND = EV.ROUND
STEP_C = EV.STEP_C
MIN_EVIDENCE = EV.MIN_EVIDENCE                              # 100 origins per cell
BEAT_RATIO = 0.95                                           # QI-1: a model beats hold-last at ratio <= 0.95
LOSE_RATIO = 1.05                                           # QI-1: it loses at ratio >= 1.05
MIN_CROSSOVER_TESTED = 3                                    # QI-1: at least 3 tested intervals from the crossover on
LOAD_REMOVED, LOAD_LEFTOVER = 0.5, 0.95                     # QI-2: load-limited
FORMULA_REMOVED, FORMULA_LEFTOVER = 0.25, 1.05              # QI-2: formula-limited
LEAN_MIN, SCATTER_MAX = 0.5, 0.2                            # QI-3
BOOT_N = 1000                                               # section 2.5
BOOT_SEED = 20261204
BOOT_PCT = (0.05, 0.95)


class Origin(NamedTuple):
    k: int
    t_ms: int
    strata: Tuple[str, ...]
    change_c: float            # T(k+h) - T(k), the natural change
    change_steps: int          # the same in whole sensor steps
    errs: Dict[str, float]     # signed miss (prediction minus actual) per variant; the oracle variants are absent when a CPU is missing
    block: int                 # index of the block that holds the time of the origin (-1: before the first block)


def _r(x: float) -> float:
    return round(x, ROUND)


# --------------------------------------------------------------------------
# Percentiles (section 2.2): sort, position p * (n - 1), linear interpolation between the two neighbours
# --------------------------------------------------------------------------
def pctl(sorted_values: Sequence[float], p: float) -> Optional[float]:
    n = len(sorted_values)
    if n == 0:
        return None
    pos = p * (n - 1)
    lo = int(math.floor(pos))
    hi = min(lo + 1, n - 1)
    return sorted_values[lo] + (sorted_values[hi] - sorted_values[lo]) * (pos - lo)


# --------------------------------------------------------------------------
# Origins for any interval h (the same rules as the frozen tool's evaluate_horizon, with the individual misses kept)
# --------------------------------------------------------------------------
def build_origins(readings: Sequence[Any], span: Tuple[int, int], h: int, models: Sequence[Any], instants_all: Sequence[int],
                  instants_cpu: Sequence[int], block_starts: Sequence[int]) -> List[Origin]:
    lo, hi = span
    ia, ic = sorted(instants_all), sorted(instants_cpu)
    starts = sorted(block_starts)
    out: List[Origin] = []
    for k in range(len(readings) - h):
        a = readings[k]
        window = readings[k:k + h + 1]
        if a.cpu is None or window[0].t_ms < lo or window[-1].t_ms > hi:
            continue
        if any(not EV.DT_MIN_MS <= y.t_ms - x.t_ms <= EV.DT_MAX_MS for x, y in zip(window, window[1:])):
            continue
        target = window[-1]
        ia_k, ib = EV.lattice_index(a.temp), EV.lattice_index(target.temp)
        prev = "none" if k == 0 else EV._direction(readings[k - 1].temp, a.temp)
        elapsed = (target.t_ms - a.t_ms) / 1000.0
        pair = EV.Pair(k, a, target, elapsed, prev)
        errs: Dict[str, float] = {"hold_last": a.temp - target.temp}
        for m in models:
            errs[m.id] = EV.predict(m, a.temp, a.cpu, elapsed) - target.temp
        if all(r.cpu is not None for r in window[1:]):
            for m in models:
                t = a.temp
                for x, y in zip(window, window[1:]):
                    t = EV.predict(m, t, y.cpu, (y.t_ms - x.t_ms) / 1000.0)           # the CPU realised in the interval (t_x, t_y]
                errs[m.id + "_oracle"] = t - target.temp
        strata = tuple(s for s in EV.strata_of(pair, ia, ic) if s in REGISTERED_STRATA)
        out.append(Origin(k, a.t_ms, strata, target.temp - a.temp, ib - ia_k, errs, bisect.bisect_right(starts, a.t_ms) - 1))
    return out


# --------------------------------------------------------------------------
# Cell metrics (section 2.2)
# --------------------------------------------------------------------------
def error_metrics(errs: Sequence[float]) -> Dict[str, Any]:
    n = len(errs)
    if n == 0:
        return {"n": 0, "mae": None, "rmse": None, "bias": None, "within1": None, "p5": None, "p95": None}
    s = sorted(errs)
    return {"n": n, "mae": math.fsum(abs(e) for e in errs) / n, "rmse": math.sqrt(math.fsum(e * e for e in errs) / n),
            "bias": math.fsum(errs) / n, "within1": sum(1 for e in errs if _r(abs(e)) <= STEP_C) / n,
            "p5": pctl(s, BOOT_PCT[0]), "p95": pctl(s, BOOT_PCT[1])}


def _mean_abs(values: Sequence[float]) -> Optional[float]:
    return math.fsum(abs(v) for v in values) / len(values) if values else None


def derived(origins: Sequence[Origin], model_id: str, metrics: Mapping[str, Any]) -> Dict[str, Any]:
    """Skill ratio, oracle removed share and leftover ratio (on the origins that have the oracle), scatter and lean share of one model."""
    hold, mm = metrics["hold_last"], metrics[model_id]
    ratio = None
    if hold["mae"] not in (None, 0.0) and mm["mae"] is not None:
        ratio = mm["mae"] / hold["mae"]
    sub = [o for o in origins if model_id + "_oracle" in o.errs]
    removed = leftover = None
    if sub:
        c = _mean_abs([o.errs[model_id] for o in sub])
        o_ = _mean_abs([o.errs[model_id + "_oracle"] for o in sub])
        hl = _mean_abs([o.errs["hold_last"] for o in sub])
        if c:
            removed = (c - o_) / c
        if hl:
            leftover = o_ / hl
    scatter = lean = None
    if mm["rmse"] is not None:
        scatter = math.sqrt(max(0.0, mm["rmse"] ** 2 - mm["bias"] ** 2))
        lean = mm["bias"] ** 2 / mm["rmse"] ** 2 if mm["rmse"] > 0 else None
    return {"ratio": ratio, "removed_share": removed, "leftover_ratio": leftover, "n_oracle": len(sub), "scatter": scatter, "lean_share": lean}


def cell(origins: Sequence[Origin]) -> Dict[str, Any]:
    n = len(origins)
    metrics = {v: error_metrics([o.errs[v] for o in origins if v in o.errs]) for v in VARIANTS}
    nat = sorted(abs(o.change_c) for o in origins)
    return {"n": n, "variants": metrics, "unchanged": (sum(1 for o in origins if o.change_steps == 0) / n if n else None),
            "natural_change": {"median": pctl(nat, 0.5), "p90": pctl(nat, 0.9)},
            "derived": {m: derived(origins, m, metrics) for m in CAUSAL}}


def interval_cells(origins: Sequence[Origin]) -> Dict[str, Dict[str, Any]]:
    groups: Dict[str, List[Origin]] = {s: [] for s in REGISTERED_STRATA}
    for o in origins:
        for s in o.strata:
            groups[s].append(o)
    return {s: cell(g) for s, g in groups.items()}


# --------------------------------------------------------------------------
# Class labels of the note (section 2.4). All comparisons after round(x, 9).
# --------------------------------------------------------------------------
def beats_label(n: int, ratio: Optional[float]) -> str:
    if n < MIN_EVIDENCE or ratio is None:
        return "not evaluable"
    if _r(ratio) <= BEAT_RATIO:
        return "beats"
    if _r(ratio) >= LOSE_RATIO:
        return "loses"
    return "no clear difference"


def crossover(labels: Mapping[int, str], grid: Sequence[int] = GRID) -> Optional[int]:
    """The smallest tested interval from which the model beats hold-last at every longer tested interval, with at least 3 tested
    intervals from there on; None when there is none."""
    tested = [h for h in grid if h in labels]
    for i, h in enumerate(tested):
        tail = tested[i:]
        if len(tail) >= MIN_CROSSOVER_TESTED and all(labels[x] == "beats" for x in tail):
            return h
    return None


def load_label(removed: Optional[float], leftover: Optional[float]) -> Optional[str]:
    if removed is None or leftover is None:
        return None
    if _r(removed) >= LOAD_REMOVED and _r(leftover) <= LOAD_LEFTOVER:
        return "load-limited"
    if _r(removed) < FORMULA_REMOVED or _r(leftover) >= FORMULA_LEFTOVER:
        return "formula-limited"
    return "mixed"


def lean_label(share: Optional[float]) -> Optional[str]:
    if share is None:
        return None
    if _r(share) >= LEAN_MIN:
        return "lean-dominated"
    if _r(share) <= SCATTER_MAX:
        return "scatter-dominated"
    return "mixed"


def step_limited(hold_mae: Optional[float]) -> Optional[bool]:
    """QI-4: the typical natural change is below one sensor step."""
    return None if hold_mae is None else _r(hold_mae) < STEP_C


# --------------------------------------------------------------------------
# Block bootstrap (section 2.5): whole blocks with replacement, seed 20261204, only random.Random(seed).random() is used
# --------------------------------------------------------------------------
def bootstrap_ratio_range(origins: Sequence[Origin], n_blocks: int, n_resamples: int = BOOT_N, seed: int = BOOT_SEED) -> Dict[str, Any]:
    """5th and 95th percentile of the skill ratio of each causal model against hold-last over resamples of whole blocks. The same block
    draws are used for both models. Origins before the first block are left out."""
    out: Dict[str, Any] = {m: {"p5": None, "p95": None, "resamples": 0} for m in CAUSAL}
    if n_blocks <= 0:
        return out
    sums = {v: [0.0] * n_blocks for v in ("hold_last",) + CAUSAL}
    for o in origins:
        if 0 <= o.block < n_blocks:
            for v in sums:
                sums[v][o.block] += abs(o.errs[v])
    rng = random.Random(seed)
    ratios: Dict[str, List[float]] = {m: [] for m in CAUSAL}
    for _ in range(n_resamples):
        idx = [int(rng.random() * n_blocks) for _ in range(n_blocks)]
        hold = math.fsum(sums["hold_last"][b] for b in idx)
        if hold <= 0.0:
            continue
        for m in CAUSAL:
            ratios[m].append(math.fsum(sums[m][b] for b in idx) / hold)
    for m in CAUSAL:
        s = sorted(ratios[m])
        out[m] = {"p5": pctl(s, BOOT_PCT[0]), "p95": pctl(s, BOOT_PCT[1]), "resamples": len(s)}
    return out


# --------------------------------------------------------------------------
# The whole table of one session
# --------------------------------------------------------------------------
def interval_table(readings: Sequence[Any], span: Tuple[int, int], models: Sequence[Any], instants_all: Sequence[int],
                   instants_cpu: Sequence[int], block_starts: Sequence[int], grid: Sequence[int] = GRID) -> Dict[int, Dict[str, Any]]:
    table: Dict[int, Dict[str, Any]] = {}
    n_blocks = len(block_starts)
    for h in grid:
        origins = build_origins(readings, span, h, models, instants_all, instants_cpu, block_starts)
        table[h] = {"n_origins": len(origins), "cells": interval_cells(origins), "bootstrap_f0": bootstrap_ratio_range(origins, n_blocks)}
    return table


def f0_classes(table: Mapping[int, Mapping[str, Any]], grid: Sequence[int] = GRID) -> Dict[str, Any]:
    """The labels of QI-1 to QI-4 for one session (F0 cells only)."""
    out: Dict[str, Any] = {"models": {}, "step_limited": {}, "first_interval_at_or_above_one_step": None}
    for h in grid:
        c = table[h]["cells"]["F0:all"]
        out["step_limited"][h] = step_limited(c["variants"]["hold_last"]["mae"])
        if out["first_interval_at_or_above_one_step"] is None and out["step_limited"][h] is False:
            out["first_interval_at_or_above_one_step"] = h
    for m in CAUSAL:
        beats, load, lean = {}, {}, {}
        for h in grid:
            c = table[h]["cells"]["F0:all"]
            d = c["derived"][m]
            beats[h] = beats_label(c["n"], d["ratio"])
            load[h] = load_label(d["removed_share"], d["leftover_ratio"]) if c["n"] >= MIN_EVIDENCE else None
            lean[h] = lean_label(d["lean_share"]) if c["n"] >= MIN_EVIDENCE else None
        out["models"][m] = {"beats": beats, "crossover": crossover(beats, grid), "load": load, "lean": lean}
    return out
