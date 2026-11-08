"""Tests of scripts/describe_pi_hold_traces.py, the read-only descriptor of the heating and cooling traces of the Pi run-1
data. It fits nothing. Every input here is a FIXTURE built in this file; no file of notes/_pi_runs/ is opened. Numbers are
worked out by hand where possible (marked HAND) or by an independent re-computation written in this file (marked INDEP).
"""
from __future__ import annotations

import ast
import contextlib
import hashlib
import importlib.util
import io
import json
import math
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any, Dict, List, NamedTuple, Optional, Tuple

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "describe_pi_hold_traces.py"


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


D = _load(SCRIPT, "describe_pi_hold_traces_under_test")

T0_MS = 1_700_000_000_000
STEP = 0.538


class R(NamedTuple):
    t_ms: int
    value: float


class Ph(NamedTuple):
    name: str
    start_ms: int


def series(pairs: List[Tuple[int, float]]):
    return D.Series([R(t, v) for t, v in pairs])


# ----------------------------------------------------------------------------------------------------------------------
class NearestReadingTests(unittest.TestCase):
    def test_nearest_reading_within_the_limit(self):
        s = series([(0, 1.0), (3000, 2.0), (6000, 3.0)])
        self.assertEqual(s.nearest(3100).value, 2.0)
        self.assertEqual(s.nearest(4400).value, 2.0)          # 1.4 s from 3000, 1.6 s from 6000
        self.assertEqual(s.nearest(4600).value, 3.0)

    def test_the_limit_of_1_5_s_is_inclusive(self):
        s = series([(0, 1.0), (10_000, 2.0)])
        self.assertEqual(s.nearest(1500).value, 1.0)
        self.assertIsNone(s.nearest(1501))
        self.assertEqual(s.nearest(8500).value, 2.0)
        self.assertIsNone(s.nearest(8499))

    def test_equally_near_readings_take_the_earlier_one(self):
        s = series([(0, 1.0), (3000, 2.0)])
        self.assertEqual(s.nearest(1500).value, 1.0)

    def test_no_reading_in_reach_is_none(self):
        s = series([(0, 1.0), (10_000, 2.0)])
        self.assertIsNone(s.nearest(5000))
        self.assertIsNone(series([]).nearest(0))

    def test_trace_gives_none_where_there_is_no_reading(self):
        s = series([(0, 50.0), (3000, 51.0), (30_000, 60.0)])
        tr = D.trace(s, 0, (0, 3, 15, 30))
        self.assertEqual([(t["offset_s"], t["value"]) for t in tr], [(0, 50.0), (3, 51.0), (15, None), (30, 60.0)])
        self.assertEqual(tr[0]["reading_offset_s"], 0.0)
        self.assertIsNone(tr[2]["reading_offset_s"])

    def test_the_trace_is_taken_from_the_phase_start(self):
        s = series([(100_000, 50.0), (103_000, 52.0)])
        tr = D.trace(s, 100_000, (0, 3))
        self.assertEqual([t["value"] for t in tr], [50.0, 52.0])


class SlopeTests(unittest.TestCase):
    def ramp(self, rate=0.04, step_ms=3000, n=31):
        return series([(i * step_ms, 50.0 + rate * i * step_ms / 1000.0) for i in range(n)])

    def test_last_30_s_slope_of_a_straight_ramp(self):
        # HAND: readings 0..90 s every 3 s; window [60 s, 90 s) holds 60, 63, ..., 87 s: 10 readings, slope 0.04 C/s
        out = D.last_window_slope(self.ramp(), 90_000, 30)
        self.assertEqual(out["n"], 10)
        self.assertAlmostEqual(out["ls_slope_c_per_s"], 0.04, places=12)
        self.assertAlmostEqual(out["endpoint_slope_c_per_s"], 0.04, places=12)

    def test_only_the_last_30_s_count(self):
        pairs = [(i * 3000, 50.0 + (0.3 * i * 3 if i * 3 <= 60 else 0.3 * 60 + 0.04 * (i * 3 - 60))) for i in range(31)]
        out = D.last_window_slope(series(pairs), 90_000, 30)
        self.assertAlmostEqual(out["ls_slope_c_per_s"], 0.04, places=9)

    def test_a_reading_at_the_end_of_the_phase_is_not_in_its_window(self):
        out = D.last_window_slope(series([(60_000, 1.0), (75_000, 2.0), (89_999, 3.0), (90_000, 100.0)]), 90_000, 30)
        self.assertEqual(out["n"], 3)

    def test_a_reading_exactly_30_s_before_the_end_is_in_the_window(self):
        out = D.last_window_slope(series([(60_000, 1.0), (75_000, 2.0)]), 90_000, 30)
        self.assertEqual(out["n"], 2)

    def test_least_squares_differs_from_the_endpoints_when_the_ramp_is_bumpy(self):
        # HAND: t = 0, 1, 2 s, values 0, 2, 1: LS slope = 0.5; endpoint slope = 0.5 too; with 0, 0, 3 -> LS 1.5, endpoints 1.5;
        # with 0, 3, 0 the LS slope is 0 and the endpoint slope is 0; use 0, 3, 2: LS slope 1.0, endpoints 1.0 -> use 4 points
        # t = 0..3, values 0, 3, 0, 3: LS slope = 0.6, endpoint slope = 1.0
        s = series([(0, 0.0), (1000, 3.0), (2000, 0.0), (3000, 3.0)])
        out = D.last_window_slope(s, 4000, 4)
        self.assertAlmostEqual(out["ls_slope_c_per_s"], 0.6, places=12)
        self.assertAlmostEqual(out["endpoint_slope_c_per_s"], 1.0, places=12)

    def test_fewer_than_two_readings_gives_none(self):
        out = D.last_window_slope(series([(80_000, 1.0)]), 90_000, 30)
        self.assertEqual(out["n"], 1)
        self.assertIsNone(out["ls_slope_c_per_s"])
        self.assertIsNone(out["endpoint_slope_c_per_s"])


class CountAndMaximumTests(unittest.TestCase):
    def test_counts_use_at_or_above(self):
        s = series([(0, 68.99), (3000, 69.0), (6000, 69.5), (9000, 70.0), (12000, 70.908)])
        self.assertEqual(D.count_at_or_above(s, 69.0), 4)
        self.assertEqual(D.count_at_or_above(s, 70.0), 2)
        self.assertEqual(D.count_at_or_above(s, 71.0), 0)

    def test_maximum_and_its_offset_into_its_phase(self):
        phases = [Ph("a", 0), Ph("b", 100_000), Ph("c", 200_000)]
        s = series([(10_000, 60.0), (150_000, 70.0), (203_500, 70.908), (230_000, 65.0)])
        out = D.maximum_reading(s, phases)
        self.assertEqual(out["value"], 70.908)
        self.assertEqual(out["phase"], "c")
        self.assertAlmostEqual(out["offset_s"], 3.5)
        self.assertEqual(out["n_equal_to_maximum"], 1)

    def test_a_maximum_on_a_phase_boundary_belongs_to_the_phase_that_starts_there(self):
        phases = [Ph("hold", 0), Ph("rest", 90_000)]
        out = D.maximum_reading(series([(60_000, 69.0), (90_000, 70.908)]), phases)
        self.assertEqual((out["phase"], out["offset_s"]), ("rest", 0.0))

    def test_repeated_maximum_is_counted_and_the_first_is_reported(self):
        phases = [Ph("a", 0)]
        out = D.maximum_reading(series([(1000, 5.0), (2000, 9.0), (3000, 9.0)]), phases)
        self.assertEqual(out["time_ms"], 2000)
        self.assertEqual(out["n_equal_to_maximum"], 2)


class QuantisationTests(unittest.TestCase):
    def test_step_is_the_smallest_positive_difference_and_lattice_values_all_fit(self):
        values = [round(47.0 + STEP * k, 3) for k in (0, 1, 2, 4, 5)]
        out = D.quantisation(values + values)            # repeated values are not distinct
        self.assertAlmostEqual(out["step"], STEP, places=9)
        self.assertEqual(out["n_differences"], 4)
        self.assertEqual(out["n_on_multiples"], 4)
        self.assertEqual(out["fraction_on_multiples"], 1.0)

    def test_a_value_off_the_lattice_lowers_the_fraction(self):
        # HAND: sorted distinct 0, 0.538, 1.076, 1.9 -> differences 0.538, 0.538, 0.824 -> 0.824 is 0.252 from 2 steps: not a multiple
        out = D.quantisation([0.0, 0.538, 1.076, 1.9])
        self.assertAlmostEqual(out["step"], 0.538, places=9)
        self.assertEqual(out["n_differences"], 3)
        self.assertEqual(out["n_on_multiples"], 2)
        self.assertAlmostEqual(out["fraction_on_multiples"], 2.0 / 3.0)

    def test_the_tolerance_is_0_01_c(self):
        on = D.quantisation([0.0, 0.538, 1.076 + 0.0099])
        off = D.quantisation([0.0, 0.538, 1.076 + 0.0101])
        self.assertEqual(on["n_on_multiples"], 2)
        self.assertEqual(off["n_on_multiples"], 1)

    def test_exactly_0_01_c_from_a_multiple_still_counts(self):
        out = D.quantisation([0.0, 0.538, 1.076 + 0.01])
        self.assertEqual(out["n_on_multiples"], 2)

    def test_a_larger_multiple_counts(self):
        out = D.quantisation([0.0, 0.538, 0.538 * 4])
        self.assertEqual(out["n_on_multiples"], 2)

    def test_fewer_than_two_distinct_values_is_none(self):
        self.assertIsNone(D.quantisation([50.0, 50.0]))
        self.assertIsNone(D.quantisation([]))

    def test_float_noise_does_not_make_values_distinct(self):
        out = D.quantisation([50.0, 50.0 + 1e-12, 50.538])
        self.assertEqual(out["n_differences"], 1)


# ----------------------------------------------------------------------------------------------------------------------
def write_jsonl(path: Path, records: List[Dict[str, Any]]) -> Path:
    with open(path, "wb") as fh:
        for rec in records:
            fh.write((json.dumps(rec) + "\n").encode("utf-8"))
    return path


def lattice(value: float) -> float:
    return round(round((value - 47.0) / STEP) * STEP + 47.0, 3)


class Fixture:
    """Idle, then four holds (25, 50, 75, 100 %) of 90 s each followed by a 30 s rest, twice. Temperature: a fast rise
    (time constant 20 s) plus a slow ramp in each hold, a fall in each rest, all snapped to a 0.538 C lattice."""

    def __init__(self, tmp: Path) -> None:
        self.tmp = tmp
        self.phases: List[Dict[str, Any]] = []
        t = T0_MS + 60_000
        self.phases.append({"name": "idle_start", "kind": "idle", "level": 0, "start": t, "end": t + 60_000})
        t += 60_000
        for rep in (1, 2):
            for level in (25, 50, 75, 100):
                self.phases.append({"name": "cpu%d_r%d" % (level, rep), "kind": "cpu", "level": level, "start": t + 14, "end": t + 90_000 + 14})
                t += 90_000
                self.phases.append({"name": "rest_cpu%d_r%d" % (level, rep), "kind": "idle", "level": 0, "start": t + 28, "end": t + 30_000 + 28})
                t += 30_000
        self.end_ms = t + 50
        self.times: List[int] = []
        self.temps: List[float] = []
        temp = 48.0
        k = 0
        while T0_MS + k * 3000 < self.end_ms + 30_000:
            tm = T0_MS + k * 3000 + ((k * 7) % 11 - 5)
            ph = self.phase_at(tm)
            if ph is None or ph["kind"] == "idle" and ph["name"] == "idle_start":
                temp = 48.0
            elif ph["kind"] == "cpu":
                x = (tm - ph["start"]) / 1000.0
                self.hold_start_temp = getattr(self, "hold_start_temp", {})
                base = self.hold_start_temp.setdefault(ph["name"], temp)
                temp = base + (ph["level"] / 100.0) * (14.0 * (1 - math.exp(-x / 20.0)) + 0.04 * x)
            else:
                temp = max(48.0, temp - 0.35 * 3.0 * (0.5 if temp < 55 else 1.0))
            self.times.append(tm)
            self.temps.append(lattice(temp))
            k += 1
        self.receiver = tmp / "receiver.jsonl"
        self.stimulus = tmp / "stimulus.jsonl"
        self.write()

    def phase_at(self, t_ms: int) -> Optional[Dict[str, Any]]:
        got = None
        for p in self.phases:
            if p["start"] <= t_ms:
                got = p
        return got

    def write(self) -> None:
        recs: List[Dict[str, Any]] = [{"type": "start", "started_at_ms": T0_MS}]
        for k, (tm, v) in enumerate(zip(self.times, self.temps)):
            recs.append({"type": "sample", "session_id": "s1", "seq": k, "status": "applied", "sent_at_ms": tm + 5,
                         "received_at_ms": tm + 9, "measurements": {"cpu_temperature_c": {"value": v, "measured_at_ms": tm},
                                                                    "memory_utilization": {"value": 22.0, "measured_at_ms": tm - 1}}})
        write_jsonl(self.receiver, recs)
        srecs: List[Dict[str, Any]] = [{"type": "start", "format": 1, "t_epoch_ms": self.phases[0]["start"]}]
        for i, p in enumerate(self.phases):
            srecs.append({"type": "phase_start", "index": i, "name": p["name"], "kind": p["kind"], "level": p["level"], "duration_s": 90, "t_epoch_ms": p["start"]})
            srecs.append({"type": "phase_end", "index": i, "name": p["name"], "kind": p["kind"], "level": p["level"], "status": "completed", "t_epoch_ms": p["end"]})
        srecs.append({"type": "end", "reason": "completed", "phases_completed": len(self.phases), "t_epoch_ms": self.end_ms})
        write_jsonl(self.stimulus, srecs)

    def fit_json(self, path: Path) -> Path:
        doc = {"analysis": {"fits": {k: {"M1": {"a": a, "b": b, "tau": 20.0, "usable": True}} for k, a, b in
                                     (("R1", 52.0, 0.16), ("R2", 53.0, 0.16), ("both", 52.5, 0.16))}}}
        path.write_text(json.dumps(doc), encoding="utf-8")
        return path


def run_main(argv: List[str]) -> Tuple[int, str]:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
        code = D.main(argv)
    return code, buf.getvalue()


class MainTests(unittest.TestCase):
    def setUp(self) -> None:
        self._td = tempfile.TemporaryDirectory()
        self.addCleanup(self._td.cleanup)
        self.tmp = Path(self._td.name)
        self.fx = Fixture(self.tmp)
        self.base = ["--receiver", str(self.fx.receiver), "--stimulus", str(self.fx.stimulus)]

    def doc(self, extra: Optional[List[str]] = None) -> Tuple[Dict[str, Any], str]:
        out = self.tmp / ("o%d.json" % len(list(self.tmp.iterdir())))
        code, text = run_main(self.base + ["--out", str(out)] + (extra or []))
        self.assertEqual(code, 0, text)
        return json.loads(out.read_text(encoding="utf-8")), text

    def test_hashes_of_both_inputs_and_of_the_script_are_recorded_and_printed(self):
        doc, text = self.doc()
        r = hashlib.sha256(self.fx.receiver.read_bytes()).hexdigest()
        s = hashlib.sha256(self.fx.stimulus.read_bytes()).hexdigest()
        self.assertEqual(doc["inputs"]["receiver"]["sha256"], r)
        self.assertEqual(doc["inputs"]["stimulus"]["sha256"], s)
        self.assertEqual(doc["script"]["sha256"], hashlib.sha256(SCRIPT.read_bytes()).hexdigest())
        self.assertIn(r, text)
        self.assertIn(s, text)

    def test_a_trace_for_every_hold_of_both_repeats_at_the_stated_offsets(self):
        doc, text = self.doc()
        self.assertEqual(sorted(doc["holds"]), sorted("cpu%d_r%d" % (l, r) for l in (25, 50, 75, 100) for r in (1, 2)))
        for name, h in doc["holds"].items():
            self.assertEqual([t["offset_s"] for t in h["trace"]], [0, 10, 20, 30, 45, 60, 75, 90])
        # INDEP: the value at 20 s in cpu100_r1 is the fixture reading nearest to start + 20 s
        p = [p for p in self.fx.phases if p["name"] == "cpu100_r1"][0]
        want = min(zip(self.fx.times, self.fx.temps), key=lambda tv: (abs(tv[0] - (p["start"] + 20_000)), tv[0]))
        self.assertEqual(doc["holds"]["cpu100_r1"]["trace"][2]["value"], want[1])

    def test_rest_traces_are_only_for_the_rests_after_100_percent(self):
        doc, _ = self.doc()
        self.assertEqual(sorted(doc["rests_after_cpu100"]), ["rest_cpu100_r1", "rest_cpu100_r2"])
        for r in doc["rests_after_cpu100"].values():
            self.assertEqual([t["offset_s"] for t in r["trace"]], [0, 5, 10, 15, 20, 30])

    def test_a_missing_reading_is_printed_as_none(self):
        recs = []
        with open(self.fx.receiver, "rb") as fh:
            recs = [json.loads(l) for l in fh if l.strip()]
        # drop every sample whose time lies within the first 20 s of cpu100_r1 so offsets 10 and 20 have no reading in reach
        p = [p for p in self.fx.phases if p["name"] == "cpu100_r1"][0]
        keep = [r for r in recs if r["type"] != "sample" or not (p["start"] + 5000 < r["measurements"]["cpu_temperature_c"]["measured_at_ms"] < p["start"] + 25_000)]
        for i, r in enumerate([r for r in keep if r["type"] == "sample"]):
            r["seq"] = i
        write_jsonl(self.fx.receiver, keep)
        doc, text = self.doc()
        values = {t["offset_s"]: t["value"] for t in doc["holds"]["cpu100_r1"]["trace"]}
        self.assertIsNone(values[10])
        self.assertIsNone(values[20])
        self.assertIsNotNone(values[0])
        self.assertIn("none", text)

    def test_slopes_counts_and_maximum_match_an_independent_computation(self):
        doc, _ = self.doc()
        temps, times = self.fx.temps, self.fx.times
        self.assertEqual(doc["counts"]["at_or_above_69_0"], sum(1 for v in temps if v >= 69.0))
        self.assertEqual(doc["counts"]["at_or_above_70_0"], sum(1 for v in temps if v >= 70.0))
        i = temps.index(max(temps))
        mx = doc["maximum"]
        self.assertEqual((mx["value"], mx["time_ms"]), (temps[i], times[i]))
        ph = self.fx.phase_at(times[i])
        self.assertEqual(mx["phase"], ph["name"])
        self.assertAlmostEqual(mx["offset_s"], (times[i] - ph["start"]) / 1000.0)
        p = [p for p in self.fx.phases if p["name"] == "cpu100_r2"][0]
        first_t = next(t for t in times if t >= p["end"] - 30_000)
        win = [((t - first_t) / 1000.0, v) for t, v in zip(times, temps) if p["end"] - 30_000 <= t < p["end"]]      # relative seconds: no epoch-size cancellation
        mt = sum(t for t, _ in win) / len(win)
        mv = sum(v for _, v in win) / len(win)
        slope = sum((t - mt) * (v - mv) for t, v in win) / sum((t - mt) ** 2 for t, _ in win)
        self.assertAlmostEqual(doc["holds"]["cpu100_r2"]["slope_last_30_s"]["ls_slope_c_per_s"], slope, places=12)
        self.assertEqual(doc["holds"]["cpu100_r2"]["slope_last_30_s"]["n"], len(win))

    def test_the_quantisation_step_of_the_fixture_is_found(self):
        doc, _ = self.doc()
        q = doc["quantisation"]
        self.assertAlmostEqual(q["step"], STEP, places=3)
        self.assertEqual(q["fraction_on_multiples"], 1.0)

    def test_fit_json_values_are_read_and_the_plateau_sentence_is_printed(self):
        fit = self.fx.fit_json(self.tmp / "fit.json")
        doc, text = self.doc(["--fit-json", str(fit)])
        ss = doc["fit_json"]["t_ss_at_100pct_cpu"]
        self.assertAlmostEqual(ss["R1"], 52.0 + 16.0)
        self.assertAlmostEqual(ss["R2"], 53.0 + 16.0)
        self.assertAlmostEqual(ss["both"], 52.5 + 16.0)
        self.assertEqual(doc["fit_json"]["sha256"], hashlib.sha256(fit.read_bytes()).hexdigest())
        self.assertIn(D.T_SS_STATEMENT, text.splitlines())
        self.assertEqual(D.T_SS_STATEMENT, "T_ss here is the plateau of the fitted single-timescale model; it is not a measured steady state")
        self.assertIn("maximum reading", text)
        self.assertEqual(doc["fit_json"]["readings_at_or_above"]["R1"], sum(1 for v in self.fx.temps if v >= 68.0))

    def test_without_fit_json_there_is_no_comparison_and_no_failure(self):
        doc, text = self.doc()
        self.assertIsNone(doc["fit_json"])

    def test_nothing_is_fitted_and_the_status_says_so(self):
        doc, text = self.doc()
        self.assertIn("DESCRIPTIVE", doc["status"])
        self.assertIn("nothing is fitted", doc["status"].lower())
        self.assertIn("DESCRIPTIVE", text)

    def test_inputs_are_not_modified(self):
        before = {p.name: p.read_bytes() for p in (self.fx.receiver, self.fx.stimulus)}
        self.doc()
        self.assertEqual(before, {p.name: p.read_bytes() for p in (self.fx.receiver, self.fx.stimulus)})

    def test_an_existing_out_file_is_never_overwritten(self):
        out = self.tmp / "keep.json"
        out.write_text("KEEP", encoding="utf-8")
        code, text = run_main(self.base + ["--out", str(out)])
        self.assertEqual(code, 2, text)
        self.assertEqual(out.read_text(encoding="utf-8"), "KEEP")

    def test_a_second_run_cannot_overwrite_the_first(self):
        out = self.tmp / "o.json"
        self.assertEqual(run_main(self.base + ["--out", str(out)])[0], 0)
        first = out.read_bytes()
        self.assertEqual(run_main(self.base + ["--out", str(out)])[0], 2)
        self.assertEqual(out.read_bytes(), first)

    def test_nothing_is_written_under_a_pi_runs_directory(self):
        runs = self.tmp / "_pi_runs"
        runs.mkdir()
        code, text = run_main(self.base + ["--out", str(runs / "x.json")])
        self.assertEqual(code, 2, text)
        self.assertFalse((runs / "x.json").exists())

    def test_a_missing_input_is_exit_2(self):
        code, text = run_main(["--receiver", str(self.tmp / "nope.jsonl"), "--stimulus", str(self.fx.stimulus)])
        self.assertEqual(code, 2, text)

    def test_a_bad_fit_json_is_exit_2(self):
        bad = self.tmp / "bad.json"
        bad.write_text('{"analysis": {}}', encoding="utf-8")
        code, text = run_main(self.base + ["--fit-json", str(bad)])
        self.assertEqual(code, 2, text)

    def test_the_report_carries_no_claim_about_causes_or_validation(self):
        doc, text = self.doc()
        low = (text + json.dumps(doc)).lower()
        for phrase in ("will overheat", "will not overheat", "won't overheat", "is validated", "are validated", "because of the", "caused by"):
            self.assertNotIn(phrase, low)


# ----------------------------------------------------------------------------------------------------------------------
class StaticTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tree = ast.parse(SCRIPT.read_text(encoding="utf-8"))

    def imports(self):
        found = set()
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Import):
                found |= {a.name.split(".")[0] for a in node.names}
            elif isinstance(node, ast.ImportFrom) and node.module:
                found.add(node.module.split(".")[0])
        return found

    def test_no_network_or_process_modules(self):
        forbidden = {"socket", "urllib", "http", "ftplib", "smtplib", "ssl", "subprocess", "requests", "asyncio", "multiprocessing",
                     "ctypes", "os", "shutil", "webbrowser", "threading"}
        self.assertEqual(self.imports() & forbidden, set())

    def test_only_the_standard_library(self):
        self.assertEqual(self.imports() - set(sys.stdlib_module_names) - {"__future__"}, set())

    def test_files_are_opened_for_reading_bytes_or_exclusive_creation_only(self):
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

    def test_no_other_way_of_writing_deleting_or_running(self):
        banned = {"write_text", "write_bytes", "unlink", "rename", "replace", "rmdir", "mkdir", "remove", "touch", "system", "popen",
                  "Popen", "check_output", "rmtree", "truncate", "chmod"}
        attrs = {n.attr for n in ast.walk(self.tree) if isinstance(n, ast.Attribute)}
        self.assertEqual(attrs & banned, set())

    def test_nothing_from_the_fit_is_called(self):
        names = {n.attr for n in ast.walk(self.tree) if isinstance(n, ast.Attribute)} | {n.id for n in ast.walk(self.tree) if isinstance(n, ast.Name)}
        for forbidden in ("fit_model", "analyse", "ols", "predict_pair", "predict_trajectory", "build_pairs", "compute_anchors"):
            self.assertNotIn(forbidden, names)


if __name__ == "__main__":
    unittest.main()
