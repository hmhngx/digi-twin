"""Tests of scripts/diagnose_pi_errors.py, which runs the tests of notes/PI_ERROR_DIAGNOSIS_PLAN_2026-11-20.md (note B) once on the
recorded sessions: no fitting, no new model, only descriptive statistics and the frozen predictors of note A.

EVERY INPUT IS SYNTHETIC: made-up receiver and logger logs, phase and event logs, model files, a made-up design note, a made-up
note B and a made-up results file of the evaluator. Nothing of notes/_pi_runs/ is read and nothing here is a measurement or a result.
Expected numbers are worked out by hand (HAND) or recomputed by a second, plain implementation (INDEP). The tests check the tool
against note B, explanation by explanation.
"""
from __future__ import annotations

import builtins
import contextlib
import io
import json
import math
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any, Dict, List, Optional
from unittest import mock

import tests.test_eval_pi_next_value as TE
from tests.test_eval_pi_next_value import _load, series, T

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "diagnose_pi_errors.py"
D = _load(SCRIPT, "diagnose_pi_errors_under_test")
E = TE.E

S = 0.538
T01, T05, T005 = 0.1 * S, 0.5 * S, 0.05 * S
CON, INC, NOT = "CONSISTENT WITH", "INCONSISTENT WITH", "NOT DECIDABLE"
M0 = E.Model("v0", 50.0, 0.1, 20.0)
M1 = E.Model("v1", 49.0, 0.2, 60.0)


def pred(a, b, tau, temp, cpu, dt):
    ss = a + b * min(100.0, max(0.0, cpu))
    return ss + (temp - ss) * math.exp(-dt / tau)


class TestOptionsAndConstants(unittest.TestCase):
    def test_option_list_is_fixed(self):
        opts = sorted(o for a in D.build_parser()._actions for o in a.option_strings)
        self.assertEqual(opts, sorted(["-h", "--help", "--runs-dir", "--out-md", "--out-json"]))

    def test_constants_of_note_b(self):
        self.assertEqual(D.STEP_C, 0.538)
        self.assertEqual(D.MIN_N, 100)
        self.assertEqual((D.CONSISTENT, D.INCONSISTENT, D.NOT_DECIDABLE), (CON, INC, NOT))
        self.assertEqual(D.NOT_TESTABLE, "NOT TESTABLE")
        self.assertEqual(D.MIN_N, E.MIN_EVIDENCE)
        self.assertEqual(D.COOLING_T_C, E.COOLING_T_C)
        self.assertEqual(D.NEAR_IDLE_CPU_PCT, E.NEAR_IDLE_CPU_PCT)
        self.assertEqual(D.LATE_INSTANTS_S, (120, 300))
        self.assertEqual(D.IDLE_OFFSET_MS, 60_000)

    def test_pins(self):
        self.assertEqual(D.PINS["note_b"], "e41a3a6502a3deac0184fa59cbfb257fd156e900d39d32325c43e97ffc684ebf")
        self.assertEqual(D.PINS["eval_results_json"], "82583e668d0f54499cb3acf2a04c62d7f85800881541516f0065d9c6d4107b0f")
        self.assertEqual(D.PIN_EVAL_TOOL, "bb985ff5af3515096f3cfef673fb53884085fe1eb64809e425b1bca5e82cc715")
        self.assertEqual(D.PIN_ANALYZER, "e5b86fb0994931387118f10fd1393df6bb7502e8ce42461f2e2e25f6183d5e5f")
        for key in ("design_note", "v0", "v1", "run1_receiver", "run1_phases", "monday_receiver", "monday_phases", "saturday_logger", "saturday_events"):
            self.assertEqual(D.PINS[key], E.PINS[key])

    def test_the_committed_note_b_and_results_are_the_pinned_ones(self):
        self.assertEqual(TE.B.sha256_lf(ROOT / "notes" / "PI_ERROR_DIAGNOSIS_PLAN_2026-11-20.md"), D.PINS["note_b"])
        self.assertEqual(TE.B.sha256_lf(ROOT / "notes" / "PI_NEXT_VALUE_EVAL_RESULTS_2026-11-20.json"), D.PINS["eval_results_json"])

    def test_the_imported_tools_are_the_pinned_files(self):
        self.assertEqual(TE.B.sha256_lf(ROOT / "scripts" / "eval_pi_next_value.py"), D.PIN_EVAL_TOOL)
        self.assertEqual(TE.B.sha256_lf(ROOT / "scripts" / "analyze_pi_proc_trials.py"), D.PIN_ANALYZER)


class TestBands(unittest.TestCase):
    def test_cpu_band_edges_are_those_of_note_a(self):
        self.assertEqual(D._band_of(5.0), "F1:cpu<=5")
        self.assertEqual(D._band_of(5.01), "F1:5<cpu<=50")
        self.assertEqual(D._band_of(50.0), "F1:5<cpu<=50")
        self.assertEqual(D._band_of(50.01), "F1:cpu>50")
        self.assertEqual(D._band_of(0.0), "F1:cpu<=5")


class TestRuleE1(unittest.TestCase):
    GAPS = {"run1": 4.4, "monday": 3.7, "saturday": 5.5}
    BIAS = {"run1": (0.36, 173), "monday": (0.40, 137), "saturday": (0.60, 1924)}

    def test_consistent(self):
        self.assertEqual(D.classify_e1(self.GAPS, self.BIAS), CON)

    def test_boundaries_of_gap_and_bias(self):
        g = dict(self.GAPS, monday=S)
        self.assertEqual(D.classify_e1(g, self.BIAS), CON)                       # a gap of exactly one step
        g = dict(self.GAPS, monday=S - 1e-6)
        self.assertEqual(D.classify_e1(g, self.BIAS), NOT)
        b = dict(self.BIAS, run1=(T01, 173))
        self.assertEqual(D.classify_e1(self.GAPS, b), CON)                       # bias of exactly 0.1 step
        b = dict(self.BIAS, run1=(T01 - 1e-6, 173))
        self.assertEqual(D.classify_e1(self.GAPS, b), INC)

    def test_a_negative_small_bias_is_inconsistent_too(self):
        self.assertEqual(D.classify_e1(self.GAPS, dict(self.BIAS, saturday=(-0.02, 1924))), INC)
        self.assertEqual(D.classify_e1(self.GAPS, dict(self.BIAS, saturday=(-0.4, 1924))), NOT)       # a large cooling bias is not "no bias"

    def test_evidence_counts(self):
        # fewer than 100 idle-regime pairs: a small bias does not make it inconsistent, and a good bias does not make it consistent
        self.assertEqual(D.classify_e1(self.GAPS, dict(self.BIAS, run1=(0.0, 99))), NOT)
        self.assertEqual(D.classify_e1(self.GAPS, dict(self.BIAS, run1=(0.36, 99))), NOT)
        self.assertEqual(D.classify_e1(self.GAPS, dict(self.BIAS, run1=(0.0, 100))), INC)


class TestRuleE2(unittest.TestCase):
    def lists(self, a_m, a_s, e_m, e_s):
        return {"monday": a_m, "saturday": a_s}, {"monday": e_m, "saturday": e_s}

    def test_consistent_needs_both_the_rise_and_the_error(self):
        a, e = self.lists([S] * 5 + [0.0] * 2, [S] * 4 + [0.0] * 2, [-S] * 5 + [0.0] * 2, [-S] * 4 + [0.0] * 2)
        self.assertEqual(D.classify_e2(a, e), CON)
        a, e = self.lists([S] * 5 + [0.0] * 2, [S] * 4 + [0.0] * 2, [-S] * 4 + [0.0] * 3, [-S] * 4 + [0.0] * 2)
        self.assertEqual(D.classify_e2(a, e), NOT)                                # only 4 of 7 errors reach -1 step
        a, e = self.lists([S] * 5 + [0.0] * 2, [S] * 3 + [0.0] * 3, [-S] * 5 + [0.0] * 2, [-S] * 4 + [0.0] * 2)
        self.assertEqual(D.classify_e2(a, e), NOT)                                # only 3 of 6 Saturday rises reach 1 step

    def test_inconsistent_when_the_late_rise_is_mostly_small(self):
        a, e = self.lists([0.2] * 5 + [1.0] * 2, [0.2] * 4 + [1.0] * 2, [0.0] * 7, [0.0] * 6)
        self.assertEqual(D.classify_e2(a, e), INC)
        a, e = self.lists([T05 - 1e-6] * 5 + [1.0] * 2, [T05] * 4 + [1.0] * 2, [0.0] * 7, [0.0] * 6)
        self.assertEqual(D.classify_e2(a, e), NOT)                                # exactly 0.5 step is not below 0.5 step

    def test_error_boundary_is_minus_one_step(self):
        a, e = self.lists([S] * 7, [S] * 6, [-S] * 7, [-S] * 6)
        self.assertEqual(D.classify_e2(a, e), CON)
        a, e = self.lists([S] * 7, [S] * 6, [-S + 1e-6] * 7, [-S] * 6)
        self.assertEqual(D.classify_e2(a, e), NOT)

    def test_too_few_holds_cannot_decide(self):
        a, e = self.lists([S] * 4, [S] * 6, [-S] * 4, [-S] * 6)
        self.assertEqual(D.classify_e2(a, e), NOT)


class TestRuleE3(unittest.TestCase):
    def test_phenomenon(self):
        self.assertEqual(D.classify_e3_phenomenon(True, 0.0), CON)
        self.assertEqual(D.classify_e3_phenomenon(True, T01 - 1e-6), CON)
        self.assertEqual(D.classify_e3_phenomenon(True, -(T01 - 1e-6)), CON)
        self.assertEqual(D.classify_e3_phenomenon(True, T01), NOT)               # the predicted changes differ by 0.1 step or more
        self.assertEqual(D.classify_e3_phenomenon(True, -T01), NOT)
        self.assertEqual(D.classify_e3_phenomenon(True, -9.9), NOT)
        self.assertEqual(D.classify_e3_phenomenon(False, 0.0), INC)
        self.assertEqual(D.classify_e3_phenomenon(False, 9.9), INC)
        self.assertEqual(D.classify_e3_phenomenon(None, 0.0), NOT)

    def test_cores(self):
        big = [0.0, 0.0, 6.0, 0.0]
        small = [0.5, 1.0, 0.0, 0.2]
        self.assertEqual(D.classify_e3_cores([big, big]), CON)
        self.assertEqual(D.classify_e3_cores([[0, 0, 5.0, 0], big]), NOT)         # exactly 5 points is not more than 5
        self.assertEqual(D.classify_e3_cores([small, small]), INC)
        self.assertEqual(D.classify_e3_cores([[1.0, 1.0, 1.0, 1.0], small]), INC)  # no more than 1 point at every rank
        self.assertEqual(D.classify_e3_cores([[1.0, 1.0, 1.1, 1.0], small]), NOT)
        self.assertEqual(D.classify_e3_cores([big, small]), NOT)
        self.assertEqual(D.classify_e3_cores([big]), NOT)                         # a pair of replicates is missing
        self.assertEqual(D.classify_e3_cores([]), NOT)


def cell(values):
    return {"values": {k: {"n": n, "bias": b} for k, (n, b) in values.items()}}


class TestRuleCells(unittest.TestCase):
    """E4 (b) and E6 (b): split a cell by a value and compare the biases of the sub-cells that hold at least 100 pairs."""

    def test_consistent_when_two_big_subcells_differ_by_a_step(self):
        self.assertEqual(D.classify_cells([cell({600000: (150, 0.0), 1400000: (120, S)})]), CON)
        self.assertEqual(D.classify_cells([cell({600000: (150, 0.0), 1400000: (120, S - 1e-6)})]), NOT)

    def test_inconsistent_when_all_evaluable_cells_differ_by_less_than_a_tenth(self):
        self.assertEqual(D.classify_cells([cell({600000: (150, 0.0), 1400000: (120, T01 - 1e-6)})]), INC)
        self.assertEqual(D.classify_cells([cell({600000: (150, 0.0), 1400000: (120, T01)})]), NOT)

    def test_exactly_100_pairs_is_enough(self):
        self.assertEqual(D.classify_cells([cell({1: (100, 0.0), 2: (100, S)})]), CON)

    def test_a_cell_with_a_subcell_under_100_pairs_is_not_evaluable(self):
        self.assertEqual(D.classify_cells([cell({600000: (150, 0.0), 1400000: (99, 5.0)})]), NOT)
        self.assertEqual(D.classify_cells([cell({600000: (150, 0.0)})]), NOT)
        self.assertEqual(D.classify_cells([]), NOT)

    def test_one_consistent_cell_is_enough_and_one_inconsistent_is_not(self):
        big = cell({1: (150, 0.0), 2: (150, 1.0)})
        small = cell({1: (150, 0.0), 2: (150, 0.01)})
        self.assertEqual(D.classify_cells([small, big]), CON)
        self.assertEqual(D.classify_cells([small, small]), INC)
        self.assertEqual(D.classify_cells([small, cell({1: (150, 0.0), 2: (150, 0.3)})]), NOT)   # a mixed picture

    def test_three_subcells_use_the_largest_difference(self):
        self.assertEqual(D.classify_cells([cell({1: (150, 0.0), 2: (150, 0.02), 3: (150, 0.6)})]), CON)


class TestRuleE5(unittest.TestCase):
    def test_resolution_share(self):
        self.assertEqual(D.classify_e5a({"run1": 0.827, "monday": 0.854, "saturday": 0.868}), CON)
        self.assertEqual(D.classify_e5a({"run1": 0.80, "monday": 0.85, "saturday": 0.87}), CON)
        self.assertEqual(D.classify_e5a({"run1": 0.799, "monday": 0.85, "saturday": 0.87}), NOT)

    def test_alignment(self):
        first = {"run1": 0.06, "monday": 0.06, "saturday": 0.0}
        later = {"run1": 0.02, "monday": 0.02, "saturday": 0.0}
        self.assertEqual(D.classify_e5b(first, later), CON)
        self.assertEqual(D.classify_e5b({"run1": 0.06, "monday": 0.053, "saturday": 0.0}, later), NOT)   # 0.053 < 0.1 step (0.0538)
        self.assertEqual(D.classify_e5b(first, {"run1": 0.03, "monday": 0.02, "saturday": 0.0}), NOT)    # not less than half: 0.03 = half of 0.06
        self.assertEqual(D.classify_e5b({"run1": 0.043, "monday": 0.026, "saturday": 0.01}, later), NOT)  # 0.043 >= 0.05 step (0.0269)
        self.assertEqual(D.classify_e5b({"run1": 0.023, "monday": 0.014, "saturday": 0.005}, later), INC)
        self.assertEqual(D.classify_e5b({"run1": T005 - 1e-6, "monday": 0.0, "saturday": -0.1}, later), INC)
        self.assertEqual(D.classify_e5b({"run1": T005, "monday": 0.0, "saturday": 0.0}, later), NOT)

    def test_own_load_effect(self):
        self.assertEqual(D.classify_e5c({"v0": 0.0122, "v1": 0.0060}), INC)
        self.assertEqual(D.classify_e5c({"v0": T01, "v1": 0.0060}), NOT)
        self.assertEqual(D.classify_e5c({"v0": T01 - 1e-6, "v1": T01 - 1e-6}), INC)


class TestRuleE6(unittest.TestCase):
    def test_idle_and_load_bands_are_reported_separately(self):
        bands = {"F1:cpu<=5": (91.0, 1991), "F1:5<cpu<=50": (4.0, 606), "F1:cpu>50": (None, 0)}
        self.assertEqual(D.classify_e6a(bands), {"at_idle": CON, "under_load": INC})

    def test_boundaries(self):
        b = lambda i, m, h: {"F1:cpu<=5": (i, 200), "F1:5<cpu<=50": (m, 200), "F1:cpu>50": (h, 200)}
        self.assertEqual(D.classify_e6a(b(20.0, 4.99, 4.99)), {"at_idle": CON, "under_load": INC})
        self.assertEqual(D.classify_e6a(b(19.99, 5.0, 4.0)), {"at_idle": NOT, "under_load": NOT})
        self.assertEqual(D.classify_e6a(b(4.0, 4.0, 4.0)), {"at_idle": NOT, "under_load": INC})     # note B names no inconsistent clause for the idle band
        self.assertEqual(D.classify_e6a(b(30.0, 25.0, 4.0)), {"at_idle": CON, "under_load": CON})

    def test_evidence(self):
        bands = {"F1:cpu<=5": (91.0, 99), "F1:5<cpu<=50": (4.0, 99), "F1:cpu>50": (1.0, 0)}
        self.assertEqual(D.classify_e6a(bands), {"at_idle": NOT, "under_load": NOT})


class TestRuleE7(unittest.TestCase):
    def test_consistent(self):
        self.assertEqual(D.classify_e7([-0.6, -0.7], [0.0, 0.0], [-S] * 5 + [0.0]), CON)

    def test_boundaries(self):
        self.assertEqual(D.classify_e7([-T05, -T05], [0.0, 0.0], [-T05] * 5 + [0.0]), CON)
        self.assertEqual(D.classify_e7([-T05 + 1e-6, -1.0], [0.0, 0.0], [-T05] * 6), NOT)
        self.assertEqual(D.classify_e7([-1.0, -1.0], [0.0, 0.0], [-T05] * 4 + [0.0, 0.0]), NOT)     # 4 of 6 holds
        self.assertEqual(D.classify_e7([-1.0, -1.0], [-0.4, -0.2], [-T05] * 5 + [0.0]), CON)       # relative to the mean of the controls: -0.7

    def test_inconsistent_when_both_windows_match_the_controls(self):
        self.assertEqual(D.classify_e7([0.05, -0.05], [0.0, 0.0], [0.0] * 6), INC)
        self.assertEqual(D.classify_e7([0.05, -T01], [0.0, 0.0], [0.0] * 6), NOT)
        self.assertEqual(D.classify_e7([0.05, 0.0], [0.5, 0.5], [0.0] * 6), NOT)

    def test_missing_windows(self):
        self.assertEqual(D.classify_e7([-1.0], [0.0, 0.0], [-S] * 6), NOT)
        self.assertEqual(D.classify_e7([-1.0, -1.0], [], [-S] * 6), NOT)


def grp(n, mae_c, mae_o):
    return {"n": n, "mae_causal": mae_c, "mae_oracle": mae_o}


class TestRuleE8(unittest.TestCase):
    def sess(self, no_c, with_c, no_o, with_o, n=150):
        return {"no_change": grp(n, no_c, no_o), "with_change": grp(n, with_c, with_o)}

    def test_consistent_in_two_sessions(self):
        good = self.sess(1.0, 2.0, 0.9, 1.4)            # excess 1.0 >= 0.538; the oracle's excess 0.5 <= half of 1.0
        self.assertEqual(D.classify_e8_horizon({"run1": good, "monday": good, "saturday": None}), CON)
        self.assertEqual(D.classify_e8_horizon({"run1": good, "monday": None, "saturday": None}), NOT)

    def test_the_oracle_must_remove_half_of_the_excess(self):
        weak = self.sess(1.0, 2.0, 1.0, 1.6)            # oracle excess 0.6 > 0.5
        good = self.sess(1.0, 2.0, 0.9, 1.4)
        self.assertEqual(D.classify_e8_horizon({"run1": good, "monday": weak, "saturday": None}), NOT)
        edge = self.sess(1.0, 1.0 + S, 1.0, 1.0 + S / 2)
        self.assertEqual(D.classify_e8_horizon({"run1": edge, "monday": edge, "saturday": None}), CON)

    def test_inconsistent_when_every_evaluable_excess_is_small(self):
        small = self.sess(1.0, 1.0 + T05 - 1e-6, 1.0, 1.0)
        self.assertEqual(D.classify_e8_horizon({"run1": small, "monday": small, "saturday": None}), INC)
        self.assertEqual(D.classify_e8_horizon({"run1": small, "monday": self.sess(1.0, 1.0 + T05, 1.0, 1.0), "saturday": None}), NOT)

    def test_an_excess_between_half_a_step_and_a_step_decides_nothing(self):
        mid = self.sess(1.0, 1.3, 1.0, 1.0)             # excess 0.3: not >= 1 step (0.538), not < 0.5 step (0.269)
        self.assertEqual(D.classify_e8_horizon({"run1": mid, "monday": mid, "saturday": None}), NOT)

    def test_groups_under_100_pairs_are_not_evaluable(self):
        thin = self.sess(1.0, 3.0, 0.9, 1.0, n=99)
        self.assertEqual(D.classify_e8_horizon({"run1": thin, "monday": thin, "saturday": thin}), NOT)

    def test_all_horizons_must_agree_for_a_model(self):
        self.assertEqual(D.classify_e8({"20": CON, "100": CON}), CON)
        self.assertEqual(D.classify_e8({"20": INC, "100": INC}), INC)
        self.assertEqual(D.classify_e8({"20": CON, "100": INC}), NOT)
        self.assertEqual(D.classify_e8({"20": CON, "100": NOT}), NOT)


class TestRuleE9(unittest.TestCase):
    def levels(self, rises, cpus=(25.0, 53.0, 78.0, 100.0)):
        return [{"cpu": c, "rise": r} for c, r in zip(cpus, rises)]

    def test_convex_with_the_saturday_check(self):
        lv = self.levels([6.0, 12.0, 24.0, 40.0])        # slopes 0.214, 0.48, 0.727 per point: increasing
        self.assertEqual(D.classify_e9(lv, 6.0), CON)
        self.assertEqual(D.classify_e9(lv, 6.0 + S), CON)
        self.assertEqual(D.classify_e9(lv, 6.0 + S + 1e-6), NOT)
        self.assertEqual(D.classify_e9(lv, None), NOT)
        self.assertEqual(D.classify_e9(lv, 6.0 - S), CON)
        self.assertEqual(D.classify_e9(lv, 6.0 - S - 1e-6), NOT)                  # the Saturday windows must lie within 1 step on either side

    def test_linear_is_inconsistent(self):
        lv = self.levels([2.5, 5.3, 7.8, 10.0], (25.0, 50.0, 75.0, 100.0))            # slopes per 25 points: 2.8, 2.5, 2.2: spread 0.6 > 0.0538
        self.assertEqual(D.classify_e9(lv, 2.5), NOT)
        lv = self.levels([2.5, 5.0, 7.5, 10.0], (25.0, 50.0, 75.0, 100.0))            # identical slopes
        self.assertEqual(D.classify_e9(lv, 2.5), INC)
        lv = self.levels([2.5, 5.0, 7.5, 10.0 + T01 - 1e-6], (25.0, 50.0, 75.0, 100.0))
        self.assertEqual(D.classify_e9(lv, 2.5), INC)
        lv = self.levels([2.5, 5.0, 7.5, 10.0 + T01 + 1e-6], (25.0, 50.0, 75.0, 100.0))
        self.assertEqual(D.classify_e9(lv, 2.5), NOT)

    def test_a_missing_level_or_equal_cpu_cannot_decide(self):
        self.assertEqual(D.classify_e9([{"cpu": 25.0, "rise": 6.0}] * 3, 6.0), NOT)
        self.assertEqual(D.classify_e9(self.levels([6.0, 12.0, 24.0, 40.0], (25.0, 25.0, 78.0, 100.0)), 6.0), NOT)


class TestRuleE10E11(unittest.TestCase):
    def test_e10(self):
        L = {"run1": 48.44, "monday": 49.18, "saturday": 47.32}                     # range 1.86 C = 3.45 steps
        self.assertEqual(D.classify_e10(L, [47.4, 47.6, 47.5]), CON)                  # pre-window range 0.2: 1.86 >= 0.4
        self.assertEqual(D.classify_e10(L, [47.4, 48.4]), NOT)                        # pre-window range 1.0: 1.86 < 2.0
        self.assertEqual(D.classify_e10(L, [47.4, 48.4 - 0.07]), CON)                 # range 0.93: 1.86 >= 1.86
        self.assertEqual(D.classify_e10({"run1": 48.0, "monday": 48.0 + T05 - 1e-6, "saturday": 48.0}, [47.0, 47.1]), INC)
        self.assertEqual(D.classify_e10({"run1": 48.0, "monday": 48.0 + T05, "saturday": 48.0}, [47.0, 47.0]), NOT)   # not below 0.5 step, not 1 step
        self.assertEqual(D.classify_e10(L, [47.4]), NOT)                              # one pre-window mean has no range

    def test_e11(self):
        ok = {1: 0.0, 5: 0.1, 20: 0.3, 100: 1.0}
        ok2 = {1: -0.02, 5: -0.02, 20: 0.1, 100: 0.162}
        bad = {1: -0.1, 5: -0.4, 20: -0.4, 100: 1.5}                                 # not non-decreasing
        self.assertEqual(D.classify_e11({"run1": ok, "monday": ok2, "saturday": bad}), CON)
        self.assertEqual(D.classify_e11({"run1": ok, "monday": bad, "saturday": bad}), NOT)
        edge = {1: T01 - 1e-6, 5: T01 - 1e-6, 20: T01, 100: T01}
        self.assertEqual(D.classify_e11({"run1": edge, "monday": edge, "saturday": bad}), CON)
        self.assertEqual(D.classify_e11({"run1": {1: T01, 5: T01, 20: T01, 100: T01}, "monday": {1: T01, 5: T01, 20: T01, 100: T01}, "saturday": bad}), NOT)   # skill 0.1 step at h = 1 is not below 0.1 step
        late = {1: 0.0, 5: 0.0, 20: 0.0, 100: T01 - 1e-6}
        self.assertEqual(D.classify_e11({"run1": late, "monday": late, "saturday": late}), INC)
        early = {1: T01, 5: 0.3, 20: 0.3, 100: 0.3}
        self.assertEqual(D.classify_e11({"run1": early, "monday": late, "saturday": late}), INC)
        self.assertEqual(D.classify_e11({"run1": ok, "monday": late, "saturday": late}), NOT)


class TestHelpers(unittest.TestCase):
    def test_nearest_and_last_at_or_before(self):
        rs = series([3] * 6, [0.5] * 6)
        self.assertEqual(D.nearest_reading(rs, 4400), 1)
        self.assertEqual(D.nearest_reading(rs, 4500), 1)             # a tie goes to the earlier reading
        self.assertEqual(D.nearest_reading(rs, 4501), 2)
        self.assertEqual(D.nearest_reading(rs, -50_000), 0)
        self.assertEqual(D.nearest_reading(rs, 90_000), 5)
        self.assertEqual(D.last_at_or_before(rs, 3000), 1)
        self.assertEqual(D.last_at_or_before(rs, 2999), 0)
        self.assertIsNone(D.last_at_or_before(rs, -1))

    def test_idle_level_window_starts_60_s_after_the_start(self):
        rs = series([3, 3, 4, 4, 5, 5], [None, 1.0, 1.0, 3.0, 3.0, 5.0])
        # window [start + 60 s, end] = [3000, 12000]: readings 1..4
        lv = D.idle_level(rs, -57_000, 12_000)
        self.assertEqual(lv["n"], 4)
        self.assertAlmostEqual(lv["temp"], (T(3) + T(4) + T(4) + T(5)) / 4, places=9)
        self.assertAlmostEqual(lv["cpu"], 2.0, places=9)
        self.assertIsNone(D.idle_level(rs, 100_000, 200_000)["temp"])

    def test_regime_stats_numbers(self):
        rs = series([3, 4, 4, 4, 5, 6], [None, 0.2, 0.2, 60.0, 60.0, 0.2])
        pairs, _ = E.eligible_pairs(rs, (0, 12_000))                         # HAND: pairs k = 1, 2, 3 (k = 4 would end at 15000, after the span)
        self.assertEqual([p.i for p in pairs], [1, 2, 3])
        idle = D.regime_stats(pairs, M0, "idle")
        ks = [p.i for p in pairs if p.a.cpu <= 5.0 and p.a.temp < 52.0]
        self.assertEqual(ks, [1, 2])                                          # k = 3 has cpu 60
        self.assertEqual(idle["n"], 2)
        pc = [pred(50, 0.1, 20, rs[k].temp, rs[k].cpu, 3.0) - rs[k].temp for k in ks]
        ac = [rs[k + 1].temp - rs[k].temp for k in ks]
        self.assertAlmostEqual(idle["mean_pred_change"], sum(pc) / len(ks), places=9)
        self.assertAlmostEqual(idle["mean_actual_change"], sum(ac) / len(ks), places=9)
        self.assertAlmostEqual(idle["bias"], idle["mean_pred_change"] - idle["mean_actual_change"], places=9)
        cooling = D.regime_stats(pairs, M0, "cooling")
        self.assertEqual(cooling["n"], 0)
        self.assertIsNone(cooling["bias"])

    def test_regime_membership_uses_cpu_k_and_the_cooling_boundary(self):
        rs = [E.Reading(0, T(10), 5.0, 22.0), E.Reading(3000, T(10), 5.0, 22.0), E.Reading(6000, T(11), 5.01, 22.0), E.Reading(9000, T(11), 1.0, 22.0),
              E.Reading(12000, T(11), 1.0, 22.0)]
        pairs, _ = E.eligible_pairs(rs, (0, 12000))
        # k=0: cpu 5.0, T 51.54 -> idle; k=1: cpu 5.0, T 51.54 -> idle; k=2: cpu 5.01 -> neither; k=3: cpu 1, T 52.078 -> cooling
        self.assertEqual(D.regime_stats(pairs, M0, "idle")["n"], 2)
        self.assertEqual(D.regime_stats(pairs, M0, "cooling")["n"], 1)

    def test_free_run_path_steps_through_the_realised_cpu(self):
        rs = series([3, 4, 4, 5], [None, 10.0, 30.0, 20.0])
        path = D.free_run_path(M0, rs, 0, 3)
        t, want = rs[0].temp, [rs[0].temp]
        for j, c in ((0, 10.0), (1, 30.0), (2, 20.0)):
            t = pred(50, 0.1, 20, t, c, 3.0)
            want.append(t)
        self.assertEqual(len(path), 4)
        for a, b in zip(path, want):
            self.assertAlmostEqual(a, b, places=9)
        rs[2] = E.Reading(rs[2].t_ms, rs[2].temp, None, 22.0)
        self.assertIsNone(D.free_run_path(M0, rs, 0, 3))

    def test_late_rise_by_hand(self):
        idx = [10] * 41 + [11] * 59 + [12] * 11              # 111 readings, t = 0 .. 330000
        cpu: List[Optional[float]] = [None] + [30.0] * 110
        rs = series(idx, cpu)
        lr = D.late_rise(rs, [M0, M1], 0)
        self.assertEqual((lr["i0"], lr["i120"], lr["i300"]), (0, 40, 100))
        self.assertAlmostEqual(lr["actual"], T(12) - T(10), places=9)           # reading 40 is idx 10 (the last of the first 41), reading 100 is idx 12
        t = rs[0].temp
        path = [t]
        for j in range(100):
            t = pred(50, 0.1, 20, t, 30.0, 3.0)
            path.append(t)
        want = (path[100] - path[40]) - lr["actual"]
        self.assertAlmostEqual(lr["error"]["v0"], want, places=9)

    def test_late_rise_uses_the_reading_at_or_before_the_start_and_the_nearest_instants(self):
        rs = series([10] * 120, [None] + [30.0] * 119, t0=1000)
        lr = D.late_rise(rs, [M0], 5000)                       # last reading at or before 5000 is reading 1 (t = 4000)
        self.assertEqual(lr["i0"], 1)
        self.assertEqual(lr["i120"], D.nearest_reading(rs, 125_000))
        self.assertEqual(lr["i300"], D.nearest_reading(rs, 305_000))
        self.assertIsNone(D.late_rise(rs, [M0], 400_000))      # the instants lie beyond the data

    def test_hold_level_by_hand(self):
        idx = [3 + i // 2 for i in range(112)]                   # the temperature keeps rising, also in the last 60 s
        rs = series(idx, [None] + [20.0 + (i % 2) for i in range(len(idx) - 1)])
        lv = D.hold_level(rs, 0, 300_000)
        last60 = [r.temp for r in rs if 240_000 <= r.t_ms <= 300_000]
        cpus = [r.cpu for r in rs if 0 <= r.t_ms <= 300_000 and r.cpu is not None]
        self.assertAlmostEqual(lv["rise"], sum(last60) / len(last60) - rs[0].temp, places=9)
        self.assertAlmostEqual(lv["cpu"], sum(cpus) / len(cpus), places=9)

    def test_horizon_origins_agree_with_the_evaluator(self):
        w = TE.synth_rows(260, 5, [0.3, 60.0, 0.3, 90.0, 20.0], TE.T0_MS)
        rs = [E.Reading(t, temp, cpu, mem) for t, temp, cpu, mem in w]
        span = (rs[3].t_ms, rs[-1].t_ms)
        for h in (5, 20):
            ev = E.evaluate_horizon(rs, span, h, [M0, M1], [], [])
            org = D.horizon_origins(rs, span, h, [M0, M1])
            self.assertEqual(len(org), ev["n_pairs"])
            for v in ("hold_last", "v0", "v1", "v0_oracle", "v1_oracle"):
                mae = sum(abs(o["errors"][v]) for o in org) / len(org)
                self.assertAlmostEqual(mae, ev["variants"][v]["F0:all"]["raw"]["mae"], places=9, msg=(h, v))

    def test_phase_and_trial_windows(self):
        recs = TE.phase_records([("a", "idle", 0, None, 1000), ("mem100_r1", "mem", 100, None, 91_000)], end=200_000)
        ws = D.phase_windows(recs)
        self.assertEqual([(w["name"], w["kind"], w["level"], w["t0"], w["t1"]) for w in ws],
                         [("a", "idle", 0, 1000, 91_000), ("mem100_r1", "mem", 100, 91_000, 181_000)])
        ev = TE.event_records(1000, [("T01_A1_b1", "A1", 301_000, 361_000, 661_000), ("T02_CTL_b1", None, 700_000, 0, 0)], end=1_100_000)
        tw = D.trial_windows(ev)
        self.assertEqual(tw["T01_A1_b1"], {"program": "A1", "run_start": 361_000, "run_end": 661_000})
        self.assertEqual(tw["T02_CTL_b1"], {"program": None, "run_start": 760_000, "run_end": 1_060_000})
        ev.append({"type": "run_end", "id": "T01_A1_b1", "t_epoch_ms": 662_500})
        self.assertEqual(D.trial_windows(ev)["T01_A1_b1"]["run_end"], 662_500)

    def test_frequency_maps(self):
        rows = [(10_001, 47.774, None, 21.0), (13_002, 47.774, 0.5, 21.0)]
        self.assertEqual(D.freq_map_receiver(TE.receiver_records(rows)), {10_001: 1400000, 13_002: 1400000})
        recs = TE.logger_records([(10_000, 47.774, None, 21.0), (13_000, 47.774, 0.5, 21.0)])
        recs[1]["self"] = {"cpu_pct": None}
        recs[2]["self"] = {"cpu_pct": 0.5}
        recs[2]["procs"] = {"n_total": 33}
        recs[2]["hw"] = {"arm_clock_hz": 1400000000, "throttled_hex": "0x80000"}
        x = D.logger_extras(recs)
        self.assertEqual(x["freq"], {10_000: 600000, 13_000: 600000})
        self.assertEqual(x["self_cpu"], {10_000: None, 13_000: 0.5})
        self.assertEqual(x["n_total"], {10_000: None, 13_000: 33})
        self.assertEqual(x["hw"], [{"t_ms": 13_000, "temp": 47.774, "arm_clock_hz": 1400000000, "throttled_hex": "0x80000"}])


SESS = ("run1", "monday", "saturday")


def ph(name, kind, level, t0, dur_s, index=0):
    return {"type": "phase_start", "index": index, "name": name, "kind": kind, "level": level, "duration_s": dur_s, "t_epoch_ms": t0}


def mk_data(rs, span=None, inst_all=(), inst_cpu=()):
    return E.SessionData("x", rs, span or (rs[0].t_ms, rs[-1].t_ms), list(inst_all), list(inst_cpu), [], 0)


def mk_ctx(data, phases=None, events=None, freq=None, logger=None, analysis=None, p3=None, candidate=None, models=None):
    pairs = {s: E.eligible_pairs(data[s].readings, data[s].span)[0] for s in SESS}
    raw = {"phase_records": phases or {"run1": [], "monday": []}, "event_records": events or [],
           "freq": freq or {"run1": {}, "monday": {}}, "logger": logger or {"freq": {}, "self_cpu": {}, "n_total": {}, "hw": []}}
    return D.Ctx(models or [M0, M1], data, pairs, raw, p3 or {}, candidate or {}, analysis, None)


def run_events(trials):
    """trials: [(id, program, run_start, run_end)]"""
    out: List[Dict[str, Any]] = []
    for tid, prog, a, b in trials:
        out.append({"type": "run_start", "id": tid, "program": prog, "t_epoch_ms": a, "run_s": 300})
        out.append({"type": "run_end", "id": tid, "t_epoch_ms": b})
    return out


class TestGlue(unittest.TestCase):
    """The per-explanation functions on small hand-made sessions."""

    def same(self, rs, **kw):
        return {s: mk_data(rs, **kw) for s in SESS}

    def test_e1_idle_level_gap_and_idle_regime_bias(self):
        n = 200
        rs = series([5] * n, [None] + [1.0] * (n - 1))
        ctx = mk_ctx(self.same(rs), phases={"run1": [ph("idle_start", "idle", 0, 0, 300)], "monday": [ph("idle_baseline", "idle", 0, 0, 300)]},
                     events=[{"type": "opening_start", "t_epoch_ms": 0, "opening_s": 300}])
        r = D.e1(ctx)
        v0 = r["models"]["v0"]["sessions"]["run1"]
        self.assertEqual(v0["idle_n_readings"], 81)                           # readings at 60 s ... 300 s
        self.assertAlmostEqual(v0["idle_level_c"], T(5), places=9)
        self.assertAlmostEqual(v0["idle_cpu_pct"], 1.0, places=9)
        self.assertAlmostEqual(v0["gap_c"], 50.1 - T(5), places=9)             # T_ss = 50 + 0.1 * 1
        self.assertEqual(v0["n_idle"], n - 2)                                     # pairs k = 1 .. 198: reading 0 has no CPU, reading 199 has no successor
        self.assertAlmostEqual(v0["bias"], (50.1 - T(5)) * (1 - math.exp(-3 / 20)), places=9)     # the actual change is 0
        self.assertEqual(r["classes"], {"v0": CON, "v1": INC})                # v1: gap 0.35 < 1 step, bias 0.017 < 0.1 step
        for s in SESS:
            self.assertEqual(r["models"]["v0"]["sessions"][s]["idle_n_readings"], 81)

    def test_e1_without_the_idle_phase_is_not_decidable(self):
        rs = series([5] * 50, [None] + [1.0] * 49)
        r = D.e1(mk_ctx(self.same(rs)))
        self.assertEqual(r["classes"], {"v0": NOT, "v1": NOT})
        self.assertIsNone(r["models"]["v0"]["sessions"]["run1"]["gap_c"])

    def test_e2_holds_windows_and_exclusions(self):
        n = 140
        rs = series([10] * 41 + [11] * 40 + [12] * 59, [None] + [30.0] * (n - 1))
        phases = {"run1": [], "monday": [ph("A1_alone", "apps", 1, 0, 300), ph("A2_alone", "apps", 1, 0, 90, 1), ph("A3_alone", "apps", 1, 0, 300, 2)]}
        ev = run_events([("T01_A1_b1", "A1", 0, 300_000), ("T02_A3_b1", "A3", 0, 300_000), ("T03_CTL_b1", None, 0, 300_000)])
        r = D.e2(mk_ctx(self.same(rs), phases=phases, events=ev))
        self.assertEqual([h["name"] for h in r["holds"]["monday"]], ["A1_alone"])
        self.assertEqual([h["name"] for h in r["holds"]["saturday"]], ["T01_A1_b1"])
        self.assertTrue(any("A2_alone" in s for s in r["skipped"]))
        self.assertFalse(any("A3_alone" in s for s in r["skipped"]))           # not one of the seven holds
        self.assertAlmostEqual(r["actual_late_rise"]["monday"][0], T(12) - T(10), places=9)
        self.assertEqual(r["classes"], {"v0": NOT, "v1": NOT})                # one hold is far from the majorities of 7 and 6
        t, path = rs[0].temp, [rs[0].temp]
        for _ in range(100):
            t = pred(50, 0.1, 20, t, 30.0, 3.0)
            path.append(t)
        self.assertAlmostEqual(r["holds"]["monday"][0]["error"]["v0"], (path[100] - path[40]) - (T(12) - T(10)), places=9)

    def test_e3_windows_programs_and_the_analyzer_numbers(self):
        n = 400
        rs = series([5] * n, [None] + [25.0] * (n - 1))
        ev = run_events([("T02_A2_b1", "A2", 0, 60_000), ("T04_A4_b1", "A4", 204_000, 264_000), ("T08_A2_b2", "A2", 402_000, 462_000),
                         ("T06_A4_b2", "A4", 600_000, 660_000), ("T03_A3_b1", "A3", 800_000, 860_000)])
        core = lambda *v: {str(i): x for i, x in enumerate(v)}
        analysis = {"pairs": [{"a": "A2", "b": "A4", "difference": 4.76, "twice_larger_range": 0.86, "control_drift": 0.27, "claim": True}],
                    "programs": [{"program": "A2", "rises": [6.75, 6.97], "mean_rise": 6.86, "range": 0.22}, {"program": "A4", "rises": [11.62, 11.62], "mean_rise": 11.62, "range": 0.0}],
                    "trials": [{"program": "A2", "block": 1, "per_core_busy_pct": core(25.0, 0.2, 0.1, 0.3)}, {"program": "A4", "block": 1, "per_core_busy_pct": core(6.0, 6.0, 6.0, 6.0)},
                               {"program": "A2", "block": 2, "per_core_busy_pct": core(0.1, 24.0, 0.3, 0.2)}, {"program": "A4", "block": 2, "per_core_busy_pct": core(7.0, 6.0, 6.0, 6.0)}]}
        ctx = mk_ctx(self.same(rs), events=ev, analysis=analysis)
        r = D.e3(ctx)
        self.assertEqual(sorted(r["windows"]), ["T02_A2_b1", "T04_A4_b1", "T06_A4_b2", "T08_A2_b2"])        # the A3 window is not used
        pairs = ctx.pairs["saturday"]
        for tid, w in r["windows"].items():
            tw = ctx.trials[tid]
            ps = [p for p in pairs if p.a.t_ms >= tw["run_start"] and p.b.t_ms <= tw["run_end"]]
            self.assertEqual(w["n"], len(ps), tid)
            self.assertAlmostEqual(w["mean_pred_change"]["v0"], sum(pred(50, 0.1, 20, p.a.temp, p.a.cpu, p.dt_s) - p.a.temp for p in ps) / len(ps), places=9)
        self.assertAlmostEqual(r["mean_pred_change_a2_minus_a4"]["v0"], 0.0, places=9)           # same state, same prediction
        self.assertTrue(r["runbook_claim_a2_vs_a4"])
        self.assertEqual(r["per_core_rank_differences_pp"][0], [19.0, 5.7, 5.8, 5.9])           # sorted from the busiest: A2 [25 .3 .2 .1] against A4 [6 6 6 6]
        self.assertAlmostEqual(r["per_core_rank_differences_pp"][1][0], 17.0, places=9)           # block 2: [24 .3 .2 .1] against [7 6 6 6]
        self.assertEqual(r["classes"], {"phenomenon_v0": CON, "phenomenon_v1": CON, "cores": CON})

    def test_e3_without_the_analysis_is_not_decidable(self):
        rs = series([5] * 50, [None] + [25.0] * 49)
        r = D.e3(mk_ctx(self.same(rs), events=run_events([("T02_A2_b1", "A2", 0, 60_000)])))
        self.assertEqual(r["classes"]["phenomenon_v0"], NOT)
        self.assertEqual(r["classes"]["cores"], NOT)

    def test_e4_cells_by_clock_and_the_hw_rows(self):
        n = 500
        rs = series([5] * n, [None] + [1.0] * (n - 1))
        freq = {r.t_ms: (600000 if i % 2 == 0 else 1400000) for i, r in enumerate(rs)}
        hw = [{"t_ms": rs[10].t_ms, "temp": 47.0, "arm_clock_hz": 600000000, "throttled_hex": "0x0"},
              {"t_ms": rs[20].t_ms, "temp": 59.2, "arm_clock_hz": 1400000000, "throttled_hex": "0x0"},
              {"t_ms": rs[30].t_ms, "temp": 60.1, "arm_clock_hz": 1400000000, "throttled_hex": "0x80000"}]
        ctx = mk_ctx(self.same(rs), freq={"run1": freq, "monday": freq}, logger={"freq": freq, "self_cpu": {}, "n_total": {}, "hw": hw})
        r = D.e4(ctx)
        band = [c for c in r["cells_4b"]["saturday"]["v0"] if c["band"] == "F1:cpu<=5"][0]
        self.assertEqual({k: v["n"] for k, v in band["values"].items()}, {"600000": 249, "1400000": 249})      # pair k has the clock of reading k, k = 1 .. 498
        self.assertAlmostEqual(band["values"]["600000"]["bias"], band["values"]["1400000"]["bias"], places=9)      # the models have no clock term
        self.assertEqual(r["confounding_4a"]["saturday"]["F1:cpu<=5"], {"600000": 249, "1400000": 249})
        self.assertEqual(r["classes"], {"v0": INC, "v1": INC})
        h = r["hw_4c"]
        self.assertEqual((h["n_hw_rows"], h["n_rows_at_or_above_59_c"]), (3, 2))
        self.assertEqual(h["arm_clock_hz_at_or_above_59_c"], {"1400000000": 2})
        self.assertEqual(h["throttled_hex_counts"], {"0x0": 2, "0x80000": 1})
        self.assertEqual(h["first_nonzero_flag"], {"temp_c": 60.1, "hex": "0x80000", "s_after_first_reading": 90.0})

    def test_e5_shares_and_the_effect_of_the_own_load(self):
        rs = series([5, 5, 6, 6, 8, 8, 8, 9] * 10, [None] + [1.0] * 79)
        p3 = {"sessions": {s: {"one_step": {"variants": {v: {"F4a:first60s": {"raw": {"mae": a}}, "F4a:later": {"raw": {"mae": b}}} for v, (a, b) in
                                                         {"v0": (0.5, 0.4), "v0_oracle": (0.4, 0.38), "v1": (0.5, 0.4), "v1_oracle": (0.4, 0.38)}.items()}}} for s in SESS}}
        win = (0, 300_000)
        logger = {"freq": {}, "self_cpu": {r.t_ms: 0.5 for r in rs}, "n_total": {}, "hw": []}
        ctx = mk_ctx(self.same(rs), p3=p3, events=[{"type": "opening_start", "t_epoch_ms": win[0], "opening_s": 300}], logger=logger)
        r = D.e5(ctx)
        changes = [EV_idx(rs[i + 1]) - EV_idx(rs[i]) for i in range(1, len(rs) - 1)]
        self.assertAlmostEqual(r["within_one_step_share_5a"]["run1"], sum(1 for c in changes if abs(c) <= 1) / len(changes), places=9)
        self.assertAlmostEqual(r["causal_minus_oracle_mae_5b"]["v0"]["first60s"]["run1"], 0.1, places=9)
        self.assertAlmostEqual(r["causal_minus_oracle_mae_5b"]["v0"]["later"]["run1"], 0.02, places=9)
        self.assertAlmostEqual(r["logger_own_load_pp_5c"], 0.5, places=9)
        self.assertAlmostEqual(r["effect_on_predicted_step_c_5c"]["v0"], (1 - math.exp(-3 / 20)) * 0.1 * 0.5, places=12)
        self.assertEqual(r["classes"]["5c"], INC)
        self.assertEqual(r["classes"]["5d"], "NOT TESTABLE")
        self.assertEqual(r["classes"]["5b_v0"], CON)                # first-60-s difference 0.1 >= 0.1 step (0.0538), later 0.02 < half of 0.1

    def test_e6_own_load_share_by_band_and_n_total_groups(self):
        n = 600
        rs = series([5] * 500 + [12] * 100, [None] + [1.0] * (n - 1))                    # the last 100 readings are warm: the cooling regime (T >= 52 C)
        logger = {"freq": {}, "self_cpu": {r.t_ms: 0.9 for r in rs}, "n_total": {r.t_ms: (40 if i >= 500 else (33 if i % 2 else 34)) for i, r in enumerate(rs)}, "hw": []}
        r = D.e6(mk_ctx(self.same(rs), logger=logger))
        self.assertEqual(r["own_load_6a"]["F1:cpu<=5"]["n"], n - 2)
        self.assertAlmostEqual(r["own_load_6a"]["F1:cpu<=5"]["share_pct"], 90.0, places=9)
        self.assertIsNone(r["own_load_6a"]["F1:cpu>50"]["share_pct"])
        self.assertEqual(r["n_total_range"], [33, 40])
        # idle regime pairs are k = 1 .. 499 (reading 499 is the last cold one); the warm ones (n_total 40) are the cooling regime and are left out
        self.assertEqual({k: v["n"] for k, v in r["idle_regime_bias_by_n_total_6b"]["v0"].items()}, {"33": 250, "34": 249})
        self.assertEqual(r["classes"], {"6a_at_idle": CON, "6a_under_load": NOT, "6b_v0": INC, "6b_v1": INC})

    def test_e7_windows_by_program_and_the_run1_memory_holds(self):
        idx = []
        for blk in range(4):
            idx += [10 + blk] * 50 + [10 + blk + 1] * 50                 # a step inside every window
        rs = series(idx, [None] + [0.2] * (len(idx) - 1))
        ev = run_events([("T03_A3_b1", "A3", 30_000, 90_000), ("T05_CTL_b1", None, 150_000, 210_000), ("T07_A3_b2", "A3", 270_000, 330_000),
                         ("T10_CTL_b2", None, 390_000, 450_000), ("T02_A2_b1", "A2", 480_000, 540_000)])
        phases = {"run1": [ph("mem100_r1", "mem", 100, 30_000, 90), ph("cpu25_r1", "cpu", 25, 150_000, 90, 1), ph("mem200_r1", "mem", 200, 300_000, 90, 2),
                           ph("idle_start", "idle", 0, 0, 20, 3)], "monday": []}
        ctx = mk_ctx(self.same(rs), phases=phases, events=ev)
        r = D.e7(ctx)
        self.assertEqual(sorted(r["saturday_windows_7a"]), ["T03_A3_b1", "T05_CTL_b1", "T07_A3_b2", "T10_CTL_b2"])
        for tid, w in r["saturday_windows_7a"].items():
            tw = ctx.trials[tid]
            ps = [p for p in ctx.pairs["saturday"] if p.a.t_ms >= tw["run_start"] and p.b.t_ms <= tw["run_end"]]
            self.assertAlmostEqual(w["mean_error"]["v1"], sum(pred(49, 0.2, 60, p.a.temp, p.a.cpu, p.dt_s) - p.b.temp for p in ps) / len(ps), places=9, msg=tid)
        self.assertEqual([h["name"] for h in r["run1_holds_7b"]], ["mem100_r1", "mem200_r1"])                # only memory phases with a level
        i0, i1 = D.last_at_or_before(rs, 30_000), D.last_at_or_before(rs, 120_000)
        self.assertAlmostEqual(r["run1_holds_7b"][0]["actual_change"], rs[i1].temp - rs[i0].temp, places=9)
        path = D.free_run_path(M1, rs, i0, i1)
        self.assertAlmostEqual(r["models"]["v1"]["run1_hold_errors"][0], (path[-1] - path[0]) - (rs[i1].temp - rs[i0].temp), places=9)
        self.assertEqual(r["classes"]["v0"], NOT)

    def test_e8_groups_split_by_a_declared_change_inside_the_horizon(self):
        n = 300
        rs = series([5] * n, [None] + [1.0] * (n - 1))
        c = rs[150].t_ms
        r = D.e8(mk_ctx(self.same(rs, inst_all=[c])))
        g = r["groups"]["v0"]["20"]["saturday"]
        # origins k with t_k < c <= t_(k+20): k = 130 .. 149, twenty of them; the others (k = 1 .. 129 and 150 .. 279) have none
        self.assertEqual(g["with_change"]["n"], 20)
        self.assertEqual(g["no_change"]["n"], 129 + 130)
        g100 = r["groups"]["v0"]["100"]["saturday"]
        self.assertEqual(g100["with_change"]["n"], 100)
        self.assertEqual(g100["no_change"]["n"], 99)                                            # k = 1 .. 49 and 150 .. 199
        self.assertEqual(r["groups"]["v0"]["horizon_classes"]["20"], NOT)                       # 20 pairs with a change: below the 100 of the evidence rule
        self.assertEqual(r["groups"]["v0"]["horizon_classes"]["100"], NOT)                      # 99 pairs without one
        self.assertEqual(r["classes"], {"v0": NOT, "v1": NOT})

    def test_e9_levels_are_the_means_of_the_group_holds(self):
        w = TE.synth_rows(1000, 9, [0.3, 40.0, 70.0, 95.0], TE.T0_MS)
        rs = [E.Reading(t, temp, cpu, mem) for t, temp, cpu, mem in w]
        t0 = rs[0].t_ms
        names = [("A1_alone", 0, 300), ("A2_alone", 1, 300), ("A4_alone", 2, 300), ("A1_A2", 3, 300), ("A1_A2_A3", 4, 300), ("A1_A2_A3_A4", 5, 300), ("full_load", 6, 360), ("A3_alone", 7, 300)]
        phases = {"run1": [], "monday": [ph(nm, "apps", 1, t0 + 360_000 * i, d, i) for nm, i, d in names]}
        ev = run_events([("T01_A1_b1", "A1", t0 + 100_000, t0 + 400_000), ("T02_A2_b1", "A2", t0 + 500_000, t0 + 800_000)])
        r = D.e9(mk_ctx(self.same(rs), phases=phases, events=ev))
        got = {nm: D.hold_level(rs, t0 + 360_000 * i, t0 + 360_000 * i + d * 1000) for nm, i, d in names}
        self.assertNotIn("A3_alone", r["monday_holds"])
        l1 = [got[k] for k in ("A1_alone", "A2_alone", "A4_alone")]
        self.assertAlmostEqual(r["levels"][0]["cpu"], sum(x["cpu"] for x in l1) / 3, places=9)
        self.assertAlmostEqual(r["levels"][0]["rise"], sum(x["rise"] for x in l1) / 3, places=9)
        l2 = [got[k] for k in ("A1_A2", "A1_A2_A3")]
        self.assertAlmostEqual(r["levels"][1]["rise"], sum(x["rise"] for x in l2) / 2, places=9)
        self.assertAlmostEqual(r["levels"][3]["cpu"], got["full_load"]["cpu"], places=9)
        want = [(b["rise"] - a["rise"]) / (b["cpu"] - a["cpu"]) for a, b in zip(r["levels"], r["levels"][1:])]
        for a, b in zip(r["secant_slopes_c_per_cpu_point"], want):
            self.assertAlmostEqual(a, b, places=9)
        sat = [D.hold_level(rs, t0 + 100_000, t0 + 400_000), D.hold_level(rs, t0 + 500_000, t0 + 800_000)]
        self.assertAlmostEqual(r["saturday_mean_rise_c"], (sat[0]["rise"] + sat[1]["rise"]) / 2, places=9)

    def test_e10_pre_window_means_and_the_levels(self):
        n = 400
        rs = series([5] * 40 + [6] * 360, [None] + [1.0] * (n - 1))                        # reading 40 (t = 120 s, the run start of T01) is the first warmer one
        ev = run_events([("T01_A1_b1", "A1", 120_000, 150_000), ("T02_CTL_b1", None, 600_000, 630_000)])
        ev.append({"type": "opening_start", "t_epoch_ms": 0, "opening_s": 300})
        ctx = mk_ctx(self.same(rs), phases={"run1": [ph("idle_start", "idle", 0, 0, 300)], "monday": [ph("idle_baseline", "idle", 0, 0, 300)]}, events=ev)
        r = D.e10(ctx, ctx.idle_levels(), D.e1(ctx))
        pre1 = [x.temp for x in rs if 60_000 <= x.t_ms < 120_000]
        self.assertAlmostEqual(r["saturday_pre_window_means_c"]["T01_A1_b1"], sum(pre1) / len(pre1), places=9)       # the window is half open: 20 readings
        self.assertEqual(len(pre1), 20)
        self.assertAlmostEqual(r["saturday_pre_window_means_c"]["T01_A1_b1"], T(5), places=9)          # the reading at the run start itself is not in the window
        self.assertAlmostEqual(r["saturday_pre_window_means_c"]["T02_CTL_b1"], T(6), places=9)
        self.assertEqual(set(r["idle_levels_c"]), {"run1", "monday", "saturday"})
        self.assertAlmostEqual(r["range_of_levels_c"], 0.0, places=9)                                    # the same series in all three sessions
        self.assertEqual(r["classes"]["10"], INC)

    def test_e11_reads_the_skills_from_the_evaluator_results(self):
        def sess(h1, h5, h20, h100, m1, m5, m20, m100):
            mk = lambda x: {"F0:all": {"raw": {"mae": x}}}
            return {"one_step": {"variants": {"hold_last": mk(h1), "v0": mk(m1), "v1": mk(m1)}},
                    "horizons": {"5": {"variants": {"hold_last": mk(h5), "v0": mk(m5), "v1": mk(m5)}}, "20": {"variants": {"hold_last": mk(h20), "v0": mk(m20), "v1": mk(m20)}},
                                 "100": {"variants": {"hold_last": mk(h100), "v0": mk(m100), "v1": mk(m100)}}}}
        good = sess(0.40, 1.0, 2.0, 6.0, 0.40, 0.99, 1.7, 5.0)         # skills 0, 0.01, 0.3, 1.0
        p3 = {"sessions": {"run1": good, "monday": good, "saturday": sess(0.4, 1, 2, 6, 0.8, 2, 4, 7)}}
        r = D.e11(mk_ctx(self.same(series([5] * 10, [None] + [1.0] * 9)), p3=p3))
        sk = r["models"]["v0"]["skills"]["run1"]
        self.assertAlmostEqual(sk["1"], 0.0, places=9)
        self.assertAlmostEqual(sk["5"], 0.01, places=9)
        self.assertAlmostEqual(sk["20"], 0.3, places=9)
        self.assertAlmostEqual(sk["100"], 1.0, places=9)
        self.assertEqual(r["classes"], {"v0": CON, "v1": CON})


def EV_idx(reading):
    return E.lattice_index(reading.temp)


class TestOutputSafetyAndPins(unittest.TestCase):
    def test_check_outputs(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            inp = d / "in.jsonl"
            inp.write_text("x", encoding="utf-8")
            D.check_outputs(d / "a.md", d / "a.json", [inp])
            with self.assertRaises(D.InputError):
                D.check_outputs(inp, d / "a.json", [inp])
            (d / "_pi_runs").mkdir()
            with self.assertRaises(D.InputError):
                D.check_outputs(d / "_pi_runs" / "a.md", d / "a.json", [inp])
            with self.assertRaises(D.InputError):
                D.check_outputs(d / "a.md", d / "_formula_x.json", [inp])
            with self.assertRaises(D.InputError):
                D.check_outputs(d / "a.md", d / "a.md", [inp])
            with self.assertRaises(D.InputError):
                D.check_outputs(d / "nodir" / "a.md", d / "a.json", [inp])


# ---------------------------------------------------------------------------------------------------------------------------
# End to end on a synthetic world: the evaluator is run first on the synthetic sessions to make the results file the tool pins
# ---------------------------------------------------------------------------------------------------------------------------
class World4(TE.World):
    def __init__(self, base: Path):
        super().__init__(base)
        full = {"fits": {"C1": {"params": {"tau": 60, "a": 50.5, "b": 0.25}, "sse": 46393.1}, "C3": {"params": {}, "sse": 45995.1},
                         "C4": {"params": {"tau": 10}, "sse": 30963.4, "edge": "first"}},
                "cv": {"C1": {"lopo": {"pooled": {"free_run": {"rmse": 2.4005}}}}, "C3": {"lopo": {"pooled": {"free_run": {"rmse": 2.6829}}}},
                       "C4": {"lopo": {"pooled": {"free_run": {"rmse": 1.8899}}}}},
                "eligibility": {"C4": {"eligible": False}}}
        (self.root / "notes" / "PI_MODEL_V1_CANDIDATE_2026-11-14.json").write_text(json.dumps(full), encoding="utf-8")
        self.pins["v1"] = E.sha256_lf(self.root / "notes" / "PI_MODEL_V1_CANDIDATE_2026-11-14.json")
        (self.root / "notes" / "PI_ERROR_DIAGNOSIS_PLAN_2026-11-20.md").write_text("synthetic note b\n", encoding="utf-8")
        self.eval_json = self.root / "notes" / "PI_NEXT_VALUE_EVAL_RESULTS_2026-11-20.json"
        with contextlib.redirect_stdout(io.StringIO()):
            rc = E.main(["--runs-dir", str(self.runs), "--out-md", str(self.root / "notes" / "r3.md"), "--out-json", str(self.eval_json)],
                        root=self.root, pins=self.pins, expected=self.expected())
        assert rc == 0
        self.pins4 = dict(self.pins)
        self.pins4["note_b"] = E.sha256_lf(self.root / "notes" / "PI_ERROR_DIAGNOSIS_PLAN_2026-11-20.md")
        self.pins4["eval_results_json"] = E.sha256_lf(self.eval_json)


class TestEndToEnd(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.w = World4(self.tmp)
        self.out = self.tmp / "out"
        self.out.mkdir()
        self.md, self.js = self.out / "d.md", self.out / "d.json"

    def run_tool(self, pins=None, expected=None, md=None, js=None):
        argv = ["--runs-dir", str(self.w.runs), "--out-md", str(md or self.md), "--out-json", str(js or self.js)]
        buf = io.StringIO()
        exp = expected if expected is not None else self.w.expected()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            rc = D.main(argv, root=self.w.root, pins=pins or self.w.pins4, expected=exp)
        return rc, buf.getvalue()

    def report(self):
        return json.loads(self.js.read_text(encoding="utf-8"))

    def test_runs_and_covers_every_explanation(self):
        rc, out = self.run_tool()
        self.assertEqual(rc, 0, out)
        r = self.report()
        self.assertEqual(r["status"], "EXPLORATORY. NOT VALIDATED.")
        self.assertIn("EXPLORATORY. NOT VALIDATED.", self.md.read_text(encoding="utf-8"))
        self.assertEqual(sorted(r["explanations"], key=lambda k: int(k[1:])), ["E%d" % i for i in range(1, 12)])
        for eid, e in r["explanations"].items():
            self.assertIn("classes", e, eid)
            for part, cls in e["classes"].items():
                self.assertIn(cls, (CON, INC, NOT, "NOT TESTABLE"), (eid, part))
        self.assertEqual(r["explanations"]["E5"]["classes"]["5d"], "NOT TESTABLE")

    def test_e1_numbers_are_the_independent_ones(self):
        self.run_tool()
        r = self.report()["explanations"]["E1"]
        for sess in ("run1", "monday", "saturday"):
            sd = E.load_session(sess, self.w.runs)
            pairs, _ = E.eligible_pairs(sd.readings, sd.span)
            idle = [p for p in pairs if p.a.cpu <= 5.0 and p.a.temp < 52.0]
            for m, (a, b, tau) in (("v0", (51.0, 0.2, 20.0)), ("v1", (50.5, 0.25, 60.0))):
                got = r["models"][m]["sessions"][sess]
                self.assertEqual(got["n_idle"], len(idle))
                if idle:
                    bias = sum(pred(a, b, tau, p.a.temp, p.a.cpu, p.dt_s) - p.b.temp for p in idle) / len(idle)
                    self.assertAlmostEqual(got["bias"], bias, places=9, msg=(sess, m))

    def test_the_models_of_the_evaluator_are_the_ones_used(self):
        self.run_tool()
        r = self.report()
        self.assertEqual((r["models"]["v0"]["a"], r["models"]["v1"]["a"]), (51.0, 50.5))

    def test_quotes_of_the_candidate_file_are_carried(self):
        self.run_tool()
        q = self.report()["explanations"]["E2"]["quoted_2b"]
        self.assertEqual((q["c4_sse"], q["c1_sse"], q["c4_edge"]), (30963.4, 46393.1, "first"))
        self.assertAlmostEqual(q["rmse_gain_c1_minus_c4"], 2.4005 - 1.8899, places=9)
        q9 = self.report()["explanations"]["E9"]["quoted_9b"]
        self.assertAlmostEqual(q9["rmse_c3_minus_c1"], 2.6829 - 2.4005, places=9)

    def test_e11_reads_the_evaluator_results(self):
        self.run_tool()
        ev = json.loads(self.w.eval_json.read_text(encoding="utf-8"))
        got = self.report()["explanations"]["E11"]["models"]["v0"]["skills"]["run1"]
        one = ev["sessions"]["run1"]["one_step"]["variants"]
        self.assertAlmostEqual(got["1"], one["hold_last"]["F0:all"]["raw"]["mae"] - one["v0"]["F0:all"]["raw"]["mae"], places=12)
        h20 = ev["sessions"]["run1"]["horizons"]["20"]["variants"]
        self.assertAlmostEqual(got["20"], h20["hold_last"]["F0:all"]["raw"]["mae"] - h20["v0"]["F0:all"]["raw"]["mae"], places=12)

    def test_a_results_file_of_other_data_is_refused(self):
        ev = json.loads(self.w.eval_json.read_text(encoding="utf-8"))
        ev["sessions"]["run1"]["one_step"]["n_pairs"] += 1
        self.w.eval_json.write_text(json.dumps(ev), encoding="utf-8")
        pins = dict(self.w.pins4)
        pins["eval_results_json"] = E.sha256_lf(self.w.eval_json)
        rc, out = self.run_tool(pins=pins)
        self.assertEqual(rc, 3)
        self.assertFalse(self.md.exists())

    def test_a_results_file_with_another_hold_last_error_is_refused(self):
        ev = json.loads(self.w.eval_json.read_text(encoding="utf-8"))
        ev["sessions"]["monday"]["one_step"]["variants"]["hold_last"]["F0:all"]["raw"]["mae"] += 1e-6
        self.w.eval_json.write_text(json.dumps(ev), encoding="utf-8")
        pins = dict(self.w.pins4)
        pins["eval_results_json"] = E.sha256_lf(self.w.eval_json)
        rc, out = self.run_tool(pins=pins)
        self.assertEqual(rc, 3)
        self.assertIn("monday", out)
        self.assertFalse(self.md.exists())

    def test_no_banned_words(self):
        self.run_tool()
        md = self.md.read_text(encoding="utf-8").replace("EXPLORATORY. NOT VALIDATED.", "")
        low = md.lower()
        for word in ("validated", "proved", "watt", "caused by"):
            self.assertNotIn(word, low)
        self.assertNotRegex(md, r"\bpower\b")

    def test_deterministic(self):
        self.run_tool()
        out2 = self.tmp / "out2"
        out2.mkdir()
        rc, _ = self.run_tool(md=out2 / "d.md", js=out2 / "d.json")
        self.assertEqual(rc, 0)
        self.assertEqual(self.md.read_bytes(), (out2 / "d.md").read_bytes())
        self.assertEqual(self.js.read_bytes(), (out2 / "d.json").read_bytes())

    def test_a_changed_input_is_refused_before_anything_is_read(self):
        for key in list(self.w.pins4):
            pins = dict(self.w.pins4)
            pins[key] = "0" * 64
            rc, _ = self.run_tool(pins=pins)
            self.assertEqual(rc, 3, key)
            self.assertFalse(self.md.exists(), key)
            self.assertFalse(self.js.exists(), key)

    def test_a_pin_mismatch_stops_before_any_input_is_read(self):
        pins = dict(self.w.pins4)
        pins["monday_receiver"] = "0" * 64
        exp = self.w.expected()
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf), mock.patch.object(D, "build_ctx", side_effect=AssertionError("an input was read")):
            rc = D.main(["--runs-dir", str(self.w.runs), "--out-md", str(self.md), "--out-json", str(self.js)], root=self.w.root, pins=pins, expected=exp)
        self.assertEqual(rc, 3)

    def test_exclusive_create_is_the_last_defence_against_overwriting(self):
        self.md.write_text("keep me", encoding="utf-8")
        exp = self.w.expected()
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf), mock.patch.object(D, "check_outputs", lambda *a, **k: None):
            rc = D.main(["--runs-dir", str(self.w.runs), "--out-md", str(self.md), "--out-json", str(self.js)], root=self.w.root, pins=self.w.pins4, expected=exp)
        self.assertEqual(rc, 2)
        self.assertEqual(self.md.read_text(encoding="utf-8"), "keep me")

    def test_the_summary_lists_every_class(self):
        self.run_tool()
        r = self.report()
        self.assertEqual(len(r["summary"]), sum(len(e["classes"]) for e in r["explanations"].values()))
        self.assertEqual(sum(1 for x in r["summary"] if x["explanation"] == "E5"), 5)

    def test_a_reader_check_mismatch_stops_the_run(self):
        exp = self.w.expected()
        exp["saturday"] = dict(exp["saturday"])
        exp["saturday"]["eligible_pairs"] += 1
        rc, out = self.run_tool(expected=exp)
        self.assertEqual(rc, 3)
        self.assertIn("eligible_pairs", out)
        self.assertFalse(self.md.exists())

    def test_an_input_that_changes_during_the_run_is_refused(self):
        target = self.w.runs / "thu_logger.jsonl"
        real = D.run_all

        def evil(*a, **k):
            with open(target, "ab") as h:
                h.write(b"\n")
            return real(*a, **k)

        with mock.patch.object(D, "run_all", evil):
            rc, _ = self.run_tool()
        self.assertEqual(rc, 3)
        self.assertFalse(self.md.exists())
        self.assertFalse(self.js.exists())

    def test_only_the_two_outputs_are_opened_for_writing(self):
        real_open = builtins.open
        written: List[str] = []

        def spy(file, mode="r", *a, **k):
            if any(c in mode for c in "wax+"):
                written.append(str(Path(file)))
            return real_open(file, mode, *a, **k)

        with mock.patch.object(builtins, "open", spy):
            rc, out = self.run_tool()
        self.assertEqual(rc, 0, out)
        self.assertEqual(sorted(written), sorted([str(self.md), str(self.js)]))

    def test_existing_outputs_are_never_overwritten(self):
        self.md.write_text("keep", encoding="utf-8")
        rc, _ = self.run_tool()
        self.assertEqual(rc, 2)
        self.assertEqual(self.md.read_text(encoding="utf-8"), "keep")
        self.assertFalse(self.js.exists())

    def test_real_pins_refuse_synthetic_data(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            rc = D.main(["--runs-dir", str(self.w.runs), "--out-md", str(self.md), "--out-json", str(self.js)], root=self.w.root)
        self.assertEqual(rc, 3)
        self.assertFalse(self.md.exists())


if __name__ == "__main__":
    unittest.main()
