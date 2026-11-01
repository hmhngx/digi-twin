"""The two aligned schedules of the thermal session (notes/PI_THERMAL_RULES_2026-10-31.md).

pi/stimulus_schedule.thermal_cpu.json holds only cpu and idle phases and pi/stimulus_schedule.thermal_mem.json
only mem and idle phases; two instances of pi/stimulus.py run them at the same time. These tests read the files
and the rules note; they start nothing. The project's own parse_schedule / load_schedule / check_total /
mem_verdict / main(--print-plan) are used, never a re-implementation.
"""
from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "pi" / "stimulus.py"
CPU_FILE = ROOT / "pi" / "stimulus_schedule.thermal_cpu.json"
MEM_FILE = ROOT / "pi" / "stimulus_schedule.thermal_mem.json"
NOTE = ROOT / "notes" / "PI_THERMAL_RULES_2026-10-31.md"

_spec = importlib.util.spec_from_file_location("stimulus_thermal_schedules_under_test", SCRIPT)
M = importlib.util.module_from_spec(_spec)
sys.modules["stimulus_thermal_schedules_under_test"] = M
_spec.loader.exec_module(M)

HOLD_S = 300
REST_S = 120
FINAL_REST_S = 300
TOTAL_S = 300 + 14 * HOLD_S + 13 * REST_S + FINAL_REST_S  # idle_start, 14 more holds, 13 rests, the final rest = 6360
LOWEST_MEMAVAILABLE_KIB_RUN1 = 714868  # mem200_r2 in notes/_pi_runs/stimulus_pred1.jsonl (the lowest of the six mem phases)

# The pre-registered order: CPU level ascending; inside a CPU group the memory levels are rotated (so that no
# memory level is always first or always last); the hottest hold, (100 % cpu, 400 MiB), is last.
EXPECTED_ORDER = [
    (0, 0), (0, 200), (0, 400),
    (25, 0), (25, 200), (25, 400),
    (50, 200), (50, 400), (50, 0),
    (75, 400), (75, 0), (75, 200),
    (100, 0), (100, 200), (100, 400),
]
N_TRAIN = 13  # holds h00..h12 and their rests are training; h13 and h14 (and their rests) are test


def level_of(phase):
    return phase.level if phase.kind != "idle" else 0


class Loaded:
    cpu = M.load_schedule(CPU_FILE)
    mem = M.load_schedule(MEM_FILE)

    @classmethod
    def holds(cls):
        """[(name, cpu_level, mem_level, duration_s)] for the hold phases (names start with 'h' and two digits)."""
        out = []
        for c, m in zip(cls.cpu, cls.mem):
            if re.match(r"h\d\d_", c.name):
                out.append((c.name, level_of(c), level_of(m), c.duration_s))
        return out


class ParseTests(unittest.TestCase):
    def test_both_files_parse_with_the_projects_parser_and_each_total_is_6360_s_under_the_hard_cap(self):
        for plan in (Loaded.cpu, Loaded.mem):
            M.check_total(plan, None)  # raises ScheduleError above HARD_MAX_TOTAL_S
            self.assertEqual(M.total_duration(plan), TOTAL_S)
            self.assertLess(M.total_duration(plan), M.HARD_MAX_TOTAL_S)
            self.assertEqual(len(plan), 29)  # 15 holds + 14 rests

    def test_the_raw_files_have_the_top_level_key_of_the_example_schedule(self):
        example = json.loads((ROOT / "pi" / "stimulus_schedule.example.json").read_text(encoding="utf-8"))
        for path in (CPU_FILE, MEM_FILE):
            raw = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(list(raw), list(example))

    def test_the_cpu_file_has_only_cpu_and_idle_phases_and_the_mem_file_only_mem_and_idle(self):
        self.assertEqual({p.kind for p in Loaded.cpu} - {"idle"}, {"cpu"})
        self.assertEqual({p.kind for p in Loaded.mem} - {"idle"}, {"mem"})
        self.assertTrue(any(p.kind == "cpu" for p in Loaded.cpu))
        self.assertTrue(any(p.kind == "mem" for p in Loaded.mem))


class AlignmentTests(unittest.TestCase):
    def test_the_two_files_have_the_same_names_order_durations_groups_and_fixed_flags(self):
        self.assertEqual([(p.name, p.duration_s, p.group, p.fixed) for p in Loaded.cpu],
                         [(p.name, p.duration_s, p.group, p.fixed) for p in Loaded.mem])

    def test_the_first_phase_of_both_files_is_the_same_300_s_idle_start_at_offset_zero(self):
        for plan in (Loaded.cpu, Loaded.mem):
            self.assertEqual((plan[0].name, plan[0].kind, plan[0].duration_s), ("h00_c0_m0", "idle", 300))

    def test_every_rest_is_idle_in_both_files_and_is_120_s_except_the_final_one_of_300_s(self):
        rests = [(c, m) for c, m in zip(Loaded.cpu, Loaded.mem) if c.name.startswith("rest_")]
        self.assertEqual(len(rests), 14)
        for c, m in rests:
            self.assertEqual((c.kind, m.kind), ("idle", "idle"))
        self.assertEqual([c.duration_s for c, _ in rests], [REST_S] * 13 + [FINAL_REST_S])

    def test_the_last_phase_is_the_final_rest_and_it_follows_the_last_hold(self):
        self.assertEqual(Loaded.cpu[-1].name, "rest_h14")
        self.assertEqual(Loaded.cpu[-2].name, "h14_c100_m400")

    def test_every_phase_is_fixed_so_a_shuffle_seed_cannot_reorder_either_file(self):
        for plan in (Loaded.cpu, Loaded.mem):
            self.assertTrue(all(p.fixed for p in plan))
            for seed in (1, 2, 3, 2026):
                self.assertEqual(M.order_phases(plan, seed), plan)


class DesignTests(unittest.TestCase):
    def test_the_holds_are_the_15_cpu_by_memory_combinations_in_the_pre_registered_order(self):
        holds = Loaded.holds()
        self.assertEqual([(c, m) for _, c, m, _ in holds], EXPECTED_ORDER)
        self.assertEqual(sorted(EXPECTED_ORDER), sorted((c, m) for c in (0, 25, 50, 75, 100) for m in (0, 200, 400)))
        for index, (name, c, m, _) in enumerate(holds):
            self.assertEqual(name, "h%02d_c%d_m%d" % (index, c, m))

    def test_each_hold_lasts_300_s(self):
        self.assertEqual({d for _, _, _, d in Loaded.holds()}, {HOLD_S})

    def test_the_cpu_level_never_decreases_from_one_hold_to_the_next(self):
        levels = [c for _, c, _, _ in Loaded.holds()]
        self.assertEqual(levels, sorted(levels))

    def test_the_hottest_hold_is_last_it_has_the_highest_cpu_and_the_highest_memory_of_all_holds(self):
        holds = Loaded.holds()
        last = holds[-1]
        self.assertEqual((last[1], last[2]), (100, 400))
        self.assertEqual(max(c for _, c, _, _ in holds), 100)
        self.assertEqual(max(m for _, _, m, _ in holds), 400)
        self.assertEqual([h for h in holds if (h[1], h[2]) == (100, 400)], [last])

    def test_inside_the_three_middle_cpu_groups_each_memory_level_takes_each_position_once(self):
        by_cpu = {}
        for _, c, m, _ in Loaded.holds():
            by_cpu.setdefault(c, []).append(m)
        for position in range(3):
            self.assertEqual(sorted(by_cpu[level][position] for level in (25, 50, 75)), [0, 200, 400])
        self.assertEqual(by_cpu[0], [0, 200, 400])
        self.assertEqual(by_cpu[100], [0, 200, 400])

    def test_the_split_is_by_group_13_training_holds_then_2_test_holds_in_the_100_percent_group(self):
        holds = Loaded.holds()
        self.assertEqual(len(holds), 15)
        self.assertEqual([(c, m) for _, c, m, _ in holds[N_TRAIN:]], [(100, 200), (100, 400)])
        self.assertEqual([(c, m) for _, c, m, _ in holds[:N_TRAIN]][-1], (100, 0))


class SafetyTests(unittest.TestCase):
    def test_every_memory_request_passes_the_projects_reserve_check_at_the_lowest_memavailable_of_run_1(self):
        for plan in (Loaded.mem,):
            for p in plan:
                if p.kind == "mem":
                    self.assertIsNone(M.mem_verdict(LOWEST_MEMAVAILABLE_KIB_RUN1, p.level, M.DEFAULT_RESERVE_MIB), p.name)

    def test_the_largest_request_the_reserve_allows_at_that_memavailable_is_498_mib_and_499_is_refused(self):
        self.assertAlmostEqual(LOWEST_MEMAVAILABLE_KIB_RUN1 / 1024.0 - M.DEFAULT_RESERVE_MIB, 498.113, places=3)
        self.assertIsNone(M.mem_verdict(LOWEST_MEMAVAILABLE_KIB_RUN1, 498, M.DEFAULT_RESERVE_MIB))
        self.assertIsNotNone(M.mem_verdict(LOWEST_MEMAVAILABLE_KIB_RUN1, 499, M.DEFAULT_RESERVE_MIB))

    def test_the_memory_levels_leave_at_least_90_mib_of_slack_under_the_largest_allowed_request(self):
        largest = max(p.level for p in Loaded.mem if p.kind == "mem")
        self.assertLessEqual(largest, LOWEST_MEMAVAILABLE_KIB_RUN1 / 1024.0 - M.DEFAULT_RESERVE_MIB - 90)

    def test_cpu_levels_are_percent_of_four_workers_and_none_is_above_100(self):
        self.assertTrue(all(0 <= p.level <= 100 for p in Loaded.cpu if p.kind == "cpu"))


class PrintPlanTests(unittest.TestCase):
    def fake_env(self):
        return M.Env(now_ms=lambda: 0, mono_ns=lambda: 0, sleep=lambda s: None,
                     read_mem_available_kib=lambda: LOWEST_MEMAVAILABLE_KIB_RUN1, read_vmrss_kib=lambda: 17024,
                     read_temp_c=lambda: 48.3, alloc=lambda n: None, release=lambda b: None,
                     make_pool=lambda n: None, n_cpus=4)

    def test_print_plan_accepts_both_files_and_prints_the_6360_s_total(self):
        for path in (CPU_FILE, MEM_FILE):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(M.main(["--schedule", str(path), "--print-plan"], env=self.fake_env()), 0)
            text = out.getvalue()
            self.assertIn("29 phases", text)
            self.assertIn("total 6360 s", text)
            self.assertNotIn("WOULD BE REFUSED", text)


class RulesNoteTests(unittest.TestCase):
    ROW = re.compile(r"^\|\s*(h\d\d_c\d+_m\d+)\s*\|\s*(\d+)\s*\|\s*(\d+)\s*\|\s*(\d+)\s*\|\s*(\d+)\s*\|\s*(\d+)\s*\|\s*(train|test)\s*\|\s*$")

    def note_text(self):
        self.assertTrue(NOTE.exists(), "the rules note is missing: %s" % NOTE)
        return NOTE.read_text(encoding="utf-8")

    def test_the_note_says_in_its_first_lines_that_no_new_session_data_exists_yet(self):
        head = "\n".join(self.note_text().splitlines()[:6]).lower()
        self.assertIn("no new-session data", head)

    def test_the_timeline_table_of_the_note_matches_the_two_files_row_for_row(self):
        rows = [self.ROW.match(line) for line in self.note_text().splitlines()]
        rows = [m.groups() for m in rows if m]
        self.assertEqual(len(rows), 15)
        offset = 0
        by_name = {}
        for c, m in zip(Loaded.cpu, Loaded.mem):
            by_name[c.name] = (offset, offset + c.duration_s)
            offset += c.duration_s
        phases = {p.name: p for p in Loaded.cpu}
        rest_after = {}
        for c in Loaded.cpu:
            if c.name.startswith("rest_h"):
                rest_after[c.name[len("rest_"):]] = c.duration_s
        mem_phases = {p.name: p for p in Loaded.mem}
        for index, (name, cpu, mem, start, end, rest, split) in enumerate(rows):
            self.assertEqual(int(cpu), level_of(phases[name]), name)
            self.assertEqual(int(mem), level_of(mem_phases[name]), name)
            self.assertEqual((int(start), int(end)), by_name[name], name)
            hold_id = name.split("_")[0]
            self.assertEqual(int(rest), rest_after.get(hold_id, 0), name)
            self.assertEqual(split, "train" if index < N_TRAIN else "test", name)

    def test_the_files_and_the_note_hold_no_address_hardware_id_user_name_or_path(self):
        ipv4 = re.compile(r"\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b")
        mac = re.compile(r"\b(?:[0-9a-fA-F]{2}[:-]){5}[0-9a-fA-F]{2}\b")
        for path in (CPU_FILE, MEM_FILE, NOTE):
            text = path.read_text(encoding="utf-8")
            self.assertIsNone(ipv4.search(text), path.name)
            self.assertIsNone(mac.search(text), path.name)
            self.assertNotIn("minhh", text.lower(), path.name)
            self.assertNotIn("c:\\users", text.lower(), path.name)


if __name__ == "__main__":
    unittest.main()
