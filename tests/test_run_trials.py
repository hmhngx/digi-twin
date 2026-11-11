"""pi/run_trials.py: the trial schedule generator and the Pi-side trial runner (design: notes/PI_PROC_SAMPLER_DESIGN_2026-11-10.md,
section 5).

Almost everything runs against a fake Pi (a world with a clock, a temperature model, memory, and fake programs), so no
real process is started and no fake time is really waited. RealLinuxTests starts real children and skips elsewhere with an
explicit reason. Nothing here says anything about the Pi's real behaviour: that is UNVERIFIED-ON-PI.
"""
from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import math
import os
import re
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "pi" / "run_trials.py"
_spec = importlib.util.spec_from_file_location("run_trials_under_test", SCRIPT)
M = importlib.util.module_from_spec(_spec)
sys.modules["run_trials_under_test"] = M
_spec.loader.exec_module(M)
RA = M.RA          # pi/run_apps.py as the runner imported it (it is frozen and only imported, never edited)

SPEC_FILE = ROOT / "pi" / "proc_trials_spec_2026-11-10.json"
SCHEDULE_FILE = ROOT / "pi" / "proc_trials_schedule_2026-11-10.json"
APPS_FILE = ROOT / "pi" / "proc_trials_apps_2026-11-10.json"
MONDAY_APPS = ROOT / "pi" / "apps_config_2026-11-09.json"
LINUX = sys.platform.startswith("linux")


# ---------------------------------------------------------------------------
# A fake Pi
# ---------------------------------------------------------------------------
class FakeProc:
    def __init__(self, world, pid, exits_after=None, stubborn=False):
        self.world, self.pid, self.exits_after, self.stubborn = world, pid, exits_after, stubborn
        self.started = world.t
        self.returncode = None
        self.signals = []

    def _finish(self, code):
        if self.returncode is None:
            self.returncode = code
            self.world.running -= 1

    def poll(self):
        if self.returncode is None and self.exits_after is not None and self.world.t - self.started >= self.exits_after:
            self._finish(0)
        return self.returncode

    def terminate(self):
        self.signals.append("TERM")
        if not self.stubborn:
            self._finish(-15)

    def kill(self):
        self.signals.append("KILL")
        self._finish(-9)

    def group_alive(self):
        self.poll()
        return self.returncode is None


class World:
    EPOCH0_MS = 1_794_281_214_000
    MONO0_S = 1000.0

    def __init__(self, baseline=49.0, peak=58.0, heat_tau=30.0, cool_tau=60.0, mem_pct=24.0):
        self.t = 0.0
        self.baseline, self.peak, self.heat_tau, self.cool_tau = baseline, peak, heat_tau, cool_tau
        self.excess = 0.0
        self.mem_pct = mem_pct
        self.mem_available_kib = 700_000
        self.running = 0
        self.temp_override = None       # callable(t) -> Optional[float]
        self.mem_override = None        # callable(t) -> Optional[float]
        self.sleep_hook = None
        self.spawned = []               # (app, environ, proc)
        self.spawn_error = None
        self.proc_options = {}
        self.sleeps = []
        self.next_pid = 5000

    def now_ms(self):
        return self.EPOCH0_MS + int(self.t * 1000)

    def mono_ns(self):
        return int((self.MONO0_S + self.t) * 1e9)

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        target = (self.peak - self.baseline) if self.running else 0.0
        tau = self.heat_tau if self.running else self.cool_tau
        self.excess += (target - self.excess) * (1.0 - math.exp(-seconds / tau))
        self.t += seconds
        if self.sleep_hook:
            self.sleep_hook(self)

    def read_temp_c(self):
        if self.temp_override:
            return self.temp_override(self.t)
        return self.baseline + self.excess

    def read_mem_pct(self):
        if self.mem_override:
            return self.mem_override(self.t)
        return self.mem_pct

    def read_mem_available_kib(self):
        return self.mem_available_kib

    def spawn(self, app, environ):
        if self.spawn_error:
            raise self.spawn_error
        self.next_pid += 1
        proc = FakeProc(self, self.next_pid, **self.proc_options.get(app.name, {}))
        self.running += 1
        self.spawned.append((app, dict(environ), proc))
        return proc

    def env(self):
        return M.Env(now_ms=self.now_ms, mono_ns=self.mono_ns, sleep=self.sleep, read_temp_c=self.read_temp_c,
                     read_mem_pct=self.read_mem_pct, read_mem_available_kib=self.read_mem_available_kib, spawn=self.spawn,
                     n_cpus=4, own_pid=777)


def apps_obj():
    return {"apps": {
        "A1": {"argv": ["prog1", "--a"], "mem_estimate_mib": 100, "expected_comm": "ffmpeg", "kind": "cpu", "expected_peak_mem_pct": 28.3},
        "A3": {"argv": ["./dtw_bin/dtw_memhold", "-c", "pass"], "mem_estimate_mib": 150, "expected_comm": "dtw_memhold",
               "kind": "mem", "expected_peak_mem_pct": 40.7},
    }}


def make_plan(programs=("A1", "CTL"), opening=300, pre=60, run=300, stable=60, cap=600, band=1.0):
    trials = []
    for i, p in enumerate(programs):
        trials.append(M.Trial(i, "T%02d_%s" % (i + 1, p), "control" if p == "CTL" else "program", None if p == "CTL" else p, 1))
    return M.Plan(opening, pre, run, stable, cap, band, trials)


class RunnerCase(unittest.TestCase):
    def setUp(self):
        self.world = World()
        self.events = []
        self.apps = M.parse_apps_obj(apps_obj())

    def runner(self, plan=None, **kw):
        kw.setdefault("environ", {"PATH": "/bin", "PI_SHARED_TOKEN": "must-not-reach-the-apps"})
        r = M.Runner(plan or make_plan(), self.apps, self.events.append, self.world.env(), **kw)
        self.r = r
        return r

    def types(self):
        return [e["type"] for e in self.events]

    def of(self, kind):
        return [e for e in self.events if e["type"] == kind]

    def t_of(self, event):
        return (event["t_epoch_ms"] - World.EPOCH0_MS) / 1000.0


# ---------------------------------------------------------------------------
# The schedule generator
# ---------------------------------------------------------------------------
class SpecTests(unittest.TestCase):
    def spec(self, **kw):
        base = {"programs": ["A1", "A2", "A3", "A4"], "replicates": 2}
        base.update(kw)
        return base

    def test_default_design_is_four_programs_two_replicates_two_controls(self):
        s = M.build_schedule(self.spec())
        ids = [t["program"] if t["kind"] == "program" else "CTL" for t in s["trials"]]
        self.assertEqual(ids, ["A1", "A2", "A3", "A4", "CTL", "A4", "A3", "A2", "A1", "CTL"])
        self.assertEqual([t["index"] for t in s["trials"]], list(range(10)))
        self.assertEqual(s["trials"][0]["id"], "T01_A1_b1")
        self.assertEqual(s["trials"][4]["id"], "T05_CTL_b1")
        self.assertEqual(s["trials"][5]["id"], "T06_A4_b2")

    def test_blocks_alternate_direction_and_each_is_followed_by_a_control(self):
        s = M.build_schedule(self.spec(programs=["P1", "P2", "P3"], replicates=3))
        ids = [t["program"] or "CTL" for t in s["trials"]]
        self.assertEqual(ids, ["P1", "P2", "P3", "CTL", "P3", "P2", "P1", "CTL", "P1", "P2", "P3", "CTL"])
        self.assertEqual(sum(1 for t in s["trials"] if t["kind"] == "control"), 3)

    def test_timings_and_session_length_are_in_the_file(self):
        s = M.build_schedule(self.spec())
        self.assertEqual((s["opening_s"], s["pre_s"], s["run_s"], s["rest_stable_s"], s["rest_cap_s"], s["rest_band_c"]),
                         (300, 60, 300, 60, 600, 1.0))
        self.assertEqual(s["worst_case_s"], 300 + 10 * (60 + 300 + 600))     # 9900 s = 2 h 45
        self.assertEqual(s["best_case_s"], 300 + 10 * (60 + 300 + 60))       # 4500 s
        self.assertEqual(s["format"], 1)

    def test_the_text_is_deterministic_canonical_and_lf_only(self):
        a = M.schedule_text(M.build_schedule(self.spec()))
        b = M.schedule_text(M.build_schedule(dict(reversed(list(self.spec().items())))))
        self.assertEqual(a, b)
        self.assertTrue(a.endswith("\n"))
        self.assertNotIn("\r", a)
        self.assertEqual(M.sha256_text(a), M.sha256_text(b))
        self.assertEqual(json.loads(a), M.build_schedule(self.spec()))

    def test_a_different_spec_gives_a_different_hash(self):
        self.assertNotEqual(M.sha256_text(M.schedule_text(M.build_schedule(self.spec()))),
                            M.sha256_text(M.schedule_text(M.build_schedule(self.spec(programs=["A1", "A2", "A3"])))))

    def test_the_spec_is_validated(self):
        bad = [self.spec(replicates=1), self.spec(replicates=0), self.spec(replicates=2.5), self.spec(replicates=True),
               self.spec(programs=[]), self.spec(programs=["A1", "A1"]), self.spec(programs=["A 1"]), self.spec(programs=["CTL"]),
               self.spec(programs="A1"), self.spec(run_s=301), self.spec(run_s=299), self.spec(pre_s=59), self.spec(opening_s=119),
               self.spec(rest_stable_s=0), self.spec(rest_cap_s=30), self.spec(rest_band_c=0), self.spec(rest_band_c=float("nan")),
               self.spec(rest_cap_s=float("inf")), self.spec(surprise=1), {"replicates": 2}, [], None]
        for obj in bad:
            with self.assertRaises(M.ConfigError, msg=repr(obj)):
                M.build_schedule(obj)

    def test_a_session_over_the_hard_cap_is_refused(self):
        with self.assertRaises(M.ConfigError):
            M.build_schedule(self.spec(programs=["A1", "A2", "A3", "A4", "A5", "A6"], replicates=3))      # 21 trials x 16 min
        M.build_schedule(self.spec(programs=["A1", "A2", "A3", "A4", "A5", "A6"], replicates=2))          # 14 trials: 3 h 49 min

    def test_the_hard_cap_is_four_hours(self):
        self.assertEqual(M.HARD_MAX_TOTAL_S, 14400)

    def test_no_forbidden_quantity_name_in_a_generated_schedule(self):
        self.assertIsNone(re.search(r"power|watt", M.schedule_text(M.build_schedule(self.spec())), re.I))


@unittest.skipUnless(SPEC_FILE.exists() and SCHEDULE_FILE.exists(), "the committed spec and schedule are not in this checkout")
class CommittedScheduleTests(unittest.TestCase):
    def test_the_committed_schedule_is_exactly_what_the_committed_spec_generates(self):
        spec = json.loads(SPEC_FILE.read_text(encoding="utf-8"))
        want = M.schedule_text(M.build_schedule(spec)).encode("utf-8")
        got = SCHEDULE_FILE.read_bytes().replace(b"\r\n", b"\n")        # a Windows checkout may hand over CRLF
        self.assertEqual(got, want)

    def test_the_committed_files_parse_and_agree(self):
        apps = M.parse_apps_obj(json.loads(APPS_FILE.read_text(encoding="utf-8")))
        plan = M.parse_schedule_obj(json.loads(SCHEDULE_FILE.read_text(encoding="utf-8")), apps)
        self.assertEqual(len(plan.trials), 10)
        self.assertEqual(sorted({t.program for t in plan.trials if t.program}), ["A1", "A2", "A3", "A4"])
        self.assertEqual(M.worst_case_s(plan), 9900)

    def test_nothing_in_the_committed_schedule_needs_a_personal_detail(self):
        text = SCHEDULE_FILE.read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}|power|watt", text, re.I))


# ---------------------------------------------------------------------------
# The apps file
# ---------------------------------------------------------------------------
class AppsFileTests(unittest.TestCase):
    def test_extra_keys_are_required_and_checked(self):
        ok = apps_obj()
        apps = M.parse_apps_obj(ok)
        self.assertEqual(apps["A1"].expected_comm, "ffmpeg")
        self.assertEqual(apps["A3"].kind, "mem")
        self.assertEqual(apps["A1"].app.mem_estimate_mib, 100)
        for key in ("expected_comm", "kind", "expected_peak_mem_pct"):
            broken = apps_obj()
            del broken["apps"]["A1"][key]
            with self.assertRaises(M.ConfigError, msg=key):
                M.parse_apps_obj(broken)

    def test_bad_values_are_refused(self):
        def with_(**kw):
            o = apps_obj()
            o["apps"]["A1"].update(kw)
            return o

        for kw in ({"kind": "gpu"}, {"expected_comm": "has space"}, {"expected_comm": "x" * 16}, {"expected_comm": ""},
                   {"expected_peak_mem_pct": 60}, {"expected_peak_mem_pct": 75.0}, {"expected_peak_mem_pct": -1},
                   {"expected_peak_mem_pct": True}, {"expected_comm": "dtw_memhold"}, {"surprise": 1}, {"argv": "ls -l"}):
            with self.assertRaises(M.ConfigError, msg=repr(kw)):
                M.parse_apps_obj(with_(**kw))

    def test_expected_names_must_be_unique(self):
        o = apps_obj()
        o["apps"]["A3"]["expected_comm"] = "ffmpeg"
        with self.assertRaises(M.ConfigError):
            M.parse_apps_obj(o)

    def test_only_one_apps_key_and_at_least_one_app(self):
        for obj in ({}, {"apps": {}}, {"apps": apps_obj()["apps"], "more": 1}, [], None):
            with self.assertRaises(M.ConfigError):
                M.parse_apps_obj(obj)

    def test_secret_arguments_stay_redacted_in_the_logged_definition(self):
        o = apps_obj()
        o["apps"]["A1"]["argv"] = ["prog", "hunter2"]
        o["apps"]["A1"]["secret_args"] = [1]
        apps = M.parse_apps_obj(o)
        self.assertEqual(RA.redact_argv(apps["A1"].app), ["prog", "<REDACTED>"])


@unittest.skipUnless(APPS_FILE.exists() and MONDAY_APPS.exists(), "the committed apps file is not in this checkout")
class CommittedAppsTests(unittest.TestCase):
    def setUp(self):
        self.new = json.loads(APPS_FILE.read_text(encoding="utf-8"))["apps"]
        self.monday = json.loads(MONDAY_APPS.read_text(encoding="utf-8"))["apps"]

    def test_the_four_programs_are_mondays_so_the_sessions_can_be_compared(self):
        self.assertEqual(sorted(self.new), ["A1", "A2", "A3", "A4"])
        self.assertEqual(self.new["A1"]["argv"], self.monday["A1"]["argv"])
        self.assertEqual(self.new["A2"]["argv"], self.monday["A2"]["argv"])
        for name in ("A3", "A4"):
            self.assertEqual(self.new[name]["argv"][1:], self.monday[name]["argv"][1:], name)       # the workload text, byte for byte
            self.assertIn("python3", self.monday[name]["argv"][0])
            self.assertTrue(self.new[name]["argv"][0].startswith("./dtw_bin/dtw_"), name)               # started through a uniquely named link
        for name in self.new:
            self.assertEqual(self.new[name]["mem_estimate_mib"], self.monday[name]["mem_estimate_mib"], name)

    def test_expected_names_are_unique_and_within_15_characters(self):
        apps = M.parse_apps_obj({"apps": self.new})
        names = [a.expected_comm for a in apps.values()]
        self.assertEqual(len(set(names)), 4)
        self.assertEqual(sorted(names), ["dtw_hashloop", "dtw_memhold", "ffmpeg", "xz"])
        self.assertEqual({n: a.kind for n, a in apps.items()}, {"A1": "cpu", "A2": "cpu", "A3": "mem", "A4": "cpu"})

    def test_every_stated_peak_is_below_60_percent_and_below_the_runner_guard(self):
        for name, a in self.new.items():
            self.assertLess(a["expected_peak_mem_pct"], 60, name)
            self.assertLess(a["expected_peak_mem_pct"], M.DEFAULT_MAX_MEM_PCT, name)

    def test_no_placeholder_remains_so_a_real_run_is_not_refused(self):
        apps = M.parse_apps_obj({"apps": self.new})
        self.assertEqual(RA.find_placeholders({n: a.app for n, a in apps.items()}, list(apps)), [])

    def test_no_forbidden_quantity_name_in_the_apps_file(self):
        self.assertIsNone(re.search(r"power|watt", APPS_FILE.read_text(encoding="utf-8"), re.I))


# ---------------------------------------------------------------------------
# The runner
# ---------------------------------------------------------------------------
class SessionTests(RunnerCase):
    def test_a_program_trial_and_a_control_trial_in_order(self):
        reason = self.runner().run()
        self.assertEqual(reason, "completed")
        self.assertEqual(self.types(), [
            "start", "opening_start", "opening_end",
            "trial_start", "run_start", "app_start", "run_end", "app_stop", "rest_start", "rest_end", "trial_end",
            "trial_start", "run_start", "run_end", "rest_start", "rest_end", "trial_end",
            "end"])
        self.assertEqual(self.events[-1]["reason"], "completed")
        self.assertEqual(self.events[-1]["trials_completed"], 2)

    def test_every_event_carries_both_clocks(self):
        self.runner().run()
        for e in self.events:
            self.assertIsInstance(e["t_epoch_ms"], int, e["type"])
            self.assertIsInstance(e["t_mono_ns"], int, e["type"])
        self.assertEqual(self.events[0]["t_epoch_ms"] - World.EPOCH0_MS, 0)
        self.assertEqual(self.events[0]["t_mono_ns"], int(World.MONO0_S * 1e9))

    def test_start_record_describes_the_session(self):
        self.runner(meta={"apps_sha256": "a" * 64, "schedule_sha256": "b" * 64}, max_temp_c=79.0, max_mem_pct=70.0).run()
        s = self.events[0]
        self.assertEqual((s["format"], s["own_pid"], s["n_cpus"], s["max_temp_c"], s["max_mem_pct"], s["reserve_mib"]), (1, 777, 4, 79.0, 70.0, 200))
        self.assertEqual((s["apps_sha256"], s["schedule_sha256"]), ("a" * 64, "b" * 64))
        self.assertEqual(s["n_trials"], 2)
        self.assertEqual(s["worst_case_s"], 300 + 2 * 960)
        self.assertEqual(s["programs"]["A1"]["expected_comm"], "ffmpeg")
        self.assertEqual(s["programs"]["A1"]["kind"], "cpu")
        self.assertEqual(s["temp_c_at_start"], 49.0)
        self.assertEqual(s["mem_pct_at_start"], 24.0)
        self.assertEqual(s["guard_blind_limit"], 10)
        self.assertEqual(list(s["programs"]), ["A1"])               # only programs the schedule uses

    def test_the_opening_window_gives_the_baseline_from_60_s_after_its_start(self):
        # warmer for the first 60 s, then steady: only the steady part may count
        self.world.temp_override = lambda t: 55.0 if t < 59.5 else 49.5
        self.runner(make_plan(("CTL",))).run()
        end = self.of("opening_end")[0]
        self.assertEqual(end["baseline_c"], 49.5)
        self.assertGreater(end["n_readings"], 200)
        self.assertEqual(self.of("opening_start")[0]["opening_s"], 300)

    def test_too_few_usable_readings_in_the_opening_window_end_the_session_without_a_baseline(self):
        self.world.temp_override = lambda t: 49.0 if int(t) % 5 == 0 else None       # readable one second in five: never 10 in a row
        self.assertEqual(self.runner().run(), "no_baseline")
        self.assertEqual(self.types()[-2:], ["warning", "end"])
        self.assertEqual(self.of("trial_start"), [])
        self.assertEqual(self.events[-1]["reason"], "no_baseline")

    def test_a_short_window_needs_proportionally_fewer_readings(self):
        self.runner(make_plan(("CTL",), opening=6, pre=2, run=4, stable=1, cap=3)).run()
        self.assertEqual(self.of("opening_end")[0]["skipped_s"], 3.0)
        self.assertGreaterEqual(self.of("opening_end")[0]["n_readings"], 2)

    def test_the_timeline_of_one_trial(self):
        self.runner().run()
        ts = self.of("trial_start")[0]
        rs = self.of("run_start")[0]
        re_ = self.of("run_end")[0]
        self.assertAlmostEqual(self.t_of(ts), 300.0, delta=0.25)               # after the 300 s opening window
        self.assertAlmostEqual(self.t_of(rs) - self.t_of(ts), 60.0, delta=0.25)
        self.assertAlmostEqual(self.t_of(re_) - self.t_of(rs), 300.0, delta=0.25)
        self.assertEqual((rs["id"], rs["program"], rs["run_s"]), ("T01_A1", "A1", 300))
        self.assertLess(self.t_of(rs), self.t_of(self.of("app_start")[0]) + 1e-9)       # run_start is stamped before the program is spawned

    def test_a_control_launches_nothing_but_has_the_same_timeline(self):
        self.runner(make_plan(("CTL",))).run()
        self.assertEqual(self.world.spawned, [])
        rs, re_ = self.of("run_start")[0], self.of("run_end")[0]
        self.assertIsNone(rs["program"])
        self.assertTrue(rs["control"])
        self.assertAlmostEqual(self.t_of(re_) - self.t_of(rs), 300.0, delta=0.25)
        self.assertEqual(self.of("trial_start")[0]["kind"], "control")

    def test_rest_ends_when_the_temperature_has_been_inside_the_band_for_60_s(self):
        self.runner().run()
        rest = self.of("rest_end")[0]
        self.assertEqual(rest["reason"], "criterion")
        self.assertFalse(rest["rest_incomplete"])
        self.assertGreater(rest["rest_s"], 120)
        self.assertLess(rest["rest_s"], 260)
        self.assertNotIn("rest_incomplete", self.of("trial_end")[0]["flags"])

    def test_the_rest_is_capped_and_flagged_when_the_temperature_does_not_come_back(self):
        self.world.cool_tau = 1e9
        self.runner().run()
        rest = self.of("rest_end")[0]
        self.assertEqual(rest["reason"], "cap")
        self.assertTrue(rest["rest_incomplete"])
        self.assertAlmostEqual(rest["rest_s"], 600.0, delta=7.5)                 # measured from the stop of the program
        self.assertIn("rest_incomplete", self.of("trial_end")[0]["flags"])
        self.assertEqual(self.events[-1]["reason"], "completed")                 # the session goes on to the next trial

    def test_a_reading_outside_the_band_restarts_the_60_s(self):
        # cool at once, but spike at 30 s into the rest: the criterion cannot be met before the spike plus 60 s
        calls = {}

        def temp(t):
            if "rest_start" not in calls and any(e["type"] == "rest_start" for e in self.events):
                calls["rest_start"] = t
            if "rest_start" in calls:
                return 55.0 if 30 <= t - calls["rest_start"] < 31 else 49.2
            return self.world.baseline + self.world.excess

        self.world.temp_override = temp
        self.runner().run()
        rest = self.of("rest_end")[0]
        self.assertEqual(rest["reason"], "criterion")
        self.assertGreater(rest["rest_s"], 90)                    # 30 s + 1 s spike + 60 s inside the band

    def test_the_band_is_two_sided_a_reading_far_below_the_baseline_does_not_count(self):
        marks = {}

        def temp(t):
            if "rest" not in marks and any(e["type"] == "rest_start" for e in self.events):
                marks["rest"] = t
            if "rest" in marks:
                return 43.0 if t - marks["rest"] < 100 else 49.2       # 6 C under the baseline for the first 100 s
            return self.world.baseline + self.world.excess

        self.world.temp_override = temp
        self.runner().run()
        rest = self.of("rest_end")[0]
        self.assertEqual(rest["reason"], "criterion")
        self.assertGreater(rest["rest_s"], 159)                        # 100 s outside the band, then 60 s inside it

    def test_the_next_trial_starts_from_whatever_temperature_it_finds(self):
        self.world.cool_tau = 1e9
        self.runner(make_plan(("A1", "A1"))).run()
        starts = self.of("trial_start")
        self.assertEqual(len(starts), 2)
        self.assertGreater(starts[1]["temp_c"], starts[0]["temp_c"] + 5)         # not forced back to the baseline; recorded instead

    def test_the_program_is_stopped_with_term_then_kill_if_it_does_not_go(self):
        self.world.proc_options["A1"] = {"stubborn": True}
        self.runner(make_plan(("A1",))).run()
        proc = self.world.spawned[0][2]
        self.assertEqual(proc.signals, ["TERM", "KILL"])
        stop = self.of("app_stop")[0]
        self.assertEqual((stop["returncode"], stop["stopped_by"]), (-9, "duration"))

    def test_a_normal_stop_is_term_only_and_logged_with_the_return_code(self):
        self.runner(make_plan(("A1",))).run()
        self.assertEqual(self.world.spawned[0][2].signals, ["TERM"])
        stop = self.of("app_stop")[0]
        self.assertEqual((stop["returncode"], stop["stopped_by"], stop["program"]), (-15, "duration", "A1"))

    def test_the_apps_environment_has_no_token_and_gets_its_extras(self):
        o = apps_obj()
        o["apps"]["A1"]["env_extra"] = {"LANG": "C"}
        self.apps = M.parse_apps_obj(o)
        self.runner(make_plan(("A1",))).run()
        env = self.world.spawned[0][1]
        self.assertNotIn("PI_SHARED_TOKEN", env)
        self.assertEqual(env["LANG"], "C")

    def test_a_program_that_exits_early_is_logged_and_the_window_goes_on(self):
        self.world.proc_options["A1"] = {"exits_after": 100}
        self.runner(make_plan(("A1",))).run()
        stop = self.of("app_stop")[0]
        self.assertEqual(stop["stopped_by"], "exited_early")
        self.assertAlmostEqual(self.t_of(stop) - self.t_of(self.of("app_start")[0]), 100.0, delta=0.5)
        self.assertEqual(len(self.of("app_stop")), 1)
        self.assertIn("exited_early", self.of("trial_end")[0]["flags"])
        self.assertAlmostEqual(self.t_of(self.of("run_end")[0]) - self.t_of(self.of("run_start")[0]), 300.0, delta=0.25)

    def test_low_memory_skips_the_program_and_flags_the_trial(self):
        self.world.mem_available_kib = 250_000          # 244 MiB; a 100 MiB program would leave 144 MiB, under the 200 MiB reserve
        self.runner(make_plan(("A1", "CTL"))).run()
        skip = self.of("app_skipped")[0]
        self.assertEqual((skip["reason"], skip["program"]), ("low_memory", "A1"))
        self.assertEqual(self.world.spawned, [])
        self.assertIn("app_not_started", self.of("trial_end")[0]["flags"])
        self.assertEqual(self.events[-1]["trials_completed"], 2)

    def test_unreadable_memory_also_skips_the_program(self):
        self.world.read_mem_available_kib = lambda: None
        r = self.runner(make_plan(("A1",)))
        r.env = r.env._replace(read_mem_available_kib=lambda: None)
        r.run()
        self.assertEqual(self.of("app_skipped")[0]["reason"], "low_memory")

    def test_a_failed_start_is_logged_and_flagged(self):
        self.world.spawn_error = FileNotFoundError(2, "no such file")
        self.runner(make_plan(("A1",))).run()
        skip = self.of("app_skipped")[0]
        self.assertEqual((skip["reason"], skip["detail"]), ("spawn_failed", "FileNotFoundError"))
        self.assertIn("app_not_started", self.of("trial_end")[0]["flags"])


class GuardTests(RunnerCase):
    RUN_START = 360.0      # 300 s opening + 60 s pre-window

    def test_temperature_at_the_limit_stops_everything_and_ends_the_session(self):
        self.world.temp_override = lambda t: 80.0 if t >= self.RUN_START + 100 else 49.0
        self.assertEqual(self.runner().run(), "guard_stop")
        g = self.of("guard_stop")[0]
        self.assertEqual((g["reason"], g["reading_c"], g["limit"], g["phase"], g["program"]), ("temperature", 80.0, 80.0, "run", "A1"))
        self.assertAlmostEqual(self.t_of(g), self.RUN_START + 100, delta=1.5)
        self.assertEqual(self.of("app_stop")[0]["stopped_by"], "guard")
        self.assertEqual(self.world.spawned[0][2].signals, ["TERM"])
        self.assertEqual(self.types()[-3:], ["app_stop", "trial_end", "end"])
        self.assertIn("guard", self.of("trial_end")[0]["flags"])
        self.assertEqual(self.events[-1]["reason"], "guard_stop")
        self.assertEqual(self.of("rest_start"), [])
        self.assertEqual(len(self.of("trial_start")), 1)

    def test_just_under_the_limit_does_not_trip(self):
        self.world.temp_override = lambda t: 79.99 if t >= self.RUN_START + 100 else 49.0
        self.assertEqual(self.runner(make_plan(("A1",))).run(), "completed")
        self.assertEqual(self.of("guard_stop"), [])

    def test_the_limit_can_only_be_lowered_by_the_caller_and_is_honoured(self):
        self.world.temp_override = lambda t: 70.0 if t >= self.RUN_START + 100 else 49.0
        self.assertEqual(self.runner(max_temp_c=65.0).run(), "guard_stop")
        self.assertEqual(self.of("guard_stop")[0]["limit"], 65.0)

    def test_memory_at_the_limit_trips_by_the_senders_definition(self):
        self.world.mem_override = lambda t: 75.0 if t >= self.RUN_START + 50 else 24.0
        self.assertEqual(self.runner().run(), "guard_stop")
        g = self.of("guard_stop")[0]
        self.assertEqual((g["reason"], g["reading"], g["limit"]), ("memory", 75.0, 75.0))
        self.assertEqual(self.of("app_stop")[0]["stopped_by"], "guard")

    def test_just_under_the_memory_limit_does_not_trip(self):
        self.world.mem_override = lambda t: 74.99
        self.assertEqual(self.runner(make_plan(("A1",))).run(), "completed")

    def test_the_guard_works_in_every_phase_not_only_during_a_program(self):
        for label, t_trip in (("opening", 100.0), ("pre", 330.0), ("rest", 700.0)):
            with self.subTest(label):
                self.setUp()
                self.world.temp_override = lambda t, t_trip=t_trip: 80.0 if t >= t_trip else 49.0
                self.assertEqual(self.runner().run(), "guard_stop")
                self.assertEqual(self.of("guard_stop")[0]["phase"], {"opening": "opening", "pre": "pre", "rest": "rest"}[label])

    def test_a_blind_guard_stops_the_session_after_ten_unreadable_checks(self):
        self.world.temp_override = lambda t: None if t >= self.RUN_START + 100 else 49.0
        self.assertEqual(self.runner().run(), "guard_stop")
        g = self.of("guard_stop")[0]
        self.assertEqual((g["reason"], g["reading"]), ("guard_blind", None))
        self.assertAlmostEqual(self.t_of(g), self.RUN_START + 100 + 10, delta=2.0)

    def test_a_short_blind_spell_only_warns_once(self):
        self.world.temp_override = lambda t: None if self.RUN_START + 100 <= t < self.RUN_START + 106.5 else 49.0
        self.assertEqual(self.runner(make_plan(("A1",))).run(), "completed")
        self.assertEqual(len(self.of("warning")), 1)
        self.assertEqual(self.of("guard_stop"), [])

    def test_a_flapping_sensor_warns_once_per_session_not_once_per_outage(self):
        self.world.temp_override = lambda t: None if (int(t) % 20) in (5, 6) else 49.0       # a 2 s outage every 20 s
        self.runner(make_plan(("A1",))).run()
        self.assertEqual(len([w for w in self.of("warning") if w["sensor"] == "temperature"]), 1)

    def test_unreadable_memory_is_blind_too(self):
        self.world.mem_override = lambda t: None if t >= self.RUN_START + 100 else 24.0
        self.assertEqual(self.runner().run(), "guard_stop")
        self.assertEqual(self.of("guard_stop")[0]["reason"], "guard_blind")


class PreflightTests(RunnerCase):
    def test_nothing_starts_when_a_limit_is_already_reached_or_a_reading_is_missing(self):
        cases = [("hot", lambda w: setattr(w, "temp_override", lambda t: 80.0)), ("cold sensor gone", lambda w: setattr(w, "temp_override", lambda t: None)),
                 ("memory full", lambda w: setattr(w, "mem_pct", 75.0)), ("memory unreadable", lambda w: setattr(w, "mem_override", lambda t: None))]
        for label, change in cases:
            with self.subTest(label):
                self.setUp()
                change(self.world)
                r = self.runner()
                self.assertTrue(r.preflight(), label)
                with self.assertRaises(M.SafetyRefusal):
                    r.run()
                self.assertEqual(self.events, [])
                self.assertEqual(self.world.spawned, [])

    def test_a_clean_machine_passes_preflight(self):
        self.assertEqual(self.runner().preflight(), [])


class InterruptTests(RunnerCase):
    def test_a_stop_during_a_run_stops_the_program_and_ends_the_session(self):
        def hook(world):
            if world.t >= 460 and not self.r._stop_reason:
                self.r.request_stop("SIGTERM")

        self.world.sleep_hook = hook
        self.assertEqual(self.runner().run(), "SIGTERM")
        self.assertEqual(self.of("app_stop")[0]["stopped_by"], "signal")
        self.assertIn("interrupted", self.of("trial_end")[0]["flags"])
        self.assertEqual(self.of("rest_start"), [])
        self.assertEqual(self.events[-1]["reason"], "SIGTERM")
        self.assertEqual(self.events[-1]["trials_completed"], 0)

    def test_a_stop_during_the_rest_ends_it_as_interrupted(self):
        def hook(world):
            if world.t >= 700 and not self.r._stop_reason:
                self.r.request_stop("SIGINT")

        self.world.sleep_hook = hook
        self.assertEqual(self.runner().run(), "SIGINT")
        self.assertEqual(self.of("rest_end")[0]["reason"], "interrupted")
        self.assertEqual(len(self.of("trial_start")), 1)

    def test_the_first_stop_reason_wins(self):
        r = self.runner()
        r.request_stop("SIGHUP")
        r.request_stop("SIGTERM")
        self.assertEqual(r.run(), "SIGHUP")
        self.assertEqual(self.types(), ["start", "opening_start", "end"])      # stopped before the opening window finished
        self.assertEqual(self.of("trial_start"), [])


# ---------------------------------------------------------------------------
# Plan files and the command line
# ---------------------------------------------------------------------------
class CommandLineTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.apps = self.dir / "apps.json"
        self.apps.write_text(json.dumps(apps_obj()), encoding="utf-8")
        self.spec = self.dir / "spec.json"
        self.spec.write_text(json.dumps({"programs": ["A1", "A3"], "replicates": 2}), encoding="utf-8")
        self.schedule = self.dir / "schedule.json"
        self.out = self.dir / "events.jsonl"
        self.world = World()

    def cli(self, argv, env=None):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = M.main(argv, env=env, install_signals=False, environ={"PATH": "/bin"})
            except SystemExit as exc:
                code = exc.code
        return code, out.getvalue(), err.getvalue()

    def make_schedule(self):
        code, out, _ = self.cli(["--spec", str(self.spec), "--make-schedule", str(self.schedule)])
        self.assertEqual(code, 0)
        return out

    def test_make_schedule_writes_the_file_and_prints_its_hash(self):
        out = self.make_schedule()
        text = self.schedule.read_bytes()
        self.assertIn(M.sha256_text(text.decode("utf-8")), out)
        self.assertEqual(text, M.schedule_text(M.build_schedule(json.loads(self.spec.read_text()))).encode("utf-8"))

    def test_make_schedule_never_overwrites(self):
        self.schedule.write_text("precious")
        code, _, err = self.cli(["--spec", str(self.spec), "--make-schedule", str(self.schedule)])
        self.assertEqual(code, 2)
        self.assertEqual(self.schedule.read_text(), "precious")
        self.assertIn("exists", err)

    def test_make_schedule_reports_a_bad_spec_without_a_traceback(self):
        self.spec.write_text(json.dumps({"programs": ["A1"], "replicates": 1}))
        code, _, err = self.cli(["--spec", str(self.spec), "--make-schedule", str(self.schedule)])
        self.assertEqual(code, 2)
        self.assertNotIn("Traceback", err)
        self.assertFalse(self.schedule.exists())

    def test_print_plan_starts_nothing_and_writes_nothing(self):
        self.make_schedule()
        code, out, _ = self.cli(["--apps", str(self.apps), "--schedule", str(self.schedule), "--print-plan"], env=self.world.env())
        self.assertEqual(code, 0)
        self.assertIn("6 trials", out)
        self.assertIn("worst case", out)
        self.assertIn("T01_A1_b1", out)
        self.assertEqual(self.world.spawned, [])
        self.assertFalse(self.out.exists())

    def test_a_full_run_through_main_writes_the_event_log(self):
        self.make_schedule()
        code, _, err = self.cli(["--apps", str(self.apps), "--schedule", str(self.schedule), "--out", str(self.out)], env=self.world.env())
        self.assertEqual(code, 0, err)
        events = [json.loads(x) for x in self.out.read_text(encoding="utf-8").splitlines()]
        self.assertEqual(events[0]["type"], "start")
        self.assertEqual(events[-1]["reason"], "completed")
        self.assertEqual(events[0]["schedule_sha256"], M.sha256_text(self.schedule.read_text(encoding="utf-8")))
        self.assertRegex(events[0]["apps_sha256"], r"^[0-9a-f]{64}$")
        self.assertEqual(sum(1 for e in events if e["type"] == "trial_end"), 6)       # 2 programs x 2 replicates + 2 controls

    def test_the_event_log_is_never_overwritten(self):
        self.make_schedule()
        self.out.write_text("precious")
        code, _, err = self.cli(["--apps", str(self.apps), "--schedule", str(self.schedule), "--out", str(self.out)], env=self.world.env())
        self.assertEqual(code, 2)
        self.assertEqual(self.out.read_text(), "precious")

    def test_a_refused_start_leaves_no_file_and_exits_3(self):
        self.make_schedule()
        self.world.temp_override = lambda t: 80.0
        code, _, err = self.cli(["--apps", str(self.apps), "--schedule", str(self.schedule), "--out", str(self.out)], env=self.world.env())
        self.assertEqual(code, 3)
        self.assertFalse(self.out.exists())
        self.assertIn("REFUSED", err)

    def test_a_guard_stop_exits_1(self):
        self.make_schedule()
        self.world.temp_override = lambda t: 80.0 if t >= 400 else 49.0
        code, _, _ = self.cli(["--apps", str(self.apps), "--schedule", str(self.schedule), "--out", str(self.out)], env=self.world.env())
        self.assertEqual(code, 1)

    def test_limits_can_only_be_made_stricter(self):
        self.make_schedule()
        base = ["--apps", str(self.apps), "--schedule", str(self.schedule), "--print-plan"]
        for bad in (["--max-temp-c", "85"], ["--max-mem-pct", "80"], ["--reserve-mib", "100"], ["--max-temp-c", "0"], ["--max-mem-pct", "nan"]):
            code, _, _ = self.cli(base + bad, env=self.world.env())
            self.assertEqual(code, 2, bad)
        code, _, _ = self.cli(base + ["--max-temp-c", "70", "--max-mem-pct", "60", "--reserve-mib", "300"], env=self.world.env())
        self.assertEqual(code, 0)

    def test_a_placeholder_in_the_apps_file_is_refused_for_a_real_run_but_not_for_print_plan(self):
        o = apps_obj()
        o["apps"]["A1"]["argv"] = ["<COMMAND_FOR_A1>"]
        self.apps.write_text(json.dumps(o))
        self.make_schedule()
        code, _, err = self.cli(["--apps", str(self.apps), "--schedule", str(self.schedule), "--out", str(self.out)], env=self.world.env())
        self.assertEqual(code, 2)
        self.assertIn("placeholder", err)
        code, out, _ = self.cli(["--apps", str(self.apps), "--schedule", str(self.schedule), "--print-plan"], env=self.world.env())
        self.assertEqual(code, 0)
        self.assertIn("PLACEHOLDER", out)

    def test_a_schedule_that_names_an_unknown_program_is_refused(self):
        self.spec.write_text(json.dumps({"programs": ["A1", "ZZ"], "replicates": 2}))
        self.make_schedule()
        code, _, err = self.cli(["--apps", str(self.apps), "--schedule", str(self.schedule), "--print-plan"], env=self.world.env())
        self.assertEqual(code, 2)
        self.assertIn("ZZ", err)

    def test_a_real_run_is_refused_off_linux(self):
        self.make_schedule()
        from unittest import mock
        with mock.patch.object(M, "_is_linux", return_value=False):
            code, _, err = self.cli(["--apps", str(self.apps), "--schedule", str(self.schedule), "--out", str(self.out)])
        self.assertEqual(code, 2)
        self.assertIn("Linux", err)

    def test_the_runner_names_itself_only_in_a_real_run(self):
        from unittest import mock
        self.make_schedule()
        with mock.patch.object(M, "set_process_name") as named:
            self.cli(["--apps", str(self.apps), "--schedule", str(self.schedule), "--print-plan"], env=self.world.env())
        named.assert_not_called()
        calls = []
        self.assertTrue(M.set_process_name("dtw_runner", prctl=lambda option, name: calls.append((option, name)) or 0))
        self.assertEqual(calls, [(15, b"dtw_runner")])


@unittest.skipUnless(LINUX, "needs Linux: real child processes, process groups and signals")
class RealLinuxTests(unittest.TestCase):
    def test_a_real_program_is_started_and_stopped_with_the_real_spawner(self):
        apps = M.parse_apps_obj({"apps": {"S1": {"argv": ["sleep", "60"], "mem_estimate_mib": 1, "expected_comm": "sleep",
                                                  "kind": "cpu", "expected_peak_mem_pct": 25.0}}})
        plan = M.Plan(2, 1, 2, 1, 3, 1.0, [M.Trial(0, "T01_S1", "program", "S1", 1)])
        events = []
        env = M.Env(now_ms=lambda: time.time_ns() // 1_000_000, mono_ns=time.monotonic_ns, sleep=time.sleep,
                    read_temp_c=lambda: 50.0, read_mem_pct=lambda: 24.0, read_mem_available_kib=lambda: 700_000,
                    spawn=RA.real_spawn, n_cpus=1, own_pid=os.getpid())
        reason = M.Runner(plan, apps, events.append, env, environ=dict(os.environ)).run()
        self.assertEqual(reason, "completed")
        start = [e for e in events if e["type"] == "app_start"][0]
        stop = [e for e in events if e["type"] == "app_stop"][0]
        self.assertEqual(stop["returncode"], -15)
        self.assertEqual(stop["stopped_by"], "duration")
        with self.assertRaises(OSError):
            os.kill(start["pid"], 0)              # gone


if __name__ == "__main__":
    unittest.main()
