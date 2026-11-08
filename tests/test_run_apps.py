"""pi/run_apps.py: the Pi-side application runner (starts real programs on a schedule, thermal guard, memory check).

Almost everything runs against a fake Pi (clock, sensors, spawner), so no real process is started. Tests that need a
real Linux (process groups, start_new_session, real signals, real child processes) are in RealLinuxTests and skip
elsewhere with an explicit reason, as in tests/test_pi_stimulus.py:

  * RealLinuxTests (all of its tests: real children, process groups, sessions, SIGTERM/SIGHUP/SIGINT to the runner)

Two other groups skip until their subject files exist: SessionFilesTests (pi/apps_config.example.json and
pi/apps_schedule_2026-11-08.json, added with the session rules and runbook).
"""
from __future__ import annotations

import ast
import contextlib
import hashlib
import importlib.util
import io
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "pi" / "run_apps.py"
_spec = importlib.util.spec_from_file_location("run_apps_under_test", SCRIPT)
M = importlib.util.module_from_spec(_spec)
sys.modules["run_apps_under_test"] = M
_spec.loader.exec_module(M)

FIT = ROOT / "scripts" / "fit_pi_thermal_formula.py"
_fit_spec = importlib.util.spec_from_file_location("fit_for_run_apps_tests", FIT)
F = importlib.util.module_from_spec(_fit_spec)
sys.modules["fit_for_run_apps_tests"] = F
_fit_spec.loader.exec_module(F)

LINUX = sys.platform.startswith("linux")
BASE_MS = 1_791_000_000_000
BASE_NS = 5_000_000_000_000


class FakeProc:
    """A started app on the fake Pi. It can exit by itself, ignore SIGTERM, or leave a stray in its group."""

    def __init__(self, world, app, pid, exit_after=None, exit_code=0, ignore_term=False, strays=False):
        self.world, self.app, self.pid = world, app, pid
        self.born = world.t
        self.exit_after, self.exit_code, self.ignore_term = exit_after, exit_code, ignore_term
        self.returncode = None
        self.stray_alive = strays
        self.calls = []

    def _settle(self):
        if self.returncode is None and self.exit_after is not None and self.world.t >= self.born + self.exit_after - 1e-9:
            self.returncode = self.exit_code

    def poll(self):
        self._settle()
        return self.returncode

    def terminate(self):
        self.calls.append(("terminate", self.world.t))
        self._settle()
        if not self.ignore_term:
            if self.returncode is None:
                self.returncode = -15
            self.stray_alive = False

    def kill(self):
        self.calls.append(("kill", self.world.t))
        if self.returncode is None:
            self.returncode = -9
        self.stray_alive = False

    def group_alive(self):
        self._settle()
        return self.returncode is None or self.stray_alive


class FakeWorld:
    """A fake Pi: a clock that only moves when the code sleeps, memory, a temperature, a spawner."""

    def __init__(self, mem_available_kib=700 * 1024, temp_c=45.0):
        self.t = 0.0
        self.sleep_hooks = []
        self.mem_available_kib = mem_available_kib
        self.temp_c = temp_c
        self.spawned = []          # (app, environ, proc)
        self.spawn_options = {}    # app name -> FakeProc keyword arguments
        self.spawn_errors = {}     # app name -> exception to raise
        self.on_spawn = None
        self.temp_reads = []
        self.sleeps = []
        self.next_pid = 1000

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.t += seconds
        for hook in list(self.sleep_hooks):
            hook(self)

    def spawn(self, app, environ):
        if app.name in self.spawn_errors:
            raise self.spawn_errors[app.name]
        proc = FakeProc(self, app, self.next_pid, **self.spawn_options.get(app.name, {}))
        self.next_pid += 1
        self.spawned.append((app, environ, proc))
        if self.on_spawn is not None:
            self.on_spawn(self, app)
        return proc

    def read_temp(self):
        self.temp_reads.append(self.t)
        return self.temp_c

    def procs(self, name):
        return [p for a, e, p in self.spawned if a.name == name]

    def env(self):
        return M.Env(
            now_ms=lambda: BASE_MS + int(round(self.t * 1000)),
            mono_ns=lambda: BASE_NS + int(round(self.t * 1e9)),
            sleep=self.sleep,
            read_mem_available_kib=lambda: self.mem_available_kib,
            read_temp_c=self.read_temp,
            spawn=self.spawn,
            n_cpus=4,
        )


def app_defs(*names, **overrides):
    return {n: M.AppDef(n, ["prog-" + n.lower()], **overrides.get(n, {})) for n in names}


def phases(*specs):
    """specs: (name, kind, duration_s, [app names])"""
    return [M.Phase(*s) for s in specs]


def run_runner(world, plan, apps, **kw):
    events = []
    kw.setdefault("environ", {"PATH": "/opt/bin"})
    runner = M.Runner(plan, apps, events.append, world.env(), **kw)
    return runner, events, runner.run()


def of_type(events, kind):
    return [e for e in events if e["type"] == kind]


def apps_obj():
    return {"apps": {"A1": {"argv": ["prog-a1", "--flag"]}, "A2": {"argv": ["prog-a2"]}, "A3": {"argv": ["prog-a3"]}}}


def sched_obj():
    return {"phases": [{"name": "idle0", "kind": "idle", "duration_s": 5, "apps": []},
                       {"name": "one", "kind": "apps", "duration_s": 10, "apps": ["A1"]},
                       {"name": "two", "kind": "apps", "duration_s": 10, "apps": ["A1", "A2"]}]}


class Sandbox(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, str(self.dir), True)

    def write(self, name, obj):
        path = self.dir / name
        path.write_text(obj if isinstance(obj, str) else json.dumps(obj), encoding="utf-8")
        return path

    def run_main(self, world, apps, sched, extra=(), out="out.jsonl", environ=None):
        argv = ["--apps", str(self.write("apps.json", apps)), "--schedule", str(self.write("sched.json", sched))]
        if "--print-plan" not in extra:
            argv += ["--out", str(self.dir / out)]
        so, se = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(so), contextlib.redirect_stderr(se):
            code = M.main(argv + list(extra), env=world.env(), environ={"PATH": "/opt/bin"} if environ is None else environ)
        return code, so.getvalue(), se.getvalue(), self.dir / out

    @staticmethod
    def events(path):
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


# --------------------------------------------------------------------------
# The two files
# --------------------------------------------------------------------------
class AppsFileTests(unittest.TestCase):
    def test_a_valid_apps_file_parses_with_defaults(self):
        apps = M.parse_apps({"apps": {"A1": {"argv": ["prog", "x"]},
                                      "A2": {"argv": ["p"], "cwd": "/opt/w", "env_extra": {"MODE": "fast"},
                                             "secret_args": [0], "mem_estimate_mib": 12.5}}})
        self.assertEqual(list(apps), ["A1", "A2"])
        self.assertEqual((apps["A1"].argv, apps["A1"].cwd, apps["A1"].env_extra, apps["A1"].secret_args, apps["A1"].mem_estimate_mib),
                         (["prog", "x"], None, {}, [], 0))
        self.assertEqual((apps["A2"].cwd, apps["A2"].env_extra, apps["A2"].secret_args, apps["A2"].mem_estimate_mib),
                         ("/opt/w", {"MODE": "fast"}, [0], 12.5))

    def test_invalid_apps_files_are_refused(self):
        def one(**changes):
            spec = {"argv": ["prog", "x"]}
            spec.update(changes)
            return {"apps": {"A1": spec}}

        bad = {
            "not an object": [],
            "no apps key": {"other": {}},
            "no apps": {"apps": {}},
            "apps not an object": {"apps": []},
            "extra top-level key": {"apps": {"A1": {"argv": ["p"]}}, "more": 1},
            "app not an object": {"apps": {"A1": ["p"]}},
            "argv is a shell string": one(argv="prog x"),
            "argv missing": {"apps": {"A1": {}}},
            "argv empty": one(argv=[]),
            "argv element not a string": one(argv=["p", 3]),
            "argv[0] empty": one(argv=[""]),
            "NUL in argv": one(argv=["p\0x"]),
            "unknown key": one(args=["x"]),
            "cwd not a string": one(cwd=5),
            "cwd empty": one(cwd=""),
            "env_extra not an object": one(env_extra=["A=1"]),
            "env_extra value not a string": one(env_extra={"A": 1}),
            "env_extra bad name": one(env_extra={"1A": "x"}),
            "env_extra token name": one(env_extra={"PI_SHARED_TOKEN": "x"}),
            "env_extra secret name": one(env_extra={"MY_SECRET": "x"}),
            "env_extra password name": one(env_extra={"DB_PASSWORD": "x"}),
            "env_extra api key name": one(env_extra={"API_KEY": "x"}),
            "secret_args out of range": one(secret_args=[2]),
            "secret_args negative": one(secret_args=[-1]),
            "secret_args boolean": one(secret_args=[True]),
            "secret_args duplicate": one(secret_args=[1, 1]),
            "secret_args not a list": one(secret_args=1),
            "mem_estimate negative": one(mem_estimate_mib=-1),
            "mem_estimate not a number": one(mem_estimate_mib="5"),
            "mem_estimate boolean": one(mem_estimate_mib=True),
        }
        for label, obj in bad.items():
            with self.subTest(label):
                with self.assertRaises(M.ConfigError):
                    M.parse_apps(obj)

    def test_a_shell_string_argv_is_refused_with_a_message_that_says_why(self):
        with self.assertRaises(M.ConfigError) as ctx:
            M.parse_apps({"apps": {"A1": {"argv": "prog --flag"}}})
        self.assertIn("shell string", str(ctx.exception))

    def test_a_duplicate_key_in_the_json_is_an_error_not_a_silent_choice(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "apps.json"
            path.write_text('{"apps": {"A1": {"argv": ["x"]}, "A1": {"argv": ["y"]}}}', encoding="utf-8")
            with self.assertRaises(M.ConfigError):
                M.read_json_file(path, "apps file")

    def test_non_finite_constants_and_unreadable_files_are_refused(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "s.json"
            path.write_text('{"phases": [{"duration_s": NaN}]}', encoding="utf-8")
            with self.assertRaises(M.ConfigError):
                M.read_json_file(path, "schedule file")
            with self.assertRaises(M.ConfigError):
                M.read_json_file(Path(d) / "missing.json", "schedule file")
            path.write_bytes(b"\xff\xfe not utf-8")
            with self.assertRaises(M.ConfigError):
                M.read_json_file(path, "schedule file")

    def test_the_file_hash_is_the_sha256_of_its_bytes(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "a.json"
            path.write_bytes(b'{"apps": {"A1": {"argv": ["p"]}}}\n')
            obj, digest = M.read_json_file(path, "apps file")
            self.assertEqual(digest, hashlib.sha256(path.read_bytes()).hexdigest())
            self.assertIn("A1", obj["apps"])

    def test_secret_arguments_are_redacted_and_the_others_are_not(self):
        app = M.AppDef("A1", ["prog", "--flag", "value-1"], secret_args=[2])
        self.assertEqual(M.redact_argv(app), ["prog", "--flag", M.REDACTED])
        self.assertEqual(M.redact_argv(M.AppDef("A2", ["prog", "a"])), ["prog", "a"])

    def test_placeholders_are_found_in_argv_cwd_and_env_values(self):
        apps = {"A1": M.AppDef("A1", ["<COMMAND_FOR_A1>"]), "A2": M.AppDef("A2", ["prog", "--url=<PI_IP>"]),
                "A3": M.AppDef("A3", ["prog"], cwd="<WORKDIR>"), "A4": M.AppDef("A4", ["prog"], env_extra={"X": "<VALUE>"}),
                "A5": M.AppDef("A5", ["prog", "a < b"])}
        self.assertEqual(M.find_placeholders(apps, ["A1", "A2", "A3", "A4", "A5"]), ["A1", "A2", "A3", "A4"])
        self.assertEqual(M.find_placeholders(apps, ["A5"]), [])


class ScheduleFileTests(unittest.TestCase):
    APPS = app_defs("A1", "A2")

    def good(self):
        return {"phases": [{"name": "idle0", "kind": "idle", "duration_s": 60, "apps": []},
                           {"name": "one", "kind": "apps", "duration_s": 60, "apps": ["A1"]},
                           {"name": "both", "kind": "apps", "duration_s": 60, "apps": ["A1", "A2"]}]}

    def test_a_valid_schedule_parses_in_order(self):
        plan = M.parse_schedule(self.good(), self.APPS)
        self.assertEqual([(p.name, p.kind, p.duration_s, p.apps) for p in plan],
                         [("idle0", "idle", 60, []), ("one", "apps", 60, ["A1"]), ("both", "apps", 60, ["A1", "A2"])])

    def test_invalid_schedules_are_refused(self):
        def mutate(index=1, **changes):
            obj = self.good()
            obj["phases"][index].update(changes)
            return obj

        bad = {
            "not an object": [],
            "no phases": {"phases": []},
            "phases not a list": {"phases": {}},
            "extra top-level key": dict(self.good(), more=1),
            "phase not an object": {"phases": ["x"]},
            "unknown kind": mutate(kind="cpu"),
            "unknown key in a phase": mutate(level=3),
            "missing name": {"phases": [{"kind": "idle", "duration_s": 5, "apps": []}]},
            "empty name": mutate(name=""),
            "duplicate phase name": mutate(name="idle0"),
            "zero duration": mutate(duration_s=0),
            "negative duration": mutate(duration_s=-5),
            "boolean duration": mutate(duration_s=True),
            "string duration": mutate(duration_s="60"),
            "apps missing": {"phases": [{"name": "i", "kind": "idle", "duration_s": 5}]},
            "apps not a list": mutate(apps="A1"),
            "app name not a string": mutate(apps=[1]),
            "idle phase lists an app": mutate(index=0, apps=["A1"]),
            "apps phase lists none": mutate(apps=[]),
            "same app twice in a phase": mutate(index=2, apps=["A1", "A1"]),
            "unknown app name": mutate(apps=["A9"]),
        }
        for label, obj in bad.items():
            with self.subTest(label):
                with self.assertRaises(M.ConfigError):
                    M.parse_schedule(obj, self.APPS)

    def test_an_unknown_app_name_is_named_in_the_error(self):
        with self.assertRaises(M.ConfigError) as ctx:
            M.parse_schedule({"phases": [{"name": "x", "kind": "apps", "duration_s": 5, "apps": ["A1", "Nope"]}]}, self.APPS)
        self.assertIn("Nope", str(ctx.exception))

    def test_the_hard_cap_on_total_duration_is_enforced(self):
        M.check_total(phases(("a", "idle", M.HARD_MAX_TOTAL_S, [])))  # exactly 7200 s is allowed
        with self.assertRaises(M.ConfigError):
            M.check_total(phases(("a", "idle", M.HARD_MAX_TOTAL_S, []), ("b", "idle", 1, [])))
        with self.assertRaises(M.ConfigError):
            M.check_total(phases(("a", "idle", float("nan"), [])))  # a NaN total cannot slip through
        self.assertEqual(M.HARD_MAX_TOTAL_S, 7200)

    def test_total_duration_is_the_sum_and_used_apps_are_in_first_use_order(self):
        plan = phases(("a", "idle", 5, []), ("b", "apps", 7.5, ["A2"]), ("c", "apps", 1, ["A1", "A2"]))
        self.assertEqual(M.total_duration(plan), 13.5)
        self.assertEqual(M.used_app_names(plan), ["A2", "A1"])


# --------------------------------------------------------------------------
# The run, on a fake Pi
# --------------------------------------------------------------------------
class RecordTests(unittest.TestCase):
    def test_every_record_has_both_clocks_and_the_sequence_and_shapes_are_as_documented(self):
        world = FakeWorld()
        plan = phases(("idle0", "idle", 10, []), ("one", "apps", 20, ["A1"]), ("two", "apps", 20, ["A1", "A2"]))
        runner, events, reason = run_runner(world, plan, app_defs("A1", "A2"))
        self.assertEqual(reason, "completed")
        self.assertEqual([e["type"] for e in events], [
            "start", "phase_start", "phase_end",
            "phase_start", "app_start", "app_stop", "phase_end",
            "phase_start", "app_start", "app_start", "app_stop", "app_stop", "phase_end", "end"])
        for e in events:
            self.assertIsInstance(e["t_epoch_ms"], int, e)
            self.assertIsInstance(e["t_mono_ns"], int, e)
        start = events[0]
        self.assertEqual((start["format"], start["order"], start["total_s"], start["n_cpus"]), (1, ["idle0", "one", "two"], 50, 4))
        self.assertEqual((start["reserve_mib"], start["max_temp_c"], start["temp_c_at_start"]), (200, 80.0, 45.0))
        self.assertEqual(set(start["apps_defined"]), {"A1", "A2"})
        self.assertEqual(start["apps_defined"]["A1"], {"argv": ["prog-a1"], "env_keys": [], "mem_estimate_mib": 0})
        one_start, one_end = of_type(events, "phase_start")[1], of_type(events, "phase_end")[1]
        self.assertEqual((one_start["name"], one_start["kind"], one_start["level"], one_start["apps"], one_start["duration_s"]),
                         ("one", "apps", 1, ["A1"], 20))
        self.assertEqual((one_end["name"], one_end["kind"], one_end["level"], one_end["status"], one_end["apps"],
                          one_end["apps_started"], one_end["apps_skipped"]), ("one", "apps", 1, "completed", ["A1"], ["A1"], []))
        self.assertEqual(one_end["stop_requested_t_epoch_ms"] - one_start["t_epoch_ms"], 20_000)  # counted from the phase_start record
        self.assertEqual(one_end["stop_requested_t_mono_ns"] - one_start["t_mono_ns"], 20_000_000_000)
        self.assertGreaterEqual(one_end["t_epoch_ms"], one_end["stop_requested_t_epoch_ms"])
        self.assertAlmostEqual(one_end["wall_s"], 20.0, places=6)
        a_start, a_stop = of_type(events, "app_start")[0], of_type(events, "app_stop")[0]
        self.assertEqual((a_start["phase"], a_start["index"], a_start["name"], a_start["pid"]), ("one", 1, "A1", 1000))
        self.assertEqual((a_stop["phase"], a_stop["name"], a_stop["pid"], a_stop["returncode"], a_stop["stopped_by"]),
                         ("one", "A1", 1000, -15, "duration"))
        self.assertEqual(of_type(events, "phase_start")[0]["level"], 0)
        self.assertEqual(of_type(events, "phase_start")[0]["apps"], [])
        self.assertEqual(events[-1], dict(events[-1], type="end", reason="completed", status="completed", phases_completed=3))

    def test_an_idle_phase_starts_nothing_and_the_clock_runs_the_whole_schedule(self):
        world = FakeWorld()
        runner, events, reason = run_runner(world, phases(("i", "idle", 30, [])), app_defs("A1"))
        self.assertEqual((reason, world.spawned), ("completed", []))
        self.assertAlmostEqual(world.t, 30.0, places=6)

    def test_apps_start_in_the_listed_order_with_the_argv_as_given(self):
        world = FakeWorld()
        apps = {"A1": M.AppDef("A1", ["prog-a1", "--x", "1"]), "A2": M.AppDef("A2", ["prog-a2"], cwd="/opt/w")}
        run_runner(world, phases(("p", "apps", 5, ["A2", "A1"])), apps)
        self.assertEqual([(a.name, a.argv, a.cwd) for a, e, p in world.spawned], [("A2", ["prog-a2"], "/opt/w"), ("A1", ["prog-a1", "--x", "1"], None)])

    def test_the_phase_clock_is_counted_from_the_phase_start_record_not_from_the_spawn(self):
        world = FakeWorld()

        def slow_spawn(w, app):
            w.t += 1.5  # starting an app takes time

        world.on_spawn = slow_spawn
        runner, events, _ = run_runner(world, phases(("p", "apps", 10, ["A1", "A2"])), app_defs("A1", "A2"))
        begin, end = of_type(events, "phase_start")[0], of_type(events, "phase_end")[0]
        self.assertEqual(end["stop_requested_t_epoch_ms"] - begin["t_epoch_ms"], 10_000)

    def test_the_child_environment_has_no_sender_token_and_takes_env_extra(self):
        world = FakeWorld()
        apps = {"A1": M.AppDef("A1", ["prog"], env_extra={"MODE": "fast", "PATH": "/opt/mine"})}
        run_runner(world, phases(("p", "apps", 5, ["A1"])), apps, environ={"PATH": "/opt/bin", "PI_SHARED_TOKEN": "tok-value", "KEEP": "1"})
        environ = world.spawned[0][1]
        self.assertNotIn("PI_SHARED_TOKEN", environ)
        self.assertEqual(environ, {"PATH": "/opt/mine", "KEEP": "1", "MODE": "fast"})
        self.assertEqual(M.child_env({"A": "1", "PI_SHARED_TOKEN": "t"}, None), {"A": "1"})


class StopSequenceTests(unittest.TestCase):
    def test_sigterm_first_and_no_sigkill_when_the_app_obeys(self):
        world = FakeWorld()
        run_runner(world, phases(("p", "apps", 10, ["A1"])), app_defs("A1"))
        self.assertEqual([c[0] for c in world.procs("A1")[0].calls], ["terminate"])

    def test_an_app_that_ignores_sigterm_is_killed_after_the_five_second_grace(self):
        world = FakeWorld()
        world.spawn_options["A1"] = {"ignore_term": True}
        runner, events, _ = run_runner(world, phases(("p", "apps", 10, ["A1"]), ("q", "idle", 5, [])), app_defs("A1"))
        calls = dict(world.procs("A1")[0].calls)
        self.assertAlmostEqual(calls["terminate"], 10.0, places=6)
        self.assertGreaterEqual(calls["kill"] - calls["terminate"], M.TERM_GRACE_S - 1e-6)
        self.assertLess(calls["kill"] - calls["terminate"], M.TERM_GRACE_S + 0.3)
        stop = of_type(events, "app_stop")[0]
        self.assertEqual((stop["returncode"], stop["stopped_by"]), (-9, "duration"))
        self.assertEqual(M.TERM_GRACE_S, 5.0)
        begin, end = of_type(events, "phase_start")[0], of_type(events, "phase_end")[0]
        self.assertEqual(end["stop_requested_t_epoch_ms"] - begin["t_epoch_ms"], 10_000)  # SIGTERM time, not the time the stop finished
        self.assertGreaterEqual(end["t_epoch_ms"] - end["stop_requested_t_epoch_ms"], 5000)  # the stop itself took the grace period

    def test_a_group_that_outlives_its_leader_is_killed_even_if_the_app_exited_by_itself(self):
        world = FakeWorld()
        world.spawn_options["A1"] = {"exit_after": 2, "exit_code": 0, "strays": True, "ignore_term": True}
        runner, events, _ = run_runner(world, phases(("p", "apps", 10, ["A1"])), app_defs("A1"))
        kinds = [c[0] for c in world.procs("A1")[0].calls]
        self.assertEqual(kinds, ["terminate", "kill"])  # the leader was gone, its stray group was not
        self.assertEqual(of_type(events, "app_stop")[0]["stopped_by"], "exited_early")

    def test_all_apps_get_sigterm_before_any_wait_so_they_stop_together(self):
        world = FakeWorld()
        world.spawn_options["A1"] = {"ignore_term": True}
        run_runner(world, phases(("p", "apps", 10, ["A1", "A2"])), app_defs("A1", "A2"))
        self.assertAlmostEqual(dict(world.procs("A2")[0].calls)["terminate"], 10.0, places=6)
        self.assertAlmostEqual(dict(world.procs("A1")[0].calls)["terminate"], 10.0, places=6)


class EarlyExitTests(unittest.TestCase):
    def test_an_app_that_exits_early_is_logged_with_its_code_and_not_restarted(self):
        world = FakeWorld()
        world.spawn_options["A1"] = {"exit_after": 4, "exit_code": 3}
        runner, events, reason = run_runner(world, phases(("p", "apps", 10, ["A1", "A2"])), app_defs("A1", "A2"))
        self.assertEqual(reason, "completed")
        stops = {e["name"]: e for e in of_type(events, "app_stop")}
        self.assertEqual((stops["A1"]["returncode"], stops["A1"]["stopped_by"]), (3, "exited_early"))
        self.assertEqual((stops["A2"]["returncode"], stops["A2"]["stopped_by"]), (-15, "duration"))
        began = of_type(events, "phase_start")[0]
        self.assertTrue(4000 <= stops["A1"]["t_epoch_ms"] - began["t_epoch_ms"] <= 4300)  # noticed within a sleep slice
        self.assertEqual(len(world.procs("A1")), 1)  # never restarted
        self.assertEqual(of_type(events, "phase_end")[0]["status"], "completed")
        self.assertEqual(of_type(events, "phase_end")[0]["apps_started"], ["A1", "A2"])
        self.assertIn("terminate", [c[0] for c in world.procs("A1")[0].calls])  # its group is still cleaned up at the end

    def test_an_app_that_exits_at_once_is_logged_and_the_phase_still_runs_its_full_time(self):
        world = FakeWorld()
        world.spawn_options["A1"] = {"exit_after": 0, "exit_code": 1}
        runner, events, _ = run_runner(world, phases(("p", "apps", 10, ["A1"])), app_defs("A1"))
        self.assertEqual(of_type(events, "app_stop")[0]["stopped_by"], "exited_early")
        self.assertAlmostEqual(world.t, 10.0, places=6)

    def test_an_app_that_exits_in_the_last_slice_is_still_called_exited_early_not_duration(self):
        world = FakeWorld()
        world.spawn_options["A1"] = {"exit_after": 9.9, "exit_code": 0}
        runner, events, _ = run_runner(world, phases(("p", "apps", 10, ["A1"])), app_defs("A1"))
        self.assertEqual(of_type(events, "app_stop")[0]["stopped_by"], "exited_early")
        self.assertEqual(len(of_type(events, "app_stop")), 1)  # and logged once


class GuardTests(unittest.TestCase):
    def heat_at(self, t, temp):
        return lambda w: setattr(w, "temp_c", temp) if w.t >= t else None

    def test_the_guard_stops_every_app_logs_the_reading_and_ends_the_whole_schedule(self):
        world = FakeWorld(temp_c=60.0)
        world.sleep_hooks.append(self.heat_at(12, 81.5))
        plan = phases(("idle0", "idle", 5, []), ("busy", "apps", 60, ["A1", "A2"]), ("never", "idle", 10, []), ("never2", "apps", 10, ["A1"]))
        runner, events, reason = run_runner(world, plan, app_defs("A1", "A2"))
        self.assertEqual(reason, "guard_stop")
        guard = of_type(events, "guard_stop")
        self.assertEqual(len(guard), 1)
        self.assertEqual((guard[0]["reading_c"], guard[0]["max_temp_c"], guard[0]["phase"], guard[0]["index"]), (81.5, 80.0, "busy", 1))
        stops = of_type(events, "app_stop")
        self.assertEqual(sorted((s["name"], s["stopped_by"]) for s in stops), [("A1", "guard"), ("A2", "guard")])
        order = [e["type"] for e in events]
        self.assertLess(order.index("guard_stop"), order.index("app_stop"))
        self.assertEqual([e["status"] for e in of_type(events, "phase_end")], ["completed", "interrupted"])
        self.assertEqual([e["name"] for e in of_type(events, "phase_start")], ["idle0", "busy"])  # the later phases never started
        self.assertEqual(events[-1], dict(events[-1], type="end", reason="guard_stop", status="guard_stop", phases_completed=1))
        self.assertLess(world.t, 14.0)  # stopped within about a second of the reading
        self.assertEqual(len(world.spawned), 2)
        for proc in (world.procs("A1")[0], world.procs("A2")[0]):
            self.assertIn("terminate", [c[0] for c in proc.calls])

    def test_exactly_the_limit_stops_and_a_hair_under_does_not(self):
        for temp, expected in ((80.0, "guard_stop"), (79.999, "completed")):
            with self.subTest(temp=temp):
                world = FakeWorld(temp_c=50.0)
                world.sleep_hooks.append(self.heat_at(3, temp))
                _, events, reason = run_runner(world, phases(("p", "apps", 10, ["A1"])), app_defs("A1"))
                self.assertEqual(reason, expected)

    def test_the_guard_also_watches_idle_phases(self):
        world = FakeWorld(temp_c=50.0)
        world.sleep_hooks.append(self.heat_at(5, 85.0))
        _, events, reason = run_runner(world, phases(("rest", "idle", 30, []), ("after", "apps", 10, ["A1"])), app_defs("A1"))
        self.assertEqual(reason, "guard_stop")
        self.assertEqual(world.spawned, [])
        self.assertEqual(of_type(events, "guard_stop")[0]["phase"], "rest")

    def test_a_lowered_limit_is_used_and_the_default_is_80(self):
        world = FakeWorld(temp_c=50.0)
        world.sleep_hooks.append(self.heat_at(3, 61.0))
        _, events, reason = run_runner(world, phases(("p", "apps", 10, ["A1"])), app_defs("A1"), max_temp_c=60.0)
        self.assertEqual((reason, of_type(events, "guard_stop")[0]["max_temp_c"]), ("guard_stop", 60.0))
        world = FakeWorld(temp_c=50.0)
        world.sleep_hooks.append(self.heat_at(3, 79.0))
        self.assertEqual(run_runner(world, phases(("p", "apps", 10, ["A1"])), app_defs("A1"))[2], "completed")
        self.assertEqual(M.DEFAULT_MAX_TEMP_C, 80.0)

    def test_the_temperature_is_read_about_once_a_second_in_every_phase(self):
        world = FakeWorld()
        run_runner(world, phases(("a", "idle", 5, []), ("b", "apps", 5, ["A1"])), app_defs("A1"))
        later = [t for t in world.temp_reads if t > 0.5]
        self.assertTrue(8 <= len(later) <= 10, world.temp_reads)
        gaps = [b - a for a, b in zip(later, later[1:])]
        self.assertTrue(all(0.99 <= g <= 1.21 for g in gaps), gaps)  # also across the phase boundary

    def test_an_unreadable_temperature_at_the_start_refuses_and_starts_nothing(self):
        world = FakeWorld(temp_c=None)
        events = []
        runner = M.Runner(phases(("p", "apps", 10, ["A1"])), app_defs("A1"), events.append, world.env(), environ={})
        with self.assertRaises(M.SafetyRefusal):
            runner.run()
        self.assertEqual((events, world.spawned, world.sleeps), ([], [], []))

    def test_a_start_at_or_above_the_limit_is_refused_not_started_and_stopped(self):
        for temp in (80.0, 85.0):
            with self.subTest(temp=temp):
                world = FakeWorld(temp_c=temp)
                events = []
                runner = M.Runner(phases(("p", "apps", 10, ["A1"])), app_defs("A1"), events.append, world.env(), environ={})
                with self.assertRaises(M.SafetyRefusal):
                    runner.run()
                self.assertEqual((events, world.spawned), ([], []))

    def test_a_temperature_that_becomes_unreadable_mid_run_is_logged_once_and_the_run_goes_on(self):
        world = FakeWorld(temp_c=50.0)
        world.sleep_hooks.append(lambda w: setattr(w, "temp_c", None) if w.t >= 3 else None)
        _, events, reason = run_runner(world, phases(("p", "apps", 10, ["A1"])), app_defs("A1"))
        self.assertEqual(reason, "completed")
        warnings = of_type(events, "warning")
        self.assertEqual(len(warnings), 1)
        self.assertIn("thermal guard", warnings[0]["message"])


class MemoryTests(unittest.TestCase):
    def test_a_low_memory_app_is_skipped_and_the_phase_goes_on_with_the_others(self):
        world = FakeWorld(mem_available_kib=250 * 1024)
        apps = app_defs("A1", "A2", A1={"mem_estimate_mib": 100})
        _, events, reason = run_runner(world, phases(("p", "apps", 10, ["A1", "A2"])), apps)
        self.assertEqual(reason, "completed")
        skipped = of_type(events, "app_skipped")
        self.assertEqual(len(skipped), 1)
        self.assertEqual((skipped[0]["name"], skipped[0]["reason"], skipped[0]["mem_available_kib"], skipped[0]["reserve_mib"]),
                         ("A1", "low_memory", 250 * 1024, 200))
        self.assertEqual(world.procs("A1"), [])  # never started
        self.assertEqual(len(world.procs("A2")), 1)
        end = of_type(events, "phase_end")[0]
        self.assertEqual((end["apps"], end["apps_started"], end["apps_skipped"], end["status"]), (["A1", "A2"], ["A2"], ["A1"], "completed"))
        self.assertAlmostEqual(world.t, 10.0, places=6)

    def test_exactly_the_reserve_left_is_allowed_one_mib_less_is_refused(self):
        apps = app_defs("A1", A1={"mem_estimate_mib": 100})
        for available_mib, started in ((300, True), (299, False)):
            with self.subTest(available_mib=available_mib):
                world = FakeWorld(mem_available_kib=available_mib * 1024)
                run_runner(world, phases(("p", "apps", 5, ["A1"])), apps)
                self.assertEqual(len(world.procs("A1")) == 1, started)

    def test_without_an_estimate_the_check_is_that_the_reserve_itself_is_available(self):
        for available_mib, started in ((200, True), (199, False)):
            with self.subTest(available_mib=available_mib):
                world = FakeWorld(mem_available_kib=available_mib * 1024)
                run_runner(world, phases(("p", "apps", 5, ["A1"])), app_defs("A1"))
                self.assertEqual(len(world.procs("A1")) == 1, started)

    def test_a_larger_reserve_is_honoured(self):
        world = FakeWorld(mem_available_kib=400 * 1024)
        run_runner(world, phases(("p", "apps", 5, ["A1"])), app_defs("A1"), reserve_mib=500)
        self.assertEqual(world.spawned, [])

    def test_the_check_is_made_before_each_app_not_once_per_phase(self):
        world = FakeWorld(mem_available_kib=700 * 1024)
        world.on_spawn = lambda w, app: setattr(w, "mem_available_kib", 150 * 1024)  # the first app eats the memory
        _, events, _ = run_runner(world, phases(("p", "apps", 5, ["A1", "A2"])), app_defs("A1", "A2"))
        self.assertEqual([s["name"] for s in of_type(events, "app_skipped")], ["A2"])
        self.assertEqual(len(world.procs("A1")), 1)

    def test_an_unreadable_meminfo_skips_the_app_rather_than_guessing(self):
        world = FakeWorld()
        env = world.env()._replace(read_mem_available_kib=lambda: None)
        events = []
        runner = M.Runner(phases(("p", "apps", 5, ["A1"])), app_defs("A1"), events.append, env, environ={})
        runner.run()
        skipped = of_type(events, "app_skipped")
        self.assertEqual((skipped[0]["reason"], skipped[0]["mem_available_kib"]), ("low_memory", None))
        self.assertIn("cannot be read", skipped[0]["detail"])
        self.assertEqual(world.spawned, [])

    def test_a_program_that_cannot_be_started_is_skipped_with_its_error_class_only(self):
        world = FakeWorld()
        world.spawn_errors["A1"] = FileNotFoundError(2, "No such file", "/opt/missing/prog")
        _, events, reason = run_runner(world, phases(("p", "apps", 5, ["A1", "A2"])), app_defs("A1", "A2"))
        self.assertEqual(reason, "completed")
        skipped = of_type(events, "app_skipped")[0]
        self.assertEqual((skipped["name"], skipped["reason"], skipped["detail"]), ("A1", "spawn_failed", "FileNotFoundError"))
        self.assertNotIn("/opt/missing", json.dumps(events))
        self.assertEqual(len(world.procs("A2")), 1)


class SignalAndErrorTests(unittest.TestCase):
    def test_a_signal_during_an_apps_phase_stops_the_apps_and_ends_the_schedule(self):
        for name in ("SIGTERM", "SIGINT", "SIGHUP"):
            with self.subTest(name):
                world = FakeWorld()
                plan = phases(("idle0", "idle", 10, []), ("busy", "apps", 60, ["A1"]), ("never", "idle", 10, []))
                holder = {}
                world.sleep_hooks.append(lambda w, n=name: holder["r"].request_stop(n) if w.t >= 25 else None)
                events = []
                holder["r"] = runner = M.Runner(plan, app_defs("A1"), events.append, world.env(), environ={})
                self.assertEqual(runner.run(), name)
                stop = of_type(events, "app_stop")[0]
                self.assertEqual(stop["stopped_by"], "signal")
                self.assertEqual([e["status"] for e in of_type(events, "phase_end")], ["completed", "interrupted"])
                self.assertNotIn("never", [e["name"] for e in of_type(events, "phase_start")])
                self.assertEqual((events[-1]["type"], events[-1]["reason"], events[-1]["status"]), ("end", name, name))
                self.assertLess(world.t, 25.5)  # within a sleep slice of the signal

    def test_the_first_stop_reason_wins(self):
        world = FakeWorld()
        holder = {}

        def hook(w):
            holder["r"].request_stop("SIGTERM")
            holder["r"].request_stop("SIGINT")

        world.sleep_hooks.append(hook)
        events = []
        holder["r"] = runner = M.Runner(phases(("i", "idle", 5, [])), app_defs("A1"), events.append, world.env(), environ={})
        self.assertEqual(runner.run(), "SIGTERM")

    def test_a_signal_before_the_first_phase_is_honoured_too(self):
        world = FakeWorld()
        events = []
        runner = M.Runner(phases(("i", "apps", 5, ["A1"])), app_defs("A1"), events.append, world.env(), environ={})
        runner.request_stop("SIGTERM")
        self.assertEqual(runner.run(), "SIGTERM")
        self.assertEqual((world.spawned, of_type(events, "phase_start")), ([], []))

    def test_an_exception_inside_a_phase_still_stops_the_apps_and_writes_the_end_record(self):
        world = FakeWorld()

        def boom(w):
            if w.t >= 5:
                raise RuntimeError("simulated failure")

        world.sleep_hooks.append(boom)
        events = []
        runner = M.Runner(phases(("p", "apps", 60, ["A1"])), app_defs("A1"), events.append, world.env(), environ={})
        with self.assertRaises(RuntimeError):
            runner.run()
        self.assertIn("terminate", [c[0] for c in world.procs("A1")[0].calls])
        self.assertEqual(of_type(events, "app_stop")[0]["stopped_by"], "error")
        self.assertEqual(of_type(events, "phase_end")[0]["status"], "error")
        self.assertEqual((events[-1]["type"], events[-1]["reason"]), ("end", "error"))


# --------------------------------------------------------------------------
# main(): the command line
# --------------------------------------------------------------------------
class PrintPlanTests(Sandbox):
    def test_print_plan_lists_phases_apps_argv_and_total_and_starts_and_writes_nothing(self):
        world = FakeWorld()
        sched = {"phases": [{"name": "base", "kind": "idle", "duration_s": 300, "apps": []},
                            {"name": "alone", "kind": "apps", "duration_s": 300, "apps": ["A1"]},
                            {"name": "pair", "kind": "apps", "duration_s": 120, "apps": ["A1", "A2"]}]}
        code, out, err, outfile = self.run_main(world, apps_obj(), sched, extra=["--print-plan"])
        self.assertEqual(code, 0, err)
        for needle in ("base", "alone", "pair", "A1", "A2", '["prog-a1", "--flag"]', '["prog-a2"]', "total 720 s", "7200", "80 C", "200 MiB"):
            self.assertIn(needle, out)
        self.assertNotIn("A3", out)  # an app the schedule does not use is not listed
        self.assertEqual((world.spawned, world.sleeps), ([], []))
        self.assertEqual(sorted(p.name for p in self.dir.iterdir()), ["apps.json", "sched.json"])  # no output file

    def test_print_plan_redacts_secret_arguments_and_never_prints_environment_values(self):
        world = FakeWorld()
        apps = {"apps": {"A1": {"argv": ["prog", "--key", "hunter2-value"], "secret_args": [2], "env_extra": {"MODE": "visible-xyz"}}}}
        sched = {"phases": [{"name": "p", "kind": "apps", "duration_s": 5, "apps": ["A1"]}]}
        code, out, err, _ = self.run_main(world, apps, sched, extra=["--print-plan"], environ={"PATH": "/opt/bin", "OTHER": "inherited-abc"})
        self.assertEqual(code, 0, err)
        self.assertIn(M.REDACTED, out)
        self.assertIn("MODE", out)  # the name of an extra variable may be shown
        for hidden in ("hunter2-value", "visible-xyz", "inherited-abc", "/opt/bin"):
            self.assertNotIn(hidden, out + err)

    def test_print_plan_shows_placeholders_and_still_exits_cleanly(self):
        apps = {"apps": {"A1": {"argv": ["<COMMAND_FOR_A1>"]}}}
        sched = {"phases": [{"name": "p", "kind": "apps", "duration_s": 5, "apps": ["A1"]}]}
        code, out, err, _ = self.run_main(FakeWorld(), apps, sched, extra=["--print-plan"])
        self.assertEqual(code, 0, err)
        self.assertIn("PLACEHOLDER", out)
        self.assertIn("<COMMAND_FOR_A1>", out)

    def test_print_plan_works_where_the_sensors_cannot_be_read(self):
        world = FakeWorld()
        env = world.env()._replace(read_mem_available_kib=lambda: None, read_temp_c=lambda: None)
        argv = ["--apps", str(self.write("a.json", apps_obj())), "--schedule", str(self.write("s.json", sched_obj())), "--print-plan"]
        so = io.StringIO()
        with contextlib.redirect_stdout(so):
            self.assertEqual(M.main(argv, env=env), 0)
        self.assertEqual(so.getvalue().count("unavailable here"), 2)

    def test_print_plan_with_a_fake_spawner_that_fails_if_called(self):
        def never(app, environ):
            raise AssertionError("print-plan started an app")

        world = FakeWorld()
        env = world.env()._replace(spawn=never)
        argv = ["--apps", str(self.write("a.json", apps_obj())), "--schedule", str(self.write("s.json", sched_obj())), "--print-plan",
                "--out", str(self.dir / "never.jsonl")]
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(M.main(argv, env=env), 0)
        self.assertFalse((self.dir / "never.jsonl").exists())
        self.assertEqual(world.sleeps, [])

    def test_the_plan_text_total_matches_the_sum_of_the_phases(self):
        plan = phases(("a", "idle", 300, []), ("b", "apps", 360, ["A1"]))
        text = M.plan_text(app_defs("A1"), plan, FakeWorld().env(), 200, 80.0)
        self.assertIn("total 660 s (11.0 min)", text)


class CommandLineTests(Sandbox):
    def test_dangerous_command_line_values_are_refused_before_anything_runs(self):
        argv = ["--apps", str(self.write("a.json", apps_obj())), "--schedule", str(self.write("s.json", sched_obj())), "--print-plan"]
        for bad in (["--max-temp-c", "90"], ["--max-temp-c", "80.5"], ["--max-temp-c", "0"], ["--max-temp-c", "-5"],
                    ["--max-temp-c", "nan"], ["--max-temp-c", "inf"], ["--reserve-mib", "50"], ["--reserve-mib", "199.9"],
                    ["--reserve-mib", "-10"], ["--reserve-mib", "nan"]):
            with self.subTest(bad=bad):
                with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as ctx:
                    M.main(argv + bad, env=FakeWorld().env())
                self.assertEqual(ctx.exception.code, 2)

    def test_safe_values_are_accepted_and_reach_the_log(self):
        world = FakeWorld()
        code, out, err, outfile = self.run_main(world, apps_obj(), sched_obj(), extra=["--max-temp-c", "70", "--reserve-mib", "300"])
        self.assertEqual(code, 0, err)
        start = self.events(outfile)[0]
        self.assertEqual((start["max_temp_c"], start["reserve_mib"]), (70.0, 300.0))

    def test_there_is_no_way_to_point_the_guard_at_another_file_or_switch_it_off(self):
        argv = ["--apps", str(self.write("a.json", apps_obj())), "--schedule", str(self.write("s.json", sched_obj())), "--print-plan"]
        for flag in (["--thermal-path", "/tmp/x"], ["--no-thermal-guard"], ["--max-total-s", "99999"]):
            with self.subTest(flag=flag):
                with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as ctx:
                    M.main(argv + flag, env=FakeWorld().env())
                self.assertEqual(ctx.exception.code, 2)

    def test_the_hard_cap_is_refused_before_anything_starts(self):
        world = FakeWorld()
        sched = {"phases": [{"name": "a", "kind": "apps", "duration_s": 7000, "apps": ["A1"]},
                            {"name": "b", "kind": "idle", "duration_s": 201, "apps": []}]}
        code, out, err, outfile = self.run_main(world, apps_obj(), sched)
        self.assertEqual(code, 2)
        self.assertIn("7200", err)
        self.assertEqual((world.spawned, world.sleeps, outfile.exists()), ([], [], False))
        sched["phases"][1]["duration_s"] = 200  # exactly 7200 s is fine (checked with --print-plan: nothing runs)
        code, out, err, _ = self.run_main(FakeWorld(), apps_obj(), sched, extra=["--print-plan"])
        self.assertEqual(code, 0, err)

    def test_an_unknown_app_name_is_an_error_before_anything_starts(self):
        world = FakeWorld()
        sched = {"phases": [{"name": "a", "kind": "apps", "duration_s": 5, "apps": ["A1", "Ghost"]}]}
        code, out, err, outfile = self.run_main(world, apps_obj(), sched)
        self.assertEqual(code, 2)
        self.assertIn("Ghost", err)
        self.assertEqual((world.spawned, world.sleeps, outfile.exists()), ([], [], False))

    def test_the_same_app_twice_in_a_phase_is_an_error_before_anything_starts(self):
        world = FakeWorld()
        sched = {"phases": [{"name": "a", "kind": "apps", "duration_s": 5, "apps": ["A1", "A1"]}]}
        code, out, err, outfile = self.run_main(world, apps_obj(), sched)
        self.assertEqual(code, 2)
        self.assertEqual((world.spawned, outfile.exists()), ([], False))

    def test_a_real_run_with_a_placeholder_is_refused_and_starts_nothing(self):
        world = FakeWorld()
        apps = {"apps": {"A1": {"argv": ["<COMMAND_FOR_A1>"]}}}
        sched = {"phases": [{"name": "a", "kind": "apps", "duration_s": 5, "apps": ["A1"]}]}
        code, out, err, outfile = self.run_main(world, apps, sched)
        self.assertEqual(code, 2)
        self.assertIn("placeholder", err)
        self.assertEqual((world.spawned, world.sleeps, outfile.exists()), ([], [], False))

    def test_an_unused_app_with_a_placeholder_does_not_block_a_run(self):
        apps = apps_obj()
        apps["apps"]["A3"] = {"argv": ["<COMMAND_FOR_A3>"]}
        code, out, err, outfile = self.run_main(FakeWorld(), apps, sched_obj())  # sched_obj never uses A3
        self.assertEqual(code, 0, err)

    def test_an_existing_output_file_is_never_overwritten(self):
        world = FakeWorld()
        existing = self.dir / "out.jsonl"
        existing.write_text("keep me\n", encoding="utf-8")
        code, out, err, outfile = self.run_main(world, apps_obj(), sched_obj())
        self.assertEqual(code, 2)
        self.assertEqual(existing.read_text(encoding="utf-8"), "keep me\n")
        self.assertIn("exists", err)
        self.assertEqual((world.spawned, world.sleeps), ([], []))

    def test_open_exclusive_never_overwrites(self):
        path = self.dir / "x.jsonl"
        path.write_text("keep me\n", encoding="utf-8")
        with self.assertRaises(FileExistsError):
            M.open_exclusive(path)
        self.assertEqual(path.read_text(encoding="utf-8"), "keep me\n")
        with M.open_exclusive(self.dir / "new.jsonl") as handle:
            handle.write("x\n")
        self.assertTrue((self.dir / "new.jsonl").exists())

    def test_a_missing_or_malformed_input_is_exit_2(self):
        argv = ["--apps", str(self.dir / "nope.json"), "--schedule", str(self.write("s.json", sched_obj())), "--out", str(self.dir / "o.jsonl")]
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(M.main(argv, env=FakeWorld().env()), 2)
        self.assertFalse((self.dir / "o.jsonl").exists())

    def test_a_run_that_cannot_read_the_temperature_is_refused_with_exit_3_and_leaves_no_file(self):
        world = FakeWorld(temp_c=None)
        code, out, err, outfile = self.run_main(world, apps_obj(), sched_obj())
        self.assertEqual(code, 3)
        self.assertIn("REFUSED", err)
        self.assertEqual((world.spawned, outfile.exists()), ([], False))

    def test_a_run_that_starts_too_hot_is_refused_with_exit_3(self):
        world = FakeWorld(temp_c=80.0)
        code, out, err, outfile = self.run_main(world, apps_obj(), sched_obj())
        self.assertEqual((code, world.spawned, outfile.exists()), (3, [], False))
        world = FakeWorld(temp_c=66.0)
        code, out, err, outfile = self.run_main(world, apps_obj(), sched_obj(), extra=["--max-temp-c", "65"])
        self.assertEqual((code, world.spawned), (3, []))

    def test_a_temperature_that_rises_between_the_two_preflights_is_a_refusal_not_a_traceback(self):
        world = FakeWorld()
        reads = {"n": 0}

        def read():
            reads["n"] += 1
            return 50.0 if reads["n"] == 1 else 90.0

        env = world.env()._replace(read_temp_c=read)
        argv = ["--apps", str(self.write("a.json", apps_obj())), "--schedule", str(self.write("s.json", sched_obj())),
                "--out", str(self.dir / "o.jsonl")]
        with contextlib.redirect_stderr(io.StringIO()) as err:
            code = M.main(argv, env=env)
        self.assertEqual(code, 3)
        self.assertIn("REFUSED", err.getvalue())
        self.assertEqual(world.spawned, [])


class MainRunTests(Sandbox):
    def test_main_writes_one_json_object_per_line_with_exit_code_zero(self):
        world = FakeWorld()
        code, out, err, outfile = self.run_main(world, apps_obj(), sched_obj())
        self.assertEqual(code, 0, err)
        lines = outfile.read_text(encoding="utf-8").splitlines()
        self.assertEqual([json.loads(l)["type"] for l in lines][0], "start")
        self.assertEqual(json.loads(lines[-1])["reason"], "completed")
        self.assertIn("finished: completed", err)

    def test_the_start_record_carries_the_hashes_of_both_input_files(self):
        world = FakeWorld()
        code, out, err, outfile = self.run_main(world, apps_obj(), sched_obj())
        start = self.events(outfile)[0]
        self.assertEqual(start["apps_sha256"], hashlib.sha256((self.dir / "apps.json").read_bytes()).hexdigest())
        self.assertEqual(start["schedule_sha256"], hashlib.sha256((self.dir / "sched.json").read_bytes()).hexdigest())
        self.assertEqual(set(start["apps_defined"]), {"A1", "A2"})  # A3 is defined but not used

    def test_exit_code_1_when_the_guard_ends_the_run(self):
        world = FakeWorld(temp_c=50.0)
        world.sleep_hooks.append(lambda w: setattr(w, "temp_c", 82.0) if w.t >= 7 else None)
        code, out, err, outfile = self.run_main(world, apps_obj(), sched_obj())
        self.assertEqual(code, 1)
        self.assertEqual(self.events(outfile)[-1]["reason"], "guard_stop")
        self.assertIn("guard_stop", err)

    def test_secret_values_and_environment_values_never_reach_the_log(self):
        world = FakeWorld()
        apps = {"apps": {"A1": {"argv": ["prog", "--key", "hunter2-value"], "secret_args": [2], "env_extra": {"MODE": "visible-xyz"}}}}
        sched = {"phases": [{"name": "p", "kind": "apps", "duration_s": 5, "apps": ["A1"]}]}
        code, out, err, outfile = self.run_main(world, apps, sched, environ={"PATH": "/opt/bin", "PI_SHARED_TOKEN": "tok-abc"})
        text = outfile.read_text(encoding="utf-8")
        self.assertEqual(code, 0, err)
        for hidden in ("hunter2-value", "visible-xyz", "tok-abc", "/opt/bin"):
            self.assertNotIn(hidden, text + out + err)
        self.assertIn(M.REDACTED, text)
        self.assertEqual(self.events(outfile)[0]["apps_defined"]["A1"]["env_keys"], ["MODE"])
        self.assertNotIn("PI_SHARED_TOKEN", world.spawned[0][1])


class LoaderCompatibilityTests(Sandbox):
    """scripts/fit_pi_thermal_formula.py load_stimulus() reads the log without any change to either tool."""

    def test_a_completed_run_loads_with_the_same_names_kinds_and_times(self):
        world = FakeWorld()
        code, out, err, outfile = self.run_main(world, apps_obj(), sched_obj())
        events = self.events(outfile)
        phases_, start_ms, end_ms = F.load_stimulus(outfile)
        self.assertEqual([p.name for p in phases_], ["idle0", "one", "two"])
        self.assertEqual([p.kind for p in phases_], ["idle", "apps", "apps"])
        self.assertEqual([p.level for p in phases_], [0, 1, 2])
        starts, ends = of_type(events, "phase_start"), of_type(events, "phase_end")
        self.assertEqual([p.start_ms for p in phases_], [e["t_epoch_ms"] for e in starts])
        self.assertEqual([p.end_ms for p in phases_], [e["t_epoch_ms"] for e in ends])
        self.assertEqual((start_ms, end_ms), (events[0]["t_epoch_ms"], events[-1]["t_epoch_ms"]))

    def test_a_guard_stopped_run_also_loads_because_every_started_phase_has_an_end(self):
        world = FakeWorld(temp_c=50.0)
        world.sleep_hooks.append(lambda w: setattr(w, "temp_c", 82.0) if w.t >= 7 else None)
        code, out, err, outfile = self.run_main(world, apps_obj(), sched_obj())
        phases_, _, _ = F.load_stimulus(outfile)
        self.assertEqual([p.name for p in phases_], ["idle0", "one"])


class ReaderTests(unittest.TestCase):
    def test_the_temperature_reader_parses_millidegrees_and_returns_none_on_trouble(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "temp"
            path.write_text("51234\n", encoding="utf-8")
            self.assertEqual(M._read_temp_c(str(path)), 51.234)
            path.write_text("hot\n", encoding="utf-8")
            self.assertIsNone(M._read_temp_c(str(path)))
            path.write_text("", encoding="utf-8")
            self.assertIsNone(M._read_temp_c(str(path)))
            self.assertIsNone(M._read_temp_c(str(Path(d) / "missing")))

    def test_the_meminfo_reader_finds_memavailable(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "meminfo"
            path.write_text("MemTotal:        948304 kB\nMemFree:         100000 kB\nMemAvailable:    714868 kB\nBuffers: 5 kB\n", encoding="utf-8")
            self.assertEqual(M._read_kib(str(path), "MemAvailable"), 714868)
            self.assertIsNone(M._read_kib(str(path), "Nope"))
            self.assertIsNone(M._read_kib(str(Path(d) / "missing"), "MemAvailable"))
            path.write_text("MemAvailable: lots kB\n", encoding="utf-8")
            self.assertIsNone(M._read_kib(str(path), "MemAvailable"))

    def test_the_real_env_reads_the_files_it_is_given(self):
        with tempfile.TemporaryDirectory() as d:
            t, m = Path(d) / "temp", Path(d) / "meminfo"
            t.write_text("49000\n", encoding="utf-8")
            m.write_text("MemAvailable: 500000 kB\n", encoding="utf-8")
            env = M.real_env(thermal_path=str(t), meminfo_path=str(m))
            self.assertEqual((env.read_temp_c(), env.read_mem_available_kib()), (49.0, 500000))
            self.assertGreaterEqual(env.n_cpus, 1)

    def test_the_default_paths_are_the_pi_files(self):
        self.assertEqual(M.THERMAL_PATH, "/sys/class/thermal/thermal_zone0/temp")
        self.assertEqual(M.MEMINFO_PATH, "/proc/meminfo")


class SourceTests(unittest.TestCase):
    SOURCE = SCRIPT.read_text(encoding="utf-8")

    def test_it_parses_with_python_3_7_grammar(self):
        ast.parse(self.SOURCE, feature_version=(3, 7))  # no walrus, no positional-only parameters, nothing newer

    def test_it_imports_only_the_standard_library_modules_it_needs_and_no_network(self):
        mods = set()
        for node in ast.walk(ast.parse(self.SOURCE)):
            if isinstance(node, ast.Import):
                mods |= {a.name.split(".")[0] for a in node.names}
            elif isinstance(node, ast.ImportFrom):
                mods.add(node.module.split(".")[0])
        self.assertEqual(mods, {"__future__", "argparse", "datetime", "hashlib", "json", "math", "os", "pathlib", "re",
                                "signal", "subprocess", "sys", "time", "typing"})

    def test_it_never_uses_a_shell_or_dynamic_code(self):
        for forbidden in ("shell=True", "os.system", "os.popen", "eval(", "exec(", "import socket", "urllib", "getenv(", "os.environ.items"):
            self.assertNotIn(forbidden, self.SOURCE, forbidden)

    def test_the_documentation_states_what_is_unverified_and_the_safety_rules(self):
        for needle in ("UNVERIFIED", "7200", "can only be lowered", "can only be raised", "SIGHUP", "nohup", "guard_stop"):
            self.assertIn(needle, M.__doc__)

    def test_the_module_prints_no_environment_variables(self):
        self.assertNotIn("print(os.environ", self.SOURCE)
        self.assertNotIn("print(environ", self.SOURCE)


class PrintPlanSubprocessTests(Sandbox):
    def test_the_script_run_as_a_program_prints_the_plan_and_exits_0_on_any_platform(self):
        apps = self.write("apps.json", apps_obj())
        sched = self.write("sched.json", sched_obj())
        done = subprocess.run([sys.executable, "-I", "-B", str(SCRIPT), "--apps", str(apps), "--schedule", str(sched), "--print-plan"],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, timeout=60, cwd=str(self.dir))
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("run_apps plan: 3 phases", done.stdout)
        self.assertIn("total 25 s", done.stdout)
        self.assertEqual(sorted(p.name for p in self.dir.iterdir()), ["apps.json", "sched.json"])


# --------------------------------------------------------------------------
# The session files (added with the rules and the runbook)
# --------------------------------------------------------------------------
CONFIG_PATH = ROOT / "pi" / "apps_config.example.json"
SCHEDULE_PATH = ROOT / "pi" / "apps_schedule_2026-11-08.json"


@unittest.skipUnless(CONFIG_PATH.exists() and SCHEDULE_PATH.exists(),
                     "pi/apps_config.example.json and pi/apps_schedule_2026-11-08.json are not in this checkout yet")
class SessionFilesTests(unittest.TestCase):
    EXPECTED = [("idle_baseline", "idle", 300, []),
                ("A1_alone", "apps", 300, ["A1"]), ("rest_A1", "idle", 120, []),
                ("A2_alone", "apps", 300, ["A2"]), ("rest_A2", "idle", 120, []),
                ("A3_alone", "apps", 300, ["A3"]), ("rest_A3", "idle", 120, []),
                ("A4_alone", "apps", 300, ["A4"]), ("rest_A4", "idle", 120, []),
                ("A1_A2", "apps", 300, ["A1", "A2"]),
                ("A1_A2_A3", "apps", 300, ["A1", "A2", "A3"]),
                ("A1_A2_A3_A4", "apps", 300, ["A1", "A2", "A3", "A4"]),
                ("rest_after_apps", "idle", 180, []),
                ("full_load", "apps", 360, ["burn4"]),
                ("final_rest", "idle", 300, [])]

    def load(self):
        apps = M.parse_apps(json.loads(CONFIG_PATH.read_text(encoding="utf-8")))
        plan = M.parse_schedule(json.loads(SCHEDULE_PATH.read_text(encoding="utf-8")), apps)
        return apps, plan

    def test_the_schedule_is_the_one_in_the_rules_and_lasts_3720_seconds(self):
        apps, plan = self.load()
        self.assertEqual([(p.name, p.kind, p.duration_s, p.apps) for p in plan], self.EXPECTED)
        self.assertEqual(M.total_duration(plan), 3720)
        self.assertEqual(300 + (4 * 300 + 4 * 120) + (3 * 300) + 180 + 360 + 300, 3720)
        M.check_total(plan)

    def test_the_example_config_has_four_placeholders_and_a_real_burn4(self):
        apps, plan = self.load()
        self.assertEqual(sorted(apps), ["A1", "A2", "A3", "A4", "burn4"])
        for n in ("A1", "A2", "A3", "A4"):
            self.assertEqual(apps[n].argv, ["<COMMAND_FOR_%s>" % n])
        self.assertEqual(M.find_placeholders(apps, sorted(apps)), ["A1", "A2", "A3", "A4"])
        self.assertEqual(M.find_placeholders(apps, ["burn4"]), [])
        ast.parse(apps["burn4"].argv[2])  # the burn4 program text is valid Python

    def test_a_real_run_of_the_example_is_refused_until_the_placeholders_are_replaced(self):
        world = FakeWorld()
        argv = ["--apps", str(CONFIG_PATH), "--schedule", str(SCHEDULE_PATH), "--out", str(Path(tempfile.gettempdir()) / "never_written_apps.jsonl")]
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(M.main(argv, env=world.env()), 2)
        self.assertEqual(world.spawned, [])
        self.assertFalse((Path(tempfile.gettempdir()) / "never_written_apps.jsonl").exists())

    def test_print_plan_of_the_example_prints_3720(self):
        so = io.StringIO()
        with contextlib.redirect_stdout(so):
            self.assertEqual(M.main(["--apps", str(CONFIG_PATH), "--schedule", str(SCHEDULE_PATH), "--print-plan"], env=FakeWorld().env()), 0)
        self.assertIn("total 3720 s (62.0 min)", so.getvalue())
        self.assertIn("PLACEHOLDERS in: A1, A2, A3, A4", so.getvalue())


# --------------------------------------------------------------------------
# Real children, real process groups, real signals: Linux only
# --------------------------------------------------------------------------
DRIVER = """\
import importlib.util, sys
spec = importlib.util.spec_from_file_location("run_apps_driver", sys.argv[1])
m = importlib.util.module_from_spec(spec)
sys.modules["run_apps_driver"] = m
spec.loader.exec_module(m)
m.TERM_GRACE_S = float(sys.argv[3])
sys.exit(m.main(sys.argv[4:], env=m.real_env(thermal_path=sys.argv[2]), install_signals=True))
"""


def proc_alive(pid):
    try:
        with open("/proc/%d/stat" % pid, "r", encoding="utf-8") as handle:
            state = handle.read().rsplit(")", 1)[1].split()[0]
    except (OSError, IndexError):
        return False
    return state != "Z"


def wait_until(condition, seconds=15.0, step=0.05):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(step)
    return False


@unittest.skipUnless(LINUX, "needs Linux: process groups, start_new_session, real child processes and real signals")
class RealLinuxTests(Sandbox):
    SLEEPER = [sys.executable, "-c", "import time; time.sleep(60)"]

    def setUp(self):
        super().setUp()
        self.thermal = self.write("thermal", "50000\n")
        self.driver = self.write("driver.py", DRIVER)

    def env(self):
        return M.real_env(thermal_path=str(self.thermal))

    def run_inprocess(self, apps, phases_, extra=()):
        argv = ["--apps", str(self.write("apps.json", {"apps": apps})), "--schedule", str(self.write("sched.json", {"phases": phases_})),
                "--out", str(self.dir / "out.jsonl")] + list(extra)
        with contextlib.redirect_stderr(io.StringIO()):
            code = M.main(argv, env=self.env())
        return code, self.events(self.dir / "out.jsonl")

    def start_driver(self, apps, phases_, grace=5.0):
        argv = [sys.executable, str(self.driver), str(SCRIPT), str(self.thermal), str(grace),
                "--apps", str(self.write("apps.json", {"apps": apps})), "--schedule", str(self.write("sched.json", {"phases": phases_})),
                "--out", str(self.dir / "out.jsonl")]
        return subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, start_new_session=True)

    def app_pids(self, name="A1"):
        return [e["pid"] for e in self.events(self.dir / "out.jsonl") if e["type"] == "app_start" and e["name"] == name]

    def seen(self, needle):
        path = self.dir / "out.jsonl"
        return path.exists() and needle in path.read_text(encoding="utf-8")

    def finish(self, proc, sig=None):
        try:
            if sig is not None:
                self.assertTrue(wait_until(lambda: self.seen('"app_start"')), "the app never started")
                proc.send_signal(sig)
            out, err = proc.communicate(timeout=30)
        finally:
            if proc.poll() is None:
                os.killpg(proc.pid, signal.SIGKILL)
                proc.communicate()
        return out, err

    def test_a_real_app_is_started_and_stopped_with_sigterm_and_leaves_nothing_behind(self):
        code, events = self.run_inprocess({"A1": {"argv": self.SLEEPER}}, [{"name": "one", "kind": "apps", "duration_s": 2, "apps": ["A1"]}])
        self.assertEqual(code, 0)
        pid = of_type(events, "app_start")[0]["pid"]
        stop = of_type(events, "app_stop")[0]
        self.assertEqual((stop["pid"], stop["returncode"], stop["stopped_by"]), (pid, -signal.SIGTERM, "duration"))
        self.assertFalse(proc_alive(pid))
        begin, end = of_type(events, "phase_start")[0], of_type(events, "phase_end")[0]
        self.assertTrue(2.0 <= (end["stop_requested_t_mono_ns"] - begin["t_mono_ns"]) / 1e9 < 2.5)  # counted from the phase_start record
        self.assertLess((end["t_mono_ns"] - end["stop_requested_t_mono_ns"]) / 1e9, 1.5)  # an app that obeys SIGTERM stops at once, not after the grace

    def test_the_app_leads_its_own_session_and_its_output_goes_nowhere(self):
        probe = self.dir / "probe.txt"
        code_ = ("import os, sys, time\n"
                 "print('LEAK-STDOUT', flush=True); print('LEAK-STDERR', file=sys.stderr, flush=True)\n"
                 "open(sys.argv[1], 'w').write('%d %d %d %s' % (os.getpid(), os.getsid(0), os.getpgid(0), os.isatty(0)))\n"
                 "time.sleep(60)\n")
        proc = self.start_driver({"A1": {"argv": [sys.executable, "-c", code_, str(probe)]}},
                                 [{"name": "one", "kind": "apps", "duration_s": 3, "apps": ["A1"]}])
        out, err = self.finish(proc)
        self.assertEqual(proc.returncode, 0, err)
        pid, sid, pgid, tty = probe.read_text(encoding="utf-8").split()
        self.assertEqual((int(sid), int(pgid)), (int(pid), int(pid)))  # session leader and group leader
        self.assertNotEqual(int(sid), os.getsid(0))
        self.assertEqual(tty, "False")
        self.assertNotIn("LEAK", out + err)

    def test_the_whole_process_group_is_stopped_including_grandchildren(self):
        gpid_file = self.dir / "gpid.txt"
        code_ = ("import subprocess, sys, time\n"
                 "g = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])\n"
                 "open(sys.argv[1], 'w').write(str(g.pid))\n"
                 "time.sleep(60)\n")
        code, events = self.run_inprocess({"A1": {"argv": [sys.executable, "-c", code_, str(gpid_file)]}},
                                          [{"name": "one", "kind": "apps", "duration_s": 3, "apps": ["A1"]}])
        self.assertEqual(code, 0)
        gpid = int(gpid_file.read_text(encoding="utf-8"))
        self.assertTrue(wait_until(lambda: not proc_alive(gpid), 5.0), "the grandchild is still running")

    def test_an_app_that_ignores_sigterm_is_killed_after_the_grace(self):
        code_ = "import signal, time; signal.signal(signal.SIGTERM, signal.SIG_IGN); time.sleep(60)"
        proc = self.start_driver({"A1": {"argv": [sys.executable, "-c", code_]}},
                                 [{"name": "one", "kind": "apps", "duration_s": 3, "apps": ["A1"]}], grace=1.0)
        out, err = self.finish(proc)
        self.assertEqual(proc.returncode, 0, err)
        events = self.events(self.dir / "out.jsonl")
        stop = of_type(events, "app_stop")[0]
        self.assertEqual((stop["returncode"], stop["stopped_by"]), (-signal.SIGKILL, "duration"))
        self.assertFalse(proc_alive(stop["pid"]))
        end = of_type(events, "phase_end")[0]
        self.assertTrue(0.9 <= (end["t_mono_ns"] - end["stop_requested_t_mono_ns"]) / 1e9 < 3.0)

    def test_an_app_that_exits_by_itself_is_logged_once_and_not_restarted(self):
        code, events = self.run_inprocess({"A1": {"argv": [sys.executable, "-c", "import sys; sys.exit(3)"]}},
                                          [{"name": "one", "kind": "apps", "duration_s": 2, "apps": ["A1"]}])
        self.assertEqual(code, 0)
        self.assertEqual(len(of_type(events, "app_start")), 1)
        stops = of_type(events, "app_stop")
        self.assertEqual([(s["returncode"], s["stopped_by"]) for s in stops], [(3, "exited_early")])

    def test_a_program_that_does_not_exist_is_skipped_and_the_other_app_runs(self):
        code, events = self.run_inprocess({"A1": {"argv": ["/nonexistent-dir/nonexistent-program"]}, "A2": {"argv": self.SLEEPER}},
                                          [{"name": "one", "kind": "apps", "duration_s": 2, "apps": ["A1", "A2"]}])
        self.assertEqual(code, 0)
        skipped = of_type(events, "app_skipped")
        self.assertEqual([(s["name"], s["reason"]) for s in skipped], [("A1", "spawn_failed")])
        self.assertEqual([e["name"] for e in of_type(events, "app_start")], ["A2"])

    def test_a_real_signal_to_the_runner_stops_the_app_and_writes_the_end_record(self):
        for sig in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
            with self.subTest(signal=sig.name):
                if (self.dir / "out.jsonl").exists():
                    (self.dir / "out.jsonl").unlink()  # a log is never overwritten, so each run needs a fresh name
                proc = self.start_driver({"A1": {"argv": self.SLEEPER}},
                                         [{"name": "one", "kind": "apps", "duration_s": 60, "apps": ["A1"]},
                                          {"name": "never", "kind": "idle", "duration_s": 5, "apps": []}])
                out, err = self.finish(proc, sig)
                self.assertEqual(proc.returncode, 1, err)
                events = self.events(self.dir / "out.jsonl")
                self.assertEqual(events[-1]["reason"], sig.name)
                stop = of_type(events, "app_stop")[0]
                self.assertEqual(stop["stopped_by"], "signal")
                self.assertEqual(of_type(events, "phase_end")[0]["status"], "interrupted")
                self.assertNotIn("never", [e["name"] for e in of_type(events, "phase_start")])
                self.assertFalse(proc_alive(stop["pid"]))

    def test_a_rising_temperature_file_trips_the_guard_with_real_processes(self):
        proc = self.start_driver({"A1": {"argv": self.SLEEPER}},
                                 [{"name": "one", "kind": "apps", "duration_s": 60, "apps": ["A1"]},
                                  {"name": "never", "kind": "idle", "duration_s": 5, "apps": []}])
        try:
            self.assertTrue(wait_until(lambda: self.seen('"app_start"')), "the app never started")
            self.thermal.write_text("83250\n", encoding="utf-8")
            out, err = proc.communicate(timeout=30)
        finally:
            if proc.poll() is None:
                os.killpg(proc.pid, signal.SIGKILL)
                proc.communicate()
        self.assertEqual(proc.returncode, 1, err)
        events = self.events(self.dir / "out.jsonl")
        guard = of_type(events, "guard_stop")[0]
        self.assertEqual((guard["reading_c"], guard["max_temp_c"]), (83.25, 80.0))
        self.assertEqual(events[-1]["reason"], "guard_stop")
        self.assertEqual(of_type(events, "app_stop")[0]["stopped_by"], "guard")
        self.assertFalse(proc_alive(self.app_pids()[0]))

    def test_the_real_machine_readers_work_here(self):
        env = M.real_env()
        available = env.read_mem_available_kib()
        self.assertIsInstance(available, int)
        self.assertGreater(available, 0)
        temp = env.read_temp_c()  # a Pi has the file; other Linux machines may not
        self.assertTrue(temp is None or isinstance(temp, float))


if __name__ == "__main__":
    unittest.main()
