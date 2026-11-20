"""Tests of scripts/eval_pi_next_value.py, the tool that scores one-step (and longer-horizon) temperature predictions of the Pi twin
models against the next recorded reading, as pre-registered in notes/PI_NEXT_VALUE_EVAL_DESIGN_2026-11-20.md.

EVERY INPUT IS SYNTHETIC: made-up receiver logs, logger logs, phase and event logs, model files and a made-up design note. Nothing of
notes/_pi_runs/ is read and nothing here is a measurement or a result. Expected numbers are worked out by hand (HAND) or recomputed from
the synthetic series by a second, plain implementation (INDEP). The tests check the tool against the design note, section by section.
"""
from __future__ import annotations

import builtins
import contextlib
import hashlib
import importlib.util
import io
import json
import math
import random
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "eval_pi_next_value.py"
RUNNER = ROOT / "scripts" / "run_pi_twin_benchmark.py"


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


E = _load(SCRIPT, "eval_pi_next_value_under_test")
B = _load(RUNNER, "run_pi_twin_benchmark_for_eval_tests")

STEP = 0.538
ANCHOR = 46.160
T0_MS = 1_794_000_000_000


def T(n: int) -> float:
    """The temperature of lattice index n, as a sensor would report it (3 decimals)."""
    return round(ANCHOR + STEP * n, 3)


def series(idx: List[int], cpu: List[Optional[float]], t0: int = 0, dt: int = 3000, mem: float = 22.0):
    return [E.Reading(t0 + i * dt, T(n), c, mem) for i, (n, c) in enumerate(zip(idx, cpu))]


# The hand series of the HAND tests: six readings 3 s apart, lattice indices 3 3 4 4 2 5, CPU none .2 .2 60 60 10.
HAND_IDX = [3, 3, 4, 4, 2, 5]
HAND_CPU: List[Optional[float]] = [None, 0.2, 0.2, 60.0, 60.0, 10.0]
HAND_SPAN = (0, 15000)
MODELS = [E.Model("v0", 50.0, 0.1, 20.0), E.Model("v1", 49.0, 0.2, 60.0)] if hasattr(E, "Model") else []


def pred(a: float, b: float, tau: float, temp: float, cpu: float, dt: float) -> float:
    """INDEP: the exact solution of dT/dt = (T_ss - T)/tau over dt for a constant load."""
    ss = a + b * min(100.0, max(0.0, cpu))
    return ss + (temp - ss) * math.exp(-dt / tau)


class TestOptions(unittest.TestCase):
    def test_option_list_is_fixed(self):
        opts = sorted(o for a in E.build_parser()._actions for o in a.option_strings)
        self.assertEqual(opts, sorted(["-h", "--help", "--runs-dir", "--out-md", "--out-json"]))

    def test_unknown_option_is_refused(self):
        for bad in ("--tau", "--model", "--threshold", "--horizon", "--step", "--window"):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                E.build_parser().parse_args(["--runs-dir", "x", "--out-md", "a", "--out-json", "b", bad, "1"])


class TestCopiedHelpers(unittest.TestCase):
    def test_read_jsonl_and_sha_match_the_frozen_runner(self):
        raw = (b'{"a": 1}\r\n\r\n{"b": [1, 2]}\n[1, 2]\nnot json\n{"c": NaN}\n{"d": 4}')
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "f.jsonl"
            p.write_bytes(raw)
            self.assertEqual(E.read_jsonl(p), B.read_jsonl(p))
            self.assertEqual(E.sha256_lf(p), B.sha256_lf(p))
            self.assertEqual(E.sha256_lf(p), hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest())


class TestLattice(unittest.TestCase):
    def test_index_of_sensor_values(self):
        self.assertEqual(E.lattice_index(46.16), 0)
        self.assertEqual(E.lattice_index(47.774), 3)
        self.assertEqual(E.lattice_index(70.908), 46)
        self.assertEqual(E.lattice_index(77.902), 59)

    def test_off_lattice_value_stops_the_tool(self):
        with self.assertRaises(E.LatticeError):
            E.lattice_index(47.0)
        with self.assertRaises(E.LatticeError):
            E.lattice_index(47.774 + 1e-5)

    def test_nearest_index_rounds_half_up(self):
        self.assertEqual(E.nearest_index(46.16 + 0.2), 0)
        self.assertEqual(E.nearest_index(46.16 + 0.27), 1)      # 0.27 / 0.538 = 0.5019
        self.assertEqual(E.nearest_index(46.16 + 0.268), 0)     # 0.4981
        self.assertEqual(E.nearest_index(46.16 - 0.2), 0)
        self.assertEqual(E.nearest_index(46.16 - 0.3), -1)
        self.assertEqual(E.nearest_index(T(10) + 0.1 * STEP), 10)

    def test_an_exact_half_step_goes_up(self):
        self.assertEqual(E.nearest_index(ANCHOR + 0.269), 1)
        self.assertEqual(E.nearest_index(ANCHOR - 0.269), 0)
        self.assertEqual(E.nearest_index(T(7) + 0.269), 8)

    def test_index_to_temp(self):
        self.assertAlmostEqual(E.index_to_temp(3), 47.774, places=9)


class TestPredict(unittest.TestCase):
    def test_hand_value(self):
        # HAND: T_ss = 50 + 0.1*10 = 51; 51 + (48 - 51) * exp(-0.15) = 51 - 3 * 0.860707976 = 48.417876071
        m = E.Model("m", 50.0, 0.1, 20.0)
        self.assertAlmostEqual(E.predict(m, 48.0, 10.0, 3.0), 48.417876071, places=6)

    def test_cpu_is_clamped_to_0_100(self):
        m = E.Model("m", 50.0, 0.1, 20.0)
        self.assertAlmostEqual(E.predict(m, 48.0, 150.0, 3.0), E.predict(m, 48.0, 100.0, 3.0), places=12)
        self.assertAlmostEqual(E.predict(m, 48.0, -5.0, 3.0), E.predict(m, 48.0, 0.0, 3.0), places=12)

    def test_uses_the_elapsed_time_given(self):
        m = E.Model("m", 50.0, 0.1, 20.0)
        p25, p30, p35 = (E.predict(m, 48.0, 10.0, d) for d in (2.5, 3.0, 3.5))
        self.assertLess(p25, p30)
        self.assertLess(p30, p35)
        self.assertAlmostEqual(p35, pred(50.0, 0.1, 20.0, 48.0, 10.0, 3.5), places=12)

    def test_limits(self):
        m = E.Model("m", 50.0, 0.1, 20.0)
        self.assertAlmostEqual(E.predict(m, 48.0, 10.0, 0.0), 48.0, places=12)
        self.assertAlmostEqual(E.predict(m, 48.0, 10.0, 1e6), 51.0, places=9)

    def test_sanity_check_of_the_design_note(self):
        # the task's sanity check: from 48.3 C at cpu 0.2 %, dt 3 s, v0 about +0.64 C and v1 C1 about +0.19 C
        v0 = E.Model("v0", 52.843074666732754, 0.16035806613933715, 20.0)
        v1 = E.Model("v1", 52.15912398828632, 0.22606361010509693, 60.0)
        self.assertAlmostEqual(E.predict(v0, 48.3, 0.2, 3.0) - 48.3, 0.6373, places=3)
        self.assertAlmostEqual(E.predict(v1, 48.3, 0.2, 3.0) - 48.3, 0.1904, places=3)


def receiver_records(rows, with_noise: bool = True) -> List[Dict[str, Any]]:
    """rows: [(t_ms, temp, cpu or None, mem)]"""
    recs: List[Dict[str, Any]] = [{"type": "start", "started_at_ms": rows[0][0] - 1000}]
    if with_noise:
        recs.append({"type": "probe_served", "t1": 1, "t2": 2, "t3": 3})
    for i, (t, temp, cpu, mem) in enumerate(rows):
        ms: Dict[str, Any] = {"cpu_temperature_c": {"value": temp, "measured_at_ms": t},
                              "memory_utilization": {"value": mem, "measured_at_ms": t - 1},
                              "cpu_frequency_khz": {"value": 1400000, "measured_at_ms": t}}
        if cpu is not None:
            ms["cpu_utilization"] = {"value": cpu, "measured_at_ms": t - 2, "window_ms": 3000}
        recs.append({"type": "sample", "session_id": "s", "seq": i, "status": "applied", "missed": 0, "measurements": ms})
    return recs


def logger_records(rows) -> List[Dict[str, Any]]:
    recs: List[Dict[str, Any]] = [{"schema_version": 1, "type": "start", "t_epoch_ms": rows[0][0] - 100}]
    for i, (t, temp, cpu, mem) in enumerate(rows):
        recs.append({"schema_version": 1, "type": "sample", "seq": i, "t_epoch_ms": t, "warmup": cpu is None, "cpu_pct": cpu,
                     "mem_pct": mem, "temp_c": temp, "freq_khz_reported": 600000})
    recs.append({"schema_version": 1, "type": "end", "t_epoch_ms": rows[-1][0] + 100, "reason": "SIGINT", "samples": len(rows)})
    return recs


class TestReaders(unittest.TestCase):
    def test_receiver_uses_the_temperature_stamp_and_the_same_sample(self):
        rows = [(10_001, 47.774, None, 21.0), (13_002, 47.774, 0.5, 21.0), (16_003, 48.312, 0.7, 21.5)]
        got = E.readings_from_receiver(receiver_records(rows))
        self.assertEqual(got, [E.Reading(10_001, 47.774, None, 21.0), E.Reading(13_002, 47.774, 0.5, 21.0),
                               E.Reading(16_003, 48.312, 0.7, 21.5)])

    def test_receiver_skips_samples_without_a_temperature(self):
        recs = receiver_records([(10_000, 47.774, 0.5, 21.0), (13_000, 47.774, 0.5, 21.0)])
        recs.insert(2, {"type": "sample", "seq": 99, "measurements": {"cpu_utilization": {"value": 3.0, "measured_at_ms": 11_000}}})
        recs.insert(3, {"type": "sample", "seq": 98, "measurements": {"cpu_temperature_c": {"value": True, "measured_at_ms": 12_000}}})
        self.assertEqual([r.t_ms for r in E.readings_from_receiver(recs)], [10_000, 13_000])

    def test_receiver_missing_memory_is_none(self):
        recs = receiver_records([(10_000, 47.774, 0.5, 21.0)])
        del recs[-1]["measurements"]["memory_utilization"]
        self.assertIsNone(E.readings_from_receiver(recs)[0].mem)

    def test_receiver_non_increasing_stamps_are_refused(self):
        rows = [(10_000, 47.774, 0.5, 21.0), (13_000, 47.774, 0.5, 21.0), (13_000, 48.312, 0.5, 21.0)]
        with self.assertRaises(E.InputError):
            E.readings_from_receiver(receiver_records(rows))

    def test_logger_uses_t_epoch_ms_and_marks_warmup_cpu_none(self):
        rows = [(10_000, 47.774, None, 21.0), (13_000, 47.774, 0.34, 21.0)]
        recs = logger_records(rows)
        recs.append({"schema_version": 1, "type": "sample", "seq": 5, "t_epoch_ms": 99_000, "temp_c": None, "cpu_pct": 1.0, "mem_pct": 20.0})
        self.assertEqual(E.readings_from_logger(recs), [E.Reading(10_000, 47.774, None, 21.0), E.Reading(13_000, 47.774, 0.34, 21.0)])

    def test_logger_non_increasing_stamps_are_refused(self):
        rows = [(10_000, 47.774, None, 21.0), (10_000, 47.774, 0.34, 21.0)]
        with self.assertRaises(E.InputError):
            E.readings_from_logger(logger_records(rows))


def phase_records(phases, app_events=None, start=None, end=None, with_end=True):
    """phases: [(name, kind, level, apps, t_ms)]"""
    recs: List[Dict[str, Any]] = [{"type": "start", "format": 1, "t_epoch_ms": phases[0][4] - 50}]
    for i, (name, kind, level, apps, t) in enumerate(phases):
        rec = {"type": "phase_start", "index": i, "name": name, "kind": kind, "level": level, "duration_s": 90, "t_epoch_ms": t}
        if apps is not None:
            rec["apps"] = apps
        recs.append(rec)
        recs.append({"type": "phase_end", "index": i, "name": name, "t_epoch_ms": t + 89_000})
    for typ, name, phase, t in (app_events or []):
        recs.append({"type": typ, "name": name, "phase": phase, "index": 1, "t_epoch_ms": t})
    if with_end:
        recs.append({"type": "end", "reason": "completed", "phases_completed": len(phases), "t_epoch_ms": end if end is not None else phases[-1][4] + 90_000})
    return recs


def event_records(start, trials, end, with_end=True):
    """trials: [(id, program or None, trial_start, app_start, app_stop)]"""
    recs: List[Dict[str, Any]] = [{"type": "start", "format": 1, "t_epoch_ms": start}, {"type": "opening_start", "t_epoch_ms": start},
                                  {"type": "opening_end", "t_epoch_ms": trials[0][2], "baseline_c": 47.4}]
    for i, (tid, prog, ts, a0, a1) in enumerate(trials):
        recs.append({"type": "trial_start", "index": i, "id": tid, "kind": "program" if prog else "control", "t_epoch_ms": ts})
        recs.append({"type": "run_start", "index": i, "id": tid, "program": prog, "control": prog is None, "t_epoch_ms": ts + 60_000})
        if prog:
            recs.append({"type": "app_start", "index": i, "id": tid, "program": prog, "t_epoch_ms": a0})
            recs.append({"type": "app_stop", "index": i, "id": tid, "program": prog, "t_epoch_ms": a1})
        recs.append({"type": "trial_end", "index": i, "id": tid, "t_epoch_ms": ts + 400_000})
    if with_end:
        recs.append({"type": "end", "reason": "completed", "status": "completed", "t_epoch_ms": end})
    return recs


class TestLogParsers(unittest.TestCase):
    def test_phase_log_span_and_phases(self):
        recs = phase_records([("idle_start", "idle", 0, None, 5000), ("cpu25_r1", "cpu", 25, None, 95_000), ("rest", "idle", 0, None, 185_000)],
                             end=275_000)
        pl = E.parse_phase_log(recs)
        self.assertEqual(E.span_of_phase_log(pl), (5000, 275_000))
        self.assertEqual([p.name for p in pl.phases], ["idle_start", "cpu25_r1", "rest"])
        self.assertEqual([p.t_ms for p in pl.phases], [5000, 95_000, 185_000])
        self.assertEqual((pl.phases[1].kind, pl.phases[1].level), ("cpu", 25))

    def test_phase_log_without_end_or_phases_is_refused(self):
        with self.assertRaises(E.InputError):
            E.parse_phase_log(phase_records([("a", "idle", 0, None, 5000)], with_end=False))
        with self.assertRaises(E.InputError):
            E.parse_phase_log([{"type": "start", "t_epoch_ms": 1}, {"type": "end", "t_epoch_ms": 2}])

    def test_phase_log_app_events(self):
        recs = phase_records([("A1_alone", "apps", 1, ["A1"], 5000)], app_events=[("app_start", "A1", "A1_alone", 5004), ("app_stop", "A1", "A1_alone", 306_000)])
        pl = E.parse_phase_log(recs)
        self.assertEqual([(e.type, e.name, e.t_ms) for e in pl.app_events], [("app_start", "A1", 5004), ("app_stop", "A1", 306_000)])

    def test_event_log_span_trials_and_apps(self):
        recs = event_records(1000, [("T01_A1_b1", "A1", 301_000, 361_000, 661_000), ("T02_CTL_b1", None, 700_000, 0, 0)], end=1_100_000)
        el = E.parse_events(recs)
        self.assertEqual(E.span_of_events(el), (1000, 1_100_000))
        self.assertEqual(el.trial_starts, [("T01_A1_b1", 301_000), ("T02_CTL_b1", 700_000)])
        self.assertEqual([(e.type, e.name, e.t_ms) for e in el.app_events], [("app_start", "A1", 361_000), ("app_stop", "A1", 661_000)])
        self.assertEqual(el.programs, {"T01_A1_b1": "A1", "T02_CTL_b1": None})

    def test_event_log_without_end_is_refused(self):
        with self.assertRaises(E.InputError):
            E.parse_events(event_records(1000, [("T01_A1_b1", "A1", 301_000, 361_000, 661_000)], end=2000, with_end=False))


class TestChangeInstants(unittest.TestCase):
    def test_merge_keeps_the_first_of_a_cluster_relative_to_the_last_kept(self):
        # sorted 1000 1500 3400 3500 5000 6000: 1500 is 500 after 1000 (dropped); 3400 is 2400 after (kept); 3500 dropped;
        # 5000 is 1600 after 3400 (dropped); 6000 is 2600 after (kept)
        self.assertEqual(E.merge_instants([5000, 1000, 1500, 3400, 3500, 6000]), [1000, 3400, 6000])
        self.assertEqual(E.merge_instants([]), [])

    def test_merge_gap_of_exactly_2000_ms_is_merged(self):
        self.assertEqual(E.merge_instants([1000, 3000]), [1000])
        self.assertEqual(E.merge_instants([1000, 3001]), [1000, 3001])

    def test_run1_all_boundaries_and_cpu_level_changes(self):
        pl = E.parse_phase_log(phase_records([
            ("idle", "idle", 0, None, 0), ("cpu25", "cpu", 25, None, 1000), ("rest", "idle", 0, None, 2000), ("mem100", "mem", 100, None, 3000),
            ("rest2", "idle", 0, None, 4000), ("cpu50", "cpu", 50, None, 5000), ("cpu75", "cpu", 75, None, 6000), ("rest3", "idle", 0, None, 7000)], end=8000))
        allc, cpuc = E.instants_run1(pl)
        self.assertEqual(allc, [1000, 2000, 3000, 4000, 5000, 6000, 7000])
        self.assertEqual(cpuc, [1000, 2000, 5000, 6000, 7000])      # 3000 and 4000 only change the memory load

    def test_apps_all_and_cpu_carrying_exclude_the_memory_holder(self):
        ev = [E.AppEvent("app_start", "A1", 1000), E.AppEvent("app_start", "A2", 1000), E.AppEvent("app_stop", "A1", 301_000),
              E.AppEvent("app_stop", "A2", 301_100), E.AppEvent("app_start", "A1", 302_000),
              E.AppEvent("app_start", "A3", 400_000), E.AppEvent("app_stop", "A3", 700_000)]
        allc, cpuc = E.instants_apps(ev)
        self.assertEqual(allc, [1000, 301_000, 400_000, 700_000])
        self.assertEqual(cpuc, [1000, 301_000])


def mk_pair(a_t=3000, a_n=3, a_cpu=0.2, b_n=4, dt_s=3.0, prev="flat", i=1):
    return E.Pair(i, E.Reading(a_t, T(a_n), a_cpu, 22.0), E.Reading(a_t + int(dt_s * 1000), T(b_n), a_cpu, 22.0), dt_s, prev)


class TestEligibility(unittest.TestCase):
    def test_rules_one_by_one(self):
        # indices 3 3 3 3 3 3 3 3 3 3; times chosen so that the pair (k, k+1) has the dt named in the comment
        ts = [0, 3000, 6000, 9400, 12000, 14400, 18000, 21000, 24000, 27000]
        cpu: List[Optional[float]] = [None, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5]
        rs = [E.Reading(t, T(3), c, 22.0) for t, c in zip(ts, cpu)]
        pairs, unscored = E.eligible_pairs(rs, (3000, 24000))
        # (r0,r1): before the span, silently outside; (r1,r2) 3.0 ok; (r2,r3) 3.4 ok; (r3,r4) 2.6 ok; (r4,r5) 2.4 NOT scored;
        # (r5,r6) 3.6 NOT scored; (r6,r7) 3.0 ok; (r7,r8) 3.0 ok; (r8,r9): ends after the span, silently outside
        self.assertEqual([p.i for p in pairs], [1, 2, 3, 6, 7])
        self.assertEqual([(u["i"], u["reason"]) for u in unscored], [(4, "dt outside 2.5 to 3.5 s"), (5, "dt outside 2.5 to 3.5 s")])
        self.assertEqual([round(p.dt_s, 3) for p in pairs], [3.0, 3.4, 2.6, 3.0, 3.0])

    def test_dt_bounds_are_inclusive(self):
        rs = [E.Reading(0, T(3), 0.5, 22.0), E.Reading(2500, T(3), 0.5, 22.0), E.Reading(6000, T(3), 0.5, 22.0), E.Reading(9501, T(3), 0.5, 22.0)]
        pairs, unscored = E.eligible_pairs(rs, (0, 10_000))
        self.assertEqual([p.i for p in pairs], [0, 1])
        self.assertEqual([u["i"] for u in unscored], [2])

    def test_missing_cpu_at_k_is_listed_not_scored(self):
        rs = [E.Reading(0, T(3), None, 22.0), E.Reading(3000, T(3), 0.5, 22.0), E.Reading(6000, T(3), None, 22.0), E.Reading(9000, T(4), 0.5, 22.0)]
        pairs, unscored = E.eligible_pairs(rs, (0, 9000))
        self.assertEqual([p.i for p in pairs], [1])
        self.assertEqual([(u["i"], u["reason"]) for u in unscored], [(0, "no cpu_k"), (2, "no cpu_k")])

    def test_previous_step_direction_uses_the_preceding_reading_even_outside_the_span(self):
        rs = series([2, 4, 4, 3, 3], [None, 0.5, 0.5, 0.5, 0.5])
        pairs, _ = E.eligible_pairs(rs, (3000, 12000))
        self.assertEqual([(p.i, p.prev) for p in pairs], [(1, "up"), (2, "flat"), (3, "down")])
        pairs0, _ = E.eligible_pairs(series([4, 4], [0.5, 0.5]), (0, 3000))
        self.assertEqual(pairs0[0].prev, "none")

    def test_off_lattice_reading_stops(self):
        rs = [E.Reading(0, 47.0, 0.5, 22.0), E.Reading(3000, 47.774, 0.5, 22.0)]
        with self.assertRaises(E.LatticeError):
            E.eligible_pairs(rs, (0, 3000))


class TestStrata(unittest.TestCase):
    def fam(self, strata, prefix):
        return [s for s in strata if s.startswith(prefix)]

    def test_one_stratum_per_family(self):
        s = E.strata_of(mk_pair(), [], [])
        self.assertEqual(len(self.fam(s, "F0")), 1)
        self.assertEqual(len(self.fam(s, "F1:")), 1)                                      # cpu 0.2: the band cpu<=5 only
        self.assertEqual(len(self.fam(E.strata_of(mk_pair(a_cpu=60.0), [], []), "F1:")), 2)   # the band and the pooled cpu>5 (used by K3)
        self.assertEqual(len(self.fam(s, "F2")), 1)
        self.assertEqual(len(self.fam(s, "F3")), 1)
        self.assertEqual(len(self.fam(s, "F4a")), 1)
        self.assertEqual(len(self.fam(s, "F4b")), 1)

    def test_cpu_band_edges(self):
        self.assertIn("F1:cpu<=5", E.strata_of(mk_pair(a_cpu=5.0), [], []))
        self.assertNotIn("F1:cpu>5", E.strata_of(mk_pair(a_cpu=5.0), [], []))
        s = E.strata_of(mk_pair(a_cpu=5.01), [], [])
        self.assertIn("F1:5<cpu<=50", s)
        self.assertIn("F1:cpu>5", s)
        self.assertIn("F1:5<cpu<=50", E.strata_of(mk_pair(a_cpu=50.0), [], []))
        s = E.strata_of(mk_pair(a_cpu=50.01), [], [])
        self.assertIn("F1:cpu>50", s)
        self.assertIn("F1:cpu>5", s)

    def test_temperature_band_edges(self):
        for n, name in ((7, "F2:T<50"), (8, "F2:50<=T<60"), (25, "F2:50<=T<60"), (26, "F2:60<=T<70"), (44, "F2:60<=T<70"), (45, "F2:T>=70")):
            self.assertIn(name, E.strata_of(mk_pair(a_n=n, b_n=n), [], []), n)

    def test_previous_step_strata(self):
        for prev in ("up", "flat", "down", "none"):
            self.assertIn("F3:" + prev, E.strata_of(mk_pair(prev=prev), [], []))

    def test_idle_and_cooling_regime(self):
        self.assertIn("F5:idle_regime", E.strata_of(mk_pair(a_n=10, a_cpu=3.0), [], []))      # 51.54 C
        self.assertIn("F5:cooling_regime", E.strata_of(mk_pair(a_n=11, a_cpu=3.0), [], []))   # 52.078 C
        self.assertEqual([s for s in E.strata_of(mk_pair(a_n=10, a_cpu=6.0), [], []) if s.startswith("F5")], [])

    def test_first_60_s_after_a_change(self):
        p = mk_pair(a_t=100_000)
        self.assertIn("F4a:first60s", E.strata_of(p, [100_000], []))        # the change at the reading itself counts
        self.assertIn("F4a:first60s", E.strata_of(p, [40_001], []))         # 59.999 s before
        self.assertIn("F4a:later", E.strata_of(p, [40_000], []))            # exactly 60 s before is later
        self.assertIn("F4a:later", E.strata_of(p, [100_001], []))           # a change after the reading is not yet seen
        self.assertIn("F4b:later", E.strata_of(p, [100_000], []))           # the CPU-carrying list is separate
        self.assertIn("F4b:first60s", E.strata_of(p, [], [90_000]))


class TestMetrics(unittest.TestCase):
    def test_hand_values(self):
        # raw errors .2 -.4 .6 0 ; rounded errors in steps 0 0 1 0
        m = E.metrics_of([(0.2, 0), (-0.4, 0), (0.6, 1), (0.0, 0)])
        self.assertEqual(m["n"], 4)
        self.assertAlmostEqual(m["raw"]["mae"], 0.3, places=12)
        self.assertAlmostEqual(m["raw"]["rmse"], math.sqrt(0.14), places=12)
        self.assertAlmostEqual(m["raw"]["bias"], 0.1, places=12)
        self.assertAlmostEqual(m["raw"]["within1"], 0.75, places=12)          # 0.6 > 0.538
        self.assertAlmostEqual(m["rounded"]["mae"], 0.25 * STEP, places=12)
        self.assertAlmostEqual(m["rounded"]["rmse"], 0.5 * STEP, places=12)
        self.assertAlmostEqual(m["rounded"]["bias"], 0.25 * STEP, places=12)
        self.assertAlmostEqual(m["rounded"]["within1"], 1.0, places=12)
        self.assertAlmostEqual(m["rounded"]["exact"], 0.75, places=12)

    def test_error_of_exactly_one_step_is_within_one_step(self):
        m = E.metrics_of([(0.538, 1), (-0.538, -1), (1.076, 2)])
        self.assertAlmostEqual(m["raw"]["within1"], 2 / 3, places=12)
        self.assertAlmostEqual(m["rounded"]["within1"], 2 / 3, places=12)

    def test_empty(self):
        m = E.metrics_of([])
        self.assertEqual(m["n"], 0)
        self.assertIsNone(m["raw"]["mae"])
        self.assertIsNone(m["rounded"]["exact"])

    def test_sign_is_prediction_minus_actual(self):
        # a prediction above the actual gives a positive bias
        m = E.metrics_of([(0.3, 1)])
        self.assertGreater(m["raw"]["bias"], 0)
        self.assertGreater(m["rounded"]["bias"], 0)


class TestOneStep(unittest.TestCase):
    def setUp(self):
        self.rs = series(HAND_IDX, HAND_CPU)
        self.pairs, self.unscored = E.eligible_pairs(self.rs, HAND_SPAN)
        self.ev = E.evaluate_one_step(self.pairs, MODELS, [8000, 20_000], [3000], [E.Block("b0", 0, "x"), E.Block("b1", 9000, "y")])

    def test_pairs_and_unscored(self):
        self.assertEqual([p.i for p in self.pairs], [1, 2, 3, 4])
        self.assertEqual([(u["i"], u["reason"]) for u in self.unscored], [(0, "no cpu_k")])
        self.assertEqual(self.ev["n_pairs"], 4)

    def test_hold_last_hand_values(self):
        # HAND: changes in steps +1 0 -2 +3, hold-last raw errors T_k - T_k+1 = -.538 0 +1.076 -1.614
        h = self.ev["variants"]["hold_last"]["F0:all"]
        self.assertAlmostEqual(h["raw"]["mae"], 0.807, places=9)
        self.assertAlmostEqual(h["raw"]["bias"], -0.269, places=9)
        self.assertAlmostEqual(h["raw"]["within1"], 0.5, places=9)
        self.assertAlmostEqual(h["rounded"]["exact"], 0.25, places=9)
        self.assertAlmostEqual(h["rounded"]["mae"], 0.807, places=9)

    def test_persistence_classes(self):
        p = self.ev["persistence"]["F0:all"]
        self.assertEqual((p["n"], p["unchanged"], p["up1"], p["down1"], p["up_more"], p["down_more"]), (4, 1, 1, 0, 1, 1))

    def test_strata_counts_by_hand(self):
        v = self.ev["variants"]["hold_last"]
        self.assertEqual([v[s]["n"] for s in ("F1:cpu<=5", "F1:5<cpu<=50", "F1:cpu>50", "F1:cpu>5")], [2, 0, 2, 2])
        self.assertEqual([v[s]["n"] for s in ("F2:T<50", "F2:50<=T<60", "F2:60<=T<70", "F2:T>=70")], [4, 0, 0, 0])
        self.assertEqual([v[s]["n"] for s in ("F3:up", "F3:flat", "F3:down", "F3:none")], [1, 2, 1, 0])
        self.assertEqual([v[s]["n"] for s in ("F5:idle_regime", "F5:cooling_regime")], [2, 0])
        # first 60 s: all-change list [8000, 20000] covers a.t 9000 and 12000 (pairs 3, 4); CPU-carrying [3000] covers all four
        self.assertEqual([v[s]["n"] for s in ("F4a:first60s", "F4a:later", "F4b:first60s", "F4b:later")], [2, 2, 4, 0])

    def test_models_use_cpu_k_and_the_actual_dt(self):
        v0 = self.ev["variants"]["v0"]["F0:all"]["raw"]
        errs = []
        for k in (1, 2, 3, 4):
            a, b = self.rs[k], self.rs[k + 1]
            errs.append(pred(50.0, 0.1, 20.0, a.temp, a.cpu, 3.0) - b.temp)
        self.assertAlmostEqual(v0["mae"], sum(abs(e) for e in errs) / 4, places=9)
        self.assertAlmostEqual(v0["bias"], sum(errs) / 4, places=9)

    def test_oracle_uses_the_next_cpu_and_the_causal_variant_does_not(self):
        o = self.ev["variants"]["v0_oracle"]["F0:all"]["raw"]
        c = self.ev["variants"]["v0"]["F0:all"]["raw"]
        errs_o = []
        for k in (1, 2, 3, 4):
            a, b = self.rs[k], self.rs[k + 1]
            errs_o.append(pred(50.0, 0.1, 20.0, a.temp, b.cpu, 3.0) - b.temp)
        self.assertAlmostEqual(o["mae"], sum(abs(e) for e in errs_o) / 4, places=9)
        self.assertNotAlmostEqual(o["mae"], c["mae"], places=6)

    def test_oracle_skips_pairs_without_the_next_cpu(self):
        rs = series([3, 3, 4, 4], [0.5, 0.5, None, 0.5])
        pairs, _ = E.eligible_pairs(rs, (0, 9000))
        ev = E.evaluate_one_step(pairs, MODELS, [], [], [E.Block("b", 0, "x")])
        self.assertEqual(ev["oracle_skipped"], 1)
        self.assertEqual(ev["variants"]["v0_oracle"]["F0:all"]["n"], 1)      # only pair k=0 has cpu_(k+1)
        self.assertEqual(ev["variants"]["v0"]["F0:all"]["n"], 2)

    def test_rounded_prediction_is_on_the_lattice(self):
        # a prediction 0.3 above T_k rounds to one step up (0.3 / 0.538 = 0.56)
        m = E.Model("flat", 100.0, 0.0, 1e12)    # T_ss 100, tau huge: the prediction stays at T_k
        steps = E.rounded_error_steps(m, E.Reading(0, T(5), 1.0, 22.0), E.Reading(3000, T(5), 1.0, 22.0), 3.0)
        self.assertEqual(steps, 0)
        m2 = E.Model("up", T(5) + 0.3, 0.0, 1e-9)  # tau tiny: the prediction is T_ss = T(5) + 0.3
        self.assertEqual(E.rounded_error_steps(m2, E.Reading(0, T(5), 1.0, 22.0), E.Reading(3000, T(5), 1.0, 22.0), 3.0), 1)
        self.assertEqual(E.rounded_error_steps(m2, E.Reading(0, T(5), 1.0, 22.0), E.Reading(3000, T(7), 1.0, 22.0), 3.0), -1)

    def test_variants_present(self):
        self.assertEqual(sorted(self.ev["variants"]), sorted(["hold_last", "v0", "v1", "v0_oracle", "v1_oracle"]))

    def test_the_actual_elapsed_time_is_used_not_an_assumed_3_s(self):
        # pairs k=1 (3400 -> 6000, 2.6 s) and k=2 (6000 -> 9500, 3.5 s); the first reading has no CPU
        rs = [E.Reading(0, T(3), None, 22.0), E.Reading(3400, T(3), 10.0, 22.0), E.Reading(6000, T(4), 10.0, 22.0), E.Reading(9500, T(4), 10.0, 22.0)]
        pairs, _ = E.eligible_pairs(rs, (0, 9500))
        self.assertEqual([round(p.dt_s, 3) for p in pairs], [2.6, 3.5])
        ev = E.evaluate_one_step(pairs, MODELS, [], [], [E.Block("b", 0, "x")])
        errs = [pred(50.0, 0.1, 20.0, rs[1].temp, 10.0, 2.6) - rs[2].temp, pred(50.0, 0.1, 20.0, rs[2].temp, 10.0, 3.5) - rs[3].temp]
        self.assertAlmostEqual(ev["variants"]["v0"]["F0:all"]["raw"]["bias"], sum(errs) / 2, places=9)
        errs_o = [pred(50.0, 0.1, 20.0, rs[1].temp, 10.0, 2.6) - rs[2].temp, pred(50.0, 0.1, 20.0, rs[2].temp, 10.0, 3.5) - rs[3].temp]
        self.assertAlmostEqual(ev["variants"]["v0_oracle"]["F0:all"]["raw"]["bias"], sum(errs_o) / 2, places=9)


class TestBlocks(unittest.TestCase):
    def test_assignment_and_minimum_size(self):
        # two blocks of 12 readings, a third of 3; MAE of hold-last in block A is 0, in B it is one step per pair
        idx = [3] * 12 + [3, 4, 3, 4, 3, 4, 3, 4, 3, 4, 3, 4] + [3, 3, 3]
        rs = series(idx, [0.5] * len(idx))
        pairs, _ = E.eligible_pairs(rs, (0, 100_000))
        blocks = [E.Block("A", 0, "idle"), E.Block("B", 12 * 3000, "load"), E.Block("C", 24 * 3000, "tiny")]
        ev = E.evaluate_one_step(pairs, MODELS, [], [], blocks)
        rows = {b["name"]: b for b in ev["blocks"]}
        self.assertEqual([b["name"] for b in ev["blocks"]], ["A", "B", "C"])           # all listed
        # HAND: readings 0-11 idx 3 (12 pairs, all unchanged: the pair k=11 ends on reading 12 = idx 3), readings 12-23 alternate 3,4 (12 pairs,
        # every one a one-step change, the last ends on reading 24 = idx 3), readings 24-26 idx 3 (pairs k=24, 25)
        self.assertEqual((rows["A"]["n"], rows["B"]["n"], rows["C"]["n"]), (12, 12, 2))  # pair k belongs to the block that holds t_k
        self.assertEqual([rows[x]["counted"] for x in "ABC"], [True, True, False])
        self.assertAlmostEqual(rows["A"]["mae"]["hold_last"], 0.0, places=12)
        self.assertAlmostEqual(rows["B"]["mae"]["hold_last"], STEP, places=9)
        self.assertEqual(rows["A"]["load"], "idle")

    def test_a_block_of_exactly_five_pairs_is_counted_and_four_is_not(self):
        rs = series([3] * 10, [0.5] * 10)
        pairs, _ = E.eligible_pairs(rs, (0, 27_000))
        ev = E.evaluate_one_step(pairs, MODELS, [], [], [E.Block("A", 0, "x"), E.Block("B", 5 * 3000, "y")])
        self.assertEqual([(b["name"], b["n"], b["counted"]) for b in ev["blocks"]], [("A", 5, True), ("B", 4, False)])

    def test_count_lower_equal_higher_uses_nine_decimals(self):
        blocks = [{"name": "a", "n": 9, "counted": True, "mae": {"hold_last": 0.5, "v0": 0.4}},
                  {"name": "b", "n": 9, "counted": True, "mae": {"hold_last": 0.5, "v0": 0.5 + 1e-12}},
                  {"name": "c", "n": 9, "counted": True, "mae": {"hold_last": 0.5, "v0": 0.6}},
                  {"name": "d", "n": 2, "counted": False, "mae": {"hold_last": 0.5, "v0": 0.1}}]
        self.assertEqual(E.count_blocks(blocks, "v0"), {"lower": 1, "equal": 1, "higher": 1, "counted": 3, "listed": 4})


class TestHorizons(unittest.TestCase):
    def setUp(self):
        self.idx = [3, 3, 4, 4, 5, 6, 6, 7, 8, 8]
        self.cpu: List[Optional[float]] = [None, 5.0, 20.0, 60.0, 60.0, 30.0, 80.0, 80.0, 10.0, 10.0]
        self.rs = series(self.idx, self.cpu)

    def test_eligible_origins_and_hold_last(self):
        ev = E.evaluate_horizon(self.rs, (0, 27_000), 3, MODELS, [], [])
        # origins k with cpu_k and k+3 inside: k = 1..6 -> 6 pairs
        self.assertEqual(ev["n_pairs"], 6)
        errs = [T(self.idx[k]) - T(self.idx[k + 3]) for k in range(1, 7)]
        h = ev["variants"]["hold_last"]["F0:all"]["raw"]
        self.assertAlmostEqual(h["mae"], sum(abs(e) for e in errs) / 6, places=9)
        self.assertAlmostEqual(h["bias"], sum(errs) / 6, places=9)

    def test_causal_is_cpu_k_held_for_the_whole_horizon_with_the_elapsed_time(self):
        ev = E.evaluate_horizon(self.rs, (0, 27_000), 3, MODELS, [], [])
        errs = []
        for k in range(1, 7):
            a, b = self.rs[k], self.rs[k + 3]
            errs.append(pred(50.0, 0.1, 20.0, a.temp, a.cpu, (b.t_ms - a.t_ms) / 1000.0) - b.temp)
        self.assertAlmostEqual(ev["variants"]["v0"]["F0:all"]["raw"]["bias"], sum(errs) / 6, places=9)

    def test_oracle_steps_through_the_realised_cpu_of_each_interval(self):
        ev = E.evaluate_horizon(self.rs, (0, 27_000), 3, MODELS, [], [])
        errs = []
        for k in range(1, 7):
            t = self.rs[k].temp
            for j in range(k, k + 3):
                t = pred(50.0, 0.1, 20.0, t, self.rs[j + 1].cpu, 3.0)     # cpu_(j+1), the CPU of the interval (t_j, t_(j+1)]
            errs.append(t - self.rs[k + 3].temp)
        self.assertAlmostEqual(ev["variants"]["v0_oracle"]["F0:all"]["raw"]["bias"], sum(errs) / 6, places=9)

    def test_origins_that_cross_a_bad_step_or_the_span_are_not_scored(self):
        rs = list(self.rs)
        rs[5] = E.Reading(rs[5].t_ms + 1000, rs[5].temp, rs[5].cpu, rs[5].mem)     # steps 4->5 is 4.0 s, 5->6 is 2.0 s
        ev = E.evaluate_horizon(rs, (0, 27_000), 3, MODELS, [], [])
        self.assertEqual(ev["n_pairs"], 2)           # k = 1 reaches k+3 = 4 only through steps 1-4 (fine); k=6 uses steps 6-9; k 2,3,4,5 cross steps 4 or 5
        ev2 = E.evaluate_horizon(self.rs, (0, 24_000), 3, MODELS, [], [])
        self.assertEqual(ev2["n_pairs"], 5)          # k + 3 = 9 lies beyond the span

    def test_elapsed_time_is_taken_from_the_stamps_in_both_variants(self):
        ts = [0, 3200, 6100, 9300, 12000, 15400, 18000]
        idx = [3, 3, 4, 4, 5, 5, 6]
        cpu: List[Optional[float]] = [None, 10.0, 30.0, 10.0, 70.0, 10.0, 10.0]
        rs = [E.Reading(t, T(n), c, 22.0) for t, n, c in zip(ts, idx, cpu)]
        ev = E.evaluate_horizon(rs, (0, 18000), 3, MODELS, [], [])
        self.assertEqual(ev["n_pairs"], 3)
        causal = [pred(50.0, 0.1, 20.0, rs[k].temp, rs[k].cpu, (rs[k + 3].t_ms - rs[k].t_ms) / 1000.0) - rs[k + 3].temp for k in (1, 2, 3)]
        self.assertAlmostEqual(ev["variants"]["v0"]["F0:all"]["raw"]["bias"], sum(causal) / 3, places=9)
        oracle = []
        for k in (1, 2, 3):
            t = rs[k].temp
            for j in range(k, k + 3):
                t = pred(50.0, 0.1, 20.0, t, rs[j + 1].cpu, (rs[j + 1].t_ms - rs[j].t_ms) / 1000.0)
            oracle.append(t - rs[k + 3].temp)
        self.assertAlmostEqual(ev["variants"]["v0_oracle"]["F0:all"]["raw"]["bias"], sum(oracle) / 3, places=9)

    def test_strata_are_decided_by_the_state_at_k(self):
        ev = E.evaluate_horizon(self.rs, (0, 27_000), 3, MODELS, [], [])
        v = ev["variants"]["hold_last"]
        # origins k = 1..6 have cpu_k 5, 20, 60, 60, 30, 80
        self.assertEqual([v[s]["n"] for s in ("F1:cpu<=5", "F1:5<cpu<=50", "F1:cpu>50")], [1, 2, 3])
        self.assertIn("F0:all", ev["persistence"])
        self.assertEqual(ev["persistence"]["F0:all"]["n"], 6)
        # changes T(k+3) - T(k) in steps for k = 1..6: idx 3 3 4 4 5 6 6 7 8 8 -> 2, 2, 2, 2, 2, 2
        p = ev["persistence"]["F0:all"]
        self.assertEqual((p["unchanged"], p["up1"], p["up_more"], p["down1"], p["down_more"]), (0, 0, 6, 0, 0))

    def test_closed_form_equals_stepping_with_a_constant_cpu(self):
        rs = series([3] * 8, [None] + [40.0] * 7)
        ev = E.evaluate_horizon(rs, (0, 21_000), 4, MODELS, [], [])
        # constant cpu: causal and oracle must agree to rounding
        a = ev["variants"]["v0"]["F0:all"]["raw"]
        b = ev["variants"]["v0_oracle"]["F0:all"]["raw"]
        self.assertAlmostEqual(a["mae"], b["mae"], places=9)
        self.assertAlmostEqual(a["bias"], b["bias"], places=9)


def metrics_row(n, mae=0.3, bias=0.0, exact=0.5):
    return {"n": n, "raw": {"mae": mae, "rmse": mae, "bias": bias, "within1": 0.9},
            "rounded": {"mae": mae, "rmse": mae, "bias": bias, "within1": 0.9, "exact": exact}}


def make_one_step(h_all, m_all, h_idle, m_idle, h_load, m_load, n_all=200, n_idle=150, n_load=120, bias=0.0, exact_h=0.5, exact_m=0.6,
                  blocks=(10, 7), model="v0"):
    v = {"hold_last": {"F0:all": metrics_row(n_all, h_all, 0.0, exact_h), "F1:cpu<=5": metrics_row(n_idle, h_idle), "F1:cpu>5": metrics_row(n_load, h_load)},
         model: {"F0:all": metrics_row(n_all, m_all, bias, exact_m), "F1:cpu<=5": metrics_row(n_idle, m_idle), "F1:cpu>5": metrics_row(n_load, m_load)}}
    return {"variants": v, "block_counts": {model: {"lower": blocks[1], "equal": 0, "higher": blocks[0] - blocks[1], "counted": blocks[0], "listed": blocks[0]}}}


class TestCriteria(unittest.TestCase):
    def met(self, crit, cid):
        return crit[cid]["met"]

    def base(self, **kw):
        args = dict(h_all=0.40, m_all=0.30, h_idle=0.40, m_idle=0.30, h_load=0.40, m_load=0.30)
        args.update(kw)
        return E.evaluate_criteria("v0", make_one_step(**args))

    def test_all_met(self):
        c = self.base()
        for k in ("K1", "K2", "K3", "K4", "K5", "K6"):
            self.assertTrue(c[k]["met"] and c[k]["evaluable"], k)
        self.assertTrue(E.session_verdict(c))

    def test_k1_boundary_is_one_tenth_of_a_step_below_hold_last(self):
        edge = 0.40 - 0.1 * STEP
        self.assertTrue(self.base(m_all=edge)["K1"]["met"])
        self.assertFalse(self.base(m_all=edge + 1e-6)["K1"]["met"])

    def test_k2_near_idle_not_worse_than_hold_last(self):
        self.assertTrue(self.base(m_idle=0.40)["K2"]["met"])
        self.assertFalse(self.base(m_idle=0.400001)["K2"]["met"])

    def test_k3_under_load_needs_the_tenth_of_a_step(self):
        self.assertTrue(self.base(m_load=0.40 - 0.1 * STEP)["K3"]["met"])
        self.assertFalse(self.base(m_load=0.40 - 0.1 * STEP + 1e-6)["K3"]["met"])

    def test_k4_bias_bound_is_half_a_step_either_sign(self):
        self.assertTrue(E.evaluate_criteria("v0", make_one_step(0.4, 0.3, 0.4, 0.3, 0.4, 0.3, bias=0.5 * STEP))["K4"]["met"])
        self.assertTrue(E.evaluate_criteria("v0", make_one_step(0.4, 0.3, 0.4, 0.3, 0.4, 0.3, bias=-0.5 * STEP))["K4"]["met"])
        self.assertFalse(E.evaluate_criteria("v0", make_one_step(0.4, 0.3, 0.4, 0.3, 0.4, 0.3, bias=0.5 * STEP + 1e-6))["K4"]["met"])
        self.assertFalse(E.evaluate_criteria("v0", make_one_step(0.4, 0.3, 0.4, 0.3, 0.4, 0.3, bias=-0.5 * STEP - 1e-6))["K4"]["met"])

    def test_k5_exact_share_gain_is_a_tenth_of_the_misses(self):
        # exact_hold 0.5 -> needs >= 0.5 + 0.1 * 0.5 = 0.55
        self.assertTrue(self.base(exact_m=0.55)["K5"]["met"])
        self.assertFalse(self.base(exact_m=0.55 - 1e-6)["K5"]["met"])
        self.assertTrue(self.base(exact_h=0.4, exact_m=0.46)["K5"]["met"])         # 0.4 + 0.06
        self.assertFalse(self.base(exact_h=0.4, exact_m=0.459)["K5"]["met"])

    def test_k6_two_thirds_of_the_blocks_rounded_up(self):
        self.assertTrue(E.evaluate_criteria("v0", make_one_step(.4, .3, .4, .3, .4, .3, blocks=(10, 7)))["K6"]["met"])     # ceil(20/3) = 7
        self.assertFalse(E.evaluate_criteria("v0", make_one_step(.4, .3, .4, .3, .4, .3, blocks=(10, 6)))["K6"]["met"])
        self.assertTrue(E.evaluate_criteria("v0", make_one_step(.4, .3, .4, .3, .4, .3, blocks=(11, 8)))["K6"]["met"])     # ceil(22/3) = 8
        self.assertFalse(E.evaluate_criteria("v0", make_one_step(.4, .3, .4, .3, .4, .3, blocks=(11, 7)))["K6"]["met"])

    def test_not_evaluable_counts_as_not_met(self):
        c = self.base(n_all=99)
        for k in ("K1", "K4", "K5"):
            self.assertFalse(c[k]["evaluable"])
            self.assertFalse(c[k]["met"])
        self.assertTrue(self.base(n_all=100)["K1"]["evaluable"])
        c = self.base(n_idle=99)
        self.assertFalse(c["K2"]["evaluable"] or c["K2"]["met"])
        c = self.base(n_load=99)
        self.assertFalse(c["K3"]["evaluable"] or c["K3"]["met"])
        c = E.evaluate_criteria("v0", make_one_step(.4, .3, .4, .3, .4, .3, blocks=(9, 9)))
        self.assertFalse(c["K6"]["evaluable"] or c["K6"]["met"])
        self.assertFalse(E.session_verdict(c))

    def test_empty_stratum_is_not_evaluable_not_an_error(self):
        one = make_one_step(.4, .3, .4, .3, .4, .3)
        one["variants"]["hold_last"]["F1:cpu>5"] = metrics_row(0, None)
        one["variants"]["v0"]["F1:cpu>5"] = {"n": 0, "raw": {"mae": None, "rmse": None, "bias": None, "within1": None},
                                             "rounded": {"mae": None, "rmse": None, "bias": None, "within1": None, "exact": None}}
        c = E.evaluate_criteria("v0", one)
        self.assertFalse(c["K3"]["evaluable"])
        self.assertFalse(c["K3"]["met"])

    def test_outcome_rule(self):
        good = {k: {"met": True, "evaluable": True} for k in ("K1", "K2", "K3", "K4", "K5", "K6")}
        bad = dict(good)
        bad["K2"] = {"met": False, "evaluable": True}
        crit = {"run1": {"v0": good, "v1": bad}, "monday": {"v0": good, "v1": good}, "saturday": {"v0": good, "v1": good}}
        out = E.overall_outcome(crit)
        self.assertTrue(out["models"]["v0"]["satisfactory"])
        self.assertFalse(out["models"]["v1"]["satisfactory"])
        self.assertEqual(out["twin_one_step"], "SATISFACTORY")
        crit["saturday"]["v0"] = bad
        out = E.overall_outcome(crit)
        self.assertFalse(out["models"]["v0"]["satisfactory"])
        self.assertEqual(out["twin_one_step"], "NOT SATISFACTORY")


class TestSensitivity(unittest.TestCase):
    def test_all_pairs_with_cpu_k_any_dt_anywhere_in_the_file(self):
        # times 0, 3000, 6000, 11000 (a 5 s step), 14000; idx 3 3 3 5 5; cpu none .5 .5 .5 .5
        rs = [E.Reading(0, T(3), None, 22.0), E.Reading(3000, T(3), 0.5, 22.0), E.Reading(6000, T(3), 0.5, 22.0),
              E.Reading(11000, T(5), 0.5, 22.0), E.Reading(14000, T(5), 0.5, 22.0)]
        s = E.sensitivity_all_pairs(rs, MODELS)
        self.assertEqual(s["n_pairs"], 3)                                   # k = 1, 2, 3; none for k = 0 (no cpu_k) or k = 4 (no next reading)
        self.assertEqual(s["variants"]["hold_last"]["F0:all"]["n"], 3)
        errs = [T(3) - T(3), T(3) - T(5), T(5) - T(5)]
        self.assertAlmostEqual(s["variants"]["hold_last"]["F0:all"]["raw"]["mae"], sum(abs(e) for e in errs) / 3, places=9)
        # the model uses the actual 5 s elapsed time of the middle pair
        e1 = pred(50.0, 0.1, 20.0, T(3), 0.5, 3.0) - T(3)
        e2 = pred(50.0, 0.1, 20.0, T(3), 0.5, 5.0) - T(5)
        e3 = pred(50.0, 0.1, 20.0, T(5), 0.5, 3.0) - T(5)
        self.assertAlmostEqual(s["variants"]["v0"]["F0:all"]["raw"]["bias"], (e1 + e2 + e3) / 3, places=9)
        self.assertEqual(s["persistence"]["F0:all"]["n"], 3)


class TestInventory(unittest.TestCase):
    def test_hand_counts(self):
        rs = series(HAND_IDX, HAND_CPU)
        inv = E.inventory(rs, HAND_SPAN, [8000, 20_000], [3000], [E.Block("b0", 0, "x"), E.Block("b1", 9000, "y")])
        self.assertEqual(inv, {
            "readings_temp": 6, "readings_cpu": 5, "eligible_pairs": 4, "unscored_in_span": 1,
            "cpu_bands": [2, 0, 2], "t_bands": [4, 0, 0, 0], "prev": [1, 2, 1], "instants_all": 2, "instants_cpu": 1,
            "first60_all": 2, "first60_cpu": 4, "f5": [2, 0], "blocks": 0, "persistence": [1, 1, 0, 1, 1]})

    def test_blocks_counted_only_with_five_pairs(self):
        idx = [3] * 14
        rs = series(idx, [0.5] * 14)
        inv = E.inventory(rs, (0, 40_000), [], [], [E.Block("A", 0, "x"), E.Block("B", 6 * 3000, "y")])
        self.assertEqual(inv["blocks"], 2)           # 6 and 7 pairs

    def test_mismatch_is_refused_and_names_the_difference(self):
        rs = series(HAND_IDX, HAND_CPU)
        inv = E.inventory(rs, HAND_SPAN, [8000, 20_000], [3000], [E.Block("b0", 0, "x")])
        E.check_inventory("hand", inv, dict(inv))
        wrong = dict(inv)
        wrong["eligible_pairs"] = 5
        with self.assertRaises(E.ReaderCheckError) as cm:
            E.check_inventory("hand", inv, wrong)
        self.assertIn("eligible_pairs", str(cm.exception))

    def test_registered_expectations_are_those_of_the_design_note(self):
        self.assertEqual(E.EXPECTED["run1"]["eligible_pairs"], 660)
        self.assertEqual(E.EXPECTED["monday"]["eligible_pairs"], 1240)
        self.assertEqual(E.EXPECTED["saturday"]["eligible_pairs"], 2597)
        self.assertEqual(E.EXPECTED["saturday"]["cpu_bands"], [1991, 606, 0])
        self.assertEqual(E.EXPECTED["run1"]["t_bands"], [110, 399, 146, 5])
        self.assertEqual(E.EXPECTED["monday"]["persistence"], [596, 238, 225, 90, 91])
        self.assertEqual(E.EXPECTED["saturday"]["f5"], [1924, 67])
        self.assertEqual(E.EXPECTED["run1"]["first60_all"], 419)
        self.assertEqual((E.EXPECTED["run1"]["blocks"], E.EXPECTED["monday"]["blocks"], E.EXPECTED["saturday"]["blocks"]), (29, 15, 11))
        for s in ("run1", "monday", "saturday"):
            self.assertEqual(sum(E.EXPECTED[s]["persistence"]), E.EXPECTED[s]["eligible_pairs"])
            self.assertEqual(sum(E.EXPECTED[s]["cpu_bands"]), E.EXPECTED[s]["eligible_pairs"])
            self.assertEqual(sum(E.EXPECTED[s]["t_bands"]), E.EXPECTED[s]["eligible_pairs"])
            self.assertEqual(sum(E.EXPECTED[s]["prev"]), E.EXPECTED[s]["eligible_pairs"])
            self.assertEqual(sum(E.EXPECTED[s]["f5"]), sum(E.EXPECTED[s]["cpu_bands"][:1]))


class TestRegisteredConstants(unittest.TestCase):
    def test_constants_of_the_design_note(self):
        self.assertEqual(E.STEP_C, 0.538)
        self.assertEqual(E.LATTICE_ANCHOR_C, 46.160)
        self.assertEqual(E.HORIZONS, (5, 20, 100))
        self.assertEqual((E.DT_MIN_MS, E.DT_MAX_MS), (2500, 3500))
        self.assertEqual(E.MERGE_GAP_MS, 2000)
        self.assertEqual(E.FIRST_WINDOW_MS, 60_000)
        self.assertEqual(E.MIN_BLOCK_PAIRS, 5)
        self.assertEqual(E.MIN_EVIDENCE, 100)
        self.assertEqual(E.MIN_BLOCKS, 10)
        self.assertEqual(E.COOLING_T_C, 52.0)

    def test_pins_cover_every_input(self):
        self.assertEqual(sorted(E.PINS), sorted(["design_note", "v0", "v1", "run1_receiver", "run1_phases", "monday_receiver", "monday_phases",
                                                  "saturday_logger", "saturday_events"]))
        self.assertEqual(E.PINS["v0"], "d0e9890dd93e8a3d2a839e17349589bbef30bcc663d4d2534639e54578f200ce")
        self.assertEqual(E.PINS["v1"], "fbda9d6900f70b35b11ab4720ae02eaf6f55b13ce82ada4f9dda27a161cfd7bd")
        self.assertEqual(E.PINS["saturday_logger"], "6da284e448cafc9f72de671da4eae698102736a797b2af90b535c831f8bd842d")
        self.assertEqual(E.PINS["saturday_events"], "7019462b3def2584166fd0d0b681a8c73956a6032e1c58ee399c5ea5d756d184")
        for v in E.PINS.values():
            self.assertRegex(v, r"^[0-9a-f]{64}$")

    def test_the_pinned_design_note_is_the_committed_one(self):
        # the committed note, with CRLF replaced by LF, is the one the tool pins
        self.assertEqual(B.sha256_lf(ROOT / "notes" / "PI_NEXT_VALUE_EVAL_DESIGN_2026-11-20.md"), E.PINS["design_note"])


# ---------------------------------------------------------------------------------------------------------------------------
# End to end on a synthetic world
# ---------------------------------------------------------------------------------------------------------------------------
def synth_rows(n: int, seed: int, cpu_levels: List[float], t0: int, bias_up: bool = True) -> List[Tuple[int, float, Optional[float], float]]:
    rng = random.Random(seed)
    idx, t, out = 12, t0, []
    for i in range(n):
        cpu = cpu_levels[(i // 30) % len(cpu_levels)]
        mv = rng.choice([-1, 0, 0, 1])
        if bias_up and cpu > 50 and rng.random() < 0.5:
            mv = 1
        idx = min(59, max(0, idx + mv))
        out.append((t, T(idx), None if i == 0 else cpu, 22.0 + (i % 3) * 0.1))
        t += 3000 + rng.choice([-80, 0, 0, 120])
    return out


def write_jsonl(path: Path, records: List[Dict[str, Any]]) -> None:
    path.write_text("".join(json.dumps(r, separators=(",", ":")) + "\n" for r in records), encoding="utf-8", newline="\n")


class World:
    """A synthetic root (model files, design note) and runs folder with the six files, plus the pins and the registered counts of it."""

    V0 = {"model_id": "v0", "a": 51.0, "b": 0.2, "tau_s": 20.0}
    V1 = {"fits": {"C1": {"params": {"tau": 60, "a": 50.5, "b": 0.25}}}}

    def __init__(self, base: Path):
        self.root = base / "root"
        self.runs = base / "runs"
        (self.root / "notes").mkdir(parents=True)
        self.runs.mkdir()
        (self.root / "notes" / "PI_MODEL_V0_FROZEN_2026-11-08.json").write_text(json.dumps(self.V0), encoding="utf-8")
        (self.root / "notes" / "PI_MODEL_V1_CANDIDATE_2026-11-14.json").write_text(json.dumps(self.V1), encoding="utf-8")
        (self.root / "notes" / "PI_NEXT_VALUE_EVAL_DESIGN_2026-11-20.md").write_text("synthetic design note\n", encoding="utf-8")
        self.rows: Dict[str, List[Tuple[int, float, Optional[float], float]]] = {}
        # run 1: 4 phases of 30 readings, start 2 readings in
        r1 = synth_rows(130, 1, [0.3, 60.0, 0.3, 90.0], T0_MS)
        self.rows["run1"] = r1
        starts = [r1[2 + 30 * j][0] for j in range(4)]
        kinds = [("idle_start", "idle", 0), ("cpu60", "cpu", 60), ("rest", "idle", 0), ("cpu90", "cpu", 90)]
        write_jsonl(self.runs / "receiver_20261030T051323Z.jsonl", receiver_records(r1))
        write_jsonl(self.runs / "stimulus_pred1.jsonl", phase_records([(k[0], k[1], k[2], None, s) for k, s in zip(kinds, starts)], end=r1[-1][0]))
        self.spans = {"run1": (starts[0], r1[-1][0])}
        # monday: 4 phases, apps with A3 in the third
        m = synth_rows(130, 2, [0.3, 55.0, 25.0, 0.3], T0_MS + 10_000_000)
        self.rows["monday"] = m
        mstarts = [m[2 + 30 * j][0] for j in range(4)]
        names = [("idle_baseline", []), ("A1_alone", ["A1"]), ("A3_alone", ["A3"]), ("rest_A3", [])]
        evs = [("app_start", "A1", "A1_alone", mstarts[1] + 4), ("app_stop", "A1", "A1_alone", mstarts[2] + 1200),
               ("app_start", "A3", "A3_alone", mstarts[2] + 5), ("app_stop", "A3", "A3_alone", mstarts[3] + 700)]
        write_jsonl(self.runs / "receiver_20261110T030822Z.jsonl", receiver_records(m))
        write_jsonl(self.runs / "apps_session_2.jsonl", phase_records([(n[0], "apps" if n[1] else "idle", 1 if n[1] else 0, n[1], s) for n, s in zip(names, mstarts)],
                                                                       app_events=evs, end=m[-1][0]))
        # saturday: opening + 2 trials (A2 and a control)
        s = synth_rows(130, 3, [0.6, 25.0, 0.6, 0.6], T0_MS + 20_000_000, bias_up=False)
        self.rows["saturday"] = s
        s_start = s[2][0]
        trial_starts = [s[32][0], s[82][0]]
        write_jsonl(self.runs / "thu_logger.jsonl", logger_records(s))
        write_jsonl(self.runs / "thu_events.jsonl", event_records(s_start, [("T01_A2_b1", "A2", trial_starts[0], s[52][0], s[72][0]),
                                                                           ("T02_CTL_b1", None, trial_starts[1], 0, 0)], end=s[-1][0]))
        self.pins = {"design_note": E.sha256_lf(self.root / "notes" / "PI_NEXT_VALUE_EVAL_DESIGN_2026-11-20.md"),
                     "v0": E.sha256_lf(self.root / "notes" / "PI_MODEL_V0_FROZEN_2026-11-08.json"),
                     "v1": E.sha256_lf(self.root / "notes" / "PI_MODEL_V1_CANDIDATE_2026-11-14.json")}
        for key, name in E.RUN_FILES.items():
            self.pins[key] = E.sha256_lf(self.runs / name)

    def expected(self) -> Dict[str, Any]:
        """The registered counts of this synthetic world, taken from the tool's own inventory (the happy path only needs them to agree;
        the inventory itself is checked by hand in TestInventory)."""
        out = {}
        for sess in ("run1", "monday", "saturday"):
            sd = E.load_session(sess, self.runs)
            out[sess] = E.inventory(sd.readings, sd.span, sd.instants_all, sd.instants_cpu, sd.blocks)
        return out


class TestEndToEnd(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.w = World(self.tmp)
        self.out_md = self.tmp / "out" / "r.md"
        self.out_json = self.tmp / "out" / "r.json"
        self.out_md.parent.mkdir()

    def run_tool(self, **kw):
        argv = ["--runs-dir", str(self.w.runs), "--out-md", str(self.out_md), "--out-json", str(self.out_json)]
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            exp = kw["expected"] if "expected" in kw else self.w.expected()
            rc = E.main(argv, root=self.w.root, pins=kw.get("pins", self.w.pins), expected=exp)
        return rc, buf.getvalue()

    def test_runs_and_writes_both_files(self):
        rc, out = self.run_tool()
        self.assertEqual(rc, 0, out)
        report = json.loads(self.out_json.read_text(encoding="utf-8"))
        md = self.out_md.read_text(encoding="utf-8")
        self.assertEqual(report["status"], "EXPLORATORY. NOT VALIDATED.")
        self.assertIn("EXPLORATORY. NOT VALIDATED.", md)
        self.assertEqual(sorted(report["sessions"]), ["monday", "run1", "saturday"])
        self.assertIn(report["outcome"]["twin_one_step"], ("SATISFACTORY", "NOT SATISFACTORY"))

    def test_models_are_read_from_the_pinned_files(self):
        self.run_tool()
        report = json.loads(self.out_json.read_text(encoding="utf-8"))
        self.assertEqual((report["models"]["v0"]["a"], report["models"]["v0"]["b"], report["models"]["v0"]["tau_s"]), (51.0, 0.2, 20.0))
        self.assertEqual((report["models"]["v1"]["a"], report["models"]["v1"]["b"], report["models"]["v1"]["tau_s"]), (50.5, 0.25, 60))

    def test_roles_and_the_no_blind_session_statement(self):
        self.run_tool()
        report = json.loads(self.out_json.read_text(encoding="utf-8"))
        r = report["roles"]
        self.assertEqual((r["run1"]["v0"], r["run1"]["v1"]), ("in-sample", "in-sample"))
        self.assertEqual((r["monday"]["v0"], r["monday"]["v1"]), ("out-of-sample", "in-sample"))
        self.assertEqual((r["saturday"]["v0"], r["saturday"]["v1"]), ("out-of-sample", "out-of-sample"))
        md = self.out_md.read_text(encoding="utf-8")
        self.assertIn("no session is blind", md.lower())
        self.assertIn("uses information not available at prediction time", md)

    def test_one_step_numbers_agree_with_an_independent_computation(self):
        self.run_tool()
        report = json.loads(self.out_json.read_text(encoding="utf-8"))
        for sess, rows in self.w.rows.items():
            lo, hi = self.w_span(sess)
            errs = {"hold_last": [], "v0": [], "v1": []}
            for k in range(len(rows) - 1):
                (t, temp, cpu, _m), (t2, temp2, _c2, _m2) = rows[k], rows[k + 1]
                dt = (t2 - t) / 1000.0
                if cpu is None or t < lo or t2 > hi or not (2.5 <= dt <= 3.5):
                    continue
                errs["hold_last"].append(temp - temp2)
                errs["v0"].append(pred(51.0, 0.2, 20.0, temp, cpu, dt) - temp2)
                errs["v1"].append(pred(50.5, 0.25, 60.0, temp, cpu, dt) - temp2)
            got = report["sessions"][sess]["one_step"]["variants"]
            self.assertEqual(report["sessions"][sess]["one_step"]["n_pairs"], len(errs["v0"]))
            for variant, e in errs.items():
                self.assertAlmostEqual(got[variant]["F0:all"]["raw"]["mae"], sum(abs(x) for x in e) / len(e), places=9, msg=(sess, variant))
                self.assertAlmostEqual(got[variant]["F0:all"]["raw"]["bias"], sum(e) / len(e), places=9, msg=(sess, variant))
                self.assertAlmostEqual(got[variant]["F0:all"]["raw"]["rmse"], math.sqrt(sum(x * x for x in e) / len(e)), places=9)

    def w_span(self, sess):
        if sess == "saturday":
            ev = [json.loads(x) for x in (self.w.runs / "thu_events.jsonl").read_text(encoding="utf-8").splitlines()]
            return ev[0]["t_epoch_ms"], [e for e in ev if e["type"] == "end"][0]["t_epoch_ms"]
        name = {"run1": "stimulus_pred1.jsonl", "monday": "apps_session_2.jsonl"}[sess]
        ev = [json.loads(x) for x in (self.w.runs / name).read_text(encoding="utf-8").splitlines()]
        return [e for e in ev if e["type"] == "phase_start"][0]["t_epoch_ms"], [e for e in ev if e["type"] == "end"][0]["t_epoch_ms"]

    def test_structure_of_the_report(self):
        self.run_tool()
        report = json.loads(self.out_json.read_text(encoding="utf-8"))
        for sess, s in report["sessions"].items():
            self.assertEqual(sorted(s["horizons"]), ["100", "20", "5"])
            self.assertIn("sensitivity_all_pairs", s)
            self.assertIn("unscored", s)
            self.assertEqual(sorted(s["criteria"]), ["v0", "v1"])
            self.assertEqual(sorted(s["criteria"]["v0"]), ["K1", "K2", "K3", "K4", "K5", "K6"])
            self.assertEqual(len(s["one_step"]["blocks"]), s["counts"]["blocks_listed"])
            self.assertEqual(s["one_step"]["persistence"]["F0:all"]["n"], s["one_step"]["n_pairs"])
            for variant in ("hold_last", "v0", "v1", "v0_oracle", "v1_oracle"):
                self.assertIn("F0:all", s["one_step"]["variants"][variant])
        self.assertEqual(report["inputs"]["saturday_logger"]["sha256_lf"], self.w.pins["saturday_logger"])
        self.assertEqual(report["design_note"]["sha256_lf"], self.w.pins["design_note"])

    def test_no_banned_words_in_the_markdown(self):
        self.run_tool()
        md = self.out_md.read_text(encoding="utf-8").replace("EXPLORATORY. NOT VALIDATED.", "")
        low = md.lower()
        for word in ("validated", "proved", "watt", "caused by"):
            self.assertNotIn(word, low)
        self.assertNotRegex(md, r"\bpower\b")

    def test_deterministic(self):
        self.run_tool()
        first = (self.out_md.read_bytes(), self.out_json.read_bytes())
        out2 = self.tmp / "out2"
        out2.mkdir()
        argv = ["--runs-dir", str(self.w.runs), "--out-md", str(out2 / "r.md"), "--out-json", str(out2 / "r.json")]
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(E.main(argv, root=self.w.root, pins=self.w.pins, expected=self.w.expected()), 0)
        self.assertEqual(first[1], (out2 / "r.json").read_bytes())
        self.assertEqual(first[0], (out2 / "r.md").read_bytes())

    def test_reader_check_mismatch_stops_before_any_output(self):
        exp = self.w.expected()
        exp["monday"] = dict(exp["monday"])
        exp["monday"]["eligible_pairs"] += 1
        rc, out = self.run_tool(expected=exp)
        self.assertEqual(rc, 3)
        self.assertIn("eligible_pairs", out)
        self.assertFalse(self.out_md.exists())
        self.assertFalse(self.out_json.exists())

    def test_a_changed_input_is_refused(self):
        for key in list(self.w.pins):
            pins = dict(self.w.pins)
            pins[key] = "0" * 64
            rc, out = self.run_tool(pins=pins)
            self.assertEqual(rc, 3, key)
            self.assertFalse(self.out_md.exists(), key)
            self.assertFalse(self.out_json.exists(), key)

    def test_real_pins_refuse_synthetic_data(self):
        argv = ["--runs-dir", str(self.w.runs), "--out-md", str(self.out_md), "--out-json", str(self.out_json)]
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            rc = E.main(argv, root=self.w.root)
        self.assertEqual(rc, 3)
        self.assertFalse(self.out_md.exists())

    def test_off_lattice_reading_stops_with_a_refusal(self):
        exp = self.w.expected()           # taken from the clean files, before one reading is moved off the lattice
        recs = [json.loads(x) for x in (self.w.runs / "receiver_20261030T051323Z.jsonl").read_text(encoding="utf-8").splitlines()]
        for r in recs:
            if r.get("type") == "sample" and r["seq"] == 50:
                r["measurements"]["cpu_temperature_c"]["value"] = 47.0
        write_jsonl(self.w.runs / "receiver_20261030T051323Z.jsonl", recs)
        pins = dict(self.w.pins)
        pins["run1_receiver"] = E.sha256_lf(self.w.runs / "receiver_20261030T051323Z.jsonl")
        rc, out = self.run_tool(pins=pins, expected=exp)
        self.assertEqual(rc, 3)
        self.assertFalse(self.out_json.exists())
        self.assertFalse(self.out_md.exists())

    def test_inputs_are_hashed_before_and_after(self):
        calls: Dict[str, int] = {}
        real = E.sha256_lf

        def spy(path):
            calls[Path(path).name] = calls.get(Path(path).name, 0) + 1
            return real(path)

        with mock.patch.object(E, "sha256_lf", spy):
            rc, out = self.run_tool()
        self.assertEqual(rc, 0, out)
        for name in list(E.RUN_FILES.values()) + ["PI_MODEL_V0_FROZEN_2026-11-08.json", "PI_MODEL_V1_CANDIDATE_2026-11-14.json",
                                                     "PI_NEXT_VALUE_EVAL_DESIGN_2026-11-20.md"]:
            self.assertGreaterEqual(calls.get(name, 0), 2, name)

    def test_an_input_that_changes_during_the_run_is_refused(self):
        real = E.evaluate_one_step
        target = self.w.runs / "thu_logger.jsonl"

        def evil(*a, **k):
            with open(target, "ab") as h:
                h.write(b"\n")
            return real(*a, **k)

        with mock.patch.object(E, "evaluate_one_step", evil):
            rc, out = self.run_tool()
        self.assertEqual(rc, 3)
        self.assertFalse(self.out_md.exists())          # checked before anything is written
        self.assertFalse(self.out_json.exists())

    def test_only_the_two_outputs_are_opened_for_writing(self):
        real_open = builtins.open
        written: List[str] = []

        def spy(file, mode="r", *a, **k):
            if any(c in mode for c in "wax+"):
                written.append(str(Path(file)))
            return real_open(file, mode, *a, **k)

        with mock.patch.object(builtins, "open", spy), mock.patch.object(Path, "write_text", side_effect=AssertionError("write_text")), \
                mock.patch.object(Path, "write_bytes", side_effect=AssertionError("write_bytes")):
            rc, out = self.run_tool()
        self.assertEqual(rc, 0, out)
        self.assertEqual(sorted(written), sorted([str(self.out_md), str(self.out_json)]))


class TestOutputRefusals(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.w = World(self.tmp)

    def go(self, md, js, **kw):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            rc = E.main(["--runs-dir", str(self.w.runs), "--out-md", str(md), "--out-json", str(js)], root=self.w.root, pins=self.w.pins,
                        expected=self.w.expected())
        return rc, buf.getvalue()

    def test_existing_output_is_never_overwritten(self):
        md = self.tmp / "r.md"
        md.write_text("keep me", encoding="utf-8")
        rc, _ = self.go(md, self.tmp / "r.json")
        self.assertEqual(rc, 2)
        self.assertEqual(md.read_text(encoding="utf-8"), "keep me")
        self.assertFalse((self.tmp / "r.json").exists())

    def test_an_existing_json_stops_the_run_before_the_markdown_is_written(self):
        js = self.tmp / "r.json"
        js.write_text("keep me too", encoding="utf-8")
        rc, _ = self.go(self.tmp / "r.md", js)
        self.assertEqual(rc, 2)
        self.assertFalse((self.tmp / "r.md").exists())
        self.assertEqual(js.read_text(encoding="utf-8"), "keep me too")

    def test_protected_folders_are_refused(self):
        for bad in ("_pi_runs", "_formula"):
            d = self.tmp / bad
            d.mkdir()
            rc, _ = self.go(d / "r.md", self.tmp / "ok.json")
            self.assertEqual(rc, 2, bad)
            self.assertFalse((d / "r.md").exists())
            rc, _ = self.go(self.tmp / "ok.md", d / "r.json")
            self.assertEqual(rc, 2, bad)
            self.assertFalse((self.tmp / "ok.md").exists())

    def test_an_output_that_is_an_input_is_refused(self):
        rc, out = self.go(self.w.runs / "thu_logger.jsonl", self.tmp / "r.json")
        self.assertEqual(rc, 2)
        self.assertIn("an output may not be an input", out)        # named as such, not just as an existing file
        self.assertEqual(E.sha256_lf(self.w.runs / "thu_logger.jsonl"), self.w.pins["saturday_logger"])

    def test_exclusive_create_is_the_last_defence_against_overwriting(self):
        md = self.tmp / "r.md"
        md.write_text("keep me", encoding="utf-8")
        with mock.patch.object(E, "_check_outputs", lambda *a, **k: None):        # as if the file appeared after the check
            rc, out = self.go(md, self.tmp / "r.json")
        self.assertEqual(rc, 2)
        self.assertEqual(md.read_text(encoding="utf-8"), "keep me")
        self.assertFalse((self.tmp / "r.json").exists())

    def test_a_pin_mismatch_stops_before_any_input_is_read(self):
        pins = dict(self.w.pins)
        pins["monday_receiver"] = "0" * 64
        exp = self.w.expected()                      # computed before the readers are made to fail
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf), \
                mock.patch.object(E, "load_session", side_effect=AssertionError("an input was read")), \
                mock.patch.object(E, "read_jsonl", side_effect=AssertionError("an input was read")):
            rc = E.main(["--runs-dir", str(self.w.runs), "--out-md", str(self.tmp / "r.md"), "--out-json", str(self.tmp / "r.json")],
                        root=self.w.root, pins=pins, expected=exp)
        self.assertEqual(rc, 3)

    def test_both_outputs_must_differ(self):
        p = self.tmp / "r.txt"
        rc, _ = self.go(p, p)
        self.assertEqual(rc, 2)

    def test_missing_runs_dir_or_file(self):
        exp = self.w.expected()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            rc = E.main(["--runs-dir", str(self.tmp / "nope"), "--out-md", str(self.tmp / "a.md"), "--out-json", str(self.tmp / "a.json")],
                        root=self.w.root, pins=self.w.pins, expected=exp)
        self.assertEqual(rc, 2)
        self.assertFalse((self.tmp / "a.md").exists())
        (self.w.runs / "thu_events.jsonl").unlink()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            rc = E.main(["--runs-dir", str(self.w.runs), "--out-md", str(self.tmp / "a.md"), "--out-json", str(self.tmp / "a.json")],
                        root=self.w.root, pins=self.w.pins, expected=exp)
        self.assertEqual(rc, 2)
        self.assertFalse((self.tmp / "a.md").exists())


if __name__ == "__main__":
    unittest.main()
