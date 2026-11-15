"""Tests of scripts/eval_pi_v0_baseline.py, the OFFLINE evaluation of the frozen Pi temperature model v0 on logged data.

Every input here is a FIXTURE built in this file: a synthetic session simulated from a known first-order model, written as
the logs the tool reads (a receiver-style log plus a stimulus-style or run_apps-style phase log). No file of
notes/_pi_runs/ is opened. Expected values are worked out in closed form from the generating model (MODEL) or by plain
loops written in this file (INDEP). The tests check the tool's arithmetic and its guards; they say nothing about the Pi.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import math
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "eval_pi_v0_baseline.py"
FROZEN_JSON = ROOT / "notes" / "PI_MODEL_V0_FROZEN_2026-11-08.json"


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


E = _load(SCRIPT, "eval_pi_v0_baseline_under_test")
FROZEN = json.loads(FROZEN_JSON.read_text(encoding="utf-8"))
A0, B0, TAU0 = FROZEN["a"], FROZEN["b"], FROZEN["tau_s"]
T0 = 1_800_000_000_000          # ms; every reading sits on a 3000 ms grid from here
STEP_MS = 3000


# ----------------------------------------------------------------------------------------------------------------------
# Fixtures
# ----------------------------------------------------------------------------------------------------------------------
def simulate(a: float, b: float, tau: float, cpu: Sequence[float], t_first: float) -> List[float]:
    """MODEL: exact first-order response with the load of reading k held over [t_k, t_k+1)."""
    out = [t_first]
    e = math.exp(-STEP_MS / 1000.0 / tau)
    for c in cpu[:-1]:
        out.append(out[-1] * e + (1.0 - e) * (a + b * c))
    return out


def write_jsonl(path: Path, records: Sequence[Dict[str, Any]]) -> Path:
    with open(path, "w", encoding="utf-8") as fh:
        for r in records:
            fh.write(json.dumps(r, separators=(",", ":")) + "\n")
    return path


def receiver_records(temps: Sequence[float], cpus: Sequence[float], mems: Sequence[float]) -> List[Dict[str, Any]]:
    recs: List[Dict[str, Any]] = [{"type": "start", "format": 1}]
    for k, (t, c, m) in enumerate(zip(temps, cpus, mems)):
        meas: Dict[str, Any] = {"cpu_temperature_c": {"value": t, "measured_at_ms": T0 + k * STEP_MS},
                                "memory_utilization": {"value": m, "measured_at_ms": T0 + k * STEP_MS}}
        if k > 0:                                     # the real logs have no cpu_utilization on the first sample
            meas["cpu_utilization"] = {"value": c, "measured_at_ms": T0 + k * STEP_MS}
        recs.append({"type": "sample", "seq": k, "session_id": "s1", "status": "applied", "ditto": "ok", "missed": 0,
                     "ntp_synchronized": True, "measurements": meas})
        if k == 2:
            recs.append({"type": "probe_served", "t1": 1})
    return recs


def stimulus_records(phases: Sequence[Any], end_ms: int) -> List[Dict[str, Any]]:
    """phases: (name, kind, level, start_ms, end_ms)"""
    recs: List[Dict[str, Any]] = [{"type": "start", "format": 1, "t_epoch_ms": phases[0][3]}]
    for i, (name, kind, level, s, e) in enumerate(phases):
        recs.append({"type": "phase_start", "index": i, "name": name, "kind": kind, "level": level, "t_epoch_ms": s})
        recs.append({"type": "phase_end", "index": i, "name": name, "kind": kind, "level": level, "status": "completed", "t_epoch_ms": e})
    recs.append({"type": "end", "t_epoch_ms": end_ms})
    return recs


def runner_records(phases: Sequence[Any], end_ms: int) -> List[Dict[str, Any]]:
    """phases: (name, kind, apps, start_ms, stop_ms)"""
    recs: List[Dict[str, Any]] = [{"type": "start", "order": [p[0] for p in phases], "t_epoch_ms": phases[0][3]}]
    for i, (name, kind, apps, s, stop) in enumerate(phases):
        recs.append({"type": "phase_start", "index": i, "name": name, "kind": kind, "apps": apps, "duration_s": 1, "t_epoch_ms": s})
        recs.append({"type": "phase_end", "index": i, "name": name, "status": "completed", "apps_started": apps,
                     "apps_skipped": [], "stop_requested_t_epoch_ms": stop, "t_epoch_ms": stop + 500})
    recs.append({"type": "end", "reason": "completed", "t_epoch_ms": end_ms})
    return recs


def ms(k: int) -> int:
    return T0 + k * STEP_MS


class Tmp(unittest.TestCase):
    def setUp(self) -> None:
        self._td = tempfile.TemporaryDirectory()
        self.addCleanup(self._td.cleanup)
        self.dir = Path(self._td.name)


# ----------------------------------------------------------------------------------------------------------------------
# The holdout guard (hard rule: the Thursday files are never opened)
# ----------------------------------------------------------------------------------------------------------------------
class HoldoutGuard(Tmp):
    def test_each_holdout_name_is_refused_even_if_the_file_does_not_exist(self) -> None:
        for name in ("smoke_1.jsonl", "thu_logger.jsonl", "thu_events.jsonl",
                     "PI_PROC_TRIALS_REPORT_2026-11-15.md", "PI_PROC_TRIALS_REPORT_2026-11-15.json"):
            with self.assertRaises(E.HoldoutError, msg=name):
                E.refuse_holdout(self.dir / name)

    def test_holdout_name_in_a_subdirectory_is_still_refused(self) -> None:
        with self.assertRaises(E.HoldoutError):
            E.refuse_holdout(self.dir / "sub" / "thu_logger.jsonl")

    def test_ordinary_names_pass(self) -> None:
        E.refuse_holdout(self.dir / "receiver_20261110T030822Z.jsonl")
        E.refuse_holdout(self.dir / "PI_PROC_TRIALS_REPORT_2026-11-10.md")

    def test_loading_a_holdout_named_garbage_file_raises_holdout_not_a_parse_error(self) -> None:
        bad = self.dir / "thu_logger.jsonl"
        bad.write_bytes(b"\x00\x00 not json at all")
        with self.assertRaises(E.HoldoutError):
            E.load_receiver_series(bad)


# ----------------------------------------------------------------------------------------------------------------------
# v0 itself
# ----------------------------------------------------------------------------------------------------------------------
class ModelV0(Tmp):
    def test_real_frozen_file_loads_with_the_pinned_hash_and_exact_parameters(self) -> None:
        m = E.load_v0(FROZEN_JSON)
        self.assertEqual((m.a, m.b, m.tau), (52.843074666732754, 0.16035806613933715, 20.0))
        self.assertTrue(hashlib.sha256(FROZEN_JSON.read_bytes()).hexdigest().startswith("d0e9890d"))

    def test_a_changed_copy_is_refused(self) -> None:
        copy = self.dir / "v0.json"
        obj = dict(FROZEN)
        obj["a"] = 53.0
        copy.write_text(json.dumps(obj), encoding="utf-8")
        with self.assertRaises(E.InputError):
            E.load_v0(copy)

    def test_a_copy_that_is_byte_identical_is_accepted(self) -> None:
        copy = self.dir / "v0.json"
        copy.write_bytes(FROZEN_JSON.read_bytes())
        self.assertEqual(E.load_v0(copy).tau, 20.0)


# ----------------------------------------------------------------------------------------------------------------------
# The summary of errors (sign convention: prediction minus actual)
# ----------------------------------------------------------------------------------------------------------------------
class Summary(unittest.TestCase):
    def test_values_by_hand(self) -> None:
        # errors 1, -1, 3 -> mean 1, RMSE sqrt(11/3), MAE 5/3
        s = E.summarise([(1.0, 60.0), (-1.0, 61.0), (3.0, 62.0)])
        self.assertEqual(s["n"], 3)
        self.assertAlmostEqual(s["mean_error"], 1.0, places=12)
        self.assertAlmostEqual(s["rmse"], math.sqrt(11.0 / 3.0), places=12)
        self.assertAlmostEqual(s["mae"], 5.0 / 3.0, places=12)

    def test_above_subset_uses_the_target_and_is_strict(self) -> None:
        s = E.summarise([(-5.0, 69.0), (-4.0, 69.1), (-6.0, 75.0), (2.0, 50.0)])
        self.assertEqual(s["above_69"]["n"], 2)                      # 69.0 itself is not above 69.0
        self.assertAlmostEqual(s["above_69"]["mean_error"], -5.0, places=12)
        self.assertAlmostEqual(s["above_69"]["rmse"], math.sqrt((16 + 36) / 2.0), places=12)

    def test_empty_inputs_give_none_not_zero(self) -> None:
        s = E.summarise([])
        self.assertEqual(s["n"], 0)
        self.assertIsNone(s["mean_error"])
        self.assertIsNone(s["rmse"])
        self.assertEqual(s["above_69"]["n"], 0)
        self.assertIsNone(s["above_69"]["mean_error"])

    def test_no_target_above_gives_none_for_the_subset_only(self) -> None:
        s = E.summarise([(1.0, 50.0)])
        self.assertEqual(s["n"], 1)
        self.assertEqual(s["above_69"]["n"], 0)
        self.assertIsNone(s["above_69"]["rmse"])


# ----------------------------------------------------------------------------------------------------------------------
# The three protocols on synthetic logs
# ----------------------------------------------------------------------------------------------------------------------
def make_series(a: float, n: int = 120, cpu_pattern: Optional[Sequence[float]] = None, t_first: float = 50.0):
    cpu = list(cpu_pattern) if cpu_pattern is not None else [0.0] * 40 + [100.0] * 50 + [0.0] * 30
    cpu = (cpu + [0.0] * n)[:n]
    temps = simulate(a, B0, TAU0, cpu, t_first)
    mems = [22.0] * n
    return temps, cpu, mems


class Protocols(Tmp):
    def load(self, temps: Sequence[float], cpu: Sequence[float], mems: Sequence[float]):
        path = write_jsonl(self.dir / "receiver_x.jsonl", receiver_records(temps, cpu, mems))
        return E.load_receiver_series(path)

    def test_one_step_is_exact_when_the_data_come_from_v0(self) -> None:
        temps, cpu, mems = make_series(A0)
        rx = self.load(temps, cpu, mems)
        obs = E.one_step_observations(E.load_v0(FROZEN_JSON), rx, (ms(0), ms(len(temps) - 1)))
        self.assertEqual(len(obs), len(temps) - 2)                    # the first sample has no cpu_utilization: its step has no load
        self.assertLess(max(abs(e) for e, _ in obs), 1e-9)

    def test_one_step_error_of_a_shifted_intercept_is_the_closed_form(self) -> None:
        # MODEL: data from a' = a0 + 2; v0 predicts from the same actual T, so error = (1-e^{-dt/tau}) * (a0 - a') = -2(1-e^{-0.15})
        temps, cpu, mems = make_series(A0 + 2.0)
        rx = self.load(temps, cpu, mems)
        obs = E.one_step_observations(E.load_v0(FROZEN_JSON), rx, (ms(0), ms(len(temps) - 1)))
        want = -2.0 * (1.0 - math.exp(-3.0 / 20.0))
        self.assertLess(max(abs(e - want) for e, _ in obs), 1e-9)

    def test_one_step_needs_origin_and_target_inside_the_span(self) -> None:
        temps, cpu, mems = make_series(A0)
        rx = self.load(temps, cpu, mems)
        obs = E.one_step_observations(E.load_v0(FROZEN_JSON), rx, (ms(10), ms(20)))      # readings 10..20 -> 10 steps
        self.assertEqual(len(obs), 10)

    def test_free_run_is_exact_over_a_phase_with_a_load_step_inside_it(self) -> None:
        temps, cpu, mems = make_series(A0)
        rx = self.load(temps, cpu, mems)
        seg = E.Segment("hold", "cpu", 100, ms(30), ms(90))          # the CPU steps from 0 to 100 at reading 40, inside
        obs = E.free_run_observations(E.load_v0(FROZEN_JSON), rx, seg)
        self.assertEqual(len(obs), 60)                                # readings 31..90; the origin (reading 30) is not scored
        self.assertLess(max(abs(e) for e, _ in obs), 1e-9)

    def test_free_run_drifts_when_the_data_are_not_from_v0_and_the_sign_is_prediction_minus_actual(self) -> None:
        # data hotter than v0 (a' = a0 + 5): at the end of a long full-load hold v0 sits below the data, so error < 0
        temps, cpu, mems = make_series(A0 + 5.0, cpu_pattern=[100.0] * 120)
        rx = self.load(temps, cpu, mems)
        seg = E.Segment("hold", "cpu", 100, ms(0), ms(119))
        obs = E.free_run_observations(E.load_v0(FROZEN_JSON), rx, seg)
        self.assertEqual(len(obs), 118)                               # origin = reading 1, the first one with a cpu reading before it
        self.assertLess(obs[-1][0], -1.0)
        self.assertTrue(all(e <= 1e-12 for e, _ in obs))

    def test_free_run_of_an_empty_or_one_reading_segment_has_no_observations(self) -> None:
        temps, cpu, mems = make_series(A0)
        rx = self.load(temps, cpu, mems)
        self.assertEqual(E.free_run_observations(E.load_v0(FROZEN_JSON), rx, E.Segment("x", "idle", 0, ms(5), ms(5))), [])
        self.assertEqual(E.free_run_observations(E.load_v0(FROZEN_JSON), rx, E.Segment("x", "idle", 0, ms(500), ms(600))), [])

    def test_horizon_pairs_are_exact_when_the_data_come_from_v0(self) -> None:
        temps, cpu, mems = make_series(A0)
        rx = self.load(temps, cpu, mems)
        by_h = E.horizon_observations(E.load_v0(FROZEN_JSON), rx, (ms(0), ms(len(temps) - 1)))
        self.assertEqual(sorted(by_h), [15, 30, 60, 120, 240, 300])
        for h, obs in by_h.items():
            self.assertGreater(len(obs), 0)
            self.assertLess(max(abs(e) for e, _ in obs), 1e-9, msg="h=%d" % h)

    def test_horizon_bias_in_a_steady_hot_series_is_the_closed_form(self) -> None:
        # MODEL: constant 100% load, data start at (and stay at) the steady state of a' = a0 + 5, so actual == T_ss'
        # and v0 predicts T_ss' * e^{-h/tau} + (1 - e^{-h/tau}) * T_ss, i.e. error -5 * (1 - e^{-h/tau}) for every pair.
        t_ss_hot = A0 + 5.0 + B0 * 100.0
        temps, cpu, mems = make_series(A0 + 5.0, n=200, cpu_pattern=[100.0] * 200, t_first=t_ss_hot)
        rx = self.load(temps, cpu, mems)
        by_h = E.horizon_observations(E.load_v0(FROZEN_JSON), rx, (ms(0), ms(199)))
        for h, obs in by_h.items():
            want = -5.0 * (1.0 - math.exp(-h / 20.0))
            self.assertLess(max(abs(e - want) for e, _ in obs), 1e-9, msg="h=%d" % h)

    def test_horizon_pairs_equal_the_committed_scorers_pairs(self) -> None:
        temps, cpu, mems = make_series(A0 + 3.0)
        rx = self.load(temps, cpu, mems)
        span = (ms(0), ms(len(temps) - 1))
        by_h = E.horizon_observations(E.load_v0(FROZEN_JSON), rx, span)
        pairs, _ = E.S.build_session_pairs(rx.temp, rx.cpu, span[0], span[1])
        model = E.load_v0(FROZEN_JSON)
        want = sorted(round(E.S.predict_v0(model, p) - p.t_target, 9) for p in pairs)
        got = sorted(round(e, 9) for obs in by_h.values() for e, _ in obs)
        self.assertEqual(got, want)


# ----------------------------------------------------------------------------------------------------------------------
# Phase logs, inventory, and the whole evaluation
# ----------------------------------------------------------------------------------------------------------------------
class Phases(Tmp):
    def test_stimulus_log_gives_segments_and_the_span(self) -> None:
        recs = stimulus_records([("idle_start", "idle", 0, ms(0), ms(40)), ("cpu100", "cpu", 100, ms(41), ms(90))], ms(95))
        path = write_jsonl(self.dir / "stimulus_x.jsonl", recs)
        segs, span = E.load_segments(path, "stimulus", None)
        self.assertEqual([(s.name, s.kind, s.level, s.start_ms, s.end_ms) for s in segs],
                         [("idle_start", "idle", 0, ms(0), ms(40)), ("cpu100", "cpu", 100, ms(41), ms(90))])
        self.assertEqual(span, (ms(0), ms(95)))

    def test_runner_log_uses_the_stop_request_as_the_phase_end_and_origin_after_moves_the_span_start(self) -> None:
        recs = runner_records([("idle_baseline", "idle", [], ms(0), ms(40)), ("A1_alone", "apps", ["A1"], ms(41), ms(90))], ms(100))
        path = write_jsonl(self.dir / "apps_x.jsonl", recs)
        segs, span = E.load_segments(path, "runner", None)
        self.assertEqual([(s.name, s.start_ms, s.end_ms) for s in segs], [("idle_baseline", ms(0), ms(40)), ("A1_alone", ms(41), ms(90))])
        self.assertEqual(segs[1].level, 1)
        self.assertEqual(span, (ms(0), ms(100)))
        _, span2 = E.load_segments(path, "runner", "idle_baseline")
        self.assertEqual(span2, (ms(40), ms(100)))                   # the scorer's span: from the baseline's stop request

    def test_unknown_origin_after_phase_is_an_error(self) -> None:
        recs = runner_records([("idle_baseline", "idle", [], ms(0), ms(40))], ms(100))
        path = write_jsonl(self.dir / "apps_x.jsonl", recs)
        with self.assertRaises(E.InputError):
            E.load_segments(path, "runner", "no_such_phase")

    def test_unknown_kind_is_an_error(self) -> None:
        path = write_jsonl(self.dir / "x.jsonl", [{"type": "start"}])
        with self.assertRaises(E.InputError):
            E.load_segments(path, "mystery", None)


class Evaluate(Tmp):
    def build(self, a: float = A0):
        temps, cpu, mems = make_series(a)
        n = len(temps)
        rx_path = write_jsonl(self.dir / "receiver_x.jsonl", receiver_records(temps, cpu, mems))
        phases = [("idle_start", "idle", 0, ms(0), ms(39)), ("cpu100", "cpu", 100, ms(40), ms(89)), ("rest", "idle", 0, ms(90), ms(n - 1))]
        st_path = write_jsonl(self.dir / "stimulus_x.jsonl", stimulus_records(phases, ms(n - 1)))
        spec = E.Spec("synthetic", rx_path.name, E.sha256_file(rx_path), st_path.name, "stimulus", E.sha256_file(st_path), None, "fixture")
        return spec, temps, cpu, mems

    def test_inventory_fields_by_hand(self) -> None:
        spec, temps, cpu, mems = self.build()
        rep = E.evaluate_dataset(E.load_v0(FROZEN_JSON), self.dir, spec)
        inv = rep["inventory"]
        self.assertEqual(inv["receiver_sha256"], hashlib.sha256((self.dir / spec.receiver).read_bytes()).hexdigest())
        self.assertEqual(inv["sample_records"], 120)
        self.assertEqual(inv["paired_samples"], 119)                 # the first sample has no cpu_utilization
        self.assertEqual(inv["temperature_readings"], 120)
        self.assertAlmostEqual(inv["temperature_c"]["min"], min(temps), places=12)
        self.assertAlmostEqual(inv["temperature_c"]["max"], max(temps), places=12)
        self.assertEqual(inv["cpu_pct"], {"min": 0.0, "max": 100.0})
        self.assertEqual(inv["memory_pct"], {"min": 22.0, "max": 22.0})
        self.assertEqual(inv["sampling_interval_s"]["median"], 3.0)
        self.assertEqual(inv["sampling_interval_s"]["max"], 3.0)
        self.assertEqual([p["name"] for p in inv["phases"]], ["idle_start", "cpu100", "rest"])

    def test_report_per_phase_rows_and_exactness_on_v0_data(self) -> None:
        spec, *_ = self.build()
        rep = E.evaluate_dataset(E.load_v0(FROZEN_JSON), self.dir, spec)
        self.assertEqual([r["name"] for r in rep["phases"]], ["idle_start", "cpu100", "rest"])
        for row in rep["phases"]:
            self.assertLess(abs(row["free_run"]["rmse"]), 1e-9)
        for key in ("one_step", "free_run"):
            self.assertLess(rep["protocols"][key]["rmse"], 1e-9)
        self.assertLess(rep["protocols"]["horizon_pairs"]["pooled"]["rmse"], 1e-9)
        self.assertEqual(sorted(int(h) for h in rep["protocols"]["horizon_pairs"]["per_horizon"]), [15, 30, 60, 120, 240, 300])

    def test_pooled_horizon_summary_is_the_pool_of_the_per_horizon_pairs(self) -> None:
        spec, *_ = self.build(A0 + 2.0)
        rep = E.evaluate_dataset(E.load_v0(FROZEN_JSON), self.dir, spec)
        hp = rep["protocols"]["horizon_pairs"]
        total = sum(v["n"] for v in hp["per_horizon"].values())
        self.assertEqual(hp["pooled"]["n"], total)
        weighted = math.fsum(v["n"] * v["mean_error"] for v in hp["per_horizon"].values()) / total
        self.assertAlmostEqual(hp["pooled"]["mean_error"], weighted, places=10)

    def test_a_hotter_dataset_gives_a_negative_mean_error(self) -> None:
        spec, *_ = self.build(A0 + 5.0)
        rep = E.evaluate_dataset(E.load_v0(FROZEN_JSON), self.dir, spec)
        self.assertLess(rep["protocols"]["horizon_pairs"]["pooled"]["mean_error"], 0.0)
        self.assertLess(rep["protocols"]["free_run"]["mean_error"], 0.0)

    def test_idle_only_dataset_without_a_phase_log_is_one_segment(self) -> None:
        temps, cpu, mems = make_series(A0, cpu_pattern=[0.0] * 120)
        rx_path = write_jsonl(self.dir / "receiver_y.jsonl", receiver_records(temps, cpu, mems))
        spec = E.Spec("idle", rx_path.name, E.sha256_file(rx_path), None, None, None, None, "fixture")
        rep = E.evaluate_dataset(E.load_v0(FROZEN_JSON), self.dir, spec)
        self.assertEqual([r["name"] for r in rep["phases"]], ["whole_log"])
        self.assertLess(rep["protocols"]["free_run"]["rmse"], 1e-9)

    def test_input_with_a_different_hash_than_pinned_is_refused(self) -> None:
        spec, *_ = self.build()
        bad = spec._replace(receiver_sha256="0" * 64)
        with self.assertRaises(E.InputError):
            E.evaluate_dataset(E.load_v0(FROZEN_JSON), self.dir, bad)

    def test_evaluating_a_holdout_named_input_is_refused_before_anything_is_read(self) -> None:
        spec = E.Spec("h", "thu_logger.jsonl", None, None, None, None, None, "fixture")
        with self.assertRaises(E.HoldoutError):
            E.evaluate_dataset(E.load_v0(FROZEN_JSON), self.dir, spec)
        spec2 = E.Spec("h", "receiver_x.jsonl", None, "thu_events.jsonl", "stimulus", None, None, "fixture")
        with self.assertRaises(E.HoldoutError):
            E.evaluate_dataset(E.load_v0(FROZEN_JSON), self.dir, spec2)


class Cli(Evaluate):
    def test_main_writes_a_json_report_and_leaves_the_inputs_unchanged(self) -> None:
        spec, *_ = self.build()
        before = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in self.dir.glob("*.jsonl")}
        out = self.dir / "out" / "report.json"
        rc = E.main(["--runs-dir", str(self.dir), "--out", str(out)], registry=[spec])
        self.assertEqual(rc, 0)
        rep = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(rep["v0"]["sha256"], hashlib.sha256(FROZEN_JSON.read_bytes()).hexdigest())
        self.assertEqual([d["dataset"] for d in rep["datasets"]], ["synthetic"])
        after = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in self.dir.glob("*.jsonl")}
        self.assertEqual(before, after)

    def test_main_refuses_to_write_inside_the_protected_run_folders(self) -> None:
        spec, *_ = self.build()
        for folder in ("_pi_runs", "_formula"):
            out = self.dir / folder / "report.json"
            with self.assertRaises(E.InputError):
                E.main(["--runs-dir", str(self.dir), "--out", str(out)], registry=[spec])
            self.assertFalse(out.exists())

    def test_main_refuses_to_overwrite_an_existing_report(self) -> None:
        spec, *_ = self.build()
        out = self.dir / "report.json"
        out.write_text("keep me", encoding="utf-8")
        with self.assertRaises(E.InputError):
            E.main(["--runs-dir", str(self.dir), "--out", str(out)], registry=[spec])
        self.assertEqual(out.read_text(encoding="utf-8"), "keep me")


if __name__ == "__main__":
    unittest.main()
