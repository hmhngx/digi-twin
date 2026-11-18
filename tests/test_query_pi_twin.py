"""Tests of scripts/query_pi_twin.py, the "query the Pi twin" tool (application names, sums of profiles, models v0 and v1 C1,
a limit and a horizon; read-only, offline).

Every input is a FIXTURE written by this file (synthetic receiver log, profiles, model files, coverage file). Nothing of
notes/_pi_runs/ is read. Expected numbers are worked out by hand (HAND), from the closed form of the model (MODEL), or by the
frozen ask tool's own functions (CROSS). The tests check the tool against the rules fixed in
notes/PI_TWIN_QUERY_BENCHMARK_DESIGN_2026-11-17.md; they say nothing about the Pi. The class RealFilesTests only reads the
committed model, profile and coverage files (not data).
"""
from __future__ import annotations

import ast
import builtins
import contextlib
import hashlib
import importlib.util
import io
import json
import math
import re
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any, Dict, List, Optional
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "query_pi_twin.py"
ASK_SCRIPT = ROOT / "scripts" / "ask_pi_twin.py"
REAL_V0 = ROOT / "notes" / "PI_MODEL_V0_FROZEN_2026-11-08.json"
REAL_V1 = ROOT / "notes" / "PI_MODEL_V1_CANDIDATE_2026-11-14.json"
REAL_PROFILES = ROOT / "notes" / "PI_APPS_PROFILES_2026-11-09.json"
REAL_COVERAGE = ROOT / "notes" / "PI_QUERY_COVERAGE_2026-11-17.json"


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


Q = _load(SCRIPT, "query_pi_twin_under_test")
ASK = _load(ASK_SCRIPT, "ask_pi_twin_for_query_tests")

NOW = 1_800_000_100_000
PROFILES = {
    "A1": {"cpu_pp": 27.43075, "cpu_sd": 0.17, "mem_pp": 4.735375, "mem_sd": 0.05, "n": 80},
    "A2": {"cpu_pp": 25.131625, "cpu_sd": 0.07, "mem_pp": 10.4505, "mem_sd": 0.02, "n": 80},
    "A3": {"cpu_pp": 0.8935, "cpu_sd": 0.3, "mem_pp": 17.07625, "mem_sd": 0.16, "n": 80},
    "A4": {"cpu_pp": 25.027375, "cpu_sd": 0.07, "mem_pp": -0.276, "mem_sd": 0.12, "n": 80},
    "burn4": {"cpu_pp": 99.79975, "cpu_sd": 0.0, "mem_pp": -0.288625, "mem_sd": 0.01, "n": 100},
}
V0_JSON = {"model_id": "v0", "frozen": True, "a": 50.0, "b": 0.1, "tau_s": 20.0, "d": 0.0}
V1_JSON = {"fits": {"C1": {"usable": True, "degenerate": False, "edge": None, "params": {"tau": 60, "a": 52.0, "b": 0.2},
                            "identifiability": {"not_well_identified": True}}},
           "selection": {"winner": "C1", "adopted": True}}


def coverage_json(v0=(70.908, 90), v1=(77.902, 360), total=905.04296875, reserve=200, stale=9, high=75, step=0.538) -> Dict[str, Any]:
    def n(v):
        return {"value": v, "source": "fixture", "source_sha256": "0" * 64}
    return {"name": "FIXTURE", "format": 1,
            "models": {"v0": {"max_observed_temperature_c": n(v0[0]), "longest_hold_ge_75pct_cpu_s": n(v0[1])},
                       "v1": {"max_observed_temperature_c": n(v1[0]), "longest_hold_ge_75pct_cpu_s": n(v1[1])}},
            "total_ram_mib": n(total), "memory_reserve_mib": n(reserve), "high_cpu_pct": n(high), "stale_after_s": n(stale),
            "sensor_step_c": n(step)}


def sample_line(seq: int, received_ms: int, temp: Optional[float] = 50.0, cpu: Optional[float] = 0.0, mem: Optional[float] = 20.0) -> str:
    meas: Dict[str, Any] = {}
    if mem is not None:
        meas["memory_utilization"] = {"value": mem, "measured_at_ms": received_ms - 900}
    if temp is not None:
        meas["cpu_temperature_c"] = {"value": temp, "measured_at_ms": received_ms - 880}
    if cpu is not None:
        meas["cpu_utilization"] = {"value": cpu, "measured_at_ms": received_ms - 890}
    return json.dumps({"type": "sample", "session_id": "SYNTHETIC0", "seq": seq, "status": "applied", "received_at_ms": received_ms,
                       "measurements": meas}, separators=(",", ":")) + "\n"


class Fixture:
    def __init__(self, tmp: Path):
        self.dir = tmp
        self.v0 = tmp / "v0.json"
        self.v1 = tmp / "v1.json"
        self.profiles = tmp / "profiles.json"
        self.coverage = tmp / "coverage.json"
        self.rx = tmp / "receiver.jsonl"
        for path, obj in ((self.v0, V0_JSON), (self.v1, V1_JSON), (self.profiles, PROFILES), (self.coverage, coverage_json())):
            path.write_text(json.dumps(obj), encoding="utf-8")
        self.rx.write_text(sample_line(0, NOW - 20_000) + sample_line(1, NOW - 3_000, temp=51.0, cpu=2.0, mem=21.0), encoding="utf-8")
        self.pins = {"v0": Q.sha256_lf(self.v0), "v1": Q.sha256_lf(self.v1), "ask_tool": Q.ASK_TOOL_SHA256_LF}

    def args(self, *extra: str, model: str = "v0", with_state: bool = True) -> List[str]:
        base = ["--model", model, "--profiles", str(self.profiles), "--coverage", str(self.coverage),
                "--model-file", str(self.v0 if model == "v0" else self.v1)]
        if with_state:
            base += ["--state-temp", "50", "--state-cpu", "0", "--state-mem", "20"]
        return base + list(extra)


def run(fx: Fixture, *argv: str, now_ms: int = NOW, pins: Optional[Dict[str, str]] = None):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = Q.main(list(argv), now_ms=lambda: now_ms, pins=pins if pins is not None else fx.pins)
    return code, out.getvalue()


def model_v0() -> Any:
    return Q.Model("v0", 50.0, 0.1, 20.0, "frozen model v0")


def model_v1() -> Any:
    return Q.Model("v1", 52.0, 0.2, 60.0, "v1 candidate C1")


def coverage() -> Any:
    tmp = Path(tempfile.mkdtemp())
    path = tmp / "c.json"
    path.write_text(json.dumps(coverage_json()), encoding="utf-8")
    return Q.load_coverage(path)


def answer(names=("A1",), *, temp=50.0, cpu=0.0, mem=20.0, age=0.0, model=None, horizon=300.0, limit=75.0, cov=None,
           extra_cpu=None, extra_mem=None, state_none=False):
    load = Q.build_load(list(names), {k: (v["cpu_pp"], v["mem_pp"]) for k, v in PROFILES.items()}, extra_cpu, extra_mem)
    state = None if state_none else Q.State(temp, cpu, mem, age)
    return Q.compute_answer(load, state, model or model_v0(), cov or coverage(), Q.Question(horizon, limit), now_ms=NOW)


class NameTests(unittest.TestCase):
    PROFS = {k: (v["cpu_pp"], v["mem_pp"]) for k, v in PROFILES.items()}

    def test_normalise_name(self):
        self.assertEqual(Q.normalise_name("  Memory_Holder "), "memory holder")
        self.assertEqual(Q.normalise_name("4-core  Busy-Loop"), "4 core busy loop")

    def test_every_alias_resolves_to_its_label(self):
        table = {"A1": ["A1", "a1", "ffmpeg", "FFmpeg"], "A2": ["A2", "xz", "XZ"],
                 "A3": ["A3", "memory holder", "memory-holder", "memory_holder", "memholder", "dtw_memhold"],
                 "A4": ["A4", "hash loop", "hash-loop", "hashloop", "dtw_hashloop"],
                 "burn4": ["burn4", "BURN4", "4-core busy loop", "4 core busy loop", "four core busy loop", "4core busy loop"]}
        for label, names in table.items():
            for name in names:
                labels, unknown = Q.resolve_names([name], self.PROFS)
                self.assertEqual((labels, unknown), ([label], []), name)

    def test_plus_makes_a_sum_in_order(self):
        self.assertEqual(Q.resolve_names(["ffmpeg+xz+memory holder"], self.PROFS), (["A1", "A2", "A3"], []))
        self.assertEqual(Q.resolve_names(["A1+A2", "hash loop"], self.PROFS), (["A1", "A2", "A4"], []))

    def test_unknown_names_are_listed_not_guessed(self):
        self.assertEqual(Q.resolve_names(["browser"], self.PROFS), ([], ["browser"]))
        self.assertEqual(Q.resolve_names(["ffmpeg", "word processor"], self.PROFS), (["A1"], ["word processor"]))
        self.assertEqual(Q.resolve_names(["grafana"], self.PROFS)[1], ["grafana"])

    def test_alias_without_a_stored_profile_is_unknown(self):
        profs = {k: v for k, v in self.PROFS.items() if k != "A2"}
        self.assertEqual(Q.resolve_names(["xz"], profs), ([], ["xz"]))

    def test_near_miss_names_are_not_matched(self):
        for name in ("ffmpeg2", "a5", "x z", "hash", "burn"):
            self.assertEqual(Q.resolve_names([name], self.PROFS)[0], [], name)

    def test_duplicate_application_is_refused(self):
        for names in (["A1", "ffmpeg"], ["A1+A1"], ["xz", "xz"]):
            with self.assertRaises(Q.InputError):
                Q.resolve_names(names, self.PROFS)

    def test_empty_name_or_empty_part_is_refused(self):
        for names in ([""], ["  "], ["A1+"], ["+A1"], ["A1++A2"]):
            with self.assertRaises(Q.InputError):
                Q.resolve_names(names, self.PROFS)

    def test_benchmark_names_all_resolve(self):
        names = {"ffmpeg": ["A1"], "xz": ["A2"], "memory holder": ["A3"], "hash loop": ["A4"], "4-core busy loop": ["burn4"],
                 "ffmpeg+xz": ["A1", "A2"], "ffmpeg+xz+memory holder": ["A1", "A2", "A3"],
                 "ffmpeg+xz+memory holder+hash loop": ["A1", "A2", "A3", "A4"]}
        for name, labels in names.items():
            self.assertEqual(Q.resolve_names([name], self.PROFS), (labels, []), name)


class LoadTests(unittest.TestCase):
    PROFS = NameTests.PROFS

    def test_sum_of_profiles(self):                                               # HAND
        load = Q.build_load(["A1+A2"], self.PROFS)
        self.assertAlmostEqual(load.cpu_pp, 27.43075 + 25.131625, places=9)
        self.assertAlmostEqual(load.mem_pp, 4.735375 + 10.4505, places=9)
        self.assertEqual(load.labels, ["A1", "A2"])
        self.assertEqual(load.unknown, [])

    def test_explicit_points_are_added(self):
        load = Q.build_load(["A1"], self.PROFS, 10.0, 2.0)
        self.assertAlmostEqual(load.cpu_pp, 37.43075, places=9)
        self.assertAlmostEqual(load.mem_pp, 6.735375, places=9)

    def test_explicit_points_alone_are_a_hypothetical_application(self):
        load = Q.build_load([], self.PROFS, 40.0, 6.0)
        self.assertEqual((load.labels, load.unknown, load.cpu_pp, load.mem_pp), ([], [], 40.0, 6.0))
        self.assertIn("hypothetical", load.text)

    def test_unknown_name_gives_no_numbers(self):
        load = Q.build_load(["A1", "browser"], self.PROFS)
        self.assertEqual(load.unknown, ["browser"])
        self.assertIsNone(load.cpu_pp)
        self.assertIsNone(load.mem_pp)

    def test_zero_application(self):
        load = Q.build_load([], self.PROFS, 0.0, 0.0)
        self.assertEqual((load.cpu_pp, load.mem_pp), (0.0, 0.0))


class FilesTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.fx = Fixture(Path(self._tmp.name))

    def test_load_profiles(self):
        profs = Q.load_profiles(self.fx.profiles)
        self.assertEqual(profs["A1"], (27.43075, 4.735375))
        self.assertEqual(sorted(profs), ["A1", "A2", "A3", "A4", "burn4"])

    def test_profiles_bad_entry_refused(self):
        bad = {"A1": {"cpu_pp": "x", "mem_pp": 1.0}}
        self.fx.profiles.write_text(json.dumps(bad), encoding="utf-8")
        with self.assertRaises(Q.InputError):
            Q.load_profiles(self.fx.profiles)
        self.fx.profiles.write_text("[1]", encoding="utf-8")
        with self.assertRaises(Q.InputError):
            Q.load_profiles(self.fx.profiles)

    def test_load_model_v0(self):
        m = Q.load_model("v0", self.fx.v0, self.fx.pins["v0"])
        self.assertEqual((m.key, m.a, m.b, m.tau), ("v0", 50.0, 0.1, 20.0))
        self.assertAlmostEqual(m.level_100, 60.0, places=9)

    def test_load_model_v1_takes_c1_params(self):
        m = Q.load_model("v1", self.fx.v1, self.fx.pins["v1"])
        self.assertEqual((m.key, m.a, m.b, m.tau), ("v1", 52.0, 0.2, 60.0))
        self.assertAlmostEqual(m.level_100, 72.0, places=9)

    def test_model_hash_mismatch_is_a_pin_error(self):
        with self.assertRaises(Q.PinError):
            Q.load_model("v0", self.fx.v0, "0" * 64)

    def test_model_hash_ignores_crlf(self):
        raw = self.fx.v0.read_bytes()
        crlf = self.fx.dir / "v0_crlf.json"
        crlf.write_bytes(raw.replace(b"\n", b"\r\n") + b"")
        self.assertEqual(Q.sha256_lf(crlf), Q.sha256_lf(self.fx.v0))

    def test_v0_must_be_frozen_v0_without_memory_term(self):
        for patch in ({"model_id": "v9"}, {"frozen": False}, {"d": 0.5}, {"tau_s": 0}, {"a": "x"}, {"b": float("nan")}):
            obj = dict(V0_JSON, **patch)
            path = self.fx.dir / "bad_v0.json"
            path.write_text(json.dumps(obj), encoding="utf-8")
            with self.assertRaises(Q.InputError, msg=str(patch)):
                Q.load_model("v0", path, Q.sha256_lf(path))

    def test_v1_must_be_the_adopted_c1(self):
        for mut in (lambda o: o["selection"].update(winner="C2"), lambda o: o["selection"].update(adopted=False),
                    lambda o: o["fits"]["C1"].update(usable=False), lambda o: o["fits"]["C1"]["params"].pop("b"),
                    lambda o: o["fits"]["C1"]["params"].update(tau=0), lambda o: o["fits"].pop("C1")):
            obj = json.loads(json.dumps(V1_JSON))
            mut(obj)
            path = self.fx.dir / "bad_v1.json"
            path.write_text(json.dumps(obj), encoding="utf-8")
            with self.assertRaises(Q.InputError):
                Q.load_model("v1", path, Q.sha256_lf(path))

    def test_load_coverage(self):
        cov = Q.load_coverage(self.fx.coverage)
        self.assertEqual(cov.ranges["v0"], Q.RangeInfo(70.908, 90.0))
        self.assertEqual(cov.ranges["v1"], Q.RangeInfo(77.902, 360.0))
        self.assertEqual((cov.total_mib, cov.reserve_mib, cov.stale_after_s, cov.high_cpu_pct, cov.sensor_step_c),
                         (905.04296875, 200.0, 9.0, 75.0, 0.538))

    def test_coverage_missing_or_bad_numbers_refused(self):
        for mut in (lambda o: o["models"].pop("v1"), lambda o: o.pop("total_ram_mib"),
                    lambda o: o["models"]["v0"]["max_observed_temperature_c"].update(value="x"),
                    lambda o: o["models"]["v0"]["longest_hold_ge_75pct_cpu_s"].update(value=-1),
                    lambda o: o["stale_after_s"].update(value=0), lambda o: o["total_ram_mib"].update(value=0)):
            obj = coverage_json()
            mut(obj)
            self.fx.coverage.write_text(json.dumps(obj), encoding="utf-8")
            with self.assertRaises(Q.InputError):
                Q.load_coverage(self.fx.coverage)


class PredictionTests(unittest.TestCase):
    def test_temperature_closed_form(self):                                        # HAND: T_ss = 55, T(20) = 55 - 5/e
        self.assertAlmostEqual(Q.predict_temperature(model_v0(), 50.0, 50.0, 20.0), 55.0 - 5.0 / math.e, places=9)
        self.assertAlmostEqual(Q.predict_temperature(model_v0(), 50.0, 50.0, 0.0), 50.0, places=12)
        self.assertAlmostEqual(Q.predict_temperature(model_v0(), 50.0, 50.0, 300.0), 55.0 - 5.0 * math.exp(-15.0), places=9)

    def test_v1_uses_its_own_time_constant(self):                                   # HAND: T_ss = 52 + 0.2*10 = 54, tau 60
        self.assertAlmostEqual(Q.predict_temperature(model_v1(), 50.0, 10.0, 60.0), 54.0 - 4.0 / math.e, places=9)

    def test_future_cpu_is_capped_at_100_and_floored_at_0(self):
        ans = answer(["burn4"], cpu=50.0)                                          # 50 + 99.8 -> 100
        self.assertEqual(ans["prediction"]["cpu_future_pct"], 100.0)
        ans = answer([], cpu=2.0, extra_cpu=-5.0, extra_mem=0.0)
        self.assertEqual(ans["prediction"]["cpu_future_pct"], 0.0)

    def test_maximum_is_the_start_when_cooling(self):
        ans = answer(["A3"], temp=60.0)                                            # T_ss about 50.09 < 60: falls
        self.assertEqual(ans["prediction"]["predicted_max_c"], 60.0)
        self.assertLess(ans["prediction"]["predicted_end_c"], 60.0)

    def test_maximum_is_the_horizon_end_when_warming(self):
        ans = answer(["A1"], temp=50.0, horizon=300.0)
        p = ans["prediction"]
        self.assertEqual(p["predicted_max_c"], p["predicted_end_c"])
        self.assertGreater(p["predicted_end_c"], 50.0)

    def test_trajectory_points(self):
        ans = answer(["A1"], horizon=100.0)
        self.assertEqual([t for t, _ in ans["prediction"]["trajectory"]], [0.0, 30.0, 60.0, 100.0])
        ans = answer(["A1"], horizon=300.0)
        self.assertEqual([t for t, _ in ans["prediction"]["trajectory"]], [0.0, 30.0, 60.0, 120.0, 240.0, 300.0])
        ans = answer(["A1"], horizon=30.0)
        self.assertEqual([t for t, _ in ans["prediction"]["trajectory"]], [0.0, 30.0])

    def test_matches_the_frozen_ask_tool_for_v0(self):                              # CROSS
        ask_model = ASK.Model(50.0, 0.1, 20.0)
        ask_cov = ASK.Coverage(70.908, 90.0, {"coverage_file": "x"})
        cases = [(50.0, 0.0, 20.0, 27.43075, 4.735375, 300.0, 75.0), (71.0, 3.0, 22.0, 5.0, 1.0, 120.0, 80.0),
                 (60.0, 10.0, 70.0, 80.0, 10.0, 300.0, 75.0), (50.0, 0.0, 20.0, 80.0, 0.0, 60.0, 52.0),
                 (65.0, 5.0, 30.0, 95.0, 50.0, 90.0, 70.0), (52.0, 0.5, 23.0, 0.9, 17.0, 60.0, 52.5)]
        cov = coverage()
        for temp, cpu, mem, cpu_pp, mem_pp, horizon, limit in cases:
            ours = Q.compute_answer(Q.build_load([], {}, cpu_pp, mem_pp), Q.State(temp, cpu, mem, 0.0), model_v0(), cov,
                                    Q.Question(horizon, limit), now_ms=NOW)
            state = ASK.State(1, NOW, temp, NOW, cpu, mem, True)
            theirs = ASK.compute_answer(state, NOW, ask_model, ask_cov, ASK.Question("x", cpu_pp, mem_pp, horizon, limit, 905.04296875, 9.0))
            self.assertEqual(ours["temperature_verdict"], theirs["temperature_verdict"], str(cases))
            self.assertEqual(ours["reasons"], theirs["reasons"])
            self.assertEqual(ours["memory_verdict"], theirs["memory_verdict"])
            self.assertAlmostEqual(ours["prediction"]["predicted_max_c"], theirs["prediction"]["predicted_max_c"], places=12)
            self.assertAlmostEqual(ours["prediction"]["mem_future_pct"], theirs["prediction"]["mem_future_pct"], places=12)


class VerdictTests(unittest.TestCase):
    def test_hot_when_predicted_maximum_reaches_the_limit(self):
        ans = answer(["A1"], limit=52.0)                                          # T_ss = 50 + 2.743075 = 52.743075
        self.assertEqual(ans["temperature_verdict"], Q.V_HOT)
        self.assertEqual(ans["reasons"], [])

    def test_boundary_is_hot(self):
        ans = answer([], extra_cpu=50.0, extra_mem=0.0, horizon=2000.0, limit=55.0 - 5.0 * math.exp(-100.0))
        self.assertEqual(ans["temperature_verdict"], Q.V_HOT)

    def test_not_hot_just_below_the_limit(self):
        ans = answer(["A1"], limit=52.9)
        self.assertEqual(ans["temperature_verdict"], Q.V_OK)

    def test_hot_comes_before_the_range_rules(self):
        ans = answer([], temp=71.0, extra_cpu=0.0, extra_mem=0.0, limit=70.0)
        self.assertEqual(ans["temperature_verdict"], Q.V_HOT)

    def test_start_above_the_range_cannot_tell(self):
        ans = answer([], temp=71.0, extra_cpu=0.0, extra_mem=0.0, limit=80.0)
        self.assertEqual((ans["temperature_verdict"], ans["reasons"]), (Q.V_CANNOT, [Q.R_RANGE]))

    def test_start_exactly_at_the_range_maximum_is_inside(self):
        ans = answer([], temp=70.908, extra_cpu=0.0, extra_mem=0.0, limit=80.0)
        self.assertEqual(ans["temperature_verdict"], Q.V_OK)

    def test_predicted_maximum_above_the_range_cannot_tell(self):
        cov = Q.load_coverage(_write(coverage_json(v0=(52.0, 90))))
        ans = answer(["A1"], limit=60.0, cov=cov)                                  # predicted 52.743 > 52.0
        self.assertEqual((ans["temperature_verdict"], ans["reasons"]), (Q.V_CANNOT, [Q.R_RANGE]))

    def test_long_hold_at_high_cpu_cannot_tell(self):
        ans = answer([], extra_cpu=80.0, extra_mem=0.0, horizon=300.0)
        self.assertEqual((ans["temperature_verdict"], ans["reasons"]), (Q.V_CANNOT, [Q.R_HOLD]))

    def test_hold_boundary_is_inside(self):
        ans = answer([], extra_cpu=80.0, extra_mem=0.0, horizon=90.0)
        self.assertEqual(ans["temperature_verdict"], Q.V_OK)

    def test_high_cpu_threshold_boundary(self):
        self.assertEqual(answer([], extra_cpu=75.0, extra_mem=0.0, horizon=300.0)["reasons"], [Q.R_HOLD])
        self.assertEqual(answer([], extra_cpu=74.99, extra_mem=0.0, horizon=300.0)["reasons"], [])

    def test_both_reasons_are_listed(self):
        ans = answer([], temp=71.0, extra_cpu=80.0, extra_mem=0.0, limit=90.0)
        self.assertEqual(ans["reasons"], [Q.R_RANGE, Q.R_HOLD])

    def test_each_model_uses_its_own_range(self):
        kwargs = dict(extra_cpu=80.0, extra_mem=0.0, horizon=300.0, limit=90.0)
        self.assertEqual(answer([], model=model_v0(), **kwargs)["reasons"], [Q.R_HOLD])           # v0 hold 90 s
        self.assertEqual(answer([], model=model_v1(), **kwargs)["reasons"], [])                    # v1 hold 360 s
        kwargs["horizon"] = 400.0
        self.assertEqual(answer([], model=model_v1(), **kwargs)["reasons"], [Q.R_HOLD])
        self.assertEqual(answer([], model=model_v1(), temp=75.0, extra_cpu=0.0, extra_mem=0.0, limit=90.0)["reasons"], [])
        self.assertEqual(answer([], model=model_v0(), temp=75.0, extra_cpu=0.0, extra_mem=0.0, limit=90.0)["reasons"], [Q.R_RANGE])

    def test_the_75_default_cannot_predict_overheating_for_v0_at_full_cpu(self):
        m = Q.Model("v0", 52.843074666732754, 0.16035806613933715, 20.0, "frozen model v0")
        ans = answer(["burn4"], temp=55.844, cpu=0.2, model=m, horizon=120.0, limit=75.0)
        self.assertNotEqual(ans["temperature_verdict"], Q.V_HOT)
        self.assertAlmostEqual(m.level_100, 68.87888128066646, places=9)

    def test_plateau_note(self):
        ans = answer(["A1"], limit=75.0)                                          # level at 100 % is 60 C, limit above it
        self.assertTrue(any("cannot predict overheating" in n for n in ans["notes"]))
        ans = answer(["A1"], limit=55.0)
        self.assertFalse(any("cannot predict overheating" in n for n in ans["notes"]))
        ans = answer(["A1"], temp=80.0, limit=75.0)                                # already above the limit: no such note
        self.assertFalse(any("cannot predict overheating" in n for n in ans["notes"]))


class MemoryTests(unittest.TestCase):
    def test_memory_limit(self):                                                  # HAND: 100 - 200/905.04296875*100
        self.assertAlmostEqual(Q.memory_limit_pct(905.04296875, 200.0), 77.90160170226724, places=9)

    def test_boundary_fits_and_just_above_does_not(self):                        # HAND: total 1000, reserve 200 -> limit 80.0
        cov = Q.load_coverage(_write(coverage_json(total=1000.0)))
        self.assertEqual(Q.memory_limit_pct(1000.0, 200.0), 80.0)
        ok = answer([], mem=20.0, extra_cpu=0.0, extra_mem=60.0, cov=cov)
        self.assertEqual(ok["memory_verdict"], Q.V_FITS)
        bad = answer([], mem=20.0, extra_cpu=0.0, extra_mem=60.01, cov=cov)
        self.assertEqual(bad["memory_verdict"], Q.V_NOFIT)

    def test_memory_line_is_independent_of_the_temperature_line(self):
        hot_fits = answer([], extra_cpu=60.0, extra_mem=1.0, limit=51.0)
        self.assertEqual((hot_fits["temperature_verdict"], hot_fits["memory_verdict"]), (Q.V_HOT, Q.V_FITS))
        cool_nofit = answer([], extra_cpu=0.0, extra_mem=70.0, limit=75.0)
        self.assertEqual((cool_nofit["temperature_verdict"], cool_nofit["memory_verdict"]), (Q.V_OK, Q.V_NOFIT))

    def test_memory_does_not_enter_the_temperature(self):
        a = answer([], extra_cpu=20.0, extra_mem=0.0)
        b = answer([], extra_cpu=20.0, extra_mem=50.0)
        self.assertEqual(a["prediction"]["predicted_max_c"], b["prediction"]["predicted_max_c"])

    def test_future_memory_is_background_plus_profile(self):
        ans = answer(["A1+A3"], mem=23.583)
        self.assertAlmostEqual(ans["prediction"]["mem_future_pct"], 23.583 + 4.735375 + 17.07625, places=9)

    def test_negative_memory_profile_is_kept(self):
        ans = answer(["A4"], mem=23.0)
        self.assertAlmostEqual(ans["prediction"]["mem_future_pct"], 23.0 - 0.276, places=9)


def _write(obj: Any) -> Path:
    path = Path(tempfile.mkdtemp()) / "x.json"
    path.write_text(json.dumps(obj), encoding="utf-8")
    return path


class StatusTests(unittest.TestCase):
    def test_ok(self):
        self.assertEqual(answer(["A1"])["status"], "ok")

    def test_no_profile_gives_no_numbers_and_no_verdicts(self):
        ans = answer(["browser"])
        self.assertEqual(ans["status"], "no_profile")
        self.assertEqual(ans["verdict"], Q.V_NO_PROFILE)
        self.assertIsNone(ans["prediction"])
        self.assertIsNone(ans["temperature_verdict"])
        self.assertIsNone(ans["memory_verdict"])
        self.assertEqual(ans["reasons"], [])

    def test_no_profile_wins_over_missing_state(self):
        self.assertEqual(answer(["browser"], state_none=True)["status"], "no_profile")

    def test_partly_unknown_is_no_profile_for_the_whole(self):
        ans = answer(["A1", "word processor"])
        self.assertEqual(ans["status"], "no_profile")
        self.assertIsNone(ans["prediction"])
        self.assertEqual(ans["question"]["unknown"], ["word processor"])

    def test_no_profile_text_has_the_line_and_no_numbers_of_a_prediction(self):
        text = Q.render_answer(answer(["browser"]))
        self.assertIn(Q.V_NO_PROFILE, text)
        self.assertIn("browser", text)
        for banned in ("Predicted", "MEMORY:", "TEMPERATURE:", "OVERHEATING", "FITS", "CANNOT TELL"):
            self.assertNotIn(banned, text)

    def test_stale_boundary(self):
        self.assertEqual(answer(["A1"], age=9.0)["status"], "ok")
        stale = answer(["A1"], age=9.001)
        self.assertEqual(stale["status"], "stale")
        self.assertIsNone(stale["temperature_verdict"])
        self.assertIsNone(stale["memory_verdict"])
        self.assertIsNone(stale["prediction"])

    def test_unknown_age_is_not_stale(self):
        self.assertEqual(answer(["A1"], age=None)["status"], "ok")

    def test_future_state(self):
        self.assertEqual(answer(["A1"], age=-0.5)["status"], "future")

    def test_incomplete_state(self):
        self.assertEqual(answer(["A1"], cpu=None)["status"], "incomplete")
        self.assertEqual(answer(["A1"], mem=None)["status"], "incomplete")

    def test_no_state(self):
        self.assertEqual(answer(["A1"], state_none=True)["status"], "no_sample")

    def test_status_line_on_every_answer_and_every_render(self):
        cases = [answer(["A1"]), answer(["browser"]), answer(["A1"], age=99.0), answer(["A1"], age=-1.0), answer(["A1"], cpu=None),
                 answer(["A1"], state_none=True), answer(["A1"], model=model_v1())]
        for ans in cases:
            self.assertEqual(ans["status_line"], Q.STATUS_LINE)
            text = Q.render_answer(ans)
            self.assertIn("EXPLORATORY. NOT VALIDATED.", text)

    def test_forbidden_words_never_appear(self):
        for ans in (answer(["A1"]), answer(["browser"]), answer(["A1"], age=99.0), answer(["A1"], model=model_v1()),
                    answer([], extra_cpu=80.0, extra_mem=70.0, temp=71.0, limit=90.0)):
            text = Q.render_answer(ans) + json.dumps(ans)
            self.assertNotRegex(text.lower().replace("not validated", ""), r"\bvalidated\b|\bpower\b|watt")

    def test_model_line_names_the_model(self):
        self.assertIn("v0", Q.render_answer(answer(["A1"], model=model_v0())).lower())
        text = Q.render_answer(answer(["A1"], model=model_v1()))
        self.assertIn("C1", text)
        self.assertIn("memory effect not identified", text)

    def test_render_ok_has_the_two_lines_separately(self):
        text = Q.render_answer(answer(["A1+A2"], mem=23.583))
        self.assertIn("MEMORY: " + Q.V_FITS, text)
        self.assertIn("TEMPERATURE: ", text)
        self.assertLess(text.index("MEMORY:"), text.index("TEMPERATURE:"))
        self.assertIn("constant", text)

    def test_render_is_deterministic(self):
        self.assertEqual(Q.render_answer(answer(["A1"])), Q.render_answer(answer(["A1"])))


class CommandLineTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.fx = Fixture(Path(self._tmp.name))

    def test_named_app_with_explicit_state(self):
        code, out = run(self.fx, *self.fx.args("--app", "ffmpeg", "--limit", "52", "--horizon", "300"))
        self.assertEqual(code, 0, out)
        self.assertIn(Q.V_HOT, out)
        self.assertIn("EXPLORATORY. NOT VALIDATED.", out)

    def test_two_apps_are_summed(self):
        code, out = run(self.fx, *self.fx.args("--app", "ffmpeg", "--app", "xz"))
        self.assertEqual(code, 0)
        self.assertIn("A1+A2", out)
        self.assertIn("%.2f" % (20.0 + 4.735375 + 10.4505), out)

    def test_v1_model(self):
        code, out = run(self.fx, *self.fx.args("--app", "A1", model="v1"))
        self.assertEqual(code, 0, out)
        self.assertIn("C1", out)

    def test_unknown_app_is_no_profile_exit_0(self):
        code, out = run(self.fx, *self.fx.args("--app", "browser"))
        self.assertEqual(code, 0)
        self.assertIn(Q.V_NO_PROFILE, out)
        self.assertNotIn("Predicted", out)

    def test_hypothetical_app(self):
        code, out = run(self.fx, *self.fx.args("--app-cpu-pp", "40", "--app-mem-pp", "6"))
        self.assertEqual(code, 0, out)
        self.assertIn("hypothetical", out)

    def test_hypothetical_needs_both_points(self):
        for extra in (["--app-cpu-pp", "40"], ["--app-mem-pp", "6"]):
            code, out = run(self.fx, *self.fx.args(*extra))
            self.assertEqual(code, 2, out)

    def test_needs_an_application(self):
        code, out = run(self.fx, *self.fx.args())
        self.assertEqual(code, 2)
        self.assertIn("input error", out)

    def test_duplicate_application_exit_2(self):
        code, out = run(self.fx, *self.fx.args("--app", "A1", "--app", "ffmpeg"))
        self.assertEqual(code, 2, out)

    def test_state_needs_exactly_one_source(self):
        code, _ = run(self.fx, *self.fx.args("--app", "A1", with_state=False))
        self.assertEqual(code, 2)
        code, _ = run(self.fx, *self.fx.args("--app", "A1", "--receiver-log", str(self.fx.rx)))
        self.assertEqual(code, 2)

    def test_partial_explicit_state_refused(self):
        argv = ["--model", "v0", "--profiles", str(self.fx.profiles), "--coverage", str(self.fx.coverage), "--model-file", str(self.fx.v0),
                "--app", "A1", "--state-temp", "50", "--state-cpu", "0"]
        code, _ = run(self.fx, *argv)
        self.assertEqual(code, 2)

    def test_live_receiver_log_fresh_and_stale(self):
        base = self.fx.args("--app", "A1", with_state=False) + ["--receiver-log", str(self.fx.rx)]
        code, out = run(self.fx, *base)
        self.assertEqual(code, 0, out)
        self.assertIn("51.000", out)                               # the newest sample, 3 s old
        code, out = run(self.fx, *base, now_ms=NOW + 30_000)
        self.assertEqual(code, 0)
        self.assertIn("STATE IS STALE", out)
        self.assertNotIn("MEMORY:", out)

    def test_explicit_state_age_makes_it_stale(self):
        code, out = run(self.fx, *self.fx.args("--app", "A1", "--state-age-s", "12"))
        self.assertEqual(code, 0)
        self.assertIn("STATE IS STALE", out)

    def test_stale_after_option(self):
        code, out = run(self.fx, *self.fx.args("--app", "A1", "--state-age-s", "5", "--stale-after", "4"))
        self.assertIn("STATE IS STALE", out)
        code, out = run(self.fx, *self.fx.args("--app", "A1", "--state-age-s", "5", "--stale-after", "6"))
        self.assertNotIn("STATE IS STALE", out)

    def test_model_pin_mismatch_exit_3(self):
        code, out = run(self.fx, *self.fx.args("--app", "A1"), pins=dict(self.fx.pins, v0="0" * 64))
        self.assertEqual(code, 3)
        self.assertIn("STOP", out)
        self.assertNotIn("Predicted", out)

    def test_ask_tool_pin_mismatch_exit_3(self):
        code, _ = run(self.fx, *self.fx.args("--app", "A1"), pins=dict(self.fx.pins, ask_tool="0" * 64))
        self.assertEqual(code, 3)

    def test_bad_numbers_exit_2(self):
        for extra in (["--horizon", "0"], ["--horizon", "-5"], ["--horizon", "nan"], ["--limit", "inf"], ["--limit", "x"],
                      ["--total-mib", "0"], ["--stale-after", "0"]):
            with contextlib.redirect_stderr(io.StringIO()):
                try:
                    code, _ = run(self.fx, *self.fx.args("--app", "A1", *extra))
                except SystemExit as exc:
                    code = exc.code
            self.assertEqual(code, 2, extra)

    def test_unknown_model_refused(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            run(self.fx, *self.fx.args("--app", "A1")[:1], "v9")

    def test_total_mib_override(self):
        code, out = run(self.fx, *self.fx.args("--app", "A1", "--total-mib", "500"))
        self.assertEqual(code, 0)
        self.assertIn("500", out)

    def test_answer_log_appends_and_never_rewrites(self):
        log = self.fx.dir / "answers.jsonl"
        run(self.fx, *self.fx.args("--app", "A1", "--answer-log", str(log)))
        first = log.read_bytes()
        run(self.fx, *self.fx.args("--app", "A2", "--answer-log", str(log)))
        second = log.read_bytes()
        self.assertTrue(second.startswith(first))
        lines = second.decode("utf-8").splitlines()
        self.assertEqual(len(lines), 2)
        self.assertEqual(json.loads(lines[0])["question"]["apps"], ["A1"])
        self.assertEqual(json.loads(lines[1])["question"]["apps"], ["A2"])
        self.assertEqual(json.loads(lines[0])["status_line"], Q.STATUS_LINE)

    def test_answer_log_also_records_no_profile(self):
        log = self.fx.dir / "answers.jsonl"
        run(self.fx, *self.fx.args("--app", "browser", "--answer-log", str(log)))
        rec = json.loads(log.read_text(encoding="utf-8").splitlines()[0])
        self.assertEqual(rec["verdict"], Q.V_NO_PROFILE)

    def test_answer_log_refused_places(self):
        protected = self.fx.dir / "_pi_runs"
        protected.mkdir()
        for target in (protected / "a.jsonl", self.fx.profiles, self.fx.v0, self.fx.coverage, self.fx.dir / "nodir" / "a.jsonl"):
            code, out = run(self.fx, *self.fx.args("--app", "A1", "--answer-log", str(target)))
            self.assertEqual(code, 2, target)
            self.assertIn("--answer-log", out)
        self.assertEqual(json.loads(self.fx.profiles.read_text(encoding="utf-8"))["A1"]["cpu_pp"], 27.43075)

    def test_inputs_are_opened_read_only(self):
        modes: List[Any] = []
        real_open = builtins.open

        def spy(file, mode="r", *a, **k):
            modes.append((Path(str(file)).name, mode))
            return real_open(file, mode, *a, **k)

        with mock.patch.object(builtins, "open", spy):
            run(self.fx, *self.fx.args("--app", "A1", with_state=False), "--receiver-log", str(self.fx.rx))
        inputs = {"v0.json", "profiles.json", "coverage.json", "receiver.jsonl"}
        seen = [(n, m) for n, m in modes if n in inputs]
        self.assertTrue({n for n, _ in seen} >= inputs, seen)
        for name, mode in seen:
            self.assertFalse(set(mode) & set("wxa+"), (name, mode))

    def test_receiver_log_is_not_modified(self):
        before = self.fx.rx.read_bytes()
        run(self.fx, *self.fx.args("--app", "A1", with_state=False), "--receiver-log", str(self.fx.rx))
        self.assertEqual(self.fx.rx.read_bytes(), before)

    def test_output_has_no_forbidden_words(self):
        for argv in (["--app", "A1"], ["--app", "browser"], ["--app", "A1", "--state-age-s", "50"]):
            code, out = run(self.fx, *self.fx.args(*argv))
            self.assertNotRegex(out.lower().replace("not validated", ""), r"\bvalidated\b|\bpower\b|watt")


class SourceTests(unittest.TestCase):
    SRC = SCRIPT.read_text(encoding="utf-8")

    def test_no_network_or_subprocess_imports(self):
        tree = ast.parse(self.SRC)
        banned = {"socket", "subprocess", "requests", "urllib", "http", "ssl", "ftplib", "smtplib", "telnetlib", "asyncio", "multiprocessing"}
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    self.assertNotIn(alias.name.split(".")[0], banned)
            elif isinstance(node, ast.ImportFrom):
                self.assertNotIn((node.module or "").split(".")[0], banned)

    def test_only_append_mode_writes(self):
        for match in re.finditer(r"open\([^)]*\)", self.SRC):
            call = match.group(0)
            modes = re.findall(r"[\"']([rwxabt+]{1,3})[\"']", call)
            for mode in modes:
                self.assertFalse(set(mode) & set("wx+"), call)

    def test_no_forbidden_words_in_the_source(self):
        # The one allowed use is the plain statement that no power is measured (it is in the module text, not in any output).
        text = self.SRC.replace("No power is measured on a Pi 3 B+", "")
        self.assertIsNone(re.search(r"\bpower\b|watt", text, re.I))
        self.assertEqual(self.SRC.count("No power is measured on a Pi 3 B+"), 1)

    def test_does_not_import_the_twin_package(self):
        for node in ast.walk(ast.parse(self.SRC)):
            if isinstance(node, ast.Import):
                self.assertFalse(any(a.name.split(".")[0] == "twin" for a in node.names))
            elif isinstance(node, ast.ImportFrom):
                self.assertNotEqual((node.module or "").split(".")[0], "twin")

    def test_ask_tool_is_pinned(self):
        self.assertRegex(self.SRC, r"ASK_TOOL_SHA256_LF = \"fa08ffd4[0-9a-f]{56}\"")


class RealFilesTests(unittest.TestCase):
    """Reads only the committed model, profile and coverage files (not data)."""

    def test_real_models_load_with_their_pins(self):
        v0 = Q.load_model("v0", REAL_V0, Q.PINNED_SHA256_LF["v0"])
        self.assertAlmostEqual(v0.a, 52.843074666732754, places=12)
        self.assertAlmostEqual(v0.b, 0.16035806613933715, places=12)
        self.assertEqual(v0.tau, 20.0)
        self.assertAlmostEqual(v0.level_100, 68.87888128066646, places=9)
        v1 = Q.load_model("v1", REAL_V1, Q.PINNED_SHA256_LF["v1"])
        self.assertAlmostEqual(v1.a, 52.15912398828632, places=12)
        self.assertAlmostEqual(v1.b, 0.22606361010509693, places=12)
        self.assertEqual(v1.tau, 60.0)
        self.assertAlmostEqual(v1.level_100, 74.76548499879601, places=9)

    def test_real_profiles(self):
        profs = Q.load_profiles(REAL_PROFILES)
        self.assertEqual(sorted(profs), ["A1", "A2", "A3", "A4", "burn4"])
        self.assertEqual(profs["A2"], (25.131625, 10.450500000000002))
        self.assertEqual(profs["burn4"][0], 99.79975)

    def test_real_coverage_numbers_and_sources(self):
        cov = Q.load_coverage(REAL_COVERAGE)
        self.assertEqual(cov.ranges["v0"], Q.RangeInfo(70.908, 90.0))
        self.assertEqual(cov.ranges["v1"], Q.RangeInfo(77.902, 360.0))
        self.assertEqual((cov.total_mib, cov.reserve_mib, cov.stale_after_s, cov.high_cpu_pct, cov.sensor_step_c),
                         (905.04296875, 200.0, 9.0, 75.0, 0.538))

    def test_real_coverage_source_hashes_match_the_files(self):
        obj = json.loads(REAL_COVERAGE.read_text(encoding="utf-8"))
        files = {"notes/PI_ASK_COVERAGE_2026-11-08.json": ROOT / "notes" / "PI_ASK_COVERAGE_2026-11-08.json",
                 "notes/PI_APPS_COVERAGE_EXTRA_2026-11-09.json": ROOT / "notes" / "PI_APPS_COVERAGE_EXTRA_2026-11-09.json",
                 "scripts/ask_pi_twin.py": ASK_SCRIPT, "twin/config.py": ROOT / "twin" / "config.py"}

        def entries(o):
            if isinstance(o, dict):
                if "source_sha256" in o:
                    yield o
                for v in o.values():
                    yield from entries(v)

        checked = 0
        for entry in entries(obj):
            first = entry["source"].split(",")[0]
            self.assertIn(first, files, entry["source"])
            self.assertEqual(Q.sha256_lf(files[first]), entry["source_sha256"], entry["source"])
            checked += 1
        self.assertGreaterEqual(checked, 9)

    def test_real_coverage_values_equal_their_sources(self):
        ask_cov = json.loads((ROOT / "notes" / "PI_ASK_COVERAGE_2026-11-08.json").read_text(encoding="utf-8"))
        extra = json.loads((ROOT / "notes" / "PI_APPS_COVERAGE_EXTRA_2026-11-09.json").read_text(encoding="utf-8"))
        cov = json.loads(REAL_COVERAGE.read_text(encoding="utf-8"))
        v0, v1 = cov["models"]["v0"], cov["models"]["v1"]
        self.assertEqual(v0["max_observed_temperature_c"]["value"], ask_cov["max_observed_temperature_c"]["value"])
        self.assertEqual(v0["longest_hold_ge_75pct_cpu_s"]["value"], ask_cov["longest_hold_ge_75pct_cpu_s"]["value"])
        self.assertEqual(v1["max_observed_temperature_c"]["value"], extra["max_observed_temperature_c"])
        self.assertEqual(v1["longest_hold_ge_75pct_cpu_s"]["value"], extra["longest_hold_ge_75pct_s"])
        self.assertEqual(cov["total_ram_mib"]["value"], ask_cov["pi_total_ram_reference"]["mib"])
        self.assertEqual(cov["sensor_step_c"]["value"], ask_cov["sensor_step_c"]["value"])
        self.assertEqual(cov["memory_reserve_mib"]["value"], ASK.MEM_RESERVE_MIB)
        self.assertEqual(cov["high_cpu_pct"]["value"], ASK.HIGH_CPU_PCT)
        self.assertEqual(cov["stale_after_s"]["value"], ASK.DEFAULT_STALE_AFTER_S)

    def test_real_coverage_has_no_extra_numbers_beyond_the_sources(self):
        obj = json.loads(REAL_COVERAGE.read_text(encoding="utf-8"))
        self.assertEqual(sorted(obj["models"]), ["v0", "v1"])
        self.assertEqual(sorted(k for k in obj if k not in ("name", "created", "status", "format", "source_sha256_kind", "models")),
                         ["high_cpu_pct", "memory_reserve_mib", "sensor_step_c", "stale_after_s", "total_ram_mib"])

    def test_benchmark_names_resolve_against_the_real_profiles(self):
        profs = Q.load_profiles(REAL_PROFILES)
        for name in ("ffmpeg", "xz", "memory holder", "hash loop", "4-core busy loop", "ffmpeg+xz",
                     "ffmpeg+xz+memory holder", "ffmpeg+xz+memory holder+hash loop"):
            labels, unknown = Q.resolve_names([name], profs)
            self.assertEqual(unknown, [], name)
            self.assertTrue(labels, name)
        for name in ("browser", "word processor", "grafana"):
            self.assertEqual(Q.resolve_names([name], profs)[0], [], name)

    def test_real_files_are_not_changed_by_loading(self):
        paths = [REAL_V0, REAL_V1, REAL_PROFILES, REAL_COVERAGE]
        before = [hashlib.sha256(p.read_bytes()).hexdigest() for p in paths]
        Q.load_model("v0", REAL_V0, Q.PINNED_SHA256_LF["v0"])
        Q.load_model("v1", REAL_V1, Q.PINNED_SHA256_LF["v1"])
        Q.load_profiles(REAL_PROFILES)
        Q.load_coverage(REAL_COVERAGE)
        self.assertEqual(before, [hashlib.sha256(p.read_bytes()).hexdigest() for p in paths])


if __name__ == "__main__":
    unittest.main()
