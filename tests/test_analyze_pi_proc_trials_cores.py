"""scripts/analyze_pi_proc_trials.py: the per-core and total-process-count (procs.n_total) secondary metrics.

ALL DATA IN THIS FILE IS SYNTHETIC (hand-made samples, or tests/synthetic_proc_trials.py with fields planted on top of its samples).
Nothing here is a measurement and no output of these tests is a result. The existing tests (tests/test_analyze_pi_proc_trials.py)
are not touched: this file only adds checks for the new metrics and for "nothing old changed".

The new metrics are SECONDARY and DESCRIPTIVE. They use the window of the other secondary metrics, [run_start + 60 s, run_start + run_s]
(closed at both ends, warmup samples left out); the pre-window of n_total is [run_start - 60 s, run_start) (half-open, warmup left out).
"""
from __future__ import annotations

import contextlib
import copy
import io
import json
import math
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tests.synthetic_proc_trials import simulate  # noqa: E402
from tests.test_analyze_pi_proc_trials import A, T0, hand  # noqa: E402

NEW_KEYS = ("per_core_busy_pct", "mean_n_total", "min_n_total", "max_n_total", "pre_mean_n_total", "delta_n_total")
HEADING = "## Per-core busy % and process count (secondary, descriptive)"
ABSENT = object()           # the key is not in the line at all (as opposed to being null)


def plant(log, cores_fn=None, total_fn=None):
    """SYNTHETIC. Put cores_pct and procs.n_total on the hand-made samples. The functions take the offset from run_start in seconds."""
    for r in log[1:]:
        off = (r["t_epoch_ms"] - T0) / 1000
        if cores_fn is not None:
            value = cores_fn(off)
            if value is ABSENT:
                r.pop("cores_pct", None)
            else:
                r["cores_pct"] = value
        if total_fn is not None:
            value = total_fn(off)
            if value is ABSENT:
                r["procs"].pop("n_total", None)
            else:
                r["procs"]["n_total"] = value
    return log


def analyse_one(events, log):
    return A.analyse(log, events)["trials"][0]


def in_window(off):         # the window of the secondary metrics
    return 60 <= off <= 300


def section(markdown):
    """The text of the new section (heading to the next '## ' heading), or None."""
    m = re.search(r"^" + re.escape(HEADING) + r"\n(.*?)(?=^## |\Z)", markdown, re.S | re.M)
    return None if m is None else m.group(0)


# ---------------------------------------------------------------------------
# Per-core mean busy %
# ---------------------------------------------------------------------------
class PerCoreTests(unittest.TestCase):
    def test_the_mean_is_over_the_secondary_window_and_both_ends_are_inside(self):
        def cores(off):
            if off in (59, 301):
                return {"0": 999.0, "1": 999.0}                     # just outside on either side: not counted
            if off in (60, 300):
                return {"0": 100.0, "1": 0.0}                       # exactly on the edges: counted; 0.0 is a reading, not "missing"
            return {"0": 10.0, "1": 30.0}

        events, log = hand(lambda off: 50.0)
        t = analyse_one(events, plant(log, cores))
        self.assertAlmostEqual(t["per_core_busy_pct"]["0"], (239 * 10.0 + 2 * 100.0) / 241, places=9)
        self.assertAlmostEqual(t["per_core_busy_pct"]["1"], (239 * 30.0 + 2 * 0.0) / 241, places=9)

    def test_the_first_minute_and_the_time_after_the_run_are_not_counted(self):
        events, log = hand(lambda off: 50.0)
        t = analyse_one(events, plant(log, lambda off: {"0": 10.0 if in_window(off) else 90.0}))
        self.assertEqual(t["per_core_busy_pct"], {"0": 10.0})

    def test_a_null_core_reading_is_skipped_never_counted_as_zero(self):
        events, log = hand(lambda off: 50.0)
        t = analyse_one(events, plant(log, lambda off: {"0": 10.0, "1": None if int(off) % 2 else 50.0}))
        self.assertEqual(t["per_core_busy_pct"]["1"], 50.0)            # 25.0 if the nulls had been taken as 0
        self.assertEqual(t["per_core_busy_pct"]["0"], 10.0)

    def test_a_core_missing_from_some_lines_is_averaged_over_the_lines_that_have_it(self):
        def cores(off):
            out = {"0": 10.0, "1": 20.0}
            if int(off) % 3 == 0:
                out["3"] = 40.0                                         # core 3 is in a third of the lines only
            return out

        events, log = hand(lambda off: 50.0)
        t = analyse_one(events, plant(log, cores))
        self.assertEqual(t["per_core_busy_pct"], {"0": 10.0, "1": 20.0, "3": 40.0})

    def test_a_line_whose_whole_cores_pct_is_null_or_absent_adds_nothing_to_any_core(self):
        def cores(off):
            if int(off) % 2 == 0:
                return None
            if int(off) % 3 == 0:
                return ABSENT
            return {"0": 20.0}

        events, log = hand(lambda off: 50.0)
        t = analyse_one(events, plant(log, cores))
        self.assertEqual(t["per_core_busy_pct"], {"0": 20.0})

    def test_a_value_that_is_not_a_number_is_skipped(self):
        def cores(off):
            if int(off) % 2 == 0:
                return {"0": True}                                      # a boolean is not a reading
            if int(off) % 3 == 0:
                return {"0": "55"}                                      # nor is a string
            return {"0": 10.0}

        events, log = hand(lambda off: 50.0)
        self.assertEqual(analyse_one(events, plant(log, cores))["per_core_busy_pct"], {"0": 10.0})

    def test_a_warmup_line_in_the_window_is_not_averaged(self):
        events, log = hand(lambda off: 50.0)
        plant(log, lambda off: {"0": 10.0})
        warm = [r for r in log[1:] if (r["t_epoch_ms"] - T0) / 1000 == 100][0]
        warm["warmup"] = True
        warm["cores_pct"] = {"0": 999.0}
        self.assertEqual(analyse_one(events, log)["per_core_busy_pct"], {"0": 10.0})

    def test_every_core_in_the_log_is_listed_and_one_without_a_reading_in_this_trial_is_none_never_zero(self):
        def cores(off):
            out = {"0": 10.0, "3": None}                                # core 3 is in the log but never has a number
            if off < 60:
                out["2"] = 70.0                                         # core 2 has a number, but only before the window
            return out

        events, log = hand(lambda off: 50.0)
        t = analyse_one(events, plant(log, cores))
        self.assertEqual(sorted(t["per_core_busy_pct"]), ["0", "2", "3"])
        self.assertEqual(t["per_core_busy_pct"]["0"], 10.0)
        self.assertIsNone(t["per_core_busy_pct"]["2"])
        self.assertIsNone(t["per_core_busy_pct"]["3"])

    def test_the_cores_come_from_the_whole_log_not_from_the_trial(self):
        events, log = hand(lambda off: 50.0)
        plant(log, lambda off: {"0": 10.0})
        log[1]["cores_pct"] = {"0": None, "5": None}                    # the very first line of the file (before the pre-window) names core 5
        self.assertEqual(sorted(analyse_one(events, log)["per_core_busy_pct"]), ["0", "5"])

    def test_a_log_without_any_per_core_data_gives_an_empty_mapping(self):
        events, log = hand(lambda off: 50.0)
        self.assertEqual(analyse_one(events, log)["per_core_busy_pct"], {})

    def test_a_single_sample_window_is_that_sample(self):
        events, log = hand(lambda off: 50.0, first=-60, interval=240.0)         # lines at -60 s and +180 s only
        t = analyse_one(events, plant(log, lambda off: {"0": 42.5}))
        self.assertEqual(t["per_core_busy_pct"], {"0": 42.5})


# ---------------------------------------------------------------------------
# n_total
# ---------------------------------------------------------------------------
class NTotalTests(unittest.TestCase):
    def test_a_constant_count_has_mean_min_max_and_pre_window_equal_and_a_change_of_exactly_zero(self):
        events, log = hand(lambda off: 50.0)
        t = analyse_one(events, plant(log, total_fn=lambda off: 90))
        self.assertEqual((t["mean_n_total"], t["min_n_total"], t["max_n_total"], t["pre_mean_n_total"]), (90.0, 90.0, 90.0, 90.0))
        self.assertIsNotNone(t["delta_n_total"])                        # zero is a result, not "missing"
        self.assertEqual(t["delta_n_total"], 0.0)

    def test_a_changing_count_with_every_window_edge_pinned(self):
        def total(off):
            if off < -60:
                return 1                                                # before the pre-window
            if off == -60:
                return 140                                              # the pre-window includes its first instant
            if off < 0:
                return 80
            if off == 0:
                return 9999                                             # run_start itself: not in the (half-open) pre-window, not in the run window
            if off < 60:
                return 500                                              # the first minute of the run: not in the window
            if off < 180:
                return 100
            if off <= 300:
                return 130
            return 600                                                  # after the run

        events, log = hand(lambda off: 50.0)
        t = analyse_one(events, plant(log, total_fn=total))
        pre = (140 + 59 * 80) / 60
        run = (120 * 100 + 121 * 130) / 241
        self.assertAlmostEqual(t["pre_mean_n_total"], pre, places=9)
        self.assertAlmostEqual(t["mean_n_total"], run, places=9)
        self.assertEqual((t["min_n_total"], t["max_n_total"]), (100.0, 130.0))
        self.assertAlmostEqual(t["delta_n_total"], run - pre, places=9)

    def test_a_fall_in_the_count_gives_a_negative_change(self):
        events, log = hand(lambda off: 50.0)
        t = analyse_one(events, plant(log, total_fn=lambda off: 100 if off < 0 else 90))
        self.assertEqual(t["delta_n_total"], -10.0)

    def test_null_absent_string_and_boolean_counts_are_skipped_in_every_statistic(self):
        def total(off):
            n = int(off)
            if n % 5 == 0:
                return None
            if n % 7 == 0:
                return ABSENT
            if n % 11 == 0:
                return "9999"                                           # would be the maximum if it were read as a number
            if n % 13 == 0:
                return True                                             # would be the minimum (1) if it were read as a number
            return 100 if n % 2 else 120

        events, log = hand(lambda off: 50.0)
        t = analyse_one(events, plant(log, total_fn=total))
        valid = [total(o) for o in range(60, 301) if isinstance(total(o), int) and not isinstance(total(o), bool)
                 and total(o) is not ABSENT]
        self.assertEqual(t["mean_n_total"], math.fsum(valid) / len(valid))
        self.assertEqual((t["min_n_total"], t["max_n_total"]), (100.0, 120.0))

    def test_a_warmup_line_is_left_out_of_both_windows(self):
        events, log = hand(lambda off: 50.0)
        plant(log, total_fn=lambda off: 90)
        for r in log[1:]:
            if (r["t_epoch_ms"] - T0) / 1000 in (-30, 100):
                r["warmup"] = True
                r["procs"]["n_total"] = 9999
        t = analyse_one(events, log)
        self.assertEqual((t["pre_mean_n_total"], t["max_n_total"]), (90.0, 90.0))

    def test_no_count_in_the_pre_window_gives_a_change_of_none_and_the_other_statistics_stay(self):
        events, log = hand(lambda off: 50.0)
        t = analyse_one(events, plant(log, total_fn=lambda off: ABSENT if off < 0 else 90))
        self.assertIsNone(t["pre_mean_n_total"])
        self.assertIsNone(t["delta_n_total"])                           # not 90 - 0
        self.assertEqual((t["mean_n_total"], t["min_n_total"], t["max_n_total"]), (90.0, 90.0, 90.0))

    def test_no_count_in_the_run_window_gives_none_everywhere_but_the_pre_window(self):
        events, log = hand(lambda off: 50.0)
        t = analyse_one(events, plant(log, total_fn=lambda off: 90 if off < 0 else ABSENT))
        self.assertEqual(t["pre_mean_n_total"], 90.0)
        for key in ("mean_n_total", "min_n_total", "max_n_total", "delta_n_total"):
            self.assertIsNone(t[key], key)

    def test_no_count_at_all_gives_none_everywhere(self):
        events, log = hand(lambda off: 50.0)
        t = analyse_one(events, log)
        for key in ("mean_n_total", "min_n_total", "max_n_total", "pre_mean_n_total", "delta_n_total"):
            self.assertIsNone(t[key], key)

    def test_single_sample_windows(self):
        events, log = hand(lambda off: 50.0, first=-60, interval=240.0)         # one line in the pre-window (-60 s), one in the window (+180 s)
        t = analyse_one(events, plant(log, total_fn=lambda off: 70 if off < 0 else 77))
        self.assertEqual((t["mean_n_total"], t["min_n_total"], t["max_n_total"]), (77.0, 77.0, 77.0))
        self.assertEqual((t["pre_mean_n_total"], t["delta_n_total"]), (70.0, 7.0))

    def test_a_control_trial_gets_the_same_numbers(self):
        events, log = hand(lambda off: 50.0, trial_kind="control")
        plant(log, lambda off: {"0": 12.0, "1": 8.0}, lambda off: 60 if off < 0 else 64)
        t = analyse_one(events, log)
        self.assertEqual(t["kind"], "control")
        self.assertEqual(t["per_core_busy_pct"], {"0": 12.0, "1": 8.0})
        self.assertEqual((t["mean_n_total"], t["delta_n_total"]), (64.0, 4.0))

    def test_the_two_count_changes_of_two_trials_are_their_own(self):
        sim = simulate(programs=("A1", "A2"), replicates=2)
        plant_session(sim)
        report = A.analyse(sim.log, sim.events)
        self.assertEqual(len(report["trials"]), 6)
        for t in report["trials"]:
            step = 10.0 * (t["index"] + 1)
            self.assertEqual((t["pre_mean_n_total"], t["mean_n_total"], t["delta_n_total"]), (50.0, 50.0 + step, step), t["id"])
        controls = [t for t in report["trials"] if t["kind"] == "control"]
        self.assertEqual(len(controls), 2)
        self.assertEqual([t["delta_n_total"] for t in controls], [30.0, 60.0])


def plant_session(sim, cores=True):
    """SYNTHETIC. On a simulated session: n_total is 50 in each trial's pre-window and 50 + 10*(index+1) from its run_start to its end of run;
    cores 0..2 are constant, core 3 only exists in the lines from the pre-window of trial 3 on."""
    starts = {e["index"]: e for e in sim.events if e["type"] == "run_start"}
    for r in sim.log[1:]:
        ms = r["t_epoch_ms"]
        for i, e in starts.items():
            rs = e["t_epoch_ms"]
            if rs - 60_000 <= ms < rs:
                r["procs"]["n_total"] = 50
            elif rs <= ms <= rs + 300_000:
                r["procs"]["n_total"] = 50 + 10 * (i + 1)
        if cores:
            row = {"0": 5.0, "1": 15.0, "2": 25.0}
            if ms >= starts[3]["t_epoch_ms"] - 60_000:
                row["3"] = 35.0
            r["cores_pct"] = {k: None for k in row} if r["warmup"] else row


class SessionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sim = simulate(programs=("A1", "A2"), replicates=2)
        plant_session(cls.sim)
        cls.report = A.analyse(cls.sim.log, cls.sim.events)

    def test_every_trial_lists_every_core_of_the_log_and_the_late_core_is_none_before_it_exists(self):
        for t in self.report["trials"]:
            self.assertEqual(sorted(t["per_core_busy_pct"]), ["0", "1", "2", "3"], t["id"])
            self.assertEqual([t["per_core_busy_pct"][c] for c in "012"], [5.0, 15.0, 25.0], t["id"])
            self.assertEqual(t["per_core_busy_pct"]["3"], 35.0 if t["index"] >= 3 else None, t["id"])

    def test_control_trials_have_the_per_core_means_too(self):
        controls = [t for t in self.report["trials"] if t["kind"] == "control"]
        self.assertEqual(len(controls), 2)
        for t in controls:
            self.assertEqual(t["per_core_busy_pct"]["0"], 5.0)

    def test_the_trials_that_never_ran_have_an_empty_per_core_mapping(self):
        events, log = hand(lambda off: 50.0)
        events[0]["order"] = ["T01", "T02"]                              # T02 is planned and never started
        report = A.analyse(plant(log, lambda off: {"0": 1.0}), events)
        missing = [t for t in report["trials"] if t["id"] == "T02"][0]
        self.assertIn("not_run", missing["hard_flags"])
        self.assertEqual(missing["per_core_busy_pct"], {})

    def test_a_trial_without_a_run_start_has_the_new_fields_empty(self):
        events, log = hand(lambda off: 50.0)
        events = [e for e in events if e["type"] != "run_start"]
        t = analyse_one(events, plant(log, lambda off: {"0": 1.0}, lambda off: 90))
        self.assertIn("not_run", t["hard_flags"])
        self.assertEqual(t["per_core_busy_pct"], {})
        for key in NEW_KEYS[1:]:
            self.assertIsNone(t[key], key)


# ---------------------------------------------------------------------------
# Nothing old changes
# ---------------------------------------------------------------------------
def without_new(report):
    out = copy.deepcopy(report)
    for t in out["trials"]:
        for key in NEW_KEYS:
            t.pop(key, None)
    return out


def without_section(markdown):
    sec = section(markdown)
    return markdown if sec is None else markdown.replace(sec, "")


class NothingOldChangesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sim = simulate(programs=("A1", "A2", "A3"), replicates=2)
        cls.plain_log = copy.deepcopy(cls.sim.log)
        plant_session(cls.sim, cores=False)
        for r in cls.sim.log[1:]:                                       # wild per-core values and counts, to see whether any old output moves
            r["cores_pct"] = {"0": 99.0, "1": 0.0, "2": None}
            if r["procs"].get("n_total") == 50:
                r["procs"]["n_total"] = 5000
        cls.plain = A.analyse(cls.plain_log, cls.sim.events)
        cls.planted = A.analyse(cls.sim.log, cls.sim.events)

    def test_the_new_data_moves_the_new_numbers(self):
        t = self.planted["trials"][0]
        self.assertEqual(t["per_core_busy_pct"], {"0": 99.0, "1": 0.0, "2": None})
        self.assertNotEqual(t["delta_n_total"], self.plain["trials"][0]["delta_n_total"])

    def test_every_old_number_flag_claim_and_window_is_identical_with_and_without_the_new_data(self):
        self.assertEqual(without_new(self.plain), without_new(self.planted))

    def test_the_old_trial_keys_are_all_still_there(self):
        for t in self.planted["trials"]:
            for key in ("id", "index", "position", "kind", "program", "block", "rest_s", "rest_incomplete", "expected_comm", "start_temp_c",
                        "pre_mean_c", "last60_mean_c", "temp_rise_300", "slope_c_per_min", "max_temp_c", "mean_cpu_pct", "mean_mem_pct",
                        "mean_n_active", "mean_self_cpu_pct", "mean_unattributed_pct", "top_name", "top_name_share", "per_name_cpu_pct",
                        "throttled_hex_seen", "hard_flags", "soft_flags", "flags", "valid"):
                self.assertIn(key, t, (t["id"], key))

    def test_the_constants_are_the_old_constants(self):
        self.assertEqual(self.planted["constants"], {"pre_s": 60, "last_s": 60, "slope_s": 60, "offset_s": 60, "ground_truth_skip_s": 10,
                                                      "min_share": 0.75, "slope_min_readings": 15, "gap_factor": 2.5, "range_factor": 2.0,
                                                      "sensor_step_c": 0.538})

    def test_the_markdown_outside_the_new_section_is_identical_with_and_without_the_new_data(self):
        self.assertEqual(without_section(A.render_markdown(self.plain)), without_section(A.render_markdown(self.planted)))

    def test_the_json_still_serialises_without_nan(self):
        json.dumps(self.planted, allow_nan=False)


# ---------------------------------------------------------------------------
# The report
# ---------------------------------------------------------------------------
class MarkdownTests(unittest.TestCase):
    def render(self, events, log):
        return A.render_markdown(A.analyse(log, events))

    def test_the_section_sits_between_the_trials_table_and_the_programs(self):
        events, log = hand(lambda off: 50.0)
        text = self.render(events, plant(log, lambda off: {"0": 10.0}, lambda off: 90))
        self.assertIn(HEADING, text)
        self.assertLess(text.index("## Trials"), text.index(HEADING))
        self.assertLess(text.index(HEADING), text.index("## Programs"))

    def test_the_per_core_and_count_rows(self):
        events, log = hand(lambda off: 50.0)
        text = self.render(events, plant(log, lambda off: {"0": 10.0, "1": 30.0}, lambda off: 90))
        sec = section(text)
        self.assertIn("| # | id | kind | program | core 0 | core 1 |", sec)
        self.assertIn("| 1 | T01 | program | A1 | 10.00 | 30.00 |", sec)
        self.assertIn("| # | id | kind | program | n_total mean | min | max | pre-window mean | mean minus pre-window mean |", sec)
        self.assertIn("| 1 | T01 | program | A1 | 90.00 | 90 | 90 | 90.00 | 0.00 |", sec)

    def test_a_control_trial_has_its_row(self):
        events, log = hand(lambda off: 50.0, trial_kind="control")
        sec = section(self.render(events, plant(log, lambda off: {"0": 10.0}, lambda off: 90)))
        self.assertIn("| 1 | T01 | control | - | 10.00 |", sec)

    def test_a_missing_value_is_a_dash_never_a_zero(self):
        events, log = hand(lambda off: 50.0)
        sec = section(self.render(events, plant(log, lambda off: {"0": 10.0, "2": None})))
        self.assertIn("| 1 | T01 | program | A1 | 10.00 | - |", sec)
        self.assertIn("| 1 | T01 | program | A1 | - | - | - | - | - |", sec)

    def test_without_per_core_data_the_section_says_so_and_has_no_core_columns(self):
        events, log = hand(lambda off: 50.0)
        sec = section(self.render(events, log))
        self.assertIn("no per-core readings in the logger file", sec)
        self.assertNotIn("core 0", sec)

    def test_the_section_says_what_it_is_and_what_it_is_not(self):
        events, log = hand(lambda off: 50.0)
        sec = section(self.render(events, plant(log, lambda off: {"0": 10.0}, lambda off: 90)))
        for phrase in ("secondary", "descriptive", "[run_start + 60 s, run_start + run_s]", "[run_start - 60 s, run_start)",
                       "A missing or null reading is skipped, never counted as 0", "not part of the claim rule"):
            self.assertIn(phrase, sec)

    def test_the_words_the_report_may_never_use_are_not_in_the_new_section(self):
        events, log = hand(lambda off: 50.0)
        sec = section(self.render(events, plant(log, lambda off: {"0": 10.0}, lambda off: 90)))
        self.assertIsNone(re.search(r"power|watt", sec, re.I))
        self.assertIsNone(re.search(r"\bcaus(e|es|ed|ing)\b", sec, re.I))

    def test_a_trial_that_never_ran_is_a_row_of_dashes(self):
        events, log = hand(lambda off: 50.0)
        events[0]["order"] = ["T01", "T02"]
        sec = section(self.render(events, plant(log, lambda off: {"0": 1.0}, lambda off: 90)))
        self.assertIn("| 2 | T02 | - | - | - |", sec)

    def test_the_cores_are_in_numeric_order(self):
        events, log = hand(lambda off: 50.0)
        sec = section(self.render(events, plant(log, lambda off: {"10": 1.0, "2": 2.0, "0": 3.0})))
        self.assertIn("| core 0 | core 2 | core 10 |", sec)

    def test_the_output_is_deterministic(self):
        events, log = hand(lambda off: 50.0)
        plant(log, lambda off: {"0": 10.0, "1": 30.0}, lambda off: 90)
        a = A.render_markdown(A.analyse(copy.deepcopy(log), copy.deepcopy(events)))
        b = A.render_markdown(A.analyse(copy.deepcopy(log), copy.deepcopy(events)))
        self.assertEqual(a, b)


class CommandLineTests(unittest.TestCase):
    def test_the_json_and_markdown_files_carry_the_new_fields(self):
        events, log = hand(lambda off: 50.0)
        plant(log, lambda off: {"0": 10.0, "1": 30.0}, lambda off: 60 if off < 0 else 64)
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / "events.jsonl").write_text("".join(json.dumps(e) + "\n" for e in events), encoding="utf-8")
            (d / "log.jsonl").write_text("".join(json.dumps(r) + "\n" for r in log), encoding="utf-8")
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = A.main(["--logger", str(d / "log.jsonl"), "--events", str(d / "events.jsonl"),
                               "--out-json", str(d / "r.json"), "--out-md", str(d / "r.md")])
            self.assertEqual(code, 0, err.getvalue())
            report = json.loads((d / "r.json").read_text(encoding="utf-8"))
            t = report["trials"][0]
            self.assertEqual(t["per_core_busy_pct"], {"0": 10.0, "1": 30.0})
            self.assertEqual((t["mean_n_total"], t["pre_mean_n_total"], t["delta_n_total"]), (64.0, 60.0, 4.0))
            self.assertIn(HEADING, (d / "r.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
