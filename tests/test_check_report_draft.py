"""Tests of scripts/check_report_draft.py (the report-draft checker).

Every input is made up: a throw-away git repository with a small skeleton and two source notes is built
in a temporary folder. The mutation tests copy a passing report to a scratch folder, change one thing
in the copy and require the checker to fail. The only real-repository read is of the skeleton's Keys
table at HEAD (git show, read-only).
"""
from __future__ import annotations

import contextlib
import importlib.util
import io
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


C = _load(ROOT / "scripts" / "check_report_draft.py", "check_report_draft_under_test")

SKELETON = """# Skeleton

## Keys

| Key | File |
|---|---|
| SRC | `notes/SRC.md` |
| UNT | `notes/UNT.md` (untracked) |
"""

# Line numbers matter: SRC:1 .. SRC:6
SRC = """# Source note
The receiver wrote 479 messages in 1434 s.
The skill ratio was 0.50 at one reading ahead.
Delay p50 9.0 ms, p95 15.0 ms.
The sender sends every 3.0 s and the monitor polls every 1.0 s.
Four features are sent.
"""

UNT = """# Untracked note
The board ran for 26.619 s without a message.
"""

GOOD = """# 7 Experimental setup

## 7.1 Testbed

The receiver logged 479 messages in 1434 s in these recorded sessions. <!-- src: SRC:2 -->

The skill ratio was 0.5, as listed in Section 9 and for card QI-1 of `pi_0` on the Pi 3. <!-- src: SRC:3 -->

The label for this card is CONSISTENT WITH and the CPU value is NOT SCORED. <!-- src: SRC:3 -->

1. The sender sent a message every 3.0 s. <!-- src: SRC:5 -->
2. The probes gave a delay p50 of 9.0 ms. <!-- src: SRC:4 -->

The 479 messages at one per 3.0 s span 1437 s. <!-- calc: 479 x 3.0 = 1437; src: SRC:2; SRC:5 -->

The sender sends four features. <!-- src: SRC:6 -->

The board was silent for 26.619 s. <!-- src: UNT:2 -->

| Id | Component | Fact |
|---|---|---|
| B-C2 | sender | sends every 3.0 s <!-- src: SRC:5 --> |

| Key | File |
|---|---|
| SRC | notes 2099 |

[ROOM LINE: STUDENT TO FILL IN]

The deployed version of the broker is [NEEDS SOURCE].

[FIGURE 1: architecture diagram, rendered from notes/REPORT_ARCHITECTURE_DIAGRAM_2026-12-04.mmd, pending]
"""


def git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


class CheckerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="check_report_"))
        cls.repo = cls.tmp / "repo"
        (cls.repo / "notes").mkdir(parents=True)
        git(cls.repo, "init", "-q")
        (cls.repo / "notes" / "SKEL.md").write_text(SKELETON, encoding="utf-8")
        (cls.repo / "notes" / "SRC.md").write_text(SRC, encoding="utf-8")
        (cls.repo / "notes" / "LONG.md").write_text("filler line\n" * 30, encoding="utf-8")
        git(cls.repo, "add", "notes/SKEL.md", "notes/SRC.md", "notes/LONG.md")
        git(cls.repo, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "-m", "fixture")
        (cls.repo / "notes" / "UNT.md").write_text(UNT, encoding="utf-8")  # untracked on purpose
        cls.good = cls.tmp / "good_report"
        cls.good.mkdir()
        (cls.good / "07.md").write_text(GOOD, encoding="utf-8")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    # helpers -----------------------------------------------------------------------------------
    def run_checker(self, report: Path):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = C.main([str(report), "--repo", str(self.repo), "--skeleton", "notes/SKEL.md"])
        return code, out.getvalue()

    def mutate(self, old: str, new: str, count: int = 1) -> Path:
        """Copy the passing report to a scratch folder and replace one piece of text in the copy."""
        scratch = Path(tempfile.mkdtemp(prefix="scratch_", dir=self.tmp))
        shutil.rmtree(scratch)
        shutil.copytree(self.good, scratch)
        f = scratch / "07.md"
        text = f.read_text(encoding="utf-8")
        self.assertEqual(text.count(old), count, "mutation target must exist: %r" % old)
        f.write_text(text.replace(old, new, 1), encoding="utf-8")
        return scratch

    def assert_fails(self, report: Path, fragment: str):
        code, out = self.run_checker(report)
        self.assertEqual(code, 1, out)
        self.assertIn(fragment, out)
        self.assertRegex(out, r"FAIL \S+07\.md:\d+: ")

    # baseline ----------------------------------------------------------------------------------
    def test_good_report_passes(self):
        code, out = self.run_checker(self.good)
        self.assertEqual(code, 0, out)
        self.assertIn("0 failure(s)", out)
        self.assertIn("notes/UNT.md is untracked", out)
        self.assertIn("[NEEDS SOURCE] and no tag", out)

    # the four mutations the task names ---------------------------------------------------------
    def test_mutation_change_one_number(self):
        self.assert_fails(self.mutate("479 messages in 1434 s in", "479 messages in 1435 s in"),
                          "number 1435 is in no cited line")

    def test_mutation_delete_a_tag(self):
        self.assert_fails(self.mutate(" <!-- src: SRC:2 -->", ""), "no src or calc tag")

    def test_mutation_add_because(self):
        self.assert_fails(self.mutate("The sender sends four features.",
                                      "The sender sends four features because it can."), "causal wording 'because'")

    def test_mutation_cite_a_line_that_lacks_the_number(self):
        self.assert_fails(self.mutate("<!-- src: SRC:2 -->", "<!-- src: SRC:3 -->"), "number 479 is in no cited line")

    # other rules -------------------------------------------------------------------------------
    def test_every_banned_phrase_fails(self):
        for phrase in C.BANNED:
            with self.subTest(phrase=phrase):
                self.assert_fails(self.mutate("The sender sends four features.",
                                              "The sender sends four features; this %s it." % phrase.upper()),
                                  "causal wording %r" % phrase)

    def test_unregistered_label_fails(self):
        self.assert_fails(self.mutate("CONSISTENT WITH", "NOT DECIDED"), "label 'NOT DECIDED'")

    def test_registered_labels_and_acronyms_pass(self):
        text = "Labels: " + ", ".join(sorted(C.LABELS)) + "; terms HTTP PATCH and NTP. <!-- src: SRC:3 -->"
        code, out = self.run_checker(self.mutate("The sender sends four features. <!-- src: SRC:6 -->", text))
        self.assertEqual(code, 0, out)

    def test_calc_result_unsourced_without_calc_fails(self):
        self.assert_fails(self.mutate("<!-- calc: 479 x 3.0 = 1437; src: SRC:2; SRC:5 -->", "<!-- src: SRC:2; SRC:5 -->"),
                          "number 1437 is in no cited line")

    def test_wrong_placeholder_fails(self):
        self.assert_fails(self.mutate("[ROOM LINE: STUDENT TO FILL IN]", "[ROOM LINE: student fills in]"),
                          "is not one of the registered ones")

    def test_needs_source_with_a_number_fails(self):
        self.assert_fails(self.mutate("the broker is [NEEDS SOURCE].", "the broker is 2.7 [NEEDS SOURCE]."),
                          "number 2.7 in a unit with no source")

    def test_spelled_out_number_is_checked(self):
        self.assert_fails(self.mutate("sends four features", "sends five features"), "number 5 is in no cited line")

    def test_tag_not_at_end_fails(self):
        self.assert_fails(self.mutate("The sender sends four features. <!-- src: SRC:6 -->",
                                      "The sender sends <!-- src: SRC:6 --> four features."), "not at the end")

    def test_table_row_without_tag_fails(self):
        self.assert_fails(self.mutate("sends every 3.0 s <!-- src: SRC:5 --> |", "sends every 3.0 s |"),
                          "no src or calc tag")

    def test_number_in_table_row_checked(self):
        self.assert_fails(self.mutate("sends every 3.0 s <!-- src: SRC:5 --> |", "sends every 4.0 s <!-- src: SRC:5 --> |"),
                          "number 4 is in no cited line")

    def test_calc_wrong_arithmetic_fails(self):
        self.assert_fails(self.mutate("479 x 3.0 = 1437;", "479 x 3.0 = 1438;"), "gives 1437.0, not 1438")

    def test_calc_input_not_in_source_fails(self):
        self.assert_fails(self.mutate("span 1437 s. <!-- calc: 479 x 3.0 = 1437;", "span 1916 s. <!-- calc: 479 x 4 = 1916;"),
                          "calc input 4 is in no cited line")

    def test_calc_without_sources_fails(self):
        self.assert_fails(self.mutate("<!-- calc: 479 x 3.0 = 1437; src: SRC:2; SRC:5 -->", "<!-- calc: 479 x 3.0 = 1437 -->"),
                          "calc tag names no sources")

    def test_unknown_key_fails(self):
        self.assert_fails(self.mutate("<!-- src: SRC:2 -->", "<!-- src: XYZ:2 -->"), "unknown key 'XYZ'")

    def test_line_outside_file_fails(self):
        self.assert_fails(self.mutate("<!-- src: SRC:2 -->", "<!-- src: SRC:99 -->"), "SRC:99 is outside the file")

    def test_pi_runs_never_read(self):
        self.assert_fails(self.mutate("<!-- src: SRC:2 -->", "<!-- src: notes/_pi_runs/x.jsonl:1 -->"),
                          "which is never opened")

    def test_reads_head_not_working_tree(self):
        src = self.repo / "notes" / "SRC.md"
        original = src.read_text(encoding="utf-8")
        try:
            src.write_text(original.replace("479", "480").replace("1434", "1435"), encoding="utf-8")
            code, out = self.run_checker(self.good)
            self.assertEqual(code, 0, out)  # HEAD still holds 479 and 1434
            code, out = self.run_checker(self.mutate("479 messages in", "480 messages in"))
            self.assertEqual(code, 1, out)  # a working-tree edit does not source a number
        finally:
            src.write_text(original, encoding="utf-8")

    def test_no_report_files_is_usage_error(self):
        empty = Path(tempfile.mkdtemp(prefix="empty_", dir=self.tmp))
        self.assertEqual(self.run_checker(empty)[0], 2)
        self.assertEqual(self.run_checker(self.tmp / "absent")[0], 2)

    # pure helpers ------------------------------------------------------------------------------
    def test_norm(self):
        self.assertEqual([C.norm(x) for x in ("0.50", "3.0", "04", "100", "0")], ["0.5", "3", "4", "100", "0"])

    def test_ignored_numbers(self):
        nums = C.prose_numbers("1. In Section 5.3, QI-1, B-C11, E10, v0, pi_0, Pi 3 and p95 there are 7 s.")
        self.assertEqual(nums, ["7"])

    def test_long_range_is_a_note_not_a_failure(self):
        code, out = self.run_checker(self.mutate("<!-- src: SRC:2 -->", "<!-- src: SRC:2; notes/LONG.md:1-26,28 -->"))
        self.assertEqual(code, 0, out)
        self.assertRegex(out, r"NOTE: \S+07\.md:5: pointer range notes/LONG\.md:1-26 \(26 lines\) is longer than 25 lines")
        code, out = self.run_checker(self.mutate("<!-- src: SRC:2 -->", "<!-- src: SRC:2; notes/LONG.md:1-25 -->"))
        self.assertEqual(code, 0, out)
        self.assertNotIn("pointer range", out)

    def test_parse_pointers(self):
        refs, errors = C.parse_pointers("SYN:96; BRM:44-46,50; twin/pi_staleness.py:51-52")
        self.assertEqual(errors, [])
        self.assertEqual(refs, [("SYN", [96]), ("BRM", [44, 45, 46, 50]), ("twin/pi_staleness.py", [51, 52])])

    def test_real_skeleton_keys_at_head(self):
        src = C.Sources(ROOT)
        for key in ("MAP", "UPD", "SYN", "BRM", "PRE", "SES", "SPEC", "STM", "DIAG"):
            self.assertIn(key, src.keys)
        self.assertEqual(src.keys["MAP"], "notes/REPORT_SOURCE_MAP_2026-12-04.md")
        self.assertIn("notes/PAPER_AND_APP_STUDY_2026-09-25.md", src.untracked)


if __name__ == "__main__":
    unittest.main()
