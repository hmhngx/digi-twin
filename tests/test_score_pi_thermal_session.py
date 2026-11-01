"""Tests of scripts/score_pi_thermal_session.py, the scorer of the Pi thermal session
(notes/PI_THERMAL_RULES_2026-10-31.md with the amendments A1 to A6).

Every input here is a FIXTURE built in this file: a synthetic session from a known first-order model, written as the three
logs the scorer reads (the receiver log and the two stimulus logs). No file of notes/_pi_runs/ is opened, and nothing newer
than the 30 Oct run exists for it to open. The scorer is tested against numbers worked out by hand where that is possible
(marked HAND), against the closed form of the generating model (marked MODEL), and against the rules text itself (the
constants are compared with the note). What could not be worked out by hand is cross-checked by a separate script outside
the repository (reported, not part of this file).
"""
from __future__ import annotations

import ast
import contextlib
import hashlib
import importlib.util
import io
import json
import math
import random
import re
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any, Dict, List, NamedTuple, Optional

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "score_pi_thermal_session.py"
RULES_NOTE = ROOT / "notes" / "PI_THERMAL_RULES_2026-10-31.md"
PREDICTOR = ROOT / "twin" / "predictor.py"

RULES_SHA256 = "ed02047f116465d4462488a90744f184c42cd8b1e63febdf794161de67fdad83"
PREDICTOR_SHA256 = "c54351b5e22e92d04ab3e2afdbc85c7f7ef25073512123970cfb11f48f9b7c78"

_spec = importlib.util.spec_from_file_location("score_pi_thermal_session_under_test", SCRIPT)
S = importlib.util.module_from_spec(_spec)
sys.modules["score_pi_thermal_session_under_test"] = S
_spec.loader.exec_module(S)

# --------------------------------------------------------------------------
# The fixture: a synthetic session from a known first-order model
#
#     T_ss(t)   = a + b*c(t) + d*m(t) + bump(phase)       c, m = true cpu and memory load in percent
#     dT/dt     = (T_ss - T) / tau                          solved exactly between load changes
#
# The schedule is the real one (15 holds, 14 rests, the names and the order of the table in section 3 of the rules);
# its durations are scaled down by default so that the tests run fast. The memory instance starts gap_ms after the CPU
# instance and drifts later by the allocation time of every memory hold, as the runbook describes.
# --------------------------------------------------------------------------
READ0_MS = 1_793_400_000_000          # the first reading, Pi clock (an arbitrary instant of the same era as run 1)
MEM_BASE_PCT = 22.0                   # memory_utilization with nothing held (rules, section 3: "a baseline near 22 %")
MEM_PCT_PER_MIB = 0.113               # +11.3 percentage points per 100 MiB (rules, section 3)
HOLD_TABLE = [("h00_c0_m0", 0, 0), ("h01_c0_m200", 0, 200), ("h02_c0_m400", 0, 400), ("h03_c25_m0", 25, 0),
              ("h04_c25_m200", 25, 200), ("h05_c25_m400", 25, 400), ("h06_c50_m200", 50, 200), ("h07_c50_m400", 50, 400),
              ("h08_c50_m0", 50, 0), ("h09_c75_m400", 75, 400), ("h10_c75_m0", 75, 0), ("h11_c75_m200", 75, 200),
              ("h12_c100_m0", 100, 0), ("h13_c100_m200", 100, 200), ("h14_c100_m400", 100, 400)]
ALLOC_S = {0: 0.0, 200: 0.37, 400: 0.70}      # seconds to make 200 / 400 MiB resident (run 1: 0.37 s for 200 MiB)

DEFAULTS: Dict[str, Any] = dict(
    hold_s=60, rest_s=30, last_rest_s=60, lead_s=60, tail_s=300, step_ms=3000, gap_ms=2300,
    a=42.0, b=0.18, d=0.04, tau=45.0, t_init=47.0, noise_sd=0.0, jitter_ms=0, seed=1,
    bump={}, cpu_stop_at_s=None, cpu_end_reason="thermal-limit", mem_stop_at_s=None, mem_end_reason="SIGINT",
    drop_cpu_seqs=(0,), drop_mem_seqs=(), drop_temp_seqs=(), session_id="sess1", alloc=ALLOC_S)


class Plan(NamedTuple):
    name: str
    kind: str          # hold | rest
    group: int
    cpu: int
    mib: int
    start_s: float     # nominal, seconds after the start of the CPU instance
    dur_s: float


def make_plan(hold_s=60, rest_s=30, last_rest_s=60) -> List[Plan]:
    out, t = [], 0.0
    for g, (name, cpu, mib) in enumerate(HOLD_TABLE):
        out.append(Plan(name, "hold", g, cpu, mib, t, hold_s))
        t += hold_s
        if g > 0:
            dur = last_rest_s if g == 14 else rest_s
            out.append(Plan("rest_h%02d" % g, "rest", g, 0, 0, t, dur))
            t += dur
    return out


class Session:
    """Everything one fixture holds: the three logs as lists of records, and the truth they were made from."""

    def __init__(self, **kw: Any) -> None:
        for key in kw:
            assert key in DEFAULTS, key
        self.k = dict(DEFAULTS, **kw)
        k = self.k
        self.plan = make_plan(k["hold_s"], k["rest_s"], k["last_rest_s"])
        self.stim0_ms = READ0_MS + int(round(k["lead_s"] * 1000))
        self._mem_schedule()
        self._truth_functions()
        self._readings()
        self._receiver_records()
        self.cpu_events = self._stim_events("cpu")
        self.mem_events = self._stim_events("mem")

    # ---- the memory instance's own timeline: starts gap later, drifts by the allocation time
    def _mem_schedule(self) -> None:
        k, drift, self.mem_plan = self.k, 0.0, []
        for p in self.plan:
            alloc = k["alloc"][p.mib] if p.kind == "hold" else 0.0
            start = p.start_s + k["gap_ms"] / 1000.0 + drift
            self.mem_plan.append(dict(plan=p, alloc=alloc, start_s=start, end_s=start + alloc + p.dur_s,
                                      hold_from_s=start + alloc))
            drift += alloc

    def cpu_stop(self) -> Optional[float]:
        return self.k["cpu_stop_at_s"]

    def _truth_functions(self) -> None:
        k = self.k

        def cpu_level(t: float) -> float:
            stop = k["cpu_stop_at_s"]
            if stop is not None and t >= stop:
                return 0.0
            for p in self.plan:
                if p.start_s <= t < p.start_s + p.dur_s:
                    return float(p.cpu)
            return 0.0

        def mem_level(t: float) -> float:
            stop = k["mem_stop_at_s"]
            for e in self.mem_plan:
                if stop is not None and e["start_s"] >= stop:
                    break
                if e["hold_from_s"] <= t < e["end_s"] and e["plan"].mib:
                    if stop is not None and t >= stop:
                        return MEM_BASE_PCT
                    return MEM_BASE_PCT + MEM_PCT_PER_MIB * e["plan"].mib
            return MEM_BASE_PCT

        def bump(t: float) -> float:
            for p in self.plan:
                if p.start_s <= t < p.start_s + p.dur_s:
                    return float(k["bump"].get(p.name, 0.0))
            return 0.0

        self.cpu_level, self.mem_level, self.bump_at = cpu_level, mem_level, bump
        points = {0.0}
        for p in self.plan:
            points.update((p.start_s, p.start_s + p.dur_s))
        for e in self.mem_plan:
            points.update((e["start_s"], e["hold_from_s"], e["end_s"]))
        for s in (k["cpu_stop_at_s"], k["mem_stop_at_s"]):
            if s is not None:
                points.add(s)
        self.breakpoints = sorted(points)

    def cpu_window_mean(self, t: float, window_s: float = 3.0) -> float:
        """cpu_utilization of a reading at t: the mean true cpu load over the 3 s before it (exact, piecewise constant)."""
        lo, total = t - window_s, 0.0
        edges = [lo] + [b for b in self.breakpoints if lo < b < t] + [t]
        for u, v in zip(edges, edges[1:]):
            total += self.cpu_level((u + v) / 2.0) * (v - u)
        return total / window_s

    def tss(self, t: float) -> float:
        k = self.k
        return k["a"] + k["b"] * self.cpu_level(t) + k["d"] * self.mem_level(t) + self.bump_at(t)

    # ---- readings
    def _readings(self) -> None:
        k, rng = self.k, random.Random(self.k["seed"])
        total_s = self.plan[-1].start_s + self.plan[-1].dur_s + sum(e["alloc"] for e in self.mem_plan)
        n = int(math.ceil((k["lead_s"] + total_s + k["tail_s"]) * 1000.0 / k["step_ms"])) + 1
        self.times_ms = []
        for i in range(n):
            jit = rng.randint(-k["jitter_ms"], k["jitter_ms"]) if k["jitter_ms"] and i else 0
            self.times_ms.append(READ0_MS + i * k["step_ms"] + jit)
        # the true temperature at each reading, advanced exactly across every change of load
        temps, cursor, temp = [], None, k["t_init"]
        for t_ms in self.times_ms:
            t = (t_ms - self.stim0_ms) / 1000.0           # seconds after the start of the CPU instance
            if cursor is not None:
                edges = [cursor] + [b for b in self.breakpoints if cursor < b < t] + [t]
                for u, v in zip(edges, edges[1:]):
                    ss = self.tss((u + v) / 2.0)
                    temp = ss + (temp - ss) * math.exp(-(v - u) / k["tau"])
            cursor = t
            temps.append(temp)
        self.true_temps = temps
        self.temps = [T + (rng.gauss(0.0, k["noise_sd"]) if k["noise_sd"] else 0.0) for T in temps]

    def _receiver_records(self) -> None:
        k = self.k
        recs: List[Dict[str, Any]] = [{"type": "start", "started_at_ms": READ0_MS - 1000, "protocol": 1, "dry_run": False}]
        for i, t_ms in enumerate(self.times_ms):
            t = (t_ms - self.stim0_ms) / 1000.0
            meas: Dict[str, Any] = {}
            if i not in k["drop_temp_seqs"]:
                meas["cpu_temperature_c"] = {"value": self.temps[i], "measured_at_ms": t_ms}
            if i not in k["drop_cpu_seqs"]:
                meas["cpu_utilization"] = {"value": self.cpu_window_mean(t), "measured_at_ms": t_ms - 1, "window_ms": 3000}
            if i not in k["drop_mem_seqs"]:
                meas["memory_utilization"] = {"value": self.mem_level(t), "measured_at_ms": t_ms - 2}
            recs.append({"type": "sample", "session_id": k["session_id"], "seq": i, "status": "applied", "missed": 0,
                         "sent_at_ms": t_ms + 5, "received_at_ms": t_ms + 40, "ditto": "ok", "measurements": meas})
        self.receiver_records = recs

    # ---- the stimulus logs
    def _stim_events(self, which: str) -> List[Dict[str, Any]]:
        k = self.k
        stop = k["cpu_stop_at_s"] if which == "cpu" else k["mem_stop_at_s"]
        reason = k["cpu_end_reason"] if which == "cpu" else k["mem_end_reason"]

        def ms(sec: float) -> int:
            return self.stim0_ms + int(round(sec * 1000))

        events: List[Dict[str, Any]] = [{
            "type": "start", "format": 1, "seed": None, "order": [p.name for p in self.plan],
            "n_workers": 4 if which == "cpu" else 0, "n_cpus": 4, "pinned_cpus": [0, 1, 2, 3] if which == "cpu" else None,
            "total_s": sum(p.dur_s for p in self.plan), "reserve_mib": 200, "max_temp_c": 80.0, "vmrss_kib_baseline": 17024,
            "t_epoch_ms": ms(-0.01 if which == "cpu" else k["gap_ms"] / 1000.0 - 0.01), "t_mono_ns": 1}]
        completed = 0
        for index, e in enumerate(self.mem_plan):
            p = e["plan"]
            if which == "cpu":
                s, end, level, kind = p.start_s, p.start_s + p.dur_s, p.cpu if p.kind == "hold" else 0, "cpu" if (p.kind == "hold" and p.cpu) else "idle"
                alloc = 0.0
            else:
                s, end, alloc = e["start_s"], e["end_s"], e["alloc"]
                level, kind = (p.mib, "mem") if (p.kind == "hold" and p.mib) else (0, "idle")
            if stop is not None and s >= stop:
                break
            interrupted = stop is not None and end > stop
            if interrupted:
                end = stop
            events.append({"type": "phase_start", "index": index, "name": p.name, "kind": kind, "level": level,
                           "duration_s": p.dur_s, "t_epoch_ms": ms(s), "t_mono_ns": 2})
            wall = end - s
            ev: Dict[str, Any] = {"type": "phase_end", "index": index, "name": p.name, "kind": kind, "level": level,
                                  "status": "interrupted" if interrupted else "completed", "wall_s": wall,
                                  "worker_duty": [level / 100.0] * 4 if which == "cpu" else None,
                                  "achieved_total_percent": float(level) if which == "cpu" else None,
                                  "vmrss_kib_mid": None, "mem_alloc_mib": None, "mem_available_kib_at_start": None,
                                  "mem_alloc_wall_s": None, "t_epoch_ms": ms(end), "t_mono_ns": 3}
            if which == "mem" and kind == "mem":
                ev.update(vmrss_kib_mid=17024 + level * 1024, mem_alloc_mib=level, mem_available_kib_at_start=714868,
                          mem_alloc_wall_s=alloc)
            events.append(ev)
            if interrupted:
                break
            completed += 1
        last_t = events[-1]["t_epoch_ms"]
        events.append({"type": "end", "reason": reason if stop is not None else "completed", "phases_completed": completed,
                       "t_epoch_ms": last_t, "t_mono_ns": 4})
        return events

    # ---- facts used by the tests
    def hold(self, name: str) -> Plan:
        return next(p for p in self.plan if p.name == name)


def jsonl_bytes(records: List[Dict[str, Any]]) -> bytes:
    return ("\n".join(json.dumps(r, separators=(",", ":")) for r in records) + "\n").encode("utf-8")


class Files(NamedTuple):
    dir: Path
    receiver: Path
    cpu: Path
    mem: Path


def write_files(directory: Path, session: Session, nul: int = 0, prefix: str = "") -> Files:
    """Writes the three logs; nul > 0 appends that many NUL bytes to each (the padding seen at the end of a log)."""
    paths = []
    for stem, records in (("receiver", session.receiver_records), ("stimulus_cpu", session.cpu_events),
                          ("stimulus_mem", session.mem_events)):
        path = directory / ("%s%s.jsonl" % (prefix, stem))
        path.write_bytes(jsonl_bytes(records) + b"\x00" * nul)
        paths.append(path)
    return Files(directory, *paths)


def sha_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class TmpCase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)

    def files(self, session: Optional[Session] = None, **kw: Any) -> Files:
        return write_files(self.dir, session or Session(), **kw)

    def raw(self, name: str, data: bytes) -> Path:
        path = self.dir / name
        path.write_bytes(data)
        return path


# --------------------------------------------------------------------------
# Hand-made records for the reader tests
# --------------------------------------------------------------------------
def sample(seq: int, t_ms: int, temp: Any = 50.0, cpu: Any = 10.0, mem: Any = 30.0, **extra: Any) -> Dict[str, Any]:
    meas: Dict[str, Any] = {}
    if temp is not None:
        meas["cpu_temperature_c"] = {"value": temp, "measured_at_ms": t_ms}
    if cpu is not None:
        meas["cpu_utilization"] = {"value": cpu, "measured_at_ms": t_ms - 1}
    if mem is not None:
        meas["memory_utilization"] = {"value": mem, "measured_at_ms": t_ms - 2}
    rec = {"type": "sample", "session_id": "s", "seq": seq, "status": "applied", "sent_at_ms": t_ms + 5, "measurements": meas}
    rec.update(extra)
    return rec


# ==========================================================================
# Section 0: the files, the bytes, NUL padding
# ==========================================================================
class FixtureSanityTests(unittest.TestCase):
    """The fixture itself, before anything is scored with it."""

    def test_the_plan_is_the_29_phases_of_the_real_schedule_in_the_real_order(self):
        plan = make_plan(300, 120, 300)
        self.assertEqual(len(plan), 29)
        self.assertEqual(plan[0].name, "h00_c0_m0")
        self.assertEqual(plan[-1].name, "rest_h14")
        self.assertEqual(sum(p.dur_s for p in plan), 6360)
        real = json.loads((ROOT / "pi" / "stimulus_schedule.thermal_cpu.json").read_text(encoding="utf-8"))["phases"]
        self.assertEqual([p.name for p in plan], [p["name"] for p in real])
        self.assertEqual([p.dur_s for p in plan], [p["duration_s"] for p in real])

    def test_the_hold_table_agrees_with_the_cpu_and_memory_levels_of_the_real_files(self):
        cpu = {p["name"]: p for p in json.loads((ROOT / "pi" / "stimulus_schedule.thermal_cpu.json").read_text(encoding="utf-8"))["phases"]}
        mem = {p["name"]: p for p in json.loads((ROOT / "pi" / "stimulus_schedule.thermal_mem.json").read_text(encoding="utf-8"))["phases"]}
        for name, c, m in HOLD_TABLE:
            self.assertEqual(cpu[name].get("level", 0) if cpu[name]["kind"] == "cpu" else 0, c, name)
            self.assertEqual(mem[name].get("level", 0) if mem[name]["kind"] == "mem" else 0, m, name)

    def test_the_rules_note_and_the_predictor_are_the_versions_this_scorer_is_written_against(self):
        self.assertEqual(sha_of(RULES_NOTE), RULES_SHA256)
        self.assertEqual(sha_of(PREDICTOR), PREDICTOR_SHA256)

    def test_a_noise_free_reading_obeys_the_generating_model_between_two_readings_in_one_segment(self):
        s = Session()
        i = next(n for n, t in enumerate(s.times_ms) if t == s.stim0_ms + int(s.hold("h12_c100_m0").start_s * 1000) + 12000)
        c, m = s.cpu_window_mean((s.times_ms[i] - s.stim0_ms) / 1000.0), s.mem_level((s.times_ms[i] - s.stim0_ms) / 1000.0)
        self.assertAlmostEqual(c, 100.0)
        self.assertAlmostEqual(m, MEM_BASE_PCT)
        tss = s.k["a"] + s.k["b"] * c + s.k["d"] * m
        h = (s.times_ms[i + 5] - s.times_ms[i]) / 1000.0
        self.assertAlmostEqual(s.temps[i + 5], tss + (s.temps[i] - tss) * math.exp(-h / s.k["tau"]), places=9)

    def test_the_memory_instance_starts_gap_later_and_drifts_by_the_allocation_times(self):
        s = Session(gap_ms=2300)
        starts = {e["plan"].name: e["start_s"] for e in s.mem_plan}
        self.assertAlmostEqual(starts["h00_c0_m0"], 2.3)
        self.assertAlmostEqual(starts["h02_c0_m400"], s.hold("h02_c0_m400").start_s + 2.3 + 0.37)


class NulAndBytesTests(TmpCase):
    def test_strip_nul_removes_every_nul_byte_and_counts_them(self):
        self.assertEqual(S.strip_nul(b"ab\x00\x00c\x00"), (b"abc", 3))
        self.assertEqual(S.strip_nul(b"abc"), (b"abc", 0))
        self.assertEqual(S.strip_nul(b"\x00" * 7), (b"", 7))

    def test_read_log_counts_the_nul_padding_hashes_the_original_bytes_and_leaves_the_file_alone(self):
        data = jsonl_bytes([{"type": "x", "n": 1}, {"type": "y", "n": 2}]) + b"\x00" * 40
        path = self.raw("a.jsonl", data)
        before = path.stat().st_mtime_ns
        log = S.read_log(path, "test log")
        self.assertEqual(log.nul_bytes, 40)
        self.assertEqual(log.sha256, hashlib.sha256(data).hexdigest())
        self.assertEqual(log.size, len(data))
        self.assertEqual([obj["n"] for _, obj in log.records], [1, 2])
        self.assertEqual(path.read_bytes(), data)
        self.assertEqual(path.stat().st_mtime_ns, before)

    def test_nul_bytes_inside_a_record_are_removed_too_and_a_clean_file_has_a_count_of_zero(self):
        text = json.dumps({"type": "x", "v": 1}).encode()
        path = self.raw("b.jsonl", text[:6] + b"\x00\x00" + text[6:] + b"\n")
        log = S.read_log(path, "test log")
        self.assertEqual((log.nul_bytes, log.records[0][1]["v"]), (2, 1))
        self.assertEqual(S.read_log(self.raw("c.jsonl", text + b"\n"), "test log").nul_bytes, 0)

    def test_a_malformed_line_is_an_input_error_that_names_the_file_and_the_line(self):
        good = json.dumps({"type": "x"}).encode()
        cases = {
            "not json": good + b"\nnot json at all\n",
            "not an object": good + b"\n[1, 2]\n",
            "blank": good + b"\n\n" + good + b"\n",
            "bad utf8": good + b"\n\xff\xfe\n",
            "nan": good + b'\n{"type": "x", "v": NaN}\n',
            "truncated last line": good + b'\n{"type": "sam',
        }
        for label, data in cases.items():
            path = self.raw("m_%s.jsonl" % label.replace(" ", "_"), data)
            with self.assertRaises(S.InputError, msg=label) as ctx:
                S.read_log(path, "receiver log")
            self.assertIn("line 2", str(ctx.exception), label)
            if label == "blank":
                self.assertIn("blank line", str(ctx.exception), label)
            if label == "nan":
                self.assertIn("non-finite", str(ctx.exception), label)
            self.assertIn("m_%s.jsonl" % label.replace(" ", "_"), str(ctx.exception), label)

    def test_a_line_made_only_of_nul_bytes_is_blank_after_stripping_and_is_an_error_but_trailing_padding_is_not(self):
        good = json.dumps({"type": "x"}).encode()
        with self.assertRaises(S.InputError):
            S.read_log(self.raw("d.jsonl", good + b"\n" + b"\x00" * 8 + b"\n" + good + b"\n"), "log")
        S.read_log(self.raw("e.jsonl", good + b"\n" + b"\x00" * 8), "log")      # padding after a complete last line

    def test_a_missing_file_is_an_input_error(self):
        with self.assertRaises(S.InputError):
            S.read_log(self.dir / "nope.jsonl", "receiver log")


# ==========================================================================
# Section 2: the receiver log, real readings
# ==========================================================================
class ReceiverTests(TmpCase):
    def load(self, records: List[Dict[str, Any]], name: str = "r.jsonl") -> Any:
        return S.load_receiver(self.raw(name, jsonl_bytes(records)))

    def test_a_reading_is_real_only_if_the_entry_exists_the_value_is_a_finite_number_and_the_time_is_an_integer(self):
        recs = [sample(0, 1000, temp=50.0), sample(1, 4000, temp=True), sample(2, 7000, temp="51"), sample(3, 10000, temp=None),
                sample(4, 13000, temp=52.0), sample(5, 16000, temp=53.0)]
        recs[5]["measurements"]["cpu_temperature_c"]["measured_at_ms"] = 16000.5
        recs.append(sample(6, 19000, temp=54.0))
        recs[3]["measurements"]["cpu_temperature_c"] = "x"
        rx = self.load(recs)
        self.assertEqual([p.temp for p in rx.points], [50.0, 52.0, 54.0])
        self.assertEqual(rx.unusable["cpu_temperature_c"], 4)         # bool, string, entry that is not an object, float time
        self.assertEqual(rx.absent["cpu_temperature_c"], 0)

    def test_an_absent_feature_is_counted_apart_from_an_unusable_one(self):
        rx = self.load([sample(0, 1000), sample(1, 4000, cpu=None), sample(2, 7000, mem=None), sample(3, 10000, cpu=None, mem=None)])
        self.assertEqual((rx.absent["cpu_utilization"], rx.absent["memory_utilization"]), (2, 2))
        self.assertEqual([(p.cpu, p.mem) for p in rx.points], [(10.0, 30.0), (None, 30.0), (10.0, None), (None, None)])

    def test_a_point_carries_the_load_of_its_own_sample_only(self):
        rx = self.load([sample(0, 1000, cpu=11.0, mem=31.0), sample(1, 4000, cpu=12.0, mem=32.0)])
        self.assertEqual([(p.t_ms, p.temp, p.cpu, p.mem, p.seq) for p in rx.points], [(1000, 50.0, 11.0, 31.0, 0), (4000, 50.0, 12.0, 32.0, 1)])
        self.assertEqual([(r.t_ms, r.value) for r in rx.cpu_readings], [(999, 11.0), (3999, 12.0)])
        self.assertEqual([(r.t_ms, r.value) for r in rx.mem_readings], [(998, 31.0), (3998, 32.0)])

    def test_the_time_axis_is_measured_at_ms_not_sent_at_ms_or_received_at_ms(self):
        rec = sample(0, 1000, received_at_ms=999999)
        rec["sent_at_ms"] = 123456
        self.assertEqual(self.load([rec]).points[0].t_ms, 1000)

    def test_records_that_are_not_samples_are_ignored_and_counted(self):
        rx = self.load([{"type": "start", "started_at_ms": 1}, {"type": "probe_served", "t1": 1}, {"type": "probe_served"}, sample(0, 1000)])
        self.assertEqual(rx.ignored, {"start": 1, "probe_served": 2})
        self.assertEqual(rx.sample_count, 1)

    def test_a_log_without_a_sample_is_an_error(self):
        with self.assertRaises(S.InputError):
            self.load([{"type": "start"}])

    def test_two_session_ids_are_an_error_because_the_rules_do_not_say_how_to_join_them(self):
        a, b = sample(0, 1000), sample(1, 4000)
        b["session_id"] = "other"
        with self.assertRaises(S.InputError) as ctx:
            self.load([a, b])
        self.assertIn("session", str(ctx.exception))

    def test_a_repeated_seq_is_an_error(self):
        with self.assertRaises(S.InputError):
            self.load([sample(0, 1000), sample(1, 4000), sample(1, 7000)])

    def test_a_sample_without_an_integer_seq_or_sent_at_ms_or_a_measurements_object_or_a_session_id_is_an_error(self):
        for key, bad in (("seq", "1"), ("seq", 1.5), ("seq", True), ("sent_at_ms", None), ("measurements", []), ("session_id", "")):
            rec = sample(0, 1000)
            rec[key] = bad
            with self.assertRaises(S.InputError, msg=(key, bad)):
                self.load([rec])
        rec = sample(0, 1000)
        del rec["seq"]
        with self.assertRaises(S.InputError):
            self.load([rec])

    def test_temperature_times_that_do_not_strictly_increase_in_seq_order_are_an_error(self):
        with self.assertRaises(S.InputError):
            self.load([sample(0, 4000), sample(1, 4000)])
        with self.assertRaises(S.InputError):
            self.load([sample(0, 4000), sample(1, 1000)])

    def test_samples_are_read_in_seq_order_whatever_their_order_in_the_file(self):
        rx = self.load([sample(2, 7000, temp=52.0), sample(0, 1000, temp=50.0), sample(1, 4000, temp=51.0)])
        self.assertEqual([p.temp for p in rx.points], [50.0, 51.0, 52.0])

    def test_a_gap_in_seq_is_not_an_error_it_is_counted_as_missing_samples(self):
        rx = self.load([sample(0, 1000), sample(1, 4000), sample(5, 16000)])
        self.assertEqual((rx.seq_first, rx.seq_last, rx.missing_seqs), (0, 5, 3))

    def test_gaps_between_messages_are_listed_only_when_strictly_above_10_s_by_sent_at_ms(self):
        rx = self.load([sample(0, 1000), sample(1, 11000), sample(2, 21001), sample(3, 24001)])
        self.assertEqual(rx.gaps, [(1, 2, 10001)])         # 10000 ms exactly is not above 10 s
        self.assertEqual(rx.max_gap_ms, 10001)

    def test_sent_at_ms_going_backwards_is_not_an_error_and_is_not_a_gap(self):
        rx = self.load([sample(0, 4000), sample(1, 7000, sent_at_ms=100)])
        self.assertEqual(rx.gaps, [])

    def test_the_nul_padding_of_the_receiver_log_is_counted_and_the_result_is_the_same(self):
        recs = [sample(0, 1000), sample(1, 4000)]
        clean = S.load_receiver(self.raw("c.jsonl", jsonl_bytes(recs)))
        padded = S.load_receiver(self.raw("p.jsonl", jsonl_bytes(recs) + b"\x00" * 50))
        self.assertEqual((clean.nul_bytes, padded.nul_bytes), (0, 50))
        self.assertEqual(clean.points, padded.points)
        self.assertNotEqual(clean.sha256, padded.sha256)

    def test_the_fixture_session_loads_with_every_temperature_and_a_first_sample_without_cpu_utilization(self):
        s = Session()
        rx = S.load_receiver(write_files(self.dir, s).receiver)
        self.assertEqual(len(rx.points), len(s.times_ms))
        self.assertIsNone(rx.points[0].cpu)
        self.assertEqual(rx.absent["cpu_utilization"], 1)
        self.assertTrue(all(p.cpu is not None for p in rx.points[1:]))
        self.assertEqual(rx.gaps, [])


# ==========================================================================
# Section 2/4: the stimulus logs
# ==========================================================================
class StimulusLoaderTests(TmpCase):
    def test_a_complete_log_is_read_into_phases_with_times_status_and_the_end_event(self):
        s = Session()
        cpu = S.load_stimulus(write_files(self.dir, s).cpu, "cpu stimulus log")
        self.assertEqual(len(cpu.phases), 29)
        self.assertEqual(cpu.phases[0].name, "h00_c0_m0")
        self.assertEqual(cpu.phases[0].start_ms, s.stim0_ms)
        self.assertEqual(cpu.phases[0].end_ms, s.stim0_ms + 60000)
        self.assertEqual({p.status for p in cpu.phases}, {"completed"})
        self.assertEqual((cpu.end_reason, cpu.phases_completed), ("completed", 29))
        self.assertEqual(cpu.order, [p.name for p in s.plan])
        self.assertEqual((cpu.start["n_cpus"], cpu.start["pinned_cpus"]), (4, [0, 1, 2, 3]))

    def test_the_memory_log_keeps_mem_alloc_wall_s_of_the_phase_end(self):
        s = Session()
        mem = S.load_stimulus(write_files(self.dir, s).mem, "memory stimulus log")
        by_name = {p.name: p for p in mem.phases}
        self.assertAlmostEqual(by_name["h02_c0_m400"].end_event["mem_alloc_wall_s"], 0.70)
        self.assertIsNone(by_name["rest_h02"].end_event["mem_alloc_wall_s"])

    def test_the_nul_padding_of_a_stimulus_log_is_counted(self):
        s = Session()
        f = write_files(self.dir, s, nul=33)
        self.assertEqual(S.load_stimulus(f.cpu, "cpu stimulus log").nul_bytes, 33)

    def test_a_log_without_an_end_event_has_no_reason_and_ends_at_its_last_timestamp(self):
        s = Session()
        events = s.cpu_events[:-1]
        path = self.raw("c.jsonl", jsonl_bytes(events))
        log = S.load_stimulus(path, "cpu stimulus log")
        self.assertIsNone(log.end_reason)
        self.assertIsNone(log.end_ms)
        self.assertEqual(log.last_event_ms, events[-1]["t_epoch_ms"])

    def test_a_phase_start_without_a_phase_end_is_read_as_an_open_phase(self):
        s = Session()
        events = [e for e in s.cpu_events if not (e["type"] == "phase_end" and e["name"] == "h03_c25_m0")][:12]
        log = S.load_stimulus(self.raw("c.jsonl", jsonl_bytes(events)), "cpu stimulus log")
        last = log.phases[-1]
        self.assertIsNone(last.end_ms)
        self.assertIsNone(last.status)

    def test_warning_and_refused_events_are_kept_and_unknown_types_are_counted(self):
        s = Session()
        events = list(s.cpu_events)
        events.insert(3, {"type": "warning", "message": "temperature unreadable", "t_epoch_ms": s.stim0_ms + 5})
        events.insert(4, {"type": "phase_refused", "index": 9, "name": "h09_c75_m400", "reason": "memory", "t_epoch_ms": s.stim0_ms + 6})
        events.insert(5, {"type": "mystery", "t_epoch_ms": s.stim0_ms + 7})
        log = S.load_stimulus(self.raw("c.jsonl", jsonl_bytes(events)), "cpu stimulus log")
        self.assertEqual(len(log.warnings), 1)
        self.assertEqual(log.refused[0]["name"], "h09_c75_m400")
        self.assertEqual(log.other, {"mystery": 1})

    def test_a_phase_name_that_is_neither_a_hold_nor_a_rest_of_the_thermal_schedule_is_an_error_so_a_rehearsal_log_is_refused(self):
        s = Session()
        events = [dict(e, name="x01_c25_m100") if e.get("name") == "h01_c0_m200" else e for e in s.cpu_events]
        with self.assertRaises(S.InputError) as ctx:
            S.load_stimulus(self.raw("c.jsonl", jsonl_bytes(events)), "cpu stimulus log")
        self.assertIn("x01_c25_m100", str(ctx.exception))

    def test_two_phase_starts_with_one_name_are_an_error(self):
        s = Session()
        events = list(s.cpu_events)
        events.insert(3, dict(events[1]))
        with self.assertRaises(S.InputError):
            S.load_stimulus(self.raw("c.jsonl", jsonl_bytes(events)), "cpu stimulus log")

    def test_a_phase_event_without_an_integer_time_or_a_string_name_is_an_error(self):
        s = Session()
        for key, bad in (("t_epoch_ms", "1"), ("t_epoch_ms", None), ("t_epoch_ms", 1.5), ("name", 4)):
            events = [dict(e, **{key: bad}) if e["type"] == "phase_start" and e["name"] == "h01_c0_m200" else e for e in s.cpu_events]
            with self.assertRaises(S.InputError, msg=(key, bad)):
                S.load_stimulus(self.raw("c.jsonl", jsonl_bytes(events)), "cpu stimulus log")

    def test_a_phase_end_with_no_phase_start_is_an_error(self):
        s = Session()
        events = [e for e in s.cpu_events if not (e["type"] == "phase_start" and e["name"] == "h01_c0_m200")]
        with self.assertRaises(S.InputError):
            S.load_stimulus(self.raw("c.jsonl", jsonl_bytes(events)), "cpu stimulus log")

    def test_phase_starts_must_be_in_time_order(self):
        s = Session()
        events = [dict(e, t_epoch_ms=e["t_epoch_ms"] - 10_000_000) if e["type"] == "phase_start" and e["name"] == "h05_c25_m400" else e for e in s.cpu_events]
        with self.assertRaises(S.InputError):
            S.load_stimulus(self.raw("c.jsonl", jsonl_bytes(events)), "cpu stimulus log")

    def test_the_group_of_a_phase_is_the_number_in_its_name_for_a_hold_and_for_its_rest(self):
        self.assertEqual(S.group_of("h07_c50_m400"), 7)
        self.assertEqual(S.group_of("rest_h07"), 7)
        self.assertEqual(S.group_of("h00_c0_m0"), 0)
        for bad in ("x00_c0_m0", "rest_x01", "h7_c50_m400", "h07", "idle_start", "", "h15_c0_m0", "rest_h15", "h99_c100_m400"):
            self.assertIsNone(S.group_of(bad), bad)
        self.assertEqual(S.kind_of("h07_c50_m400"), "hold")
        self.assertEqual(S.kind_of("rest_h07"), "rest")


# ==========================================================================
# Section 4: joint windows, joint-valid, the start gap, the trim, the interrupted-instance rule
# ==========================================================================
def stim_logs(case: TmpCase, session: Session, cpu_events=None, mem_events=None):
    cpu_events = session.cpu_events if cpu_events is None else cpu_events
    mem_events = session.mem_events if mem_events is None else mem_events
    cpu = S.load_stimulus(case.raw("sc.jsonl", jsonl_bytes(cpu_events)), "cpu stimulus log")
    mem = S.load_stimulus(case.raw("sm.jsonl", jsonl_bytes(mem_events)), "memory stimulus log") if mem_events is not None else None
    return cpu, mem


def by_name(alignment):
    return {p.name: p for p in alignment.phases}


class JointWindowTests(TmpCase):
    def test_the_joint_window_is_from_the_later_of_the_cpu_start_and_the_mem_start_plus_its_allocation_to_the_earlier_end(self):
        # HAND: h02 starts 150 s into the plan; the memory instance is 2.3 s late plus the 0.37 s allocation of h01 before it;
        # the 400 MiB allocation of h02 itself takes 0.70 s, so the hold starts at 150 + 2.3 + 0.37 + 0.70 = 153.37 s;
        # the CPU phase ends at 210 s, the memory phase at 150 + 2.67 + 0.70 + 60 = 213.37 s: window [153.37, 210) = 56.63 s.
        s = Session()
        jp = by_name(S.align(*stim_logs(self, s)))["h02_c0_m400"]
        self.assertEqual(jp.start_ms, s.stim0_ms + 153370)
        self.assertEqual(jp.end_ms, s.stim0_ms + 210000)
        self.assertAlmostEqual(jp.length_s, 56.63, places=6)
        self.assertAlmostEqual(jp.a_m, 0.70)
        self.assertAlmostEqual(jp.gap_s, 2.67)
        self.assertTrue(jp.valid)
        self.assertEqual(jp.reasons, [])

    def test_a_phase_without_memory_allocation_has_a_zero_allocation_and_starts_at_the_later_start(self):
        s = Session()
        jp = by_name(S.align(*stim_logs(self, s)))["h00_c0_m0"]
        self.assertEqual(jp.a_m, 0.0)
        self.assertEqual(jp.start_ms, s.stim0_ms + 2300)             # the memory start (CPU started first)
        self.assertAlmostEqual(jp.length_s, 57.7, places=6)

    def test_if_the_memory_instance_started_first_the_window_starts_at_the_cpu_start(self):
        # HAND: gap -5 s: the window is [s_c, e_m) = 55 s, 55 >= 60 - 15, valid
        s = Session(gap_ms=-5000, alloc={0: 0.0, 200: 0.0, 400: 0.0})
        jp = by_name(S.align(*stim_logs(self, s)))["h03_c25_m0"]
        self.assertEqual(jp.start_ms, jp.s_c)
        self.assertEqual(jp.end_ms, jp.e_m)
        self.assertAlmostEqual(jp.length_s, 55.0)
        self.assertAlmostEqual(jp.gap_s, -5.0)
        self.assertTrue(jp.valid)

    def test_the_start_gap_of_every_phase_and_its_change_from_phase_to_phase_are_reported(self):
        # HAND: the gap is 2.3 s until the first memory hold; h01 (200 MiB) makes every later phase 0.37 s later; h02 adds 0.70
        al = S.align(*stim_logs(self, Session()))
        ph = by_name(al)
        self.assertAlmostEqual(ph["h00_c0_m0"].gap_s, 2.3)
        self.assertAlmostEqual(ph["h01_c0_m200"].gap_s, 2.3)
        self.assertAlmostEqual(ph["rest_h01"].gap_s, 2.67)
        self.assertAlmostEqual(ph["rest_h01"].gap_change_s, 0.37)
        self.assertAlmostEqual(ph["h02_c0_m400"].gap_change_s, 0.0)
        self.assertAlmostEqual(ph["rest_h02"].gap_s, 3.37)
        self.assertAlmostEqual(ph["rest_h02"].gap_change_s, 0.70)
        self.assertIsNone(ph["h00_c0_m0"].gap_change_s)           # the first phase has no earlier phase to change from

    def test_the_phases_are_listed_in_the_order_of_the_plan(self):
        s = Session()
        self.assertEqual([p.name for p in S.align(*stim_logs(self, s)).phases], [p.name for p in s.plan])


class JointValidTests(TmpCase):
    def test_every_phase_of_a_clean_session_is_joint_valid_with_a_2_3_s_gap(self):
        al = S.align(*stim_logs(self, Session()))
        self.assertEqual(len(al.phases), 29)
        self.assertTrue(all(p.valid for p in al.phases), [(p.name, p.reasons) for p in al.phases if not p.valid])
        self.assertFalse(al.misaligned)
        self.assertEqual(al.first_phase, "h00_c0_m0")
        self.assertAlmostEqual(al.first_gap_s, 2.3)
        self.assertIsNone(al.cpu_interrupted_from)

    def test_a_window_of_exactly_duration_minus_15_s_is_valid_and_one_millisecond_less_is_not(self):
        # HAND: no allocation time, gap 15 s: hold window 60 - 15 = 45 s = 60 - 15 (valid); rest 30 - 15 = 15 s (valid)
        no_alloc = {0: 0.0, 200: 0.0, 400: 0.0}
        al = S.align(*stim_logs(self, Session(gap_ms=15000, alloc=no_alloc)))
        self.assertTrue(all(p.valid for p in al.phases))
        self.assertFalse(al.misaligned)                            # 15 s is not above 15 s
        al = S.align(*stim_logs(self, Session(gap_ms=15001, alloc=no_alloc)))
        self.assertFalse(any(p.valid for p in al.phases))          # every window is now 1 ms short
        self.assertTrue(al.misaligned)

    def test_the_reason_of_a_short_window_names_the_window_and_the_limit(self):
        al = S.align(*stim_logs(self, Session(gap_ms=20000)))
        reasons = " ".join(by_name(al)["h04_c25_m200"].reasons)
        self.assertIn("joint window", reasons)
        self.assertIn("45", reasons)

    def test_a_shortened_memory_phase_makes_that_phase_invalid_and_leaves_the_others(self):
        s = Session(alloc={0: 0.0, 200: 0.0, 400: 0.0})
        for cut_ms, expect in ((16000, False), (15000, True), (12000, True)):
            mem = [dict(e, t_epoch_ms=e["t_epoch_ms"] - cut_ms) if e["type"] == "phase_end" and e["name"] == "h06_c50_m200" else e
                   for e in s.mem_events]
            ph = by_name(S.align(*stim_logs(self, s, mem_events=mem)))
            # HAND: the window is [s_c + 2.3, e_m - cut) with e_m = s_c + 62.3, so its length is 60 - cut; valid if >= 45
            self.assertEqual(ph["h06_c50_m200"].valid, expect, cut_ms)
            self.assertAlmostEqual(ph["h06_c50_m200"].length_s, 60 - cut_ms / 1000.0)
            self.assertTrue(all(p.valid for n, p in ph.items() if n != "h06_c50_m200"))

    def test_a_phase_missing_from_the_memory_log_is_listed_with_its_reason_and_is_not_valid(self):
        s = Session()
        mem = [e for e in s.mem_events if e.get("name") != "h04_c25_m200"]
        ph = by_name(S.align(*stim_logs(self, s, mem_events=mem)))
        self.assertFalse(ph["h04_c25_m200"].valid)
        self.assertIn("memory", " ".join(ph["h04_c25_m200"].reasons))
        self.assertIsNone(ph["h04_c25_m200"].start_ms)
        self.assertTrue(ph["h05_c25_m400"].valid)

    def test_a_phase_with_a_start_but_no_end_in_either_log_is_not_valid(self):
        s = Session()
        cpu = [e for e in s.cpu_events if not (e["type"] == "phase_end" and e["name"] == "h07_c50_m400")]
        mem = [e for e in s.mem_events if not (e["type"] == "phase_end" and e["name"] == "h08_c50_m0")]
        ph = by_name(S.align(*stim_logs(self, s, cpu_events=cpu, mem_events=mem)))
        self.assertFalse(ph["h07_c50_m400"].valid)
        self.assertFalse(ph["h08_c50_m0"].valid)
        self.assertIn("no phase_end", " ".join(ph["h07_c50_m400"].reasons))

    def test_a_phase_end_status_other_than_completed_in_either_log_makes_the_phase_invalid(self):
        s = Session()
        for which in ("cpu", "mem"):
            events = [dict(e, status="error") if e["type"] == "phase_end" and e["name"] == "h09_c75_m400" else e
                      for e in (s.cpu_events if which == "cpu" else s.mem_events)]
            kw = {"cpu_events": events} if which == "cpu" else {"mem_events": events}
            ph = by_name(S.align(*stim_logs(self, s, **kw)))
            self.assertFalse(ph["h09_c75_m400"].valid, which)
            self.assertIn("error", " ".join(ph["h09_c75_m400"].reasons), which)

    def test_the_duration_is_taken_from_the_cpu_log_and_a_missing_duration_makes_the_phase_invalid(self):
        s = Session()
        cpu = [dict(e, duration_s=None) if e["type"] == "phase_start" and e["name"] == "h10_c75_m0" else e for e in s.cpu_events]
        ph = by_name(S.align(*stim_logs(self, s, cpu_events=cpu)))
        self.assertFalse(ph["h10_c75_m0"].valid)
        self.assertIn("duration_s", " ".join(ph["h10_c75_m0"].reasons))
        mem = [dict(e, duration_s=None) if e["type"] == "phase_start" and e["name"] == "h11_c75_m200" else e for e in s.mem_events]
        self.assertTrue(by_name(S.align(*stim_logs(self, s, mem_events=mem)))["h11_c75_m200"].valid)   # the CPU log's value is used

    def test_a_memory_phase_end_with_a_non_numeric_allocation_time_is_an_input_error(self):
        s = Session()
        mem = [dict(e, mem_alloc_wall_s="fast") if e["type"] == "phase_end" and e["name"] == "h01_c0_m200" else e for e in s.mem_events]
        with self.assertRaises(S.InputError):
            S.align(*stim_logs(self, s, mem_events=mem))

    def test_an_absent_or_null_allocation_time_counts_as_zero(self):
        s = Session()
        mem = [{k: v for k, v in e.items() if k != "mem_alloc_wall_s"} if e["type"] == "phase_end" and e["name"] == "h01_c0_m200" else e
               for e in s.mem_events]
        self.assertEqual(by_name(S.align(*stim_logs(self, s, mem_events=mem)))["h01_c0_m200"].a_m, 0.0)


class MisalignedTests(TmpCase):
    def test_a_first_phase_gap_above_15_s_makes_the_session_misaligned_and_says_so(self):
        al = S.align(*stim_logs(self, Session(gap_ms=15001, alloc={0: 0.0, 200: 0.0, 400: 0.0})))
        self.assertTrue(al.misaligned)
        self.assertAlmostEqual(al.first_gap_s, 15.001)
        self.assertIn("15", al.misaligned_reason)

    def test_a_gap_of_minus_20_s_is_read_as_a_gap_of_20_s_so_the_session_is_misaligned(self):
        al = S.align(*stim_logs(self, Session(gap_ms=-20000)))
        self.assertTrue(al.misaligned)
        self.assertAlmostEqual(al.first_gap_s, -20.0)

    def test_no_memory_log_means_misaligned_no_gap_and_no_valid_phase(self):
        s = Session()
        cpu = S.load_stimulus(self.raw("sc.jsonl", jsonl_bytes(s.cpu_events)), "cpu stimulus log")
        al = S.align(cpu, None)
        self.assertTrue(al.misaligned)
        self.assertIsNone(al.first_gap_s)
        self.assertFalse(al.mem_log_given)
        self.assertFalse(any(p.valid for p in al.phases))
        self.assertIn("memory", " ".join(al.phases[0].reasons))

    def test_a_first_phase_that_is_not_in_the_memory_log_has_no_gap_and_the_session_is_misaligned(self):
        s = Session()
        mem = [e for e in s.mem_events if e.get("name") != "h00_c0_m0"]
        al = S.align(*stim_logs(self, s, mem_events=mem))
        self.assertIsNone(al.first_gap_s)
        self.assertTrue(al.misaligned)

    def test_a_well_aligned_session_is_not_misaligned(self):
        al = S.align(*stim_logs(self, Session(gap_ms=3000)))
        self.assertFalse(al.misaligned)
        self.assertEqual(al.misaligned_reason, "")


class InterruptedInstanceTests(TmpCase):
    def test_a_cpu_instance_stopped_on_thermal_limit_in_h13_loses_h13_and_everything_after_it(self):
        base = Session()
        s = Session(cpu_stop_at_s=base.hold("h13_c100_m200").start_s + 20.0)
        al = S.align(*stim_logs(self, s))
        ph = by_name(al)
        self.assertEqual(al.cpu_interrupted_from, "h13_c100_m200")
        self.assertTrue(all(ph[p.name].valid for p in s.plan if p.group <= 12), [(p.name, p.reasons) for p in al.phases if not p.valid])
        for name in ("h13_c100_m200", "rest_h13", "h14_c100_m400", "rest_h14"):
            self.assertFalse(ph[name].valid, name)
        self.assertIn("interrupted", " ".join(ph["h13_c100_m200"].reasons))
        # the memory instance did not notice and went on to the end of its schedule: the memory log shows h13 completed
        self.assertEqual(ph["h13_c100_m200"].status_m, "completed")
        self.assertEqual(ph["h13_c100_m200"].status_c, "interrupted")

    def test_rule_6_invalidates_every_phase_from_the_interrupted_one_on_even_when_both_logs_show_a_later_phase_completed(self):
        s = Session()
        cpu = [dict(e, status="interrupted") if e["type"] == "phase_end" and e["name"] == "h05_c25_m400" else e for e in s.cpu_events]
        cpu[-1] = dict(cpu[-1], reason="SIGINT")
        al = S.align(*stim_logs(self, s, cpu_events=cpu))
        ph = by_name(al)
        self.assertEqual(al.cpu_interrupted_from, "h05_c25_m400")
        for p in s.plan:
            if p.group < 5:
                self.assertTrue(ph[p.name].valid, p.name)
        for name in ("h05_c25_m400", "rest_h05", "h06_c50_m200", "h14_c100_m400", "rest_h14"):
            self.assertFalse(ph[name].valid, name)
            self.assertEqual((ph[name].status_c, ph[name].status_m), ("interrupted" if name == "h05_c25_m400" else "completed", "completed"))
        self.assertIn("from the interrupted phase on", " ".join(ph["rest_h14"].reasons))
        self.assertIn("from the interrupted phase on", " ".join(ph["h05_c25_m400"].reasons))          # the interrupted phase itself
        self.assertNotIn("from the interrupted phase on", " ".join(ph["rest_h04"].reasons))             # the one before it
        self.assertIn("SIGINT", " ".join(ph["rest_h14"].reasons))

    def test_a_cpu_log_with_no_end_event_counts_as_not_completed(self):
        s = Session()
        cpu = [e for e in s.cpu_events if e["type"] != "end"]
        cpu = [e for e in cpu if not (e["type"] == "phase_end" and e["name"] == "h11_c75_m200")]
        cpu = [e for e in cpu if e.get("name") not in ("rest_h11", "h12_c100_m0", "rest_h12", "h13_c100_m200", "rest_h13", "h14_c100_m400", "rest_h14")]
        al = S.align(*stim_logs(self, s, cpu_events=cpu))
        self.assertEqual(al.cpu_interrupted_from, "h11_c75_m200")
        self.assertFalse(by_name(al)["h11_c75_m200"].valid)

    def test_a_cpu_end_reason_other_than_completed_with_every_started_phase_completed_invalidates_nothing(self):
        s = Session()
        cpu = list(s.cpu_events)
        cpu[-1] = dict(cpu[-1], reason="SIGINT")
        al = S.align(*stim_logs(self, s, cpu_events=cpu))
        self.assertIsNone(al.cpu_interrupted_from)
        self.assertTrue(all(p.valid for p in al.phases))

    def test_a_memory_instance_stopped_early_loses_the_phases_from_the_one_it_was_in(self):
        base = Session()
        s = Session(mem_stop_at_s=base.hold("h10_c75_m0").start_s + 30.0)
        al = S.align(*stim_logs(self, s))
        ph = by_name(al)
        self.assertIsNone(al.cpu_interrupted_from)
        self.assertTrue(all(ph[p.name].valid for p in s.plan if p.group < 10))
        self.assertFalse(ph["h10_c75_m0"].valid)
        self.assertEqual(ph["h10_c75_m0"].status_m, "interrupted")
        for p in s.plan:
            if p.group > 10:
                self.assertFalse(ph[p.name].valid, p.name)
                self.assertIn("memory", " ".join(ph[p.name].reasons))


class WindowLoadTests(TmpCase):
    def rx(self, cpu_times, mem_times):
        recs = []
        for i, (tc, tm) in enumerate(zip(cpu_times, mem_times)):
            recs.append({"type": "sample", "session_id": "s", "seq": i, "status": "applied", "sent_at_ms": 1000 * i, "measurements": {
                "cpu_temperature_c": {"value": 50.0, "measured_at_ms": 1000 * i + 5},
                "cpu_utilization": {"value": float(10 * (i + 1)), "measured_at_ms": tc},
                "memory_utilization": {"value": float(i + 1), "measured_at_ms": tm}}})
        return S.load_receiver(self.raw("w.jsonl", jsonl_bytes(recs)))

    def test_loads_are_averaged_over_readings_from_6_s_after_the_joint_start_to_the_joint_end_exclusive(self):
        # HAND: joint window [10000, 70000): the readings at 15999 and 70000 are out, 16000 and 69999 are in.
        # cpu values 10,20,30,40 at those times: mean of the two inside = (20 + 30) / 2 = 25;
        # memory values 1,2,3,4 at the same times: (2 + 3) / 2 = 2.5
        rx = self.rx([15999, 16000, 69999, 70000], [15999, 16000, 69999, 70000])
        x, y, nx, ny = S.window_load_means(rx, 10000, 70000)
        self.assertEqual((nx, ny), (2, 2))
        self.assertEqual((x, y), (25.0, 2.5))

    def test_the_trim_is_applied_to_a_fractional_joint_start(self):
        rx = self.rx([16369, 16370, 16371], [16369, 16370, 16371])
        x, _, nx, _ = S.window_load_means(rx, 10370.0, 70000)
        self.assertEqual((nx, x), (2, 25.0))                       # 10370 + 6000 = 16370 is the first included time

    def test_cpu_and_memory_are_averaged_over_their_own_readings(self):
        rx = self.rx([20000, 20001, 20002], [20000, 99999999, 99999999])
        x, y, nx, ny = S.window_load_means(rx, 10000, 70000)
        self.assertEqual((nx, ny), (3, 1))
        self.assertEqual((x, y), (20.0, 1.0))

    def test_a_window_with_no_reading_of_a_load_has_no_mean_for_it(self):
        rx = self.rx([1000, 2000], [1000, 2000])
        self.assertEqual(S.window_load_means(rx, 10000, 70000), (None, None, 0, 0))


# ==========================================================================
# Section 5: the three methods; the fit of method C
# ==========================================================================
def model_pairs(a, b, d, tau, n=240, seed=3, noise=0.0, loads=None):
    """Pairs (h_s, T_o, T_k, c, m) generated EXACTLY by the first-order model (plus optional noise on T_k)."""
    rng = random.Random(seed)
    out = []
    for i in range(n):
        c, m = loads[i % len(loads)] if loads else (rng.uniform(0, 100), rng.uniform(20, 70))
        t_o = rng.uniform(40, 80)
        h = rng.uniform(3, 300)
        tss = a + b * c + d * m
        t_k = tss + (t_o - tss) * math.exp(-h / tau) + (rng.gauss(0, noise) if noise else 0.0)
        out.append((h, t_o, t_k, c, m))
    return out


class CForecastTests(unittest.TestCase):
    def test_hold_last_forecasts_the_origin_reading_at_every_point_of_the_grid(self):
        self.assertEqual(S.method_a_values(61.5), [61.5] * 100)
        self.assertEqual(len(S.GRID_S), 100)
        self.assertEqual((S.GRID_S[0], S.GRID_S[1], S.GRID_S[-1]), (3, 6, 300))

    def test_method_c_is_the_first_order_response_to_the_steady_state_from_the_origin_reading(self):
        # HAND: T_ss = 80 (a = 80, b = d = 0), T_o = 60, tau = 120, h = 120: 80 - 20 * e^-1 = 72.6424111765711...
        self.assertAlmostEqual(S.c_forecast(60.0, 10.0, 20.0, 80.0, 0.0, 0.0, 120.0, 120), 80 - 20 * math.exp(-1), places=12)
        self.assertAlmostEqual(S.c_forecast(60.0, 10.0, 20.0, 80.0, 0.0, 0.0, 120.0, 120), 72.64241117657115, places=10)
        # at h = 0 it is the origin reading, as h -> infinity it is T_ss
        self.assertAlmostEqual(S.c_forecast(60.0, 0, 0, 80.0, 0, 0, 120.0, 0), 60.0)
        self.assertAlmostEqual(S.c_forecast(60.0, 0, 0, 80.0, 0, 0, 120.0, 1e9), 80.0)

    def test_t_ss_is_a_plus_b_c_plus_d_m_with_the_load_of_the_origins_own_sample(self):
        # HAND: a = 30, b = 0.25, d = 0.1, c = 100, m = 50: T_ss = 30 + 25 + 5 = 60; T_o = 60 -> the forecast stays at 60
        for h in (3, 150, 300):
            self.assertAlmostEqual(S.c_forecast(60.0, 100.0, 50.0, 30.0, 0.25, 0.1, 77.0, h), 60.0, places=12)

    def test_the_grid_of_method_c_has_100_points_and_the_alarm_is_the_maximum_over_the_grid_at_75_or_more(self):
        fit = S.Fit(True, 80.0, 0.0, 0.0, 120.0, 0.0, 5, None, "")
        rising = S.c_values(60.0, 0.0, 0.0, fit)                        # toward 80
        self.assertEqual(len(rising), 100)
        self.assertAlmostEqual(rising[-1], 80 - 20 * math.exp(-2.5), places=10)     # HAND: 78.358...
        self.assertTrue(S.alarm(rising))
        low = S.c_values(60.0, 0.0, 0.0, S.Fit(True, 70.0, 0.0, 0.0, 120.0, 0.0, 5, None, ""))
        self.assertAlmostEqual(max(low), 70 - 10 * math.exp(-2.5), places=10)           # HAND: 69.18... < 75
        self.assertFalse(S.alarm(low))
        falling = S.c_values(76.0, 0.0, 0.0, S.Fit(True, 70.0, 0.0, 0.0, 120.0, 0.0, 5, None, ""))
        self.assertAlmostEqual(falling[0], 70 + 6 * math.exp(-3 / 120), places=10)      # HAND: 75.85..., the maximum is at h = 3 s
        self.assertTrue(S.alarm(falling))

    def test_alarm_is_75_0_or_more_compared_on_the_unrounded_value(self):
        self.assertTrue(S.alarm([75.0]))
        self.assertFalse(S.alarm([74.99999999999999]))
        self.assertTrue(S.alarm([10.0, 75.00000000000001, 20.0]))
        self.assertFalse(S.alarm([]))

    def test_c_values_of_an_unusable_fit_do_not_exist(self):
        self.assertIsNone(S.c_values(60.0, 1.0, 1.0, S.Fit(False, None, None, None, None, None, 0, None, "singular")))


class MethodBTests(unittest.TestCase):
    def points(self, n=14):
        return [S.Point(1_000_000 + 3000 * i, 50.0 + 0.5 * i, 10.0, 30.0, i) for i in range(n)]

    def test_b_calls_predict_with_the_last_10_real_readings_now_equal_to_the_origin_time_plus_h_and_the_fixed_node_id(self):
        calls = []

        def spy(history, now, node_id):
            calls.append((list(history), now, node_id))
            return {"cpu_temperature_c": 60.0 + len(calls)}

        pts = self.points()
        log = S.PredictorLog()
        values = S.method_b_values(pts, 12, spy, log)
        self.assertEqual(len(calls), 100)
        self.assertEqual(S.NODE_ID, "backtest:pi")
        history = [(p.t_ms / 1000.0, {"cpu_temperature_c": p.temp}) for p in pts[3:13]]       # 10 readings, ending with the origin's own
        self.assertEqual(len(history), 10)
        for k, (h_arg, now, node) in enumerate(calls):
            self.assertEqual(h_arg, history)
            self.assertEqual(node, "backtest:pi")
            self.assertEqual(now, pts[12].t_ms / 1000.0 + S.GRID_S[k])
        self.assertEqual(values, [61.0 + k for k in range(100)])
        self.assertEqual(log.calls, 100)

    def test_b_is_the_unmodified_predictor_and_agrees_with_a_direct_call(self):
        module = S.load_predictor_module()
        self.assertEqual(Path(module.__file__).resolve(), PREDICTOR.resolve())
        self.assertEqual(hashlib.sha256(PREDICTOR.read_bytes()).hexdigest(), PREDICTOR_SHA256)
        pts = self.points()
        values = S.method_b_values(pts, 11, S.load_predictor(), S.PredictorLog())
        history = [(p.t_ms / 1000.0, {"cpu_temperature_c": p.temp}) for p in pts[2:12]]
        expected = [module.predict(history, pts[11].t_ms / 1000.0 + h, "backtest:pi")["cpu_temperature_c"] for h in S.GRID_S]
        self.assertEqual(values, expected)

    def test_b_has_no_forecast_when_predict_raises_or_returns_nothing_usable_and_says_so(self):
        pts = self.points()
        for label, fn in (("raise", lambda h, n, i: 1 / 0), ("empty", lambda h, n, i: {}), ("nan", lambda h, n, i: {"cpu_temperature_c": float("nan")}),
                          ("bool", lambda h, n, i: {"cpu_temperature_c": True}), ("string", lambda h, n, i: {"cpu_temperature_c": "70"}),
                          ("not a dict", lambda h, n, i: [70.0])):
            log = S.PredictorLog()
            self.assertIsNone(S.method_b_values(pts, 12, fn, log), label)
            self.assertEqual(log.failures, 1, label)
        log = S.PredictorLog()
        S.method_b_values(pts, 12, lambda h, n, i: 1 / 0, log)
        self.assertIn("ZeroDivisionError", log.first_failure)

    def test_b_needs_ten_readings_and_has_no_forecast_for_an_origin_earlier_than_the_10th(self):
        pts = self.points()
        self.assertIsNone(S.method_b_values(pts, 8, lambda h, n, i: {"cpu_temperature_c": 1.0}, S.PredictorLog()))
        self.assertIsNotNone(S.method_b_values(pts, 9, lambda h, n, i: {"cpu_temperature_c": 1.0}, S.PredictorLog()))


class PairBuildingTests(unittest.TestCase):
    def pts(self, n, step_ms=3000, drop_cpu=(), drop_mem=()):
        return [S.Point(i * step_ms, 50.0 + i, None if i in drop_cpu else 10.0 + i, None if i in drop_mem else 20.0 + i, i) for i in range(n)]

    def test_pairs_are_two_readings_in_one_segment_with_the_origin_at_least_6_s_in(self):
        # HAND: 10 readings at 0, 3, ..., 27 s, segment [0, 30 s): origins are the readings from 6 s on (indices 2..9),
        # each paired with every later reading in the segment: 7 + 6 + 5 + 4 + 3 + 2 + 1 + 0 = 28 pairs
        pairs = S.build_pairs(self.pts(10), 0, 30000)
        self.assertEqual(len(pairs), 28)
        self.assertEqual(min(p[0] for p in pairs), 3.0)
        self.assertEqual(max(p[0] for p in pairs), 21.0)
        first = pairs[0]
        self.assertEqual(first, (3.0, 52.0, 53.0, 12.0, 22.0))      # (h in s, T_o, T_k, c_o, m_o): origin index 2, target index 3

    def test_a_reading_at_exactly_6_s_is_an_origin_and_one_at_5_999_s_is_not(self):
        pts = [S.Point(5999, 1.0, 1.0, 1.0, 0), S.Point(6000, 2.0, 2.0, 2.0, 1), S.Point(9000, 3.0, 3.0, 3.0, 2)]
        self.assertEqual(S.build_pairs(pts, 0, 30000), [(3.0, 2.0, 3.0, 2.0, 2.0)])
        self.assertEqual(S.build_pairs(pts, 0.5, 30000), [])         # segment start 0.5 s: 6.5 s needed, 6.0 s is too early

    def test_both_samples_must_carry_all_three_features(self):
        # HAND: as above but index 5 has no cpu_utilization: origins 2,3,4,6,7,8,9 and targets without 5:
        # 6 + 5 + 4 + 3 + 2 + 1 + 0 = 21 pairs
        self.assertEqual(len(S.build_pairs(self.pts(10, drop_cpu=(5,)), 0, 30000)), 21)
        self.assertEqual(len(S.build_pairs(self.pts(10, drop_mem=(5,)), 0, 30000)), 21)

    def test_the_target_is_within_300_s_inclusive_and_strictly_after_the_origin(self):
        # HAND: readings every 100 s from 0 to 1000 s, segment [0, 1100 s): origins 100..1000 s; targets 100, 200, 300 s later
        # (300 s is included): origins at 100..700 s have 3 targets each (7 * 3 = 21), 800 s has 2, 900 s has 1, 1000 s has 0: 24
        pairs = S.build_pairs(self.pts(11, step_ms=100000), 0, 1_100_000)
        self.assertEqual(len(pairs), 24)
        self.assertEqual(max(p[0] for p in pairs), 300.0)

    def test_the_segment_end_is_exclusive_for_origins_and_targets(self):
        self.assertEqual(len(S.build_pairs(self.pts(10), 0, 27000)), 21)       # the reading at 27 s is outside [0, 27 s)

    def test_readings_before_the_segment_start_are_not_used_as_origins_or_targets(self):
        pairs = S.build_pairs(self.pts(10), 9000, 30000)       # readings from 9 s on; origins from 15 s on: indices 5..9
        self.assertEqual(len(pairs), 4 + 3 + 2 + 1 + 0)


class TrainingPairsTests(TmpCase):
    def test_training_pairs_come_only_from_joint_valid_training_segments(self):
        s = Session()
        f = write_files(self.dir, s)
        rx, cpu, mem = S.load_receiver(f.receiver), S.load_stimulus(f.cpu, "cpu"), S.load_stimulus(f.mem, "mem")
        by_group = S.training_pairs(rx, S.align(cpu, mem))
        self.assertEqual(sorted(by_group), list(range(13)))             # groups h00 to h12, never h13 or h14
        self.assertTrue(all(len(v) > 0 for v in by_group.values()))
        # a hold missing from the memory log is not joint-valid: its group keeps only the pairs of its rest
        mem2 = [e for e in s.mem_events if e.get("name") != "h04_c25_m200"]
        by_group2 = S.training_pairs(rx, S.align(cpu, S.load_stimulus(self.raw("m2.jsonl", jsonl_bytes(mem2)), "mem")))
        self.assertIn(4, by_group2)
        self.assertLess(len(by_group2[4]), len(by_group[4]))

    def test_a_misaligned_session_with_no_valid_phase_has_no_training_pairs(self):
        s = Session(gap_ms=20000)
        f = write_files(self.dir, s)
        rx, cpu, mem = S.load_receiver(f.receiver), S.load_stimulus(f.cpu, "cpu"), S.load_stimulus(f.mem, "mem")
        self.assertEqual(S.training_pairs(rx, S.align(cpu, mem)), {})


class FitTests(unittest.TestCase):
    def test_a_noise_free_model_on_the_grid_is_recovered_exactly(self):
        # MODEL: the pairs satisfy the first-order response exactly with tau = 45 s (on the grid)
        for tau in (45.0, 120.0, 10.0, 2400.0):
            fit = S.fit_pairs(model_pairs(41.0, 0.19, 0.037, tau))
            self.assertTrue(fit.usable, tau)
            self.assertEqual(fit.tau, tau)
            self.assertAlmostEqual(fit.a, 41.0, places=5)
            self.assertAlmostEqual(fit.b, 0.19, places=6)
            self.assertAlmostEqual(fit.d, 0.037, places=6)
            self.assertLess(fit.sse, 1e-12)
            self.assertEqual(fit.n_pairs, 240)

    def test_the_edge_of_the_grid_is_reported_when_tau_is_the_first_or_the_last_value(self):
        self.assertEqual(S.fit_pairs(model_pairs(41.0, 0.19, 0.037, 10.0)).edge, "first")
        self.assertEqual(S.fit_pairs(model_pairs(41.0, 0.19, 0.037, 2400.0)).edge, "last")
        self.assertIsNone(S.fit_pairs(model_pairs(41.0, 0.19, 0.037, 120.0)).edge)

    def test_a_tau_between_two_grid_values_is_fitted_to_a_neighbour(self):
        fit = S.fit_pairs(model_pairs(41.0, 0.19, 0.037, 100.0))
        self.assertIn(fit.tau, (90.0, 120.0))

    def test_noisy_data_recover_the_parameters_approximately(self):
        fit = S.fit_pairs(model_pairs(41.0, 0.19, 0.037, 120.0, n=3000, noise=0.15, seed=11))
        self.assertTrue(fit.usable)
        self.assertEqual(fit.tau, 120.0)
        self.assertAlmostEqual(fit.a, 41.0, delta=1.5)
        self.assertAlmostEqual(fit.b, 0.19, delta=0.03)
        self.assertAlmostEqual(fit.d, 0.037, delta=0.06)
        self.assertGreater(fit.sse, 0.0)

    def test_the_normal_equations_give_the_least_squares_solution_at_the_chosen_tau(self):
        # HAND/MODEL: at tau* the solution (a, b, d) minimises SSE; a nearby (a, b, d) has a larger SSE
        pairs = model_pairs(41.0, 0.19, 0.037, 60.0, n=300, noise=0.3, seed=5)
        fit = S.fit_pairs(pairs)

        def sse(a, b, d):
            total = 0.0
            for h, to, tk, c, m in pairs:
                phi = math.exp(-h / fit.tau)
                total += ((tk - phi * to) - (1 - phi) * (a + b * c + d * m)) ** 2
            return total

        self.assertAlmostEqual(sse(fit.a, fit.b, fit.d), fit.sse, places=8)
        for da, db, dd in ((0.05, 0, 0), (-0.05, 0, 0), (0, 0.002, 0), (0, -0.002, 0), (0, 0, 0.002), (0, 0, -0.002)):
            self.assertGreater(sse(fit.a + da, fit.b + db, fit.d + dd), fit.sse)

    def test_a_singular_normal_matrix_makes_the_model_not_fitted(self):
        same = [(h, to, tk, 50.0, 40.0) for h, to, tk, _, _ in model_pairs(41.0, 0.19, 0.037, 60.0)]
        collinear = [(h, to, tk, 10.0 + 0.5 * (round(m * 4) / 4), round(m * 4) / 4) for h, to, tk, _, m in model_pairs(41.0, 0.19, 0.037, 60.0)]
        mem_constant = [(h, to, tk, c, 33.0) for h, to, tk, c, _ in model_pairs(41.0, 0.19, 0.037, 60.0)]
        cpu_constant = [(h, to, tk, 12.0, m) for h, to, tk, _, m in model_pairs(41.0, 0.19, 0.037, 60.0)]
        for label, pairs in (("same", same), ("collinear", collinear), ("memory constant", mem_constant), ("cpu constant", cpu_constant)):
            fit = S.fit_pairs(pairs)
            self.assertFalse(fit.usable, label)
            self.assertIn("singular", fit.reason, label)
            self.assertIsNone(fit.tau, label)

    def test_fewer_than_three_pairs_or_none_is_not_fitted(self):
        self.assertFalse(S.fit_pairs([]).usable)
        self.assertFalse(S.fit_pairs(model_pairs(41.0, 0.19, 0.037, 60.0, n=2)).usable)
        self.assertTrue(S.fit_pairs(model_pairs(41.0, 0.19, 0.037, 60.0, n=3)).usable)

    def test_collinearity_is_decided_exactly_on_the_points(self):
        self.assertTrue(S.collinear([(1.0, 2.0)]))
        self.assertTrue(S.collinear([(1.0, 2.0), (3.0, 4.0)]))
        self.assertTrue(S.collinear([(0.0, 0.0), (1.0, 1.0), (2.0, 2.0), (-5.0, -5.0)]))
        self.assertFalse(S.collinear([(0.0, 0.0), (1.0, 1.0), (2.0, 2.000000000001)]))
        self.assertTrue(S.collinear([(0.5, 0.25), (1.0, 0.5), (1.5, 0.75)]))                  # exactly on a line in binary
        self.assertFalse(S.collinear([(0.0, 0.0), (1.0, 1.0), (2.0, 2.000000000000001)]))    # no tolerance: one ulp off is off
        self.assertTrue(S.collinear([(5.0, 1.0), (5.0, 2.0), (5.0, 9.0)]))

    def test_solve3_solves_a_3x3_system_and_refuses_a_zero_pivot(self):
        # HAND: 2x + y = 3, x + 3y + z = 8, y + 4z = 14: x = (3 - y) / 2, z = (14 - y) / 4, 2(3 - y) + 12y + (14 - y) = 32,
        # so y = 12 / 9 = 4/3, x = 5/6, z = 19/6
        x = S.solve3([[2.0, 1.0, 0.0], [1.0, 3.0, 1.0], [0.0, 1.0, 4.0]], [3.0, 8.0, 14.0])
        for got, want in zip(x, (5 / 6, 4 / 3, 19 / 6)):
            self.assertAlmostEqual(got, want, places=12)
        self.assertIsNone(S.solve3([[1.0, 2.0, 3.0], [2.0, 4.0, 6.0], [1.0, 0.0, 1.0]], [1.0, 2.0, 3.0]))
        self.assertIsNone(S.solve3([[0.0, 0.0, 0.0], [0.0, 0.0, 0.0], [0.0, 0.0, 0.0]], [0.0, 0.0, 0.0]))
        # a system that needs a row swap (zero in the corner)
        y = S.solve3([[0.0, 1.0, 0.0], [1.0, 0.0, 0.0], [0.0, 0.0, 1.0]], [5.0, 7.0, 9.0])
        self.assertEqual(y, [7.0, 5.0, 9.0])

    def test_ties_go_to_the_smaller_tau(self):
        self.assertEqual(S.select_tau([(10, 5.0), (15, 5.0), (20, 6.0)]), 10)
        self.assertEqual(S.select_tau([(20, 5.0), (15, 5.0), (30, 7.0)]), 15)
        self.assertEqual(S.select_tau([(45, 3.0), (10, 9.0), (60, 3.0)]), 45)
        self.assertEqual(S.select_tau([(10, 9.0), (15, 8.0), (20, 8.5)]), 15)
        self.assertIsNone(S.select_tau([]))

    def test_the_grid_is_the_sixteen_values_of_the_rules(self):
        self.assertEqual(S.TAU_GRID_S, (10, 15, 20, 30, 45, 60, 90, 120, 180, 240, 360, 480, 720, 1080, 1620, 2400))

    def test_leave_one_group_out_fit_equals_the_fit_on_the_other_groups_pairs(self):
        groups = {g: model_pairs(41.0, 0.19, 0.037, 60.0, n=50, seed=g, noise=0.1) for g in range(13)}
        data = S.FitData(groups)
        for g in (0, 5, 12):
            logo = data.fit([k for k in groups if k != g])
            direct = S.fit_pairs([p for k in groups if k != g for p in groups[k]])
            self.assertEqual(logo.tau, direct.tau)
            for field in ("a", "b", "d", "sse"):
                self.assertAlmostEqual(getattr(logo, field), getattr(direct, field), places=7)
            self.assertEqual(logo.n_pairs, direct.n_pairs)

    def test_fit_all_returns_the_all_training_fit_and_13_leave_one_group_out_fits(self):
        groups = {g: model_pairs(41.0, 0.19, 0.037, 60.0, n=40, seed=g) for g in range(13)}
        everything, logo = S.fit_all(groups)
        self.assertEqual(sorted(logo), list(range(13)))
        self.assertEqual(everything.n_pairs, 13 * 40)
        self.assertTrue(all(f.n_pairs == 12 * 40 for f in logo.values()))
        # a group with no pairs: its leave-out fit is the all-training fit
        sparse = {g: v for g, v in groups.items() if g != 3}
        everything2, logo2 = S.fit_all(sparse)
        self.assertEqual(logo2[3].n_pairs, everything2.n_pairs)

    def test_a_leave_one_out_fit_can_be_singular_when_the_all_training_fit_is_not(self):
        varied = model_pairs(41.0, 0.19, 0.037, 60.0, n=30, seed=1)
        flat = [(h, to, tk, 20.0, 40.0) for h, to, tk, _, _ in model_pairs(41.0, 0.19, 0.037, 60.0, n=30, seed=2)]
        everything, logo = S.fit_all({0: varied, 1: flat})
        self.assertTrue(everything.usable)
        self.assertFalse(logo[0].usable)            # without group 0 only the flat group is left
        self.assertTrue(logo[1].usable)


# ==========================================================================
# Section 2 (episodes) and section 6 (Q1)
# ==========================================================================
def pts_from(pairs):
    """Points from (t_seconds, temperature) pairs; no loads."""
    return [S.Point(int(round(t * 1000)), T, None, None, i) for i, (t, T) in enumerate(pairs)]


class EpisodeTests(unittest.TestCase):
    def episodes(self, pairs):
        return S.find_episodes(pts_from(pairs))

    def test_no_reading_at_75_or_more_means_no_episode(self):
        self.assertEqual(self.episodes([(0, 60.0), (3, 74.999999), (6, 70.0)]), [])
        self.assertEqual(self.episodes([]), [])

    def test_a_reading_of_exactly_75_0_is_an_overheat_reading_and_starts_an_episode(self):
        eps = self.episodes([(0, 60.0), (3, 75.0), (6, 60.0)])
        self.assertEqual(len(eps), 1)
        self.assertEqual((eps[0].onset_idx, eps[0].onset_ms, eps[0].peak, eps[0].n_readings), (1, 3000, 75.0, 1))

    def test_readings_close_together_are_one_episode_whatever_dips_between_them(self):
        eps = self.episodes([(0, 74.9), (3, 75.0), (6, 74.0), (9, 75.5)])
        self.assertEqual(len(eps), 1)
        self.assertEqual((eps[0].onset_idx, eps[0].peak, eps[0].peak_ms, eps[0].n_readings, eps[0].indices), (1, 75.5, 9000, 2, [1, 3]))

    def test_more_than_300_s_apart_without_a_dip_below_74_46_is_still_one_episode(self):
        self.assertEqual(len(self.episodes([(0, 76.0), (100, 74.5), (200, 74.5), (400, 76.0)])), 1)

    def test_more_than_300_s_apart_with_a_dip_below_74_46_is_two_episodes(self):
        eps = self.episodes([(0, 76.0), (100, 74.0), (400, 76.0)])
        self.assertEqual([e.onset_idx for e in eps], [0, 2])

    def test_exactly_300_s_apart_is_not_more_than_300_s(self):
        self.assertEqual(len(self.episodes([(0, 76.0), (100, 74.0), (300, 76.0)])), 1)
        self.assertEqual(len(self.episodes([(0, 76.0), (100, 74.0), (300.001, 76.0)])), 2)

    def test_a_dip_of_exactly_74_46_is_not_strictly_below_74_46(self):
        self.assertEqual(S.EPISODE_LOW_C, 74.46)
        self.assertEqual(len(self.episodes([(0, 76.0), (100, 74.46), (400, 76.0)])), 1)
        self.assertEqual(len(self.episodes([(0, 76.0), (100, 74.4599), (400, 76.0)])), 2)

    def test_a_dip_must_lie_between_the_two_readings_not_before_the_first(self):
        self.assertEqual(len(self.episodes([(0, 70.0), (10, 76.0), (400, 76.0)])), 1)
        self.assertEqual(len(self.episodes([(0, 76.0), (400, 76.0), (500, 70.0)])), 1)

    def test_the_gap_is_measured_from_the_previous_reading_at_or_above_75_not_from_the_onset(self):
        # 0 s, 250 s, 500 s: each step is 250 s, never more than 300 s from the previous one, so one episode although 500 s span
        self.assertEqual(len(self.episodes([(0, 76.0), (100, 70.0), (250, 76.0), (350, 70.0), (500, 76.0)])), 1)

    def test_three_episodes_each_with_its_own_onset_peak_and_size(self):
        pairs = [(0, 76.0), (3, 77.0), (6, 70.0), (400, 78.0), (403, 75.0), (406, 70.0), (900, 75.0)]
        eps = self.episodes(pairs)
        self.assertEqual([(e.onset_idx, e.peak, e.n_readings) for e in eps], [(0, 77.0, 2), (3, 78.0, 2), (6, 75.0, 1)])

    def test_when_the_peak_value_is_reached_twice_the_first_time_is_the_peak_time(self):
        eps = self.episodes([(0, 77.0), (3, 76.0), (6, 77.0)])
        self.assertEqual((eps[0].peak, eps[0].peak_ms), (77.0, 0))

    def test_the_episode_of_each_overheat_reading_is_mapped(self):
        eps = self.episodes([(0, 76.0), (3, 77.0), (6, 70.0), (400, 78.0)])
        self.assertEqual(S.episode_of_index(eps), {0: 0, 1: 0, 3: 1})


class EventTests(unittest.TestCase):
    def test_an_event_is_a_reading_at_75_or_more_after_the_origin_and_within_300_s_inclusive(self):
        base = [(3 * i, 60.0) for i in range(300)]
        for k, expected in ((100, True), (101, False), (1, True), (0, False)):
            pairs = list(base)
            pairs[10 + k] = (pairs[10 + k][0], 75.0)
            self.assertEqual(S.has_event(pts_from(pairs), 10), expected, k)
        self.assertFalse(S.has_event(pts_from([(0, 60.0), (3, 60.0)]), 1))

    def test_the_origins_own_reading_at_75_or_more_is_not_an_event_by_itself(self):
        self.assertFalse(S.has_event(pts_from([(0, 80.0), (3, 70.0), (6, 70.0)]), 0))
        self.assertTrue(S.has_event(pts_from([(0, 80.0), (3, 70.0), (6, 76.0)]), 0))


# ---- hand-made sessions for Q1 ------------------------------------------------------------------------------
class MiniCase(TmpCase):
    def rx(self, temps, cpu=None, mem=None, step=3000, t0=1000):
        recs = []
        for i, T in enumerate(temps):
            c = cpu(i) if cpu else 10.0
            m = mem(i) if mem else 30.0
            recs.append(sample(i, t0 + step * i, temp=T, cpu=c, mem=m))
        return S.load_receiver(self.raw("rx.jsonl", jsonl_bytes(recs)))

    def cpu_log(self, phases, end_ms, reason="completed"):
        events = [{"type": "start", "order": [n for n, _ in phases], "n_cpus": 4, "pinned_cpus": [0, 1, 2, 3], "t_epoch_ms": 0}]
        for k, (name, start) in enumerate(phases):
            nxt = phases[k + 1][1] if k + 1 < len(phases) else end_ms
            events.append({"type": "phase_start", "index": k, "name": name, "kind": "idle", "level": 0, "duration_s": 60, "t_epoch_ms": start})
            events.append({"type": "phase_end", "index": k, "name": name, "status": "completed", "t_epoch_ms": nxt})
        events.append({"type": "end", "reason": reason, "phases_completed": len(phases), "t_epoch_ms": end_ms})
        return S.load_stimulus(self.raw("cpu.jsonl", jsonl_bytes(events)), "cpu stimulus log")


FIT_C = S.Fit(True, 50.0, 0.5, 0.0, 60.0, 0.0, 100, None, "")          # T_ss = 50 + 0.5 c


def all_fits(fit=FIT_C, logo=None):
    return fit, {g: (logo if logo is not None else fit) for g in range(13)}


def stub_b(lo_s, hi_s):
    """A predict that returns 80 (alarm) if the origin is between lo_s and hi_s seconds, else 60 (no alarm)."""
    return lambda history, now, node: {"cpu_temperature_c": 80.0 if lo_s <= history[-1][0] <= hi_s else 60.0}


def scen1_temps():
    temps = [60.0] * 130
    temps[120:126] = [76.0, 77.0, 78.0, 77.0, 76.0, 75.0]
    return temps


class Q1HandTests(MiniCase):
    def setUp(self):
        super().setUp()
        # 130 readings at 1.000 s + 3 s * i; the last is at 388.000 s so origins up to index 29 have their 300 s lookahead.
        # One episode: readings 120 to 125 (onset 361.000 s, peak 78.0). cpu_utilization is 90 for indices 18 to 22 and 100 to 119,
        # else 10, so method C (T_ss = 50 + 0.5 c, tau = 60) alarms exactly there. The stub for method B alarms for origins between
        # 46 s (index 15) and 76 s (index 25). Method A alarms when the origin's own reading is 75 or more.
        self.rxd = self.rx(scen1_temps(), cpu=lambda i: 90.0 if (18 <= i <= 22 or 100 <= i <= 119) else 10.0)
        self.cpu = self.cpu_log([("h00_c0_m0", 0), ("h12_c100_m0", 40000), ("h13_c100_m200", 67000)], 391000)
        self.q1 = S.q1_analyse(self.rxd, self.cpu, all_fits(), stub_b(46.0, 76.0), S.PredictorLog())

    def cell(self, split, view):
        return self.q1.summary["cells"][split][view]

    def counts(self, split, view, method):
        m = self.cell(split, view)["methods"][method]
        return (m["hits"], m["misses"], m["false_alarms"], m["correct_negatives"], m["no_forecast"])

    def test_origins_start_at_the_10th_reading_and_are_scored_when_they_have_their_300_s_lookahead(self):
        o = self.q1.summary["origins"]
        self.assertEqual((o["total"], o["scored"], o["unscored"]), (121, 21, 100))
        self.assertEqual(o["first_index"], 9)
        self.assertEqual([r.index for r in self.q1.records if r.scored], list(range(9, 30)))     # index 29: 88 s + 300 s = 388 s, allowed

    def test_the_test_cut_is_the_phase_start_of_h13_and_the_other_origins_are_training(self):
        self.assertEqual(self.cell("training", "all")["origins"], 13)             # indices 9 to 21
        self.assertEqual(self.cell("test", "all")["origins"], 108)                # indices 22 to 129
        self.assertEqual(self.cell("training", "all")["scored"], 13)
        self.assertEqual(self.cell("test", "all")["scored"], 8)

    def test_the_four_cells_of_method_a_hold_last(self):
        self.assertEqual(self.counts("training", "all", "A"), (0, 2, 0, 11, 0))
        self.assertEqual(self.counts("test", "all", "A"), (0, 8, 0, 0, 0))

    def test_the_four_cells_of_method_b(self):
        self.assertEqual(self.counts("training", "all", "B"), (2, 0, 5, 6, 0))
        self.assertEqual(self.counts("test", "all", "B"), (4, 4, 0, 0, 0))

    def test_the_four_cells_of_method_c(self):
        self.assertEqual(self.counts("training", "all", "C"), (2, 0, 2, 9, 0))
        self.assertEqual(self.counts("test", "all", "C"), (1, 7, 0, 0, 0))

    def test_the_view_of_origins_below_75_is_the_same_here_because_every_scored_origin_is_below_75(self):
        for split in ("training", "test"):
            for method in S.METHODS:
                self.assertEqual(self.counts(split, "own_below_75", method), self.counts(split, "all", method))

    def test_event_origins_and_independent_episodes_of_each_cell(self):
        self.assertEqual(self.cell("training", "all")["event_origins"], 2)
        self.assertEqual(self.cell("test", "all")["event_origins"], 8)
        self.assertEqual(self.cell("training", "all")["independent_episodes"], 1)
        self.assertEqual(self.cell("test", "all")["independent_episodes"], 1)

    def test_every_scored_origin_with_a_forecast_is_in_exactly_one_of_the_four_counts(self):
        for split in ("training", "test"):
            for method in S.METHODS:
                h, m, fa, cn, nf = self.counts(split, "all", method)
                self.assertEqual(h + m + fa + cn + nf, self.cell(split, "all")["scored"])
                self.assertEqual(h + m, self.cell(split, "all")["event_origins"])

    def test_one_episode_with_its_onset_peak_size_and_the_hold_it_started_in(self):
        eps = self.q1.summary["episodes"]
        self.assertEqual(len(eps), 1)
        e = eps[0]
        self.assertEqual((e["onset_ms"], e["peak"], e["n_readings"], e["phase"], e["group"], e["hold"]),
                         (361000, 78.0, 6, "h13_c100_m200", 13, "h13_c100_m200"))
        self.assertEqual(e["split"], "test")

    def test_caught_and_lead_time(self):
        # HAND: the last origin before the onset is index 119 (358 s). Only method C alarms there; its unbroken run of alarmed
        # origins ends at 119 and begins at index 100 (301.000 s): lead time = 361.000 - 301.000 = 60.0 s.
        m = self.q1.summary["episodes"][0]["methods"]
        self.assertEqual((m["A"]["caught"], m["A"]["lead_s"]), (False, None))
        self.assertEqual((m["B"]["caught"], m["B"]["lead_s"]), (False, None))
        self.assertEqual((m["C"]["caught"], m["C"]["lead_s"]), (True, 60.0))

    def test_time_to_onset_buckets_count_the_origins_of_the_300_s_before_the_onset_that_each_method_alarmed_at(self):
        # HAND: origins 20 to 119 are within 300 s of the onset (index 120); time to onset = (120 - j) * 3 s.
        # [0,60): j = 101..119 (19); [60,120): j = 81..100 (20); [120,180): j = 61..80 (20); [180,240): j = 41..60 (20);
        # [240,300]: j = 20..40 (21; 300 s itself is in the last bucket).
        buckets = self.q1.summary["episodes"][0]["buckets"]
        self.assertEqual([b["label"] for b in buckets], ["0-60", "60-120", "120-180", "180-240", "240-300"])
        self.assertEqual([b["origins"] for b in buckets], [19, 20, 20, 20, 21])
        self.assertEqual([b["alarmed"]["A"] for b in buckets], [0, 0, 0, 0, 0])
        self.assertEqual([b["alarmed"]["B"] for b in buckets], [0, 0, 0, 0, 6])     # B alarms at indices 15..25: 20..25 are in range
        self.assertEqual([b["alarmed"]["C"] for b in buckets], [19, 1, 0, 0, 3])    # C: 101..119; 100; none; none; 20, 21, 22

    def test_no_winner_is_declared_for_q1(self):
        self.assertTrue(self.q1.summary["no_winner"])
        self.assertIn("No winner", self.q1.summary["no_winner_text"])
        self.assertNotIn("winner", {k for k in self.q1.summary if k not in ("no_winner", "no_winner_text")})

    def test_the_highest_forecast_each_method_reached_over_the_scored_origins(self):
        top = self.q1.summary["max_forecast"]
        self.assertEqual(top["A"], 60.0)
        self.assertEqual(top["B"], 80.0)
        self.assertAlmostEqual(top["C"], 95 - 35 * math.exp(-300 / 60), places=9)         # origin with T_o = 60 and T_ss = 95

    def test_the_predictor_log_counts_the_calls_made_for_all_origins(self):
        self.assertEqual(self.q1.blog.calls, 121 * 100)


class Q1UngroupedAndFitTests(MiniCase):
    def test_ungrouped_origins_before_the_first_phase_and_after_the_end_event_are_counted_apart_with_their_lookahead(self):
        # HAND: first phase_start at 40 s, end event at 100 s. Before: indices 9..12 (28..37 s), all scored (index <= 29).
        # After (t >= 100 s): indices 33..129 = 97 origins, none scored (scored needs index <= 29).
        rx = self.rx(scen1_temps())
        cpu = self.cpu_log([("h00_c0_m0", 40000), ("h13_c100_m200", 67000)], 100000)
        q1 = S.q1_analyse(rx, cpu, all_fits(), stub_b(0, 0), S.PredictorLog())
        u = q1.summary["ungrouped"]
        self.assertEqual((u["before"]["origins"], u["before"]["full_lookahead"]), (4, 4))
        self.assertEqual((u["after"]["origins"], u["after"]["full_lookahead"]), (97, 0))
        # HAND: they stay in the training cells: 4 before + 9 in group 0 (indices 13..21) + 97 after = 110 training origins;
        # indices 22..32 (67 s to 97 s, group 13) = 11 test origins
        self.assertEqual(q1.summary["cells"]["training"]["all"]["origins"], 110)
        self.assertEqual(q1.summary["cells"]["test"]["all"]["origins"], 11)
        self.assertEqual(q1.summary["cells"]["training"]["all"]["scored"], 13)
        self.assertEqual(q1.summary["cells"]["test"]["all"]["scored"], 8)
        after = [r for r in q1.records if r.where == "after"]
        self.assertEqual(len(after), 97)
        self.assertTrue(all(r.split == "training" for r in after))

    def test_an_ungrouped_origin_is_scored_by_method_c_with_the_all_training_fit_not_a_leave_one_out_fit(self):
        # leave-one-out fits are unusable for every group, the all-training fit is usable
        rx = self.rx(scen1_temps(), cpu=lambda i: 90.0 if 9 <= i <= 40 else 10.0)
        cpu = self.cpu_log([("h00_c0_m0", 40000), ("h13_c100_m200", 67000)], 391000)
        dead = S.Fit(False, None, None, None, None, None, 0, None, "singular")
        q1 = S.q1_analyse(rx, cpu, all_fits(logo=dead), stub_b(0, 0), S.PredictorLog())
        before = [r for r in q1.records if r.where == "before"]
        grouped_train = [r for r in q1.records if r.where == "in" and r.split == "training"]
        test = [r for r in q1.records if r.split == "test" and r.scored]
        self.assertTrue(before and grouped_train and test)
        self.assertTrue(all(r.alarms["C"] is True for r in before))         # all-training fit
        self.assertTrue(all(r.alarms["C"] is None for r in grouped_train))  # their own leave-one-group-out fit is unusable
        self.assertTrue(all(r.alarms["C"] is True for r in test))           # the all-training fit, A1: "a test origin is scored with the all-training fit"

    def test_a_training_origin_uses_the_fit_that_leaves_out_its_own_group_and_no_other(self):
        rx = self.rx(scen1_temps(), cpu=lambda i: 10.0)
        cpu = self.cpu_log([("h00_c0_m0", 0), ("h12_c100_m0", 40000), ("h13_c100_m200", 67000)], 391000)
        hot = S.Fit(True, 99.0, 0.0, 0.0, 60.0, 0.0, 1, None, "")           # T_ss = 99 -> alarms at once
        logo = {g: (hot if g == 12 else FIT_C) for g in range(13)}
        q1 = S.q1_analyse(rx, cpu, (FIT_C, logo), stub_b(0, 0), S.PredictorLog())
        checked = 0
        for r in q1.records:
            if r.scored and r.where == "in" and r.group == 12:
                self.assertTrue(r.alarms["C"], r.index)
                checked += 1
            elif r.scored and r.where == "in":
                self.assertFalse(r.alarms["C"], r.index)
                checked += 1
        self.assertEqual(checked, 21)

    def test_an_origin_whose_sample_lacks_a_load_feature_has_no_method_c_forecast_and_is_counted(self):
        rx = self.rx(scen1_temps(), cpu=lambda i: None if i in (10, 11) else 10.0, mem=lambda i: None if i == 12 else 30.0)
        cpu = self.cpu_log([("h00_c0_m0", 0), ("h13_c100_m200", 67000)], 391000)
        q1 = S.q1_analyse(rx, cpu, all_fits(), stub_b(0, 0), S.PredictorLog())
        by_index = {r.index: r for r in q1.records}
        for i in (10, 11, 12):
            self.assertIsNone(by_index[i].alarms["C"])
            self.assertIsNotNone(by_index[i].alarms["A"])
        self.assertEqual(q1.summary["cells"]["training"]["all"]["methods"]["C"]["no_forecast"], 3)
        self.assertEqual(q1.summary["cells"]["training"]["all"]["methods"]["A"]["no_forecast"], 0)
        self.assertEqual(q1.summary["origins"]["without_load"], 3)

    def test_a_missing_method_c_forecast_breaks_the_run_of_alarmed_origins_and_cannot_catch(self):
        rx = self.rx(scen1_temps(), cpu=lambda i: None if i == 119 else 90.0)
        cpu = self.cpu_log([("h00_c0_m0", 0), ("h13_c100_m200", 67000)], 391000)
        q1 = S.q1_analyse(rx, cpu, all_fits(), stub_b(0, 0), S.PredictorLog())
        c = q1.summary["episodes"][0]["methods"]["C"]
        self.assertEqual((c["caught"], c["lead_s"]), (False, None))
        rx2 = self.rx(scen1_temps(), cpu=lambda i: 10.0 if i == 110 else 90.0)
        q2 = S.q1_analyse(rx2, cpu, all_fits(), stub_b(0, 0), S.PredictorLog())
        c2 = q2.summary["episodes"][0]["methods"]["C"]
        self.assertEqual(c2["caught"], True)
        self.assertEqual(c2["lead_s"], 361.0 - (1.0 + 3 * 111))         # the run now begins at index 111


class Q1ViewAndEmptyTests(MiniCase):
    def build(self):
        temps = [60.0] * 230
        temps[12:15] = [76.0, 77.0, 76.0]
        temps[150] = 75.0
        rx = self.rx(temps)
        cpu = self.cpu_log([("h00_c0_m0", 0)], 700000)
        return S.q1_analyse(rx, cpu, all_fits(), stub_b(0, 0), S.PredictorLog())

    def test_hold_last_alarms_when_the_origins_own_reading_is_75_or_more_and_the_below_75_view_drops_those_origins(self):
        # HAND: scored origins are 9..129 (121). Events (a reading >= 75 in the next 300 s): 9..13 (readings 12..14) and 50..129
        # (reading 150). Method A alarms at 12, 13, 14. All view: hits 12, 13; false alarm 14; misses 9, 10, 11 and 50..129 (83);
        # correct negatives 15..49 (35). Below-75 view drops 12, 13, 14: misses 83, correct negatives 35.
        q1 = self.build()
        a = q1.summary["cells"]["training"]["all"]["methods"]["A"]
        self.assertEqual((a["hits"], a["misses"], a["false_alarms"], a["correct_negatives"]), (2, 83, 1, 35))
        b = q1.summary["cells"]["training"]["own_below_75"]["methods"]["A"]
        self.assertEqual((b["hits"], b["misses"], b["false_alarms"], b["correct_negatives"]), (0, 83, 0, 35))
        self.assertEqual(q1.summary["cells"]["training"]["all"]["scored"], 121)
        self.assertEqual(q1.summary["cells"]["training"]["own_below_75"]["scored"], 118)

    def test_two_independent_episodes_one_of_a_single_reading_of_exactly_75_0(self):
        q1 = self.build()
        eps = q1.summary["episodes"]
        self.assertEqual([(e["onset_ms"], e["peak"], e["n_readings"]) for e in eps], [(37000, 77.0, 3), (451000, 75.0, 1)])
        self.assertEqual(q1.summary["cells"]["training"]["all"]["independent_episodes"], 2)
        self.assertEqual(q1.summary["cells"]["training"]["own_below_75"]["independent_episodes"], 2)

    def test_an_episode_with_fewer_than_ten_readings_before_its_onset_has_no_origin_before_it(self):
        temps = [60.0] * 20
        temps[5] = 80.0
        q1 = S.q1_analyse(self.rx(temps), self.cpu_log([("h00_c0_m0", 0)], 700000), all_fits(), stub_b(0, 0), S.PredictorLog())
        m = q1.summary["episodes"][0]["methods"]
        self.assertTrue(all(m[k]["caught"] is False for k in "ABC"))
        self.assertEqual(q1.summary["episodes"][0]["buckets"][0]["origins"], 0)

    def test_an_empty_test_region_is_reported_as_empty_and_the_split_is_not_reassigned(self):
        q1 = self.build()
        self.assertEqual(q1.summary["cells"]["test"]["all"]["origins"], 0)
        self.assertEqual(q1.summary["cells"]["test"]["all"]["scored"], 0)
        self.assertTrue(q1.summary["test_region_empty"])
        self.assertFalse(S.q1_analyse(self.rx(scen1_temps()), self.cpu_log([("h00_c0_m0", 0), ("h13_c100_m200", 67000)], 391000),
                                      all_fits(), stub_b(0, 0), S.PredictorLog()).summary["test_region_empty"])

    def test_when_the_cpu_instance_did_not_complete_the_training_cells_are_labelled_secondary_evidence(self):
        rx = self.rx(scen1_temps())
        done = S.q1_analyse(rx, self.cpu_log([("h00_c0_m0", 0), ("h13_c100_m200", 67000)], 391000), all_fits(), stub_b(0, 0), S.PredictorLog())
        cut = S.q1_analyse(rx, self.cpu_log([("h00_c0_m0", 0), ("h13_c100_m200", 67000)], 391000, reason="thermal-limit"), all_fits(),
                           stub_b(0, 0), S.PredictorLog())
        self.assertFalse(done.summary["cpu_instance_incomplete"])
        self.assertTrue(cut.summary["cpu_instance_incomplete"])
        self.assertIn("secondary", cut.summary["training_label"])
        self.assertIn("leave-one-group-out", done.summary["training_label"])

    def test_a_stimulus_log_without_an_end_event_ends_its_last_phase_at_its_last_timestamp(self):
        events = [{"type": "phase_start", "name": "h00_c0_m0", "t_epoch_ms": 0}, {"type": "phase_end", "name": "h00_c0_m0", "status": "completed", "t_epoch_ms": 40000},
                  {"type": "phase_start", "name": "h13_c100_m200", "t_epoch_ms": 40000}, {"type": "phase_end", "name": "h13_c100_m200", "status": "interrupted", "t_epoch_ms": 100000}]
        cpu = S.load_stimulus(self.raw("cpu.jsonl", jsonl_bytes(events)), "cpu stimulus log")
        q1 = S.q1_analyse(self.rx(scen1_temps()), cpu, all_fits(), stub_b(0, 0), S.PredictorLog())
        self.assertEqual(q1.summary["ungrouped"]["after"]["origins"], 97)        # the same as with an end event at 100 s


class Q1NeverReachedTests(MiniCase):
    def test_with_no_event_hits_and_misses_are_zero_and_what_remains_is_false_alarms_and_correct_negatives(self):
        temps = [60.0] * 130
        rx = self.rx(temps, cpu=lambda i: 90.0 if 15 <= i <= 17 else 10.0)
        cpu = self.cpu_log([("h00_c0_m0", 0), ("h13_c100_m200", 67000)], 391000)
        q1 = S.q1_analyse(rx, cpu, all_fits(), stub_b(46.0, 52.0), S.PredictorLog())
        self.assertEqual(q1.summary["episodes"], [])
        for split in ("training", "test"):
            for view in ("all", "own_below_75"):
                for method in S.METHODS:
                    m = q1.summary["cells"][split][view]["methods"][method]
                    self.assertEqual((m["hits"], m["misses"]), (0, 0))
                self.assertEqual(q1.summary["cells"][split][view]["event_origins"], 0)
                self.assertEqual(q1.summary["cells"][split][view]["independent_episodes"], 0)
        c = q1.summary["cells"]["training"]["all"]["methods"]["C"]
        self.assertEqual((c["false_alarms"], c["correct_negatives"]), (3, 10))        # 15..17 alarm; 9..14 and 18..21 do not
        self.assertEqual(q1.summary["max_forecast"]["A"], 60.0)
        self.assertFalse(q1.summary["any_event"])


# ==========================================================================
# Section 7: Q2, the decision rules, the memory relation
# ==========================================================================
class DecisionRuleTests(unittest.TestCase):
    def test_at_one_hold_x_beats_y_only_if_the_gap_in_absolute_error_is_strictly_greater_than_0_54(self):
        self.assertTrue(S.beats_at_hold(0.0, 0.55))
        self.assertFalse(S.beats_at_hold(0.0, 0.54))
        self.assertTrue(S.beats_at_hold(0.0, 0.540000001))
        self.assertFalse(S.beats_at_hold(0.0, 0.5400000004))            # rounds to 0.54 at 9 decimals
        self.assertFalse(S.beats_at_hold(1.0, 1.54))                    # 1.54 - 1.0 = 0.54000000000000004 in floating point
        self.assertFalse(S.beats_at_hold(2.0, 1.0))
        self.assertTrue(S.beats_at_hold(0.3, 1.0))

    def test_over_a_set_x_beats_y_only_with_a_mean_gap_above_0_54_and_a_strict_majority_of_smaller_errors(self):
        # HAND: X = (0.1, 0.2, 0.3), Y = (1, 1, 1): MAE 0.2 and 1.0, gap 0.8 > 0.54, X smaller at 3 of 3
        r = S.beats_over_set([0.1, 0.2, 0.3], [1.0, 1.0, 1.0])
        self.assertTrue(r["beats"])
        self.assertAlmostEqual(r["mae_x"], 0.2)
        self.assertAlmostEqual(r["mae_y"], 1.0)
        self.assertAlmostEqual(r["diff"], 0.8)
        self.assertEqual((r["n"], r["x_smaller"], r["y_smaller"]), (3, 3, 0))

    def test_a_large_mean_gap_without_a_majority_is_not_a_win(self):
        # HAND: X = (0, 0, 5), Y = (1, 1, 0): MAE 1.667 and 0.667. Y beats X on the mean (gap 1.0) but is smaller at only 1 of 3;
        # X beats Y at 2 of 3 but its mean is larger. Neither beats the other.
        a = S.beats_over_set([0.0, 0.0, 5.0], [1.0, 1.0, 0.0])
        b = S.beats_over_set([1.0, 1.0, 0.0], [0.0, 0.0, 5.0])
        self.assertFalse(a["beats"])
        self.assertFalse(b["beats"])
        self.assertEqual((a["x_smaller"], a["y_smaller"]), (2, 1))

    def test_a_mean_gap_of_at_most_0_54_is_not_a_win_even_with_a_unanimous_majority(self):
        # HAND: X = (0.4, 0.4, 0.4), Y = (0.94, 0.94, 0.94): gap 0.54 (not strictly greater)
        self.assertFalse(S.beats_over_set([0.4] * 3, [0.94] * 3)["beats"])
        self.assertTrue(S.beats_over_set([0.4] * 3, [0.95] * 3)["beats"])

    def test_equal_absolute_errors_count_for_neither_and_exactly_half_is_not_a_strict_majority(self):
        # HAND: X = (0, 0, 1, 1, 1), Y = (2, 2, 1, 1, 1): MAE 0.4 and 1.4 (gap 1.0), X smaller at 2 of 5 (3 equal): 2 * 2 > 5 is false
        r = S.beats_over_set([0.0, 0.0, 1.0, 1.0, 1.0], [2.0, 2.0, 1.0, 1.0, 1.0])
        self.assertEqual((r["x_smaller"], r["y_smaller"]), (2, 0))
        self.assertFalse(r["beats"])
        # HAND: 2 of 4 is exactly half: not a strict majority; 3 of 5 is
        self.assertFalse(S.beats_over_set([0.0, 0.0, 5.0, 5.0], [9.0, 9.0, 4.0, 4.0])["majority"])
        self.assertTrue(S.beats_over_set([0.0, 0.0, 0.0, 9.0, 9.0], [4.0, 4.0, 4.0, 3.0, 3.0])["majority"])
        self.assertEqual(S.beats_over_set([1.0], [1.0 + 1e-12])["x_smaller"], 0)      # equal to 9 decimals

    def test_an_empty_set_is_not_available_and_beats_nothing(self):
        r = S.beats_over_set([], [])
        self.assertFalse(r["available"])
        self.assertFalse(r["beats"])
        self.assertEqual(r["n"], 0)

    def test_the_mean_absolute_error_is_the_mean_of_the_holds_not_a_median(self):
        r = S.beats_over_set([0.0, 0.0, 3.0], [1.0, 1.0, 1.0])
        self.assertAlmostEqual(r["mae_x"], 1.0)

    def sets(self, a, b, c):
        """a, b, c: dict(train=[...], test=[...]) of absolute errors per method."""
        return {s: {"A": a[s], "B": b[s], "C": c[s]} for s in ("train", "test")} | {
            "all": {"A": a["train"] + a["test"], "B": b["train"] + b["test"], "C": c["train"] + c["test"]}}

    def test_a_method_wins_only_if_it_beats_both_others_in_all_three_sets(self):
        # HAND: C (0.1) beats B (1.0) beats A (2.0) everywhere
        a = {"train": [2.0] * 12, "test": [2.0] * 2}
        b = {"train": [1.0] * 12, "test": [1.0] * 2}
        c = {"train": [0.1] * 12, "test": [0.1] * 2}
        r = S.compare_methods(self.sets(a, b, c))
        self.assertEqual(r["winner"], "C")
        self.assertTrue(r["pairs"]["C>B"]["overall"])
        self.assertTrue(r["pairs"]["C>A"]["overall"])
        self.assertTrue(r["pairs"]["B>A"]["overall"])
        self.assertFalse(r["pairs"]["B>C"]["overall"])

    def test_beating_in_two_sets_of_three_is_no_clear_winner(self):
        a = {"train": [2.0] * 12, "test": [2.0] * 2}
        b = {"train": [1.0] * 12, "test": [1.0] * 2}
        c = {"train": [0.1] * 12, "test": [1.0] * 2}            # in the test set C ties with B
        r = S.compare_methods(self.sets(a, b, c))
        self.assertFalse(r["pairs"]["C>B"]["overall"])
        self.assertTrue(r["pairs"]["C>B"]["train"]["beats"])
        self.assertFalse(r["pairs"]["C>B"]["test"]["beats"])
        self.assertTrue(r["pairs"]["C>A"]["overall"])
        self.assertIsNone(r["winner"])

    def test_a_set_with_no_hold_makes_the_pair_not_available_and_there_is_no_winner(self):
        a = {"train": [2.0] * 12, "test": []}
        b = {"train": [1.0] * 12, "test": []}
        c = {"train": [0.1] * 12, "test": []}
        r = S.compare_methods(self.sets(a, b, c))
        self.assertFalse(r["pairs"]["C>B"]["test"]["available"])
        self.assertFalse(r["pairs"]["C>B"]["overall"])
        self.assertIsNone(r["winner"])

    def test_only_holds_where_both_methods_have_a_prediction_are_compared(self):
        sets = {"train": {"A": [2.0, 2.0, 2.0], "B": [1.0, 1.0, 1.0], "C": [0.1, None, 0.1]},
                "test": {"A": [2.0], "B": [1.0], "C": [0.1]}, "all": {"A": [2.0] * 4, "B": [1.0] * 4, "C": [0.1, None, 0.1, 0.1]}}
        r = S.compare_methods(sets)
        self.assertEqual(r["pairs"]["C>B"]["train"]["n"], 2)
        self.assertEqual(r["pairs"]["B>A"]["train"]["n"], 3)
        self.assertEqual(r["pairs"]["C>B"]["all"]["n"], 3)

    def test_a_method_with_no_prediction_anywhere_cannot_win_or_be_beaten(self):
        sets = {s: {"A": [2.0, 2.0], "B": [1.0, 1.0], "C": [None, None]} for s in ("train", "test", "all")}
        r = S.compare_methods(sets)
        self.assertFalse(r["pairs"]["C>B"]["overall"])
        self.assertFalse(r["pairs"]["B>C"]["overall"])
        self.assertIsNone(r["winner"])           # B beats A but must beat C too


class MemoryRelationTests(unittest.TestCase):
    NAMES = (("h02_c0_m400", "h00_c0_m0"), ("h05_c25_m400", "h03_c25_m0"), ("h07_c50_m400", "h08_c50_m0"),
             ("h09_c75_m400", "h10_c75_m0"), ("h14_c100_m400", "h12_c100_m0"))

    def tends(self, diffs):
        out = {}
        for (hi, lo), d in zip(self.NAMES, diffs):
            out[lo] = None if d is None else 60.0
            out[hi] = None if d is None else 60.0 + d
        return out

    def test_the_five_pairs_are_those_of_the_rules(self):
        self.assertEqual(S.MEMORY_PAIRS, self.NAMES)

    def test_stated_only_if_all_five_differences_have_the_same_sign_and_exceed_0_54_in_absolute_value(self):
        r = S.memory_relation(self.tends([0.6, 0.55, 1.0, 0.541, 2.0]))
        self.assertTrue(r["stated"])
        self.assertEqual(r["sign"], "+")
        r = S.memory_relation(self.tends([-0.6, -0.55, -1.0, -0.541, -2.0]))
        self.assertTrue(r["stated"])
        self.assertEqual(r["sign"], "-")

    def test_a_difference_of_exactly_0_54_or_a_mixed_sign_or_a_missing_pair_is_not_stated(self):
        for diffs in ([0.6, 0.55, 1.0, 0.54, 2.0], [0.6, 0.55, 1.0, -0.8, 2.0], [0.6, 0.55, None, 0.9, 2.0], [0.0] * 5, [0.1] * 5):
            r = S.memory_relation(self.tends(diffs))
            self.assertFalse(r["stated"], diffs)
            self.assertEqual(r["text"], S.NO_RELATION_TEXT)

    def test_the_text_when_not_stated_is_the_one_of_the_rules(self):
        self.assertEqual(S.NO_RELATION_TEXT, "no relation between memory held (resident) and temperature is shown by this session")
        self.assertIn("association inside this session", S.memory_relation(self.tends([0.6, 0.55, 1.0, 0.541, 2.0]))["text"])

    def test_each_pair_reports_its_two_end_temperatures_and_the_difference_400_minus_0(self):
        r = S.memory_relation(self.tends([0.6, 0.55, 1.0, 0.541, 2.0]))
        self.assertEqual([p["high"] for p in r["pairs"]], [hi for hi, _ in self.NAMES])
        self.assertAlmostEqual(r["pairs"][2]["diff"], 1.0)
        self.assertEqual(r["pairs"][2]["low"], "h08_c50_m0")


# ---- Q2 on the synthetic session ---------------------------------------------------------------------------
def expected_hold(s, name):
    """What the rules give for one hold of a fixture, worked out from the fixture's own truth (not from the scorer)."""
    p = s.hold(name)
    e = next(e for e in s.mem_plan if e["plan"].name == name)
    js = max(s.stim0_ms + p.start_s * 1000.0, s.stim0_ms + (e["start_s"] + e["alloc"]) * 1000.0)
    je = min(s.stim0_ms + (p.start_s + p.dur_s) * 1000.0, s.stim0_ms + e["end_s"] * 1000.0)
    inside = [i for i, t in enumerate(s.times_ms) if js <= t < je]
    i0, i1 = inside[0], inside[-1]
    return dict(js=js, je=je, i0=i0, i1=i1, t0=s.temps[i0], t_end=s.temps[i1], highest=max(s.temps[i] for i in inside),
                h=min((s.times_ms[i1] - s.times_ms[i0]) / 1000.0, 300.0))


def q2_of(case, session, **kw):
    f = write_files(case.dir, session)
    rx, cpu, mem = S.load_receiver(f.receiver), S.load_stimulus(f.cpu, "cpu"), S.load_stimulus(f.mem, "mem")
    al = S.align(cpu, mem)
    fits = S.fit_all(S.training_pairs(rx, al))
    blog = S.PredictorLog()
    return S.q2_analyse(rx, al, fits, S.load_predictor(), blog), rx, al, fits


class Q2OnTheModelTests(TmpCase):
    @classmethod
    def setUpClass(cls):
        cls.s = Session()
        cls._tmp = tempfile.TemporaryDirectory()

        class _C:
            dir = Path(cls._tmp.name)

        cls.q2, cls.rx, cls.al, cls.fits = q2_of(_C, cls.s)
        cls.by = {h["name"]: h for h in cls.q2["holds"]}

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def test_all_15_holds_are_listed_in_the_order_of_the_plan_with_their_split(self):
        self.assertEqual([h["name"] for h in self.q2["holds"]], [n for n, _, _ in HOLD_TABLE])
        self.assertEqual([h["split"] for h in self.q2["holds"]], ["train"] * 13 + ["test"] * 2)
        self.assertTrue(self.q2["scored"])
        self.assertTrue(all(h["valid"] for h in self.q2["holds"]))

    def test_t0_t_end_highest_and_the_horizon_are_those_the_rules_define(self):
        for name, _, _ in HOLD_TABLE:
            want, got = expected_hold(self.s, name), self.by[name]
            self.assertEqual(got["t0"], want["t0"], name)
            self.assertEqual(got["t_end"], want["t_end"], name)
            self.assertEqual(got["highest"], want["highest"], name)
            self.assertAlmostEqual(got["h_s"], want["h"], places=9)
            self.assertLessEqual(got["h_s"], 300.0)

    def test_x_and_y_are_the_measured_means_of_the_hold_and_equal_the_true_loads_here(self):
        # MODEL: noise-free loads. h14 holds 100 % cpu and 400 MiB = 22 + 0.113 * 400 = 67.2 %; h00 is idle (0 % cpu, 22 % memory)
        self.assertAlmostEqual(self.by["h14_c100_m400"]["x"], 100.0, places=9)
        self.assertAlmostEqual(self.by["h14_c100_m400"]["y"], 67.2, places=9)
        self.assertAlmostEqual(self.by["h00_c0_m0"]["x"], 0.0, places=9)
        self.assertAlmostEqual(self.by["h00_c0_m0"]["y"], 22.0, places=9)
        self.assertAlmostEqual(self.by["h06_c50_m200"]["x"], 50.0, places=9)

    def test_method_a_predicts_t0_and_its_signed_error_is_prediction_minus_real(self):
        for name, _, _ in HOLD_TABLE:
            h = self.by[name]
            self.assertEqual(h["pred"]["A"], h["t0"])
            self.assertAlmostEqual(h["err"]["A"], h["t0"] - h["t_end"], places=12)
            self.assertAlmostEqual(h["abs_err"]["A"], abs(h["t0"] - h["t_end"]), places=12)

    def test_method_b_is_predict_on_the_10_readings_up_to_t0_at_the_time_of_t_end(self):
        module = S.load_predictor_module()
        for name in ("h05_c25_m400", "h12_c100_m0", "h14_c100_m400"):
            want = expected_hold(self.s, name)
            history = [(self.s.times_ms[i] / 1000.0, {"cpu_temperature_c": self.s.temps[i]}) for i in range(want["i0"] - 9, want["i0"] + 1)]
            direct = module.predict(history, self.s.times_ms[want["i1"]] / 1000.0, "backtest:pi")["cpu_temperature_c"]
            self.assertEqual(self.by[name]["pred"]["B"], direct, name)
            self.assertAlmostEqual(self.by[name]["err"]["B"], direct - want["t_end"], places=12)

    def test_method_c_recovers_the_end_temperature_of_every_hold_of_a_noise_free_session(self):
        # MODEL: the pairs satisfy the first-order response exactly, so each leave-one-group-out fit finds the generating
        # (a, b, d, tau) and the prediction T_ss + (T0 - T_ss) exp(-H / tau) is the true T_end.
        for h in self.q2["holds"]:
            self.assertAlmostEqual(h["err"]["C"], 0.0, places=5, msg=h["name"])
        everything = self.fits[0]
        self.assertEqual(everything.tau, 45.0)
        self.assertAlmostEqual(everything.a, 42.0, places=5)
        self.assertAlmostEqual(everything.b, 0.18, places=6)
        self.assertAlmostEqual(everything.d, 0.04, places=6)

    def test_a_training_hold_is_predicted_with_the_fit_that_leaves_out_its_own_group_and_a_test_hold_with_the_all_training_fit(self):
        s = self.s
        f = write_files(self.dir, s)
        rx, cpu, mem = S.load_receiver(f.receiver), S.load_stimulus(f.cpu, "cpu"), S.load_stimulus(f.mem, "mem")
        al = S.align(cpu, mem)
        everything, logo = S.fit_all(S.training_pairs(rx, al))
        wrong = S.Fit(True, 70.0, 0.0, 0.0, 45.0, 0.0, 1, None, "")                    # T_ss = 70 for every load
        logo5 = dict(logo)
        logo5[5] = wrong
        q2 = S.q2_analyse(rx, al, (everything, logo5), S.load_predictor(), S.PredictorLog())
        by = {h["name"]: h for h in q2["holds"]}
        want = expected_hold(s, "h05_c25_m400")
        self.assertAlmostEqual(by["h05_c25_m400"]["pred"]["C"], 70.0 + (want["t0"] - 70.0) * math.exp(-want["h"] / 45.0), places=9)
        self.assertAlmostEqual(by["h04_c25_m200"]["err"]["C"], 0.0, places=5)           # another group is untouched
        wrong_all = S.Fit(True, 70.0, 0.0, 0.0, 45.0, 0.0, 1, None, "")
        q2b = S.q2_analyse(rx, al, (wrong_all, logo), S.load_predictor(), S.PredictorLog())
        byb = {h["name"]: h for h in q2b["holds"]}
        self.assertAlmostEqual(byb["h13_c100_m200"]["pred"]["C"], 70.0 + (expected_hold(s, "h13_c100_m200")["t0"] - 70.0) * math.exp(-expected_hold(s, "h13_c100_m200")["h"] / 45.0), places=9)
        self.assertAlmostEqual(byb["h12_c100_m0"]["err"]["C"], 0.0, places=5)           # a training hold ignores the all-training fit

    def test_the_hold_never_reaching_75_is_reported_so_and_no_method_predicts_a_reach(self):
        for h in self.q2["holds"]:
            self.assertFalse(h["reached_75"], h["name"])
            self.assertFalse(h["t_end_ge_75"], h["name"])
            self.assertEqual(h["pred_reach"], {"A": False, "B": False, "C": False}, h["name"])

    def test_the_mean_absolute_errors_of_each_set_are_those_of_the_per_hold_errors(self):
        for split, names in (("train", [n for n, _, _ in HOLD_TABLE[:13]]), ("test", [n for n, _, _ in HOLD_TABLE[13:]])):
            for m in "ABC":
                want = math.fsum(self.by[n]["abs_err"][m] for n in names) / len(names)
                self.assertAlmostEqual(self.q2["sets"][split]["mae"][m], want, places=12)
                self.assertEqual(self.q2["sets"][split]["n"][m], len(names))
        self.assertEqual(self.q2["sets"]["all"]["n"]["A"], 15)

    def test_the_decision_is_the_decision_rule_applied_to_those_errors(self):
        mae = {s: self.q2["sets"][s]["mae"] for s in ("train", "test", "all")}
        self.assertLess(mae["train"]["C"], 1e-4)
        if mae["train"]["A"] - mae["train"]["C"] > 0.54 and mae["test"]["A"] - mae["test"]["C"] > 0.54:
            self.assertTrue(self.q2["comparison"]["pairs"]["C>A"]["overall"])
        for x in "ABC":
            for y in "ABC":
                if x != y:
                    pair = self.q2["comparison"]["pairs"]["%s>%s" % (x, y)]
                    self.assertEqual(pair["overall"], all(pair[s]["beats"] for s in ("train", "test", "all")))
        winner = self.q2["comparison"]["winner"]
        if winner:
            self.assertTrue(all(self.q2["comparison"]["pairs"]["%s>%s" % (winner, o)]["overall"] for o in "ABC" if o != winner))

    def test_the_memory_relation_uses_the_t_end_of_the_ten_holds_of_the_five_pairs(self):
        mem = self.q2["memory"]
        for pair in mem["pairs"]:
            self.assertAlmostEqual(pair["diff"], self.by[pair["high"]]["t_end"] - self.by[pair["low"]]["t_end"], places=12)
        want_stated = all(abs(p["diff"]) > 0.54 for p in mem["pairs"]) and len({p["diff"] > 0 for p in mem["pairs"]}) == 1
        self.assertEqual(mem["stated"], want_stated)

    def test_the_fits_are_reported_with_pairs_and_sse(self):
        self.assertEqual(self.q2["fits"]["all_training"]["tau"], 45.0)
        self.assertGreater(self.q2["fits"]["all_training"]["n_pairs"], 1000)
        self.assertEqual(sorted(int(k) for k in self.q2["fits"]["logo"]), list(range(13)))


class Q2ScenarioTests(TmpCase):
    def run_q2(self, session):
        return q2_of(self, session)[0]

    def test_a_hold_that_reaches_75_is_reached_and_the_others_are_not(self):
        q2 = self.run_q2(Session(bump={"h12_c100_m0": 25.0}))
        by = {h["name"]: h for h in q2["holds"]}
        self.assertTrue(by["h12_c100_m0"]["reached_75"])
        self.assertEqual([n for n, h in by.items() if h["reached_75"]], ["h12_c100_m0"])
        # method A predicts T0, which is below 75 here: a predicted reach is max(T0, prediction) >= 75
        self.assertFalse(by["h12_c100_m0"]["pred_reach"]["A"])
        self.assertEqual(by["h12_c100_m0"]["t_end_ge_75"], by["h12_c100_m0"]["t_end"] >= 75.0)

    def test_a_predicted_reach_is_max_of_t0_and_the_prediction_at_75_or_more(self):
        q2 = self.run_q2(Session(bump={"h13_c100_m200": 25.0, "h14_c100_m400": 25.0}))
        by = {h["name"]: h for h in q2["holds"]}
        for name, h in by.items():
            for m in "ABC":
                self.assertEqual(h["pred_reach"][m], max(h["t0"], h["pred"][m]) >= 75.0, (name, m))
        self.assertTrue(by["h13_c100_m200"]["reached_75"] and by["h14_c100_m400"]["reached_75"])
        self.assertFalse(any(by[n]["reached_75"] for n in by if n not in ("h13_c100_m200", "h14_c100_m400")))

    def test_a_cpu_stop_in_h13_leaves_the_test_set_not_available_and_no_overall_winner(self):
        base = Session()
        s = Session(cpu_stop_at_s=base.hold("h13_c100_m200").start_s + 20.0, bump={"h13_c100_m200": 30.0})
        q2 = self.run_q2(s)
        by = {h["name"]: h for h in q2["holds"]}
        self.assertTrue(q2["scored"])
        self.assertFalse(by["h13_c100_m200"]["valid"])
        self.assertFalse(by["h14_c100_m400"]["valid"])
        self.assertIn("interrupted", " ".join(by["h13_c100_m200"]["reasons"]))
        self.assertIsNone(by["h13_c100_m200"]["t_end"])
        self.assertEqual(q2["sets"]["test"]["n"], {"A": 0, "B": 0, "C": 0})
        self.assertFalse(q2["comparison"]["pairs"]["C>A"]["test"]["available"])
        self.assertFalse(q2["comparison"]["pairs"]["C>A"]["overall"])
        self.assertIsNone(q2["comparison"]["winner"])
        self.assertEqual(q2["sets"]["train"]["n"]["A"], 13)

    def test_a_misaligned_session_is_not_scored_for_q2(self):
        q2 = self.run_q2(Session(gap_ms=20000))
        self.assertFalse(q2["scored"])
        self.assertIn("misaligned", q2["not_scored_reason"])
        self.assertEqual([h["name"] for h in q2["holds"]], [n for n, _, _ in HOLD_TABLE])
        self.assertTrue(all(h["t_end"] is None for h in q2["holds"]))
        self.assertIsNone(q2["comparison"]["winner"])

    def test_a_hold_missing_from_the_memory_log_is_listed_with_its_reason_and_not_scored(self):
        s = Session()
        f = write_files(self.dir, s)
        rx, cpu = S.load_receiver(f.receiver), S.load_stimulus(f.cpu, "cpu")
        mem = S.load_stimulus(self.raw("m.jsonl", jsonl_bytes([e for e in s.mem_events if e.get("name") != "h09_c75_m400"])), "mem")
        al = S.align(cpu, mem)
        q2 = S.q2_analyse(rx, al, S.fit_all(S.training_pairs(rx, al)), S.load_predictor(), S.PredictorLog())
        by = {h["name"]: h for h in q2["holds"]}
        self.assertFalse(by["h09_c75_m400"]["valid"])
        self.assertIn("memory", " ".join(by["h09_c75_m400"]["reasons"]))
        self.assertEqual(q2["sets"]["train"]["n"]["A"], 12)

    def test_a_hold_that_never_started_is_listed_as_not_run(self):
        base = Session()
        s = Session(cpu_stop_at_s=base.hold("h13_c100_m200").start_s + 20.0)
        by = {h["name"]: h for h in self.run_q2(s)["holds"]}
        self.assertFalse(by["h14_c100_m400"]["valid"])
        self.assertIn("no phase_start in the CPU log", " ".join(by["h14_c100_m400"]["reasons"]))

    def test_method_c_has_no_prediction_when_its_fit_is_not_usable_and_the_others_still_do(self):
        s = Session()
        f = write_files(self.dir, s)
        rx, cpu, mem = S.load_receiver(f.receiver), S.load_stimulus(f.cpu, "cpu"), S.load_stimulus(f.mem, "mem")
        al = S.align(cpu, mem)
        dead = S.Fit(False, None, None, None, None, None, 0, None, "singular")
        q2 = S.q2_analyse(rx, al, (dead, {g: dead for g in range(13)}), S.load_predictor(), S.PredictorLog())
        for h in q2["holds"]:
            self.assertIsNone(h["pred"]["C"])
            self.assertIsNone(h["err"]["C"])
            self.assertIsNotNone(h["pred"]["A"])
            self.assertIsNotNone(h["pred"]["B"])
        self.assertEqual(q2["sets"]["all"]["n"], {"A": 15, "B": 15, "C": 0})
        self.assertIsNone(q2["sets"]["all"]["mae"]["C"])

    def test_a_hold_without_a_cpu_reading_in_its_window_has_no_prediction_by_method_c(self):
        s = Session(drop_cpu_seqs=range(0, 100000))
        q2 = self.run_q2(s)
        # no cpu_utilization at all: the loads of every pair are missing, so C is not fitted either
        self.assertTrue(all(h["pred"]["C"] is None for h in q2["holds"]))
        self.assertTrue(all(h["x"] is None for h in q2["holds"]))

    def test_the_horizon_of_a_hold_is_capped_at_300_s(self):
        s = Session(hold_s=400, rest_s=60, last_rest_s=60, tail_s=400)
        f = write_files(self.dir, s)
        rx, cpu, mem = S.load_receiver(f.receiver), S.load_stimulus(f.cpu, "cpu"), S.load_stimulus(f.mem, "mem")
        dead = S.Fit(False, None, None, None, None, None, 0, None, "not fitted here")          # the fit is not what this test is about
        q2 = S.q2_analyse(rx, S.align(cpu, mem), (dead, {g: dead for g in range(13)}), S.load_predictor(), S.PredictorLog())
        by = {h["name"]: h for h in q2["holds"]}
        self.assertTrue(all(h["h_s"] <= 300.0 for h in by.values() if h["valid"]))
        self.assertEqual(by["h05_c25_m400"]["h_s"], 300.0)
        want = expected_hold(s, "h05_c25_m400")
        self.assertGreater(s.times_ms[want["i1"]] - s.times_ms[want["i0"]], 300000)             # uncapped it would be about 390 s


# ==========================================================================
# Section 8 (descriptives), section 9 (75 C never reached), run problems
# ==========================================================================
class DescriptiveTests(MiniCase):
    def build(self, temps, phases=None, end_ms=391000):
        rx = self.rx(temps)
        cpu = self.cpu_log(phases or [("h00_c0_m0", 0), ("h13_c100_m200", 67000)], end_ms)
        return rx, cpu

    def test_the_highest_reading_its_time_the_phase_it_was_in_and_75_minus_it_when_below_75(self):
        temps = [60.0] * 130
        temps[10] = 73.5
        temps[100] = 73.0
        rx, cpu = self.build(temps)
        d = S.describe_temps(rx.points, S.phase_intervals(cpu))
        self.assertEqual((d["highest"]["value"], d["highest"]["t_ms"], d["highest"]["phase"]), (73.5, 31000, "h00_c0_m0"))
        self.assertAlmostEqual(d["highest"]["below_75_by"], 1.5)

    def test_when_75_is_reached_there_is_no_distance_below_it_and_the_phase_is_that_of_the_highest(self):
        rx, cpu = self.build(scen1_temps())
        d = S.describe_temps(rx.points, S.phase_intervals(cpu))
        self.assertEqual((d["highest"]["value"], d["highest"]["t_ms"], d["highest"]["phase"]), (78.0, 367000, "h13_c100_m200"))
        self.assertIsNone(d["highest"]["below_75_by"])

    def test_the_highest_reading_outside_every_phase_is_said_to_be_before_or_after_them(self):
        temps = [60.0] * 130
        temps[2] = 70.0
        rx, cpu = self.build(temps, phases=[("h00_c0_m0", 40000)])
        self.assertEqual(S.describe_temps(rx.points, S.phase_intervals(cpu))["highest"]["phase"], "before the first phase_start")
        temps = [60.0] * 130
        temps[125] = 70.0
        rx, cpu = self.build(temps, end_ms=100000)
        self.assertEqual(S.describe_temps(rx.points, S.phase_intervals(cpu))["highest"]["phase"], "after the end event")

    def test_readings_at_70_75_and_80_and_the_estimated_minutes_from_the_median_spacing(self):
        # HAND: 70.0, 71.0, 69.9 then 76, 77, 78, 77, 76, 75.0: >= 70: 8 readings, >= 75: 6, >= 80: 0; spacing 3 s
        temps = scen1_temps()
        temps[50:53] = [70.0, 71.0, 69.9]
        rx, cpu = self.build(temps)
        d = S.describe_temps(rx.points, S.phase_intervals(cpu))
        self.assertEqual(d["median_spacing_s"], 3.0)
        self.assertEqual([(c["level"], c["readings"]) for c in d["counts"]], [(70.0, 8), (75.0, 6), (80.0, 0)])
        self.assertAlmostEqual(d["counts"][0]["minutes"], 8 * 3.0 / 60.0)
        self.assertAlmostEqual(d["counts"][1]["minutes"], 6 * 3.0 / 60.0)
        self.assertEqual(d["counts"][2]["minutes"], 0.0)

    def test_a_reading_of_exactly_80_counts_as_80(self):
        temps = [60.0] * 130
        temps[40] = 80.0
        rx, cpu = self.build(temps)
        self.assertEqual(S.describe_temps(rx.points, S.phase_intervals(cpu))["counts"][2]["readings"], 1)

    def test_the_median_spacing_is_the_median_of_the_gaps_between_consecutive_readings(self):
        pts = pts_from([(0, 60.0), (3, 60.0), (6, 60.0), (60, 60.0), (63, 60.0)])
        self.assertEqual(S.describe_temps(pts, [])["median_spacing_s"], 3.0)


class NeverReachedTests(TmpCase):
    def test_the_sentence_of_section_9_names_the_highest_reading_the_distance_below_and_the_phase(self):
        s = Session()
        report = S.score(*self.paths(s))
        nr = report["never_reached"]
        top = max(s.temps)
        m = re.match(r"^No reading reached 75\.0 C in this session; the highest was (\d+\.\d{3}) C \((\d+\.\d{3}) C below\), in (\S+), "
                     r"with this schedule, this starting temperature and this room$", nr["text"])
        self.assertIsNotNone(m, nr["text"])
        self.assertAlmostEqual(float(m.group(1)), top, places=3)
        self.assertAlmostEqual(float(m.group(2)), 75.0 - top, places=3)
        i = s.temps.index(top)
        t = (s.times_ms[i] - s.stim0_ms) / 1000.0
        want = next(p.name for p in s.plan if p.start_s <= t < p.start_s + p.dur_s)
        self.assertEqual(m.group(3), want)

    def paths(self, s):
        f = write_files(self.dir, s)
        return f.receiver, f.cpu, f.mem

    def test_q1_then_has_no_event_no_episode_and_the_note_that_it_tested_quiet_not_warning_in_time(self):
        report = S.score(*self.paths(Session()))
        nr = report["never_reached"]
        self.assertIn("Q1 could not test whether a method warns in time, only whether it stays quiet", nr["q1_text"])
        self.assertEqual(report["q1"]["episodes"], [])
        self.assertFalse(report["q1"]["any_event"])
        for split in ("test", "training"):
            for view in ("all", "own_below_75"):
                for m in "ABC":
                    c = report["q1"]["cells"][split][view]["methods"][m]
                    self.assertEqual((c["hits"], c["misses"]), (0, 0))
        self.assertEqual(set(nr["max_forecast"]), {"A", "B", "C"})

    def test_q2_is_still_scored_reached_is_no_for_every_hold_and_a_predicted_reach_is_a_false_prediction(self):
        report = S.score(*self.paths(Session()))
        self.assertTrue(report["q2"]["scored"])
        self.assertEqual(report["never_reached"]["false_predictions"], [])
        self.assertIn("'reached 75' is no for every hold", report["never_reached"]["q2_text"])
        # a method that predicts a reach where there was none is listed: make method C think the Pi will be hot
        s = Session()
        f = write_files(self.dir, s)

        def hot_predict(history, now, node_id):
            return {"cpu_temperature_c": 90.0}

        report2 = S.score(f.receiver, f.cpu, f.mem, predict=hot_predict)
        fp = report2["never_reached"]["false_predictions"]
        self.assertEqual(len(fp), 15)
        self.assertEqual({(x["method"]) for x in fp}, {"B"})
        self.assertIn("false prediction", report2["never_reached"]["q2_text"])

    def test_the_data_are_not_used_to_move_the_threshold(self):
        report = S.score(*self.paths(Session()))
        self.assertIn("not used to move the 75 C threshold", report["never_reached"]["threshold_text"])

    def test_when_75_is_reached_the_branch_is_absent(self):
        report = S.score(*self.paths(Session(bump={"h12_c100_m0": 25.0})))
        self.assertIsNone(report["never_reached"])
        self.assertTrue(report["reached_75"])


class RunProblemTests(TmpCase):
    def problems(self, s, **kw):
        f = write_files(self.dir, s)
        return S.score(f.receiver, f.cpu, f.mem, **kw)["run_problems"]

    def kinds(self, problems):
        return {p["kind"] for p in problems}

    def test_a_clean_session_has_none_of_the_problems_the_scorer_can_see(self):
        probs = self.problems(Session())
        self.assertEqual(self.kinds(probs) - {"not_checked"}, set())

    def test_the_things_the_scorer_cannot_see_are_said_not_to_be_checked(self):
        probs = self.problems(Session())
        text = " ".join(p["text"] for p in probs if p["kind"] == "not_checked")
        self.assertIn("throttled", text)
        self.assertIn("dropped connection", text)

    def test_a_gap_over_10_s_between_messages_is_a_run_problem(self):
        s = Session()
        s.receiver_records = [r for r in s.receiver_records if not (r.get("type") == "sample" and 50 <= r["seq"] <= 54)]
        probs = self.problems(s)
        self.assertIn("gap", self.kinds(probs))
        self.assertIn("18.000", " ".join(p["text"] for p in probs if p["kind"] == "gap"))     # HAND: 5 missing messages, seq 49 to 55 = 6 * 3 s

    def test_a_thermal_guard_stop_a_start_gap_and_an_instance_ending_before_the_other(self):
        base = Session()
        s = Session(cpu_stop_at_s=base.hold("h13_c100_m200").start_s + 20.0)
        probs = self.problems(s)
        self.assertIn("thermal_guard", self.kinds(probs))
        self.assertIn("instance_ended_before_the_other", self.kinds(probs))
        self.assertIn("start_gap", self.kinds(self.problems(Session(gap_ms=20000))))

    def test_a_refused_memory_phase_and_a_warning_are_run_problems(self):
        s = Session()
        mem = list(s.mem_events)
        mem.insert(5, {"type": "phase_refused", "index": 9, "name": "h09_c75_m400", "reason": "MemAvailable", "t_epoch_ms": s.stim0_ms + 1})
        cpu = list(s.cpu_events)
        cpu.insert(5, {"type": "warning", "message": "temperature unreadable", "t_epoch_ms": s.stim0_ms + 1})
        s.mem_events, s.cpu_events = mem, cpu
        probs = self.problems(s)
        self.assertIn("phase_refused", self.kinds(probs))
        self.assertIn("warning", self.kinds(probs))

    def test_a_missing_end_event_is_a_run_problem(self):
        s = Session()
        s.mem_events = [e for e in s.mem_events if e["type"] != "end"]
        self.assertIn("instance_ended_before_the_other", self.kinds(self.problems(s)))


# ==========================================================================
# The whole scorer on fixtures
# ==========================================================================
class EndToEndTests(TmpCase):
    def score(self, s, **kw):
        f = write_files(self.dir, s)
        return S.score(f.receiver, f.cpu, f.mem, **kw)

    def test_a_clean_session_that_never_reaches_75(self):
        s = Session()
        r = self.score(s)
        self.assertFalse(r["reached_75"])
        self.assertFalse(r["alignment"]["misaligned"])
        self.assertTrue(r["q2"]["scored"])
        self.assertEqual(r["q1"]["origins"]["total"], len(s.times_ms) - 9)
        self.assertEqual(r["q1"]["episodes"], [])

    def test_reaching_75_in_h12_only(self):
        s = Session(bump={"h12_c100_m0": 25.0})
        r = self.score(s)
        self.assertTrue(r["reached_75"])
        eps = r["q1"]["episodes"]
        self.assertGreaterEqual(len(eps), 1)
        self.assertTrue(all(e["phase"] in ("h12_c100_m0", "rest_h12") for e in eps))
        self.assertEqual(eps[0]["hold"], "h12_c100_m0")
        self.assertEqual(eps[0]["split"], "training")
        # the test region has no event: its primary cell has no hit and no miss
        primary = r["q1"]["cells"]["test"]["own_below_75"]
        self.assertEqual(primary["event_origins"], 0)
        top = max(s.temps)
        t = (s.times_ms[s.temps.index(top)] - s.stim0_ms) / 1000.0
        self.assertEqual(r["descriptives"]["highest"]["phase"], next(p.name for p in s.plan if p.start_s <= t < p.start_s + p.dur_s))
        self.assertEqual(r["descriptives"]["highest"]["value"], top)

    def test_reaching_75_in_h13_and_h14(self):
        s = Session(bump={"h13_c100_m200": 25.0, "h14_c100_m400": 25.0})
        r = self.score(s)
        eps = r["q1"]["episodes"]
        # in this fast fixture the two holds are less than 300 s apart, so by the rules (S2) they make ONE episode, which starts in h13
        self.assertEqual(len(eps), 1)
        self.assertEqual(eps[0]["hold"], "h13_c100_m200")
        self.assertTrue(all(e["split"] == "test" for e in eps))
        by = {h["name"]: h for h in r["q2"]["holds"]}
        self.assertTrue(by["h13_c100_m200"]["reached_75"] and by["h14_c100_m400"]["reached_75"])
        primary = r["q1"]["cells"]["test"]["own_below_75"]
        self.assertGreater(primary["event_origins"], 0)
        self.assertGreaterEqual(primary["independent_episodes"], 1)
        # the invariants of the four counts in every cell
        for split in ("test", "training"):
            for view in ("all", "own_below_75"):
                cell = r["q1"]["cells"][split][view]
                for m in "ABC":
                    c = cell["methods"][m]
                    self.assertEqual(c["hits"] + c["misses"] + c["false_alarms"] + c["correct_negatives"] + c["no_forecast"], cell["scored"])

    def test_a_cpu_stop_on_thermal_limit_in_h13(self):
        base = Session()
        s = Session(cpu_stop_at_s=base.hold("h13_c100_m200").start_s + 20.0, bump={"h13_c100_m200": 30.0})
        r = self.score(s)
        self.assertTrue(r["q1"]["cpu_instance_incomplete"])
        self.assertIn("secondary", r["q1"]["training_label"])
        self.assertFalse(r["q1"]["test_region_empty"])                  # h13 started: the test region is partial, not reassigned
        self.assertEqual(r["alignment"]["cpu_interrupted_from"], "h13_c100_m200")
        self.assertEqual(r["q2"]["sets"]["test"]["n"]["A"], 0)
        self.assertIn("thermal_guard", {p["kind"] for p in r["run_problems"]})
        self.assertEqual(r["stimulus"]["cpu"]["end_reason"], "thermal-limit")
        self.assertEqual(r["stimulus"]["mem"]["end_reason"], "completed")

    def test_a_start_gap_over_15_s_is_misaligned_q1_is_scored_and_q2_is_not(self):
        r = self.score(Session(gap_ms=20000))
        self.assertTrue(r["alignment"]["misaligned"])
        self.assertFalse(r["q2"]["scored"])
        self.assertGreater(r["q1"]["origins"]["scored"], 0)
        c = r["q1"]["cells"]["training"]["all"]["methods"]["C"]
        self.assertEqual(c["no_forecast"], r["q1"]["cells"]["training"]["all"]["scored"])        # no joint-valid segment: C is not fitted
        self.assertFalse(r["q2"]["fits"]["all_training"]["usable"])

    def test_a_restarted_pair_is_scored_from_the_2_logs_and_the_aborted_logs_are_never_read(self):
        s = Session(lead_s=160)
        f = write_files(self.dir, s, prefix="")
        # the aborted first attempt: unreadable on purpose, so any attempt to read it would raise an error
        (self.dir / "stimulus_cpu_1.jsonl").write_bytes(b"not json\n")
        (self.dir / "stimulus_mem_1.jsonl").write_bytes(b"not json\n")
        two_cpu, two_mem = self.dir / "stimulus_cpu_2.jsonl", self.dir / "stimulus_mem_2.jsonl"
        two_cpu.write_bytes(f.cpu.read_bytes())
        two_mem.write_bytes(f.mem.read_bytes())
        r = S.score(f.receiver, two_cpu, two_mem)
        names = {v["name"] for v in r["inputs"].values() if v}
        self.assertEqual(names, {"receiver.jsonl", "stimulus_cpu_2.jsonl", "stimulus_mem_2.jsonl"})
        # HAND: the stimulus starts 160 s after the first reading; readings every 3 s, origins from the 10th (index 9, 27 s):
        # indices 9..53 (27 s to 159 s) are before the first phase_start = 45 origins, all with their full lookahead
        u = r["q1"]["ungrouped"]["before"]
        self.assertEqual((u["origins"], u["full_lookahead"]), (45, 45))
        self.assertFalse(r["alignment"]["misaligned"])

    def test_nul_padding_at_the_end_of_each_log_is_counted_and_changes_no_result(self):
        s = Session()
        clean = self.score(s)
        d2 = self.dir / "padded"
        d2.mkdir()
        f = write_files(d2, s, nul=64)
        padded = S.score(f.receiver, f.cpu, f.mem)
        for key in ("receiver", "stimulus_cpu", "stimulus_mem"):
            self.assertEqual(clean["inputs"][key]["nul_bytes"], 0)
            self.assertEqual(padded["inputs"][key]["nul_bytes"], 64)
            self.assertNotEqual(clean["inputs"][key]["sha256"], padded["inputs"][key]["sha256"])
            self.assertEqual(padded["inputs"][key]["sha256"], sha_of(d2 / ("%s.jsonl" % {"receiver": "receiver", "stimulus_cpu": "stimulus_cpu", "stimulus_mem": "stimulus_mem"}[key])))
        for key in ("q1", "q2", "alignment", "descriptives", "never_reached", "run_problems"):
            self.assertEqual(json.dumps(clean[key], sort_keys=True), json.dumps(padded[key], sort_keys=True), key)

    def test_samples_missing_cpu_utilization_are_left_out_of_method_c_and_counted(self):
        # HAND: sample 0 never has cpu_utilization; also drop 100 and 250: of those only 100 and 250 are origins (index >= 9)
        s = Session(drop_cpu_seqs=(0, 100, 250))
        r = self.score(s)
        self.assertEqual(r["q1"]["origins"]["without_load"], 2)
        by_cell = r["q1"]["cells"]
        c_missing = sum(by_cell[sp]["all"]["methods"]["C"]["no_forecast"] for sp in ("test", "training"))
        self.assertEqual(c_missing, 2)                                    # both are scored origins (index <= len - 101)
        self.assertEqual(sum(by_cell[sp]["all"]["methods"]["A"]["no_forecast"] for sp in ("test", "training")), 0)
        self.assertEqual(r["data"]["absent"]["cpu_utilization"], 3)

    def test_an_instance_that_ends_early_loses_the_later_holds_and_is_reported(self):
        base = Session()
        s = Session(mem_stop_at_s=base.hold("h10_c75_m0").start_s + 30.0)
        r = self.score(s)
        self.assertEqual(r["q2"]["sets"]["train"]["n"]["A"], 10)
        self.assertEqual(r["q2"]["sets"]["test"]["n"]["A"], 0)
        self.assertEqual(r["stimulus"]["mem"]["end_reason"], "SIGINT")
        self.assertIn("instance_ended_before_the_other", {p["kind"] for p in r["run_problems"]})
        s2 = Session(cpu_stop_at_s=base.hold("h12_c100_m0").start_s + 30.0, cpu_end_reason="SIGINT")
        r2 = self.score(s2)
        self.assertEqual(r2["q2"]["sets"]["train"]["n"]["A"], 12)
        self.assertNotIn("thermal_guard", {p["kind"] for p in r2["run_problems"]})

    def test_a_noisy_session_is_fitted_close_to_the_generating_model(self):
        r = self.score(Session(noise_sd=0.15, jitter_ms=400, seed=7))
        fit = r["q2"]["fits"]["all_training"]
        self.assertTrue(fit["usable"])
        self.assertIn(fit["tau"], (30.0, 45.0, 60.0))
        self.assertAlmostEqual(fit["a"], 42.0, delta=3.0)
        self.assertAlmostEqual(fit["b"], 0.18, delta=0.05)
        self.assertAlmostEqual(fit["d"], 0.04, delta=0.1)

    def test_a_session_without_a_memory_log_is_scored_for_q1_and_q2_is_not_available(self):
        s = Session()
        f = write_files(self.dir, s)
        r = S.score(f.receiver, f.cpu, None)
        self.assertTrue(r["alignment"]["misaligned"])
        self.assertFalse(r["q2"]["scored"])
        self.assertIsNone(r["inputs"]["stimulus_mem"])
        self.assertGreater(r["q1"]["origins"]["scored"], 0)

    def test_the_predictor_is_called_for_every_origin_and_hold_and_its_calls_are_counted(self):
        r = self.score(Session())
        self.assertEqual(r["predictor"]["log"]["calls"], r["q1"]["origins"]["total"] * 100 + 15)
        self.assertEqual(r["predictor"]["log"]["failures"], 0)

    def test_the_fits_of_the_report_are_the_all_training_fit_and_13_leave_one_group_out_fits(self):
        r = self.score(Session())
        self.assertEqual(sorted(int(k) for k in r["q2"]["fits"]["logo"]), list(range(13)))
        self.assertTrue(all(f["usable"] for f in r["q2"]["fits"]["logo"].values()))
        self.assertGreater(r["q2"]["fits"]["all_training"]["n_pairs"], max(f["n_pairs"] for f in r["q2"]["fits"]["logo"].values()))

    def test_the_report_is_json_serialisable(self):
        json.dumps(self.score(Session(bump={"h13_c100_m200": 25.0})), sort_keys=True)


# ==========================================================================
# The text, the header, the command line
# ==========================================================================
class OutputAndCliTests(TmpCase):
    def run_main(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = S.main(argv)
        return code, out.getvalue(), err.getvalue()

    def args(self, f, *extra):
        return ["--receiver", str(f.receiver), "--stimulus-cpu", str(f.cpu), "--stimulus-mem", str(f.mem)] + list(extra)

    def test_the_first_line_is_the_result_of_the_rules_hash_check(self):
        f = write_files(self.dir, Session())
        code, out, _ = self.run_main(self.args(f, "--rules", str(RULES_NOTE)))
        self.assertEqual(code, 0)
        first = out.splitlines()[0]
        self.assertTrue(first.startswith("RULES CHECK"), first)
        self.assertIn("MATCHES", first)
        self.assertIn(RULES_SHA256, first)

    def test_a_rules_file_that_differs_is_a_warning_and_the_scorer_still_runs(self):
        f = write_files(self.dir, Session())
        other = self.raw("rules_changed.md", RULES_NOTE.read_bytes() + b"\nchanged\n")
        code, out, err = self.run_main(self.args(f, "--rules", str(other)))
        self.assertEqual(code, 0)
        first = out.splitlines()[0]
        self.assertIn("DIFFERS", first)
        self.assertIn("WARNING", first)
        self.assertIn(hashlib.sha256(other.read_bytes()).hexdigest(), first)
        self.assertIn("Q1", out)

    def test_a_rules_file_that_cannot_be_read_is_a_warning_too(self):
        f = write_files(self.dir, Session())
        code, out, _ = self.run_main(self.args(f, "--rules", str(self.dir / "nope.md")))
        self.assertEqual(code, 0)
        self.assertIn("could not be read", out.splitlines()[0])

    def test_the_default_rules_file_is_the_one_in_the_repository(self):
        f = write_files(self.dir, Session())
        code, out, _ = self.run_main(self.args(f))
        self.assertIn("MATCHES", out.splitlines()[0])

    def test_the_scorers_own_sha256_and_every_inputs_sha256_are_printed(self):
        f = write_files(self.dir, Session(), nul=17)
        code, out, _ = self.run_main(self.args(f))
        self.assertIn(sha_of(SCRIPT), out)
        for path in (f.receiver, f.cpu, f.mem):
            self.assertIn(sha_of(path), out)
            self.assertIn(path.name, out)
        self.assertIn(PREDICTOR_SHA256, out)
        self.assertIn("NUL bytes stripped: 17", out)

    def test_the_header_lists_the_ambiguities_and_says_the_most_literal_reading_was_implemented(self):
        f = write_files(self.dir, Session())
        _, out, _ = self.run_main(self.args(f))
        self.assertIn("AMBIGUITIES", out)
        self.assertIn("most literal reading", out)
        self.assertGreaterEqual(len(S.AMBIGUITIES), 15)
        for item in S.AMBIGUITIES:
            self.assertIn(item, out)

    def test_the_output_is_the_same_on_every_run(self):
        f = write_files(self.dir, Session(bump={"h12_c100_m0": 25.0}))
        _, first, _ = self.run_main(self.args(f))
        _, second, _ = self.run_main(self.args(f))
        self.assertEqual(first, second)

    def test_the_text_carries_the_answers_the_rules_ask_for(self):
        f = write_files(self.dir, Session(bump={"h13_c100_m200": 25.0, "h14_c100_m400": 25.0}))
        _, out, _ = self.run_main(self.args(f))
        for phrase in ("Q1", "Q2", "primary cell", "No winner is declared for Q1", "lead time", "hits", "false alarms", "independent episodes",
                       "all-training fit", "leave-one-group-out", "memory held (resident)", "A beats", "no clear winner",
                       "not a validation", "joint window", "start gap"):
            self.assertIn(phrase, out, phrase)

    def test_the_never_reached_sentence_is_printed(self):
        f = write_files(self.dir, Session())
        _, out, _ = self.run_main(self.args(f))
        self.assertIn("No reading reached 75.0 C in this session; the highest was", out)

    def test_no_ip_address_mac_user_name_or_token_is_printed(self):
        f = write_files(self.dir, Session())
        _, out, _ = self.run_main(self.args(f))
        self.assertIsNone(re.search(r"\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b", out))
        self.assertNotIn("min" + "hh", out.lower())

    def test_json_is_created_exclusively_and_never_overwritten(self):
        f = write_files(self.dir, Session())
        target = self.dir / "result.json"
        code, _, _ = self.run_main(self.args(f, "--json", str(target)))
        self.assertEqual(code, 0)
        written = target.read_bytes()
        self.assertEqual(json.loads(written)["rules"]["matches"], True)
        code, out, err = self.run_main(self.args(f, "--json", str(target)))
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertIn("will not be overwritten", err)
        self.assertEqual(target.read_bytes(), written)

    def test_an_existing_file_is_not_overwritten_even_when_it_is_empty(self):
        f = write_files(self.dir, Session())
        target = self.raw("keep.json", b"")
        code, _, err = self.run_main(self.args(f, "--json", str(target)))
        self.assertEqual(code, 2)
        self.assertEqual(target.read_bytes(), b"")

    def test_json_is_never_written_under_a_pi_runs_directory(self):
        f = write_files(self.dir, Session())
        runs = self.dir / "_pi_runs"
        runs.mkdir()
        code, _, err = self.run_main(self.args(f, "--json", str(runs / "x.json")))
        self.assertEqual(code, 2)
        self.assertFalse((runs / "x.json").exists())

    def test_json_in_a_missing_directory_is_an_error(self):
        f = write_files(self.dir, Session())
        code, _, err = self.run_main(self.args(f, "--json", str(self.dir / "nodir" / "x.json")))
        self.assertEqual(code, 2)

    def test_nothing_is_written_but_the_json_and_no_input_is_changed(self):
        f = write_files(self.dir, Session(), nul=23)
        before = {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in self.dir.iterdir()}
        self.run_main(self.args(f))
        after = {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in self.dir.iterdir()}
        self.assertEqual(before, after)
        self.run_main(self.args(f, "--json", str(self.dir / "r.json")))
        self.assertEqual(set(p.name for p in self.dir.iterdir()) - set(before), {"r.json"})
        for name, (data, mtime) in before.items():
            self.assertEqual((self.dir / name).read_bytes(), data)

    def test_a_malformed_line_is_exit_2_with_the_file_and_line_named_and_nothing_on_stdout(self):
        f = write_files(self.dir, Session())
        bad = self.raw("bad_receiver.jsonl", f.receiver.read_bytes().split(b"\n")[0] + b"\nnot json\n")
        code, out, err = self.run_main(["--receiver", str(bad), "--stimulus-cpu", str(f.cpu), "--stimulus-mem", str(f.mem)])
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertTrue(err.startswith("ERROR"))
        self.assertIn("bad_receiver.jsonl line 2", err)

    def test_a_missing_input_file_is_exit_2(self):
        f = write_files(self.dir, Session())
        code, _, err = self.run_main(["--receiver", str(self.dir / "nope.jsonl"), "--stimulus-cpu", str(f.cpu), "--stimulus-mem", str(f.mem)])
        self.assertEqual(code, 2)
        self.assertIn("nope.jsonl", err)

    def test_a_rehearsal_log_is_refused(self):
        f = write_files(self.dir, Session())
        text = f.cpu.read_text(encoding="utf-8").replace("h01_c0_m200", "x01_c25_m100")
        bad = self.raw("rehearsal_cpu.jsonl", text.encode("utf-8"))
        code, _, err = self.run_main(["--receiver", str(f.receiver), "--stimulus-cpu", str(bad), "--stimulus-mem", str(f.mem)])
        self.assertEqual(code, 2)
        self.assertIn("rehearsal", err)

    def test_the_memory_log_is_optional_and_the_other_arguments_are_required(self):
        f = write_files(self.dir, Session())
        code, out, _ = self.run_main(["--receiver", str(f.receiver), "--stimulus-cpu", str(f.cpu)])
        self.assertEqual(code, 0)
        self.assertIn("no memory stimulus log was given", out)
        for missing in ("--receiver", "--stimulus-cpu"):
            argv = [a for pair in zip(("--receiver", "--stimulus-cpu"), (str(f.receiver), str(f.cpu))) if pair[0] != missing for a in pair]
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as ctx:
                S.main(argv)
            self.assertEqual(ctx.exception.code, 2)


class SourceSafetyTests(unittest.TestCase):
    def tree(self):
        return ast.parse(SCRIPT.read_text(encoding="utf-8"))

    def test_only_the_standard_library_and_the_unmodified_predictor_are_imported(self):
        allowed = {"__future__", "argparse", "bisect", "datetime", "hashlib", "json", "math", "re", "statistics", "sys", "fractions", "pathlib", "typing"}
        found = set()
        for node in ast.walk(self.tree()):
            if isinstance(node, ast.Import):
                found.update(a.name.split(".")[0] for a in node.names)
            elif isinstance(node, ast.ImportFrom):
                found.add((node.module or "").split(".")[0])
        self.assertEqual(found - allowed, {"twin"})
        twin_imports = [n for n in ast.walk(self.tree()) if isinstance(n, ast.ImportFrom) and (n.module or "").startswith("twin")]
        self.assertEqual([(n.module, [a.name for a in n.names]) for n in twin_imports], [("twin", ["predictor"])])

    def test_there_is_no_network_subprocess_or_file_writing_code_except_the_exclusive_json(self):
        names = set()
        for node in ast.walk(self.tree()):
            if isinstance(node, ast.Name):
                names.add(node.id)
            elif isinstance(node, ast.Attribute):
                names.add(node.attr)
            elif isinstance(node, (ast.Import, ast.ImportFrom)):
                names.update(a.name for a in node.names)
                names.add(getattr(node, "module", None) or "")
        forbidden = {"socket", "subprocess", "urllib", "http", "requests", "system", "popen", "Popen", "shutil", "tempfile", "ctypes",
                     "eval", "exec", "write_text", "write_bytes", "unlink", "rename", "remove", "rmdir", "mkdir", "touch", "makedirs",
                     "connect", "urlopen", "environ", "getenv"}
        self.assertEqual(names & forbidden, set())
        opens = [n for n in ast.walk(self.tree()) if isinstance(n, ast.Call) and getattr(n.func, "id", None) == "open"]
        self.assertEqual(len(opens), 1)
        self.assertEqual(opens[0].args[1].value, "x")
        reads = [n for n in ast.walk(self.tree()) if isinstance(n, ast.Attribute) and n.attr == "read_bytes"]
        self.assertGreaterEqual(len(reads), 2)

    def test_no_address_hardware_id_user_name_or_token_is_written_in_the_scorer_or_its_tests(self):
        user = "min" + "hh"
        dot_env = "." + "env"
        for path in (SCRIPT, Path(__file__)):
            text = path.read_text(encoding="utf-8")
            self.assertIsNone(re.search(r"\b(?:\d{1,3}\.){3}\d{1,3}\b", text), path.name)
            self.assertIsNone(re.search(r"\b(?:[0-9a-fA-F]{2}[:-]){5}[0-9a-fA-F]{2}\b", text), path.name)
            self.assertNotIn(user, text.lower(), path.name)
            self.assertNotIn(dot_env, text, path.name)

    def test_the_tests_never_name_a_log_of_the_pi_runs_directory(self):
        text = Path(__file__).read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"receiver_\d{8}T\d{6}Z", text))
        self.assertNotIn("stimulus_" + "pred1", text)
        self.assertNotIn("stimulus_" + "session1", text)
        self.assertIsNone(re.search(r"_pi_runs[/\\][A-Za-z0-9_.-]+\.(?:jsonl|log|txt)", text))

    def test_the_docstring_says_it_writes_nothing_except_json_and_names_the_rules(self):
        doc = ast.get_docstring(self.tree())
        self.assertIn("PI_THERMAL_RULES_2026-10-31.md", doc)
        self.assertIn("created exclusively", doc)


class ConstantsAgainstTheRulesNote(unittest.TestCase):
    """Each constant of the scorer is compared with the text of the rules note."""

    @classmethod
    def setUpClass(cls):
        cls.rules = RULES_NOTE.read_text(encoding="utf-8")

    def test_the_hash_of_the_rules_note_is_the_one_the_scorer_checks_against(self):
        self.assertEqual(S.RULES_SHA256, RULES_SHA256)
        self.assertEqual(S.PREDICTOR_SHA256, PREDICTOR_SHA256)
        self.assertIn(PREDICTOR_SHA256, self.rules)

    def test_overheat_tie_margin_and_rounding(self):
        self.assertIn("Overheat = `cpu_temperature_c` >= 75.0 C", self.rules)
        self.assertIn("Tie margin: 0.54 C", self.rules)
        self.assertIn("after rounding to 9 decimals", self.rules)
        self.assertIn("strictly below 74.46 C (75.0 minus the tie margin)", self.rules)
        self.assertEqual((S.OVERHEAT_C, S.TIE_MARGIN_C, S.ROUND_PLACES, S.EPISODE_LOW_C), (75.0, 0.54, 9, 74.46))

    def test_episode_gap_and_buckets(self):
        self.assertIn("more than 300 s have passed since the previous reading >= 75.0", self.rules)
        self.assertIn("[0,60) [60,120) [120,180) [180,240) [240,300]", self.rules)
        self.assertEqual(S.EPISODE_GAP_S, 300)
        self.assertEqual(S.BUCKET_EDGES_S, (60, 120, 180, 240))
        self.assertEqual(len(S.BUCKET_LABELS), 5)

    def test_grid_and_tau_grid(self):
        self.assertIn("h = 3, 6, ..., 300 s (100 points)", self.rules)
        self.assertIn("G = (10, 15, 20, 30, 45, 60, 90, 120, 180, 240, 360, 480, 720, 1080, 1620, 2400)", self.rules)
        self.assertEqual(S.GRID_S, tuple(range(3, 301, 3)))
        self.assertEqual(S.TAU_GRID_S, (10, 15, 20, 30, 45, 60, 90, 120, 180, 240, 360, 480, 720, 1080, 1620, 2400))

    def test_history_trim_slack_and_misalignment(self):
        self.assertIn("from the 10th on", self.rules)
        self.assertIn("origin o at least 6 s after the segment start", self.rules)
        self.assertIn("[joint start + 6 s, joint end)", self.rules)
        self.assertIn("at least `duration_s` minus 15 s long", self.rules)
        self.assertIn("A first-phase gap above 15 s", self.rules)
        self.assertIn("a gap over 10 s between messages", self.rules)
        self.assertEqual((S.MIN_HISTORY, S.LOAD_TRIM_S, S.JOINT_SLACK_S, S.MISALIGNED_GAP_S, S.GAP_PROBLEM_MS, S.HORIZON_S),
                         (10, 6, 15, 15, 10000, 300))

    def test_the_split_and_the_hold_names_and_the_memory_pairs(self):
        self.assertIn("Training groups: h00 to h12", self.rules)
        self.assertIn("Test groups: h13 and h14", self.rules)
        self.assertEqual((S.TRAIN_GROUPS, S.TEST_GROUPS), (tuple(range(13)), (13, 14)))
        table = re.findall(r"^\| (h\d\d_c\d+_m\d+) \| (\d+) \| (\d+) \|", self.rules, re.M)
        self.assertEqual(tuple(name for name, _, _ in table), S.HOLD_NAMES)
        self.assertEqual(S.HOLD_NAMES, tuple(name for name, _, _ in HOLD_TABLE))
        self.assertIn("(h02 and h00, h05 and h03, h07 and h08, h09 and h10, h14 and h12)", self.rules)

    def test_the_wording_of_the_memory_conclusion(self):
        self.assertIn('"%s"' % S.NO_RELATION_TEXT, self.rules)

    def test_the_node_id_is_the_one_run_1_used(self):
        spec = importlib.util.spec_from_file_location("backtest_for_node_id", ROOT / "scripts" / "backtest_pi_prediction.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules["backtest_for_node_id"] = mod
        spec.loader.exec_module(mod)
        self.assertEqual(S.NODE_ID, mod.NODE_ID)
        self.assertIn("same fixed node id string as run 1", self.rules)

    def test_the_schedule_files_agree_with_the_hold_names(self):
        cpu = json.loads((ROOT / "pi" / "stimulus_schedule.thermal_cpu.json").read_text(encoding="utf-8"))["phases"]
        self.assertEqual([p["name"] for p in cpu if p["name"].startswith("h")], list(S.HOLD_NAMES))
        self.assertTrue(all(S.group_of(p["name"]) is not None for p in cpu))


# ==========================================================================
# Tests added after the first mutation run (each kills a mutant that survived it; see the report)
# ==========================================================================
class BoundaryTests(MiniCase):
    def rx_at(self, times_ms, temps):
        recs = [sample(i, t, temp=T) for i, (t, T) in enumerate(zip(times_ms, temps))]
        return S.load_receiver(self.raw("rx_at.jsonl", jsonl_bytes(recs)))

    def episode_b(self, onset_ms):
        # 120 readings every 3 s from 1.000 s, then one reading of 80.0 at onset_ms; method B (a stub) alarms at every origin
        times = [1000 + 3000 * i for i in range(120)] + [onset_ms]
        temps = [60.0] * 120 + [80.0]
        q1 = S.q1_analyse(self.rx_at(times, temps), self.cpu_log([("h00_c0_m0", 0)], 700000), all_fits(), stub_b(0, 1e9), S.PredictorLog())
        return q1.summary["episodes"][0]["methods"]["B"]

    def test_an_alarm_at_the_last_origin_exactly_300_s_before_the_onset_still_counts_with_a_lead_time_of_300_s(self):
        # HAND: the last origin before the onset is at 358.000 s; the onset is at 658.000 s, exactly 300 s later. Origins earlier
        # than onset - 300 s are not looked at, so the run is that one origin and the lead time is 300.0 s.
        self.assertEqual(self.episode_b(658000), {"caught": True, "lead_s": 300.0})

    def test_the_run_of_alarmed_origins_stops_at_onset_minus_300_s_and_the_lead_time_is_measured_to_its_first_origin(self):
        # HAND: onset at 362.500 s. Origins are every 3 s from 1.000 s: 64.000 s is 298.5 s before it (looked at), 61.000 s is 301.5 s
        # before it (not looked at). Every origin alarms, so the run begins at 64.000 s: lead time 298.5 s, not the cap of 300 s.
        self.assertEqual(self.episode_b(362500), {"caught": True, "lead_s": 298.5})

    def test_an_alarm_more_than_300_s_before_the_onset_is_not_a_catch(self):
        # the last origin before the onset (358.000 s) is 300.001 s before an onset at 658.001 s
        self.assertEqual(self.episode_b(658001), {"caught": False, "lead_s": None})

    def test_an_origin_at_exactly_75_0_is_not_below_75(self):
        temps = [60.0] * 230
        temps[20] = 75.0
        temps[60] = 74.99
        q1 = S.q1_analyse(self.rx(temps), self.cpu_log([("h00_c0_m0", 0)], 700000), all_fits(), stub_b(0, 0), S.PredictorLog())
        everything, below = q1.summary["cells"]["training"]["all"], q1.summary["cells"]["training"]["own_below_75"]
        self.assertEqual((everything["scored"], below["scored"]), (121, 120))               # only the 75.0 origin is dropped
        self.assertEqual(below["origins"], everything["origins"] - 1)
        a_all, a_below = everything["methods"]["A"], below["methods"]["A"]
        self.assertEqual(a_all["hits"] + a_all["misses"] + a_all["false_alarms"] + a_all["correct_negatives"], 121)
        self.assertEqual(a_all["false_alarms"] - a_below["false_alarms"] + a_all["hits"] - a_below["hits"], 1)       # the 75.0 origin alarms A

    def test_the_highest_of_several_equal_readings_is_the_first_of_them(self):
        pts = pts_from([(0, 60.0), (3, 70.0), (6, 65.0), (9, 70.0)])
        d = S.describe_temps(pts, [])
        self.assertEqual(d["highest"]["t_ms"], 3000)

    def test_a_highest_reading_of_exactly_75_0_is_not_below_75(self):
        d = S.describe_temps(pts_from([(0, 60.0), (3, 75.0)]), [])
        self.assertIsNone(d["highest"]["below_75_by"])
        d = S.describe_temps(pts_from([(0, 60.0), (3, 74.5)]), [])
        self.assertAlmostEqual(d["highest"]["below_75_by"], 0.5)


class PredictedReachTests(unittest.TestCase):
    def test_a_predicted_reach_is_the_larger_of_t0_and_the_prediction_at_75_or_more(self):
        self.assertTrue(S.predicted_reach(80.0, 70.0))          # T0 is already past 75: the larger of the two counts
        self.assertTrue(S.predicted_reach(70.0, 80.0))
        self.assertTrue(S.predicted_reach(75.0, 60.0))
        self.assertTrue(S.predicted_reach(60.0, 75.0))
        self.assertFalse(S.predicted_reach(74.9, 74.9))
        self.assertFalse(S.predicted_reach(60.0, 70.0))

    def test_the_tie_rule_of_the_tau_grid_is_the_one_select_tau_applies(self):
        original = S.select_tau
        try:
            S.select_tau = lambda candidates: 2400               # the fit must ask select_tau, not decide on its own
            self.assertEqual(S.fit_pairs(model_pairs(41.0, 0.19, 0.037, 60.0)).tau, 2400.0)
        finally:
            S.select_tau = original
        self.assertEqual(S.fit_pairs(model_pairs(41.0, 0.19, 0.037, 60.0)).tau, 60.0)

    def test_the_reason_of_a_fit_that_has_too_few_pairs_says_so(self):
        for n in (0, 1, 2):
            fit = S.fit_pairs(model_pairs(41.0, 0.19, 0.037, 60.0, n=n))
            self.assertFalse(fit.usable, n)
            self.assertIn("fewer than 3 pairs", fit.reason, n)


class ExactValueFixtureTests(TmpCase):
    def q2(self, session, modify=None):
        if modify:
            modify(session)
        f = write_files(self.dir, session)
        rx, cpu, mem = S.load_receiver(f.receiver), S.load_stimulus(f.cpu, "cpu"), S.load_stimulus(f.mem, "mem")
        al = S.align(cpu, mem)
        self.blog = S.PredictorLog()
        return S.q2_analyse(rx, al, S.fit_all(S.training_pairs(rx, al)), S.load_predictor(), self.blog), f

    def test_t0_is_a_reading_exactly_at_the_window_start_when_there_is_one(self):
        # gap 0 and no allocation time: the window of every hold starts exactly at a reading
        s = Session(gap_ms=0, alloc={0: 0.0, 200: 0.0, 400: 0.0})
        q2, _ = self.q2(s)
        by = {h["name"]: h for h in q2["holds"]}
        for name in ("h03_c25_m0", "h05_c25_m400", "h12_c100_m0"):
            want = expected_hold(s, name)
            self.assertEqual(by[name]["t0_ms"], want["js"], name)
            self.assertEqual(by[name]["t0"], want["t0"], name)
            self.assertEqual(by[name]["t_end"], want["t_end"], name)            # the reading exactly at the window end is not in it

    def test_method_b_needs_10_readings_up_to_t0_and_9_are_not_enough(self):
        # HAND: the window of h00 starts 2.3 s after the CPU instance. With the instance starting 21 s after the first reading, T0 is
        # reading 8 (9 readings up to it); with 24 s it is reading 9 (10 readings).
        by21 = {h["name"]: h for h in self.q2(Session(lead_s=21))[0]["holds"]}
        self.assertEqual((self.blog.calls, self.blog.failures), (14, 0))          # predict was not even called for h00 (14 other holds)
        self.assertIsNone(by21["h00_c0_m0"]["pred"]["B"])
        self.assertIsNotNone(by21["h00_c0_m0"]["pred"]["A"])
        by24 = {h["name"]: h for h in self.q2(Session(lead_s=24))[0]["holds"]}
        self.assertIsNotNone(by24["h00_c0_m0"]["pred"]["B"])

    def test_a_reading_of_exactly_75_0_is_a_reach_for_the_hold_the_session_and_the_episodes(self):
        s = Session()
        want = expected_hold(s, "h12_c100_m0")

        def set75(sess):
            sess.receiver_records[1 + want["i1"]]["measurements"]["cpu_temperature_c"]["value"] = 75.0

        q2, f = self.q2(s, set75)
        h12 = {h["name"]: h for h in q2["holds"]}["h12_c100_m0"]
        self.assertEqual(h12["highest"], 75.0)
        self.assertTrue(h12["reached_75"])
        self.assertTrue(h12["t_end_ge_75"])
        report = S.score(f.receiver, f.cpu, f.mem)
        self.assertTrue(report["reached_75"])
        self.assertIsNone(report["never_reached"])
        self.assertIsNone(report["descriptives"]["highest"]["below_75_by"])
        self.assertEqual([(e["peak"], e["n_readings"]) for e in report["q1"]["episodes"]], [(75.0, 1)])


class JsonFailFastTests(TmpCase):
    def test_an_existing_json_file_is_refused_before_any_input_is_read(self):
        target = self.raw("exists.json", b"{}")
        err = io.StringIO()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
            code = S.main(["--receiver", str(self.dir / "no_such_receiver.jsonl"), "--stimulus-cpu", str(self.dir / "no_cpu.jsonl"), "--json", str(target)])
        self.assertEqual(code, 2)
        self.assertIn("will not be overwritten", err.getvalue())
        self.assertNotIn("no_such_receiver", err.getvalue())


if __name__ == "__main__":
    unittest.main()
