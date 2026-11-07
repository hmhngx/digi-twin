"""scripts/backtest_pi_prediction.py, tested on synthetic data whose answers were worked out by hand and are written
into the tests. No expected value is obtained by calling the code under test.

The tool implements notes/PI_PREDICTION_RULES_2026-10-29.md. Nothing here comes from the data of Pi prediction run 1.

PI_BACKTEST_PATH (environment) points these tests at a copy of the tool; the mutation check uses it. Unset, the repo
copy is tested.
"""
from __future__ import annotations

import ast
import contextlib
import importlib.util
import io
import json
import math
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from typing import Any, List

ROOT = Path(__file__).resolve().parents[1]
TOOL_PATH = Path(os.environ.get("PI_BACKTEST_PATH") or ROOT / "scripts" / "backtest_pi_prediction.py")
_spec = importlib.util.spec_from_file_location("backtest_pi_prediction_under_test", TOOL_PATH)
bt = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bt)

RULES = ROOT / "notes" / "PI_PREDICTION_RULES_2026-10-29.md"
FAILURE_DETECTOR = ROOT / "twin" / "failure_detector.py"

SID = "sess-bt-0001"
T0 = 1_760_000_000_000   # Pi clock origin of the synthetic runs
TEMP, CPU, MEM = "cpu_temperature_c", "cpu_utilization", "memory_utilization"


# --------------------------------------------------------------------------
# Builders
# --------------------------------------------------------------------------
def sample(seq: int, *, temp: Any = 40.0, cpu: Any = 10.0, mem: Any = 20.0, freq: int = 600000, measured: Any = None,
           sent: Any = None, received: Any = None, sid: str = SID, status: str = "applied", omit: Any = ()) -> dict:
    """One receiver 'sample' record. Default times: measured T0 + 3000*seq, sent 40 ms later, received 20 ms after that."""
    measured = T0 + 3000 * seq if measured is None else measured
    sent = measured + 40 if sent is None else sent
    received = sent + 20 if received is None else received
    values = {TEMP: temp, CPU: cpu, MEM: mem, "cpu_frequency_khz": freq}
    measurements = {}
    for name, value in values.items():
        if name not in omit:
            measurements[name] = {"value": value, "measured_at_ms": measured}
    if CPU in measurements:
        measurements[CPU]["window_ms"] = 3000
    return {"type": "sample", "session_id": sid, "seq": seq, "status": status, "missed": 0, "sent_at_ms": sent,
            "received_at_ms": received, "patched_at_ms": None, "ditto": "disabled", "ntp_synchronized": True,
            "measurements": measurements, "rejected_features": [], "probes": []}


def write_jsonl(path: Path, records: List[Any]) -> Path:
    """Dicts become JSON lines; strings are written as they are."""
    path.write_text("".join((r if isinstance(r, str) else json.dumps(r)) + "\n" for r in records), encoding="utf-8")
    return path


def stimulus_records(phases: List[tuple], *, seed: Any = None, end_reason: str = "completed") -> List[dict]:
    """phases: [(name, start_ms, end_ms)]. The start and end records get times that are not phase boundaries."""
    first, last = phases[0][1], phases[-1][2]
    recs: List[dict] = [{"type": "start", "format": 1, "seed": seed, "order": [p[0] for p in phases], "n_workers": 4,
                         "n_cpus": 4, "pinned_cpus": [0, 1, 2, 3], "total_s": 99, "t_epoch_ms": first - 1000, "t_mono_ns": 0}]
    for index, (name, a, b) in enumerate(phases):
        recs.append({"type": "phase_start", "index": index, "name": name, "kind": "cpu", "level": 25, "duration_s": 3,
                     "t_epoch_ms": a, "t_mono_ns": 0})
        recs.append({"type": "phase_end", "index": index, "name": name, "kind": "cpu", "level": 25, "status": "completed",
                     "wall_s": 3.0, "t_epoch_ms": b, "t_mono_ns": 0})
    recs.append({"type": "end", "reason": end_reason, "phases_completed": len(phases), "t_epoch_ms": last + 4000, "t_mono_ns": 0})
    return recs


def grid(values: Any, step: int = 3000) -> list:
    return [bt.Reading(k * step, float(v)) for k, v in enumerate(values)]


def run_cli(*argv: str):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = bt.main(list(argv))
        except SystemExit as exc:   # argparse usage errors
            code = exc.code
    return code, out.getvalue(), err.getvalue()


class TmpCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="backtest_pi_test_"))
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def receiver(self, records: List[Any], name: str = "receiver.jsonl") -> Path:
        return write_jsonl(self.tmp / name, records)


# --------------------------------------------------------------------------
# Horizon buckets
# --------------------------------------------------------------------------
class Buckets(unittest.TestCase):
    def test_edges_are_left_closed_right_open_and_the_last_is_closed(self):
        cases = [(1, 0), (14_999, 0), (15_000, 1), (15_001, 1), (29_999, 1), (30_000, 2), (59_999, 2), (60_000, 3),
                 (119_999, 3), (120_000, 4), (239_999, 4), (240_000, 4)]
        for horizon, expected in cases:
            self.assertEqual(bt.bucket_index(horizon), expected, "horizon %d ms" % horizon)

    def test_horizon_zero_negative_and_beyond_240_s_are_not_scored(self):
        for horizon in (0, -1, -3000, 240_001, 1_000_000):
            self.assertIsNone(bt.bucket_index(horizon), "horizon %d ms" % horizon)

    def test_labels_are_the_rules_buckets(self):
        self.assertEqual(bt.BUCKET_LABELS, ("0-15", "15-30", "30-60", "60-120", "120-240"))

    def test_pairs_at_exactly_15_30_and_240_s_land_in_the_hand_worked_buckets(self):
        # ten readings 1 s apart, all 1.0: the origin is the 10th reading, at 9000 ms; window mean and hold-last are 1.0.
        # Later readings at 9000 + {14999, 15000, 29999, 30000, 239999, 240000, 240001} ms, values 2..8.
        # Expected buckets by hand: 0, 1, 1, 2, 4, 4 and the last one (240.001 s) is not scored.
        series = [bt.Reading(1000 * k, 1.0) for k in range(10)]
        series += [bt.Reading(9000 + h, float(v)) for h, v in
                   ((14_999, 2), (15_000, 3), (29_999, 4), (30_000, 5), (239_999, 6), (240_000, 7), (240_001, 8))]
        pairs = [p for p in bt.score_series(series, TEMP).pairs if p.origin_ms == 9000]
        self.assertEqual([(p.target_ms - 9000, p.bucket, p.hold_last) for p in pairs],
                         [(14_999, 0, 1.0), (15_000, 1, 2.0), (29_999, 1, 3.0), (30_000, 2, 4.0), (239_999, 4, 5.0),
                          (240_000, 4, 6.0)])


# --------------------------------------------------------------------------
# Origins and the two baselines
# --------------------------------------------------------------------------
class Origins(unittest.TestCase):
    def test_nine_readings_have_no_origin(self):
        score = bt.score_series(grid(range(1, 10)), TEMP)
        self.assertEqual((score.origins_ms, score.pairs), ([], []))

    def test_ten_readings_have_one_origin_and_no_pair(self):
        score = bt.score_series(grid(range(1, 11)), TEMP)
        self.assertEqual(score.origins_ms, [27_000])
        self.assertEqual(score.pairs, [])

    def test_eleven_readings_have_two_origins_and_one_pair(self):
        score = bt.score_series(grid(range(1, 12)), TEMP)
        self.assertEqual(score.origins_ms, [27_000, 30_000])
        # values 1..11. Origin = 10th reading (10): window 1..10, hold-last 10, mean 55/10 = 5.5. Target = 11.
        self.assertEqual([(p.origin_ms, p.target_ms, p.horizon_ms, p.bucket, p.hold_last, p.window_mean) for p in score.pairs],
                         [(27_000, 30_000, 3000, 0, 1.0, 5.5)])

    def test_twelve_readings_give_exactly_the_later_pairs_with_hand_worked_errors(self):
        # values 1..12. Origin at the 10th reading: window 1..10 (hold 10, mean 5.5); targets 11 and 12.
        # Origin at the 11th reading: window 2..11 (hold 11, mean 65/10 = 6.5); target 12.
        score = bt.score_series(grid(range(1, 13)), TEMP)
        self.assertEqual([(p.origin_ms, p.target_ms, p.hold_last, p.window_mean) for p in score.pairs],
                         [(27_000, 30_000, 1.0, 5.5), (27_000, 33_000, 2.0, 6.5), (30_000, 33_000, 1.0, 5.5)])
        self.assertTrue(all(p.target_ms > p.origin_ms and p.horizon_ms > 0 for p in score.pairs))

    def test_hold_last_and_window_mean_on_an_uneven_sequence(self):
        # ten readings 3 1 4 1 5 9 2 6 5 3 (sum 39), then 5. Hold-last 3; mean 3.9. Errors |3-5| = 2.0 and |3.9-5| = 1.1.
        series = grid([3, 1, 4, 1, 5, 9, 2, 6, 5, 3, 5])
        pair = bt.score_series(series, TEMP).pairs[0]
        self.assertEqual(pair.hold_last, 2.0)
        self.assertAlmostEqual(pair.window_mean, 1.1, places=12)

    def test_the_error_is_absolute_so_a_reading_below_or_above_gives_the_same_error(self):
        # ten readings of 10.0 then 12.0 and 8.0: errors of both baselines are 2.0 and 2.0
        pairs = [p for p in bt.score_series(grid([10] * 10 + [12, 8]), TEMP).pairs if p.origin_ms == 27_000]
        self.assertEqual([(p.hold_last, p.window_mean) for p in pairs], [(2.0, 2.0), (2.0, 2.0)])

    def test_without_a_predictor_no_predictor_error_is_produced(self):
        pairs = bt.score_series(grid(range(1, 13)), TEMP).pairs
        self.assertTrue(all(p.predictor is None for p in pairs))


# --------------------------------------------------------------------------
# Method 3: twin.predictor.predict
# --------------------------------------------------------------------------
class PredictorAdapter(unittest.TestCase):
    def test_it_is_called_with_the_last_10_readings_in_seconds_and_now_is_the_target_time(self):
        calls = []

        def spy(history, now, node_id):
            calls.append((list(history), now, node_id))
            return {TEMP: 100.0}

        score = bt.score_series(grid(range(1, 12)), TEMP, predict=spy)
        history, now, node_id = calls[0]
        self.assertEqual(history, [(3.0 * k, {TEMP: float(k + 1)}) for k in range(10)])   # 0..27 s, values 1..10
        self.assertEqual(now, 30.0)                                                        # the target reading, 30 s
        self.assertEqual(node_id, bt.NODE_ID)
        self.assertEqual(score.pairs[0].predictor, 89.0)                                   # |100 - 11|
        self.assertEqual(len(calls), 2)                                                    # a second call with the other node id
        self.assertEqual(calls[1][2], bt.ALT_NODE_ID)

    def test_a_difference_between_node_ids_is_counted(self):
        def fake(history, now, node_id):
            return {TEMP: 1.0 if node_id.endswith(":node_0") else 2.0}

        log = bt.PredictorLog()
        bt.score_series(grid(range(1, 12)), TEMP, predict=fake, log=log)
        self.assertEqual((log.calls, log.node_id_mismatch), (1, 1))

    def test_no_difference_between_node_ids_counts_zero(self):
        log = bt.PredictorLog()
        bt.score_series(grid(range(1, 12)), TEMP, predict=lambda h, n, i: {TEMP: 5.0}, log=log)
        self.assertEqual((log.calls, log.node_id_mismatch, log.exceptions, log.missing, log.nonfinite), (1, 0, 0, 0, 0))

    def test_a_predictor_that_returns_nothing_for_the_feature_is_reported_not_fixed(self):
        log = bt.PredictorLog()
        pair = bt.score_series(grid(range(1, 12)), TEMP, predict=lambda h, n, i: {"cpu": 1.0}, log=log).pairs[0]
        self.assertIsNone(pair.predictor)
        self.assertEqual(pair.hold_last, 1.0)                # the baselines are still scored
        self.assertEqual((log.calls, log.missing), (1, 1))
        self.assertEqual(log.key_sets, {"cpu": 1})           # the keys returned to the one primary call of the pair

    def test_a_predictor_that_raises_is_reported_and_scoring_continues(self):
        def boom(history, now, node_id):
            raise ValueError("boom")

        log = bt.PredictorLog()
        pair = bt.score_series(grid(range(1, 12)), TEMP, predict=boom, log=log).pairs[0]
        self.assertIsNone(pair.predictor)
        self.assertEqual((log.exceptions, log.first_exception), (1, "ValueError: boom"))

    def test_a_non_finite_value_is_counted_and_not_scored(self):
        log = bt.PredictorLog()
        pair = bt.score_series(grid(range(1, 12)), TEMP, predict=lambda h, n, i: {TEMP: float("nan")}, log=log).pairs[0]
        self.assertIsNone(pair.predictor)
        self.assertEqual(log.nonfinite, 1)

    def test_percent_features_count_values_outside_0_to_100_and_temperature_does_not(self):
        series = grid(range(1, 12))
        up, down, temp = bt.PredictorLog(), bt.PredictorLog(), bt.PredictorLog()
        bt.score_series(series, CPU, predict=lambda h, n, i: {CPU: 100.5}, log=up)
        bt.score_series(series, MEM, predict=lambda h, n, i: {MEM: -0.5}, log=down)
        bt.score_series(series, TEMP, predict=lambda h, n, i: {TEMP: 100.5}, log=temp)
        self.assertEqual((up.above_100, up.below_0), (1, 0))
        self.assertEqual((down.above_100, down.below_0), (0, 1))
        self.assertEqual((temp.above_100, temp.below_0), (0, 0))

    def test_the_real_predictor_inside_its_extrapolation_cap_follows_the_line(self):
        # readings 0, 3, ..., 27 s on the line 50 + 0.1 t (50.0, 50.3, ... 52.7). Window width 27 s, so the cap is 54 s.
        # Target at 36 s, inside the cap: pure least squares, 50 + 3.6 = 53.6. Actual 60.0.
        series = [bt.Reading(3000 * k, 50.0 + 0.3 * k) for k in range(10)] + [bt.Reading(36_000, 60.0)]
        pair = bt.score_series(series, TEMP, predict=bt.load_predictor()).pairs[0]
        self.assertAlmostEqual(pair.predictor, 6.4, places=9)         # |53.6 - 60.0|
        self.assertAlmostEqual(pair.hold_last, 7.3, places=9)         # |52.7 - 60.0|
        self.assertAlmostEqual(pair.window_mean, 8.65, places=9)      # |51.35 - 60.0|

    def test_the_real_predictor_past_its_cap_decays_toward_the_window_mean(self):
        # same window; target at 81 s, 27 s past the cap (54 s). Frozen value at the cap 50 + 5.4 = 55.4; window mean 51.35;
        # decay = 1 - e^(-27/27) = 1 - e^-1. Prediction = 55.4 + decay * (51.35 - 55.4) = 55.4 - 4.05 * (1 - e^-1). Actual 50.0.
        series = [bt.Reading(3000 * k, 50.0 + 0.3 * k) for k in range(10)] + [bt.Reading(81_000, 50.0)]
        pair = bt.score_series(series, TEMP, predict=bt.load_predictor()).pairs[0]
        expected = abs(55.4 - 4.05 * (1.0 - math.exp(-1.0)) - 50.0)
        self.assertAlmostEqual(pair.predictor, expected, places=9)
        self.assertAlmostEqual(pair.predictor, 2.8399117367, places=9)
        self.assertEqual(pair.bucket, 2)                                # 54 s ahead is in 30-60


# --------------------------------------------------------------------------
# Halves and the boundary view
# --------------------------------------------------------------------------
class HalvesAndBoundaries(unittest.TestCase):
    def test_the_half_split_at_exactly_the_cpu25_r2_start_belongs_to_the_second_half(self):
        split = T0 + 60_000
        self.assertEqual(bt.half_of(split - 1, split), "first_half")
        self.assertEqual(bt.half_of(split, split), "second_half")
        self.assertEqual(bt.half_of(split + 1, split), "second_half")

    def test_the_boundary_window_is_inclusive_at_exactly_30_s(self):
        boundaries = [100_000]
        for origin, expected in ((70_000, True), (69_999, False), (100_000, True), (130_000, True), (130_001, False)):
            self.assertEqual(bt.in_transition_window(origin, boundaries), expected, "origin %d" % origin)

    def test_the_nearest_of_several_boundaries_counts(self):
        boundaries = [100_000, 170_000, 400_000]
        self.assertTrue(bt.in_transition_window(200_000, boundaries))      # exactly 30 s after 170 000
        self.assertFalse(bt.in_transition_window(200_001, boundaries))
        self.assertTrue(bt.in_transition_window(370_000, boundaries))      # exactly 30 s before 400 000
        self.assertFalse(bt.in_transition_window(369_999, boundaries))
        self.assertFalse(bt.in_transition_window(5, []))

    def test_boundary_constants_are_the_rules_numbers(self):
        self.assertEqual((bt.BOUNDARY_WINDOW_MS, bt.HALF_PHASE), (30_000, "cpu25_r2"))


class StimulusLog(TmpCase):
    PHASES = [("idle_start", 2000, 5000), ("cpu25_r2", 5002, 9000), ("rest_cpu25_r2", 9004, 12000)]

    def load(self, records: List[Any]):
        return bt.load_stimulus(write_jsonl(self.tmp / "stimulus.jsonl", records))

    def test_boundaries_are_every_phase_start_and_phase_end_and_nothing_else(self):
        stim = self.load(stimulus_records(self.PHASES))
        # the start record is at 1000 and the end record at 16000: neither is a phase boundary
        self.assertEqual(stim.boundaries_ms, [2000, 5000, 5002, 9000, 9004, 12000])
        self.assertEqual((stim.phase_starts, stim.phase_ends), (3, 3))

    def test_the_split_is_the_phase_start_of_cpu25_r2_not_its_end(self):
        self.assertEqual(self.load(stimulus_records(self.PHASES)).split_ms, 5002)

    def test_run_facts_are_read_from_the_log(self):
        stim = self.load(stimulus_records(self.PHASES))
        self.assertEqual((stim.end_reason, stim.phases_completed, stim.seed, stim.total_s), ("completed", 3, None, 99))
        self.assertEqual(stim.end_statuses, {"completed": 3})
        self.assertEqual((stim.first_phase_start_ms, stim.last_phase_end_ms), (2000, 12000))

    def test_a_missing_cpu25_r2_phase_is_an_error(self):
        with self.assertRaisesRegex(bt.InputError, "cpu25_r2"):
            self.load(stimulus_records([("idle_start", 2000, 5000)]))

    def test_two_cpu25_r2_phases_are_an_error(self):
        with self.assertRaisesRegex(bt.InputError, "cpu25_r2"):
            self.load(stimulus_records([("cpu25_r2", 2000, 5000), ("cpu25_r2", 6000, 9000)]))

    def test_warnings_and_refusals_are_counted(self):
        recs = stimulus_records(self.PHASES)
        recs.insert(3, {"type": "warning", "message": "x", "t_epoch_ms": 4000})
        recs.insert(4, {"type": "phase_refused", "index": 9, "name": "q", "reason": "r", "t_epoch_ms": 4001})
        self.assertEqual(self.load(recs).other_events, {"warning": 1, "phase_refused": 1})


# --------------------------------------------------------------------------
# Aggregation
# --------------------------------------------------------------------------
def pair(origin: int, bucket: int, hold: float) -> Any:
    """A scored pair with window_mean twice the hold-last error and no predictor error."""
    return bt.Pair(origin, origin + 1000 * (bucket + 1), 1000 * (bucket + 1), bucket, hold, 2 * hold, None)


class Aggregation(unittest.TestCase):
    # split at 50 000: origins 10 000 and 20 000 are first half, 100 000 and 200 000 second half.
    # boundaries 10 000 and 200 000: origins 10 000 (0 away), 20 000 (10 s away) and 200 000 (0 away) are within 30 s;
    # 100 000 is 90 s from the nearest boundary.
    SCORE = bt.Score([10_000, 20_000, 100_000, 200_000],
                     [pair(10_000, 0, 1.0), pair(10_000, 0, 3.0), pair(20_000, 0, 2.0), pair(100_000, 0, 10.0),
                      pair(100_000, 3, 7.0), pair(200_000, 0, 4.0), pair(200_000, 0, 6.0)])

    def setUp(self):
        self.agg = bt.aggregate(self.SCORE, 50_000, [10_000, 200_000])

    def cell(self, view, half, bucket, method="hold_last"):
        return self.agg["cells"][view][half][bucket][method]

    def test_origin_counts_per_view_and_half(self):
        self.assertEqual(self.agg["origins"], {"all_origins": {"first_half": 2, "second_half": 2, "all": 4},
                                               "transition_origins": {"first_half": 2, "second_half": 1, "all": 3}})

    def test_all_origins_view_mae_and_n_by_hand(self):
        # bucket 0-15, hold-last errors: first half 1, 3, 2 (MAE 2, n 3); second half 10, 4, 6 (MAE 20/3, n 3);
        # all six: 26/6.
        self.assertEqual(self.cell("all_origins", "first_half", "0-15"), {"n": 3, "mae": 2.0})
        c = self.cell("all_origins", "second_half", "0-15")
        self.assertEqual(c["n"], 3)
        self.assertAlmostEqual(c["mae"], 20 / 3, places=12)
        c = self.cell("all_origins", "all", "0-15")
        self.assertEqual(c["n"], 6)
        self.assertAlmostEqual(c["mae"], 26 / 6, places=12)

    def test_transition_view_keeps_only_origins_within_30_s_of_a_boundary(self):
        # origin 100 000 is dropped: second half keeps 4 and 6 (MAE 5, n 2); all five: 1+3+2+4+6 = 16 (MAE 3.2)
        self.assertEqual(self.cell("transition_origins", "first_half", "0-15"), {"n": 3, "mae": 2.0})
        self.assertEqual(self.cell("transition_origins", "second_half", "0-15"), {"n": 2, "mae": 5.0})
        self.assertEqual(self.cell("transition_origins", "all", "0-15"), {"n": 5, "mae": 3.2})

    def test_buckets_are_kept_apart(self):
        self.assertEqual(self.cell("all_origins", "second_half", "60-120"), {"n": 1, "mae": 7.0})
        self.assertEqual(self.cell("all_origins", "all", "15-30"), {"n": 0, "mae": None})
        self.assertEqual(self.cell("transition_origins", "all", "60-120"), {"n": 0, "mae": None})   # origin 100 000 is outside

    def test_methods_are_kept_apart(self):
        self.assertEqual(self.cell("all_origins", "first_half", "0-15", "window_mean"), {"n": 3, "mae": 4.0})
        self.assertEqual(self.cell("all_origins", "first_half", "0-15", "predictor"), {"n": 0, "mae": None})

    def test_without_a_stimulus_log_only_the_pooled_all_origins_cells_exist(self):
        agg = bt.aggregate(self.SCORE, None, None)
        self.assertEqual(list(agg["cells"]), ["all_origins"])
        self.assertEqual(list(agg["cells"]["all_origins"]), ["all"])
        self.assertEqual(agg["cells"]["all_origins"]["all"]["0-15"]["hold_last"]["n"], 6)
        self.assertEqual(agg["origins"], {"all_origins": {"all": 4}})


# --------------------------------------------------------------------------
# "Beats", ties and winners
# --------------------------------------------------------------------------
def maes(hold, mean, pred):
    """Each argument is (first half, second half, all)."""
    return {name: dict(zip(("first_half", "second_half", "all"), values))
            for name, values in (("hold_last", hold), ("window_mean", mean), ("predictor", pred))}


class TiesAndWinners(unittest.TestCase):
    def test_a_difference_below_0_54_is_a_tie_and_0_54_and_0_55_are_not(self):
        # Each row is written as decimals: A's MAE and B's MAE with a true difference of exactly 0.53, 0.54 and 0.55.
        # In floating point 1.64 - 1.1, 1.63 - 1.09 and 1.88 - 1.34 come out as 0.5399999999999998, below 0.54, so
        # the rule "a difference smaller than 0.54 is a tie" needs the difference rounded before it is compared.
        for low, d053, d054, d055 in ((1.0, 1.53, 1.54, 1.55), (3.17, 3.70, 3.71, 3.72), (12.345, 12.875, 12.885, 12.895),
                                     (1.1, 1.63, 1.64, 1.65), (1.09, 1.62, 1.63, 1.64), (1.34, 1.87, 1.88, 1.89)):
            self.assertFalse(bt.beats(low, d053, 0.54), "0.53 above %s" % low)
            self.assertTrue(bt.beats(low, d054, 0.54), "0.54 above %s" % low)
            self.assertTrue(bt.beats(low, d055, 0.54), "0.55 above %s" % low)

    def test_the_higher_mae_never_beats_the_lower(self):
        for diff in (0.53, 0.54, 0.55, 2.0):
            self.assertFalse(bt.beats(1.0 + diff, 1.0, 0.54))

    def test_zero_margin_needs_a_strictly_lower_mae(self):
        self.assertFalse(bt.beats(2.0, 2.0, 0.0))
        self.assertTrue(bt.beats(2.0, 2.0000001, 0.0))
        self.assertFalse(bt.beats(2.0000001, 2.0, 0.0))

    def test_an_empty_cell_cannot_beat_or_be_beaten(self):
        self.assertFalse(bt.beats(None, 5.0, 0.0))
        self.assertFalse(bt.beats(1.0, None, 0.0))

    def test_the_margins_are_0_54_for_temperature_and_zero_for_the_secondary_features(self):
        self.assertEqual(bt.tie_margin(TEMP), 0.54)
        self.assertEqual(bt.tie_margin(CPU), 0.0)
        self.assertEqual(bt.tie_margin(MEM), 0.0)

    def test_a_method_that_is_lower_everywhere_by_more_than_the_margin_wins(self):
        # window mean 1.0 vs hold-last 3.0 vs predictor 5.0 in both halves and overall: it beats both, hold-last beats predictor
        cmp = bt.compare_methods(maes((3.0, 3.0, 3.0), (1.0, 1.0, 1.0), (5.0, 5.0, 5.0)), 0.54)
        self.assertEqual(cmp["winner"], "window_mean")
        self.assertTrue(cmp["pairwise"]["window_mean>hold_last"]["beats"])
        self.assertTrue(cmp["pairwise"]["hold_last>predictor"]["beats"])
        self.assertFalse(cmp["pairwise"]["predictor>window_mean"]["beats"])

    def test_beats_fails_when_one_half_disagrees(self):
        # window mean: first half 1.0 vs 3.0 (lower), second half 3.5 vs 3.0 (HIGHER), overall 2.0 vs 3.0 (lower)
        cmp = bt.compare_methods(maes((3.0, 3.0, 3.0), (1.0, 3.5, 2.0), (9.0, 9.0, 9.0)), 0.54)
        flags = cmp["pairwise"]["window_mean>hold_last"]
        self.assertEqual((flags["first_half"], flags["second_half"], flags["all"], flags["beats"]), (True, False, True, False))
        self.assertIsNone(cmp["winner"])

    def test_beats_fails_when_the_overall_view_disagrees(self):
        # lower in both halves (1.0 vs 3.0) but not overall (3.0 vs 3.0)
        cmp = bt.compare_methods(maes((3.0, 3.0, 3.0), (1.0, 1.0, 3.0), (9.0, 9.0, 9.0)), 0.54)
        flags = cmp["pairwise"]["window_mean>hold_last"]
        self.assertEqual((flags["first_half"], flags["second_half"], flags["all"], flags["beats"]), (True, True, False, False))

    def test_a_winner_must_beat_both_others(self):
        # hold-last 1.0 beats window mean 2.0 everywhere but is only 0.3 below the predictor 1.3: a tie at margin 0.54
        table = maes((1.0, 1.0, 1.0), (2.0, 2.0, 2.0), (1.3, 1.3, 1.3))
        cmp = bt.compare_methods(table, 0.54)
        self.assertTrue(cmp["pairwise"]["hold_last>window_mean"]["beats"])
        self.assertFalse(cmp["pairwise"]["hold_last>predictor"]["beats"])
        self.assertIsNone(cmp["winner"])
        # with no tie margin the same numbers do give hold-last as the winner
        self.assertEqual(bt.compare_methods(table, 0.0)["winner"], "hold_last")

    def test_a_difference_of_0_5_in_one_half_is_a_tie_there_and_blocks_the_win(self):
        cmp = bt.compare_methods(maes((3.0, 3.0, 3.0), (2.5, 2.5, 2.0), (9.0, 9.0, 9.0)), 0.54)
        self.assertIsNone(cmp["winner"])
        self.assertFalse(cmp["pairwise"]["window_mean>hold_last"]["first_half"])
        self.assertTrue(cmp["pairwise"]["window_mean>hold_last"]["all"])

    def test_equal_maes_give_no_clear_winner(self):
        self.assertIsNone(bt.compare_methods(maes((0.0,) * 3, (0.0,) * 3, (0.0,) * 3), 0.0)["winner"])

    def test_a_method_with_an_empty_cell_cannot_win(self):
        cmp = bt.compare_methods(maes((3.0, 3.0, 3.0), (1.0, None, 1.0), (9.0, 9.0, 9.0)), 0.54)
        self.assertIsNone(cmp["winner"])


# --------------------------------------------------------------------------
# The receiver log
# --------------------------------------------------------------------------
class ReceiverLog(TmpCase):
    def load(self, records: List[Any]):
        return bt.load_run(self.receiver(records))

    def test_start_and_probe_records_are_ignored_and_counted(self):
        run = self.load([{"type": "start", "protocol": 1}, sample(0), {"type": "probe_served", "t1": 1, "t2": 2, "t3": 3},
                         sample(1), {"type": "probe_served", "t1": 4, "t2": 5, "t3": 6}, sample(2)])
        self.assertEqual(run.sample_count, 3)
        self.assertEqual(run.ignored, {"start": 1, "probe_served": 2})

    def test_session_seq_count_and_span_are_read(self):
        run = self.load([sample(k) for k in range(12)])
        self.assertEqual((run.session_id, run.sample_count, run.seq_first, run.seq_last), (SID, 12, 0, 11))
        self.assertEqual((run.sent_first_ms, run.sent_last_ms), (T0 + 40, T0 + 3000 * 11 + 40))
        self.assertEqual(run.status_counts, {"applied": 12})

    def test_two_sessions_are_refused(self):
        with self.assertRaisesRegex(bt.InputError, "session"):
            self.load([sample(0), sample(1, sid="other-session")])

    def test_a_missing_seq_is_refused(self):
        with self.assertRaisesRegex(bt.InputError, "not contiguous"):
            self.load([sample(0), sample(1), sample(2), sample(4)])

    def test_a_repeated_seq_is_refused(self):
        with self.assertRaisesRegex(bt.InputError, "repeated"):
            self.load([sample(0), sample(1), sample(1), sample(2)])

    def test_every_status_is_kept_and_counted(self):
        run = self.load([sample(0), sample(1, status="stale"), sample(2)])
        self.assertEqual(run.status_counts, {"applied": 2, "stale": 1})
        self.assertEqual(len(run.series[TEMP]), 3)

    def test_the_time_axis_is_measured_at_ms_not_sent_or_received(self):
        recs = [sample(k, sent=T0 + 3000 * k + 40 + 100 * (k % 3), received=T0 + 3000 * k + 9_000_000 + 1000 * (k % 5))
                for k in range(12)]
        run = self.load(recs)
        for name in (TEMP, CPU, MEM):
            self.assertEqual([r.t_ms for r in run.series[name]], [T0 + 3000 * k for k in range(12)], name)

    def test_a_reading_has_its_own_measured_time(self):
        rec = sample(0)
        rec["measurements"][CPU]["measured_at_ms"] = T0 - 70
        self.assertEqual(self.load([rec]).series[CPU][0].t_ms, T0 - 70)

    def test_the_first_message_without_cpu_utilization_and_other_missing_values_are_excluded_and_counted(self):
        recs = [sample(0, omit=(CPU,)), sample(1), sample(2), sample(3, temp=None), sample(4, temp="hot"), sample(5)]
        run = self.load(recs)
        self.assertEqual(run.absent[CPU], [0])
        self.assertEqual(run.unusable[TEMP], [3, 4])
        self.assertEqual((run.absent[TEMP], run.unusable[CPU], run.absent[MEM], run.unusable[MEM]), ([], [], [], []))
        self.assertEqual([r.t_ms for r in run.series[TEMP]], [T0 + 3000 * k for k in (0, 1, 2, 5)])
        self.assertEqual(len(run.series[CPU]), 5)

    def test_the_window_skips_a_missing_reading_and_uses_the_last_10_real_ones(self):
        # cpu_utilization = seq, absent at seq 0 and 5. Real readings: seq 1,2,3,4,6,...,13 (12 of them).
        # First origin = 10th real reading = seq 11: window seq 1,2,3,4,6,7,8,9,10,11 (sum 61): hold 11, mean 6.1.
        # Targets seq 12 and 13: hold errors 1 and 2; mean errors 5.9 and 6.9.
        recs = [sample(k, cpu=float(k), omit=(CPU,) if k in (0, 5) else ()) for k in range(14)]
        run = self.load(recs)
        self.assertEqual(len(run.series[CPU]), 12)
        score = bt.score_series(run.series[CPU], CPU)
        self.assertEqual(score.origins_ms, [T0 + 3000 * k for k in (11, 12, 13)])
        first = [p for p in score.pairs if p.origin_ms == T0 + 3000 * 11]
        self.assertEqual([p.hold_last for p in first], [1.0, 2.0])
        self.assertAlmostEqual(first[0].window_mean, 5.9, places=12)
        self.assertAlmostEqual(first[1].window_mean, 6.9, places=12)

    def test_cpu_utilization_has_one_origin_fewer_when_the_first_message_lacks_it(self):
        # 11 messages, cpu_utilization absent at seq 0: 10 real readings, one origin, no pair; temperature has 11 readings.
        run = self.load([sample(k, omit=(CPU,) if k == 0 else ()) for k in range(11)])
        self.assertEqual(bt.score_series(run.series[CPU], CPU).origins_ms, [T0 + 3000 * 10])
        self.assertEqual(len(bt.score_series(run.series[TEMP], TEMP).origins_ms), 2)

    def test_gaps_above_5_s_are_listed_and_5_s_exactly_is_not(self):
        sent = [0, 3000, 6000, 12000, 17000, 22001]       # gaps 3000, 3000, 6000, 5000, 5001
        recs = [sample(k, measured=T0 + s - 40, sent=T0 + s) for k, s in enumerate(sent)]
        self.assertEqual(self.load(recs).gaps, [(2, 3, 6000), (4, 5, 5001)])

    def test_a_run_without_a_gap_lists_none(self):
        self.assertEqual(self.load([sample(k) for k in range(5)]).gaps, [])

    def test_reading_times_that_do_not_increase_are_refused(self):
        recs = [sample(0), sample(1, measured=T0), sample(2)]
        with self.assertRaisesRegex(bt.InputError, "strictly increasing"):
            self.load(recs)

    def test_a_sent_time_that_goes_backwards_is_refused(self):
        recs = [sample(0), sample(1, sent=T0 + 10), sample(2)]
        with self.assertRaisesRegex(bt.InputError, "sent_at_ms"):
            self.load(recs)

    def test_a_line_that_is_not_json_is_an_error_naming_the_line(self):
        with self.assertRaisesRegex(bt.InputError, "line 2"):
            self.load([sample(0), "{not json", sample(1)])

    def test_a_log_without_samples_is_refused(self):
        with self.assertRaisesRegex(bt.InputError, "no sample"):
            self.load([{"type": "start", "protocol": 1}])


class SensorStep(unittest.TestCase):
    def test_median_gap_between_consecutive_distinct_sorted_values(self):
        # distinct sorted 40.0 40.5 41.5 42.0 -> gaps 0.5 1.0 0.5
        step = bt.sensor_step([40.0, 40.5, 41.5, 41.5, 42.0, 40.0])
        self.assertEqual(step, {"distinct": 4, "median_gap": 0.5, "min_gap": 0.5, "max_gap": 1.0})

    def test_a_constant_sensor_has_no_gap(self):
        self.assertEqual(bt.sensor_step([41.0, 41.0]), {"distinct": 1, "median_gap": None, "min_gap": None, "max_gap": None})


class HistoryWindow(unittest.TestCase):
    def test_read_by_regex_with_its_line_number(self):
        self.assertEqual(bt.read_history_window("a = 1\nHISTORY_WINDOW = 10  # comment\nb = 2\n"), (10, 2))

    def test_an_indented_or_commented_assignment_is_not_the_constant(self):
        with self.assertRaises(bt.InputError):
            bt.read_history_window("# HISTORY_WINDOW = 10\n    HISTORY_WINDOW = 7\n")

    def test_the_failure_detector_keeps_10_real_samples(self):
        value, line = bt.read_history_window(FAILURE_DETECTOR.read_text(encoding="utf-8"))
        self.assertEqual(value, 10)
        self.assertEqual(value, bt.WINDOW)
        self.assertGreaterEqual(line, 1)


# --------------------------------------------------------------------------
# The rules file, read from the file
# --------------------------------------------------------------------------
@unittest.skipUnless(RULES.is_file(), "the rules file is not in this checkout")
class RulesContract(unittest.TestCase):
    def setUp(self):
        self.text = RULES.read_text(encoding="utf-8")

    def test_constants_match_the_rules_text(self):
        for phrase in (
            "Headline feature: %s" % bt.HEADLINE,
            "Also reported, not headline: %s, %s" % (CPU, MEM),
            "cpu_frequency_khz is not scored",
            "the mean of the last %d real readings" % bt.WINDOW,
            "once %d real readings exist" % bt.WINDOW,
            "up to %d s ahead" % (bt.MAX_HORIZON_MS // 1000),
            "Horizon buckets (seconds ahead): %s" % ", ".join(bt.BUCKET_LABELS),
            "within %d s before or after a stimulus phase boundary" % (bt.BOUNDARY_WINDOW_MS // 1000),
            "start of phase %s" % bt.HALF_PHASE,
            "about %s C for temperature" % bt.tie_margin(bt.HEADLINE),
            "a gap over %d s between messages" % (bt.GAP_PROBLEM_MS // 1000),
            "twin/predictor.py, unmodified",
        ):
            self.assertIn(phrase, self.text)

    def test_features_and_methods_are_the_rules_ones(self):
        self.assertEqual(bt.FEATURES, (TEMP, CPU, MEM))
        self.assertEqual(bt.HEADLINE, TEMP)
        self.assertNotIn("cpu_frequency_khz", bt.FEATURES)
        self.assertEqual(bt.METHODS, ("hold_last", "window_mean", "predictor"))
        self.assertEqual(bt.VIEWS, ("all_origins", "transition_origins"))


# --------------------------------------------------------------------------
# Read-only by construction
# --------------------------------------------------------------------------
class ReadOnlyByConstruction(unittest.TestCase):
    ALLOWED = {"__future__", "argparse", "bisect", "collections", "datetime", "hashlib", "json", "math", "pathlib", "re",
               "statistics", "sys", "typing"}

    def setUp(self):
        self.tree = ast.parse(TOOL_PATH.read_text(encoding="utf-8"))

    def test_only_the_standard_library_and_twin_predictor_are_imported(self):
        twin = []
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom):
                names = [node.module or ""]
                if node.module == "twin":
                    twin += [a.name for a in node.names]
            else:
                continue
            for name in names:
                self.assertTrue(name.split(".")[0] in self.ALLOWED | {"twin"}, "import of %s" % name)
        self.assertEqual(twin, ["predictor"], "the only repo module imported is twin.predictor")

    def test_every_file_is_opened_for_reading_or_exclusively_and_nothing_else_writes(self):
        for node in ast.walk(self.tree):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            name = func.id if isinstance(func, ast.Name) else func.attr if isinstance(func, ast.Attribute) else ""
            self.assertNotIn(name, {"write_text", "write_bytes", "unlink", "rename", "replace", "remove", "rmtree", "touch",
                                    "mkdir", "makedirs", "chmod", "system", "Popen", "run", "urlopen", "connect"}, name)
            if name == "open":
                mode = node.args[1] if len(node.args) > 1 else next((k.value for k in node.keywords if k.arg == "mode"), None)
                if mode is not None:
                    self.assertIsInstance(mode, ast.Constant)
                    self.assertIn(mode.value, {"r", "rb", "x"}, "open() with mode %r" % mode.value)


class ExclusiveWrite(TmpCase):
    def test_open_new_refuses_to_overwrite_an_existing_file(self):
        path = self.tmp / "out.json"
        path.write_text("keep", encoding="utf-8")
        with self.assertRaises(FileExistsError):
            bt.open_new(path)
        self.assertEqual(path.read_text(encoding="utf-8"), "keep")

    def test_open_new_creates_a_new_file(self):
        path = self.tmp / "new.json"
        with bt.open_new(path) as handle:
            handle.write("{}")
        self.assertEqual(path.read_text(encoding="utf-8"), "{}")

    def test_the_command_line_refuses_an_existing_output_and_leaves_it_untouched(self):
        rec = self.receiver([sample(k) for k in range(12)])
        out = self.tmp / "result.json"
        out.write_text("keep", encoding="utf-8")
        code, stdout, stderr = run_cli("--receiver", str(rec), "--out-json", str(out))
        self.assertEqual(code, 2)
        self.assertIn("ERROR", stderr)
        self.assertEqual(out.read_text(encoding="utf-8"), "keep")

    def test_the_command_line_never_writes_under_a_pi_runs_directory(self):
        rec = self.receiver([sample(k) for k in range(12)])
        runs = self.tmp / "_pi_runs"
        runs.mkdir()
        code, stdout, stderr = run_cli("--receiver", str(rec), "--out-json", str(runs / "result.json"))
        self.assertEqual(code, 2)
        self.assertEqual(list(runs.iterdir()), [])

    def test_a_missing_input_is_an_error_not_a_crash(self):
        code, stdout, stderr = run_cli("--receiver", str(self.tmp / "nothing.jsonl"))
        self.assertEqual(code, 2)
        self.assertIn("ERROR", stderr)


# --------------------------------------------------------------------------
# End to end on a ramp whose every number is known in closed form
# --------------------------------------------------------------------------
class EndToEndRamp(unittest.TestCase):
    """40 messages 3 s apart. cpu_temperature_c = 40.0 + 0.6 * k, cpu_utilization 10.0 (absent in message 0),
    memory_utilization 20.0. Stimulus phases (ms after T0): idle_start 0-3000 and cpu25_r2 60000-66000, so the
    boundaries are 0, 3000, 60000 and 66000, and the half split is at 60000 = the time of message 20.

    Temperature, bucket 0-15 (m = 1..4 readings ahead, horizons 3..12 s). A pair m readings ahead has hold-last error
    0.6 m and window-mean error 0.6 m + 2.7 (the window mean of the last 10 is the origin value minus 0.6 * 4.5).
    Origins are messages 9..39. Origins 9..35 have 4 later readings; 36, 37, 38 have 3, 2, 1; 39 has none.
      first half = origins 9..19 (11 of them), second half = origins 20..39
      transition view = origins 9..32 (message 32 is exactly 30 s from the boundary 66000; 33 is 33 s)
    """

    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="backtest_pi_e2e_"))
        recs: List[Any] = [{"type": "start", "protocol": 1, "started_at_ms": T0 - 5000, "thing_id": "x:y", "dry_run": True}]
        for k in range(40):
            recs.append(sample(k, temp=40.0 + 0.6 * k, cpu=10.0, mem=20.0, omit=(CPU,) if k == 0 else ()))
            if k % 10 == 0:
                recs.append({"type": "probe_served", "t1": 1, "t2": 2, "t3": 3})
        cls.receiver = write_jsonl(cls.tmp / "receiver.jsonl", recs)
        phases = [("idle_start", T0, T0 + 3000), ("cpu25_r2", T0 + 60_000, T0 + 66_000)]
        cls.stimulus = write_jsonl(cls.tmp / "stimulus.jsonl", stimulus_records(phases))
        cls.out = cls.tmp / "result.json"
        cls.code, cls.stdout, cls.stderr = run_cli("--receiver", str(cls.receiver), "--stimulus", str(cls.stimulus),
                                                   "--out-json", str(cls.out), "--label", "ramp")
        cls.report = json.loads(cls.out.read_text(encoding="utf-8")) if cls.out.exists() else {}

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, True)

    def cell(self, feature, view, half, method, bucket="0-15"):
        return self.report["results"][feature]["cells"][view][half][bucket][method]

    def test_it_ran_and_wrote_one_file(self):
        self.assertEqual((self.code, self.stderr), (0, ""))
        self.assertEqual(sorted(p.name for p in self.tmp.iterdir()), ["receiver.jsonl", "result.json", "stimulus.jsonl"])

    def test_data_facts(self):
        data = self.report["data"]
        self.assertEqual((data["session_id"], data["sample_count"], data["seq_first"], data["seq_last"]), (SID, 40, 0, 39))
        self.assertIs(data["seq_contiguous"], True)
        self.assertEqual(data["excluded"][CPU]["absent_seqs"], [0])
        self.assertEqual(data["excluded"][TEMP]["absent_seqs"], [])
        self.assertEqual(data["gaps_over_5s"], [])
        self.assertEqual(data["features"][CPU]["readings"], 39)
        self.assertEqual(data["features"][TEMP]["readings"], 40)
        self.assertEqual(data["ignored_records"], {"probe_served": 4, "start": 1})

    def test_origin_counts(self):
        # temperature: origins 9..39 = 31; first half 9..19 = 11; transition view 9..32 = 24 (first 11, second 13)
        self.assertEqual(self.report["results"][TEMP]["origins"],
                         {"all_origins": {"first_half": 11, "second_half": 20, "all": 31},
                          "transition_origins": {"first_half": 11, "second_half": 13, "all": 24}})
        # cpu_utilization lacks message 0: origins are messages 10..39 = 30; first half 10..19 = 10; transition 10..32 = 23
        self.assertEqual(self.report["results"][CPU]["origins"],
                         {"all_origins": {"first_half": 10, "second_half": 20, "all": 30},
                          "transition_origins": {"first_half": 10, "second_half": 13, "all": 23}})

    def test_hold_last_bucket_0_numbers_by_hand(self):
        # all origins: first half 11*4 = 44 pairs, sum 11*6.0 = 66 (MAE 1.5); second half 16*4 + 3+2+1 = 70 pairs, sum 16*6.0
        # + 3.6 + 1.8 + 0.6 = 102 (MAE 102/70); all 114 pairs, sum 168 (MAE 168/114)
        for half, n, total in (("first_half", 44, 66.0), ("second_half", 70, 102.0), ("all", 114, 168.0)):
            c = self.cell(TEMP, "all_origins", half, "hold_last")
            self.assertEqual(c["n"], n, half)
            self.assertAlmostEqual(c["mae"], total / n, places=9, msg=half)
        # transition view: 11*4 = 44 (66), 13*4 = 52 (78), 96 (144): MAE 1.5 everywhere
        for half, n in (("first_half", 44), ("second_half", 52), ("all", 96)):
            c = self.cell(TEMP, "transition_origins", half, "hold_last")
            self.assertEqual(c["n"], n, half)
            self.assertAlmostEqual(c["mae"], 1.5, places=9, msg=half)

    def test_window_mean_bucket_0_numbers_by_hand(self):
        # per complete origin 6.0 + 4 * 2.7 = 16.8; partial origins 11.7, 7.2, 3.3 (sum 22.2)
        for half, n, total in (("first_half", 44, 184.8), ("second_half", 70, 291.0), ("all", 114, 475.8)):
            c = self.cell(TEMP, "all_origins", half, "window_mean")
            self.assertEqual(c["n"], n, half)
            self.assertAlmostEqual(c["mae"], total / n, places=9, msg=half)
        c = self.cell(TEMP, "transition_origins", "all", "window_mean")
        self.assertEqual(c["n"], 96)
        self.assertAlmostEqual(c["mae"], 4.2, places=9)

    def test_the_real_predictor_is_exact_on_a_line_inside_its_cap(self):
        for view in ("all_origins", "transition_origins"):
            for half in ("first_half", "second_half", "all"):
                c = self.cell(TEMP, view, half, "predictor")
                self.assertEqual(c["n"], self.cell(TEMP, view, half, "hold_last")["n"])
                self.assertLess(c["mae"], 1e-6, (view, half))

    def test_the_winner_of_bucket_0_is_the_predictor_and_the_comparison_says_why(self):
        for view in ("all_origins", "transition_origins"):
            comparison = self.report["results"][TEMP]["comparison"][view]["0-15"]
            self.assertEqual(comparison["winner"], "predictor", view)
            self.assertTrue(comparison["pairwise"]["hold_last>window_mean"]["beats"])
            self.assertFalse(comparison["pairwise"]["window_mean>hold_last"]["beats"])

    def test_secondary_features_cover_their_own_origins(self):
        # cpu_utilization: complete origins are messages 10..35 (26 of them): 26*4 + 6 = 110; first half 10*4 = 40;
        # second half 16*4 + 6 = 70; transition view 23 origins: 92 (first 40, second 13*4 = 52)
        for half, n in (("first_half", 40), ("second_half", 70), ("all", 110)):
            self.assertEqual(self.cell(CPU, "all_origins", half, "hold_last")["n"], n, half)
        self.assertEqual(self.cell(CPU, "transition_origins", "all", "hold_last")["n"], 92)
        # memory_utilization has all 40 readings, so it has the same counts as the temperature
        self.assertEqual(self.cell(MEM, "all_origins", "all", "hold_last")["n"], 114)
        # constant series: every error is exactly 0
        for feature in (CPU, MEM):
            for method in bt.METHODS:
                self.assertEqual(self.cell(feature, "all_origins", "all", method)["mae"], 0.0, (feature, method))

    def test_constant_features_have_no_clear_winner_and_the_margin_is_zero(self):
        for feature in (CPU, MEM):
            self.assertEqual(self.report["results"][feature]["tie_margin"], 0.0)
            for bucket in bt.BUCKET_LABELS:
                self.assertIsNone(self.report["results"][feature]["comparison"]["all_origins"][bucket]["winner"])
        self.assertEqual(self.report["results"][TEMP]["tie_margin"], 0.54)

    def test_predictor_behaviour_is_reported_as_a_result(self):
        log = self.report["results"][TEMP]["predictor_log"]
        self.assertGreater(log["calls"], 0)
        self.assertEqual((log["exceptions"], log["missing"], log["nonfinite"], log["node_id_mismatch"]), (0, 0, 0, 0))
        self.assertEqual(log["key_sets"], {TEMP: log["calls"]})
        self.assertEqual(self.report["predictor"]["clamp_keys"], ["conns", "cpu", "latency", "mem"])
        self.assertEqual(self.report["predictor"]["pi_features_with_a_clamp"], [])

    def test_the_text_output_carries_the_labels_the_rules_and_the_brief_ask_for(self):
        out = self.stdout
        for phrase in ("tie margin 0.54", "secondary; no tie rule defined", "no clear winner", "winner: predictor",
                       "overlapping windows are not independent, so n is not a sample size for any confidence claim",
                       "measured_at_ms", "HEADLINE"):
            self.assertIn(phrase, out)
        self.assertNotIn("cpu_frequency_khz", out.split("## Results")[1])

    def test_inputs_are_recorded_with_names_and_hashes_but_no_directory(self):
        recorded = self.report["inputs"]["receiver"]
        self.assertEqual(recorded["name"], "receiver.jsonl")
        self.assertEqual(len(recorded["sha256"]), 64)
        self.assertNotIn(str(self.tmp), json.dumps(self.report))

    def test_without_a_stimulus_log_halves_and_the_transition_view_are_not_available(self):
        out = self.tmp / "no_stimulus.json"
        code, stdout, stderr = run_cli("--receiver", str(self.receiver), "--out-json", str(out))
        self.assertEqual((code, stderr), (0, ""))
        report = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(list(report["results"][TEMP]["cells"]), ["all_origins"])
        self.assertEqual(list(report["results"][TEMP]["cells"]["all_origins"]), ["all"])
        self.assertNotIn("comparison", report["results"][TEMP])
        self.assertIsNone(report["stimulus"])
        self.assertIn("not available", stdout)
        self.assertNotIn("winner:", stdout)


if __name__ == "__main__":
    unittest.main()
