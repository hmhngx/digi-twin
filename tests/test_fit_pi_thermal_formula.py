"""Tests of scripts/fit_pi_thermal_formula.py, the EXPLORATORY fit of Pi temperature on CPU and memory load
(rules: notes/PI_FORMULA_RULES_2026-11-07.md).

Every input here is a FIXTURE built in this file: a synthetic session from a known first-order model, written as the two
logs the tool reads (a receiver log and a stimulus log). No file of notes/_pi_runs/ is opened. Numbers are worked out
by hand where that is possible (marked HAND), against the closed form of the generating model (marked MODEL), or against an
independent re-computation written in this file (marked INDEP). The tests check the tool against the rules text; they say
nothing about the Pi.
"""
from __future__ import annotations

import ast
import contextlib
import hashlib
import importlib.util
import io
import json
import math
import random
import re
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "fit_pi_thermal_formula.py"
RULES_NOTE = ROOT / "notes" / "PI_FORMULA_RULES_2026-11-07.md"
SCORER = ROOT / "scripts" / "score_pi_thermal_session.py"


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


FM = _load(SCRIPT, "fit_pi_thermal_formula_under_test")

# ----------------------------------------------------------------------------------------------------------------------
# The synthetic world
# ----------------------------------------------------------------------------------------------------------------------
T0_MS = 1_700_000_000_000
STEP_MS = 3000
LOADS_IDLE_CPU = 0.2


class Params:
    def __init__(self, a: float, b: float, d: float, tau: float) -> None:
        self.a, self.b, self.d, self.tau = a, b, d, tau


P_STD = Params(45.0, 0.20, 0.10, 60.0)


def phase_plan(hold_s: int, rest_s: int, idle_s: int, base_mem: float, mem_levels: Tuple[float, float, float]):
    """The 29-phase layout of the real run, with shorter phases. (name, kind, level, duration_s, cpu_pct, mem_pct)."""
    plan = [("idle_start", "idle", 0, idle_s, LOADS_IDLE_CPU, base_mem)]
    for rep in (1, 2):
        for level in (25, 50, 75, 100):
            name = "cpu%d_r%d" % (level, rep)
            plan.append((name, "cpu", level, hold_s, float(level), base_mem))
            plan.append(("rest_" + name, "idle", 0, rest_s, LOADS_IDLE_CPU, base_mem))
        for mib, mem in zip((100, 200, 300), mem_levels):
            name = "mem%d_r%d" % (mib, rep)
            plan.append((name, "mem", mib, hold_s, LOADS_IDLE_CPU, mem))
            plan.append(("rest_" + name, "idle", 0, rest_s, LOADS_IDLE_CPU, base_mem))
    return plan


class World:
    """Synthetic session: readings every ~3 s, loads held between readings, temperature from the exact first-order solution."""

    def __init__(self, tmp: Path, p1: Params = P_STD, p2: Optional[Params] = None, hold_s: int = 60, rest_s: int = 30,
                 idle_s: int = 60, pre_s: int = 60, tail_s: int = 60, noise_sd: float = 0.0, seed: int = 1,
                 cpu_offset_ms: int = 0, mem_offset_ms: int = 0, base_mem: float = 22.0,
                 mem_levels: Tuple[float, float, float] = (33.0, 45.0, 56.0), t_init: float = 40.0) -> None:
        self.tmp = tmp
        self.p1 = p1
        self.p2 = p2 if p2 is not None else p1
        self.plan = phase_plan(hold_s, rest_s, idle_s, base_mem, mem_levels)
        self.stim_start_ms = T0_MS + pre_s * 1000
        self.phases: List[Dict[str, Any]] = []
        t = self.stim_start_ms
        for name, kind, level, dur, cpu, mem in self.plan:
            self.phases.append({"name": name, "kind": kind, "level": level, "duration_s": dur, "cpu": cpu, "mem": mem,
                                "start_ms": t + 14 * len(self.phases), "end_ms": t + dur * 1000 + 14 * len(self.phases)})
            t += dur * 1000
        self.stim_end_ms = self.phases[-1]["end_ms"] + 85
        total_ms = (self.stim_end_ms - T0_MS) + tail_s * 1000
        n = total_ms // STEP_MS
        self.temp_t = [T0_MS + k * STEP_MS + ((k * 7) % 11 - 5) for k in range(n)]
        self.cpu_t = [None if k == 0 else t_ + cpu_offset_ms for k, t_ in enumerate(self.temp_t)]
        self.mem_t = [t_ + mem_offset_ms for t_ in self.temp_t]
        self.cpu_v = [None if k == 0 else self.load_at(t_, "cpu") for k, t_ in enumerate(self.cpu_t)]
        self.mem_v = [self.load_at(t_, "mem") for t_ in self.mem_t]
        self.r2_start_ms = [p for p in self.phases if p["name"] == "cpu25_r2"][0]["start_ms"]
        clean = self._simulate(t_init)
        rng = random.Random(seed)
        self.temps = [v + (rng.gauss(0.0, noise_sd) if noise_sd else 0.0) for v in clean]
        self.receiver_path = tmp / "receiver.jsonl"
        self.stimulus_path = tmp / "stimulus.jsonl"
        self.write()

    def load_at(self, t_ms: int, which: str) -> float:
        for p in self.phases:
            if p["start_ms"] <= t_ms < p["end_ms"]:
                return p[which]
        return LOADS_IDLE_CPU if which == "cpu" else self.plan[0][5]

    def _simulate(self, t_init: float) -> List[float]:
        events: List[Tuple[int, int, str, int]] = []
        for i, t in enumerate(self.cpu_t):
            if t is not None:
                events.append((t, 0, "c", i))
        for i, t in enumerate(self.mem_t):
            events.append((t, 0, "m", i))
        events.append((self.r2_start_ms, 0, "p", 0))
        for i, t in enumerate(self.temp_t):
            events.append((t, 1, "T", i))
        events.sort()
        params = self.p1
        cur_c, cur_m = 0.0, self.mem_v[0]
        temp = t_init
        t_prev = events[0][0]
        out = [0.0] * len(self.temp_t)
        for t, _, kind, idx in events:
            dt = (t - t_prev) / 1000.0
            if dt > 0:
                tss = params.a + params.b * cur_c + params.d * cur_m
                temp = tss + (temp - tss) * math.exp(-dt / params.tau)
            t_prev = t
            if kind == "c":
                cur_c = self.cpu_v[idx]
            elif kind == "m":
                cur_m = self.mem_v[idx]
            elif kind == "p":
                params = self.p2
            else:
                out[idx] = temp
        return out

    def write(self) -> None:
        recs: List[Dict[str, Any]] = [{"type": "start", "started_at_ms": T0_MS, "protocol": 1, "thing_id": "x", "dry_run": False}]
        for k in range(len(self.temp_t)):
            meas: Dict[str, Any] = {
                "memory_utilization": {"value": self.mem_v[k], "measured_at_ms": self.mem_t[k]},
                "cpu_temperature_c": {"value": self.temps[k], "measured_at_ms": self.temp_t[k]},
                "cpu_frequency_khz": {"value": 600000, "measured_at_ms": self.temp_t[k] + 1}}
            if self.cpu_v[k] is not None:
                meas["cpu_utilization"] = {"value": self.cpu_v[k], "measured_at_ms": self.cpu_t[k], "window_ms": 3000}
            recs.append({"type": "sample", "session_id": "s1", "seq": k, "status": "applied", "missed": 0,
                         "sent_at_ms": self.temp_t[k] + 5, "received_at_ms": self.temp_t[k] + 20, "measurements": meas})
            if k == 3:
                recs.append({"type": "probe_served", "t1": 1, "t2": 2, "t3": 3})
        write_jsonl(self.receiver_path, recs)
        srecs: List[Dict[str, Any]] = [{"type": "start", "format": 1, "t_epoch_ms": self.stim_start_ms,
                                        "order": [p["name"] for p in self.phases]}]
        for i, p in enumerate(self.phases):
            srecs.append({"type": "phase_start", "index": i, "name": p["name"], "kind": p["kind"], "level": p["level"],
                          "duration_s": p["duration_s"], "t_epoch_ms": p["start_ms"]})
            srecs.append({"type": "phase_end", "index": i, "name": p["name"], "kind": p["kind"], "level": p["level"],
                          "status": "completed", "t_epoch_ms": p["end_ms"]})
        srecs.append({"type": "end", "reason": "completed", "phases_completed": len(self.phases), "t_epoch_ms": self.stim_end_ms})
        write_jsonl(self.stimulus_path, srecs)

    def phase(self, name: str) -> Dict[str, Any]:
        return [p for p in self.phases if p["name"] == name][0]


def read_records(path: Path) -> List[Dict[str, Any]]:
    with open(path, "rb") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def write_jsonl(path: Path, records: List[Dict[str, Any]]) -> Path:
    with open(path, "wb") as fh:
        for rec in records:
            fh.write((json.dumps(rec) + "\n").encode("utf-8"))
    return path


def independent_anchors(world: World) -> Dict[str, Any]:
    """INDEP: the anchors of the world worked out here, without the tool. Used as the expected values of a synthetic spec."""
    temps = [round(v, 3) for v in world.temps]
    ts = world.temp_t
    spec: Dict[str, Any] = {}
    spec["z1"] = {"n": len(temps), "span_s": round((ts[-1] - ts[0]) / 1000.0, 3), "min": min(temps), "max": max(temps),
                  "first": temps[0], "last": temps[-1]}
    edges = (15000, 30000, 60000, 120000)
    labels = ("0-15", "15-30", "30-60", "60-120", "120-240")
    sums = [0.0] * 5
    counts = [0] * 5
    for i in range(9, len(ts)):
        for j in range(i + 1, len(ts)):
            h = ts[j] - ts[i]
            if h > 240000:
                break
            idx = sum(1 for e in edges if e <= h)
            sums[idx] += abs(world.temps[i] - world.temps[j])
            counts[idx] += 1
    spec["z2"] = {lab: (round(s / c, 4), c) for lab, s, c in zip(labels, sums, counts)}
    spec["z3"] = {"expected": {25: 25.0, 50: 50.0, 75: 75.0, 100: 100.0}, "tolerance": 3.0}
    spec["z4"] = {L: sum(1 for t in ts if ts[-1] - t >= L * 1000) for L in (120, 240, 300)}
    kinds: Dict[str, int] = {}
    for p in world.phases:
        kinds[p["kind"]] = kinds.get(p["kind"], 0) + 1
    spec["z5"] = {"names": [p["name"] for p in world.phases], "kinds": kinds}
    return spec


def to_anchor_spec(raw: Dict[str, Any]) -> Dict[str, Any]:
    return raw


def run_main(argv: List[str], **kwargs: Any) -> Tuple[int, str]:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
        code = FM.main(argv, **kwargs)
    return code, buf.getvalue()


class TmpCase(unittest.TestCase):
    def setUp(self) -> None:
        self._td = tempfile.TemporaryDirectory()
        self.addCleanup(self._td.cleanup)
        self.tmp = Path(self._td.name)


# ----------------------------------------------------------------------------------------------------------------------
class ConstantsAgainstTheRules(unittest.TestCase):
    def test_tau_grid_is_the_16_values_of_method_c(self):
        scorer = _load(SCORER, "score_pi_thermal_session_for_grid")
        self.assertEqual(FM.TAU_GRID_S, tuple(scorer.TAU_GRID_S))
        self.assertEqual(len(FM.TAU_GRID_S), 16)

    def test_constants_match_the_rules_text(self):
        text = RULES_NOTE.read_text(encoding="utf-8")
        self.assertIn("(10, 15, 20, 30, 45, 60, 90, 120, 180, 240, 360, 480, 720, 1080, 1620, 2400)", text)
        self.assertEqual(FM.HORIZONS_S, (15, 30, 60, 120, 240, 300))
        self.assertIn("{15, 30, 60, 120, 240, 300}", text)
        self.assertEqual(FM.TARGET_TOLERANCE_MS, 1500)
        self.assertIn("+/- 1.5 s", text)
        self.assertEqual(FM.MARGIN_C, 0.54)
        self.assertIn("0.54 C", text)
        self.assertIn("EXPLORATORY", text)
        self.assertEqual(FM.MEMORY_NOT_IDENTIFIED, "memory effect not identified")
        self.assertIn('"memory effect not identified"', text)

    def test_anchor_numbers_are_the_ones_in_the_rules_text(self):
        text = RULES_NOTE.read_text(encoding="utf-8")
        z1 = FM.ANCHORS["z1"]
        self.assertEqual((z1["n"], z1["span_s"], z1["min"], z1["max"], z1["first"], z1["last"]),
                         (762, 2283.001, 47.774, 70.908, 48.312, 50.464))
        for token in ("762", "2283.001", "47.774", "70.908", "48.312", "50.464"):
            self.assertIn(token, text)
        z2 = FM.ANCHORS["z2"]
        self.assertEqual(z2, {"0-15": (0.7494, 3064), "15-30": (1.4899, 3754), "30-60": (2.2915, 7409),
                              "60-120": (3.2170, 14431), "120-240": (4.9160, 28215)})
        for token in ("0.7494", "3064", "1.4899", "3754", "2.2915", "7409", "3.2170", "14431", "4.9160", "28215"):
            self.assertIn(token, text)
        self.assertEqual(FM.ANCHORS["z3"]["expected"], {25: 25.0, 50: 49.5, 75: 74.1, 100: 98.5})
        self.assertEqual(FM.ANCHORS["z3"]["tolerance"], 3.0)
        self.assertEqual(FM.ANCHORS["z4"], {300: 662, 120: 722, 240: 682})
        names = FM.ANCHORS["z5"]["names"]
        self.assertEqual(len(names), 29)
        self.assertEqual(FM.ANCHORS["z5"]["kinds"], {"cpu": 8, "mem": 6, "idle": 15})
        self.assertEqual(names[0], "idle_start")
        self.assertEqual(names[-1], "rest_mem300_r2")
        self.assertTrue(all(n in text for n in ("cpu25_r1", "rest_mem300_r1", "cpu25_r2", "rest_mem300_r2")))

    def test_the_tool_expects_the_frozen_rules_note(self):
        raw = RULES_NOTE.read_bytes()
        digests = {hashlib.sha256(raw).hexdigest(), hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest()}
        self.assertIn(FM.RULES_NOTE_SHA256, digests)

    def test_extrapolation_text(self):
        self.assertIn("70.908", FM.EXTRAPOLATION_DISCLOSURE)
        self.assertIn("75.0", FM.EXTRAPOLATION_DISCLOSURE)
        self.assertIn("extrapolation", FM.EXTRAPOLATION_DISCLOSURE)
        self.assertIn("EXTRAPOLATION", RULES_NOTE.read_text(encoding="utf-8"))


# ----------------------------------------------------------------------------------------------------------------------
class LoadSeriesTests(unittest.TestCase):
    def setUp(self) -> None:
        self.s = FM.LoadSeries([FM.Reading(1000, 10.0), FM.Reading(4000, 20.0), FM.Reading(7000, 30.0)])

    def test_level_is_the_latest_reading_at_or_before_t(self):
        self.assertIsNone(self.s.at(999))
        self.assertEqual(self.s.at(1000), 10.0)
        self.assertEqual(self.s.at(3999), 10.0)
        self.assertEqual(self.s.at(4000), 20.0)
        self.assertEqual(self.s.at(10_000_000), 30.0)

    def test_segments_hold_each_reading_until_the_next(self):
        # HAND: origin 2000 ms, target 8000 ms. 10 over [2,4) s, 20 over [4,7), 30 over [7,8) -> relative 0-2, 2-5, 5-6
        segs = self.s.segments(2000, 8000)
        self.assertEqual([(a, b, v) for a, b, v in segs], [(0.0, 2.0, 10.0), (2.0, 5.0, 20.0), (5.0, 6.0, 30.0)])

    def test_reading_exactly_at_the_target_starts_no_segment(self):
        segs = self.s.segments(2000, 7000)
        self.assertEqual(segs, [(0.0, 2.0, 10.0), (2.0, 5.0, 20.0)])

    def test_reading_exactly_at_the_origin_is_the_level(self):
        segs = self.s.segments(4000, 6000)
        self.assertEqual(segs, [(0.0, 2.0, 20.0)])

    def test_undefined_before_the_first_reading(self):
        self.assertIsNone(self.s.segments(500, 3000))


class IntegralTests(unittest.TestCase):
    def test_constant_load_gives_load_times_w(self):
        segs = [(0.0, 3.0, 40.0), (3.0, 10.0, 40.0)]
        tau, h = 60.0, 10.0
        self.assertAlmostEqual(FM.weighted_integral(segs, tau), 40.0 * (1.0 - math.exp(-h / tau)), places=12)

    def test_matches_numerical_quadrature(self):
        # MODEL: (1/tau) * integral_0^h exp(-(h-s)/tau) * load(s) ds, midpoint rule with 200000 steps
        segs = [(0.0, 7.0, 10.0), (7.0, 12.5, 80.0), (12.5, 30.0, 35.0)]
        tau, h = 20.0, 30.0
        n = 20000
        acc = 0.0
        for a, b, load in segs:                         # midpoint rule inside each segment (the integrand is smooth there)
            step = (b - a) / n
            for i in range(n):
                s = a + (i + 0.5) * step
                acc += math.exp(-(h - s) / tau) / tau * load * step
        self.assertAlmostEqual(FM.weighted_integral(segs, tau), acc, places=4)

    def test_recent_load_counts_more_than_old_load(self):
        old_high = [(0.0, 10.0, 100.0), (10.0, 20.0, 0.0)]
        new_high = [(0.0, 10.0, 0.0), (10.0, 20.0, 100.0)]
        self.assertGreater(FM.weighted_integral(new_high, 15.0), FM.weighted_integral(old_high, 15.0))


class OlsTests(unittest.TestCase):
    def test_recovers_an_exact_linear_relation(self):
        rows = [(1.0, 0.0), (1.0, 1.0), (1.0, 2.0), (1.0, 3.0)]
        ys = [3.0 + 2.0 * r[1] for r in rows]
        sol = FM.ols(rows, ys)
        self.assertAlmostEqual(sol[0], 3.0, places=10)
        self.assertAlmostEqual(sol[1], 2.0, places=10)

    def test_three_columns(self):
        rows = [(1.0, x, z) for x, z in ((0, 0), (1, 0), (0, 1), (2, 3), (4, 1), (3, 5))]
        ys = [1.5 + 0.5 * r[1] - 2.0 * r[2] for r in rows]
        sol = FM.ols(rows, ys)
        for got, want in zip(sol, (1.5, 0.5, -2.0)):
            self.assertAlmostEqual(got, want, places=9)

    def test_a_constant_second_column_is_singular(self):
        rows = [(1.0, 5.0), (1.0, 5.0), (1.0, 5.0)]
        self.assertIsNone(FM.ols(rows, [1.0, 2.0, 3.0]))

    def test_least_squares_not_interpolation(self):
        # HAND: points (0,0),(1,1),(2,1): fit y = c0 + c1*x -> slope 0.5, intercept 1/6
        rows = [(1.0, 0.0), (1.0, 1.0), (1.0, 2.0)]
        sol = FM.ols(rows, [0.0, 1.0, 1.0])
        self.assertAlmostEqual(sol[1], 0.5, places=12)
        self.assertAlmostEqual(sol[0], 1.0 / 6.0, places=12)


# ----------------------------------------------------------------------------------------------------------------------
def readings(times_ms: List[int], values: Optional[List[float]] = None):
    values = values if values is not None else [50.0] * len(times_ms)
    return [FM.Reading(t, v) for t, v in zip(times_ms, values)]


def flat_load(t_ms: int = 0, value: float = 10.0):
    return FM.LoadSeries([FM.Reading(t_ms, value)])


class PairRuleTests(unittest.TestCase):
    def build(self, times, span, horizons=(15,), values=None):
        temp = readings(times, values)
        return FM.build_pairs(temp, flat_load(), flat_load(), span, horizons)

    def test_target_is_the_nearest_reading_to_origin_plus_h(self):
        pairs, _ = self.build([0, 14000, 15200, 16000, 40000], (0, 40000))
        origin0 = [p for p in pairs if p.origin_ms == 0]
        self.assertEqual([p.target_ms for p in origin0], [15200])

    def test_limit_of_1_5_s_is_inclusive(self):
        pairs, skipped = self.build([0, 16500], (0, 20000))
        self.assertEqual([(p.origin_ms, p.target_ms) for p in pairs], [(0, 16500)])
        pairs, skipped = self.build([0, 16501], (0, 20000))
        self.assertEqual(pairs, [])
        self.assertEqual(skipped["no_target"], 2)       # the origin at 0 and the origin at 16501 both have none

    def test_below_the_limit_on_the_early_side_is_inclusive_too(self):
        pairs, _ = self.build([0, 13500], (0, 20000))
        self.assertEqual([(p.origin_ms, p.target_ms) for p in pairs], [(0, 13500)])
        pairs, _ = self.build([0, 13499], (0, 20000))
        self.assertEqual(pairs, [])

    def test_equally_near_readings_take_the_earlier_one(self):
        pairs, _ = self.build([0, 14000, 16000], (0, 20000))
        self.assertEqual([(p.origin_ms, p.target_ms) for p in pairs if p.origin_ms == 0], [(0, 14000)])

    def test_a_target_is_always_a_later_reading_than_the_origin(self):
        # with a 1 s horizon the nearest reading to origin + 1 s is the origin itself (1.0 s away, inside 1.5 s): not a target
        temp = readings([0, 5000])
        pairs, skipped = FM.build_pairs(temp, flat_load(), flat_load(), (0, 5000), horizons=(1,))
        self.assertEqual(pairs, [])
        self.assertEqual(skipped["no_target"], 2)

    def test_exactly_300_s_is_included(self):
        pairs, _ = self.build([0, 300000], (0, 300000), horizons=(300,))
        self.assertEqual([(p.origin_ms, p.target_ms, p.dt_s) for p in pairs], [(0, 300000, 300.0)])

    def test_a_target_outside_the_fold_drops_the_pair(self):
        pairs, skipped = self.build([0, 15000], (0, 14999))
        self.assertEqual(pairs, [])
        self.assertEqual(skipped["target_outside_fold"], 1)

    def test_an_origin_outside_the_fold_is_not_an_origin(self):
        pairs, _ = self.build([0, 15000, 30000], (1, 30000))
        self.assertEqual([(p.origin_ms, p.target_ms) for p in pairs], [(15000, 30000)])

    def test_span_ends_are_closed(self):
        pairs, _ = self.build([0, 15000], (0, 15000))
        self.assertEqual([(p.origin_ms, p.target_ms) for p in pairs], [(0, 15000)])

    def test_a_pair_straddling_two_folds_belongs_to_neither(self):
        times = list(range(0, 61000, 3000))
        temp = readings(times)
        a, _ = FM.build_pairs(temp, flat_load(), flat_load(), (0, 30000), (15,))
        b, _ = FM.build_pairs(temp, flat_load(), flat_load(), (30001, 60000), (15,))
        pairs_ab = {(p.origin_ms, p.target_ms) for p in a} | {(p.origin_ms, p.target_ms) for p in b}
        self.assertNotIn((24000, 39000), pairs_ab)
        self.assertIn((0, 15000), pairs_ab)
        self.assertIn((33000, 48000), pairs_ab)

    def test_the_model_uses_the_actual_elapsed_time(self):
        pairs, _ = self.build([0, 15200], (0, 20000))
        self.assertAlmostEqual(pairs[0].dt_s, 15.2)
        self.assertEqual(pairs[0].horizon_s, 15)

    def test_a_pair_with_no_load_at_the_origin_is_skipped(self):
        temp = readings([0, 15000])
        late_cpu = FM.LoadSeries([FM.Reading(5000, 10.0)])
        pairs, skipped = FM.build_pairs(temp, late_cpu, flat_load(), (0, 15000), (15,))
        self.assertEqual(pairs, [])
        self.assertEqual(skipped["no_load"], 1)

    def test_all_six_horizons_are_used(self):
        times = list(range(0, 301000, 3000))
        pairs, _ = FM.build_pairs(readings(times), flat_load(), flat_load(), (0, 300000), FM.HORIZONS_S)
        self.assertEqual(sorted({p.horizon_s for p in pairs}), [15, 30, 60, 120, 240, 300])


class FoldSpanTests(TmpCase):
    def test_r1_and_r2_spans_and_the_end_of_the_run(self):
        w = World(self.tmp)
        data = FM.load_data(w.receiver_path, w.stimulus_path)
        spans = FM.fold_spans(data)
        self.assertEqual(spans["R1"], (w.phase("cpu25_r1")["start_ms"], w.phase("rest_mem300_r1")["end_ms"]))
        self.assertEqual(spans["R2"], (w.phase("cpu25_r2")["start_ms"], w.stim_end_ms))
        self.assertGreater(spans["R2"][0], spans["R1"][1])

    def test_readings_after_the_stimulus_end_belong_to_no_fold(self):
        w = World(self.tmp)
        data = FM.load_data(w.receiver_path, w.stimulus_path)
        spans = FM.fold_spans(data)
        tail = [r for r in data.temp if r.t_ms > w.stim_end_ms]
        self.assertGreater(len(tail), 10)
        temp = data.temp
        for name, span in spans.items():
            pairs, _ = FM.build_pairs(temp, FM.LoadSeries(data.cpu), FM.LoadSeries(data.mem), span, FM.HORIZONS_S)
            self.assertTrue(pairs)
            self.assertTrue(all(span[0] <= p.origin_ms and p.target_ms <= span[1] for p in pairs))

    def test_idle_start_and_the_pre_roll_are_in_no_fold(self):
        w = World(self.tmp)
        data = FM.load_data(w.receiver_path, w.stimulus_path)
        r1 = FM.fold_spans(data)["R1"]
        self.assertGreater(r1[0], w.phase("idle_start")["end_ms"] - 1)

    def test_a_missing_phase_is_an_input_error(self):
        w = World(self.tmp)
        recs = read_records(w.stimulus_path)
        recs = [r for r in recs if r.get("name") != "cpu25_r2"]
        write_jsonl(w.stimulus_path, recs)
        data = FM.load_data(w.receiver_path, w.stimulus_path)
        with self.assertRaises(FM.InputError):
            FM.fold_spans(data)


# ----------------------------------------------------------------------------------------------------------------------
class MetricsAndVerdictTests(unittest.TestCase):
    def make_pair(self, t_origin, t_target):
        return FM.Pair("R1", 15, 0, 15000, 15.0, t_origin, t_target, ((0.0, 15.0, 10.0),), ((0.0, 15.0, 10.0),))

    def test_hold_last_predicts_the_origin_value_and_bias_is_prediction_minus_actual(self):
        pairs = [self.make_pair(50.0, 52.0), self.make_pair(50.0, 49.0)]
        m = FM.horizon_metrics(pairs, lambda p: p.t_origin)
        self.assertEqual(m[15]["n"], 2)
        self.assertAlmostEqual(m[15]["mae"], 1.5)         # (2 + 1) / 2
        self.assertAlmostEqual(m[15]["bias"], -0.5)       # ((50-52) + (50-49)) / 2
        self.assertEqual(m[30]["n"], 0)
        self.assertIsNone(m[30]["mae"])

    def test_verdict_needs_a_gap_above_the_margin_in_both_directions(self):
        self.assertEqual(FM.verdict([0.541, 0.541]), FM.VERDICT_BETTER)
        self.assertEqual(FM.verdict([0.54, 0.9]), FM.VERDICT_NONE)         # exactly the margin does not exceed it
        self.assertEqual(FM.verdict([0.9, 0.53]), FM.VERDICT_NONE)
        self.assertEqual(FM.verdict([None, 2.0]), FM.VERDICT_NONE)
        self.assertEqual(FM.verdict([-3.0, 2.0]), FM.VERDICT_NONE)         # a model worse in one direction claims nothing
        self.assertEqual(FM.VERDICT_NONE, "no difference claimed")

    def test_floating_noise_just_above_the_margin_is_not_a_win(self):
        self.assertEqual(FM.verdict([0.54 + 1e-12, 0.54 + 1e-12]), FM.VERDICT_NONE)

    def test_gap_is_mae_of_hold_last_minus_mae_of_the_model(self):
        base = {h: {"n": 3, "mae": 2.0, "bias": 0.0} for h in FM.HORIZONS_S}
        model = {h: {"n": 3, "mae": 0.5, "bias": 0.1} for h in FM.HORIZONS_S}
        self.assertAlmostEqual(FM.gaps_vs_hold_last(base, model)[15], 1.5)
        empty = {h: {"n": 0, "mae": None, "bias": None} for h in FM.HORIZONS_S}
        self.assertIsNone(FM.gaps_vs_hold_last(base, empty)[15])


# ----------------------------------------------------------------------------------------------------------------------
class RecoveryTests(TmpCase):
    def analyse(self, **kw):
        w = World(self.tmp, **kw)
        return w, FM.analyse(FM.load_data(w.receiver_path, w.stimulus_path))

    def test_noise_free_data_recovers_the_known_parameters(self):
        w, res = self.analyse()
        for fold in ("R1", "R2", "both"):
            m2 = res["fits"][fold]["M2"]
            self.assertTrue(m2["usable"], fold)
            self.assertEqual(m2["tau"], 60.0, fold)
            self.assertAlmostEqual(m2["a"], 45.0, places=6)
            self.assertAlmostEqual(m2["b"], 0.20, places=8)
            self.assertAlmostEqual(m2["d"], 0.10, places=8)
            self.assertLess(m2["sse"], 1e-12)
            self.assertFalse(m2["edge"])

    def test_cpu_only_model_cannot_explain_the_memory_effect(self):
        w, res = self.analyse()
        m1 = res["fits"]["R1"]["M1"]
        self.assertTrue(m1["usable"])
        self.assertGreater(m1["sse"], 1e-3)
        self.assertEqual(m1["d"], 0.0)

    def test_cpu_only_world_is_recovered_by_m1(self):
        w, res = self.analyse(p1=Params(48.0, 0.25, 0.0, 120.0))
        m1 = res["fits"]["both"]["M1"]
        self.assertEqual(m1["tau"], 120.0)
        self.assertAlmostEqual(m1["a"], 48.0, places=6)
        self.assertAlmostEqual(m1["b"], 0.25, places=8)
        self.assertLess(m1["sse"], 1e-12)

    def test_recovery_with_seeded_noise_stays_close(self):
        w, res = self.analyse(noise_sd=0.05, seed=11)
        m2 = res["fits"]["both"]["M2"]
        self.assertEqual(m2["tau"], 60.0)
        self.assertAlmostEqual(m2["a"], 45.0, delta=1.0)
        self.assertAlmostEqual(m2["b"], 0.20, delta=0.01)
        self.assertAlmostEqual(m2["d"], 0.10, delta=0.02)

    def test_the_tau_search_runs_over_the_whole_grid_and_records_every_sse(self):
        w, res = self.analyse()
        table = res["fits"]["R1"]["M1"]["sse_by_tau"]
        self.assertEqual(sorted(table), sorted(FM.TAU_GRID_S))
        self.assertEqual(len(table), 16)
        best = min(t for t, s in table.items() if s is not None and s == min(x for x in table.values() if x is not None))
        self.assertEqual(float(best), res["fits"]["R1"]["M1"]["tau"])

    def test_cpu_offset_of_a_few_ms_changes_little(self):
        w, res = self.analyse(cpu_offset_ms=-2, mem_offset_ms=-1)
        m2 = res["fits"]["both"]["M2"]
        self.assertEqual(m2["tau"], 60.0)
        self.assertAlmostEqual(m2["b"], 0.20, places=8)

    def test_negative_b_is_flagged_anomalous_everywhere(self):
        w, res = self.analyse(p1=Params(70.0, -0.20, 0.0, 60.0))
        self.assertLess(res["fits"]["both"]["M1"]["b"], 0.0)
        self.assertTrue(res["fits"]["both"]["M1"]["anomalous_b"])
        self.assertTrue(any("ANOMALOUS" in a and "b < 0" in a for a in res["anomalies"]))
        text = FM.render_report(res, {"inputs": {}, "anchors": [], "rules": {}})
        self.assertIn("ANOMALOUS", text)

    def test_ordinary_world_has_no_anomaly(self):
        w, res = self.analyse()
        self.assertEqual(res["anomalies"], [])
        self.assertFalse(res["fits"]["both"]["M1"]["anomalous_b"])


class TauSelectionTests(unittest.TestCase):
    def pairs_with_zero_everything(self):
        # origin and target both 0.0 C: y = 0 at every tau, so the least squares solution is 0 and SSE = 0 at every tau
        out = []
        for i, cpu in enumerate((10.0, 40.0, 70.0, 100.0, 25.0, 55.0)):
            segs_cpu = ((0.0, 30.0, cpu),)
            segs_mem = ((0.0, 30.0, 20.0 + 3.0 * i),)
            out.append(FM.Pair("R1", 30, 0, 30000, 30.0, 0.0, 0.0, segs_cpu, segs_mem))
        return out

    def test_equal_sse_goes_to_the_smaller_tau_and_the_edge_is_reported(self):
        fit = FM.fit_model(self.pairs_with_zero_everything(), with_mem=False)
        self.assertTrue(fit.usable)
        self.assertEqual(fit.tau, 10.0)
        self.assertEqual(fit.edge, "first")
        self.assertEqual(sorted(fit.sse_by_tau), sorted(FM.TAU_GRID_S))

    def test_too_few_pairs_is_not_fitted(self):
        fit = FM.fit_model(self.pairs_with_zero_everything()[:2], with_mem=False)
        self.assertFalse(fit.usable)
        self.assertIn("fewer than", fit.reason)

    def test_constant_load_makes_every_tau_singular_and_the_model_unfitted(self):
        pairs = []
        for t_o, t_t in ((50.0, 51.0), (51.0, 52.5), (52.0, 52.2), (49.0, 50.9)):
            pairs.append(FM.Pair("R1", 30, 0, 30000, 30.0, t_o, t_t, ((0.0, 30.0, 40.0),), ((0.0, 30.0, 20.0),)))
        fit = FM.fit_model(pairs, with_mem=False)
        self.assertFalse(fit.usable)
        self.assertIn("singular", fit.reason)
        self.assertTrue(all(v is None for v in fit.sse_by_tau.values()))

    def test_the_last_value_of_the_grid_is_reported_as_an_edge(self):
        # a world that heats very slowly (tau 2400 s) with several load levels; the fit must sit on the last grid value
        pairs = []
        tau, a, b = 2400.0, 40.0, 0.2
        for i, (cpu, t_o) in enumerate(((0.0, 40.0), (50.0, 41.0), (100.0, 42.0), (25.0, 43.0), (75.0, 44.0), (10.0, 45.0))):
            h = 120.0 + 10.0 * i
            segs = ((0.0, h, cpu),)
            w = 1.0 - math.exp(-h / tau)
            t_t = t_o * math.exp(-h / tau) + a * w + b * cpu * w
            pairs.append(FM.Pair("R1", 120, 0, int(h * 1000), h, t_o, t_t, segs, ((0.0, h, 20.0),)))
        fit = FM.fit_model(pairs, with_mem=False)
        self.assertEqual(fit.tau, 2400.0)
        self.assertEqual(fit.edge, "last")
        self.assertAlmostEqual(fit.b, 0.2, places=7)


class TwoFoldSwapTests(TmpCase):
    def test_each_direction_is_fitted_on_one_fold_and_scored_on_the_other(self):
        r1 = Params(45.0, 0.20, 0.10, 60.0)
        r2 = Params(50.0, 0.15, 0.10, 120.0)
        w = World(self.tmp, p1=r1, p2=r2)
        data = FM.load_data(w.receiver_path, w.stimulus_path)
        res = FM.analyse(data)
        # the fold fits recover their own fold's parameters
        self.assertEqual(res["fits"]["R1"]["M2"]["tau"], 60.0)
        self.assertAlmostEqual(res["fits"]["R1"]["M2"]["a"], 45.0, places=5)
        self.assertEqual(res["fits"]["R2"]["M2"]["tau"], 120.0)
        self.assertAlmostEqual(res["fits"]["R2"]["M2"]["a"], 50.0, places=5)
        # training pair counts are the fold's own
        spans = FM.fold_spans(data)
        n1 = {h: sum(1 for p in FM.build_pairs(data.temp, FM.LoadSeries(data.cpu), FM.LoadSeries(data.mem), spans["R1"], FM.HORIZONS_S)[0] if p.horizon_s == h) for h in FM.HORIZONS_S}
        n2 = {h: sum(1 for p in FM.build_pairs(data.temp, FM.LoadSeries(data.cpu), FM.LoadSeries(data.mem), spans["R2"], FM.HORIZONS_S)[0] if p.horizon_s == h) for h in FM.HORIZONS_S}
        self.assertEqual({h: res["scores"]["R1->R2"]["M1"][h]["n"] for h in FM.HORIZONS_S}, n2)
        self.assertEqual({h: res["scores"]["R2->R1"]["M1"][h]["n"] for h in FM.HORIZONS_S}, n1)
        self.assertEqual(res["fits"]["R1"]["M1"]["n_pairs"], sum(n1.values()))
        self.assertEqual(res["fits"]["R2"]["M1"]["n_pairs"], sum(n2.values()))
        # a model fitted on the other fold is wrong here (the worlds differ), while the in-sample reference is exact
        self.assertGreater(res["scores"]["R1->R2"]["M2"][240]["mae"], 0.5)
        self.assertGreater(res["scores"]["R2->R1"]["M2"][240]["mae"], 0.5)

    def test_the_reference_fit_is_labelled_and_not_a_test(self):
        w = World(self.tmp)
        res = FM.analyse(FM.load_data(w.receiver_path, w.stimulus_path))
        self.assertIn("REFERENCE_both_in_sample", res["scores"])
        text = FM.render_report(res, {"inputs": {}, "anchors": [], "rules": {}})
        self.assertIn("REFERENCE", text)
        self.assertIn("in-sample", text)

    def test_the_fold_fits_never_see_the_other_fold(self):
        # R2's world is hot (a=60); if the R1 fit used R2 pairs, its intercept could not be 45.
        w = World(self.tmp, p1=Params(45.0, 0.20, 0.10, 60.0), p2=Params(60.0, 0.20, 0.10, 60.0))
        res = FM.analyse(FM.load_data(w.receiver_path, w.stimulus_path))
        self.assertAlmostEqual(res["fits"]["R1"]["M2"]["a"], 45.0, places=5)
        self.assertAlmostEqual(res["fits"]["R2"]["M2"]["a"], 60.0, places=5)


# ----------------------------------------------------------------------------------------------------------------------
class MemoryGateUnitTests(unittest.TestCase):
    def maes(self, m1_vals, m2_vals_a, m2_vals_b=None):
        """mae[direction][model][h]; m2_vals_a for R1->R2, m2_vals_b for R2->R1 (default the same)."""
        m2_vals_b = m2_vals_a if m2_vals_b is None else m2_vals_b
        hs = FM.HORIZONS_S
        return {"R1->R2": {"M1": dict(zip(hs, m1_vals)), "M2": dict(zip(hs, m2_vals_a))},
                "R2->R1": {"M1": dict(zip(hs, m1_vals)), "M2": dict(zip(hs, m2_vals_b))}}

    def test_passes_when_the_sign_agrees_and_m2_wins_a_majority_in_both_directions(self):
        gate = FM.memory_gate({"R1": 0.1, "R2": 0.2}, self.maes([1] * 6, [0.5] * 6))
        self.assertTrue(gate["passed"])
        self.assertEqual(gate["horizons_m2_lower_in_both"], 6)

    def test_a_change_of_sign_of_d_is_not_identified(self):
        gate = FM.memory_gate({"R1": 0.1, "R2": -0.1}, self.maes([1] * 6, [0.5] * 6))
        self.assertFalse(gate["passed"])
        self.assertEqual(gate["statement"], "memory effect not identified")

    def test_m2_that_does_not_beat_m1_is_not_identified(self):
        gate = FM.memory_gate({"R1": 0.1, "R2": 0.1}, self.maes([1] * 6, [1.5] * 6))
        self.assertFalse(gate["passed"])
        self.assertEqual(gate["statement"], "memory effect not identified")

    def test_a_tie_is_not_lower(self):
        gate = FM.memory_gate({"R1": 0.1, "R2": 0.1}, self.maes([1] * 6, [1] * 6))
        self.assertFalse(gate["passed"])

    def test_the_majority_is_four_of_six_in_both_directions(self):
        m2_good = [0.5, 0.5, 0.5, 0.5, 2.0, 2.0]
        gate = FM.memory_gate({"R1": 0.1, "R2": 0.1}, self.maes([1] * 6, m2_good))
        self.assertTrue(gate["passed"])
        three = [0.5, 0.5, 0.5, 2.0, 2.0, 2.0]
        gate = FM.memory_gate({"R1": 0.1, "R2": 0.1}, self.maes([1] * 6, three))
        self.assertFalse(gate["passed"])
        self.assertEqual(gate["horizons_m2_lower_in_both"], 3)

    def test_both_directions_must_agree_at_a_horizon(self):
        # forward wins at horizons 1-4, backward only at 1-3: horizon 4 does not count
        fwd = [0.5, 0.5, 0.5, 0.5, 2.0, 2.0]
        bwd = [0.5, 0.5, 0.5, 2.0, 2.0, 2.0]
        gate = FM.memory_gate({"R1": 0.1, "R2": 0.1}, self.maes([1] * 6, fwd, bwd))
        self.assertEqual(gate["horizons_m2_lower_in_both"], 3)
        self.assertFalse(gate["passed"])

    def test_a_coefficient_of_exactly_zero_has_no_sign(self):
        gate = FM.memory_gate({"R1": 0.0, "R2": 0.0}, self.maes([1] * 6, [0.5] * 6))
        self.assertFalse(gate["passed"])

    def test_an_unusable_fit_is_not_identified(self):
        gate = FM.memory_gate({"R1": None, "R2": 0.1}, self.maes([1] * 6, [0.5] * 6))
        self.assertFalse(gate["passed"])


class MemoryGateIntegrationTests(TmpCase):
    def test_a_real_memory_effect_in_both_folds_passes_the_gate(self):
        w = World(self.tmp, p1=Params(45.0, 0.20, 0.10, 60.0))
        res = FM.analyse(FM.load_data(w.receiver_path, w.stimulus_path))
        self.assertTrue(res["memory_gate"]["passed"])
        self.assertTrue(res["m2_reported"])
        text = FM.render_report(res, {"inputs": {}, "anchors": [], "rules": {}})
        self.assertNotIn("memory effect not identified", text)
        self.assertIn("M2", text)

    def test_opposite_memory_effects_in_the_two_folds_are_not_identified(self):
        w = World(self.tmp, p1=Params(45.0, 0.20, 0.10, 60.0), p2=Params(45.0, 0.20, -0.10, 60.0))
        res = FM.analyse(FM.load_data(w.receiver_path, w.stimulus_path))
        self.assertFalse(res["memory_gate"]["passed"])
        self.assertFalse(res["m2_reported"])
        text = FM.render_report(res, {"inputs": {}, "anchors": [], "rules": {}})
        self.assertIn("memory effect not identified", text)

    def test_a_failed_gate_prints_no_m2_number(self):
        w = World(self.tmp, p1=Params(45.0, 0.20, 0.10, 60.0), p2=Params(45.0, 0.20, -0.10, 60.0))
        res = FM.analyse(FM.load_data(w.receiver_path, w.stimulus_path))
        text = FM.render_report(res, {"inputs": {}, "anchors": [], "rules": {}})
        self.assertNotIn("M2 CPU+memory", text)
        self.assertNotIn("M2 ", text.replace("M2 is not reported", ""))
        # the JSON keeps M2 for audit, marked as withheld
        self.assertIn("M2", res["fits"]["R1"])
        self.assertFalse(res["m2_reported"])


class IdentifiabilityTests(unittest.TestCase):
    def fit(self, rows):
        """rows: tau -> (sse, a, b, d). A hand-built Fit."""
        sse = {t: v[0] for t, v in rows.items()}
        sols = {t: (v[1], v[2], v[3]) for t, v in rows.items()}
        best = min(rows, key=lambda t: rows[t][0])
        return FM.Fit(True, rows[best][1], rows[best][2], rows[best][3], float(best), rows[best][0], 100, None, sse, sols, "", False)

    def test_three_best_tau_and_their_steady_state_at_100_percent_cpu(self):
        rows = {10: (9.0, 40.0, 0.30, 0.0), 20: (3.0, 45.0, 0.25, 0.0), 40: (1.0, 46.0, 0.24, 0.0), 80: (2.0, 44.0, 0.26, 0.0)}
        info = FM.identifiability(self.fit(rows), 30.0, with_mem=False)
        self.assertEqual(info["best_taus"], [40, 80, 20])
        self.assertEqual(info["t_ss_at_100pct_cpu"], [70.0, 70.0, 70.0])      # 46+24, 44+26, 45+25
        self.assertFalse(info["not_well_identified"])

    def test_a_spread_above_the_margin_is_flagged(self):
        rows = {20: (1.0, 40.0, 0.30, 0.0), 40: (1.1, 41.0, 0.30, 0.0), 80: (1.2, 40.0, 0.31, 0.0)}   # 70, 71, 71
        info = FM.identifiability(self.fit(rows), 30.0, with_mem=False)
        self.assertAlmostEqual(info["spread_c"], 1.0)
        self.assertTrue(info["not_well_identified"])
        self.assertIn("not well identified", info["statement"])

    def test_a_spread_of_exactly_the_margin_is_not_flagged(self):
        rows = {20: (1.0, 40.0, 0.30, 0.0), 40: (1.1, 40.54, 0.30, 0.0), 80: (1.2, 40.0, 0.30, 0.0)}   # 70.0, 70.54, 70.0
        info = FM.identifiability(self.fit(rows), 30.0, with_mem=False)
        self.assertFalse(info["not_well_identified"])

    def test_memory_enters_the_steady_state_of_m2_at_the_median_memory(self):
        rows = {20: (1.0, 40.0, 0.20, 0.10), 40: (1.1, 40.0, 0.20, 0.10), 80: (1.2, 40.0, 0.20, 0.10)}
        info = FM.identifiability(self.fit(rows), 30.0, with_mem=True)
        self.assertAlmostEqual(info["t_ss_at_100pct_cpu"][0], 40.0 + 20.0 + 3.0)

    def test_fewer_than_three_usable_taus_are_handled(self):
        rows = {20: (1.0, 40.0, 0.30, 0.0), 40: (1.1, 40.0, 0.30, 0.0)}
        info = FM.identifiability(self.fit(rows), 30.0, with_mem=False)
        self.assertEqual(len(info["best_taus"]), 2)


# ----------------------------------------------------------------------------------------------------------------------
class AnchorTests(TmpCase):
    def setUp(self) -> None:
        super().setUp()
        self.w = World(self.tmp)
        self.spec = independent_anchors(self.w)

    def anchors(self, spec=None):
        data = FM.load_data(self.w.receiver_path, self.w.stimulus_path)
        return FM.compute_anchors(data, self.spec if spec is None else spec)

    def test_a_pristine_world_matches_its_independent_anchors(self):
        results = self.anchors()
        self.assertTrue(results)
        bad = [r for r in results if not r["ok"]]
        self.assertEqual(bad, [], bad)
        self.assertEqual({r["id"].split(".")[0] for r in results}, {"Z1", "Z2", "Z3", "Z4", "Z5"})

    def test_z2_uses_the_backtest_tools_hold_last_mae(self):
        results = {r["id"]: r for r in self.anchors()}
        for label, (mae, n) in self.spec["z2"].items():
            self.assertEqual(results["Z2." + label]["observed"], [mae, n])

    def test_a_changed_temperature_breaks_z1_and_z2(self):
        recs = read_records(self.w.receiver_path)
        samples = [r for r in recs if r["type"] == "sample"]
        samples[200]["measurements"]["cpu_temperature_c"]["value"] += 1.0
        write_jsonl(self.w.receiver_path, recs)
        failed = {r["id"] for r in self.anchors() if not r["ok"]}
        self.assertTrue(any(i.startswith("Z2") for i in failed), failed)

    def test_a_max_that_moved_breaks_z1(self):
        recs = read_records(self.w.receiver_path)
        samples = [r for r in recs if r["type"] == "sample"]
        samples[300]["measurements"]["cpu_temperature_c"]["value"] = 99.0
        write_jsonl(self.w.receiver_path, recs)
        failed = {r["id"] for r in self.anchors() if not r["ok"]}
        self.assertIn("Z1.max", failed)

    def test_a_shifted_clock_breaks_the_alignment_anchor_z3(self):
        # move every stimulus time 100 s later: the cpu holds then cover idle readings and the means collapse
        recs = read_records(self.w.stimulus_path)
        for r in recs:
            r["t_epoch_ms"] += 100_000
        write_jsonl(self.w.stimulus_path, recs)
        failed = {r["id"] for r in self.anchors() if not r["ok"]}
        self.assertTrue(any(i.startswith("Z3") for i in failed), failed)

    def test_z3_tolerance_is_three_percentage_points(self):
        spec = dict(self.spec)
        spec["z3"] = {"expected": {25: 25.0 + 2.9, 50: 50.0 + 2.9, 75: 75.0 + 2.9, 100: 100.0 - 2.9}, "tolerance": 3.0}
        self.assertTrue(all(r["ok"] for r in self.anchors(spec) if r["id"].startswith("Z3")))
        spec["z3"] = {"expected": {25: 25.0 + 3.1, 50: 50.0, 75: 75.0, 100: 100.0}, "tolerance": 3.0}
        self.assertFalse(all(r["ok"] for r in self.anchors(spec) if r["id"].startswith("Z3")))

    def test_a_changed_phase_order_breaks_z5(self):
        spec = json.loads(json.dumps(self.spec))
        names = spec["z5"]["names"]
        names[1], names[2] = names[2], names[1]
        failed = {r["id"] for r in self.anchors(spec) if not r["ok"]}
        self.assertIn("Z5.names", failed)

    def test_origin_counts_use_at_least_l_seconds(self):
        # HAND: readings at 0, 100, 200, 300 s. Last reading 300 s. Origin at 0 has exactly 300 s of later data.
        temp = readings([0, 100_000, 200_000, 300_000])
        self.assertEqual(FM.count_origins_with_lookahead(temp, 300, strict=False), 1)
        self.assertEqual(FM.count_origins_with_lookahead(temp, 300, strict=True), 0)
        self.assertEqual(FM.count_origins_with_lookahead(temp, 100, strict=False), 3)
        self.assertEqual(FM.count_origins_with_lookahead(temp, 100, strict=True), 2)

    def test_z4_also_requires_no_event_in_the_following_window(self):
        spec = json.loads(json.dumps(self.spec))
        spec["z4"] = {int(k): v for k, v in spec["z4"].items()}
        recs = read_records(self.w.receiver_path)
        samples = [r for r in recs if r["type"] == "sample"]
        samples[300]["measurements"]["cpu_temperature_c"]["value"] = 80.0      # >= 75.0 inside the windows of earlier origins
        write_jsonl(self.w.receiver_path, recs)
        failed = {r["id"] for r in self.anchors(spec) if not r["ok"]}
        self.assertTrue(any(i.startswith("Z4") for i in failed), failed)


# ----------------------------------------------------------------------------------------------------------------------
class CliTests(TmpCase):
    def setUp(self) -> None:
        super().setUp()
        self.w = World(self.tmp)
        self.spec = independent_anchors(self.w)
        self.rules = self.tmp / "rules.md"
        self.rules.write_text("# synthetic rules\n", encoding="utf-8")
        self.rules_sha = hashlib.sha256(self.rules.read_bytes()).hexdigest()
        self.base = ["--receiver", str(self.w.receiver_path), "--stimulus", str(self.w.stimulus_path)]
        self.kw = dict(anchors=self.spec, rules_path=self.rules, expected_rules_sha=self.rules_sha)

    def test_anchors_only_succeeds_on_a_matching_world_and_writes_nothing(self):
        before = sorted(p.name for p in self.tmp.iterdir())
        code, out = run_main(self.base + ["--anchors-only"], **self.kw)
        self.assertEqual(code, 0, out)
        self.assertEqual(sorted(p.name for p in self.tmp.iterdir()), before)
        self.assertIn("Z1", out)
        self.assertIn("MATCH", out)

    def test_anchors_only_fails_with_a_nonzero_exit_on_a_tampered_fixture(self):
        recs = read_records(self.w.receiver_path)
        [r for r in recs if r["type"] == "sample"][100]["measurements"]["cpu_temperature_c"]["value"] += 5.0
        write_jsonl(self.w.receiver_path, recs)
        code, out = run_main(self.base + ["--anchors-only"], **self.kw)
        self.assertEqual(code, 1, out)
        self.assertIn("MISMATCH", out)

    def test_a_failing_anchor_stops_before_any_model_is_touched(self):
        recs = read_records(self.w.receiver_path)
        [r for r in recs if r["type"] == "sample"][100]["measurements"]["cpu_temperature_c"]["value"] += 5.0
        write_jsonl(self.w.receiver_path, recs)
        out_path = self.tmp / "o.json"
        called = []
        original = FM.analyse
        FM.analyse = lambda *a, **k: called.append(1) or original(*a, **k)
        try:
            code, out = run_main(self.base + ["--out", str(out_path)], **self.kw)
        finally:
            FM.analyse = original
        self.assertEqual(code, 1)
        self.assertEqual(called, [])
        self.assertFalse(out_path.exists())

    def test_the_real_anchors_do_not_match_a_synthetic_world(self):
        code, out = run_main(self.base + ["--anchors-only"], rules_path=self.rules, expected_rules_sha=self.rules_sha)
        self.assertEqual(code, 1)
        self.assertIn("MISMATCH", out)

    def test_a_full_run_writes_the_json_once_and_reports(self):
        out_path = self.tmp / "fit.json"
        code, out = run_main(self.base + ["--out", str(out_path)], **self.kw)
        self.assertEqual(code, 0, out)
        doc = json.loads(out_path.read_text(encoding="utf-8"))
        self.assertIn("EXPLORATORY", doc["status"])
        self.assertEqual(doc["extrapolation_disclosure"], FM.EXTRAPOLATION_DISCLOSURE)
        self.assertEqual(doc["inputs"]["receiver"]["sha256"], hashlib.sha256(self.w.receiver_path.read_bytes()).hexdigest())
        self.assertEqual(doc["inputs"]["stimulus"]["sha256"], hashlib.sha256(self.w.stimulus_path.read_bytes()).hexdigest())
        self.assertEqual(doc["rules_note"]["sha256"], self.rules_sha)
        self.assertTrue(doc["rules_note"]["match"])
        self.assertEqual(doc["tool"]["sha256"], hashlib.sha256(SCRIPT.read_bytes()).hexdigest())
        self.assertTrue(all(a["ok"] for a in doc["anchors"]))
        self.assertIn("EXPLORATORY", out)
        self.assertIn(FM.EXTRAPOLATION_DISCLOSURE, out)
        self.assertIn(self.rules_sha, out)

    def test_an_existing_out_file_is_never_overwritten(self):
        out_path = self.tmp / "fit.json"
        out_path.write_text("KEEP", encoding="utf-8")
        called = []
        original = FM.analyse
        FM.analyse = lambda *a, **k: called.append(1) or original(*a, **k)
        try:
            code, out = run_main(self.base + ["--out", str(out_path)], **self.kw)
        finally:
            FM.analyse = original
        self.assertEqual(code, 2, out)
        self.assertEqual(out_path.read_text(encoding="utf-8"), "KEEP")
        self.assertEqual(called, [])

    def test_a_second_run_cannot_overwrite_the_first(self):
        out_path = self.tmp / "fit.json"
        self.assertEqual(run_main(self.base + ["--out", str(out_path)], **self.kw)[0], 0)
        first = out_path.read_bytes()
        code, _ = run_main(self.base + ["--out", str(out_path)], **self.kw)
        self.assertEqual(code, 2)
        self.assertEqual(out_path.read_bytes(), first)

    def test_nothing_may_be_written_under_a_pi_runs_directory(self):
        runs = self.tmp / "_pi_runs"
        runs.mkdir()
        code, out = run_main(self.base + ["--out", str(runs / "x.json")], **self.kw)
        self.assertEqual(code, 2, out)
        self.assertFalse((runs / "x.json").exists())

    def test_inputs_are_not_modified(self):
        before = {p.name: p.read_bytes() for p in (self.w.receiver_path, self.w.stimulus_path)}
        run_main(self.base + ["--out", str(self.tmp / "fit.json")], **self.kw)
        after = {p.name: p.read_bytes() for p in (self.w.receiver_path, self.w.stimulus_path)}
        self.assertEqual(before, after)

    def test_a_rules_note_that_changed_since_freezing_is_refused(self):
        code, out = run_main(self.base + ["--anchors-only"], anchors=self.spec, rules_path=self.rules, expected_rules_sha="0" * 64)
        self.assertEqual(code, 3, out)
        self.assertIn("rules", out.lower())

    def test_a_missing_input_is_exit_2(self):
        code, out = run_main(["--receiver", str(self.tmp / "nope.jsonl"), "--stimulus", str(self.w.stimulus_path), "--anchors-only"], **self.kw)
        self.assertEqual(code, 2, out)

    def test_the_report_names_the_gate_and_the_extrapolation_on_a_failed_gate_run(self):
        w2 = World(self.tmp / "w2" if (self.tmp / "w2").mkdir() is None else self.tmp, p1=Params(45.0, 0.2, 0.1, 60.0), p2=Params(45.0, 0.2, -0.1, 60.0))
        spec = independent_anchors(w2)
        code, out = run_main(["--receiver", str(w2.receiver_path), "--stimulus", str(w2.stimulus_path)], anchors=spec,
                             rules_path=self.rules, expected_rules_sha=self.rules_sha)
        self.assertEqual(code, 0, out)
        self.assertIn("memory effect not identified", out)
        self.assertIn(FM.EXTRAPOLATION_DISCLOSURE, out)

    def test_the_report_opens_and_closes_with_the_status_and_the_extrapolation_disclosure(self):
        code, out = run_main(self.base + ["--out", str(self.tmp / "fit.json")], **self.kw)
        lines = out.splitlines()
        self.assertEqual(lines[0], FM.STATUS_TEXT)
        self.assertEqual(lines[1], FM.EXTRAPOLATION_DISCLOSURE)
        self.assertEqual(lines[-1], FM.EXTRAPOLATION_DISCLOSURE)
        res = FM.analyse(FM.load_data(self.w.receiver_path, self.w.stimulus_path))
        text = FM.render_report(res, {"inputs": {}, "anchors": [], "rules": {}})
        self.assertEqual(text.splitlines()[:2], [FM.STATUS_TEXT, FM.EXTRAPOLATION_DISCLOSURE])
        self.assertEqual(text.splitlines()[-1], FM.EXTRAPOLATION_DISCLOSURE)

    def test_the_report_holds_none_of_the_forbidden_claims(self):
        out_path = self.tmp / "fit.json"
        code, out = run_main(self.base + ["--out", str(out_path)], **self.kw)
        low = (out + out_path.read_text(encoding="utf-8")).lower()
        for phrase in ("will overheat", "will not overheat", "won't overheat", "raises temperature", "memory raises",
                       "is validated", "are validated", "has been validated", "proves"):
            self.assertNotIn(phrase, low)


# ----------------------------------------------------------------------------------------------------------------------
class PredictTrajectoryTests(unittest.TestCase):
    P = {"a": 45.0, "b": 0.20, "d": 0.10, "tau": 60.0}

    def test_follows_the_closed_form_towards_the_steady_state(self):
        # MODEL: T_ss = 45 + 0.2*80 + 0.1*30 = 64; T(t) = 64 + (50 - 64) * exp(-t/60)
        out = FM.predict_trajectory(50.0, 80.0, 30.0, 120.0, self.P)
        self.assertAlmostEqual(out["t_ss_c"], 64.0)
        self.assertEqual(out["t_s"][0], 0.0)
        self.assertEqual(out["t_s"][-1], 120.0)
        self.assertAlmostEqual(out["temp_c"][0], 50.0)
        i = out["t_s"].index(60.0)
        self.assertAlmostEqual(out["temp_c"][i], 64.0 + (50.0 - 64.0) * math.exp(-1.0), places=9)
        self.assertAlmostEqual(out["temp_c"][-1], 64.0 + (50.0 - 64.0) * math.exp(-2.0), places=9)

    def test_stays_flat_when_the_start_is_the_steady_state(self):
        out = FM.predict_trajectory(64.0, 80.0, 30.0, 30.0, self.P)
        self.assertTrue(all(abs(v - 64.0) < 1e-12 for v in out["temp_c"]))

    def test_cools_when_the_load_is_low(self):
        out = FM.predict_trajectory(60.0, 0.0, 22.0, 300.0, self.P)
        self.assertLess(out["temp_c"][-1], out["temp_c"][0])

    def test_the_output_always_carries_the_extrapolation_disclosure(self):
        out = FM.predict_trajectory(50.0, 10.0, 20.0, 10.0, self.P)
        self.assertEqual(out["extrapolation_disclosure"], FM.EXTRAPOLATION_DISCLOSURE)
        self.assertIn("EXPLORATORY", out["status"])

    def test_the_output_says_when_it_goes_beyond_the_observed_range(self):
        hot = {"a": 60.0, "b": 0.30, "d": 0.0, "tau": 30.0}
        out = FM.predict_trajectory(70.0, 100.0, 20.0, 300.0, hot)       # T_ss = 90
        self.assertTrue(out["beyond_observed_max"])
        self.assertIn(FM.EXTRAPOLATION_DISCLOSURE, out["extrapolation_disclosure"])
        cool = FM.predict_trajectory(50.0, 10.0, 20.0, 60.0, self.P)
        self.assertFalse(cool["beyond_observed_max"])

    def test_a_negative_b_is_refused_unless_flagged_through_allow_anomalous(self):
        bad = {"a": 70.0, "b": -0.2, "d": 0.0, "tau": 60.0}
        with self.assertRaises(ValueError):
            FM.predict_trajectory(60.0, 50.0, 20.0, 60.0, bad)
        out = FM.predict_trajectory(60.0, 50.0, 20.0, 60.0, bad, allow_anomalous=True)
        self.assertTrue(any("ANOMALOUS" in a for a in out["anomalies"]))
        self.assertEqual(FM.predict_trajectory(60.0, 50.0, 20.0, 60.0, self.P)["anomalies"], [])

    def test_inputs_outside_their_range_are_refused(self):
        for args in ((50.0, -1.0, 20.0, 60.0), (50.0, 101.0, 20.0, 60.0), (50.0, 10.0, -1.0, 60.0), (50.0, 10.0, 20.0, 0.0),
                     (float("nan"), 10.0, 20.0, 60.0)):
            with self.assertRaises(ValueError, msg=str(args)):
                FM.predict_trajectory(*args, self.P)
        with self.assertRaises(ValueError):
            FM.predict_trajectory(50.0, 10.0, 20.0, 60.0, {"a": 1.0, "b": 0.1, "d": 0.0, "tau": 0.0})

    def test_accepts_a_fit_dictionary_from_the_tool(self):
        w = None
        out = FM.predict_trajectory(50.0, 10.0, 20.0, 5.0, {"a": 40.0, "b": 0.1, "tau": 30.0})
        self.assertAlmostEqual(out["t_ss_c"], 41.0)


# ----------------------------------------------------------------------------------------------------------------------
class StaticSafetyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tree = ast.parse(SCRIPT.read_text(encoding="utf-8"))

    def test_no_network_or_process_modules_are_imported(self):
        forbidden = {"socket", "urllib", "http", "ftplib", "smtplib", "ssl", "subprocess", "requests", "asyncio",
                     "multiprocessing", "ctypes", "os", "shutil", "webbrowser", "xmlrpc", "telnetlib", "threading"}
        found = set()
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Import):
                found |= {a.name.split(".")[0] for a in node.names}
            elif isinstance(node, ast.ImportFrom) and node.module:
                found.add(node.module.split(".")[0])
        self.assertEqual(found & forbidden, set(), found & forbidden)

    def test_only_the_standard_library_is_imported(self):
        found = set()
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Import):
                found |= {a.name.split(".")[0] for a in node.names}
            elif isinstance(node, ast.ImportFrom) and node.module:
                found.add(node.module.split(".")[0])
        stdlib = set(sys.stdlib_module_names) | {"__future__"}
        self.assertEqual(found - stdlib, set(), found - stdlib)

    def test_files_are_opened_for_reading_bytes_or_for_exclusive_creation_only(self):
        modes = []
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "open":
                mode = None
                if len(node.args) > 1 and isinstance(node.args[1], ast.Constant):
                    mode = node.args[1].value
                for kw in node.keywords:
                    if kw.arg == "mode" and isinstance(kw.value, ast.Constant):
                        mode = kw.value.value
                modes.append(mode)
        self.assertTrue(modes)
        self.assertTrue(all(m in ("rb", "x") for m in modes), modes)
        self.assertIn("x", modes)

    def test_no_other_way_of_writing_or_deleting_is_used(self):
        banned = {"write_text", "write_bytes", "unlink", "rename", "replace", "rmdir", "mkdir", "remove", "touch", "system",
                  "popen", "Popen", "check_output", "run", "rmtree", "truncate", "chmod"}
        attrs = {n.attr for n in ast.walk(self.tree) if isinstance(n, ast.Attribute)}
        self.assertEqual(attrs & banned, set(), attrs & banned)

    def test_the_tool_never_loads_the_predictor_or_runs_a_command(self):
        text = SCRIPT.read_text(encoding="utf-8")
        self.assertNotIn("load_predictor", text.replace("never calls load_predictor", ""))
        self.assertNotIn("eval(", text)
        self.assertNotIn("exec(", text.replace("exec_module(", ""))


class SmallHelperTests(TmpCase):
    def test_sha256_file_matches_hashlib(self):
        p = self.tmp / "x.bin"
        p.write_bytes(b"abc\n")
        self.assertEqual(FM.sha256_file(p), hashlib.sha256(b"abc\n").hexdigest())

    def test_load_data_rejects_two_sessions(self):
        w = World(self.tmp)
        recs = read_records(w.receiver_path)
        [r for r in recs if r["type"] == "sample"][5]["session_id"] = "other"
        write_jsonl(w.receiver_path, recs)
        with self.assertRaises(FM.InputError):
            FM.load_data(w.receiver_path, w.stimulus_path)

    def test_load_data_rejects_a_stimulus_phase_without_an_end(self):
        w = World(self.tmp)
        recs = read_records(w.stimulus_path)
        recs = [r for r in recs if not (r["type"] == "phase_end" and r["name"] == "cpu50_r1")]
        write_jsonl(w.stimulus_path, recs)
        with self.assertRaises(FM.InputError):
            FM.load_data(w.receiver_path, w.stimulus_path)

    def test_load_data_rejects_a_stimulus_without_an_end_record(self):
        w = World(self.tmp)
        recs = read_records(w.stimulus_path)
        recs = [r for r in recs if r["type"] != "end"]
        write_jsonl(w.stimulus_path, recs)
        with self.assertRaises(FM.InputError):
            FM.load_data(w.receiver_path, w.stimulus_path)

    def test_load_data_exposes_the_three_series_and_the_phases(self):
        w = World(self.tmp)
        data = FM.load_data(w.receiver_path, w.stimulus_path)
        self.assertEqual(len(data.temp), len(w.temp_t))
        self.assertEqual(len(data.cpu), len(w.temp_t) - 1)          # the first sample carries no cpu_utilization
        self.assertEqual(len(data.mem), len(w.temp_t))
        self.assertEqual([p.name for p in data.phases], [p["name"] for p in w.phases])
        self.assertEqual(data.stim_end_ms, w.stim_end_ms)


if __name__ == "__main__":
    unittest.main()
