"""pi/proc_sampler.py: per-process and per-core load sampling (the design is notes/PI_PROC_SAMPLER_DESIGN_2026-11-10.md).

Everything runs against fake /proc and /sys trees under a temp directory (tests/proc_fakes.py), a fake clock and a fake
vcgencmd reader. Nothing here opens the real /proc, so the tests run on Windows. Nothing in this file says anything
about the Raspberry Pi's real behaviour: that is UNVERIFIED-ON-PI until smoke-test output comes back.
"""
from __future__ import annotations

import ast
import importlib.util
import json
import random
import re
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tests.helpers import fixture_text  # noqa: E402
from tests.proc_fakes import DECOY_MARKER, PF_KTHREAD, FakeClock, FakeProcTree  # noqa: E402
from twin import pi_protocol as pp  # noqa: E402

SCRIPT = ROOT / "pi" / "proc_sampler.py"
_spec = importlib.util.spec_from_file_location("proc_sampler_under_test", SCRIPT)
M = importlib.util.module_from_spec(_spec)
sys.modules["proc_sampler_under_test"] = M
_spec.loader.exec_module(M)

SELF_PID = 4242
NCORES = 4
CLK = 100


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.tree = FakeProcTree(Path(self.tmp.name), ncores=NCORES)
        self.tree.self_entry(SELF_PID)
        self.clock = FakeClock()
        self.sysinfo = M.SysInfo(clk_tck=CLK, page_size=4096)

    def fs(self, **kw):
        return M.Fs(str(self.tree.proc), str(self.tree.sys), **kw)

    def sampler(self, fs=None, **kw):
        return M.Sampler(fs or self.fs(), self.sysinfo, self.clock, self_pid=kw.pop("self_pid", SELF_PID), **kw)

    def two_cycles(self, sampler, step, dt=3.0):
        """First sample (baseline), then `step()` changes the tree, the clock advances `dt`, second sample."""
        first = sampler.sample()
        step()
        self.clock.advance(dt)
        return first, sampler.sample()

    def standard_step(self):
        """4 cores x 3.0 s x 100 ticks = 1200 ticks of capacity; 300 of them busy."""
        self.tree.tick_cpu(busy=[100, 50, 100, 50], total=300)


def pct(ticks, dt=3.0, cores=NCORES, clk=CLK):
    return 100.0 * ticks / (clk * dt * cores)


# ---------------------------------------------------------------------------
# Pure parsers
# ---------------------------------------------------------------------------
class NameTests(unittest.TestCase):
    def test_sanitise_keeps_the_allowed_set_and_replaces_the_rest(self):
        self.assertEqual(M.sanitize_name("a.b_c+d:e-F9"), "a.b_c+d:e-F9")
        self.assertEqual(M.sanitize_name("kworker/u8:2"), "kworker_u8:2")
        self.assertEqual(M.sanitize_name("a b)c(d"), "a_b_c_d")
        self.assertEqual(M.sanitize_name("tab\tnl\n"), "tab_nl_")

    def test_sanitise_truncates_to_15_and_never_returns_empty(self):
        self.assertEqual(M.sanitize_name("abcdefghijklmnopqrstuvw"), "abcdefghijklmno")
        self.assertEqual(M.sanitize_name(""), "_")

    def test_sanitise_replaces_non_ascii_even_if_it_looks_like_a_letter_or_digit(self):
        self.assertEqual(M.sanitize_name("caf\u00e9\u0663"), "caf__")


class StatLineTests(unittest.TestCase):
    def line(self, comm, **kw):
        from tests.proc_fakes import stat_text
        return stat_text(77, comm, **kw).encode("utf-8")

    def test_comm_with_spaces_and_closing_parenthesis_is_parsed_from_the_last_paren(self):
        got = M.parse_stat_line(self.line("a b) (c d)", state="R", ppid=5, utime=11, stime=7, cutime=3, cstime=2,
                                          starttime=123, rss_pages=88, flags=0x40))
        self.assertIsNotNone(got)
        self.assertEqual((got.pid, got.state, got.ppid, got.flags), (77, "R", 5, 0x40))
        self.assertEqual((got.utime, got.stime, got.cutime, got.cstime, got.starttime, got.rss_pages), (11, 7, 3, 2, 123, 88))
        self.assertEqual(got.name, "a_b___c_d_")

    def test_comm_with_a_newline_inside_is_still_parsed(self):
        got = M.parse_stat_line(self.line("x\ny)z", utime=4))
        self.assertIsNotNone(got)
        self.assertEqual(got.utime, 4)
        self.assertEqual(got.name, "x_y_z")

    def test_unbalanced_open_paren_in_comm_like_a_truncated_real_name(self):
        got = M.parse_stat_line(self.line("init-systemd(Ub", utime=9))
        self.assertEqual((got.name, got.utime), ("init-systemd_Ub", 9))

    def test_non_utf8_bytes_in_comm_do_not_break_parsing(self):
        raw = b"77 (ab\xff\xfecd) " + self.line("zz").split(b") ", 1)[1]
        got = M.parse_stat_line(raw)
        self.assertIsNotNone(got)
        self.assertTrue(re.fullmatch(r"[A-Za-z0-9._+:-]+", got.name))

    def test_garbage_and_short_lines_give_none(self):
        for raw in (b"", b"77", b"77 (x)", b"77 (x) S 1 2", b"not a stat line at all", b"77 x) S"):
            self.assertIsNone(M.parse_stat_line(raw), raw)

    def test_non_numeric_fields_give_none(self):
        text = self.line("x").decode().split(" ")
        text[13] = "abc"  # utime
        self.assertIsNone(M.parse_stat_line(" ".join(text).encode()))

    def test_pid_in_the_text_must_match_the_directory_name(self):
        self.assertIsNotNone(M.parse_stat_line(self.line("x"), expected_pid=77))
        self.assertIsNone(M.parse_stat_line(self.line("x"), expected_pid=78))

    def test_statm_resident_is_field_two(self):
        self.assertEqual(M.parse_statm_resident(b"100 25 3 1 0 20 0\n"), 25)
        self.assertEqual(M.parse_statm_resident(b"0 0 0 0 0 0 0\n"), 0)
        self.assertIsNone(M.parse_statm_resident(b"100\n"))
        self.assertIsNone(M.parse_statm_resident(b"1 x 3 4 5 6 7\n"))
        self.assertIsNone(M.parse_statm_resident(b""))


class SystemFileParserTests(unittest.TestCase):
    def test_overall_busy_percent_equals_the_senders_on_the_real_pi_captures(self):
        a_text, b_text = fixture_text("proc_stat_1.txt"), fixture_text("proc_stat_2.txt")
        a, b = M.parse_cpu_stat(a_text), M.parse_cpu_stat(b_text)
        expected = pp.cpu_percent(pp.parse_proc_stat(a_text), pp.parse_proc_stat(b_text))
        self.assertIsNotNone(expected)
        self.assertEqual(M.busy_percent(a.all, b.all), expected)

    def test_overall_busy_percent_equals_the_senders_on_crafted_edge_cases(self):
        cases = [
            ("cpu 10 0 5 80 5 0 0 0 7 7\n", "cpu 20 1 9 120 9 1 1 2 7 7\n"),   # guest columns ignored, steal counted busy
            ("cpu 10 0 5 80 5 0 0 0\n", "cpu 10 0 5 80 5 0 0 0\n"),            # nothing moved: None
            ("cpu 10 0 5 80 5 0 0 0\n", "cpu 5 0 5 80 5 0 0 0\n"),             # counters went backwards: None
            ("cpu 10 0 5 80 5 0 0 0\n", "cpu 10 0 5 85 5 0 0 0\n"),            # all idle: 0.0
            ("cpu 10 0 5 80 5 0 0 0\n", "cpu 11 0 5 80 5 0 0 0\n"),            # all busy: 100.0
            ("cpu 10 0 5 80 5 0 0 0\n", "cpu 10 0 5 80 9 0 0 0\n"),            # iowait counts as idle
        ]
        for a_text, b_text in cases:
            a, b = M.parse_cpu_stat(a_text), M.parse_cpu_stat(b_text)
            self.assertEqual(M.busy_percent(a.all, b.all), pp.cpu_percent(pp.parse_proc_stat(a_text), pp.parse_proc_stat(b_text)),
                             (a_text, b_text))

    def test_per_core_lines_use_the_same_busy_definition(self):
        a = M.parse_cpu_stat("cpu 20 0 10 160 10 0 0 0\ncpu0 10 0 5 80 5 0 0 0\ncpu1 10 0 5 80 5 0 0 0\n")
        b = M.parse_cpu_stat("cpu 60 0 30 200 10 0 0 0\ncpu0 40 0 15 100 5 0 0 0\ncpu1 20 0 15 100 5 0 0 0\n")
        self.assertEqual(sorted(a.cores), [0, 1])
        self.assertEqual(M.busy_percent(a.cores[0], b.cores[0]), 66.67)   # core 0: busy 40 of 60 ticks
        self.assertEqual(M.busy_percent(a.cores[1], b.cores[1]), 50.0)    # core 1: busy 20 of 40 ticks

    def test_missing_or_malformed_aggregate_gives_none(self):
        self.assertIsNone(M.parse_cpu_stat(""))
        self.assertIsNone(M.parse_cpu_stat("intr 1 2 3\n"))
        self.assertIsNone(M.parse_cpu_stat("cpu 1 2 3\n"))
        self.assertIsNone(M.parse_cpu_stat("cpu 1 2 x 4 5 6 7 8\n"))

    def test_meminfo_percent_equals_the_senders_on_the_real_pi_capture(self):
        text = fixture_text("meminfo.txt")
        parsed = M.parse_meminfo(text)
        self.assertIsNotNone(parsed)
        self.assertEqual(M.mem_used_percent(*parsed), pp.parse_meminfo_used_percent(text))

    def test_meminfo_rejects_what_the_sender_rejects(self):
        for text in ("MemTotal: 100 kB\n", "MemAvailable: 50 kB\n", "MemTotal: 0 kB\nMemAvailable: 0 kB\n",
                     "MemTotal: 100 kB\nMemAvailable: 200 kB\n", "MemTotal: x kB\nMemAvailable: 5 kB\n", ""):
            self.assertIsNone(M.parse_meminfo(text), text)
            self.assertIsNone(pp.parse_meminfo_used_percent(text), text)

    def test_loadavg_takes_three_numbers(self):
        self.assertEqual(M.parse_loadavg("0.52 0.40 0.31 2/180 4321\n"), [0.52, 0.40, 0.31])
        for bad in ("", "0.1 0.2\n", "a b c 1/1 1\n", "nan 0.1 0.1 1/1 1\n", "-1 0 0 1/1 1\n"):
            self.assertIsNone(M.parse_loadavg(bad), bad)

    def test_thermal_follows_the_senders_rules_and_names_the_reason(self):
        self.assertEqual(M.parse_thermal("cpu-thermal\n", "45123\n"), (45.123, None))
        self.assertEqual(M.parse_thermal("cpu-thermal\n", "45123\n")[0],
                         pp.parse_thermal_temp_c("cpu-thermal\n", "45123\n"))
        self.assertEqual(M.parse_thermal("gpu-thermal\n", "45123\n"), (None, "type_mismatch"))
        self.assertEqual(M.parse_thermal("cpu-thermal\n", "hot\n"), (None, "unparsable"))
        self.assertEqual(M.parse_thermal("cpu-thermal\n", "200000\n"), (None, "not_credible"))
        self.assertEqual(M.parse_thermal("cpu-thermal\n", "-60000\n"), (None, "not_credible"))

    def test_frequency_follows_the_senders_rules_and_names_the_reason(self):
        self.assertEqual(M.parse_freq_khz("1400000\n"), (1400000, None))
        self.assertEqual(M.parse_freq_khz("0\n"), (None, "not_credible"))
        self.assertEqual(M.parse_freq_khz("99999999\n"), (None, "not_credible"))
        self.assertEqual(M.parse_freq_khz("fast\n"), (None, "unparsable"))

    def test_utc_string(self):
        ms = 1_794_281_214_772
        want = datetime.fromtimestamp(ms / 1000.0, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.") + "772Z"
        self.assertEqual(M.utc_string(ms), want)
        self.assertEqual(M.utc_string(5), "1970-01-01T00:00:00.005Z")


class SysInfoTests(unittest.TestCase):
    def test_read_sysinfo_uses_the_two_sysconf_names(self):
        seen = []

        def fake(name):
            seen.append(name)
            return {"SC_CLK_TCK": 100, "SC_PAGE_SIZE": 4096}[name]

        self.assertEqual(M.read_sysinfo(fake), M.SysInfo(100, 4096))
        self.assertEqual(sorted(seen), ["SC_CLK_TCK", "SC_PAGE_SIZE"])

    def test_read_sysinfo_fails_with_a_clear_error_when_sysconf_cannot_answer(self):
        def broken(name):
            raise ValueError(name)

        with self.assertRaises(M.SysInfoError):
            M.read_sysinfo(broken)

        def zero(name):
            return 0

        with self.assertRaises(M.SysInfoError):
            M.read_sysinfo(zero)


# ---------------------------------------------------------------------------
# The only door to the filesystem
# ---------------------------------------------------------------------------
class FsGuardTests(Base):
    def test_only_the_listed_files_can_be_read(self):
        self.tree.proc_entry(100, "x", rss_pages=3)
        fs = self.fs()
        for ok in ("stat", "meminfo", "loadavg", "self/stat", "100/stat", "100/statm"):
            self.assertIsInstance(fs.read_proc(ok), bytes, ok)
        self.assertIsInstance(fs.read_sys("class/thermal/thermal_zone0/temp"), bytes)
        self.assertIsInstance(fs.read_sys("devices/system/cpu/cpu0/cpufreq/scaling_cur_freq"), bytes)
        for bad in ("100/cmdline", "100/environ", "100/exe", "100/cwd", "100/maps", "100/fd", "100/fd/0", "100/status",
                    "100/smaps", "100/task/100/stat", "100/root", "self/environ", "../etc/passwd", "100/../stat",
                    "/etc/passwd", "stat/", "stat\n", "statx", "100/statm/x", "", "net/dev", "100/stat\0"):
            with self.assertRaises(M.ForbiddenPath, msg=bad):
                self.fs().read_proc(bad)
        for bad in ("class/net/eth0/address", "class/thermal/thermal_zone1/temp", "devices/system/cpu/cpu1/cpufreq/scaling_cur_freq",
                    "devices/system/cpu/cpu0/cpufreq/cpuinfo_cur_freq", "../proc/stat", ""):
            with self.assertRaises(M.ForbiddenPath, msg=bad):
                self.fs().read_sys(bad)

    def test_the_guard_runs_before_any_io(self):
        calls = []
        fs = M.Fs(str(self.tree.proc), str(self.tree.sys), read_bytes=lambda p: calls.append(p) or b"")
        with self.assertRaises(M.ForbiddenPath):
            fs.read_proc("100/cmdline")
        self.assertEqual(calls, [])

    def test_list_pids_returns_only_ascii_digit_names_in_order(self):
        names = ["10", "9", "self", "stat", "007", "\u0663", "1a", "net"]
        fs = M.Fs(str(self.tree.proc), str(self.tree.sys), listdir=lambda p: names)
        self.assertEqual(fs.list_pids(), [7, 9, 10])


# ---------------------------------------------------------------------------
# One cycle
# ---------------------------------------------------------------------------
class FirstCycleTests(Base):
    def test_first_line_is_a_warmup_with_no_rates_but_with_levels_and_counts(self):
        self.tree.proc_entry(100, "alpha", state="R", rss_pages=25600, utime=500)
        self.tree.kthread(3, "kworker/0:1")
        rec = self.sampler().sample()
        self.assertTrue(rec["warmup"])
        self.assertEqual(rec["schema_version"], 1)
        self.assertEqual(rec["type"], "sample")
        self.assertEqual(rec["seq"], 0)
        for key in ("cpu_pct", "dt_s", "d_total_ticks", "kernel_threads_cpu_pct", "unattributed_cpu_pct"):
            self.assertIsNone(rec[key], key)
        self.assertEqual(rec["cores_pct"], {"0": None, "1": None, "2": None, "3": None})
        self.assertEqual(rec["top"], [])
        self.assertIsNone(rec["self"]["cpu_pct"])
        self.assertEqual(rec["mem_pct"], 50.0)
        self.assertEqual((rec["mem_total_kib"], rec["mem_avail_kib"]), (1_024_000, 512_000))
        self.assertEqual(rec["temp_c"], 45.0)
        self.assertEqual(rec["freq_khz_reported"], 600000)
        self.assertEqual(rec["loadavg"], [0.52, 0.40, 0.31])
        self.assertEqual((rec["n_cores"], rec["clk_tck"]), (NCORES, CLK))
        self.assertEqual(rec["procs"]["n_total"], 1)
        self.assertEqual(rec["procs"]["n_kthreads"], 1)
        self.assertEqual(rec["procs"]["n_state_R"], 1)
        self.assertIsNone(rec["procs"]["n_active"])
        self.assertEqual(rec["other"]["n"], 1)
        self.assertIsNone(rec["other"]["cpu_pct"])

    def test_seq_counts_up_and_the_line_is_json_without_nan(self):
        s = self.sampler()
        recs = []
        for _ in range(3):
            recs.append(s.sample())
            self.clock.advance(3.0)
        self.assertEqual([r["seq"] for r in recs], [0, 1, 2])
        for r in recs:
            json.dumps(r, allow_nan=False)

    def test_time_fields_come_from_the_clock_right_after_the_proc_stat_read(self):
        rec = self.sampler().sample()
        self.assertEqual(rec["t_epoch_ms"], 1_794_281_214_000)
        self.assertEqual(rec["t_mono_ns"], 1_000_000_000_000)
        self.assertEqual(rec["t_utc"], M.utc_string(1_794_281_214_000))
        self.assertTrue(re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z", rec["t_utc"]))


class RateTests(Base):
    def test_overall_cpu_and_memory_are_the_senders_definition(self):
        before = (self.tree.proc / "stat").read_text()
        _, rec = self.two_cycles(self.sampler(), self.standard_step)
        after = (self.tree.proc / "stat").read_text()
        self.assertEqual(rec["cpu_pct"], pp.cpu_percent(pp.parse_proc_stat(before), pp.parse_proc_stat(after)))
        self.assertEqual(rec["cpu_pct"], 25.0)
        self.assertEqual(rec["mem_pct"], pp.parse_meminfo_used_percent((self.tree.proc / "meminfo").read_text()))

    def test_irq_softirq_and_steal_count_as_busy_and_iowait_as_idle(self):
        def step():
            self.tree.tick_cpu(busy=[0, 0, 0, 0], total=300, iowait=100, irq=10, softirq=20, steal=30)
        _, rec = self.two_cycles(self.sampler(), step)
        self.assertEqual(rec["cpu_pct"], 20.0)  # (10+20+30) of 300 per core

    def test_per_core_busy(self):
        _, rec = self.two_cycles(self.sampler(), self.standard_step)
        self.assertEqual(rec["cores_pct"], {"0": 33.33, "1": 16.67, "2": 33.33, "3": 16.67})

    def test_per_process_share_is_a_percent_of_the_whole_machine(self):
        self.tree.proc_entry(100, "alpha", utime=1000, stime=500)
        _, rec = self.two_cycles(self.sampler(), lambda: (self.standard_step(), self.tree.bump(100, utime=100, stime=50)))
        entry = rec["top"][0]
        self.assertEqual((entry["pid"], entry["name"]), (100, "alpha"))
        self.assertEqual(entry["cpu_pct"], 12.5)   # 150 ticks / (100 x 3.0 s x 4 cores)
        self.assertEqual(entry["state"], "S")

    def test_the_measured_window_is_used_not_the_nominal_three_seconds(self):
        self.tree.proc_entry(100, "alpha")
        _, rec = self.two_cycles(self.sampler(), lambda: (self.tree.tick_cpu([0] * 4, total=350), self.tree.bump(100, utime=150)), dt=3.5)
        self.assertEqual(rec["dt_s"], 3.5)
        self.assertEqual(rec["top"][0]["cpu_pct"], round(pct(150, dt=3.5), 2))   # 10.71, not 12.5

    def test_raw_inputs_for_recomputing_the_tick_ratio_are_on_the_line(self):
        _, rec = self.two_cycles(self.sampler(), self.standard_step)
        self.assertEqual(rec["d_total_ticks"], 1200)
        self.assertEqual((rec["n_cores"], rec["clk_tck"], rec["dt_s"]), (4, 100, 3.0))

    def test_a_process_that_appears_between_two_cycles_counts_its_full_ticks(self):
        s = self.sampler()
        self.two_cycles(s, lambda: None)
        self.tree.proc_entry(200, "newcomer", utime=60, stime=0, starttime=3000)
        self.standard_step()
        self.clock.advance(3.0)
        rec = s.sample()
        self.assertEqual(rec["top"][0]["name"], "newcomer")
        self.assertEqual(rec["top"][0]["cpu_pct"], 5.0)

    def test_pid_reuse_is_a_new_process_and_not_a_negative_delta(self):
        self.tree.proc_entry(50, "old", utime=100000, stime=0, starttime=1000)
        s = self.sampler()
        s.sample()
        self.tree.proc_entry(50, "reborn", utime=30, stime=0, starttime=2000)   # same pid, later start, small counters
        self.standard_step()
        self.clock.advance(3.0)
        rec = s.sample()
        self.assertEqual(rec["skipped"]["implausible"], 0)
        entry = [e for e in rec["top"] if e["pid"] == 50][0]
        self.assertEqual((entry["name"], entry["cpu_pct"]), ("reborn", 2.5))

    def test_same_pid_and_start_time_keeps_its_baseline(self):
        self.tree.proc_entry(50, "steady", utime=100000, starttime=1000)
        _, rec = self.two_cycles(self.sampler(), lambda: (self.standard_step(), self.tree.bump(50, utime=60)))
        self.assertEqual(rec["top"][0]["cpu_pct"], 5.0)

    def test_an_implausible_jump_is_left_out_and_counted(self):
        s = self.sampler()
        s.sample()
        self.tree.proc_entry(300, "huge", utime=10 ** 7, starttime=4000)   # far more than 4 cores can do in 3 s
        self.tree.proc_entry(301, "ok", utime=60, starttime=4001)
        self.standard_step()
        self.clock.advance(3.0)
        rec = s.sample()
        self.assertEqual(rec["skipped"]["implausible"], 1)
        self.assertEqual([e["name"] for e in rec["top"]], ["ok"])

    def test_a_counter_that_goes_backwards_is_implausible(self):
        self.tree.proc_entry(60, "back", utime=5000, starttime=1000)
        _, rec = self.two_cycles(self.sampler(), lambda: (self.standard_step(), self.tree.proc_entry(60, "back", utime=100, starttime=1000)))
        self.assertEqual(rec["skipped"]["implausible"], 1)
        self.assertEqual(rec["top"], [])


class WindowTests(Base):
    def test_a_zero_length_window_gives_no_rates_and_says_why(self):
        s = self.sampler()
        s.sample()
        self.standard_step()
        rec = s.sample()          # the clock did not move
        self.assertFalse(rec["warmup"])
        self.assertEqual(rec["errors"]["window"], "bad_window")
        self.assertEqual(rec["dt_s"], 0.0)
        for key in ("cpu_pct", "d_total_ticks", "unattributed_cpu_pct", "kernel_threads_cpu_pct"):
            self.assertIsNone(rec[key], key)
        self.assertEqual(rec["top"], [])

    def test_a_backwards_monotonic_clock_is_a_bad_window_too(self):
        s = self.sampler()
        s.sample()
        self.standard_step()
        self.clock.jump_mono(-1.0)
        rec = s.sample()
        self.assertEqual(rec["errors"]["window"], "bad_window")
        self.assertLess(rec["dt_s"], 0)
        self.assertIsNone(rec["cpu_pct"])

    def test_a_window_under_one_millisecond_is_bad_like_the_senders(self):
        s = self.sampler()
        s.sample()
        self.standard_step()
        self.clock.advance(0.0005)
        self.assertEqual(s.sample()["errors"]["window"], "bad_window")

    def test_sampling_recovers_on_the_next_cycle_and_uses_the_bad_cycle_as_baseline(self):
        s = self.sampler()
        s.sample()
        self.standard_step()
        s.sample()                                   # bad window, but it becomes the baseline
        self.standard_step()
        self.clock.advance(3.0)
        rec = s.sample()
        self.assertEqual(rec["cpu_pct"], 25.0)
        self.assertEqual(rec["dt_s"], 3.0)
        self.assertNotIn("window", rec.get("errors", {}))


class KernelThreadTests(Base):
    def populate(self):
        self.tree.kthread(2, "kthreadd", ppid=0)
        self.tree.kthread(3, "kworker/0:1", ppid=2, stime=1000)
        self.tree.kthread(4, "ksoftirqd/0", ppid=2, stime=10)
        self.tree.proc_entry(100, "alpha", utime=0)

    def test_flagged_threads_are_separated_counted_and_summed(self):
        self.populate()
        _, rec = self.two_cycles(self.sampler(), lambda: (self.standard_step(), self.tree.bump(3, stime=30), self.tree.bump(4, stime=6),
                                                          self.tree.bump(100, utime=60)))
        self.assertEqual(rec["procs"]["n_kthreads"], 3)
        self.assertEqual(rec["procs"]["n_total"], 1)
        self.assertEqual([e["name"] for e in rec["top"]], ["alpha"])
        self.assertEqual(rec["kernel_threads_cpu_pct"], round(pct(36), 2))
        self.assertEqual(rec["other"]["n"], 0)

    def test_n_ppid2_counts_every_child_of_pid_2_flagged_or_not(self):
        self.populate()
        self.tree.proc_entry(500, "imposter", ppid=2, flags=0)   # parent is pid 2 but the flag is not set
        rec = self.sampler().sample()
        self.assertEqual(rec["procs"]["n_ppid2"], 3)
        self.assertEqual(rec["procs"]["n_kthreads"], 3)           # pid 2 itself + two flagged children
        self.assertEqual(rec["procs"]["n_total"], 2)              # alpha and the imposter

    def test_the_flag_bit_is_pf_kthread(self):
        self.assertEqual(M.PF_KTHREAD, 0x00200000)
        self.assertEqual(PF_KTHREAD, 0x00200000)
        self.tree.proc_entry(7, "other_flags", flags=0xFFFFFFFF & ~0x00200000)
        rec = self.sampler().sample()
        self.assertEqual((rec["procs"]["n_kthreads"], rec["procs"]["n_total"]), (0, 1))


class ZombieTests(Base):
    def test_a_zombie_is_counted_has_no_memory_and_needs_no_statm(self):
        self.tree.proc_entry(70, "defunct", state="Z", utime=10, stime=5, rss_pages=999)
        (self.tree.proc / "70" / "statm").unlink()      # a zombie's statm may be unreadable: it must not matter
        rec = self.sampler().sample()
        self.assertEqual(rec["procs"]["n_zombie"], 1)
        self.assertEqual(rec["procs"]["n_total"], 1)
        self.assertEqual(rec["skipped"], {"gone": 0, "denied": 0, "unparsable": 0, "implausible": 0})

    def test_a_zombie_shows_zero_resident_memory(self):
        self.tree.proc_entry(70, "defunct", state="Z", rss_pages=999)
        s = self.sampler()
        s.sample()
        self.standard_step()
        self.clock.advance(3.0)
        rec = s.sample()
        self.assertEqual(rec["top"][0]["rss_pct"], 0.0)
        self.assertEqual(rec["top"][0]["state"], "Z")


class VanishingProcessTests(Base):
    def test_unreadable_processes_are_skipped_and_counted_by_reason(self):
        for pid in (61, 62, 63, 64, 65, 66, 67):
            self.tree.proc_entry(pid, "p%d" % pid, utime=10)
        (self.tree.proc / "66" / "stat").write_bytes(b"66 garbage")
        real = M.default_read_bytes

        def reader(path):
            p = path.replace("\\", "/")
            if p.endswith("/61/stat"):
                raise FileNotFoundError(2, "gone")
            if p.endswith("/62/stat"):
                raise ProcessLookupError(3, "no such process")
            if p.endswith("/63/stat"):
                raise PermissionError(13, "denied")
            if p.endswith("/64/statm"):
                raise FileNotFoundError(2, "vanished between the two reads")
            if p.endswith("/65/stat"):
                raise OSError(5, "I/O error")
            return real(path)

        def lister(path):
            return real_listdir(path) + ["999"]          # listed, but gone before it is read

        import os as _os
        real_listdir = _os.listdir
        rec = self.sampler(fs=self.fs(read_bytes=reader, listdir=lister)).sample()
        self.assertEqual(rec["skipped"], {"gone": 4, "denied": 1, "unparsable": 2, "implausible": 0})
        self.assertEqual(rec["procs"]["n_total"], 1)      # only pid 67 survived

    def test_a_vanished_process_does_not_break_the_next_cycle(self):
        self.tree.proc_entry(80, "short", utime=10)
        self.tree.proc_entry(81, "long", utime=10)
        s = self.sampler()
        s.sample()
        self.tree.drop(80)
        self.standard_step()
        self.tree.bump(81, utime=60)
        self.clock.advance(3.0)
        rec = s.sample()
        self.assertEqual([e["name"] for e in rec["top"]], ["long"])


class UnattributedTests(Base):
    def build(self):
        """300 busy ticks in 1200: alpha 150, beta 60, a kernel thread 30, the sampler 20 + 10 from children = 270."""
        self.tree.proc_entry(100, "alpha", utime=10, stime=10)
        self.tree.proc_entry(101, "beta", utime=10)
        self.tree.kthread(3, "kworker/0:1", stime=10)
        self.tree.self_entry(SELF_PID, utime=100, stime=100, cutime=5, cstime=5)

    def step(self):
        self.standard_step()
        self.tree.bump(100, utime=100, stime=50)
        self.tree.bump(101, utime=60)
        self.tree.bump(3, stime=30)
        self.tree.bump(SELF_PID, utime=15, stime=5, cutime=7, cstime=3)

    def test_unattributed_is_overall_minus_every_attributed_part(self):
        self.build()
        _, rec = self.two_cycles(self.sampler(), self.step)
        self.assertEqual(rec["cpu_pct"], 25.0)
        self.assertEqual(rec["kernel_threads_cpu_pct"], 2.5)
        self.assertEqual(rec["self"], {"cpu_pct": 1.67, "children_cpu_pct": 0.83})
        self.assertEqual(rec["unattributed_cpu_pct"], 2.5)     # (300 - 270) / 1200
        parts = sum(e["cpu_pct"] for e in rec["top"]) + rec["other"]["cpu_pct"] + rec["kernel_threads_cpu_pct"] \
            + rec["self"]["cpu_pct"] + rec["self"]["children_cpu_pct"] + rec["unattributed_cpu_pct"]
        self.assertAlmostEqual(parts, rec["cpu_pct"], delta=0.03)   # only the 2-decimal rounding of the parts differs

    def test_the_sampler_itself_is_never_in_the_list_or_the_counts(self):
        self.build()
        _, rec = self.two_cycles(self.sampler(), self.step)
        self.assertNotIn(SELF_PID, [e["pid"] for e in rec["top"]])
        self.assertEqual(rec["procs"]["n_total"], 2)
        self.assertEqual(rec["procs"]["n_state_R"], 0)   # the sampler is "R" while it reads, and is excluded

    def test_a_negative_unattributed_share_is_reported_not_clamped(self):
        self.tree.proc_entry(100, "alpha")
        def step():
            self.tree.tick_cpu(busy=[10, 0, 0, 0], total=300)           # 10 busy ticks in total ...
            self.tree.bump(100, utime=60)                                 # ... but a process claims 60
        _, rec = self.two_cycles(self.sampler(), step)
        self.assertLess(rec["unattributed_cpu_pct"], 0)
        self.assertEqual(rec["unattributed_cpu_pct"], round(100.0 * (10 - 60) / 1200, 2))

    def test_exited_children_show_up_as_unattributed(self):
        self.tree.proc_entry(100, "alpha")
        def step():
            self.standard_step()
            self.tree.bump(100, utime=100)       # only 100 of the 300 busy ticks belong to a live process
        _, rec = self.two_cycles(self.sampler(), step)
        self.assertEqual(rec["unattributed_cpu_pct"], round(100.0 * 200 / 1200, 2))

    def test_shares_never_add_up_to_more_than_the_machine_in_a_busy_tree(self):
        rng = random.Random(7)
        capacity = 1200
        for pid in range(100, 140):
            self.tree.proc_entry(pid, "w%d" % pid, utime=rng.randrange(0, 5000), starttime=2000 + pid)
        s = self.sampler()
        s.sample()
        weights = [rng.random() for _ in range(40)]
        scale = (capacity - 60) / sum(weights)
        ticks = [int(w * scale) for w in weights]
        self.tree.tick_cpu(busy=[300] * 4, total=300)                     # fully busy: 1200 of 1200
        for pid, t in zip(range(100, 140), ticks):
            self.tree.bump(pid, utime=t)
        self.tree.bump(SELF_PID, utime=40)
        self.clock.advance(3.0)
        rec = s.sample()
        total = sum(e["cpu_pct"] for e in rec["top"]) + rec["other"]["cpu_pct"] + rec["kernel_threads_cpu_pct"] \
            + rec["self"]["cpu_pct"] + rec["self"]["children_cpu_pct"]
        self.assertLessEqual(total, 100.0 + 2.0)
        self.assertEqual(rec["cpu_pct"], 100.0)


class TopListTests(Base):
    def add(self, tree, specs):
        for pid, name, ticks, rss in specs:
            tree.proc_entry(pid, name, utime=0, rss_pages=rss, starttime=1000 + pid)

    def run_cycle(self, tree_specs_order, ticks_by_pid, top_n=5):
        self.tree = FakeProcTree(Path(tempfile.mkdtemp(dir=self.tmp.name)), ncores=NCORES)
        self.tree.self_entry(SELF_PID)
        self.clock = FakeClock()
        for pid, name, rss in tree_specs_order:
            self.tree.proc_entry(pid, name, rss_pages=rss, starttime=1000 + pid)
        s = self.sampler(top_n=top_n)
        s.sample()
        self.tree.tick_cpu([0] * 4, total=300)
        for pid, t in ticks_by_pid.items():
            self.tree.bump(pid, utime=t)
        self.clock.advance(3.0)
        return s.sample()

    def test_ties_break_on_rss_then_name_then_pid_whatever_the_creation_order(self):
        specs = [(30, "aa", 100), (20, "aa", 100), (10, "bb", 100), (40, "cc", 500), (50, "dd", 100)]
        ticks = {pid: 60 for pid, _, _ in specs}
        orders = [specs, list(reversed(specs)), specs[2:] + specs[:2]]
        results = [[(e["pid"], e["name"]) for e in self.run_cycle(o, ticks)["top"]] for o in orders]
        self.assertEqual(results[0], [(40, "cc"), (20, "aa"), (30, "aa"), (10, "bb"), (50, "dd")])
        self.assertEqual(results[1], results[0])
        self.assertEqual(results[2], results[0])

    def test_the_order_does_not_depend_on_the_order_in_which_pids_are_scanned(self):
        class ReversedFs(M.Fs):
            def list_pids(inner):
                return list(reversed(M.Fs.list_pids(inner)))

        for pid in (20, 30, 25):
            self.tree.proc_entry(pid, "aa", rss_pages=100, starttime=1000 + pid)
        s = self.sampler(fs=ReversedFs(str(self.tree.proc), str(self.tree.sys)))
        s.sample()
        self.tree.tick_cpu([0] * 4, total=300)
        for pid in (20, 30, 25):
            self.tree.bump(pid, utime=60)
        self.clock.advance(3.0)
        self.assertEqual([e["pid"] for e in s.sample()["top"]], [20, 25, 30])

    def test_cpu_decides_before_rss(self):
        specs = [(10, "small", 1), (11, "big", 100000)]
        rec = self.run_cycle(specs, {10: 120, 11: 60})
        self.assertEqual([e["name"] for e in rec["top"]], ["small", "big"])

    def test_the_rest_is_folded_into_one_other_entry_without_a_memory_sum(self):
        specs = [(100 + i, "p%d" % i, 10 * (i + 1)) for i in range(8)]
        ticks = {100 + i: 12 * (8 - i) for i in range(8)}
        rec = self.run_cycle(specs, ticks, top_n=3)
        self.assertEqual([e["name"] for e in rec["top"]], ["p0", "p1", "p2"])
        self.assertEqual(rec["other"]["n"], 5)
        self.assertEqual(rec["other"]["cpu_pct"], round(pct(12 * (5 + 4 + 3 + 2 + 1)), 2))
        self.assertEqual(set(rec["other"]), {"n", "cpu_pct"})     # no rss in the folded entry: summed RSS double counts shared pages

    def test_top_n_larger_than_the_process_count_is_fine(self):
        rec = self.run_cycle([(10, "only", 5)], {10: 30}, top_n=20)
        self.assertEqual(len(rec["top"]), 1)
        self.assertEqual(rec["other"], {"n": 0, "cpu_pct": 0.0})

    def test_rss_is_a_percent_of_memtotal_from_pages_and_the_injected_page_size(self):
        rec = self.run_cycle([(10, "holder", 25600)], {10: 3})
        self.assertEqual(rec["top"][0]["rss_pct"], 10.0)    # 25600 pages x 4096 B / (1,024,000 kB x 1024 B)


class CountTests(Base):
    def populate(self):
        self.tree.proc_entry(100, "alpha", state="R", starttime=1)
        self.tree.proc_entry(101, "beta", state="R", starttime=2)
        self.tree.proc_entry(102, "gamma", state="S", starttime=3)
        self.tree.proc_entry(103, "delta", state="R", starttime=4)
        self.tree.proc_entry(104, "worker", state="S", starttime=5)
        self.tree.proc_entry(105, "worker", state="S", starttime=6)
        self.tree.proc_entry(106, "dtw_runner", state="S", starttime=7)

    def step(self):
        self.standard_step()
        for pid, t in ((100, 150), (101, 60), (102, 3), (103, 2), (104, 30), (105, 30), (106, 60)):
            self.tree.bump(pid, utime=t)

    def test_the_candidate_definitions_of_the_number_of_apps(self):
        self.populate()
        _, rec = self.two_cycles(self.sampler(exclude_comms=["dtw_runner"]), self.step)
        p = rec["procs"]
        self.assertEqual(p["n_total"], 7)
        # active = at least 1.0 % of ONE core: gamma has 3 ticks / (100 x 3.0 s) = exactly 1.0 %, delta 2 ticks = 0.67 %
        self.assertEqual(p["n_active"], 5)                  # alpha beta gamma worker worker; delta too small; runner excluded
        self.assertEqual(p["n_distinct_names_active"], 4)   # alpha beta gamma worker
        self.assertEqual(p["n_state_R"], 3)
        self.assertEqual(p["n_zombie"], 0)
        self.assertEqual(rec["loadavg"], [0.52, 0.40, 0.31])

    def test_excluded_pids_and_a_different_threshold(self):
        self.populate()
        _, rec = self.two_cycles(self.sampler(exclude_pids=[100], t_active=10.0), self.step)
        # 10 % of one core = 30 ticks in 3 s: beta, worker, worker, dtw_runner qualify; alpha is excluded by pid
        self.assertEqual(rec["procs"]["n_active"], 4)
        self.assertEqual(rec["procs"]["n_distinct_names_active"], 3)

    def test_excluded_processes_are_still_listed_in_top_and_other(self):
        self.populate()
        _, rec = self.two_cycles(self.sampler(exclude_comms=["dtw_runner"], top_n=20), self.step)
        self.assertIn("dtw_runner", [e["name"] for e in rec["top"]])


# ---------------------------------------------------------------------------
# Fail-soft readings
# ---------------------------------------------------------------------------
class FailSoftTests(Base):
    def test_temperature_failures_are_null_with_a_reason_and_do_not_stop_the_rest(self):
        temp_file = self.tree.sys / "class" / "thermal" / "thermal_zone0" / "temp"
        cases = [("missing", lambda: self.tree.remove_sys_file("class/thermal/thermal_zone0/temp"), "read_failed"),
                 ("wrong zone", lambda: self.tree.write_sys(ztype="gpu-thermal"), "type_mismatch"),
                 ("garbage", lambda: temp_file.write_text("warm"), "unparsable"),
                 ("absurd", lambda: self.tree.write_sys(temp_milli=300000), "not_credible")]
        for label, change, reason in cases:
            with self.subTest(label):
                self.tree.write_sys()
                change()
                rec = self.sampler().sample()
                self.assertIsNone(rec["temp_c"])
                self.assertEqual(rec["errors"]["temp"], reason)
                self.assertEqual(rec["freq_khz_reported"], 600000)
                self.assertEqual(rec["mem_pct"], 50.0)

    def test_frequency_failures(self):
        self.tree.remove_sys_file("devices/system/cpu/cpu0/cpufreq/scaling_cur_freq")
        rec = self.sampler().sample()
        self.assertIsNone(rec["freq_khz_reported"])
        self.assertEqual(rec["errors"]["freq"], "read_failed")
        self.assertEqual(rec["temp_c"], 45.0)

    def test_meminfo_failure_nulls_memory_and_rss_but_not_the_rest(self):
        self.tree.proc_entry(100, "alpha", rss_pages=500)
        self.tree.remove_proc_file("meminfo")
        s = self.sampler()
        s.sample()
        self.standard_step()
        self.tree.bump(100, utime=60)
        self.clock.advance(3.0)
        rec = s.sample()
        self.assertIsNone(rec["mem_pct"])
        self.assertIsNone(rec["mem_total_kib"])
        self.assertEqual(rec["errors"]["meminfo"], "read_failed")
        self.assertIsNone(rec["top"][0]["rss_pct"])
        self.assertEqual(rec["top"][0]["cpu_pct"], 5.0)
        self.assertEqual(rec["cpu_pct"], 25.0)

    def test_loadavg_failure(self):
        self.tree.remove_proc_file("loadavg")
        rec = self.sampler().sample()
        self.assertIsNone(rec["loadavg"])
        self.assertEqual(rec["errors"]["loadavg"], "read_failed")

    def test_a_failed_proc_stat_read_nulls_cpu_and_the_next_cycle_is_a_warmup(self):
        s = self.sampler()
        s.sample()
        self.standard_step()
        saved = (self.tree.proc / "stat").read_bytes()
        self.tree.remove_proc_file("stat")
        self.clock.advance(3.0)
        failed = s.sample()
        self.assertEqual(failed["errors"]["stat"], "read_failed")
        self.assertIsNone(failed["cpu_pct"])
        self.assertIsNone(failed["n_cores"])
        self.assertEqual(failed["temp_c"], 45.0)
        (self.tree.proc / "stat").write_bytes(saved)
        self.clock.advance(3.0)
        after = s.sample()
        self.assertTrue(after["warmup"])
        self.assertIsNone(after["cpu_pct"])
        self.standard_step()
        self.clock.advance(3.0)
        self.assertEqual(s.sample()["cpu_pct"], 25.0)

    def test_an_unparsable_proc_stat_is_named(self):
        (self.tree.proc / "stat").write_text("cpu garbage\n")
        rec = self.sampler().sample()
        self.assertEqual(rec["errors"]["stat"], "unparsable")
        self.assertIsNone(rec["cpu_pct"])

    def test_a_missing_self_stat_nulls_only_the_self_share(self):
        self.tree.remove_proc_file("self/stat")
        s = self.sampler()
        s.sample()
        self.standard_step()
        self.clock.advance(3.0)
        rec = s.sample()
        self.assertIsNone(rec["self"]["cpu_pct"])
        self.assertEqual(rec["errors"]["self"], "read_failed")
        self.assertEqual(rec["cpu_pct"], 25.0)
        self.assertIsNone(rec["unattributed_cpu_pct"])      # cannot be computed honestly without the sampler's own share


class HardwareTests(Base):
    class FakeHw:
        def __init__(self, result=None, error=None):
            self.calls = 0
            self.result, self.error = result, error

        def read(self):
            self.calls += 1
            if self.error:
                raise self.error
            return dict(self.result)

    GOOD = {"arm_clock_hz": 1400000000, "arm_clock_err": None, "throttled_hex": "0x80000", "throttled_err": None}

    def test_hw_is_off_unless_a_reader_is_given(self):
        rec = self.sampler().sample()
        self.assertNotIn("hw", rec)

    def test_hw_is_taken_on_the_first_cycle_then_every_hw_every_seconds(self):
        hw = self.FakeHw(self.GOOD)
        s = self.sampler(hw=hw, hw_every_s=15.0)
        have = []
        for _ in range(11):
            have.append("hw" in s.sample())
            self.clock.advance(3.0)
        self.assertEqual([i for i, h in enumerate(have) if h], [0, 5, 10])
        self.assertEqual(hw.calls, 3)

    def test_hw_values_are_stored_as_given(self):
        rec = self.sampler(hw=self.FakeHw(self.GOOD)).sample()
        self.assertEqual(rec["hw"], self.GOOD)

    def test_a_reader_that_raises_fails_soft_and_sampling_goes_on(self):
        s = self.sampler(hw=self.FakeHw(error=RuntimeError("boom")))
        rec = s.sample()
        self.assertEqual(rec["hw"], {"arm_clock_hz": None, "arm_clock_err": "error", "throttled_hex": None, "throttled_err": "error"})
        self.assertEqual(rec["temp_c"], 45.0)

    def test_a_reader_reporting_failures_keeps_the_reasons(self):
        bad = {"arm_clock_hz": None, "arm_clock_err": "timeout", "throttled_hex": None, "throttled_err": "not_found"}
        self.assertEqual(self.sampler(hw=self.FakeHw(bad)).sample()["hw"], bad)

    def test_hw_is_taken_after_the_main_readings_are_stamped(self):
        order = []
        clock = self.clock
        orig_epoch = clock.epoch_ns

        def epoch():
            order.append("stamp")
            return orig_epoch()
        clock.epoch_ns = epoch

        class Hw:
            def read(self_inner):
                order.append("hw")
                return dict(HardwareTests.GOOD)
        self.sampler(hw=Hw()).sample()
        self.assertEqual(order, ["stamp", "hw"])


class VcgencmdReaderTests(unittest.TestCase):
    def reader(self, outputs, path="/usr/bin/vcgencmd"):
        calls = []

        def run(args):
            calls.append(list(args))
            out = outputs[args[0]]
            if isinstance(out, BaseException):
                raise out
            return out

        return M.VcgencmdReader(path, run), calls

    def test_the_two_fixed_commands_and_raw_values_with_no_decoding(self):
        r, calls = self.reader({"measure_clock": "frequency(48)=1400000000\n", "get_throttled": "throttled=0x80000\n"})
        self.assertEqual(r.read(), {"arm_clock_hz": 1400000000, "arm_clock_err": None, "throttled_hex": "0x80000", "throttled_err": None})
        self.assertEqual(calls, [["measure_clock", "arm"], ["get_throttled"]])

    def test_every_failure_is_null_with_a_reason_code(self):
        import subprocess
        cases = [(FileNotFoundError(), "not_found"), (subprocess.TimeoutExpired("vcgencmd", 3), "timeout"),
                 (subprocess.CalledProcessError(1, "vcgencmd"), "exit_nonzero"), (PermissionError(), "denied"),
                 (RuntimeError("x"), "error")]
        for exc, code in cases:
            r, _ = self.reader({"measure_clock": exc, "get_throttled": exc})
            got = r.read()
            self.assertEqual(got, {"arm_clock_hz": None, "arm_clock_err": code, "throttled_hex": None, "throttled_err": code}, code)

    def test_unparsable_output(self):
        r, _ = self.reader({"measure_clock": "error=1\n", "get_throttled": "throttled=banana\n"})
        got = r.read()
        self.assertEqual((got["arm_clock_err"], got["throttled_err"]), ("unparsable", "unparsable"))
        self.assertEqual((got["arm_clock_hz"], got["throttled_hex"]), (None, None))

    def test_no_binary_means_not_found_without_running_anything(self):
        r, calls = self.reader({}, path=None)
        self.assertEqual(r.read(), {"arm_clock_hz": None, "arm_clock_err": "not_found", "throttled_hex": None, "throttled_err": "not_found"})
        self.assertEqual(calls, [])

    def test_find_vcgencmd(self):
        self.assertEqual(M.find_vcgencmd(lambda name: "/x/" + name), "/x/vcgencmd")
        self.assertIsNone(M.find_vcgencmd(lambda name: None))


# ---------------------------------------------------------------------------
# Self-overhead, timing, size
# ---------------------------------------------------------------------------
class SelfOverheadTests(Base):
    def test_own_and_children_shares_come_from_self_stat(self):
        self.tree.self_entry(SELF_PID, utime=10, stime=10, cutime=0, cstime=0)
        def step():
            self.standard_step()
            self.tree.bump(SELF_PID, utime=24, stime=12, cutime=6, cstime=0)
        _, rec = self.two_cycles(self.sampler(), step)
        self.assertEqual(rec["self"], {"cpu_pct": 3.0, "children_cpu_pct": 0.5})    # 36 and 6 ticks of 1200

    def test_scan_ms_is_the_duration_of_the_process_scan(self):
        self.clock.tick_ns = 5_000_000      # every monotonic read advances 5 ms
        self.tree.proc_entry(100, "alpha")
        rec = self.sampler().sample()
        self.assertEqual(rec["scan_ms"], 5.0)


class SizeTests(Base):
    def stress(self, top_n):
        rng = random.Random(3)
        self.tree = FakeProcTree(Path(tempfile.mkdtemp(dir=self.tmp.name)), ncores=NCORES, mem_total_kib=99_999_999)
        self.tree.self_entry(SELF_PID, utime=10 ** 12)
        self.clock = FakeClock(epoch_ms=1_794_281_214_772, mono_s=9.9e9)
        for i in range(120):
            self.tree.proc_entry(4_000_000 + i, "x" * 15, state="R", rss_pages=rng.randrange(1, 10 ** 6),
                                 starttime=10 ** 9 + i, decoys=False)
        s = self.sampler(top_n=top_n, hw=HardwareTests.FakeHw(HardwareTests.GOOD))
        s.sample()
        self.tree.tick_cpu([300] * 4, total=300)
        for i in range(120):
            self.tree.bump(4_000_000 + i, utime=3)
        self.clock.advance(3.0)
        return s.sample()

    def test_the_line_stays_under_the_documented_bound(self):
        for top_n, bound in ((5, 1700), (10, 2100), (20, 2950)):
            rec = self.stress(top_n)
            size = len(json.dumps(rec, separators=(",", ":"), allow_nan=False).encode("utf-8")) + 1
            self.assertLessEqual(size, bound, "top_n=%d" % top_n)
            self.assertEqual(len(rec["top"]), top_n)

    def test_the_widest_possible_line_stays_under_the_bound(self):
        """Every field at its widest value (the arithmetic of the design note, section 3 D9)."""
        entry = {"pid": 4194304, "name": "a" * 15, "cpu_pct": 100.0, "rss_pct": 100.0, "state": "R"}
        rec = {"schema_version": 1, "type": "sample", "seq": 999999999999, "t_utc": "2026-11-12T14:03:05.123Z",
               "t_epoch_ms": 1794281214772, "t_mono_ns": 9999999999999999999, "dt_s": 100.0001, "scan_ms": 99999.9,
               "warmup": False, "n_cores": 4, "clk_tck": 100, "d_total_ticks": 99999999, "cpu_pct": 100.0, "mem_pct": 100.0,
               "mem_total_kib": 99999999, "mem_avail_kib": 99999999, "temp_c": -50.123, "freq_khz_reported": 10000000,
               "loadavg": [999.99] * 3, "cores_pct": {str(i): 100.0 for i in range(4)},
               "procs": {k: 99999 for k in ("n_total", "n_active", "n_distinct_names_active", "n_state_R", "n_zombie", "n_kthreads", "n_ppid2")},
               "kernel_threads_cpu_pct": -100.0, "unattributed_cpu_pct": -100.0, "top": [entry] * 5,
               "other": {"n": 99999, "cpu_pct": 100.0}, "self": {"cpu_pct": 100.0, "children_cpu_pct": 100.0},
               "skipped": {"gone": 99999, "denied": 99999, "unparsable": 99999, "implausible": 99999},
               "hw": {"arm_clock_hz": 1400000000, "arm_clock_err": None, "throttled_hex": "0xffffffff", "throttled_err": None},
               "errors": {k: "x" * 24 for k in ("stat", "meminfo", "loadavg", "temp", "freq", "self", "window", "cores")}}
        size = len(json.dumps(rec, separators=(",", ":"), allow_nan=False).encode("utf-8")) + 1
        self.assertLessEqual(size, 1700)


# ---------------------------------------------------------------------------
# What the sampler is allowed to open
# ---------------------------------------------------------------------------
ALLOWED_PROC = [re.compile(p) for p in (r"^stat$", r"^meminfo$", r"^loadavg$", r"^self/stat$", r"^[0-9]+/stat$", r"^[0-9]+/statm$")]
ALLOWED_SYS = [re.compile(p) for p in (r"^class/thermal/thermal_zone0/(type|temp)$", r"^devices/system/cpu/cpu0/cpufreq/scaling_cur_freq$")]
FORBIDDEN_PARTS = {"cmdline", "environ", "exe", "cwd", "maps", "smaps", "fd", "status", "task", "root", "mem", "mountinfo"}


class NeverOpenedTests(Base):
    def test_a_full_cycle_opens_only_the_allowed_files_and_never_a_decoy(self):
        self.tree.proc_entry(100, "alpha", state="R", rss_pages=200)
        self.tree.proc_entry(101, "beta", state="Z")
        self.tree.kthread(3, "kworker/0:1")
        opened, listed = [], []
        real_read, real_list = M.default_read_bytes, M.default_listdir

        def read(path):
            opened.append(path)
            return real_read(path)

        def lister(path):
            listed.append(path)
            return real_list(path)

        s = self.sampler(fs=self.fs(read_bytes=read, listdir=lister), hw=HardwareTests.FakeHw(HardwareTests.GOOD))
        recs = []
        for _ in range(3):
            self.standard_step()
            self.tree.bump(100, utime=30)
            recs.append(s.sample())
            self.clock.advance(3.0)
        self.assertGreater(len(opened), 10)
        proc_root, sys_root = Path(self.tree.proc), Path(self.tree.sys)
        for path in opened:
            p = Path(path)
            for root, allowed in ((proc_root, ALLOWED_PROC), (sys_root, ALLOWED_SYS)):
                try:
                    rel = p.relative_to(root).as_posix()
                except ValueError:
                    continue
                self.assertTrue(any(rx.match(rel) for rx in allowed), "opened a file outside the allow-list: " + rel)
                self.assertFalse(set(rel.split("/")) & FORBIDDEN_PARTS, rel)
                break
            else:
                self.fail("opened a path under neither root: " + path)
        self.assertEqual({Path(p) for p in listed}, {proc_root})
        self.assertNotIn(DECOY_MARKER, json.dumps(recs))

    def test_the_decoy_files_do_exist_in_the_fake_tree(self):
        """Guards the test above: if the decoys were missing, 'never opened' would prove nothing."""
        self.tree.proc_entry(100, "alpha")
        d = self.tree.proc / "100"
        for name in ("cmdline", "environ", "exe", "cwd", "maps", "status"):
            self.assertIn(DECOY_MARKER, (d / name).read_text())
        self.assertTrue((d / "fd").is_dir())
        self.assertTrue((d / "task").is_dir())


# ---------------------------------------------------------------------------
# The source files themselves
# ---------------------------------------------------------------------------
class SourceTests(unittest.TestCase):
    FILES = [ROOT / "pi" / "proc_sampler.py", ROOT / "pi" / "proc_logger.py"]

    def test_valid_python_39_syntax(self):
        for f in self.FILES:
            if f.exists():
                ast.parse(f.read_text(encoding="utf-8"), filename=str(f), feature_version=(3, 9))

    def test_top_level_imports_are_standard_library_and_not_linux_only(self):
        linux_only = {"fcntl", "pwd", "grp", "resource", "termios", "syslog", "pty", "tty", "crypt", "spwd", "ctypes"}
        for f in self.FILES:
            if not f.exists():
                continue
            tree = ast.parse(f.read_text(encoding="utf-8"))
            names = set()
            for node in tree.body:
                if isinstance(node, ast.Import):
                    names |= {a.name.split(".")[0] for a in node.names}
                elif isinstance(node, ast.ImportFrom) and node.level == 0:
                    names.add((node.module or "").split(".")[0])
            self.assertFalse(names & linux_only, "%s imports %s at module level" % (f.name, names & linux_only))
            self.assertTrue(names <= set(sys.stdlib_module_names) | {"proc_sampler"}, "%s: %s" % (f.name, names - set(sys.stdlib_module_names)))

    def test_no_forbidden_quantity_name_anywhere_in_the_sources_or_the_design(self):
        for f in self.FILES + [ROOT / "notes" / "PI_PROC_SAMPLER_DESIGN_2026-11-10.md"]:
            if f.exists():
                self.assertIsNone(re.search(r"power|watt", f.read_text(encoding="utf-8"), re.IGNORECASE), f.name)

    def test_the_sampler_does_not_import_the_sender_or_the_protocol(self):
        text = (ROOT / "pi" / "proc_sampler.py").read_text(encoding="utf-8")
        self.assertNotRegex(text, r"(?m)^\s*(from|import)\s+(twin|pi_sender|pi_protocol)")

    def test_importing_the_module_reads_nothing_and_calls_no_sysconf(self):
        text = (ROOT / "pi" / "proc_sampler.py").read_text(encoding="utf-8")
        tree = ast.parse(text)
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.ClassDef, ast.Import, ast.ImportFrom)):
                continue
            if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant):
                continue  # the module docstring
            segment = ast.get_source_segment(text, node) or ""
            self.assertNotIn("sysconf", segment)
            self.assertNotIn("open(", segment)


if __name__ == "__main__":
    unittest.main()
