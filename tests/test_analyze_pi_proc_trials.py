"""scripts/analyze_pi_proc_trials.py: offline analysis of the logger file and the runner's event log.

ALL DATA IN THIS FILE IS SYNTHETIC OR HAND-MADE (tests/synthetic_proc_trials.py runs the real runner against a fake Pi and
samples a logger-shaped file from the same made-up timeline). Nothing here is a measurement and no output of these tests is
ever committed as a result. The analysis must label such data SYNTHETIC in its output.
"""
from __future__ import annotations

import contextlib
import copy
import hashlib
import importlib.util
import io
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tests.synthetic_proc_trials import BASE_C, DEFAULT_RISES, EPOCH0_MS, simulate  # noqa: E402

SCRIPT = ROOT / "scripts" / "analyze_pi_proc_trials.py"
_spec = importlib.util.spec_from_file_location("analyze_pi_proc_trials_under_test", SCRIPT)
A = importlib.util.module_from_spec(_spec)
sys.modules["analyze_pi_proc_trials_under_test"] = A
_spec.loader.exec_module(A)

T0 = EPOCH0_MS + 1_000_000          # the run_start of a hand-made trial


def trial_by_id(report, trial_id):
    return [t for t in report["trials"] if t["id"] == trial_id][0]


# ---------------------------------------------------------------------------
# A hand-made single trial, to pin the window boundaries exactly
# ---------------------------------------------------------------------------
def hand(temp_fn, interval=1.0, first=-90, last=330, top_fn=None, program="A1", kind="cpu", expected="ffmpeg", trial_flags=(),
         trial_kind="program", synthetic=True, rest_incomplete=False):
    def ev(kind_, offset_s=0, **kw):
        e = {"type": kind_, "t_epoch_ms": T0 + int(offset_s * 1000), "t_mono_ns": 10 ** 12 + int(offset_s * 1e9)}
        e.update(kw)
        return e

    prog = program if trial_kind == "program" else None
    events = [
        ev("start", -400, format=1, n_trials=1, order=["T01"], programs={"A1": {"expected_comm": "ffmpeg", "kind": "cpu"},
                                                                         "A3": {"expected_comm": "dtw_memhold", "kind": "mem"}}),
        ev("opening_end", -360, baseline_c=BASE_C, n_readings=240),
        ev("trial_start", -60, index=0, id="T01", kind=trial_kind, program=prog, temp_c=BASE_C),
        ev("run_start", 0, index=0, id="T01", program=prog, control=trial_kind == "control", run_s=300),
        ev("run_end", 300, index=0, id="T01", program=prog, status="completed"),
        ev("rest_start", 305, index=0, id="T01"),
        ev("rest_end", 405, index=0, id="T01", reason="cap" if rest_incomplete else "criterion", rest_s=100.0, rest_incomplete=rest_incomplete),
        ev("trial_end", 405, index=0, id="T01", flags=list(trial_flags)),
        ev("end", 405, reason="completed", status="completed", trials_completed=1),
    ]
    if synthetic:
        events[0]["synthetic"] = True
    log = [{"schema_version": 1, "type": "start", "t_epoch_ms": T0 + first * 1000, "interval_s": interval, "synthetic": synthetic}]
    off = float(first)
    seq = 0
    while off <= last:
        top = top_fn(off) if top_fn else [{"pid": 9, "name": "ffmpeg", "cpu_pct": 25.0, "rss_pct": 3.0, "state": "R"}]
        log.append({"schema_version": 1, "type": "sample", "seq": seq, "t_epoch_ms": T0 + int(off * 1000), "warmup": False,
                    "temp_c": temp_fn(off), "cpu_pct": 25.5, "mem_pct": 28.0, "procs": {"n_active": 1}, "top": top,
                    "other": {"n": 5, "cpu_pct": 0.1}, "self": {"cpu_pct": 0.05, "children_cpu_pct": 0.0}, "unattributed_cpu_pct": 0.2})
        off += interval
        seq += 1
    return events, log


class WindowTests(unittest.TestCase):
    def test_pre_window_is_half_open_and_the_last_minute_is_closed(self):
        def temp(off):
            if off == 0:
                return 100.0                # at run_start: not part of the pre-window
            if off == 300:
                return 70.0                 # at run_start + 300 s: part of the last minute
            if off > 300:
                return 999.0                # after the run window: in neither
            if off >= 240:
                return 60.0
            return 50.0

        events, log = hand(temp)
        t = A.analyse(log, events)["trials"][0]
        self.assertEqual(t["pre_mean_c"], 50.0)
        self.assertAlmostEqual(t["last60_mean_c"], (60 * 60.0 + 70.0) / 61)
        self.assertAlmostEqual(t["temp_rise_300"], (60 * 60.0 + 70.0) / 61 - 50.0)

    def test_the_first_minute_slope_is_a_least_squares_line_in_degrees_per_minute(self):
        events, log = hand(lambda off: 50.0 + 0.1 * off if 0 <= off <= 60 else (50.0 if off < 0 else 56.0))
        self.assertAlmostEqual(A.analyse(log, events)["trials"][0]["slope_c_per_min"], 6.0)      # 0.1 C per second

    def test_the_slope_needs_at_least_15_readings(self):
        events, log = hand(lambda off: 50.0, interval=6.0)                     # 10 readings in the first minute
        t = A.analyse(log, events)["trials"][0]
        self.assertIsNone(t["slope_c_per_min"])
        self.assertNotIn("insufficient_data", t["hard_flags"])                 # the slope is secondary: its absence is not a hard flag

    def test_a_window_with_less_than_75_percent_of_its_samples_gives_no_metric_and_a_hard_flag(self):
        events, log = hand(lambda off: 50.0, interval=1.0)
        thinned = [r for r in log if r["type"] == "start" or not (240 <= (r["t_epoch_ms"] - T0) / 1000 <= 300) or (r["t_epoch_ms"] - T0) % 6000 == 0]
        t = A.analyse(thinned, events)["trials"][0]                            # about 10 of 60 expected in the last minute
        self.assertIsNone(t["temp_rise_300"])
        self.assertIn("insufficient_data", t["hard_flags"])
        self.assertFalse(t["valid"])

    def test_exactly_75_percent_is_enough(self):
        events, log = hand(lambda off: 50.0, interval=1.0)
        kept = [r for r in log if r["type"] == "start" or not (240 <= (r["t_epoch_ms"] - T0) / 1000 < 256)]    # 61 -> 45 left: 75 % of 60
        t = A.analyse(kept, events)["trials"][0]
        self.assertIsNotNone(t["temp_rise_300"])

    def test_null_temperatures_are_not_readings(self):
        events, log = hand(lambda off: None if 250 <= off <= 290 else 50.0)
        t = A.analyse(log, events)["trials"][0]
        self.assertIsNone(t["temp_rise_300"])
        self.assertIn("insufficient_data", t["hard_flags"])

    def test_a_gap_in_the_logger_data_inside_the_trial_is_a_hard_flag(self):
        events, log = hand(lambda off: 50.0, interval=1.0)
        gapped = [r for r in log if r["type"] == "start" or not (100 <= (r["t_epoch_ms"] - T0) / 1000 <= 108)]     # a 9 s hole, over 2.5 x 1 s
        t = A.analyse(gapped, events)["trials"][0]
        self.assertIn("gaps", t["hard_flags"])
        self.assertIsNotNone(t["temp_rise_300"])          # the metric exists; the flag says why it is not trusted

    def test_a_gap_outside_the_trial_window_is_not_a_flag(self):
        events, log = hand(lambda off: 50.0, interval=1.0)
        gapped = [r for r in log if r["type"] == "start" or not (320 <= (r["t_epoch_ms"] - T0) / 1000 <= 330)]
        self.assertNotIn("gaps", A.analyse(gapped, events)["trials"][0]["hard_flags"])

    def test_a_logger_that_started_after_the_pre_window_began_is_insufficient(self):
        events, log = hand(lambda off: 50.0, first=-20)
        t = A.analyse(log, events)["trials"][0]
        self.assertIn("insufficient_data", t["hard_flags"])


class SecondaryMetricsTests(unittest.TestCase):
    def test_means_over_the_window_that_starts_60_s_after_run_start(self):
        events, log = hand(lambda off: 50.0)
        for r in log[1:]:
            off = (r["t_epoch_ms"] - T0) / 1000
            r["cpu_pct"] = 99.0 if off < 60 else 20.0           # the first minute must not count
            r["mem_pct"] = 30.0
            r["procs"]["n_active"] = 3 if off >= 60 else 9
        t = A.analyse(log, events)["trials"][0]
        self.assertEqual((t["mean_cpu_pct"], t["mean_mem_pct"], t["mean_n_active"]), (20.0, 30.0, 3.0))

    def test_per_name_cpu_counts_a_name_missing_from_the_top_list_as_zero(self):
        def top(off):
            rows = [{"pid": 1, "name": "ffmpeg", "cpu_pct": 20.0, "rss_pct": 3.0, "state": "R"}]
            if int(off) % 2 == 0:
                rows.append({"pid": 2, "name": "sshd", "cpu_pct": 1.0, "rss_pct": 0.5, "state": "S"})
            return rows

        events, log = hand(lambda off: 50.0, top_fn=top)
        t = A.analyse(log, events)["trials"][0]
        self.assertEqual(t["per_name_cpu_pct"]["ffmpeg"], 20.0)
        self.assertAlmostEqual(t["per_name_cpu_pct"]["sshd"], 0.5, places=1)       # present in every second sample

    def test_two_processes_of_the_same_name_are_summed_within_a_sample(self):
        def top(off):
            return [{"pid": 1, "name": "ffmpeg", "cpu_pct": 12.0, "rss_pct": 3.0, "state": "R"},
                    {"pid": 2, "name": "ffmpeg", "cpu_pct": 8.0, "rss_pct": 3.0, "state": "R"}]

        events, log = hand(lambda off: 50.0, top_fn=top)
        self.assertEqual(A.analyse(log, events)["trials"][0]["per_name_cpu_pct"]["ffmpeg"], 20.0)

    def test_the_maximum_temperature_is_over_the_run_window_and_the_start_temperature_is_the_pre_window_mean(self):
        events, log = hand(lambda off: 55.0 if off == 123 else (52.0 if off < 0 else 53.0))
        t = A.analyse(log, events)["trials"][0]
        self.assertEqual(t["max_temp_c"], 55.0)
        self.assertEqual(t["start_temp_c"], 52.0)

    def test_the_raw_throttled_values_seen_are_listed_and_never_decoded(self):
        events, log = hand(lambda off: 50.0)
        for i, r in enumerate(log[1:]):
            r["hw"] = {"arm_clock_hz": 1400000000, "throttled_hex": "0x80000" if i % 2 else "0x0", "arm_clock_err": None, "throttled_err": None}
        t = A.analyse(log, events)["trials"][0]
        self.assertEqual(t["throttled_hex_seen"], ["0x0", "0x80000"])
        self.assertNotIn("under", json.dumps(t).lower())          # no interpretation of any bit


class GroundTruthTests(unittest.TestCase):
    def test_a_cpu_program_must_be_the_most_frequent_rank_one_name(self):
        events, log = hand(lambda off: 50.0)
        t = A.analyse(log, events)["trials"][0]
        self.assertEqual((t["top_name"], t["expected_comm"], t["top_name_share"]), ("ffmpeg", "ffmpeg", 1.0))
        self.assertNotIn("name_mismatch", t["hard_flags"])

    def test_a_different_most_frequent_name_is_a_hard_flag(self):
        events, log = hand(lambda off: 50.0, top_fn=lambda off: [{"pid": 7, "name": "python3", "cpu_pct": 25.0, "rss_pct": 3.0, "state": "R"}])
        t = A.analyse(log, events)["trials"][0]
        self.assertEqual(t["top_name"], "python3")
        self.assertIn("name_mismatch", t["hard_flags"])
        self.assertFalse(t["valid"])

    def test_a_minority_of_wrong_samples_does_not_flag_when_the_modal_name_is_right(self):
        def top(off):
            name = "python3" if int(off) % 4 == 0 else "ffmpeg"
            return [{"pid": 7, "name": name, "cpu_pct": 25.0, "rss_pct": 3.0, "state": "R"}]

        events, log = hand(lambda off: 50.0, top_fn=top)
        t = A.analyse(log, events)["trials"][0]
        self.assertEqual(t["top_name"], "ffmpeg")
        self.assertLess(t["top_name_share"], 1.0)
        self.assertNotIn("name_mismatch", t["hard_flags"])

    def test_the_first_10_seconds_are_not_part_of_the_check(self):
        def top(off):
            name = "python3" if off < 10 else "ffmpeg"
            return [{"pid": 7, "name": name, "cpu_pct": 25.0, "rss_pct": 3.0, "state": "R"}]

        events, log = hand(lambda off: 50.0, top_fn=top)
        self.assertEqual(A.analyse(log, events)["trials"][0]["top_name_share"], 1.0)

    def test_a_memory_program_is_judged_by_resident_memory_among_the_listed_processes(self):
        def top(off):
            return [{"pid": 1, "name": "sshd", "cpu_pct": 1.5, "rss_pct": 0.5, "state": "S"},          # more cpu, less memory
                    {"pid": 2, "name": "dtw_memhold", "cpu_pct": 0.9, "rss_pct": 17.0, "state": "S"}]

        events, log = hand(lambda off: 50.0, top_fn=top, program="A3", kind="mem", expected="dtw_memhold")
        t = A.analyse(log, events)["trials"][0]
        self.assertEqual((t["top_name"], t["expected_comm"]), ("dtw_memhold", "dtw_memhold"))
        self.assertNotIn("name_mismatch", t["hard_flags"])

    def test_a_memory_program_missing_from_the_list_is_a_mismatch(self):
        events, log = hand(lambda off: 50.0, top_fn=lambda off: [{"pid": 1, "name": "sshd", "cpu_pct": 1.5, "rss_pct": 0.5, "state": "S"}],
                           program="A3", kind="mem", expected="dtw_memhold")
        self.assertIn("name_mismatch", A.analyse(log, events)["trials"][0]["hard_flags"])

    def test_a_control_must_not_show_a_trial_program_as_its_top_process(self):
        events, log = hand(lambda off: 50.0, trial_kind="control")      # the default top list says ffmpeg is running
        t = A.analyse(log, events)["trials"][0]
        self.assertIn("control_contaminated", t["hard_flags"])
        events, log = hand(lambda off: 50.0, trial_kind="control",
                           top_fn=lambda off: [{"pid": 1, "name": "sshd", "cpu_pct": 0.3, "rss_pct": 0.5, "state": "S"}])
        t = A.analyse(log, events)["trials"][0]
        self.assertNotIn("control_contaminated", t["hard_flags"])
        self.assertTrue(t["valid"])


class RunnerFlagTests(unittest.TestCase):
    def test_flags_from_the_runner_are_carried_and_hard_ones_make_the_trial_invalid(self):
        for flag, hard in (("rest_incomplete", False), ("app_not_started", True), ("exited_early", True), ("guard", True), ("interrupted", True)):
            with self.subTest(flag):
                events, log = hand(lambda off: 50.0, trial_flags=[flag], rest_incomplete=flag == "rest_incomplete")
                t = A.analyse(log, events)["trials"][0]
                self.assertIn(flag, t["flags"])
                self.assertEqual(flag in t["hard_flags"], hard)
                self.assertEqual(t["valid"], not hard)

    def test_rest_length_and_rest_incomplete_come_from_the_rest_event(self):
        events, log = hand(lambda off: 50.0, rest_incomplete=True)
        t = A.analyse(log, events)["trials"][0]
        self.assertEqual((t["rest_s"], t["rest_incomplete"]), (100.0, True))
        self.assertIn("rest_incomplete", t["soft_flags"])

    def test_a_trial_that_never_started_is_listed_as_not_run(self):
        events, log = hand(lambda off: 50.0)
        events[0]["order"] = ["T01", "T02_never"]
        rep = A.analyse(log, events)
        never = trial_by_id(rep, "T02_never")
        self.assertIn("not_run", never["hard_flags"])
        self.assertFalse(never["valid"])

    def test_the_session_summary_lists_guard_stops_and_the_end_reason(self):
        events, log = hand(lambda off: 50.0)
        events.insert(-1, {"type": "guard_stop", "reason": "temperature", "reading": 80.0, "limit": 80.0, "phase": "run",
                           "program": "A1", "id": "T01", "t_epoch_ms": T0 + 100_000, "t_mono_ns": 1})
        events[-1]["reason"] = "guard_stop"
        s = A.analyse(log, events)["session"]
        self.assertEqual(s["end_reason"], "guard_stop")
        self.assertEqual(s["guard_stops"][0]["reason"], "temperature")
        self.assertEqual(s["baseline_c"], BASE_C)


# ---------------------------------------------------------------------------
# A whole simulated session
# ---------------------------------------------------------------------------
class WholeSessionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sim = simulate()
        cls.report = A.analyse(cls.sim.log, cls.sim.events)

    def test_the_simulation_itself_ran_to_the_end(self):
        self.assertEqual(self.sim.reason, "completed")
        self.assertEqual(len(self.sim.schedule["trials"]), 8)

    def test_every_planted_rise_is_recovered(self):
        for t, planned in zip(self.report["trials"], self.sim.schedule["trials"]):
            rises = DEFAULT_RISES["CTL" if planned["kind"] == "control" else planned["program"]]
            self.assertAlmostEqual(t["temp_rise_300"], rises[planned["block"] - 1], places=9, msg=t["id"])
            self.assertAlmostEqual(t["start_temp_c"], BASE_C, places=9, msg=t["id"])

    def test_every_planted_slope_is_recovered(self):
        for t, planned in zip(self.report["trials"], self.sim.schedule["trials"]):
            rises = DEFAULT_RISES["CTL" if planned["kind"] == "control" else planned["program"]]
            self.assertAlmostEqual(t["slope_c_per_min"], rises[planned["block"] - 1] / 2.0, places=9, msg=t["id"])

    def test_no_trial_is_flagged_in_a_clean_session(self):
        for t in self.report["trials"]:
            self.assertEqual(t["hard_flags"], [], t["id"])
            self.assertTrue(t["valid"], t["id"])

    def test_the_trial_order_is_the_schedule_order(self):
        self.assertEqual([t["id"] for t in self.report["trials"]], [t["id"] for t in self.sim.schedule["trials"]])
        self.assertEqual([t["position"] for t in self.report["trials"]], list(range(8)))

    def test_program_summaries(self):
        by = {p["program"]: p for p in self.report["programs"]}
        self.assertEqual(sorted(by), ["A1", "A2", "A3"])
        self.assertAlmostEqual(by["A1"]["mean_rise"], 9.1)
        self.assertAlmostEqual(by["A1"]["range"], 0.2)
        self.assertAlmostEqual(by["A3"]["mean_rise"], 4.05)
        self.assertAlmostEqual(by["A3"]["range"], 0.1)
        self.assertEqual((by["A1"]["n_trials"], by["A1"]["n_valid"]), (2, 2))
        self.assertEqual(by["A1"]["expected_comm"], "ffmpeg")

    def test_control_drift_is_the_largest_absolute_control_rise(self):
        c = self.report["control"]
        self.assertEqual(c["n_valid"], 2)
        self.assertAlmostEqual(c["drift"], 0.2)

    def test_the_claim_rule_with_the_planted_numbers(self):
        pairs = {(p["a"], p["b"]): p for p in self.report["pairs"]}
        a1_a2 = pairs[("A1", "A2")]
        self.assertAlmostEqual(a1_a2["difference"], 0.1)
        self.assertAlmostEqual(a1_a2["twice_larger_range"], 0.4)
        self.assertFalse(a1_a2["claim"])
        self.assertIn("no difference detectable at this sample size", a1_a2["text"])
        a1_a3 = pairs[("A1", "A3")]
        self.assertAlmostEqual(a1_a3["difference"], 5.05)
        self.assertTrue(a1_a3["claim"])
        self.assertIn("followed by a rise of", a1_a3["text"])
        self.assertIn("relative to the pre-window in these trials on this board", a1_a3["text"])
        self.assertEqual(len(pairs), 3)

    def test_the_per_program_statements_use_the_required_wording(self):
        for p in self.report["programs"]:
            self.assertRegex(p["statement"], r"followed by a rise of \d+\.\d\d C relative to the pre-window in these trials on this board")

    def test_the_output_is_labelled_synthetic(self):
        self.assertTrue(self.report["synthetic"])
        self.assertIn("SYNTHETIC", self.report["label"])
        md = A.render_markdown(self.report)
        self.assertIn("SYNTHETIC", md.splitlines()[0])
        self.assertGreaterEqual(md.count("SYNTHETIC"), 2)
        self.assertNotIn("EXPLORATORY", md)

    def test_unlabelled_data_is_not_called_synthetic(self):
        sim = simulate(mark_synthetic=False)
        rep = A.analyse(sim.log, sim.events)
        self.assertFalse(rep["synthetic"])
        self.assertIn("EXPLORATORY", rep["label"])
        self.assertIn("NOT VALIDATED", rep["label"])
        self.assertNotIn("SYNTHETIC", A.render_markdown(rep))
        self.assertNotIn("SYNTHETIC", json.dumps(rep))

    def test_the_label_is_synthetic_if_either_file_says_so(self):
        sim = simulate(mark_synthetic=True)
        log = copy.deepcopy(sim.log)
        del log[0]["synthetic"]
        self.assertTrue(A.analyse(log, sim.events)["synthetic"])
        events = copy.deepcopy(sim.events)
        del events[0]["synthetic"]
        self.assertTrue(A.analyse(sim.log, events)["synthetic"])


class ClaimRuleTests(unittest.TestCase):
    """The rule: report a difference only if it exceeds twice the larger replicate range AND the control drift."""

    def report(self, rises, programs=("A1", "A4")):
        sim = simulate(programs=programs, rises=rises)
        return {(p["a"], p["b"]): p for p in A.analyse(sim.log, sim.events)["pairs"]}

    def test_a_difference_over_both_thresholds_is_reported(self):
        p = self.report({"A1": [9.0, 9.2], "A4": [11.0, 11.2], "CTL": [0.1, -0.2]})[("A1", "A4")]
        self.assertAlmostEqual(p["difference"], 2.0)
        self.assertTrue(p["claim"])

    def test_a_large_control_drift_blocks_the_claim_even_when_the_range_test_passes(self):
        p = self.report({"A1": [9.0, 9.2], "A4": [11.0, 11.2], "CTL": [2.5, -2.5]})[("A1", "A4")]
        self.assertAlmostEqual(p["control_drift"], 2.5)
        self.assertFalse(p["claim"])
        self.assertIn("no difference detectable at this sample size", p["text"])

    def test_a_large_replicate_range_blocks_the_claim_even_when_the_drift_test_passes(self):
        p = self.report({"A1": [8.0, 10.0], "A4": [10.5, 12.5], "CTL": [0.0, 0.0]})[("A1", "A4")]       # means 9.0 and 11.5: diff 2.5; ranges 2.0
        self.assertAlmostEqual(p["difference"], 2.5)
        self.assertAlmostEqual(p["twice_larger_range"], 4.0)
        self.assertFalse(p["claim"])

    def test_a_difference_exactly_at_a_threshold_is_not_enough(self):
        p = self.report({"A1": [9.0, 9.5], "A4": [10.0, 10.5], "CTL": [0.0, 0.0]})[("A1", "A4")]        # diff 1.0 against 2 x 0.5
        self.assertAlmostEqual(p["difference"], 1.0)
        self.assertAlmostEqual(p["twice_larger_range"], 1.0)
        self.assertFalse(p["claim"])

    def test_the_text_names_the_higher_program_first(self):
        p = self.report({"A1": [9.0, 9.2], "A4": [11.0, 11.2], "CTL": [0.1, -0.2]})[("A1", "A4")]
        self.assertTrue(p["text"].startswith("A4"))

    def test_no_claim_without_two_valid_replicates_or_a_valid_control(self):
        sim = simulate(programs=("A1", "A4"), rises={"A1": [9.0, 9.2], "A4": [11.0, 11.2], "CTL": [0.1, -0.2]}, wrong_top=("T01_A1_b1",))
        rep = A.analyse(sim.log, sim.events)
        p = rep["pairs"][0]
        self.assertFalse(p["claim"])
        self.assertIn("valid", p["text"])
        events = [e for e in sim.events]
        for e in events:
            if e["type"] == "trial_end" and "CTL" in e["id"]:
                e["flags"] = e["flags"] + ["interrupted"]
        rep = A.analyse(sim.log, events)
        self.assertIsNone(rep["control"]["drift"])
        self.assertFalse(rep["pairs"][0]["claim"])
        self.assertIn("control", rep["pairs"][0]["text"])

    def test_invalid_trials_do_not_enter_the_rule_but_are_listed(self):
        sim = simulate(programs=("A1", "A4"), rises={"A1": [9.0, 9.2], "A4": [11.0, 11.2], "CTL": [0.1, -0.2]}, wrong_top=("T01_A1_b1",))
        rep = A.analyse(sim.log, sim.events)
        a1 = [p for p in rep["programs"] if p["program"] == "A1"][0]
        self.assertEqual((a1["n_trials"], a1["n_valid"]), (2, 1))
        self.assertEqual(len(a1["rises"]), 1)
        self.assertAlmostEqual(a1["rises"][0], 9.2, places=9)
        self.assertIn("name_mismatch", trial_by_id(rep, "T01_A1_b1")["hard_flags"])

    def test_rest_incomplete_is_soft_the_trial_stays_in_the_rule(self):
        sim = simulate(programs=("A1", "A4"), rises={"A1": [9.0, 9.2], "A4": [11.0, 11.2], "CTL": [0.1, -0.2]}, cool_s=1e9)   # never cools
        rep = A.analyse(sim.log, sim.events)
        a1 = [p for p in rep["programs"] if p["program"] == "A1"][0]
        self.assertEqual(a1["n_valid"], 2)
        self.assertIn("rest_incomplete", trial_by_id(rep, "T01_A1_b1")["soft_flags"])
        self.assertTrue(trial_by_id(rep, "T01_A1_b1")["rest_incomplete"])
        self.assertGreater(trial_by_id(rep, "T02_A4_b1")["start_temp_c"], BASE_C + 5)      # the next trial started hot, and says so

    def test_descriptive_comparison_with_the_control_drift(self):
        sim = simulate(programs=("A1", "A4"), rises={"A1": [0.1, 0.15], "A4": [11.0, 11.2], "CTL": [0.1, -0.2]})
        rep = A.analyse(sim.log, sim.events)
        by = {p["program"]: p for p in rep["programs"]}
        self.assertTrue(by["A4"]["above_control_drift"])
        self.assertFalse(by["A1"]["above_control_drift"])
        self.assertIn("not above", by["A1"]["statement"])


class FaultySessionTests(unittest.TestCase):
    def test_a_logger_gap_in_the_simulated_session_is_flagged_for_that_trial_only(self):
        clean = simulate()
        second = [e for e in clean.events if e["type"] == "run_start" and e["index"] == 1][0]
        start_s = (second["t_epoch_ms"] - EPOCH0_MS) / 1000.0
        sim = simulate(drop=lambda tt: start_s + 100 <= tt <= start_s + 120)         # a 24 s hole inside the second trial's run window
        rep = A.analyse(sim.log, sim.events)
        self.assertEqual([t["id"] for t in rep["trials"] if "gaps" in t["hard_flags"]], ["T02_A2_b1"])

    def test_a_wrong_program_name_is_flagged_for_that_trial_only(self):
        sim = simulate(wrong_top=("T02_A2_b1",))
        rep = A.analyse(sim.log, sim.events)
        self.assertEqual([t["id"] for t in rep["trials"] if "name_mismatch" in t["hard_flags"]], ["T02_A2_b1"])

    def test_a_guard_stopped_session_has_one_flagged_trial_and_the_rest_not_run(self):
        sim = simulate(temp_extra=lambda t: 80.0 if t >= 1000 else None)
        rep = A.analyse(sim.log, sim.events)
        self.assertEqual(rep["session"]["end_reason"], "guard_stop")
        self.assertEqual(rep["session"]["guard_stops"][0]["reason"], "temperature")
        flags = [t["hard_flags"] for t in rep["trials"]]
        self.assertTrue(any("guard" in f for f in flags))
        self.assertTrue(any("not_run" in f for f in flags))

    def test_a_program_that_could_not_start_is_flagged(self):
        sim = simulate(mem_available_kib=100_000)
        rep = A.analyse(sim.log, sim.events)
        self.assertTrue(all("app_not_started" in t["hard_flags"] for t in rep["trials"] if t["kind"] == "program"))

    def test_an_early_exit_is_flagged(self):
        sim = simulate(proc_options={"A1": {"exits_after": 100}})
        rep = A.analyse(sim.log, sim.events)
        self.assertTrue(all("exited_early" in t["hard_flags"] for t in rep["trials"] if t["program"] == "A1"))
        self.assertTrue(all("exited_early" not in t["hard_flags"] for t in rep["trials"] if t["program"] == "A2"))


class ReceiverTests(unittest.TestCase):
    def test_the_optional_receiver_log_is_cross_checked_against_the_logger_temperature(self):
        sim = simulate(programs=("A1",))
        rx = [{"type": "start"}]
        for r in sim.log[1:]:
            if r["temp_c"] is not None:
                rx.append({"type": "sample", "measurements": {"cpu_temperature_c": {"value": round(r["temp_c"] + 0.1, 3),
                                                                                      "measured_at_ms": r["t_epoch_ms"]}}})
        rep = A.analyse(sim.log, sim.events, receiver_records=rx)
        for t in rep["trials"]:
            self.assertAlmostEqual(t["receiver_check"]["minus_logger_c"], 0.1, places=2, msg=t["id"])
            self.assertGreater(t["receiver_check"]["n"], 10)

    def test_without_a_receiver_log_there_is_no_cross_check(self):
        sim = simulate(programs=("A1",))
        self.assertNotIn("receiver_check", A.analyse(sim.log, sim.events)["trials"][0])


class InputTests(unittest.TestCase):
    def test_a_logger_with_a_different_schema_version_is_refused(self):
        sim = simulate(programs=("A1",))
        log = copy.deepcopy(sim.log)
        log[0]["schema_version"] = 2
        with self.assertRaises(A.InputError):
            A.analyse(log, sim.events)

    def test_missing_start_records_or_trials_are_refused(self):
        sim = simulate(programs=("A1",))
        with self.assertRaises(A.InputError):
            A.analyse(sim.log[1:], sim.events)
        with self.assertRaises(A.InputError):
            A.analyse(sim.log, sim.events[1:])
        with self.assertRaises(A.InputError):
            A.analyse([sim.log[0]], sim.events)


class WordingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sim = simulate()
        cls.text = A.render_markdown(A.analyse(sim.log, sim.events))
        cls.json = json.dumps(A.analyse(sim.log, sim.events))

    def test_it_never_says_causes_and_never_names_the_forbidden_quantity(self):
        for text in (self.text, self.json):
            self.assertIsNone(re.search(r"\bcaus(e|es|ed|ing)\b", text, re.I))
            self.assertIsNone(re.search(r"power|watt", text, re.I))

    def test_the_report_carries_the_required_sections_and_the_sensor_step(self):
        for heading in ("## Provenance", "## Session", "## Trials", "## Programs", "## Control drift", "## Comparisons", "## Flags",
                        "## Wording and limits"):
            self.assertIn(heading, self.text)
        self.assertIn("0.538", self.text)
        self.assertIn("no difference detectable at this sample size", self.text)
        self.assertIn("rule of thumb", self.text)
        self.assertIn("not a statistical test", self.text)

    def test_the_sensor_step_is_the_one_the_scorer_uses(self):
        scorer = (ROOT / "scripts" / "score_pi_apps_session.py").read_text(encoding="utf-8")
        self.assertIn("SENSOR_STEP_C = 0.538", scorer)
        self.assertEqual(A.SENSOR_STEP_C, 0.538)

    def test_it_is_deterministic(self):
        sim = simulate()
        a = A.render_markdown(A.analyse(sim.log, sim.events))
        b = A.render_markdown(A.analyse(copy.deepcopy(sim.log), copy.deepcopy(sim.events)))
        self.assertEqual(a, b)


class CommandLineTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.sim = simulate(programs=("A1", "A2"))
        self.events, self.log = self.sim.write(self.dir)

    def cli(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = A.main(argv)
            except SystemExit as exc:
                code = exc.code
        return code, out.getvalue(), err.getvalue()

    def base(self):
        return ["--logger", str(self.log), "--events", str(self.events)]

    def test_it_prints_the_report_and_writes_both_files(self):
        md, js = self.dir / "r.md", self.dir / "r.json"
        code, out, err = self.cli(self.base() + ["--out-md", str(md), "--out-json", str(js)])
        self.assertEqual(code, 0, err)
        self.assertIn("SYNTHETIC", out.splitlines()[0])
        self.assertEqual(md.read_text(encoding="utf-8"), out)
        report = json.loads(js.read_text(encoding="utf-8"))
        self.assertTrue(report["synthetic"])
        self.assertEqual(report["provenance"]["logger_sha256"], hashlib.sha256(self.log.read_bytes()).hexdigest())
        self.assertEqual(report["provenance"]["events_sha256"], hashlib.sha256(self.events.read_bytes()).hexdigest())
        self.assertEqual(report["provenance"]["logger_file"], "log.jsonl")

    def test_the_inputs_are_not_changed(self):
        before = (self.log.read_bytes(), self.events.read_bytes())
        self.cli(self.base() + ["--out-md", str(self.dir / "r.md")])
        self.assertEqual((self.log.read_bytes(), self.events.read_bytes()), before)

    def test_outputs_are_never_overwritten(self):
        md = self.dir / "r.md"
        md.write_text("precious")
        code, _, err = self.cli(self.base() + ["--out-md", str(md)])
        self.assertEqual(code, 2)
        self.assertEqual(md.read_text(), "precious")
        self.assertIn("exists", err)

    def test_nothing_is_written_into_the_protected_run_folder(self):
        protected = self.dir / "notes" / "_pi_runs"
        protected.mkdir(parents=True)
        code, _, err = self.cli(self.base() + ["--out-md", str(protected / "r.md")])
        self.assertEqual(code, 2)
        self.assertFalse((protected / "r.md").exists())
        self.assertIn("_pi_runs", err)

    def test_an_output_may_not_be_one_of_the_inputs(self):
        before = self.log.read_bytes()
        code, _, _ = self.cli(self.base() + ["--out-json", str(self.log)])
        self.assertEqual(code, 2)
        self.assertEqual(self.log.read_bytes(), before)

    def test_missing_or_unreadable_inputs_are_an_error_not_a_traceback(self):
        code, _, err = self.cli(["--logger", str(self.dir / "nope.jsonl"), "--events", str(self.events)])
        self.assertEqual(code, 2)
        self.assertNotIn("Traceback", err)
        self.assertIn("nope.jsonl", err)

    def test_unparseable_lines_are_counted_not_fatal(self):
        raw = self.log.read_bytes() + b"this is not json\n{broken\n"
        self.log.write_bytes(raw)
        md = self.dir / "r.json"
        code, _, _ = self.cli(self.base() + ["--out-json", str(md)])
        self.assertEqual(code, 0)
        report = json.loads(md.read_text(encoding="utf-8"))
        self.assertEqual(len(report["provenance"]["unparseable_lines"]["logger"]), 2)

    def test_the_optional_receiver_file(self):
        rx = self.dir / "rx.jsonl"
        lines = [json.dumps({"type": "sample", "measurements": {"cpu_temperature_c": {"value": r["temp_c"], "measured_at_ms": r["t_epoch_ms"]}}})
                 for r in self.sim.log[1:] if r["temp_c"] is not None]
        rx.write_text("\n".join(lines) + "\n")
        js = self.dir / "r.json"
        code, _, _ = self.cli(self.base() + ["--receiver", str(rx), "--out-json", str(js)])
        self.assertEqual(code, 0)
        self.assertIn("receiver_check", json.loads(js.read_text())["trials"][0])

    def test_logger_and_events_are_required(self):
        code, _, _ = self.cli(["--events", str(self.events)])
        self.assertEqual(code, 2)


class SourceTests(unittest.TestCase):
    def test_the_script_only_uses_the_standard_library_and_no_fitting_and_does_not_touch_model_v0(self):
        import ast
        text = SCRIPT.read_text(encoding="utf-8")
        tree = ast.parse(text)
        names = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names |= {a.name.split(".")[0] for a in node.names}
            elif isinstance(node, ast.ImportFrom) and node.level == 0:
                names.add((node.module or "").split(".")[0])
        self.assertTrue(names <= set(sys.stdlib_module_names), names - set(sys.stdlib_module_names))
        self.assertNotIn("PI_MODEL_V0", text)
        self.assertNotIn("fit_pi_thermal_formula", text)
        self.assertIsNone(re.search(r"power|watt", text, re.I))

    def test_the_script_writes_nothing_by_default_and_opens_inputs_read_only(self):
        text = SCRIPT.read_text(encoding="utf-8")
        for match in re.finditer(r"open\(([^)]*)\)", text):
            self.assertTrue('"rb"' in match.group(1) or '"xb"' in match.group(1) or "'rb'" in match.group(1) or '"x"' in match.group(1),
                            match.group(0))


if __name__ == "__main__":
    unittest.main()
