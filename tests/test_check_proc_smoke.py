"""scripts/check_proc_smoke.py: the pass/fail checks of the 10-minute smoke test (notes/PI_PROC_SAMPLER_DESIGN_2026-11-10.md, section 8).

The data in this file is HAND-MADE: a 600 s logger file with an idle stretch and three workloads, built here, never written to
disk and never a measurement. It only shows that the checker passes a file that satisfies the criteria and fails, naming the
right criterion, when one thing is wrong.
"""
from __future__ import annotations

import contextlib
import copy
import importlib.util
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "check_proc_smoke.py"
_spec = importlib.util.spec_from_file_location("check_proc_smoke_under_test", SCRIPT)
C = importlib.util.module_from_spec(_spec)
sys.modules["check_proc_smoke_under_test"] = C
_spec.loader.exec_module(C)

T0 = 1_794_281_214_000
SEGMENTS = {"dtw_hashloop": (40, 70), "dtw_memhold": (80, 110), "ffmpeg": (120, 140)}


def entry(name, cpu, rss=1.0, pid=1000):
    return {"pid": pid, "name": name, "cpu_pct": cpu, "rss_pct": rss, "state": "S"}


def good_smoke(n=200):
    """200 samples at 3 s = 600 s: idle, then dtw_hashloop, idle, dtw_memhold, idle, ffmpeg, idle."""
    records = [{"schema_version": 1, "type": "start", "t_epoch_ms": T0, "interval_s": 3.0, "hw": True, "hw_every_s": 15.0,
                "vcgencmd_found": True, "python": "3.13.5", "top_n": 5}]
    for i in range(n):
        top = [entry("sshd", 0.2, 0.5, 811), entry("systemd", 0.1, 1.0, 1)]
        unattributed = 0.1
        for name, (lo, hi) in SEGMENTS.items():
            if lo <= i <= hi:
                if name == "dtw_memhold":
                    top = [entry(name, 0.9, 17.0, 4002), entry("sshd", 0.2, 0.5, 811), entry("systemd", 0.1, 1.0, 1)]
                else:
                    top = [entry(name, 25.0, 3.0, 4001), entry("sshd", 0.2, 0.5, 811), entry("systemd", 0.1, 1.0, 1)]
                unattributed = 0.4
        other, kernel, own, children = 0.3, 0.1, 0.1, 0.0
        cpu = round(sum(e["cpu_pct"] for e in top) + other + kernel + own + children + unattributed, 2)
        rec = {"schema_version": 1, "type": "sample", "seq": i, "t_epoch_ms": T0 + 3000 * i, "dt_s": 3.0, "warmup": i == 0,
               "n_cores": 4, "clk_tck": 100, "d_total_ticks": 1200, "cpu_pct": cpu, "temp_c": 50.0, "freq_khz_reported": 600000,
               "procs": {"n_kthreads": 40, "n_ppid2": 39}, "kernel_threads_cpu_pct": kernel, "unattributed_cpu_pct": unattributed,
               "top": top, "other": {"n": 80, "cpu_pct": other}, "self": {"cpu_pct": own, "children_cpu_pct": children}}
        if i % 5 == 0:
            rec["hw"] = {"arm_clock_hz": 1400000000, "arm_clock_err": None, "throttled_hex": "0x0", "throttled_err": None}
        if i == 0:
            for key in ("dt_s", "d_total_ticks", "cpu_pct", "kernel_threads_cpu_pct", "unattributed_cpu_pct"):
                rec[key] = None
            rec["top"] = []
        records.append(rec)
    return records


def samples(records):
    return [r for r in records if r["type"] == "sample"]


def result(records, **kw):
    return C.check(records, **kw)


def by_id(res):
    return {c["id"]: c for c in res["criteria"]}


class GoodFileTests(unittest.TestCase):
    def test_a_file_that_satisfies_every_criterion_passes(self):
        res = result(good_smoke())
        self.assertTrue(res["overall"], [c for c in res["criteria"] if not c["pass"]])
        self.assertEqual(len(res["criteria"]), 11)
        for c in res["criteria"]:
            self.assertTrue(c["detail"], c["id"])

    def test_the_report_lists_every_criterion_with_pass_or_fail(self):
        text = C.render(result(good_smoke()))
        self.assertEqual(text.count("PASS"), 12)          # eleven line items and the overall line
        self.assertIn("OVERALL: PASS", text)
        self.assertNotIn("FAIL", text)


class NamesTests(unittest.TestCase):
    def test_a_workload_that_never_appears_fails_its_check(self):
        recs = good_smoke()
        for r in samples(recs):
            r["top"] = [e for e in r["top"] if e["name"] != "dtw_hashloop"]
        res = by_id(result(recs))
        self.assertFalse(res["names_dtw_hashloop"]["pass"])
        self.assertIn("never", res["names_dtw_hashloop"]["detail"])
        self.assertTrue(res["names_ffmpeg"]["pass"])

    def test_the_name_must_be_first_by_cpu_for_a_cpu_workload(self):
        recs = good_smoke()
        lo, hi = SEGMENTS["ffmpeg"]
        for r in samples(recs)[lo + 1:hi + 2]:
            r["top"].insert(0, entry("python3", 40.0, 1.0, 77))        # something else leads, ffmpeg is second
        self.assertFalse(by_id(result(recs))["names_ffmpeg"]["pass"])

    def test_the_memory_holder_is_judged_by_resident_memory(self):
        recs = good_smoke()
        res = by_id(result(recs))
        self.assertTrue(res["names_dtw_memhold"]["pass"])
        for r in samples(recs):
            for e in r["top"]:
                if e["name"] == "dtw_memhold":
                    e["rss_pct"] = 0.1                                  # smaller than sshd and systemd
        self.assertFalse(by_id(result(recs))["names_dtw_memhold"]["pass"])

    def test_ninety_percent_is_the_line_and_the_first_ten_seconds_do_not_count(self):
        recs = good_smoke()
        lo, hi = SEGMENTS["dtw_hashloop"]
        rows = samples(recs)
        for r in rows[lo:lo + 4]:                                       # the first 12 s: 4 samples at 0, 3, 6, 9 s are forgiven (under 10 s)
            r["top"].insert(0, entry("python3", 40.0, 1.0, 77))
        # counted, they would be 4 of 31 wrong (87 %, under the line); forgiven, all 27 judged samples are right
        self.assertTrue(by_id(result(recs))["names_dtw_hashloop"]["pass"])
        for r in rows[lo + 4:lo + 4 + 5]:                               # 5 more wrong samples out of 27 in the judged range
            r["top"].insert(0, entry("python3", 40.0, 1.0, 77))
        self.assertFalse(by_id(result(recs))["names_dtw_hashloop"]["pass"])


class KernelThreadTests(unittest.TestCase):
    def test_flagged_count_should_be_the_ppid2_count_plus_one(self):
        recs = good_smoke()
        for r in samples(recs):
            r["procs"]["n_kthreads"] = 40 + 5
        self.assertFalse(by_id(result(recs))["kernel_threads"]["pass"])
        for r in samples(recs):
            r["procs"]["n_kthreads"] = 40 + 2                            # within 2 of the expected relation
        self.assertTrue(by_id(result(recs))["kernel_threads"]["pass"])

    def test_no_flagged_threads_at_all_is_a_failure(self):
        recs = good_smoke()
        for r in samples(recs):
            r["procs"]["n_kthreads"] = 0
            r["procs"]["n_ppid2"] = 0
        self.assertFalse(by_id(result(recs))["kernel_threads"]["pass"])

    def test_a_kernel_worker_in_the_process_list_is_a_failure(self):
        recs = good_smoke()
        samples(recs)[30]["top"].append(entry("kworker_u8:2", 0.1))
        res = by_id(result(recs))
        self.assertFalse(res["kernel_threads"]["pass"])
        self.assertIn("kworker", res["kernel_threads"]["detail"])


class AttributionTests(unittest.TestCase):
    def test_idle_unattributed_must_be_small(self):
        recs = good_smoke()
        for r in samples(recs)[1:]:
            r["unattributed_cpu_pct"] = 0.9                                 # the median of the idle samples is now 0.9
        res = by_id(result(recs))
        self.assertFalse(res["unattributed_idle"]["pass"])

    def test_one_idle_spike_over_3_pp_fails_even_with_a_small_median(self):
        recs = good_smoke()
        samples(recs)[10]["unattributed_cpu_pct"] = 3.5
        self.assertFalse(by_id(result(recs))["unattributed_idle"]["pass"])

    def test_under_load_the_shares_must_add_up_to_the_overall_figure(self):
        recs = good_smoke()
        lo, hi = SEGMENTS["dtw_hashloop"]
        for r in samples(recs)[lo:hi + 1]:
            r["cpu_pct"] = r["cpu_pct"] + 6.0                              # the overall figure is 6 pp more than its parts
        self.assertFalse(by_id(result(recs))["reconciliation_load"]["pass"])

    def test_the_load_check_cannot_be_evaluated_without_the_cpu_workload(self):
        recs = good_smoke()
        for r in samples(recs):
            r["top"] = [e for e in r["top"] if e["name"] != "dtw_hashloop"]
        res = by_id(result(recs))
        self.assertFalse(res["reconciliation_load"]["pass"])


class MachineTests(unittest.TestCase):
    def test_tick_ratio(self):
        recs = good_smoke()
        for r in samples(recs)[1:]:
            r["d_total_ticks"] = 1100                                       # 0.917 of 1200
        res = by_id(result(recs))
        self.assertFalse(res["tick_ratio"]["pass"])
        for r in samples(recs)[1:]:
            r["d_total_ticks"] = 1250                                       # 1.042
        self.assertTrue(by_id(result(recs))["tick_ratio"]["pass"])

    def test_self_overhead_limit_is_1_pp(self):
        recs = good_smoke()
        for r in samples(recs)[1:]:
            r["self"] = {"cpu_pct": 0.9, "children_cpu_pct": 0.2}
        self.assertFalse(by_id(result(recs))["self_overhead"]["pass"])
        for r in samples(recs)[1:]:
            r["self"] = {"cpu_pct": 0.8, "children_cpu_pct": 0.2}
        self.assertTrue(by_id(result(recs))["self_overhead"]["pass"])

    def test_cadence_and_line_size(self):
        recs = good_smoke()
        for r in samples(recs)[1:]:
            r["dt_s"] = 3.2
        self.assertFalse(by_id(result(recs))["cadence_and_size"]["pass"])
        recs = good_smoke()
        samples(recs)[5]["top"][0]["name"] = "x" * 15
        res = result(recs, line_lengths=[1800] + [900] * 199)
        self.assertFalse(by_id(res)["cadence_and_size"]["pass"])

    def test_temperature_and_frequency_must_be_present(self):
        recs = good_smoke()
        for r in samples(recs)[:5]:
            r["temp_c"] = None
        self.assertFalse(by_id(result(recs))["always_present"]["pass"])        # 5 of 200 missing is 2.5 %
        recs = good_smoke()
        samples(recs)[3]["freq_khz_reported"] = None                            # 1 of 200 is 0.5 %: still fine
        self.assertTrue(by_id(result(recs))["always_present"]["pass"])


class HardwareTests(unittest.TestCase):
    def test_null_with_a_reason_passes_but_is_reported_as_unavailable(self):
        recs = good_smoke()
        for r in samples(recs):
            if "hw" in r:
                r["hw"] = {"arm_clock_hz": None, "arm_clock_err": "not_found", "throttled_hex": None, "throttled_err": "not_found"}
        res = by_id(result(recs))
        self.assertTrue(res["hardware"]["pass"])
        self.assertIn("not_found", res["hardware"]["detail"])

    def test_a_null_without_a_reason_fails(self):
        recs = good_smoke()
        r = [r for r in samples(recs) if "hw" in r][3]
        r["hw"]["arm_clock_hz"] = None
        r["hw"]["arm_clock_err"] = None
        self.assertFalse(by_id(result(recs))["hardware"]["pass"])

    def test_a_run_without_the_hw_flag_fails_with_a_clear_message(self):
        recs = good_smoke()
        recs[0]["hw"] = False
        for r in samples(recs):
            r.pop("hw", None)
        res = by_id(result(recs))
        self.assertFalse(res["hardware"]["pass"])
        self.assertIn("--hw", res["hardware"]["detail"])

    def test_missing_readings_fail(self):
        recs = good_smoke()
        for r in samples(recs):
            if r["seq"] % 10 == 0:
                r.pop("hw", None)                                               # half of the expected readings gone
        self.assertFalse(by_id(result(recs))["hardware"]["pass"])


class InputTests(unittest.TestCase):
    def test_too_few_samples_fail_everything_clearly(self):
        recs = good_smoke()[:10]
        res = result(recs)
        self.assertFalse(res["overall"])

    def test_a_file_without_a_start_record_is_refused(self):
        with self.assertRaises(C.InputError):
            result(good_smoke()[1:])


class CommandLineTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def write(self, records, name="smoke.jsonl"):
        path = self.dir / name
        path.write_bytes("".join(json.dumps(r, separators=(",", ":")) + "\n" for r in records).encode("utf-8"))
        return path

    def cli(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = C.main(argv)
            except SystemExit as exc:
                code = exc.code
        return code, out.getvalue(), err.getvalue()

    def test_exit_0_and_overall_pass_for_a_good_file(self):
        code, out, _ = self.cli(["--logger", str(self.write(good_smoke()))])
        self.assertEqual(code, 0)
        self.assertIn("OVERALL: PASS", out)

    def test_exit_1_and_overall_fail_when_a_criterion_fails(self):
        recs = good_smoke()
        for r in samples(recs):
            r["procs"]["n_kthreads"] = 0
            r["procs"]["n_ppid2"] = 0
        code, out, _ = self.cli(["--logger", str(self.write(recs))])
        self.assertEqual(code, 1)
        self.assertIn("OVERALL: FAIL", out)
        self.assertIn("FAIL", [line for line in out.splitlines() if "kernel_threads" in line][0])

    def test_the_input_is_not_changed_and_nothing_is_written(self):
        path = self.write(good_smoke())
        before = path.read_bytes()
        listing = sorted(p.name for p in self.dir.iterdir())
        self.cli(["--logger", str(path)])
        self.assertEqual(path.read_bytes(), before)
        self.assertEqual(sorted(p.name for p in self.dir.iterdir()), listing)

    def test_line_sizes_come_from_the_file_bytes(self):
        recs = good_smoke()
        samples(recs)[7]["pad"] = "x" * 2000
        code, out, _ = self.cli(["--logger", str(self.write(recs))])
        self.assertEqual(code, 1)
        self.assertIn("longest line", out)

    def test_missing_file_and_bad_json_are_errors_not_tracebacks(self):
        code, _, err = self.cli(["--logger", str(self.dir / "nope.jsonl")])
        self.assertEqual(code, 2)
        self.assertNotIn("Traceback", err)
        path = self.dir / "junk.jsonl"
        path.write_bytes(b"not json\n")
        code, _, err = self.cli(["--logger", str(path)])
        self.assertEqual(code, 2)

    def test_logger_is_required(self):
        code, _, _ = self.cli([])
        self.assertEqual(code, 2)


class SourceTests(unittest.TestCase):
    def test_the_script_is_standard_library_only_and_names_nothing_forbidden(self):
        import ast
        import re
        text = SCRIPT.read_text(encoding="utf-8")
        names = set()
        for node in ast.walk(ast.parse(text)):
            if isinstance(node, ast.Import):
                names |= {a.name.split(".")[0] for a in node.names}
            elif isinstance(node, ast.ImportFrom) and node.level == 0:
                names.add((node.module or "").split(".")[0])
        self.assertTrue(names <= set(sys.stdlib_module_names), names - set(sys.stdlib_module_names))
        self.assertIsNone(re.search(r"power|watt", text, re.I))
        ast.parse(text, feature_version=(3, 9))


if __name__ == "__main__":
    unittest.main()
