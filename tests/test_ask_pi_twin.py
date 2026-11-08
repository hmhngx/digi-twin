"""Tests of scripts/ask_pi_twin.py, the "ask the Pi" question tool (frozen model v0, read-only, offline).

Every input is a FIXTURE written by this file: a synthetic receiver log (marked SYNTHETIC wherever it is shown), a profiles
file, a model JSON. Nothing of notes/_pi_runs/ is needed (one test reads the run-1 stimulus log if it is present, to
re-derive a number of the coverage file, and skips otherwise). Expected numbers are worked out by hand (HAND), from the closed
form of the model (MODEL), or by the fit tool's own what-if function (CROSS). The tests check the tool against its own
pre-registered rules; they say nothing about the Pi.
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
SCRIPT = ROOT / "scripts" / "ask_pi_twin.py"
FROZEN_JSON = ROOT / "notes" / "PI_MODEL_V0_FROZEN_2026-11-08.json"
COVERAGE = ROOT / "notes" / "PI_ASK_COVERAGE_2026-11-08.json"
SCORER = ROOT / "scripts" / "score_pi_apps_session.py"
FIT = ROOT / "scripts" / "fit_pi_thermal_formula.py"
CONFIG = ROOT / "twin" / "config.py"
STIMULUS_RUN1 = ROOT / "notes" / "_pi_runs" / "stimulus_pred1.jsonl"


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


A = _load(SCRIPT, "ask_pi_twin_under_test")
FROZEN = json.loads(FROZEN_JSON.read_text(encoding="utf-8"))
V0 = A.Model(FROZEN["a"], FROZEN["b"], FROZEN["tau_s"])
NOW = 1_800_000_100_000
COV = A.Coverage(70.908, 90.0, {"coverage_file": "x"})


def sample_line(seq: int, received_ms: int, temp: Optional[float] = 52.616, cpu: Optional[float] = 3.1, mem: Optional[float] = 22.4,
                ntp: Any = True, extra: Optional[Dict[str, Any]] = None) -> str:
    meas: Dict[str, Any] = {}
    if mem is not None:
        meas["memory_utilization"] = {"value": mem, "measured_at_ms": received_ms - 900}
    if temp is not None:
        meas["cpu_temperature_c"] = {"value": temp, "measured_at_ms": received_ms - 880}
    if cpu is not None:
        meas["cpu_utilization"] = {"value": cpu, "measured_at_ms": received_ms - 890}
    rec: Dict[str, Any] = {"type": "sample", "session_id": "synthetic", "seq": seq, "status": "applied", "missed": 0,
                           "sent_at_ms": received_ms - 800, "received_at_ms": received_ms, "ditto": "ok", "ntp_synchronized": ntp,
                           "measurements": meas, "rejected_features": []}
    rec.update(extra or {})
    return json.dumps(rec, separators=(",", ":"))


def write_log(path: Path, lines: List[str], tail: str = "\n") -> Path:
    with open(path, "wb") as fh:
        fh.write(("\n".join(lines) + tail).encode("utf-8"))
    return path


def make_question(**kw: Any):
    base = dict(label="A1", app_cpu_pp=10.0, app_mem_pp=1.0, horizon_s=300.0, threshold_c=75.0, total_mib=905.0, stale_after_s=9.0)
    base.update(kw)
    return A.Question(**base)


def make_state(temp=52.616, cpu=3.1, mem=22.4, age_s=2.4, ntp=True, seq=123):
    return A.State(seq, NOW - int(round(age_s * 1000)), temp, NOW - int(round(age_s * 1000)) - 880, cpu, mem, ntp)


def run_main(argv: List[str], **kw: Any):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = A.main(argv, now_ms=kw.pop("now_ms", lambda: NOW), **kw)
    return code, buf.getvalue()


class TmpCase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)

    def profiles(self, **entries: Any) -> Path:
        data = entries or {"A1": {"cpu_pp": 10.0, "cpu_sd": 0.4, "mem_pp": 1.0, "mem_sd": 0.2, "n": 30},
                           "Heavy": {"cpu_pp": 75.0, "cpu_sd": 1.0, "mem_pp": 6.0, "mem_sd": 0.2, "n": 30}}
        path = self.tmp / "profiles.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        return path

    def log(self, **kw: Any) -> Path:
        return write_log(self.tmp / "rx.jsonl", [sample_line(122, NOW - 5400, 52.0), sample_line(123, NOW - 2400, **kw)])

    def argv(self, log: Path, *extra: str, profiles: bool = True, total: str = "905") -> List[str]:
        base = ["--model", str(FROZEN_JSON), "--receiver-log", str(log), "--total-mib", total]
        if profiles:
            base += ["--profiles", str(self.profiles()), "--app", "A1"]
        return base + list(extra)


# ----------------------------------------------------------------------------------------------------------------------
class ConstantsAndCoverageTests(unittest.TestCase):
    def test_preregistered_constants(self) -> None:
        self.assertEqual((A.DEFAULT_THRESHOLD_C, A.DEFAULT_HORIZON_S, A.MEM_RESERVE_MIB, A.HIGH_CPU_PCT), (75.0, 300.0, 200.0, 75.0))
        self.assertEqual(A.TRAJECTORY_POINTS_S, (0, 30, 60, 120, 240, 300))
        self.assertEqual(A.SENSOR_STEP_C, 0.538)
        self.assertEqual(A.PLATEAU_AT_100_C, 68.88)

    def test_verdict_strings_are_exact(self) -> None:
        self.assertEqual(A.V_FITS, "FITS IN MEMORY")
        self.assertEqual(A.V_NOFIT, "MAY NOT FIT IN MEMORY (would leave less than 200 MiB)")
        self.assertEqual(A.V_HOT, "OVERHEATING PREDICTED")
        self.assertEqual(A.V_CANNOT, "CANNOT TELL")
        self.assertEqual(A.V_OK, "NO OVERHEATING PREDICTED (inside the range of the data)")
        self.assertEqual(A.R_RANGE, "outside the range of the data")
        self.assertEqual(A.R_HOLD, "longer than any hold seen at this load")

    def test_default_stale_after_is_the_repos_failure_tolerance_default(self) -> None:
        text = CONFIG.read_text(encoding="utf-8")
        m = re.search(r'^FAILURE_TOLERANCE_SEC\s*=\s*float\(os\.getenv\("FAILURE_TOLERANCE_SEC",\s*"([0-9.]+)"\)\)', text, re.MULTILINE)
        self.assertIsNotNone(m)                       # (only the match is inspected; the file is not printed)
        self.assertEqual(A.DEFAULT_STALE_AFTER_S, float(m.group(1)))

    def test_frozen_hash_constant_matches_the_file_and_the_scorer(self) -> None:
        self.assertEqual(A.sha256_file(FROZEN_JSON), A.FROZEN_MODEL_SHA256)
        scorer = re.search(r'^FROZEN_MODEL_SHA256 = "([0-9a-f]{64})"', SCORER.read_text(encoding="utf-8"), re.MULTILINE)
        self.assertEqual(scorer.group(1), A.FROZEN_MODEL_SHA256)

    def test_coverage_file_values_and_their_sources(self) -> None:
        cov = json.loads(COVERAGE.read_text(encoding="utf-8"))
        self.assertEqual(cov["max_observed_temperature_c"]["value"], FROZEN["envelope"]["temperature_c"]["max"])
        self.assertEqual(cov["max_observed_temperature_c"]["value"], 70.908)
        self.assertEqual(cov["longest_hold_ge_75pct_cpu_s"]["value"], FROZEN["envelope"]["hold_length_s"])
        self.assertEqual(cov["longest_hold_ge_75pct_cpu_s"]["value"], 90)
        self.assertEqual(cov["cpu_level_pct"], A.HIGH_CPU_PCT)
        self.assertEqual(cov["max_observed_temperature_c"]["frozen_json_sha256"], A.FROZEN_MODEL_SHA256)
        self.assertEqual(cov["sensor_step_c"]["value"], A.SENSOR_STEP_C)
        self.assertEqual(cov["pi_total_ram_reference"]["memtotal_kib"] / 1024.0, cov["pi_total_ram_reference"]["mib"])
        loaded = A.load_coverage(COVERAGE)
        self.assertEqual((loaded.max_temp_c, loaded.longest_high_hold_s), (70.908, 90.0))

    def test_the_90_s_hold_is_rederived_from_the_run1_stimulus_log_when_present(self) -> None:
        cov = json.loads(COVERAGE.read_text(encoding="utf-8"))["longest_hold_ge_75pct_cpu_s"]
        if not STIMULUS_RUN1.exists() or A.sha256_file(STIMULUS_RUN1) != cov["source_sha256"]:
            self.skipTest("the run-1 stimulus log (git-ignored) is not present here or is not the hashed one")
        starts: Dict[str, Dict[str, Any]] = {}
        planned, wall = [], []
        for line in STIMULUS_RUN1.read_text(encoding="utf-8").splitlines():
            rec = json.loads(line)
            if rec["type"] == "phase_start":
                starts[rec["name"]] = rec
            elif rec["type"] == "phase_end" and starts[rec["name"]]["kind"] == "cpu" and starts[rec["name"]]["level"] >= 75:
                planned.append(starts[rec["name"]]["duration_s"])
                wall.append((rec["t_epoch_ms"] - starts[rec["name"]]["t_epoch_ms"]) / 1000.0)
        self.assertEqual(sorted(cov["phases"]), sorted(n for n in starts if starts[n]["kind"] == "cpu" and starts[n]["level"] >= 75))
        self.assertEqual(max(planned), cov["value"])
        self.assertAlmostEqual(max(wall), max(cov["wall_seconds_phase_start_to_phase_end"].values()), places=3)

    def test_coverage_extra_can_only_widen(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            extra = Path(d) / "extra.json"
            extra.write_text(json.dumps({"max_observed_temperature_c": 75.5, "longest_hold_ge_75pct_s": 360}), encoding="utf-8")
            wide = A.load_coverage(COVERAGE, extra)
            self.assertEqual((wide.max_temp_c, wide.longest_high_hold_s), (75.5, 360.0))
            extra.write_text(json.dumps({"max_observed_temperature_c": 60.0, "longest_hold_ge_75pct_s": 10}), encoding="utf-8")
            narrow = A.load_coverage(COVERAGE, extra)
            self.assertEqual((narrow.max_temp_c, narrow.longest_high_hold_s), (70.908, 90.0))
            extra.write_text(json.dumps({"max_observed_temperature_c": "hot"}), encoding="utf-8")
            with self.assertRaises(A.InputError):
                A.load_coverage(COVERAGE, extra)
            extra.write_text("[1]", encoding="utf-8")
            with self.assertRaises(A.InputError):
                A.load_coverage(COVERAGE, extra)

    def test_bad_coverage_files(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            bad = Path(d) / "c.json"
            for body in ("{}", '{"max_observed_temperature_c": {"value": "x"}, "longest_hold_ge_75pct_cpu_s": {"value": 1}}',
                         '{"max_observed_temperature_c": {"value": 70}, "longest_hold_ge_75pct_cpu_s": {"value": -1}}', "not json"):
                bad.write_text(body, encoding="utf-8")
                with self.assertRaises(A.InputError, msg=body):
                    A.load_coverage(bad)


# ----------------------------------------------------------------------------------------------------------------------
class NewestSampleTests(TmpCase):
    def test_the_last_sample_with_a_temperature_is_chosen(self) -> None:
        path = write_log(self.tmp / "l.jsonl", [sample_line(1, NOW - 9000, 50.0), sample_line(2, NOW - 6000, 51.0), sample_line(3, NOW - 3000, 52.5)])
        state, info = A.newest_sample(path)
        self.assertEqual((state.seq, state.temp_c, state.received_at_ms), (3, 52.5, NOW - 3000))
        self.assertEqual((state.cpu_pct, state.mem_pct, state.ntp_synchronized), (3.1, 22.4, True))
        self.assertEqual(info["unparseable_lines_skipped"], 0)

    def test_a_half_written_last_line_is_skipped(self) -> None:
        good = sample_line(2, NOW - 3000, 52.5)
        cut = sample_line(3, NOW - 100, 53.0)[:70]
        path = write_log(self.tmp / "l.jsonl", [sample_line(1, NOW - 6000, 51.0), good, cut], tail="")
        state, info = A.newest_sample(path)
        self.assertEqual((state.seq, state.temp_c), (2, 52.5))
        self.assertEqual(info["unparseable_lines_skipped"], 1)

    def test_a_complete_last_line_without_a_newline_is_used(self) -> None:
        path = write_log(self.tmp / "l.jsonl", [sample_line(1, NOW - 6000, 51.0), sample_line(2, NOW - 3000, 52.5)], tail="")
        self.assertEqual(A.newest_sample(path)[0].seq, 2)

    def test_newer_records_without_a_temperature_are_passed_over(self) -> None:
        lines = [sample_line(1, NOW - 9000, 50.0), sample_line(2, NOW - 6000, None), sample_line(3, NOW - 3000, None, cpu=None),
                 json.dumps({"type": "probe_served", "t1": 1, "t2": 2, "t3": 3})]
        state, _ = A.newest_sample(write_log(self.tmp / "l.jsonl", lines))
        self.assertEqual(state.seq, 1)

    def test_no_usable_sample(self) -> None:
        for lines in ([], [json.dumps({"type": "start", "started_at_ms": 1})], [sample_line(1, NOW, None)], ["garbage"]):
            state, _ = A.newest_sample(write_log(self.tmp / "l.jsonl", lines))
            self.assertIsNone(state, lines)
        (self.tmp / "empty.jsonl").write_bytes(b"")
        self.assertIsNone(A.newest_sample(self.tmp / "empty.jsonl")[0])

    def test_a_sample_without_received_at_or_with_a_bad_temperature_is_not_usable(self) -> None:
        bad1 = json.loads(sample_line(2, NOW, 52.0))
        del bad1["received_at_ms"]
        bad2 = json.loads(sample_line(3, NOW, 52.0))
        bad2["measurements"]["cpu_temperature_c"]["value"] = True
        bad3 = json.loads(sample_line(4, NOW, 52.0))
        bad3["measurements"]["cpu_temperature_c"]["measured_at_ms"] = "x"
        lines = [sample_line(1, NOW - 9000, 50.0)] + [json.dumps(b) for b in (bad1, bad2, bad3)]
        self.assertEqual(A.newest_sample(write_log(self.tmp / "l.jsonl", lines))[0].seq, 1)

    def test_a_non_utf8_line_is_skipped(self) -> None:
        path = self.tmp / "l.jsonl"
        path.write_bytes((sample_line(1, NOW - 3000, 50.0) + "\n").encode("utf-8") + b"\xff\xfe\x00 not utf8\n")
        state, info = A.newest_sample(path)
        self.assertEqual(state.seq, 1)
        self.assertEqual(info["unparseable_lines_skipped"], 1)

    def test_only_the_tail_is_read_and_chunk_boundaries_are_handled(self) -> None:
        lines = [sample_line(i, NOW - 1_000_000 + i * 3000, 50.0 + (i % 7)) for i in range(2000)]
        path = write_log(self.tmp / "big.jsonl", lines)
        size = path.stat().st_size
        state, info = A.newest_sample(path, chunk=4096)
        self.assertEqual(state.seq, 1999)
        self.assertLessEqual(info["bytes_read"], 4096)
        self.assertLess(info["bytes_read"], size / 20)
        # the newest usable record is far from the end: many temperature-less samples after it
        lines2 = lines[:1500] + [sample_line(i, NOW + i, None) for i in range(1500, 1900)]
        path2 = write_log(self.tmp / "big2.jsonl", lines2)
        for chunk in (97, 300, 4096, 100_000):
            state, info = A.newest_sample(path2, chunk=chunk)
            self.assertEqual(state.seq, 1499, chunk)
            self.assertGreater(info["bytes_read"], 400 * 100)
        # the cap on how far back it looks
        state, _ = A.newest_sample(path2, chunk=1024, max_bytes=2048)
        self.assertIsNone(state)

    def test_the_log_is_opened_read_only_and_not_changed(self) -> None:
        path = self.log()
        before = (path.read_bytes(), path.stat().st_mtime_ns)
        opened = []
        real_open = builtins.open

        def spy(file, mode="r", *a, **k):
            opened.append((Path(str(file)).name, mode))
            return real_open(file, mode, *a, **k)

        with mock.patch("builtins.open", spy):
            code, _ = run_main(self.argv(path, "--answer-log", str(self.tmp / "ans.jsonl")))
        self.assertEqual(code, 0)
        self.assertEqual((path.read_bytes(), path.stat().st_mtime_ns), before)
        modes = {m for name, m in opened if name == "rx.jsonl"}
        self.assertEqual(modes, {"rb"})
        self.assertEqual({m for name, m in opened if name == "ans.jsonl"}, {"a"})
        self.assertTrue(all(m in ("rb", "a") for _, m in opened), opened)

    def test_missing_log_is_an_input_error(self) -> None:
        code, text = run_main(self.argv(self.tmp / "nope.jsonl"))
        self.assertEqual(code, 2)
        self.assertIn("cannot be opened", text)


# ----------------------------------------------------------------------------------------------------------------------
class PredictionTests(unittest.TestCase):
    def test_trajectory_matches_the_closed_form_and_the_fit_tools_what_if_function(self) -> None:
        fit = _load(FIT, "fit_for_ask_tests")
        ans = A.compute_answer(make_state(temp=50.0, cpu=20.0), NOW, V0, COV, make_question(app_cpu_pp=30.0))
        p = ans["prediction"]
        self.assertEqual(p["cpu_future_pct"], 50.0)
        t_ss = V0.a + V0.b * 50.0
        traj = fit.predict_trajectory(50.0, 50.0, 0.0, 300.0, {"a": V0.a, "b": V0.b, "tau": V0.tau, "d": 0.0})
        for t, v in p["trajectory"]:
            self.assertAlmostEqual(v, t_ss + (50.0 - t_ss) * math.exp(-t / V0.tau), places=9)          # MODEL
            self.assertAlmostEqual(v, traj["temp_c"][int(t)], places=9)                                   # CROSS
        self.assertAlmostEqual(p["t_ss_c"], t_ss, places=12)

    def test_trajectory_times(self) -> None:
        self.assertEqual(A.trajectory_times(300), [0.0, 30.0, 60.0, 120.0, 240.0, 300.0])
        self.assertEqual(A.trajectory_times(100), [0.0, 30.0, 60.0, 100.0])
        self.assertEqual(A.trajectory_times(30), [0.0, 30.0])
        self.assertEqual(A.trajectory_times(15), [0.0, 15.0])
        self.assertEqual(A.trajectory_times(600), [0.0, 30.0, 60.0, 120.0, 240.0, 300.0, 600.0])

    def test_hand_value_after_one_time_constant(self) -> None:
        m = A.Model(50.0, 0.1, 20.0)
        # HAND: T_ss = 50 + 0.1 * 100 = 60; from 40 C, after one tau: 60 + (40 - 60) * e^-1
        self.assertAlmostEqual(A.v0_temperature(m, 40.0, 100.0, 20.0), 60.0 - 20.0 * math.exp(-1.0), places=12)
        self.assertEqual(A.v0_temperature(m, 40.0, 100.0, 0.0), 40.0)

    def test_load_is_capped_at_100_and_floored_at_0(self) -> None:
        p = A.compute_answer(make_state(cpu=90.0), NOW, V0, COV, make_question(app_cpu_pp=30.0))["prediction"]
        self.assertEqual(p["cpu_future_pct"], 100.0)
        self.assertAlmostEqual(p["t_ss_c"], V0.a + V0.b * 100.0, places=12)
        q = A.compute_answer(make_state(cpu=5.0), NOW, V0, COV, make_question(app_cpu_pp=-10.0))["prediction"]
        self.assertEqual(q["cpu_future_pct"], 0.0)
        r = A.compute_answer(make_state(cpu=90.0), NOW, V0, COV, make_question(app_cpu_pp=10.0))["prediction"]
        self.assertEqual(r["cpu_future_pct"], 100.0)          # exactly 100 stays 100
        s = A.compute_answer(make_state(cpu=40.0), NOW, V0, COV, make_question(app_cpu_pp=10.0))["prediction"]
        self.assertEqual(s["cpu_future_pct"], 50.0)

    def test_memory_is_added_and_not_capped_and_not_used_for_temperature(self) -> None:
        a = A.compute_answer(make_state(mem=95.0), NOW, V0, COV, make_question(app_mem_pp=10.0))
        self.assertEqual(a["prediction"]["mem_future_pct"], 105.0)
        b = A.compute_answer(make_state(mem=10.0), NOW, V0, COV, make_question(app_mem_pp=1.0))
        self.assertEqual(a["prediction"]["trajectory"], b["prediction"]["trajectory"])
        self.assertEqual(a["temperature_verdict"], b["temperature_verdict"])
        self.assertEqual(a["memory_verdict"], A.V_NOFIT)
        self.assertEqual(b["memory_verdict"], A.V_FITS)

    def test_predicted_maximum_is_the_larger_end_of_the_curve(self) -> None:
        heating = A.compute_answer(make_state(temp=50.0, cpu=20.0), NOW, V0, COV, make_question(app_cpu_pp=60.0))["prediction"]
        self.assertAlmostEqual(heating["predicted_max_c"], heating["trajectory"][-1][1], places=12)
        cooling = A.compute_answer(make_state(temp=70.0, cpu=1.0), NOW, V0, COV, make_question(app_cpu_pp=1.0))["prediction"]
        self.assertEqual(cooling["predicted_max_c"], 70.0)                       # the start is the maximum while it cools
        self.assertLess(cooling["trajectory"][-1][1], 70.0)


class MemoryVerdictTests(unittest.TestCase):
    def test_limit_formula(self) -> None:
        self.assertEqual(A.memory_limit_pct(400.0), 50.0)                       # HAND: 100 - 200/400*100
        self.assertAlmostEqual(A.memory_limit_pct(905.04296875), 100 - 200 / 905.04296875 * 100, places=12)

    def test_boundary(self) -> None:
        self.assertEqual(A.memory_verdict(50.0, 400.0), A.V_FITS)
        self.assertEqual(A.memory_verdict(50.0001, 400.0), A.V_NOFIT)
        self.assertEqual(A.memory_verdict(49.9999, 400.0), A.V_FITS)
        self.assertEqual(A.memory_verdict(0.0, 150.0), A.V_NOFIT)                # a Pi with less than the reserve never fits

    def test_end_to_end_boundary_with_the_state(self) -> None:
        q = make_question(total_mib=400.0, app_mem_pp=10.0)
        self.assertEqual(A.compute_answer(make_state(mem=40.0), NOW, V0, COV, q)["memory_verdict"], A.V_FITS)       # 50.0 exactly
        self.assertEqual(A.compute_answer(make_state(mem=40.5), NOW, V0, COV, q)["memory_verdict"], A.V_NOFIT)


class TemperatureVerdictTests(unittest.TestCase):
    HOT = A.Model(78.0, 0.1, 20.0)         # plateau 79 C already at 10 % CPU: above the 75 C limit

    def verdict(self, model, temp, cpu, app_cpu, horizon=300.0, threshold=75.0, cov=COV):
        ans = A.compute_answer(make_state(temp=temp, cpu=cpu), NOW, model, cov, make_question(app_cpu_pp=app_cpu, horizon_s=horizon, threshold_c=threshold))
        return ans["temperature_verdict"], ans["reasons"], ans

    def test_a_model_whose_plateau_exceeds_the_threshold_reaches_overheating_predicted(self) -> None:
        v, r, ans = self.verdict(self.HOT, 50.0, 5.0, 5.0)
        self.assertEqual((v, r), (A.V_HOT, []))
        self.assertGreaterEqual(ans["prediction"]["predicted_max_c"], 75.0)

    def test_rule_a_comes_first_even_outside_the_range_and_at_high_load(self) -> None:
        v, r, _ = self.verdict(self.HOT, 71.0, 80.0, 20.0, horizon=300.0)
        self.assertEqual((v, r), (A.V_HOT, []))

    def test_predicted_maximum_exactly_at_the_threshold_counts(self) -> None:
        self.assertEqual(A.temperature_verdict(60.0, 75.0, 10.0, 300.0, 75.0, COV)[0], A.V_HOT)
        self.assertNotEqual(A.temperature_verdict(60.0, 74.999, 10.0, 300.0, 75.0, COV)[0], A.V_HOT)
        v, _, _ = self.verdict(A.Model(50.0, 0.1, 1e9), 75.0, 5.0, 0.0)           # the current temperature is the maximum
        self.assertEqual(v, A.V_HOT)

    def test_rule_b_temperature_exactly_at_the_envelope_maximum_is_inside(self) -> None:
        model = A.Model(50.0, 0.0, 20.0)           # cools toward 50 C: the maximum is the current temperature
        v, r, _ = self.verdict(model, 70.908, 5.0, 0.0)
        self.assertEqual((v, r), (A.V_OK, []))
        v, r, _ = self.verdict(model, 70.9081, 5.0, 0.0)
        self.assertEqual((v, r), (A.V_CANNOT, [A.R_RANGE]))

    def test_rule_b_predicted_maximum_above_the_envelope(self) -> None:
        model = A.Model(71.0, 0.0, 10.0)           # plateau 71.0 > 70.908, below a threshold of 90
        v, r, ans = self.verdict(model, 60.0, 5.0, 0.0, threshold=90.0)
        self.assertEqual((v, r), (A.V_CANNOT, [A.R_RANGE]))
        self.assertGreater(ans["prediction"]["predicted_max_c"], 70.908)

    def test_rule_c_boundaries_cpu_75_and_horizon_90_versus_91(self) -> None:
        # cpu_future exactly 75 (cpu_now 5 + app 70), v0 plateau at 75 % is 64.9 C: inside the temperature range
        v, r, ans = self.verdict(V0, 50.0, 5.0, 70.0, horizon=90.0)
        self.assertEqual(ans["prediction"]["cpu_future_pct"], 75.0)
        self.assertEqual((v, r), (A.V_OK, []))
        v, r, _ = self.verdict(V0, 50.0, 5.0, 70.0, horizon=91.0)
        self.assertEqual((v, r), (A.V_CANNOT, [A.R_HOLD]))
        v, r, _ = self.verdict(V0, 50.0, 5.0, 70.0, horizon=90.0001)
        self.assertEqual((v, r), (A.V_CANNOT, [A.R_HOLD]))
        # just below 75 % the long horizon is fine
        v, r, ans = self.verdict(V0, 50.0, 5.0, 69.99, horizon=300.0)
        self.assertLess(ans["prediction"]["cpu_future_pct"], 75.0)
        self.assertEqual((v, r), (A.V_OK, []))

    def test_both_reasons_are_listed_in_order(self) -> None:
        v, r, _ = self.verdict(V0, 71.5, 5.0, 80.0, horizon=300.0)
        self.assertEqual((v, r), (A.V_CANNOT, [A.R_RANGE, A.R_HOLD]))

    def test_rule_d(self) -> None:
        v, r, ans = self.verdict(V0, 52.616, 3.1, 10.0)
        self.assertEqual((v, r), (A.V_OK, []))
        self.assertLess(ans["prediction"]["predicted_max_c"], 70.908)

    def test_coverage_extra_changes_rule_b_and_c(self) -> None:
        wide = A.Coverage(80.0, 400.0, {})
        v, r, _ = self.verdict(V0, 71.5, 5.0, 80.0, horizon=300.0, cov=wide)
        self.assertEqual((v, r), (A.V_OK, []))


class StaleAndIncompleteTests(unittest.TestCase):
    def test_stale_boundary(self) -> None:
        fresh = A.compute_answer(make_state(age_s=9.0), NOW, V0, COV, make_question())
        self.assertEqual(fresh["status"], "ok")
        stale = A.compute_answer(make_state(age_s=9.001), NOW, V0, COV, make_question())
        self.assertEqual(stale["status"], "stale")
        self.assertIsNone(stale["temperature_verdict"])
        self.assertIsNone(stale["memory_verdict"])
        self.assertIsNone(stale["prediction"])
        self.assertAlmostEqual(stale["age_s"], 9.001, places=6)

    def test_stale_after_is_adjustable(self) -> None:
        q = make_question(stale_after_s=30.0)
        self.assertEqual(A.compute_answer(make_state(age_s=20.0), NOW, V0, COV, q)["status"], "ok")
        self.assertEqual(A.compute_answer(make_state(age_s=31.0), NOW, V0, COV, q)["status"], "stale")

    def test_stale_text_and_no_temperature_verdict_anywhere(self) -> None:
        text = A.render_answer(A.compute_answer(make_state(age_s=15.0), NOW, V0, COV, make_question()))
        self.assertIn("STATE IS STALE (age 15.0 s): no verdict", text)
        for needle in ("TEMPERATURE:", "MEMORY:", "OVERHEATING PREDICTED", "CANNOT TELL", "FITS IN MEMORY", "Predicted temperature"):
            self.assertNotIn(needle, text, needle)

    def test_a_timestamp_in_the_future_gives_no_verdict(self) -> None:
        ans = A.compute_answer(make_state(age_s=-5.0), NOW, V0, COV, make_question())
        self.assertEqual(ans["status"], "future")
        self.assertIn("IN THE FUTURE", A.render_answer(ans))
        self.assertIsNone(ans["temperature_verdict"])

    def test_no_sample(self) -> None:
        ans = A.compute_answer(None, NOW, V0, COV, make_question())
        self.assertEqual(ans["status"], "no_sample")
        self.assertIn("NO USABLE SAMPLE", A.render_answer(ans))

    def test_missing_cpu_or_memory_in_the_newest_sample_is_incomplete_not_guessed(self) -> None:
        for kw in ({"cpu": None}, {"mem": None}):
            ans = A.compute_answer(make_state(**kw), NOW, V0, COV, make_question())
            self.assertEqual(ans["status"], "incomplete", kw)
            self.assertIsNone(ans["temperature_verdict"])
            self.assertIn("INCOMPLETE", A.render_answer(ans))


# ----------------------------------------------------------------------------------------------------------------------
GOLDEN_STALE = """=== ASK THE PI ===
Question: run A1 on top of the current load for 300 s; overheating limit 75 C.
Model v0: FROZEN 2026-11-08, fitted on ONE run (30 Oct) that had already been analysed, NOT VALIDATED. Exploratory; one Pi, one room, one run.
v0 levels off at a plateau (68.88 C at 100 % CPU) that is BELOW the temperatures the same run reached, so it under-predicts late in sustained high load (expectation E1).
The future load is ASSUMED constant for the whole horizon (the app adds +10 cpu points and +1 memory points to what is running now); a real load will not stay constant.
Inputs (newest sample seq 123, age 15.0 s on the laptop clock; limit 9 s): temperature 52.616 C, cpu_utilization 3.10 %, memory_utilization 22.40 %; Pi clock NTP-synchronized: yes.
Sensor step: 0.538 C (a difference smaller than one step is not a difference).
STATE IS STALE (age 15.0 s): no verdict"""

GOLDEN_CANNOT_TELL = """=== ASK THE PI ===
Question: run Heavy on top of the current load for 300 s; overheating limit 75 C.
Model v0: FROZEN 2026-11-08, fitted on ONE run (30 Oct) that had already been analysed, NOT VALIDATED. Exploratory; one Pi, one room, one run.
v0 levels off at a plateau (68.88 C at 100 % CPU) that is BELOW the temperatures the same run reached, so it under-predicts late in sustained high load (expectation E1).
The future load is ASSUMED constant for the whole horizon (the app adds +75 cpu points and +6 memory points to what is running now); a real load will not stay constant.
Inputs (newest sample seq 123, age 2.4 s on the laptop clock; limit 9 s): temperature 52.616 C, cpu_utilization 3.10 %, memory_utilization 22.40 %; Pi clock NTP-synchronized: yes.
Sensor step: 0.538 C (a difference smaller than one step is not a difference).
Future load assumed: cpu 78.10 % (capped to 0-100), memory 28.40 %.
Predicted temperature (v0): 0s 52.62 C; 30s 62.52 C; 60s 64.73 C; 120s 65.34 C; 240s 65.37 C; 300s 65.37 C
Predicted maximum over the horizon: 65.37 C (v0 plateau at this load 65.37 C).
MEMORY: FITS IN MEMORY (28.40 % used after the app; the limit is 77.90 % so that at least 200 MiB of 905 MiB stay free). Memory is NOT used in the temperature formula (memory effect not identified).
TEMPERATURE: CANNOT TELL, reason: longer than any hold seen at this load
Range of the data: highest temperature seen 70.908 C; longest hold at >= 75 % CPU 90 s."""

GOLDEN_OK = """=== ASK THE PI ===
Question: run A1 on top of the current load for 300 s; overheating limit 75 C.
Model v0: FROZEN 2026-11-08, fitted on ONE run (30 Oct) that had already been analysed, NOT VALIDATED. Exploratory; one Pi, one room, one run.
v0 levels off at a plateau (68.88 C at 100 % CPU) that is BELOW the temperatures the same run reached, so it under-predicts late in sustained high load (expectation E1).
The future load is ASSUMED constant for the whole horizon (the app adds +10 cpu points and +1 memory points to what is running now); a real load will not stay constant.
Inputs (newest sample seq 123, age 2.4 s on the laptop clock; limit 9 s): temperature 52.616 C, cpu_utilization 3.10 %, memory_utilization 22.40 %; Pi clock NTP-synchronized: yes.
Sensor step: 0.538 C (a difference smaller than one step is not a difference).
Future load assumed: cpu 13.10 % (capped to 0-100), memory 23.40 %.
Predicted temperature (v0): 0s 52.62 C; 30s 54.42 C; 60s 54.83 C; 120s 54.94 C; 240s 54.94 C; 300s 54.94 C
Predicted maximum over the horizon: 54.94 C (v0 plateau at this load 54.94 C).
MEMORY: FITS IN MEMORY (23.40 % used after the app; the limit is 77.90 % so that at least 200 MiB of 905 MiB stay free). Memory is NOT used in the temperature formula (memory effect not identified).
TEMPERATURE: NO OVERHEATING PREDICTED (inside the range of the data)
Range of the data: highest temperature seen 70.908 C; longest hold at >= 75 % CPU 90 s."""


class GoldenOutputTests(unittest.TestCase):
    """SYNTHETIC states (not Pi data): the full text of three answers, character for character."""

    def render(self, state, **qkw):
        return A.render_answer(A.compute_answer(state, NOW, V0, COV, make_question(**qkw)))

    def test_stale(self) -> None:
        self.assertEqual(self.render(make_state(age_s=15.0)), GOLDEN_STALE)

    def test_cannot_tell(self) -> None:
        text = self.render(make_state(), label="Heavy", app_cpu_pp=75.0, app_mem_pp=6.0)
        self.assertEqual(text, GOLDEN_CANNOT_TELL)
        self.assertIn("TEMPERATURE: CANNOT TELL, reason: longer than any hold seen at this load", text)
        self.assertIn("MEMORY: FITS IN MEMORY", text)

    def test_no_overheating(self) -> None:
        self.assertEqual(self.render(make_state()), GOLDEN_OK)

    def test_every_answer_carries_the_standing_caveats(self) -> None:
        for state in (make_state(), make_state(age_s=30.0), None, make_state(cpu=None)):
            text = self.render(state)
            for needle in ("v0", "FROZEN", "NOT VALIDATED", "68.88", "E1", "ASSUMED constant", "0.538", "Inputs"):
                self.assertIn(needle, text, needle)
            self.assertNotIn("will overheat", text.lower())
            self.assertNotIn("will not overheat", text.lower())


# ----------------------------------------------------------------------------------------------------------------------
class CliTests(TmpCase):
    def test_profile_answer(self) -> None:
        code, text = run_main(self.argv(self.log()))
        self.assertEqual(code, 0, text)
        self.assertEqual(text.rstrip("\n"), GOLDEN_OK)

    def test_manual_hypothetical_app(self) -> None:
        code, text = run_main(self.argv(self.log(), "--app-cpu-pp", "10", "--app-mem-pp", "1", profiles=False))
        self.assertEqual(code, 0, text)
        self.assertIn("run a hypothetical app", text)
        self.assertIn("NO OVERHEATING PREDICTED", text)

    def test_argument_errors(self) -> None:
        log = self.log()
        cases = [(self.argv(log, profiles=False), "say which app"),
                 (self.argv(log, "--app-cpu-pp", "5", profiles=False), "go together"),
                 (self.argv(log, "--app-cpu-pp", "5", "--app-mem-pp", "1"), "not both"),
                 (["--model", str(FROZEN_JSON), "--receiver-log", str(log), "--total-mib", "905", "--profiles", str(self.profiles())], "needs --app"),
                 (["--model", str(FROZEN_JSON), "--receiver-log", str(log), "--total-mib", "905", "--app", "A1", "--app-cpu-pp", "1", "--app-mem-pp", "1"], "needs --profiles"),
                 (self.argv(log) + ["--app", "Nope"], "no app")]
        for argv, needle in cases:
            code, text = run_main(argv)
            self.assertEqual(code, 2, argv)
            self.assertIn(needle, text, argv)

    def test_unknown_app_lists_the_available_ones(self) -> None:
        argv = ["--model", str(FROZEN_JSON), "--receiver-log", str(self.log()), "--total-mib", "905", "--profiles", str(self.profiles()), "--app", "Zzz"]
        code, text = run_main(argv)
        self.assertEqual(code, 2)
        self.assertIn("A1", text)
        self.assertIn("Heavy", text)

    def test_total_mib_is_required_and_arguments_are_checked(self) -> None:
        log = self.log()
        for bad in (["--model", str(FROZEN_JSON), "--receiver-log", str(log), "--profiles", str(self.profiles()), "--app", "A1"],
                    self.argv(log, "--horizon", "0"), self.argv(log, "--horizon", "-3"), self.argv(log, "--stale-after", "0"),
                    self.argv(log, "--threshold", "nan"), self.argv(log, "--watch", "0"), self.argv(log, total="0"), self.argv(log, total="x")):
            with contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as cm:
                    run_main(bad)
            self.assertEqual(cm.exception.code, 2, bad)

    def test_profile_values_must_be_finite_numbers(self) -> None:
        for body in ({"A1": {"cpu_pp": "x", "mem_pp": 1}}, {"A1": {"cpu_pp": 1}}, {"A1": 5}, [1]):
            path = self.tmp / "p.json"
            path.write_text(json.dumps(body), encoding="utf-8")
            argv = ["--model", str(FROZEN_JSON), "--receiver-log", str(self.log()), "--total-mib", "905", "--profiles", str(path), "--app", "A1"]
            self.assertEqual(run_main(argv)[0], 2, body)

    def test_a_changed_model_is_refused(self) -> None:
        changed = self.tmp / "m.json"
        changed.write_text(FROZEN_JSON.read_text(encoding="utf-8").replace("52.843074666732754", "52.843074666732755"), encoding="utf-8")
        argv = self.argv(self.log())
        argv[argv.index(str(FROZEN_JSON))] = str(changed)
        code, text = run_main(argv)
        self.assertEqual(code, 3)
        self.assertIn("not the frozen one", text)
        self.assertNotIn("ASK THE PI", text)

    def test_a_json_that_is_not_v0_is_refused_even_with_a_matching_hash(self) -> None:
        for patch in ({"d": 0.2}, {"tau_s": 0}, {"tau_s": -5}, {"a": "x"}, {"b": None}, {"model_id": "v1"}, {"frozen": False}):
            other = json.loads(FROZEN_JSON.read_text(encoding="utf-8"))
            other.update(patch)
            path = self.tmp / "m.json"
            path.write_text(json.dumps(other), encoding="utf-8")
            argv = self.argv(self.log())
            argv[argv.index(str(FROZEN_JSON))] = str(path)
            code, text = run_main(argv, expected_model_sha256=hashlib.sha256(path.read_bytes()).hexdigest())
            self.assertEqual(code, 2, patch)
            self.assertNotIn("ASK THE PI", text)

    def test_a_synthetic_hot_model_reaches_overheating_predicted_through_the_cli(self) -> None:
        other = json.loads(FROZEN_JSON.read_text(encoding="utf-8"))
        other["a"], other["b"], other["tau_s"] = 78.0, 0.1, 20.0
        path = self.tmp / "hot.json"
        path.write_text(json.dumps(other), encoding="utf-8")
        argv = self.argv(self.log())
        argv[argv.index(str(FROZEN_JSON))] = str(path)
        code, text = run_main(argv, expected_model_sha256=hashlib.sha256(path.read_bytes()).hexdigest())
        self.assertEqual(code, 0)
        self.assertIn("TEMPERATURE: OVERHEATING PREDICTED", text)

    def test_stale_log_prints_no_verdict(self) -> None:
        code, text = run_main(self.argv(self.log()), now_ms=lambda: NOW + 20_000)
        self.assertEqual(code, 0)
        self.assertIn("STATE IS STALE (age 22.4 s): no verdict", text)
        self.assertNotIn("TEMPERATURE:", text)

    def test_coverage_options(self) -> None:
        extra = self.tmp / "extra.json"
        extra.write_text(json.dumps({"max_observed_temperature_c": 80.0, "longest_hold_ge_75pct_s": 400}), encoding="utf-8")
        log = write_log(self.tmp / "hotlog.jsonl", [sample_line(5, NOW - 2400, temp=71.5)])
        code, text = run_main(self.argv(log, profiles=False) + ["--app-cpu-pp", "0", "--app-mem-pp", "0"])
        self.assertIn("CANNOT TELL, reason: outside the range of the data", text)
        code, text = run_main(self.argv(log, "--coverage-extra", str(extra), profiles=False) + ["--app-cpu-pp", "0", "--app-mem-pp", "0"])
        self.assertIn("NO OVERHEATING PREDICTED", text)
        own = self.tmp / "own.json"
        own.write_text(json.dumps({"max_observed_temperature_c": {"value": 72.0}, "longest_hold_ge_75pct_cpu_s": {"value": 10}}), encoding="utf-8")
        code, text = run_main(self.argv(log, "--coverage", str(own), profiles=False) + ["--app-cpu-pp", "0", "--app-mem-pp", "0"])
        self.assertIn("NO OVERHEATING PREDICTED", text)
        self.assertIn("highest temperature seen 72 C", text)
        code, text = run_main(self.argv(log, "--coverage", str(self.tmp / "missing.json"), profiles=False) + ["--app-cpu-pp", "0", "--app-mem-pp", "0"])
        self.assertEqual(code, 2)

    def test_the_ntp_flag_is_reported(self) -> None:
        for ntp, word in ((False, "NTP-synchronized: NO"), (True, "NTP-synchronized: yes"), (None, "NTP-synchronized: unknown")):
            log = write_log(self.tmp / "l.jsonl", [sample_line(1, NOW - 2400, ntp=ntp if ntp is not None else "n/a")])
            self.assertIn(word, run_main(self.argv(log))[1])


class AnswerLogTests(TmpCase):
    def test_exactly_one_line_per_answer_and_earlier_lines_never_change(self) -> None:
        log, ans = self.log(), self.tmp / "answers.jsonl"
        assert not ans.exists()
        run_main(self.argv(log, "--answer-log", str(ans)))
        first = ans.read_bytes()
        self.assertEqual(first.count(b"\n"), 1)
        run_main(self.argv(log, "--answer-log", str(ans)), now_ms=lambda: NOW + 1000)
        second = ans.read_bytes()
        self.assertTrue(second.startswith(first))
        self.assertEqual(second.count(b"\n"), 2)
        recs = [json.loads(l) for l in second.decode("utf-8").splitlines()]
        self.assertEqual([r["answered_at_ms"] for r in recs], [NOW, NOW + 1000])
        r = recs[0]
        self.assertEqual((r["model_id"], r["status"], r["temperature_verdict"], r["memory_verdict"]), ("v0", "ok", A.V_OK, A.V_FITS))
        self.assertEqual(r["question"]["app"], "A1")
        self.assertEqual(r["state"]["seq"], 123)
        self.assertAlmostEqual(r["age_s"], 2.4, places=6)
        self.assertEqual(sorted(r["coverage"]["sources"]), ["coverage_file"])
        self.assertNotIn(str(self.tmp), second.decode("utf-8"))

    def test_stale_and_empty_answers_are_logged_too(self) -> None:
        ans = self.tmp / "answers.jsonl"
        run_main(self.argv(self.log(), "--answer-log", str(ans)), now_ms=lambda: NOW + 60_000)
        empty = write_log(self.tmp / "none.jsonl", [])
        run_main(self.argv(empty, "--answer-log", str(ans)))
        recs = [json.loads(l) for l in ans.read_text(encoding="utf-8").splitlines()]
        self.assertEqual([r["status"] for r in recs], ["stale", "no_sample"])
        self.assertIsNone(recs[0]["temperature_verdict"])

    def test_the_log_is_not_created_when_the_arguments_are_bad(self) -> None:
        ans = self.tmp / "answers.jsonl"
        run_main(self.argv(self.log(), "--answer-log", str(ans), "--coverage", str(self.tmp / "missing.json")))
        self.assertFalse(ans.exists())

    def test_refused_destinations(self) -> None:
        log = self.log()
        before = log.read_bytes()
        self.assertEqual(run_main(self.argv(log, "--answer-log", str(log)))[0], 2)
        self.assertEqual(log.read_bytes(), before)
        self.assertEqual(run_main(self.argv(log, "--answer-log", str(FROZEN_JSON)))[0], 2)
        for folder in ("_pi_runs", "_formula"):
            (self.tmp / folder).mkdir()
            self.assertEqual(run_main(self.argv(log, "--answer-log", str(self.tmp / folder / "a.jsonl")))[0], 2, folder)
            self.assertFalse((self.tmp / folder / "a.jsonl").exists())
        self.assertEqual(run_main(self.argv(log, "--answer-log", str(self.tmp / "nodir" / "a.jsonl")))[0], 2)


class WatchTests(TmpCase):
    def test_watch_repeats_with_the_injected_clock_and_stops_on_ctrl_c(self) -> None:
        log = self.log()
        ans = self.tmp / "answers.jsonl"
        times = iter(range(NOW, NOW + 100_000, 1000))
        sleeps: List[float] = []

        def sleeper(seconds: float) -> None:
            sleeps.append(seconds)
            if len(sleeps) == 4:
                raise KeyboardInterrupt

        code, text = run_main(self.argv(log, "--watch", "3", "--answer-log", str(ans)), now_ms=lambda: next(times), sleep=sleeper)
        self.assertEqual(code, 0)
        self.assertEqual(sleeps, [3.0, 3.0, 3.0, 3.0])
        self.assertEqual(text.count("=== ASK THE PI ==="), 4)
        self.assertIn("stopped (Ctrl+C)", text)
        recs = [json.loads(l) for l in ans.read_text(encoding="utf-8").splitlines()]
        self.assertEqual([r["answered_at_ms"] for r in recs], [NOW, NOW + 1000, NOW + 2000, NOW + 3000])
        self.assertEqual(len(recs), 4)

    def test_watch_picks_up_new_samples_and_goes_stale_when_updates_stop(self) -> None:
        log = self.log()
        clock = {"now": NOW}
        n = {"calls": 0}

        def sleeper(seconds: float) -> None:
            n["calls"] += 1
            clock["now"] += 3000
            if n["calls"] == 1:                       # a live update arrives while the tool waits
                with open(log, "ab") as fh:
                    fh.write((sample_line(124, clock["now"] - 500, temp=60.125) + "\n").encode("utf-8"))
            if n["calls"] == 2:                       # then updates stop and 20 s pass
                clock["now"] += 20_000
            if n["calls"] == 3:
                raise KeyboardInterrupt

        code, text = run_main(self.argv(log, "--watch", "3"), now_ms=lambda: clock["now"], sleep=sleeper)
        self.assertEqual(code, 0)
        parts = text.split("=== ASK THE PI ===")[1:]
        self.assertEqual(len(parts), 3)
        self.assertIn("temperature 52.616 C", parts[0])
        self.assertIn("temperature 60.125 C", parts[1])
        self.assertIn("seq 124", parts[1])
        self.assertIn("STATE IS STALE", parts[2])

    def test_watch_keyboard_interrupt_during_an_answer_also_stops_cleanly(self) -> None:
        def clock() -> int:
            raise KeyboardInterrupt

        code, text = run_main(self.argv(self.log(), "--watch", "3"), now_ms=clock, sleep=lambda s: None)
        self.assertEqual(code, 0)
        self.assertIn("stopped (Ctrl+C)", text)

    def test_without_watch_it_answers_once_and_does_not_sleep(self) -> None:
        sleeps = []
        code, text = run_main(self.argv(self.log()), sleep=lambda s: sleeps.append(s))
        self.assertEqual((code, sleeps, text.count("=== ASK THE PI ===")), (0, [], 1))


# ----------------------------------------------------------------------------------------------------------------------
class StaticSafetyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.text = SCRIPT.read_text(encoding="utf-8")
        cls.tree = ast.parse(cls.text)

    def imports(self) -> set:
        found = set()
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Import):
                found |= {a.name.split(".")[0] for a in node.names}
            elif isinstance(node, ast.ImportFrom):
                found.add((node.module or "").split(".")[0])
        return found

    def test_no_network_or_process_modules(self) -> None:
        banned = {"socket", "urllib", "http", "subprocess", "ssl", "requests", "ftplib", "smtplib", "telnetlib", "asyncio", "multiprocessing",
                  "ctypes", "os", "shutil", "tempfile", "twin", "dotenv", "websocket", "paho"}
        self.assertEqual(self.imports() & banned, set())

    def test_only_standard_library(self) -> None:
        allowed = {"__future__", "argparse", "hashlib", "json", "math", "sys", "time", "pathlib", "typing"}
        self.assertEqual(self.imports() - allowed, set())

    def test_no_dangerous_calls(self) -> None:
        names = set()
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Call):
                f = node.func
                names.add(f.id if isinstance(f, ast.Name) else f.attr if isinstance(f, ast.Attribute) else "?")
        for bad in ("system", "popen", "Popen", "run", "call", "check_output", "exec", "eval", "__import__", "urlopen", "connect",
                    "remove", "unlink", "rename", "write_text", "write_bytes", "truncate", "getenv", "environ"):
            self.assertNotIn(bad, names, bad)

    def test_every_open_is_read_binary_or_append(self) -> None:
        modes = []
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "open":
                mode = node.args[1] if len(node.args) > 1 else None
                self.assertIsInstance(mode, ast.Constant)
                modes.append(mode.value)
        self.assertEqual(sorted(set(modes)), ["a", "rb"])
        self.assertEqual(modes.count("a"), 1)              # the answers log is the only thing written

    def test_it_does_not_read_dotenv_or_the_environment(self) -> None:
        # no string literal names an .env file (the docstring may mention the file; a docstring is not code that opens it)
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and len(node.value) < 60:
                self.assertFalse(node.value == ".env" or node.value.endswith((".env", "/.env", "\\.env")), node.value)
        names = {n.id for n in ast.walk(self.tree) if isinstance(n, ast.Name)} | {n.attr for n in ast.walk(self.tree) if isinstance(n, ast.Attribute)}
        self.assertFalse(names & {"environ", "getenv", "getpass", "load_dotenv"}, names & {"environ", "getenv", "getpass", "load_dotenv"})


if __name__ == "__main__":
    unittest.main()
