#!/usr/bin/env python3
"""
PER-SESSION FITS AND LEAVE-ONE-SESSION-OUT REFITS (cards QW-3 and QW-4) of the Pi twin, exactly as pre-registered in
notes/PI_PHASE1_PREREG_2026-12-04.md (section 3). It reads the three recorded sessions ONCE and writes ONE new report (markdown and JSON).
Standard library only. No network, no other program started, no Pi, no clock. It tunes nothing: there is no option for a model, a parameter,
a grid, a horizon, a threshold, a seed or a session; every number that decides something is a constant of this file written from the note.

    python -I -B scripts/fit_pi_session_models.py --runs-dir notes/_pi_runs --run-date YYYY-MM-DD \
        --out-md notes/PI_SESSION_FITS_RESULTS_2026-12-04.md --out-json notes/PI_SESSION_FITS_RESULTS_2026-12-04.json

STATUS: EXPLORATORY. This is a model fit on sessions that were already seen, and it changes no existing model: nothing fitted here is saved,
wired into the twin, or used by any other program. One board, one room, one sensor with a 0.538 C step. The Pi 3 B+ has no electrical-draw
measurement: only CPU %, memory % and temperature are used.

WHAT IT REUSES (read-only, each file loaded through its SHA-256 pin): the fit tool of model v1 (its loader of run 1 and Monday, its pair
builder, its normal equations, its tie rule and its handling of a negative b), the interval statistics module (the origins of an interval, the
cell metrics, the percentile rule) and, through it, the frozen evaluation tool (its readers of the three sessions and its blocks). This file adds
the per-session fit with its profile and bootstrap, the rules of section 3, the leave-one-session-out folds and the files.

WHAT IT READS (opened for reading only, hashed before anything is read and again after the run, never changed): the six recorded files of the
folder given by --runs-dir, by their exact names (the folder is never listed), the two model files, the design note of the evaluation tool, the
registration note and the stored results of the interval tool (each pinned by its SHA-256 with CRLF replaced by LF).

WHAT IT WRITES. Only --out-md and --out-json, each created with open(path, "x"): an existing file is refused, a path containing _pi_runs or
_formula is refused, an output may not sit in the folder of the recorded files, and both outputs must carry the registered names. The run date
is typed on the command line (the tool never reads a clock) and is written inside both files; the names keep the registered date.

READER CHECKS (exit 3 and no output file if a line fails): (R1) the pooled fit of run 1 and Monday, by this tool's path, reproduces the stored
candidate C1 (pair counts, tau, a, b, SSE and the 16-point profile, edge, dropped coefficient, best three steady values); (R2) the eligible
origins at one reading ahead are 660, 1240 and 2597; (R3) fold (i) is read from the stored interval results and equals this tool's recomputation.

EXIT CODES. 0 done; 2 bad input or arguments; 3 a refusal (an input differs from its pinned hash, a reading is off the sensor lattice, a reader
check fails). A helper module that differs from its pin is refused when this file is loaded, before any input is read.
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import importlib.util
import json
import math
import random
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, NamedTuple, Optional, Sequence, Tuple

ROOT = Path(__file__).resolve().parents[1]

# --------------------------------------------------------------------------
# Pins (SHA-256 of the file with CRLF replaced by LF)
# --------------------------------------------------------------------------
PIN_V1 = "f0e8cbcee76ad5042b5adbe7db1d82133f473194be72f620ec5ff3531c44c597"
PIN_BASELINE = "aa2cf0cc55d75875ad7c53c7f1acf3050c9ca66e1759c4a3451031aa59e11589"
PIN_APPS = "c44dcc96f2c44ce28bcfdde34f8ea7f5d4fbcd96767d9bbda5ef4caa826d0b98"
PIN_FORMULA = "9b425a717b2b4f91805b4d2ab4e237d30c315c007abe1fd415e38fcd0e05fee7"
PIN_STATS = "810a2767c1a74533c53f9fd25d2404b23a7901861b54bb9470e3318897b7dc17"
PIN_PREREG = "3e2171d383df463ccbd9c77f7e0b270685678c615f4a844d5f28833a875a4e34"
PIN_STORED_INTERVAL = "8223201e8821c582bf0664a411978179e73efad7667e7281e99cabe51af21c4b"
PREREG_PATH = "notes/PI_PHASE1_PREREG_2026-12-04.md"
STORED_INTERVAL_PATH = "notes/PI_INTERVAL_CURVE_RESULTS_2026-12-04.json"
CHAIN_PINS = {"fit_pi_temp_model_v1.py": PIN_V1, "eval_pi_v0_baseline.py": PIN_BASELINE, "score_pi_apps_session.py": PIN_APPS,
              "fit_pi_thermal_formula.py": PIN_FORMULA, "pi_interval_stats.py": PIN_STATS}


class InputError(Exception):
    """An input file or argument is not acceptable (messages name files by their base name only)."""


class RefusalError(Exception):
    """A refusal (exit 3)."""


class PinError(RefusalError):
    """A pinned file is not the pinned one."""


class ReaderCheckError(RefusalError):
    """A reader check fails."""


def sha256_lf(path: Any) -> str:
    with open(path, "rb") as handle:
        data = handle.read()
    return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()


def _check_chain(pins: Mapping[str, str]) -> Dict[str, str]:
    """Every helper file against its pin, before any of them is imported."""
    digests: Dict[str, str] = {}
    for name, pin in pins.items():
        digest = sha256_lf(ROOT / "scripts" / name)
        if digest != pin:
            raise PinError("%s differs from the pinned file" % name)
        digests[name] = digest
    return digests


def _load_pinned(name: str, module_name: str, pin: str) -> Any:
    path = ROOT / "scripts" / name
    if sha256_lf(path) != pin:
        raise PinError("%s differs from the pinned file" % name)
    spec = importlib.util.spec_from_file_location(module_name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


CHAIN_DIGESTS = _check_chain(CHAIN_PINS)
V1 = _load_pinned("fit_pi_temp_model_v1.py", "fit_pi_temp_model_v1_for_session_fits", PIN_V1)
S = _load_pinned("pi_interval_stats.py", "pi_interval_stats_for_session_fits", PIN_STATS)
EV = S.EV
FIT = V1.fit
PINS = dict(EV.PINS, prereg=PIN_PREREG, stored_interval=PIN_STORED_INTERVAL)

# --------------------------------------------------------------------------
# Constants fixed by the note (section 3). Do not change them to fit data.
# --------------------------------------------------------------------------
FORMAT = 1
REGISTERED_DATE = "2026-12-04"
OUT_MD_NAME = "PI_SESSION_FITS_RESULTS_2026-12-04.md"
OUT_JSON_NAME = "PI_SESSION_FITS_RESULTS_2026-12-04.json"
PROTECTED = ("_pi_runs", "_formula")
SESSIONS = EV.SESSIONS
IDENT = {"run1": "run1_2026-10-30", "monday": "apps_session2_2026-11-10", "saturday": "saturday"}
STATUS_LINE = ("EXPLORATORY. Per-session fits of the C1 form and leave-one-session-out refits on the three existing sessions, rules registered in "
               + PREREG_PATH + " (section 3). None of the three sessions is blind. No electrical-draw measurement exists on a Pi 3 B+.")

STABLE, NOT_STABLE, NOT_DEC = "stable", "not stable", "NOT DECIDABLE"
TAU_GRID = tuple(V1.TAU_GRID_S)                              # (10, 15, 20, 30, 45, 60, 90, 120, 180, 240, 360, 480, 720, 1080, 1620, 2400) s
HORIZONS_S = tuple(V1.HORIZONS_S)                            # (15, 30, 60, 120, 240, 300) s
TOL_MS = V1.TOL_MS                                           # 1500 ms, inclusive
NONNEG = V1.NONNEG["C1"]                                     # the column of b must be >= 0
BOOT_N = 1000
BOOT_SEED = 20261204
BOOT_PCT = (0.05, 0.95)
TAU_STABLE_RATIO = (3, 2)                                    # stable iff larger / smaller <= 3 / 2, compared in integers
TAU_NOT_STABLE_RATIO = 2                                     # not stable iff larger / smaller > 2
A_STABLE_C = 0.538                                           # one sensor step
A_NOT_STABLE_C = 1.076                                       # two sensor steps
SKILL_ONE_STEP = 1.05
SKILL_LONG = 0.95
FOLD_H_ONE, FOLD_H_LONG = 1, 100
A_MIN_FOLDS, B_MIN_FOLDS, N_FOLDS = 3, 2, 3
MIN_EVIDENCE = EV.MIN_EVIDENCE                               # 100 origins per cell
HIGH_LOAD_STRATA = ("F1:cpu>50", "F2:T>=70")
HIGH_LOAD_KEY = "high_load"
HIGH_LOAD_KEYS = HIGH_LOAD_STRATA + (HIGH_LOAD_KEY,)
GRID = tuple(S.GRID)
SESSION_PAIRS = (("run1", "monday"), ("run1", "saturday"), ("monday", "saturday"))
FOLDS = (("i", ("run1", "monday"), "saturday"), ("ii", ("monday", "saturday"), "run1"), ("iii", ("run1", "saturday"), "monday"))
EXPECTED_PAIRS_H1 = {"run1": 660, "monday": 1240, "saturday": 2597}
POOL_FILES = ((IDENT["run1"], EV.RUN_FILES["run1_receiver"], EV.RUN_FILES["run1_phases"]),
              (IDENT["monday"], EV.RUN_FILES["monday_receiver"], EV.RUN_FILES["monday_phases"]))
READER_DECIMALS = 9
SSE_REL_TOL = 1e-9
DIRECT_SSE_REL_TOL = 1e-6
MEM_FILE = "memory readings of the file"
MEM_STAND_IN = "the CPU series (the file holds no memory reading)"
BOOT_NOTE = "windows of up to 300 s cross block boundaries, so the range is too narrow"
REGIME_TEXT = "origins in F1:cpu>50 or F2:T>=70 at one reading ahead"
PREDICTION_TEXT = "`a` will be \"not stable\" for at least one pair of sessions"


def _r(x: float) -> float:
    return round(x, READER_DECIMALS)


# --------------------------------------------------------------------------
# QW-3: the decision rules (section 3.3)
# --------------------------------------------------------------------------
def tau_label(t1: Optional[int], edge1: bool, t2: Optional[int], edge2: bool) -> Dict[str, Any]:
    """The tau part of one pair of sessions: stable iff larger / smaller <= 1.5 and neither is on the edge; not stable iff the ratio is > 2 and
    neither is on the edge; else NOT DECIDABLE. The comparisons are made in whole numbers."""
    if t1 is None or t2 is None:
        return {"label": NOT_DEC, "larger": None, "smaller": None, "ratio": None, "edge": bool(edge1 or edge2)}
    larger, smaller = max(t1, t2), min(t1, t2)
    edge = bool(edge1 or edge2)
    if edge:
        label = NOT_DEC
    elif TAU_STABLE_RATIO[1] * larger <= TAU_STABLE_RATIO[0] * smaller:
        label = STABLE
    elif larger > TAU_NOT_STABLE_RATIO * smaller:
        label = NOT_STABLE
    else:
        label = NOT_DEC
    return {"label": label, "larger": larger, "smaller": smaller, "ratio": larger / smaller, "edge": edge}


def a_label(a1: Optional[float], a2: Optional[float]) -> Dict[str, Any]:
    """The a part of one pair of sessions: stable iff the two values differ by <= 0.538 C; not stable iff by > 1.076 C; else NOT DECIDABLE."""
    if a1 is None or a2 is None:
        return {"label": NOT_DEC, "difference": None}
    diff = abs(a1 - a2)
    if _r(diff) <= A_STABLE_C:
        label = STABLE
    elif _r(diff) > A_NOT_STABLE_C:
        label = NOT_STABLE
    else:
        label = NOT_DEC
    return {"label": label, "difference": diff}


def structure_label(pairs: Sequence[Mapping[str, Any]]) -> Dict[str, Any]:
    """Stable iff every pair is stable in both parts; not stable iff at least one pair is not stable in at least one part; else NOT DECIDABLE."""
    labels = [p[part]["label"] for p in pairs for part in ("tau", "a")]
    stable, bad, undecided = labels.count(STABLE), labels.count(NOT_STABLE), labels.count(NOT_DEC)
    if bad:
        label = NOT_STABLE
    elif labels and stable == len(labels):
        label = STABLE
    else:
        label = NOT_DEC
    return {"label": label, "stable_parts": stable, "not_stable_parts": bad, "not_decidable_parts": undecided, "of": len(labels)}


def qw3_decisions(fits: Mapping[str, Mapping[str, Any]]) -> Dict[str, Any]:
    pairs = []
    for s1, s2 in SESSION_PAIRS:
        f1, f2 = fits[s1], fits[s2]
        pairs.append({"sessions": [s1, s2], "tau": tau_label(f1["tau"], bool(f1["edge"]), f2["tau"], bool(f2["edge"])), "a": a_label(f1["a"], f2["a"])})
    met = any(p["a"]["label"] == NOT_STABLE for p in pairs)
    return {"pairs": pairs, "structure": structure_label(pairs),
            "prediction": {"statement": "The idle levels already differ by 3.45 steps, so " + PREDICTION_TEXT, "met": met}}


# --------------------------------------------------------------------------
# QW-4: the decision rules and the extrapolation listing (section 3.4)
# --------------------------------------------------------------------------
def _rule(by_fold: Mapping[str, Mapping[int, Tuple[int, Optional[float]]]], h: int, limit: float, needed: int) -> Dict[str, Any]:
    per: Dict[str, Optional[bool]] = {}
    k = evaluable = 0
    for fid, _train, _test in FOLDS:
        n, ratio = by_fold[fid][h]
        if n < MIN_EVIDENCE or ratio is None:
            per[fid] = None
            continue
        evaluable += 1
        ok = _r(ratio) <= limit
        per[fid] = ok
        k += 1 if ok else 0
    return {"k": k, "of": N_FOLDS, "needed": needed, "evaluable": evaluable, "per_fold": per, "met": k >= needed}


def qw4_rules(by_fold: Mapping[str, Mapping[int, Tuple[int, Optional[float]]]]) -> Dict[str, Any]:
    """by_fold[fold][h] = (origins, skill ratio of the fitted model against hold-last). (a) ratio <= 1.05 at one reading in 3 of 3 folds; (b) ratio
    <= 0.95 at 100 readings in at least 2 of 3 folds. A cell with fewer than 100 origins is NOT EVALUABLE and does not count as satisfied."""
    return {"a": _rule(by_fold, FOLD_H_ONE, SKILL_ONE_STEP, A_MIN_FOLDS), "b": _rule(by_fold, FOLD_H_LONG, SKILL_LONG, B_MIN_FOLDS)}


def extrapolation(counts: Mapping[str, Mapping[str, int]], train: Sequence[str], test: str) -> Dict[str, Any]:
    """A fold is listed if (A) only one of the two training sessions holds 100 or more high-load origins, or (B) the held-out session holds 100 or
    more of them while the whole training pool holds fewer than 100. High load means the origins in F1:cpu>50 or F2:T>=70 at one reading ahead."""
    holders = [s for s in train if counts[s][HIGH_LOAD_KEY] >= MIN_EVIDENCE]
    pool_total = sum(counts[s][HIGH_LOAD_KEY] for s in train)
    test_count = counts[test][HIGH_LOAD_KEY]
    reading_a = len(holders) == 1
    reading_b = test_count >= MIN_EVIDENCE and pool_total < MIN_EVIDENCE
    return {"train": list(train), "test": test, "regime": REGIME_TEXT, "counts": {s: dict(c) for s, c in counts.items()}, "training_holders": holders,
            "pool_total": pool_total, "test_count": test_count, "reading_a": reading_a, "reading_b": reading_b, "flag": reading_a or reading_b}


# --------------------------------------------------------------------------
# Pairs (section 3.2)
# --------------------------------------------------------------------------
def saturday_pairs(sd: Any) -> Tuple[List[Any], Dict[str, int], str]:
    """Pairs of the logger session with the fit tool's own builder: every reading in the span is an origin, the target is the nearest reading within
    1.5 s, both lie in the span, and a CPU and a memory reading exist at or before the origin."""
    temp = [FIT.Reading(r.t_ms, r.temp) for r in sd.readings]
    cpu = [FIT.Reading(r.t_ms, r.cpu) for r in sd.readings if r.cpu is not None]
    mem = [FIT.Reading(r.t_ms, r.mem) for r in sd.readings if r.mem is not None]
    note = MEM_FILE
    if not mem:
        mem, note = cpu, MEM_STAND_IN
    pairs, skipped = FIT.build_pairs(temp, FIT.LoadSeries(cpu), FIT.LoadSeries(mem), sd.span, HORIZONS_S, TOL_MS, "saturday")
    return pairs, skipped, note


def load_pairs(runs: Path, specs: Sequence[Any], sessions: Mapping[str, Any]) -> Tuple[Dict[str, List[Any]], Dict[str, Dict[str, int]], Dict[str, Any]]:
    """Run 1 and Monday through the fit tool's own loader (so they are the pairs of the stored candidate), Saturday with the logger reader."""
    pool = V1.load_pool(runs, specs)
    pairs: Dict[str, List[Any]] = {}
    skipped: Dict[str, Dict[str, int]] = {}
    for s in ("run1", "monday"):
        pairs[s] = [p for p in pool.pairs if p.fold == IDENT[s]]
        skipped[s] = dict(pool.skipped[IDENT[s]])
    pairs["saturday"], skipped["saturday"], memory = saturday_pairs(sessions["saturday"])
    return pairs, skipped, {"saturday_memory": memory}


# --------------------------------------------------------------------------
# The fit (section 3.2): the fit tool's own functions, one tau at a time
# --------------------------------------------------------------------------
class PairFit(NamedTuple):
    cand: Any                      # the fit tool's CandFit for the pairs (its own fit_scenarios)
    rows: List[Any]                # per grid tau: (beta, sse, indices fixed at zero) or None


def fit_pairs(pairs: Sequence[Any]) -> PairFit:
    pool = V1.Pool()
    pool.pairs = list(pairs)
    cand = V1.fit_scenarios(pool, "C1", {"full": []})["full"]
    rows = []
    for gp in V1.grid_points("C1"):
        items = [V1.design_row("C1", gp, p, pool) for p in pool.pairs]
        rows.append(V1.solve_constrained(V1.stats_of(items, 2), NONNEG))
    if cand.grid_sse != [r[1] if r is not None else None for r in rows]:
        raise RefusalError("the per-tau fits disagree with the fit tool's own profile")
    return PairFit(cand, rows)


def direct_sse(pairs: Sequence[Any], a: float, b: float, tau: float) -> float:
    """The sum of squared misses summed residual by residual (a check of the normal-equation value)."""
    terms = []
    for p in pairs:
        w, icpu, _imem = p.features(tau)
        pred = p.t_origin * math.exp(-p.dt_s / tau) + a * w + b * icpu
        terms.append((p.t_target - pred) ** 2)
    return math.fsum(terms)


def summarise_fit(pf: PairFit) -> Dict[str, Any]:
    c = pf.cand
    pts = V1.grid_points("C1")
    profile = [{"tau": gp.tau, "sse": s} for gp, s in zip(pts, c.grid_sse)]
    if not c.usable:
        return {"usable": False, "tau": None, "a": None, "b": None, "sse": None, "n_pairs": c.n, "edge": None, "b_refit_at_zero": False,
                "profile": profile, "best_three": [], "steady_spread_c": None}
    ranked = sorted((s, i) for i, s in enumerate(c.grid_sse) if s is not None)[:3]
    best_three = []
    for sse, i in ranked:
        beta, _s, drop = pf.rows[i]
        best_three.append({"tau": pts[i].tau, "sse": sse, "a": beta[0], "b": beta[1], "b_refit_at_zero": bool(drop),
                           "steady_at_100pct_cpu": V1.t_ss_at_100("C1", pts[i], beta, 0.0)})
    steady = [e["steady_at_100pct_cpu"] for e in best_three]
    return {"usable": True, "tau": c.params["tau"], "a": c.params["a"], "b": c.params["b"], "sse": c.sse, "n_pairs": c.n, "edge": c.edge,
            "b_refit_at_zero": bool(c.dropped), "profile": profile, "best_three": best_three,
            "steady_spread_c": (max(steady) - min(steady)) if len(steady) >= 2 else 0.0}


def checked_fit(pairs: Sequence[Any]) -> Tuple[Dict[str, Any], PairFit]:
    """The fit of a set of pairs with its direct residual check (the run stops if the two sums of squares differ by more than 1e-6, relatively)."""
    pf = fit_pairs(pairs)
    f = summarise_fit(pf)
    if f["usable"]:
        f["direct_sse"] = direct_sse(pairs, f["a"], f["b"], f["tau"])
        if abs(f["direct_sse"] - f["sse"]) > DIRECT_SSE_REL_TOL * max(f["sse"], 1.0):
            raise RefusalError("the sum of squared misses does not equal the sum of the squared residuals (%.9g against %.9g)" % (f["sse"], f["direct_sse"]))
    else:
        f["direct_sse"] = None
    return f, pf


# --------------------------------------------------------------------------
# The block bootstrap (section 3.3): whole blocks, a full refit per resample from the sum of per-block sufficient statistics
# --------------------------------------------------------------------------
def block_of(t_ms: int, starts: Sequence[int]) -> int:
    """The index of the block that holds the time (-1: before the first block)."""
    lo, hi = 0, len(starts)
    while lo < hi:
        mid = (lo + hi) // 2
        if starts[mid] <= t_ms:
            lo = mid + 1
        else:
            hi = mid
    return lo - 1


def draws(n_blocks: int, n_resamples: int, seed: int) -> List[List[int]]:
    """For each resample, n_blocks block numbers drawn with replacement from a fresh generator seeded with `seed`."""
    rng = random.Random(seed)
    return [[int(rng.random() * n_blocks) for _ in range(n_blocks)] for _ in range(n_resamples)]


def block_statistics(pairs: Sequence[Any], starts: Sequence[int]) -> Dict[str, Any]:
    groups: List[List[Any]] = [[] for _ in starts]
    outside = 0
    for p in pairs:
        b = block_of(p.origin_ms, starts)
        if b < 0:
            outside += 1
        else:
            groups[b].append(p)
    pool = V1.Pool()
    stats: Dict[int, List[Any]] = {}
    for gp in V1.grid_points("C1"):
        stats[gp.tau] = [V1.stats_of([V1.design_row("C1", gp, p, pool) for p in g], 2) for g in groups]
    return {"stats": stats, "outside": outside, "n_blocks": len(starts)}


def sum_stats(items: Sequence[Any]) -> Any:
    if not items:
        return V1.stats_of([], 2)
    k = len(items[0].xty)
    return V1.Stats(sum(s.n for s in items), tuple(math.fsum(s.xtx[i] for s in items) for i in range(k * k)),
                    tuple(math.fsum(s.xty[i] for s in items) for i in range(k)), math.fsum(s.yy for s in items))


def refit_from_stats(per_tau: Mapping[int, Any]) -> Optional[Dict[str, Any]]:
    """The fit tool's own solution at every grid tau from summed statistics, its tie rule on the raw sums; None if no tau can be fitted."""
    pts = V1.grid_points("C1")
    rows = [V1.solve_constrained(per_tau[gp.tau], NONNEG) for gp in pts]
    j = V1.pick_best([r[1] if r is not None else None for r in rows])
    if j is None:
        return None
    beta, sse, drop = rows[j]
    return {"tau": pts[j].tau, "a": beta[0], "b": beta[1], "b_refit_at_zero": bool(drop), "sse": sse}


def bootstrap_fits(pairs: Sequence[Any], starts: Sequence[int], n_resamples: int, seed: int) -> Tuple[List[Optional[Dict[str, Any]]], int]:
    bs = block_statistics(pairs, starts)
    fits: List[Optional[Dict[str, Any]]] = []
    for idx in draws(len(starts), n_resamples, seed):
        fits.append(refit_from_stats({tau: sum_stats([per_block[b] for b in idx]) for tau, per_block in bs["stats"].items()}))
    return fits, bs["outside"]


def _range(values: Sequence[float]) -> Dict[str, Optional[float]]:
    s = sorted(values)
    return {"p5": S.pctl(s, BOOT_PCT[0]), "p95": S.pctl(s, BOOT_PCT[1])}


def summarise_bootstrap(fits: Sequence[Optional[Mapping[str, Any]]], outside: int, n_blocks: int) -> Dict[str, Any]:
    used = [f for f in fits if f is not None]
    counts = {str(t): sum(1 for f in used if f["tau"] == t) for t in TAU_GRID}
    return {"resamples_requested": len(fits), "resamples_used": len(used), "resamples_skipped": len(fits) - len(used), "n_blocks": n_blocks,
            "pairs_outside_blocks": outside, "a": _range([f["a"] for f in used]), "b": _range([f["b"] for f in used]),
            "tau": _range([float(f["tau"]) for f in used]), "tau_counts": counts, "tau_first_edge": counts[str(TAU_GRID[0])],
            "tau_last_edge": counts[str(TAU_GRID[-1])], "b_zero": sum(1 for f in used if f["b_refit_at_zero"]), "note": BOOT_NOTE}


# --------------------------------------------------------------------------
# Scoring a fitted model on a held-out session (section 3.4): the interval tool's origins and metrics, the fitted model in the slot of v1
# --------------------------------------------------------------------------
def _block_starts(sd: Any) -> List[int]:
    return sorted(b.start_ms for b in sd.blocks)


def score_held_out(sd: Any, params: Mapping[str, Any]) -> Dict[int, Dict[str, Any]]:
    model = EV.Model("v1", float(params["a"]), float(params["b"]), float(params["tau"]))
    starts = _block_starts(sd)
    out: Dict[int, Dict[str, Any]] = {}
    for h in GRID:
        c = S.cell(S.build_origins(sd.readings, sd.span, h, [model], sd.instants_all, sd.instants_cpu, starts))
        v = c["variants"]
        out[h] = {"n": c["n"], "variants": {"hold_last": v["hold_last"], "model": v["v1"], "model_oracle": v["v1_oracle"]}, "derived": c["derived"]["v1"],
                  "natural_change": c["natural_change"], "unchanged": c["unchanged"]}
    return out


def read_stored_fold(stored: Any) -> Dict[int, Dict[str, Any]]:
    """Fold (i) from the stored interval results: the F0 all-origins cell of Saturday with the v1 columns, in the form of score_held_out."""
    out: Dict[int, Dict[str, Any]] = {}
    try:
        intervals = stored["sessions"]["saturday"]["intervals"]
        for h in GRID:
            c = intervals[str(h)]["cells"]["F0:all"]
            v = c["variants"]
            out[h] = {"n": c["n"], "variants": {"hold_last": v["hold_last"], "model": v["v1"], "model_oracle": v["v1_oracle"]}, "derived": c["derived"]["v1"],
                      "natural_change": c["natural_change"], "unchanged": c["unchanged"]}
    except (KeyError, TypeError, AttributeError):
        raise ReaderCheckError("the stored interval results do not hold the F0 cell of Saturday at every interval")
    return out


def _same(a: Any, b: Any) -> bool:
    if a is None or b is None:
        return a is None and b is None
    return _r(a) == _r(b)


def check_fold_one(recomputed: Mapping[int, Mapping[str, Any]], read: Mapping[int, Mapping[str, Any]]) -> Dict[str, Any]:
    problems: List[str] = []
    compared = 0
    try:
        for h in GRID:
            mine, theirs = recomputed[h], read[h]
            if mine["n"] != theirs["n"]:
                problems.append("h=%d: n %s stored, %s computed" % (h, theirs["n"], mine["n"]))
            for variant in ("hold_last", "model"):
                for key in ("n", "mae", "rmse", "bias", "within1"):
                    compared += 1
                    if key == "n":
                        same = mine["variants"][variant][key] == theirs["variants"][variant][key]
                    else:
                        same = _same(mine["variants"][variant][key], theirs["variants"][variant][key])
                    if not same:
                        problems.append("h=%d %s %s: %s stored, %s computed" % (h, variant, key, theirs["variants"][variant][key], mine["variants"][variant][key]))
            compared += 1
            if not _same(mine["derived"]["ratio"], theirs["derived"]["ratio"]):
                problems.append("h=%d ratio: %s stored, %s computed" % (h, theirs["derived"]["ratio"], mine["derived"]["ratio"]))
    except (KeyError, TypeError):
        raise ReaderCheckError("fold (i): the stored cells are not in the expected form")
    if problems:
        raise ReaderCheckError("fold (i) is not reproduced from the stored interval results (%d differences; first: %s)" % (len(problems), "; ".join(problems[:5])))
    return {"cells_compared": compared, "intervals": list(GRID), "decimals": READER_DECIMALS}


def high_load_counts(sd: Any, models: Sequence[Any]) -> Dict[str, int]:
    origins = S.build_origins(sd.readings, sd.span, FOLD_H_ONE, models, sd.instants_all, sd.instants_cpu, _block_starts(sd))
    out = {st: sum(1 for o in origins if st in o.strata) for st in HIGH_LOAD_STRATA}
    out[HIGH_LOAD_KEY] = sum(1 for o in origins if any(st in o.strata for st in HIGH_LOAD_STRATA))
    out["origins"] = len(origins)
    return out


# --------------------------------------------------------------------------
# Reader checks
# --------------------------------------------------------------------------
def check_h1_counts(computed: Mapping[str, int], registered: Mapping[str, int]) -> Dict[str, Dict[str, int]]:
    problems = ["%s: %d eligible origins at one reading, registered %d" % (s, computed[s], registered[s]) for s in SESSIONS if computed[s] != registered[s]]
    if problems:
        raise ReaderCheckError("reader check failed (%s)" % "; ".join(problems))
    return {s: {"computed": computed[s], "registered": registered[s]} for s in SESSIONS}


def _close(a: float, b: float) -> bool:
    return abs(a - b) <= SSE_REL_TOL * max(abs(a), abs(b), 1e-300)


def check_pooled_fit(cand: Any, counts: Mapping[str, int], stored: Any) -> Dict[str, Any]:
    """(R1) The pooled fit of run 1 and Monday reproduces the stored candidate C1."""
    try:
        f = stored["fits"]["C1"]
        sp = f["params"]
        grid = f["sse_by_grid_point"]
        ident = f["identifiability"]
        stored_counts = stored["pool"]["pairs_by_session"]
        stored_n, stored_sse, stored_edge, stored_dropped = f["n_pairs"], f["sse"], f["edge"], f["dropped_at_zero"]
        s_tau, s_a, s_b = sp["tau"], sp["a"], sp["b"]
        best_grid = [g["tau"] for g in ident["best_grid"]]
        steady = list(ident["t_ss_at_100pct_cpu"])
        profile = [(g["grid"]["tau"], g["sse"]) for g in grid]
    except (KeyError, TypeError, AttributeError):
        raise ReaderCheckError("the stored candidate does not hold the C1 fit in the expected form")
    if not cand.usable:
        raise ReaderCheckError("the pooled fit of run 1 and Monday is not usable (%s)" % cand.reason)
    problems: List[str] = []
    if dict(stored_counts) != dict(counts):
        problems.append("pairs by session: %s stored, %s computed" % (dict(stored_counts), dict(counts)))
    if stored_n != cand.n or sum(counts.values()) != cand.n:
        problems.append("pairs: %s stored, %s computed" % (stored_n, cand.n))
    if s_tau != cand.params["tau"]:
        problems.append("tau: %s stored, %s computed" % (s_tau, cand.params["tau"]))
    diffs = []
    for name, mine, theirs in (("a", cand.params["a"], s_a), ("b", cand.params["b"], s_b)):
        diffs.append(abs(mine - theirs))
        if _r(mine) != _r(theirs):
            problems.append("%s: %.12f stored, %.12f computed" % (name, theirs, mine))
    if not _close(cand.sse, stored_sse):
        problems.append("sse: %.12g stored, %.12g computed" % (stored_sse, cand.sse))
    if stored_edge != cand.edge:
        problems.append("edge: %s stored, %s computed" % (stored_edge, cand.edge))
    if list(stored_dropped) != list(cand.dropped):
        problems.append("dropped coefficient: %s stored, %s computed" % (list(stored_dropped), list(cand.dropped)))
    if len(profile) != len(TAU_GRID) or len(cand.grid_sse) != len(TAU_GRID):
        problems.append("the profile does not have %d points" % len(TAU_GRID))
    else:
        for i, (tau, sse) in enumerate(profile):
            if tau != TAU_GRID[i] or cand.grid_sse[i] is None or sse is None or not _close(cand.grid_sse[i], sse):
                problems.append("profile point %d (tau %s): %s stored, %s computed" % (i, tau, sse, cand.grid_sse[i]))
    mine_best = [g["tau"] for g in cand.identifiability.get("best_grid", [])]
    mine_steady = list(cand.identifiability.get("t_ss_at_100pct_cpu", []))
    if best_grid != mine_best:
        problems.append("best three taus: %s stored, %s computed" % (best_grid, mine_best))
    if len(steady) != len(mine_steady) or any(_r(x) != _r(y) for x, y in zip(steady, mine_steady)):
        problems.append("steady values of the best three taus: %s stored, %s computed" % (steady, mine_steady))
    if problems:
        raise ReaderCheckError("reader check failed (%d differences; first: %s)" % (len(problems), "; ".join(problems[:5])))
    return {"n_pairs": cand.n, "pairs_by_session": dict(counts), "tau": cand.params["tau"], "max_abs_diff_a_b": max(diffs), "decimals": READER_DECIMALS,
            "sse_relative_tolerance": SSE_REL_TOL, "profile_points": len(profile)}


# --------------------------------------------------------------------------
# Report
# --------------------------------------------------------------------------
DECLARED_CHOICES = (
    "Pins: every helper file of the import chain (the fit tool of model v1, the evaluation tool it loads, the apps scorer, the formula tool, the interval statistics module and, through it, the frozen evaluation tool) and the stored interval results are checked against their SHA-256 (CRLF turned into LF) before anything is imported or read, and the inputs again after the run.",
    "Run 1 and Monday are loaded through the fit tool's own loader, so their pairs are the pairs of the stored candidate; Saturday is read with the evaluation tool's logger reader and the fit tool's pair builder.",
    "In a training pair the load is the realised CPU, the held series of the recorded readings over the pair; the QW-4 scoring is causal as in the interval tool, with the CPU of the origin held over the whole window.",
    "A memory reading must exist at or before the origin, as in the fit tool; if a session file holds no memory reading at all, the CPU series stands in for it (memory does not enter the C1 fit).",
    "No limit on the step between readings is applied to training pairs (the registered pair rule has none); the interval tool's step rule applies only to the scored origins.",
    "The sum of squared misses is the fit tool's (from the normal equations); at the best tau it is checked against the sum of the squared residuals, and the run stops if they differ by more than 1e-6 in relative terms.",
    "The best tau is chosen by the fit tool's rule: the first strictly smaller sum, so the smaller tau wins an exact tie, on the raw numbers.",
    "A negative b at a tau is refitted with b = 0 at that tau, as in the fit tool; the flag is kept for the best fit and counted in the bootstrap.",
    "The steady value at 100 percent CPU is a + 100 b for each of the best three taus, each with its own a and b; the spread is listed and no label is attached to it.",
    "The edge flag (best tau at 10 s or 2400 s) is also reported for the fold fits and counted per bootstrap resample.",
    "Blocks are those of the evaluation tool (29, 15 and 11); a pair belongs to the block that holds its origin time; pairs before the first block are left out and counted. The windows of the pairs are up to 300 s long and cross block boundaries, so the bootstrap range is too narrow.",
    "Each resample draws as many blocks as the session has, with replacement, from a fresh generator seeded with 20261204, with the same draws for every tau; each resample is refitted at every tau from the sum of the per-block sufficient statistics, which equals a refit on the duplicated pairs.",
    "A resample with fewer than 3 pairs, or with a singular fit at every tau, is skipped and counted.",
    "Percentiles use the interval tool's rule (position p times n minus 1, linear interpolation); the number of resamples at each grid value and at the two edges is listed.",
    "The tau ratio is compared in whole numbers (2 times the larger tau <= 3 times the smaller for stable; larger > 2 times the smaller for not stable; a ratio of exactly 2 is NOT DECIDABLE); a tau on either edge makes the tau part NOT DECIDABLE; the differences of a are compared after rounding to 9 decimals.",
    "The prediction counts as met only if at least one pair's a part is labelled not stable; NOT DECIDABLE does not meet it.",
    "Fold (i) is read from the stored interval results (all origins, the v1 columns, no refit) and recomputed with this tool's scoring path; the run stops if n, MAE, RMSE, bias, the share within one step or the skill ratio differ at 9 decimals.",
    "Folds (ii) and (iii) are scored with the interval tool's origins and cell metrics, the fitted model standing in the slot of v1; only the all-origins cell is shown, with no strata and no bootstrap, and hold-last is scored on the same origins.",
    "Rule (a) is the ratio rounded to 9 decimals <= 1.05 and rule (b) is <= 0.95 (the interval tool's class labels are not used, because they call a ratio of exactly 1.05 a loss); a cell with fewer than 100 origins is NOT EVALUABLE and is not counted as satisfied; each rule is printed as k of 3 with the number of evaluable folds.",
    "Extrapolation listing: a fold is listed if only one of its two training sessions holds 100 or more high-load origins at one reading ahead (origins in F1:cpu>50 or F2:T>=70, each counted once), or if the held-out session holds 100 or more of them where the whole training pool holds fewer than 100; the counts of each stratum are printed; it is a label only and changes no count of k of 3.",
    "Reader checks that stop the run without output (exit 3): the pooled fit of run 1 and Monday reproduces the stored candidate C1; the eligible origins at one reading ahead are 660, 1240 and 2597; fold (i) is reproduced from the stored interval results.",
    "The run date is the one typed on the command line (no clock is read); the file names keep the registered date 2026-12-04.",
)

HAZARDS = (
    ("QW-3", "Saturday's programs average 25 to 28 percent CPU, so `b` is poorly pinned there; run 1 holds last 90 s, so a slow part cannot show; Monday's holds "
             "start from different temperatures; error bars from autocorrelated pairs are too small (use the profile and the block bootstrap); the sessions were "
             "already used to fit v0 and v1. The tau and the plateau trade off, which is why the whole profile and the best three steady values are listed."),
    ("QW-4", "a fold whose training pool holds the only high-load data of the other sessions forces extrapolation; Saturday as training adds almost no "
             "high-CPU information. The scheme is held out by construction, not blind: the grid, the form and the metrics were chosen after all three sessions were seen."),
)


def saturday_cpu_sentence(n: int) -> str:
    if n == 0:
        return "Saturday has no origin above 50 percent CPU."
    return "Saturday has %d origin%s above 50 percent CPU at one reading ahead." % (n, "" if n == 1 else "s")


def fold_record(fid: str, train: Sequence[str], test: str, fit: Dict[str, Any], source: str, cells: Mapping[int, Mapping[str, Any]],
                counts: Mapping[str, Mapping[str, int]]) -> Dict[str, Any]:
    return {"id": fid, "train": list(train), "test": test, "source": source, "fit": fit, "intervals": {str(h): cells[h] for h in GRID},
            "extrapolation": extrapolation({s: {k: counts[s][k] for k in HIGH_LOAD_KEYS} for s in SESSIONS}, train, test)}


def build_report(analyses: Mapping[str, Any], digests: Mapping[str, str], names: Mapping[str, str], run_date: str, tool_sha: str) -> Dict[str, Any]:
    sess = {}
    for s in SESSIONS:
        a = analyses["sessions"][s]
        sess[s] = {"label": EV.SESSION_LABELS[s], "span_ms": list(a["span_ms"]), "n_pairs": a["fit"]["n_pairs"], "skipped_pairs": a["skipped"], "memory_series": a["memory"],
                   "bad_lines": a["bad_lines"], "fit": a["fit"], "bootstrap": a["bootstrap"]}
    fits = {s: {"tau": sess[s]["fit"]["tau"], "edge": sess[s]["fit"]["edge"], "a": sess[s]["fit"]["a"]} for s in SESSIONS}
    decisions = qw3_decisions(fits)
    qw3 = {"sessions": sess, "pairs": decisions["pairs"], "structure": decisions["structure"], "prediction": decisions["prediction"],
           "b_values": {s: sess[s]["fit"]["b"] for s in SESSIONS}}
    by_fold = {f["id"]: {h: (f["intervals"][str(h)]["n"], f["intervals"][str(h)]["derived"]["ratio"]) for h in (FOLD_H_ONE, FOLD_H_LONG)} for f in analyses["folds"]}
    qw4 = {"folds": analyses["folds"], "rules": qw4_rules(by_fold), "high_load_counts": analyses["high_load_counts"]}
    inputs = {k: {"name": names[k], "sha256_lf": digests[k]} for k in names if k != "prereg"}
    return {"format": FORMAT, "status": STATUS_LINE, "no_session_is_blind": True, "registered_note": {"path": PREREG_PATH, "sha256_lf": digests["prereg"]},
            "registered_date": REGISTERED_DATE, "run_date": run_date, "tool_sha256_lf": tool_sha, "chain": dict(CHAIN_DIGESTS), "inputs": inputs,
            "constants": {"tau_grid_s": list(TAU_GRID), "horizons_s": list(HORIZONS_S), "target_tolerance_ms": TOL_MS, "intervals": list(GRID),
                          "bootstrap": {"resamples": BOOT_N, "seed": BOOT_SEED, "percentiles": list(BOOT_PCT)}},
            "reader_check": analyses["reader_check"], "qw3": qw3, "qw4": qw4, "declared_choices": list(DECLARED_CHOICES)}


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


def _edge_text(edge: Optional[str]) -> str:
    return "none" if edge is None else edge


def _fold_title(f: Mapping[str, Any]) -> str:
    names = {"run1": "run 1", "monday": "Monday", "saturday": "Saturday"}
    return "Fold (%s): train on %s and %s, test %s" % (f["id"], names[f["train"][0]], names[f["train"][1]], names[f["test"]])


def render_markdown(rep: Mapping[str, Any]) -> str:
    q3, q4 = rep["qw3"], rep["qw4"]
    L: List[str] = ["# Pi twin session fits: results of the one registered run", "", "**" + rep["status"] + "**", ""]
    L += ["## 0. What was run", "",
          "- registration note `%s`, sha256 (LF) `%s`" % (rep["registered_note"]["path"], rep["registered_note"]["sha256_lf"]),
          "- tool sha256 (LF) `%s`" % rep["tool_sha256_lf"],
          "- helper files, sha256 (LF): " + "; ".join("`%s` `%s`" % (k, v) for k, v in rep["chain"].items()),
          "- run date, as typed on the command line: %s. The file names keep the registered date %s." % (rep["run_date"], rep["registered_date"]),
          "- grid of time constants (s): %s; horizons (s): %s; the target is the nearest reading within %.1f s" % (
              ", ".join(str(t) for t in rep["constants"]["tau_grid_s"]), ", ".join(str(h) for h in rep["constants"]["horizons_s"]),
              rep["constants"]["target_tolerance_ms"] / 1000.0),
          "- bootstrap: %d resamples of whole blocks, seed %d, 5th and 95th percentile" % (rep["constants"]["bootstrap"]["resamples"], rep["constants"]["bootstrap"]["seed"]), ""]
    L += _table(["input", "name", "sha256 (LF)"], [[k, v["name"], "`%s`" % v["sha256_lf"]] for k, v in rep["inputs"].items()]) + [""]
    rc = rep["reader_check"]
    L += ["Reader checks: passed.",
          "- R1, pooled fit of run 1 and Monday against the stored candidate: %d pairs (%s), tau %d s, largest absolute difference of a and b %.3g, %d profile points."
          % (rc["pooled_fit"]["n_pairs"], ", ".join("%s %d" % (k, v) for k, v in rc["pooled_fit"]["pairs_by_session"].items()), rc["pooled_fit"]["tau"],
             rc["pooled_fit"]["max_abs_diff_a_b"], rc["pooled_fit"]["profile_points"]),
          "- R2, eligible origins at one reading ahead: " + ", ".join("%s %d (registered %d)" % (s, p["computed"], p["registered"]) for s, p in rc["pairs_h1"].items()),
          "- R3, fold (i) from the stored interval results: %d values reproduced to %d decimals." % (rc["fold_one"]["cells_compared"], rc["fold_one"]["decimals"]), ""]
    L += ["## 1. Limits", "",
          "None of the three sessions is blind. This is a model fit on sessions that were already seen, and it changes no existing model; nothing fitted here is saved or used elsewhere.", "",
          "- Overlapping pairs are not independent, so no p-value is computed. The bootstrap ranges resample whole blocks and are a rough range, not a test. "
          "The windows of the pairs are up to 300 s long and cross block boundaries, so every range is too narrow.",
          "- The sensor step is 0.538 C; differences below one step cannot be seen.",
          "- Pairs are pooled for a fit only inside a fold; no pair joins two sessions.",
          "- Labels used: stable, not stable, NOT DECIDABLE (QW-3) and \"k of 3 folds\", NOT EVALUABLE (QW-4). No cause is stated.", ""]
    L += ["## 2. QW-3: one fit per session", ""]
    for s, ses in q3["sessions"].items():
        f, bs = ses["fit"], ses["bootstrap"]
        L += ["### %s" % ses["label"], ""]
        if not f["usable"]:
            L += ["No fit: the normal equations are singular at every time constant.", ""]
            continue
        L += ["- pairs: %d; skipped: %s; memory series: %s" % (ses["n_pairs"], ", ".join("%s %d" % (k, v) for k, v in ses["skipped_pairs"].items()), ses["memory_series"]),
              "- best fit: tau %d s, a = %.4f C, b = %.5f C per percent CPU; b refitted at zero: %s; edge: %s" % (f["tau"], f["a"], f["b"], _f(f["b_refit_at_zero"]), _edge_text(f["edge"])),
              "- sum of squared misses %.3f (sum of the squared residuals %.3f)" % (f["sse"], f["direct_sse"]), ""]
        L += ["Profile: the sum of squared misses at each time constant (one row per grid value).", ""]
        L += _table(["tau (s)", "sum of squared misses", "mark"], [[e["tau"], _f(e["sse"]), "best" if e["tau"] == f["tau"] else ""] for e in f["profile"]]) + [""]
        L += ["Best three time constants and the steady value a + 100 b at 100 percent CPU of each (each with its own a and b); spread %.3f C. No label is attached."
              % f["steady_spread_c"], ""]
        L += _table(["tau (s)", "sum of squared misses", "a", "b", "b at zero", "steady value at 100 percent CPU"],
                    [[e["tau"], _f(e["sse"]), _f(e["a"], 4), _f(e["b"], 5), _f(e["b_refit_at_zero"]), _f(e["steady_at_100pct_cpu"])] for e in f["best_three"]]) + [""]
        L += ["Block bootstrap (%d blocks, %d resamples used of %d, %d skipped; pairs before the first block %d): %s." % (
            bs["n_blocks"], bs["resamples_used"], bs["resamples_requested"], bs["resamples_skipped"], bs["pairs_outside_blocks"], bs["note"]), ""]
        L += _table(["quantity", "5th percentile", "95th percentile"], [["a (C)", _f(bs["a"]["p5"], 4), _f(bs["a"]["p95"], 4)], ["b (C per percent CPU)", _f(bs["b"]["p5"], 5), _f(bs["b"]["p95"], 5)],
                                                                       ["best tau (s)", _f(bs["tau"]["p5"], 1), _f(bs["tau"]["p95"], 1)]]) + [""]
        L += ["Resamples with the best tau at each grid value: " + ", ".join("%s: %d" % (k, v) for k, v in bs["tau_counts"].items())
              + ". On the first edge: %d; on the last edge: %d; with b refitted at zero: %d." % (bs["tau_first_edge"], bs["tau_last_edge"], bs["b_zero"]), ""]
    L += ["### Decisions for the three pairs of sessions", ""]
    rows = []
    for p in q3["pairs"]:
        t, a = p["tau"], p["a"]
        rows.append([" and ".join(p["sessions"]), "%s and %s" % (_f(t["smaller"]), _f(t["larger"])), _f(t["ratio"]), "edge" if t["edge"] else "no", "**%s**" % t["label"],
                     _f(a["difference"]), "**%s**" % a["label"]])
    L += _table(["pair", "best taus (s)", "ratio larger / smaller", "edge", "tau part", "difference of a (C)", "a part"], rows) + [""]
    st = q3["structure"]
    L += ["Structure: **%s** (%d of %d parts stable, %d not stable, %d not decidable)." % (st["label"], st["stable_parts"], st["of"], st["not_stable_parts"], st["not_decidable_parts"]), "",
          "`b` by session, with no rule: " + ", ".join("%s %.5f" % (s, b) for s, b in q3["b_values"].items()) + ".", "",
          "Prediction written before the data: %s: %s" % (PREDICTION_TEXT, "met" if q3["prediction"]["met"] else "not met"), ""]
    L += ["## 3. QW-4: leave one session out", ""]
    rules = q4["rules"]
    for key, text in (("a", "(a) skill ratio <= 1.05 at 1 reading ahead, needed in 3 of 3 folds"), ("b", "(b) skill ratio <= 0.95 at 100 readings ahead, needed in at least 2 of 3 folds")):
        r = rules[key]
        L.append("- Rule %s: satisfied in %d of 3 folds (%d evaluable); %s. Per fold: %s." % (
            text, r["k"], r["evaluable"], "rule met" if r["met"] else "rule not met",
            ", ".join("%s %s" % (fid, "NOT EVALUABLE" if v is None else ("yes" if v else "no")) for fid, v in r["per_fold"].items())))
    L += ["", "High-load origins at one reading ahead (F1:cpu>50, F2:T>=70, either): " + "; ".join(
        "%s %d, %d, %d" % (s, c["F1:cpu>50"], c["F2:T>=70"], c["high_load"]) for s, c in q4["high_load_counts"].items()) + ". A stratum with fewer than 100 origins is not evaluable.", ""]
    for f in q4["folds"]:
        fit = f["fit"]
        L += ["### %s" % _fold_title(f), "", "- fit: %s" % f["source"],
              "- model: tau %s s, a = %.4f C, b = %.5f C per percent CPU%s" % (_f(fit["tau"]), fit["a"], fit["b"], "" if fit.get("edge") is None else "; edge: %s" % fit["edge"]), ""]
        ex = f["extrapolation"]
        L += ["- extrapolation listing: **%s** (training holders of 100 or more high-load origins: %s; training pool holds %d; held-out session holds %d)" % (
            "listed as an extrapolation" if ex["flag"] else "not listed", ", ".join(ex["training_holders"]) or "none", ex["pool_total"], ex["test_count"]), ""]
        rows = []
        for h in GRID:
            c = f["intervals"][str(h)]
            hold, mod = c["variants"]["hold_last"], c["variants"]["model"]
            rows.append([h, c["n"], _f(hold["mae"]), _f(mod["mae"]), _f(c["derived"]["ratio"]), _f(hold["rmse"]), _f(mod["rmse"]), _f(mod["bias"]), _f(mod["within1"], 2)])
        L += ["Held-out session, all origins (errors in C, prediction minus actual; skill ratio = MAE of the model over MAE of hold-last).", ""]
        L += _table(["readings ahead", "n", "hold-last MAE", "model MAE", "skill ratio", "hold-last RMSE", "model RMSE", "model bias", "model share within one step"], rows) + [""]
    L += ["## 4. What could mislead", ""]
    sat = q4["high_load_counts"]["saturday"]["F1:cpu>50"]
    L += ["- %s: %s %s" % (HAZARDS[0][0], saturday_cpu_sentence(sat), HAZARDS[0][1]), "- %s: %s" % HAZARDS[1],
          "- Hazards of the two cards are quoted from the plan note; this tool did not re-check the statements that cite other notes.", ""]
    L += ["## 5. Choices the registration left open (declared)", ""]
    L += ["%d. %s" % (i, text) for i, text in enumerate(rep["declared_choices"], 1)] + [""]
    L += ["Nothing was tuned; this file states the registered labels and no cause.", "", "Amendments: none.", ""]
    return "\n".join(L)


# --------------------------------------------------------------------------
# Command line
# --------------------------------------------------------------------------
def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Per-session fits and leave-one-session-out refits of the three recorded Pi sessions, once, exactly as pre-registered (no tuning).",
                                allow_abbrev=False)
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
        if any(bad in text.lower() for bad in PROTECTED):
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


def _check_specs(specs: Sequence[Any]) -> None:
    got = [(s.ident, s.receiver, s.phase_log) for s in specs]
    if got != list(POOL_FILES):
        raise InputError("the pool specifications are not the two registered sessions (run 1 and Monday) with their registered files")


def _require_usable(fit: Mapping[str, Any], what: str) -> None:
    """The registered rules have no label for a fit that cannot be made (singular at every time constant): the run stops, exit 3, and writes nothing."""
    if not fit["usable"]:
        raise RefusalError("the fit of %s is not usable (singular normal equations at every time constant)" % what)


def analyse(runs: Path, specs: Sequence[Any], models: Sequence[Any], candidate: Any, stored: Any, expected_pairs: Mapping[str, int]) -> Dict[str, Any]:
    """Everything the report needs. `candidate` is the stored candidate C1 (reader check R1); `stored` the stored interval results (fold (i), R3)."""
    data = {s: EV.load_session(s, runs) for s in SESSIONS}
    pairs, skipped, info = load_pairs(runs, specs, data)
    counts_by_ident = {IDENT[s]: len(pairs[s]) for s in ("run1", "monday")}
    out: Dict[str, Any] = {"sessions": {}}
    pooled, pooled_pf = checked_fit(pairs["run1"] + pairs["monday"])
    for s in SESSIONS:
        fit, _pf = checked_fit(pairs[s])
        _require_usable(fit, "the session " + s)
        starts = _block_starts(data[s])
        boots, outside = bootstrap_fits(pairs[s], starts, BOOT_N, BOOT_SEED)
        out["sessions"][s] = {"span_ms": data[s].span, "skipped": skipped[s], "memory": info["saturday_memory"] if s == "saturday" else MEM_FILE,
                              "bad_lines": data[s].bad_lines, "fit": fit, "bootstrap": summarise_bootstrap(boots, outside, len(starts))}
    counts = {s: high_load_counts(data[s], models) for s in SESSIONS}
    out["high_load_counts"] = counts
    v1 = next(m for m in models if m.id == "v1")
    stored_cells = read_stored_fold(stored)
    params_i = {"a": v1.a, "b": v1.b, "tau": v1.tau}
    recomputed = score_held_out(data["saturday"], params_i)
    out["reader_check"] = {"pooled_fit": check_pooled_fit(pooled_pf.cand, counts_by_ident, candidate),
                           "pairs_h1": check_h1_counts({s: counts[s]["origins"] for s in SESSIONS}, expected_pairs), "fold_one": check_fold_one(recomputed, stored_cells)}
    folds = []
    fit_i = {"tau": v1.tau, "a": v1.a, "b": v1.b, "n_pairs": pooled["n_pairs"], "edge": pooled["edge"], "b_refit_at_zero": pooled["b_refit_at_zero"]}
    folds.append(fold_record("i", FOLDS[0][1], FOLDS[0][2], fit_i, "read from the stored interval results; not refitted", stored_cells, counts))
    for fid, train, test in FOLDS[1:]:
        fit, _pf = checked_fit(pairs[train[0]] + pairs[train[1]])
        _require_usable(fit, "fold (%s)" % fid)
        folds.append(fold_record(fid, train, test, fit, "fitted on the two training sessions pooled", score_held_out(data[test], fit), counts))
    out["folds"] = folds
    return out


def _run(args: argparse.Namespace, root: Path, pins: Mapping[str, str], specs: Sequence[Any], expected_pairs: Mapping[str, int]) -> int:
    run_date = _check_run_date(args.run_date)
    runs = Path(args.runs_dir)
    out_md, out_json = Path(args.out_md), Path(args.out_json)
    _check_outputs(out_md, out_json, runs)
    if not runs.is_dir():
        raise InputError("%s: not a folder" % runs.name)
    _check_specs(specs)
    paths = EV._input_paths(root, runs)
    paths["prereg"] = root / PREREG_PATH
    paths["stored_interval"] = root / STORED_INTERVAL_PATH
    for path in paths.values():
        if not path.is_file():
            raise InputError("%s: cannot be read" % path.name)
    for key in paths:
        if key not in pins:
            raise PinError("no pin is registered for %s" % paths[key].name)
    EV.verify_pins(paths, pins)                                              # before anything is read
    digests = {k: sha256_lf(p) for k, p in paths.items()}
    for k, p in paths.items():
        print("input %s %s sha256_lf %s" % (k, p.name, digests[k]))          # recorded before any look at the contents
    models = EV.load_models(root)
    try:
        stored = json.loads(paths["stored_interval"].read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise InputError("%s: not readable as JSON" % paths["stored_interval"].name)
    try:
        candidate = json.loads(paths["v1"].read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise InputError("%s: not readable as JSON" % paths["v1"].name)
    analyses = analyse(runs, specs, models, candidate, stored, expected_pairs)
    EV.verify_pins(paths, pins)                                              # after: no input changed during the run
    names = dict(EV.FILES)
    names.update(EV.RUN_FILES)
    names["prereg"] = PREREG_PATH
    names["stored_interval"] = STORED_INTERVAL_PATH
    report = build_report(analyses, digests, names, run_date, sha256_lf(Path(__file__)))
    js = json.dumps(report, indent=2, allow_nan=False) + "\n"
    md = render_markdown(json.loads(js))
    _write_outputs(out_md, out_json, md, js)
    print("wrote %s and %s" % (out_md.name, out_json.name))
    return 0


def main(argv: Optional[Sequence[str]] = None, *, root: Optional[Path] = None, pins: Optional[Mapping[str, str]] = None, specs: Optional[Sequence[Any]] = None,
         expected_pairs: Optional[Mapping[str, int]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return _run(args, ROOT if root is None else Path(root), PINS if pins is None else pins, V1.POOL_SPECS if specs is None else specs,
                    EXPECTED_PAIRS_H1 if expected_pairs is None else expected_pairs)
    except (InputError, EV.InputError, V1.InputError, FIT.InputError) as exc:
        print("ERROR: %s" % exc, file=sys.stderr)
        return 2
    except (RefusalError, EV.RefusalError, S.PinError) as exc:
        print("REFUSED: %s" % exc, file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())
