"""The two rehearsal schedules of the thermal session, and the runbook that uses them.

pi/stimulus_schedule.thermal_rehearsal_cpu.json and pi/stimulus_schedule.thermal_rehearsal_mem.json are a two-minute
dress rehearsal of the real pair (pi/stimulus_schedule.thermal_cpu.json / thermal_mem.json): one cpu phase at 25 %,
one mem phase of 100 MiB, short idle phases, every phase fixed. They only check that two instances of pi/stimulus.py
start, log, finish and stop cleanly; their data are never used for a result. These tests read the files and run the
project's own parse_schedule / load_schedule / check_total / mem_verdict / main(--print-plan) / Stimulus against a
fake Pi; they start nothing real. The last class checks the hash tables and the commands of
notes/PI_THERMAL_SESSION_RUNBOOK_2026-10-31.md against the files on disk.
"""
from __future__ import annotations

import contextlib
import hashlib
import importlib.util
import io
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "pi" / "stimulus.py"
CPU_FILE = ROOT / "pi" / "stimulus_schedule.thermal_rehearsal_cpu.json"
MEM_FILE = ROOT / "pi" / "stimulus_schedule.thermal_rehearsal_mem.json"
REAL_CPU_FILE = ROOT / "pi" / "stimulus_schedule.thermal_cpu.json"
REAL_MEM_FILE = ROOT / "pi" / "stimulus_schedule.thermal_mem.json"
EXAMPLE_FILE = ROOT / "pi" / "stimulus_schedule.example.json"
RULES_NOTE = ROOT / "notes" / "PI_THERMAL_RULES_2026-10-31.md"
RUNBOOK = ROOT / "notes" / "PI_THERMAL_SESSION_RUNBOOK_2026-10-31.md"

_spec = importlib.util.spec_from_file_location("stimulus_thermal_rehearsal_under_test", SCRIPT)
M = importlib.util.module_from_spec(_spec)
sys.modules["stimulus_thermal_rehearsal_under_test"] = M
_spec.loader.exec_module(M)

MIB = 1024 * 1024
LOWEST_MEMAVAILABLE_KIB_RUN1 = 714868  # mem200_r2 in notes/_pi_runs/stimulus_pred1.jsonl (the lowest of the six mem phases)
TOTAL_S = 30 + 45 + 45  # idle start, the one hold, the rest after it
PHASE_NAMES = ["x00_c0_m0", "x01_c25_m100", "rest_x01"]


class Loaded:
    cpu = M.load_schedule(CPU_FILE)
    mem = M.load_schedule(MEM_FILE)
    real_cpu = M.load_schedule(REAL_CPU_FILE)
    real_mem = M.load_schedule(REAL_MEM_FILE)


class ParseTests(unittest.TestCase):
    def test_both_files_parse_with_the_projects_parser_and_each_lasts_120_s_in_3_phases(self):
        for plan in (Loaded.cpu, Loaded.mem):
            M.check_total(plan, None)  # raises ScheduleError above HARD_MAX_TOTAL_S
            self.assertEqual(M.total_duration(plan), TOTAL_S)
            self.assertEqual(TOTAL_S, 120)
            self.assertLess(M.total_duration(plan), M.HARD_MAX_TOTAL_S)
            self.assertEqual([p.name for p in plan], PHASE_NAMES)

    def test_the_raw_files_have_the_top_level_key_and_the_phase_keys_of_the_real_pair(self):
        example = json.loads(EXAMPLE_FILE.read_text(encoding="utf-8"))
        real = json.loads(REAL_CPU_FILE.read_text(encoding="utf-8"))
        for path in (CPU_FILE, MEM_FILE):
            raw = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(list(raw), list(example))
            self.assertEqual({k for p in raw["phases"] for k in p}, {k for p in real["phases"] for k in p})

    def test_the_cpu_file_has_exactly_one_cpu_phase_at_25_percent_and_idle_otherwise(self):
        cpu_phases = [p for p in Loaded.cpu if p.kind == "cpu"]
        self.assertEqual([(p.name, p.level) for p in cpu_phases], [("x01_c25_m100", 25)])
        self.assertEqual({p.kind for p in Loaded.cpu} - {"cpu"}, {"idle"})

    def test_the_mem_file_has_exactly_one_mem_phase_of_100_mib_and_idle_otherwise(self):
        mem_phases = [p for p in Loaded.mem if p.kind == "mem"]
        self.assertEqual([(p.name, p.level) for p in mem_phases], [("x01_c25_m100", 100)])
        self.assertEqual({p.kind for p in Loaded.mem} - {"mem"}, {"idle"})


class AlignmentTests(unittest.TestCase):
    def test_the_two_files_have_the_same_names_order_durations_groups_and_fixed_flags(self):
        self.assertEqual([(p.name, p.duration_s, p.group, p.fixed) for p in Loaded.cpu],
                         [(p.name, p.duration_s, p.group, p.fixed) for p in Loaded.mem])

    def test_the_first_phase_is_a_30_s_idle_start_in_both_files_and_the_hold_comes_second(self):
        for plan in (Loaded.cpu, Loaded.mem):
            self.assertEqual((plan[0].name, plan[0].kind, plan[0].level, plan[0].duration_s), ("x00_c0_m0", "idle", 0, 30))
            self.assertEqual((plan[1].name, plan[1].duration_s), ("x01_c25_m100", 45))
            self.assertNotEqual(plan[1].kind, "idle")

    def test_the_hold_is_followed_by_an_idle_rest_of_45_s_in_both_files_and_it_is_the_last_phase(self):
        for plan in (Loaded.cpu, Loaded.mem):
            self.assertEqual((plan[-1].name, plan[-1].kind, plan[-1].duration_s), ("rest_x01", "idle", 45))

    def test_the_rest_shares_the_group_of_its_hold_and_the_idle_start_has_a_group_of_its_own(self):
        for plan in (Loaded.cpu, Loaded.mem):
            self.assertEqual(plan[1].group, plan[2].group)
            self.assertNotEqual(plan[0].group, plan[1].group)
            self.assertTrue(all(p.group for p in plan))

    def test_every_phase_is_fixed_so_a_shuffle_seed_cannot_reorder_either_file(self):
        for plan in (Loaded.cpu, Loaded.mem):
            self.assertTrue(all(p.fixed for p in plan))
            for seed in (1, 2, 3, 2026):
                self.assertEqual(M.order_phases(plan, seed), plan)

    def test_at_the_hold_the_two_files_are_never_both_idle_and_at_the_other_phases_both_are(self):
        pairs = [(c.kind, m.kind) for c, m in zip(Loaded.cpu, Loaded.mem)]
        self.assertEqual(pairs, [("idle", "idle"), ("cpu", "mem"), ("idle", "idle")])


class NotTheRealPairTests(unittest.TestCase):
    def test_no_rehearsal_phase_name_is_a_phase_name_of_the_real_pair(self):
        real_names = {p.name for p in Loaded.real_cpu} | {p.name for p in Loaded.real_mem}
        self.assertEqual(real_names & set(PHASE_NAMES), set())

    def test_the_file_names_say_rehearsal_and_the_content_differs_from_the_real_pair(self):
        for path, real in ((CPU_FILE, REAL_CPU_FILE), (MEM_FILE, REAL_MEM_FILE)):
            self.assertIn("rehearsal", path.name)
            self.assertNotEqual(path.read_bytes(), real.read_bytes())

    def test_the_rehearsal_loads_are_not_heavier_than_the_lightest_real_loads(self):
        real_cpu_levels = {p.level for p in Loaded.real_cpu if p.kind == "cpu"}
        real_mem_levels = {p.level for p in Loaded.real_mem if p.kind == "mem"}
        self.assertLessEqual(max(p.level for p in Loaded.cpu if p.kind == "cpu"), min(real_cpu_levels))
        self.assertLess(max(p.level for p in Loaded.mem if p.kind == "mem"), min(real_mem_levels))


class SafetyTests(unittest.TestCase):
    def test_the_memory_request_passes_the_projects_reserve_check_at_the_lowest_memavailable_of_run_1(self):
        for p in Loaded.mem:
            if p.kind == "mem":
                self.assertIsNone(M.mem_verdict(LOWEST_MEMAVAILABLE_KIB_RUN1, p.level, M.DEFAULT_RESERVE_MIB), p.name)

    def test_the_memory_request_is_refused_when_memavailable_is_299_mib_so_the_check_is_real(self):
        self.assertIsNone(M.mem_verdict(300 * 1024, 100, M.DEFAULT_RESERVE_MIB))  # 300 - 100 = the 200 MiB reserve exactly
        self.assertIsNotNone(M.mem_verdict(299 * 1024, 100, M.DEFAULT_RESERVE_MIB))

    def test_cpu_levels_are_percent_between_0_and_100(self):
        self.assertTrue(all(0 <= p.level <= 100 for p in Loaded.cpu if p.kind == "cpu"))


class PrintPlanTests(unittest.TestCase):
    def fake_env(self):
        return World().env()

    def test_print_plan_accepts_both_files_and_prints_3_phases_and_a_total_of_120_s(self):
        for path in (CPU_FILE, MEM_FILE):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(M.main(["--schedule", str(path), "--print-plan"], env=self.fake_env()), 0)
            text = out.getvalue()
            self.assertIn("3 phases", text)
            self.assertIn("total 120 s", text)
            self.assertNotIn("WOULD BE REFUSED", text)


class FakePool:
    """Stands in for the worker processes: each 'worker' accrues level% of the elapsed fake time as CPU time."""

    def __init__(self, world, n_workers):
        self.world, self.n_workers = world, n_workers
        self.level, self.last = 0.0, world.t
        self.acc = [0.0] * n_workers
        self.levels = []
        self.stopped = 0

    def _settle(self):
        dt = self.world.t - self.last
        self.acc = [a + dt * self.level / 100.0 for a in self.acc]
        self.last = self.world.t

    def set_level(self, percent):
        self._settle()
        self.level = percent
        self.levels.append(percent)

    def cpu_seconds(self):
        self._settle()
        return list(self.acc)

    def pinned_cpus(self):
        return list(range(self.n_workers))

    def stop(self):
        self.stopped += 1


class World:
    """A fake Pi: a clock that only moves when the code sleeps, memory, a temperature, a worker pool."""

    def __init__(self, mem_available_kib=LOWEST_MEMAVAILABLE_KIB_RUN1):
        self.t = 0.0
        self.sleep_hooks = []
        self.mem_available_kib = mem_available_kib
        self.live_bytes = 0
        self.peak_bytes = 0
        self.alloc_sizes = []
        self.pools = []

    def sleep(self, seconds):
        self.t += seconds
        for hook in list(self.sleep_hooks):
            hook(self)

    def alloc(self, nbytes):
        self.live_bytes += nbytes
        self.peak_bytes = max(self.peak_bytes, self.live_bytes)
        self.alloc_sizes.append(nbytes)
        return ("buf", nbytes)

    def release(self, buf):
        self.live_bytes -= buf[1]

    def make_pool(self, n_workers):
        pool = FakePool(self, n_workers)
        self.pools.append(pool)
        return pool

    def env(self):
        return M.Env(
            now_ms=lambda: 1_791_000_000_000 + int(round(self.t * 1000)),
            mono_ns=lambda: 5_000_000_000_000 + int(round(self.t * 1e9)),
            sleep=self.sleep,
            read_mem_available_kib=lambda: self.mem_available_kib - self.live_bytes // 1024,
            read_vmrss_kib=lambda: 17024 + self.live_bytes // 1024,
            read_temp_c=lambda: 48.3,
            alloc=self.alloc,
            release=self.release,
            make_pool=self.make_pool,
            n_cpus=4,
        )


def simulate(path, stop_at_s=None):
    """Runs the project's Stimulus on a fake Pi; stop_at_s: a SIGINT arrives once the fake clock reaches it."""
    world = World()
    events = []
    plan = M.load_schedule(path)
    stim = M.Stimulus(plan, events.append, world.env(), seed=None)
    if stop_at_s is not None:
        world.sleep_hooks.append(lambda w: stim.request_stop("SIGINT") if w.t >= stop_at_s else None)
    reason = stim.run()
    return world, events, reason


def of_type(events, kind):
    return [e for e in events if e["type"] == kind]


class SimulatedRunTests(unittest.TestCase):
    """What the Pi code does with these files, on a fake Pi (the real Pi is not touched)."""

    def test_the_cpu_file_runs_to_completion_with_four_workers_and_logs_the_25_percent_hold(self):
        world, events, reason = simulate(CPU_FILE)
        self.assertEqual(reason, "completed")
        self.assertEqual([e["type"] for e in events], ["start"] + ["phase_start", "phase_end"] * 3 + ["end"])
        start, end = events[0], events[-1]
        self.assertEqual((start["n_workers"], start["total_s"], start["order"]), (4, 120, PHASE_NAMES))
        self.assertEqual((end["reason"], end["phases_completed"]), ("completed", 3))
        self.assertEqual([e["status"] for e in of_type(events, "phase_end")], ["completed"] * 3)
        self.assertEqual(world.pools[0].levels, [0, 25, 0, 0])  # idle, hold, rest, and the reset to 0 when the run ends
        self.assertEqual(world.pools[0].stopped, 1)
        hold = of_type(events, "phase_end")[1]
        self.assertEqual(hold["name"], "x01_c25_m100")
        self.assertAlmostEqual(hold["achieved_total_percent"], 25.0, places=6)
        self.assertAlmostEqual(hold["wall_s"], 45.0, places=6)

    def test_the_mem_file_runs_to_completion_without_workers_and_holds_100_mib_then_frees_it(self):
        world, events, reason = simulate(MEM_FILE)
        self.assertEqual(reason, "completed")
        self.assertEqual([e["type"] for e in events], ["start"] + ["phase_start", "phase_end"] * 3 + ["end"])
        self.assertEqual(events[0]["n_workers"], 0)
        self.assertEqual(world.pools, [])
        self.assertEqual(world.alloc_sizes, [100 * MIB])
        self.assertEqual(world.peak_bytes, 100 * MIB)
        self.assertEqual(world.live_bytes, 0)
        hold = of_type(events, "phase_end")[1]
        self.assertEqual((hold["name"], hold["mem_alloc_mib"], hold["status"]), ("x01_c25_m100", 100, "completed"))
        self.assertGreater(hold["vmrss_kib_mid"], 17024)
        self.assertEqual(events[-1]["reason"], "completed")

    def test_a_sigint_during_the_hold_ends_each_instance_cleanly_with_the_hold_interrupted(self):
        for path in (CPU_FILE, MEM_FILE):
            world, events, reason = simulate(path, stop_at_s=40)
            self.assertEqual(reason, "SIGINT", path.name)
            ends = of_type(events, "phase_end")
            self.assertEqual([(e["name"], e["status"]) for e in ends], [("x00_c0_m0", "completed"), ("x01_c25_m100", "interrupted")])
            self.assertEqual([e["name"] for e in of_type(events, "phase_start")], PHASE_NAMES[:2])  # the rest never starts
            self.assertEqual((events[-1]["type"], events[-1]["reason"], events[-1]["phases_completed"]), ("end", "SIGINT", 1))
            self.assertEqual(world.live_bytes, 0, path.name)
            for pool in world.pools:
                self.assertEqual((pool.level, pool.stopped), (0, 1), path.name)
            self.assertLess(ends[1]["wall_s"], 45, path.name)  # the hold was cut short, not run to its end
            self.assertLess(world.t, 50, path.name)  # the fake clock stopped at the signal (47 s), not at 75 s

    def test_both_instances_share_no_state_in_the_code_so_a_run_of_one_does_not_change_the_other(self):
        _, first, _ = simulate(CPU_FILE)
        _, second, _ = simulate(MEM_FILE)
        _, again, _ = simulate(CPU_FILE)
        self.assertEqual([e["type"] for e in first], [e["type"] for e in again])
        self.assertEqual([e.get("name") for e in first], [e.get("name") for e in again])
        self.assertEqual(len(second), len(first))


# --------------------------------------------------------------------------
# The rules note amendments and the runbook
# --------------------------------------------------------------------------
PI_BOUND = [
    "pi/stimulus.py",
    "pi/pi_sender.py",
    "twin/__init__.py",
    "twin/pi_protocol.py",
    "pi/stimulus_schedule.thermal_cpu.json",
    "pi/stimulus_schedule.thermal_mem.json",
    "pi/stimulus_schedule.thermal_rehearsal_cpu.json",
    "pi/stimulus_schedule.thermal_rehearsal_mem.json",
]
RULES_NOTE_REL = "notes/PI_THERMAL_RULES_2026-10-31.md"
OLD_RULES_HASH = "b05e699aab2905606c10e765c1790c35551d5d23093d8032a00ef34879ed019c"  # before the amendments of 2026-10-31


def sha256_of(rel):
    return hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()


class RulesAmendmentTests(unittest.TestCase):
    def text(self):
        self.assertTrue(RULES_NOTE.exists(), RULES_NOTE)
        return RULES_NOTE.read_text(encoding="utf-8")

    def split(self):
        text = self.text()
        marker = "\n## Amendments"
        self.assertEqual(text.count(marker), 1)
        body, _, amendments = text.partition(marker)
        return body, amendments

    def test_the_amendments_section_is_the_last_section_and_says_no_new_session_data_exists(self):
        _, amendments = self.split()
        self.assertNotIn("\n## ", amendments)
        self.assertIn("No new-session data exists", amendments)

    def test_each_amendment_gives_old_text_new_text_and_a_time(self):
        _, amendments = self.split()
        for key in ("A1", "A2", "A3", "A4", "A5", "A6"):
            block = re.search(r"\n### %s\b(.*?)(?=\n### A\d|\Z)" % key, amendments, re.S)
            self.assertIsNotNone(block, key)
            for label in ("Old text", "New text", "Time"):
                self.assertIn(label, block.group(1), "%s lacks %s" % (key, label))

    def test_the_old_file_hash_is_recorded_and_the_new_one_is_not_claimed_inside_the_file(self):
        _, amendments = self.split()
        self.assertIn(OLD_RULES_HASH, amendments)
        self.assertNotEqual(sha256_of(RULES_NOTE_REL), OLD_RULES_HASH)
        self.assertNotIn(sha256_of(RULES_NOTE_REL), self.text())  # a file cannot contain its own hash

    def test_the_body_carries_the_new_wording(self):
        body, _ = self.split()
        self.assertIn("two ordinary SSH windows", body)
        self.assertNotIn("terminal-multiplexer", body)
        self.assertNotIn("memory use", body)
        self.assertIn("memory held (resident)", body)
        self.assertNotIn("in-sample", body.replace("not in-sample", ""))
        for key in ("A1", "A2", "A3", "A4", "A5", "A6"):
            self.assertRegex(body, r"\(%s[):]" % key)  # the marker of the in-place edit, "(A1)" or "(A5: ..."
        for phrase in ("so the training cells are not in-sample",                        # A1
                       "its number is printed as ungrouped",                             # A1
                       "**If the CPU instance does not complete (A2).**",                # A2
                       "the primary Q1 cell is reported empty or partial as it is",      # A2
                       "No hold is re-run, and no threshold",                            # A2
                       "is not evidence against C",                                      # A3
                       "it is not a free what-if",                                       # A4
                       "the Pi has no tmux",                                             # A5
                       "memory held (resident)"):                                        # A6
            self.assertIn(phrase, body, phrase)

    def test_the_first_lines_still_say_no_new_session_data_exists(self):
        head = "\n".join(self.text().splitlines()[:6]).lower()
        self.assertIn("no new-session data", head)


class RunbookTests(unittest.TestCase):
    HASH_ROW = re.compile(r"^\|\s*`([^`]+)`\s*\|\s*`([0-9a-f]{64})`\s*\|", re.M)
    SUMS_LINE = re.compile(r"^([0-9a-f]{64})  (\S+)$", re.M)
    FENCE = re.compile(r"^```", re.M)

    def text(self):
        self.assertTrue(RUNBOOK.exists(), "the runbook is missing: %s" % RUNBOOK)
        return RUNBOOK.read_text(encoding="utf-8")

    def test_the_hash_table_lists_exactly_the_pi_bound_files_and_the_rules_note_with_their_real_hashes(self):
        rows = self.HASH_ROW.findall(self.text())
        self.assertEqual(sorted(path for path, _ in rows), sorted(PI_BOUND + [RULES_NOTE_REL]))
        for path, digest in rows:
            self.assertEqual(digest, sha256_of(path), path)

    def test_every_sha256_in_the_runbook_is_the_real_hash_of_the_file_named_beside_it(self):
        text = self.text()
        pairs = self.SUMS_LINE.findall(text)
        self.assertGreaterEqual(len(pairs), 2 * len(PI_BOUND))  # the laptop here-string and the Pi heredoc
        for digest, path in pairs:
            self.assertEqual(digest, sha256_of(path), path)
        for path in PI_BOUND:
            self.assertGreaterEqual([p for _, p in pairs].count(path), 2, path)
        known = {sha256_of(p) for p in PI_BOUND + [RULES_NOTE_REL]} | {OLD_RULES_HASH}  # the old hash is quoted beside the new one
        for digest in re.findall(r"\b[0-9a-f]{64}\b", text):
            self.assertIn(digest, known)

    def test_every_fenced_command_block_is_followed_by_a_what_you_should_see_line(self):
        lines = self.text().splitlines()
        fences = [i for i, line in enumerate(lines) if line.startswith("```")]
        self.assertEqual(len(fences) % 2, 0)
        self.assertGreaterEqual(len(fences) // 2, 25)
        for closing in fences[1::2]:
            following = [line for line in lines[closing + 1:closing + 4] if line.strip()]
            self.assertTrue(following and following[0].startswith("What you should see"),
                            "line %d: no 'What you should see' line after the block" % (closing + 1))

    def test_no_address_hardware_id_user_name_path_or_token_is_written_in_the_runbook(self):
        text = self.text()
        self.assertIsNone(re.search(r"\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b", text))
        self.assertIsNone(re.search(r"\b(?:[0-9a-fA-F]{2}[:-]){5}[0-9a-fA-F]{2}\b", text))
        self.assertNotIn("minhh", text.lower())
        self.assertNotIn("c:\\users", text.lower())
        self.assertNotIn(".env", text.replace("not .env", ""))  # the runbook never opens .env
        for candidate in re.findall(r"[A-Za-z0-9_-]{40,}", text):
            self.assertRegex(candidate, r"^[0-9a-f]{64}$")  # only the SHA-256 digests are that long
        self.assertIsNone(re.search(r"PI_SHARED_TOKEN\s*=\s*(?!Read-Host)\S", text))  # never a token value on a command line
        for placeholder in ("<LAPTOP_IP>", "<PI_IP>", "<PI_USER>", "<PI_HOST>", "<TOKEN>"):
            self.assertIn(placeholder, text)

    def stimulus_commands(self):
        return [line.strip() for line in self.text().splitlines() if "pi/stimulus.py" in line and line.strip().startswith("python3")]

    def test_every_real_stimulus_command_has_its_own_out_name_and_changes_no_safety_setting(self):
        commands = [c for c in self.stimulus_commands() if "--print-plan" not in c]
        self.assertGreaterEqual(len(commands), 4)  # rehearsal cpu and mem (twice: to the end, and stopped) + real cpu and mem
        outs = []
        for command in commands:
            match = re.search(r"--out (\S+)", command)
            self.assertIsNotNone(match, command)
            outs.append(match.group(1))
            for forbidden in ("--shuffle-seed", "--no-thermal-guard", "--max-temp-c", "--reserve-mib", "--workers", "--max-total-s"):
                self.assertNotIn(forbidden, command)
        self.assertEqual(len(outs), len(set(outs)))

    def test_the_real_cpu_and_mem_instances_run_the_real_files_and_the_rehearsals_run_the_rehearsal_files(self):
        commands = [c for c in self.stimulus_commands() if "--print-plan" not in c]
        for command in commands:
            schedule = re.search(r"--schedule (\S+)", command).group(1)
            out = re.search(r"--out (\S+)", command).group(1)
            self.assertEqual("rehearsal" in schedule, "rehearsal" in out, command)
            self.assertEqual("cpu" in schedule, "cpu" in out, command)
            self.assertEqual("mem" in schedule, "mem" in out, command)
        real = [c for c in commands if "rehearsal" not in c]
        self.assertEqual(len(real), 2)
        self.assertIn("thermal_cpu.json", real[0])
        self.assertIn("thermal_mem.json", real[1])

    def test_the_print_plan_of_both_real_schedules_is_in_the_runbook_and_is_meant_for_the_pi(self):
        text = self.text()
        for name in ("thermal_cpu", "thermal_mem"):
            self.assertIn("--schedule pi/stimulus_schedule.%s.json --print-plan" % name, text)

    def test_the_runbook_says_in_its_first_lines_that_it_is_not_run_and_no_new_session_data_exists(self):
        head = "\n".join(self.text().splitlines()[:8]).lower()
        self.assertIn("no new-session data", head)
        self.assertIn("not run", head)

    def test_code_derived_statements_about_the_pi_are_marked_read_from_the_code_not_tested(self):
        self.assertGreaterEqual(self.text().count("Read from the code, not tested"), 10)

    def test_every_what_you_should_see_line_says_where_the_statement_comes_from(self):
        tags = ("Seen", "Read from the code, not tested", "Not tested on this Pi", "As in the bring-up runbook")
        lines = [line for line in self.text().splitlines() if line.startswith("What you should see")]
        self.assertGreaterEqual(len(lines), 25)
        for line in lines:
            self.assertTrue(any(tag in line for tag in tags), "no provenance tag in: " + line[:100])

    def test_the_timeline_table_matches_the_start_offsets_of_the_real_cpu_schedule(self):
        offsets, t = {}, 0
        for phase in Loaded.real_cpu:
            offsets[phase.name] = t
            t += phase.duration_s
        offsets["end"] = t
        rows = re.findall(r"^\|\s*(\d+):(\d{2})\s*\|\s*(\w+)\s*\|", self.text(), re.M)
        self.assertGreaterEqual(len(rows), 8)
        self.assertEqual({name for _, _, name in rows} & {"h13_c100_m200", "h14_c100_m400", "end"}, {"h13_c100_m200", "h14_c100_m400", "end"})
        for minutes, seconds, name in rows:
            self.assertEqual(int(minutes) * 60 + int(seconds), offsets[name], name)

    def test_the_log_check_helper_in_the_runbook_runs_on_logs_of_a_fake_pi_and_reports_what_the_runbook_says(self):
        text = self.text()
        match = re.search(r"<<'PY'\n(.*?)\nPY\n", text, re.S)
        self.assertIsNotNone(match)
        code = match.group(1)
        import subprocess
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            paths = {}
            for tag, stop in (("done", None), ("stopped", 47)):
                for kind, path, shift_ms in (("cpu", CPU_FILE, 0), ("mem", MEM_FILE, 2300)):
                    _, events, _ = simulate(path, stop_at_s=stop)
                    target = Path(tmp) / ("%s_%s.jsonl" % (tag, kind))
                    with open(target, "w", encoding="utf-8") as handle:
                        for event in events:
                            event = dict(event, t_epoch_ms=event["t_epoch_ms"] + shift_ms)
                            handle.write(json.dumps(event, separators=(",", ":")) + "\n")
                    paths[(tag, kind)] = str(target)

            def run(tag):
                result = subprocess.run([sys.executable, "-", paths[(tag, "cpu")], paths[(tag, "mem")]], input=code,
                                        capture_output=True, text=True, timeout=60)
                self.assertEqual(result.returncode, 0, result.stderr)
                return result.stdout

            done = run("done")
            self.assertEqual(done.count("end: completed, phases_completed=3"), 2)
            self.assertIn("events: end=1 phase_end=3 phase_start=3 start=1", done)
            self.assertIn("n_workers=4", done)
            self.assertIn("pinned_cpus=[0, 1, 2, 3]", done)
            self.assertIn("n_workers=0", done)
            self.assertIn("vmrss_kib_baseline=17024", done)
            self.assertIn("achieved_total_percent=25.00", done)
            self.assertIn("mem_alloc_mib=100", done)
            self.assertIn("start gap, first phase_start of the second file minus the first file: 2.300 s", done)
            self.assertNotIn("!!", done)
            stopped = run("stopped")
            self.assertEqual(stopped.count("end: SIGINT, phases_completed=1"), 2)
            self.assertEqual(stopped.count("interrupted"), 2)
            self.assertNotIn("rest_x01", stopped)


class RunbookAnswersOf2026_11_01Tests(unittest.TestCase):
    """The student's answers of 2026-11-01 (1: the one restart in the idle start, 3: the operational start temperature,
    5: --dry-run), written into the runbook. They are runbook procedure, not rules: the rules note is unchanged."""

    def text(self):
        return RUNBOOK.read_text(encoding="utf-8")

    def section(self, start, end):
        text = self.text()
        self.assertEqual(text.count(start), 1, start)
        self.assertEqual(text.count(end), 1, end)
        return text.split(start, 1)[1].split(end, 1)[0]

    def step6(self):
        return self.section("**Step 6. Check the gap, at once (window L).**", "**Step 7. While it runs")

    def step1(self):
        return self.section("**Step 1. The state of the Pi.**", "**Step 2. The receiver, live")

    def step2(self):
        return self.section("**Step 2. The receiver, live", "**Step 3. The sender (window S).**")

    # --- answer 1: the idle-start restart -------------------------------------------------------------------------
    def test_step_6_allows_the_restart_once_and_only_while_nothing_but_the_idle_start_has_run(self):
        step = self.step6()
        for phrase in ("allowed once", "only while nothing but the 300 s idle start has run",
                       "start gap is over 15 s or a log is missing"):
            self.assertIn(phrase, step, phrase)

    def test_step_6_keeps_and_reports_the_aborted_logs_and_names_the_restart_logs_with_2(self):
        step = self.step6()
        self.assertIn("Keep and report the aborted logs", step)
        self.assertIn("stimulus_thermal_cpu_2.jsonl", step)
        self.assertIn("stimulus_thermal_mem_2.jsonl", step)

    def test_step_6_says_that_a_second_gap_over_15_s_is_not_restarted_and_is_reported_misaligned_q1_scored_q2_not(self):
        step = self.step6()
        self.assertIn("do not restart again", step)
        self.assertIn("let the session run", step)
        self.assertIn("misaligned", step)
        self.assertIn("Q1 is still scored", step)
        self.assertIn("Q2 is not", step)

    def test_step_6_says_it_is_a_runbook_procedure_not_a_rule_and_that_the_scorer_is_given_the_log_names(self):
        step = self.step6()
        self.assertIn("runbook procedure, not a rule", step)
        self.assertIn("the scorer is given the log names explicitly", step)
        self.assertIn("_2", step)
        self.assertNotIn("my proposal", step)
        self.assertNotIn("is not in the rules", step)

    def test_the_rule_list_and_section_9_agree_with_step_6_about_the_one_restart(self):
        text = self.text()
        rules_list = self.section("## 0. Rules to keep", "## 1. What you need")
        self.assertIn("The one allowed restart is in section 7, step 6", rules_list)
        self.assertIn("only while nothing but the 300 s idle start has run", rules_list)
        copy_back = self.section("## 9. Copy the logs back", "## 10. Shutdown and clean-up")
        self.assertIn("--stimulus-cpu", copy_back)
        self.assertIn("--stimulus-mem", copy_back)
        self.assertIn("aborted", copy_back)
        self.assertGreaterEqual(text.count("_2.jsonl"), 4)

    # --- answer 3: the operational start temperature -----------------------------------------------------------
    def test_the_start_temperature_criterion_is_52_0_c_with_five_minute_rereads_for_up_to_20_minutes(self):
        step = self.step1()
        for phrase in ("52.0 C or lower", "re-read every 5 minutes", "up to 20 minutes", "start anyway", "write the temperature down"):
            self.assertIn(phrase, step, phrase)

    def test_the_start_temperature_criterion_is_marked_operational_and_not_a_scoring_rule_and_gives_its_reason(self):
        step = self.step1()
        self.assertIn("operational start criterion", step)
        self.assertIn("not a scoring rule", step)
        for number in ("47.774", "49.388", "50.464", "three sensor steps", "80 C"):
            self.assertIn(number, step, number)

    def test_the_old_suggestion_about_starting_near_the_idle_start_of_run_1_is_gone_and_the_ten_minute_wait_is_a_step(self):
        text = self.text()
        self.assertNotIn("start the real session only when it is near the idle start of run 1", text)
        self.assertNotIn("My suggestion, not a rule: wait ten minutes", text)
        after = self.section("After the rehearsal, wait before the real session", "## 7. The real session")
        self.assertIn("wait ten minutes", after.lower())
        self.assertIn("52.0 C", after)
        self.assertIn("step 1 of section 7", after)

    def test_the_rereads_of_step_1_use_new_tags_and_their_state_files_are_copied_back(self):
        self.assertIn("before_real_2", self.step1())
        copy_back = self.section("## 9. Copy the logs back", "## 10. Shutdown and clean-up")
        self.assertIn("pi_state_before_real_", copy_back)

    # --- answer 5: --dry-run only when Ditto cannot be reached -------------------------------------------------
    def test_dry_run_is_allowed_only_if_ditto_cannot_be_reached_decided_before_step_2_and_never_during_the_session(self):
        step = self.step2()
        for phrase in ("only if Ditto cannot be reached", "decide before step 2", "never during the session", "not live"):
            self.assertIn(phrase, step, phrase)
        self.assertNotIn("If you would rather not use Ditto in this session", step)

    def test_nothing_in_the_cluster_is_started_stopped_or_changed_beyond_the_documented_bring_up(self):
        step = self.step2()
        self.assertIn("Start, stop or change nothing in the cluster beyond the documented bring-up", step)

    def test_not_live_is_on_the_list_of_things_to_write_down(self):
        text = self.text()
        self.assertEqual(text.count("## 12. What to write down with the session"), 1)
        self.assertIn("not live", text.split("## 12. What to write down with the session", 1)[1])


if __name__ == "__main__":
    unittest.main()
