#!/usr/bin/env python3
"""
EXPLORATORY fit of the Pi's CPU temperature on its CPU and memory load, for the 30 Oct run-1 data. Standard library only.
No network, no subprocess. Implements notes/PI_FORMULA_RULES_2026-11-07.md (cited as "rules section N") and nothing else.

    python -I -B scripts/fit_pi_thermal_formula.py --receiver notes/_pi_runs/receiver_<UTC>.jsonl \
        --stimulus notes/_pi_runs/stimulus_<name>.jsonl [--out notes/_formula/fit_run1_2026-11-07.json] [--anchors-only]

STATUS: EXPLORATORY. The data was already analysed in earlier notes, so a fit on it is not a blind test and validates
nothing. The models see the load that was actually applied after the origin, hold-last does not: this is a what-if with
known load, not a forecast.

WRITES. Nothing, except the optional --out file, created with open(path, "x") (an existing file is refused) and never
under a directory called _pi_runs. Inputs are opened for reading only. --anchors-only writes nothing.

EXIT CODES. 0 done; 1 an anchor did not reproduce (stopped before any model); 2 bad input or bad --out; 3 the rules note
is not the frozen one.

IMPORTS read-only from the repository: scripts/backtest_pi_prediction.py (its log reader and its hold-last scoring, used
by anchor Z2). The predictor of the twin is not used.

MODEL (rules sections 5 and 6). For a pair (origin, target) a known piecewise-constant load, first-order response:
    y = T_target - T_origin * exp(-h/tau) = a*W + b*Icpu + d*Imem,   W = 1 - exp(-h/tau)
with Icpu / Imem the exact exponentially weighted integrals of the held load over [origin, target]. For each tau of the
16-value grid the coefficients are the ordinary least squares solution; the tau with the smallest training SSE is kept.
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
from typing import Any, Callable, Dict, List, Mapping, NamedTuple, Optional, Sequence, Tuple

ROOT = Path(__file__).resolve().parents[1]

# --------------------------------------------------------------------------
# The rules, as constants. Do not change them to fit data.
# --------------------------------------------------------------------------
RULES_NOTE = "notes/PI_FORMULA_RULES_2026-11-07.md"
RULES_NOTE_SHA256 = "589afb8c2da073d443b7ce16807dd5537cb3a88cfe305a1edf5238901181c5b8"
BACKTEST_FILE = "scripts/backtest_pi_prediction.py"
BACKTEST_SHA256_PREFIX = "149dcc7bd6ebc821"
HEADLINE = "cpu_temperature_c"
CPU_FEATURE = "cpu_utilization"
MEM_FEATURE = "memory_utilization"
TAU_GRID_S = (10, 15, 20, 30, 45, 60, 90, 120, 180, 240, 360, 480, 720, 1080, 1620, 2400)   # rules section 5 (= Method C)
HORIZONS_S = (15, 30, 60, 120, 240, 300)                                                       # rules section 4
TARGET_TOLERANCE_MS = 1500                                                                     # rules section 4, inclusive
MARGIN_C = 0.54                                                                                # rules section 6, strictly exceeded
ROUND_PLACES = 9                                                                               # float fuzz guard for margin tests
SINGULAR_REL_TOL = 1e-10                                                                       # rules section 5
OBSERVED_MAX_C = 70.908
NEVER_REACHED_C = 75.0
FOLD_NAMES = ("R1", "R2")
DIRECTIONS = (("R1->R2", "R1", "R2"), ("R2->R1", "R2", "R1"))
VERDICT_BETTER = "better than hold-last"
VERDICT_NONE = "no difference claimed"
MEMORY_NOT_IDENTIFIED = "memory effect not identified"
STATUS_TEXT = ("EXPLORATORY. The 30 Oct run-1 data was already analysed in earlier notes, so a fit on it is not a blind "
               "test and validates nothing. A real out-of-sample test needs data collected after the formula is frozen.")
EXTRAPOLATION_DISCLOSURE = ("EXTRAPOLATION: the highest temperature in the data is 70.908 C and nothing reached 75.0 C, "
                            "so any statement about 75 C is an extrapolation beyond the observed range.")

# Rules section 10. The rests are named rest_<previous hold>.
_PHASE_NAMES = ["idle_start"]
for _rep in (1, 2):
    for _lvl in (25, 50, 75, 100):
        _PHASE_NAMES += ["cpu%d_r%d" % (_lvl, _rep), "rest_cpu%d_r%d" % (_lvl, _rep)]
    for _mib in (100, 200, 300):
        _PHASE_NAMES += ["mem%d_r%d" % (_mib, _rep), "rest_mem%d_r%d" % (_mib, _rep)]
ANCHORS: Dict[str, Any] = {
    "z1": {"n": 762, "span_s": 2283.001, "min": 47.774, "max": 70.908, "first": 48.312, "last": 50.464},
    "z2": {"0-15": (0.7494, 3064), "15-30": (1.4899, 3754), "30-60": (2.2915, 7409), "60-120": (3.2170, 14431),
           "120-240": (4.9160, 28215)},
    "z3": {"expected": {25: 25.0, 50: 49.5, 75: 74.1, 100: 98.5}, "tolerance": 3.0},
    "z4": {300: 662, 120: 722, 240: 682},
    "z5": {"names": _PHASE_NAMES, "kinds": {"cpu": 8, "mem": 6, "idle": 15}},
}


class InputError(Exception):
    """An input file or argument is not acceptable. The message names the file and, where there is one, the line."""


class Reading(NamedTuple):
    t_ms: int          # Pi clock: measurements[feature].measured_at_ms
    value: float


class Phase(NamedTuple):
    index: int
    name: str
    kind: str
    level: Any
    start_ms: int
    end_ms: int


class Data(NamedTuple):
    bt_run: Any                    # the backtest tool's Run (used by anchor Z2)
    temp: List[Reading]
    cpu: List[Reading]
    mem: List[Reading]
    phases: List[Phase]
    stim_start_ms: Optional[int]
    stim_end_ms: int


# --------------------------------------------------------------------------
# Reading the inputs
# --------------------------------------------------------------------------
def sha256_file(path: Any) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


_BACKTEST: Any = None


def backtest_module() -> Any:
    """The committed backtest tool, imported by path and used as it is (read-only)."""
    global _BACKTEST
    if _BACKTEST is None:
        spec = importlib.util.spec_from_file_location("backtest_pi_prediction_for_formula", ROOT / BACKTEST_FILE)
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        _BACKTEST = module
    return _BACKTEST


def _reject_constant(name: str) -> Any:
    raise ValueError("non-finite constant %s" % name)


def _is_int(x: Any) -> bool:
    return isinstance(x, int) and not isinstance(x, bool)


def _read_jsonl(path: Any, label: str) -> List[Tuple[int, Dict[str, Any]]]:
    name = Path(path).name
    out: List[Tuple[int, Dict[str, Any]]] = []
    try:
        with open(path, "rb") as fh:
            raw = fh.read()
    except OSError as exc:
        raise InputError("%s %s: cannot be read (%s)" % (label, name, type(exc).__name__))
    for number, line in enumerate(raw.split(b"\n"), 1):
        line = line.strip()
        if not line:
            continue
        try:
            rec = json.loads(line.decode("utf-8"), parse_constant=_reject_constant)
        except (UnicodeDecodeError, ValueError) as exc:
            raise InputError("%s %s line %d: not a JSON record (%s)" % (label, name, number, type(exc).__name__))
        if not isinstance(rec, dict):
            raise InputError("%s %s line %d: not a JSON object" % (label, name, number))
        out.append((number, rec))
    return out


def load_stimulus(path: Any) -> Tuple[List[Phase], Optional[int], int]:
    """(phases in file order, t_epoch_ms of the start record or None, t_epoch_ms of the end record)."""
    name = Path(path).name
    starts: Dict[str, Dict[str, Any]] = {}
    ends: Dict[str, int] = {}
    order: List[str] = []
    start_ms: Optional[int] = None
    end_ms: Optional[int] = None
    for number, rec in _read_jsonl(path, "stimulus log"):
        where = "stimulus log %s line %d" % (name, number)
        kind = rec.get("type")
        if kind in ("phase_start", "phase_end", "end", "start"):
            if kind != "start" or "t_epoch_ms" in rec:
                if not _is_int(rec.get("t_epoch_ms")):
                    raise InputError("%s: 't_epoch_ms' is missing or not an integer" % where)
        if kind in ("phase_start", "phase_end"):
            phase_name = rec.get("name")
            if not isinstance(phase_name, str):
                raise InputError("%s: 'name' is missing or not a string" % where)
            if kind == "phase_start":
                if phase_name in starts:
                    raise InputError("%s: phase %s starts twice" % (where, phase_name))
                starts[phase_name] = rec
                order.append(phase_name)
            else:
                if phase_name in ends:
                    raise InputError("%s: phase %s ends twice" % (where, phase_name))
                ends[phase_name] = rec["t_epoch_ms"]
        elif kind == "end":
            if end_ms is not None:
                raise InputError("%s: a second end record" % where)
            end_ms = rec["t_epoch_ms"]
        elif kind == "start":
            start_ms = rec.get("t_epoch_ms") if _is_int(rec.get("t_epoch_ms")) else None
    if end_ms is None:
        raise InputError("stimulus log %s: no end record" % name)
    if not order:
        raise InputError("stimulus log %s: no phase_start record" % name)
    phases: List[Phase] = []
    for index, phase_name in enumerate(order):
        if phase_name not in ends:
            raise InputError("stimulus log %s: phase %s has no phase_end" % (name, phase_name))
        rec = starts[phase_name]
        phases.append(Phase(index, phase_name, str(rec.get("kind")), rec.get("level"), rec["t_epoch_ms"], ends[phase_name]))
    return phases, start_ms, end_ms


def load_data(receiver_path: Any, stimulus_path: Any) -> Data:
    bt = backtest_module()
    try:
        run = bt.load_run(receiver_path)
    except (bt.InputError, OSError) as exc:
        raise InputError("receiver log: %s" % exc)
    series = run.series

    def conv(feature: str) -> List[Reading]:
        return [Reading(r.t_ms, r.value) for r in series[feature]]

    temp = conv(HEADLINE)
    if not temp:
        raise InputError("receiver log: no real %s reading" % HEADLINE)
    phases, start_ms, end_ms = load_stimulus(stimulus_path)
    return Data(run, temp, conv(CPU_FEATURE), conv(MEM_FEATURE), phases, start_ms, end_ms)


def fold_spans(data: Data) -> Dict[str, Tuple[int, int]]:
    """Rules section 3. R1 = [start of cpu25_r1, end of rest_mem300_r1]; R2 = [start of cpu25_r2, stimulus end record]."""
    by_name = {p.name: p for p in data.phases}
    for needed in ("cpu25_r1", "rest_mem300_r1", "cpu25_r2"):
        if needed not in by_name:
            raise InputError("stimulus log: no phase named %s" % needed)
    r1 = (by_name["cpu25_r1"].start_ms, by_name["rest_mem300_r1"].end_ms)
    r2 = (by_name["cpu25_r2"].start_ms, data.stim_end_ms)
    if not (r1[0] < r1[1] < r2[0] < r2[1]):
        raise InputError("stimulus log: the folds R1 %s and R2 %s are not two ordered, separate spans" % (r1, r2))
    return {"R1": r1, "R2": r2}


# --------------------------------------------------------------------------
# The held load and its exponentially weighted integral
# --------------------------------------------------------------------------
class LoadSeries:
    """Piecewise-constant load: L(t) = value of the latest reading with measured_at_ms <= t (rules section 2)."""

    def __init__(self, readings: Sequence[Reading]) -> None:
        self.t = [r.t_ms for r in readings]
        self.v = [r.value for r in readings]

    def at(self, t_ms: int) -> Optional[float]:
        i = bisect.bisect_right(self.t, t_ms) - 1
        return None if i < 0 else self.v[i]

    def segments(self, t0_ms: int, t1_ms: int) -> Optional[List[Tuple[float, float, float]]]:
        """[(s0, s1, value)] in seconds after t0 covering [t0, t1]; None if the load is undefined at t0."""
        i = bisect.bisect_right(self.t, t0_ms) - 1
        if i < 0:
            return None
        segs: List[Tuple[float, float, float]] = []
        s0 = 0.0
        value = self.v[i]
        j = i + 1
        while j < len(self.t) and self.t[j] < t1_ms:
            s1 = (self.t[j] - t0_ms) / 1000.0
            segs.append((s0, s1, value))
            s0 = s1
            value = self.v[j]
            j += 1
        segs.append((s0, (t1_ms - t0_ms) / 1000.0, value))
        return segs


def weighted_integral(segs: Sequence[Tuple[float, float, float]], tau: float) -> float:
    """(1/tau) * integral over [0, h] of exp(-(h-s)/tau) * load(s) ds, exact for piecewise-constant load; h = segs[-1][1]."""
    h = segs[-1][1]
    inv = 1.0 / tau
    previous = math.exp((segs[0][0] - h) * inv)
    total = 0.0                      # every term is >= 0 (loads are >= 0, the weights increase), so a plain sum loses nothing
    for _, s1, value in segs:
        current = math.exp((s1 - h) * inv)
        total += value * (current - previous)
        previous = current
    return total


# --------------------------------------------------------------------------
# Pairs (rules section 4)
# --------------------------------------------------------------------------
class Pair:
    __slots__ = ("fold", "horizon_s", "origin_ms", "target_ms", "dt_s", "t_origin", "t_target", "cpu_segs", "mem_segs", "_feat")

    def __init__(self, fold: str, horizon_s: int, origin_ms: int, target_ms: int, dt_s: float, t_origin: float,
                 t_target: float, cpu_segs: Sequence[Tuple[float, float, float]], mem_segs: Sequence[Tuple[float, float, float]]) -> None:
        self.fold = fold
        self.horizon_s = horizon_s
        self.origin_ms = origin_ms
        self.target_ms = target_ms
        self.dt_s = dt_s
        self.t_origin = t_origin
        self.t_target = t_target
        self.cpu_segs = cpu_segs
        self.mem_segs = mem_segs
        self._feat: Dict[float, Tuple[float, float, float]] = {}

    def features(self, tau: float) -> Tuple[float, float, float]:
        """(W, Icpu, Imem) for this pair at tau, computed once."""
        got = self._feat.get(tau)
        if got is None:
            got = (-math.expm1(-self.dt_s / tau), weighted_integral(self.cpu_segs, tau), weighted_integral(self.mem_segs, tau))
            self._feat[tau] = got
        return got


def nearest_index(times: Sequence[int], target_ms: int, tol_ms: int) -> Optional[int]:
    """Index of the reading nearest to target_ms within +/- tol_ms (inclusive); equally near readings: the earlier one."""
    i = bisect.bisect_left(times, target_ms)
    candidates: List[Tuple[int, int]] = []
    if i < len(times):
        candidates.append((times[i] - target_ms, i))
    if i > 0:
        candidates.append((target_ms - times[i - 1], i - 1))
    if not candidates:
        return None
    distance, index = min(candidates)
    return index if distance <= tol_ms else None


def build_pairs(temp: Sequence[Reading], cpu: LoadSeries, mem: LoadSeries, span: Tuple[int, int],
                horizons: Sequence[int] = HORIZONS_S, tol_ms: int = TARGET_TOLERANCE_MS,
                fold: str = "") -> Tuple[List[Pair], Dict[str, int]]:
    """Every reading inside span is an origin; for each horizon the target is the nearest reading to origin + h within
    tol_ms. A pair is kept only if its origin AND its target lie inside the closed span and the load is defined at the
    origin. Returns (pairs, skipped counts)."""
    times = [r.t_ms for r in temp]
    skipped = {"no_target": 0, "target_outside_fold": 0, "no_load": 0}
    pairs: List[Pair] = []
    lo, hi = span
    for r in temp:
        if not (lo <= r.t_ms <= hi):
            continue
        for h in horizons:
            index = nearest_index(times, r.t_ms + h * 1000, tol_ms)
            if index is None or times[index] <= r.t_ms:
                skipped["no_target"] += 1
                continue
            target = temp[index]
            if not (lo <= target.t_ms <= hi):
                skipped["target_outside_fold"] += 1
                continue
            cpu_segs = cpu.segments(r.t_ms, target.t_ms)
            mem_segs = mem.segments(r.t_ms, target.t_ms)
            if cpu_segs is None or mem_segs is None:
                skipped["no_load"] += 1
                continue
            pairs.append(Pair(fold, h, r.t_ms, target.t_ms, (target.t_ms - r.t_ms) / 1000.0, r.value, target.value, cpu_segs, mem_segs))
    return pairs, skipped


# --------------------------------------------------------------------------
# Least squares and the fit (rules section 5)
# --------------------------------------------------------------------------
def ols(rows: Sequence[Sequence[float]], ys: Sequence[float]) -> Optional[List[float]]:
    """Ordinary least squares by the normal equations and Gauss elimination with partial pivoting. None if a pivot is
    not above SINGULAR_REL_TOL times the largest entry of the normal matrix, or the solution is not finite."""
    k = len(rows[0])
    a = [[0.0] * (k + 1) for _ in range(k)]
    for x, y in zip(rows, ys):
        for i in range(k):
            xi = x[i]
            for j in range(i, k):
                a[i][j] += xi * x[j]
            a[i][k] += xi * y
    for i in range(k):
        for j in range(i):
            a[i][j] = a[j][i]
    scale = max(abs(a[i][j]) for i in range(k) for j in range(k))
    if scale == 0.0:
        return None
    tol = SINGULAR_REL_TOL * scale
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


class Fit(NamedTuple):
    usable: bool
    a: Optional[float]
    b: Optional[float]
    d: Optional[float]
    tau: Optional[float]
    sse: Optional[float]
    n_pairs: int
    edge: Optional[str]                              # "first" or "last" if tau is the first or last value of the grid
    sse_by_tau: Dict[int, Optional[float]]           # None where the normal matrix was singular
    solutions_by_tau: Dict[int, Tuple[float, float, float]]
    reason: str                                      # why the model is not fitted; empty when it is
    with_mem: bool


def fit_model(pairs: Sequence[Pair], with_mem: bool) -> Fit:
    """M1 (with_mem False: a, b, tau) or M2 (a, b, d, tau) by least squares at each tau of the grid; smallest SSE wins,
    ties go to the smaller tau."""
    k = 3 if with_mem else 2
    n = len(pairs)
    sse_by_tau: Dict[int, Optional[float]] = {}
    solutions: Dict[int, Tuple[float, float, float]] = {}
    if n < k + 1:
        return Fit(False, None, None, None, None, None, n, None, {t: None for t in TAU_GRID_S}, {}, "fewer than %d pairs (%d)" % (k + 1, n), with_mem)
    best: Optional[Tuple[float, int]] = None
    for tau in TAU_GRID_S:
        rows = []
        ys = []
        for p in pairs:
            w, ic, im = p.features(tau)
            rows.append((w, ic, im) if with_mem else (w, ic))
            ys.append(p.t_target - p.t_origin * math.exp(-p.dt_s / tau))
        sol = ols(rows, ys)
        if sol is None:
            sse_by_tau[tau] = None
            continue
        sse = math.fsum((y - sum(c * x for c, x in zip(sol, row))) ** 2 for row, y in zip(rows, ys))
        sse_by_tau[tau] = sse
        solutions[tau] = (sol[0], sol[1], sol[2] if with_mem else 0.0)
        if best is None or sse < best[0]:
            best = (sse, tau)
    if best is None:
        return Fit(False, None, None, None, None, None, n, None, sse_by_tau, solutions, "singular normal matrix at every tau", with_mem)
    sse, tau = best
    a, b, d = solutions[tau]
    edge = "first" if tau == TAU_GRID_S[0] else "last" if tau == TAU_GRID_S[-1] else None
    return Fit(True, a, b, d, float(tau), sse, n, edge, sse_by_tau, solutions, "", with_mem)


def predict_pair(fit: Fit, pair: Pair) -> float:
    w, ic, im = pair.features(fit.tau)
    return pair.t_origin * math.exp(-pair.dt_s / fit.tau) + fit.a * w + fit.b * ic + fit.d * im


def fit_dict(fit: Fit) -> Dict[str, Any]:
    return {"usable": fit.usable, "a": fit.a, "b": fit.b, "d": fit.d, "tau": fit.tau, "sse": fit.sse, "n_pairs": fit.n_pairs,
            "edge": fit.edge, "with_mem": fit.with_mem, "reason": fit.reason,
            "anomalous_b": bool(fit.usable and fit.b is not None and fit.b < 0.0),
            "sse_by_tau": dict(fit.sse_by_tau), "solutions_by_tau": {t: list(s) for t, s in fit.solutions_by_tau.items()}}


# --------------------------------------------------------------------------
# Scoring, verdicts, gate, identifiability (rules sections 6 to 8)
# --------------------------------------------------------------------------
def horizon_metrics(pairs: Sequence[Pair], predict: Callable[[Pair], float]) -> Dict[int, Dict[str, Any]]:
    """{horizon: {n, mae, bias}} with bias = mean(prediction - actual)."""
    errors: Dict[int, List[float]] = {h: [] for h in HORIZONS_S}
    for p in pairs:
        errors.setdefault(p.horizon_s, []).append(predict(p) - p.t_target)
    out: Dict[int, Dict[str, Any]] = {}
    for h in HORIZONS_S:
        errs = errors.get(h, [])
        out[h] = {"n": len(errs), "mae": math.fsum(abs(e) for e in errs) / len(errs) if errs else None,
                  "bias": math.fsum(errs) / len(errs) if errs else None}
    return out


def gaps_vs_hold_last(base: Mapping[int, Mapping[str, Any]], model: Mapping[int, Mapping[str, Any]]) -> Dict[int, Optional[float]]:
    """gap = MAE(M0) - MAE(model) on the identical pairs; positive means the model is closer than hold-last."""
    out: Dict[int, Optional[float]] = {}
    for h in HORIZONS_S:
        a, b = base[h]["mae"], model[h]["mae"]
        out[h] = None if a is None or b is None else a - b
    return out


def verdict(gaps: Sequence[Optional[float]]) -> str:
    """Better than hold-last only if the gap exceeds MARGIN_C in EVERY direction; otherwise no difference is claimed."""
    for gap in gaps:
        if gap is None or round(gap, ROUND_PLACES) <= MARGIN_C:
            return VERDICT_NONE
    return VERDICT_BETTER


def _sign(x: Optional[float]) -> int:
    return 0 if x is None else (x > 0) - (x < 0)


def memory_gate(d_by_fold: Mapping[str, Optional[float]], maes: Mapping[str, Mapping[str, Mapping[int, Optional[float]]]]) -> Dict[str, Any]:
    """Rules section 7. maes[direction][model][horizon] = held-out MAE. Passes only if the sign of d agrees between the
    R1-fit and the R2-fit AND M2 has a strictly lower MAE than M1 in both directions at a majority of the horizons."""
    s1, s2 = _sign(d_by_fold.get("R1")), _sign(d_by_fold.get("R2"))
    same_sign = s1 != 0 and s1 == s2
    lower = 0
    for h in HORIZONS_S:
        flags = []
        for direction in maes:
            m1, m2 = maes[direction]["M1"].get(h), maes[direction]["M2"].get(h)
            flags.append(m1 is not None and m2 is not None and m2 < m1)
        if flags and all(flags):
            lower += 1
    needed = len(HORIZONS_S) // 2 + 1
    majority = lower >= needed
    passed = same_sign and majority
    return {"passed": passed, "same_sign": same_sign, "majority": majority, "horizons_m2_lower_in_both": lower,
            "horizons_needed": needed, "horizons_total": len(HORIZONS_S),
            "statement": "memory gate passed" if passed else MEMORY_NOT_IDENTIFIED}


def identifiability(fit: Fit, mem_median: Optional[float], with_mem: bool) -> Dict[str, Any]:
    """Rules section 8: the three tau with the smallest SSE and the steady state each implies at 100% CPU (and, for the
    memory model, at the median training memory). Not well identified if they differ by more than MARGIN_C."""
    ranked = sorted((s, t) for t, s in fit.sse_by_tau.items() if s is not None)
    best = [t for _, t in ranked[:3]]
    t_ss = []
    for t in best:
        a, b, d = fit.solutions_by_tau[t]
        t_ss.append(a + b * 100.0 + (d * (mem_median or 0.0) if with_mem else 0.0))
    spread = (max(t_ss) - min(t_ss)) if len(t_ss) >= 2 else 0.0
    flagged = round(spread, ROUND_PLACES) > MARGIN_C
    statement = ("tau and T_ss are not well identified (the three best tau differ by %.3f C in the steady state at 100%% CPU, "
                 "more than %.2f C)" % (spread, MARGIN_C)) if flagged else \
                ("the three best tau agree on the steady state at 100%% CPU within %.2f C" % MARGIN_C)
    return {"best_taus": best, "t_ss_at_100pct_cpu": t_ss, "spread_c": spread, "not_well_identified": flagged,
            "mem_median_pct": mem_median if with_mem else None, "statement": statement}


# --------------------------------------------------------------------------
# The analysis
# --------------------------------------------------------------------------
def analyse(data: Data) -> Dict[str, Any]:
    spans = fold_spans(data)
    cpu, mem = LoadSeries(data.cpu), LoadSeries(data.mem)
    pairs: Dict[str, List[Pair]] = {}
    skipped: Dict[str, Dict[str, int]] = {}
    for name in FOLD_NAMES:
        pairs[name], skipped[name] = build_pairs(data.temp, cpu, mem, spans[name], HORIZONS_S, TARGET_TOLERANCE_MS, name)
    pairs["both"] = pairs["R1"] + pairs["R2"]
    fits: Dict[str, Dict[str, Fit]] = {key: {"M1": fit_model(pairs[key], False), "M2": fit_model(pairs[key], True)} for key in ("R1", "R2", "both")}

    def score(train_key: str, test_pairs: Sequence[Pair]) -> Dict[str, Dict[int, Dict[str, Any]]]:
        base = horizon_metrics(test_pairs, lambda p: p.t_origin)
        out: Dict[str, Dict[int, Dict[str, Any]]] = {"M0": {h: dict(base[h], gap_vs_M0=None) for h in HORIZONS_S}}
        for model in ("M1", "M2"):
            fit = fits[train_key][model]
            if fit.usable:
                metrics = horizon_metrics(test_pairs, lambda p, f=fit: predict_pair(f, p))
                gaps = gaps_vs_hold_last(base, metrics)
                out[model] = {h: dict(metrics[h], gap_vs_M0=gaps[h]) for h in HORIZONS_S}
            else:
                out[model] = {h: {"n": 0, "mae": None, "bias": None, "gap_vs_M0": None} for h in HORIZONS_S}
        return out

    scores: Dict[str, Any] = {}
    for label, train, test in DIRECTIONS:
        scores[label] = score(train, pairs[test])
    scores["REFERENCE_both_in_sample"] = score("both", pairs["both"])

    verdicts = {model: {h: verdict([scores[label][model][h]["gap_vs_M0"] for label, _, _ in DIRECTIONS]) for h in HORIZONS_S}
                for model in ("M1", "M2")}
    maes = {label: {model: {h: scores[label][model][h]["mae"] for h in HORIZONS_S} for model in ("M1", "M2")} for label, _, _ in DIRECTIONS}
    gate = memory_gate({k: (fits[k]["M2"].d if fits[k]["M2"].usable else None) for k in FOLD_NAMES}, maes)

    def fold_memory_median(keys: Sequence[str]) -> Optional[float]:
        values = [r.value for r in data.mem if any(spans[k][0] <= r.t_ms <= spans[k][1] for k in keys)]
        return statistics.median(values) if values else None

    medians = {"R1": fold_memory_median(["R1"]), "R2": fold_memory_median(["R2"]), "both": fold_memory_median(["R1", "R2"])}
    ident: Dict[str, Any] = {}
    for key in ("R1", "R2", "both"):
        ident[key] = {"M1": identifiability(fits[key]["M1"], medians[key], False) if fits[key]["M1"].usable else None,
                      "M2": identifiability(fits[key]["M2"], medians[key], True) if fits[key]["M2"].usable else None}

    anomalies: List[str] = []
    for key in ("R1", "R2", "both"):
        for model in ("M1", "M2"):
            fit = fits[key][model]
            if model == "M2" and not gate["passed"]:
                continue
            if fit.usable and fit.b < 0.0:
                anomalies.append("ANOMALOUS: %s fit on %s has b < 0 (b = %.6g): more CPU load gives a lower steady-state temperature" % (model, key, fit.b))

    last_phase_end = max(p.end_ms for p in data.phases)
    result: Dict[str, Any] = {
        "folds": {name: {"start_ms": spans[name][0], "end_ms": spans[name][1],
                         "temperature_readings": sum(1 for r in data.temp if spans[name][0] <= r.t_ms <= spans[name][1])}
                  for name in FOLD_NAMES},
        "outside_any_fold": {"temperature_readings_before_R1": sum(1 for r in data.temp if r.t_ms < spans["R1"][0]),
                             "temperature_readings_after_the_stimulus_end_record": sum(1 for r in data.temp if r.t_ms > spans["R2"][1]),
                             "last_phase_end_ms": last_phase_end},
        "pairs": {key: {"per_horizon": {h: sum(1 for p in pairs[key] if p.horizon_s == h) for h in HORIZONS_S}, "total": len(pairs[key]),
                        "skipped": skipped.get(key)} for key in ("R1", "R2", "both")},
        "fits": {key: {m: fit_dict(f) for m, f in fits[key].items()} for key in fits},
        "scores": scores, "verdicts": verdicts, "memory_gate": gate, "m2_reported": gate["passed"],
        "identifiability": ident, "anomalies": anomalies, "memory_median_pct": medians,
    }
    return result


# --------------------------------------------------------------------------
# Anchors (rules section 10)
# --------------------------------------------------------------------------
def count_origins_with_lookahead(temp: Sequence[Reading], limit_s: float, strict: bool = False) -> int:
    """Origins (every temperature reading) with at least (strict: more than) limit_s seconds of later data."""
    last = temp[-1].t_ms
    return sum(1 for r in temp if (last - r.t_ms > limit_s * 1000 if strict else last - r.t_ms >= limit_s * 1000))


def _normalise_spec(spec: Mapping[str, Any]) -> Dict[str, Any]:
    out = dict(spec)
    out["z2"] = {k: (float(v[0]), int(v[1])) for k, v in spec["z2"].items()}
    out["z3"] = {"expected": {int(k): float(v) for k, v in spec["z3"]["expected"].items()}, "tolerance": float(spec["z3"]["tolerance"])}
    out["z4"] = {int(k): int(v) for k, v in spec["z4"].items()}
    return out


def _anchor(ident: str, label: str, expected: Any, observed: Any, ok: bool) -> Dict[str, Any]:
    return {"id": ident, "label": label, "expected": expected, "observed": observed, "ok": bool(ok)}


def compute_anchors(data: Data, spec: Mapping[str, Any]) -> List[Dict[str, Any]]:
    spec = _normalise_spec(spec)
    results: List[Dict[str, Any]] = []
    temp = data.temp
    values = [r.value for r in temp]
    z1 = spec["z1"]
    observed1 = {"n": len(temp), "span_s": round((temp[-1].t_ms - temp[0].t_ms) / 1000.0, 3), "min": round(min(values), 3),
                 "max": round(max(values), 3), "first": round(values[0], 3), "last": round(values[-1], 3)}
    for key in ("n", "span_s", "min", "max", "first", "last"):
        results.append(_anchor("Z1." + key, "data: " + key, z1[key], observed1[key], observed1[key] == z1[key]))

    bt = backtest_module()
    score = bt.score_series(data.bt_run.series[HEADLINE], HEADLINE)
    cells = bt.aggregate(score, None, None)["cells"]["all_origins"]["all"]
    for label, (mae, n) in spec["z2"].items():
        cell = cells[label]["hold_last"]
        observed = [None if cell["mae"] is None else round(cell["mae"], 4), cell["n"]]
        results.append(_anchor("Z2." + label, "hold-last MAE and n, bucket %s s" % label, [mae, n], observed, observed == [mae, n]))

    z3 = spec["z3"]
    cpu_phases = [p for p in data.phases if p.kind == "cpu" and p.level is not None and int(p.level) in z3["expected"]]
    for p in cpu_phases:
        window = [r.value for r in data.cpu if p.start_ms <= r.t_ms < p.end_ms]
        expected = z3["expected"][int(p.level)]
        mean = math.fsum(window) / len(window) if window else None
        ok = mean is not None and abs(mean - expected) <= z3["tolerance"] + 1e-9
        results.append(_anchor("Z3." + p.name, "mean cpu_utilization inside %s (+/- %.1f)" % (p.name, z3["tolerance"]), expected,
                               None if mean is None else round(mean, 3), ok))
    if not cpu_phases:
        results.append(_anchor("Z3.phases", "cpu hold phases found", "at least one", 0, False))

    hot_times = [r.t_ms for r in temp if r.value >= NEVER_REACHED_C]
    for limit, expected in spec["z4"].items():
        count = count_origins_with_lookahead(temp, limit, strict=False)
        strict = count_origins_with_lookahead(temp, limit, strict=True)
        origins = [r for r in temp if temp[-1].t_ms - r.t_ms >= limit * 1000]
        events = 0
        for r in origins:
            k = bisect.bisect_right(hot_times, r.t_ms)
            if k < len(hot_times) and hot_times[k] <= r.t_ms + limit * 1000:
                events += 1
        results.append(_anchor("Z4.L%d" % limit, "origins with >= %d s of later data, none with a reading >= %.1f C after" % (limit, NEVER_REACHED_C),
                               {"count": expected, "origins_with_event": 0},
                               {"count": count, "strict_count": strict, "origins_with_event": events}, count == expected and events == 0))

    z5 = spec["z5"]
    names = [p.name for p in data.phases]
    kinds: Dict[str, int] = {}
    for p in data.phases:
        kinds[p.kind] = kinds.get(p.kind, 0) + 1
    results.append(_anchor("Z5.count", "number of phases", len(z5["names"]), len(names), len(names) == len(z5["names"])))
    results.append(_anchor("Z5.kinds", "phases by kind", z5["kinds"], kinds, kinds == dict(z5["kinds"])))
    results.append(_anchor("Z5.names", "phase names in order", z5["names"], names, names == list(z5["names"])))
    return results


# --------------------------------------------------------------------------
# The what-if function a later "ask the twin" tool will call
# --------------------------------------------------------------------------
def _param(params: Any, key: str, default: Optional[float] = None) -> float:
    value = params.get(key, default) if isinstance(params, Mapping) else getattr(params, key, default)
    if value is None or isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError("parameter %s is missing or not a finite number" % key)
    return float(value)


def predict_trajectory(T0: float, cpu_pct: float, mem_pct: float, horizon_s: float, params: Any,
                       allow_anomalous: bool = False, step_s: float = 1.0) -> Dict[str, Any]:
    """Predicted temperature curve if the CPU and memory load stay at cpu_pct / mem_pct for horizon_s seconds, starting from
    T0: T(t) = T_ss + (T0 - T_ss) * exp(-t/tau), T_ss = a + b*cpu + d*mem. EXPLORATORY. A negative b is refused unless
    allow_anomalous is true, and then it is flagged. The output always carries the extrapolation disclosure."""
    for name, value in (("T0", T0), ("cpu_pct", cpu_pct), ("mem_pct", mem_pct), ("horizon_s", horizon_s), ("step_s", step_s)):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise ValueError("%s must be a finite number" % name)
    if not 0.0 <= cpu_pct <= 100.0 or not 0.0 <= mem_pct <= 100.0:
        raise ValueError("cpu_pct and mem_pct are percentages between 0 and 100")
    if horizon_s <= 0 or step_s <= 0:
        raise ValueError("horizon_s and step_s must be positive")
    a, b, tau = _param(params, "a"), _param(params, "b"), _param(params, "tau")
    d = _param(params, "d", 0.0)
    if tau <= 0.0:
        raise ValueError("tau must be positive")
    anomalies: List[str] = []
    if b < 0.0:
        if not allow_anomalous:
            raise ValueError("refused: b < 0 is ANOMALOUS (more CPU load would lower the steady-state temperature); "
                             "pass allow_anomalous=True to get the curve with the flag")
        anomalies.append("ANOMALOUS: b < 0 (b = %.6g): more CPU load gives a lower steady-state temperature" % b)
    t_ss = a + b * cpu_pct + d * mem_pct
    steps = int(math.floor(horizon_s / step_s + 1e-9))
    t_s = [i * float(step_s) for i in range(steps + 1)]
    if t_s[-1] < horizon_s:
        t_s.append(float(horizon_s))
    temp = [t_ss + (T0 - t_ss) * math.exp(-t / tau) for t in t_s]
    return {"status": STATUS_TEXT, "t_s": t_s, "temp_c": temp, "t_ss_c": t_ss, "tau_s": tau,
            "parameters": {"a": a, "b": b, "d": d, "tau": tau},
            "load_assumption": "cpu_pct and mem_pct held constant for the whole horizon",
            "beyond_observed_max": max(temp) > OBSERVED_MAX_C or t_ss > OBSERVED_MAX_C,
            "anomalies": anomalies, "extrapolation_disclosure": EXTRAPOLATION_DISCLOSURE}


# --------------------------------------------------------------------------
# The report
# --------------------------------------------------------------------------
def _f(x: Any, nd: int = 3) -> str:
    return "n/a" if x is None else ("%.*f" % (nd, x) if isinstance(x, float) else str(x))


def _fit_line(name: str, fit: Mapping[str, Any]) -> str:
    if not fit["usable"]:
        return "  %-3s not fitted: %s (pairs %d)" % (name, fit["reason"], fit["n_pairs"])
    d = "" if not fit["with_mem"] else "  d %s %%memory->C" % _f(fit["d"], 5)
    flags = ""
    if fit["edge"]:
        flags += "  [tau at the %s edge of the grid]" % fit["edge"]
    if fit["anomalous_b"]:
        flags += "  [ANOMALOUS: b < 0]"
    return "  %-3s a %s C  b %s C per %%cpu%s  tau %s s  SSE %s  pairs %d%s" % (
        name, _f(fit["a"], 4), _f(fit["b"], 5), d, _f(fit["tau"], 0), _f(fit["sse"], 4), fit["n_pairs"], flags)


def render_report(res: Mapping[str, Any], ctx: Mapping[str, Any]) -> str:
    m2 = bool(res["m2_reported"])
    models = ("M1", "M2") if m2 else ("M1",)
    out: List[str] = [STATUS_TEXT, EXTRAPOLATION_DISCLOSURE, ""]
    inputs = ctx.get("inputs") or {}
    if inputs or ctx.get("rules"):
        out.append("== INPUTS ==")
        for key in ("receiver", "stimulus"):
            if key in inputs:
                out.append("  %-9s %s  sha256 %s" % (key, inputs[key]["name"], inputs[key]["sha256"]))
        rules = ctx.get("rules") or {}
        if rules:
            out.append("  rules note %s  sha256 %s  expected %s  %s" % (rules.get("path"), rules.get("sha256"), rules.get("expected_sha256"), "MATCH" if rules.get("match") else "MISMATCH"))
        tool = ctx.get("tool") or {}
        if tool:
            out.append("  tool      sha256 %s" % tool.get("sha256"))
            out.append("  backtest tool sha256 prefix %s (expected %s) %s" % (tool.get("backtest_sha256", "")[:16], BACKTEST_SHA256_PREFIX,
                                                                              "MATCH" if tool.get("backtest_sha256", "").startswith(BACKTEST_SHA256_PREFIX) else "MISMATCH"))
        out.append("")
    if ctx.get("anchors"):
        out.append("== ANCHORS (all must reproduce before any model number) ==")
        for a in ctx["anchors"]:
            out.append("  %-26s expected %s  observed %s  %s" % (a["id"], json.dumps(a["expected"]) if not isinstance(a["expected"], (int, float, str)) else a["expected"],
                                                                json.dumps(a["observed"]) if not isinstance(a["observed"], (int, float, str, type(None))) else a["observed"],
                                                                "MATCH" if a["ok"] else "MISMATCH"))
        out.append("")
    out.append("== FOLDS AND PAIRS ==")
    for name in FOLD_NAMES:
        f = res["folds"][name]
        pr = res["pairs"][name]
        out.append("  %s  [%d, %d] ms  %d temperature readings  pairs %d  per horizon %s  skipped %s" % (
            name, f["start_ms"], f["end_ms"], f["temperature_readings"], pr["total"], pr["per_horizon"], pr["skipped"]))
    o = res["outside_any_fold"]
    out.append("  outside any fold: %d readings before R1 (pre-roll and idle_start), %d after the stimulus end record" % (
        o["temperature_readings_before_R1"], o["temperature_readings_after_the_stimulus_end_record"]))
    out.append("")
    out.append("== MODELS ==  M0 hold-last; M1 CPU-only (a, b, tau)%s" % ("; M2 CPU+memory (a, b, d, tau)" if m2 else ""))
    out.append("")
    out.append("== FITS ==  a in C; b in C per %cpu; d in C per %memory; tau in s")
    for key, title in (("R1", "fit on R1"), ("R2", "fit on R2"), ("both", "fit on both folds (REFERENCE, in-sample)")):
        out.append(" " + title)
        for model in models:
            out.append(_fit_line(model, res["fits"][key][model]))
    out.append("")
    out.append("== IDENTIFIABILITY ==  training SSE for every tau of the grid")
    for key in ("R1", "R2", "both"):
        for model in models:
            fit = res["fits"][key][model]
            if not fit["usable"]:
                continue
            table = "  ".join("%d:%s" % (t, _f(s, 3)) for t, s in sorted(fit["sse_by_tau"].items(), key=lambda kv: int(kv[0])))
            out.append(" %s %s  %s" % (key, model, table))
            info = res["identifiability"][key][model]
            out.append("    three best tau %s  T_ss at 100%% CPU%s %s  -> %s" % (
                info["best_taus"], " and median memory" if model == "M2" else "", [_f(v, 2) for v in info["t_ss_at_100pct_cpu"]], info["statement"]))
    out.append("")
    out.append("== HELD-OUT SCORES ==  gap = MAE(M0) - MAE(model) on the same pairs (positive = closer than hold-last); bias = prediction - actual")
    for label, train, test in DIRECTIONS:
        out.append(" %s  (fit on %s, scored on %s)" % (label, train, test))
        head = "  h(s)     n   M0_MAE  M0_bias" + "".join("   %s_MAE %s_bias %s_gap" % (m, m, m) for m in models)
        out.append(head)
        for h in HORIZONS_S:
            s0 = res["scores"][label]["M0"][h]
            row = "  %4d %5d  %7s  %7s" % (h, s0["n"], _f(s0["mae"]), _f(s0["bias"]))
            for m in models:
                sm = res["scores"][label][m][h]
                row += "   %7s %8s %7s" % (_f(sm["mae"]), _f(sm["bias"]), _f(sm["gap_vs_M0"]))
            out.append(row)
    out.append("")
    out.append("== VERDICT PER HORIZON ==  'better than hold-last' only if the gap exceeds %.2f C in BOTH directions; otherwise 'no difference claimed'" % MARGIN_C)
    for m in models:
        for h in HORIZONS_S:
            out.append("  %s  h=%3d s  %s" % (m, h, res["verdicts"][m][h]))
    out.append("")
    gate = res["memory_gate"]
    out.append("== MEMORY GATE ==")
    if gate["passed"]:
        out.append("  passed: the sign of d agrees between the R1-fit and the R2-fit, and the memory model has a lower held-out MAE than the CPU-only model in both directions at %d of %d horizons (%d needed)." % (
            gate["horizons_m2_lower_in_both"], gate["horizons_total"], gate["horizons_needed"]))
    else:
        out.append("  " + MEMORY_NOT_IDENTIFIED)
        out.append("  (gate: sign of d agrees between the two fold fits: %s; the memory model has a lower held-out MAE in both directions at %d of %d horizons, %d needed. No memory-model number is reported.)" % (
            "yes" if gate["same_sign"] else "no", gate["horizons_m2_lower_in_both"], gate["horizons_total"], gate["horizons_needed"]))
    out.append("")
    out.append("== REFERENCE (in-sample, never a test): fit on both folds, scored on the pairs it was fitted on ==")
    out.append(" h(s)  n  " + "  ".join("%s_MAE/%s_gap" % (m, m) for m in ("M0",) + models))
    for h in HORIZONS_S:
        ref = res["scores"]["REFERENCE_both_in_sample"]
        cells = ["%s" % _f(ref["M0"][h]["mae"])] + ["%s/%s" % (_f(ref[m][h]["mae"]), _f(ref[m][h]["gap_vs_M0"])) for m in models]
        out.append(" %4d %5d  %s" % (h, ref["M0"][h]["n"], "  ".join(cells)))
    out.append("")
    out.append("== ANOMALIES ==")
    out.extend("  " + a for a in res["anomalies"]) if res["anomalies"] else out.append("  none")
    out.append("")
    out.append(EXTRAPOLATION_DISCLOSURE)
    return "\n".join(out)


# --------------------------------------------------------------------------
# Command line
# --------------------------------------------------------------------------
def rules_check(path: Any, expected: str) -> Dict[str, Any]:
    with open(path, "rb") as fh:
        raw = fh.read()
    lf = b"\n".join(raw.split(b"\r\n"))
    digest = hashlib.sha256(raw).hexdigest()
    return {"path": str(RULES_NOTE) if Path(path) == ROOT / RULES_NOTE else Path(path).name, "sha256": digest,
            "sha256_lf_normalised": hashlib.sha256(lf).hexdigest(), "expected_sha256": expected,
            "match": expected in (digest, hashlib.sha256(lf).hexdigest())}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="EXPLORATORY fit of Pi temperature on CPU and memory load (read-only).")
    parser.add_argument("--receiver", required=True)
    parser.add_argument("--stimulus", required=True)
    parser.add_argument("--out", help="JSON file to create (an existing file is refused; never under _pi_runs)")
    parser.add_argument("--anchors-only", action="store_true", help="run anchors Z1-Z5 and stop")
    return parser


def _check_out(raw: Optional[str]) -> Optional[Path]:
    if raw is None:
        return None
    path = Path(raw)
    if "_pi_runs" in path.parts or "_pi_runs" in path.resolve().parts:
        raise InputError("--out: refusing to write under a directory called _pi_runs")
    if path.exists():
        raise InputError("--out: %s exists; an existing file is never overwritten" % path.name)
    if not path.resolve().parent.is_dir():
        raise InputError("--out: the folder of %s does not exist" % path.name)
    return path


def main(argv: Optional[Sequence[str]] = None, *, anchors: Optional[Mapping[str, Any]] = None,
         rules_path: Optional[Any] = None, expected_rules_sha: Optional[str] = None) -> int:
    args = build_parser().parse_args(argv)
    anchors = ANCHORS if anchors is None else anchors
    rules_path = ROOT / RULES_NOTE if rules_path is None else rules_path
    expected_rules_sha = RULES_NOTE_SHA256 if expected_rules_sha is None else expected_rules_sha
    try:
        out_path = _check_out(args.out)
    except InputError as exc:
        print("input error: %s" % exc)
        return 2
    print(STATUS_TEXT)
    print(EXTRAPOLATION_DISCLOSURE)
    try:
        rules = rules_check(rules_path, expected_rules_sha)
    except OSError as exc:
        print("input error: the rules note cannot be read (%s)" % type(exc).__name__)
        return 3
    print("rules note %s sha256 %s expected %s %s" % (rules["path"], rules["sha256"], expected_rules_sha, "MATCH" if rules["match"] else "MISMATCH"))
    if not rules["match"]:
        print("STOP: the rules note is not the frozen one; nothing was computed")
        return 3
    try:
        data = load_data(args.receiver, args.stimulus)
        inputs = {"receiver": {"name": Path(args.receiver).name, "sha256": sha256_file(args.receiver), "size": Path(args.receiver).stat().st_size},
                  "stimulus": {"name": Path(args.stimulus).name, "sha256": sha256_file(args.stimulus), "size": Path(args.stimulus).stat().st_size}}
    except (InputError, OSError) as exc:
        print("input error: %s" % exc)
        return 2
    backtest_sha = sha256_file(ROOT / BACKTEST_FILE)
    tool = {"file": Path(__file__).name, "sha256": sha256_file(__file__), "backtest_sha256": backtest_sha,
            "backtest_prefix_expected": BACKTEST_SHA256_PREFIX, "backtest_prefix_match": backtest_sha.startswith(BACKTEST_SHA256_PREFIX)}
    results = compute_anchors(data, anchors)
    ctx = {"inputs": inputs, "anchors": results, "rules": rules, "tool": tool}
    if not all(a["ok"] for a in results):
        print(render_context_only(ctx))
        print("STOP: an anchor did not reproduce (MISMATCH above); no model was touched")
        return 1
    if args.anchors_only:
        print(render_context_only(ctx))
        print("all anchors MATCH; --anchors-only: nothing else was computed")
        return 0
    res = analyse(data)
    doc = {"status": STATUS_TEXT, "extrapolation_disclosure": EXTRAPOLATION_DISCLOSURE, "rules_note": rules, "inputs": inputs,
           "tool": tool, "anchors": results, "analysis": res}
    if out_path is not None:
        text = json.dumps(doc, indent=2, allow_nan=False)
        try:
            with open(out_path, "x", encoding="utf-8") as fh:
                fh.write(text)
        except FileExistsError:
            print("input error: --out: %s exists; an existing file is never overwritten" % out_path.name)
            return 2
    print(render_report(res, ctx))
    return 0


def render_context_only(ctx: Mapping[str, Any]) -> str:
    inputs = ctx["inputs"]
    lines = ["receiver %s sha256 %s" % (inputs["receiver"]["name"], inputs["receiver"]["sha256"]),
             "stimulus %s sha256 %s" % (inputs["stimulus"]["name"], inputs["stimulus"]["sha256"]),
             "tool sha256 %s; backtest tool sha256 prefix %s (expected %s) %s" % (
                 ctx["tool"]["sha256"], ctx["tool"]["backtest_sha256"][:16], BACKTEST_SHA256_PREFIX,
                 "MATCH" if ctx["tool"]["backtest_prefix_match"] else "MISMATCH"), "== ANCHORS =="]
    for a in ctx["anchors"]:
        lines.append("  %-26s expected %s  observed %s  %s" % (a["id"], json.dumps(a["expected"]), json.dumps(a["observed"]), "MATCH" if a["ok"] else "MISMATCH"))
    return "\n".join(lines)


if __name__ == "__main__":
    sys.exit(main())
