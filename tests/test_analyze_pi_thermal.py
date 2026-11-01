"""scripts/analyze_pi_thermal.py, tested on synthetic data whose answers were worked out by hand and are written into
the tests. No expected value is obtained by calling the code under test. Nothing here comes from the data of Pi
prediction run 1 except test_real_rules_file_parses, which reads the frozen rules note only.
"""
from __future__ import annotations

import ast
import contextlib
import hashlib
import importlib.util
import io
import json
import math
import os
import tempfile
import unittest
from pathlib import Path
from typing import Any, List

ROOT = Path(__file__).resolve().parents[1]
# PI_THERMAL_PATH (environment) points these tests at a copy of the tool for a mutation check. Unset: the repo copy.
TOOL_PATH = Path(os.environ.get("PI_THERMAL_PATH") or ROOT / "scripts" / "analyze_pi_thermal.py")
_spec = importlib.util.spec_from_file_location("analyze_pi_thermal_under_test", TOOL_PATH)
at = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(at)

RULES_REAL = ROOT / "notes" / "PI_PREDICTION_RULES_2026-10-29.md"
T0 = 1_760_000_000_000   # Pi clock origin of the synthetic runs
TEMP, CPU, MEM = "cpu_temperature_c", "cpu_utilization", "memory_utilization"

RULES_TEXT = (
    "Scoring: every real sample is a forecast origin once 10 real readings exist. A forecast is compared only with "
    "real readings that arrive later, up to 240 s ahead. Error = absolute difference. Horizon buckets (seconds ahead): "
    "0-15, 15-30, 30-60, 60-120, 120-240. Metric: mean absolute error.\n"
    "Halves: first half = origins before the start of phase cpu25_r2; second half = origins from that start on.\n"
    "A difference smaller than one sensor step (about 0.54 C for temperature) is a tie.\n")


def sample(seq: int, *, temp: Any = 40.0, cpu: Any = 10.0, mem: Any = 20.0, omit: Any = (), measured: Any = None) -> dict:
    """One receiver 'sample' record; default time T0 + 3000*seq."""
    measured = T0 + 3000 * seq if measured is None else measured
    values = {TEMP: temp, CPU: cpu, MEM: mem, "cpu_frequency_khz": 600000}
    measurements = {n: {"value": v, "measured_at_ms": measured} for n, v in values.items() if n not in omit}
    if CPU in measurements:
        measurements[CPU]["window_ms"] = 3000
    return {"type": "sample", "session_id": "s", "seq": seq, "status": "applied", "sent_at_ms": measured,
            "received_at_ms": measured + 20, "measurements": measurements}


def reading_series(values, start=T0, step=3000):
    return [at.Reading(start + step * i, v) for i, v in enumerate(values)]


def jsonl_bytes(records: List[Any]) -> bytes:
    return b"".join((r if isinstance(r, bytes) else json.dumps(r).encode()) + b"\n" for r in records)


def write(path: Path, data: bytes) -> Path:
    path.write_bytes(data)
    return path


def phase_records(specs, base=T0):
    """specs: [(name, kind, level, start_offset_ms, end_offset_ms)] -> start record, phase_start/phase_end pairs, end."""
    out: List[dict] = [{"type": "start", "format": 1, "t_epoch_ms": base}]
    for i, (name, kind, level, a, b) in enumerate(specs):
        out.append({"type": "phase_start", "index": i, "name": name, "kind": kind, "level": level,
                    "duration_s": (b - a) / 1000, "t_epoch_ms": base + a})
        out.append({"type": "phase_end", "index": i, "name": name, "kind": kind, "level": level,
                    "status": "completed", "t_epoch_ms": base + b})
    out.append({"type": "end", "reason": "completed", "phases_completed": len(specs), "t_epoch_ms": base + specs[-1][4]})
    return out


class LoadJsonl(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_nul_padding_trailing_is_stripped_and_counted(self):
        data = jsonl_bytes([sample(0), sample(1)]) + b"\x00" * 100
        p = write(self.dir / "a.jsonl", data)
        got = at.load_jsonl(p)
        self.assertEqual(got.nul_bytes, 100)
        self.assertEqual([r["seq"] for r in got.records], [0, 1])
        self.assertEqual(got.malformed, [])

    def test_nul_padding_in_front_of_and_inside_a_line(self):
        line_a = b"\x00\x00\x00" + json.dumps(sample(0)).encode()
        text = json.dumps(sample(1)).encode()
        line_b = text[:10] + b"\x00\x00" + text[10:]          # NULs inside a record: removed, record valid
        p = write(self.dir / "a.jsonl", line_a + b"\n" + line_b + b"\n" + b"\x00" * 8 + b"\n")
        got = at.load_jsonl(p)
        self.assertEqual(got.nul_bytes, 3 + 2 + 8)
        self.assertEqual([r["seq"] for r in got.records], [0, 1])
        self.assertEqual(got.blank_lines, 1)                    # the line made only of NULs is blank after stripping
        self.assertEqual(got.malformed, [])

    def test_original_file_is_not_changed(self):
        data = jsonl_bytes([sample(0)]) + b"\x00" * 16
        p = write(self.dir / "a.jsonl", data)
        before = hashlib.sha256(p.read_bytes()).hexdigest()
        got = at.load_jsonl(p)
        self.assertEqual(hashlib.sha256(p.read_bytes()).hexdigest(), before)
        self.assertEqual(got.sha256, before)                    # the hash is of the original bytes, NULs included
        self.assertEqual(got.size_bytes, len(data))

    def test_malformed_lines_are_skipped_and_listed_with_line_numbers(self):
        data = (json.dumps(sample(0)).encode() + b"\n" + b'{"type": "sample", "seq": \n' + b"not json at all\n"
                + b"[1, 2, 3]\n" + b"\xff\xfe\xfd\n" + json.dumps(sample(1)).encode() + b"\n")
        p = write(self.dir / "a.jsonl", data)
        got = at.load_jsonl(p)
        self.assertEqual([r["seq"] for r in got.records], [0, 1])
        self.assertEqual([n for n, _ in got.malformed], [2, 3, 4, 5])
        self.assertTrue(all(isinstance(why, str) and why for _, why in got.malformed))

    def test_truncated_last_line_after_padding_is_malformed_not_fatal(self):
        data = jsonl_bytes([sample(0)]) + b'{"type": "sample", "seq": 1, "meas' + b"\x00" * 40
        got = at.load_jsonl(write(self.dir / "a.jsonl", data))
        self.assertEqual([r["seq"] for r in got.records], [0])
        self.assertEqual([n for n, _ in got.malformed], [2])

    def test_empty_file_gives_no_records(self):
        got = at.load_jsonl(write(self.dir / "a.jsonl", b""))
        self.assertEqual((got.records, got.malformed, got.nul_bytes, got.blank_lines), ([], [], 0, 0))

    def test_only_sample_records_are_used(self):
        recs = [{"type": "start", "protocol": 1}, {"type": "probe_served", "t1": 1}, sample(0), "notadict"]
        samples = at.sample_records([r for r in recs if isinstance(r, dict)])
        self.assertEqual([s["seq"] for s in samples], [0])


class FeatureSeries(unittest.TestCase):
    def test_missing_feature_is_left_out_of_that_feature_only(self):
        samples = [sample(i, omit=(CPU,) if i == 0 else ()) for i in range(4)]
        cpu = at.feature_series(samples, CPU)
        temp = at.feature_series(samples, TEMP)
        self.assertEqual(len(cpu.readings), 3)
        self.assertEqual(cpu.absent_seq, [0])
        self.assertEqual(len(temp.readings), 4)
        self.assertEqual(temp.absent_seq, [])

    def test_unusable_values_are_listed_not_used(self):
        bad = [float("nan"), float("inf"), "hot", None, True]
        samples = [sample(i, temp=v) for i, v in enumerate(bad)] + [sample(5, temp=41.5)]
        samples.append(sample(6, measured=1.5e12))              # float timestamp
        samples.append(sample(7, measured=True))                # bool timestamp
        s = at.feature_series(samples, TEMP)
        self.assertEqual([r.value for r in s.readings], [41.5])
        self.assertEqual(s.unusable_seq, [0, 1, 2, 3, 4, 6, 7])
        self.assertEqual(s.absent_seq, [])

    def test_readings_are_placed_on_the_pi_clock_and_sorted(self):
        samples = [sample(0, temp=1.0), sample(2, temp=3.0), sample(1, temp=2.0)]
        s = at.feature_series(samples, TEMP)
        self.assertEqual([r.value for r in s.readings], [1.0, 2.0, 3.0])
        self.assertEqual(s.out_of_order, 1)
        self.assertEqual(s.readings[1].t_ms, T0 + 3000)

    def test_cpu_window_values(self):
        samples = [sample(0, omit=(CPU,)), sample(1), sample(2)]
        samples[2]["measurements"][CPU]["window_ms"] = 2500
        self.assertEqual(at.cpu_window_values(samples), {3000, 2500})

    def test_empty_samples_give_empty_series(self):
        s = at.feature_series([], TEMP)
        self.assertEqual((s.readings, s.absent_seq, s.unusable_seq, s.out_of_order), ([], [], [], 0))


class RulesParsing(unittest.TestCase):
    def test_parse_rules(self):
        r = at.parse_rules(RULES_TEXT)
        self.assertEqual(r.window, 10)
        self.assertEqual(r.max_horizon_ms, 240_000)
        self.assertEqual(r.edges_ms, (15_000, 30_000, 60_000, 120_000))
        self.assertEqual(r.labels, ("0-15", "15-30", "30-60", "60-120", "120-240"))
        self.assertAlmostEqual(r.tie_c, 0.54)
        self.assertEqual(r.half_phase, "cpu25_r2")

    def test_missing_item_is_an_error(self):
        for cut in ("up to 240 s ahead", "once 10 real readings exist", "(about 0.54 C for temperature)",
                    "Horizon buckets (seconds ahead): 0-15, 15-30, 30-60, 60-120, 120-240.", "phase cpu25_r2"):
            with self.assertRaises(at.InputError, msg=cut):
                at.parse_rules(RULES_TEXT.replace(cut, "REMOVED"))

    def test_buckets_not_ending_at_the_horizon_are_an_error(self):
        with self.assertRaises(at.InputError):
            at.parse_rules(RULES_TEXT.replace("120-240.", "120-300."))

    def test_real_rules_file_parses(self):
        r = at.parse_rules(RULES_REAL.read_text(encoding="utf-8"))
        self.assertEqual((r.window, r.max_horizon_ms, r.edges_ms), (10, 240_000, (15_000, 30_000, 60_000, 120_000)))


class Buckets(unittest.TestCase):
    EDGES = (15_000, 30_000, 60_000, 120_000)

    def test_left_closed(self):
        f = lambda h: at.bucket_index(h, self.EDGES, 240_000, "left")
        self.assertEqual([f(h) for h in (-5, 0, 1, 14_999, 15_000, 29_999, 30_000, 59_999, 60_000, 119_999, 120_000,
                                         239_999, 240_000, 240_001)],
                         [None, None, 0, 0, 1, 1, 2, 2, 3, 3, 4, 4, 4, None])

    def test_right_closed(self):
        f = lambda h: at.bucket_index(h, self.EDGES, 240_000, "right")
        self.assertEqual([f(h) for h in (0, 1, 15_000, 15_001, 30_000, 60_000, 60_001, 120_000, 120_001, 240_000,
                                         240_001)],
                         [None, 0, 0, 1, 1, 2, 3, 3, 4, 4, None])


class HoldLast(unittest.TestCase):
    RULES = at.Rules(window=10, max_horizon_ms=240_000, edges_ms=(15_000, 30_000, 60_000, 120_000),
                     labels=("0-15", "15-30", "30-60", "60-120", "120-240"), tie_c=0.54, half_phase="cpu25_r2")

    def test_ramp_of_30_readings_by_hand(self):
        # value = index, so the error of a pair k readings apart is k and its horizon is 3k s. Origins are readings 9..29.
        # Pairs with k steps: 21-k (k = 1..20). Left-closed: k 1-4 | 5-9 | 10-19 | 20 | none.
        got = at.hold_last_buckets(reading_series(list(range(30))), self.RULES)["all"]
        self.assertEqual([n for n, _ in got], [74, 70, 65, 1, 0])
        self.assertAlmostEqual(got[0][1], 180 / 74)
        self.assertAlmostEqual(got[1][1], 480 / 70)
        self.assertAlmostEqual(got[2][1], 860 / 65)
        self.assertAlmostEqual(got[3][1], 20.0)
        self.assertIsNone(got[4][1])

    def test_right_closed_moves_the_exact_edge_pairs(self):
        got = at.hold_last_buckets(reading_series(list(range(30))), self.RULES, closed="right")["all"]
        # k = 5 (15 s) joins the first bucket: n 74+16 = 90, sum 180+80 = 260.
        self.assertEqual(got[0][0], 90)
        self.assertAlmostEqual(got[0][1], 260 / 90)

    def test_error_is_absolute_so_falling_values_count_too(self):
        got = at.hold_last_buckets(reading_series([-v for v in range(12)]), self.RULES)["all"]
        self.assertEqual(got[0][0], 3)
        self.assertAlmostEqual(got[0][1], 4 / 3)               # errors 1, 2, 1

    def test_first_origin_is_the_tenth_reading(self):
        self.assertEqual(at.hold_last_buckets(reading_series(list(range(10))), self.RULES)["all"][0][0], 0)
        self.assertEqual(at.hold_last_buckets(reading_series(list(range(11))), self.RULES)["all"][0][0], 1)

    def test_empty_window_fewer_than_ten_readings_gives_no_pairs_and_no_mae(self):
        for n in (0, 1, 9):
            got = at.hold_last_buckets(reading_series(list(range(n))), self.RULES)["all"]
            self.assertEqual([c for c, _ in got], [0] * 5)
            self.assertEqual([m for _, m in got], [None] * 5)

    def test_targets_beyond_240_s_are_not_scored(self):
        got = at.hold_last_buckets(reading_series(list(range(100))), self.RULES)["all"]   # 99*3 = 297 s span
        # Origins are readings 9..99. A pair k readings apart (3k s) has 91-k origins. Scored: k = 1..80 (up to 240 s,
        # 240 s itself included); k = 81..90 (243 s and later) is not. Total = 80*91 - 3240 = 4040.
        # Last bucket [120, 240] s = k 40..80: 41*91 - (40+80)*41/2 = 3731 - 2460 = 1271.
        self.assertEqual(sum(n for n, _ in got), 4040)
        self.assertEqual(got[4][0], 1271)

    def test_duplicate_time_pair_is_not_scored(self):
        rs = reading_series(list(range(11)))
        rs.append(at.Reading(rs[-1].t_ms, 99.0))                # reading 11: same time as reading 10, so horizon 0 from it
        got = at.hold_last_buckets(rs, self.RULES)["all"]
        # origin 9 (value 9): reading 10 (error 1) and reading 11 (error 90), both 3000 ms later. Origin 10 -> reading 11
        # has horizon 0 and is not scored (scored it would be a third pair, error 89). n 2, MAE 45.5.
        self.assertEqual(got[0][0], 2)
        self.assertAlmostEqual(got[0][1], 45.5)

    def test_missing_reading_in_the_middle_is_skipped_not_filled(self):
        samples = [sample(i, temp=40 + 0.5 * i, omit=(TEMP,) if i == 5 else ()) for i in range(12)]
        s = at.feature_series(samples, TEMP)
        self.assertEqual(s.absent_seq, [5])
        got = at.hold_last_buckets(s.readings, self.RULES)["all"]
        self.assertEqual(got[0][0], 1)                          # 11 readings: one origin with one later reading
        self.assertAlmostEqual(got[0][1], 0.5)

    def test_halves_split_by_origin_time(self):
        split = T0 + 3000 * 10                                  # origin 9 is first half; origins 10, 11 second half
        got = at.hold_last_buckets(reading_series(list(range(12))), self.RULES, split_ms=split)
        self.assertEqual(got["first_half"][0][0], 2)            # origin 9: targets 10, 11 (errors 1, 2)
        self.assertAlmostEqual(got["first_half"][0][1], 1.5)
        self.assertEqual(got["second_half"][0][0], 1)           # origin 10: target 11 (error 1)
        self.assertAlmostEqual(got["second_half"][0][1], 1.0)
        self.assertEqual(got["all"][0][0], 3)

    def test_origin_exactly_at_the_split_is_second_half(self):
        split = T0 + 3000 * 9
        got = at.hold_last_buckets(reading_series(list(range(12))), self.RULES, split_ms=split)
        self.assertEqual(got["first_half"][0][0], 0)
        self.assertEqual(got["second_half"][0][0], 3)


class ThresholdReport(unittest.TestCase):
    VALUES = [54, 55, 56, 55.2, 54.5, 54.5, 55, 57, 53, 55, 56]

    def test_counts_peak_minutes_and_episodes_by_hand(self):
        r = at.threshold_report(reading_series(self.VALUES), 55, 0.54)
        # at or above 55: readings 1, 2, 3, 6, 7, 9, 10 -> 7; 7 x 3 s = 21 s = 0.35 min; peak 57.
        self.assertEqual(r["count"], 7)
        self.assertAlmostEqual(r["minutes"], 0.35)
        self.assertEqual(r["peak"], 57)
        # raw: runs [1-3], [6-7], [9-10] = 3. Debounced: nothing is below 55 - 0.54 = 54.46 between readings 3 and 6
        # (54.5 is not), so [1-7] is one episode; 53 re-arms; [9-10] is the second.
        self.assertEqual(len(r["raw_episodes"]), 3)
        self.assertEqual(len(r["debounced_episodes"]), 2)
        first = r["debounced_episodes"][0]
        self.assertEqual((first.start_ms, first.end_ms, first.n_readings, first.peak), (T0 + 3000, T0 + 21000, 5, 57))

    def test_value_equal_to_threshold_counts_and_equal_to_rearm_level_does_not_rearm(self):
        at_t = at.threshold_report(reading_series([55.0]), 55, 0.54)
        self.assertEqual(at_t["count"], 1)
        self.assertEqual(len(at_t["raw_episodes"]), 1)          # a reading equal to the level starts an episode, raw ...
        self.assertEqual(len(at_t["debounced_episodes"]), 1)    # ... and debounced
        self.assertEqual(len(at.threshold_report(reading_series([55.0, 50.0, 55.0]), 55, 0.54)["raw_episodes"]), 2)
        edge = at.threshold_report(reading_series([56, 54.46, 56]), 55, 0.54)   # 54.46 is not below 54.46
        self.assertEqual(len(edge["raw_episodes"]), 2)
        self.assertEqual(len(edge["debounced_episodes"]), 1)
        below = at.threshold_report(reading_series([56, 54.45, 56]), 55, 0.54)
        self.assertEqual(len(below["debounced_episodes"]), 2)

    def test_rearm_level_comparison_is_not_fooled_by_float_error(self):
        # 0.8 - 0.1 is 0.7000000000000001 in floating point; a reading of 0.7 is not below 0.8 - 0.1.
        r = at.threshold_report(reading_series([0.9, 0.7, 0.9]), 0.8, 0.1)
        self.assertEqual(len(r["debounced_episodes"]), 1)

    def test_series_that_starts_above_threshold_starts_an_episode_at_the_first_reading(self):
        r = at.threshold_report(reading_series([56, 56, 40]), 55, 0.54)
        self.assertEqual(r["debounced_episodes"][0].start_ms, T0)

    def test_nothing_at_or_above_gives_zero_and_no_peak(self):
        r = at.threshold_report(reading_series([40, 41, 42]), 55, 0.54)
        self.assertEqual((r["count"], r["minutes"], r["peak"], r["raw_episodes"], r["debounced_episodes"]),
                         (0, 0.0, None, [], []))

    def test_empty_series(self):
        r = at.threshold_report([], 55, 0.54)
        self.assertEqual((r["count"], r["minutes"], r["peak"], r["raw_episodes"]), (0, None, None, []))

    def test_minutes_use_the_median_spacing_of_the_series(self):
        rs = [at.Reading(T0 + t, 60.0) for t in (0, 1000, 2000, 10_000)]       # spacings 1000, 1000, 8000: median 1000
        self.assertEqual(at.median_spacing_ms(rs), 1000)
        r = at.threshold_report(rs, 55, 0.54)
        self.assertAlmostEqual(r["minutes"], 4 * 1000 / 60000)
        self.assertIsNone(at.median_spacing_ms(rs[:1]))

    def test_threshold_sweep_counts_are_nested(self):
        rs = reading_series([50, 56, 61, 66, 71, 66, 61, 56, 50])
        counts = [at.threshold_report(rs, t, 0.54)["count"] for t in (55, 60, 65, 70, 75, 80)]
        self.assertEqual(counts, [7, 5, 3, 1, 0, 0])


class PhaseTable(unittest.TestCase):
    P0 = [40, 41, 40, 42, 41, 43, 44, 43, 45, 47]

    def make(self):
        specs = [("idle_start", "idle", 0, 0, 30_000), ("cpu50_r1", "cpu", 50, 30_000, 60_000)]
        phases = at.parse_phases(phase_records(specs))
        temps = self.P0 + [50 + i for i in range(10)]
        samples = [sample(i, temp=temps[i], cpu=float(i * i), mem=20.0 + i) for i in range(20)]
        series = {f: at.feature_series(samples, f) for f in (TEMP, CPU, MEM)}
        return phases, series

    def test_row_values_by_hand(self):
        phases, series = self.make()
        row = at.phase_table(phases, series)[0]
        # readings 0..9 (t = 0..27 s; the reading at 30 s belongs to the next phase)
        self.assertEqual((row["name"], row["kind"], row["level"], row["n"]), ("idle_start", "idle", 0, 10))
        self.assertEqual((row["first"], row["last"], row["max"]), (40, 47, 47))
        # last sample at 27 s; the reading nearest 12 s is reading 4 (41): 47 - 41 = 6 over 15 s
        self.assertAlmostEqual(row["change15"], 6.0)
        self.assertAlmostEqual(row["change15_span_s"], 15.0)
        self.assertAlmostEqual(row["cpu_mean"], 28.5)                          # mean of 0, 1, 4, ..., 81 = 285/10 (median 20.5)
        self.assertAlmostEqual(row["mem_mean"], 24.5)
        self.assertEqual((row["mem_min"], row["mem_max"]), (20.0, 29.0))
        self.assertEqual((row["n_cpu"], row["n_mem"]), (10, 10))

    def test_phase_end_is_exclusive_and_next_phase_starts_there(self):
        phases, series = self.make()
        row = at.phase_table(phases, series)[1]
        self.assertEqual(row["n"], 10)
        self.assertEqual(row["first"], 50)                                     # the reading at exactly 30 s
        self.assertEqual(row["last"], 59)

    def test_empty_phase_gives_none_fields_and_zero_count(self):
        specs = [("late", "idle", 0, 500_000, 530_000)]
        phases = at.parse_phases(phase_records(specs))
        series = {f: at.feature_series([sample(i) for i in range(5)], f) for f in (TEMP, CPU, MEM)}
        row = at.phase_table(phases, series)[0]
        self.assertEqual(row["n"], 0)
        for key in ("first", "last", "max", "change15", "change15_span_s", "cpu_mean", "mem_mean", "mem_min", "mem_max"):
            self.assertIsNone(row[key], key)

    def test_one_sample_phase_has_no_15_s_change(self):
        specs = [("short", "idle", 0, 0, 3_000)]
        phases = at.parse_phases(phase_records(specs))
        series = {f: at.feature_series([sample(i) for i in range(5)], f) for f in (TEMP, CPU, MEM)}
        row = at.phase_table(phases, series)[0]
        self.assertEqual(row["n"], 1)
        self.assertIsNone(row["change15"])

    def test_no_reading_near_15_s_before_the_last_gives_no_change(self):
        specs = [("short", "idle", 0, 0, 15_000)]               # readings at 0, 3, 6, 9, 12 s: nothing within 1.5 s of -3 s
        phases = at.parse_phases(phase_records(specs))
        series = {f: at.feature_series([sample(i) for i in range(8)], f) for f in (TEMP, CPU, MEM)}
        row = at.phase_table(phases, series)[0]
        self.assertEqual(row["n"], 5)
        self.assertIsNone(row["change15"])
        self.assertIsNone(row["change15_span_s"])

    def test_missing_cpu_reading_in_phase_changes_only_the_cpu_count(self):
        specs = [("p", "idle", 0, 0, 30_000)]
        phases = at.parse_phases(phase_records(specs))
        samples = [sample(i, omit=(CPU,) if i == 3 else ()) for i in range(10)]
        series = {f: at.feature_series(samples, f) for f in (TEMP, CPU, MEM)}
        row = at.phase_table(phases, series)[0]
        self.assertEqual((row["n"], row["n_cpu"], row["n_mem"]), (10, 9, 10))

    def test_phase_without_end_is_an_error(self):
        recs = phase_records([("a", "idle", 0, 0, 30_000), ("b", "idle", 0, 30_000, 60_000)])
        recs = [r for r in recs if not (r["type"] == "phase_end" and r["index"] == 1)]
        with self.assertRaises(at.InputError):
            at.parse_phases(recs)

    def test_phase_at_uses_start_inclusive_end_exclusive(self):
        phases = at.parse_phases(phase_records([("a", "idle", 0, 0, 30_000), ("b", "cpu", 25, 30_000, 60_000)]))
        self.assertEqual(at.phase_at(phases, T0).name, "a")
        self.assertEqual(at.phase_at(phases, T0 + 29_999).name, "a")
        self.assertEqual(at.phase_at(phases, T0 + 30_000).name, "b")
        self.assertIsNone(at.phase_at(phases, T0 + 60_000))
        self.assertIsNone(at.phase_at(phases, T0 - 1))

    def test_parse_phases_ignores_log_start_and_end_and_keeps_order(self):
        phases = at.parse_phases(phase_records([("a", "idle", 0, 0, 30_000), ("b", "cpu", 25, 30_000, 60_000)]))
        self.assertEqual([(p.name, p.kind, p.level, p.start_ms, p.end_ms) for p in phases],
                         [("a", "idle", 0, T0, T0 + 30_000), ("b", "cpu", 25, T0 + 30_000, T0 + 60_000)])


NOTE_TEXT = """#### cpu_temperature_c (HEADLINE; tie margin 0.54 C)
pairs scored: 3

##### view: all origins
origins: first half 1; second half 1; all 2

| bucket (s ahead) | method | first half MAE | n | second half MAE | n | all MAE | n | decision |
|---|---|---:|---:|---:|---:|---:|---:|---|
| 0-15 | hold_last | 0.739 | 1605 | 0.761 | 1459 | 0.749 | 3064 | no clear winner |
|  | window_mean | 1.332 | 1605 | 1.445 | 1459 | 1.386 | 3064 |  |
| 15-30 | hold_last | 1.437 | 1976 | 1.549 | 1778 | 1.490 | 3754 | no clear winner |

##### view: only origins within 30 s before or after a phase boundary (inclusive)

| bucket (s ahead) | method | first half MAE | n | second half MAE | n | all MAE | n | decision |
|---|---|---:|---:|---:|---:|---:|---:|---|
| 0-15 | hold_last | 9.999 | 1 | 9.999 | 1 | 9.999 | 2 | x |

#### cpu_utilization (secondary)

##### view: all origins

| 0-15 | hold_last | 3.508 | 1566 | 3.558 | 1434 | 3.532 | 3000 | winner: hold_last |
"""


class ResultsNote(unittest.TestCase):
    def test_parse_hold_last_rows_of_the_all_origins_view_of_one_feature(self):
        got = at.parse_note_hold_last(NOTE_TEXT, TEMP)
        self.assertEqual(sorted(got), ["0-15", "15-30"])
        self.assertEqual(got["0-15"], {"first": ("0.739", 1605), "second": ("0.761", 1459), "all": ("0.749", 3064)})
        self.assertEqual(got["15-30"]["all"], ("1.490", 3754))

    def test_missing_feature_section_is_an_error(self):
        with self.assertRaises(at.InputError):
            at.parse_note_hold_last(NOTE_TEXT, "no_such_feature")

    def test_compare_to_3_decimals(self):
        note = {"0-15": {"first": ("0.739", 1605), "second": ("0.761", 1459), "all": ("0.749", 3064)}}
        mine_ok = {"all": [(3064, 0.7494)], "first_half": [(1605, 0.7386)], "second_half": [(1459, 0.7614)]}
        rows = at.compare_hold_last(mine_ok, note, ("0-15",))
        self.assertTrue(all(r["same_n"] and r["same_mae"] for r in rows))
        mine_bad = {"all": [(3064, 0.7496)], "first_half": [(1605, 0.7386)], "second_half": [(1460, 0.7614)]}
        rows = {(r["bucket"], r["half"]): r for r in at.compare_hold_last(mine_bad, note, ("0-15",))}
        self.assertFalse(rows[("0-15", "all")]["same_mae"])     # 0.750 against 0.749
        self.assertTrue(rows[("0-15", "all")]["same_n"])
        self.assertFalse(rows[("0-15", "second")]["same_n"])
        self.assertTrue(rows[("0-15", "second")]["same_mae"])

    def test_empty_cell_does_not_equal_a_note_value(self):
        note = {"0-15": {"first": ("0.739", 1605), "second": ("0.761", 1459), "all": ("0.749", 3064)}}
        mine = {"all": [(0, None)], "first_half": [(0, None)], "second_half": [(0, None)]}
        self.assertFalse(any(r["same_mae"] or r["same_n"] for r in at.compare_hold_last(mine, note, ("0-15",))))


class Main(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.rules = write(self.dir / "rules.md", RULES_TEXT.encode())
        self.note = write(self.dir / "note.md", NOTE_TEXT.encode())

    def tearDown(self):
        self.tmp.cleanup()

    def files(self, receiver: bytes):
        specs = [("idle_start", "idle", 0, 0, 30_000), ("cpu25_r2", "cpu", 25, 30_000, 60_000)]
        return (write(self.dir / "receiver.jsonl", receiver),
                write(self.dir / "stimulus.jsonl", jsonl_bytes(phase_records(specs))))

    def run_main(self, receiver, stimulus):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = at.main(["--receiver", str(receiver), "--stimulus", str(stimulus), "--rules", str(self.rules),
                            "--results", str(self.note)])
        return code, out.getvalue(), err.getvalue()

    def test_smoke_with_nul_padding_and_a_malformed_line(self):
        recs = [sample(i, temp=54 + 0.5 * i) for i in range(20)]
        data = jsonl_bytes(recs[:10]) + b"garbage line\n" + jsonl_bytes(recs[10:]) + b"\x00" * 64
        receiver, stimulus = self.files(data)
        code, out, err = self.run_main(receiver, stimulus)
        self.assertEqual((code, err), (0, ""))
        self.assertIn(hashlib.sha256(data).hexdigest(), out)
        self.assertIn("NUL bytes stripped: 64", out)
        self.assertIn("malformed lines: 1 (line 11)", out)
        self.assertIn("sample records: 20", out)
        self.assertIn("idle_start", out)
        self.assertIn("cpu25_r2", out)
        self.assertNotIn(str(self.dir), out)                    # file names only, no absolute path

    def test_input_files_are_unchanged_by_a_run(self):
        receiver, stimulus = self.files(jsonl_bytes([sample(i) for i in range(12)]) + b"\x00" * 8)
        before = [hashlib.sha256(p.read_bytes()).hexdigest() for p in (receiver, stimulus, self.rules, self.note)]
        self.run_main(receiver, stimulus)
        after = [hashlib.sha256(p.read_bytes()).hexdigest() for p in (receiver, stimulus, self.rules, self.note)]
        self.assertEqual(before, after)

    def test_no_sample_records_is_an_error_exit(self):
        receiver, stimulus = self.files(jsonl_bytes([{"type": "start", "protocol": 1}]))
        code, out, err = self.run_main(receiver, stimulus)
        self.assertEqual(code, 2)
        self.assertIn("no sample", err)

    def test_empty_receiver_file_is_an_error_exit(self):
        receiver, stimulus = self.files(b"")
        code, _, err = self.run_main(receiver, stimulus)
        self.assertEqual(code, 2)
        self.assertIn("no sample", err)

    def test_missing_input_file_is_an_error_exit(self):
        receiver, stimulus = self.files(jsonl_bytes([sample(0)]))
        receiver.unlink()
        code, _, err = self.run_main(receiver, stimulus)
        self.assertEqual(code, 2)
        self.assertNotEqual(err, "")

    def test_fewer_than_ten_readings_reports_no_pairs_without_crashing(self):
        receiver, stimulus = self.files(jsonl_bytes([sample(i) for i in range(5)]))
        code, out, _ = self.run_main(receiver, stimulus)
        self.assertEqual(code, 0)
        self.assertIn("n/a", out)


class ToolHygiene(unittest.TestCase):
    """The tool reads files and prints. It writes nothing, and imports only the standard library."""

    def tree(self):
        return ast.parse(TOOL_PATH.read_text(encoding="utf-8"))

    def test_imports_only_standard_library(self):
        allowed = {"__future__", "argparse", "bisect", "hashlib", "json", "math", "re", "statistics", "sys", "pathlib",
                   "typing", "collections", "datetime"}
        names = set()
        for node in ast.walk(self.tree()):
            if isinstance(node, ast.Import):
                names |= {a.name.split(".")[0] for a in node.names}
            elif isinstance(node, ast.ImportFrom):
                self.assertEqual(node.level, 0)
                names.add((node.module or "").split(".")[0])
        self.assertLessEqual(names, allowed, names - allowed)

    def test_no_write_calls(self):
        # ("replace" is not listed: bytes.replace strips the NULs; Path.replace is not imported-by-name anywhere here)
        banned_attr = {"write_text", "write_bytes", "unlink", "rename", "remove", "rmdir", "mkdir", "touch",
                       "truncate", "symlink_to", "hardlink_to"}
        for node in ast.walk(self.tree()):
            if isinstance(node, ast.Call):
                f = node.func
                if isinstance(f, ast.Attribute):
                    self.assertNotIn(f.attr, banned_attr)
                if isinstance(f, ast.Name) and f.id == "open":
                    mode = node.args[1] if len(node.args) > 1 else next(
                        (k.value for k in node.keywords if k.arg == "mode"), None)
                    if mode is not None:
                        self.assertIsInstance(mode, ast.Constant)
                        self.assertFalse(set(str(mode.value)) & set("wax+"), mode.value)

    def test_no_network_or_process_code(self):
        # identifiers only (the docstring may say "no subprocess")
        names = set()
        for node in ast.walk(self.tree()):
            if isinstance(node, ast.Name):
                names.add(node.id)
            elif isinstance(node, ast.Attribute):
                names.add(node.attr)
            elif isinstance(node, (ast.Import, ast.ImportFrom)):
                names |= {a.name.split(".")[0] for a in node.names}
                if isinstance(node, ast.ImportFrom):
                    names.add((node.module or "").split(".")[0])
        for word in ("socket", "subprocess", "urllib", "requests", "http", "system", "popen", "Popen", "os"):
            self.assertNotIn(word, names)

    def test_tool_text_contains_no_address_like_strings(self):
        import re
        text = TOOL_PATH.read_text(encoding="utf-8") + Path(__file__).read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b", text))
        self.assertIsNone(re.search(r"\b[0-9a-fA-F]{2}(:[0-9a-fA-F]{2}){5}\b", text))


if __name__ == "__main__":
    unittest.main()
