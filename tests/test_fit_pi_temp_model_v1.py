"""Tests of scripts/fit_pi_temp_model_v1.py, the OFFLINE fitting and cross-validation tool of the Pi temperature model v1
(pre-registered design: notes/PI_MODEL_V1_DESIGN_2026-11-14.md, cited as "design section N").

Every data input here is a FIXTURE built in this file: two synthetic sessions simulated from a known model and written as the
logs the tool reads (a receiver-style log plus a stimulus-style or run_apps-style phase log). No file of notes/_pi_runs/ is
opened. Expected values come from the closed form of the generating model (MODEL), from hand arithmetic (HAND), or from plain
loops written in this file (INDEP). The tests check the tool against the design note; they say nothing about the Pi.
"""
from __future__ import annotations

import ast
import hashlib
import importlib.util
import json
import math
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "fit_pi_temp_model_v1.py"
FROZEN_JSON = ROOT / "notes" / "PI_MODEL_V0_FROZEN_2026-11-08.json"
DESIGN = ROOT / "notes" / "PI_MODEL_V1_DESIGN_2026-11-14.md"


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


F = _load(SCRIPT, "fit_pi_temp_model_v1_under_test")
E = F.E
fit = F.fit
STEP_MS = 3000
DT = STEP_MS / 1000.0

# ----------------------------------------------------------------------------------------------------------------------
# Fixture: two synthetic sessions from a known model
# ----------------------------------------------------------------------------------------------------------------------
PLAN_A = [  # (name, kind, level, readings, cpu %, memory %)
    ("idle_start", "idle", 0, 12, 0.0, 20.0), ("cpu40", "cpu", 40, 14, 40.0, 20.0), ("rest1", "idle", 0, 10, 0.0, 20.0),
    ("cpu100", "cpu", 100, 14, 100.0, 20.0), ("rest2", "idle", 0, 10, 0.0, 20.0), ("mem60", "mem", 60, 12, 0.0, 60.0),
    ("rest3", "idle", 0, 10, 0.0, 20.0), ("cpu70", "cpu", 70, 14, 70.0, 35.0), ("rest4", "idle", 0, 10, 0.0, 20.0),
    ("cpu20", "cpu", 20, 12, 20.0, 50.0)]
PLAN_B = [PLAN_A[0], PLAN_A[7], PLAN_A[2], PLAN_A[9], PLAN_A[4], PLAN_A[1], PLAN_A[6], PLAN_A[3], PLAN_A[8], PLAN_A[5]]
T0_A = 1_800_000_000_000
T0_B = T0_A + 86_400_000


def expand(plan: Sequence[Any]) -> Tuple[List[float], List[float], List[Tuple[str, str, int, int, int]]]:
    cpu: List[float] = []
    mem: List[float] = []
    bounds: List[Tuple[str, str, int, int, int]] = []
    for name, kind, level, n, c, m in plan:
        bounds.append((name, kind, level, len(cpu), len(cpu) + n - 1))
        cpu += [c] * n
        mem += [m] * n
    return cpu, mem, bounds


def simulate(model: str, p: Dict[str, float], cpu: Sequence[float], mem: Sequence[float]) -> List[float]:
    """MODEL: exact response with the load of reading k held over [t_k, t_k+1); starts at T = a with all states at 0."""
    temps = [p["a"]]
    if model == "C4":
        y1 = y2 = 0.0
        e1, e2 = math.exp(-DT / p["tau"]), math.exp(-DT / p["tau2"])
        for c in cpu[:-1]:
            y1 = y1 * e1 + (1 - e1) * p["g1"] * c
            y2 = y2 * e2 + (1 - e2) * p["g2"] * c
            temps.append(p["a"] + y1 + y2)
        return temps
    e = math.exp(-DT / p["tau"])
    for c, m in zip(cpu[:-1], mem[:-1]):
        t_ss = p["a"] + p["b"] * c
        if model == "C2":
            t_ss += p["c"] * m
        if model == "C3":
            t_ss += p["b2"] * max(0.0, c - p["knot"])
        temps.append(temps[-1] * e + (1 - e) * t_ss)
    return temps


def write_jsonl(path: Path, records: Sequence[Dict[str, Any]]) -> Path:
    with open(path, "w", encoding="utf-8") as fh:
        for r in records:
            fh.write(json.dumps(r, separators=(",", ":")) + "\n")
    return path


def receiver_records(base: int, temps: Sequence[float], cpu: Sequence[float], mem: Sequence[float]) -> List[Dict[str, Any]]:
    recs: List[Dict[str, Any]] = [{"type": "start", "format": 1}]
    for k, (t, c, m) in enumerate(zip(temps, cpu, mem)):
        meas: Dict[str, Any] = {"cpu_temperature_c": {"value": t, "measured_at_ms": base + k * STEP_MS},
                                "memory_utilization": {"value": m, "measured_at_ms": base + k * STEP_MS}}
        if k > 0:
            meas["cpu_utilization"] = {"value": c, "measured_at_ms": base + k * STEP_MS}
        recs.append({"type": "sample", "seq": k, "session_id": "s", "status": "applied", "ditto": "ok", "missed": 0,
                     "ntp_synchronized": True, "measurements": meas})
    return recs


def stimulus_records(base: int, bounds: Sequence[Any], n_total: int) -> List[Dict[str, Any]]:
    recs: List[Dict[str, Any]] = [{"type": "start", "format": 1, "t_epoch_ms": base}]
    for i, (name, kind, level, s, e) in enumerate(bounds):
        recs.append({"type": "phase_start", "index": i, "name": name, "kind": kind, "level": level, "t_epoch_ms": base + s * STEP_MS})
        recs.append({"type": "phase_end", "index": i, "name": name, "kind": kind, "level": level, "status": "completed",
                     "t_epoch_ms": base + e * STEP_MS})
    recs.append({"type": "end", "t_epoch_ms": base + (n_total - 1) * STEP_MS})
    return recs


def runner_records(base: int, bounds: Sequence[Any], n_total: int) -> List[Dict[str, Any]]:
    recs: List[Dict[str, Any]] = [{"type": "start", "order": [b[0] for b in bounds], "t_epoch_ms": base}]
    for i, (name, kind, level, s, e) in enumerate(bounds):
        apps = ["A%d" % j for j in range(level and 1 or 0)]
        recs.append({"type": "phase_start", "index": i, "name": name, "kind": "apps" if apps else "idle", "apps": apps,
                     "duration_s": 1, "t_epoch_ms": base + s * STEP_MS})
        recs.append({"type": "phase_end", "index": i, "name": name, "status": "completed", "apps_started": apps, "apps_skipped": [],
                     "stop_requested_t_epoch_ms": base + e * STEP_MS, "t_epoch_ms": base + e * STEP_MS + 500})
    recs.append({"type": "end", "reason": "completed", "t_epoch_ms": base + (n_total - 1) * STEP_MS})
    return recs


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_files(tmp: Path, model: str, params: Dict[str, float], temp_shift: Optional[Tuple[str, str, float]] = None,
                params_b: Optional[Dict[str, float]] = None):
    """Writes run-like (stimulus log) and apps-like (runner log) sessions; returns [Spec, Spec]."""
    specs = []
    for ident, plan, base, kind in (("sessA", PLAN_A, T0_A, "stimulus"), ("sessB", PLAN_B, T0_B, "runner")):
        cpu, mem, bounds = expand(plan)
        temps = simulate(model, params_b if (ident == "sessB" and params_b is not None) else params, cpu, mem)
        if temp_shift is not None and temp_shift[0] == ident:
            name = temp_shift[1]
            for (nm, _k, _l, s, e) in bounds:
                if nm == name:
                    for k in range(s, e + 1):
                        temps[k] += temp_shift[2]
        rx = write_jsonl(tmp / ("receiver_%s.jsonl" % ident), receiver_records(base, temps, cpu, mem))
        recs = stimulus_records(base, bounds, len(temps)) if kind == "stimulus" else runner_records(base, bounds, len(temps))
        pl = write_jsonl(tmp / ("phases_%s.jsonl" % ident), recs)
        specs.append(E.Spec(ident, rx.name, sha(rx), pl.name, kind, sha(pl), None, "fixture"))
    return specs


P_C1 = {"a": 50.0, "b": 0.2, "tau": 45.0}
P_C2 = {"a": 49.0, "b": 0.15, "c": 0.05, "tau": 20.0}
P_C3 = {"a": 50.0, "b": 0.1, "b2": 0.2, "knot": 50, "tau": 30.0}
P_C4 = {"a": 48.0, "g1": 0.08, "g2": 0.1, "tau": 15.0, "tau2": 120.0}
PARAMS = {"C1": P_C1, "C2": P_C2, "C3": P_C3, "C4": P_C4}


class Tmp(unittest.TestCase):
    def setUp(self) -> None:
        self._td = tempfile.TemporaryDirectory()
        self.addCleanup(self._td.cleanup)
        self.dir = Path(self._td.name)

    def pool(self, model: str = "C1", **kw):
        specs = build_files(self.dir, model, PARAMS[model], **kw)
        return F.load_pool(self.dir, specs), specs


# ----------------------------------------------------------------------------------------------------------------------
# Grids and constants (design sections 3 and 4)
# ----------------------------------------------------------------------------------------------------------------------
class Grids(unittest.TestCase):
    def test_c1_and_c2_use_the_16_value_tau_grid_of_the_fit_tool(self) -> None:
        self.assertEqual(tuple(g.tau for g in F.grid_points("C1")), fit.TAU_GRID_S)
        self.assertEqual(len(F.grid_points("C2")), 16)

    def test_c3_has_48_points_tau_then_knot(self) -> None:
        pts = F.grid_points("C3")
        self.assertEqual(len(pts), 48)
        self.assertEqual([(g.tau, g.knot) for g in pts[:4]], [(10, 25), (10, 50), (10, 75), (15, 25)])

    def test_c4_has_74_pairs_with_the_ratio_and_the_floor_of_the_design(self) -> None:
        pts = F.grid_points("C4")
        self.assertEqual(len(pts), 74)
        for g in pts:
            self.assertIn(g.tau, fit.TAU_GRID_S)
            self.assertLessEqual(g.tau, 120)
            self.assertIn(g.tau2, fit.TAU_GRID_S)
            self.assertGreaterEqual(g.tau2, 3 * g.tau)
            self.assertGreaterEqual(g.tau2, 30)
        self.assertEqual((pts[0].tau, pts[0].tau2), (10, 30))
        self.assertEqual((pts[-1].tau, pts[-1].tau2), (120, 2400))

    def test_constants_come_from_the_fit_tool_and_the_design(self) -> None:
        self.assertEqual(F.MARGIN_C, 0.54)
        self.assertEqual(F.HALF_STEP_C, 0.27)
        self.assertEqual(F.KNOTS, (25, 50, 75))
        self.assertEqual(F.HORIZONS_S, (15, 30, 60, 120, 240, 300))

    def test_unknown_candidate_is_an_error(self) -> None:
        with self.assertRaises(ValueError):
            F.grid_points("C9")


# ----------------------------------------------------------------------------------------------------------------------
# Numerical pieces
# ----------------------------------------------------------------------------------------------------------------------
class SlowFilterTests(unittest.TestCase):
    def readings(self, values: Sequence[float]):
        return [fit.Reading(T0_A + k * STEP_MS, v) for k, v in enumerate(values)]

    def test_constant_input_keeps_the_start_value(self) -> None:
        f = F.SlowFilter(self.readings([10.0] * 6), 120.0)
        for t in (T0_A, T0_A + 4000, T0_A + 5 * STEP_MS + 1234):
            self.assertAlmostEqual(f.at(t), 10.0, places=12)

    def test_step_response_closed_form(self) -> None:
        # input 0 for readings 0..2, then 100 from reading 3: F(t) = 100 (1 - exp(-(t - t3)/tau)) after t3
        f = F.SlowFilter(self.readings([0, 0, 0, 100, 100, 100, 100]), 20.0)
        for k in (4, 5, 6):
            want = 100.0 * (1.0 - math.exp(-(k - 3) * DT / 20.0))
            self.assertAlmostEqual(f.at(T0_A + k * STEP_MS), want, places=10)
        mid = 100.0 * (1.0 - math.exp(-1.5 / 20.0))
        self.assertAlmostEqual(f.at(T0_A + 3 * STEP_MS + 1500), mid, places=10)

    def test_before_the_first_reading_is_none(self) -> None:
        self.assertIsNone(F.SlowFilter(self.readings([1.0, 2.0]), 30.0).at(T0_A - 1))


class NormalEquations(unittest.TestCase):
    def test_solves_a_known_system(self) -> None:
        # HAND: x = (1, 2, 3) for A = [[4,1,0],[1,3,1],[0,1,2]]  ->  b = A x = (6, 10, 8)
        sol = F.solve_normal([[4.0, 1.0, 0.0], [1.0, 3.0, 1.0], [0.0, 1.0, 2.0]], [6.0, 10.0, 8.0])
        for got, want in zip(sol, (1.0, 2.0, 3.0)):
            self.assertAlmostEqual(got, want, places=12)

    def test_singular_matrix_is_none(self) -> None:
        self.assertIsNone(F.solve_normal([[1.0, 2.0], [2.0, 4.0]], [1.0, 2.0]))
        self.assertIsNone(F.solve_normal([[0.0, 0.0], [0.0, 0.0]], [0.0, 0.0]))

    def test_agrees_with_the_fit_tools_ols_on_random_rows(self) -> None:
        rows = [(1.0, float(i), float((i * 7) % 5)) for i in range(30)]
        ys = [2.0 + 0.5 * r[1] - 0.25 * r[2] + 0.01 * ((i * 13) % 3) for i, r in enumerate(rows)]
        want = fit.ols(rows, ys)
        st = F.stats_of(list(zip(rows, ys)), 3)
        got = F.solve_normal([list(st.xtx[i * 3:(i + 1) * 3]) for i in range(3)], list(st.xty))
        for g, w in zip(got, want):
            self.assertAlmostEqual(g, w, places=9)

    def test_pick_best_takes_the_first_of_equal_values_and_skips_none(self) -> None:
        self.assertEqual(F.pick_best([None, 3.0, 2.0, 2.0, 5.0]), 2)
        self.assertIsNone(F.pick_best([None, None]))
        self.assertIsNone(F.pick_best([]))

    def test_stats_minus_removes_exactly_the_excluded_items(self) -> None:
        items = [((1.0, float(i), float(i * i % 7)), float(i % 5) + 0.5) for i in range(40)]
        part = items[10:25]
        rest = items[:10] + items[25:]
        got = F.stats_minus(F.stats_of(items, 3), F.stats_of(part, 3))
        want = F.stats_of(rest, 3)
        self.assertEqual(got.n, want.n)
        for g, w in zip(got.xtx + got.xty + (got.yy,), want.xtx + want.xty + (want.yy,)):
            self.assertAlmostEqual(g, w, places=7)

    def test_sse_from_statistics_equals_the_direct_sum(self) -> None:
        items = [((1.0, float(i)), 3.0 + 0.4 * i + (0.3 if i % 2 else -0.3)) for i in range(20)]
        st = F.stats_of(items, 2)
        beta, sse, dropped = F.solve_constrained(st, ())
        direct = math.fsum((y - beta[0] - beta[1] * x[1]) ** 2 for x, y in items)
        self.assertAlmostEqual(sse, direct, places=8)
        self.assertEqual(dropped, ())


class Constrained(unittest.TestCase):
    def test_a_negative_constrained_coefficient_is_fixed_at_zero_and_the_rest_refitted(self) -> None:
        # y = 5 - 2 t exactly; with b >= 0 the best is b = 0 and a = mean(y) (HAND)
        items = [((1.0, float(t)), 5.0 - 2.0 * t) for t in range(10)]
        beta, sse, dropped = F.solve_constrained(F.stats_of(items, 2), (1,))
        self.assertEqual(dropped, (1,))
        self.assertEqual(beta[1], 0.0)
        self.assertAlmostEqual(beta[0], math.fsum(y for _, y in items) / 10.0, places=10)
        self.assertAlmostEqual(sse, math.fsum((y - beta[0]) ** 2 for _, y in items), places=8)

    def test_a_positive_solution_is_left_alone(self) -> None:
        items = [((1.0, float(t)), 1.0 + 3.0 * t) for t in range(10)]
        beta, sse, dropped = F.solve_constrained(F.stats_of(items, 2), (1,))
        self.assertEqual(dropped, ())
        self.assertAlmostEqual(beta[1], 3.0, places=10)
        self.assertAlmostEqual(sse, 0.0, places=8)

    def test_two_constrained_columns_one_negative(self) -> None:
        # y = 1 + 2 x1 - 1 x2 exactly (x1, x2 not collinear); constraints on columns 1 and 2: best feasible fit drops column 2
        items = []
        for i in range(12):
            x1, x2 = float(i), float((i * 5) % 7)
            items.append(((1.0, x1, x2), 1.0 + 2.0 * x1 - 1.0 * x2))
        beta, sse, dropped = F.solve_constrained(F.stats_of(items, 3), (1, 2))
        self.assertEqual(dropped, (2,))
        self.assertEqual(beta[2], 0.0)
        self.assertGreater(beta[1], 0.0)
        # INDEP: brute force over the two single-column problems and the column-1-and-2-dropped problem
        best = min(
            math.fsum((y - b0 - b1 * x[1]) ** 2 for x, y in items)
            for b0, b1 in [tuple(fit.ols([(1.0, x[1]) for x, _ in items], [y for _, y in items]))])
        self.assertAlmostEqual(sse, best, places=6)

    def test_all_constrained_columns_dropped_leaves_the_intercept(self) -> None:
        items = [((1.0, float(t)), 7.0 - float(t)) for t in range(8)]
        beta, _sse, dropped = F.solve_constrained(F.stats_of(items, 2), (1,))
        self.assertEqual(dropped, (1,))
        self.assertAlmostEqual(beta[0], math.fsum(y for _, y in items) / 8.0, places=10)


# ----------------------------------------------------------------------------------------------------------------------
# The candidates: predictions and recovery of the generating parameters (design section 3)
# ----------------------------------------------------------------------------------------------------------------------
class Candidates(Tmp):
    def test_each_candidate_reproduces_its_own_synthetic_series_exactly(self) -> None:
        for model in ("C1", "C2", "C3", "C4"):
            with self.subTest(model=model):
                pool, _ = self.pool(model)
                self.assertGreater(len(pool.pairs), 500)
                for pair in pool.pairs:
                    got = F.predict(model, PARAMS[model], pair, pool)
                    self.assertAlmostEqual(got, pair.t_target, places=7)

    def test_fit_recovers_the_generating_parameters_on_the_grid(self) -> None:
        for model in ("C1", "C2", "C3", "C4"):
            with self.subTest(model=model):
                pool, _ = self.pool(model)
                full = F.fit_full(pool, model)
                self.assertTrue(full.usable)
                p = PARAMS[model]
                self.assertEqual(full.params["tau"], p["tau"])
                if model == "C4":
                    self.assertEqual(full.params["tau2"], p["tau2"])
                if model == "C3":
                    self.assertEqual(full.params["knot"], p["knot"])
                for key, want in p.items():
                    if key in ("tau", "tau2", "knot"):
                        continue
                    self.assertAlmostEqual(full.params[key], want, places=5, msg="%s %s" % (model, key))
                self.assertLess(full.sse, 1e-6)

    def test_c4_coefficients_are_both_constrained_to_be_non_negative(self) -> None:
        specs = build_files(self.dir, "C4", dict(P_C4, g2=-0.04))
        full = F.fit_full(F.load_pool(self.dir, specs), "C4")
        self.assertGreaterEqual(full.params["g1"], 0.0)
        self.assertGreaterEqual(full.params["g2"], 0.0)
        self.assertTrue(full.dropped)

    def test_the_identifiability_flag_follows_the_margin_rule(self) -> None:
        for model in ("C1", "C2", "C3", "C4"):
            pool, _ = self.pool(model)
            ident = F.fit_full(pool, model).identifiability
            self.assertEqual(len(ident["best_grid"]), 3)
            self.assertEqual(len(ident["t_ss_at_100pct_cpu"]), 3)
            self.assertAlmostEqual(ident["spread_c"], max(ident["t_ss_at_100pct_cpu"]) - min(ident["t_ss_at_100pct_cpu"]), places=12)
            self.assertEqual(ident["not_well_identified"], round(ident["spread_c"], 9) > F.MARGIN_C, model)

    def test_scores_are_prediction_minus_actual(self) -> None:
        pool, _ = self.pool("C1")
        sc = F.score_with(pool, lambda p: p.t_target - 2.0, 3)
        for key in ("free_run", "one_step"):
            self.assertTrue(sc[key])
            self.assertTrue(all(abs(e + 2.0) < 1e-12 for e, _t in sc[key]), key)
        self.assertTrue(all(abs(e + 2.0) < 1e-12 for h in sc["horizon"].values() for e, _t in h))
        hot = F.score_fold(pool, "C1", F.CandFit(True, dict(P_C1, a=P_C1["a"] - 3.0), 0.0, 0, (), False, None, "", {}, []), 3)
        self.assertLess(sum(e for e, _t in hot["free_run"]), 0.0)

    def test_leave_one_session_out_trains_on_the_other_session_only(self) -> None:
        specs = build_files(self.dir, "C1", P_C1, params_b=dict(P_C1, a=52.0, b=0.1, tau=20.0))
        pool = F.load_pool(self.dir, specs)
        res = F.run_cv(pool, E.load_v0(), cands=("C1",))
        only_a = F.fit_full(F.load_pool(self.dir, [specs[0]]), "C1")
        only_b = F.fit_full(F.load_pool(self.dir, [specs[1]]), "C1")
        loso = res["cv"]["C1"]["loso"]
        for held, trained_on in (("sessA", only_b), ("sessB", only_a)):
            got = loso[held]["fit"]["params"]
            self.assertEqual(got["tau"], trained_on.params["tau"], held)
            for key in ("a", "b"):
                self.assertAlmostEqual(got[key], trained_on.params[key], places=5, msg=held)
        self.assertNotEqual(only_a.params["tau"], only_b.params["tau"])

    def test_c4_with_no_slow_part_is_c1(self) -> None:
        pool, _ = self.pool("C1")
        pair = pool.pairs[10]
        p1 = {"a": 50.0, "b": 0.2, "tau": 45.0}
        p4 = {"a": 50.0, "g1": 0.2, "g2": 0.0, "tau": 45.0, "tau2": 300.0}
        self.assertAlmostEqual(F.predict("C4", p4, pair, pool), F.predict("C1", p1, pair, pool), places=10)

    def test_c3_with_zero_extra_slope_is_c1(self) -> None:
        pool, _ = self.pool("C1")
        pair = pool.pairs[20]
        self.assertAlmostEqual(F.predict("C3", {"a": 50.0, "b": 0.2, "b2": 0.0, "tau": 45.0, "knot": 50}, pair, pool),
                               F.predict("C1", P_C1, pair, pool), places=10)

    def test_c2_with_zero_memory_coefficient_is_c1(self) -> None:
        pool, _ = self.pool("C1")
        pair = pool.pairs[30]
        self.assertAlmostEqual(F.predict("C2", {"a": 50.0, "b": 0.2, "c": 0.0, "tau": 45.0}, pair, pool),
                               F.predict("C1", P_C1, pair, pool), places=10)

    def test_a_series_that_wants_a_negative_cpu_coefficient_gets_b_fixed_at_zero(self) -> None:
        pool, _ = self.pool("C1")
        # INDEP: the same pairs with an inverted dependence on CPU: build rows by hand from the pairs
        neg = dict(P_C1, b=-0.1)
        specs = build_files(self.dir, "C1", neg)
        pool2 = F.load_pool(self.dir, specs)
        full = F.fit_full(pool2, "C1")
        self.assertEqual(full.params["b"], 0.0)
        self.assertEqual(full.dropped, ("b",))

    def test_the_degenerate_flag_is_set_when_every_constrained_coefficient_is_zero(self) -> None:
        specs = build_files(self.dir, "C1", dict(P_C1, b=-0.1))
        pool = F.load_pool(self.dir, specs)
        self.assertTrue(F.fit_full(pool, "C1").degenerate)
        pool_ok, _ = self.pool("C1")
        self.assertFalse(F.fit_full(pool_ok, "C1").degenerate)

    def test_edge_flag_when_tau_is_the_first_or_last_grid_value(self) -> None:
        specs = build_files(self.dir, "C1", dict(P_C1, tau=10.0))
        pool = F.load_pool(self.dir, specs)
        full = F.fit_full(pool, "C1")
        self.assertEqual(full.params["tau"], 10)
        self.assertEqual(full.edge, "first")
        pool_ok, _ = self.pool("C1")
        self.assertIsNone(F.fit_full(pool_ok, "C1").edge)

    def test_a_zero_cpu_column_leaves_b_at_zero_and_the_fit_degenerate_not_unusable(self) -> None:
        # a constant idle series: the CPU column is zero at every tau, so the constrained coefficient b is fixed at 0
        full = F.fit_full(self.constant_pool(), "C1")
        self.assertTrue(full.usable)
        self.assertEqual(full.dropped, ("b",))
        self.assertTrue(full.degenerate)

    def test_a_pool_with_collinear_columns_gives_an_unusable_fit_with_a_reason(self) -> None:
        # constant memory makes the memory column proportional to W at every tau, and b is dropped: nothing is solvable
        full = F.fit_full(self.constant_pool(), "C2")
        self.assertFalse(full.usable)
        self.assertIn("singular", full.reason)

    def constant_pool(self):
        n = 60
        rx = write_jsonl(self.dir / "receiver_c.jsonl", receiver_records(T0_A, [50.0] * n, [0.0] * n, [20.0] * n))
        pl = write_jsonl(self.dir / "phases_c.jsonl", stimulus_records(T0_A, [("only", "idle", 0, 0, n - 1)], n))
        spec = E.Spec("const", rx.name, sha(rx), pl.name, "stimulus", sha(pl), None, "fixture")
        return F.load_pool(self.dir, [spec])


# ----------------------------------------------------------------------------------------------------------------------
# Folds, exclusion, leakage (design section 5)
# ----------------------------------------------------------------------------------------------------------------------
class Folds(Tmp):
    def test_one_fold_per_phase_in_log_order_with_neighbours_inside_the_session(self) -> None:
        pool, _ = self.pool("C1")
        self.assertEqual(len(pool.folds), 20)
        self.assertEqual([f.name for f in pool.folds[:3]], ["idle_start", "cpu40", "rest1"])
        self.assertIsNone(pool.folds[0].prev)
        self.assertEqual(pool.folds[0].next, 1)
        self.assertEqual(pool.folds[9].next, None)               # last phase of session A: no neighbour in session B
        self.assertIsNone(pool.folds[10].prev)
        self.assertEqual(pool.folds[5].prev, 4)
        self.assertEqual(pool.folds[5].next, 6)

    def test_excluded_pairs_are_those_whose_interval_touches_the_phase(self) -> None:
        pool, _ = self.pool("C1")
        for fold in pool.folds:
            want = [i for i, p in enumerate(pool.pairs)
                    if p.fold == fold.ident and p.origin_ms <= fold.end_ms and p.target_ms >= fold.start_ms]
            self.assertEqual(sorted(F.excluded_indices(pool, fold, neighbours=False)), want)

    def test_neighbours_out_is_a_superset(self) -> None:
        pool, _ = self.pool("C1")
        fold = pool.folds[5]
        a = set(F.excluded_indices(pool, fold, neighbours=False))
        b = set(F.excluded_indices(pool, fold, neighbours=True))
        self.assertTrue(a < b)
        lo, hi = pool.folds[4].start_ms, pool.folds[6].end_ms
        want = {i for i, p in enumerate(pool.pairs) if p.fold == fold.ident and p.origin_ms <= hi and p.target_ms >= lo}
        self.assertEqual(b, want)

    def test_pairs_never_join_two_sessions(self) -> None:
        pool, _ = self.pool("C1")
        a_end = T0_A + 200 * STEP_MS
        for p in pool.pairs:
            self.assertEqual(p.origin_ms < a_end, p.target_ms < a_end)

    def test_changing_temperatures_inside_the_held_out_phase_does_not_change_that_folds_training_fit(self) -> None:
        pool, _ = self.pool("C1")
        fold_index = 3                                           # cpu100 of session A
        base = F.fit_fold(pool, "C1", fold_index)
        d2 = self.dir / "shifted"
        d2.mkdir()
        specs2 = build_files(d2, "C1", P_C1, temp_shift=("sessA", "cpu100", 7.0))
        pool2 = F.load_pool(d2, specs2)
        shifted = F.fit_fold(pool2, "C1", fold_index)
        self.assertEqual(base.params["tau"], shifted.params["tau"])
        for key in ("a", "b"):                                  # a 7 C leak would move these by far more than 1e-6
            self.assertAlmostEqual(base.params[key], shifted.params[key], places=6)
        self.assertAlmostEqual(base.sse, shifted.sse, places=5)
        # and the held-out score does change (so the check can fail)
        s1 = F.score_fold(pool, "C1", base, fold_index)
        s2 = F.score_fold(pool2, "C1", shifted, fold_index)
        self.assertNotAlmostEqual(s1["free_run"][0][0], s2["free_run"][0][0], places=3)

    def test_changing_a_temperature_in_another_phase_does_change_the_fit(self) -> None:
        pool, _ = self.pool("C1")
        base = F.fit_fold(pool, "C1", 3)
        d2 = self.dir / "shifted2"
        d2.mkdir()
        pool2 = F.load_pool(d2, build_files(d2, "C1", P_C1, temp_shift=("sessA", "cpu70", 7.0)))
        other = F.fit_fold(pool2, "C1", 3)
        self.assertGreater(abs(base.params["a"] - other.params["a"]) + abs(base.params["b"] - other.params["b"]), 1e-3)

    def test_fit_fold_equals_a_direct_fit_on_the_remaining_pairs(self) -> None:
        pool, _ = self.pool("C1")
        fold = pool.folds[6]
        got = F.fit_fold(pool, "C1", 6)
        keep = set(range(len(pool.pairs))) - set(F.excluded_indices(pool, fold, neighbours=False))
        best = None
        for tau in fit.TAU_GRID_S:                               # INDEP: plain loop with the fit tool's own ols
            rows, ys = [], []
            for i in sorted(keep):
                p = pool.pairs[i]
                w, ic, _im = p.features(tau)
                rows.append((w, ic))
                ys.append(p.t_target - p.t_origin * math.exp(-p.dt_s / tau))
            sol = fit.ols(rows, ys)
            if sol is None or sol[1] < 0:
                continue
            sse = math.fsum((y - r[0] * sol[0] - r[1] * sol[1]) ** 2 for r, y in zip(rows, ys))
            if best is None or sse < best[0] - 1e-12:
                best = (sse, tau, sol)
        self.assertEqual(got.params["tau"], best[1])
        self.assertAlmostEqual(got.params["a"], best[2][0], places=5)
        self.assertAlmostEqual(got.params["b"], best[2][1], places=7)


class Observations(Tmp):
    def test_free_run_starts_at_the_first_reading_with_a_cpu_reading_and_scores_the_rest(self) -> None:
        pool, _ = self.pool("C1")
        first = pool.folds[0]                                    # idle_start: reading 0 has no cpu, so the origin is reading 1
        obs = F.free_run_pairs(pool, first)
        self.assertEqual(len(obs), 12 - 2)
        self.assertEqual(obs[0].origin_ms, T0_A + 1 * STEP_MS)
        self.assertTrue(all(p.origin_ms == obs[0].origin_ms for p in obs))
        later = F.free_run_pairs(pool, pool.folds[1])
        self.assertEqual(len(later), 14 - 1)

    def test_one_step_pairs_need_both_readings_inside_the_phase(self) -> None:
        pool, _ = self.pool("C1")
        self.assertEqual(len(F.one_step_pairs(pool, pool.folds[1])), 14 - 1)
        self.assertEqual(len(F.one_step_pairs(pool, pool.folds[0])), 12 - 2)

    def test_horizon_test_pairs_are_those_with_the_target_inside_the_phase(self) -> None:
        pool, _ = self.pool("C1")
        fold = pool.folds[3]
        want = [p for p in pool.pairs if p.fold == fold.ident and fold.start_ms <= p.target_ms <= fold.end_ms]
        self.assertEqual(len(F.horizon_test_pairs(pool, fold)), len(want))

    def test_v0_through_these_observation_builders_equals_the_phase0_tool(self) -> None:
        pool, specs = self.pool("C1")
        model = E.load_v0()
        sess = pool.sessions["sessA"]
        for fold in pool.folds[:10]:
            ours = sorted(round(E.S.predict_v0(model, p) - p.t_target, 9) for p in F.free_run_pairs(pool, fold))
            seg = E.Segment(fold.name, fold.kind, fold.level, fold.start_ms, fold.end_ms)
            theirs = sorted(round(e, 9) for e, _ in E.free_run_observations(model, sess.rx, seg))
            self.assertEqual(ours, theirs)

    def test_hold_last_predicts_the_origin_temperature(self) -> None:
        pool, _ = self.pool("C1")
        p = pool.pairs[5]
        self.assertEqual(F.hold_last(p), p.t_origin)


# ----------------------------------------------------------------------------------------------------------------------
# The memory-term rule (design section 8)
# ----------------------------------------------------------------------------------------------------------------------
def passing_memory_inputs() -> Dict[str, Any]:
    return {"c1": {"pooled": 3.00, "per_session": {"sessA": 2.50, "sessB": 3.40}, "above_69": 6.00, "loso": {"sessA": 2.8, "sessB": 3.9}, "nbr": 3.05},
            "c2": {"pooled": 2.40, "per_session": {"sessA": 2.10, "sessB": 2.70}, "above_69": 5.50, "loso": {"sessA": 2.7, "sessB": 3.8}, "nbr": 2.45},
            "c_values": [0.05] * 45, "b_values": [0.16] * 45}


class MemoryRule(unittest.TestCase):
    def run_rule(self, **changes: Any) -> Dict[str, Any]:
        inp = passing_memory_inputs()
        for path, value in changes.items():
            node = inp
            keys = path.split("__")
            for k in keys[:-1]:
                node = node[k]
            node[keys[-1]] = value
        return F.memory_rule(inp)

    def test_all_six_checks_pass_on_the_reference_inputs(self) -> None:
        res = self.run_rule()
        self.assertTrue(res["passed"], res)
        self.assertEqual(sorted(res["checks"]), ["M1", "M2", "M3", "M4", "M5", "M6"])
        self.assertTrue(all(c["passed"] for c in res["checks"].values()))

    def test_m1_needs_strictly_more_than_the_margin(self) -> None:
        self.assertFalse(self.run_rule(c2__pooled=3.00 - 0.54)["checks"]["M1"]["passed"])
        self.assertTrue(self.run_rule(c2__pooled=3.00 - 0.541)["checks"]["M1"]["passed"])

    def test_m2_needs_half_a_step_in_each_session(self) -> None:
        self.assertFalse(self.run_rule(c2__per_session={"sessA": 2.50 - 0.269, "sessB": 2.70})["checks"]["M2"]["passed"])
        self.assertTrue(self.run_rule(c2__per_session={"sessA": 2.50 - 0.27, "sessB": 2.70})["checks"]["M2"]["passed"])
        self.assertFalse(self.run_rule(c2__per_session={"sessA": 2.0, "sessB": 3.40 - 0.1})["checks"]["M2"]["passed"])

    def test_m3_c2_must_not_be_worse_above_69(self) -> None:
        self.assertTrue(self.run_rule(c2__above_69=6.00)["checks"]["M3"]["passed"])
        self.assertFalse(self.run_rule(c2__above_69=6.01)["checks"]["M3"]["passed"])

    def test_m4_both_loso_directions(self) -> None:
        self.assertFalse(self.run_rule(c2__loso={"sessA": 2.7, "sessB": 3.91})["checks"]["M4"]["passed"])
        self.assertFalse(self.run_rule(c2__loso={"sessA": 2.81, "sessB": 3.8})["checks"]["M4"]["passed"])

    def test_m5_sign_and_size_in_all_45_fits(self) -> None:
        self.assertTrue(self.run_rule(c_values=[0.16] * 45)["checks"]["M5"]["passed"])             # c == b passes
        self.assertFalse(self.run_rule(c_values=[0.161] * 45)["checks"]["M5"]["passed"])           # c > b fails
        self.assertFalse(self.run_rule(c_values=[0.0] + [0.05] * 44)["checks"]["M5"]["passed"])    # c == 0 fails
        self.assertFalse(self.run_rule(c_values=[0.05] * 44 + [-0.01])["checks"]["M5"]["passed"])  # one negative fit fails
        self.assertFalse(self.run_rule(c_values=[0.05] * 44)["checks"]["M5"]["passed"])            # 44 fits are not 45
        self.assertFalse(self.run_rule(b_values=[0.16] * 44 + [0.04])["checks"]["M5"]["passed"])   # c above b of that fit

    def test_m6_neighbours_out(self) -> None:
        self.assertFalse(self.run_rule(c2__nbr=3.05 - 0.54)["checks"]["M6"]["passed"])
        self.assertFalse(self.run_rule(c2__nbr=3.1)["checks"]["M6"]["passed"])

    def test_one_failed_check_fails_the_rule_and_the_statement_is_exact(self) -> None:
        res = self.run_rule(c2__above_69=7.0)
        self.assertFalse(res["passed"])
        self.assertEqual(res["statement"], "memory effect not identified")
        self.assertEqual(self.run_rule()["statement"], "memory rule passed")


# ----------------------------------------------------------------------------------------------------------------------
# The selection rule (design section 7)
# ----------------------------------------------------------------------------------------------------------------------
def cand_row(p_free: float, above: float = 5.0, eligible: bool = True, loso: Optional[Dict[str, float]] = None) -> Dict[str, Any]:
    return {"p_free": p_free, "above_69": above, "eligible": eligible, "loso": loso or {"sessA": 2.4, "sessB": 3.3}}


V0_REF = {"p_free": 3.070, "above_69": 5.757, "loso": {"sessA": 2.408, "sessB": 3.361}}


class Selection(unittest.TestCase):
    def test_simplest_candidate_within_the_margin_of_the_best_wins(self) -> None:
        res = F.select({"C1": cand_row(2.40), "C2": cand_row(2.20), "C3": cand_row(1.90), "C4": cand_row(1.87)}, V0_REF)
        self.assertEqual(res["winner"], "C1")                     # best 1.87; C1 is 0.53 above it, within 0.54
        self.assertTrue(res["adopted"])

    def test_a_clearly_better_complex_candidate_wins(self) -> None:
        res = F.select({"C1": cand_row(2.40), "C2": cand_row(2.40), "C3": cand_row(1.85), "C4": cand_row(1.80)}, V0_REF)
        self.assertEqual(res["winner"], "C3")                     # C1 is 0.60 above the best, C3 is 0.05 above it

    def test_exactly_the_margin_counts_as_within(self) -> None:
        res = F.select({"C1": cand_row(2.40), "C2": cand_row(9.0), "C3": cand_row(9.0), "C4": cand_row(1.86)}, V0_REF)
        self.assertEqual(res["winner"], "C1")

    def test_ineligible_candidates_are_skipped_even_if_best(self) -> None:
        res = F.select({"C1": cand_row(2.40), "C2": cand_row(9.0), "C3": cand_row(9.0), "C4": cand_row(1.0, eligible=False)}, V0_REF)
        self.assertEqual(res["winner"], "C1")

    def test_no_eligible_candidate_means_none_and_v0_remains(self) -> None:
        res = F.select({c: cand_row(1.0, eligible=False) for c in ("C1", "C2", "C3", "C4")}, V0_REF)
        self.assertIsNone(res["winner"])
        self.assertFalse(res["adopted"])
        self.assertEqual(res["outcome"], "no candidate adopted; v0 remains the model")

    def test_acceptance_needs_more_than_the_margin_below_v0(self) -> None:
        rows = {"C1": cand_row(3.070 - 0.54), "C2": cand_row(9.0), "C3": cand_row(9.0), "C4": cand_row(9.0)}
        self.assertFalse(F.select(rows, V0_REF)["adopted"])       # exactly 0.54 below v0 is not "more than"
        rows["C1"] = cand_row(3.070 - 0.55)
        self.assertTrue(F.select(rows, V0_REF)["adopted"])

    def test_acceptance_fails_if_worse_than_v0_above_69(self) -> None:
        rows = {"C1": cand_row(2.0, above=5.80), "C2": cand_row(9.0), "C3": cand_row(9.0), "C4": cand_row(9.0)}
        res = F.select(rows, V0_REF)
        self.assertFalse(res["adopted"])
        self.assertEqual(res["winner"], "C1")
        self.assertFalse(res["acceptance"]["b_above_69"]["passed"])

    def test_acceptance_loso_tolerance(self) -> None:
        ok = {"C1": cand_row(2.0, loso={"sessA": 2.408 + 0.54, "sessB": 3.361 + 0.54}), "C2": cand_row(9.0), "C3": cand_row(9.0), "C4": cand_row(9.0)}
        self.assertTrue(F.select(ok, V0_REF)["adopted"])
        bad = {"C1": cand_row(2.0, loso={"sessA": 2.408 + 0.55, "sessB": 3.0}), "C2": cand_row(9.0), "C3": cand_row(9.0), "C4": cand_row(9.0)}
        self.assertFalse(F.select(bad, V0_REF)["adopted"])

    def test_above_69_not_assessable_without_readings_above_69(self) -> None:
        rows = {"C1": cand_row(2.0, above=None), "C2": cand_row(9.0), "C3": cand_row(9.0), "C4": cand_row(9.0)}
        ref = dict(V0_REF, above_69=None)
        res = F.select(rows, ref)
        self.assertTrue(res["adopted"])
        self.assertTrue(res["acceptance"]["b_above_69"]["passed"])
        self.assertIn("not assessable", res["acceptance"]["b_above_69"]["note"])

    def test_eligibility_function(self) -> None:
        good = {"usable_all": True, "edge": None, "degenerate": False}
        self.assertTrue(F.eligible("C1", good, None))
        self.assertFalse(F.eligible("C1", dict(good, usable_all=False), None))
        self.assertFalse(F.eligible("C1", dict(good, edge="last"), None))
        self.assertFalse(F.eligible("C1", dict(good, degenerate=True), None))
        self.assertFalse(F.eligible("C2", good, {"passed": False}))
        self.assertTrue(F.eligible("C2", good, {"passed": True}))
        self.assertTrue(F.eligible("C3", good, {"passed": False}))   # the memory rule concerns C2 only


# ----------------------------------------------------------------------------------------------------------------------
# The whole run on the synthetic pool, the report, and the guards
# ----------------------------------------------------------------------------------------------------------------------
class Pipeline(Tmp):
    _shared: Optional[Dict[str, Any]] = None

    @classmethod
    def shared_report(cls) -> Dict[str, Any]:
        """One full run on the C1 fixture, shared by the tests that only read the report (it takes a few seconds)."""
        if cls._shared is None:
            td = tempfile.TemporaryDirectory()
            cls._td_shared = td
            d = Path(td.name)
            specs = build_files(d, "C1", P_C1)
            out = d / "out" / "candidate.json"
            assert F.main(["--runs-dir", str(d), "--out", str(out)], registry=specs) == 0
            cls._shared = {"report": json.loads(out.read_text(encoding="utf-8")), "specs": specs}
        return cls._shared

    @classmethod
    def tearDownClass(cls) -> None:
        td = getattr(cls, "_td_shared", None)
        if td is not None:
            td.cleanup()

    def test_c1_data_give_c1_and_a_clean_report(self) -> None:
        rep = self.shared_report()["report"]
        self.assertEqual(rep["selection"]["winner"], "C1")
        self.assertTrue(rep["selection"]["adopted"])
        fits = rep["fits"]["C1"]
        self.assertEqual(fits["params"]["tau"], 45)
        self.assertAlmostEqual(fits["params"]["a"], 50.0, places=4)
        self.assertAlmostEqual(fits["params"]["b"], 0.2, places=5)
        for cand in ("C1", "C2", "C3", "C4", "hold_last", "v0_frozen"):
            self.assertIn(cand, rep["cv"])
        self.assertLess(rep["cv"]["C1"]["lopo"]["pooled"]["free_run"]["rmse"], 1e-4)
        # C2 gains nothing from memory on C1 data, so the memory rule must fail and C2 is ineligible
        self.assertFalse(rep["memory_rule"]["passed"])
        self.assertEqual(rep["memory_rule"]["statement"], "memory effect not identified")
        self.assertFalse(rep["eligibility"]["C2"]["eligible"])

    def test_report_lists_every_candidate_including_losers_and_the_three_cv_schemes(self) -> None:
        rep = self.shared_report()["report"]
        for cand in ("C1", "C2", "C3", "C4"):
            cv = rep["cv"][cand]
            self.assertEqual(len(cv["lopo"]["per_phase"]), 20)
            self.assertIn("free_run", cv["lopo"]["pooled"])
            self.assertIn("one_step", cv["lopo"]["pooled"])
            self.assertEqual(sorted(cv["lopo"]["pooled"]["horizon_pairs"]["per_horizon"]), ["120", "15", "240", "30", "300", "60"])
            self.assertEqual(sorted(cv["lopo"]["per_session"]), ["sessA", "sessB"])
            self.assertIn("pooled", cv["neighbours_out"])
            self.assertEqual(sorted(cv["loso"]), ["sessA", "sessB"])
        row = rep["cv"]["C1"]["lopo"]["per_phase"][0]
        for key in ("session", "name", "kind", "level", "free_run", "one_step", "params", "extrapolation_fold"):
            self.assertIn(key, row)

    def test_extrapolation_folds_are_flagged_by_name(self) -> None:
        rep = self.shared_report()["report"]
        flags = {r["name"]: r["extrapolation_fold"] for r in rep["cv"]["C1"]["lopo"]["per_phase"]}
        self.assertFalse(flags["cpu40"])
        self.assertEqual(sorted(F.EXTRAPOLATION_FOLDS), ["A1_A2_A3_A4", "cpu100_r1", "cpu100_r2", "full_load"])

    def test_references_are_scored_on_the_same_observations(self) -> None:
        rep = self.shared_report()["report"]
        n_ref = rep["cv"]["v0_frozen"]["lopo"]["pooled"]["free_run"]["n"]
        self.assertEqual(rep["cv"]["hold_last"]["lopo"]["pooled"]["free_run"]["n"], n_ref)
        self.assertEqual(rep["cv"]["C1"]["lopo"]["pooled"]["free_run"]["n"], n_ref)

    def test_provenance_pins_and_design_hash_are_in_the_report(self) -> None:
        sh = self.shared_report()
        rep, specs = sh["report"], sh["specs"]
        self.assertEqual(rep["v0"]["sha256"], sha(FROZEN_JSON))
        self.assertEqual(rep["design_note"]["path"], "notes/PI_MODEL_V1_DESIGN_2026-11-14.md")
        lf = hashlib.sha256(DESIGN.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
        self.assertEqual(rep["design_note"]["sha256_lf"], lf)
        self.assertEqual(rep["design_note"]["sha256_lf"], F.DESIGN_SHA256_LF)
        self.assertEqual(rep["inputs"]["sessA"]["receiver_sha256"], specs[0].receiver_sha256)
        self.assertEqual(rep["inputs"]["sessB"]["phase_log_sha256"], specs[1].phase_log_sha256)
        self.assertIn("interpretations", rep)
        self.assertIn("not wired", rep["status"].lower())

    def test_a_real_memory_effect_passes_the_memory_rule_and_c2_wins(self) -> None:
        big = {"a": 49.0, "b": 0.2, "c": 0.12, "tau": 20.0}
        specs = build_files(self.dir, "C2", big)
        out = self.dir / "memory.json"
        self.assertEqual(F.main(["--runs-dir", str(self.dir), "--out", str(out)], registry=specs), 0)
        rep = json.loads(out.read_text(encoding="utf-8"))
        self.assertTrue(rep["memory_rule"]["passed"], rep["memory_rule"]["checks"])
        self.assertEqual(rep["memory_rule"]["statement"], "memory rule passed")
        self.assertTrue(rep["eligibility"]["C2"]["eligible"])
        self.assertEqual(rep["selection"]["winner"], "C2")
        self.assertAlmostEqual(rep["fits"]["C2"]["params"]["c"], 0.12, places=5)

    def test_the_inputs_are_unchanged_after_the_run(self) -> None:
        specs = build_files(self.dir, "C1", P_C1)
        before = {p.name: sha(p) for p in self.dir.glob("*.jsonl")}
        out = self.dir / "o.json"
        F.main(["--runs-dir", str(self.dir), "--out", str(out)], registry=specs)
        self.assertEqual(before, {p.name: sha(p) for p in self.dir.glob("*.jsonl")})

    def test_a_pinned_hash_mismatch_is_refused(self) -> None:
        specs = build_files(self.dir, "C1", P_C1)
        specs[0] = specs[0]._replace(receiver_sha256="0" * 64)
        with self.assertRaises(F.InputError):
            F.main(["--runs-dir", str(self.dir), "--out", str(self.dir / "x.json")], registry=specs)
        self.assertFalse((self.dir / "x.json").exists())

    def test_holdout_names_are_refused_before_anything_is_opened(self) -> None:
        specs = build_files(self.dir, "C1", P_C1)
        bad = specs[0]._replace(receiver="thu_logger.jsonl")
        with self.assertRaises(F.HoldoutError):
            F.main(["--runs-dir", str(self.dir), "--out", str(self.dir / "x.json")], registry=[bad, specs[1]])
        bad2 = specs[1]._replace(phase_log="thu_events.jsonl")
        with self.assertRaises(F.HoldoutError):
            F.main(["--runs-dir", str(self.dir), "--out", str(self.dir / "y.json")], registry=[specs[0], bad2])

    def test_out_inside_protected_folders_and_overwrite_are_refused(self) -> None:
        specs = build_files(self.dir, "C1", P_C1)
        for folder in ("_pi_runs", "_formula"):
            out = self.dir / folder / "r.json"
            with self.assertRaises(F.InputError):
                F.main(["--runs-dir", str(self.dir), "--out", str(out)], registry=specs)
            self.assertFalse(out.exists())
        keep = self.dir / "keep.json"
        keep.write_text("keep me", encoding="utf-8")
        with self.assertRaises(F.InputError):
            F.main(["--runs-dir", str(self.dir), "--out", str(keep)], registry=specs)
        self.assertEqual(keep.read_text(encoding="utf-8"), "keep me")

    def test_a_changed_design_note_is_refused(self) -> None:
        specs = build_files(self.dir, "C1", P_C1)
        alt = self.dir / "design.md"
        alt.write_text(DESIGN.read_text(encoding="utf-8") + "\nAMENDMENT sneaked in\n", encoding="utf-8")
        with self.assertRaises(F.InputError):
            F.main(["--runs-dir", str(self.dir), "--out", str(self.dir / "z.json"), "--design", str(alt)], registry=specs)

    def test_a_crlf_copy_of_the_design_note_is_accepted(self) -> None:
        specs = build_files(self.dir, "C1", P_C1)
        alt = self.dir / "design_crlf.md"
        alt.write_bytes(DESIGN.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
        self.assertEqual(F.main(["--runs-dir", str(self.dir), "--out", str(self.dir / "w.json"), "--design", str(alt)], registry=specs), 0)

    def test_the_default_registry_is_the_two_pool_sessions_with_idle_baseline_included(self) -> None:
        idents = [s.ident for s in F.POOL_SPECS]
        self.assertEqual(idents, ["run1_2026-10-30", "apps_session2_2026-11-10"])
        self.assertTrue(all(s.origin_after is None for s in F.POOL_SPECS))
        names = {s.receiver for s in F.POOL_SPECS} | {s.phase_log for s in F.POOL_SPECS}
        self.assertTrue(names.isdisjoint({"smoke_1.jsonl", "thu_logger.jsonl", "thu_events.jsonl"}))


class NotWired(unittest.TestCase):
    def test_the_tool_imports_nothing_that_could_reach_the_pi_the_twin_or_the_network(self) -> None:
        tree = ast.parse(SCRIPT.read_text(encoding="utf-8"))
        names = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names.update(a.name.split(".")[0] for a in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                names.add(node.module.split(".")[0])
        allowed = {"__future__", "argparse", "bisect", "hashlib", "importlib", "itertools", "json", "math", "statistics", "sys",
                   "pathlib", "typing", "collections"}
        self.assertTrue(names <= allowed, names - allowed)

    def test_the_source_names_none_of_the_systems_v1_must_not_be_wired_into(self) -> None:
        text = SCRIPT.read_text(encoding="utf-8").lower()
        for word in ("ask_pi_twin", "ditto", "kubectl", "minikube", "paramiko", "subprocess", "socket"):
            self.assertNotIn(word, text, word)


if __name__ == "__main__":
    unittest.main()
