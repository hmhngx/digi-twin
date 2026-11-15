#!/usr/bin/env python3
"""Offline fitting and cross-validation of the candidate Pi temperature models v1 (C1 to C4).

Rules: notes/PI_MODEL_V1_DESIGN_2026-11-14.md, pre-registered before any fitting (cited as "design section N"). READ-ONLY on
the data: it reads the two pool sessions (run 1 and apps session 2), fits the four candidates by least squares on a grid of
time constants, scores them by leave-one-phase-out (primary), leave-neighbours-out and leave-one-session-out cross-validation,
applies the memory-term rule and the selection rule, and writes ONE new JSON file. The result is a CANDIDATE: it is not wired
into the ask tool, the twin, the receiver or the data store, and frozen model v0 is only read (sha256 pinned) as a reference row.

Every score is a what-if: the realised CPU and memory readings are given. Error = prediction minus actual.

HOLDOUT GUARD. The Thursday files (smoke_1.jsonl, thu_logger.jsonl, thu_events.jsonl, notes/PI_PROC_TRIALS_REPORT_2026-11-15.*)
are refused by NAME before any file is opened (the guard of scripts/eval_pi_v0_baseline.py is reused). The tool never writes into
notes/_pi_runs or notes/_formula and never overwrites. It runs on the real data once (design section 10).
Standard library only. The committed fit tool, the apps scorer and the Phase 0 evaluation tool are imported read-only.
"""
from __future__ import annotations

import argparse
import bisect
import hashlib
import importlib.util
import itertools
import json
import math
import statistics
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, NamedTuple, Optional, Sequence, Tuple

ROOT = Path(__file__).resolve().parents[1]
EVAL_TOOL = "scripts/eval_pi_v0_baseline.py"
DESIGN_NOTE = "notes/PI_MODEL_V1_DESIGN_2026-11-14.md"
# sha256 of the design note with CRLF turned into LF (git stores LF; a checkout with core.autocrlf may not)
DESIGN_SHA256_LF = "e754458a91ee9b997a3fe52d65ade76373f44160d01ea1b110d3f2b67b5a2cf1"
STATUS_TEXT = ("CANDIDATE ONLY. Models C1 to C4 fitted on run 1 and apps session 2 (the latter was v0's test set: fitted after seeing the "
               "Monday data), NOT VALIDATED. Every score is a what-if with the realised CPU and memory given, not a forecast. v1 is not "
               "wired into the ask tool, the twin, the receiver or the data store; v0 is untouched; the Thursday files were not opened.")


def _load_eval() -> Any:
    spec = importlib.util.spec_from_file_location("eval_pi_v0_baseline_for_fit_v1", ROOT / EVAL_TOOL)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


E = _load_eval()
S = E.S
fit = E.fit
InputError = E.InputError
HoldoutError = E.HoldoutError

CAND_IDS = ("C1", "C2", "C3", "C4")
KNOTS = (25, 50, 75)
TAU_GRID_S = tuple(fit.TAU_GRID_S)
HORIZONS_S = tuple(fit.HORIZONS_S)
TOL_MS = fit.TARGET_TOLERANCE_MS
MARGIN_C = fit.MARGIN_C
HALF_STEP_C = 0.27                                  # design section 8, M2 (half a sensor step)
ROUND_PLACES = fit.ROUND_PLACES
FAST_MAX_S = 120                                    # design section 3, C4
SLOW_MIN_S = 30
TAU_RATIO = 3
ABOVE_C = E.ABOVE_C
EXTRAPOLATION_FOLDS = ("full_load", "A1_A2_A3_A4", "cpu100_r1", "cpu100_r2")
POOL_IDENTS = ("run1_2026-10-30", "apps_session2_2026-11-10")
POOL_SPECS = [s._replace(origin_after=None) for s in E.REGISTRY if s.ident in POOL_IDENTS]
NO_ADOPT = "no candidate adopted; v0 remains the model"

COLUMNS = {"C1": ("a", "b"), "C2": ("a", "b", "c"), "C3": ("a", "b", "b2"), "C4": ("a", "g1", "g2")}
NONNEG = {"C1": (1,), "C2": (1,), "C3": (1,), "C4": (1, 2)}      # column indices that must be >= 0

INTERPRETATIONS = [
    ("3", "C2 inherits the constraint b >= 0 of C1 ('C1 plus memory'); c is unconstrained."),
    ("3", "C3 ties go to the smaller tau, then the smaller knot; C4 ties to the smaller tau1, then the smaller tau2."),
    ("4", "SSE is taken from the normal equations (yy - beta.Xty) of the training pairs; each fit is the training total minus the excluded pairs."),
    ("4", "The edge flag looks at the full-data fit only; C4 is 'edge' if tau1 is the first grid value or tau2 the last."),
    ("5", "Leave-neighbours-out drops every pair whose interval touches [start of the previous phase, end of the next phase] of the same session (this also covers the short gaps between phases)."),
    ("5", "Leave-one-session-out: the held-out session's pairs are dropped, every phase of it is scored; horizon test pairs are those with the target inside a phase."),
    ("6", "A free-run origin is the first reading of the phase with a cpu AND a memory reading at or before it; the origin is not scored."),
    ("6", "Per-kind pooling uses the phase-kind string of each log (stimulus: idle, cpu, mem; run_apps: idle, apps)."),
    ("6", "T_ss at 100 % CPU for C2 uses the median memory reading of the pool."),
    ("7", "Eligibility 'usable' means the full-data fit and all 44 leave-one-phase-out fits exist; 'not assessable' above 69 C (no scored target above 69.0 C) counts as passed."),
    ("8", "Rounding guard: margins are compared after rounding to 9 decimals (as the fit tool does); M1 and the memory margins are strict, M2 is 'at least'."),
    ("2", "idle_baseline of apps session 2 is inside the pool span (the apps scorer's whole-session span, which excluded it, is not used)."),
]


# ----------------------------------------------------------------------------------------------------------------------
# Grids and candidates
# ----------------------------------------------------------------------------------------------------------------------
class GridPoint(NamedTuple):
    tau: int
    tau2: Optional[int] = None
    knot: Optional[int] = None


def grid_points(cand: str) -> List[GridPoint]:
    if cand in ("C1", "C2"):
        return [GridPoint(t) for t in TAU_GRID_S]
    if cand == "C3":
        return [GridPoint(t, None, k) for t in TAU_GRID_S for k in KNOTS]
    if cand == "C4":
        return [GridPoint(t1, t2) for t1 in TAU_GRID_S if t1 <= FAST_MAX_S for t2 in TAU_GRID_S
                if t2 >= TAU_RATIO * t1 and t2 >= SLOW_MIN_S]
    raise ValueError("unknown candidate %r" % (cand,))


class SlowFilter:
    """Unit-gain tau-filter of the held CPU series from its first reading; F(first) = first value (design section 3, C4)."""

    def __init__(self, readings: Sequence[Any], tau: float) -> None:
        self.tau = float(tau)
        self.t = [r.t_ms for r in readings]
        self.v = [r.value for r in readings]
        self.f: List[float] = []
        for j in range(len(self.t)):
            if j == 0:
                self.f.append(self.v[0])
            else:
                e = math.exp(-((self.t[j] - self.t[j - 1]) / 1000.0) / self.tau)
                self.f.append(self.f[-1] * e + self.v[j - 1] * (1.0 - e))

    def at(self, t_ms: int) -> Optional[float]:
        i = bisect.bisect_right(self.t, t_ms) - 1
        if i < 0:
            return None
        e = math.exp(-((t_ms - self.t[i]) / 1000.0) / self.tau)
        return self.f[i] * e + self.v[i] * (1.0 - e)


# ----------------------------------------------------------------------------------------------------------------------
# Least squares on sufficient statistics
# ----------------------------------------------------------------------------------------------------------------------
class Stats(NamedTuple):
    n: int
    xtx: Tuple[float, ...]       # k*k, row-major
    xty: Tuple[float, ...]
    yy: float


def stats_of(items: Sequence[Tuple[Sequence[float], float]], k: int) -> Stats:
    sums = {}
    for i in range(k):
        for j in range(i, k):
            sums[(i, j)] = math.fsum(x[i] * x[j] for x, _ in items)
    xtx = tuple(sums[(min(i, j), max(i, j))] for i in range(k) for j in range(k))
    xty = tuple(math.fsum(x[i] * y for x, y in items) for i in range(k))
    return Stats(len(items), xtx, xty, math.fsum(y * y for _, y in items))


def stats_minus(a: Stats, b: Stats) -> Stats:
    return Stats(a.n - b.n, tuple(x - y for x, y in zip(a.xtx, b.xtx)), tuple(x - y for x, y in zip(a.xty, b.xty)), a.yy - b.yy)


def solve_normal(xtx: Sequence[Sequence[float]], xty: Sequence[float]) -> Optional[List[float]]:
    """Gauss elimination with partial pivoting on the normal equations, as the fit tool's ols; None if singular."""
    k = len(xty)
    a = [list(xtx[i]) + [xty[i]] for i in range(k)]
    scale = max(abs(a[i][j]) for i in range(k) for j in range(k))
    if scale == 0.0:
        return None
    tol = fit.SINGULAR_REL_TOL * scale
    for col in range(k):
        pivot = max(range(col, k), key=lambda r: abs(a[r][col]))
        if abs(a[pivot][col]) <= tol:
            return None
        a[col], a[pivot] = a[pivot], a[col]
        for r in range(col + 1, k):
            factor = a[r][col] / a[col][col]
            for c in range(col, k + 1):
                a[r][c] -= factor * a[col][c]
    x = [0.0] * k
    for r in range(k - 1, -1, -1):
        x[r] = (a[r][k] - sum(a[r][c] * x[c] for c in range(r + 1, k))) / a[r][r]
    if not all(math.isfinite(v) for v in x):
        return None
    return x


def solve_constrained(st: Stats, nonneg: Tuple[int, ...]) -> Optional[Tuple[List[float], float, Tuple[int, ...]]]:
    """Least squares with the columns in `nonneg` constrained to be >= 0: if the unconstrained solution is feasible it is the
    answer; otherwise every subset of the constrained columns is fixed at 0 in turn and the feasible solution with the smallest
    SSE is kept (exact for the 3 columns at most). Returns (beta, sse, indices fixed at zero) or None."""
    k = len(st.xty)
    if st.n < k + 1:
        return None
    best: Optional[Tuple[List[float], float, Tuple[int, ...]]] = None
    for r in range(len(nonneg) + 1):
        for drop in itertools.combinations(nonneg, r):
            keep = [i for i in range(k) if i not in drop]
            sol = solve_normal([[st.xtx[i * k + j] for j in keep] for i in keep], [st.xty[i] for i in keep])
            if sol is None:
                continue
            beta = [0.0] * k
            for idx, i in enumerate(keep):
                beta[i] = sol[idx]
            if any(beta[i] < 0.0 for i in nonneg if i not in drop):
                continue
            sse = max(st.yy - math.fsum(beta[i] * st.xty[i] for i in keep), 0.0)
            if best is None or sse < best[1]:
                best = (beta, sse, tuple(drop))
        if r == 0 and best is not None:
            return best                                   # the unconstrained optimum is feasible, hence optimal
    return best


def pick_best(values: Sequence[Optional[float]]) -> Optional[int]:
    """Index of the first smallest value (ties go to the earlier, i.e. smaller, grid point); None entries are skipped."""
    best: Optional[int] = None
    for i, v in enumerate(values):
        if v is not None and (best is None or v < values[best]):
            best = i
    return best


# ----------------------------------------------------------------------------------------------------------------------
# The data pool
# ----------------------------------------------------------------------------------------------------------------------
class Session(NamedTuple):
    ident: str
    spec: Any
    rx: Any
    segs: List[Any]
    span: Tuple[int, int]
    cpu: Any
    mem: Any


class Fold(NamedTuple):
    index: int
    ident: str
    name: str
    kind: str
    level: Any
    start_ms: int
    end_ms: int
    prev: Optional[int]
    next: Optional[int]


class Pool:
    def __init__(self) -> None:
        self.sessions: Dict[str, Session] = {}
        self.pairs: List[Any] = []
        self.folds: List[Fold] = []
        self.skipped: Dict[str, Dict[str, int]] = {}
        self.mem_median: float = 0.0
        self._slow: Dict[Tuple[str, int], SlowFilter] = {}
        self._fold_data: Dict[int, Dict[str, Any]] = {}

    def slow(self, ident: str, tau2: int) -> SlowFilter:
        key = (ident, tau2)
        if key not in self._slow:
            self._slow[key] = SlowFilter(self.sessions[ident].rx.cpu.readings, tau2)
        return self._slow[key]


def load_pool(runs_dir: Any, specs: Sequence[Any]) -> Pool:
    runs_dir = Path(runs_dir)
    for spec in specs:                                    # names first: nothing is opened if one of them is a holdout file
        E.refuse_holdout(spec.receiver)
        if spec.phase_log is not None:
            E.refuse_holdout(spec.phase_log)
    pool = Pool()
    mem_values: List[float] = []
    for spec in specs:
        if spec.phase_log is None or spec.phase_kind is None:
            raise InputError("pool session %s needs a phase log" % spec.ident)
        rec_path = runs_dir / spec.receiver
        log_path = runs_dir / spec.phase_log
        E._check_pinned(rec_path, spec.receiver_sha256, "receiver log")
        E._check_pinned(log_path, spec.phase_log_sha256, "phase log")
        rx = E.load_receiver_series(rec_path)
        segs, span = E.load_segments(log_path, spec.phase_kind, spec.origin_after)
        cpu = fit.LoadSeries(rx.cpu.readings)
        mem = fit.LoadSeries(rx.mem.readings)
        pool.sessions[spec.ident] = Session(spec.ident, spec, rx, segs, span, cpu, mem)
        pairs, skipped = fit.build_pairs(rx.temp.readings, cpu, mem, span, HORIZONS_S, TOL_MS, spec.ident)
        pool.pairs.extend(pairs)
        pool.skipped[spec.ident] = skipped
        mem_values.extend(r.value for r in rx.mem.readings)
        first = len(pool.folds)
        for j, seg in enumerate(segs):
            pool.folds.append(Fold(first + j, spec.ident, seg.name, seg.kind, seg.level, seg.start_ms, seg.end_ms,
                                   first + j - 1 if j > 0 else None, first + j + 1 if j + 1 < len(segs) else None))
    pool.mem_median = statistics.median(mem_values) if mem_values else 0.0
    return pool


def excluded_indices(pool: Pool, fold: Fold, neighbours: bool) -> List[int]:
    """Indices of the pool pairs dropped from training for this fold: interval [origin, target] touching [lo, hi]."""
    lo, hi = fold.start_ms, fold.end_ms
    if neighbours:
        if fold.prev is not None:
            lo = pool.folds[fold.prev].start_ms
        if fold.next is not None:
            hi = pool.folds[fold.next].end_ms
    return [i for i, p in enumerate(pool.pairs) if p.fold == fold.ident and p.origin_ms <= hi and p.target_ms >= lo]


# ----------------------------------------------------------------------------------------------------------------------
# Design rows and predictions
# ----------------------------------------------------------------------------------------------------------------------
def _excess_integral(pair: Any, tau: float, knot: float) -> float:
    segs = [(s0, s1, max(0.0, v - knot)) for s0, s1, v in pair.cpu_segs]
    return fit.weighted_integral(segs, tau)


def design_row(cand: str, gp: GridPoint, pair: Any, pool: Pool) -> Tuple[Tuple[float, ...], float]:
    dt = pair.dt_s
    tau = gp.tau
    e = math.exp(-dt / tau)
    y = pair.t_target - pair.t_origin * e
    w, ic, im = pair.features(tau)
    if cand == "C1":
        return (w, ic), y
    if cand == "C2":
        return (w, ic, im), y
    if cand == "C3":
        return (w, ic, _excess_integral(pair, tau, gp.knot)), y
    _w2, i2, _m2 = pair.features(gp.tau2)
    f2 = pool.slow(pair.fold, gp.tau2).at(pair.origin_ms)
    e2 = math.exp(-dt / gp.tau2)
    return (w, ic, i2 - f2 * (e - e2)), y


def predict(cand: str, params: Dict[str, float], pair: Any, pool: Pool) -> float:
    dt = pair.dt_s
    tau = params["tau"]
    e = math.exp(-dt / tau)
    w, ic, im = pair.features(tau)
    base = pair.t_origin * e + params["a"] * w
    if cand == "C1":
        return base + params["b"] * ic
    if cand == "C2":
        return base + params["b"] * ic + params["c"] * im
    if cand == "C3":
        return base + params["b"] * ic + params["b2"] * _excess_integral(pair, tau, params["knot"])
    tau2 = params["tau2"]
    _w2, i2, _m2 = pair.features(tau2)
    f2 = pool.slow(pair.fold, tau2).at(pair.origin_ms)
    return base + params["g1"] * ic + params["g2"] * (i2 - f2 * (e - math.exp(-dt / tau2)))


def hold_last(pair: Any) -> float:
    return pair.t_origin


def t_ss_at_100(cand: str, gp: GridPoint, beta: Sequence[float], mem_level: float) -> float:
    if cand == "C1":
        return beta[0] + beta[1] * 100.0
    if cand == "C2":
        return beta[0] + beta[1] * 100.0 + beta[2] * mem_level
    if cand == "C3":
        return beta[0] + beta[1] * 100.0 + beta[2] * max(0.0, 100.0 - gp.knot)
    return beta[0] + (beta[1] + beta[2]) * 100.0


# ----------------------------------------------------------------------------------------------------------------------
# Fitting
# ----------------------------------------------------------------------------------------------------------------------
class CandFit(NamedTuple):
    usable: bool
    params: Dict[str, Any]
    sse: Optional[float]
    n: int
    dropped: Tuple[str, ...]
    degenerate: bool
    edge: Optional[str]
    reason: str
    identifiability: Dict[str, Any]
    grid_sse: List[Optional[float]]


def _params_of(cand: str, gp: GridPoint, beta: Sequence[float]) -> Dict[str, Any]:
    p: Dict[str, Any] = {"tau": gp.tau}
    if cand == "C3":
        p["knot"] = gp.knot
    if cand == "C4":
        p["tau2"] = gp.tau2
    p.update(dict(zip(COLUMNS[cand], beta)))
    return p


def fit_scenarios(pool: Pool, cand: str, excluded: Dict[str, Sequence[int]]) -> Dict[str, CandFit]:
    pts = grid_points(cand)
    k = len(COLUMNS[cand])
    nonneg = NONNEG[cand]
    keys = list(excluded)
    table: Dict[str, List[Optional[Tuple[List[float], float, Tuple[int, ...]]]]] = {key: [] for key in keys}
    counts: Dict[str, int] = {}
    for gp in pts:
        items = [design_row(cand, gp, p, pool) for p in pool.pairs]
        total = stats_of(items, k)
        for key in keys:
            idx = excluded[key]
            train = total if not len(idx) else stats_minus(total, stats_of([items[i] for i in idx], k))
            counts[key] = train.n
            table[key].append(solve_constrained(train, nonneg))
    out: Dict[str, CandFit] = {}
    for key in keys:
        rows = table[key]
        sses = [r[1] if r is not None else None for r in rows]
        j = pick_best(sses)
        if j is None:
            out[key] = CandFit(False, {}, None, counts.get(key, 0), (), False, None, "singular normal matrix at every grid point", {}, sses)
            continue
        beta, sse, drop = rows[j]
        gp = pts[j]
        names = tuple(COLUMNS[cand][i] for i in drop)
        edge = None
        if cand == "C4":
            edge = "first" if gp.tau == TAU_GRID_S[0] else "last" if gp.tau2 == TAU_GRID_S[-1] else None
        else:
            edge = "first" if gp.tau == TAU_GRID_S[0] else "last" if gp.tau == TAU_GRID_S[-1] else None
        ranked = sorted((s, i) for i, s in enumerate(sses) if s is not None)[:3]
        t_ss = [t_ss_at_100(cand, pts[i], rows[i][0], pool.mem_median) for _, i in ranked]
        spread = (max(t_ss) - min(t_ss)) if len(t_ss) >= 2 else 0.0
        ident = {"best_grid": [pts[i]._asdict() for _, i in ranked], "t_ss_at_100pct_cpu": t_ss, "spread_c": spread,
                 "not_well_identified": round(spread, ROUND_PLACES) > MARGIN_C}
        out[key] = CandFit(True, _params_of(cand, gp, beta), sse, counts[key], names, len(drop) == len(nonneg), edge, "", ident, sses)
    return out


def fit_full(pool: Pool, cand: str) -> CandFit:
    return fit_scenarios(pool, cand, {"full": []})["full"]


def fit_fold(pool: Pool, cand: str, fold_index: int, neighbours: bool = False) -> CandFit:
    fold = pool.folds[fold_index]
    return fit_scenarios(pool, cand, {"f": excluded_indices(pool, fold, neighbours)})["f"]


# ----------------------------------------------------------------------------------------------------------------------
# Observations and scoring (design section 6)
# ----------------------------------------------------------------------------------------------------------------------
def _make_pair(sess: Session, origin: Any, target: Any) -> Optional[Any]:
    cs = sess.cpu.segments(origin.t_ms, target.t_ms)
    ms_ = sess.mem.segments(origin.t_ms, target.t_ms)
    if cs is None or ms_ is None:
        return None
    return fit.Pair(sess.ident, 0, origin.t_ms, target.t_ms, (target.t_ms - origin.t_ms) / 1000.0, origin.value, target.value, cs, ms_)


def free_run_pairs(pool: Pool, fold: Fold) -> List[Any]:
    sess = pool.sessions[fold.ident]
    inside = sess.rx.temp.window(fold.start_ms, fold.end_ms)
    oi = next((i for i, r in enumerate(inside) if sess.cpu.at(r.t_ms) is not None and sess.mem.at(r.t_ms) is not None), None)
    if oi is None:
        return []
    out = []
    for tgt in inside[oi + 1:]:
        p = _make_pair(sess, inside[oi], tgt)
        if p is not None:
            out.append(p)
    return out


def one_step_pairs(pool: Pool, fold: Fold) -> List[Any]:
    sess = pool.sessions[fold.ident]
    inside = sess.rx.temp.window(fold.start_ms, fold.end_ms)
    out = []
    for r0, r1 in zip(inside, inside[1:]):
        p = _make_pair(sess, r0, r1)
        if p is not None:
            out.append(p)
    return out


def horizon_test_pairs(pool: Pool, fold: Fold) -> List[Any]:
    return [p for p in pool.pairs if p.fold == fold.ident and fold.start_ms <= p.target_ms <= fold.end_ms]


def fold_data(pool: Pool, fold_index: int) -> Dict[str, Any]:
    if fold_index not in pool._fold_data:
        fold = pool.folds[fold_index]
        hz: Dict[int, List[Any]] = {h: [] for h in HORIZONS_S}
        for p in horizon_test_pairs(pool, fold):
            hz[p.horizon_s].append(p)
        pool._fold_data[fold_index] = {"free_run": free_run_pairs(pool, fold), "one_step": one_step_pairs(pool, fold), "horizon": hz}
    return pool._fold_data[fold_index]


def score_with(pool: Pool, predictor: Callable[[Any], float], fold_index: int) -> Dict[str, Any]:
    data = fold_data(pool, fold_index)

    def obs(pairs: Sequence[Any]) -> List[Tuple[float, float]]:
        return [(predictor(p) - p.t_target, p.t_target) for p in pairs]

    return {"free_run": obs(data["free_run"]), "one_step": obs(data["one_step"]),
            "horizon": {h: obs(data["horizon"][h]) for h in HORIZONS_S}}


def score_fold(pool: Pool, cand: str, cfit: CandFit, fold_index: int) -> Dict[str, Any]:
    return score_with(pool, lambda p: predict(cand, cfit.params, p, pool), fold_index)


def block(scores: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    fr = [o for s in scores for o in s["free_run"]]
    one = [o for s in scores for o in s["one_step"]]
    hz = {h: [o for s in scores for o in s["horizon"][h]] for h in HORIZONS_S}
    allhz = [o for h in HORIZONS_S for o in hz[h]]
    return {"free_run": E.summarise(fr), "one_step": E.summarise(one),
            "horizon_pairs": {"pooled": E.summarise(allhz), "per_horizon": {str(h): E.summarise(hz[h]) for h in HORIZONS_S}}}


def aggregate(pool: Pool, scores: Dict[int, Dict[str, Any]], params: Optional[Dict[int, Dict[str, Any]]] = None) -> Dict[str, Any]:
    order = sorted(scores)
    out: Dict[str, Any] = {"pooled": block([scores[i] for i in order])}
    out["per_session"] = {ident: block([scores[i] for i in order if pool.folds[i].ident == ident]) for ident in pool.sessions}
    kinds = sorted({pool.folds[i].kind for i in order})
    out["per_kind"] = {kind: block([scores[i] for i in order if pool.folds[i].kind == kind]) for kind in kinds}
    rows = []
    for i in order:
        f = pool.folds[i]
        sc = scores[i]
        row = {"session": f.ident, "name": f.name, "kind": f.kind, "level": f.level, "start_ms": f.start_ms, "end_ms": f.end_ms,
               "extrapolation_fold": f.name in EXTRAPOLATION_FOLDS, "free_run": E.summarise(sc["free_run"]),
               "one_step": E.summarise(sc["one_step"])}
        if params is not None:
            row["params"] = params[i]
        rows.append(row)
    out["per_phase"] = rows
    return out


# ----------------------------------------------------------------------------------------------------------------------
# The memory-term rule (design section 8) and the selection rule (design section 7)
# ----------------------------------------------------------------------------------------------------------------------
def _r(x: float) -> float:
    return round(x, ROUND_PLACES)


def memory_rule(inp: Dict[str, Any]) -> Dict[str, Any]:
    c1, c2 = inp["c1"], inp["c2"]
    checks: Dict[str, Any] = {}
    gain = c1["pooled"] - c2["pooled"]
    checks["M1"] = {"passed": _r(gain) > MARGIN_C, "value": gain, "threshold": MARGIN_C, "text": "pooled LOPO free-run RMSE gain over C1 > 0.54 C"}
    per = {s: c1["per_session"][s] - c2["per_session"][s] for s in c1["per_session"]}
    checks["M2"] = {"passed": all(_r(v) >= HALF_STEP_C for v in per.values()) and len(per) > 0, "value": per, "threshold": HALF_STEP_C,
                    "text": "gain at least 0.27 C in each session"}
    a69 = (c1["above_69"], c2["above_69"])
    checks["M3"] = {"passed": a69[0] is None or a69[1] is None or _r(a69[1]) <= _r(a69[0]), "value": {"c1": a69[0], "c2": a69[1]},
                    "threshold": 0.0, "text": "RMSE above 69 C of C2 not higher than C1's"}
    loso = {s: (c1["loso"][s], c2["loso"][s]) for s in c1["loso"]}
    checks["M4"] = {"passed": len(loso) > 0 and all(_r(v[1]) <= _r(v[0]) for v in loso.values()), "value": loso, "threshold": 0.0,
                    "text": "C2 not worse than C1 in each leave-one-session-out direction"}
    cs, bs = inp["c_values"], inp["b_values"]
    expected = inp.get("n_fits_expected", 45)                 # the full fit plus the 44 leave-one-phase-out fits
    m5 = len(cs) == expected and len(bs) == expected and all(c is not None and b is not None and c > 0.0 and _r(c) <= _r(b) for c, b in zip(cs, bs))
    cs_real = [c for c in cs if c is not None]
    checks["M5"] = {"passed": m5, "value": {"n_fits": len(cs), "c_min": min(cs_real) if cs_real else None, "c_max": max(cs_real) if cs_real else None},
                    "threshold": "0 < c <= b in all %d fits" % expected, "text": "sign and size of c in the full fit and all leave-one-phase-out fits"}
    nbr = c1["nbr"] - c2["nbr"]
    checks["M6"] = {"passed": _r(nbr) > MARGIN_C, "value": nbr, "threshold": MARGIN_C, "text": "M1 also under leave-neighbours-out"}
    passed = all(c["passed"] for c in checks.values())
    return {"passed": passed, "checks": checks, "statement": "memory rule passed" if passed else "memory effect not identified"}


def eligible(cand: str, meta: Dict[str, Any], memory: Optional[Dict[str, Any]]) -> bool:
    if not meta["usable_all"] or meta["edge"] or meta["degenerate"]:
        return False
    if cand == "C2":
        return bool(memory and memory.get("passed"))
    return True


def select(rows: Dict[str, Dict[str, Any]], v0: Dict[str, Any]) -> Dict[str, Any]:
    elig = [c for c in CAND_IDS if c in rows and rows[c]["eligible"]]
    if not elig:
        return {"winner": None, "adopted": False, "outcome": NO_ADOPT, "eligible": [], "best_p_free": None, "acceptance": {},
                "reason": "no eligible candidate"}
    best = min(rows[c]["p_free"] for c in elig)
    winner = next(c for c in CAND_IDS if c in elig and _r(rows[c]["p_free"] - best) <= MARGIN_C)
    w = rows[winner]
    a = {"passed": _r(v0["p_free"] - w["p_free"]) > MARGIN_C, "value": v0["p_free"] - w["p_free"], "threshold": MARGIN_C}
    if w["above_69"] is None or v0["above_69"] is None:
        b = {"passed": True, "value": None, "threshold": 0.0, "note": "not assessable: no scored target above 69.0 C"}
    else:
        b = {"passed": _r(w["above_69"]) <= _r(v0["above_69"]), "value": w["above_69"] - v0["above_69"], "threshold": 0.0, "note": ""}
    c_rows = {s: {"passed": _r(w["loso"][s] - v0["loso"][s]) <= MARGIN_C, "value": w["loso"][s] - v0["loso"][s], "threshold": MARGIN_C}
              for s in v0["loso"]}
    c = {"passed": all(r["passed"] for r in c_rows.values()), "per_session": c_rows}
    adopted = a["passed"] and b["passed"] and c["passed"]
    return {"winner": winner, "adopted": adopted, "eligible": elig, "best_p_free": best,
            "outcome": ("adopted: %s is recommended as the v1 candidate" % winner) if adopted else NO_ADOPT,
            "acceptance": {"a_p_free": a, "b_above_69": b, "c_loso": c},
            "reason": "" if adopted else "the winner %s does not meet the acceptance conditions of design section 7 step 4" % winner}


# ----------------------------------------------------------------------------------------------------------------------
# The cross-validation run and the report
# ----------------------------------------------------------------------------------------------------------------------
def sha256_lf(path: Any) -> str:
    return hashlib.sha256(Path(path).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def _param_ranges(fits: Sequence[CandFit]) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for key in sorted({k for f in fits if f.usable for k in f.params}):
        vals = [f.params[key] for f in fits if f.usable and key in f.params]
        out[key] = {"min": min(vals), "max": max(vals)}
    return out


def _fit_json(cfit: CandFit, with_grid: bool, pts: Optional[Sequence[GridPoint]] = None) -> Dict[str, Any]:
    d = {"usable": cfit.usable, "params": cfit.params, "sse": cfit.sse, "n_pairs": cfit.n, "dropped_at_zero": list(cfit.dropped),
         "degenerate": cfit.degenerate, "edge": cfit.edge, "reason": cfit.reason, "identifiability": cfit.identifiability}
    if with_grid and pts is not None:
        d["sse_by_grid_point"] = [{"grid": g._asdict(), "sse": s} for g, s in zip(pts, cfit.grid_sse)]
    return d


def run_cv(pool: Pool, model: Any, cands: Sequence[str] = CAND_IDS, log: Optional[Callable[[str], None]] = None) -> Dict[str, Any]:
    say = log or (lambda _m: None)
    exc: Dict[str, Sequence[int]] = {"full": []}
    for f in pool.folds:
        exc["lopo:%d" % f.index] = excluded_indices(pool, f, False)
        exc["nbr:%d" % f.index] = excluded_indices(pool, f, True)
    for ident in pool.sessions:
        exc["loso:%s" % ident] = [i for i, p in enumerate(pool.pairs) if p.fold == ident]
    cv: Dict[str, Any] = {}
    fits: Dict[str, Any] = {}
    n_idx = range(len(pool.folds))
    for cand in cands:
        say("fitting %s over %d scenarios" % (cand, len(exc)))
        res = fit_scenarios(pool, cand, exc)
        full = res["full"]
        lopo_fits = [res["lopo:%d" % i] for i in n_idx]
        usable_all = full.usable and all(f.usable for f in lopo_fits)
        pts = grid_points(cand)
        fits[cand] = {**_fit_json(full, True, pts), "usable_all": usable_all, "param_ranges_lopo": _param_ranges(lopo_fits),
                      "lopo_params": [f.params for f in lopo_fits]}
        if not usable_all:
            cv[cand] = {"unusable": True}
            continue
        lopo_scores = {i: score_fold(pool, cand, res["lopo:%d" % i], i) for i in n_idx}
        nbr_scores = {i: score_fold(pool, cand, res["nbr:%d" % i], i) for i in n_idx}
        loso: Dict[str, Any] = {}
        for ident in pool.sessions:
            ls = res["loso:%s" % ident]
            idxs = [f.index for f in pool.folds if f.ident == ident]
            sc = {i: score_fold(pool, cand, ls, i) for i in idxs} if ls.usable else {}
            loso[ident] = {**(block(list(sc.values())) if sc else {}), "fit": _fit_json(ls, False)}
        cv[cand] = {"lopo": aggregate(pool, lopo_scores, {i: dict(res["lopo:%d" % i].params, dropped_at_zero=list(res["lopo:%d" % i].dropped)) for i in n_idx}),
                    "neighbours_out": {k: v for k, v in aggregate(pool, nbr_scores).items() if k in ("pooled", "per_session")},
                    "loso": loso}
    refs: Dict[str, Callable[[Any], float]] = {"hold_last": hold_last, "v0_frozen": lambda p: S.predict_v0(model, p)}
    for name, predictor in refs.items():
        scores = {i: score_with(pool, predictor, i) for i in n_idx}
        agg = aggregate(pool, scores)
        cv[name] = {"lopo": agg, "neighbours_out": {k: agg[k] for k in ("pooled", "per_session")},
                    "loso": {ident: agg["per_session"][ident] for ident in pool.sessions}}
    return {"cv": cv, "fits": fits}


def _loso_rmse(cv_c: Dict[str, Any]) -> Dict[str, Optional[float]]:
    return {ident: v.get("free_run", {}).get("rmse") for ident, v in cv_c["loso"].items()}


def build_report(pool: Pool, model: Any, result: Dict[str, Any], design_path: Path, v0_path: Path, specs: Sequence[Any],
                 runs_dir: Path, cands: Sequence[str]) -> Dict[str, Any]:
    cv, fits = result["cv"], result["fits"]
    idle_n = len(pool.folds)
    meta = {}
    for c in cands:
        f = fits[c]
        meta[c] = {"usable_all": f["usable_all"], "edge": f["edge"], "degenerate": f["degenerate"]}
    memory = None
    if "C1" in cands and "C2" in cands and cv["C1"].get("lopo") and cv["C2"].get("lopo"):
        def pick(c: str) -> Dict[str, Any]:
            lo = cv[c]["lopo"]
            return {"pooled": lo["pooled"]["free_run"]["rmse"], "per_session": {s: lo["per_session"][s]["free_run"]["rmse"] for s in pool.sessions},
                    "above_69": lo["pooled"]["free_run"]["above_69"]["rmse"], "loso": _loso_rmse(cv[c]),
                    "nbr": cv[c]["neighbours_out"]["pooled"]["free_run"]["rmse"]}
        inp = {"c1": pick("C1"), "c2": pick("C2"),
               "c_values": [fits["C2"]["params"].get("c")] + [p.get("c") for p in fits["C2"]["lopo_params"]],
               "b_values": [fits["C2"]["params"].get("b")] + [p.get("b") for p in fits["C2"]["lopo_params"]],
               "n_fits_expected": len(pool.folds) + 1}
        memory = memory_rule(inp)
    rows = {}
    eligibility = {}
    for c in cands:
        ok = eligible(c, meta[c], memory if c == "C2" else None)
        eligibility[c] = dict(meta[c], eligible=ok)
        if cv[c].get("lopo"):
            lo = cv[c]["lopo"]
            rows[c] = {"p_free": lo["pooled"]["free_run"]["rmse"], "above_69": lo["pooled"]["free_run"]["above_69"]["rmse"],
                       "eligible": ok, "loso": _loso_rmse(cv[c])}
    v0lo = cv["v0_frozen"]["lopo"]
    v0 = {"p_free": v0lo["pooled"]["free_run"]["rmse"], "above_69": v0lo["pooled"]["free_run"]["above_69"]["rmse"],
          "loso": {s: v0lo["per_session"][s]["free_run"]["rmse"] for s in pool.sessions}}
    selection = select(rows, v0)
    inputs = {s.ident: {"receiver": s.receiver, "receiver_sha256": s.receiver_sha256, "phase_log": s.phase_log, "phase_log_sha256": s.phase_log_sha256}
              for s in specs}
    return {"status": STATUS_TEXT,
            "run_declaration": "Output of the run of this tool on the real pool; a re-run is allowed only after a bug is shown by a new failing test (design section 10).",
            "design_note": {"path": DESIGN_NOTE, "sha256_lf": sha256_lf(design_path), "expected_sha256_lf": DESIGN_SHA256_LF},
            "v0": {"path": "notes/PI_MODEL_V0_FROZEN_2026-11-08.json", "sha256": E.sha256_file(v0_path), "a": model.a, "b": model.b, "tau_s": model.tau},
            "tools": {"fit_tool": "scripts/fit_pi_temp_model_v1.py", "fit_tool_sha256": E.sha256_file(__file__),
                      "eval_tool": EVAL_TOOL, "eval_tool_sha256": E.sha256_file(ROOT / EVAL_TOOL),
                      "formula_fit_tool_sha256": E.sha256_file(ROOT / S.FIT_TOOL)},
            "inputs": inputs,
            "pool": {"folds": idle_n, "pairs": len(pool.pairs), "pairs_by_session": {i: sum(1 for p in pool.pairs if p.fold == i) for i in pool.sessions},
                     "skipped": pool.skipped, "mem_median_pct": pool.mem_median, "horizons_s": list(HORIZONS_S)},
            "interpretations": [{"design_section": s, "reading": t} for s, t in INTERPRETATIONS],
            "constants": {"margin_c": MARGIN_C, "half_step_c": HALF_STEP_C, "knots": list(KNOTS), "tau_grid_s": list(TAU_GRID_S),
                          "c4_fast_max_s": FAST_MAX_S, "c4_slow_min_s": SLOW_MIN_S, "c4_ratio": TAU_RATIO, "above_c": ABOVE_C},
            "fits": {c: {k: v for k, v in fits[c].items() if k != "lopo_params"} for c in cands},
            "lopo_params": {c: fits[c]["lopo_params"] for c in cands},
            "cv": cv, "eligibility": eligibility, "memory_rule": memory, "selection": selection, "outcome": selection["outcome"]}


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="Fit and cross-validate the candidate Pi temperature models v1 (read-only on the data; writes one new JSON).")
    ap.add_argument("--runs-dir", default=str(ROOT / "notes" / "_pi_runs"))
    ap.add_argument("--model", default=str(ROOT / E.V0_FILE))
    ap.add_argument("--design", default=str(ROOT / DESIGN_NOTE))
    ap.add_argument("--progress", action="store_true", help="print progress lines to stderr")
    ap.add_argument("--out", required=True, help="JSON file to create (never inside notes/_pi_runs or notes/_formula; never overwritten)")
    return ap


def main(argv: Optional[Sequence[str]] = None, *, registry: Optional[Sequence[Any]] = None) -> int:
    args = build_parser().parse_args(argv)
    specs = list(POOL_SPECS if registry is None else registry)
    out = E._check_out(args.out)
    design = Path(args.design)
    digest = sha256_lf(design)
    if digest != DESIGN_SHA256_LF:
        raise InputError("design note %s: sha256 (LF) %s is not the pre-registered %s" % (design.name, digest, DESIGN_SHA256_LF))
    model = E.load_v0(args.model)
    pool = load_pool(args.runs_dir, specs)
    result = run_cv(pool, model, CAND_IDS, log=(lambda m: sys.stderr.write(m + "\n")) if args.progress else None)
    report = build_report(pool, model, result, design, Path(args.model), specs, Path(args.runs_dir), CAND_IDS)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "x", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(report, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
