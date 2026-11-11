"""pi/proc_logger.py: the standalone local logger around pi/proc_sampler.py (no network, no token, no receiver).

Runs against fake /proc and /sys trees, a fake clock and a fake vcgencmd; nothing here opens the real /proc, so the tests
run on Windows. Whether any of it works on the Pi is UNVERIFIED-ON-PI until smoke-test output comes back.
"""
from __future__ import annotations

import contextlib
import hashlib
import importlib.util
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tests.proc_fakes import FakeClock, FakeProcTree  # noqa: E402

SCRIPT = ROOT / "pi" / "proc_logger.py"
_spec = importlib.util.spec_from_file_location("proc_logger_under_test", SCRIPT)
L = importlib.util.module_from_spec(_spec)
sys.modules["proc_logger_under_test"] = L
_spec.loader.exec_module(L)
P = L.P   # the sampler module as the logger imported it

SELF_PID = 4242


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.tree = FakeProcTree(self.dir / "fake", ncores=4)
        self.tree.self_entry(SELF_PID)
        self.tree.proc_entry(100, "alpha", utime=0)
        self.clock = FakeClock()
        self.out = self.dir / "run.jsonl"

    def sampler(self, **kw):
        fs = P.Fs(str(self.tree.proc), str(self.tree.sys))
        return P.Sampler(fs, P.SysInfo(100, 4096), self.clock, self_pid=SELF_PID, **kw)

    def make_logger(self, sampler=None, handle=None, sync=None, **kw):
        handle = handle or open(self.out, "x", encoding="utf-8", newline="\n")
        self.addCleanup(handle.close)
        return L.Logger(sampler or self.sampler(), handle, self.clock, self.clock.advance, interval_s=kw.pop("interval_s", 3.0),
                        start_extra=kw.pop("start_extra", {"n_cores": 4}), sync=sync or (lambda h: None), **kw)

    def lines(self):
        return [json.loads(x) for x in self.out.read_text(encoding="utf-8").splitlines()]


class LoopTests(Base):
    def test_start_then_samples_then_end(self):
        logger = self.make_logger()
        reason = logger.run(count=3)
        logger_lines = self.lines()
        self.assertEqual(reason, "completed")
        self.assertEqual([r["type"] for r in logger_lines], ["start", "sample", "sample", "sample", "end"])
        self.assertEqual([r["seq"] for r in logger_lines[1:4]], [0, 1, 2])
        self.assertEqual(logger_lines[-1]["reason"], "completed")
        self.assertEqual(logger_lines[-1]["samples"], 3)
        self.assertEqual(logger_lines[0]["schema_version"], 1)

    def test_every_line_is_compact_json_with_a_newline_and_nothing_else(self):
        self.make_logger().run(count=2)
        raw = self.out.read_bytes()
        self.assertTrue(raw.endswith(b"\n"))
        self.assertNotIn(b"\r", raw)
        for line in raw.split(b"\n")[:-1]:
            self.assertEqual(line, json.dumps(json.loads(line), separators=(",", ":")).encode("utf-8"))

    def test_samples_are_spaced_by_the_interval_on_the_monotonic_clock(self):
        self.make_logger(interval_s=3.0).run(count=4)
        t = [r["t_mono_ns"] for r in self.lines() if r["type"] == "sample"]
        self.assertEqual([b - a for a, b in zip(t, t[1:])], [3_000_000_000] * 3)

    def test_a_slow_cycle_is_not_followed_by_a_catch_up_burst(self):
        real = self.sampler()
        calls = []

        class Slow:
            def __init__(inner):
                inner.describe = real.describe

            def sample(inner):
                rec = real.sample()
                calls.append(rec["t_mono_ns"])
                if len(calls) == 3:
                    self.clock.advance(7.0)      # the third cycle takes 7 s
                return rec

        self.make_logger(sampler=Slow()).run(count=5)
        stamps = [(t - calls[0]) / 1e9 for t in calls]
        self.assertEqual(stamps, [0.0, 3.0, 6.0, 13.0, 16.0])     # no sample at 9 or 12, and the grid re-anchors

    def test_duration_counts_the_cycles_whose_scheduled_start_is_inside_it(self):
        self.make_logger().run(duration_s=10.0)
        self.assertEqual(sum(1 for r in self.lines() if r["type"] == "sample"), 4)      # 0, 3, 6, 9
        self.out = self.dir / "run2.jsonl"
        self.clock = FakeClock()
        self.make_logger().run(duration_s=9.0)
        self.assertEqual(sum(1 for r in self.lines() if r["type"] == "sample"), 3)      # 0, 3, 6

    def test_a_stop_request_ends_the_run_with_its_reason_between_cycles(self):
        real = self.sampler()
        logger_box = []

        class Stopper:
            def __init__(inner):
                inner.describe = real.describe
                inner.n = 0

            def sample(inner):
                inner.n += 1
                if inner.n == 2:
                    logger_box[0].request_stop("SIGTERM")
                return real.sample()

        logger = self.make_logger(sampler=Stopper())
        logger_box.append(logger)
        reason = logger.run()
        self.assertEqual(reason, "SIGTERM")
        end = self.lines()[-1]
        self.assertEqual((end["type"], end["reason"], end["samples"]), ("end", "SIGTERM", 2))

    def test_a_stop_request_during_the_wait_is_noticed_within_one_slice(self):
        logger_box = []
        slept = []

        def sleep(seconds):
            slept.append(seconds)
            self.clock.advance(seconds)
            if len(slept) == 3:
                logger_box[0].request_stop("SIGINT")

        handle = open(self.out, "x", encoding="utf-8", newline="\n")
        self.addCleanup(handle.close)
        logger = L.Logger(self.sampler(), handle, self.clock, sleep, interval_s=3.0, start_extra={}, sync=lambda h: None)
        logger_box.append(logger)
        self.assertEqual(logger.run(), "SIGINT")
        self.assertEqual(len(slept), 3)
        self.assertLessEqual(max(slept), 0.2 + 1e-9)

    def test_the_first_stop_reason_wins(self):
        logger = self.make_logger()
        logger.request_stop("SIGHUP")
        logger.request_stop("SIGTERM")
        self.assertEqual(logger.run(), "SIGHUP")
        self.assertEqual(self.lines()[-1]["samples"], 0)

    def test_an_exception_in_the_sampler_still_writes_an_end_record_and_propagates(self):
        class Broken:
            def describe(inner):
                return {}

            def sample(inner):
                raise RuntimeError("boom")

        logger = self.make_logger(sampler=Broken())
        with self.assertRaises(RuntimeError):
            logger.run(count=3)
        end = self.lines()[-1]
        self.assertEqual((end["type"], end["reason"]), ("end", "error"))

    def test_fsync_every_ten_lines_and_once_at_the_end(self):
        synced = []
        self.make_logger(sync=lambda h: synced.append(1)).run(count=25)      # start + 25 samples + end = 27 lines
        self.assertEqual(len(synced), 27 // 10 + 1)

    def test_flushed_after_every_line(self):
        class Spy(io.StringIO):
            flushes = 0

            def flush(inner):
                Spy.flushes += 1
                super().flush()

        spy = Spy()
        L.Logger(self.sampler(), spy, self.clock, self.clock.advance, interval_s=3.0, start_extra={}, sync=lambda h: None).run(count=2)
        self.assertGreaterEqual(Spy.flushes, 4)     # start, two samples, end


class StartRecordTests(Base):
    def run_main(self, *extra, env=None):
        argv = ["--out", str(self.out), "--duration", "4", "--proc-root", str(self.tree.proc), "--sys-root", str(self.tree.sys)] + list(extra)
        with contextlib.redirect_stderr(io.StringIO()):
            return L.main(argv, env=env or self.env())

    def env(self, vcgencmd_path="/usr/bin/vcgencmd", run=None):
        return L.Env(clock=self.clock, sleep=self.clock.advance, sysinfo=P.SysInfo(100, 4096), self_pid=SELF_PID,
                     vcgencmd_path=vcgencmd_path, run_vcgencmd=run or (lambda path, args: ""), sync=lambda h: None)

    def test_the_start_record_describes_the_run_without_leaking_the_output_path(self):
        self.assertEqual(self.run_main("--interval", "3.0", "--top-n", "7", "--t-active", "2.5"), 0)
        start = self.lines()[0]
        self.assertEqual(start["type"], "start")
        self.assertEqual((start["interval_s"], start["top_n"], start["t_active"]), (3.0, 7, 2.5))
        self.assertEqual((start["n_cores"], start["mem_total_kib"], start["clk_tck"], start["page_size"]), (4, 1_024_000, 100, 4096))
        self.assertEqual(start["pid"], SELF_PID)
        self.assertFalse(start["hw"])
        self.assertFalse(start["roots_default"])           # fake roots; the paths themselves are never logged
        self.assertIn("dtw_runner", start["exclude_comms"])
        self.assertRegex(start["python"], r"^\d+\.\d+")
        self.assertNotIn(self.out.name, json.dumps(start))
        self.assertNotIn(str(self.dir), json.dumps(start).replace("\\\\", "\\"))

    def test_the_start_record_carries_the_hash_of_the_two_source_files(self):
        self.run_main()
        start = self.lines()[0]
        for name in ("proc_sampler.py", "proc_logger.py"):
            self.assertEqual(start["source_sha256"][name], hashlib.sha256((ROOT / "pi" / name).read_bytes()).hexdigest())

    def test_extra_exclusions_are_added_to_the_default(self):
        self.run_main("--exclude-comm", "foo", "--exclude-pid", "5", "--exclude-pid", "6")
        start = self.lines()[0]
        self.assertEqual(sorted(start["exclude_comms"]), ["dtw_runner", "foo"])
        self.assertEqual(sorted(start["exclude_pids"]), [5, 6])

    def test_a_complete_run_through_main(self):
        self.assertEqual(self.run_main("--interval", "3.0"), 0)
        recs = self.lines()
        self.assertEqual([r["type"] for r in recs], ["start", "sample", "sample", "end"])     # duration 4 s: cycles at 0 and 3

    def test_hw_flag_reads_vcgencmd_through_the_injected_runner(self):
        outputs = {"measure_clock": "frequency(48)=1400000000\n", "get_throttled": "throttled=0x0\n"}
        seen = []

        def run(path, args):
            seen.append((path, list(args)))
            return outputs[args[0]]

        self.run_main("--hw", env=self.env(run=run))
        recs = self.lines()
        self.assertTrue(recs[0]["hw"])
        self.assertTrue(recs[0]["vcgencmd_found"])
        self.assertEqual(recs[1]["hw"], {"arm_clock_hz": 1400000000, "arm_clock_err": None, "throttled_hex": "0x0", "throttled_err": None})
        self.assertEqual(seen[0], ("/usr/bin/vcgencmd", ["measure_clock", "arm"]))

    def test_hw_flag_without_the_binary_fails_soft_with_a_reason(self):
        self.assertEqual(self.run_main("--hw", env=self.env(vcgencmd_path=None)), 0)
        recs = self.lines()
        self.assertFalse(recs[0]["vcgencmd_found"])
        self.assertEqual(recs[1]["hw"]["arm_clock_err"], "not_found")
        self.assertIsNotNone(recs[1]["temp_c"])

    def test_hw_is_not_asked_for_unless_the_flag_is_given(self):
        def run(path, args):
            raise AssertionError("vcgencmd must not be run without --hw")

        self.run_main(env=self.env(run=run))
        self.assertNotIn("hw", self.lines()[1])


class CommandLineTests(Base):
    def run_cli(self, argv, env=None):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            try:
                code = L.main(argv, env=env)
            except SystemExit as exc:
                code = exc.code
        return code, err.getvalue()

    def good_env(self):
        return L.Env(clock=self.clock, sleep=self.clock.advance, sysinfo=P.SysInfo(100, 4096), self_pid=SELF_PID,
                     vcgencmd_path=None, run_vcgencmd=lambda p, a: "", sync=lambda h: None)

    def base(self):
        return ["--out", str(self.out), "--proc-root", str(self.tree.proc), "--sys-root", str(self.tree.sys), "--duration", "1"]

    def test_the_output_file_is_never_overwritten(self):
        self.out.write_text("precious\n")
        code, err = self.run_cli(self.base(), env=self.good_env())
        self.assertEqual(code, 2)
        self.assertEqual(self.out.read_text(), "precious\n")
        self.assertIn("exists", err)

    def test_a_missing_output_directory_is_an_error_not_a_traceback(self):
        argv = self.base()
        argv[1] = str(self.dir / "no_such_dir" / "x.jsonl")
        code, err = self.run_cli(argv, env=self.good_env())
        self.assertEqual(code, 2)
        self.assertNotIn("Traceback", err)

    def test_bad_numbers_are_rejected_by_the_parser(self):
        for bad in (["--interval", "0"], ["--interval", "-1"], ["--interval", "nan"], ["--duration", "0"], ["--top-n", "0"],
                    ["--top-n", "21"], ["--t-active", "-1"], ["--hw-every", "0"], ["--exclude-pid", "x"]):
            code, _ = self.run_cli(self.base() + bad, env=self.good_env())
            self.assertEqual(code, 2, bad)
            self.assertFalse(self.out.exists(), bad)

    def test_out_is_required_unless_selftest(self):
        code, err = self.run_cli(["--duration", "1"], env=self.good_env())
        self.assertEqual(code, 2)
        self.assertIn("--out", err)

    def test_a_real_run_is_refused_off_linux(self):
        with mock.patch.object(L, "_is_linux", return_value=False):
            code, err = self.run_cli(self.base())
        self.assertEqual(code, 2)
        self.assertIn("Linux", err)
        self.assertFalse(self.out.exists())

    def test_no_signal_handlers_are_installed_when_an_env_is_injected(self):
        with mock.patch.object(L.signal, "signal") as sig:
            self.run_cli(self.base(), env=self.good_env())
        sig.assert_not_called()

    def test_the_program_name_is_set_only_in_a_real_run(self):
        with mock.patch.object(L, "set_process_name") as named:
            self.run_cli(self.base(), env=self.good_env())
        named.assert_not_called()


class ProcessNameTests(unittest.TestCase):
    def test_prctl_set_name_is_called_with_the_name_as_bytes(self):
        calls = []

        def prctl(option, name):
            calls.append((option, name))
            return 0

        self.assertTrue(L.set_process_name("dtw_logger", prctl=prctl))
        self.assertEqual(calls, [(15, b"dtw_logger")])

    def test_a_long_name_is_cut_to_15_bytes(self):
        calls = []
        L.set_process_name("a" * 40, prctl=lambda o, n: calls.append(n) or 0)
        self.assertEqual(calls, [b"a" * 15])

    def test_failure_is_silent_and_reported_as_false(self):
        self.assertFalse(L.set_process_name("x", prctl=lambda o, n: -1))

        def boom(o, n):
            raise OSError("no prctl here")

        self.assertFalse(L.set_process_name("x", prctl=boom))

    def test_off_linux_it_does_nothing_and_returns_false(self):
        with mock.patch.object(L, "_is_linux", return_value=False):
            self.assertFalse(L.set_process_name("dtw_test_probe"))


class SelftestTests(unittest.TestCase):
    def run_selftest(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = L.main(["--selftest"])
        return code, out.getvalue()

    def test_selftest_passes_and_says_so(self):
        code, text = self.run_selftest()
        self.assertEqual(code, 0, text)
        self.assertIn("selftest: OK", text)

    def test_selftest_only_reads_its_own_temporary_tree(self):
        seen = []
        real = P.default_read_bytes

        def recording(path):
            seen.append(path)
            return real(path)

        with mock.patch.object(P, "default_read_bytes", recording):
            code, _ = self.run_selftest()
        self.assertEqual(code, 0)
        self.assertGreater(len(seen), 5)
        temp = Path(tempfile.gettempdir()).resolve()
        for path in seen:
            self.assertTrue(Path(path).resolve().is_relative_to(temp), path)

    def test_selftest_ignores_proc_root_and_can_fail(self):
        with mock.patch.object(P, "parse_cpu_stat", return_value=None):
            code, text = self.run_selftest()
        self.assertEqual(code, 1)
        self.assertIn("selftest: FAILED", text)

    def test_selftest_needs_no_out_argument_and_writes_no_file_in_the_working_directory(self):
        before = set(Path.cwd().iterdir())
        self.run_selftest()
        self.assertEqual(set(Path.cwd().iterdir()), before)


if __name__ == "__main__":
    unittest.main()
