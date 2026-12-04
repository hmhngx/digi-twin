"""Tests of scripts/pi_interval_stats.py, the pure functions behind the interval table pre-registered in
notes/PI_PHASE1_PREREG_2026-12-04.md (section 2).

EVERY INPUT IS SYNTHETIC (tests/blind_fakes.py). Nothing of notes/_pi_runs/ is read and nothing here is a measurement or a result.
Expected numbers are worked out by hand (HAND) or recomputed by the frozen evaluation tool itself on the same series (EVAL), which this
module must reproduce exactly.
"""
from __future__ import annotations

import importlib.util
import math
import random
import sys
import unittest
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))

import blind_fakes as F  # noqa: E402


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


S = _load(ROOT / "scripts" / "pi_interval_stats.py", "pi_interval_stats_under_test")
EV = S.EV
MODELS = [EV.Model("v0", 52.843074666732754, 0.16035806613933715, 20.0), EV.Model("v1", 52.15912398828632, 0.22606361010509693, 60.0)]


def build(sim: Dict[str, Any]):
    readings = EV.readings_from_receiver(sim["receiver"])
    pl = EV.parse_phase_log(sim["stimulus"])
    span = EV.span_of_phase_log(pl)
    ia, ic = EV.instants_run1(pl)
    blocks = EV.blocks_from_phases(pl)
    return readings, span, ia, ic, blocks, [b.start_ms for b in blocks]


def O(errs: Dict[str, float], change_c: float = 0.0, block: int = 0, strata=("F0:all",), steps: int = 0):
    return S.Origin(0, 0, tuple(strata), change_c, steps, errs, block)


class PinTests(unittest.TestCase):
    def test_pin_of_the_evaluation_tool_is_the_file(self):
        self.assertEqual(S.PIN_EVAL_TOOL, S.sha256_lf(ROOT / "scripts" / "eval_pi_next_value.py"))

    def test_a_wrong_pin_is_refused(self):
        with self.assertRaises(S.PinError):
            S._load_pinned("eval_pi_next_value.py", "pi_eval_wrong_pin_probe", "0" * 64)

    def test_registered_constants(self):
        self.assertEqual(S.GRID, (1, 2, 3, 5, 7, 10, 15, 20, 30, 50, 70, 100))
        self.assertEqual((S.BEAT_RATIO, S.LOSE_RATIO, S.MIN_EVIDENCE), (0.95, 1.05, 100))
        self.assertEqual((S.LOAD_REMOVED, S.LOAD_LEFTOVER, S.FORMULA_REMOVED, S.FORMULA_LEFTOVER), (0.5, 0.95, 0.25, 1.05))
        self.assertEqual((S.LEAN_MIN, S.SCATTER_MAX, S.BOOT_N, S.BOOT_SEED), (0.5, 0.2, 1000, 20261204))
        self.assertEqual(S.STEP_C, 0.538)


class PercentileTests(unittest.TestCase):
    def test_hand_values(self):                                           # HAND: position p * (n - 1), linear interpolation
        v = [1.0, 2.0, 3.0, 4.0, 5.0]
        self.assertAlmostEqual(S.pctl(v, 0.5), 3.0)
        self.assertAlmostEqual(S.pctl(v, 0.05), 1.2)                       # position 0.2
        self.assertAlmostEqual(S.pctl(v, 0.95), 4.8)                       # position 3.8
        self.assertAlmostEqual(S.pctl(v, 0.0), 1.0)
        self.assertAlmostEqual(S.pctl(v, 1.0), 5.0)
        self.assertAlmostEqual(S.pctl([0.0, 10.0], 0.9), 9.0)

    def test_one_value_and_none(self):
        self.assertEqual(S.pctl([7.0], 0.95), 7.0)
        self.assertIsNone(S.pctl([], 0.5))


class MetricTests(unittest.TestCase):
    def test_hand_metrics(self):                                           # HAND: errors 1, -1, 2
        m = S.error_metrics([1.0, -1.0, 2.0])
        self.assertEqual(m["n"], 3)
        self.assertAlmostEqual(m["mae"], 4.0 / 3.0)
        self.assertAlmostEqual(m["rmse"], math.sqrt(2.0))
        self.assertAlmostEqual(m["bias"], 2.0 / 3.0)
        self.assertEqual(m["within1"], 0.0)
        self.assertAlmostEqual(m["p5"], -0.8)                              # sorted -1, 1, 2: position 0.1 -> -1 + 2 * 0.1
        self.assertAlmostEqual(m["p95"], 1.9)                              # position 1.9 -> 1 + 1 * 0.9

    def test_within_one_step_is_inclusive_at_the_step(self):
        m = S.error_metrics([0.538, -0.538, 0.5381, 0.0])
        self.assertAlmostEqual(m["within1"], 0.75)

    def test_empty(self):
        self.assertEqual(S.error_metrics([])["n"], 0)
        self.assertIsNone(S.error_metrics([])["mae"])

    def test_derived_hand_numbers(self):                                   # HAND: ratio, removed share, leftover on the origins WITH an oracle
        os_ = [O({"hold_last": 2.0, "v0": 1.0, "v1": 1.0, "v0_oracle": 0.5}), O({"hold_last": -2.0, "v0": -1.0, "v1": -1.0, "v0_oracle": -0.5}),
               O({"hold_last": 4.0, "v0": 3.0, "v1": 3.0})]                 # no oracle on the third origin
        m = {v: S.error_metrics([o.errs[v] for o in os_ if v in o.errs]) for v in S.VARIANTS}
        d = S.derived(os_, "v0", m)
        self.assertAlmostEqual(d["ratio"], (5.0 / 3.0) / (8.0 / 3.0))      # model MAE over hold MAE on all three
        self.assertEqual(d["n_oracle"], 2)
        self.assertAlmostEqual(d["removed_share"], 0.5)                    # (1.0 - 0.5) / 1.0 on the two with oracle
        self.assertAlmostEqual(d["leftover_ratio"], 0.25)                  # 0.5 / 2.0
        self.assertIsNone(S.derived(os_, "v1", m)["removed_share"])        # no v1 oracle anywhere

    def test_scatter_and_lean_share(self):                                 # HAND: errors 1, 1, 3 -> bias 5/3, mean square 11/3
        os_ = [O({"hold_last": 0.0, "v0": e, "v1": e}) for e in (1.0, 1.0, 3.0)]
        m = {v: S.error_metrics([o.errs[v] for o in os_ if v in o.errs]) for v in S.VARIANTS}
        d = S.derived(os_, "v0", m)
        self.assertAlmostEqual(d["lean_share"], (25.0 / 9.0) / (11.0 / 3.0))
        self.assertAlmostEqual(d["scatter"], math.sqrt(11.0 / 3.0 - 25.0 / 9.0))
        self.assertIsNone(d["ratio"])                                      # hold-last MAE is zero: no ratio

    def test_cell_unchanged_and_natural_change(self):
        os_ = [O({"hold_last": 0.0, "v0": 0.0, "v1": 0.0}, change_c=c, steps=s) for c, s in ((0.0, 0), (0.538, 1), (-1.076, -2), (0.0, 0))]
        c = S.cell(os_)
        self.assertEqual(c["n"], 4)
        self.assertAlmostEqual(c["unchanged"], 0.5)
        self.assertAlmostEqual(c["natural_change"]["median"], (0.0 + 0.538) / 2)       # sorted 0, 0, 0.538, 1.076
        self.assertAlmostEqual(c["natural_change"]["p90"], 0.538 + (1.076 - 0.538) * 0.7)


class LabelTests(unittest.TestCase):
    def test_beats_label_boundaries(self):
        L = S.beats_label
        self.assertEqual(L(100, 0.95), "beats")
        self.assertEqual(L(100, 0.9500000004), "beats")                   # nine-decimal guard
        self.assertEqual(L(100, 0.951), "no clear difference")
        self.assertEqual(L(100, 1.0), "no clear difference")
        self.assertEqual(L(100, 1.0499999999), "loses")                   # rounds to 1.05
        self.assertEqual(L(100, 1.05), "loses")
        self.assertEqual(L(100, 2.0), "loses")
        self.assertEqual(L(99, 0.5), "not evaluable")
        self.assertEqual(L(100, None), "not evaluable")

    def test_crossover(self):
        g = S.GRID
        beats, loses = "beats", "loses"
        self.assertEqual(S.crossover({h: beats for h in g}), 1)
        self.assertEqual(S.crossover({**{h: loses for h in g}, 20: beats, 30: beats, 50: beats, 70: beats, 100: beats}), 20)
        self.assertEqual(S.crossover({**{h: loses for h in g}, 70: beats, 100: beats}), None)       # only 2 tested values from there on
        self.assertEqual(S.crossover({**{h: loses for h in g}, 50: beats, 70: beats, 100: beats}), 50)
        self.assertEqual(S.crossover({**{h: beats for h in g}, 70: loses}), None)                    # a loss after the candidate
        self.assertEqual(S.crossover({**{h: beats for h in g}, 7: "no clear difference"}), 10)
        self.assertEqual(S.crossover({h: "not evaluable" for h in g}), None)
        self.assertEqual(S.crossover({5: beats, 20: beats, 100: beats}, grid=(5, 20, 100)), 5)       # a sub-grid works

    def test_load_label(self):
        L = S.load_label
        self.assertEqual(L(0.5, 0.95), "load-limited")
        self.assertEqual(L(0.4999999, 0.9), "mixed")
        self.assertEqual(L(0.24, 0.9), "formula-limited")
        self.assertEqual(L(0.25, 0.9), "mixed")
        self.assertEqual(L(0.6, 1.05), "formula-limited")
        self.assertEqual(L(0.6, 1.0), "mixed")
        self.assertEqual(L(0.9, 0.5), "load-limited")
        self.assertIsNone(L(None, 0.5))
        self.assertIsNone(L(0.5, None))

    def test_lean_label_and_step(self):
        self.assertEqual(S.lean_label(0.5), "lean-dominated")
        self.assertEqual(S.lean_label(0.2), "scatter-dominated")
        self.assertEqual(S.lean_label(0.35), "mixed")
        self.assertIsNone(S.lean_label(None))
        self.assertTrue(S.step_limited(0.537))
        self.assertFalse(S.step_limited(0.538))
        self.assertIsNone(S.step_limited(None))


class BootstrapTests(unittest.TestCase):
    def _origins(self, per_block):
        """per_block: list of (hold_abs, v0_abs, v1_abs) per block, one origin each."""
        return [S.Origin(i, i, ("F0:all",), 0.0, 0, {"hold_last": h, "v0": a, "v1": b}, i) for i, (h, a, b) in enumerate(per_block)]

    def test_identical_blocks_give_the_exact_ratio(self):
        r = S.bootstrap_ratio_range(self._origins([(2.0, 1.0, 3.0)] * 5), 5)
        self.assertAlmostEqual(r["v0"]["p5"], 0.5)
        self.assertAlmostEqual(r["v0"]["p95"], 0.5)
        self.assertAlmostEqual(r["v1"]["p5"], 1.5)
        self.assertEqual(r["v0"]["resamples"], S.BOOT_N)

    def test_matches_an_independent_loop_with_the_registered_seed(self):          # INDEP: the registered protocol written out again
        per = [(1.0, 1.0, 2.0), (1.0, 3.0, 1.0), (2.0, 2.0, 2.0)]
        rng = random.Random(20261204)
        ratios = []
        for _ in range(1000):
            idx = [int(rng.random() * 3) for _ in range(3)]
            hold = sum(per[b][0] for b in idx)
            ratios.append(sum(per[b][1] for b in idx) / hold)
        ratios.sort()
        r = S.bootstrap_ratio_range(self._origins(per), 3)
        self.assertAlmostEqual(r["v0"]["p5"], S.pctl(ratios, 0.05))
        self.assertAlmostEqual(r["v0"]["p95"], S.pctl(ratios, 0.95))

    def test_deterministic_and_inside_the_block_ratios(self):
        per = [(1.0, 0.5, 1.0), (1.0, 2.0, 1.5), (1.0, 1.0, 0.8), (2.0, 1.0, 1.0)]
        a = S.bootstrap_ratio_range(self._origins(per), 4)
        b = S.bootstrap_ratio_range(self._origins(per), 4)
        self.assertEqual(a, b)
        self.assertLessEqual(a["v0"]["p5"], a["v0"]["p95"])
        self.assertGreaterEqual(a["v0"]["p5"], 0.5 / 1.0 - 1e-12)                  # no resample is below the smallest block ratio (0.5)
        self.assertLessEqual(a["v0"]["p95"], 2.0 + 1e-12)

    def test_different_seed_changes_the_range(self):
        rng = random.Random(11)
        per = [(1.0 + rng.random(), rng.random() * 2, rng.random() * 2) for _ in range(12)]
        a = S.bootstrap_ratio_range(self._origins(per), 12)
        b = S.bootstrap_ratio_range(self._origins(per), 12, seed=1)
        self.assertNotEqual(a["v0"], b["v0"])

    def test_no_blocks_and_origins_before_the_first_block(self):
        self.assertIsNone(S.bootstrap_ratio_range([], 0)["v0"]["p5"])
        os_ = self._origins([(1.0, 2.0, 3.0)])
        os_.append(S.Origin(9, 9, ("F0:all",), 0.0, 0, {"hold_last": 100.0, "v0": 0.0, "v1": 0.0}, -1))      # before the first block: ignored
        self.assertAlmostEqual(S.bootstrap_ratio_range(os_, 1)["v0"]["p5"], 2.0)

    def test_zero_hold_resamples_are_skipped(self):
        r = S.bootstrap_ratio_range(self._origins([(0.0, 1.0, 1.0)]), 1)
        self.assertEqual(r["v0"]["resamples"], 0)
        self.assertIsNone(r["v0"]["p5"])


class OriginTests(unittest.TestCase):
    def setUp(self):
        self.sim = F.simulate(seed=3, gaps={40: 2000, 200: 4000}, no_cpu=(60, 61))
        self.readings, self.span, self.ia, self.ic, self.blocks, self.starts = build(self.sim)

    def test_origins_reproduce_the_frozen_tools_horizon_metrics(self):          # EVAL
        for h in (2, 5, 20, 100):
            ev = EV.evaluate_horizon(self.readings, self.span, h, MODELS, self.ia, self.ic)
            origins = S.build_origins(self.readings, self.span, h, MODELS, self.ia, self.ic, self.starts)
            self.assertEqual(len(origins), ev["n_pairs"], h)
            cells = S.interval_cells(origins)
            for v in S.VARIANTS:
                for st in S.REGISTERED_STRATA:
                    want = ev["variants"][v][st]
                    got = cells[st]["variants"][v]
                    self.assertEqual(got["n"], want["n"], (h, v, st))
                    for key in ("mae", "rmse", "bias", "within1"):
                        if want["raw"][key] is None:
                            self.assertIsNone(got[key])
                        else:
                            self.assertAlmostEqual(got[key], want["raw"][key], places=12, msg=(h, v, st, key))

    def test_one_reading_reproduces_the_one_step_metrics(self):                  # EVAL
        pairs, _ = EV.eligible_pairs(self.readings, self.span)
        ev = EV.evaluate_one_step(pairs, MODELS, self.ia, self.ic, self.blocks)
        origins = S.build_origins(self.readings, self.span, 1, MODELS, self.ia, self.ic, self.starts)
        self.assertEqual(len(origins), len(pairs))
        cells = S.interval_cells(origins)
        for v in S.VARIANTS:
            for st in S.REGISTERED_STRATA:
                want = ev["variants"][v][st]
                self.assertEqual(cells[st]["variants"][v]["n"], want["n"], (v, st))
                if want["n"]:
                    self.assertAlmostEqual(cells[st]["variants"][v]["mae"], want["raw"]["mae"], places=12)
                    self.assertAlmostEqual(cells[st]["variants"][v]["bias"], want["raw"]["bias"], places=12)

    def test_unchanged_share_matches_the_persistence_of_the_frozen_tool(self):  # EVAL
        ev = EV.evaluate_horizon(self.readings, self.span, 5, MODELS, self.ia, self.ic)
        cells = S.interval_cells(S.build_origins(self.readings, self.span, 5, MODELS, self.ia, self.ic, self.starts))
        for st in S.REGISTERED_STRATA:
            p = ev["persistence"][st]
            if p["n"]:
                self.assertAlmostEqual(cells[st]["unchanged"], p["unchanged"] / p["n"], places=12)

    def test_only_the_registered_strata_exist(self):
        cells = S.interval_cells(S.build_origins(self.readings, self.span, 3, MODELS, self.ia, self.ic, self.starts))
        self.assertEqual(set(cells), set(S.REGISTERED_STRATA))
        for o in S.build_origins(self.readings, self.span, 3, MODELS, self.ia, self.ic, self.starts):
            self.assertTrue(all(s in S.REGISTERED_STRATA for s in o.strata))
            self.assertIn("F0:all", o.strata)

    def test_gap_and_missing_cpu_rules_by_hand(self):                           # HAND on a tiny series
        mk = lambda i, ms, cpu=1.0: EV.Reading(ms, F.on_lattice(50.0), cpu, 20.0)
        rd = [mk(0, 0, None), mk(1, 3000), mk(2, 6000), mk(3, 11000), mk(4, 14000), mk(5, 17000, None), mk(6, 20000)]
        # steps in ms: 3000, 3000, 5000 (a gap), 3000, 3000, 3000
        o2 = S.build_origins(rd, (0, 20000), 2, MODELS, [], [], [0])
        self.assertEqual([o.k for o in o2], [3, 4])                            # k=0 has no cpu; k=1 and k=2 cross the 5 s step
        # reading 5 has no cpu, and it lies in the window of k=3 (readings 3, 4, 5) and of k=4 (readings 4, 5, 6): no oracle for either
        self.assertFalse(any("v0_oracle" in o.errs for o in o2))
        o1 = S.build_origins(rd, (0, 20000), 1, MODELS, [], [], [0])
        self.assertEqual([o.k for o in o1], [1, 3, 4])                         # k=0 and k=5 have no cpu; k=2 crosses the 5 s step
        self.assertEqual([("v0_oracle" in o.errs) for o in o1], [True, True, False])   # the target of k=4 is reading 5, which has no cpu

    def test_span_limits_the_origins(self):
        mk = lambda ms: EV.Reading(ms, F.on_lattice(50.0), 1.0, 20.0)
        rd = [mk(i * 3000) for i in range(10)]
        o = S.build_origins(rd, (6000, 18000), 1, MODELS, [], [], [0])
        self.assertEqual([x.k for x in o], [2, 3, 4, 5])                       # origin and target both inside [6000, 18000]

    def test_blocks_are_assigned_by_the_time_of_the_origin(self):
        mk = lambda ms: EV.Reading(ms, F.on_lattice(50.0), 1.0, 20.0)
        rd = [mk(i * 3000) for i in range(10)]
        o = S.build_origins(rd, (0, 27000), 1, MODELS, [], [], [0, 9000, 18000])
        self.assertEqual([x.block for x in o], [0, 0, 0, 1, 1, 1, 2, 2, 2])

    def test_change_columns(self):
        t = [F.on_lattice(50.0 + 0.538 * d) for d in (0, 1, 1, 3)]
        rd = [EV.Reading(i * 3000, v, 1.0, 20.0) for i, v in enumerate(t)]
        o = S.build_origins(rd, (0, 9000), 1, MODELS, [], [], [0])
        self.assertEqual([x.change_steps for x in o], [1, 0, 2])
        self.assertAlmostEqual(o[2].change_c, 2 * 0.538)


class TableTests(unittest.TestCase):
    def test_table_and_classes_shape(self):
        sim = F.simulate(seed=5)
        readings, span, ia, ic, blocks, starts = build(sim)
        table = S.interval_table(readings, span, MODELS, ia, ic, starts)
        self.assertEqual(sorted(table), sorted(S.GRID))
        for h in S.GRID:
            f0 = table[h]["cells"]["F0:all"]
            self.assertEqual(f0["n"], table[h]["n_origins"])
            self.assertEqual(set(table[h]["bootstrap_f0"]), {"v0", "v1"})
        self.assertGreater(table[1]["n_origins"], table[100]["n_origins"])
        cl = S.f0_classes(table)
        self.assertEqual(set(cl["models"]), {"v0", "v1"})
        for m in ("v0", "v1"):
            self.assertEqual(set(cl["models"][m]["beats"]), set(S.GRID))
            self.assertIn(cl["models"][m]["crossover"], list(S.GRID) + [None])
        self.assertEqual(set(cl["step_limited"]), set(S.GRID))

    def test_load_and_lean_labels_need_100_origins(self):
        def fake(n):
            return {h: {"cells": {"F0:all": {"n": n, "variants": {"hold_last": {"mae": 1.0}},
                                              "derived": {m: {"ratio": 0.5, "removed_share": 0.9, "leftover_ratio": 0.5, "lean_share": 0.9}
                                                          for m in S.CAUSAL}}}} for h in S.GRID}
        short, enough = S.f0_classes(fake(99)), S.f0_classes(fake(100))
        for m in S.CAUSAL:
            self.assertTrue(all(v is None for v in short["models"][m]["load"].values()))
            self.assertTrue(all(v is None for v in short["models"][m]["lean"].values()))
            self.assertTrue(all(v == "load-limited" for v in enough["models"][m]["load"].values()))
            self.assertTrue(all(v == "lean-dominated" for v in enough["models"][m]["lean"].values()))
            self.assertTrue(all(v == "not evaluable" for v in short["models"][m]["beats"].values()))
            self.assertTrue(all(v == "beats" for v in enough["models"][m]["beats"].values()))

    def test_first_interval_at_or_above_one_step_is_the_first_unlimited_one(self):
        fake = {h: {"cells": {"F0:all": {"n": 150, "variants": {"hold_last": {"mae": mae}}, "derived": {m: {"ratio": 1.0, "removed_share": None,
                  "leftover_ratio": None, "lean_share": None} for m in S.CAUSAL}}}} for h, mae in zip(S.GRID, [0.4, 0.5, 0.53, 0.538, 0.9] + [1.0] * 7)}
        cl = S.f0_classes(fake)
        self.assertEqual(cl["first_interval_at_or_above_one_step"], 5)
        self.assertEqual([cl["step_limited"][h] for h in (1, 2, 3, 5)], [True, True, True, False])


if __name__ == "__main__":
    unittest.main()
