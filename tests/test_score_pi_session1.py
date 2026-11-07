"""scripts/score_pi_session1.py, tested on synthetic logs whose answers are known by construction, plus a regression on
the one old receiver log whose numbers were recomputed independently before the scorer was written.

The scorer was written before Pi session 1 had run: nothing here comes from session 1 data. The D and E parsers are
tested on synthetic fixtures only; they have not seen a real logger or stimulus log.

PI_SCORER_PATH (environment) points these tests at a copy of the scorer; the mutation check uses it. Unset, the repo
copy is tested.
"""
from __future__ import annotations

import argparse
import ast
import contextlib
import importlib.util
import io
import json
import os
import re
import shutil
import tempfile
import unittest
from pathlib import Path
from typing import Any, Dict, List, Optional
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SCORER_PATH = Path(os.environ.get("PI_SCORER_PATH") or ROOT / "scripts" / "score_pi_session1.py")
_spec = importlib.util.spec_from_file_location("score_pi_session1_under_test", SCORER_PATH)
sc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sc)

_sender_spec = importlib.util.spec_from_file_location("pi_sender_for_ntp_lines", ROOT / "pi" / "pi_sender.py")
ps = importlib.util.module_from_spec(_sender_spec)
_sender_spec.loader.exec_module(ps)

PLAN = ROOT / "notes" / "PI_SESSION1_PLAN_2026-10-13.md"
LOG_1013 = ROOT / "notes" / "_pi_runs" / "receiver_20261013T044037Z.jsonl"
OTHER_ALLOWED_LOGS = (ROOT / "notes" / "_pi_runs" / "receiver_20261012T222821Z.jsonl",
                      ROOT / "notes" / "_pi_runs" / "receiver_20261013T043219Z.jsonl")

SID = "sess-aaaa-0001"
T0 = 1_760_000_000_000   # Pi clock origin of the synthetic runs
FEATURES = ("cpu_utilization", "memory_utilization", "cpu_temperature_c", "cpu_frequency_khz")


# --------------------------------------------------------------------------
# Builders
# --------------------------------------------------------------------------
def msg(seq: int, sent: Optional[int] = None, *, sid: str = SID, status: str = "applied", ages: Any = 2, cpu: float = 0.5,
        freq: int = 600000, received: Optional[int] = None, cpu_measured: Optional[int] = None, omit: Any = (),
        rejected: Any = ()) -> Dict[str, Any]:
    """One receiver 'sample' record. ages: an int for every measurement, or {feature: age} overriding the default 2."""
    sent = T0 + seq * 3000 if sent is None else sent
    age = {f: 2 for f in FEATURES}
    age.update({f: ages for f in FEATURES} if isinstance(ages, int) else ages)
    values = {"cpu_utilization": cpu, "memory_utilization": 30.0, "cpu_temperature_c": 40.0, "cpu_frequency_khz": freq}
    measurements = {}
    for f in FEATURES:
        if f in omit:
            continue
        measurements[f] = {"value": values[f], "measured_at_ms": sent - age[f]}
    if "cpu_utilization" in measurements:
        measurements["cpu_utilization"]["window_ms"] = 3000
        if cpu_measured is not None:
            measurements["cpu_utilization"]["measured_at_ms"] = cpu_measured
    return {"type": "sample", "session_id": sid, "seq": seq, "status": status, "missed": None, "sent_at_ms": sent,
            "received_at_ms": sent + 20 if received is None else received, "patched_at_ms": None, "ditto": "disabled",
            "ntp_synchronized": True, "measurements": measurements, "rejected_features": list(rejected), "probes": []}


def S(rec: Dict[str, Any]):
    return sc.Sample(0, rec["session_id"], rec["seq"], rec["status"], rec["sent_at_ms"], rec["received_at_ms"],
                     rec["measurements"], len(rec["rejected_features"]))


def mk(seq: int, sent: Optional[int] = None, **kw: Any):
    return S(msg(seq, sent, **kw))


def write_lines(path: Path, lines: List[Any]) -> Path:
    """Records (dicts) become JSON lines; strings are written as they are."""
    path.write_text("".join((l if isinstance(l, str) else json.dumps(l)) + "\n" for l in lines), encoding="utf-8")
    return path


def run_cli(*argv: str):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = sc.main(list(argv))
        except SystemExit as exc:  # argparse usage errors
            code = exc.code
    return code, out.getvalue(), err.getvalue()


def ntp_line(when: str, kernel: Any, reference: Optional[bool]) -> str:
    lines: List[str] = []
    ps.NtpCrossCheck(reference=lambda: reference, kernel=lambda: kernel, log=lines.append).report(when)
    return lines[0]


GOOD_TRUE = ps.KernelClock(0, 0, 3856)            # adjtimex verdict True
GOOD_FALSE = ps.KernelClock(0, 0, 20_000_000)     # adjtimex verdict False (maxerror above 16 s)


class TmpCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="score_pi_test_"))
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def receiver(self, records: List[Any], name: str = "receiver.jsonl") -> Path:
        return write_lines(self.tmp / name, records)


# --------------------------------------------------------------------------
# A. age at send
# --------------------------------------------------------------------------
class CriterionA(unittest.TestCase):
    def test_age_100_is_not_above_and_101_is(self):
        at100 = sc.score_a([mk(0, ages=100), mk(1, ages=100)])
        at101 = sc.score_a([mk(0, ages=100), mk(1, ages=101)])
        self.assertEqual((at100["verdict"], at100["reading1"]["above"], at100["reading2"]["above"]), ("PASS", 0, 0))
        self.assertEqual((at100["reading1"]["others_max_largest_age"], at100["reading2"]["others_max_smallest_age"]), (100, 100))   # 100 is an "other"
        self.assertEqual((at101["verdict"], at101["reading1"]["above"], at101["reading2"]["above"]), ("FAIL", 1, 1))
        self.assertEqual(at101["reading1"]["seqs"], [1])

    def test_one_measurement_at_101_counts_for_reading_1_only(self):
        res = sc.score_a([mk(0, ages={"cpu_utilization": 101}), mk(1)])
        self.assertEqual((res["reading1"]["above"], res["reading2"]["above"]), (1, 0))
        self.assertEqual(res["verdict"], "FAIL")                 # the verdict follows reading 1
        self.assertEqual(res["reading2"]["verdict"], "PASS")
        self.assertTrue(res["readings_disagree"])

    def test_reading_2_needs_every_measurement_above(self):
        res = sc.score_a([mk(0, ages={"cpu_utilization": 300, "memory_utilization": 101, "cpu_temperature_c": 150,
                                      "cpu_frequency_khz": 100})])
        self.assertEqual((res["reading1"]["above"], res["reading2"]["above"]), (1, 0))
        res = sc.score_a([mk(0, ages={"cpu_utilization": 300, "memory_utilization": 101, "cpu_temperature_c": 150,
                                      "cpu_frequency_khz": 101})])
        self.assertEqual((res["reading1"]["above"], res["reading2"]["above"]), (1, 1))

    def test_ranges_and_the_maximum_of_the_other_messages(self):
        recs = [mk(0, ages={"cpu_utilization": 258, "memory_utilization": 257, "cpu_temperature_c": 257, "cpu_frequency_khz": 257}),
                mk(1, ages={"cpu_utilization": 349, "memory_utilization": 347, "cpu_temperature_c": 348, "cpu_frequency_khz": 347}),
                mk(2, ages={"cpu_utilization": 2, "memory_utilization": 1, "cpu_temperature_c": 0, "cpu_frequency_khz": 0}),
                mk(3, ages={"cpu_utilization": 100, "memory_utilization": 7, "cpu_temperature_c": 7, "cpu_frequency_khz": 7})]
        res = sc.score_a(recs)
        r1, r2 = res["reading1"], res["reading2"]
        self.assertEqual((r1["above"], r1["largest_age_min"], r1["largest_age_max"], r1["others_max_largest_age"]), (2, 258, 349, 100))
        # message 3 (largest 100, smallest 7) is "other" under reading 2, so the maximum of the others is 7
        self.assertEqual((r2["above"], r2["smallest_age_min"], r2["smallest_age_max"], r2["others_max_smallest_age"]), (2, 257, 347, 7))

    def test_message_without_measurements_is_in_neither_reading(self):
        res = sc.score_a([mk(0, omit=FEATURES, rejected=FEATURES), mk(1)])
        self.assertEqual((res["reading1"]["above"], res["reading2"]["above"], res["messages_without_measurements"]), (0, 0, 1))
        self.assertEqual(res["verdict"], "PASS")

    def test_all_messages_without_measurements_is_not_scored(self):
        self.assertTrue(sc.score_a([mk(0, omit=FEATURES)])["verdict"].startswith("NOT SCORED"))

    def test_negative_ages_are_below(self):
        self.assertEqual(sc.score_a([mk(0, ages=-500)])["verdict"], "PASS")


# --------------------------------------------------------------------------
# B. ntp check lines
# --------------------------------------------------------------------------
class CriterionB(TmpCase):
    def score(self, *lines: str) -> Dict[str, Any]:
        return sc.score_b(sc.parse_ntp_lines(list(lines), "sender.txt"))

    def test_real_formatter_lines_parse(self):
        line = ntp_line("start", GOOD_TRUE, True)
        self.assertIn("ntp check (start): adjtimex rc=0 status=0x0000 maxerror_us=3856 -> True; timedatectl -> True", line)
        row = sc.parse_ntp_lines([line], "x")["start"][0]
        self.assertEqual((row["adjtimex"], row["timedatectl"], row["rc"], row["status"], row["maxerror_us"]),
                         (True, True, 0, "0x0000", 3856))

    def test_pass_needs_both_lines_equal(self):
        res = self.score(ntp_line("start", GOOD_TRUE, True), ntp_line("end", GOOD_TRUE, True))
        self.assertEqual(res["verdict"], "PASS")

    def test_two_false_answers_are_equal_and_pass(self):
        res = self.score(ntp_line("start", GOOD_FALSE, False), ntp_line("end", GOOD_FALSE, False))
        self.assertEqual(res["verdict"], "PASS")

    def test_a_disagreement_in_either_line_fails(self):
        self.assertEqual(self.score(ntp_line("start", GOOD_TRUE, False), ntp_line("end", GOOD_TRUE, True))["verdict"], "FAIL")
        self.assertEqual(self.score(ntp_line("start", GOOD_TRUE, True), ntp_line("end", GOOD_FALSE, True))["verdict"], "FAIL")
        self.assertEqual(self.score(ntp_line("start", GOOD_TRUE, True), ntp_line("end", GOOD_TRUE, None))["verdict"], "FAIL")

    def test_adjtimex_none_is_fail_even_when_timedatectl_is_none_too(self):
        for kernel, reference in ((None, None), (None, True), (ps.KernelClock(-1, 0, 0), None)):
            res = self.score(ntp_line("start", kernel, reference), ntp_line("end", GOOD_TRUE, True))
            self.assertEqual(res["verdict"], "FAIL", (kernel, reference))
            self.assertIsNone(res["start"]["adjtimex"])

    def test_missing_end_line_is_not_scored_never_fail_or_pass(self):
        self.assertEqual(self.score(ntp_line("start", GOOD_TRUE, True))["verdict"], "NOT SCORED (no end line)")
        self.assertEqual(self.score(ntp_line("start", GOOD_TRUE, False))["verdict"], "NOT SCORED (no end line)")
        self.assertEqual(self.score(ntp_line("start", None, None))["verdict"], "NOT SCORED (no end line)")

    def test_missing_start_line_and_repeated_lines_are_not_scored(self):
        self.assertEqual(self.score(ntp_line("end", GOOD_TRUE, True))["verdict"], "NOT SCORED (no start line)")
        self.assertEqual(self.score()["verdict"], "NOT SCORED (no start line)")
        two = self.score(ntp_line("start", GOOD_TRUE, True), ntp_line("start", GOOD_TRUE, True), ntp_line("end", GOOD_TRUE, True))
        self.assertTrue(two["verdict"].startswith("NOT SCORED"))
        two = self.score(ntp_line("start", GOOD_TRUE, True), ntp_line("end", GOOD_TRUE, True), ntp_line("end", GOOD_TRUE, True))
        self.assertTrue(two["verdict"].startswith("NOT SCORED"))

    def test_a_malformed_ntp_line_is_an_error_with_its_line_number(self):
        path = self.tmp / "sender.txt"
        path.write_text("startup\n" + ntp_line("start", GOOD_TRUE, True) + "\nntp check (end): garbled\n", encoding="utf-8")
        code, out, err = run_cli("--sender-log", str(path))
        self.assertEqual(code, 2)
        self.assertIn("line 3", err)
        self.assertEqual(out, "")

    def test_other_lines_are_ignored_and_the_file_may_be_utf16(self):
        text = "noise\n" + ntp_line("start", GOOD_TRUE, True) + "\nmore noise ntp_synchronized unavailable\n" + ntp_line("end", GOOD_TRUE, True) + "\n"
        path = self.tmp / "sender16.txt"
        path.write_bytes(text.encode("utf-16"))
        code, out, _ = run_cli("--sender-log", str(path))
        self.assertEqual(code, 0)
        self.assertIn("B: PASS", out)

    def test_empty_sender_log_is_not_scored(self):
        path = self.tmp / "empty.txt"
        path.write_text("", encoding="utf-8")
        code, out, _ = run_cli("--sender-log", str(path))
        self.assertEqual(code, 0)
        self.assertIn("B: NOT SCORED (no start line)", out)


# --------------------------------------------------------------------------
# C. sender alone
# --------------------------------------------------------------------------
class CriterionC(unittest.TestCase):
    def two_highs_result(self, gap_ms: int, measured_gap_ms: Optional[int] = None):
        a_sent = T0 + 3000
        b_sent = a_sent + gap_ms
        b_meas = None if measured_gap_ms is None else (a_sent - 2) + measured_gap_ms
        return sc.score_c([mk(0, T0), mk(1, a_sent, cpu=5.0), mk(2, b_sent, cpu=5.0, cpu_measured=b_meas)], None)

    def two_highs(self, gap_ms: int, measured_gap_ms: Optional[int] = None):
        return self.two_highs_result(gap_ms, measured_gap_ms)["pairs"]

    def test_the_verdict_follows_sent_at_ms_inclusive_and_names_the_other_readings(self):
        res = self.two_highs_result(60_000, measured_gap_ms=59_900)      # a pair by sent_at_ms only
        self.assertEqual(res["verdict"], "FAIL")
        self.assertEqual(res["readings_disagree"], ["pairs_measured_exclusive", "pairs_measured_inclusive", "pairs_sent_exclusive"])
        res = self.two_highs_result(59_900, measured_gap_ms=60_000)      # a pair by the cpu stamps only
        self.assertEqual(res["verdict"], "PASS")
        self.assertEqual(res["readings_disagree"], ["pairs_measured_inclusive"])

    def test_example_pairs_use_the_inclusive_bounds(self):
        for gap, expected in ((59_999, []), (60_000, [(1, 2, 60_000)]), (63_000, [(1, 2, 63_000)]), (63_001, [])):
            self.assertEqual(self.two_highs(gap)["examples_sent_inclusive"], expected, gap)

    def test_the_first_message_frequency_must_also_be_exactly_1400000(self):
        for value, hit in ((1_400_000, True), (1_400_001, False), (1_399_999, False)):
            res = sc.score_c([mk(0, T0, freq=value), mk(1, T0 + 3000)], None)["freq"]["reading2_first_included"]
            self.assertEqual((res["first_message_is_1400000"], res["count"]), (hit, 1 if hit else 0), value)

    def test_the_reading_2_frequency_verdict_is_at_most_two(self):
        two = sc.score_c([mk(0, T0, freq=1_400_000), mk(1, T0 + 3000, freq=1_400_000), mk(2, T0 + 6000)], None)["freq"]["reading2_first_included"]
        three = sc.score_c([mk(0, T0, freq=1_400_000), mk(1, T0 + 3000, freq=1_400_000), mk(2, T0 + 6000, freq=1_400_000)], None)["freq"]["reading2_first_included"]
        self.assertEqual((two["count"], two["verdict"], three["count"], three["verdict"]), (2, "PASS", 3, "FAIL"))

    def test_cpu_1_0_is_not_above_and_1_01_is(self):
        res = sc.score_c([mk(0, T0), mk(1, T0 + 3000, cpu=1.0), mk(2, T0 + 6000, cpu=1.01)], None)
        self.assertEqual((res["cpu"]["above_count"], res["cpu"]["above_seqs"]), (1, [2]))

    def test_at_most_two_values_above(self):
        def verdict(n_high: int) -> str:
            msgs = [mk(0, T0)] + [mk(i, T0 + i * 7000, cpu=2.0) for i in range(1, n_high + 1)]
            return sc.score_c(msgs, None)["cpu"]["verdict"]
        self.assertEqual((verdict(2), verdict(3)), ("PASS", "FAIL"))

    def test_spacing_boundaries_by_sent_at_ms(self):
        cases = {59_900: (0, 0), 60_000: (1, 0), 60_001: (1, 1), 62_999: (1, 1), 63_000: (1, 0), 63_100: (0, 0)}
        for gap, (inclusive, exclusive) in cases.items():
            pairs = self.two_highs(gap)
            self.assertEqual((pairs["sent_inclusive"], pairs["sent_exclusive"]), (inclusive, exclusive), gap)

    def test_spacing_by_cpu_measured_at_ms_is_separate(self):
        pairs = self.two_highs(59_900, measured_gap_ms=60_000)
        self.assertEqual((pairs["sent_inclusive"], pairs["measured_inclusive"], pairs["measured_exclusive"]), (0, 1, 0))
        pairs = self.two_highs(60_000, measured_gap_ms=59_900)
        self.assertEqual((pairs["sent_inclusive"], pairs["measured_inclusive"]), (1, 0))
        pairs = self.two_highs(61_000, measured_gap_ms=63_100)
        self.assertEqual((pairs["sent_inclusive"], pairs["measured_inclusive"]), (1, 0))
        pairs = self.two_highs(61_000, measured_gap_ms=63_000)
        self.assertEqual((pairs["measured_inclusive"], pairs["measured_exclusive"]), (1, 0))

    def test_any_two_values_count_not_only_consecutive_ones(self):
        msgs = [mk(0, T0)] + [mk(i, T0 + 3000 + 30_000 * (i - 1), cpu=5.0) for i in (1, 2, 3)]   # 30 s apart; 1st and 3rd 60 s
        self.assertEqual(sc.score_c(msgs, None)["pairs"]["sent_inclusive"], 1)
        msgs = [mk(0, T0)] + [mk(i, T0 + 3000 + 60_000 * (i - 1), cpu=5.0) for i in (1, 2, 3)]   # 0-60, 60-120; 0-120 is not
        self.assertEqual(sc.score_c(msgs, None)["pairs"]["sent_inclusive"], 2)

    def test_a_pair_makes_the_verdict_fail_under_the_primary_reading(self):
        res = sc.score_c([mk(0, T0), mk(1, T0 + 3000, cpu=5.0), mk(2, T0 + 63_000, cpu=5.0)], None)
        self.assertEqual((res["pairs"]["verdict"], res["verdict"]), ("FAIL", "FAIL"))
        res = sc.score_c([mk(0, T0), mk(1, T0 + 3000, cpu=5.0), mk(2, T0 + 63_001, cpu=5.0)], None)   # gap 60 001: still inside
        self.assertEqual(res["verdict"], "FAIL")
        res = sc.score_c([mk(0, T0), mk(1, T0 + 3000, cpu=5.0), mk(2, T0 + 66_100, cpu=5.0)], None)   # gap 63 100
        self.assertEqual(res["verdict"], "PASS")

    def test_exclusive_bound_disagreement_is_reported(self):
        res = sc.score_c([mk(0, T0), mk(1, T0 + 3000, cpu=5.0), mk(2, T0 + 63_000, cpu=5.0)], None)   # exactly 60 s apart
        self.assertEqual(res["verdict"], "FAIL")
        res = sc.score_c([mk(0, T0), mk(1, T0 + 3000, cpu=5.0), mk(2, T0 + 3000 + 60_000, cpu=5.0)], None)
        self.assertEqual((res["pairs"]["sent_inclusive"], res["pairs"]["sent_exclusive"]), (1, 0))
        self.assertIn("pairs_sent_exclusive", res["readings_disagree"])

    def test_window_edge_599_999_in_600_000_out(self):
        base = [mk(0, T0), mk(1, T0 + 3000)]
        inside = sc.score_c(base + [mk(2, T0 + 599_999, cpu=5.0, freq=1_400_000)], None)
        outside = sc.score_c(base + [mk(2, T0 + 600_000, cpu=5.0, freq=1_400_000)], None)
        self.assertEqual((inside["window"]["messages"], inside["cpu"]["above_count"], inside["freq"]["reading1_first_excluded"]["count"]), (2, 1, 1))
        self.assertEqual((outside["window"]["messages"], outside["cpu"]["above_count"], outside["freq"]["reading1_first_excluded"]["count"]), (1, 0, 0))

    def test_the_first_message_is_excluded_from_every_count_of_reading_1(self):
        first = mk(0, T0, cpu=9.0, freq=1_400_000)
        res = sc.score_c([first, mk(1, T0 + 3000), mk(2, T0 + 6000)], None)
        self.assertEqual((res["cpu"]["above_count"], res["freq"]["reading1_first_excluded"]["count"], res["window"]["messages"]), (0, 0, 2))
        self.assertEqual((res["freq"]["reading2_first_included"]["count"], res["freq"]["reading2_first_included"]["of"]), (1, 3))

    def test_first_message_decides_the_frequency_verdict_under_reading_2(self):
        msgs = [mk(0, T0, freq=1_400_000), mk(1, T0 + 3000, freq=1_400_000), mk(2, T0 + 6000, freq=1_400_000), mk(3, T0 + 9000)]
        res = sc.score_c(msgs, None)
        self.assertEqual((res["verdict"], res["freq"]["reading2_first_included"]["verdict"]), ("PASS", "FAIL"))
        self.assertEqual(res["readings_disagree"], ["freq_first_message_included"])

    def test_frequency_must_be_exactly_1400000_and_at_most_two(self):
        def hits(*values: int):
            msgs = [mk(0, T0)] + [mk(i + 1, T0 + 3000 * (i + 1), freq=v) for i, v in enumerate(values)]
            return sc.score_c(msgs, None)["freq"]["reading1_first_excluded"]
        self.assertEqual(hits(1_400_000, 1_399_999, 1_400_001, 600_000)["count"], 1)
        self.assertEqual(hits(1_400_000, 1_400_000)["verdict"], "PASS")
        self.assertEqual(hits(1_400_000, 1_400_000, 1_400_000)["verdict"], "FAIL")

    def test_a_window_message_without_cpu_utilization_is_counted_as_missing(self):
        res = sc.score_c([mk(0, T0), mk(1, T0 + 3000, omit=("cpu_utilization",), rejected=("cpu_utilization",)), mk(2, T0 + 6000)], None)
        self.assertEqual((res["cpu"]["missing"], res["cpu"]["with_value"]), (1, 1))

    def test_logger_started_inside_the_window_truncates_it_and_flags_it(self):
        msgs = [mk(i, T0 + 3000 * i) for i in range(0, 211)]
        start = T0 + 300_000                                 # message 100 is sent exactly at the logger start
        res = sc.score_c(msgs, start)
        self.assertTrue(res["window"]["truncated_at_logger_start"])
        self.assertEqual(res["window"]["messages"], 99)      # messages 1..99; 100 (== start) is out
        self.assertEqual(res["window"]["dropped_by_truncation"], 100)   # 100..199 are in the 600 s window
        res = sc.score_c(msgs, start + 1)
        self.assertEqual(res["window"]["messages"], 100)

    def test_logger_start_at_or_after_the_window_end_does_not_truncate(self):
        msgs = [mk(i, T0 + 3000 * i) for i in range(0, 215)]
        at_end = sc.score_c(msgs, T0 + 600_000)
        before_end = sc.score_c(msgs, T0 + 599_999)
        self.assertFalse(at_end["window"]["truncated_at_logger_start"])
        self.assertEqual(at_end["window"]["messages"], 199)
        self.assertTrue(before_end["window"]["truncated_at_logger_start"])
        self.assertEqual(before_end["window"]["messages"], 199)    # 3000 * 199 = 597 000 < 599 999
        later = sc.score_c(msgs, T0 + 1_000_000)
        self.assertFalse(later["window"]["truncated_at_logger_start"])

    def test_logger_running_at_the_first_message_leaves_no_sender_only_window(self):
        msgs = [mk(i, T0 + 3000 * i) for i in range(0, 20)]
        self.assertIn("already running", sc.score_c(msgs, T0)["verdict"])          # started at the first message: no window at all
        self.assertIn("already running", sc.score_c(msgs, T0 - 5)["verdict"])
        self.assertIn("holds no message", sc.score_c(msgs, T0 + 3000)["verdict"])  # message 1 is sent at the start itself, so it is out
        self.assertFalse(sc.score_c(msgs, T0 + 3001)["verdict"].startswith("NOT SCORED"))

    def test_empty_and_single_message_sessions_are_not_scored(self):
        self.assertTrue(sc.score_c([], None)["verdict"].startswith("NOT SCORED"))
        self.assertTrue(sc.score_c([mk(0, T0)], None)["verdict"].startswith("NOT SCORED"))

    def test_clean_run_passes(self):
        res = sc.score_c([mk(i, T0 + 3000 * i) for i in range(0, 200)], None)
        self.assertEqual((res["verdict"], res["readings_disagree"]), ("PASS", []))


# --------------------------------------------------------------------------
# D. report only
# --------------------------------------------------------------------------
class ReportD(unittest.TestCase):
    def ref(self, rates: List[float], start_ms: int = T0, extra_starts: int = 0):
        samples, wall, cpu = [], 10_000_000_000, 1.0
        samples.append((2, wall, cpu))
        for i, rate in enumerate(rates):
            wall += 1_000_000_000
            cpu += rate
            samples.append((3 + i, wall, cpu))
        return sc.Reference([start_ms] * (1 + extra_starts), samples)

    def test_logger_cost_median_and_max_per_second_of_wall_time(self):
        res = sc.score_d(None, self.ref([0.01, 0.02, 0.5, 0.03, 0.02]))["logger_cost"]
        self.assertEqual(res["intervals"], 5)
        self.assertAlmostEqual(res["median"], 0.02, places=9)
        self.assertAlmostEqual(res["max"], 0.5, places=9)
        self.assertAlmostEqual(res["run_mean"], 0.58 / 5, places=9)

    def test_logger_cost_uses_the_real_wall_time_between_samples(self):
        ref = sc.Reference([T0], [(2, 0, 0.0), (3, 2_000_000_000, 0.1)])
        self.assertAlmostEqual(sc.score_d(None, ref)["logger_cost"]["median"], 0.05, places=9)

    def test_fewer_than_two_logger_samples_is_not_scored(self):
        self.assertTrue(sc.score_d(None, sc.Reference([T0], []))["logger_cost"]["status"].startswith("NOT SCORED"))
        self.assertTrue(sc.score_d(None, sc.Reference([T0], [(2, 1, 1.0)]))["logger_cost"]["status"].startswith("NOT SCORED"))

    def test_no_reference_means_not_scored_and_no_verdict(self):
        res = sc.score_d([mk(0)], None)
        self.assertEqual(res["verdict"], "REPORT ONLY")
        self.assertTrue(res["logger_cost"]["status"].startswith("NOT SCORED"))
        self.assertTrue(res["sender_idle"]["status"].startswith("NOT SCORED"))

    def idle_msgs(self, lo: int, hi: int, before_value: float, after_value: float, step: int = 3000, start: int = T0 + 1_000_000):
        out = []
        for i, t in enumerate(range(start + lo, start + hi, step)):
            out.append(mk(i + 1, t, cpu=before_value if t < start else after_value))
        return out

    def test_sender_idle_median_before_and_after_with_the_30_s_exclusion(self):
        start = T0 + 1_000_000
        msgs = self.idle_msgs(-300_000, 400_000, 0.5, 0.9)
        res = sc.score_d(msgs, self.ref([0.01, 0.01], start_ms=start))["sender_idle"]
        self.assertEqual(res["before"]["n"], 100)
        self.assertEqual(res["after_reading1"]["n"], 90)       # 30 s to 300 s: 270 s / 3 s
        self.assertEqual(res["after_reading2"]["n"], 100)      # 30 s to 330 s
        self.assertAlmostEqual(res["before"]["median"], 0.5)
        self.assertAlmostEqual(res["delta_reading1"]["value"], 0.4)
        self.assertAlmostEqual(res["delta_reading2"]["value"], 0.4)

    def test_window_edges_before_and_after(self):
        start = T0 + 1_000_000
        def n_in(times, field):
            msgs = [mk(i + 1, t, cpu=0.5) for i, t in enumerate(times)]
            return sc._sender_idle(msgs, start)[field]["n"]
        self.assertEqual(n_in([start - 300_001, start - 300_000, start - 1, start], "before"), 2)
        self.assertEqual(n_in([start + 29_999, start + 30_000], "after_reading1"), 1)
        self.assertEqual(n_in([start + 299_999, start + 300_000], "after_reading1"), 1)
        self.assertEqual(n_in([start + 299_999, start + 300_000, start + 329_999, start + 330_000], "after_reading2"), 3)
        self.assertEqual(n_in([start + 29_999, start + 30_000], "after_reading2"), 1)

    def test_the_idle_cpu_is_a_median_not_a_mean(self):
        start = T0 + 1_000_000
        msgs = [mk(i + 1, start - 1000 * (i + 1), cpu=0.5) for i in range(19)] + [mk(99, start - 50_000, cpu=100.0)]
        res = sc._sender_idle(msgs, start)["before"]
        self.assertEqual((res["n"], res["median"]), (20, 0.5))

    def test_a_logger_that_used_no_cpu_in_an_interval_is_not_an_error(self):
        ref = sc.Reference([T0], [(2, 0, 1.0), (3, 1_000_000_000, 1.0), (4, 2_000_000_000, 1.01)])
        res = sc.score_d(None, ref)["logger_cost"]
        self.assertEqual((res["status"], res["intervals"]), ("REPORTED", 2))
        self.assertAlmostEqual(res["median"], 0.005, places=9)

    def test_a_window_with_fewer_than_20_messages_is_not_scored(self):
        start = T0 + 1_000_000
        def status(n: int) -> str:
            msgs = [mk(i + 1, start - 1000 - 1000 * i, cpu=0.5) for i in range(n)]
            return sc._sender_idle(msgs, start)["before"]["status"]
        self.assertTrue(status(19).startswith("NOT SCORED"))
        self.assertEqual(status(20), "REPORTED")

    def test_the_delta_is_not_scored_when_a_window_is_too_small(self):
        start = T0 + 1_000_000
        msgs = [mk(i + 1, start - 1000 * (i + 1), cpu=0.5) for i in range(30)]
        res = sc._sender_idle(msgs, start)
        self.assertEqual(res["before"]["status"], "REPORTED")
        self.assertTrue(res["delta_reading1"]["status"].startswith("NOT SCORED"))

    def test_first_message_without_cpu_utilization_does_not_count(self):
        start = T0 + 1_000_000
        msgs = [mk(i + 1, start - 1000 * (i + 1), cpu=0.5) for i in range(19)] + [mk(99, start - 50_000, omit=("cpu_utilization",))]
        self.assertTrue(sc._sender_idle(msgs, start)["before"]["status"].startswith("NOT SCORED"))

    def test_two_start_records_make_the_idle_comparison_not_scored(self):
        res = sc.score_d([mk(0)], self.ref([0.01], extra_starts=1))["sender_idle"]
        self.assertTrue(res["status"].startswith("NOT SCORED"))

    def test_a_logger_whose_clock_or_cpu_time_goes_backwards_is_not_scored_and_names_the_line(self):
        for samples in ([(2, 5, 1.0), (3, 5, 1.1)], [(2, 5, 1.0), (3, 6, 0.9)]):
            status = sc.score_d(None, sc.Reference([T0], samples))["logger_cost"]["status"]
            self.assertTrue(status.startswith("NOT SCORED: reference log line 3"), status)

    def test_inconsistent_logger_data_does_not_hide_the_other_criteria(self):
        tmp = Path(tempfile.mkdtemp(prefix="score_pi_test_"))
        self.addCleanup(shutil.rmtree, tmp, True)
        rec = write_lines(tmp / "r.jsonl", [msg(i, T0 + 3000 * i) for i in range(0, 20)])
        ref = write_lines(tmp / "ref.jsonl", [{"type": "start", "t_epoch_ms": T0 + 600_000},
                                              {"type": "sample", "t_done_mono_ns": 5, "process_time_s": 1.0},
                                              {"type": "sample", "t_done_mono_ns": 5, "process_time_s": 1.1}])
        code, out, err = run_cli("--receiver", str(rec), "--reference", str(ref))
        self.assertEqual((code, err), (0, ""))
        self.assertIn("(i) logger CPU cost: NOT SCORED: reference log line 3", out)
        self.assertIn("A (reading 1): PASS", out)
        self.assertIn("C: PASS", out)


# --------------------------------------------------------------------------
# E. shakedown
# --------------------------------------------------------------------------
def stim(t0: int, t1: int, pinned: Any = (0, 1, 2, 3), n_cpus: int = 4, n_workers: Optional[int] = None):
    start = {"type": "start", "t_epoch_ms": t0, "pinned_cpus": None if pinned is None else list(pinned), "n_cpus": n_cpus}
    if n_workers is not None:
        start["n_workers"] = n_workers
    return sc.StimulusInfo([start], [{"type": "end", "t_epoch_ms": t1}])


class ShakedownE(unittest.TestCase):
    NICE = "NOT SCORABLE FROM LOG: student must check during the run with ps -o pid,ni,psr"

    def test_nice_is_never_scored_from_the_log(self):
        res = sc.score_e(stim(T0, T0 + 1000), [], 3.0, None, None, None)["workers"]
        self.assertTrue(res["nice"].startswith(self.NICE))

    def test_cores_come_from_pinned_cpus(self):
        self.assertEqual(sc.score_e(stim(T0, T0 + 1, (0, 1, 2, 3)), [], 3.0, None, None, None)["workers"]["cores"], "PASS")
        self.assertEqual(sc.score_e(stim(T0, T0 + 1, (0, 1, 1, 3)), [], 3.0, None, None, None)["workers"]["cores"], "FAIL")
        self.assertEqual(sc.score_e(stim(T0, T0 + 1, (0, -1, 2, 3)), [], 3.0, None, None, None)["workers"]["cores"], "FAIL")
        self.assertEqual(sc.score_e(stim(T0, T0 + 1, (0, -2, 2, 3)), [], 3.0, None, None, None)["workers"]["cores"], "FAIL")
        self.assertEqual(sc.score_e(stim(T0, T0 + 1, ()), [], 3.0, None, None, None)["workers"]["cores"], "FAIL")
        res = sc.score_e(stim(T0, T0 + 1, None), [], 3.0, None, None, None)["workers"]
        self.assertTrue(res["cores"].startswith(self.NICE))

    def stream(self, t0: int, t1: int, n: int = 60, skip=()):
        return [mk(i, t0 - 30_000 + 3000 * i) for i in range(n) if i not in skip]

    def delivery(self, msgs, t0, t1, interval: float = 3.0):
        return sc.score_e(stim(t0, t1), msgs, interval, None, None, None)["delivery"]

    def test_uninterrupted_delivery_passes(self):
        t0, t1 = T0 + 60_000, T0 + 150_000
        res = self.delivery(self.stream(t0, t1), t0, t1)
        self.assertEqual((res["verdict"], res["missing_seqs"], res["longest_sent_gap_ms"], res["longest_received_gap_ms"]), ("PASS", [], 3000, 3000))
        self.assertFalse(res["edge"]["flag"])

    def test_messages_exactly_at_the_start_and_end_events_are_inside(self):
        t0, t1 = T0 + 60_000, T0 + 150_000
        msgs = self.stream(t0, t1)
        res = self.delivery(msgs, t0, t1)
        self.assertEqual(res["messages"], 31)            # sent at t0 + 3000 k for k = 0..30, both ends included
        self.assertEqual(self.delivery(msgs, t0 + 1, t1 - 1)["messages"], 29)

    def test_a_missing_seq_inside_the_window_fails(self):
        t0, t1 = T0 + 60_000, T0 + 150_000
        res = self.delivery(self.stream(t0, t1, skip=(20,)), t0, t1)
        self.assertEqual((res["verdict"], res["missing_seqs"]), ("FAIL", [20]))
        self.assertEqual(res["longest_sent_gap_ms"], 6000)                          # the gap alone would pass
        self.assertEqual((res["reading2_received_gap"]["verdict"], res["reading3_coverage"]["verdict"]), ("FAIL", "FAIL"))

    def test_longest_sent_gap_limit_is_twice_the_interval(self):
        t0, t1 = T0 + 60_000, T0 + 150_000
        for gap, expected in ((6000, "PASS"), (6001, "FAIL")):
            msgs = [mk(i, t0 + 3000 * i) for i in range(0, 8)]
            msgs += [mk(8 + j, t0 + 3000 * 7 + gap + 3000 * j) for j in range(0, 12)]
            res = self.delivery(msgs, t0, t1)
            self.assertEqual((res["longest_sent_gap_ms"], res["verdict"]), (gap, expected), gap)
            self.assertEqual(res["reading1_sent_gap"]["verdict"], expected, gap)
        self.assertEqual(self.delivery(msgs, t0, t1, interval=3.5)["verdict"], "PASS")    # 6001 <= 2 x 3500

    def test_received_gap_is_the_second_reading(self):
        t0, t1 = T0 + 60_000, T0 + 150_000
        msgs = [mk(i, t0 + 3000 * i, received=t0 + 3000 * i + 20) for i in range(0, 31)]
        # messages 10, 11, 12 arrive together: sent gaps stay 3000, the received gap before the burst is 9000
        burst = t0 + 3000 * 12 + 20
        for k in (10, 11, 12):
            msgs[k] = mk(k, t0 + 3000 * k, received=burst)
        res = self.delivery(msgs, t0, t1)
        self.assertEqual((res["verdict"], res["reading2_received_gap"]["verdict"], res["longest_received_gap_ms"]), ("PASS", "FAIL", 9000))
        self.assertTrue(res["readings_disagree"])

    def test_received_gap_limit_is_also_inclusive(self):
        t0, t1 = T0 + 60_000, T0 + 150_000
        for gap, expected in ((6000, "PASS"), (6001, "FAIL")):
            msgs = [mk(i, t0 + 3000 * i, received=t0 + 3000 * i + 20) for i in range(0, 10)]
            msgs += [mk(10 + j, t0 + 3000 * (10 + j), received=t0 + 3000 * 9 + 20 + gap + 3000 * j) for j in range(0, 10)]
            res = self.delivery(msgs, t0, t1)
            self.assertEqual((res["longest_received_gap_ms"], res["reading2_received_gap"]["verdict"]), (gap, expected), gap)
            self.assertEqual(res["verdict"], "PASS")     # the sent gaps are regular: the verdict follows reading 1

    def test_one_message_in_the_window_cannot_show_uninterrupted_delivery(self):
        t0 = T0 + 60_000
        res = self.delivery([mk(0, t0 - 3000), mk(1, t0), mk(2, t0 + 3000)], t0, t0)     # an end event equal to the start event is allowed
        self.assertEqual((res["messages"], res["verdict"]), (1, "FAIL"))
        self.assertEqual((res["reading2_received_gap"]["verdict"], res["reading3_coverage"]["verdict"]), ("FAIL", "FAIL"))
        self.assertIn("only one message", res["reason"])
        self.assertNotIn("earlier", str(res.get("reason", "")))

    def test_the_default_sender_interval_limits_the_gap_through_the_command_line(self):
        t0, t1 = T0 + 60_000, T0 + 150_000
        for gap, extra, expected in ((6000, (), "PASS"), (6001, (), "FAIL"), (6001, ("--sender-interval-s", "3.5"), "PASS")):
            tmp = Path(tempfile.mkdtemp(prefix="score_pi_test_"))
            self.addCleanup(shutil.rmtree, tmp, True)
            msgs = [mk(i, t0 + 3000 * i) for i in range(0, 8)] + [mk(8 + j, t0 + 3000 * 7 + gap + 3000 * j) for j in range(0, 12)]
            rec = write_lines(tmp / "r.jsonl", [msg(m.seq, m.sent_at_ms) for m in msgs])
            stim_path = write_lines(tmp / "s.jsonl", [{"type": "start", "t_epoch_ms": t0, "pinned_cpus": [0, 1, 2, 3], "n_cpus": 4},
                                                      {"type": "end", "t_epoch_ms": t1}])
            code, out, _ = run_cli("--receiver", str(rec), "--stimulus", str(stim_path), *extra)
            self.assertEqual(code, 0)
            self.assertIn("delivery verdict: %s" % expected, out, (gap, extra))

    def edge(self, before, window, after):
        """messages at the given Pi-clock times, seq in time order; the stimulus runs from window[0] to window[-1]"""
        times = list(before) + list(window) + list(after)
        return self.delivery([mk(i, t) for i, t in enumerate(times)], window[0], window[-1])["edge"]

    def test_edge_gap_before_and_after_the_window_is_inclusive_at_twice_the_interval(self):
        t0 = T0 + 60_000
        window = [t0 + 3000 * k for k in range(0, 31)]
        t1 = window[-1]
        self.assertFalse(self.edge([t0 - 6000], window, [t1 + 6000])["flag"])
        self.assertEqual(self.edge([t0 - 6000], window, [])["gap_before_ms"], 6000)
        self.assertTrue(self.edge([t0 - 6001], window, [])["flag"])
        self.assertTrue(self.edge([], window, [t1 + 6001])["flag"])
        self.assertEqual(self.edge([], window, [t1 + 6001])["gap_after_ms"], 6001)

    def test_edge_missing_seq_across_the_window_edges_raises_the_flag(self):
        t0 = T0 + 60_000
        window = [t0 + 3000 * k for k in range(0, 31)]
        t1 = window[-1]
        before = [mk(0, t0 - 3000)]
        win = [mk(2 + k, t) for k, t in enumerate(window)]                  # seq 1 was lost just before the window
        res = self.delivery(before + win, t0, t1)["edge"]
        self.assertEqual((res["missing_before"], res["flag"]), ([1], True))
        win = [mk(k, t) for k, t in enumerate(window)]
        after = [mk(32, t1 + 3000)]                                          # seq 31 was lost just after it
        res = self.delivery(win + after, t0, t1)["edge"]
        self.assertEqual((res["missing_after"], res["flag"]), ([31], True))

    def test_edge_neighbours_are_strictly_outside_the_window(self):
        t0 = T0 + 60_000
        window = [t0 + 3000 * k for k in range(0, 31)]
        t1 = window[-1]
        stalled_before = self.edge([t0 - 60_000], window, [])          # the first window message is sent exactly at t0
        self.assertEqual((stalled_before["gap_before_ms"], stalled_before["flag"]), (60_000, True))
        stalled_after = self.edge([], window, [t1 + 60_000])           # the last window message is sent exactly at t1
        self.assertEqual((stalled_after["gap_after_ms"], stalled_after["flag"]), (60_000, True))

    def test_no_message_in_the_window_is_a_fail_not_a_pass(self):
        t0, t1 = T0 + 60_000, T0 + 61_000
        msgs = [mk(0, T0), mk(1, T0 + 3000), mk(2, T0 + 120_000)]
        res = self.delivery(msgs, t0, t1)
        self.assertEqual(res["verdict"], "FAIL")

    def test_a_stall_that_ends_after_the_stimulus_raises_the_edge_flag(self):
        t0, t1 = T0 + 60_000, T0 + 150_000
        msgs = [mk(i, T0 + 3000 * i) for i in range(0, 31)]                       # last one at T0 + 90 000, inside the window
        msgs += [mk(31 + j, t1 + 3000 * (j + 1)) for j in range(0, 5)]            # next one 63 s later
        res = self.delivery(msgs, t0, t1)
        self.assertEqual(res["verdict"], "PASS")                                    # the literal definition sees no gap inside
        self.assertTrue(res["edge"]["flag"])
        self.assertEqual(res["edge"]["gap_after_ms"], t1 + 3000 - (T0 + 90_000))

    def test_missing_inputs_are_not_scored(self):
        self.assertTrue(sc.score_e(None, [], 3.0, None, None, None)["delivery"]["verdict"].startswith("NOT SCORED"))
        self.assertTrue(sc.score_e(stim(T0, T0 + 1), None, 3.0, None, None, None)["delivery"]["verdict"].startswith("NOT SCORED"))
        two = sc.StimulusInfo([{"t_epoch_ms": 1}, {"t_epoch_ms": 2}], [{"t_epoch_ms": 3}])
        self.assertTrue(sc.score_e(two, [mk(0)], 3.0, None, None, None)["delivery"]["verdict"].startswith("NOT SCORED"))
        no_end = sc.StimulusInfo([{"t_epoch_ms": 1}], [])
        self.assertTrue(sc.score_e(no_end, [mk(0)], 3.0, None, None, None)["delivery"]["verdict"].startswith("NOT SCORED"))
        backwards = stim(T0 + 10, T0)
        self.assertTrue(sc.score_e(backwards, [mk(0)], 3.0, None, None, None)["delivery"]["verdict"].startswith("NOT SCORED"))

    def throttled(self, after: str, before: Optional[str] = None):
        return sc.score_e(None, None, 3.0, sc.parse_throttled(after), None if before is None else sc.parse_throttled(before), None)["throttled"]

    def test_throttled_bits_0_and_16_are_reported_separately(self):
        cases = {"0x0": (False, False, "PASS", "PASS"), "0x1": (True, False, "FAIL", "FAIL"),
                 "0x10000": (False, True, "FAIL", "PASS"), "0x50005": (True, True, "FAIL", "FAIL"),
                 "0x50000": (False, True, "FAIL", "PASS"), "0x4": (False, False, "PASS", "PASS"),
                 "0x20000": (False, False, "PASS", "PASS")}
        for text, (bit0, bit16, reading1, reading2) in cases.items():
            res = self.throttled(text)
            self.assertEqual((res["after_bit0"], res["after_bit16"], res["reading1_neither_bit"], res["reading2_bit0_only"]),
                             (bit0, bit16, reading1, reading2), text)
            self.assertEqual(res["verdict"], reading1, text)
            self.assertEqual(res["readings_disagree"], reading1 != reading2, text)

    def test_throttled_before_is_reported_and_bit_16_already_set_is_noted(self):
        res = self.throttled("0x10000", "0x10000")
        self.assertEqual((res["before_bit0"], res["before_bit16"], res["bit16_already_set_before"]), (False, True, True))
        res = self.throttled("0x10000", "0x0")
        self.assertFalse(res["bit16_already_set_before"])

    def test_throttled_typed_strings(self):
        self.assertEqual(sc.parse_throttled("0x50005"), 0x50005)
        self.assertEqual(sc.parse_throttled("throttled=0x0"), 0)
        self.assertEqual(sc.parse_throttled(" 0X1 "), 1)
        for bad in ("", "5", "0x", "0xZZ", "0x123456789", "throttled", "-0x1"):
            with self.assertRaises(argparse.ArgumentTypeError, msg=bad):
                sc.parse_throttled(bad)
        code, _, err = run_cli("--throttled-after", "0xZZ")
        self.assertEqual(code, 2)

    def test_missing_throttled_after_is_not_scored(self):
        self.assertTrue(sc.score_e(None, None, 3.0, None, 0, None)["throttled"]["verdict"].startswith("NOT SCORED"))

    def test_cpuinfo_flag_is_only_reported(self):
        self.assertEqual(sc.score_e(None, None, 3.0, None, None, "yes")["cpuinfo"], {"status": "REPORTED", "readable": True})
        self.assertEqual(sc.score_e(None, None, 3.0, None, None, "no")["cpuinfo"], {"status": "REPORTED", "readable": False})
        self.assertTrue(sc.score_e(None, None, 3.0, None, None, None)["cpuinfo"]["status"].startswith("NOT SCORED"))

    def test_e_is_fail_when_any_part_fails_and_never_pass_without_the_nice_check(self):
        good = self.stream(T0 + 60_000, T0 + 150_000)
        t0, t1 = T0 + 60_000, T0 + 150_000
        res = sc.score_e(stim(t0, t1), good, 3.0, 0, 0, "yes")
        self.assertTrue(res["verdict"].startswith("NOT SCORED"))
        self.assertEqual((res["workers"]["cores"], res["delivery"]["verdict"], res["throttled"]["verdict"]), ("PASS", "PASS", "PASS"))
        self.assertEqual(sc.score_e(stim(t0, t1), good, 3.0, 1, 0, "yes")["verdict"], "FAIL")


# --------------------------------------------------------------------------
# Monitor trials
# --------------------------------------------------------------------------
def trial_samples(spec: List[Any]):
    """spec: [(session id, first received ms, last received ms)] -> two samples per session (first and last)."""
    out = []
    for sid, first, last in spec:
        out.append(mk(0, first - 20, sid=sid, received=first))
        out.append(mk(1, last - 20, sid=sid, received=last))
    return out


F1, L1 = T0 + 100_000, T0 + 200_000      # trial 1: first and last received
F2, L2 = T0 + 400_000, T0 + 500_000      # trial 2
SPEC = [("sess-s1-0000", T0, T0 + 50_000), ("sess-t1-0001", F1, L1), ("sess-t2-0002", F2, L2)]


class MonitorTrials(unittest.TestCase):
    def score(self, transitions, spec=None):
        return sc.score_monitor(trial_samples(spec or SPEC), "sess-s1-0000", [(a, s.upper()) for a, s in transitions])

    def clean(self):
        return [(F1 + 4000, "SYNCHRONIZED"), (L1 + 12_000, "STALE"), (F2 + 5000, "SYNCHRONIZED"), (L2 + 11_000, "STALE")]

    def test_a_clean_run_passes_all_three(self):
        res = self.score(self.clean())
        self.assertEqual((res["M1"]["verdict"], res["M2"]["verdict"], res["M3"]["verdict"]), ("PASS", "PASS", "PASS"))
        self.assertEqual([(r["m1_detection_ms"], r["m3_recovery_ms"], r["m2_bad_transitions"]) for r in res["trials"]],
                         [(12_000, 4000, 0), (11_000, 5000, 0)])
        self.assertEqual(res["n_trials"], 2)

    def test_m1_13_s_is_within_and_13_001_is_not(self):
        base = [(F1 + 4000, "SYNCHRONIZED"), (F2 + 5000, "SYNCHRONIZED"), (L2 + 1000, "STALE")]
        self.assertEqual(self.score(base + [(L1 + 13_000, "STALE")])["M1"]["verdict"], "PASS")
        self.assertEqual(self.score(base + [(L1 + 13_001, "STALE")])["M1"]["verdict"], "FAIL")

    def test_m1_a_stale_not_after_the_last_message_is_ignored_and_none_found_fails(self):
        base = [(F1 + 4000, "SYNCHRONIZED"), (F2 + 5000, "SYNCHRONIZED"), (L2 + 1000, "STALE")]
        res = self.score(base + [(L1, "STALE"), (L1 - 5000, "STALE"), (L1 + 5000, "STALE")])
        self.assertEqual(res["trials"][0]["m1_detection_ms"], 5000)
        res = self.score([(L1, "STALE"), (L1 - 5000, "STALE")])       # nothing after either last message
        self.assertEqual([r["m1_detection_ms"] for r in res["trials"]], [None, None])
        self.assertEqual(res["M1"]["verdict"], "FAIL")

    def test_m3_10_s_is_within_and_10_001_is_not(self):
        base = [(L1 + 1000, "STALE"), (L2 + 1000, "STALE"), (F2 + 1000, "SYNCHRONIZED")]
        self.assertEqual(self.score(base + [(F1 + 10_000, "SYNCHRONIZED")])["M3"]["verdict"], "PASS")
        self.assertEqual(self.score(base + [(F1 + 10_001, "SYNCHRONIZED")])["M3"]["verdict"], "FAIL")

    def test_m3_a_synchronized_not_after_the_first_message_is_ignored(self):
        base = [(L1 + 1000, "STALE"), (L2 + 1000, "STALE"), (F2 + 1000, "SYNCHRONIZED")]
        res = self.score(base + [(F1, "SYNCHRONIZED"), (F1 - 3000, "SYNCHRONIZED"), (F1 + 4000, "SYNCHRONIZED")])
        self.assertEqual(res["trials"][0]["m3_recovery_ms"], 4000)
        res = self.score([(F1, "SYNCHRONIZED"), (F2 - 1, "SYNCHRONIZED"), (F2, "SYNCHRONIZED")])
        self.assertEqual(res["trials"][0]["m3_recovery_ms"], F2 - 1 - F1)    # the first one strictly after F1
        res = self.score([(F1, "SYNCHRONIZED")])                         # none strictly after either first message
        self.assertEqual([r["m3_recovery_ms"] for r in res["trials"]], [None, None])

    def test_m2_ignores_the_first_10_s_and_stops_at_the_last_message(self):
        quiet = [(F1 + 4000, "SYNCHRONIZED"), (L1 + 5000, "STALE"), (F2 + 4000, "SYNCHRONIZED"), (L2 + 5000, "STALE")]
        def bad(at, state="NO_LINK"):
            return self.score(quiet + [(at, state)])["trials"][0]["m2_bad_transitions"]
        self.assertEqual(bad(F1 + 9_999), 0)
        self.assertEqual(bad(F1 + 10_000), 1)
        self.assertEqual(bad(L1), 1)
        self.assertEqual(bad(L1 + 1), 0)
        for state in ("STALE", "NO_LINK", "CLOCK_ANOMALY", "UNKNOWN"):
            self.assertEqual(bad(F1 + 50_000, state), 1, state)
        self.assertEqual(bad(F1 + 50_000, "SYNCHRONIZED"), 0)
        self.assertEqual(self.score(quiet + [(F1 + 50_000, "stale")])["M2"]["verdict"], "FAIL")
        self.assertEqual(self.score(quiet)["M2"]["verdict"], "PASS")

    def test_trials_are_the_sessions_after_session_1_in_time_order(self):
        spec = [("sess-t2-0002", F2, L2), ("sess-s1-0000", T0, T0 + 50_000), ("sess-old-9999", T0 - 900_000, T0 - 800_000), ("sess-t1-0001", F1, L1)]
        res = self.score(self.clean(), spec)
        self.assertEqual([r["session_id"] for r in res["trials"]], ["sess-t1-0001", "sess-t2-0002"])

    def test_no_session_after_session_1_means_no_trials_and_not_scored(self):
        res = self.score(self.clean(), SPEC[:1])
        self.assertEqual(res["trials"], [])
        for key in ("M1", "M2", "M3"):
            self.assertTrue(res[key]["verdict"].startswith("NOT SCORED"), key)

    def test_no_trial_is_padded_or_dropped(self):
        spec = SPEC + [("sess-t3-0003", T0 + 700_000, T0 + 800_000), ("sess-t4-0004", T0 + 900_000, T0 + 950_000)]
        res = self.score(self.clean(), spec)
        self.assertEqual(res["n_trials"], 4)

    def test_no_transition_record_at_all_is_not_scored_so_m2_cannot_pass_on_nothing(self):
        res = self.score([])
        for key in ("M1", "M2", "M3"):
            self.assertTrue(res[key]["verdict"].startswith("NOT SCORED"), key)
        self.assertEqual(res["n_trials"], 2)

    def test_m2_looks_at_every_trial(self):
        quiet = [(F1 + 4000, "SYNCHRONIZED"), (L1 + 5000, "STALE"), (F2 + 4000, "SYNCHRONIZED"), (L2 + 5000, "STALE")]
        self.assertEqual(self.score(quiet + [(F1 + 50_000, "NO_LINK")])["M2"]["verdict"], "FAIL")
        self.assertEqual(self.score(quiet + [(F2 + 50_000, "NO_LINK")])["M2"]["verdict"], "FAIL")
        res = self.score(quiet + [(F2 + 50_000, "NO_LINK")])
        self.assertEqual([r["m2_bad_transitions"] for r in res["trials"]], [0, 1])

    def test_the_verdict_needs_every_trial(self):
        late = [(F1 + 4000, "SYNCHRONIZED"), (L1 + 12_000, "STALE"), (F2 + 5000, "SYNCHRONIZED"), (L2 + 14_000, "STALE")]
        res = self.score(late)
        self.assertEqual((res["M1"]["verdict"], res["M3"]["verdict"]), ("FAIL", "PASS"))


class TransitionFile(TmpCase):
    def test_state_field_candidates_and_override(self):
        path = write_lines(self.tmp / "t.jsonl", [{"event": "start", "at_ms": 1}, {"event": "transition", "at_ms": 5, "to": "stale"},
                                                   {"event": "transition", "at_ms": 3, "from": "STALE", "to": "synchronized", "state": "Synchronized"}])
        self.assertEqual(sc.load_transitions(path, None), ([(3, "SYNCHRONIZED"), (5, "STALE")], 1))
        for key in ("to_state", "new_state", "state"):
            single = write_lines(self.tmp / ("k_%s.jsonl" % key), [{"event": "transition", "at_ms": 7, key: "UNKNOWN"}])
            self.assertEqual(sc.load_transitions(single, None), ([(7, "UNKNOWN")], 0), key)
        path = write_lines(self.tmp / "t2.jsonl", [{"event": "transition", "at_ms": 5, "verdict": "NO_LINK"}])
        self.assertEqual(sc.load_transitions(path, "verdict"), ([(5, "NO_LINK")], 0))
        with self.assertRaises(sc.InputError) as ctx:
            sc.load_transitions(path, None)
        self.assertIn("line 1", str(ctx.exception))

    def test_state_fields_that_disagree_are_not_guessed(self):
        path = write_lines(self.tmp / "t.jsonl", [{"event": "transition", "at_ms": 3, "state": "UNKNOWN", "to": "SYNCHRONIZED"}])
        with self.assertRaises(sc.InputError) as ctx:
            sc.load_transitions(path, None)
        self.assertIn("line 1", str(ctx.exception))
        self.assertIn("disagree", str(ctx.exception))
        self.assertEqual(sc.load_transitions(path, "state"), ([(3, "UNKNOWN")], 0))
        self.assertEqual(sc.load_transitions(path, "to"), ([(3, "SYNCHRONIZED")], 0))

    def test_at_ms_must_be_an_integer(self):
        path = write_lines(self.tmp / "t.jsonl", [{"event": "transition", "at_ms": "5", "to": "STALE"}])
        with self.assertRaises(sc.InputError):
            sc.load_transitions(path, None)


# --------------------------------------------------------------------------
# Loading, sessions, malformed input, the command line
# --------------------------------------------------------------------------
class Loading(TmpCase):
    def test_duplicate_seq_keeps_the_first_record_and_counts_the_rest(self):
        recs = [msg(0), msg(1), msg(1, ages=900, status="duplicate"), msg(2)]
        samples = sc.load_receiver(self.receiver(recs))
        kept, dropped = sc.session_messages(samples, SID)
        self.assertEqual(([m.seq for m in kept], dropped), ([0, 1, 2], 1))
        self.assertEqual(sc.score_a(kept)["verdict"], "PASS")        # the duplicate's 900 ms never counted

    def test_messages_are_taken_in_sender_order_whatever_the_file_order(self):
        samples = sc.load_receiver(self.receiver([msg(2), msg(0), msg(1)]))
        self.assertEqual([m.seq for m in sc.session_messages(samples, SID)[0]], [0, 1, 2])

    def test_stale_and_stale_session_messages_are_kept_as_sent(self):
        samples = sc.load_receiver(self.receiver([msg(0), msg(1, status="stale"), msg(2, status="stale_session")]))
        self.assertEqual(len(sc.session_messages(samples, SID)[0]), 3)

    def test_a_message_with_rejected_features_loads_and_is_counted(self):
        samples = sc.load_receiver(self.receiver([msg(0, omit=("cpu_utilization",), rejected=("cpu_utilization",))]))
        self.assertEqual((samples[0].rejected, "cpu_utilization" in samples[0].measurements), (1, False))

    def test_other_record_types_are_ignored(self):
        samples = sc.load_receiver(self.receiver([{"type": "start", "started_at_ms": 1}, {"type": "probe_served", "t1": 1}, msg(0)]))
        self.assertEqual(len(samples), 1)

    def test_empty_receiver_log_loads_nothing_and_the_cli_does_not_crash(self):
        path = self.receiver([])
        self.assertEqual(sc.load_receiver(path), [])
        code, out, _ = run_cli("--receiver", str(path))
        self.assertEqual(code, 0)
        self.assertIn("A: NOT SCORED", out)
        self.assertIn("M1, M2, M3: NOT SCORED", out)

    def bad(self, lines: List[Any], expect_line: int, fragment: str = ""):
        path = self.receiver(lines)
        with self.assertRaises(sc.InputError) as ctx:
            sc.load_receiver(path)
        self.assertIn("line %d" % expect_line, str(ctx.exception))
        self.assertIn(fragment, str(ctx.exception))
        code, out, err = run_cli("--receiver", str(path))
        self.assertEqual((code, out), (2, ""))
        self.assertIn("line %d" % expect_line, err)

    def test_malformed_lines_name_the_line(self):
        self.bad([msg(0), "{not json", msg(1)], 2, "not valid JSON")
        self.bad([msg(0), msg(1), json.dumps(msg(2))[:40]], 3, "not valid JSON")       # a line cut short
        self.bad([msg(0), "", msg(1)], 2, "blank line")
        self.bad([msg(0), "[1, 2]"], 2, "not a JSON object")
        self.bad([msg(0), '{"type": "sample", "x": NaN}'], 2, "non-finite")

    def test_malformed_records_name_the_line_and_the_field(self):
        no_seq = msg(1)
        del no_seq["seq"]
        self.bad([msg(0), no_seq], 2, "seq")
        no_meas = msg(1)
        del no_meas["measurements"]
        self.bad([msg(0), no_meas], 2, "measurements")
        no_stamp = msg(1)
        del no_stamp["measurements"]["memory_utilization"]["measured_at_ms"]
        self.bad([msg(0), no_stamp], 2, "measured_at_ms")
        no_value = msg(1)
        del no_value["measurements"]["cpu_frequency_khz"]["value"]
        self.bad([msg(0), no_value], 2, "value")
        bool_seq = msg(1)
        bool_seq["seq"] = True
        self.bad([msg(0), bool_seq], 2, "seq")
        no_type = {"seq": 1}
        self.bad([msg(0), no_type], 2, "type")
        no_session = msg(1)
        no_session["session_id"] = ""
        self.bad([msg(0), no_session], 2, "session_id")

    def test_invalid_utf8_names_the_line(self):
        path = self.tmp / "bytes.jsonl"
        path.write_bytes((json.dumps(msg(0)) + "\n").encode("utf-8") + b'{"type": "\xff"}\n')
        with self.assertRaises(sc.InputError) as ctx:
            sc.load_receiver(path)
        self.assertIn("line 2", str(ctx.exception))

    def test_a_missing_file_is_an_error_not_a_crash(self):
        code, out, err = run_cli("--receiver", str(self.tmp / "nope.jsonl"))
        self.assertEqual((code, out), (2, ""))
        self.assertIn("nope.jsonl", err)
        self.assertNotIn(str(self.tmp), err)

    def test_reference_stimulus_and_transitions_files_name_the_bad_line(self):
        ref = write_lines(self.tmp / "ref.jsonl", [{"type": "start", "t_epoch_ms": 1}, "oops"])
        stim_path = write_lines(self.tmp / "stim.jsonl", [{"type": "start", "t_epoch_ms": 1, "pinned_cpus": [0]}, {"type": "end"}])
        trans = write_lines(self.tmp / "trans.jsonl", [{"event": "transition", "at_ms": 1, "to": "STALE"}, "{"])
        for flag, path in (("--reference", ref), ("--stimulus", stim_path), ("--transitions", trans)):
            code, out, err = run_cli(flag, str(path))
            self.assertEqual((code, out), (2, ""), flag)
            self.assertIn("line 2", err, flag)

    def test_reference_sample_without_process_time_is_an_error(self):
        ref = write_lines(self.tmp / "ref.jsonl", [{"type": "start", "t_epoch_ms": 1}, {"type": "sample", "t_done_mono_ns": 5}])
        with self.assertRaises(sc.InputError) as ctx:
            sc.load_reference(ref)
        self.assertIn("line 2", str(ctx.exception))

    def test_stimulus_pinned_cpus_must_be_a_list_of_integers_or_null(self):
        path = write_lines(self.tmp / "s.jsonl", [{"type": "start", "t_epoch_ms": 1, "pinned_cpus": "0,1"}])
        with self.assertRaises(sc.InputError):
            sc.load_stimulus(path)
        path = write_lines(self.tmp / "s2.jsonl", [{"type": "start", "t_epoch_ms": 1, "pinned_cpus": None}, {"type": "phase_start"}, {"type": "end", "t_epoch_ms": 9}])
        info = sc.load_stimulus(path)
        self.assertEqual((len(info.starts), len(info.ends)), (1, 1))

    def test_empty_reference_stimulus_and_transitions_files(self):
        empty = write_lines(self.tmp / "empty.jsonl", [])
        rec = self.receiver([msg(0), msg(1)])
        code, out, _ = run_cli("--receiver", str(rec), "--reference", str(empty), "--stimulus", str(empty), "--transitions", str(empty))
        self.assertEqual(code, 0)
        self.assertIn("C: NOT SCORED", out)
        self.assertIn("(i) logger CPU cost: NOT SCORED", out)
        self.assertIn("delivery: NOT SCORED", out)
        self.assertIn("M1: NOT SCORED", out)


class SessionsAndCli(TmpCase):
    def two_sessions(self):
        recs = [msg(0, sid="sess-xxxx-0001"), msg(1, sid="sess-xxxx-0001", ages=900),
                msg(0, T0 + 500_000, sid="sess-yyyy-0002"), msg(1, T0 + 503_000, sid="sess-yyyy-0002"), msg(2, T0 + 506_000, sid="sess-yyyy-0002")]
        return self.receiver(recs)

    def test_two_sessions_without_session_lists_them_and_exits_2(self):
        code, out, err = run_cli("--receiver", str(self.two_sessions()))
        self.assertEqual((code, out), (2, ""))
        self.assertIn("sess-xxxx-0001", err)
        self.assertIn("sess-yyyy-0002", err)
        self.assertIn("samples 2", err)
        self.assertIn("samples 3", err)
        self.assertRegex(err, r"first \d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d+Z")
        self.assertIn("not guessed", err)

    def test_session_selects_the_messages_and_nothing_else(self):
        path = self.two_sessions()
        _, out_x, _ = run_cli("--receiver", str(path), "--session", "sess-xxxx-0001")
        _, out_y, _ = run_cli("--receiver", str(path), "--session", "sess-yyyy-0002")
        self.assertIn("reading 1 (any measurement above): 1 messages above", out_x)
        self.assertIn("reading 1 (any measurement above): 0 messages above", out_y)
        self.assertIn("Session sess-yyyy-0002: 3 messages kept", out_y)

    def test_unknown_session_is_an_error_listing_the_known_ones(self):
        code, out, err = run_cli("--receiver", str(self.two_sessions()), "--session", "nope")
        self.assertEqual((code, out), (2, ""))
        self.assertIn("sess-xxxx-0001", err)

    def test_one_session_needs_no_session_flag(self):
        code, out, _ = run_cli("--receiver", str(self.receiver([msg(0), msg(1)])))
        self.assertEqual(code, 0)
        self.assertIn("Session %s: 2 messages kept" % SID, out)

    def test_sessions_are_listed_in_time_order(self):
        samples = sc.load_receiver(self.two_sessions())
        self.assertEqual([r.session_id for r in sc.list_sessions(samples)], ["sess-xxxx-0001", "sess-yyyy-0002"])
        self.assertEqual([r.count for r in sc.list_sessions(samples)], [2, 3])
        # time order, not alphabetical order and not file order
        later_first = [msg(0, T0 + 900_000, sid="sess-aaaa-0009"), msg(0, T0, sid="sess-zzzz-0001"), msg(1, T0 + 3000, sid="sess-zzzz-0001")]
        listed = sc.list_sessions(sc.load_receiver(self.receiver(later_first, "later.jsonl")))
        self.assertEqual([r.session_id for r in listed], ["sess-zzzz-0001", "sess-aaaa-0009"])
        self.assertEqual((listed[0].first_ms, listed[0].last_ms), (T0 + 20, T0 + 3020))

    def test_a_non_ascii_name_cannot_crash_an_ascii_terminal(self):
        rec = self.receiver([msg(0, sid="sess-éé-0001"), msg(1, sid="sess-éé-0001")], "récepteur.jsonl")
        raw = io.BytesIO()
        ascii_out = io.TextIOWrapper(raw, encoding="ascii", errors="strict", write_through=True)
        err = io.StringIO()
        with contextlib.redirect_stdout(ascii_out), contextlib.redirect_stderr(err):
            code = sc.main(["--receiver", str(rec)])
        self.assertEqual(code, 0)
        self.assertIn(b"sess-??-0001", raw.getvalue())

    def test_an_empty_session_list_is_an_error_not_a_guess(self):
        with self.assertRaises(sc.SessionChoiceError) as ctx:
            sc.choose_session([], None)
        self.assertIn("holds no session", str(ctx.exception))

    def test_an_existing_output_file_is_refused_before_anything_is_read(self):
        out_path = self.tmp / "report.json"
        out_path.write_text("keep me", encoding="utf-8")
        bad = write_lines(self.tmp / "bad.jsonl", ["{not json"])
        code, out, err = run_cli("--receiver", str(bad), "--json", str(out_path))
        self.assertEqual((code, out), (2, ""))
        self.assertIn("will not be overwritten", err)
        self.assertNotIn("not valid JSON", err)
        self.assertEqual(out_path.read_text(encoding="utf-8"), "keep me")

    def test_full_cli_run_prints_the_header_and_one_verdict_per_criterion(self):
        rec = self.receiver([msg(i, T0 + 3000 * i) for i in range(0, 30)])
        code, out, err = run_cli("--receiver", str(rec))
        self.assertEqual((code, err), (0, ""))
        for text in sc.PLAN_CRITERIA + sc.MONITOR_CRITERIA:
            self.assertIn(text, out)
        for label in ("A (reading 1): PASS", "B: NOT SCORED", "C: NOT SCORED", "E: NOT SCORED", "M1, M2, M3: NOT SCORED"):
            self.assertIn(label, out)
        self.assertNotIn("overall", out.lower().replace("no overall pass", ""))

    def test_nothing_given_scores_nothing_and_does_not_crash(self):
        code, out, _ = run_cli()
        self.assertEqual(code, 0)
        self.assertIn("A: NOT SCORED", out)

    def test_json_output_is_created_exclusively(self):
        rec = self.receiver([msg(0), msg(1)])
        out_path = self.tmp / "report.json"
        code, _, _ = run_cli("--receiver", str(rec), "--json", str(out_path))
        self.assertEqual(code, 0)
        data = json.loads(out_path.read_text(encoding="utf-8"))
        self.assertEqual(data["A"]["verdict"], "PASS")
        before = out_path.read_bytes()
        code, out, err = run_cli("--receiver", str(rec), "--out", str(out_path))
        self.assertEqual((code, out), (2, ""))
        self.assertIn("will not be overwritten", err)
        self.assertEqual(out_path.read_bytes(), before)

    def test_json_output_is_refused_under_a_pi_runs_directory(self):
        runs = self.tmp / "_pi_runs"
        runs.mkdir()
        code, out, err = run_cli("--receiver", str(self.receiver([msg(0)])), "--json", str(runs / "x.json"))
        self.assertEqual((code, out), (2, ""))
        self.assertFalse((runs / "x.json").exists())

    def test_inputs_are_not_modified_and_nothing_else_is_written(self):
        paths = [self.receiver([msg(i, T0 + 3000 * i) for i in range(0, 20)]),
                 write_lines(self.tmp / "ref.jsonl", [{"type": "start", "t_epoch_ms": T0 + 20_000}, {"type": "sample", "t_done_mono_ns": 1, "process_time_s": 0.1}, {"type": "sample", "t_done_mono_ns": 2_000_000_000, "process_time_s": 0.2}]),
                 write_lines(self.tmp / "stim.jsonl", [{"type": "start", "t_epoch_ms": T0, "pinned_cpus": [0, 1]}, {"type": "end", "t_epoch_ms": T0 + 30_000}]),
                 write_lines(self.tmp / "trans.jsonl", [{"event": "transition", "at_ms": 5, "to": "STALE"}])]
        sender = self.tmp / "sender.txt"
        sender.write_text(ntp_line("start", GOOD_TRUE, True) + "\n" + ntp_line("end", GOOD_TRUE, True) + "\n", encoding="utf-8")
        snapshot = {p.name: p.read_bytes() for p in self.tmp.iterdir()}
        code, _, _ = run_cli("--receiver", str(paths[0]), "--reference", str(paths[1]), "--stimulus", str(paths[2]), "--transitions", str(paths[3]),
                             "--sender-log", str(sender), "--throttled-after", "0x0", "--cpuinfo-readable", "yes")
        self.assertEqual(code, 0)
        self.assertEqual({p.name: p.read_bytes() for p in self.tmp.iterdir()}, snapshot)

    def test_output_holds_no_path_ip_or_mac(self):
        ip = ".".join(("203", "0", "113", "9"))
        mac = ":".join(("de", "ad", "be", "ef", "00", "01"))
        sender = self.tmp / "sender.txt"
        sender.write_text("pi_sender session=abc -> %s:8080 via %s\n" % (ip, mac) + ntp_line("start", GOOD_TRUE, True) + "\n"
                          + ntp_line("end", GOOD_TRUE, True) + "\n", encoding="utf-8")
        rec = self.receiver([msg(0), msg(1)])
        out_path = self.tmp / "r.json"
        code, out, err = run_cli("--receiver", str(rec), "--sender-log", str(sender), "--json", str(out_path))
        everything = out + err + out_path.read_text(encoding="utf-8")
        self.assertEqual(code, 0)
        for secret in (ip, mac, str(self.tmp), self.tmp.name, os.path.expanduser("~")):
            self.assertNotIn(secret, everything)
        self.assertIsNone(re.search(r"\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b", everything))

    def test_monitor_through_the_command_line(self):
        spec = SPEC
        recs = []
        for s in trial_samples(spec):
            recs.append(msg(s.seq, s.sent_at_ms, sid=s.session_id, received=s.received_at_ms))
        rec = self.receiver(recs)
        trans = write_lines(self.tmp / "trans.jsonl", [{"event": "transition", "at_ms": F1 + 4000, "to": "SYNCHRONIZED"},
                                                       {"event": "transition", "at_ms": L1 + 12_000, "to": "STALE"},
                                                       {"event": "transition", "at_ms": F2 + 5000, "to": "SYNCHRONIZED"},
                                                       {"event": "transition", "at_ms": L2 + 11_000, "to": "STALE"}])
        code, out, err = run_cli("--receiver", str(rec), "--session", "sess-s1-0000", "--transitions", str(trans))
        self.assertEqual((code, err), (0, ""))
        for line in ("trials: n=2", "M1: PASS", "M2: PASS", "M3: PASS", "M1 detection 12000 ms, M3 recovery 4000 ms"):
            self.assertIn(line, out)
        self.assertIn("this log has 2", out)


# --------------------------------------------------------------------------
# The criteria text, and what the scorer may do
# --------------------------------------------------------------------------
class CriteriaTextAndReadOnly(unittest.TestCase):
    def test_embedded_criteria_equal_plan_lines_26_to_34(self):
        self.assertTrue(PLAN.is_file(), "the plan file is missing: %s" % PLAN.name)
        lines = PLAN.read_text(encoding="utf-8").splitlines()
        self.assertGreaterEqual(len(lines), 34)
        embedded = []
        for text in sc.PLAN_CRITERIA:
            embedded += [text, ""]
        self.assertEqual(lines[sc.PLAN_FIRST_LINE - 1:sc.PLAN_FIRST_LINE - 1 + 9], embedded[:-1])
        self.assertEqual(sc.PLAN_FIRST_LINE, 26)
        self.assertEqual(sc.PLAN_FILE, "notes/PI_SESSION1_PLAN_2026-10-13.md")

    def test_the_plan_criteria_are_in_a_to_e_order(self):
        self.assertEqual([t[:3] for t in sc.PLAN_CRITERIA], ["A. ", "B. ", "C. ", "D. ", "E. "])

    def test_monitor_criteria_text(self):
        self.assertEqual(sc.MONITOR_M1, "M1 In each trial, STALE is printed within 13 s of the last message the receiver logged.")
        self.assertEqual(sc.MONITOR_M2, "M2 0 transitions to STALE, NO_LINK, CLOCK_ANOMALY or UNKNOWN while the sender runs normally, ignoring the first 10 s after each restart.")
        self.assertEqual(sc.MONITOR_M3, "M3 In each trial, SYNCHRONIZED is printed within 10 s of the first message of the new session.")
        self.assertEqual(sc.MONITOR_NOTE, "(Observations from 3 trials, not a validation.)")

    def source(self) -> str:
        return SCORER_PATH.read_text(encoding="utf-8")

    def test_no_subprocess_socket_network_or_filesystem_modifying_import(self):
        forbidden = {"subprocess", "socket", "urllib", "http", "ssl", "ftplib", "smtplib", "telnetlib", "requests", "asyncio",
                     "multiprocessing", "ctypes", "os", "shutil", "tempfile", "glob", "pathlib2", "sched", "webbrowser"}
        tree = ast.parse(self.source())
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported |= {a.name.split(".")[0] for a in node.names}
            elif isinstance(node, ast.ImportFrom):
                imported.add((node.module or "").split(".")[0])
        self.assertEqual(imported & forbidden, set(), imported & forbidden)
        self.assertLessEqual(imported, {"__future__", "argparse", "bisect", "datetime", "json", "math", "re", "statistics", "sys", "pathlib", "typing"})

    def test_the_only_write_mode_open_is_the_exclusive_json_output(self):
        tree = ast.parse(self.source())
        modes, attribute_calls = [], set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                if isinstance(node.func, ast.Name) and node.func.id == "open":
                    mode = node.args[1] if len(node.args) > 1 else next((k.value for k in node.keywords if k.arg == "mode"), None)
                    modes.append(mode.value if isinstance(mode, ast.Constant) else None)
                elif isinstance(node.func, ast.Attribute):
                    attribute_calls.add(node.func.attr)
        self.assertEqual(modes, ["x"])
        banned = {"write_text", "write_bytes", "unlink", "rmdir", "rename", "replace", "mkdir", "touch", "symlink_to", "chmod",
                  "truncate", "system", "popen", "remove", "makedirs", "open", "write", "writelines"}
        self.assertEqual(attribute_calls & banned, set(), attribute_calls & banned)

    def test_the_old_log_directory_is_unchanged_by_a_run(self):
        runs = ROOT / "notes" / "_pi_runs"
        before = {p.name: (p.stat().st_size, p.stat().st_mtime_ns) for p in runs.iterdir()} if runs.is_dir() else {}
        if LOG_1013.is_file():
            run_cli("--receiver", str(LOG_1013))
        after = {p.name: (p.stat().st_size, p.stat().st_mtime_ns) for p in runs.iterdir()} if runs.is_dir() else {}
        self.assertEqual(before, after)


# --------------------------------------------------------------------------
# Regression on the old receiver log (numbers recomputed independently before the scorer was written)
# --------------------------------------------------------------------------
class RegressionOnTheOldLog(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not LOG_1013.is_file():
            raise AssertionError("REGRESSION LOG MISSING: %s is not there, so the A and C regression cannot run. "
                                 "This is a failure, not a skip." % LOG_1013.name)
        samples = sc.load_receiver(LOG_1013)
        cls.session = sc.choose_session(samples, None)
        cls.msgs, cls.dropped = sc.session_messages(samples, cls.session)

    def test_log_shape(self):
        self.assertEqual((len(self.msgs), self.dropped), (854, 0))
        self.assertEqual([m.seq for m in self.msgs], list(range(854)))

    def test_a_regression(self):
        res = sc.score_a(self.msgs)
        r1, r2 = res["reading1"], res["reading2"]
        self.assertEqual((r1["above"], r1["largest_age_min"], r1["largest_age_max"], r1["others_max_largest_age"]), (42, 258, 349, 2))
        self.assertEqual((r2["above"], r2["smallest_age_min"], r2["smallest_age_max"], r2["others_max_smallest_age"]), (42, 257, 347, 0))
        self.assertEqual(r1["seqs"], r2["seqs"])
        self.assertEqual(res["verdict"], "FAIL")

    def test_c_regression_on_a_whole_run_window(self):
        flagged = set(sc.score_a(self.msgs)["reading1"]["seqs"])
        after_flagged = {s + 1 for s in flagged}
        res = sc.score_c(self.msgs, None, window_ms=None)
        self.assertEqual(res["window"]["messages"], 853)
        cpu = res["cpu"]
        self.assertEqual((cpu["above_count"], cpu["with_value"]), (45, 853))
        in_set = len(set(cpu["above_seqs"]) & after_flagged)
        self.assertEqual((in_set, cpu["above_count"] - in_set, cpu["with_value"] - len(after_flagged)), (42, 3, 811))
        f1 = res["freq"]["reading1_first_excluded"]
        in_set = len(set(f1["seqs"]) & after_flagged)
        self.assertEqual((f1["count"], f1["of"], in_set, f1["count"] - in_set, f1["of"] - len(after_flagged)), (46, 853, 42, 4, 811))
        f2 = res["freq"]["reading2_first_included"]
        self.assertEqual((f2["count"], f2["of"], f2["first_message_is_1400000"]), (47, 854, True))
        self.assertEqual(f2["count"] - in_set, 5)
        self.assertEqual(f2["of"] - len(after_flagged), 812)

    def test_end_to_end_run_on_the_three_allowed_logs(self):
        for path in (LOG_1013,) + OTHER_ALLOWED_LOGS:
            self.assertTrue(path.is_file(), "allowed log missing: %s" % path.name)
            code, out, err = run_cli("--receiver", str(path))
            self.assertEqual((code, err), (0, ""), path.name)
            self.assertIn("== A. age at send", out)
        code, out, _ = run_cli("--receiver", str(LOG_1013))
        self.assertIn("reading 1 (any measurement above): 42 messages above; largest age per message 258-349 ms", out)


# --------------------------------------------------------------------------
# Second round: gaps an independent review found in the first tests, and the behaviour added after it
# --------------------------------------------------------------------------
class AgeOthers(unittest.TestCase):
    def test_others_are_the_messages_not_flagged_under_the_same_reading(self):
        res = sc.score_a([mk(0, ages={"cpu_utilization": 300}), mk(1)])
        self.assertEqual(res["reading1"]["others_max_largest_age"], 2)       # not 300: message 0 is flagged under reading 1
        res = sc.score_a([mk(0, ages={"cpu_utilization": 300, "memory_utilization": 50, "cpu_temperature_c": 50, "cpu_frequency_khz": 50}), mk(1)])
        self.assertEqual((res["reading2"]["above"], res["reading2"]["others_max_smallest_age"]), (0, 50))


class StrictNumbersAndNesting(TmpCase):
    def err_for(self, line: Any, loader, label: str = "receiver") -> str:
        path = write_lines(self.tmp / (label + ".jsonl"), [msg(0), line] if label == "receiver" else [line])
        with self.assertRaises(sc.InputError) as ctx:
            loader(path)
        return str(ctx.exception)

    def test_deeply_nested_json_is_a_clean_error(self):
        text = self.err_for("[" * 100_000, sc.load_receiver)
        self.assertIn("line 2", text)
        self.assertIn("not valid JSON", text)

    def test_integers_too_large_for_a_float_are_a_clean_error(self):
        bad = msg(1)
        bad["measurements"]["cpu_temperature_c"]["value"] = 10 ** 400
        self.assertIn("line 2", self.err_for(json.dumps(bad), sc.load_receiver))
        self.assertIn("line 1", self.err_for('{"type": "sample", "t_done_mono_ns": 5, "process_time_s": 1' + "0" * 400 + "}", sc.load_reference, "reference"))
        ok = msg(1)
        ok["measurements"]["cpu_temperature_c"]["value"] = 2 ** 63 - 1
        self.assertEqual(len(sc.load_receiver(self.receiver([msg(0), ok]))), 2)
        bad["measurements"]["cpu_temperature_c"]["value"] = 2 ** 63
        self.assertIn("line 2", self.err_for(json.dumps(bad), sc.load_receiver))
        huge_seq = msg(1)
        huge_seq["seq"] = 2 ** 63
        self.assertIn("line 2", self.err_for(json.dumps(huge_seq), sc.load_receiver))

    def test_a_float_literal_that_overflows_to_infinity_is_rejected(self):
        line = ('{"type": "sample", "session_id": "sess-aaaa-0001", "seq": 1, "status": "applied", "sent_at_ms": 1, "received_at_ms": 1, '
                '"measurements": {"cpu_temperature_c": {"value": 1e999, "measured_at_ms": 1}}, "rejected_features": []}')
        text = self.err_for(line, sc.load_receiver)
        self.assertIn("line 2", text)
        self.assertIn("value", text)

    def test_a_last_line_cut_short_without_a_newline_is_an_error_not_a_silent_skip(self):
        path = self.tmp / "cut.jsonl"
        path.write_bytes((json.dumps(msg(0)) + "\n" + json.dumps(msg(1)) + "\n" + json.dumps(msg(2))[:50]).encode("utf-8"))
        with self.assertRaises(sc.InputError) as ctx:
            sc.load_receiver(path)
        self.assertIn("line 3", str(ctx.exception))
        code, out, err = run_cli("--receiver", str(path))
        self.assertEqual((code, out), (2, ""))

    def test_a_complete_last_line_without_a_newline_is_read(self):
        path = self.tmp / "nonl.jsonl"
        path.write_bytes((json.dumps(msg(0)) + "\n" + json.dumps(msg(1))).encode("utf-8"))
        self.assertEqual(len(sc.load_receiver(path)), 2)

    def test_errors_do_not_echo_the_offending_line(self):
        marker = ".".join(("198", "51", "100", "23"))
        path = self.tmp / "echo.jsonl"
        path.write_text(json.dumps(msg(0)) + "\n" + '{"type": "sample", "host": %s}' % marker + "\n", encoding="utf-8")
        code, out, err = run_cli("--receiver", str(path))
        self.assertEqual(code, 2)
        self.assertNotIn(marker, err)
        sender = self.tmp / "sender.txt"
        sender.write_text("ntp check (end): garbled %s\n" % marker, encoding="utf-8")
        code, out, err = run_cli("--sender-log", str(sender))
        self.assertEqual(code, 2)
        self.assertNotIn(marker, err)
        self.assertIn("line 1", err)


class CommandLineEdges(TmpCase):
    def test_json_path_whose_directory_is_missing_is_a_clean_error(self):
        rec = self.receiver([msg(0), msg(1)])
        code, out, err = run_cli("--receiver", str(rec), "--json", str(self.tmp / "nodir" / "x.json"))
        self.assertEqual((code, out), (2, ""))
        self.assertIn("does not exist", err)

    def test_json_file_that_cannot_be_created_is_a_clean_error(self):
        rec = self.receiver([msg(0), msg(1)])
        with mock.patch.object(sc, "open", side_effect=PermissionError("no"), create=True):
            code, out, err = run_cli("--receiver", str(rec), "--json", str(self.tmp / "x.json"))
        self.assertEqual((code, out), (2, ""))
        self.assertIn("cannot be created", err)
        self.assertIn("PermissionError", err)

    def test_empty_receiver_log_with_a_transitions_file_does_not_crash(self):
        rec = self.receiver([])
        trans = write_lines(self.tmp / "t.jsonl", [{"event": "transition", "at_ms": 5, "to": "STALE"}])
        code, out, err = run_cli("--receiver", str(rec), "--transitions", str(trans))
        self.assertEqual((code, err), (0, ""))
        self.assertIn("M1, M2, M3: NOT SCORED", out)

    def test_sender_interval_must_be_a_positive_finite_number(self):
        rec = str(self.receiver([msg(0), msg(1)]))
        for bad in ("0", "-1", "nan", "inf", "abc"):
            code, out, _ = run_cli("--receiver", rec, "--sender-interval-s", bad)
            self.assertEqual((code, out), (2, ""), bad)
        self.assertEqual(run_cli("--receiver", rec, "--sender-interval-s", "0.5")[0], 0)

    def test_stimulus_counts_must_be_integers(self):
        for field, value in (("pinned_cpus", [0, "a"]), ("n_workers", "4"), ("n_cpus", 4.5)):
            record = {"type": "start", "t_epoch_ms": 1, "pinned_cpus": [0], "n_workers": 1, "n_cpus": 4}
            record[field] = value
            with self.assertRaises(sc.InputError, msg=field):
                sc.load_stimulus(write_lines(self.tmp / ("s_%s.jsonl" % field), [record]))

    def test_only_a_throttled_before_value_is_still_reported(self):
        code, out, _ = run_cli("--throttled-before", "0x10000")
        self.assertEqual(code, 0)
        self.assertIn("throttled: NOT SCORED: --throttled-after not given", out)
        self.assertIn("throttled before the run: 0x10000: bit 0 False, bit 16 True", out)

    def test_throttled_and_cpuinfo_values_reach_the_right_lines(self):
        for after, line in (("0x1", "bit 0 True, bit 16 False => reading 1 (neither) FAIL, reading 2 (bit 0 only) FAIL"),
                            ("0x10000", "bit 0 False, bit 16 True => reading 1 (neither) FAIL, reading 2 (bit 0 only) PASS"),
                            ("0x0", "bit 0 False, bit 16 False => reading 1 (neither) PASS, reading 2 (bit 0 only) PASS")):
            _, out, _ = run_cli("--throttled-after", after, "--throttled-before", "0x4", "--cpuinfo-readable", "yes")
            self.assertIn("throttled after the run: 0x%x: %s" % (int(after, 16), line), out)
            self.assertIn("throttled before the run: 0x4: bit 0 False, bit 16 False", out)
            self.assertIn("cpuinfo_cur_freq readable as the normal user: yes", out)
        _, out, _ = run_cli("--cpuinfo-readable", "no")
        self.assertIn("cpuinfo_cur_freq readable as the normal user: no", out)


class SessionListing(TmpCase):
    def test_a_sessions_first_and_last_times_are_its_earliest_and_latest_receipts(self):
        recs = [msg(1, T0 + 3000, received=T0 + 9000), msg(0, T0, received=T0 + 3000), msg(2, T0 + 6000, received=T0 + 6000)]
        row = sc.list_sessions(sc.load_receiver(self.receiver(recs)))[0]
        self.assertEqual((row.first_ms, row.last_ms, row.count), (T0 + 3000, T0 + 9000, 3))

    def test_the_listing_shows_both_times_in_iso_and_in_ms(self):
        self.assertEqual(sc.iso_utc(1_760_000_000_000), "2025-10-09T08:53:20.000000Z")
        self.assertEqual(sc.iso_utc(1_760_000_003_020), "2025-10-09T08:53:23.020000Z")
        self.assertEqual(sc.iso_utc(10 ** 30), "?")
        recs = [msg(0, sid="sess-xxxx-0001"), msg(1, sid="sess-xxxx-0001"), msg(0, T0 + 500_000, sid="sess-yyyy-0002")]
        code, out, err = run_cli("--receiver", str(self.receiver(recs)))
        self.assertEqual(code, 2)
        self.assertIn("session sess-xxxx-0001  first 2025-10-09T08:53:20.020000Z (1760000000020)  "
                      "last 2025-10-09T08:53:23.020000Z (1760000003020)  samples 2", err)
        self.assertIn("session sess-yyyy-0002  first 2025-10-09T09:01:40.020000Z (1760000500020)  "
                      "last 2025-10-09T09:01:40.020000Z (1760000500020)  samples 1", err)


class CleanRunDetails(unittest.TestCase):
    def test_a_clean_run_has_a_passing_sub_verdict_everywhere(self):
        res = sc.score_c([mk(i, T0 + 3000 * i) for i in range(0, 200)], None)
        self.assertEqual((res["cpu"]["verdict"], res["pairs"]["verdict"], res["freq"]["reading1_first_excluded"]["verdict"],
                          res["freq"]["reading2_first_included"]["verdict"], res["verdict"]), ("PASS",) * 5)

    def test_c_fails_on_the_cpu_count_alone(self):
        msgs = [mk(0, T0)] + [mk(i, T0 + 7000 * i, cpu=2.0) for i in (1, 2, 3)]      # 3 above 1.0, none 60-63 s apart, no 1400000
        res = sc.score_c(msgs, None)
        self.assertEqual((res["cpu"]["above_count"], res["pairs"]["sent_inclusive"], res["verdict"]), (3, 0, "FAIL"))

    def test_the_window_reports_its_span_and_what_truncation_dropped(self):
        res = sc.score_c([mk(i, T0 + 3000 * i) for i in range(0, 20)], None)
        self.assertEqual((res["window"]["span_ms"], res["window"]["dropped_by_truncation"], res["window"]["messages"]), (57_000, 0, 19))


class WindowCoverage(unittest.TestCase):
    def window(self, offsets, logger=None, interval: float = 3.0):
        msgs = [mk(0, T0)] + [mk(i + 1, T0 + t) for i, t in enumerate(offsets)]
        return sc.score_c(msgs, logger, interval_s=interval)

    def test_a_steady_run_is_covered(self):
        res = self.window(range(3000, 600_000, 3000))
        self.assertEqual((res["window"]["covered"], res["window"]["head_silence_ms"], res["window"]["tail_silence_ms"]), (True, 3000, 3000))

    def test_silence_at_the_end_of_the_window_is_flagged_at_twice_the_interval(self):
        ok = self.window([3000, 594_000])
        self.assertEqual((ok["window"]["tail_silence_ms"], ok["window"]["covered"]), (6000, True))
        short = self.window([3000, 593_999])
        self.assertEqual((short["window"]["tail_silence_ms"], short["window"]["covered"]), (6001, False))
        self.assertEqual(short["verdict"], "PASS")                      # the flag never changes the verdict

    def test_silence_at_the_start_of_the_window_is_flagged_at_twice_the_interval(self):
        self.assertTrue(self.window([6000, 594_000])["window"]["covered"])
        late = self.window([6001, 594_000])
        self.assertEqual((late["window"]["head_silence_ms"], late["window"]["covered"]), (6001, False))

    def test_a_truncated_window_ends_at_the_logger_start(self):
        ok = self.window([3000, 294_000], logger=T0 + 300_000)
        self.assertEqual((ok["window"]["truncated_at_logger_start"], ok["window"]["tail_silence_ms"], ok["window"]["covered"]), (True, 6000, True))
        short = self.window([3000, 293_999], logger=T0 + 300_000)
        self.assertEqual((short["window"]["tail_silence_ms"], short["window"]["covered"]), (6001, False))

    def test_the_interval_sets_the_limit(self):
        self.assertTrue(self.window([3000, 593_000], interval=3.5)["window"]["covered"])
        self.assertFalse(self.window([3000, 592_999], interval=3.5)["window"]["covered"])
        self.assertEqual(self.window([3000, 593_000], interval=3.5)["window"]["silence_limit_ms"], 7000)

    def test_a_whole_run_window_has_no_end_to_check(self):
        res = sc.score_c([mk(0, T0), mk(1, T0 + 3000)], None, window_ms=None)
        self.assertEqual((res["window"]["tail_silence_ms"], res["window"]["covered"]), (None, True))

    def test_the_text_report_warns_when_the_window_is_short(self):
        tmp = Path(tempfile.mkdtemp(prefix="score_pi_test_"))
        self.addCleanup(shutil.rmtree, tmp, True)
        rec = write_lines(tmp / "r.jsonl", [msg(i, T0 + 3000 * i) for i in range(0, 50)])
        ref = write_lines(tmp / "ref.jsonl", [{"type": "start", "t_epoch_ms": T0 + 600_000}])
        _, out, _ = run_cli("--receiver", str(rec), "--reference", str(ref))
        self.assertIn("WINDOW NOT FULLY COVERED by messages: 3000 ms of silence at the start and 453000 ms at the end", out)


class LoggerAlreadyRunning(unittest.TestCase):
    def test_counts_over_the_whole_window_are_shown_but_are_not_a_verdict(self):
        msgs = [mk(0, T0, freq=1_400_000)] + [mk(i, T0 + 3000 * i, cpu=5.0 if i in (1, 21) else 0.5,
                                                 freq=1_400_000 if i in (3, 4, 5) else 600000) for i in range(1, 30)]
        for start in (T0, T0 - 5):
            res = sc.score_c(msgs, start)
            self.assertTrue(res["verdict"].startswith("NOT SCORED"))
            self.assertEqual(res["informational_full_window"], {"cpu_above": 2, "pairs_sent_inclusive": 1, "freq_reading1": 3,
                                                                "freq_reading2": 4, "would_be": "FAIL"})
        self.assertNotIn("informational_full_window", sc.score_c([mk(0, T0)], T0))

    def test_the_text_report_labels_it_as_information_only(self):
        tmp = Path(tempfile.mkdtemp(prefix="score_pi_test_"))
        self.addCleanup(shutil.rmtree, tmp, True)
        rec = write_lines(tmp / "r.jsonl", [msg(i, T0 + 3000 * i, cpu=5.0 if i == 2 else 0.5) for i in range(0, 20)])
        ref = write_lines(tmp / "ref.jsonl", [{"type": "start", "t_epoch_ms": T0 - 1000}])
        _, out, _ = run_cli("--receiver", str(rec), "--reference", str(ref))
        self.assertIn("C: NOT SCORED: the logger was already running", out)
        self.assertIn("for information only, NOT a verdict (the window is not sender-only): over the whole window cpu_utilization above "
                      "1.0 %: 1; pairs spaced 60-63 s (sent_at_ms, inclusive): 0; 1400000 readings: 0 (first message excluded), 0 "
                      "(included); the verdict would have been PASS", out)


class MoreOfE(unittest.TestCase):
    def deliver(self, msgs, t0, t1):
        return sc.score_e(stim(t0, t1), msgs, 3.0, None, None, None)["delivery"]

    def test_cores_must_match_the_number_of_workers_and_exist(self):
        def cores(pinned, n_workers, n_cpus=4):
            return sc.score_e(stim(T0, T0 + 1, pinned, n_cpus, n_workers), [], 3.0, None, None, None)["workers"]["cores"]
        self.assertEqual(cores((0, 1, 2, 3), 4), "PASS")
        self.assertEqual(cores((0,), 4), "FAIL")                     # four workers cannot be on one core
        self.assertEqual(cores((0, 1), 4), "FAIL")
        self.assertEqual(cores((0, 1, 2, 3), 3), "FAIL")             # more pins than workers
        self.assertEqual(cores((0, 1, 2, 9), 4), "FAIL")             # core 9 does not exist on 4 cpus
        self.assertEqual(cores((0, 1, 2, 4), 4), "FAIL")             # cores are numbered 0 to 3
        self.assertEqual(cores((0, 1, 2, 3), None), "PASS")          # no worker count recorded: nothing to compare with
        self.assertEqual(cores((0, 1, 2, 9), 4, n_cpus=None), "PASS")  # no cpu count recorded: nothing to compare with

    def test_a_missing_seq_just_below_the_last_seq_of_the_window(self):
        t0, t1 = T0 + 60_000, T0 + 150_000
        res = self.deliver([mk(s, t0 + 3000 * i) for i, s in enumerate((0, 1, 2, 3, 5))], t0, t1)
        self.assertEqual((res["missing_seqs"], res["missing_count"], res["verdict"]), ([4], 1, "FAIL"))

    def test_a_huge_seq_spread_is_counted_not_enumerated(self):
        t0, t1 = T0 + 60_000, T0 + 150_000
        res = self.deliver([mk(0, t0), mk(10 ** 12, t0 + 3000)], t0, t1)
        self.assertEqual((res["missing_count"], len(res["missing_seqs"]), res["missing_seqs"][:3]), (10 ** 12 - 1, 1000, [1, 2, 3]))
        res = self.deliver([mk(0, t0 - 3000), mk(10 ** 12, t0), mk(10 ** 12 + 1, t0 + 3000)], t0, t1)
        self.assertEqual((res["edge"]["missing_before_count"], len(res["edge"]["missing_before"])), (10 ** 12 - 1, 1000))
        res = self.deliver([mk(0, t0), mk(1001, t0 + 3000)], t0, t1)          # exactly 1000 missing: all listed
        self.assertEqual((res["missing_count"], len(res["missing_seqs"]), res["missing_seqs"][-1]), (1000, 1000, 1000))
        res = self.deliver([mk(0, t0), mk(1002, t0 + 3000)], t0, t1)          # 1001 missing: the count is exact, the list stops at 1000
        self.assertEqual((res["missing_count"], len(res["missing_seqs"])), (1001, 1000))

    def test_gaps_are_measured_between_neighbours_in_time_whatever_the_seq_order(self):
        t0, t1 = T0 + 60_000, T0 + 150_000
        res = self.deliver([mk(0, t0, received=t0 + 20), mk(1, t0 + 3000, received=t0 + 9020), mk(2, t0 + 6000, received=t0 + 3020)], t0, t1)
        self.assertEqual(res["longest_received_gap_ms"], 6000)
        res = self.deliver([mk(0, t0), mk(1, t0 + 9000), mk(2, t0 + 3000)], t0, t1)
        self.assertEqual(res["longest_sent_gap_ms"], 6000)

    def coverage(self, head_ms: int, tail_ms: int):
        t0, t1 = T0 + 60_000, T0 + 150_000
        first, last = t0 + head_ms, t1 - tail_ms
        times = list(range(first, last + 1, 3000)) + ([last] if (last - first) % 3000 else [])
        return sc.score_e(stim(t0, t1), [mk(i, t) for i, t in enumerate(times)], 3.0, 0, 0, "yes")

    def test_silence_before_the_first_and_after_the_last_message_is_reading_3(self):
        steady = self.coverage(0, 0)["delivery"]
        self.assertEqual((steady["reading3_coverage"]["verdict"], steady["readings_disagree"]), ("PASS", False))
        edge = self.coverage(6000, 6000)["delivery"]
        self.assertEqual((edge["head_silence_ms"], edge["tail_silence_ms"], edge["reading3_coverage"]["verdict"]), (6000, 6000, "PASS"))
        for head, tail in ((6001, 0), (0, 6001), (0, 45_000)):
            res = self.coverage(head, tail)["delivery"]
            self.assertEqual((res["verdict"], res["reading3_coverage"]["verdict"], res["readings_disagree"]), ("PASS", "FAIL", True), (head, tail))

    def test_disagreeing_delivery_readings_keep_e_from_looking_complete(self):
        overall = self.coverage(0, 45_000)["verdict"]
        self.assertTrue(overall.startswith("NOT SCORED"))
        self.assertIn("delivery readings disagree", overall)
        self.assertNotIn("delivery readings disagree", self.coverage(0, 0)["verdict"])

    def test_e_fails_when_cores_fail_or_delivery_fails(self):
        t0, t1 = T0 + 60_000, T0 + 150_000
        good = [mk(i, t0 + 3000 * i) for i in range(0, 31)]
        gappy = [mk(i, t0 + 3000 * i) for i in range(0, 31) if i != 10]
        self.assertTrue(sc.score_e(stim(t0, t1), good, 3.0, 0, 0, "yes")["verdict"].startswith("NOT SCORED"))
        self.assertEqual(sc.score_e(stim(t0, t1, (0, 0, 1, 2)), good, 3.0, 0, 0, "yes")["verdict"], "FAIL")      # cores fail alone
        self.assertEqual(sc.score_e(stim(t0, t1), gappy, 3.0, 0, 0, "yes")["verdict"], "FAIL")                    # delivery fails alone
        self.assertEqual(sc.score_e(stim(t0, t1), good, 3.0, 0x10000, 0, "yes")["verdict"], "FAIL")              # throttled fails alone


class LongLists(TmpCase):
    def test_long_seq_lists_are_cut_at_12_and_show_how_many_there_are_in_all(self):
        rec = self.receiver([msg(i, T0 + 3000 * i, ages=500 if i < 15 else 2) for i in range(20)])
        _, out, _ = run_cli("--receiver", str(rec))
        self.assertIn("flagged seq (reading 1): 0,1,2,3,4,5,6,7,8,9,10,11 ... (15 in all)", out)
        short = self.receiver([msg(i, T0 + 3000 * i, ages=500 if i < 12 else 2) for i in range(20)], "short.jsonl")
        _, out, _ = run_cli("--receiver", str(short))
        self.assertIn("flagged seq (reading 1): 0,1,2,3,4,5,6,7,8,9,10,11 [log", out)      # exactly 12: nothing cut, no total
        gap = self.receiver([msg(0, T0), msg(15, T0 + 3000), msg(16, T0 + 6000)], "gap.jsonl")
        stim_path = write_lines(self.tmp / "s.jsonl", [{"type": "start", "t_epoch_ms": T0, "pinned_cpus": [0]},
                                                       {"type": "end", "t_epoch_ms": T0 + 6000}])
        _, out, _ = run_cli("--receiver", str(gap), "--stimulus", str(stim_path))
        self.assertIn("missing seq 1,2,3,4,5,6,7,8,9,10,11,12 ... (14 in all);", out)
        far = self.receiver([msg(0, T0), msg(1500, T0 + 3000)], "far.jsonl")           # more missing than the list holds
        _, out, _ = run_cli("--receiver", str(far), "--stimulus", str(stim_path))
        self.assertIn("missing seq 1,2,3,4,5,6,7,8,9,10,11,12 ... (1499 in all);", out)

    def test_the_sender_interval_option_reaches_the_window_coverage_check(self):
        rec = self.receiver([msg(i, T0 + 3000 * i) for i in range(0, 200)], "steady.jsonl")
        ref = write_lines(self.tmp / "ref.jsonl", [{"type": "start", "t_epoch_ms": T0 + 600_000}])
        _, out, _ = run_cli("--receiver", str(rec), "--reference", str(ref))
        self.assertNotIn("WINDOW NOT FULLY COVERED", out)
        _, out, _ = run_cli("--receiver", str(rec), "--reference", str(ref), "--sender-interval-s", "1.0")
        self.assertIn("WINDOW NOT FULLY COVERED by messages: 3000 ms of silence at the start and 3000 ms at the end of the window "
                      "(limit 2000 ms = 2 x the sender interval)", out)


class EndToEndValues(TmpCase):
    """One complete synthetic run through the command line, with every printed value derived by hand from inputs
    that are different from each other, so that a value taken from the wrong input shows up."""

    def scenario(self):
        logger_start = T0 + 540_000
        recs = []
        for i in range(450):
            sent = T0 + 3000 * i
            cpu = 0.5 + (sent - logger_start) / 300_000 if sent >= logger_start else 0.5
            if i in (10, 30):
                cpu = 5.0                    # 60 000 ms apart by sent_at_ms (one inclusive pair); 59 900 ms apart by the cpu stamps
            freq = 1_400_000 if i in (0, 40, 41, 42) else 600_000
            kw: Dict[str, Any] = {"cpu": cpu, "freq": freq, "sid": "sess-synth-0001"}
            if i == 30:
                kw["cpu_measured"] = sent - 2 - 50      # age 52 ms: under the limit; the cpu stamps are then 59 950 ms apart
            if i == 100:
                kw["status"] = "stale"
            if i == 150:
                kw.update(omit=("cpu_utilization",), rejected=("cpu_utilization",))
            recs.append(msg(i, sent, **kw))
        recs.append(msg(5, T0 + 15_000, sid="sess-synth-0001", status="duplicate", ages=900))        # a duplicate of seq 5
        for k, base in enumerate((T0 + 3_000_000, T0 + 3_300_000), 1):
            recs += [msg(i, base + 3000 * i, sid="sess-trial-000%d" % k) for i in range(30)]
        rec_path = self.receiver(recs)

        ref = [{"type": "start", "t_epoch_ms": logger_start}]
        wall, cpu_time = 5_000_000_000, 2.0
        ref.append({"type": "sample", "t_done_mono_ns": wall, "process_time_s": cpu_time})
        for i in range(300):
            wall += 1_000_000_000
            cpu_time += 0.2 if i == 7 else 0.01
            ref.append({"type": "sample", "t_done_mono_ns": wall, "process_time_s": cpu_time})
        ref_path = write_lines(self.tmp / "reference.jsonl", ref)
        stim_path = write_lines(self.tmp / "stimulus.jsonl", [
            {"type": "start", "t_epoch_ms": T0 + 1_200_000, "n_workers": 4, "n_cpus": 4, "pinned_cpus": [0, 1, 2, 3]},
            {"type": "end", "t_epoch_ms": T0 + 1_290_000}])
        sender = self.tmp / "sender.txt"
        sender.write_text(ntp_line("start", GOOD_TRUE, False) + "\n" + ntp_line("end", GOOD_TRUE, True) + "\n", encoding="utf-8")
        b1, b2 = T0 + 3_000_000, T0 + 3_300_000
        trans = write_lines(self.tmp / "transitions.jsonl", [
            {"event": "start", "at_ms": b1 - 1000},
            {"event": "transition", "at_ms": b1 + 4000, "verdict": "SYNCHRONIZED"},
            {"event": "transition", "at_ms": b1 + 50_000, "verdict": "no_link"},
            {"event": "transition", "at_ms": b1 + 87_000 + 12_000, "verdict": "STALE"},
            {"event": "transition", "at_ms": b2 + 5000, "verdict": "SYNCHRONIZED"},
            {"event": "transition", "at_ms": b2 + 87_000 + 9000, "verdict": "STALE"}])
        code, out, err = run_cli("--receiver", str(rec_path), "--session", "sess-synth-0001", "--sender-log", str(sender),
                                 "--reference", str(ref_path), "--stimulus", str(stim_path), "--transitions", str(trans),
                                 "--transition-state-field", "verdict", "--throttled-before", "0x10000", "--throttled-after", "0x1",
                                 "--cpuinfo-readable", "no")
        self.assertEqual((code, err), (0, ""))
        expected = [
            "Session sess-synth-0001: 450 messages kept, 1 duplicate-seq records dropped, statuses {'applied': 449, 'stale': 1}, "
            "first seq 0, 1 messages with rejected features",
            "reading 1 (any measurement above): 0 messages above; all other messages at most 52 ms",
            "start line 1: adjtimex -> True, timedatectl -> False => FAIL",
            "end line 2: adjtimex -> True, timedatectl -> True => PASS",
            "B: FAIL",
            "window: 179 messages after the first, span 537000 ms of 600000 ms; logger start inside the window: "
            "YES, window truncated at the logger start (dropped 20)",
            "(i) cpu_utilization above 1.0 %: 2 of 178 (limit 2) => PASS; 1 window messages have no cpu_utilization",
            "(ii) pairs of those spaced 60-63 s: by sent_at_ms inclusive 1, exclusive 0; by cpu measured_at_ms inclusive 0, "
            "exclusive 0 (limit none) => FAIL (sent_at_ms, inclusive)",
            "(iii) cpu_frequency_khz == 1400000: reading 1 (first message excluded) 3 of 179 => FAIL; reading 2 (first message "
            "included) 4 of 180 => FAIL; first message is 1400000: True",
            "\nC: FAIL\n",       # no reading would change it: the 1400000 count alone fails it
            "(i) logger CPU cost, process_time_s per second of wall time: median 0.01, max 0.2 over 300 intervals; "
            "whole-run mean 0.011 over 300 s",
            "(ii) median cpu_utilization 5 min before the logger start: 0.5 (n=99)",
            "(ii) median cpu_utilization after, reading 1: 1.045 (n=90)",
            "(ii) median cpu_utilization after, reading 2: 1.095 (n=100)",
            "(ii) change in median cpu_utilization, after reading 1 minus before: 0.545",
            "(ii) change in median cpu_utilization, after reading 2 minus before: 0.595",
            "workers on different cores: PASS (pinned_cpus [0, 1, 2, 3] for 4 workers on 4 cpus)",
            "delivery: 31 messages sent between the stimulus start and end events; missing seq none; longest gap in sent_at_ms 3000 ms",
            "delivery verdict: PASS",
            "throttled after the run: 0x1: bit 0 True, bit 16 False => reading 1 (neither) FAIL, reading 2 (bit 0 only) FAIL",
            "throttled before the run: 0x10000: bit 0 False, bit 16 True",
            "cpuinfo_cur_freq readable as the normal user: no",
            "E: FAIL",
            "transitions file: 5 transition records read, 1 records of other events ignored",
            "trials: n=2",
            "trial 1 session sess-trial-0001: M1 detection 11980 ms, M3 recovery 3980 ms, M2 bad transitions 1 ['NO_LINK']",
            "trial 2 session sess-trial-0002: M1 detection 8980 ms, M3 recovery 4980 ms, M2 bad transitions 0 []",
            "M1: PASS", "M2: FAIL", "M3: PASS",
        ]
        return out, expected

    def test_every_printed_value_comes_from_the_right_input(self):
        out, expected = self.scenario()
        for line in expected:
            self.assertIn(line, out)

    def test_only_per_criterion_lines_carry_a_verdict(self):
        """There is no overall PASS: a line with a verdict word must be one of the per-criterion lines."""
        out, _ = self.scenario()
        allowed = ("A (reading 1):", "start line", "end line", "B:", "(i)", "(ii)", "(iii)", "C:", "workers on different cores:",
                   "delivery verdict:", "delivery reading", "throttled", "E:", "M1:", "M2:", "M3:", "note:", "for information only")
        carrying = [line for line in out.splitlines() if re.search(r"\b(PASS|FAIL)\b", line)]
        self.assertGreater(len(carrying), 10)
        for line in carrying:
            self.assertTrue(line.startswith(allowed), line)
        self.assertEqual([l for l in out.splitlines() if re.match(r"\s*(RESULT|OVERALL|ALL|TOTAL)", l, re.I)], [])

    def test_the_d_section_carries_no_verdict(self):
        out, _ = self.scenario()
        d_section = out.split("== D.")[1].split("== E.")[0]
        self.assertIn("(ii) median cpu_utilization", d_section)
        self.assertIsNone(re.search(r"\b(PASS|FAIL)\b", d_section), d_section)
        ref = sc.Reference([T0], [(2, 0, 1.0), (3, 1_000_000_000, 1.2)])
        msgs = [mk(i + 1, T0 - 1000 * (i + 1), cpu=0.5) for i in range(30)]
        self.assertEqual(sc.score_d(msgs, ref)["verdict"], "REPORT ONLY")

    def test_each_ambiguous_criterion_says_which_reading_is_more_likely(self):
        out, _ = self.scenario()
        sections = {"A": out.split("== A.")[1].split("== B.")[0], "C": out.split("== C.")[1].split("== D.")[0],
                    "D": out.split("== D.")[1].split("== E.")[0], "E": out.split("== E.")[1].split("== Monitor")[0]}
        self.assertIn("so reading 1 is the more likely meaning", sections["A"])
        self.assertIn("so the plan is not consistent with itself; the verdict follows reading 1", sections["C"])
        self.assertIn("more likely means reading 1", sections["D"])
        self.assertIn("so this is the more likely meaning; the verdict follows it", sections["E"])
        self.assertIn("arguably means reading 3", sections["E"])

    def test_header_tags_and_ranges(self):
        _, out, _ = run_cli()
        self.assertIn("Criteria, verbatim from notes/PI_SESSION1_PLAN_2026-10-13.md lines 26-34:", out)
        for letter, name, line in (("A", "age at send", 26), ("B", "ntp check lines", 28), ("C", "sender alone", 30),
                                   ("D", "report only", 32), ("E", "shakedown", 34)):
            self.assertRegex(out, r"== %s\. %s.*\[notes/PI_SESSION1_PLAN_2026-10-13\.md:%d\] ==" % (letter, name, line))


# --------------------------------------------------------------------------
# Third round: gaps a second independent review found
# --------------------------------------------------------------------------
class WhichClock(unittest.TestCase):
    """Every fixture so far had received = sent + 20, so a decision taken on the wrong clock could not show."""

    def test_pair_spacing_is_by_sent_at_ms_not_received_at_ms(self):
        a = mk(1, T0 + 3000, cpu=5.0)
        b = mk(2, T0 + 63_000, cpu=5.0, received=T0 + 63_000 + 4020)       # sent 60 000 ms after a, received 64 000 ms after
        res = sc.score_c([mk(0, T0), a, b], None)
        self.assertEqual((res["pairs"]["sent_inclusive"], res["pairs"]["sent_exclusive"]), (1, 0))

    def test_the_window_is_cut_by_sent_at_ms(self):
        late_received = sc.score_c([mk(0, T0), mk(1, T0 + 599_999, received=T0 + 601_000, cpu=5.0)], None)
        self.assertEqual((late_received["window"]["messages"], late_received["cpu"]["above_count"]), (1, 1))
        early_received = sc.score_c([mk(0, T0), mk(1, T0 + 3000), mk(2, T0 + 600_000, received=T0 + 599_000, cpu=5.0)], None)
        self.assertEqual((early_received["window"]["messages"], early_received["cpu"]["above_count"]), (1, 0))

    def test_the_window_coverage_is_judged_on_sent_at_ms(self):
        msgs = [mk(0, T0)] + [mk(1, T0 + 3000, received=T0 + 10_000)] + [mk(2, T0 + 596_000, received=T0 + 590_000)]
        window = sc.score_c(msgs, None)["window"]
        self.assertEqual((window["head_silence_ms"], window["tail_silence_ms"], window["covered"]), (3000, 4000, True))

    def test_the_truncation_at_the_logger_start_is_by_sent_at_ms(self):
        msgs = [mk(0, T0), mk(1, T0 + 299_999, received=T0 + 300_500), mk(2, T0 + 300_000, received=T0 + 299_000)]
        res = sc.score_c(msgs, T0 + 300_000)
        self.assertEqual((res["window"]["messages"], res["window"]["dropped_by_truncation"]), (1, 1))

    def test_the_sender_idle_windows_are_by_sent_at_ms(self):
        start = T0 + 1_000_000
        msgs = [mk(i + 1, start - 1000 * (i + 1), cpu=0.5, received=start + 10_000_000) for i in range(20)]
        res = sc._sender_idle(msgs, start)
        self.assertEqual((res["before"]["status"], res["before"]["n"]), ("REPORTED", 20))
        msgs = [mk(i + 1, start + 30_000 + 1000 * i, cpu=0.5, received=T0) for i in range(20)]
        self.assertEqual(sc._sender_idle(msgs, start)["after_reading1"]["n"], 20)

    def test_the_stimulus_window_is_by_sent_at_ms(self):
        t0, t1 = T0 + 60_000, T0 + 150_000
        msgs = [mk(i, t0 + 3000 * i, received=t0 + 3000 * i + 10_000_000) for i in range(31)]
        self.assertEqual(sc.score_e(stim(t0, t1), msgs, 3.0, None, None, None)["delivery"]["messages"], 31)

    def test_received_gaps_are_taken_over_the_window_messages_only(self):
        t0, t1 = T0 + 60_000, T0 + 150_000
        msgs = [mk(0, t0 - 3000, received=t0 + 500_000)] + [mk(i + 1, t0 + 3000 * i) for i in range(31)]
        res = sc.score_e(stim(t0, t1), msgs, 3.0, None, None, None)["delivery"]
        self.assertEqual((res["longest_received_gap_ms"], res["reading2_received_gap"]["verdict"]), (3000, "PASS"))


class PairsAndEdges(unittest.TestCase):
    def test_a_value_with_two_later_partners_gives_two_pairs(self):
        msgs = [mk(0, T0), mk(1, T0 + 3000, cpu=5.0), mk(2, T0 + 63_000, cpu=5.0), mk(3, T0 + 64_000, cpu=5.0)]
        pairs = sc.score_c(msgs, None)["pairs"]
        self.assertEqual((pairs["sent_inclusive"], pairs["sent_exclusive"]), (2, 1))      # 60 000 and 61 000 ms from the first
        self.assertEqual(pairs["examples_sent_inclusive"], [(1, 2, 60_000), (1, 3, 61_000)])

    def delivery(self, times, t0, t1):
        return sc.score_e(stim(t0, t1), [mk(i, t) for i, t in enumerate(times)], 3.0, None, None, None)["delivery"]

    def test_the_edge_gap_is_measured_from_the_first_and_last_message_of_the_window(self):
        t0, t1 = T0 + 60_000, T0 + 150_000
        before = self.delivery([t0 - 5000] + [t0 + 2000 + 3000 * k for k in range(0, 30)], t0, t1)     # first in the window at t0 + 2000
        self.assertEqual((before["edge"]["gap_before_ms"], before["edge"]["flag"]), (7000, True))
        after = self.delivery([t0 + 1000 + 3000 * k for k in range(0, 30)] + [t1 + 5000], t0, t1)       # last in the window at t1 - 2000
        self.assertEqual((after["edge"]["gap_after_ms"], after["edge"]["flag"]), (7000, True))


class DSmallBeforeLargeAfter(unittest.TestCase):
    def test_a_small_before_window_does_not_break_the_comparison(self):
        start = T0 + 1_000_000
        msgs = [mk(i + 1, start - 1000 * (i + 1), cpu=0.5) for i in range(5)]
        msgs += [mk(100 + i, start + 30_000 + 1000 * i, cpu=0.9) for i in range(40)]
        res = sc._sender_idle(msgs, start)
        self.assertTrue(res["before"]["status"].startswith("NOT SCORED"))
        self.assertEqual((res["after_reading1"]["status"], res["after_reading1"]["n"]), ("REPORTED", 40))
        for key in ("delta_reading1", "delta_reading2"):
            self.assertTrue(res[key]["status"].startswith("NOT SCORED"), key)


class MonitorDecisions(unittest.TestCase):
    def score(self, transitions, spec=None):
        return sc.score_monitor(trial_samples(spec or SPEC), "sess-s1-0000", [(a, s.upper()) for a, s in transitions])

    def test_m1_counts_the_first_stale_not_the_first_bad_state(self):
        base = [(F1 + 4000, "SYNCHRONIZED"), (F2 + 5000, "SYNCHRONIZED"), (L2 + 1000, "STALE")]
        res = self.score(base + [(L1 + 2000, "NO_LINK"), (L1 + 12_000, "STALE")])
        self.assertEqual(res["trials"][0]["m1_detection_ms"], 12_000)

    def test_m3_counts_the_first_synchronized_not_any_other_state(self):
        base = [(L1 + 1000, "STALE"), (L2 + 1000, "STALE"), (F2 + 4000, "SYNCHRONIZED")]
        res = self.score(base + [(F1 + 2000, "UNKNOWN"), (F1 + 9000, "SYNCHRONIZED")])
        self.assertEqual(res["trials"][0]["m3_recovery_ms"], 9000)

    def test_m2_counts_every_bad_transition_not_just_whether_there_was_one(self):
        quiet = [(F1 + 4000, "SYNCHRONIZED"), (L1 + 5000, "STALE"), (F2 + 4000, "SYNCHRONIZED"), (L2 + 5000, "STALE")]
        res = self.score(quiet + [(F1 + 20_000, "NO_LINK"), (F1 + 30_000, "UNKNOWN"), (F1 + 40_000, "STALE")])
        self.assertEqual((res["trials"][0]["m2_bad_transitions"], res["trials"][0]["m2_states"]), (3, ["NO_LINK", "UNKNOWN", "STALE"]))

    def test_a_trial_with_a_single_message_is_still_a_trial(self):
        samples = [mk(0, T0, sid="sess-s1-0000"), mk(1, T0 + 50_000, sid="sess-s1-0000"),
                   mk(0, F1 - 20, sid="sess-t1-0001", received=F1)]
        res = sc.score_monitor(samples, "sess-s1-0000", [(F1 + 4000, "SYNCHRONIZED"), (F1 + 12_000, "STALE")])
        self.assertEqual(res["n_trials"], 1)
        self.assertEqual((res["trials"][0]["m1_detection_ms"], res["trials"][0]["m3_recovery_ms"], res["trials"][0]["samples"]), (12_000, 4000, 1))


class LoaderGuards(TmpCase):
    def test_records_without_an_event_key_are_not_transitions(self):
        path = write_lines(self.tmp / "t.jsonl", [{"at_ms": 1, "to": "STALE"}, {"event": "transition", "at_ms": 2, "to": "STALE"}])
        self.assertEqual(sc.load_transitions(path, None), ([(2, "STALE")], 1))

    def test_a_negative_integer_beyond_the_bound_is_a_clean_error(self):
        path = write_lines(self.tmp / "ref.jsonl", [{"type": "start", "t_epoch_ms": 1}, {"type": "sample", "t_done_mono_ns": -10 ** 400, "process_time_s": 1.0}])
        with self.assertRaises(sc.InputError) as ctx:
            sc.load_reference(path)
        self.assertIn("line 2", str(ctx.exception))
        path = write_lines(self.tmp / "ref2.jsonl", [{"type": "sample", "t_done_mono_ns": -(2 ** 63), "process_time_s": 1.0}])
        with self.assertRaises(sc.InputError):
            sc.load_reference(path)

    def test_booleans_are_not_numbers(self):
        bad = msg(1)
        bad["measurements"]["cpu_temperature_c"]["value"] = True
        with self.assertRaises(sc.InputError) as ctx:
            sc.load_receiver(self.receiver([msg(0), bad]))
        self.assertIn("line 2", str(ctx.exception))
        path = write_lines(self.tmp / "ref.jsonl", [{"type": "sample", "t_done_mono_ns": 5, "process_time_s": True}])
        with self.assertRaises(sc.InputError):
            sc.load_reference(path)

    def test_a_measurement_that_is_not_an_object_and_a_status_that_is_not_a_string(self):
        bad = msg(1)
        bad["measurements"]["cpu_utilization"] = 5
        with self.assertRaises(sc.InputError) as ctx:
            sc.load_receiver(self.receiver([msg(0), bad]))
        self.assertIn("not an object", str(ctx.exception))
        bad = msg(1)
        bad["status"] = 5
        with self.assertRaises(sc.InputError) as ctx:
            sc.load_receiver(self.receiver([msg(0), bad], "status.jsonl"))
        self.assertIn("status", str(ctx.exception))

    def test_ntp_lines_with_trailing_text_are_malformed(self):
        good = ntp_line("end", GOOD_TRUE, True)
        with self.assertRaises(sc.InputError) as ctx:
            sc.parse_ntp_lines(["noise", good + " extra"], "sender.txt")
        self.assertIn("line 2", str(ctx.exception))
        self.assertEqual(len(sc.parse_ntp_lines([good + "   "], "sender.txt")["end"]), 1)      # trailing blanks are fine

    def test_stimulus_with_two_start_events_scores_no_cores(self):
        two = sc.StimulusInfo([{"t_epoch_ms": 1, "pinned_cpus": [0]}, {"t_epoch_ms": 2, "pinned_cpus": [0]}], [])
        res = sc.score_e(two, [], 3.0, None, None, None)["workers"]
        self.assertTrue(res["cores"].startswith("NOT SCORED"))
        self.assertEqual(res["verdict"], "NOT SCORED")

    def test_two_logger_start_records_leave_c_not_scored(self):
        rec = self.receiver([msg(i, T0 + 3000 * i) for i in range(0, 20)])
        ref = write_lines(self.tmp / "ref.jsonl", [{"type": "start", "t_epoch_ms": T0 + 600_000}, {"type": "start", "t_epoch_ms": T0 + 700_000}])
        _, out, _ = run_cli("--receiver", str(rec), "--reference", str(ref))
        self.assertIn("C: NOT SCORED: the reference log holds 2 start records", out)

    def test_stale_and_duplicate_status_messages_are_scored_as_sent(self):
        rec = self.receiver([msg(0), msg(1, status="stale", ages=500), msg(2, status="stale_session", ages=400), msg(3), msg(3, status="duplicate", ages=900)])
        _, out, _ = run_cli("--receiver", str(rec))
        self.assertIn("reading 1 (any measurement above): 2 messages above; largest age per message 400-500 ms", out)
        self.assertIn("flagged seq (reading 1): 1,2 [log", out)


class OutputPathGuard(TmpCase):
    def test_nested_and_relative_paths_under_a_pi_runs_directory_are_refused(self):
        nested = self.tmp / "_pi_runs" / "sub"
        nested.mkdir(parents=True)
        with self.assertRaises(sc.InputError):
            sc._check_out_path(str(nested / "x.json"))                       # not the direct parent
        with self.assertRaises(sc.InputError):
            sc._check_out_path(str(self.tmp / "_pi_runs" / "x.json"))
        previous = os.getcwd()
        os.chdir(self.tmp / "_pi_runs")
        self.addCleanup(os.chdir, previous)
        with self.assertRaises(sc.InputError):
            sc._check_out_path("x.json")                                     # relative: only the working directory says where it is
        self.assertEqual(sc._check_out_path(str(self.tmp / "elsewhere.json")).name, "elsewhere.json")


class TextOnFailingData(TmpCase):
    def run_with(self, records, *extra):
        rec = self.receiver(records, "case_%d.jsonl" % len(list(self.tmp.iterdir())))
        return run_cli("--receiver", str(rec), *extra)[1]

    def test_a_failing_a_prints_the_flagged_seqs_of_reading_1_and_the_other_reading(self):
        out = self.run_with([msg(0, ages={"cpu_utilization": 300}), msg(1, ages={"cpu_utilization": 400}), msg(2), msg(3)])
        self.assertIn("reading 1 (any measurement above): 2 messages above; largest age per message 300-400 ms; all other messages at most 2 ms", out)
        self.assertIn("reading 2 (all measurements above): 0 messages above; all other messages at most 2 ms", out)
        self.assertIn("flagged seq (reading 1): 0,1 [log", out)
        self.assertIn("A (reading 1): FAIL   [reading 2 gives PASS]", out)

    def test_throttled_verdict_lines(self):
        for after, verdict in (("0x0", "PASS"), ("0x1", "FAIL"), ("0x10000", "FAIL")):
            _, out, _ = run_cli("--throttled-after", after)
            self.assertIn("throttled verdict: %s\n" % verdict, out)

    def reference(self):
        return write_lines(self.tmp / "ref.jsonl", [{"type": "start", "t_epoch_ms": T0 + 600_000}])

    def test_c_i_prints_its_own_verdict(self):
        rec = self.receiver([msg(0, T0)] + [msg(i, T0 + 7000 * i, cpu=2.0) for i in (1, 2, 3)])
        _, out, _ = run_cli("--receiver", str(rec), "--reference", str(self.reference()))
        self.assertIn("(i) cpu_utilization above 1.0 %: 3 of 3 (limit 2) => FAIL; 0 window messages have no cpu_utilization", out)

    def test_c_ii_prints_the_cpu_stamp_counts_and_the_readings_that_would_differ(self):
        a_sent = T0 + 3000
        rec = self.receiver([msg(0, T0), msg(1, a_sent, cpu=5.0), msg(2, a_sent + 59_900, cpu=5.0, cpu_measured=(a_sent - 2) + 60_000)])
        _, out, _ = run_cli("--receiver", str(rec), "--reference", str(self.reference()))
        self.assertIn("by sent_at_ms inclusive 0, exclusive 0; by cpu measured_at_ms inclusive 1, exclusive 0 (limit none) => PASS", out)
        self.assertIn("\nC: PASS   [would differ under: pairs_measured_inclusive]\n", out)

    def stimulus(self, t0, t1):
        return write_lines(self.tmp / "stim.jsonl", [{"type": "start", "t_epoch_ms": t0, "n_workers": 4, "n_cpus": 4, "pinned_cpus": [0, 1, 2, 3]},
                                                     {"type": "end", "t_epoch_ms": t1}])

    def test_e_prints_the_sent_and_received_gaps_and_the_three_readings_in_their_places(self):
        t0, t1 = T0 + 60_000, T0 + 150_000
        recs = []
        for i in range(0, 31):
            burst = 10 <= i <= 12                       # three messages arrive together: sent gaps stay 3000, a received gap is 9000
            recs.append(msg(i, t0 + 3000 * i, received=(t0 + 3000 * 12 + 20) if burst else t0 + 3000 * i + 20))
        _, out, _ = run_cli("--receiver", str(self.receiver(recs)), "--stimulus", str(self.stimulus(t0, t1)))
        self.assertIn("longest gap in sent_at_ms 3000 ms, in received_at_ms 9000 ms; limit 2 x 3 s = 6000 ms", out)
        self.assertIn("delivery reading 1 (sent gap, the verdict): PASS; reading 2 (received gap): FAIL; reading 3 (coverage, silence of "
                      "0 ms before the first and 0 ms after the last message): PASS", out)

    def test_e_prints_the_edge_warning_and_a_failing_coverage_reading(self):
        t0, t1 = T0 + 60_000, T0 + 150_000
        recs = [msg(i, t0 + 3000 * i) for i in range(0, 16)] + [msg(16, t1 + 60_000)]     # the sender goes quiet at t0 + 45 s
        _, out, _ = run_cli("--receiver", str(self.receiver(recs)), "--stimulus", str(self.stimulus(t0, t1)))
        self.assertIn("delivery reading 1 (sent gap, the verdict): PASS; reading 2 (received gap): PASS; reading 3 (coverage, silence of "
                      "0 ms before the first and 45000 ms after the last message): FAIL", out)
        self.assertIn("EDGE WARNING: the messages just outside the window show a gap or missing seq next to it", out)
        self.assertIn("delivery verdict: PASS\n", out)


# --------------------------------------------------------------------------
# Fourth round: what the third review found
# --------------------------------------------------------------------------
class ReviewThreeGaps(TmpCase):
    def test_c_is_not_scored_when_nothing_in_the_window_can_be_counted(self):
        no_cpu = [mk(i, T0 + 3000 * i, omit=("cpu_utilization",), rejected=("cpu_utilization",)) for i in range(0, 6)]
        res = sc.score_c(no_cpu, None)
        self.assertTrue(res["verdict"].startswith("NOT SCORED") and "cpu_utilization" in res["verdict"], res["verdict"])
        no_freq = [mk(i, T0 + 3000 * i, omit=("cpu_frequency_khz",)) for i in range(0, 6)]
        res = sc.score_c(no_freq, None)
        self.assertTrue(res["verdict"].startswith("NOT SCORED") and "cpu_frequency_khz" in res["verdict"], res["verdict"])
        some = [mk(0, T0), mk(1, T0 + 3000, omit=("cpu_utilization",)), mk(2, T0 + 6000, omit=("cpu_frequency_khz",))]
        self.assertEqual(sc.score_c(some, None)["verdict"], "PASS")        # one of each in the window is enough to score

    def test_a_session_that_does_not_start_at_seq_0_is_flagged_for_c(self):
        rec = self.receiver([msg(i, T0 + 3000 * (i - 5)) for i in range(5, 40)])
        ref = write_lines(self.tmp / "ref.jsonl", [{"type": "start", "t_epoch_ms": T0 + 600_000}])
        _, out, _ = run_cli("--receiver", str(rec), "--reference", str(ref))
        self.assertIn("first seq 5, ", out)                                  # the session line
        self.assertIn("NOTE: the session's first logged seq is 5, not 0, so the receiver log may have started mid-run", out)
        rec0 = self.receiver([msg(i, T0 + 3000 * i) for i in range(0, 40)], "zero.jsonl")
        _, out, _ = run_cli("--receiver", str(rec0), "--reference", str(ref))
        self.assertIn("first seq 0, ", out)
        self.assertNotIn("NOTE: the session's first logged seq", out)

    def test_ntp_lines_with_another_label_are_not_ours_and_a_prefix_is_fine(self):
        found = sc.parse_ntp_lines(["ntp check (periodic): whatever the sender might one day print"], "x")
        self.assertEqual((found["start"], found["end"]), ([], []))
        prefixed = "2026-10-14 12:00:00 INFO " + ntp_line("start", GOOD_TRUE, True)
        self.assertEqual(len(sc.parse_ntp_lines([prefixed], "x")["start"]), 1)

    def test_the_informational_counts_respect_the_600_s_window(self):
        msgs = [mk(0, T0)] + [mk(i, T0 + 3000 * i, cpu=5.0 if i == 250 else 0.5) for i in range(1, 300)]   # seq 250 is 750 s in
        self.assertEqual(sc.score_c(msgs, T0)["informational_full_window"]["cpu_above"], 0)

    def test_a_reference_start_without_its_time_is_an_error(self):
        path = write_lines(self.tmp / "ref.jsonl", [{"type": "start"}])
        with self.assertRaises(sc.InputError) as ctx:
            sc.load_reference(path)
        self.assertIn("line 1", str(ctx.exception))

    def test_bit_16_set_before_and_cleared_after_is_not_reported_as_already_set(self):
        res = sc.score_e(None, None, 3.0, 0, 0x10000, None)["throttled"]
        self.assertEqual((res["before_bit16"], res["after_bit16"], res["bit16_already_set_before"]), (True, False, False))

    def test_trial_order_follows_the_first_receipt_not_the_last(self):
        recs = [msg(0, T0, sid="sess-aaaa-0001", received=T0 + 100), msg(1, T0, sid="sess-aaaa-0001", received=T0 + 1000),
                msg(0, T0, sid="sess-bbbb-0002", received=T0 + 200), msg(1, T0, sid="sess-bbbb-0002", received=T0 + 300)]
        order = [r.session_id for r in sc.list_sessions(sc.load_receiver(self.receiver(recs)))]
        self.assertEqual(order, ["sess-aaaa-0001", "sess-bbbb-0002"])


if __name__ == "__main__":
    unittest.main()
