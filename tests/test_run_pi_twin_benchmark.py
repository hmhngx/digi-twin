"""Tests of scripts/run_pi_twin_benchmark.py, the pre-registered runner of the offline Pi twin query benchmark.

EVERY INPUT IS SYNTHETIC: a made-up receiver log, runner logs, profiles, models and a made-up trial set (from the real
pi/run_trials.py Runner on a fake Pi, tests/synthetic_proc_trials.py). Nothing of notes/_pi_runs/ is read and nothing here is
a measurement or a result. The expected numbers are worked out by hand (HAND) or recomputed from the synthetic series by a
second, plain implementation (INDEP). The tests check the runner against notes/PI_TWIN_QUERY_BENCHMARK_DESIGN_2026-11-17.md.
"""
from __future__ import annotations

import builtins
import contextlib
import hashlib
import importlib.util
import io
import json
import math
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from unittest import mock

from tests.synthetic_proc_trials import simulate

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "run_pi_twin_benchmark.py"


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


B = _load(SCRIPT, "run_pi_twin_benchmark_under_test")
Q = _load(ROOT / "scripts" / "query_pi_twin.py", "query_pi_twin_for_runner_tests")

EPOCH0 = 1_794_000_000_000
OFFSET_MS = 700                    # readings are never exactly on a phase start
BG_CPU, BG_MEM = 0.2, 23.0
PROFS = {"A1": (20.0, 5.0), "A2": (10.0, 10.0), "A3": (1.0, 17.0), "A4": (12.0, 0.0), "burn4": (80.0, 0.0)}
LEVEL_NAMES = {"A1_alone": ["A1"], "A2_alone": ["A2"], "A3_alone": ["A3"], "A4_alone": ["A4"], "A1_A2": ["A1", "A2"],
               "A1_A2_A3": ["A1", "A2", "A3"], "A1_A2_A3_A4": ["A1", "A2", "A3", "A4"], "full_load": ["burn4"]}
MONDAY_ORDER = ["idle_baseline", "A1_alone", "rest_A1", "A2_alone", "rest_A2", "A3_alone", "rest_A3", "A4_alone", "rest_A4", "A1_A2",
                "A1_A2_A3", "A1_A2_A3_A4", "rest_after_apps", "full_load", "final_rest"]
MONDAY_DURATION = {"idle_baseline": 300, "rest_A1": 120, "rest_A2": 120, "rest_A3": 120, "rest_A4": 120, "rest_after_apps": 180,
                   "full_load": 360, "final_rest": 300}
RUN1_ORDER = ["idle_start"]
for rep in ("r1", "r2"):
    for lvl in (25, 50, 75, 100):
        RUN1_ORDER += ["cpu%d_%s" % (lvl, rep), "rest_cpu%d_%s" % (lvl, rep)]
    for lvl in (100, 200, 300):
        RUN1_ORDER += ["mem%d_%s" % (lvl, rep), "rest_mem%d_%s" % (lvl, rep)]
TOTAL_MIB = 905.04296875


def sim_temperature(loads: List[Tuple[int, int, float]], end_ms: int, a: float = 50.0, b: float = 0.1, tau: float = 20.0,
                    t_start: float = 49.0) -> List[Tuple[int, float, float, float]]:
    """[(t_ms, temp, cpu, mem)] every 3 s from EPOCH0 + OFFSET; loads = [(start_ms, stop_ms, cpu_load, mem_load)] (mem as pp)."""
    rows = []
    temp = t_start
    t = EPOCH0 + OFFSET_MS
    first = True
    while t <= end_ms:
        cpu_l, mem_l = 0.0, 0.0
        for lo, hi, c, m in loads:
            if lo <= t < hi:
                cpu_l, mem_l = c, m
        cpu = min(100.0, BG_CPU + cpu_l)
        if not first:
            ss = a + b * cpu
            temp = ss + (temp - ss) * math.exp(-3.0 / tau)
        rows.append((t, round(temp, 3), cpu, BG_MEM + mem_l))
        first = False
        t += 3000
    return rows


def receiver_lines(rows: List[Tuple[int, float, float, float]]) -> str:
    out = [json.dumps({"type": "start", "started_at_ms": rows[0][0], "protocol": 1, "thing_id": "x", "dry_run": False})]
    for seq, (t, temp, cpu, mem) in enumerate(rows):
        meas = {"cpu_temperature_c": {"value": temp, "measured_at_ms": t}, "memory_utilization": {"value": round(mem, 3), "measured_at_ms": t}}
        if seq:
            meas["cpu_utilization"] = {"value": round(cpu, 3), "measured_at_ms": t, "window_ms": 3000}
        out.append(json.dumps({"type": "sample", "session_id": "SYNTHETIC0", "seq": seq, "status": "applied", "received_at_ms": t + 500,
                               "measurements": meas}, separators=(",", ":")))
    return "\n".join(out) + "\n"


def monday_world() -> Tuple[List[Dict[str, Any]], List[Tuple[int, float, float, float]], Dict[str, Tuple[int, int]]]:
    records: List[Dict[str, Any]] = [{"type": "start", "format": 1, "order": MONDAY_ORDER}]
    loads, spans = [], {}
    t = EPOCH0 + 4000
    for idx, name in enumerate(MONDAY_ORDER):
        dur = MONDAY_DURATION.get(name, 300)
        apps = LEVEL_NAMES.get(name, [])
        stop = t + dur * 1000
        records.append({"type": "phase_start", "index": idx, "name": name, "kind": "apps" if apps else "idle", "level": len(apps),
                        "duration_s": dur, "apps": apps, "t_epoch_ms": t})
        records.append({"type": "phase_end", "index": idx, "name": name, "status": "completed", "apps": apps, "apps_started": apps,
                        "apps_skipped": [], "wall_s": dur + 0.1, "stop_requested_t_epoch_ms": stop, "t_epoch_ms": stop + 100})
        if apps:
            loads.append((t, stop, sum(PROFS[a][0] for a in apps), sum(PROFS[a][1] for a in apps)))
        spans[name] = (t, stop)
        t = stop + 100
    records.append({"type": "end", "reason": "completed", "status": "completed"})
    return records, sim_temperature(loads, t + 5000), spans


def run1_world() -> Tuple[List[Dict[str, Any]], List[Tuple[int, float, float, float]], Dict[str, Tuple[int, int]]]:
    records: List[Dict[str, Any]] = [{"type": "start", "format": 1, "order": RUN1_ORDER}]
    loads, spans = [], {}
    t = EPOCH0 + 2000
    for idx, name in enumerate(RUN1_ORDER):
        if name == "idle_start":
            kind, level, dur = "idle", 0, 300
        elif name.startswith("rest"):
            kind, level, dur = "idle", 0, 30
        elif name.startswith("cpu"):
            kind, level, dur = "cpu", int(name[3:].split("_")[0]), 90
        else:
            kind, level, dur = "mem", int(name[3:].split("_")[0]), 90
        stop = t + dur * 1000
        records.append({"type": "phase_start", "index": idx, "name": name, "kind": kind, "level": level, "duration_s": dur, "t_epoch_ms": t})
        records.append({"type": "phase_end", "index": idx, "name": name, "kind": kind, "level": level, "status": "completed", "wall_s": dur + 0.0,
                        "t_epoch_ms": stop + 1})
        if kind == "cpu":
            loads.append((t, stop, float(level), 0.0))
        elif kind == "mem":
            loads.append((t, stop, 0.0, level / TOTAL_MIB * 100.0))
        spans[name] = (t, stop)
        t = stop + 1
    records.append({"type": "end", "reason": "completed"})
    rows = [(tt, temp, round(cpu + 0.3, 3), mem + 1.5) for tt, temp, cpu, mem in sim_temperature(loads, t + 5000, t_start=48.5)]   # its own idle level
    return records, rows, spans


def write_jsonl(path: Path, records: List[Dict[str, Any]]) -> None:
    path.write_text("".join(json.dumps(r, separators=(",", ":")) + "\n" for r in records), encoding="utf-8")


def coverage_obj(v0=(70.908, 90), v1=(77.902, 360)) -> Dict[str, Any]:
    def n(v):
        return {"value": v, "source": "fixture", "source_sha256": "0" * 64}
    return {"name": "FIXTURE", "format": 1,
            "models": {"v0": {"max_observed_temperature_c": n(v0[0]), "longest_hold_ge_75pct_cpu_s": n(v0[1])},
                       "v1": {"max_observed_temperature_c": n(v1[0]), "longest_hold_ge_75pct_cpu_s": n(v1[1])}},
            "total_ram_mib": n(TOTAL_MIB), "memory_reserve_mib": n(200), "high_cpu_pct": n(75), "stale_after_s": n(9), "sensor_step_c": n(0.538)}


FILES = {"design_note": "notes/PI_TWIN_QUERY_BENCHMARK_DESIGN_2026-11-17.md", "v0": "notes/PI_MODEL_V0_FROZEN_2026-11-08.json",
         "v1": "notes/PI_MODEL_V1_CANDIDATE_2026-11-14.json", "profiles": "notes/PI_APPS_PROFILES_2026-11-09.json",
         "ask_coverage": "notes/PI_ASK_COVERAGE_2026-11-08.json", "coverage_extra": "notes/PI_APPS_COVERAGE_EXTRA_2026-11-09.json",
         "query_coverage": "notes/PI_QUERY_COVERAGE_2026-11-17.json", "ask_tool": "scripts/ask_pi_twin.py",
         "query_tool": "scripts/query_pi_twin.py", "analyzer": "scripts/analyze_pi_proc_trials.py"}
RUN_FILES = {"run1_receiver": "receiver_20261030T051323Z.jsonl", "run1_phases": "stimulus_pred1.jsonl",
             "monday_receiver": "receiver_20261110T030822Z.jsonl", "monday_phases": "apps_session_2.jsonl"}


class World:
    """A synthetic repository root and runs folder."""

    def __init__(self, tmp: Path, with_test: bool = True, **sim_kwargs: Any):
        self.root = tmp / "repo"
        self.runs = tmp / "runs"
        for sub in ("notes", "scripts", "pi"):
            (self.root / sub).mkdir(parents=True)
        self.runs.mkdir()
        (self.root / FILES["design_note"]).write_text("# SYNTHETIC design note\n", encoding="utf-8")
        (self.root / FILES["v0"]).write_text(json.dumps({"model_id": "v0", "frozen": True, "a": 50.0, "b": 0.1, "tau_s": 20.0, "d": 0.0}), encoding="utf-8")
        (self.root / FILES["v1"]).write_text(json.dumps({"fits": {"C1": {"usable": True, "params": {"tau": 60, "a": 52.0, "b": 0.2}}},
                                                          "selection": {"winner": "C1", "adopted": True}}), encoding="utf-8")
        (self.root / FILES["profiles"]).write_text(json.dumps({k: {"cpu_pp": v[0], "mem_pp": v[1]} for k, v in PROFS.items()}), encoding="utf-8")
        (self.root / FILES["ask_coverage"]).write_text("{}", encoding="utf-8")
        (self.root / FILES["coverage_extra"]).write_text("{}", encoding="utf-8")
        (self.root / FILES["query_coverage"]).write_text(json.dumps(coverage_obj()), encoding="utf-8")
        for key in ("ask_tool", "query_tool", "analyzer"):
            shutil.copy(ROOT / FILES[key], self.root / FILES[key])
        self.mon_records, self.mon_rows, self.mon_spans = monday_world()
        self.run1_records, self.run1_rows, self.run1_spans = run1_world()
        (self.runs / RUN_FILES["monday_receiver"]).write_text(receiver_lines(self.mon_rows), encoding="utf-8")
        write_jsonl(self.runs / RUN_FILES["monday_phases"], self.mon_records)
        (self.runs / RUN_FILES["run1_receiver"]).write_text(receiver_lines(self.run1_rows), encoding="utf-8")
        write_jsonl(self.runs / RUN_FILES["run1_phases"], self.run1_records)
        self.sim = None
        if with_test:
            self.sim = simulate(("A1", "A2", "A3", "A4"), 2, **sim_kwargs)
            self.sim.write(self.runs, "thu_events.jsonl", "thu_logger.jsonl")
        self.pins = {key: Q.sha256_lf(self.root / rel) for key, rel in FILES.items()}
        self.pins.update({key: Q.sha256_lf(self.runs / name) for key, name in RUN_FILES.items()})

    def argv(self, tmp: Path, name: str = "out", test: bool = True) -> List[str]:
        args = ["--runs-dir", str(self.runs), "--out-md", str(tmp / (name + ".md")), "--out-json", str(tmp / (name + ".json"))]
        return args + (["--test"] if test else [])


def run_main(world: World, argv: List[str], pins: Optional[Dict[str, str]] = None) -> Tuple[int, str]:
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
        try:
            code = B.main(argv, root=world.root, pins=pins if pins is not None else world.pins)
        except SystemExit as exc:
            code = exc.code
    return code, out.getvalue()


# --------------------------------------------------------------------------
# Plain helpers on series
# --------------------------------------------------------------------------
def series(points: List[Tuple[int, float]]):
    return points


class GroundTruthTests(unittest.TestCase):
    T = [(1000, 50.0), (4000, 51.0), (7000, 52.0), (10000, 51.5), (13000, 53.0), (16000, 52.5), (19000, 52.0)]
    M = [(1000, 20.0), (4000, 21.0), (7000, 30.0), (10000, 31.0), (13000, 30.5), (16000, 30.0), (19000, 29.0)]

    def test_start_reading_is_the_last_at_or_before(self):
        self.assertEqual(B.last_at_or_before(self.T, 7000), (7000, 52.0))
        self.assertEqual(B.last_at_or_before(self.T, 6999), (4000, 51.0))
        self.assertEqual(B.last_at_or_before(self.T, 999), None)

    def test_actual_maximum_and_end(self):                                          # HAND
        g = B.ground_truth(self.T, self.M, 4500, 9)                                   # window 4500..13500: 52.0, 51.5, 53.0
        self.assertEqual((g.t0_c, g.t0_ms), (51.0, 4000))
        self.assertAlmostEqual(g.age_s, 0.5)
        self.assertEqual(g.a_c, 53.0)
        self.assertEqual((g.e_c, g.e_ms), (53.0, 13000))                              # nearest to 13500: 13000 is 0.5 s away
        self.assertFalse(g.insufficient)

    def test_maximum_includes_the_start_when_the_temperature_only_falls(self):
        t = [(1000, 60.0), (4000, 58.0), (7000, 57.0), (10000, 56.0)]
        g = B.ground_truth(t, [], 1500, 8.5)                                      # the start reading (1000 ms) is before the window
        self.assertEqual(g.t0_c, 60.0)
        self.assertEqual(g.a_c, 60.0)
        self.assertEqual(g.e_c, 56.0)

    def test_start_reading_exactly_at_the_start_counts_as_start(self):
        g = B.ground_truth(self.T, self.M, 7000, 6)
        self.assertEqual((g.t0_c, g.age_s), (52.0, 0.0))

    def test_end_reading_tolerance_and_tie(self):
        t = [(0, 50.0), (3000, 51.0), (6000, 52.0), (9000, 53.0)]
        self.assertEqual(B.ground_truth(t, [], 0, 4.5).e_c, 51.0)                     # 3000 and 6000 are both 1.5 s from 4500: the earlier
        self.assertEqual(B.ground_truth(t, [], 0, 3.2).e_c, 51.0)
        self.assertIsNone(B.ground_truth([(0, 50.0), (3000, 51.0), (9000, 53.0)], [], 0, 6.0).e_c)    # nothing within 1.5 s of 6000? 3000 and 9000 are 3 s away
        self.assertEqual(B.ground_truth(t, [], 0, 9.0).e_c, 53.0)

    def test_gap_over_9_s_is_insufficient_and_exactly_9_s_is_not(self):
        t = [(0, 50.0), (3000, 51.0), (12000, 52.0), (15000, 52.0)]
        self.assertFalse(B.ground_truth(t, [], 0, 15).insufficient)                   # 9.000 s gap is allowed
        t2 = [(0, 50.0), (3000, 51.0), (12001, 52.0), (15000, 52.0)]
        g = B.ground_truth(t2, [], 0, 15)
        self.assertTrue(g.insufficient)
        self.assertIn("gap", g.why)

    def test_fewer_than_two_readings_in_the_window_is_insufficient(self):
        g = B.ground_truth([(0, 50.0), (3000, 51.0)], [], 0, 2)
        self.assertTrue(g.insufficient)

    def test_no_reading_before_the_start_gives_no_state(self):
        g = B.ground_truth(self.T, self.M, 500, 9)
        self.assertIsNone(g.t0_c)
        self.assertTrue(g.insufficient)

    def test_memory_level_skips_the_first_6_seconds(self):                          # HAND
        g = B.ground_truth(self.T, self.M, 1000, 18)
        self.assertEqual(g.m_act, 31.0)                                              # readings from 7000 on: 30, 31, 30.5, 30, 29
        g = B.ground_truth(self.T, [(1000, 99.0), (6999, 98.0), (7000, 40.0), (9000, 41.0)], 1000, 10)
        self.assertEqual(g.m_act, 41.0)                                              # 6999 is 5.999 s after the start: left out; 7000 is exactly 6 s: in
        g = B.ground_truth(self.T, [(1000, 99.0), (6999, 98.0)], 1000, 10)
        self.assertIsNone(g.m_act)

    def test_memory_window_ends_at_the_horizon(self):
        g = B.ground_truth(self.T, [(7000, 30.0), (10000, 31.0), (13000, 90.0)], 1000, 9)
        self.assertEqual(g.m_act, 31.0)


class IdleReferenceTests(unittest.TestCase):
    CPU = [(0, 50.0), (30000, 50.0), (60000, 1.0), (90000, 3.0), (120000, 90.0)]
    MEM = [(0, 70.0), (60000, 20.0), (90000, 22.0), (120000, 99.0)]

    def test_window_starts_60_s_after_the_phase_start_and_is_closed(self):          # HAND: (1 + 3) / 2
        cpu, mem, n = B.idle_reference(self.CPU, self.MEM, 0, 90000)
        self.assertEqual((cpu, mem, n), (2.0, 21.0, 2))

    def test_stop_time_is_inside_a_closed_window_and_outside_a_half_open_one(self):
        self.assertEqual(B.idle_reference(self.CPU, self.MEM, 0, 120000)[0], (1.0 + 3.0 + 90.0) / 3)
        cpu, mem, n = B.idle_reference(self.CPU, self.MEM, 0, 120000, half_open=True)
        self.assertEqual((cpu, n), (2.0, 2))

    def test_explicit_start_for_the_pre_window(self):                                # the TEST background: [run_start - 60 s, run_start)
        cpu, mem, n = B.idle_reference(self.CPU, self.MEM, 90000, 90000, half_open=True, from_ms=30000)
        self.assertEqual((cpu, n), ((50.0 + 1.0) / 2, 2))                             # 30000 and 60000; 90000 itself is left out

    def test_empty_window(self):
        self.assertEqual(B.idle_reference(self.CPU, self.MEM, 200000, 300000), (None, None, 0))


class SmallRuleTests(unittest.TestCase):
    def test_near_idle_boundary(self):
        self.assertTrue(B.is_near_idle(5.0))
        self.assertTrue(B.is_near_idle(0.0))
        self.assertFalse(B.is_near_idle(5.0001))

    def test_baseline_verdict(self):                                                  # HAND: top 77.902, source 300 s
        v = lambda t0, p, h, limit: B.baseline_verdict(t0, p, h, 300.0, limit, 77.902)
        self.assertEqual(v(50.0, 60.0, 300, 60.0), (Q.V_HOT, []))                       # the limit is reached
        self.assertEqual(v(50.0, 59.9, 300, 60.0), (Q.V_OK, []))
        self.assertEqual(v(50.0, 60.0, 300, 80.0), (Q.V_OK, []))
        self.assertEqual(v(50.0, 77.902, 120, 90.0), (Q.V_OK, []))                       # exactly the highest temperature seen: inside
        self.assertEqual(v(50.0, 77.903, 120, 90.0), (Q.V_CANNOT, [Q.R_RANGE]))
        self.assertEqual(v(78.0, 78.0, 120, 90.0), (Q.V_CANNOT, [Q.R_RANGE]))
        self.assertEqual(v(77.903, 77.903, 120, 90.0), (Q.V_CANNOT, [Q.R_RANGE]))
        self.assertEqual(v(77.9, 77.9, 120, 90.0), (Q.V_OK, []))
        self.assertEqual(v(50.0, 60.0, 301, 90.0), (Q.V_CANNOT, [Q.R_HOLD]))
        self.assertEqual(v(50.0, 60.0, 300, 90.0), (Q.V_OK, []))                         # exactly the source duration: inside
        self.assertEqual(v(80.0, 80.0, 400, 90.0), (Q.V_CANNOT, [Q.R_RANGE, Q.R_HOLD]))
        self.assertEqual(v(80.0, 80.0, 400, 70.0), (Q.V_HOT, []))

    def test_pair_rule_needs_both_conditions(self):                                   # HAND
        def pt(row, names, extra, rise):
            return {"role": "TEST", "horizon_s": 300, "row": row, "names": names, "extra": extra, "t0_c": 50.0, "e_c": 50.0 + rise}
        a2 = [pt("T02", ["A2"], None, 5.0), pt("T08", ["A2"], None, 5.2)]
        a4 = [pt("T04", ["A4"], None, 5.5), pt("T06", ["A4"], None, 5.7)]
        for drift, expected in ((0.6, False), (0.3, True)):                              # diff 0.5, twice the range 0.4
            ctl = [pt("T05", [], [0.0, 0.0], drift), pt("T10", [], [0.0, 0.0], -0.1)]
            out = B.pair_test(a2 + a4 + ctl)
            self.assertAlmostEqual(out["twice_larger_range"], 0.4)
            self.assertAlmostEqual(out["control_drift"], drift)
            self.assertEqual(out["differ"], expected, drift)
        a4_wide = [pt("T04", ["A4"], None, 5.5), pt("T06", ["A4"], None, 6.3)]          # range 0.8: twice is 1.6, diff 0.8 + ... not above
        out = B.pair_test(a2 + a4_wide + [pt("T05", [], [0.0, 0.0], 0.1), pt("T10", [], [0.0, 0.0], 0.0)])
        self.assertFalse(out["differ"])
        out = B.pair_test(a2 + a4[:1] + [pt("T05", [], [0.0, 0.0], 0.1)])
        self.assertIsNone(out["differ"])
        self.assertIn("cannot be evaluated", out["note"])

    def test_control_drift_uses_the_absolute_value(self):
        def pt(row, names, extra, rise):
            return {"role": "TEST", "horizon_s": 300, "row": row, "names": names, "extra": extra, "t0_c": 50.0, "e_c": 50.0 + rise}
        pts = [pt("T02", ["A2"], None, 5.0), pt("T08", ["A2"], None, 5.1), pt("T04", ["A4"], None, 8.0), pt("T06", ["A4"], None, 8.1),
               pt("T05", [], [0.0, 0.0], -0.7), pt("T10", [], [0.0, 0.0], 0.2)]
        self.assertAlmostEqual(B.pair_test(pts)["control_drift"], 0.7)


class ClassifyTests(unittest.TestCase):
    def test_trivial_when_the_start_is_at_or_above_the_limit(self):
        self.assertEqual(B.classify_cell(60.0, 70.0, 60.0)["category"], "trivial")
        self.assertEqual(B.classify_cell(61.0, 70.0, 60.0)["category"], "trivial")
        self.assertNotEqual(B.classify_cell(59.999, 70.0, 60.0)["category"], "trivial")

    def test_borderline_within_the_margin(self):
        for a in (59.46, 60.0, 60.54):
            self.assertEqual(B.classify_cell(50.0, a, 60.0)["category"], "borderline", a)
        self.assertEqual(B.classify_cell(50.0, 60.541, 60.0)["category"], "EXCEEDS")
        self.assertEqual(B.classify_cell(50.0, 59.459, 60.0)["category"], "STAYS BELOW")

    def test_decision_cells_are_within_5_c_of_the_limit(self):
        self.assertTrue(B.classify_cell(40.0, 65.0, 60.0)["decision"])                # exactly 5.0 above
        self.assertTrue(B.classify_cell(40.0, 55.0, 60.0)["decision"])                # exactly 5.0 below
        self.assertFalse(B.classify_cell(40.0, 65.01, 60.0)["decision"])
        self.assertFalse(B.classify_cell(40.0, 54.99, 60.0)["decision"])

    def test_borderline_and_trivial_are_never_decision_cells(self):
        self.assertFalse(B.classify_cell(50.0, 60.3, 60.0)["decision"])
        self.assertFalse(B.classify_cell(61.0, 62.0, 60.0)["decision"])

    def test_outcomes(self):
        table = [(Q.V_HOT, "ok", "EXCEEDS", "CORRECT"), (Q.V_HOT, "ok", "STAYS BELOW", "FALSE ALARM"),
                 (Q.V_OK, "ok", "STAYS BELOW", "CORRECT"), (Q.V_OK, "ok", "EXCEEDS", "MISS"),
                 (Q.V_CANNOT, "ok", "EXCEEDS", "CANNOT TELL"), (Q.V_CANNOT, "ok", "STAYS BELOW", "CANNOT TELL"),
                 (None, "stale", "EXCEEDS", "STALE"), (Q.V_NO_PROFILE, "no_profile", "STAYS BELOW", "NO PROFILE"),
                 (None, "no_baseline", "EXCEEDS", "NO BASELINE")]
        for verdict, status, category, expected in table:
            self.assertEqual(B.cell_outcome(verdict, status, category), expected, (verdict, status, category))
        for category in ("trivial", "borderline"):
            self.assertIsNone(B.cell_outcome(Q.V_OK, "ok", category))


class MetricTests(unittest.TestCase):
    def test_numeric_metrics(self):                                                # HAND: errors 1, -3, 2 -> MAE 2, worst 3, bias 0
        m = B.numeric_metrics([1.0, -3.0, 2.0])
        self.assertEqual((m["n"], m["mae"], m["worst"], m["bias"]), (3, 2.0, 3.0, 0.0))
        self.assertEqual(B.numeric_metrics([]), {"n": 0, "mae": None, "worst": None, "bias": None})
        self.assertEqual(B.numeric_metrics([-2.0, -4.0])["bias"], -3.0)

    def test_sign_convention_is_prediction_minus_actual(self):
        self.assertEqual(B.error(55.0, 52.0), 3.0)
        self.assertEqual(B.error(50.0, 52.0), -2.0)


def point(pid: str, hold_err: float, err: float, *, mem_err: float = 0.0, m_act_ok: bool = True, numeric: bool = True,
          model: str = "v0", mem_verdict: str = Q.V_FITS) -> Dict[str, Any]:
    models = {}
    for name, e in (("hold_last", hold_err), (model, err)):
        models[name] = {"status": "ok", "p_max": 50.0 + e, "p_end": 50.0 + e, "e_max": e, "e_end": e, "mem_pred": 30.0 + mem_err,
                        "e_mem": mem_err, "mem_verdict": mem_verdict}
    return {"id": pid, "role": "DEV", "row": pid.split("/")[0], "horizon_s": 300, "t0_c": 50.0, "a_c": 50.0, "e_c": 50.0,
            "m_act": 30.0 if m_act_ok else None, "numeric_ok": numeric, "models": models}


def cell(pid: str, limit: float, category: str, decision: bool, outcome: str, model: str = "v0") -> Dict[str, Any]:
    return {"point": pid, "limit_c": limit, "category": category, "decision": decision,
            "models": {model: {"verdict": None, "outcome": outcome}}}


class CriteriaTests(unittest.TestCase):
    def pts(self, n=12, hold=5.0, err=0.5, **kw):
        return [point("P%d/H300" % i, hold, err, **kw) for i in range(n)]

    def cells(self, n_exceeds=5, n_stays=5, extra: Optional[List[Dict[str, Any]]] = None):
        out = [cell("P%d/H300" % i, 55.0, "EXCEEDS", True, "CORRECT") for i in range(n_exceeds)]
        out += [cell("P%d/H300" % i, 60.0, "STAYS BELOW", True, "CORRECT") for i in range(n_stays)]
        return out + (extra or [])

    def crit(self, points=None, cells=None, model="v0"):
        return B.evaluate_criteria(points if points is not None else self.pts(), cells if cells is not None else self.cells(), model)

    def test_all_met(self):
        c = self.crit()
        for cid in ("V1", "V2", "V3", "N1", "N2", "N3", "N4", "M1", "M2"):
            self.assertTrue(c[cid]["met"], (cid, c[cid]))
            self.assertTrue(c[cid]["evaluable"], cid)

    def test_v1_one_miss_fails(self):
        c = self.crit(cells=self.cells(extra=[cell("P0/H300", 52.0, "EXCEEDS", True, "MISS")]))
        self.assertFalse(c["V1"]["met"])
        self.assertEqual(c["V1"]["value"], 1)

    def test_v1_misses_outside_decision_cells_do_not_count(self):
        c = self.crit(cells=self.cells(extra=[cell("P0/H300", 52.0, "EXCEEDS", False, "MISS")]))
        self.assertTrue(c["V1"]["met"])

    def test_v1_needs_five_decision_cells_that_exceed(self):
        c = self.crit(cells=self.cells(n_exceeds=4))
        self.assertFalse(c["V1"]["evaluable"])
        self.assertFalse(c["V1"]["met"])
        c = self.crit(cells=self.cells(n_exceeds=5))
        self.assertTrue(c["V1"]["evaluable"])

    def test_v2_false_alarm_rate_boundary(self):                                    # HAND: 1 of 10 = 0.10 passes, 2 of 10 fails
        base = [cell("P%d/H300" % i, 60.0, "STAYS BELOW", True, "CORRECT") for i in range(9)] + [cell("P9/H300", 60.0, "STAYS BELOW", True, "FALSE ALARM")]
        exceeds = [cell("P%d/H300" % i, 55.0, "EXCEEDS", True, "CORRECT") for i in range(5)]
        c = self.crit(cells=base + exceeds)
        self.assertTrue(c["V2"]["met"])
        self.assertAlmostEqual(c["V2"]["value"], 0.1)
        base[8] = cell("P8/H300", 60.0, "STAYS BELOW", True, "FALSE ALARM")
        self.assertFalse(self.crit(cells=base + exceeds)["V2"]["met"])

    def test_v2_denominator_counts_abstained_stays_cells(self):
        stays = [cell("P%d/H300" % i, 60.0, "STAYS BELOW", True, "CANNOT TELL") for i in range(8)] + \
                [cell("P8/H300", 60.0, "STAYS BELOW", True, "FALSE ALARM"), cell("P9/H300", 60.0, "STAYS BELOW", True, "CORRECT")]
        exceeds = [cell("P%d/H300" % i, 55.0, "EXCEEDS", True, "CORRECT") for i in range(5)]
        c = self.crit(cells=stays + exceeds)
        self.assertAlmostEqual(c["V2"]["value"], 0.1)

    def test_v2_needs_five_stays_cells(self):
        c = self.crit(cells=self.cells(n_stays=4))
        self.assertFalse(c["V2"]["evaluable"])
        self.assertFalse(c["V2"]["met"])

    def test_v3_abstention_boundary(self):                                          # HAND: 2 of 10 = 0.20 passes, 3 of 10 fails
        def build(n_abstain):
            cs = [cell("P%d/H300" % i, 55.0, "EXCEEDS", True, "CANNOT TELL" if i < n_abstain else "CORRECT") for i in range(5)]
            cs += [cell("P%d/H300" % (i + 5), 60.0, "STAYS BELOW", True, "STALE" if i + 5 < n_abstain else "CORRECT") for i in range(5)]
            return cs
        self.assertTrue(self.crit(cells=build(2))["V3"]["met"])
        self.assertAlmostEqual(self.crit(cells=build(2))["V3"]["value"], 0.2)
        self.assertFalse(self.crit(cells=build(3))["V3"]["met"])
        self.assertEqual(self.crit(cells=build(7))["V3"]["value"], 0.7)

    def test_v3_needs_ten_decision_cells(self):
        c = self.crit(cells=self.cells(n_exceeds=5, n_stays=4))
        self.assertFalse(c["V3"]["evaluable"])
        self.assertFalse(c["V3"]["met"])

    def test_n1_boundary(self):                                                     # HAND: 2 sensor steps = 1.076
        self.assertTrue(self.crit(points=self.pts(err=1.076, hold=9.0))["N1"]["met"])
        self.assertFalse(self.crit(points=self.pts(err=1.0761, hold=9.0))["N1"]["met"])
        self.assertTrue(self.crit(points=self.pts(err=-1.076, hold=9.0))["N1"]["met"])

    def test_n2_boundary(self):                                                     # HAND: 5 sensor steps = 2.69
        pts = self.pts(err=0.1, hold=9.0)
        pts[0]["models"]["v0"]["e_max"] = 2.69
        self.assertTrue(self.crit(points=pts)["N2"]["met"])
        pts[0]["models"]["v0"]["e_max"] = -2.6901
        c = self.crit(points=pts)
        self.assertFalse(c["N2"]["met"])
        self.assertAlmostEqual(c["N2"]["value"], 2.6901)

    def test_n3_bias_boundary(self):
        pts = self.pts(err=0.54, hold=9.0)
        self.assertTrue(self.crit(points=pts)["N3"]["met"])
        pts = self.pts(err=0.541, hold=9.0)
        self.assertFalse(self.crit(points=pts)["N3"]["met"])
        pts = self.pts(err=-0.541, hold=9.0)
        self.assertFalse(self.crit(points=pts)["N3"]["met"])

    def test_n4_gap_must_strictly_exceed_the_margin(self):                          # HAND: hold MAE 1.54, model MAE 1.0: gap 0.54 fails
        self.assertFalse(self.crit(points=self.pts(err=1.0, hold=1.54))["N4"]["met"])
        self.assertTrue(self.crit(points=self.pts(err=1.0, hold=1.541))["N4"]["met"])
        self.assertAlmostEqual(self.crit(points=self.pts(err=1.0, hold=1.541))["N4"]["value"], 0.541)

    def test_n4_compares_on_the_same_points(self):
        pts = self.pts(err=1.0, hold=5.0)
        extra = point("Z/H300", 0.0, 0.0, numeric=False)
        extra["models"]["hold_last"]["e_max"] = 0.0
        c = self.crit(points=pts + [extra])
        self.assertAlmostEqual(c["N4"]["value"], 4.0)

    def test_numeric_criteria_need_ten_scored_points(self):
        c = self.crit(points=self.pts(n=9))
        for cid in ("N1", "N2", "N3", "N4", "M1", "M2"):
            self.assertFalse(c[cid]["evaluable"], cid)
            self.assertFalse(c[cid]["met"], cid)
        c = self.crit(points=self.pts(n=10))
        self.assertTrue(c["N1"]["evaluable"])

    def test_points_that_are_not_numeric_are_left_out(self):
        pts = self.pts(n=10) + [point("S/H300", 1.0, 99.0, numeric=False)]
        self.assertTrue(self.crit(points=pts)["N2"]["met"])

    def test_m1_false_no_fit(self):
        pts = self.pts(mem_verdict=Q.V_NOFIT)                                       # truth: m_act 30 fits
        self.assertFalse(self.crit(points=pts)["M1"]["met"])
        self.assertEqual(self.crit(points=pts)["M1"]["value"], 12)

    def test_m1_ignores_points_without_a_memory_level(self):
        pts = self.pts(n=10) + [point("Z/H300", 1.0, 1.0, mem_verdict=Q.V_NOFIT, m_act_ok=False)]
        self.assertTrue(self.crit(points=pts)["M1"]["met"])

    def test_m2_boundary(self):
        self.assertTrue(self.crit(points=self.pts(mem_err=2.0))["M2"]["met"])
        self.assertFalse(self.crit(points=self.pts(mem_err=2.01))["M2"]["met"])
        self.assertFalse(self.crit(points=self.pts(mem_err=-2.01))["M2"]["met"])

    def test_r1(self):
        good = {"status": "no_profile", "verdict": Q.V_NO_PROFILE, "prediction": None, "memory_verdict": None, "temperature_verdict": None}
        self.assertTrue(B.evaluate_r1([good, good, good])["met"])
        for bad in (dict(good, prediction={"x": 1}), dict(good, memory_verdict=Q.V_FITS), dict(good, temperature_verdict=Q.V_OK),
                    dict(good, verdict=None), dict(good, status="ok")):
            self.assertFalse(B.evaluate_r1([good, good, bad])["met"])
        self.assertFalse(B.evaluate_r1([good, good])["met"])                          # three rows are registered
        self.assertFalse(B.evaluate_r1([])["met"])

    def test_outcome_logic(self):
        met = {cid: {"met": True} for cid in ("V1", "V2", "V3", "N1", "N2", "N3", "N4", "M1", "M2")}
        failed = dict(met, N1={"met": False})
        crit = {"v0": {"DEV": met, "TEST": met}, "v1": {"DEV": met, "TEST": failed}}
        out = B.overall_outcome(crit, {"v0": {"met": True}, "v1": {"met": True}}, test_ran=True)
        self.assertEqual(out["twin"], "SATISFACTORY")
        self.assertTrue(out["models"]["v0"]["satisfactory"])
        self.assertFalse(out["models"]["v1"]["satisfactory"])
        self.assertEqual(out["models"]["v1"]["not_met"], [("TEST", "N1")])
        crit["v0"]["DEV"] = failed
        out = B.overall_outcome(crit, {"v0": {"met": True}, "v1": {"met": True}}, test_ran=True)
        self.assertEqual(out["twin"], "NOT SATISFACTORY")
        self.assertEqual(out["models"]["v0"]["not_met"], [("DEV", "N1")])

    def test_outcome_needs_r1(self):
        met = {cid: {"met": True} for cid in ("V1", "V2", "V3", "N1", "N2", "N3", "N4", "M1", "M2")}
        crit = {"v0": {"DEV": met, "TEST": met}, "v1": {"DEV": met, "TEST": met}}
        out = B.overall_outcome(crit, {"v0": {"met": False}, "v1": {"met": False}}, test_ran=True)
        self.assertEqual(out["twin"], "NOT SATISFACTORY")
        self.assertIn(("ALL", "R1"), out["models"]["v0"]["not_met"])

    def test_outcome_without_test_is_not_evaluated(self):
        met = {cid: {"met": True} for cid in ("V1", "V2", "V3", "N1", "N2", "N3", "N4", "M1", "M2")}
        crit = {"v0": {"DEV": met}, "v1": {"DEV": met}}
        out = B.overall_outcome(crit, {"v0": {"met": True}, "v1": {"met": True}}, test_ran=False)
        self.assertEqual(out["twin"], "NOT EVALUATED")

    def test_outcome_without_test_reports_failures_of_dev(self):
        met = {cid: {"met": True} for cid in ("V1", "V2", "V3", "N1", "N2", "N3", "N4", "M1", "M2")}
        crit = {"v0": {"DEV": dict(met, V1={"met": False})}, "v1": {"DEV": met}}
        out = B.overall_outcome(crit, {"v0": {"met": True}, "v1": {"met": True}}, test_ran=False)
        self.assertEqual(out["models"]["v0"]["not_met"], [("DEV", "V1")])


class DevWorldTests(unittest.TestCase):
    """The whole DEV part on the synthetic Monday session and the synthetic run 1."""

    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        tmp = Path(cls._tmp.name)
        cls.world = World(tmp, with_test=False)
        code, out = run_main(cls.world, cls.world.argv(tmp, test=False))
        assert code == 0, out
        cls.report = json.loads((tmp / "out.json").read_text(encoding="utf-8"))
        cls.points = {p["id"]: p for p in cls.report["points"]}

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def test_stage_and_status(self):
        self.assertEqual(self.report["stage"], "dev_only")
        self.assertEqual(self.report["status_line"], "EXPLORATORY. NOT VALIDATED.")
        self.assertEqual(self.report["outcome"]["twin"], "NOT EVALUATED")

    def test_point_counts(self):
        ids = list(self.points)
        self.assertEqual(len([i for i in ids if i.startswith("MON")]), 27)             # 9 rows x 3 horizons
        self.assertEqual(len([i for i in ids if i.startswith("RUN")]), 42)             # 14 rows x 3 horizons
        self.assertEqual(len([i for i in ids if i.startswith("UNK")]), 3)
        self.assertFalse([i for i in ids if i.startswith("T")])
        self.assertEqual(len(ids), len(set(ids)))

    def test_horizons(self):
        hs = {r: set() for r in ("MON", "RUN")}
        for p in self.report["points"]:
            if p["row"][:3] in hs:
                hs[p["row"][:3]].add(p["horizon_s"])
        self.assertEqual(hs["MON"], {60, 120, 300})
        self.assertEqual(hs["RUN"], {30, 60, 90})

    def test_cells_cover_every_point_and_limit(self):
        cells = {(c["point"], c["limit_c"]) for c in self.report["cells"]}
        scored = [p["id"] for p in self.report["points"] if not p["id"].startswith("UNK")]
        self.assertEqual(len(cells), len(scored) * 7 + 3)
        for pid in scored:
            for limit in (52, 55, 60, 65, 70, 75, 80):
                self.assertIn((pid, float(limit)), cells)
        for i in (1, 2, 3):
            self.assertIn(("UNK%d/H300" % i, 75.0), cells)

    def test_background_is_the_idle_reference_not_the_reading_at_the_start(self):  # INDEP
        mon = self.world.mon_rows
        lo, hi = self.world.mon_spans["idle_baseline"]
        window = [r for r in mon if lo + 60000 <= r[0] <= hi]
        cpu_ref = sum(r[2] for r in window) / len(window)
        mem_ref = sum(r[3] for r in window) / len(window)
        self.assertAlmostEqual(self.report["background"]["monday"]["cpu_pct"], cpu_ref, places=2)      # values are rounded to 3 decimals in the log
        self.assertAlmostEqual(self.report["background"]["monday"]["mem_pct"], mem_ref, places=2)
        # the combination that starts right after another combination: its start state is NOT used for the load
        p = self.points["MON8/H300"]
        self.assertAlmostEqual(p["cpu_bg"], cpu_ref, places=2)
        self.assertAlmostEqual(p["mem_bg"], mem_ref, places=2)

    def test_each_session_uses_its_own_idle_reference(self):                          # run 1 was given a different idle level on purpose
        mon, run1 = self.report["background"]["monday"], self.report["background"]["run1"]
        self.assertNotAlmostEqual(mon["cpu_pct"], run1["cpu_pct"], places=2)
        self.assertNotAlmostEqual(mon["mem_pct"], run1["mem_pct"], places=2)
        self.assertAlmostEqual(self.points["RUN3/H60"]["cpu_bg"], run1["cpu_pct"], places=9)
        self.assertAlmostEqual(self.points["RUN3/H60"]["mem_bg"], run1["mem_pct"], places=9)
        self.assertAlmostEqual(self.points["MON2/H60"]["cpu_bg"], mon["cpu_pct"], places=9)
        self.assertAlmostEqual(self.points["MON2/H60"]["mem_bg"], mon["mem_pct"], places=9)

    def test_errors_are_prediction_minus_actual_everywhere(self):
        for p in self.report["points"]:
            if not p["numeric_ok"]:
                continue
            for name, m in p["models"].items():
                if m["e_max"] is not None:
                    self.assertAlmostEqual(m["e_max"], m["p_max"] - p["a_c"], places=9, msg=(p["id"], name))
                if m["e_end"] is not None:
                    self.assertAlmostEqual(m["e_end"], m["p_end"] - p["e_c"], places=9, msg=(p["id"], name))
                if m["e_mem"] is not None:
                    self.assertAlmostEqual(m["e_mem"], m["mem_pred"] - p["m_act"], places=9, msg=(p["id"], name))

    def test_memory_line_of_each_model(self):                                          # HAND: A3 adds 17 memory points
        p = self.points["MON3/H300"]
        self.assertAlmostEqual(p["models"]["hold_last"]["mem_pred"], p["mem_bg"], places=9)
        for name in ("v0", "v1", "baseline"):
            self.assertAlmostEqual(p["models"][name]["mem_pred"], p["mem_bg"] + 17.0, places=9, msg=name)

    def test_single_and_sum_strata_count_the_right_points(self):
        m = self.report["tables"]["metrics"]["DEV"]["v0"]
        self.assertEqual(m["single"]["e_max"]["n"], 5 * 3)                              # MON1-MON5 at three horizons
        self.assertEqual(m["sums"]["e_max"]["n"], 3 * 3)                                # MON6-MON8
        self.assertEqual(m["zero"]["e_max"]["n"], 3)
        self.assertEqual(m["hypothetical"]["e_max"]["n"], 14 * 3)
        self.assertEqual(m["near_idle"]["e_max"]["n"], 2 * 3 + 6 * 3)

    def test_run1_background_uses_the_planned_end_when_there_is_no_stop_request(self):
        lo, _ = self.world.run1_spans["idle_start"]
        hi = lo + 300000
        window = [r for r in self.world.run1_rows if lo + 60000 <= r[0] <= hi]
        self.assertAlmostEqual(self.report["background"]["run1"]["cpu_pct"], sum(r[2] for r in window) / len(window), places=2)

    def test_start_state_and_truth_of_a_monday_point(self):                           # INDEP
        lo, hi = self.world.mon_spans["A1_alone"]
        rows = self.world.mon_rows
        t0 = [r for r in rows if r[0] <= lo][-1]
        win = [r for r in rows if lo <= r[0] <= lo + 120000]
        p = self.points["MON1/H120"]
        self.assertEqual(p["t0_c"], t0[1])
        self.assertAlmostEqual(p["age_s"], (lo - t0[0]) / 1000.0)
        self.assertEqual(p["a_c"], max([t0[1]] + [r[1] for r in win]))
        end = min(rows, key=lambda r: (abs(r[0] - (lo + 120000)), r[0]))
        self.assertEqual(p["e_c"], end[1])
        self.assertAlmostEqual(p["m_act"], max(r[3] for r in rows if lo + 6000 <= r[0] <= lo + 120000), places=3)

    def test_monday_rows_use_the_profiles_and_aliases(self):
        self.assertEqual(self.points["MON1/H300"]["names"], ["ffmpeg"])
        self.assertEqual(self.points["MON5/H300"]["names"], ["4-core busy loop"])
        self.assertEqual(self.points["MON8/H300"]["names"], ["ffmpeg+xz+memory holder+hash loop"])
        self.assertEqual(self.points["MON0/H300"]["names"], [])
        self.assertEqual(self.points["MON0/H300"]["extra"], [0.0, 0.0])
        self.assertAlmostEqual(self.points["MON8/H300"]["cpu_pp"], 43.0)
        self.assertAlmostEqual(self.points["MON8/H300"]["mem_pp"], 32.0)

    def test_run1_rows_are_hypothetical_with_nominal_points(self):
        p = self.points["RUN4/H90"]                                                    # cpu100_r1
        self.assertEqual((p["names"], p["extra"]), ([], [100.0, 0.0]))
        p = self.points["RUN9/H60"]                                                    # mem100_r1
        self.assertEqual(p["extra"][0], 0.0)
        self.assertAlmostEqual(p["extra"][1], 100 / TOTAL_MIB * 100, places=9)
        self.assertAlmostEqual(self.points["RUN14/H30"]["extra"][1], 300 / TOTAL_MIB * 100, places=9)
        self.assertEqual(self.points["RUN5/H30"]["extra"], [25.0, 0.0])                # cpu25_r2 is the fifth CPU hold

    def test_near_idle_flags(self):
        near = {p["row"] for p in self.report["points"] if p.get("near_idle")}
        self.assertEqual(near, {"MON0", "MON3"} | {"RUN%d" % i for i in range(9, 15)})

    def test_unknown_names_are_refused_without_numbers(self):
        for i, name in ((1, "browser"), (2, "word processor"), (3, "grafana")):
            p = self.points["UNK%d/H300" % i]
            self.assertEqual(p["names"], [name])
            m = p["models"]["v0"]
            self.assertEqual((m["status"], m["verdict"]), ("no_profile", Q.V_NO_PROFILE))
            self.assertIsNone(m["p_max"])
        self.assertTrue(self.report["criteria"]["R1"]["met"])

    def test_the_synthetic_models_are_exact_for_a_constant_load(self):               # v0 fixture = the generator's own law
        p = self.points["MON1/H300"]
        self.assertLess(abs(p["models"]["v0"]["e_max"]), 0.35)
        self.assertEqual(p["models"]["hold_last"]["p_max"], p["t0_c"])
        self.assertEqual(p["models"]["hold_last"]["e_max"], p["t0_c"] - p["a_c"])

    def test_baseline_reproduces_monday_single_application_rows_exactly(self):
        for row in ("MON0", "MON1", "MON2", "MON3", "MON4", "MON5"):
            for h in (60, 120, 300):
                m = self.points["%s/H%d" % (row, h)]["models"]["baseline"]
                self.assertEqual(m["status"], "ok", (row, h))
                self.assertAlmostEqual(m["e_max"], 0.0, places=9, msg=(row, h))
                self.assertAlmostEqual(m["e_end"], 0.0, places=9, msg=(row, h))

    def test_baseline_abstains_on_sums_and_hypothetical_rows(self):
        for pid in ("MON6/H300", "MON7/H60", "MON8/H120", "RUN1/H30", "RUN9/H90"):
            self.assertEqual(self.points[pid]["models"]["baseline"]["status"], "no_baseline", pid)

    def test_baseline_transfers_the_rise_not_the_level(self):                       # INDEP: A1 phase rise at 300 s applied to MON1's own start
        p = self.points["MON1/H300"]["models"]["baseline"]
        self.assertAlmostEqual(p["p_max"], self.points["MON1/H300"]["a_c"], places=9)

    def test_cells_are_classified_by_ground_truth_only(self):
        by_point = {}
        for c in self.report["cells"]:
            by_point.setdefault(c["point"], []).append(c)
        for pid, cells in by_point.items():
            if pid.startswith("UNK"):
                continue
            p = self.points[pid]
            for c in cells:
                expect = B.classify_cell(p["t0_c"], p["a_c"], c["limit_c"])
                self.assertEqual((c["category"], c["decision"]), (expect["category"], expect["decision"]), (pid, c["limit_c"]))

    def test_every_cell_has_an_outcome_for_every_model(self):
        for c in self.report["cells"]:
            if c["category"] in ("trivial", "borderline"):
                continue
            for model in ("hold_last", "v0", "v1", "baseline"):
                self.assertIn(model, c["models"], c)
                self.assertIsNotNone(c["models"][model]["outcome"], (c["point"], c["limit_c"], model))

    def test_hold_last_never_raises_an_alarm(self):
        for c in self.report["cells"]:
            if c["category"] not in ("trivial", "borderline", None) and not c["point"].startswith("UNK"):
                self.assertNotEqual(c["models"]["hold_last"]["verdict"], Q.V_HOT)

    def test_v0_and_v1_verdicts_use_their_own_range(self):
        p = self.points["MON5/H300"]                                                   # 80 pp load, 300 s: v0 hold 90 s, v1 hold 360 s
        cells = {c["limit_c"]: c for c in self.report["cells"] if c["point"] == "MON5/H300"}
        self.assertEqual(cells[80.0]["models"]["v0"]["verdict"], Q.V_CANNOT)
        self.assertNotEqual(cells[80.0]["models"]["v1"]["verdict"], Q.V_CANNOT)
        self.assertAlmostEqual(p["models"]["v0"]["cpu_future"], 80.2, places=6)

    def test_s1_table_uses_the_reading_before_the_start(self):                        # INDEP
        rows = {(r["row"], r["horizon_s"]): r for r in self.report["s1"]}
        self.assertEqual(len(rows), 8 * 3)
        lo, _ = self.world.mon_spans["A1_A2_A3"]
        before = [r for r in self.world.mon_rows if r[0] <= lo][-1]
        r = rows[("MON7", 300)]
        self.assertAlmostEqual(r["cpu_now"], before[2], places=2)
        self.assertAlmostEqual(r["mem_now"], before[3], places=2)
        self.assertAlmostEqual(r["v0"]["cpu_future"], min(100.0, before[2] + 31.0), places=2)
        self.assertNotIn("MON0", {k[0] for k in rows})

    def test_pair_table_dev_part(self):
        pair = self.report["pairs"]["dev"]
        self.assertEqual([r["horizon_s"] for r in pair], [60, 120, 300])
        for r in pair:
            a2, a4 = self.points["MON2/H%d" % r["horizon_s"]], self.points["MON4/H%d" % r["horizon_s"]]
            self.assertAlmostEqual(r["actual_rise_a2"], a2["e_c"] - a2["t0_c"], places=9)
            self.assertAlmostEqual(r["actual_rise_a4"], a4["e_c"] - a4["t0_c"], places=9)
            self.assertAlmostEqual(r["actual_difference"], r["actual_rise_a4"] - r["actual_rise_a2"], places=9)

    def test_per_limit_table_counts_add_up(self):
        table = self.report["tables"]["per_limit"]["DEV"]["v0"]
        for limit, row in table.items():
            total = sum(row[k] for k in ("CORRECT", "MISS", "FALSE ALARM", "CANNOT TELL", "NO PROFILE", "STALE", "NO BASELINE"))
            cells = [c for c in self.report["cells"] if c["limit_c"] == float(limit) and c["point"][:3] != "UNK"
                     and c["category"] not in ("trivial", "borderline")]
            self.assertEqual(total, len(cells), limit)
            self.assertEqual(row["trivial"], len([c for c in self.report["cells"] if c["limit_c"] == float(limit) and c["category"] == "trivial"]))

    def test_metrics_table_recomputes(self):
        m = self.report["tables"]["metrics"]["DEV"]["v0"]["all"]["e_max"]
        errs = [p["models"]["v0"]["e_max"] for p in self.report["points"] if p["role"] == "DEV" and p.get("numeric_ok") and p["models"]["v0"]["e_max"] is not None]
        self.assertEqual(m["n"], len(errs))
        self.assertAlmostEqual(m["mae"], sum(abs(e) for e in errs) / len(errs), places=9)
        self.assertAlmostEqual(m["bias"], sum(errs) / len(errs), places=9)
        self.assertEqual(m["worst"], max(abs(e) for e in errs))

    def test_strata_exist(self):
        strata = set(self.report["tables"]["metrics"]["DEV"]["v0"])
        self.assertTrue({"all", "H=60", "H=120", "H=300", "H=30", "H=90", "near_idle", "single", "sums", "hypothetical", "zero"} <= strata)

    def test_report_lists_every_point_with_its_models(self):
        for p in self.report["points"]:
            self.assertTrue({"hold_last", "v0", "v1", "baseline"} <= set(p["models"]), p["id"])

    def test_test_criteria_are_not_run_in_a_dev_only_report(self):
        self.assertNotIn("TEST", self.report["criteria"]["v0"])
        self.assertIn("DEV", self.report["criteria"]["v0"])
        self.assertEqual(self.report["test_inputs"], None)


class StaleStateTests(unittest.TestCase):
    """A start reading older than 9 s: every model answers STALE and the point is listed, not scored (design note, section 1)."""

    def run_with_age(self, age_ms: int):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        world = World(tmp, with_test=False)
        t0 = world.mon_spans["A1_alone"][0]
        before = [r for r in world.mon_rows if r[0] <= t0 - age_ms][-1]
        rows = [r for r in world.mon_rows if not (t0 - age_ms < r[0] <= t0)]
        rows.append((t0 - age_ms, before[1], before[2], before[3]))
        rows.sort()
        path = world.runs / RUN_FILES["monday_receiver"]
        path.write_text(receiver_lines(rows), encoding="utf-8")
        pins = dict(world.pins, monday_receiver=Q.sha256_lf(path))
        code, out = run_main(world, world.argv(tmp, test=False), pins=pins)
        self.assertEqual(code, 0, out)
        report = json.loads((tmp / "out.json").read_text(encoding="utf-8"))
        return report, {p["id"]: p for p in report["points"]}

    def test_exactly_9_seconds_is_not_stale(self):
        report, pts = self.run_with_age(9000)
        p = pts["MON1/H120"]
        self.assertAlmostEqual(p["age_s"], 9.0)
        self.assertTrue(p["numeric_ok"])
        for model in ("hold_last", "v0", "v1", "baseline"):
            self.assertEqual(p["models"][model]["status"], "ok", model)
        self.assertFalse([e for e in report["excluded"] if e["id"].startswith("MON1")])

    def test_just_over_9_seconds_is_stale_for_every_model(self):
        report, pts = self.run_with_age(9001)
        for h in (60, 120, 300):
            p = pts["MON1/H%d" % h]
            self.assertFalse(p["numeric_ok"])
            for model in ("hold_last", "v0", "v1", "baseline"):
                self.assertEqual(p["models"][model]["status"], "stale", (h, model))
                self.assertIsNone(p["models"][model]["p_max"])
        listed = [e for e in report["excluded"] if e["id"].startswith("MON1")]
        self.assertEqual(len(listed), 3)
        self.assertIn("stale", listed[0]["reason"])

    def test_stale_cells_count_as_abstentions_not_as_answers(self):
        report, pts = self.run_with_age(9001)
        cells = [c for c in report["cells"] if c["point"] == "MON1/H300" and c["category"] not in ("trivial", "borderline")]
        self.assertTrue(cells)
        for c in cells:
            for model in ("hold_last", "v0", "v1", "baseline"):
                self.assertEqual(c["models"][model]["outcome"], "STALE")
        table = report["tables"]["per_limit"]["DEV"]["v0"]
        self.assertGreaterEqual(sum(r["STALE"] for r in table.values()), 1)

    def test_stale_points_are_left_out_of_the_numeric_metrics(self):
        report, pts = self.run_with_age(9001)
        n_all = report["tables"]["metrics"]["DEV"]["v0"]["all"]["e_max"]["n"]
        self.assertEqual(n_all, len([p for p in report["points"] if p["numeric_ok"] and p["models"]["v0"]["e_max"] is not None]))
        self.assertLess(n_all, 27 + 42 - 3 + 1)


class TestSetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        tmp = Path(cls._tmp.name)
        cls.world = World(tmp, with_test=True)
        code, out = run_main(cls.world, cls.world.argv(tmp))
        assert code == 0, out
        cls.report = json.loads((tmp / "out.json").read_text(encoding="utf-8"))
        cls.points = {p["id"]: p for p in cls.report["points"]}
        cls.tmp = tmp

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def test_stage(self):
        self.assertEqual(self.report["stage"], "dev_and_test")
        self.assertIn("TEST", self.report["criteria"]["v0"])
        self.assertIn(self.report["outcome"]["twin"], ("SATISFACTORY", "NOT SATISFACTORY"))

    def test_ten_trials_three_horizons(self):
        ids = [i for i in self.points if i.startswith("T")]
        self.assertEqual(len(ids), 30)
        self.assertEqual({p["row"] for p in self.report["points"] if p["role"] == "TEST"},
                         {"T01", "T02", "T03", "T04", "T05", "T06", "T07", "T08", "T09", "T10"})
        self.assertEqual({p["horizon_s"] for p in self.report["points"] if p["role"] == "TEST"}, {60, 120, 300})

    def test_programs_and_controls(self):
        self.assertEqual(self.points["T01/H300"]["names"], ["A1"])
        self.assertEqual(self.points["T04/H300"]["names"], ["A4"])
        self.assertEqual(self.points["T05/H300"]["names"], [])
        self.assertEqual(self.points["T05/H300"]["extra"], [0.0, 0.0])
        self.assertEqual(self.points["T06/H300"]["names"], ["A4"])
        self.assertEqual(self.points["T10/H300"]["extra"], [0.0, 0.0])

    def test_start_state_and_truth_from_the_logger(self):                              # INDEP
        sim = self.world.sim
        rs = next(e for e in sim.events if e["type"] == "run_start" and e["id"] == "T01_A1_b1")["t_epoch_ms"]
        rows = [(r["t_epoch_ms"], r["temp_c"]) for r in sim.log if r.get("type") == "sample" and r.get("temp_c") is not None]
        t0 = [r for r in rows if r[0] <= rs][-1]
        win = [r for r in rows if rs <= r[0] <= rs + 120000]
        p = self.points["T01/H120"]
        self.assertEqual(p["t0_c"], t0[1])
        self.assertEqual(p["a_c"], max([t0[1]] + [r[1] for r in win]))
        end = min(rows, key=lambda r: (abs(r[0] - (rs + 120000)), r[0]))
        self.assertEqual(p["e_c"], end[1])

    def test_background_is_the_trials_own_pre_window(self):                             # INDEP
        sim = self.world.sim
        rs = next(e for e in sim.events if e["type"] == "run_start" and e["id"] == "T02_A2_b1")["t_epoch_ms"]
        pre = [r for r in sim.log if r.get("type") == "sample" and rs - 60000 <= r["t_epoch_ms"] < rs and r.get("cpu_pct") is not None]
        self.assertTrue(pre)
        p = self.points["T02/H60"]
        self.assertAlmostEqual(p["cpu_bg"], sum(r["cpu_pct"] for r in pre) / len(pre), places=9)
        self.assertAlmostEqual(p["mem_bg"], sum(r["mem_pct"] for r in pre) / len(pre), places=9)

    def test_a_reading_exactly_at_the_start_is_not_in_the_pre_window(self):             # the pre-window is half-open: [run_start - 60 s, run_start)
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        world = World(tmp, with_test=True)
        sim = world.sim
        rs = next(e for e in sim.events if e["type"] == "run_start" and e["id"] == "T02_A2_b1")["t_epoch_ms"]
        pre = [r for r in sim.log if r.get("type") == "sample" and rs - 60000 <= r["t_epoch_ms"] < rs and r.get("cpu_pct") is not None]
        extra = dict(pre[-1], t_epoch_ms=rs, cpu_pct=90.0, mem_pct=70.0, seq=99999)
        log = [r for r in sim.log if r.get("t_epoch_ms") != rs] + [extra]
        write_jsonl(world.runs / "thu_logger.jsonl", log)
        code, out = run_main(world, world.argv(tmp))
        self.assertEqual(code, 0, out)
        report = json.loads((tmp / "out.json").read_text(encoding="utf-8"))
        p = {q["id"]: q for q in report["points"]}["T02/H60"]
        self.assertAlmostEqual(p["cpu_bg"], sum(r["cpu_pct"] for r in pre) / len(pre), places=9)
        self.assertAlmostEqual(p["mem_bg"], sum(r["mem_pct"] for r in pre) / len(pre), places=9)
        self.assertEqual(p["t0_c"], extra["temp_c"])                                    # but it IS the last reading at or before the start

    def test_trials_with_a_hard_flag_are_excluded_and_listed(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        world = World(tmp, with_test=True, wrong_top=("T03_A3_b1",))
        code, out = run_main(world, world.argv(tmp))
        self.assertEqual(code, 0, out)
        report = json.loads((tmp / "out.json").read_text(encoding="utf-8"))
        rows = {p["row"] for p in report["points"] if p["role"] == "TEST"}
        self.assertNotIn("T03", rows)
        self.assertEqual(len(rows), 9)
        listed = [e for e in report["excluded"] if e.get("id") == "T03_A3_b1"]
        self.assertEqual(len(listed), 1)
        self.assertIn("name_mismatch", listed[0]["flags"])

    def test_test_file_hashes_are_recorded_when_opened(self):
        ti = self.report["test_inputs"]
        self.assertEqual(ti["logger"]["sha256"], hashlib.sha256((self.world.runs / "thu_logger.jsonl").read_bytes()).hexdigest())
        self.assertEqual(ti["events"]["sha256"], hashlib.sha256((self.world.runs / "thu_events.jsonl").read_bytes()).hexdigest())

    def test_pair_table_test_part_follows_the_project_rule(self):
        pair = self.report["pairs"]["test"]
        self.assertEqual(pair["horizon_s"], 300)
        self.assertEqual(pair["n_a2"], 2)
        self.assertEqual(pair["n_a4"], 2)
        self.assertEqual(pair["n_controls"], 2)
        rises = {t["trial"]: t["rise"] for t in pair["trials"]}
        for tid in ("T02", "T08", "T04", "T06"):
            p = self.points["%s/H300" % tid]
            self.assertAlmostEqual(rises[tid], p["e_c"] - p["t0_c"], places=9)
        mean2 = (rises["T02"] + rises["T08"]) / 2
        mean4 = (rises["T04"] + rises["T06"]) / 2
        self.assertAlmostEqual(pair["mean_a2"], mean2, places=9)
        self.assertAlmostEqual(pair["mean_a4"], mean4, places=9)
        rng = max(abs(rises["T02"] - rises["T08"]), abs(rises["T04"] - rises["T06"]))
        self.assertAlmostEqual(pair["twice_larger_range"], 2 * rng, places=9)
        drift = max(abs(self.points["T05/H300"]["e_c"] - self.points["T05/H300"]["t0_c"]), abs(self.points["T10/H300"]["e_c"] - self.points["T10/H300"]["t0_c"]))
        self.assertAlmostEqual(pair["control_drift"], drift, places=9)
        diff = abs(mean4 - mean2)
        self.assertEqual(pair["differ"], bool(round(diff, 9) > round(2 * rng, 9) and round(diff, 9) > round(drift, 9)))


class CommandLineTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        self.world = World(self.tmp, with_test=True)

    def test_report_is_written_once_and_never_overwritten(self):
        code, out = run_main(self.world, self.world.argv(self.tmp))
        self.assertEqual(code, 0, out)
        first = (self.tmp / "out.md").read_bytes(), (self.tmp / "out.json").read_bytes()
        code, out = run_main(self.world, self.world.argv(self.tmp))
        self.assertEqual(code, 2)
        self.assertIn("already exists", out)
        self.assertEqual(((self.tmp / "out.md").read_bytes(), (self.tmp / "out.json").read_bytes()), first)

    def test_existing_json_blocks_before_anything_is_written(self):
        (self.tmp / "out.json").write_text("keep", encoding="utf-8")
        code, _ = run_main(self.world, self.world.argv(self.tmp))
        self.assertEqual(code, 2)
        self.assertEqual((self.tmp / "out.json").read_text(encoding="utf-8"), "keep")
        self.assertFalse((self.tmp / "out.md").exists())

    def test_outputs_inside_protected_folders_or_on_inputs_are_refused(self):
        for bad_dir in ("_pi_runs", "_formula"):
            d = self.tmp / bad_dir
            d.mkdir()
            argv = ["--runs-dir", str(self.world.runs), "--out-md", str(d / "o.md"), "--out-json", str(self.tmp / "o.json")]
            code, _ = run_main(self.world, argv)
            self.assertEqual(code, 2, bad_dir)
            self.assertFalse((d / "o.md").exists())
        argv = ["--runs-dir", str(self.world.runs), "--out-md", str(self.world.runs / RUN_FILES["monday_receiver"]), "--out-json", str(self.tmp / "o.json")]
        code, out = run_main(self.world, argv)
        self.assertEqual(code, 2)
        self.assertIn("also an input", out)
        argv = ["--runs-dir", str(self.world.runs), "--out-md", str(self.tmp / "o.md"), "--out-json", str(self.world.root / FILES["profiles"])]
        code, out = run_main(self.world, argv)
        self.assertEqual(code, 2)
        self.assertIn("also an input", out)
        argv = ["--runs-dir", str(self.world.runs), "--out-md", str(self.tmp / "o.md"), "--out-json", str(self.tmp / "o.md")]
        self.assertEqual(run_main(self.world, argv)[0], 2)

    def test_dev_only_run_never_opens_the_test_files(self):
        opened: List[str] = []
        real_open = builtins.open

        def spy(file, mode="r", *a, **k):
            opened.append(Path(str(file)).name)
            return real_open(file, mode, *a, **k)

        with mock.patch.object(builtins, "open", spy):
            code, out = run_main(self.world, self.world.argv(self.tmp, test=False))
        self.assertEqual(code, 0, out)
        self.assertNotIn("thu_logger.jsonl", opened)
        self.assertNotIn("thu_events.jsonl", opened)
        self.assertNotIn("smoke_1.jsonl", opened)

    def test_test_files_are_opened_only_after_the_dev_part(self):
        order: List[str] = []
        real_open = builtins.open

        def spy(file, mode="r", *a, **k):
            order.append(Path(str(file)).name)
            return real_open(file, mode, *a, **k)

        with mock.patch.object(builtins, "open", spy):
            code, out = run_main(self.world, self.world.argv(self.tmp))
        self.assertEqual(code, 0, out)
        first_test = min(i for i, n in enumerate(order) if n in ("thu_logger.jsonl", "thu_events.jsonl"))
        last_dev = max(i for i, n in enumerate(order) if n in RUN_FILES.values())
        self.assertLess(last_dev, first_test)

    def test_test_paths_without_the_test_flag_are_refused(self):
        argv = self.world.argv(self.tmp, test=False) + ["--logger", str(self.world.runs / "thu_logger.jsonl")]
        code, out = run_main(self.world, argv)
        self.assertEqual(code, 3)
        self.assertIn("--test", out)
        self.assertFalse((self.tmp / "out.json").exists())

    def test_saturday_names_are_refused_as_dev_inputs(self):
        for name in ("smoke_1.jsonl", "thu_logger.jsonl", "thu_events.jsonl"):
            bad = self.world.runs / name
            if not bad.exists():
                bad.write_text("{}\n", encoding="utf-8")
            with self.assertRaises(B.HoldoutError):
                B.refuse_holdout(bad)
        B.refuse_holdout(self.world.runs / "receiver_x.jsonl")
        with self.assertRaises(B.HoldoutError):
            B.refuse_holdout(self.world.runs / "PI_PROC_TRIALS_REPORT_2026-11-15.md")

    def test_test_flag_needs_both_files(self):
        (self.world.runs / "thu_events.jsonl").unlink()
        code, out = run_main(self.world, self.world.argv(self.tmp))
        self.assertEqual(code, 2)
        self.assertFalse((self.tmp / "out.json").exists())

    def test_pin_mismatch_stops_before_any_output(self):
        for key in ("design_note", "v0", "v1", "profiles", "query_coverage", "ask_tool", "query_tool", "analyzer", "monday_receiver", "run1_phases"):
            tmp = Path(tempfile.mkdtemp())
            self.addCleanup(shutil.rmtree, tmp, True)
            pins = dict(self.world.pins, **{key: "0" * 64})
            code, out = run_main(self.world, self.world.argv(tmp), pins=pins)
            self.assertEqual(code, 3, key)
            self.assertIn("STOP", out)
            self.assertIn(key, out)
            self.assertFalse((tmp / "out.json").exists(), key)

    def test_design_note_is_pinned_by_line_ending_independent_hash(self):
        path = self.world.root / FILES["design_note"]
        path.write_bytes(path.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))          # the fixture may already be CRLF (Windows)
        code, out = run_main(self.world, self.world.argv(self.tmp))
        self.assertEqual(code, 0, out)

    def test_changed_design_note_stops_the_run(self):
        path = self.world.root / FILES["design_note"]
        path.write_text(path.read_text(encoding="utf-8") + "a change\n", encoding="utf-8")
        code, out = run_main(self.world, self.world.argv(self.tmp))
        self.assertEqual(code, 3)

    def test_inputs_are_not_modified_and_the_report_says_so(self):
        before = {n: hashlib.sha256((self.world.runs / n).read_bytes()).hexdigest() for n in list(RUN_FILES.values()) + ["thu_logger.jsonl", "thu_events.jsonl"]}
        code, out = run_main(self.world, self.world.argv(self.tmp))
        self.assertEqual(code, 0, out)
        after = {n: hashlib.sha256((self.world.runs / n).read_bytes()).hexdigest() for n in before}
        self.assertEqual(before, after)
        report = json.loads((self.tmp / "out.json").read_text(encoding="utf-8"))
        self.assertTrue(report["provenance"]["inputs_unchanged"])

    def test_a_changed_input_is_reported(self):
        real = B.sha256_lf
        seen: Dict[str, int] = {}

        def flaky(path):
            name = Path(str(path)).name
            seen[name] = seen.get(name, 0) + 1
            if name == RUN_FILES["monday_receiver"] and seen[name] == 2:
                return "f" * 64                                                         # as if the file had changed during the run
            return real(path)

        with mock.patch.object(B, "sha256_lf", flaky):
            code, out = run_main(self.world, self.world.argv(self.tmp))
        self.assertEqual(code, 0, out)
        report = json.loads((self.tmp / "out.json").read_text(encoding="utf-8"))
        self.assertFalse(report["provenance"]["inputs_unchanged"])

    def test_inputs_are_opened_read_only(self):
        modes: List[Tuple[str, str]] = []
        real_open = builtins.open

        def spy(file, mode="r", *a, **k):
            modes.append((Path(str(file)).name, mode))
            return real_open(file, mode, *a, **k)

        with mock.patch.object(builtins, "open", spy):
            run_main(self.world, self.world.argv(self.tmp))
        inputs = set(RUN_FILES.values()) | {"thu_logger.jsonl", "thu_events.jsonl"} | {Path(v).name for v in FILES.values()}
        seen = [(n, m) for n, m in modes if n in inputs]
        self.assertTrue({n for n, _ in seen} >= set(RUN_FILES.values()))
        for name, mode in seen:
            self.assertFalse(set(mode) & set("wxa+"), (name, mode))

    def test_the_command_line_has_no_tuning_options(self):
        options = {a for action in B.build_parser()._actions for a in action.option_strings}
        self.assertEqual(options, {"-h", "--help", "--runs-dir", "--out-md", "--out-json", "--test", "--logger", "--events"})

    def test_the_report_carries_the_status_line_and_no_forbidden_words(self):
        code, out = run_main(self.world, self.world.argv(self.tmp))
        self.assertEqual(code, 0, out)
        md = (self.tmp / "out.md").read_text(encoding="utf-8")
        js = (self.tmp / "out.json").read_text(encoding="utf-8")
        self.assertIn("EXPLORATORY. NOT VALIDATED.", md)
        self.assertIn("EXPLORATORY. NOT VALIDATED.", js)
        for text in (md, js, out):
            low = text.replace("No power is measured on a Pi 3 B+", "").lower().replace("not validated", "")
            self.assertNotRegex(low, r"\bvalidated\b|\bpower\b|watt")
            self.assertIsNone(re.search(r"\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b", text))

    def test_the_markdown_lists_every_point_and_every_cell(self):
        run_main(self.world, self.world.argv(self.tmp))
        md = (self.tmp / "out.md").read_text(encoding="utf-8")
        report = json.loads((self.tmp / "out.json").read_text(encoding="utf-8"))
        for p in report["points"]:
            self.assertIn(p["id"], md)
        self.assertGreaterEqual(md.count("| MON1/H300 |"), 7)                                    # one line per limit in the cell table
        self.assertIn("followed by a rise of X C relative to the pre-window in these trials on this board", md)

    def test_the_report_is_deterministic(self):
        run_main(self.world, self.world.argv(self.tmp, "a"))
        run_main(self.world, self.world.argv(self.tmp, "b"))
        a = json.loads((self.tmp / "a.json").read_text(encoding="utf-8"))
        b = json.loads((self.tmp / "b.json").read_text(encoding="utf-8"))
        for r in (a, b):
            r["provenance"].pop("generated_at", None)
        self.assertEqual(a, b)

    def test_missing_input_exit_2(self):
        (self.world.runs / RUN_FILES["monday_phases"]).unlink()
        code, out = run_main(self.world, self.world.argv(self.tmp))
        self.assertIn(code, (2, 3))
        self.assertFalse((self.tmp / "out.json").exists())

    def test_phase_apps_that_disagree_with_the_registered_rows_are_refused(self):
        recs = [dict(r) for r in self.world.mon_records]
        for r in recs:
            if r.get("name") == "A1_alone":
                r["apps"] = ["A2"]
        write_jsonl(self.world.runs / RUN_FILES["monday_phases"], recs)
        pins = dict(self.world.pins, monday_phases=Q.sha256_lf(self.world.runs / RUN_FILES["monday_phases"]))
        code, out = run_main(self.world, self.world.argv(self.tmp), pins=pins)
        self.assertEqual(code, 2)
        self.assertIn("A1_alone", out)


class RealPinsTests(unittest.TestCase):
    """The pins written in the runner against the committed files (not data)."""

    def test_committed_files_match_their_pins(self):
        for key, rel in FILES.items():
            if key == "design_note":
                continue
            self.assertIn(key, B.PINS, key)
            self.assertEqual(Q.sha256_lf(ROOT / rel), B.PINS[key], key)

    def test_design_note_pin(self):
        self.assertEqual(Q.sha256_lf(ROOT / FILES["design_note"]), B.PINS["design_note"])

    def test_dev_log_pins_are_the_ones_of_the_design_note(self):
        note = (ROOT / FILES["design_note"]).read_text(encoding="utf-8")
        for key in ("run1_receiver", "run1_phases", "monday_receiver", "monday_phases"):
            self.assertIn(B.PINS[key], note, key)

    def test_pins_cover_every_input_the_runner_reads(self):
        self.assertEqual(set(B.PINS), set(FILES) | set(RUN_FILES))

    def test_registered_constants(self):
        self.assertEqual(B.LIMITS, (52.0, 55.0, 60.0, 65.0, 70.0, 75.0, 80.0))
        self.assertEqual(B.HORIZONS_MONDAY, (60, 120, 300))
        self.assertEqual(B.HORIZONS_RUN1, (30, 60, 90))
        self.assertEqual(B.HORIZONS_TEST, (60, 120, 300))
        self.assertEqual((B.MARGIN_C, B.DECISION_SPAN_C, B.STEP_C), (0.54, 5.0, 0.538))
        self.assertEqual((B.N1_MAE_C, B.N2_WORST_C, B.N3_BIAS_C, B.M2_WORST_PP), (1.076, 2.69, 0.54, 2.0))
        self.assertEqual((B.V2_MAX_FALSE_ALARM, B.V3_MAX_ABSTAIN), (0.10, 0.20))
        self.assertEqual((B.MIN_DECISION_EACH, B.MIN_DECISION_ALL, B.MIN_POINTS), (5, 10, 10))

    def test_the_default_input_names_are_the_registered_ones(self):
        self.assertEqual(B.RUN_FILES, RUN_FILES)
        self.assertEqual(B.TEST_FILES, {"logger": "thu_logger.jsonl", "events": "thu_events.jsonl"})


if __name__ == "__main__":
    unittest.main()
