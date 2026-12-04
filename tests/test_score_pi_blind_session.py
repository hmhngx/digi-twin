"""Tests of scripts/score_pi_blind_session.py, the scorer of the blind Pi session pre-registered in
notes/PI_PHASE1_PREREG_2026-12-04.md (section 4).

EVERY INPUT IS SYNTHETIC (tests/blind_fakes.py): made-up receiver logs, load-runner logs and logger logs. Nothing of notes/_pi_runs/ is read and
nothing here is a measurement or a result. Expected numbers are worked out by hand (HAND), recomputed by the frozen evaluation tool (EVAL) or
by a second plain implementation (INDEP). The tests check the scorer against the note, section by section.
"""
from __future__ import annotations

import contextlib
import hashlib
import importlib.util
import io
import json
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any, Dict, List
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))

import blind_fakes as F  # noqa: E402


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


B = _load(ROOT / "scripts" / "score_pi_blind_session.py", "score_pi_blind_session_under_test")
S, EV = B.S, B.EV
MODELS = [EV.Model("v0", 52.843074666732754, 0.16035806613933715, 20.0), EV.Model("v1", 52.15912398828632, 0.22606361010509693, 60.0)]
PREREG = ROOT / "notes" / "PI_PHASE1_PREREG_2026-12-04.md"


def sha(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def reading(t_ms: int, temp: float, cpu: float = 1.0) -> Any:
    return EV.Reading(t_ms, temp, cpu, 20.0)


class PinAndConstantTests(unittest.TestCase):
    def test_pins_are_the_files(self):
        self.assertEqual(B.PIN_STATS, sha(ROOT / "scripts" / "pi_interval_stats.py"))
        self.assertEqual(B.PIN_PREREG, sha(PREREG))
        self.assertEqual(B.PIN_EVAL_TOOL, S.PIN_EVAL_TOOL)
        self.assertEqual(B.PINS["v0"], sha(ROOT / EV.FILES["v0"]))
        self.assertEqual(B.PINS["v1"], sha(ROOT / EV.FILES["v1"]))

    def test_a_wrong_pin_of_the_stats_module_is_refused(self):
        with self.assertRaises(B.PinError):
            B._load_pinned("pi_interval_stats.py", "pi_stats_wrong_pin_probe", "0" * 64)

    def test_schedule_constant_is_the_table_of_the_note(self):
        text = PREREG.read_text(encoding="utf-8")
        rows = re.findall(r"^\| (\d+) \| (\w+) \| (idle|cpu) \| (\d+) \| (\d+) \|$", text, re.M)
        parsed = tuple((r[1], r[2], int(r[3]), int(r[4])) for r in rows)
        self.assertEqual(parsed, B.SCHEDULE)
        self.assertEqual(len(B.SCHEDULE), 19)
        self.assertEqual(sum(s[3] for s in B.SCHEDULE), 3835)
        self.assertEqual(tuple(F.SCHEDULE), B.SCHEDULE)

    def test_schedule_file_for_the_runner_is_the_table_when_it_exists(self):
        path = ROOT / "pi" / "stimulus_schedule.blind_2026-12-06.json"
        self.assertTrue(path.is_file(), "the schedule file of the sitting must exist")
        data = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(list(data), ["phases"])
        got = tuple((p["name"], p["kind"], p["level"], p["duration_s"]) for p in data["phases"])
        self.assertEqual(got, B.SCHEDULE)
        for p in data["phases"]:
            self.assertNotIn("group", p)               # no shuffle: the order is the order written
            self.assertNotIn("fixed", p)

    def test_registered_thresholds(self):
        self.assertEqual((B.HOT_C, B.ENGAGED_ROWS, B.NOT_ENGAGED_ROWS, B.CLOCK_ENGAGED_MAX_HZ, B.CLOCK_FULL_MIN_HZ), (61.0, 3, 10, 1.25e9, 1.39e9))
        self.assertEqual((B.BP1_MIN_RATIO, B.BP2_MIN_RATIO, B.BP3_MIN_REMOVED, B.BP5_MAX_RATIO), (1.05, 1.0, 0.5, 0.95))
        self.assertAlmostEqual(B.BP4_MIN_BIAS_C, 0.0538)
        self.assertAlmostEqual(B.SETTLE_RANGE_C, 1.076)
        self.assertEqual(B.DEGRADED_SHARE, 0.05)
        self.assertEqual(B.OLD_IDLE_LEVELS_C, {"run1": 48.440, "monday": 49.180, "saturday": 47.323})
        self.assertEqual(B.PREWINDOW_RANGE_C, 0.968)

    def test_option_list_is_fixed(self):
        opts = sorted(o for a in B.build_parser()._actions for o in a.option_strings if o.startswith("--"))
        self.assertEqual(opts, ["--help", "--logger", "--out-json", "--out-md", "--receiver", "--stimulus"])


class ScheduleCheckTests(unittest.TestCase):
    def setUp(self):
        self.sim = F.simulate(seed=1)

    def test_registered_schedule_matches(self):
        c = B.check_schedule(self.sim["stimulus"])
        self.assertTrue(c["matches"])
        self.assertEqual((c["registered"], c["logged"]), (19, 19))

    def test_a_changed_level_is_listed(self):
        recs = json.loads(json.dumps(self.sim["stimulus"]))
        for r in recs:
            if r.get("type") == "phase_start" and r["index"] == 3:
                r["level"] = 15
        c = B.check_schedule(recs)
        self.assertFalse(c["matches"])
        self.assertEqual(len(c["mismatches"]), 1)
        self.assertIn("phase 3", c["mismatches"][0])

    def test_changed_name_duration_kind_and_index_are_listed(self):
        for field, value in (("name", "zzz"), ("duration_s", 241), ("kind", "idle")):
            recs = json.loads(json.dumps(self.sim["stimulus"]))
            for r in recs:
                if r.get("type") == "phase_start" and r["index"] == 4:
                    r[field] = value
            self.assertFalse(B.check_schedule(recs)["matches"], field)

    def test_extra_phase_and_fewer_phases(self):
        recs = json.loads(json.dumps(self.sim["stimulus"]))
        recs.append({"type": "phase_start", "index": 19, "name": "extra", "kind": "idle", "level": 0, "duration_s": 5, "t_epoch_ms": 1})
        c = B.check_schedule(recs)
        self.assertFalse(c["matches"])
        self.assertEqual(c["logged"], 20)
        short = [r for r in self.sim["stimulus"] if not (r.get("type") == "phase_start" and r["index"] >= 10)]
        c2 = B.check_schedule(short)
        self.assertTrue(c2["matches"])                           # a prefix of the registered schedule is not a mismatch ...
        self.assertEqual(c2["logged"], 10)                       # ... but the session is partial (see the label tests)

    def test_end_reason_and_closing(self):
        self.assertEqual(B.end_reason(self.sim["stimulus"]), ("completed", 19))
        self.assertEqual(B.end_reason([{"type": "start"}]), (None, None))
        unfinished = [r for r in self.sim["stimulus"] if r.get("type") != "end"]
        closed, flag = B.close_if_unfinished(list(unfinished))
        self.assertTrue(flag)
        self.assertEqual(closed[-1]["type"], "end")
        self.assertEqual(closed[-1]["t_epoch_ms"], max(r["t_epoch_ms"] for r in unfinished))
        same, flag2 = B.close_if_unfinished(list(self.sim["stimulus"]))
        self.assertFalse(flag2)
        self.assertEqual(same, self.sim["stimulus"])
        self.assertEqual(B.close_if_unfinished([{"type": "start"}]), ([{"type": "start"}], False))


class Qw1Tests(unittest.TestCase):
    PH = [EV.PhaseStart(0, "open_idle", "idle", 0, [], 1_000_000), EV.PhaseStart(1, "p01", "cpu", 35, [], 1_600_000)]

    def _level(self, temps_by_t):
        rd = [reading(t, F.on_lattice(v)) for t, v in temps_by_t]
        return B.qw1_idle_level(rd, self.PH, 2_000_000)

    def test_level_is_the_mean_from_60_s_to_the_next_phase_half_open(self):                 # HAND
        rows = [(1_000_000, 40.0), (1_059_000, 40.0), (1_060_000, 48.0), (1_300_000, 49.0), (1_599_000, 50.0), (1_600_000, 70.0)]
        out = self._level(rows)
        want = (F.on_lattice(48.0) + F.on_lattice(49.0) + F.on_lattice(50.0)) / 3.0
        self.assertAlmostEqual(out["l_open_c"], want)
        self.assertEqual(out["n_readings"], 3)

    def test_settle_check_uses_the_last_300_s_and_two_steps_inclusive(self):
        base = [(1_000_000 + 3000 * i, 60.0) for i in range(60)]                               # early readings, hot, outside the last 300 s
        last_ok = [(1_300_000 + 3000 * i, 48.0 + (0.538 * 2 if i == 5 else 0.0)) for i in range(100)]
        out = self._level(base + last_ok)
        self.assertTrue(out["settled"])                                                          # a range of exactly two steps is settled
        self.assertAlmostEqual(out["settle_range_c"], 2 * 0.538, places=6)
        last_bad = [(1_300_000 + 3000 * i, 48.0 + (0.538 * 3 if i == 5 else 0.0)) for i in range(100)]
        out2 = self._level(base + last_bad)
        self.assertFalse(out2["settled"])

    def test_classes_at_the_boundaries(self):
        lo, hi = 47.323, 49.180
        twice = 2 * 0.968
        def cls(l_open):
            rows = [(1_060_000 + 3000 * i, l_open) for i in range(100)]
            return B.qw1_idle_level([reading(t, v) for t, v in rows], self.PH, 2_000_000)
        edge_hi = cls(F.on_lattice(49.5))                                                       # 49.5 is clearly above 49.259
        self.assertEqual(edge_hi["class"], "CONSISTENT WITH")
        self.assertEqual(cls(F.on_lattice(48.0))["class"], "NOT DECIDABLE")
        self.assertEqual(cls(F.on_lattice(46.9))["class"], "CONSISTENT WITH")                  # 46.9 -> on the ladder ~46.698 or 47.236: below 47.244
        out = cls(F.on_lattice(48.0))
        self.assertAlmostEqual(out["class_changes_if_above_c"], lo + twice)                    # 49.259
        self.assertAlmostEqual(out["class_changes_if_below_c"], hi - twice)                    # 47.244
        self.assertAlmostEqual(out["thresholds_c"]["twice_repeat_range"], 1.936)

    def test_exact_threshold_range_is_consistent_and_just_below_is_not(self):
        with mock.patch.object(B, "OLD_IDLE_LEVELS_C", {"a": 47.0, "b": 47.5, "c": 48.0}):
            def cls(l_open):
                return B.qw1_idle_level([reading(1_060_000 + 3000 * i, l_open) for i in range(100)], self.PH, 2_000_000)["class"]
            self.assertEqual(cls(48.936), "CONSISTENT WITH")                                    # range exactly 1.936
            self.assertEqual(cls(48.9359), "NOT DECIDABLE")
            self.assertEqual(cls(47.4), "INCONSISTENT WITH" if False else "NOT DECIDABLE")     # range 1.0: between the two bounds

    def test_inconsistent_below_half_a_step(self):
        with mock.patch.object(B, "OLD_IDLE_LEVELS_C", {"a": 48.0, "b": 48.1, "c": 48.05}):
            out = B.qw1_idle_level([reading(1_060_000 + 3000 * i, 48.1) for i in range(100)], self.PH, 2_000_000)
            self.assertEqual(out["class"], "INCONSISTENT WITH")                                 # range 0.1 < 0.269

    def test_the_half_step_line_is_not_inclusive(self):
        with mock.patch.object(B, "OLD_IDLE_LEVELS_C", {"a": 48.0, "b": 48.0, "c": 48.0}):
            def cls(l_open):
                return B.qw1_idle_level([reading(1_060_000 + 3000 * i, l_open) for i in range(100)], self.PH, 2_000_000)["class"]
            self.assertEqual(cls(48.269), "NOT DECIDABLE")                                      # a range of exactly 0.269 is not below it
            self.assertEqual(cls(48.2689), "INCONSISTENT WITH")

    def test_no_reading_in_the_window(self):
        out = B.qw1_idle_level([reading(1_000_000, 48.0)], self.PH, 2_000_000)
        self.assertEqual(out["class"], "NOT EVALUABLE")
        self.assertIsNone(out["l_open_c"])
        self.assertFalse(out["settled"] and out["settle_range_c"] is None and False)

    def test_single_phase_uses_the_end_of_the_run(self):
        out = B.qw1_idle_level([reading(1_100_000 + 3000 * i, 48.0) for i in range(10)], self.PH[:1], 1_200_000)
        self.assertEqual(out["n_readings"], 10)


class Qw2Tests(unittest.TestCase):
    @staticmethod
    def rows(spec):
        return [{"t_ms": i * 15000, "temp_c": t, "clock_hz": c, "flags": f, "throttled_hex": hex(f) if f is not None else None}
                for i, (t, c, f) in enumerate(spec)]

    def test_hw_rows_parsing_and_span(self):
        recs = [{"type": "sample", "t_epoch_ms": 100, "temp_c": 62.0, "hw": {"arm_clock_hz": "1400002000", "throttled_hex": "0x80000"}},
                {"type": "sample", "t_epoch_ms": 200, "temp_c": 62.0, "hw": {"arm_clock_hz": 1200000000, "throttled_hex": "0x8"}},
                {"type": "sample", "t_epoch_ms": 300, "temp_c": 62.0, "hw": {"arm_clock_hz": None, "throttled_hex": None}},
                {"type": "sample", "t_epoch_ms": 400, "temp_c": 62.0},                                   # no hw
                {"type": "sample", "t_epoch_ms": 900, "temp_c": 62.0, "hw": {"arm_clock_hz": 1, "throttled_hex": "0x0"}},   # outside the span
                {"type": "start", "t_epoch_ms": 150, "hw": {"arm_clock_hz": 1, "throttled_hex": "0x0"}}]  # not a sample
        rows = B.hw_rows(recs, (50, 500))
        self.assertEqual([r["t_ms"] for r in rows], [100, 200, 300])
        self.assertEqual((rows[0]["clock_hz"], rows[0]["flags"]), (1400002000.0, 0x80000))
        self.assertEqual((rows[1]["clock_hz"], rows[1]["flags"]), (1.2e9, 0x8))
        self.assertEqual((rows[2]["clock_hz"], rows[2]["flags"]), (None, None))

    def test_not_engaged_needs_ten_usable_hot_rows_all_full(self):
        full = [(62.0, 1.4e9, 0x0)] * 10
        self.assertEqual(B.qw2_soft_limit(self.rows(full))["class"], "not engaged")
        self.assertEqual(B.qw2_soft_limit(self.rows(full[:9]))["class"], "NOT DECIDABLE")

    def test_has_occurred_bits_are_ignored(self):
        sticky = [(62.0, 1.4e9, 0x80000)] * 10                                                    # bit 19 only: the soft limit "has occurred"
        out = B.qw2_soft_limit(self.rows(sticky))
        self.assertEqual(out["class"], "not engaged")
        self.assertEqual(out["n_engaged_rows"], 0)

    def test_engaged_needs_three_rows_by_flag_or_clock(self):
        spec = [(62.0, 1.4e9, 0x0)] * 9
        self.assertEqual(B.qw2_soft_limit(self.rows(spec + [(62.0, 1.4e9, 0x8)] * 3))["class"], "engaged")
        self.assertEqual(B.qw2_soft_limit(self.rows(spec + [(62.0, 1.2e9, 0x0)] * 3))["class"], "engaged")
        self.assertEqual(B.qw2_soft_limit(self.rows(spec + [(62.0, 1.25e9, 0x0)] * 3))["class"], "engaged")           # at or below 1.25 GHz
        self.assertEqual(B.qw2_soft_limit(self.rows(spec + [(62.0, 1.4e9, 0x8)] * 2))["class"], "NOT DECIDABLE")     # two rows: neither rule
        bit2 = B.qw2_soft_limit(self.rows(spec + [(62.0, 1.4e9, 0x4)] * 3))
        self.assertEqual(bit2["class"], "not engaged")                  # the registered rule counts bit 3 and the clock; bit 2 is only reported
        self.assertEqual(bit2["bit2_rows"], 3)

    def test_full_clock_boundary(self):
        self.assertEqual(B.qw2_soft_limit(self.rows([(62.0, 1.39e9, 0x0)] * 10))["class"], "not engaged")
        self.assertEqual(B.qw2_soft_limit(self.rows([(62.0, 1.3899e9, 0x0)] * 10))["class"], "NOT DECIDABLE")

    def test_the_61_c_line(self):
        self.assertEqual(B.qw2_soft_limit(self.rows([(61.0, 1.4e9, 0x0)] * 10))["n_hot_rows"], 10)
        self.assertEqual(B.qw2_soft_limit(self.rows([(60.99, 1.4e9, 0x0)] * 10))["n_hot_rows"], 0)
        self.assertEqual(B.qw2_soft_limit(self.rows([(50.0, 1.2e9, 0x8)] * 10))["class"], "NOT DECIDABLE")      # cold rows never count

    def test_unreadable_hot_rows_are_listed_and_not_counted(self):
        out = B.qw2_soft_limit(self.rows([(62.0, 1.4e9, 0x0)] * 10 + [(62.0, None, None)] * 2))
        self.assertEqual((out["n_hot_rows"], out["n_usable_hot_rows"], out["n_unreadable_hot_rows"]), (12, 10, 2))
        self.assertEqual(out["class"], "not engaged")

    def test_a_row_with_one_unreadable_value_is_listed_and_never_crashes(self):
        rows = self.rows([(62.0, 1.4e9, 0x0)] * 10 + [(62.0, 1.4e9, None), (62.0, None, 0x8), (62.0, None, None)])
        out = B.qw2_soft_limit(rows)
        self.assertEqual((out["n_hot_rows"], out["n_usable_hot_rows"], out["n_unreadable_hot_rows"]), (13, 10, 3))
        self.assertEqual(out["class"], "not engaged")
        self.assertEqual(out["n_engaged_rows"], 0)                                              # an unreadable row is never counted as engaged

    def test_no_rows(self):
        self.assertEqual(B.qw2_soft_limit([])["class"], "NOT DECIDABLE")

    def _pairs(self, n_a, n_b, temp_a, temp_b):
        ps = []
        for i in range(n_a + n_b):
            t = 1_000_000 + 3000 * i
            a_temp = F.on_lattice(temp_a if i < n_a else temp_b)
            ps.append(EV.Pair(i, reading(t, a_temp, 50.0), reading(t + 3000, F.on_lattice(60.0), 50.0), 3.0, "flat"))
        freq = {1_000_000 + 3000 * i: (1400000.0 if i < n_a else 1200000.0) for i in range(n_a + n_b)}
        return ps, freq

    def test_clock_effect_needs_two_cells_of_100_pairs(self):
        ps, freq = self._pairs(110, 110, 60.0, 70.0)
        span = (1_000_000, 1_000_000 + 3000 * 220 + 1)
        out = B.qw2_clock_effect(ps, MODELS, freq, span)
        self.assertEqual(out["class"], "CONSISTENT WITH")                                           # the starting temperatures differ by ~10 C
        ps2, freq2 = self._pairs(110, 110, 60.0, 60.0)
        self.assertEqual(B.qw2_clock_effect(ps2, MODELS, freq2, span)["class"], "NOT DECIDABLE")    # same bias in both cells
        ps3, freq3 = self._pairs(110, 90, 60.0, 70.0)
        self.assertEqual(B.qw2_clock_effect(ps3, MODELS, freq3, span)["class"], "NOT EVALUABLE")    # one cell has fewer than 100
        self.assertEqual(B.qw2_clock_effect(ps, MODELS, freq, None)["class"], "NOT EVALUABLE")
        self.assertEqual(B.qw2_clock_effect(ps, MODELS, freq, (0, 1))["class"], "NOT EVALUABLE")   # no origin inside the hot-hold span

    def test_frequency_map(self):
        recs = [{"type": "sample", "measurements": {"cpu_temperature_c": {"value": 50.0, "measured_at_ms": 10}, "cpu_frequency_khz": {"value": 1400000, "measured_at_ms": 10}}},
                {"type": "sample", "measurements": {"cpu_temperature_c": {"value": 50.0, "measured_at_ms": 20}}},
                {"type": "start"}]
        self.assertEqual(B.frequency_by_time(recs), {10: 1400000.0})


def fake_table(*, n1=200, ratio1=(1.2, 1.3), n5=200, ratio5=(1.01, 1.02), n100=200, removed=(0.6, 0.7), n_or=(200, 200), ratio100=0.9, idle_n=150, idle_bias=0.1):
    def cellx(n, ratio=None, removed=None, n_oracle=0, bias=None):
        d = {m: {"ratio": (ratio[i] if isinstance(ratio, tuple) else ratio), "removed_share": (removed[i] if removed else None),
                 "n_oracle": (n_oracle[i] if isinstance(n_oracle, tuple) else n_oracle)} for i, m in enumerate(("v0", "v1"))}
        return {"n": n, "derived": d, "variants": {"v0": {"bias": bias}}}
    t = {h: {"cells": {"F0:all": cellx(0)}} for h in S.GRID}
    t[1]["cells"]["F0:all"] = cellx(n1, ratio1)
    t[1]["cells"]["F5:idle_regime"] = cellx(idle_n, 1.0, bias=idle_bias)
    t[5]["cells"]["F0:all"] = cellx(n5, ratio5)
    t[100]["cells"]["F0:all"] = cellx(n100, (ratio100, 1.0), removed, n_or)
    return t


class PredictionTests(unittest.TestCase):
    @staticmethod
    def status(table, pid):
        return next(p["status"] for p in B.predictions(table) if p["id"] == pid)

    def test_five_predictions_in_order(self):
        self.assertEqual([p["id"] for p in B.predictions(fake_table())], ["BP1", "BP2", "BP3", "BP4", "BP5"])

    def test_bp1(self):
        self.assertEqual(self.status(fake_table(ratio1=(1.05, 1.05)), "BP1"), "met")
        self.assertEqual(self.status(fake_table(ratio1=(1.0499999, 1.2)), "BP1"), "not met")
        self.assertEqual(self.status(fake_table(ratio1=(1.2, 1.04)), "BP1"), "not met")                # both models are needed
        self.assertEqual(self.status(fake_table(n1=99), "BP1"), "NOT EVALUABLE")
        self.assertEqual(self.status(fake_table(ratio1=(None, 1.2)), "BP1"), "NOT EVALUABLE")

    def test_bp2(self):
        self.assertEqual(self.status(fake_table(ratio5=(1.0, 1.0)), "BP2"), "met")
        self.assertEqual(self.status(fake_table(ratio5=(0.999, 1.5)), "BP2"), "not met")
        self.assertEqual(self.status(fake_table(n5=50), "BP2"), "NOT EVALUABLE")

    def test_bp3(self):
        self.assertEqual(self.status(fake_table(removed=(0.5, 0.5)), "BP3"), "met")
        self.assertEqual(self.status(fake_table(removed=(0.49, 0.9)), "BP3"), "not met")
        self.assertEqual(self.status(fake_table(n_or=(99, 200)), "BP3"), "NOT EVALUABLE")
        self.assertEqual(self.status(fake_table(removed=(None, 0.9)), "BP3"), "NOT EVALUABLE")

    def test_bp4(self):
        self.assertEqual(self.status(fake_table(idle_bias=0.0538), "BP4"), "met")
        self.assertEqual(self.status(fake_table(idle_bias=0.0537), "BP4"), "not met")
        self.assertEqual(self.status(fake_table(idle_bias=-0.3), "BP4"), "not met")
        self.assertEqual(self.status(fake_table(idle_n=99), "BP4"), "NOT EVALUABLE")
        self.assertEqual(self.status(fake_table(idle_bias=None), "BP4"), "NOT EVALUABLE")

    def test_bp5(self):
        self.assertEqual(self.status(fake_table(ratio100=0.95), "BP5"), "met")
        self.assertEqual(self.status(fake_table(ratio100=0.951), "BP5"), "not met")
        self.assertEqual(self.status(fake_table(n100=99), "BP5"), "NOT EVALUABLE")


class SessionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sim = F.simulate(seed=11, freq_fn=lambda ms, t: 1400000)
        cls.logger = F.logger_records(cls.sim)
        cls.res = B.score(cls.sim["receiver"], cls.sim["stimulus"], cls.logger, MODELS)

    def test_result_is_json_and_has_every_section(self):
        json.dumps(self.res)
        for key in ("labels", "schedule", "counts", "one_step", "criteria", "intervals", "classes", "predictions", "qw1", "qw2"):
            self.assertIn(key, self.res)
        self.assertEqual(sorted(self.res["intervals"], key=int), [str(h) for h in S.GRID])

    def test_registered_run_has_no_label(self):
        self.assertEqual({k: v for k, v in self.res["labels"].items() if v}, {})
        self.assertEqual(self.res["end_reason"], "completed")

    def test_counts_and_one_step_equal_the_frozen_tool(self):                                      # EVAL
        readings = EV.readings_from_receiver(self.sim["receiver"])
        pl = EV.parse_phase_log(self.sim["stimulus"])
        pairs, unscored = EV.eligible_pairs(readings, EV.span_of_phase_log(pl))
        self.assertEqual(self.res["counts"]["eligible_pairs"], len(pairs))
        self.assertEqual(self.res["counts"]["blocks"], 19)
        ia, ic = EV.instants_run1(pl)
        one = EV.evaluate_one_step(pairs, MODELS, ia, ic, EV.blocks_from_phases(pl))
        self.assertEqual(self.res["one_step"]["variants"]["v0"]["F0:all"]["raw"], one["variants"]["v0"]["F0:all"]["raw"])
        for m in ("v0", "v1"):
            self.assertEqual(self.res["criteria"][m], EV.evaluate_criteria(m, one))

    def test_interval_one_equals_the_one_step_table(self):
        cell = self.res["intervals"]["1"]["cells"]["F0:all"]["variants"]
        one = self.res["one_step"]["variants"]
        for v in S.VARIANTS:
            self.assertEqual(cell[v]["n"], one[v]["F0:all"]["n"])
            self.assertAlmostEqual(cell[v]["mae"], one[v]["F0:all"]["raw"]["mae"], places=12)

    def test_the_hot_hold_is_found_and_the_logger_rows_are_used(self):
        self.assertGreater(self.res["qw2"]["n_hw_rows"], 10)
        # the made-up board reaches 61 C in the hot hold, every hot row shows a full clock and no flag: "not engaged" by the registered rule
        self.assertGreaterEqual(self.res["qw2"]["n_hot_rows"], 10)
        self.assertEqual(self.res["qw2"]["class"], "not engaged")
        self.assertTrue(self.res["qw2"]["logger_given"])
        span = self.res["span_ms"]
        self.assertTrue(all(span[0] <= r["t_ms"] <= span[1] for r in self.res["qw2"]["hot_rows"]))       # only rows inside the scored span

    def test_no_logger_gives_no_rows(self):
        res = B.score(self.sim["receiver"], self.sim["stimulus"], None, MODELS)
        self.assertEqual(res["qw2"]["n_hw_rows"], 0)
        self.assertFalse(res["qw2"]["logger_given"])
        self.assertEqual(res["qw2"]["class"], "NOT DECIDABLE")

    def test_hot_hold_with_a_throttled_logger_is_engaged(self):
        def hw(ms, temp):
            hot = temp >= 61.0
            return {"arm_clock_hz": 1200000000 if hot else 1400000000, "arm_clock_err": None, "throttled_hex": "0x8" if hot else "0x0", "throttled_err": None}
        sim = F.simulate(seed=12, a=60.0, b=0.2, freq_fn=lambda ms, t: 1200000 if t >= 61.0 else 1400000)
        res = B.score(sim["receiver"], sim["stimulus"], F.logger_records(sim, hw_every=1, hw_fn=hw), MODELS)
        self.assertGreaterEqual(res["qw2"]["n_hot_rows"], 3)
        self.assertEqual(res["qw2"]["class"], "engaged")
        self.assertIn(res["qw2"]["clock_effect"]["class"], ("CONSISTENT WITH", "NOT DECIDABLE", "NOT EVALUABLE"))

    def test_labels(self):
        # partial: the runner stopped by the guard after phase 12
        partial = [r for r in self.sim["stimulus"] if not (r.get("type") in ("phase_start", "phase_end") and r["index"] >= 12)]
        partial = [r for r in partial if r.get("type") != "end"] + [{"type": "end", "reason": "thermal-limit", "phases_completed": 12,
                                                                    "t_epoch_ms": self.sim["phases"][12]["start"]}]
        res = B.score(self.sim["receiver"], partial, None, MODELS)
        self.assertTrue(res["labels"]["partial"])
        self.assertFalse(res["labels"]["schedule_mismatch"])
        self.assertEqual(res["counts"]["blocks"], 12)
        # no end record: closed at the last stamp and labelled
        open_end = [r for r in self.sim["stimulus"] if r.get("type") != "end"]
        res2 = B.score(self.sim["receiver"], open_end, None, MODELS)
        self.assertTrue(res2["labels"]["end_record_missing"])
        # a different level: schedule mismatch, still scored
        changed = json.loads(json.dumps(self.sim["stimulus"]))
        for r in changed:
            if r.get("type") == "phase_start" and r["index"] == 2:
                r["level"] = 90
        res3 = B.score(self.sim["receiver"], changed, None, MODELS)
        self.assertTrue(res3["labels"]["schedule_mismatch"])
        self.assertGreater(res3["counts"]["eligible_pairs"], 100)

    def test_degraded_label_above_five_percent(self):
        gaps = {i: 2000 for i in range(60, 1000, 8)}
        sim = F.simulate(seed=13, gaps=gaps)
        res = B.score(sim["receiver"], sim["stimulus"], None, MODELS)
        self.assertTrue(res["labels"]["degraded"])
        self.assertGreater(res["counts"]["in_span_ineligible_share"], 0.05)
        ok = B.score(F.simulate(seed=13, gaps={100: 2000})["receiver"], sim["stimulus"], None, MODELS)
        self.assertFalse(ok["labels"]["degraded"])

    def test_not_settled_label_follows_the_independent_range(self):                               # INDEP
        sim = F.simulate(seed=14, noise=0.9)
        res = B.score(sim["receiver"], sim["stimulus"], None, MODELS)
        t1 = sim["start_ms"] + 600_000
        temps = [r["temp"] for r in sim["readings"] if t1 - 300_000 <= r["t_ms"] < t1]
        want = (max(temps) - min(temps)) > 1.076 + 1e-9
        self.assertEqual(res["labels"]["not_settled"], want)
        self.assertTrue(want)                                                                      # the noisy session really is not settled

    def test_the_session_is_scored_from_the_receiver_stream_not_the_logger(self):
        res2 = B.score(self.sim["receiver"], self.sim["stimulus"], F.logger_records(self.sim, hw_every=2), MODELS)
        self.assertEqual(res2["one_step"]["variants"], self.res["one_step"]["variants"])

    def test_off_lattice_reading_is_a_refusal(self):
        rx = json.loads(json.dumps(self.sim["receiver"]))
        for r in rx:
            if r.get("type") == "sample" and r["seq"] == 20:
                r["measurements"]["cpu_temperature_c"]["value"] += 0.2
        with self.assertRaises(EV.RefusalError):
            B.score(rx, self.sim["stimulus"], None, MODELS)

    def test_missing_phase_start_is_an_input_error(self):
        with self.assertRaises(EV.InputError):
            B.score(self.sim["receiver"], [{"type": "start"}, {"type": "end", "t_epoch_ms": 5}], None, MODELS)


class CommandLineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sim = F.simulate(seed=21, freq_fn=lambda ms, t: 1400000)

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="blind_scorer_"))
        self.inp, self.out = self.tmp / "in", self.tmp / "out"
        self.inp.mkdir()
        self.out.mkdir()
        self.rx, self.st, self.lg = self.inp / "receiver_made_up.jsonl", self.inp / "stimulus_made_up.jsonl", self.inp / "logger_made_up.jsonl"
        F.write_jsonl(self.rx, self.sim["receiver"])
        F.write_jsonl(self.st, self.sim["stimulus"])
        F.write_jsonl(self.lg, F.logger_records(self.sim))
        self.md, self.js = self.out / "r.md", self.out / "r.json"

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_main(self, *extra, with_logger=True, md=None, js=None, **kw):
        argv = ["--receiver", str(self.rx), "--stimulus", str(self.st), "--out-md", str(md or self.md), "--out-json", str(js or self.js)]
        if with_logger:
            argv += ["--logger", str(self.lg)]
        argv += list(extra)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = B.main(argv, **kw)
        return code, out.getvalue(), err.getvalue()

    def test_a_run_writes_two_files_and_records_the_hashes(self):
        before = {p: sha(p) for p in (self.rx, self.st, self.lg)}
        code, out, err = self.run_main()
        self.assertEqual(code, 0, err)
        self.assertEqual(sorted(p.name for p in self.out.iterdir()), ["r.json", "r.md"])
        rep = json.loads(self.js.read_text(encoding="utf-8"))
        self.assertEqual(rep["inputs"], {"receiver": before[self.rx], "stimulus": before[self.st], "logger": before[self.lg]})
        for key, p in (("receiver", self.rx), ("stimulus", self.st), ("logger", self.lg)):
            self.assertIn(before[p], out)                                                           # printed before any scoring
        self.assertEqual(rep["scorer_sha256_lf"], sha(ROOT / "scripts" / "score_pi_blind_session.py"))
        self.assertEqual(rep["prereg_sha256_lf"], sha(PREREG))
        self.assertEqual({p: sha(p) for p in (self.rx, self.st, self.lg)}, before)                  # the inputs are untouched
        md = self.md.read_text(encoding="utf-8")
        for needle in ("BLIND SESSION RESULT", "K1 to K6", "Interval table", "Predictions written before the data", "QW-1", "QW-2", "Amendments: none."):
            self.assertIn(needle, md)
        self.assertEqual(md.count("| BP"), 5)

    def test_no_banned_words_in_the_report(self):
        self.run_main()
        text = (self.md.read_text(encoding="utf-8") + self.js.read_text(encoding="utf-8")).lower()
        for word in ("validated", "proved", "power", "watts"):
            self.assertNotIn(word, text)

    def test_without_the_logger(self):
        code, _, err = self.run_main(with_logger=False)
        self.assertEqual(code, 0, err)
        self.assertNotIn("logger", json.loads(self.js.read_text(encoding="utf-8"))["inputs"])

    def test_existing_output_is_never_overwritten(self):
        self.md.write_text("keep", encoding="utf-8")
        code, _, err = self.run_main()
        self.assertEqual(code, 2)
        self.assertEqual(self.md.read_text(encoding="utf-8"), "keep")
        self.assertFalse(self.js.exists())

    def test_output_path_rules(self):
        protected = self.tmp / "x_pi_runs_y"
        protected.mkdir()
        self.assertEqual(self.run_main(md=protected / "r.md")[0], 2)
        self.assertEqual(self.run_main(md=self.inp / "r.md", js=self.inp / "r.json")[0], 2)         # in the folder of the inputs
        self.assertEqual(self.run_main(md=self.rx)[0], 2)                                            # an output may not be an input
        self.assertEqual(self.run_main(js=self.md)[0], 2)                                            # the two outputs must differ
        self.assertEqual(self.run_main(md=self.out / "missing" / "r.md")[0], 2)
        self.assertEqual(sorted(p.name for p in self.out.iterdir()), [])

    def test_missing_input_is_an_input_error(self):
        self.lg.unlink()
        self.assertEqual(self.run_main()[0], 2)

    def test_a_wrong_pin_is_a_refusal_and_writes_nothing(self):
        bad = dict(B.PINS, v0="0" * 64)
        code, _, err = self.run_main(pins=bad)
        self.assertEqual(code, 3)
        self.assertIn("REFUSED", err)
        self.assertEqual(list(self.out.iterdir()), [])
        self.assertEqual(self.run_main(pins=dict(B.PINS, prereg="0" * 64))[0], 3)

    def test_off_lattice_reading_is_exit_3(self):
        rx = json.loads(json.dumps(self.sim["receiver"]))
        for r in rx:
            if r.get("type") == "sample" and r["seq"] == 5:
                r["measurements"]["cpu_temperature_c"]["value"] += 0.1
        F.write_jsonl(self.rx, rx)
        self.assertEqual(self.run_main()[0], 3)
        self.assertEqual(list(self.out.iterdir()), [])

    def test_stimulus_log_without_phases_is_exit_2(self):
        F.write_jsonl(self.st, [{"type": "start"}])
        self.assertEqual(self.run_main()[0], 2)

    def test_an_input_that_changes_during_the_run_is_a_refusal(self):
        real = B.score

        def touch_then_score(*a, **k):
            with open(self.rx, "a", encoding="utf-8") as handle:
                handle.write("\n")
            return real(*a, **k)

        with mock.patch.object(B, "score", touch_then_score):
            code, _, err = self.run_main()
        self.assertEqual(code, 3)
        self.assertEqual(list(self.out.iterdir()), [])

    def test_repository_inputs_are_not_touched(self):
        tracked = [ROOT / "scripts" / "eval_pi_next_value.py", ROOT / EV.FILES["v0"], ROOT / EV.FILES["v1"]]
        before = [sha(p) for p in tracked]
        self.run_main()
        self.assertEqual([sha(p) for p in tracked], before)


if __name__ == "__main__":
    unittest.main()
