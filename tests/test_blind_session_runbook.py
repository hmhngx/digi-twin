"""Tests that notes/PI_BLIND_SESSION_RUNBOOK_2026-12-06.md says what the files say: every hash is the hash of the file beside it, the
timeline is the schedule file's, every option named in a command exists in the program it is given to, and the file lists agree.

Nothing here touches the Pi or notes/_pi_runs/. The runbook is plain text; these tests only read it and the repository's own files.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNBOOK = ROOT / "notes" / "PI_BLIND_SESSION_RUNBOOK_2026-12-06.md"
SCHEDULE = ROOT / "pi" / "stimulus_schedule.blind_2026-12-06.json"
TEXT = RUNBOOK.read_text(encoding="utf-8")


def raw_sha(rel: str) -> str:
    return hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()


def table_rows():
    return re.findall(r"^\| `([^`]+)` \| `([0-9a-f]{64})` \|", TEXT, re.M)


class HashTests(unittest.TestCase):
    def test_every_hash_in_the_table_is_the_hash_of_the_file_beside_it(self):
        rows = table_rows()
        self.assertEqual(len(rows), 8)
        for path, digest in rows:
            self.assertEqual(digest, raw_sha(path), path)

    def test_the_powershell_and_the_pi_blocks_repeat_the_table(self):
        rows = {(d, p) for p, d in table_rows()}
        lines = set(re.findall(r"^([0-9a-f]{64})  (\S+)$", TEXT, re.M))
        self.assertEqual(lines, rows)
        self.assertEqual(len(re.findall(r"^([0-9a-f]{64})  (\S+)$", TEXT, re.M)), 16)       # eight in each of the two blocks

    def test_the_copy_commands_name_exactly_the_files_of_the_table(self):
        names = {p for p, _ in table_rows()}
        copied = set()
        for m in re.finditer(r"^scp (.+) <PI_USER>@<PI_HOST>:~/digi-twin/(pi|twin)/$", TEXT, re.M):
            for item in m.group(1).split():
                copied.add(item)
        self.assertEqual(copied, names)

    def test_files_the_sender_and_the_logger_import_are_copied(self):
        names = {p for p, _ in table_rows()}
        self.assertIn("import proc_sampler", (ROOT / "pi" / "proc_logger.py").read_text(encoding="utf-8"))
        self.assertIn("pi/proc_sampler.py", names)
        self.assertIn("from twin import pi_protocol", (ROOT / "pi" / "pi_sender.py").read_text(encoding="utf-8"))
        self.assertTrue({"twin/__init__.py", "twin/pi_protocol.py", "pi/proc_logger.py"} <= names)


class TimelineTests(unittest.TestCase):
    def test_the_timeline_table_is_the_schedule_files(self):
        phases = json.loads(SCHEDULE.read_text(encoding="utf-8"))["phases"]
        want, t = [], 0
        for p in phases:
            want.append(("%d:%02d" % (t // 60, t % 60), p["name"]))
            t += p["duration_s"]
        want.append(("%d:%02d" % (t // 60, t % 60), "end"))
        got = re.findall(r"^\| (\d+:\d\d) \| (\w+) \| ", TEXT.split("**Step 1. The state of the Pi.**")[0].split("Its nominal timeline")[1], re.M)
        self.assertEqual(got, want)
        self.assertEqual(t, 3835)
        self.assertIn("3835 s (63.9 min)", TEXT)

    def test_the_time_limits_are_the_registered_ones(self):
        self.assertIn("5 hours after the start of your block", TEXT)
        self.assertIn("no later than 3 hours after the start of the block", TEXT)
        self.assertIn("never restarted", TEXT)
        self.assertIn("--dry-run", TEXT)


class CommandTests(unittest.TestCase):
    def src(self, rel):
        return (ROOT / rel).read_text(encoding="utf-8")

    def test_options_used_exist_in_the_programs(self):
        logger, stim, rx, tx = self.src("pi/proc_logger.py"), self.src("pi/stimulus.py"), self.src("twin/pi_receiver.py"), self.src("pi/pi_sender.py")
        for opt in ("--out", "--interval", "--hw", "--hw-every"):
            self.assertIn('"%s"' % opt, logger)
        for opt in ("--schedule", "--out", "--print-plan"):
            self.assertIn('"%s"' % opt, stim)
        for opt in ("--bind", "--dry-run"):
            self.assertIn('"%s"' % opt, rx)
        self.assertIn('"--receiver"', tx)
        self.assertIn("proc_logger.py --out blind_logger.jsonl --interval 3.0 --hw --hw-every 15", TEXT)
        self.assertIn("stimulus.py --schedule pi/stimulus_schedule.blind_2026-12-06.json --out stimulus_blind.jsonl", TEXT)
        self.assertIn("pi_sender.py --receiver http://<LAPTOP_IP>:8765", TEXT)
        self.assertIn("pi_receiver.py --bind <LAPTOP_IP> --dry-run", TEXT)
        self.assertEqual(float(re.search(r"DEFAULT_HW_EVERY_S\s*=\s*([0-9.]+)", self.src("pi/proc_sampler.py")).group(1)), 15.0)

    def test_the_scoring_command_uses_the_scorers_options(self):
        spec = importlib.util.spec_from_file_location("scorer_for_runbook_test", ROOT / "scripts" / "score_pi_blind_session.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules["scorer_for_runbook_test"] = mod
        spec.loader.exec_module(mod)
        opts = {o for a in mod.build_parser()._actions for o in a.option_strings if o.startswith("--")}
        cmd = re.search(r"score_pi_blind_session\.py (.+)\n", TEXT).group(1)
        used = set(re.findall(r"--[a-z-]+", cmd))
        self.assertEqual(used, {"--receiver", "--stimulus", "--logger", "--out-md", "--out-json"})
        self.assertTrue(used <= opts)
        self.assertIn("PI_BLIND_SESSION_RESULTS_2026-12-06.md", cmd)

    def test_the_two_file_lists_of_section_9_agree(self):
        sums = re.search(r"^sha256sum (stimulus_blind.+)$", TEXT, re.M).group(1).split()
        names = re.search(r"^\$names = (.+)$", TEXT, re.M).group(1)
        listed = re.findall(r"'([^']+)'", names)
        self.assertEqual(sorted(sums), sorted(listed))
        self.assertEqual(len(listed), 12)
        for must in ("stimulus_blind.jsonl", "blind_logger.jsonl", "sender_blind_stdout.log", "sender_blind_stderr.log", "pi_state_before_real.txt",
                     "pi_state_after_real.txt", "pi_facts_blind.txt"):
            self.assertIn(must, listed)

    def test_every_output_name_of_the_real_session_is_used_consistently(self):
        for name in ("sender_blind_stdout.log", "sender_blind_stderr.log", "blind_logger.jsonl", "stimulus_blind.jsonl"):
            self.assertGreaterEqual(TEXT.count(name), 3, name)

    def test_the_three_pre_registered_stops_are_in_the_runbook(self):
        for needle in ("thermal-limit", "SIGHUP", "5 more minutes", "no allowed restart"):
            self.assertIn(needle, TEXT)


class StyleTests(unittest.TestCase):
    def test_no_banned_words(self):
        text = re.sub(r"powershell", "", TEXT, flags=re.I).lower()          # the name of the shell and its code fences are the only "power"
        for word in ("validated", "proved", "power", "watts"):
            self.assertNotIn(word, text)

    def test_no_address_or_secret_values(self):
        self.assertIsNone(re.search(r"\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b", TEXT))
        self.assertIsNone(re.search(r"([0-9a-f]{2}[:-]){5}[0-9a-f]{2}", TEXT, re.I))
        self.assertNotIn("@gmail", TEXT)
        self.assertIn("<TOKEN>", TEXT.replace("<TOKEN>", "<TOKEN>"))


if __name__ == "__main__":
    unittest.main()
