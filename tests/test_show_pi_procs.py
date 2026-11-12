"""scripts/show_pi_procs.py: the read-only viewer of a process-logger JSONL (notes/PI_PROC_SAMPLER_DESIGN_2026-11-10.md, section 4).

Every record in this file is SYNTHETIC: built here from the field names in the design note and pi/proc_logger.py, written to a
temporary directory (or never written at all), and never a measurement. It only shows what the viewer prints for made-up input.
Nothing here ran on the Pi; whether the Pi writes lines like these is UNVERIFIED-ON-PI.
"""
from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "show_pi_procs.py"
_spec = importlib.util.spec_from_file_location("show_pi_procs_under_test", SCRIPT)
S = importlib.util.module_from_spec(_spec)
sys.modules["show_pi_procs_under_test"] = S
_spec.loader.exec_module(S)

BASE_NS = 7_000_000_000_000     # SYNTHETIC monotonic origin, deliberately not zero
EPOCH0_MS = 1_800_000_000_000   # SYNTHETIC wall-clock origin


def top_entry(name, cpu, rss, pid=100, state="S"):
    return {"pid": pid, "name": name, "cpu_pct": cpu, "rss_pct": rss, "state": state}


DEFAULT_TOP = [top_entry("bash", 5.0, 1.25, 11), top_entry("sshd", 0.5, 0.75, 12), top_entry("cron", 0.25, 0.5, 13),
               top_entry("udevd", 0.1, 0.25, 14), top_entry("dbus", 0.05, 0.125, 15)]


def sample(seq, t_s, *, temp=45.0, cpu=10.0, mem=40.0, warmup=False, n_active=2, n_total=30, top=None, cores=None):
    """SYNTHETIC sample record. t_mono_ns follows t_s exactly; t_epoch_ms is deliberately NOT consistent with it (7 s per
    sequence step), so a viewer that took its time axis from the wall clock would show different seconds."""
    return {"schema_version": 1, "type": "sample", "seq": seq, "t_utc": "SYNTHETIC", "t_epoch_ms": EPOCH0_MS + 7000 * seq,
            "t_mono_ns": BASE_NS + round(t_s * 1e9), "dt_s": None if warmup else 3.0, "scan_ms": 1.0, "warmup": warmup,
            "n_cores": 2, "clk_tck": 100, "cpu_pct": cpu, "mem_pct": mem, "temp_c": temp,
            "cores_pct": {"0": 20.0, "1": 5.0} if cores is None else cores,
            "procs": {"n_total": n_total, "n_active": n_active, "n_distinct_names_active": 1, "n_state_R": 1, "n_zombie": 0,
                      "n_kthreads": 3, "n_ppid2": 3},
            "top": list(DEFAULT_TOP) if top is None else top, "other": {"n": 25, "cpu_pct": 1.0}}


def start_record(**extra):
    rec = {"schema_version": 1, "type": "start", "t_utc": "2026-01-01T00:00:00.000Z", "t_epoch_ms": EPOCH0_MS,
           "t_mono_ns": BASE_NS, "interval_s": 3.0, "top_n": 5, "t_active": 1.0, "hw": False, "n_cores": 4,
           "mem_total_kib": 1000000, "clk_tck": 100, "pid": 987654, "python": "3.13.5", "source_sha256": {"x.py": "ab" * 32}}
    rec.update(extra)
    return rec


def end_record(samples):
    return {"schema_version": 1, "type": "end", "t_utc": "2026-01-01T00:10:00.000Z", "t_epoch_ms": EPOCH0_MS + 1,
           "t_mono_ns": BASE_NS + 1, "reason": "completed", "samples": samples}


def jsonl(records, tail=""):
    return "".join(json.dumps(r, separators=(",", ":")) + "\n" for r in records) + tail


def series(n, step=3.0, **kw):
    """n SYNTHETIC samples at 0, step, 2*step, ...; the first one is a warmup sample unless warmup is overridden."""
    kw = dict(kw)
    out = []
    for i in range(n):
        out.append(sample(i, i * step, **dict(kw, **({"warmup": True, "cpu": None, "top": [], "temp": kw.get("temp", 45.0)}
                                                     if i == 0 and "warmup" not in kw else {}))))
    return out


def parse(out):
    """-> (comment lines, rows as token lists, summary rows as token lists)."""
    comments, rows, summary = [], [], []
    mode = "rows"
    for line in out.splitlines():
        if not line.strip():
            continue
        if line.startswith("#"):
            comments.append(line)
            continue
        toks = line.split()
        if toks[0] == "t_s":
            continue
        if toks[0] == "name":
            mode = "summary"
            continue
        (rows if mode == "rows" else summary).append(toks)
    return comments, rows, summary


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def write(self, records=None, *, text=None, name="log.jsonl", tail=""):
        path = self.dir / name
        if text is None:
            text = jsonl(records, tail)
        path.write_bytes(text.encode("utf-8"))
        return path

    def run_viewer(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = S.main([str(a) for a in argv])
            except SystemExit as exc:          # argparse errors exit with 2
                code = exc.code
        return code, out.getvalue(), err.getvalue()

    def view(self, records, *flags, tail=""):
        code, out, err = self.run_viewer([self.write(records, tail=tail)] + list(flags))
        self.assertEqual(code, 0, err)
        return out


class TestRows(Base):
    def test_row_columns_and_time_axis(self):
        out = self.view([start_record(), *series(3), end_record(3)])
        _, rows, _ = parse(out)
        self.assertEqual(len(rows), 3)
        # sample 2 is at 6.0 s on the monotonic clock (the SYNTHETIC wall clock says 14 s, and must not be used)
        self.assertEqual(rows[2], ["6.0", "45.00", "10.00", "40.00", "2", "30",
                                   "bash:5.00:1.25,sshd:0.50:0.75,cron:0.25:0.50", "0:20.00,1:5.00"])
        self.assertEqual(rows[0][0], "0.0")
        self.assertNotIn("samples_seen", out)       # no summary unless asked for

    def test_header_labels_unverified_on_pi_and_names_the_columns(self):
        out = self.view(series(2))
        self.assertIn("UNVERIFIED-ON-PI", out)
        header = [l for l in out.splitlines() if l.startswith("t_s")]
        self.assertEqual(len(header), 1)
        self.assertEqual(header[0].split()[:8], ["t_s", "temp_c", "cpu_pct", "mem_pct", "n_active", "n_total", "top", "cores"])

    def test_nulls_print_dash_never_zero(self):
        null_top = [top_entry("bash", 1.0, None, 11)]
        rec = sample(0, 0.0, temp=None, cpu=None, mem=None, n_active=None, top=null_top, cores={"0": None, "1": None})
        rec["procs"]["n_total"] = None
        _, rows, _ = parse(self.view([rec]))
        self.assertEqual(rows[0], ["0.0", "-", "-", "-", "-", "-", "bash:1.00:-", "0:-,1:-"])

    def test_missing_fields_print_dash_never_zero(self):
        rec = sample(0, 0.0)
        for key in ("temp_c", "cpu_pct", "mem_pct", "cores_pct", "top"):
            del rec[key]
        del rec["procs"]
        _, rows, _ = parse(self.view([rec]))
        self.assertEqual(rows[0], ["0.0", "-", "-", "-", "-", "-", "-", "-"])

    def test_empty_top_list_prints_dash(self):
        _, rows, _ = parse(self.view([sample(0, 0.0, top=[])]))
        self.assertEqual(rows[0][6], "-")

    def test_warmup_rows_are_marked_not_hidden(self):
        records = [sample(0, 0.0, warmup=True, cpu=None, top=[]), sample(1, 3.0), sample(2, 6.0)]
        _, rows, _ = parse(self.view(records))
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[0][-1], "WARMUP")
        self.assertEqual(len(rows[0]), 9)
        self.assertEqual(len(rows[1]), 8)
        self.assertEqual(len(rows[2]), 8)

    def test_top_k_default_and_override(self):
        records = [sample(0, 0.0)]
        for flags, expected in (([], 3), (["--top", "1"], 1), (["--top", "5"], 5), (["--top", "9"], 5)):
            with self.subTest(flags=flags):
                _, rows, _ = parse(self.view(records, *flags))
                self.assertEqual(len(rows[0][6].split(",")), expected)
        _, rows, _ = parse(self.view(records, "--top", "2"))
        self.assertEqual(rows[0][6], "bash:5.00:1.25,sshd:0.50:0.75")


class TestWindow(Base):
    def test_every_n_shows_samples_0_n_2n(self):
        _, rows, _ = parse(self.view(series(7), "--every", "3"))
        self.assertEqual([r[0] for r in rows], ["0.0", "9.0", "18.0"])

    def test_every_default_is_every_sample(self):
        _, rows, _ = parse(self.view(series(7)))
        self.assertEqual(len(rows), 7)

    def test_from_and_to_are_inclusive_and_time_stays_relative_to_the_first_sample(self):
        _, rows, _ = parse(self.view(series(5), "--from", "3", "--to", "9"))
        self.assertEqual([r[0] for r in rows], ["3.0", "6.0", "9.0"])

    def test_from_and_to_just_outside_the_boundary(self):
        _, rows, _ = parse(self.view(series(5), "--from", "3.01", "--to", "8.99"))
        self.assertEqual([r[0] for r in rows], ["6.0"])

    def test_from_alone_and_to_alone(self):
        _, rows, _ = parse(self.view(series(5), "--from", "9"))
        self.assertEqual([r[0] for r in rows], ["9.0", "12.0"])
        _, rows, _ = parse(self.view(series(5), "--to", "3"))
        self.assertEqual([r[0] for r in rows], ["0.0", "3.0"])

    def test_every_counts_from_the_first_sample_of_the_window(self):
        _, rows, _ = parse(self.view(series(5), "--from", "3", "--every", "2"))
        self.assertEqual([r[0] for r in rows], ["3.0", "9.0"])

    def test_window_with_no_samples_is_not_an_error(self):
        out = self.view(series(3), "--from", "100", "--summary")
        _, rows, summary = parse(out)
        self.assertEqual(rows, [])
        self.assertEqual(summary, [])
        self.assertIn("no sample rows", out)


class TestSummary(Base):
    def records(self):
        # SYNTHETIC: "a" is in 3 of the 4 samples, "b" in 1.
        return [sample(0, 0.0, top=[top_entry("a", 10.0, 1.0, 1)]),
                sample(1, 3.0, top=[top_entry("a", 20.0, 2.0, 1), top_entry("b", 4.0, 0.5, 2)]),
                sample(2, 6.0, top=[]),
                sample(3, 9.0, top=[top_entry("a", 30.0, 3.0, 1)])]

    def summary(self, *flags, records=None):
        out = self.view(records or self.records(), "--summary", *flags)
        comments, rows, summary = parse(out)
        return comments, {s[0]: s[1:] for s in summary}, rows

    def test_arithmetic_and_absent_is_not_zero(self):
        comments, table, _ = self.summary()
        # a: seen 3 times, mean over those 3 = 20.00 (it would be 15.00 if the missing sample counted as 0)
        self.assertEqual(table["a"], ["3", "20.00", "2.00"])
        self.assertEqual(table["b"], ["1", "4.00", "0.50"])
        self.assertEqual(sorted(table), ["a", "b"])
        text = "\n".join(comments).lower()
        self.assertIn("absent", text)
        self.assertIn("not 0", text)

    def test_summary_follows_the_rows(self):
        out = self.view(self.records(), "--summary")
        self.assertLess(out.index("t_s"), out.index("samples_seen"))
        self.assertEqual(len(parse(out)[1]), 4)

    def test_summary_covers_only_the_shown_window(self):
        _, table, _ = self.summary("--from", "3", "--to", "6")
        self.assertEqual(table["a"], ["1", "20.00", "2.00"])
        self.assertEqual(table["b"], ["1", "4.00", "0.50"])
        _, table, _ = self.summary("--from", "6")
        self.assertEqual(sorted(table), ["a"])
        self.assertEqual(table["a"], ["1", "30.00", "3.00"])

    def test_summary_covers_only_the_shown_samples_when_every_is_used(self):
        _, table, _ = self.summary("--every", "2")          # shows samples 0 and 2 (t = 0 and 6)
        self.assertEqual(table["a"], ["1", "10.00", "1.00"])
        self.assertNotIn("b", table)

    def test_summary_uses_every_logged_top_entry_not_only_the_k_printed(self):
        records = [sample(0, 0.0)]                     # the default SYNTHETIC top list has 5 entries
        _, table, rows = self.summary("--top", "1", records=records)
        self.assertEqual(sorted(table), ["bash", "cron", "dbus", "sshd", "udevd"])
        self.assertEqual(rows[0][6], "bash:5.00:1.25")

    def test_same_name_twice_in_one_sample_is_summed_for_that_sample(self):
        records = [sample(0, 0.0, top=[top_entry("py", 3.0, 1.0, 1), top_entry("py", 2.0, 0.5, 2)]),
                   sample(1, 3.0, top=[top_entry("py", 1.0, 0.5, 1)])]
        _, table, _ = self.summary(records=records)
        self.assertEqual(table["py"], ["2", "3.00", "1.00"])     # (5 + 1) / 2 and (1.5 + 0.5) / 2

    def test_null_values_are_left_out_of_the_mean_and_never_become_zero(self):
        records = [sample(0, 0.0, top=[top_entry("x", 4.0, None, 1)]),
                   sample(1, 3.0, top=[top_entry("x", 6.0, None, 1)]),
                   sample(2, 6.0, top=[top_entry("y", 2.0, 1.0, 2), top_entry("y", 1.0, None, 3)])]
        _, table, _ = self.summary(records=records)
        self.assertEqual(table["x"], ["2", "5.00", "-"])
        self.assertEqual(table["y"], ["1", "3.00", "-"])          # a null among the entries gives no rss value for that sample


class TestFileHandling(Base):
    def test_half_written_last_line_is_skipped_and_said(self):
        half = '{"schema_version":1,"type":"sample","seq":3,"t_utc":"SYNTH'
        out = self.view(series(3), tail=half)
        comments, rows, _ = parse(out)
        self.assertEqual(len(rows), 3)
        text = "\n".join(comments).lower()
        self.assertIn("incomplete", text)
        self.assertIn("skipped", text)
        self.assertNotIn("SYNTH", out)           # the broken text itself is not echoed

    def test_complete_last_line_without_newline_is_kept(self):
        text = jsonl(series(3)).rstrip("\n")
        code, out, err = self.run_viewer([self.write(text=text)])
        self.assertEqual(code, 0, err)
        self.assertEqual(len(parse(out)[1]), 3)
        self.assertNotIn("incomplete", out.lower())

    def test_broken_line_in_the_middle_is_an_error_not_a_skip(self):
        text = jsonl(series(1)) + "{not json\n" + jsonl(series(2)[1:])
        code, out, err = self.run_viewer([self.write(text=text)])
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertIn("line 2", err)

    def test_non_sample_records_are_skipped_and_start_facts_print_once(self):
        mystery = {"schema_version": 1, "type": "mystery", "seq": 99}
        records = [start_record(), start_record(), series(2)[0], mystery, series(2)[1], end_record(2)]
        out = self.view(records)
        comments, rows, _ = parse(out)
        self.assertEqual(len(rows), 2)
        starts = [c for c in comments if c.startswith("# start:")]
        self.assertEqual(len(starts), 1)
        for fact in ("interval_s=3.0", "top_n=5", "n_cores=4", "hw=False", "clk_tck=100"):
            self.assertIn(fact, starts[0])
        self.assertNotIn("987654", out)                  # process id of the logger: not a key fact
        self.assertNotIn("ab" * 32, out)                 # source hashes: not shown

    def test_no_start_record_is_fine(self):
        out = self.view(series(2))
        self.assertNotIn("# start:", out)

    def test_utf8_byte_order_mark_at_the_start_is_ignored(self):
        code, out, err = self.run_viewer([self.write(text=chr(0xFEFF) + jsonl(series(2)))])
        self.assertEqual(code, 0, err)
        self.assertEqual(len(parse(out)[1]), 2)

    def test_bad_schema_version_is_exit_2(self):
        cases = {"two": 2, "string": "1", "true": True, "zero": 0, "float": 1.5}
        for label, value in cases.items():
            for where in ("sample", "start"):
                with self.subTest(version=label, where=where):
                    records = [start_record(), *series(2)]
                    target = records[1] if where == "sample" else records[0]
                    target["schema_version"] = value
                    code, out, err = self.run_viewer([self.write(records)])
                    self.assertEqual(code, 2)
                    self.assertEqual(out, "")
                    self.assertIn("schema_version", err)

    def test_missing_schema_version_is_exit_2(self):
        records = series(2)
        del records[1]["schema_version"]
        code, out, err = self.run_viewer([self.write(records)])
        self.assertEqual(code, 2)
        self.assertIn("schema_version", err)

    def test_one_bad_record_late_in_the_file_still_stops_everything(self):
        records = series(5)
        records[4]["schema_version"] = 2
        code, out, _ = self.run_viewer([self.write(records)])
        self.assertEqual(code, 2)
        self.assertEqual(out, "")

    def test_empty_file_is_exit_2(self):
        for label, text in (("zero bytes", ""), ("blank lines", "\n\n  \n")):
            with self.subTest(label):
                code, out, err = self.run_viewer([self.write(text=text)])
                self.assertEqual(code, 2)
                self.assertEqual(out, "")
                self.assertIn("empty", err.lower())

    def test_file_with_only_a_half_written_line_is_exit_2(self):
        code, out, err = self.run_viewer([self.write(text='{"schema_version":1,"type":"sam')])
        self.assertEqual(code, 2)
        self.assertEqual(out, "")

    def test_missing_file_is_exit_2_and_names_only_the_file(self):
        code, out, err = self.run_viewer([self.dir / "nope.jsonl"])
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertIn("nope.jsonl", err)
        self.assertNotIn(str(self.dir), err)

    def test_a_directory_instead_of_a_file_is_exit_2(self):
        code, out, err = self.run_viewer([self.dir])
        self.assertEqual(code, 2)
        self.assertEqual(out, "")

    def test_sample_without_a_monotonic_time_is_exit_2(self):
        records = series(2)
        del records[1]["t_mono_ns"]
        code, _, err = self.run_viewer([self.write(records)])
        self.assertEqual(code, 2)
        self.assertIn("t_mono_ns", err)

    def test_input_file_is_not_modified(self):
        path = self.write(series(4))
        before = path.read_bytes()
        code, _, _ = self.run_viewer([path, "--summary"])
        self.assertEqual(code, 0)
        self.assertEqual(path.read_bytes(), before)

    def test_bad_options_are_exit_2(self):
        path = self.write(series(2))
        for flags in (["--every", "0"], ["--every", "x"], ["--top", "0"], ["--from", "-1"], ["--to", "nan"],
                      ["--from", "5", "--to", "2"], ["--from", "inf"]):
            with self.subTest(flags=flags):
                code, out, _ = self.run_viewer([path] + flags)
                self.assertEqual(code, 2)
                self.assertEqual(out, "")


class TestAscii(Base):
    def odd_records(self):
        weird = [top_entry("caf\u00e9", 3.0, 1.0, 1), top_entry("\u043f\u0440\u043e\u0446\u0435\u0441\u0441", 2.0, 1.0, 2),
                 top_entry("esc\x1b[31mred", 1.0, 1.0, 3), top_entry("a b,c", 0.5, 1.0, 4)]
        return [start_record(t_utc="2026-\u00e9"), sample(0, 0.0, top=weird)]

    def test_output_is_ascii_only_and_has_no_control_characters(self):
        code, out, err = self.run_viewer([self.write(self.odd_records()), "--summary", "--top", "4"])
        self.assertEqual(code, 0, err)
        self.assertTrue(out.isascii())
        self.assertEqual([c for c in out if ord(c) < 32 and c != "\n"], [])
        _, rows, _ = parse(out)
        self.assertEqual(rows[0][6], "caf_:3.00:1.00,_______:2.00:1.00,esc__31mred:1.00:1.00,a_b_c:0.50:1.00")

    def test_error_messages_are_ascii_too(self):
        code, out, err = self.run_viewer([self.dir / "n\u00fcll\u00e9.jsonl"])
        self.assertEqual(code, 2)
        self.assertTrue(err.isascii())

    def test_runs_under_an_ascii_only_console(self):
        path = self.write(self.odd_records())
        env = dict(os.environ, PYTHONIOENCODING="ascii:strict")
        result = subprocess.run([sys.executable, str(SCRIPT), str(path), "--summary"], env=env, capture_output=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)
        result.stdout.decode("ascii")          # raises if anything is not ASCII

    def test_no_forbidden_words_in_the_viewer_or_its_output(self):
        words = ("pow" + "er", "wat" + "ts")
        text = SCRIPT.read_text(encoding="utf-8").lower()
        out = self.view(series(3), "--summary").lower()
        for word in words:
            self.assertNotIn(word, text)
            self.assertNotIn(word, out)


class TestOutRefusal(Base):
    def make_repo(self):
        repo = self.dir / "repo"
        (repo / "notes" / "_pi_runs").mkdir(parents=True)
        return repo

    def run_out(self, repo, out_path, *extra):
        path = self.write(series(3))
        with mock.patch.object(S, "REPO_ROOT", repo):
            return self.run_viewer([path, "--out", out_path, *extra])

    def test_out_inside_notes_pi_runs_is_refused_and_nothing_is_created(self):
        repo = self.make_repo()
        target = repo / "notes" / "_pi_runs" / "view.txt"
        code, out, err = self.run_out(repo, target)
        self.assertEqual(code, 2)
        self.assertIn("_pi_runs", err)
        self.assertFalse(target.exists())
        self.assertEqual(list((repo / "notes" / "_pi_runs").iterdir()), [])

    def test_refusal_also_catches_dotdot_and_case_variants_and_subfolders(self):
        repo = self.make_repo()
        (repo / "notes" / "other").mkdir()
        variants = [repo / "notes" / "other" / ".." / "_pi_runs" / "v.txt",
                    repo / "NOTES" / "_PI_RUNS" / "v.txt",
                    repo / "notes" / "_pi_runs" / "sub" / "deeper" / "v.txt"]
        for target in variants:
            with self.subTest(target=str(target.relative_to(repo))):
                code, _, err = self.run_out(repo, target)
                self.assertEqual(code, 2)
                self.assertIn("_pi_runs", err)
        self.assertEqual(list((repo / "notes" / "_pi_runs").rglob("*")), [])

    def test_predicate_on_the_real_repo_paths_creates_nothing(self):
        self.assertEqual(S.REPO_ROOT.resolve(), ROOT.resolve())
        self.assertTrue(S.is_protected_out_path(ROOT / "notes" / "_pi_runs" / "x.txt"))
        self.assertTrue(S.is_protected_out_path(ROOT / "notes" / "_pi_runs"))
        self.assertTrue(S.is_protected_out_path("notes/../notes/_pi_runs/x.txt".replace("/", os.sep), repo_root=ROOT))
        self.assertFalse(S.is_protected_out_path(ROOT / "notes" / "x.txt"))
        self.assertFalse(S.is_protected_out_path(ROOT / "scratch" / "_pi_runs" / "x.txt"))

    def test_lookalike_folders_are_allowed(self):
        repo = self.make_repo()
        for rel in (("notes", "_pi_runs_old", "v.txt"), ("_pi_runs", "v.txt"), ("notes", "pi_runs", "v.txt")):
            with self.subTest(rel=rel):
                target = repo.joinpath(*rel)
                target.parent.mkdir(parents=True, exist_ok=True)
                code, out, err = self.run_out(repo, target)
                self.assertEqual(code, 0, err)
                self.assertEqual(out, "")
                self.assertTrue(target.is_file())

    def test_out_gets_the_same_text_as_stdout_and_is_ascii(self):
        repo = self.make_repo()
        path = self.write(series(3))
        _, expected, _ = self.run_viewer([path, "--summary"])
        target = self.dir / "view.txt"
        with mock.patch.object(S, "REPO_ROOT", repo):
            code, out, err = self.run_viewer([path, "--summary", "--out", target])
        self.assertEqual(code, 0, err)
        self.assertEqual(out, "")
        self.assertEqual(target.read_bytes().decode("ascii"), expected)

    def test_out_never_overwrites_an_existing_file(self):
        repo = self.make_repo()
        target = self.dir / "existing.txt"
        target.write_bytes(b"keep me")
        code, _, err = self.run_out(repo, target)
        self.assertEqual(code, 2)
        self.assertEqual(target.read_bytes(), b"keep me")

    def test_failed_input_leaves_no_out_file(self):
        repo = self.make_repo()
        records = series(2)
        records[1]["schema_version"] = 2
        target = self.dir / "view.txt"
        with mock.patch.object(S, "REPO_ROOT", repo):
            code, _, _ = self.run_viewer([self.write(records), "--out", target])
        self.assertEqual(code, 2)
        self.assertFalse(target.exists())


if __name__ == "__main__":
    unittest.main()
