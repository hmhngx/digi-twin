"""Tests of scripts/score_pi_apps_session.py, the OFFLINE scorer of the application-level Pi session
(rules: notes/PI_APPS_SESSION_RULES_2026-11-08.md, cited as "rules section N").

Every input here is a FIXTURE built in this file: a synthetic session from a known first-order thermal model, written as
the two logs the tool reads (a receiver-style log and a run_apps-style log). No file of notes/_pi_runs/ is opened. Expected
values are worked out by hand (HAND), from the closed form of the generating model (MODEL), or by an independent
re-computation written in this file with plain loops and no code of the tool (INDEP). The tests check the tool against the
rules text; they say nothing about the Pi.
"""
from __future__ import annotations

import ast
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
from typing import Any, Dict, List, Optional, Sequence, Tuple

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "score_pi_apps_session.py"
FIT_TOOL = ROOT / "scripts" / "fit_pi_thermal_formula.py"
FROZEN_JSON = ROOT / "notes" / "PI_MODEL_V0_FROZEN_2026-11-08.json"
RULES = ROOT / "notes" / "PI_APPS_SESSION_RULES_2026-11-08.md"
SCHEDULE = ROOT / "pi" / "apps_schedule_2026-11-08.json"


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


S = _load(SCRIPT, "score_pi_apps_session_under_test")
FIT = S.fit
HORIZONS = (15, 30, 60, 120, 240, 300)
STEP_MS = 3000
T0 = 1_800_000_000_000          # divisible by 3000: the baseline starts on the reading grid
FROZEN = json.loads(FROZEN_JSON.read_text(encoding="utf-8"))
V0 = (FROZEN["a"], FROZEN["b"], FROZEN["tau_s"])

# ----------------------------------------------------------------------------------------------------------------------
# Writers for the two logs
# ----------------------------------------------------------------------------------------------------------------------


def write_jsonl(path: Path, records: Sequence[Dict[str, Any]], extra_lines: Sequence[str] = ()) -> Path:
    with open(path, "w", encoding="utf-8") as fh:
        for r in records:
            fh.write(json.dumps(r, separators=(",", ":")) + "\n")
        for line in extra_lines:
            fh.write(line + "\n")
    return path


def sample_record(seq: int, t_ms: int, temp: Optional[float], cpu: Optional[float], mem: Optional[float], ditto: str = "ok",
                  session: str = "sess1", missed: int = 0, mem_dt: int = 0, cpu_dt: int = 0) -> Dict[str, Any]:
    meas: Dict[str, Any] = {}
    if mem is not None:
        meas["memory_utilization"] = {"value": mem, "measured_at_ms": t_ms + mem_dt}
    if temp is not None:
        meas["cpu_temperature_c"] = {"value": temp, "measured_at_ms": t_ms}
    if cpu is not None:
        meas["cpu_utilization"] = {"value": cpu, "measured_at_ms": t_ms + cpu_dt, "window_ms": 3004}
    return {"type": "sample", "session_id": session, "seq": seq, "status": "applied", "missed": missed, "sent_at_ms": t_ms + 1,
            "received_at_ms": t_ms + 30, "patched_at_ms": t_ms + 60, "ditto": ditto, "ntp_synchronized": True,
            "measurements": meas, "rejected_features": [], "probes": []}


def phase_records(i: int, name: str, kind: str, apps: List[str], start: int, stop: int, end_t: int, started: List[str],
                  skipped: List[str], status: str = "completed", duration_s: Optional[float] = None) -> List[Dict[str, Any]]:
    out = [{"type": "phase_start", "index": i, "name": name, "kind": kind, "level": len(apps),
            "duration_s": duration_s if duration_s is not None else (stop - start) / 1000.0, "apps": list(apps),
            "t_epoch_ms": start, "t_mono_ns": start * 1000}]
    return out


def phase_end_record(i: int, name: str, kind: str, apps: List[str], stop: int, end_t: int, started: List[str],
                     skipped: List[str], status: str = "completed") -> Dict[str, Any]:
    return {"type": "phase_end", "index": i, "name": name, "kind": kind, "level": len(apps), "status": status, "apps": list(apps),
            "apps_started": list(started), "apps_skipped": list(skipped), "wall_s": 1.0, "stop_requested_t_epoch_ms": stop,
            "stop_requested_t_mono_ns": stop * 1000, "t_epoch_ms": end_t, "t_mono_ns": end_t * 1000}


# ----------------------------------------------------------------------------------------------------------------------
# The synthetic session
# ----------------------------------------------------------------------------------------------------------------------
STD_PLAN = [
    ("idle_baseline", "idle", 120, []),
    ("A1_alone", "apps", 150, ["A1"]), ("rest_A1", "idle", 30, []),
    ("A2_alone", "apps", 150, ["A2"]), ("rest_A2", "idle", 30, []),
    ("A3_alone", "apps", 150, ["A3"]), ("rest_A3", "idle", 30, []),
    ("A4_alone", "apps", 150, ["A4"]), ("rest_A4", "idle", 30, []),
    ("A1_A2", "apps", 150, ["A1", "A2"]),
    ("A1_A2_A3", "apps", 150, ["A1", "A2", "A3"]),
    ("A1_A2_A3_A4", "apps", 150, ["A1", "A2", "A3", "A4"]),
    ("rest_after_apps", "idle", 60, []),
    ("full_load", "apps", 150, ["burn4"]),
    ("final_rest", "idle", 90, []),
]
EFFECTS = {"A1": (10.0, 1.0), "A2": (15.0, 6.0), "A3": (20.0, 2.5), "A4": (5.0, 12.0), "burn4": (96.0, 0.5)}


class World:
    """Synthetic session. Readings every 3 s on an exact grid; the load is held between readings; the temperature follows
    the exact first-order solution of the generating model (truth = (a, b, tau)) with the load held forward from each
    reading, so a model with the same (a, b, tau) predicts it exactly (MODEL)."""

    def __init__(self, tmp: Path, plan=None, truth: Tuple[float, float, float] = (48.0, 0.12, 45.0), base_cpu: float = 2.0,
                 base_mem: float = 20.0, skip=(), early=None, guard=None, t_init: float = 45.0, pre_ms: int = 21_000,
                 post_ms: int = 15_000, apps_sha: str = "a" * 64, schedule_sha: str = "b" * 64, ditto_bad=(), garbage=()) -> None:
        self.plan = list(STD_PLAN if plan is None else plan)
        self.truth = truth
        self.skip = set(skip)
        self.early = dict(early or {})
        self.guard = guard
        phases: List[Dict[str, Any]] = []
        cursor = T0
        tripped = False
        for i, (name, kind, dur, apps) in enumerate(self.plan):
            start = cursor
            stop = start + dur * 1000
            status = "completed"
            if guard is not None and guard[0] == name:
                stop = start + guard[1] * 1000
                status = "interrupted"
                tripped = True
            started = [a for a in apps if (name, a) not in self.skip]
            skipped = [a for a in apps if (name, a) in self.skip]
            phases.append({"i": i, "name": name, "kind": kind, "apps": apps, "start": start, "stop": stop, "end_t": stop + 700,
                           "started": started, "skipped": skipped, "status": status, "dur": dur})
            cursor = stop + 1000
            if tripped:
                break
        self.phases = phases
        self.session_end = phases[-1]["end_t"] + 200
        t_first = T0 - pre_ms
        t_last = self.session_end + post_ms
        n = (t_last - t_first) // STEP_MS + 1
        self.t = [t_first + STEP_MS * k for k in range(n)]
        self.cpu: List[float] = []
        self.mem: List[float] = []
        for k, t in enumerate(self.t):
            running = self.running_at(t)
            self.cpu.append(base_cpu + sum(EFFECTS[a][0] for a in running) + ((k * 7) % 5 - 2) * 0.25)
            self.mem.append(base_mem + sum(EFFECTS[a][1] for a in running) + ((k * 3) % 7 - 3) * 0.1)
        a, b, tau = truth
        self.temp = [t_init]
        for k in range(n - 1):
            tss = a + b * self.cpu[k]
            self.temp.append(tss + (self.temp[k] - tss) * math.exp(-(STEP_MS / 1000.0) / tau))
        self.apps_sha, self.schedule_sha = apps_sha, schedule_sha
        self.ditto_bad = set(ditto_bad)
        self.garbage = list(garbage)

    def running_at(self, t: int) -> List[str]:
        out: List[str] = []
        for ph in self.phases:
            if ph["start"] <= t <= ph["stop"]:
                for app in ph["started"]:
                    exit_s = self.early.get((ph["name"], app))
                    if exit_s is None or t < ph["start"] + exit_s * 1000:
                        out.append(app)
        return out

    # -- files ------------------------------------------------------------------------------------------------------
    def write_receiver(self, path: Path) -> Path:
        recs: List[Dict[str, Any]] = [{"type": "start", "started_at_ms": self.t[0] - 5000, "protocol": 1, "thing_id": "pi_0", "dry_run": False}]
        for k, t in enumerate(self.t):
            ditto = "failed" if k in self.ditto_bad else "ok"
            recs.append(sample_record(k, t, self.temp[k], None if k == 0 else self.cpu[k], self.mem[k], ditto))
        return write_jsonl(path, recs, self.garbage)

    def write_runlog(self, path: Path) -> Path:
        recs: List[Dict[str, Any]] = [{"type": "start", "format": 1, "order": [p[0] for p in self.plan], "apps_defined": {},
                                       "total_s": sum(p[2] for p in self.plan), "n_cpus": 4, "reserve_mib": 200, "max_temp_c": 80.0,
                                       "temp_c_at_start": self.temp[0], "mem_available_kib_at_start": 600000,
                                       "apps_sha256": self.apps_sha, "schedule_sha256": self.schedule_sha,
                                       "t_epoch_ms": T0 - 500, "t_mono_ns": 1}]
        for ph in self.phases:
            recs += phase_records(ph["i"], ph["name"], ph["kind"], ph["apps"], ph["start"], ph["stop"], ph["end_t"], ph["started"], ph["skipped"], ph["status"], ph["dur"])
            for app in ph["started"]:
                recs.append({"type": "app_start", "phase": ph["name"], "index": ph["i"], "name": app, "pid": 1000 + ph["i"], "t_epoch_ms": ph["start"] + 20})
            for app in ph["skipped"]:
                recs.append({"type": "app_skipped", "phase": ph["name"], "index": ph["i"], "name": app, "reason": "low_memory",
                             "detail": "MemAvailable is low", "mem_available_kib": 1000, "reserve_mib": 200, "t_epoch_ms": ph["start"] + 10})
            for app in ph["started"]:
                exit_s = self.early.get((ph["name"], app))
                if exit_s is not None:
                    recs.append({"type": "app_stop", "phase": ph["name"], "index": ph["i"], "name": app, "pid": 1000 + ph["i"], "returncode": 0,
                                 "stopped_by": "exited_early", "t_epoch_ms": ph["start"] + exit_s * 1000})
            if ph["status"] == "interrupted":
                recs.append({"type": "guard_stop", "phase": ph["name"], "index": ph["i"], "reading_c": 80.5, "max_temp_c": 80.0, "t_epoch_ms": ph["stop"] - 50})
            for app in ph["started"]:
                if (ph["name"], app) not in self.early:
                    recs.append({"type": "app_stop", "phase": ph["name"], "index": ph["i"], "name": app, "pid": 1000 + ph["i"], "returncode": -15,
                                 "stopped_by": "guard" if ph["status"] == "interrupted" else "duration", "t_epoch_ms": ph["end_t"] - 100})
            recs.append(phase_end_record(ph["i"], ph["name"], ph["kind"], ph["apps"], ph["stop"], ph["end_t"], ph["started"], ph["skipped"], ph["status"]))
        reason = "guard_stop" if self.guard is not None else "completed"
        recs.append({"type": "end", "reason": reason, "status": reason, "phases_completed": sum(1 for p in self.phases if p["status"] == "completed"),
                     "t_epoch_ms": self.session_end, "t_mono_ns": self.session_end * 1000})
        return write_jsonl(path, recs)

    # -- INDEP: plain-loop expectations -----------------------------------------------------------------------------
    def phase(self, name: str) -> Dict[str, Any]:
        return next(p for p in self.phases if p["name"] == name)

    def values(self, which: str, lo: int, hi: int) -> List[float]:
        arr = self.cpu if which == "cpu" else self.mem if which == "mem" else self.temp
        first = 1 if which == "cpu" else 0     # the first sample carries no cpu_utilization
        return [arr[k] for k in range(first, len(self.t)) if lo <= self.t[k] <= hi]

    def footprint(self, phase_name: str) -> Dict[str, Any]:
        base, ph = self.phase("idle_baseline"), self.phase(phase_name)
        out: Dict[str, Any] = {}
        for which in ("cpu", "mem"):
            b = self.values(which, base["start"] + 60_000, base["stop"])
            a = self.values(which, ph["start"] + 60_000, ph["stop"])
            out[which + "_pp"] = sum(a) / len(a) - sum(b) / len(b)
            out[which + "_sd"] = math.sqrt(sum((x - sum(a) / len(a)) ** 2 for x in a) / (len(a) - 1))
            out[which + "_n"] = len(a)
        return out

    def scores(self, a: float, b: float, tau: float, lo: int, hi: int, above: Optional[float] = None) -> Dict[int, Dict[str, Any]]:
        res = {h: {"v0": [], "hl": []} for h in HORIZONS}
        n = len(self.t)
        for k in range(1, n):                     # origin 0 has no cpu reading
            if not (lo <= self.t[k] <= hi):
                continue
            for h in HORIZONS:
                j = k + h // 3
                if j >= n or self.t[j] > hi:
                    continue
                if above is not None and not self.temp[j] > above:
                    continue
                temp = self.temp[k]
                for m in range(k, j):
                    tss = a + b * self.cpu[m]
                    temp = tss + (temp - tss) * math.exp(-3.0 / tau)
                res[h]["v0"].append(temp - self.temp[j])
                res[h]["hl"].append(self.temp[k] - self.temp[j])
        out: Dict[int, Dict[str, Any]] = {}
        for h, d in res.items():
            n_h = len(d["v0"])
            out[h] = {"n": n_h,
                      "mae_v0": sum(abs(e) for e in d["v0"]) / n_h if n_h else None, "bias_v0": sum(d["v0"]) / n_h if n_h else None,
                      "mae_hl": sum(abs(e) for e in d["hl"]) / n_h if n_h else None, "bias_hl": sum(d["hl"]) / n_h if n_h else None}
        return out


def run_main(argv: List[str], **kwargs: Any) -> Tuple[int, str]:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = S.main(argv, **kwargs)
    return code, buf.getvalue()


class TmpCase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)

    def cli(self, world: World, extra: Optional[List[str]] = None, name: str = "rep", model: Optional[Path] = None, **kwargs: Any):
        rx = world.write_receiver(self.tmp / ("rx_%s.jsonl" % name))
        rl = world.write_runlog(self.tmp / ("rl_%s.jsonl" % name))
        out = self.tmp / ("out_%s.json" % name)
        argv = ["--receiver", str(rx), "--runlog", str(rl), "--model", str(model or FROZEN_JSON), "--out", str(out)] + (extra or [])
        code, text = run_main(argv, **kwargs)
        rep = json.loads(out.read_text(encoding="utf-8")) if out.exists() else None
        return code, text, rep, out


# ----------------------------------------------------------------------------------------------------------------------
class ConstantsAgainstTheRules(unittest.TestCase):
    def test_constants(self) -> None:
        self.assertEqual(S.OFFSET_MS, 60_000)
        self.assertEqual(S.NEAREST_TOL_MS, 1500)
        self.assertEqual(S.MARGIN_C, 0.54)
        self.assertEqual(S.SENSOR_STEP_C, 0.538)
        self.assertEqual(S.E1_TARGET_ABOVE_C, 69.0)
        self.assertEqual(S.E3_ENVELOPE_MAX_C, 70.908)
        self.assertEqual(S.ROUND_PLACES, 9)
        self.assertEqual(tuple(S.HORIZONS_S), HORIZONS)
        self.assertEqual((S.BASELINE_PHASE, S.FULL_LOAD_PHASE, S.FINAL_REST_PHASE), ("idle_baseline", "full_load", "final_rest"))
        self.assertEqual((S.VERDICT_BETTER, S.VERDICT_NONE), ("better than hold-last", "no difference claimed"))

    def test_the_rules_note_states_the_same_numbers(self) -> None:
        text = RULES.read_text(encoding="utf-8")
        for needle in ("60 s after the start", "0.54", "0.538", "69.0 C", "70.908", "+/- 1.5 s", "idle_baseline", "stop_requested_t_epoch_ms",
                       "better than hold-last", "no difference claimed", "{15, 30, 60, 120, 240, 300}"):
            self.assertIn(needle, text, needle)
        # the six horizons of the rules text are the six of the tool
        self.assertIn("horizons h in {15, 30, 60, 120, 240, 300} s", text)

    def test_frozen_hashes_are_those_of_the_committed_files(self) -> None:
        self.assertEqual(S.sha256_file(FROZEN_JSON), S.FROZEN_MODEL_SHA256)
        self.assertEqual(S.sha256_file(FIT_TOOL), S.FIT_TOOL_SHA256)

    def test_the_freeze_note_does_not_record_the_json_hash(self) -> None:
        # Documents WHY the constant is derived: neither note holds the JSON's own sha256 (checked 2026-11-08).
        for note in (ROOT / "notes" / "PI_MODEL_V0_FREEZE_2026-11-08.md", RULES):
            self.assertNotIn(S.FROZEN_MODEL_SHA256[:8], note.read_text(encoding="utf-8"))

    def test_real_schedule_names_give_the_expected_roles(self) -> None:
        phases = json.loads(SCHEDULE.read_text(encoding="utf-8"))["phases"]
        roles = {}
        for i, p in enumerate(phases):
            rec = {"index": i, "name": p["name"], "kind": p["kind"], "apps": p["apps"], "duration_s": p["duration_s"], "t_epoch_ms": 1}
            roles[p["name"]] = S.PhaseRec(rec).role
        self.assertEqual(roles["idle_baseline"], "baseline")
        for n in ("A1_alone", "A2_alone", "A3_alone", "A4_alone"):
            self.assertEqual(roles[n], "single")
        for n in ("A1_A2", "A1_A2_A3", "A1_A2_A3_A4"):
            self.assertEqual(roles[n], "multi")
        self.assertEqual(roles["full_load"], "full_load")
        for n in ("rest_A1", "rest_A2", "rest_A3", "rest_A4", "rest_after_apps", "final_rest"):
            self.assertEqual(roles[n], "rest")

    def test_interpretations_are_listed_and_printed(self) -> None:
        self.assertGreaterEqual(len(S.INTERPRETATIONS), 10)
        for section, text in S.INTERPRETATIONS:
            self.assertIn(section, ("4", "5", "7"))
            self.assertTrue(text)


# ----------------------------------------------------------------------------------------------------------------------
class SeriesUnitTests(unittest.TestCase):
    def series(self, times: List[int]):
        return S.Series([FIT.Reading(t, float(i)) for i, t in enumerate(times)])

    def test_window_is_closed_at_both_ends(self) -> None:
        s = self.series([0, 1000, 2000, 3000, 4000])
        self.assertEqual([r.t_ms for r in s.window(1000, 3000)], [1000, 2000, 3000])
        self.assertEqual([r.t_ms for r in s.window(1001, 2999)], [2000])
        self.assertEqual(s.window(5000, 6000), [])

    def test_nearest_within_1500_inclusive_else_none(self) -> None:
        s = self.series([0, 11_500, 20_000])
        self.assertEqual(s.nearest(10_000)["t_ms"], 11_500)            # exactly 1500 away: kept
        self.assertIsNone(self.series([0, 11_501]).nearest(10_000))      # 1501 away: none
        self.assertEqual(self.series([8_500]).nearest(10_000)["t_ms"], 8_500)
        self.assertIsNone(self.series([8_499]).nearest(10_000))

    def test_nearest_tie_takes_the_earlier_reading(self) -> None:
        s = self.series([9_000, 11_000])
        self.assertEqual(s.nearest(10_000)["t_ms"], 9_000)
        self.assertEqual(s.nearest(10_000)["offset_ms"], -1000)

    def test_stats_values(self) -> None:
        self.assertEqual(S.stats([]), {"n": 0, "mean": None, "sd": None, "min": None, "max": None})
        one = S.stats([5.0])
        self.assertEqual((one["n"], one["mean"], one["sd"]), (1, 5.0, None))
        three = S.stats([1.0, 2.0, 4.0])           # HAND: mean 7/3; sample sd sqrt(((4/3)^2+(1/3)^2+(5/3)^2)/2) = sqrt(7/3)
        self.assertAlmostEqual(three["mean"], 7 / 3, places=12)
        self.assertAlmostEqual(three["sd"], math.sqrt(7 / 3), places=12)
        self.assertEqual((three["min"], three["max"]), (1.0, 4.0))


# ----------------------------------------------------------------------------------------------------------------------
class PairRuleTests(unittest.TestCase):
    """Rules section 5 through the adapter: horizons, +/-1.5 s inclusive, earlier on ties, both ends inside the span."""

    def build(self, temp_times: List[int], lo: int = -10**9, hi: int = 10**9, cpu_times: Optional[List[int]] = None):
        temp = S.Series([FIT.Reading(t, 50.0 + i) for i, t in enumerate(temp_times)])
        cpu = S.Series([FIT.Reading(t, 10.0) for t in (temp_times if cpu_times is None else cpu_times)])
        pairs, skipped = S.build_session_pairs(temp, cpu, lo, hi)
        return pairs, skipped

    def h15(self, pairs):
        return [(p.origin_ms, p.target_ms) for p in pairs if p.horizon_s == 15]

    def test_target_exactly_1500_ms_off_is_kept(self) -> None:
        pairs, _ = self.build([0, 16_500])
        self.assertEqual(self.h15(pairs), [(0, 16_500)])

    def test_target_1501_ms_off_is_skipped(self) -> None:
        pairs, skipped = self.build([0, 16_501])
        self.assertEqual(self.h15(pairs), [])
        self.assertGreaterEqual(skipped["no_target"], 1)

    def test_target_1500_ms_early_is_kept(self) -> None:
        pairs, _ = self.build([0, 13_500])
        self.assertEqual(self.h15(pairs), [(0, 13_500)])

    def test_tie_between_two_equally_near_readings_takes_the_earlier(self) -> None:
        pairs, _ = self.build([0, 14_000, 16_000])
        self.assertEqual(self.h15(pairs), [(0, 14_000)])

    def test_the_nearer_reading_wins_over_an_earlier_one(self) -> None:
        pairs, _ = self.build([0, 14_000, 15_400])
        self.assertEqual(self.h15(pairs), [(0, 15_400)])

    def test_actual_elapsed_time_is_used(self) -> None:
        pairs, _ = self.build([0, 16_200])
        self.assertAlmostEqual([p.dt_s for p in pairs if p.horizon_s == 15][0], 16.2, places=9)

    def test_target_outside_the_closed_span_is_dropped_and_inside_edge_kept(self) -> None:
        pairs, skipped = self.build([0, 15_000], lo=0, hi=14_999)
        self.assertEqual(self.h15(pairs), [])
        self.assertEqual(skipped["target_outside_fold"], 1)
        pairs, _ = self.build([0, 15_000], lo=0, hi=15_000)
        self.assertEqual(self.h15(pairs), [(0, 15_000)])

    def test_origin_before_the_span_is_not_an_origin_and_exactly_at_it_is(self) -> None:
        pairs, _ = self.build([-3000, 0, 12_000, 15_000], lo=0, hi=20_000)
        self.assertEqual(self.h15(pairs), [(0, 15_000)])
        pairs, _ = self.build([-3000, 0, 12_000, 15_000], lo=1, hi=20_000)
        self.assertEqual(self.h15(pairs), [])

    def test_origin_without_a_cpu_reading_gives_no_pair(self) -> None:
        pairs, skipped = self.build([0, 15_000], cpu_times=[5000])
        self.assertEqual(self.h15(pairs), [])
        self.assertGreaterEqual(skipped["no_load"], 1)

    def test_all_six_horizons_are_tried(self) -> None:
        times = [0] + [h * 1000 for h in HORIZONS]
        pairs, _ = self.build(times)
        self.assertEqual(sorted({p.horizon_s for p in pairs if p.origin_ms == 0}), list(HORIZONS))


# ----------------------------------------------------------------------------------------------------------------------
class VerdictAndMetricsTests(unittest.TestCase):
    def test_verdict_boundary(self) -> None:
        self.assertEqual(S.verdict_for_gap(0.54), "no difference claimed")
        self.assertEqual(S.verdict_for_gap(0.5400001), "better than hold-last")
        self.assertEqual(S.verdict_for_gap(0.5399999), "no difference claimed")
        self.assertEqual(S.verdict_for_gap(0.0), "no difference claimed")
        self.assertEqual(S.verdict_for_gap(-3.0), "no difference claimed")
        self.assertEqual(S.verdict_for_gap(None), "no difference claimed")
        self.assertEqual(S.verdict_for_gap(0.54 + 1e-12), "no difference claimed")     # float fuzz guard, see INTERPRETATIONS

    def _one_pair_scores(self, origin_temp: float):
        # A model with tau ~ 0 predicts a (b = 0): v0 error = |50 - target|; hold-last error = |origin - target|.
        model = S.Model("v0", 50.0, 0.0, 1e-9)
        temp = S.Series([FIT.Reading(0, origin_temp), FIT.Reading(15_000, 50.0)])
        cpu = S.Series([FIT.Reading(0, 10.0), FIT.Reading(15_000, 10.0)])
        pairs, _ = S.build_session_pairs(temp, cpu, 0, 15_000)
        return S.score_pairs(pairs, model)["horizons"]["15"]

    def test_wiring_gap_exactly_at_the_margin(self) -> None:
        x = self._one_pair_scores(50.54)
        self.assertAlmostEqual(x["mae_v0"], 0.0, places=9)
        self.assertAlmostEqual(x["mae_hold_last"], 0.54, places=9)
        self.assertAlmostEqual(x["gap"], 0.54, places=9)
        self.assertEqual(x["verdict"], "no difference claimed")

    def test_wiring_gap_just_above_the_margin(self) -> None:
        x = self._one_pair_scores(50.5400001)
        self.assertEqual(x["verdict"], "better than hold-last")
        self.assertAlmostEqual(x["gap"], 0.5400001, places=9)

    def test_gap_sign_and_bias_signs(self) -> None:
        # origin 51.0, target 50.0, model predicts 50.0 exactly: hold-last predicts 51.0 -> bias +1.0; v0 bias 0.
        x = self._one_pair_scores(51.0)
        self.assertAlmostEqual(x["bias_hold_last"], 1.0, places=9)
        self.assertAlmostEqual(x["bias_v0"], 0.0, places=9)
        # origin 49.0: hold-last predicts 49 against actual 50 -> bias -1.0 (prediction minus actual)
        y = self._one_pair_scores(49.0)
        self.assertAlmostEqual(y["bias_hold_last"], -1.0, places=9)
        self.assertAlmostEqual(y["gap"], 1.0, places=9)

    def test_v0_formula_against_the_closed_form_for_a_constant_load(self) -> None:
        a, b, tau = V0
        model = S.Model("v0", a, b, tau)
        temp = S.Series([FIT.Reading(0, 60.0), FIT.Reading(60_000, 65.0)])
        cpu = S.Series([FIT.Reading(0, 80.0), FIT.Reading(30_000, 80.0), FIT.Reading(60_000, 80.0)])
        pairs, _ = S.build_session_pairs(temp, cpu, 0, 60_000)
        pair = [p for p in pairs if p.horizon_s == 60][0]
        expected = 60.0 * math.exp(-60 / tau) + (1 - math.exp(-60 / tau)) * (a + b * 80.0)     # MODEL (freeze note section 1)
        self.assertAlmostEqual(S.predict_v0(model, pair), expected, places=9)
        # and against the fit tool's own what-if function
        traj = FIT.predict_trajectory(60.0, 80.0, 20.0, 60.0, {"a": a, "b": b, "tau": tau, "d": 0.0})
        self.assertAlmostEqual(S.predict_v0(model, pair), traj["temp_c"][-1], places=9)

    def test_empty_horizons_have_none(self) -> None:
        r = S.score_pairs([], S.Model("v0", 50.0, 0.0, 20.0))
        self.assertEqual(r["n_pairs"], 0)
        for h in HORIZONS:
            x = r["horizons"][str(h)]
            self.assertEqual((x["n"], x["mae_v0"], x["gap"], x["verdict"]), (0, None, None, "no difference claimed"))


# ----------------------------------------------------------------------------------------------------------------------
class HandFootprintTests(TmpCase):
    """HAND: a small session whose edge readings differ, so the 60 s offset and the closed ends are visible."""

    def make(self):
        B = T0                       # baseline [B, B+120 s]; app phase starts at S = B + 132 s
        Sx = B + 132_000
        rows = []
        for k in range(-1, 90):
            t = B + 3000 * k
            cpu, mem = 5.0, 25.0
            if B + 60_000 <= t <= B + 120_000:
                cpu, mem = 10.0, 20.0
            if t == B + 60_000:
                cpu = 4.0
            if t == B + 120_000:
                cpu = 17.0
            if t in (B + 57_000, B + 123_000):
                cpu, mem = 1000.0, 99.0                    # decoys: before the offset, and between the stop request and phase_end
            if Sx + 60_000 <= t <= Sx + 120_000:
                cpu, mem = 40.0, 30.0
            if t == Sx + 60_000:
                cpu = 50.0
            if t == Sx + 120_000:
                cpu = 60.0
            if t in (Sx + 57_000, Sx + 123_000):
                cpu, mem = 1000.0, 99.0
            rows.append(sample_record(k + 1, t, 50.0, None if k == -1 else cpu, mem))
        rx = write_jsonl(self.tmp / "rx.jsonl", [{"type": "start", "started_at_ms": B - 5000}] + rows)
        recs = [{"type": "start", "format": 1, "order": ["idle_baseline", "A1_alone"], "t_epoch_ms": B - 100, "apps_sha256": "x", "schedule_sha256": "y"}]
        recs += phase_records(0, "idle_baseline", "idle", [], B, B + 120_000, B + 124_000, [], [], duration_s=120)
        recs.append(phase_end_record(0, "idle_baseline", "idle", [], B + 120_000, B + 124_000, [], []))
        recs += phase_records(1, "A1_alone", "apps", ["A1"], Sx, Sx + 120_000, Sx + 124_000, ["A1"], [], duration_s=120)
        recs.append(phase_end_record(1, "A1_alone", "apps", ["A1"], Sx + 120_000, Sx + 124_000, ["A1"], []))
        recs.append({"type": "end", "reason": "completed", "status": "completed", "phases_completed": 2, "t_epoch_ms": Sx + 130_000})
        rl = write_jsonl(self.tmp / "rl.jsonl", recs)
        return rx, rl

    def test_footprint_arithmetic(self) -> None:
        rx, rl = self.make()
        run = S.load_runlog(rl)
        recv = S.load_receiver(rx)
        fp = S._footprints(run, recv)["A1"]
        self.assertEqual(fp["status"], "footprint")
        # baseline cpu: 21 readings from +60 s to +120 s inclusive: 4, 17 and 19 x 10 -> mean 211/21; app: 50, 60, 19 x 40 -> 870/21
        self.assertEqual(fp["baseline_interval"]["cpu_utilization"]["n"], 21)
        self.assertEqual(fp["app_interval"]["cpu_utilization"]["n"], 21)
        self.assertAlmostEqual(fp["baseline_interval"]["cpu_utilization"]["mean"], 211 / 21, places=12)
        self.assertAlmostEqual(fp["app_interval"]["cpu_utilization"]["mean"], 870 / 21, places=12)
        self.assertAlmostEqual(fp["cpu_pp"], 659 / 21, places=12)                      # HAND: 31.380952...
        self.assertAlmostEqual(fp["mem_pp"], 10.0, places=12)                          # 30 - 20
        m = 870 / 21
        sd = math.sqrt(((50 - m) ** 2 + (60 - m) ** 2 + 19 * (40 - m) ** 2) / 20)       # sample sd, n - 1
        self.assertAlmostEqual(fp["app_interval"]["cpu_utilization"]["sd"], sd, places=12)
        self.assertEqual(fp["sd_kind"], "sample (n-1)")

    def test_report_through_the_cli_and_profiles(self) -> None:
        rx, rl = self.make()
        out, prof = self.tmp / "o.json", self.tmp / "p.json"
        code, _ = run_main(["--receiver", str(rx), "--runlog", str(rl), "--model", str(FROZEN_JSON), "--out", str(out), "--profiles-out", str(prof)])
        self.assertEqual(code, 0)
        profiles = json.loads(prof.read_text(encoding="utf-8"))
        self.assertEqual(sorted(profiles), ["A1"])
        self.assertEqual(sorted(profiles["A1"]), ["cpu_pp", "cpu_sd", "mem_pp", "mem_sd", "n"])
        self.assertAlmostEqual(profiles["A1"]["cpu_pp"], 659 / 21, places=12)
        self.assertEqual(profiles["A1"]["n"], 21)

    def test_phase_end_for_intervals_is_the_stop_request_not_the_later_phase_end_time(self) -> None:
        rx, rl = self.make()
        run = S.load_runlog(rl)
        base = run.phase("idle_baseline")
        self.assertEqual(base.stop_ms, T0 + 120_000)
        self.assertEqual(base.end_ms, T0 + 124_000)
        # the 1000.0 decoy at +123 s is inside [stop request, phase_end] and must not be in the footprint (checked above: mean 211/21)


# ----------------------------------------------------------------------------------------------------------------------
class FullSessionTests(TmpCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmpdir = tempfile.TemporaryDirectory()
        cls.world = World(Path(cls._tmpdir.name), truth=(48.0, 0.12, 45.0))

    @classmethod
    def tearDownClass(cls) -> None:
        cls._tmpdir.cleanup()

    def test_footprints_match_the_independent_computation(self) -> None:
        code, text, rep, _ = self.cli(self.world)
        self.assertEqual(code, 0, text)
        for app, phase in (("A1", "A1_alone"), ("A2", "A2_alone"), ("A3", "A3_alone"), ("A4", "A4_alone"), ("burn4", "full_load")):
            f = rep["footprints"][app]
            exp = self.world.footprint(phase)
            self.assertEqual(f["status"], "footprint", app)
            self.assertAlmostEqual(f["cpu_pp"], exp["cpu_pp"], places=9, msg=app)
            self.assertAlmostEqual(f["mem_pp"], exp["mem_pp"], places=9, msg=app)
            self.assertAlmostEqual(f["app_interval"]["cpu_utilization"]["sd"], exp["cpu_sd"], places=9)
            self.assertAlmostEqual(f["app_interval"]["memory_utilization"]["sd"], exp["mem_sd"], places=9)
            self.assertEqual(f["app_interval"]["cpu_utilization"]["n"], exp["cpu_n"])
        # the footprint is near the injected effect (wiggle averages out)
        self.assertAlmostEqual(rep["footprints"]["A2"]["cpu_pp"], 15.0, delta=0.3)
        self.assertEqual(rep["footprints"]["burn4"]["role"], "full_load")

    def test_levels_count_the_apps_that_ran(self) -> None:
        _, _, rep, _ = self.cli(self.world)
        lv = {x["phase"]: x for x in rep["levels"]}
        self.assertEqual(lv["idle_baseline"]["level_ran"], 0)
        self.assertEqual([lv[n]["level_ran"] for n in ("A1_alone", "A2_alone", "A3_alone", "A4_alone")], [1, 1, 1, 1])
        self.assertEqual([lv[n]["level_ran"] for n in ("A1_A2", "A1_A2_A3", "A1_A2_A3_A4")], [2, 3, 4])
        self.assertEqual(lv["full_load"]["role"], "full_load")
        self.assertNotIn("rest_A1", lv)

    def test_whole_session_scores_match_the_independent_computation(self) -> None:
        _, _, rep, _ = self.cli(self.world)
        base = self.world.phase("idle_baseline")
        exp = self.world.scores(*V0, base["stop"], self.world.session_end)
        got = rep["scoring"]["whole_session"]
        self.assertTrue(got["computed"])
        for h in HORIZONS:
            x, e = got["horizons"][str(h)], exp[h]
            self.assertEqual(x["n"], e["n"], h)
            self.assertGreater(e["n"], 100)
            for a, b in (("mae_v0", "mae_v0"), ("bias_v0", "bias_v0"), ("mae_hold_last", "mae_hl"), ("bias_hold_last", "bias_hl")):
                self.assertAlmostEqual(x[a], e[b], places=9, msg="%s h=%d" % (a, h))
            self.assertAlmostEqual(x["gap"], e["mae_hl"] - e["mae_v0"], places=9)
            self.assertEqual(x["verdict"], "better than hold-last" if round(x["gap"], 9) > 0.54 else "no difference claimed")

    def test_origins_start_at_the_baseline_end_and_include_it(self) -> None:
        base = self.world.phase("idle_baseline")
        self.assertEqual(base["stop"] % STEP_MS, 0)                  # a reading lies exactly on the stop request
        _, _, rep, _ = self.cli(self.world)
        exp_from = self.world.scores(*V0, base["stop"], self.world.session_end)
        exp_after = self.world.scores(*V0, base["stop"] + 1, self.world.session_end)
        n_from = sum(v["n"] for v in exp_from.values())
        n_after = sum(v["n"] for v in exp_after.values())
        self.assertGreater(n_from, n_after)                          # the reading exactly at the end is a real origin
        self.assertEqual(sum(x["n"] for x in rep["scoring"]["whole_session"]["horizons"].values()), n_from)

    def test_origins_in_the_baseline_are_excluded(self) -> None:
        base = self.world.phase("idle_baseline")
        everything = self.world.scores(*V0, T0 - 10**6, self.world.session_end)
        _, _, rep, _ = self.cli(self.world)
        n_all = sum(v["n"] for v in everything.values())
        n_rep = sum(x["n"] for x in rep["scoring"]["whole_session"]["horizons"].values())
        self.assertLess(n_rep, n_all)

    def test_full_load_set_spans_full_load_to_final_rest(self) -> None:
        _, _, rep, _ = self.cli(self.world)
        fl, fr = self.world.phase("full_load"), self.world.phase("final_rest")
        exp = self.world.scores(*V0, fl["start"], fr["stop"])
        got = rep["scoring"]["full_load_and_final_rest"]
        self.assertTrue(got["computed"])
        self.assertTrue(got["final_rest_ran"])
        self.assertEqual(got["span_ms"], {"from": fl["start"], "to": fr["stop"]})
        for h in HORIZONS:
            self.assertEqual(got["horizons"][str(h)]["n"], exp[h]["n"], h)
            if exp[h]["n"]:
                self.assertAlmostEqual(got["horizons"][str(h)]["mae_v0"], exp[h]["mae_v0"], places=9)
        whole = rep["scoring"]["whole_session"]["horizons"]
        self.assertLess(got["horizons"]["15"]["n"], whole["15"]["n"])

    def test_phase_table_descriptors(self) -> None:
        _, _, rep, _ = self.cli(self.world)
        rows = {p["name"]: p for p in rep["phases"]}
        a1 = rows["A1_alone"]
        ph = self.world.phase("A1_alone")
        temps = self.world.values("temp", ph["start"] + 60_000, ph["stop"])
        self.assertEqual(a1["temperature"]["n"], len(temps))
        self.assertAlmostEqual(a1["temperature"]["min"], min(temps), places=12)
        self.assertAlmostEqual(a1["temperature"]["max"], max(temps), places=12)
        self.assertAlmostEqual(a1["temperature"]["mean"], sum(temps) / len(temps), places=9)
        # the reading nearest the phase start / end: both phases lie on the 3 s grid +/- 0..1 s
        self.assertLessEqual(abs(a1["reading_nearest_start"]["offset_ms"]), 1500)
        self.assertLessEqual(abs(a1["reading_nearest_end"]["offset_ms"]), 1500)
        self.assertEqual(a1["level_listed"], 1)

    def test_sanity_anchors_on_a_clean_session(self) -> None:
        _, _, rep, _ = self.cli(self.world)
        r = rep["receiver_anchors"]
        self.assertEqual(r["n_samples"], len(self.world.t))
        self.assertTrue(r["seq_contiguous"])
        self.assertEqual((r["seq_first"], r["seq_last"], r["seq_gaps"], r["missed_field_sum"]), (0, len(self.world.t) - 1, 0, 0))
        self.assertEqual(r["ditto_counts"], {"ok": len(self.world.t)})
        q = rep["runner_anchors"]
        self.assertTrue(q["has_start"] and q["has_end"])
        self.assertEqual(q["end_reason"], "completed")
        self.assertEqual(q["started_phases_without_phase_end"], [])
        self.assertTrue(rep["cpu_vs_baseline"]["all_higher_in_rules_set"])
        self.assertFalse(rep["guard"]["tripped"])
        self.assertFalse(rep["guard"]["partial_session"])
        base = self.world.phase("idle_baseline")
        temps = self.world.values("temp", base["start"], base["stop"])
        self.assertAlmostEqual(rep["idle_baseline_temperature"]["whole_phase"]["min"], min(temps), places=12)
        self.assertAlmostEqual(rep["idle_baseline_temperature"]["whole_phase"]["max"], max(temps), places=12)

    def test_report_names_the_frozen_status_and_never_validates(self) -> None:
        code, text, rep, _ = self.cli(self.world)
        self.assertIn("NOT VALIDATED", text)
        self.assertIn("a what-if with known load, not a forecast", text)
        self.assertIn("0.538", text)
        # the only mention of overheating is the disclaimer "Nothing here says the Pi will or will not overheat."
        lowered = text.lower().replace("nothing here says the pi will or will not overheat.", "")
        self.assertNotIn("overheat", lowered)
        self.assertNotIn("is validated", lowered)
        self.assertNotIn("validated.", lowered.replace("not validated.", ""))


class TruthEqualsV0Tests(TmpCase):
    def test_a_world_generated_by_v0_itself_is_predicted_exactly(self) -> None:
        world = World(self.tmp, truth=V0)
        _, _, rep, _ = self.cli(world)
        for h in HORIZONS:
            x = rep["scoring"]["whole_session"]["horizons"][str(h)]
            self.assertLess(x["mae_v0"], 1e-9, h)
            self.assertLess(abs(x["bias_v0"]), 1e-9, h)
        # hold-last is clearly worse at long horizons, so the verdict can be "better"
        self.assertEqual(rep["scoring"]["whole_session"]["horizons"]["300"]["verdict"], "better than hold-last")

    def test_a_world_with_a_flat_temperature_cannot_beat_hold_last(self) -> None:
        world = World(self.tmp, truth=(50.0, 0.0, 45.0), t_init=50.0)          # temperature constant at 50.0
        _, _, rep, _ = self.cli(world)
        for h in HORIZONS:
            x = rep["scoring"]["whole_session"]["horizons"][str(h)]
            self.assertAlmostEqual(x["mae_hold_last"], 0.0, places=9)
            self.assertEqual(x["verdict"], "no difference claimed")


class E1E3Tests(TmpCase):
    def test_e1_and_e3_match_the_independent_computation(self) -> None:
        world = World(self.tmp, truth=(66.0, 0.10, 40.0), t_init=60.0)
        _, _, rep, _ = self.cli(world)
        base = world.phase("idle_baseline")
        above = world.scores(*V0, base["stop"], world.session_end, above=69.0)
        e1 = rep["descriptive_checks"]["e1"]
        total_n = sum(v["n"] for v in above.values())
        self.assertGreater(total_n, 20)
        self.assertEqual(e1["n"], total_n)
        pooled = sum(v["bias_v0"] * v["n"] for v in above.values() if v["n"]) / total_n
        self.assertAlmostEqual(e1["bias_v0"], pooled, places=9)
        for h in HORIZONS:
            self.assertEqual(e1["per_horizon"][str(h)]["n"], above[h]["n"])
        e3 = rep["descriptive_checks"]["e3"]
        in_span = world.values("temp", base["start"], world.session_end)
        self.assertEqual(e3["n_above_envelope_max"], sum(1 for v in in_span if v > 70.908))
        self.assertGreater(e3["n_above_envelope_max"], 0)
        self.assertAlmostEqual(e3["session_max_c"], max(in_span), places=12)
        everything = world.temp[:]
        self.assertEqual(e3["n_above_envelope_max_whole_log"], sum(1 for v in everything if v > 70.908))
        self.assertAlmostEqual(e3["whole_log_max_c"], max(everything), places=12)
        self.assertGreaterEqual(e3["n_above_envelope_max_whole_log"], e3["n_above_envelope_max"])

    def test_e1_threshold_is_strict(self) -> None:
        model = S.Model("v0", 50.0, 0.0, 1e-9)
        for target, expected_n in ((69.0, 0), (69.0000001, 1)):
            temp = S.Series([FIT.Reading(0, 60.0), FIT.Reading(15_000, target)])
            cpu = S.Series([FIT.Reading(0, 10.0), FIT.Reading(15_000, 10.0)])
            pairs, _ = S.build_session_pairs(temp, cpu, 0, 15_000)
            self.assertEqual(S.e1_check(pairs, model)["n"], expected_n, target)

    def test_e3_counts_strictly_above_the_envelope_maximum(self) -> None:
        B = T0
        temps = [70.907, 70.908, 70.9081, 71.5]
        rows = [sample_record(i, B + 3000 * i, t, 10.0, 20.0) for i, t in enumerate(temps)]
        rx = write_jsonl(self.tmp / "rx.jsonl", rows)
        recs = [{"type": "start", "t_epoch_ms": B - 1, "order": ["idle_baseline"]}]
        recs += phase_records(0, "idle_baseline", "idle", [], B, B + 9000, B + 9500, [], [], duration_s=9)
        recs += [phase_end_record(0, "idle_baseline", "idle", [], B + 9000, B + 9500, [], []),
                 {"type": "end", "reason": "completed", "status": "completed", "phases_completed": 1, "t_epoch_ms": B + 10_000}]
        rl = write_jsonl(self.tmp / "rl.jsonl", recs)
        rep = S.analyse(S.load_receiver(rx), S.load_runlog(rl), S.Model("v0", *V0), {})
        e3 = rep["descriptive_checks"]["e3"]
        self.assertEqual(e3["n_above_envelope_max"], 2)
        self.assertEqual(e3["session_max_c"], 71.5)


# ----------------------------------------------------------------------------------------------------------------------
class UnusualSessionTests(TmpCase):
    def test_a_skipped_app_has_no_footprint_and_is_reported_as_skipped(self) -> None:
        world = World(self.tmp, skip={("A2_alone", "A2")})
        code, text, rep, _ = self.cli(world, ["--profiles-out", str(self.tmp / "prof.json")])
        self.assertEqual(code, 0, text)
        f = rep["footprints"]["A2"]
        self.assertEqual(f["status"], "skipped")
        self.assertNotIn("cpu_pp", f)
        self.assertEqual(f["records"][0]["reason"], "low_memory")
        self.assertIn("A2", rep["profiles_omitted"])
        self.assertNotIn("A2", json.loads((self.tmp / "prof.json").read_text(encoding="utf-8")))
        self.assertEqual({x["phase"]: x["level_ran"] for x in rep["levels"]}["A2_alone"], 0)
        self.assertIn("A2", text)
        self.assertEqual(rep["footprints"]["A1"]["status"], "footprint")
        self.assertIn("app_skipped", [r["type"] for r in rep["runner_anchors"]["app_skipped"]])

    def test_level_counts_apps_that_ran_not_apps_listed(self) -> None:
        world = World(self.tmp, skip={("A1_A2_A3", "A3")})
        _, _, rep, _ = self.cli(world)
        lv = {x["phase"]: x for x in rep["levels"]}
        self.assertEqual((lv["A1_A2_A3"]["level_listed"], lv["A1_A2_A3"]["level_ran"]), (3, 2))
        self.assertEqual(lv["A1_A2_A3_A4"]["level_ran"], 4)

    def test_an_app_that_exits_early_has_no_footprint(self) -> None:
        world = World(self.tmp, early={("A3_alone", "A3"): 100})
        _, _, rep, _ = self.cli(world)
        f = rep["footprints"]["A3"]
        self.assertEqual(f["status"], "exited_early")
        self.assertNotIn("cpu_pp", f)
        self.assertEqual(f["records"][0]["stopped_by"], "exited_early")
        self.assertEqual(rep["footprints"]["A4"]["status"], "footprint")
        self.assertTrue(any(r["stopped_by"] == "exited_early" for r in rep["runner_anchors"]["app_stop"]))
        # the phase is not repeated: it appears once
        self.assertEqual(sum(1 for p in rep["phases"] if p["name"] == "A3_alone"), 1)

    def test_an_early_exit_late_in_the_phase_still_counts_as_early(self) -> None:
        world = World(self.tmp, early={("A1_alone", "A1"): 149})
        _, _, rep, _ = self.cli(world)
        self.assertEqual(rep["footprints"]["A1"]["status"], "exited_early")

    def test_guard_trip_stops_the_schedule_and_is_scored_as_it_is(self) -> None:
        world = World(self.tmp, guard=("A2_alone", 100))
        code, text, rep, _ = self.cli(world)
        self.assertEqual(code, 0, text)
        g = rep["guard"]
        self.assertTrue(g["tripped"])
        self.assertTrue(g["partial_session"])
        self.assertEqual(g["end_reason"], "guard_stop")
        self.assertEqual(g["guard_stop_records"][0]["phase"], "A2_alone")
        expected_not_run = [p[0] for p in STD_PLAN[4:]]
        self.assertEqual(g["phases_not_run"], expected_not_run)
        self.assertIn("A2_alone", g["phases_not_completed"])
        names = [p["name"] for p in rep["phases"]]
        self.assertEqual(names, [p[0] for p in STD_PLAN[:4]])
        self.assertEqual(rep["footprints"]["A2"]["phase_status"], "interrupted")
        self.assertNotIn("A3", rep["footprints"])
        ws = rep["scoring"]["whole_session"]
        self.assertTrue(ws["computed"])
        self.assertEqual(ws["span_ms"]["to"], world.session_end)
        base = world.phase("idle_baseline")
        exp = world.scores(*V0, base["stop"], world.session_end)
        for h in HORIZONS:
            self.assertEqual(ws["horizons"][str(h)]["n"], exp[h]["n"])
        self.assertFalse(rep["scoring"]["full_load_and_final_rest"]["computed"])
        self.assertIn("full_load never started", rep["scoring"]["full_load_and_final_rest"]["reason"])
        self.assertIn("phases not run", text)

    def test_guard_trip_inside_full_load_ends_the_set_at_the_end_record(self) -> None:
        world = World(self.tmp, guard=("full_load", 100))
        _, _, rep, _ = self.cli(world)
        got = rep["scoring"]["full_load_and_final_rest"]
        self.assertTrue(got["computed"])
        self.assertFalse(got["final_rest_ran"])
        fl = world.phase("full_load")
        self.assertEqual(got["span_ms"], {"from": fl["start"], "to": world.session_end})
        exp = world.scores(*V0, fl["start"], world.session_end)
        for h in HORIZONS:
            self.assertEqual(got["horizons"][str(h)]["n"], exp[h]["n"])
        self.assertEqual(rep["guard"]["phases_not_run"], ["final_rest"])

    def test_missing_baseline_phase_is_reported_not_guessed(self) -> None:
        plan = [p for p in STD_PLAN if p[0] != "idle_baseline"]
        # World needs a baseline to define T0 only for its own helpers; build with the plan as is
        world = World(self.tmp, plan=plan)
        code, text, rep, _ = self.cli(world)
        self.assertEqual(code, 0, text)
        self.assertFalse(rep["scoring"]["whole_session"]["computed"])
        self.assertIn("no idle_baseline", rep["scoring"]["whole_session"]["reason"])
        self.assertEqual(rep["footprints"]["A1"]["status"], "no_baseline")
        self.assertIsNone(rep["idle_baseline_temperature"]["whole_phase"])
        self.assertFalse(rep["cpu_vs_baseline"]["all_higher_in_rules_set"])

    def test_short_baseline_gives_no_footprints_but_still_scores_after_it(self) -> None:
        plan = [("idle_baseline", "idle", 45, [])] + STD_PLAN[1:]
        world = World(self.tmp, plan=plan)
        _, _, rep, _ = self.cli(world)
        for app in ("A1", "A2", "A3", "A4", "burn4"):
            self.assertEqual(rep["footprints"][app]["status"], "no_baseline", app)
        base = world.phase("idle_baseline")
        exp = world.scores(*V0, base["stop"], world.session_end)
        self.assertEqual(rep["scoring"]["whole_session"]["horizons"]["60"]["n"], exp[60]["n"])
        self.assertEqual(rep["profiles_omitted"], ["A1", "A2", "A3", "A4", "burn4"])

    def test_baseline_of_exactly_60_s_has_one_reading_interval_edge(self) -> None:
        # a 60 s baseline: the interval [start+60 s, stop] is the single instant of the stop request, one reading on the grid
        plan = [("idle_baseline", "idle", 60, [])] + STD_PLAN[1:]
        world = World(self.tmp, plan=plan)
        _, _, rep, _ = self.cli(world)
        self.assertEqual(rep["footprints"]["A1"]["baseline_interval"]["cpu_utilization"]["n"], 1)
        self.assertIsNone(rep["footprints"]["A1"]["baseline_interval"]["cpu_utilization"]["sd"])

    def test_runlog_without_start_and_end_reports_it(self) -> None:
        world = World(self.tmp)
        rx = world.write_receiver(self.tmp / "rx.jsonl")
        rl_full = world.write_runlog(self.tmp / "rl_full.jsonl")
        lines = [l for l in rl_full.read_text(encoding="utf-8").splitlines() if '"type":"start"' not in l and '"type":"end"' not in l]
        rl = self.tmp / "rl.jsonl"
        rl.write_text("\n".join(lines) + "\n", encoding="utf-8")
        out = self.tmp / "o.json"
        code, _ = run_main(["--receiver", str(rx), "--runlog", str(rl), "--model", str(FROZEN_JSON), "--out", str(out)])
        self.assertEqual(code, 0)
        rep = json.loads(out.read_text(encoding="utf-8"))
        q = rep["runner_anchors"]
        self.assertFalse(q["has_start"])
        self.assertFalse(q["has_end"])
        self.assertFalse(rep["scoring"]["whole_session"]["computed"])
        self.assertIn("no end record", rep["scoring"]["whole_session"]["reason"])
        self.assertTrue(rep["guard"]["partial_session"])

    def test_a_started_phase_without_phase_end_is_reported(self) -> None:
        world = World(self.tmp)
        rx = world.write_receiver(self.tmp / "rx.jsonl")
        rl_full = world.write_runlog(self.tmp / "rl_full.jsonl")
        lines = [l for l in rl_full.read_text(encoding="utf-8").splitlines()
                 if not ('"type":"phase_end"' in l and '"name":"A2_alone"' in l)]
        rl = self.tmp / "rl.jsonl"
        rl.write_text("\n".join(lines) + "\n", encoding="utf-8")
        rep = S.analyse(S.load_receiver(rx), S.load_runlog(rl), S.Model("v0", *V0), {})
        self.assertEqual(rep["runner_anchors"]["started_phases_without_phase_end"], ["A2_alone"])
        self.assertEqual(rep["runner_anchors"]["end_reason"], "completed")
        self.assertEqual(rep["guard"]["phases_not_run"], [])
        self.assertTrue(rep["guard"]["partial_session"])               # only the missing phase_end makes it partial
        self.assertIn("A2_alone", rep["guard"]["phases_not_completed"])
        self.assertEqual(rep["footprints"]["A2"]["status"], "no_phase_end")
        row = [p for p in rep["phases"] if p["name"] == "A2_alone"][0]
        self.assertIsNone(row["temperature"])

    def test_an_app_neither_skipped_nor_started_is_reported_as_not_started(self) -> None:
        world = World(self.tmp)
        rx = world.write_receiver(self.tmp / "rx.jsonl")
        rl_full = world.write_runlog(self.tmp / "rl_full.jsonl")
        lines = []
        for line in rl_full.read_text(encoding="utf-8").splitlines():
            if '"type":"phase_end"' in line and '"name":"A1_alone"' in line:
                line = line.replace('"apps_started":["A1"]', '"apps_started":[]')
            lines.append(line)
        rl = self.tmp / "rl.jsonl"
        rl.write_text(chr(10).join(lines) + chr(10), encoding="utf-8")
        rep = S.analyse(S.load_receiver(rx), S.load_runlog(rl), S.Model("v0", *V0), {})
        self.assertEqual(rep["footprints"]["A1"]["status"], "not_started")
        self.assertNotIn("cpu_pp", rep["footprints"]["A1"])
        self.assertEqual({x["phase"]: x["level_ran"] for x in rep["levels"]}["A1_alone"], 0)

    def test_receiver_anomalies_are_counted_not_repaired(self) -> None:
        world = World(self.tmp, ditto_bad={5, 6}, garbage=["{not json", "[1,2]"])
        _, _, rep, _ = self.cli(world)
        r = rep["receiver_anchors"]
        self.assertEqual(r["ditto_counts"], {"ok": len(world.t) - 2, "failed": 2})
        self.assertEqual(len(r["unparseable_lines"]), 2)

    def test_seq_gaps_and_missed_are_counted(self) -> None:
        B = T0
        rows = []
        for seq, t in ((0, 0), (1, 3000), (4, 12_000), (5, 15_000), (9, 27_000)):
            rows.append(sample_record(seq, B + t, 50.0, 10.0, 20.0, missed=3 if seq == 4 else (3 if seq == 9 else 0)))
        rx = write_jsonl(self.tmp / "rx.jsonl", rows)
        r = S.load_receiver(rx).anchors
        self.assertFalse(r["seq_contiguous"])
        self.assertEqual((r["seq_first"], r["seq_last"]), (0, 9))
        self.assertEqual(r["seq_gaps"], 2)
        self.assertEqual(r["seq_missing_by_gaps"], 2 + 3)      # seq 2,3 and seq 6,7,8
        self.assertEqual(r["missed_field_sum"], 6)

    def test_a_single_missing_seq_is_a_gap(self) -> None:
        B = T0
        rows = [sample_record(seq, B + 3000 * seq, 50.0, 10.0, 20.0) for seq in (0, 1, 3, 4)]
        r = S.load_receiver(write_jsonl(self.tmp / "rx.jsonl", rows)).anchors
        self.assertEqual((r["seq_gaps"], r["seq_missing_by_gaps"], r["seq_contiguous"]), (1, 1, False))
        rows = [sample_record(seq, B + 3000 * seq, 50.0, 10.0, 20.0) for seq in (0, 1, 2, 3)]
        r = S.load_receiver(write_jsonl(self.tmp / "rx2.jsonl", rows)).anchors
        self.assertEqual((r["seq_gaps"], r["seq_missing_by_gaps"], r["seq_contiguous"]), (0, 0, True))

    def test_a_restarted_session_is_a_session_change_not_a_gap(self) -> None:
        B = T0
        rows = [sample_record(0, B, 50.0, 10.0, 20.0, session="s1"), sample_record(1, B + 3000, 50.0, 10.0, 20.0, session="s1"),
                sample_record(0, B + 6000, 50.0, 10.0, 20.0, session="s2")]
        r = S.load_receiver(write_jsonl(self.tmp / "rx.jsonl", rows)).anchors
        self.assertEqual((r["session_changes"], r["seq_gaps"], r["distinct_session_ids"]), (1, 0, 2))
        self.assertFalse(r["seq_contiguous"])

    def test_non_increasing_measured_at_is_skipped_and_counted(self) -> None:
        B = T0
        rows = [sample_record(0, B, 50.0, 10.0, 20.0), sample_record(1, B + 3000, 51.0, 10.0, 20.0), sample_record(2, B + 3000, 52.0, 10.0, 20.0)]
        rx = S.load_receiver(write_jsonl(self.tmp / "rx.jsonl", rows))
        self.assertEqual(len(rx.temp.readings), 2)
        self.assertEqual(rx.anchors["skipped_non_increasing"]["cpu_temperature_c"], 1)

    def test_first_and_last_measured_at(self) -> None:
        B = T0
        rows = [sample_record(0, B, 50.0, None, 20.0, mem_dt=-1), sample_record(1, B + 3000, 51.0, 10.0, 20.0, mem_dt=-1)]
        a = S.load_receiver(write_jsonl(self.tmp / "rx.jsonl", rows)).anchors
        self.assertEqual((a["temperature_first_measured_at_ms"], a["temperature_last_measured_at_ms"]), (B, B + 3000))
        self.assertEqual(a["all_features_first_measured_at_ms"], B - 1)          # the memory reading is stamped 1 ms earlier

    def test_cpu_not_higher_than_baseline_is_reported_as_it_is(self) -> None:
        plan = list(STD_PLAN)
        world = World(self.tmp, plan=plan)
        world.cpu = [2.0 for _ in world.cpu]       # every phase has the baseline's cpu
        rep = S.analyse(S.load_receiver(world.write_receiver(self.tmp / "rx.jsonl")), S.load_runlog(world.write_runlog(self.tmp / "rl.jsonl")),
                        S.Model("v0", *V0), {})
        c = rep["cpu_vs_baseline"]
        self.assertFalse(c["all_higher_in_rules_set"])
        self.assertIn("A1_alone", c["not_higher"])
        self.assertEqual(len(c["not_higher"]), 7)


class ProvenanceTests(TmpCase):
    def test_match_mismatch_and_not_checked(self) -> None:
        cfg = self.tmp / "cfg.json"
        cfg.write_text('{"apps": {}}', encoding="utf-8")
        cfg_sha = hashlib.sha256(cfg.read_bytes()).hexdigest()
        sched_sha = hashlib.sha256(SCHEDULE.read_bytes()).hexdigest()
        _, _, rep, _ = self.cli(World(self.tmp, apps_sha=cfg_sha, schedule_sha=sched_sha), ["--apps-config", str(cfg)], name="ok")
        self.assertTrue(rep["provenance"]["apps_match"])
        self.assertTrue(rep["provenance"]["schedule_match"])
        _, _, rep, _ = self.cli(World(self.tmp, apps_sha="0" * 64, schedule_sha="1" * 64), ["--apps-config", str(cfg)], name="bad")
        self.assertFalse(rep["provenance"]["apps_match"])
        self.assertFalse(rep["provenance"]["schedule_match"])
        _, _, rep, _ = self.cli(World(self.tmp, apps_sha=cfg_sha, schedule_sha=sched_sha), name="none")
        self.assertIsNone(rep["provenance"]["apps_match"])
        self.assertTrue(rep["provenance"]["schedule_match"])


# ----------------------------------------------------------------------------------------------------------------------
class RefusalAndOutputTests(TmpCase):
    def test_accepts_the_real_frozen_json_and_reports_hashes_before_and_after(self) -> None:
        code, text, rep, _ = self.cli(World(self.tmp))
        self.assertEqual(code, 0, text)
        self.assertIn("MATCH", text)
        for name in ("receiver", "runlog", "model", "schedule"):
            i = rep["inputs"][name]
            self.assertEqual(len(i["sha256_before"]), 64)
            self.assertTrue(i["unchanged"])
        self.assertEqual(rep["inputs"]["model"]["sha256_before"], S.FROZEN_MODEL_SHA256)
        self.assertEqual(rep["frozen_inputs"]["fit_tool_sha256"], S.FIT_TOOL_SHA256)
        self.assertEqual(rep["scoring"]["model"]["a"], FROZEN["a"])
        self.assertEqual(rep["scoring"]["model"]["b"], FROZEN["b"])
        self.assertEqual(rep["scoring"]["model"]["tau_s"], FROZEN["tau_s"])
        self.assertFalse(rep["scoring"]["model"]["fitted_here"])

    def test_refuses_a_changed_frozen_json_before_reading_any_log(self) -> None:
        changed = self.tmp / "changed.json"
        changed.write_text(FROZEN_JSON.read_text(encoding="utf-8").replace('"created": "2026-11-08"', '"created": "2026-11-09"'), encoding="utf-8")
        out = self.tmp / "o.json"
        code, text = run_main(["--receiver", str(self.tmp / "missing_rx.jsonl"), "--runlog", str(self.tmp / "missing_rl.jsonl"),
                               "--model", str(changed), "--out", str(out)])
        self.assertEqual(code, 3)
        self.assertIn("MISMATCH", text)
        self.assertIn("not the frozen one", text)
        self.assertFalse(out.exists())

    def test_refuses_a_changed_parameter_digit(self) -> None:
        changed = self.tmp / "changed.json"
        changed.write_text(FROZEN_JSON.read_text(encoding="utf-8").replace("52.843074666732754", "52.843074666732755"), encoding="utf-8")
        code, text, rep, out = self.cli(World(self.tmp), model=changed)
        self.assertEqual(code, 3)
        self.assertFalse(out.exists())

    def test_refuses_a_changed_fit_tool(self) -> None:
        code, text, rep, out = self.cli(World(self.tmp), expected_fit_tool_sha256="0" * 64)
        self.assertEqual(code, 3)
        self.assertIn("fit tool", text)
        self.assertFalse(out.exists())

    def test_missing_model_file_is_an_input_error(self) -> None:
        code, text = run_main(["--receiver", "a", "--runlog", "b", "--model", str(self.tmp / "nope.json"), "--out", str(self.tmp / "o.json")])
        self.assertEqual(code, 2)

    def test_refuses_to_overwrite_out_and_profiles(self) -> None:
        world = World(self.tmp)
        rx, rl = world.write_receiver(self.tmp / "rx.jsonl"), world.write_runlog(self.tmp / "rl.jsonl")
        out = self.tmp / "o.json"
        out.write_text("keep me", encoding="utf-8")
        code, text = run_main(["--receiver", str(rx), "--runlog", str(rl), "--model", str(FROZEN_JSON), "--out", str(out)])
        self.assertEqual(code, 2)
        self.assertEqual(out.read_text(encoding="utf-8"), "keep me")
        out2, prof = self.tmp / "o2.json", self.tmp / "p.json"
        prof.write_text("keep me too", encoding="utf-8")
        code, text = run_main(["--receiver", str(rx), "--runlog", str(rl), "--model", str(FROZEN_JSON), "--out", str(out2), "--profiles-out", str(prof)])
        self.assertEqual(code, 2)
        self.assertEqual(prof.read_text(encoding="utf-8"), "keep me too")
        self.assertFalse(out2.exists())                      # nothing is half-written

    def test_refuses_protected_folders_and_input_paths(self) -> None:
        world = World(self.tmp)
        rx, rl = world.write_receiver(self.tmp / "rx.jsonl"), world.write_runlog(self.tmp / "rl.jsonl")
        for folder in ("_pi_runs", "_formula"):
            (self.tmp / folder).mkdir()
            code, _ = run_main(["--receiver", str(rx), "--runlog", str(rl), "--model", str(FROZEN_JSON), "--out", str(self.tmp / folder / "o.json")])
            self.assertEqual(code, 2, folder)
            self.assertFalse((self.tmp / folder / "o.json").exists())
        before = rx.read_bytes()
        code, _ = run_main(["--receiver", str(rx), "--runlog", str(rl), "--model", str(FROZEN_JSON), "--out", str(rx)])
        self.assertEqual(code, 2)
        self.assertEqual(rx.read_bytes(), before)
        code, _ = run_main(["--receiver", str(rx), "--runlog", str(rl), "--model", str(FROZEN_JSON), "--out", str(self.tmp / "same.json"),
                            "--profiles-out", str(self.tmp / "same.json")])
        self.assertEqual(code, 2)

    def test_missing_folder_for_out(self) -> None:
        world = World(self.tmp)
        rx, rl = world.write_receiver(self.tmp / "rx.jsonl"), world.write_runlog(self.tmp / "rl.jsonl")
        code, _ = run_main(["--receiver", str(rx), "--runlog", str(rl), "--model", str(FROZEN_JSON), "--out", str(self.tmp / "no" / "o.json")])
        self.assertEqual(code, 2)

    def test_inputs_are_not_modified_and_report_has_no_local_paths(self) -> None:
        world = World(self.tmp)
        rx, rl = world.write_receiver(self.tmp / "rx.jsonl"), world.write_runlog(self.tmp / "rl.jsonl")
        before = (rx.read_bytes(), rl.read_bytes(), FROZEN_JSON.read_bytes())
        out = self.tmp / "o.json"
        code, text = run_main(["--receiver", str(rx), "--runlog", str(rl), "--model", str(FROZEN_JSON), "--out", str(out)])
        self.assertEqual(code, 0)
        self.assertEqual((rx.read_bytes(), rl.read_bytes(), FROZEN_JSON.read_bytes()), before)
        for blob in (out.read_text(encoding="utf-8"), text):
            self.assertNotIn(str(self.tmp), blob)
            self.assertNotIn("Users", blob)
            self.assertNotRegex(blob, r"\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b")

    def test_report_json_is_strict_json(self) -> None:
        _, _, _, out = self.cli(World(self.tmp))
        text = out.read_text(encoding="utf-8")
        self.assertNotIn("NaN", text)
        self.assertNotIn("Infinity", text)
        json.loads(text, parse_constant=lambda c: (_ for _ in ()).throw(ValueError(c)))


class NoParameterFittingTests(TmpCase):
    def test_the_parameters_used_are_exactly_those_of_the_json(self) -> None:
        # A different (synthetic) frozen JSON gives different scores through its numbers only; nothing is solved for.
        other = json.loads(FROZEN_JSON.read_text(encoding="utf-8"))
        other["a"], other["b"], other["tau_s"] = 40.0, 0.5, 100.0
        path = self.tmp / "other.json"
        path.write_text(json.dumps(other), encoding="utf-8")
        sha = hashlib.sha256(path.read_bytes()).hexdigest()
        world = World(self.tmp)
        code, text, rep, _ = self.cli(world, model=path, expected_model_sha256=sha)
        self.assertEqual(code, 0, text)
        self.assertEqual((rep["scoring"]["model"]["a"], rep["scoring"]["model"]["b"], rep["scoring"]["model"]["tau_s"]), (40.0, 0.5, 100.0))
        base = world.phase("idle_baseline")
        exp = world.scores(40.0, 0.5, 100.0, base["stop"], world.session_end)
        for h in HORIZONS:
            self.assertAlmostEqual(rep["scoring"]["whole_session"]["horizons"][str(h)]["mae_v0"], exp[h]["mae_v0"], places=9)

    def test_a_json_that_is_not_the_frozen_v0_is_rejected_even_with_a_matching_hash(self) -> None:
        for patch in ({"model_id": "v1"}, {"frozen": False}, {"d": 0.3}, {"tau_s": 0}, {"a": "x"}):
            other = json.loads(FROZEN_JSON.read_text(encoding="utf-8"))
            other.update(patch)
            path = self.tmp / "o.json"
            path.write_text(json.dumps(other), encoding="utf-8")
            sha = hashlib.sha256(path.read_bytes()).hexdigest()
            code, text, rep, out = self.cli(World(self.tmp), model=path, expected_model_sha256=sha, name=str(abs(hash(str(patch)))))
            self.assertEqual(code, 2, patch)
            self.assertFalse(out.exists())


class StaticSafetyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.text = SCRIPT.read_text(encoding="utf-8")
        cls.tree = ast.parse(cls.text)

    def test_no_network_or_process_modules_are_imported(self) -> None:
        banned = {"socket", "urllib", "http", "subprocess", "ssl", "requests", "ftplib", "smtplib", "telnetlib", "asyncio", "multiprocessing",
                  "ctypes", "os", "shutil", "tempfile"}
        found = set()
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Import):
                found |= {a.name.split(".")[0] for a in node.names}
            elif isinstance(node, ast.ImportFrom):
                found.add((node.module or "").split(".")[0])
        self.assertEqual(found & banned, set(), found)

    def test_only_standard_library_is_imported(self) -> None:
        allowed = {"__future__", "argparse", "bisect", "hashlib", "importlib", "json", "math", "statistics", "sys", "pathlib", "typing"}
        found = set()
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Import):
                found |= {a.name.split(".")[0] for a in node.names}
            elif isinstance(node, ast.ImportFrom):
                found.add((node.module or "").split(".")[0])
        self.assertEqual(found - allowed, set())

    def test_no_dangerous_calls(self) -> None:
        names = set()
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Call):
                f = node.func
                names.add(f.id if isinstance(f, ast.Name) else f.attr if isinstance(f, ast.Attribute) else "?")
        for bad in ("system", "popen", "Popen", "run", "call", "check_output", "exec", "eval", "__import__", "urlopen", "connect", "remove", "unlink", "rename"):
            self.assertNotIn(bad, names, bad)

    def test_every_open_is_read_binary_or_exclusive_create(self) -> None:
        modes = []
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "open":
                mode = node.args[1] if len(node.args) > 1 else None
                self.assertIsInstance(mode, ast.Constant, "open() without a literal mode")
                modes.append(mode.value)
        self.assertGreaterEqual(len(modes), 3)
        self.assertEqual(sorted(set(modes)), ["rb", "x"])

    def test_it_never_solves_for_parameters(self) -> None:
        forbidden = {"ols", "fit_model", "fit_dict", "analyse_fit", "TAU_GRID_S", "predict_pair", "identifiability", "memory_gate",
                     "lstsq", "polyfit", "solve", "minimize", "curve_fit", "linear_regression", "SINGULAR_REL_TOL", "numpy", "scipy"}
        used = set()
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Name):
                used.add(node.id)
            elif isinstance(node, ast.Attribute):
                used.add(node.attr)
        self.assertEqual(used & forbidden, set())
        # and the only attributes taken from the fit tool are the read-only building blocks
        allowed = {"Reading", "LoadSeries", "build_pairs", "nearest_index", "horizon_metrics", "HORIZONS_S"}
        taken = {n.attr for n in ast.walk(self.tree) if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == "fit"}
        self.assertTrue(taken <= allowed, taken - allowed)
        self.assertTrue({"build_pairs", "horizon_metrics", "LoadSeries"} <= taken)

    def test_the_fit_tool_and_other_frozen_files_are_not_written_to(self) -> None:
        self.assertNotIn("score_pi_apps_session", FIT_TOOL.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
