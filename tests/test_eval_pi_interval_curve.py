"""Tests of scripts/eval_pi_interval_curve.py, the dense interval tool pre-registered in notes/PI_PHASE1_PREREG_2026-12-04.md (section 2, cards
QI-1 to QI-5).

EVERY INPUT IS SYNTHETIC (made-up receiver, load-runner and logger logs built from tests/blind_fakes.py, made-up tables). Nothing of
notes/_pi_runs/ is read and nothing here is a measurement or a result. Expected numbers are worked out by hand (HAND), recomputed by the frozen
evaluation tool itself on the same series (EVAL), or by a second plain implementation of the registered protocol (INDEP).
"""
from __future__ import annotations

import atexit
import contextlib
import functools
import getpass
import hashlib
import importlib.util
import io
import json
import math
import random
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any, Dict, List
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))

import blind_fakes as F  # noqa: E402


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


S = _load(ROOT / "scripts" / "pi_interval_stats.py", "pi_interval_stats_for_curve_tests")
EV = S.EV
TOOL = ROOT / "scripts" / "eval_pi_interval_curve.py"
Q = _load(TOOL, "eval_pi_interval_curve_under_test")

SESSIONS = ("run1", "monday", "saturday")
LL, FL, MX = "load-limited", "formula-limited", "mixed"
CON, INC, NOT = "CONSISTENT WITH", "INCONSISTENT WITH", "NOT DECIDABLE"
CPU_BANDS = ("F1:cpu<=5", "F1:5<cpu<=50", "F1:cpu>50")
T_BANDS = ("F2:T<50", "F2:50<=T<60", "F2:60<=T<70", "F2:T>=70")
PREREG_PATH = "notes/PI_PHASE1_PREREG_2026-12-04.md"
STORED_PATH = "notes/PI_NEXT_VALUE_EVAL_RESULTS_2026-11-20.json"
MD_NAME, JSON_NAME = "PI_INTERVAL_CURVE_RESULTS_2026-12-04.md", "PI_INTERVAL_CURVE_RESULTS_2026-12-04.json"
BANNED = ("validated", "proved", "power", "watts")


def sha(path: Any) -> str:
    return hashlib.sha256(Path(path).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


# --------------------------------------------------------------------------
# Made-up tables (the shape of scripts/pi_interval_stats.py's output) for the rule tests
# --------------------------------------------------------------------------
def _two(x: Any):
    return x if isinstance(x, tuple) else (x, x)


def fake_cell(n: int, *, hold: Any = 1.0, ratio: Any = 1.0, removed: Any = None, leftover: Any = None, lean: Any = None, bias: Any = 0.0) -> Dict[str, Any]:
    r, rm, lo, ln, b = (_two(x) for x in (ratio, removed, leftover, lean, bias))
    return {"n": n,
            "variants": {"hold_last": {"mae": hold, "bias": 0.0}, "v0": {"mae": None, "bias": b[0]}, "v1": {"mae": None, "bias": b[1]}},
            "derived": {m: {"ratio": r[i], "removed_share": rm[i], "leftover_ratio": lo[i], "lean_share": ln[i], "n_oracle": n}
                        for i, m in enumerate(("v0", "v1"))}}


def empty_cell() -> Dict[str, Any]:
    return fake_cell(0, hold=None, ratio=None)


def fake_table(per_h: Dict[int, Dict[str, Any]] = None) -> Dict[int, Dict[str, Any]]:
    table: Dict[int, Dict[str, Any]] = {}
    for h in S.GRID:
        cells = {st: empty_cell() for st in S.REGISTERED_STRATA}
        cells.update((per_h or {}).get(h, {}))
        table[h] = {"n_origins": cells["F0:all"]["n"], "cells": cells,
                    "bootstrap_f0": {m: {"p5": None, "p95": None, "resamples": 0} for m in S.CAUSAL}}
    return table


def uniform(cell: Dict[str, Any], hs=None, stratum: str = "F0:all") -> Dict[int, Dict[str, Any]]:
    return {h: {stratum: cell} for h in (hs or S.GRID)}


def O(errs: Dict[str, float], block: int = 0):
    return S.Origin(0, 0, ("F0:all",), 0.0, 0, errs, block)


# --------------------------------------------------------------------------
# Made-up sessions in the three file formats (receiver + phase log; receiver + apps phase log; logger + events)
# --------------------------------------------------------------------------
SCHED_MAIN = [("open_idle", "idle", 0, 240), ("p01", "cpu", 35, 120), ("p02", "cpu", 85, 90), ("p03", "cpu", 10, 120), ("p04", "cpu", 60, 150),
              ("p05", "cpu", 100, 60), ("p06", "idle", 0, 120), ("p07", "cpu", 20, 120), ("p08", "cpu", 70, 60), ("p09", "cpu", 45, 120),
              ("p10", "cpu", 95, 90), ("close_rest", "idle", 0, 210)]                                       # 1500 s, 12 blocks
SCHED_SAT = [("open_idle", "idle", 0, 240), ("t1", "cpu", 35, 150), ("t2", "idle", 0, 120), ("t3", "cpu", 10, 120), ("t4", "cpu", 45, 150),
             ("t5", "idle", 0, 120), ("t6", "cpu", 20, 150), ("t7", "cpu", 30, 120), ("t8", "idle", 0, 150), ("t9", "cpu", 5, 90)]   # never above 45 %


def with_apps(stim: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for rec in stim:
        if rec["type"] == "phase_start" and rec["kind"] == "cpu":
            rec = dict(rec, apps=["A1", "A2"][: 1 + rec["index"] % 2])
            out += [rec, {"type": "app_start", "name": "A1", "t_epoch_ms": rec["t_epoch_ms"]}]
        elif rec["type"] == "phase_end" and rec["kind"] == "cpu":
            out += [{"type": "app_stop", "name": "A1", "t_epoch_ms": rec["t_epoch_ms"]}, rec]
        else:
            out.append(rec)
    return out


def saturday_events(sim: Dict[str, Any]) -> List[Dict[str, Any]]:
    ph = sim["phases"]
    ev: List[Dict[str, Any]] = [{"type": "start", "t_epoch_ms": sim["start_ms"]}]
    for j in range(1, len(ph), 2):
        tid = "T%02d" % (j // 2 + 1)
        ev += [{"type": "trial_start", "id": tid, "t_epoch_ms": ph[j]["start"]}, {"type": "run_start", "id": tid, "program": "A1", "t_epoch_ms": ph[j]["start"]},
               {"type": "app_start", "program": "A1", "t_epoch_ms": ph[j]["start"]}, {"type": "app_stop", "program": "A1", "t_epoch_ms": ph[j]["end"]}]
    ev.append({"type": "end", "t_epoch_ms": sim["end_ms"]})
    return ev


def write_session_files(runs: Path) -> None:
    f = EV.RUN_FILES
    sim1 = F.simulate(SCHED_MAIN, seed=31)
    sim2 = F.simulate(SCHED_MAIN, seed=32, a=51.0, b=0.2, tau=30.0)
    sim3 = F.simulate(SCHED_SAT, seed=33, a=50.5, tau=40.0)
    F.write_jsonl(runs / f["run1_receiver"], sim1["receiver"])
    F.write_jsonl(runs / f["run1_phases"], sim1["stimulus"])
    F.write_jsonl(runs / f["monday_receiver"], sim2["receiver"])
    F.write_jsonl(runs / f["monday_phases"], with_apps(sim2["stimulus"]))
    F.write_jsonl(runs / f["saturday_logger"], F.logger_records(sim3))
    F.write_jsonl(runs / f["saturday_events"], saturday_events(sim3))


class World:
    """One made-up repository root (model files, placeholder notes, the stored JSON the frozen tool would have written), one run folder."""

    def __init__(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="qi_curve_world_"))
        atexit.register(shutil.rmtree, str(self.tmp), True)
        self.root = self.tmp / "root"
        (self.root / "notes").mkdir(parents=True)
        for key in ("v0", "v1"):
            shutil.copyfile(ROOT / EV.FILES[key], self.root / EV.FILES[key])
        (self.root / EV.FILES["design_note"]).write_text("made-up design note\n", encoding="utf-8", newline="\n")
        (self.root / PREREG_PATH).write_text("made-up registration\n", encoding="utf-8", newline="\n")
        self.runs = self.tmp / "runs"
        self.runs.mkdir()
        write_session_files(self.runs)
        self.models = EV.load_models(self.root)
        self.sd = {s: EV.load_session(s, self.runs) for s in SESSIONS}
        stored = {"sessions": {}}
        for s in SESSIONS:
            ev = EV.evaluate_session(self.sd[s], self.models)
            stored["sessions"][s] = {"one_step": ev["one_step"], "horizons": ev["horizons"]}
        (self.root / STORED_PATH).write_text(json.dumps(stored, indent=2) + "\n", encoding="utf-8", newline="\n")
        self.stored = json.loads((self.root / STORED_PATH).read_text(encoding="utf-8"))
        self.expected_pairs = {s: len(EV.eligible_pairs(self.sd[s].readings, self.sd[s].span)[0]) for s in SESSIONS}
        self.pins = pins_of(self.root, self.runs)

    @functools.cached_property
    def analysis(self) -> Dict[str, Any]:
        return {s: Q.analyse_session(self.sd[s], self.models) for s in SESSIONS}


def pins_of(root: Path, runs: Path) -> Dict[str, str]:
    pins = {k: sha(p) for k, p in EV._input_paths(root, runs).items()}
    pins["prereg"] = sha(root / PREREG_PATH)
    pins["stored"] = sha(root / STORED_PATH)
    return pins


@functools.lru_cache(maxsize=None)
def world() -> World:
    return World()


# ==========================================================================
class PinAndConstantTests(unittest.TestCase):
    def test_pins_are_the_files(self):
        self.assertEqual(Q.PIN_STATS, sha(ROOT / "scripts" / "pi_interval_stats.py"))
        self.assertEqual(Q.PIN_PREREG, sha(ROOT / PREREG_PATH))
        self.assertEqual(Q.PIN_STORED, sha(ROOT / STORED_PATH))
        self.assertEqual(Q.PREREG_PATH, PREREG_PATH)
        self.assertEqual(Q.STORED_PATH, STORED_PATH)
        self.assertEqual({k: v for k, v in Q.PINS.items() if k not in ("prereg", "stored")}, dict(EV.PINS))
        self.assertEqual((Q.PINS["prereg"], Q.PINS["stored"]), (Q.PIN_PREREG, Q.PIN_STORED))
        self.assertEqual(Q.PINS["v0"], sha(ROOT / EV.FILES["v0"]))
        self.assertEqual(Q.PINS["v1"], sha(ROOT / EV.FILES["v1"]))
        self.assertEqual(Q.PINS["design_note"], sha(ROOT / EV.FILES["design_note"]))

    def test_the_registered_pins_are_the_ones_of_the_note(self):
        text = (ROOT / PREREG_PATH).read_text(encoding="utf-8")
        self.assertIn(Q.PIN_STORED, text)                                         # section 1 of the note
        self.assertIn(Q.S.PIN_EVAL_TOOL, text)

    def test_a_wrong_pin_of_the_stats_module_is_refused(self):
        with self.assertRaises(Q.PinError):
            Q._load_pinned("pi_interval_stats.py", "pi_stats_wrong_pin_probe_for_curve", "0" * 64)

    def test_registered_constants(self):
        self.assertEqual(Q.S.GRID, (1, 2, 3, 5, 7, 10, 15, 20, 30, 50, 70, 100))
        self.assertEqual((Q.S.BEAT_RATIO, Q.S.LOSE_RATIO, Q.S.MIN_EVIDENCE, Q.S.STEP_C), (0.95, 1.05, 100, 0.538))
        self.assertEqual((Q.S.BOOT_N, Q.S.BOOT_SEED, Q.S.BOOT_PCT), (1000, 20261204, (0.05, 0.95)))
        self.assertEqual(Q.LONGEST, (30, 50, 70, 100))
        self.assertEqual((Q.CROSSOVER_MIN_SESSIONS, Q.QI2_MIN_INTERVALS, Q.QI2_MIN_SESSIONS, Q.SIGN_MIN_INTERVALS), (2, 3, 2, 3))
        self.assertEqual(Q.RANK_SESSIONS, ("run1", "monday"))
        self.assertEqual((Q.CPU_BANDS, Q.T_BANDS), (CPU_BANDS, T_BANDS))
        self.assertEqual(Q.CROSSES_BLOCKS_FROM, 20)
        self.assertEqual(Q.READER_H, (1, 5, 20, 100))
        self.assertEqual(Q.EXPECTED_PAIRS_H1, {"run1": 660, "monday": 1240, "saturday": 2597})
        self.assertEqual((Q.OUT_MD_NAME, Q.OUT_JSON_NAME), (MD_NAME, JSON_NAME))
        self.assertEqual(Q.REGISTERED_DATE, "2026-12-04")
        self.assertEqual(Q.SESSIONS, SESSIONS)

    def test_the_same_registered_numbers_are_in_the_note(self):
        text = (ROOT / PREREG_PATH).read_text(encoding="utf-8")
        for needle in ("h in {1, 2, 3, 5, 7, 10, 15, 20, 30, 50, 70, 100}", "ratio (F0) is <= 0.95", "seed 20261204", "1000 resamples",
                       "at least 3 tested intervals from there on", "3 of the 4 longest tested intervals (30, 50, 70, 100)",
                       "at at least 3 of the 12 intervals", "below 0.538 C", "20 readings or more"):
            self.assertIn(needle, text)


# ==========================================================================
class Qi1Tests(unittest.TestCase):
    def beats(self, per_h, model="v0"):
        return Q.session_classes(fake_table(per_h))["models"][model]["beats"]

    def test_ratio_exactly_0_95_beats_and_exactly_1_05_loses(self):
        ratios = {1: 0.95, 2: 0.9500000004, 3: 0.951, 5: 1.0499999999, 7: 1.05, 10: 1.0}
        got = self.beats({h: {"F0:all": fake_cell(150, ratio=r)} for h, r in ratios.items()})
        self.assertEqual([got[h] for h in ratios], ["beats", "beats", "no clear difference", "loses", "loses", "no clear difference"])
        self.assertEqual(got[15], "not evaluable")                                # an empty cell has no class

    def test_n_99_is_not_evaluable_and_n_100_is_evaluable(self):
        got = self.beats({1: {"F0:all": fake_cell(99, ratio=0.5)}, 2: {"F0:all": fake_cell(100, ratio=0.5)}})
        self.assertEqual((got[1], got[2]), ("not evaluable", "beats"))

    def test_the_two_models_are_labelled_separately(self):
        t = fake_table({1: {"F0:all": fake_cell(150, ratio=(0.5, 1.2))}})
        m = Q.session_classes(t)["models"]
        self.assertEqual((m["v0"]["beats"][1], m["v1"]["beats"][1]), ("beats", "loses"))

    def test_the_decisions_give_each_model_its_own_verdict(self):
        t = fake_table({h: {"F0:all": fake_cell(150, ratio=(0.5, 1.2))} for h in S.GRID})       # v0 beats at every interval, v1 loses at every interval
        d = Q.decisions({s: {"table": t} for s in SESSIONS})["QI-1"]["models"]
        self.assertEqual((d["v0"]["class"], d["v0"]["k"]), (CON, 3))
        self.assertEqual((d["v1"]["class"], d["v1"]["k"]), (INC, 0))

    def crossover(self, per_h):
        return Q.session_classes(fake_table(per_h))["models"]["v0"]["crossover"]

    def test_crossover_is_the_first_interval_from_which_it_always_beats(self):
        beats = fake_cell(150, ratio=0.5)
        self.assertEqual(self.crossover(uniform(beats)), 1)
        self.assertEqual(self.crossover(uniform(beats, [h for h in S.GRID if h >= 20])), 20)

    def test_crossover_needs_three_tested_intervals_from_there_on(self):
        beats = fake_cell(150, ratio=0.5)
        self.assertIsNone(self.crossover(uniform(beats, (70, 100))))             # only two from 70 on
        self.assertEqual(self.crossover(uniform(beats, (50, 70, 100))), 50)

    def test_crossover_requires_every_longer_interval_to_beat(self):
        per_h = uniform(fake_cell(150, ratio=0.5), [h for h in S.GRID if h >= 20])
        per_h[70] = {"F0:all": fake_cell(150, ratio=1.2)}
        self.assertIsNone(self.crossover(per_h))
        per_h[70] = {"F0:all": fake_cell(150, ratio=1.0)}                          # no clear difference also breaks it
        self.assertIsNone(self.crossover(per_h))
        per_h[70] = {"F0:all": fake_cell(99, ratio=0.5)}                           # not evaluable also breaks it
        self.assertIsNone(self.crossover(per_h))

    def test_qi1_two_of_three_is_consistent(self):
        for cross in ({"run1": 20, "monday": 50, "saturday": None}, {"run1": 5, "monday": 5, "saturday": 5}):
            v = Q.qi1_verdict(cross)
            self.assertEqual(v["class"], CON)
            self.assertEqual(v["of"], 3)
        self.assertEqual(Q.qi1_verdict({"run1": 20, "monday": 50, "saturday": None})["k"], 2)
        self.assertEqual(Q.qi1_verdict({"run1": 1, "monday": 1, "saturday": 1})["k"], 3)

    def test_qi1_none_is_inconsistent(self):
        v = Q.qi1_verdict({"run1": None, "monday": None, "saturday": None})
        self.assertEqual((v["class"], v["k"]), (INC, 0))

    def test_qi1_one_of_three_is_not_decidable(self):
        for cross in ({"run1": 50, "monday": None, "saturday": None}, {"run1": None, "monday": None, "saturday": 30}):
            v = Q.qi1_verdict(cross)
            self.assertEqual((v["class"], v["k"]), (NOT, 1))

    def test_sessions_are_never_pooled(self):
        good = fake_table(uniform(fake_cell(150, ratio=0.5)))
        bad = fake_table(uniform(fake_cell(150, ratio=2.0)))               # pooled with equal weights the ratio would be 1.0: no crossover
        d = Q.decisions({"run1": {"table": good}, "monday": {"table": good}, "saturday": {"table": bad}})
        v = d["QI-1"]["models"]["v0"]
        self.assertEqual((v["class"], v["k"]), (CON, 2))
        self.assertEqual(v["crossover"], {"run1": 1, "monday": 1, "saturday": None})


# ==========================================================================
class Qi2Tests(unittest.TestCase):
    def load(self, removed, leftover, n=150, model="v0", h=1):
        t = fake_table({h: {"F0:all": fake_cell(n, removed=removed, leftover=leftover)}})
        return Q.session_classes(t)["models"][model]["load"][h]

    def test_removed_exactly_0_5_and_leftover_exactly_0_95_is_load_limited(self):
        self.assertEqual(self.load(0.5, 0.95), LL)
        self.assertEqual(self.load(0.4999999999, 0.95), LL)                       # nine-decimal guard
        self.assertEqual(self.load(0.49999999, 0.9), MX)
        self.assertEqual(self.load(0.6, 0.9500000004), LL)
        self.assertEqual(self.load(0.6, 0.951), MX)

    def test_removed_0_25_and_leftover_1_05_edges_are_formula_limited(self):
        self.assertEqual(self.load(0.25, 0.9), MX)                                # 0.25 itself is not below 0.25
        self.assertEqual(self.load(0.2499999, 0.9), FL)
        self.assertEqual(self.load(0.6, 1.05), FL)
        self.assertEqual(self.load(0.6, 1.0499999999), FL)
        self.assertEqual(self.load(0.6, 1.0), MX)

    def test_the_label_needs_100_origins_and_both_numbers(self):
        self.assertIsNone(self.load(0.9, 0.5, n=99))
        self.assertEqual(self.load(0.9, 0.5, n=100), LL)
        self.assertIsNone(self.load(None, 0.5))
        self.assertIsNone(self.load(0.9, None))

    def test_models_are_labelled_separately(self):
        t = fake_table({1: {"F0:all": fake_cell(150, removed=(0.9, 0.1), leftover=(0.5, 0.5))}})
        m = Q.session_classes(t)["models"]
        self.assertEqual((m["v0"]["load"][1], m["v1"]["load"][1]), (LL, FL))

    def test_session_counts_use_only_the_four_longest_intervals(self):
        labels = {h: LL for h in (1, 2, 3, 5, 7, 10, 15, 20)}
        labels.update({30: LL, 50: MX, 70: MX, 100: None})
        c = Q.qi2_session(labels)
        self.assertEqual((c["load_limited"], c["formula_limited"], c["of"]), (1, 0, 4))
        self.assertFalse(c["mostly_load"])

    def test_three_of_the_four_longest_is_mostly_load_limited_two_is_not(self):
        three = Q.qi2_session({30: LL, 50: LL, 70: LL, 100: MX})
        two = Q.qi2_session({30: LL, 50: LL, 70: MX, 100: FL})
        self.assertTrue(three["mostly_load"])
        self.assertFalse(two["mostly_load"])
        self.assertTrue(Q.qi2_session({30: FL, 50: FL, 70: FL, 100: None})["mostly_formula"])
        self.assertFalse(Q.qi2_session({30: FL, 50: FL, 70: LL, 100: MX})["mostly_formula"])

    def test_mixed_and_missing_labels_never_count_as_formula_limited(self):
        c = Q.qi2_session({30: MX, 50: MX, 70: MX, 100: None})
        self.assertEqual((c["formula_limited"], c["load_limited"]), (0, 0))

    def sessions(self, *patterns):
        return dict(zip(SESSIONS, (Q.qi2_session(p) for p in patterns)))

    def test_two_sessions_mostly_load_limited_is_consistent(self):
        yes, no = {30: LL, 50: LL, 70: LL, 100: LL}, {30: MX, 50: MX, 70: MX, 100: MX}
        self.assertEqual(Q.qi2_verdict(self.sessions(yes, yes, no))["class"], CON)
        self.assertEqual(Q.qi2_verdict(self.sessions(yes, yes, yes))["class"], CON)
        self.assertEqual(Q.qi2_verdict(self.sessions(yes, no, no))["class"], NOT)

    def test_two_sessions_mostly_formula_limited_is_inconsistent(self):
        yes, no = {30: FL, 50: FL, 70: FL, 100: MX}, {30: MX, 50: MX, 70: MX, 100: MX}
        self.assertEqual(Q.qi2_verdict(self.sessions(yes, no, yes))["class"], INC)
        self.assertEqual(Q.qi2_verdict(self.sessions(yes, no, no))["class"], NOT)

    def test_one_of_each_is_not_decidable(self):
        load, form = {30: LL, 50: LL, 70: LL, 100: LL}, {30: FL, 50: FL, 70: FL, 100: FL}
        v = Q.qi2_verdict(self.sessions(load, form, {30: MX, 50: MX, 70: MX, 100: MX}))
        self.assertEqual((v["class"], v["sessions_mostly_load"], v["sessions_mostly_formula"]), (NOT, 1, 1))

    def test_through_the_decisions_per_model(self):
        mostly = fake_table({h: {"F0:all": fake_cell(150, removed=(0.9, 0.1), leftover=(0.5, 0.5))} for h in Q.LONGEST})
        none = fake_table({h: {"F0:all": fake_cell(150, removed=0.4, leftover=1.0)} for h in Q.LONGEST})
        d = Q.decisions({"run1": {"table": mostly}, "monday": {"table": mostly}, "saturday": {"table": none}})
        self.assertEqual(d["QI-2"]["models"]["v0"]["class"], CON)
        self.assertEqual(d["QI-2"]["models"]["v1"]["class"], INC)


# ==========================================================================
class Qi3Tests(unittest.TestCase):
    def lean(self, share, stratum="F0:all", n=150, model="v0", h=1):
        t = fake_table({h: {stratum: fake_cell(n, lean=share)}})
        m = Q.session_classes(t)["models"][model]
        return m["lean"][h] if stratum == "F0:all" else m["lean_f5"][stratum][h]

    def test_lean_share_exactly_0_5_and_exactly_0_2(self):
        self.assertEqual(self.lean(0.5), "lean-dominated")
        self.assertEqual(self.lean(0.4999999999), "lean-dominated")
        self.assertEqual(self.lean(0.49999999), "mixed")
        self.assertEqual(self.lean(0.2), "scatter-dominated")
        self.assertEqual(self.lean(0.2000000004), "scatter-dominated")
        self.assertEqual(self.lean(0.2001), "mixed")
        self.assertIsNone(self.lean(None))

    def test_f5_idle_and_cooling_regimes_are_labelled_separately(self):
        t = fake_table({1: {"F5:idle_regime": fake_cell(150, lean=0.5), "F5:cooling_regime": fake_cell(150, lean=0.2)}})
        f5 = Q.session_classes(t)["models"]["v0"]["lean_f5"]
        self.assertEqual(set(f5), {"F5:idle_regime", "F5:cooling_regime"})
        self.assertEqual((f5["F5:idle_regime"][1], f5["F5:cooling_regime"][1]), ("lean-dominated", "scatter-dominated"))

    def test_lean_labels_need_100_origins_in_f0_and_in_f5(self):
        self.assertIsNone(self.lean(0.9, n=99))
        self.assertIsNone(self.lean(0.9, "F5:idle_regime", n=99))
        self.assertEqual(self.lean(0.9, "F5:cooling_regime", n=100), "lean-dominated")

    def cells(self, run1, monday, saturday, n=150):
        return {s: {h: (n, b) for h, b in per.items()} for s, per in zip(SESSIONS, (run1, monday, saturday))}

    def test_sign_differs_at_two_intervals_is_consistent(self):
        up, down = {1: 0.2, 2: 0.2, 3: 0.2}, {1: -0.2, 2: -0.2, 3: 0.2}
        v = Q.qi3_sign_rule(self.cells(up, up, down))
        self.assertEqual((v["class"], v["n_intervals_differ"], v["intervals_differ"]), (CON, 2, [1, 2]))

    def test_sign_differs_at_three_intervals_is_inconsistent(self):
        up, down = {1: 0.2, 2: 0.2, 3: 0.2}, {1: -0.2, 2: -0.2, 3: -0.2}
        v = Q.qi3_sign_rule(self.cells(up, up, down))
        self.assertEqual((v["class"], v["n_intervals_differ"]), (INC, 3))

    def test_one_odd_session_in_any_position_counts(self):
        up, down = {1: 0.2, 2: 0.2, 3: 0.2}, {1: -0.2, 2: -0.2, 3: -0.2}
        for args in ((down, up, up), (up, down, up), (up, up, down)):
            self.assertEqual(Q.qi3_sign_rule(self.cells(*args))["class"], INC, args)

    def test_all_the_same_sign_is_consistent(self):
        same = {h: -0.3 for h in S.GRID}
        v = Q.qi3_sign_rule(self.cells(same, same, same))
        self.assertEqual((v["class"], v["n_intervals_differ"]), (CON, 0))

    def test_the_count_is_over_the_registered_twelve_intervals(self):
        a = {h: 0.2 for h in S.GRID}
        b = {h: (-0.2 if h in (1, 2, 3, 100) else 0.2) for h in S.GRID}
        v = Q.qi3_sign_rule(self.cells(a, a, b))
        self.assertEqual((v["n_intervals_differ"], v["intervals_differ"], v["class"]), (4, [1, 2, 3, 100], INC))

    def test_zero_is_its_own_sign_and_nine_decimals_decide(self):
        a, z = {1: 0.2, 2: 0.2, 3: 0.2}, {1: 0.0, 2: 0.0, 3: 0.0}
        self.assertEqual(Q.qi3_sign_rule(self.cells(a, a, z))["class"], INC)
        tiny_pos, tiny_neg = {1: 1e-10, 2: 1e-10, 3: 1e-10}, {1: -1e-10, 2: -1e-10, 3: -1e-10}
        v = Q.qi3_sign_rule(self.cells(tiny_pos, tiny_neg, z))                       # all three round to 0.0 at nine decimals
        self.assertEqual((v["class"], v["n_intervals_differ"]), (CON, 0))
        self.assertEqual(Q.sign_of(2e-9), 1)
        self.assertEqual(Q.sign_of(-2e-9), -1)
        self.assertEqual(Q.sign_of(4e-10), 0)
        self.assertIsNone(Q.sign_of(None))

    def test_cells_with_fewer_than_100_origins_are_left_out(self):
        up, down = {1: 0.2, 2: 0.2, 3: 0.2}, {1: -0.2, 2: -0.2, 3: -0.2}
        self.assertEqual(Q.qi3_sign_rule(self.cells(up, up, down, n=99))["class"], CON)
        mixed = {s: {h: ((99 if s == "saturday" else 150), b) for h, b in per.items()} for s, per in zip(SESSIONS, (up, up, down))}
        v = Q.qi3_sign_rule(mixed)
        self.assertEqual((v["class"], v["n_intervals_differ"]), (CON, 0))
        self.assertEqual(Q.qi3_sign_rule(self.cells(up, up, down, n=100))["class"], INC)

    def test_an_interval_with_one_evaluable_session_has_no_difference(self):
        v = Q.qi3_sign_rule({"run1": {1: (150, 0.2)}, "monday": {}, "saturday": {1: (99, -0.2)}})
        self.assertEqual(v["n_intervals_differ"], 0)
        self.assertEqual(v["per_interval"][1]["run1"], 1)
        self.assertIsNone(v["per_interval"][1]["saturday"])

    def test_through_the_decisions_per_model(self):
        up = fake_table(uniform(fake_cell(150, bias=(0.2, 0.2)), (1, 2, 3)))
        odd = fake_table(uniform(fake_cell(150, bias=(-0.2, 0.2)), (1, 2, 3)))
        d = Q.decisions({"run1": {"table": up}, "monday": {"table": up}, "saturday": {"table": odd}})
        self.assertEqual((d["QI-3"]["sign_rule"]["v0"]["class"], d["QI-3"]["sign_rule"]["v1"]["class"]), (INC, CON))


# ==========================================================================
class Qi4Tests(unittest.TestCase):
    def step(self, maes, n=150):
        t = fake_table({h: {"F0:all": fake_cell(n, hold=m)} for h, m in maes.items()})
        return Q.session_classes(t)["step"]

    def test_mae_0_537_is_step_limited_and_0_538_is_not(self):
        st = self.step({1: 0.537, 2: 0.538, 3: 0.5380000004, 5: 0.5379999996, 7: 0.53799999})["step_limited"]
        # nine decimals: 0.5380000004 and 0.5379999996 both round to 0.538 (not below it); 0.53799999 stays below
        self.assertEqual([st[1], st[2], st[3], st[5], st[7]], [True, False, False, False, True])

    def test_first_reach_is_the_first_interval_at_or_above_one_step(self):
        st = self.step({1: 0.4, 2: 0.5, 3: 0.53, 5: 0.538, 7: 0.9, 10: 1.0})
        self.assertEqual(st["first_reach"], 5)
        self.assertEqual(st["hold_last_mae"][5], 0.538)

    def test_first_reach_stays_when_the_mae_falls_back(self):
        self.assertEqual(self.step({1: 0.4, 2: 0.6, 3: 0.3, 5: 0.9})["first_reach"], 2)

    def test_a_series_that_never_reaches_has_no_first_reach(self):
        st = self.step({h: 0.5 for h in S.GRID})
        self.assertIsNone(st["first_reach"])
        self.assertTrue(all(st["step_limited"][h] is True for h in S.GRID))

    def test_the_step_label_needs_100_origins(self):
        st = self.step({1: 0.9, 2: 0.1}, n=99)
        self.assertIsNone(st["step_limited"][1])
        self.assertIsNone(st["step_limited"][2])
        self.assertIsNone(st["first_reach"])                                         # a cell without a class cannot be the first reach
        st = self.step({1: 0.9, 2: 0.1}, n=100)
        self.assertEqual((st["step_limited"][1], st["step_limited"][2], st["first_reach"]), (False, True, 1))

    def test_every_registered_interval_has_an_entry(self):
        st = self.step({1: 0.5})
        self.assertEqual(sorted(st["step_limited"]), sorted(S.GRID))
        self.assertEqual(sorted(st["hold_last_mae"]), sorted(S.GRID))

    def test_the_decision_lists_the_first_reach_per_session(self):
        low = fake_table({h: {"F0:all": fake_cell(150, hold=0.2 if h < 7 else 0.9)} for h in S.GRID})
        never = fake_table({h: {"F0:all": fake_cell(150, hold=0.1)} for h in S.GRID})
        d = Q.decisions({"run1": {"table": low}, "monday": {"table": never}, "saturday": {"table": low}})
        self.assertEqual(d["QI-4"]["first_reach"], {"run1": 7, "monday": None, "saturday": 7})
        self.assertTrue(d["QI-4"]["step_limited"]["monday"][100])
        self.assertFalse(d["QI-4"]["step_limited"]["run1"][100])


# ==========================================================================
def band_ratios(run1=None, monday=None, saturday=None, bands=CPU_BANDS):
    """Each argument {h: sequence of ratios in band order}; an entry may be (n, ratio) to set n (default 150)."""
    def conv(per_h):
        return {h: {b: (r if isinstance(r, tuple) else (150, r)) for b, r in zip(bands, v)} for h, v in (per_h or {}).items()}
    return {"run1": conv(run1), "monday": conv(monday), "saturday": conv(saturday)}


AGREE_RUN1, AGREE_MON, DISAGREE_MON = (1.0, 0.8, 1.2), (0.9, 0.7, 1.5), (0.7, 0.9, 1.5)


def pattern(flags):
    hs = S.GRID[:len(flags)]
    return band_ratios({h: AGREE_RUN1 for h in hs}, {h: (AGREE_MON if f else DISAGREE_MON) for h, f in zip(hs, flags)})


class Qi5Tests(unittest.TestCase):
    def worse(self, ratio, n=150):
        return Q.model_worse(fake_cell(n, ratio=ratio))

    def test_a_stratum_is_model_worse_at_ratio_1_05_for_both_models(self):
        self.assertTrue(self.worse((1.05, 1.05)))
        self.assertTrue(self.worse((1.0499999999, 2.0)))                             # nine-decimal guard
        self.assertFalse(self.worse((1.049, 1.2)))
        self.assertFalse(self.worse((1.05, 1.0499)))

    def test_one_model_alone_is_not_enough(self):
        self.assertFalse(self.worse((1.5, 0.9)))
        self.assertFalse(self.worse((0.9, 1.5)))
        self.assertFalse(self.worse((None, 1.5)))

    def test_model_worse_needs_100_origins(self):
        self.assertFalse(self.worse((1.5, 1.5), n=99))
        self.assertTrue(self.worse((1.5, 1.5), n=100))

    def test_the_model_worse_table_covers_every_registered_stratum_and_interval(self):
        t = fake_table({5: {"F1:cpu>5": fake_cell(150, ratio=(1.2, 1.3))}, 7: {"F1:cpu>5": fake_cell(150, ratio=(1.2, 0.9))}})
        mw = Q.model_worse_table(t)
        self.assertEqual(sorted(mw), sorted(S.REGISTERED_STRATA))
        self.assertEqual(sorted(mw["F0:all"]), sorted(S.GRID))
        self.assertTrue(mw["F1:cpu>5"][5])
        self.assertFalse(mw["F1:cpu>5"][7])
        self.assertFalse(mw["F0:all"][5])

    def test_rank_vector_gives_tied_values_the_same_rank(self):
        self.assertEqual(Q.rank_vector([0.9, 0.9, 1.1]), (1, 1, 3))
        self.assertEqual(Q.rank_vector([1.1, 0.9, 1.0]), (3, 1, 2))
        self.assertEqual(Q.rank_vector([1.0, 1.0, 1.0]), (1, 1, 1))
        self.assertEqual(Q.rank_vector([2.0]), (1,))

    def test_rank_vector_compares_after_nine_decimals(self):
        self.assertEqual(Q.rank_vector([1.0, 1.0000000004]), (1, 1))
        self.assertEqual(Q.rank_vector([1.0, 1.000000001]), (1, 2))

    def test_exactly_half_of_the_counted_intervals_is_consistent(self):
        for flags, cls in (([True, False], CON), ([True, False, False], NOT), ([True, True, False], CON), ([True, False, False, False], NOT),
                           ([True, True, False, False], CON), ([True, True, True, True], CON)):
            v = Q.qi5_rank_rule(pattern(flags), CPU_BANDS, 3)
            self.assertEqual((v["class"], v["n_counted"], v["n_agree"]), (cls, len(flags), sum(flags)), flags)

    def test_there_is_no_inconsistent_class(self):
        v = Q.qi5_rank_rule(pattern([False] * 5), CPU_BANDS, 3)
        self.assertEqual((v["class"], v["n_agree"]), (NOT, 0))

    def test_no_counted_interval_is_not_decidable(self):
        v = Q.qi5_rank_rule(band_ratios(), CPU_BANDS, 3)
        self.assertEqual((v["class"], v["n_counted"], v["n_agree"], v["counted"]), (NOT, 0, 0, []))

    def test_an_interval_needs_all_three_cpu_bands_at_100_origins_in_both_sessions(self):
        run1 = {1: AGREE_RUN1, 2: AGREE_RUN1, 3: (AGREE_RUN1[0], (99, 0.8), AGREE_RUN1[2])}
        mon = {1: AGREE_MON, 2: (AGREE_MON[0], AGREE_MON[1], (99, 1.5)), 3: AGREE_MON}
        v = Q.qi5_rank_rule(band_ratios(run1, mon), CPU_BANDS, 3)
        self.assertEqual((v["counted"], v["n_agree"]), ([1], 1))

    def test_only_run1_and_monday_are_used(self):
        sat_odd = {h: (1.2, 1.0, 0.8) for h in S.GRID[:4]}
        base = pattern([True, False, True, False])
        base["saturday"] = band_ratios(saturday=sat_odd)["saturday"]
        v = Q.qi5_rank_rule(base, CPU_BANDS, 3)
        self.assertEqual((v["n_counted"], v["n_agree"]), (4, 2))
        none = band_ratios({h: AGREE_RUN1 for h in S.GRID[:3]}, {h: DISAGREE_MON for h in S.GRID[:3]}, {h: AGREE_RUN1 for h in S.GRID[:3]})
        self.assertEqual(Q.qi5_rank_rule(none, CPU_BANDS, 3)["n_agree"], 0)           # Saturday matching run 1 does not help
        self.assertEqual(sorted(v["per_interval"][1]["order"]), ["monday", "run1"])

    def test_the_order_is_listed_lowest_to_highest(self):
        v = Q.qi5_rank_rule(pattern([True]), CPU_BANDS, 3)
        self.assertEqual(v["per_interval"][1]["order"]["run1"], [CPU_BANDS[1], CPU_BANDS[0], CPU_BANDS[2]])
        self.assertEqual(v["per_interval"][1]["order"]["monday"], [CPU_BANDS[1], CPU_BANDS[0], CPU_BANDS[2]])
        self.assertTrue(v["per_interval"][1]["same"])

    def test_ties_are_the_same_ranking_only_when_tied_the_same_way(self):
        both_tied = band_ratios({1: (1.0, 1.0, 1.2)}, {1: (0.9, 0.9, 1.5)})
        one_tied = band_ratios({1: (1.0, 1.0, 1.2)}, {1: (0.9, 0.95, 1.5)})
        self.assertEqual(Q.qi5_rank_rule(both_tied, CPU_BANDS, 3)["n_agree"], 1)
        self.assertEqual(Q.qi5_rank_rule(one_tied, CPU_BANDS, 3)["n_agree"], 0)

    def test_rank_equality_is_decided_after_nine_decimals(self):
        r = band_ratios({1: (1.0, 1.0000000004, 1.2)}, {1: (1.0, 1.0, 1.2)})
        self.assertEqual(Q.qi5_rank_rule(r, CPU_BANDS, 3)["n_agree"], 1)
        r = band_ratios({1: (1.0, 1.000000001, 1.2)}, {1: (1.0, 1.0, 1.2)})
        self.assertEqual(Q.qi5_rank_rule(r, CPU_BANDS, 3)["n_agree"], 0)

    def test_a_band_without_a_ratio_cannot_be_ranked(self):
        r = band_ratios({1: (1.0, (150, None), 1.2)}, {1: (1.0, 0.8, 1.2)})
        self.assertEqual(Q.qi5_rank_rule(r, CPU_BANDS, 3)["n_counted"], 0)

    def test_temperature_bands_use_only_the_bands_that_reach_100_origins_in_both_sessions(self):
        run1 = {1: (1.0, 0.8, 1.2, (5, 9.9))}                                         # the hottest band has 5 origins on run 1
        mon = {1: (0.9, 0.7, 1.5, 0.2)}                                               # and would be the lowest on Monday
        v = Q.qi5_rank_rule(band_ratios(run1, mon, bands=T_BANDS), T_BANDS, 2)
        self.assertEqual((v["n_counted"], v["n_agree"]), (1, 1))
        self.assertEqual(v["per_interval"][1]["bands"], list(T_BANDS[:3]))

    def test_temperature_bands_need_at_least_two_usable_bands(self):
        run1 = {1: (1.0, (99, 0.8), (99, 1.2), (5, 9.9)), 2: (1.0, 0.8, (99, 1.2), (5, 9.9))}
        mon = {1: (0.9, 0.7, 1.5, 0.2), 2: (0.9, 0.7, 1.5, 0.2)}
        v = Q.qi5_rank_rule(band_ratios(run1, mon, bands=T_BANDS), T_BANDS, 2)
        self.assertEqual(v["counted"], [2])

    def decide(self, cells_by_band, bands):
        t = fake_table({h: {b: c for b, c in zip(bands, cells_by_band)} for h in S.GRID})
        return Q.decisions({s: {"table": t} for s in SESSIONS})["QI-5"]

    def test_a_cpu_ranking_needs_all_three_bands_to_reach_100_origins(self):
        short = self.decide([fake_cell(150, ratio=0.9), fake_cell(150, ratio=1.2), fake_cell(99, ratio=1.5)], CPU_BANDS)
        full = self.decide([fake_cell(150, ratio=0.9), fake_cell(150, ratio=1.2), fake_cell(100, ratio=1.5)], CPU_BANDS)
        for m in ("v0", "v1"):
            self.assertEqual((short["cpu_rank"][m]["class"], short["cpu_rank"][m]["n_counted"]), (NOT, 0))
            self.assertEqual((full["cpu_rank"][m]["class"], full["cpu_rank"][m]["n_counted"], full["cpu_rank"][m]["n_agree"]), (CON, 12, 12))

    def test_a_temperature_ranking_needs_two_bands_that_reach_100_origins(self):
        one = self.decide([fake_cell(150, ratio=0.9), fake_cell(99, ratio=1.2), fake_cell(99, ratio=1.5), fake_cell(99, ratio=0.7)], T_BANDS)
        two = self.decide([fake_cell(150, ratio=0.9), fake_cell(100, ratio=1.2), fake_cell(99, ratio=1.5), fake_cell(99, ratio=0.7)], T_BANDS)
        for m in ("v0", "v1"):
            self.assertEqual((one["temperature_rank"][m]["class"], one["temperature_rank"][m]["n_counted"]), (NOT, 0))
            two_m = two["temperature_rank"][m]
            self.assertEqual((two_m["class"], two_m["n_counted"], two_m["n_agree"]), (CON, 12, 12))

    def test_each_model_is_compared_with_itself_across_sessions(self):
        def tab(r0, r1):
            return fake_table({h: {b: fake_cell(150, ratio=(a, c)) for b, a, c in zip(CPU_BANDS, r0, r1)} for h in (1, 2)})
        run1 = tab(AGREE_RUN1, AGREE_RUN1)
        mon = tab(AGREE_MON, DISAGREE_MON)                                            # v0 keeps its order, v1 changes it
        d = Q.decisions({"run1": {"table": run1}, "monday": {"table": mon}, "saturday": {"table": run1}})["QI-5"]
        self.assertEqual((d["cpu_rank"]["v0"]["class"], d["cpu_rank"]["v0"]["n_agree"]), (CON, 2))
        self.assertEqual((d["cpu_rank"]["v1"]["class"], d["cpu_rank"]["v1"]["n_agree"]), (NOT, 0))
        self.assertEqual(d["temperature_rank"]["v0"]["class"], NOT)                   # no temperature band cells: nothing counted
        self.assertEqual(list(d["model_worse"]), list(SESSIONS))


# ==========================================================================
class BlockTests(unittest.TestCase):
    def test_block_values_by_hand(self):                                              # HAND
        blocks = [EV.Block("a", 0, "idle"), EV.Block("b", 100, "cpu 35"), EV.Block("c", 200, "idle")]
        origins = [O({"hold_last": 2.0, "v0": 1.0, "v1": 3.0}, 0), O({"hold_last": -2.0, "v0": -1.0, "v1": -3.0}, 0),
                   O({"hold_last": 0.0, "v0": 1.0, "v1": 1.0}, 1), O({"hold_last": 5.0, "v0": 0.0, "v1": 0.0}, -1)]
        bv = Q.block_values(origins, blocks)
        a, b, c = bv["blocks"]
        self.assertEqual((a["name"], a["load"], a["start_ms"], a["n"]), ("a", "idle", 0, 2))
        self.assertEqual((a["hold_last_mae"], a["v0_mae"], a["v1_mae"]), (2.0, 1.0, 3.0))
        self.assertEqual((a["v0_ratio"], a["v1_ratio"]), (0.5, 1.5))
        self.assertEqual((b["n"], b["hold_last_mae"], b["v0_ratio"], b["v1_ratio"]), (1, 0.0, None, None))        # hold-last MAE zero: no ratio
        self.assertEqual((c["n"], c["hold_last_mae"], c["v0_mae"], c["v0_ratio"]), (0, None, None, None))          # an empty block is listed
        self.assertEqual(bv["origins_outside_blocks"], 1)

    def test_a_block_value_is_the_frozen_cell_of_its_origins(self):                  # HAND: |0.1| + |-0.2| + |0.3| = 0.6, 0.6 / 3 = 0.2
        origins = [O({"hold_last": 0.1, "v0": 0.05, "v1": 0.1}, 0), O({"hold_last": -0.2, "v0": -0.1, "v1": -0.2}, 0),
                   O({"hold_last": 0.3, "v0": 0.15, "v1": 0.3}, 0)]
        a = Q.block_values(origins, [EV.Block("a", 0, "idle")])["blocks"][0]
        self.assertEqual(tuple(round(a[k], 9) for k in ("hold_last_mae", "v0_mae", "v1_mae")), (0.2, 0.1, 0.2))      # the module keeps raw values and rounds at the comparison
        self.assertEqual((round(a["v0_ratio"], 9), round(a["v1_ratio"], 9)), (0.5, 1.0))
        cell = S.cell(origins)                                                       # the same numbers as the module's own cell
        self.assertEqual(a["hold_last_mae"], cell["variants"]["hold_last"]["mae"])
        self.assertEqual(a["v0_ratio"], cell["derived"]["v0"]["ratio"])

    def test_blocks_given_out_of_time_order_are_listed_and_counted_in_time_order(self):
        w = world()
        for s in SESSIONS:
            a = Q.analyse_session(w.sd[s]._replace(blocks=list(reversed(w.sd[s].blocks))), w.models)
            self.assertEqual(a["block_list"], w.analysis[s]["block_list"])
            for h in (1, 20):
                self.assertEqual(a["blocks"][h], w.analysis[s]["blocks"][h], (s, h))

    def test_every_block_is_listed_in_log_order(self):
        w = world()
        for s in SESSIONS:
            bv = w.analysis[s]["blocks"][1]["blocks"]
            self.assertEqual([b["name"] for b in bv], [b.name for b in w.sd[s].blocks])
            self.assertEqual([b["start_ms"] for b in bv], [b.start_ms for b in w.sd[s].blocks])

    def test_the_block_counts_add_up_to_the_origins_of_every_interval(self):
        w = world()
        for s in SESSIONS:
            a = w.analysis[s]
            for h in S.GRID:
                bv = a["blocks"][h]
                self.assertEqual(sum(b["n"] for b in bv["blocks"]) + bv["origins_outside_blocks"], a["table"][h]["n_origins"], (s, h))

    def test_an_origin_belongs_to_the_block_that_holds_its_time(self):                # EVAL on the made-up sessions
        w = world()
        sd = w.sd["run1"]
        starts = [b.start_ms for b in sd.blocks]
        origins = S.build_origins(sd.readings, sd.span, 5, w.models, sd.instants_all, sd.instants_cpu, starts)
        counts = [0] * len(starts)
        for o in origins:
            counts[o.block] += 1
        self.assertEqual([b["n"] for b in w.analysis["run1"]["blocks"][5]["blocks"]], counts)
        self.assertTrue(all(sd.blocks[o.block].start_ms <= o.t_ms for o in origins))

    def test_the_window_crosses_blocks_from_20_readings(self):
        self.assertEqual([Q.crosses_blocks(h) for h in S.GRID], [False] * 7 + [True] * 5)


# ==========================================================================
class PipelineTests(unittest.TestCase):
    def test_the_tools_table_is_the_stats_modules_table(self):                        # EVAL
        w = world()
        for s in SESSIONS:
            sd = w.sd[s]
            want = S.interval_table(sd.readings, sd.span, w.models, sd.instants_all, sd.instants_cpu, [b.start_ms for b in sd.blocks])
            self.assertEqual(w.analysis[s]["table"], want, s)

    def test_the_tables_equal_the_frozen_tools_horizons(self):                        # EVAL
        w = world()
        sd = w.sd["run1"]
        for h in (2, 5, 20, 100):
            ev = EV.evaluate_horizon(sd.readings, sd.span, h, w.models, sd.instants_all, sd.instants_cpu)
            cell = w.analysis["run1"]["table"][h]
            self.assertEqual(cell["n_origins"], ev["n_pairs"], h)
            for v in S.VARIANTS:
                self.assertAlmostEqual(cell["cells"]["F0:all"]["variants"][v]["mae"], ev["variants"][v]["F0:all"]["raw"]["mae"], places=12)

    def test_the_grid_is_the_registered_twelve_and_h1_is_the_one_step_set(self):
        w = world()
        for s in SESSIONS:
            self.assertEqual(sorted(w.analysis[s]["table"]), sorted(S.GRID))
            self.assertEqual(w.analysis[s]["table"][1]["n_origins"], w.expected_pairs[s])

    def test_bootstrap_matches_an_independent_loop_with_the_registered_seed(self):     # INDEP
        w = world()
        sd = w.sd["run1"]
        starts = [b.start_ms for b in sd.blocks]
        origins = S.build_origins(sd.readings, sd.span, 20, w.models, sd.instants_all, sd.instants_cpu, starts)
        nb = len(starts)
        sums = {v: [0.0] * nb for v in ("hold_last", "v0", "v1")}
        for o in origins:
            for v in sums:
                sums[v][o.block] += abs(o.errs[v])
        rng = random.Random(20261204)
        ratios = {"v0": [], "v1": []}
        for _ in range(1000):
            idx = [int(rng.random() * nb) for _ in range(nb)]
            hold = math.fsum(sums["hold_last"][b] for b in idx)
            for m in ratios:
                ratios[m].append(math.fsum(sums[m][b] for b in idx) / hold)

        def pct(values, p):
            values = sorted(values)
            pos = p * (len(values) - 1)
            lo = int(math.floor(pos))
            hi = min(lo + 1, len(values) - 1)
            return values[lo] + (values[hi] - values[lo]) * (pos - lo)

        got = w.analysis["run1"]["table"][20]["bootstrap_f0"]
        for m in ratios:
            self.assertAlmostEqual(got[m]["p5"], pct(ratios[m], 0.05), places=12)
            self.assertAlmostEqual(got[m]["p95"], pct(ratios[m], 0.95), places=12)
            self.assertEqual(got[m]["resamples"], 1000)

    def test_the_analysis_is_deterministic(self):
        w = world()
        again = Q.analyse_session(w.sd["monday"], w.models)
        self.assertEqual(again, w.analysis["monday"])

    def test_percentiles_on_a_three_origin_cell_follow_the_registered_rule(self):     # HAND
        t = [F.on_lattice(50.0 + 0.538 * d) for d in (0, 1, 1, -1)]                    # steps 0, +1, 0, -2: hold-last misses -0.538, 0, +1.076
        readings = [EV.Reading(i * 3000, v, 1.0, 20.0) for i, v in enumerate(t)]
        sd = EV.SessionData("run1", readings, (0, 9000), [], [], [EV.Block("a", 0, "idle")], 0)
        a = Q.analyse_session(sd, [EV.Model("v0", 52.0, 0.17, 25.0), EV.Model("v1", 52.0, 0.17, 60.0)])
        hl = a["table"][1]["cells"]["F0:all"]["variants"]["hold_last"]
        self.assertEqual(hl["n"], 3)
        self.assertAlmostEqual(hl["p5"], -0.538 + 0.538 * 0.1)                          # sorted -0.538, 0, 1.076: position 0.1
        self.assertAlmostEqual(hl["p95"], 0.0 + 1.076 * 0.9)                            # position 1.9
        self.assertAlmostEqual(hl["mae"], (0.538 + 0.0 + 1.076) / 3)
        self.assertEqual(a["table"][5]["n_origins"], 0)


# ==========================================================================
class ReaderCheckTests(unittest.TestCase):
    def tables(self):
        return {s: world().analysis[s]["table"] for s in SESSIONS}

    def stored(self):
        return json.loads(json.dumps(world().stored))

    def check(self, stored=None, expected=None):
        return Q.reader_check(self.tables(), self.stored() if stored is None else stored, world().expected_pairs if expected is None else expected)

    def test_the_made_up_stored_numbers_are_reproduced(self):
        r = self.check()
        self.assertEqual(r["pairs_h1"], {s: {"computed": world().expected_pairs[s], "registered": world().expected_pairs[s]} for s in SESSIONS})
        self.assertEqual(r["cells_compared"], 3 * 4 * 5 * 13)                          # 3 sessions, 4 intervals, 5 variants, 13 registered strata
        self.assertEqual(r["cells_not_computed"], 3 * 4 * 5 * 6)                       # F3 (4) and F4b (2) are not registered in 2.2
        self.assertEqual(r["strata_not_computed"], ["F3:down", "F3:flat", "F3:none", "F3:up", "F4b:first60s", "F4b:later"])
        self.assertLessEqual(r["max_abs_diff"], 5e-10)

    def test_the_registered_pair_counts_are_checked(self):
        bad = dict(world().expected_pairs, saturday=world().expected_pairs["saturday"] + 1)
        with self.assertRaises(Q.ReaderCheckError):
            self.check(expected=bad)

    def test_a_changed_stored_count_is_a_refusal(self):
        stored = self.stored()
        stored["sessions"]["monday"]["horizons"]["5"]["variants"]["v1"]["F1:cpu>50"]["n"] += 1
        with self.assertRaises(Q.ReaderCheckError):
            self.check(stored)

    def test_a_changed_stored_number_is_a_refusal_at_nine_decimals(self):
        for key in ("mae", "rmse", "bias", "within1"):
            stored = self.stored()
            cell = stored["sessions"]["run1"]["horizons"]["20"]["variants"]["hold_last"]["F0:all"]
            cell["raw"][key] = round(cell["raw"][key], 9) + 1e-8
            with self.assertRaises(Q.ReaderCheckError, msg=key):
                self.check(stored)

    def test_a_difference_below_the_ninth_decimal_passes(self):
        stored = self.stored()
        cell = stored["sessions"]["run1"]["horizons"]["20"]["variants"]["hold_last"]["F0:all"]
        cell["raw"]["mae"] = round(cell["raw"]["mae"], 9) + 1e-12
        self.check(stored)

    def test_each_registered_interval_and_each_variant_is_checked(self):
        for place in (("one_step", None), ("horizons", "5"), ("horizons", "20"), ("horizons", "100")):
            for variant in S.VARIANTS:
                stored = self.stored()
                block = stored["sessions"]["saturday"][place[0]]
                block = block if place[1] is None else block[place[1]]
                block["variants"][variant]["F0:all"]["raw"]["mae"] += 1e-6
                with self.assertRaises(Q.ReaderCheckError, msg=(place, variant)):
                    self.check(stored)

    def test_a_stored_none_against_a_number_is_a_refusal(self):
        stored = self.stored()
        stored["sessions"]["run1"]["one_step"]["variants"]["v0"]["F0:all"]["raw"]["mae"] = None
        with self.assertRaises(Q.ReaderCheckError):
            self.check(stored)

    def test_the_largest_difference_below_the_ninth_decimal_is_reported(self):
        stored = self.stored()
        stored["sessions"]["run1"]["one_step"]["variants"]["v0"]["F0:all"]["raw"]["mae"] += 1e-11              # far below 5e-10: still reproduced
        r = self.check(stored)
        self.assertAlmostEqual(r["max_abs_diff"], 1e-11, delta=1e-13)

    def test_a_missing_part_of_the_stored_file_is_a_refusal_not_a_crash(self):
        for mutate in (lambda s: s["sessions"].pop("monday"), lambda s: s["sessions"]["run1"]["horizons"].pop("100"),
                       lambda s: s["sessions"]["run1"].pop("one_step"), lambda s: s.pop("sessions")):
            stored = self.stored()
            mutate(stored)
            with self.assertRaises(Q.ReaderCheckError):
                self.check(stored)


# ==========================================================================
def read_bytes_pair(md: Path, js: Path):
    return md.read_bytes(), js.read_bytes()


class CommandLineTests(unittest.TestCase):
    def setUp(self):
        self.w = world()
        self.tmp = Path(tempfile.mkdtemp(prefix="qi_curve_cli_"))
        self.out = self.tmp / "out"
        self.out.mkdir()
        self.md, self.js = self.out / MD_NAME, self.out / JSON_NAME

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_main(self, *, md=None, js=None, runs=None, root=None, pins=None, expected=None, date="2026-12-09", extra=()):
        argv = ["--runs-dir", str(runs or self.w.runs), "--run-date", date, "--out-md", str(md or self.md), "--out-json", str(js or self.js)] + list(extra)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = Q.main(argv, root=root or self.w.root, pins=pins or self.w.pins, expected_pairs=expected or self.w.expected_pairs)
        return code, out.getvalue(), err.getvalue()

    def clone_runs(self) -> Path:
        dst = self.tmp / "runs_copy"
        shutil.copytree(self.w.runs, dst)
        return dst

    # ---- the option list and the arguments
    def test_option_list_is_fixed(self):
        opts = sorted(o for a in Q.build_parser()._actions for o in a.option_strings if o.startswith("--"))
        self.assertEqual(opts, ["--help", "--out-json", "--out-md", "--run-date", "--runs-dir"])

    def test_unknown_options_and_abbreviations_are_refused(self):
        base = ["--runs-dir", "x", "--run-date", "2026-12-09", "--out-md", "a", "--out-json", "b"]
        for extra in (["--horizon", "5"], ["--model", "v0"], ["--stratum", "F0:all"], ["--threshold", "0.9"], ["--seed", "1"], ["--window", "3"]):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as cm:
                Q.main(base + extra)
            self.assertEqual(cm.exception.code, 2, extra)
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            Q.main(["--runs", "x", "--run-date", "2026-12-09", "--out-md", "a", "--out-json", "b"])

    def test_the_run_date_must_be_an_iso_date(self):
        for bad in ("2026-13-01", "2026-12-4", "20261204", "12/04/2026", "", "2026-12-04 ", "2026-02-30"):
            code, _, err = self.run_main(date=bad)
            self.assertEqual(code, 2, bad)
            self.assertIn("run date", err)
        self.assertEqual(list(self.out.iterdir()), [])

    # ---- a run
    def test_a_run_writes_two_files_with_lf_line_endings(self):
        before = {p: sha(p) for p in self.w.runs.iterdir()}
        code, out, err = self.run_main()
        self.assertEqual(code, 0, err)
        self.assertEqual(sorted(p.name for p in self.out.iterdir()), sorted([MD_NAME, JSON_NAME]))
        for p in (self.md, self.js):
            raw = p.read_bytes()
            self.assertNotIn(b"\r", raw)
            self.assertTrue(raw.endswith(b"\n"))
        self.assertEqual({p: sha(p) for p in self.w.runs.iterdir()}, before)               # the inputs are untouched

    def test_the_report_records_the_hashes_and_the_run_date(self):
        code, out, err = self.run_main()
        self.assertEqual(code, 0, err)
        rep = json.loads(self.js.read_text(encoding="utf-8"))
        self.assertEqual(rep["format"], 1)
        self.assertEqual(rep["run_date"], "2026-12-09")
        self.assertEqual(rep["registered_date"], "2026-12-04")
        self.assertEqual(rep["registered_note"], {"path": PREREG_PATH, "sha256_lf": self.w.pins["prereg"]})      # the digest of the file read
        self.assertEqual(rep["tool_sha256_lf"], sha(TOOL))
        self.assertEqual(rep["stats_sha256_lf"], sha(ROOT / "scripts" / "pi_interval_stats.py"))
        self.assertEqual(set(rep["inputs"]), set(self.w.pins) - {"prereg"})
        for key, item in rep["inputs"].items():
            self.assertEqual(item["sha256_lf"], self.w.pins[key], key)
            self.assertNotIn("\\", item["name"])
            self.assertNotIn("/_pi_runs", item["name"])
            self.assertIn(item["sha256_lf"], out)                                           # printed before any scoring

    def test_a_run_never_overwrites(self):
        self.md.write_text("keep", encoding="utf-8")
        code, out, err = self.run_main()
        self.assertEqual(code, 2)
        self.assertIn("already exists", err)
        self.assertEqual(out, "")                                                        # refused before any input was hashed or read
        self.assertEqual(self.md.read_text(encoding="utf-8"), "keep")
        self.assertFalse(self.js.exists())

    def test_an_existing_json_output_alone_is_refused_before_the_markdown_is_created(self):
        self.js.write_text("keep", encoding="utf-8")
        code, out, err = self.run_main()
        self.assertEqual(code, 2)
        self.assertIn("already exists", err)
        self.assertEqual(out, "")
        self.assertEqual(self.js.read_text(encoding="utf-8"), "keep")
        self.assertFalse(self.md.exists())

    def test_an_unexpected_failure_while_writing_leaves_no_half_result(self):
        with self.assertRaises(UnicodeEncodeError):
            Q._write_outputs(self.md, self.js, "fine\n", "a lone surrogate \ud800\n")        # cannot be encoded: raised after the first file exists
        self.assertEqual(list(self.out.iterdir()), [])

    def test_output_paths_with_pi_runs_or_formula_are_refused(self):
        for bad in ("x_pi_runs_y", "x_formula_y", "x_Pi_Runs_z", "x_FORMULA_z"):                  # a file system that ignores case reaches the same folder
            folder = self.tmp / bad
            folder.mkdir()
            code, _, err = self.run_main(md=folder / MD_NAME, js=folder / JSON_NAME)
            self.assertEqual(code, 2, bad)
            self.assertIn("_pi_runs or _formula", err)
            self.assertEqual(list(folder.iterdir()), [])

    def test_nothing_is_written_next_to_the_inputs(self):
        runs = self.clone_runs()
        before = sorted(p.name for p in runs.iterdir())
        code, _, err = self.run_main(runs=runs, md=runs / MD_NAME, js=runs / JSON_NAME)
        self.assertEqual(code, 2)
        self.assertIn("folder of an input", err)
        self.assertEqual(sorted(p.name for p in runs.iterdir()), before)

    def test_the_output_names_are_the_registered_ones(self):
        code, _, err = self.run_main(md=self.out / "other.md")
        self.assertEqual(code, 2)
        self.assertIn("registered name", err)
        code, _, err = self.run_main(js=self.out / "other.json")
        self.assertEqual(code, 2)
        self.assertEqual(list(self.out.iterdir()), [])

    def test_a_missing_folder_or_file_is_an_input_error(self):
        code, out, err = self.run_main(md=self.out / "nope" / MD_NAME, js=self.out / "nope" / JSON_NAME)
        self.assertEqual(code, 2)
        self.assertIn("folder does not exist", err)
        self.assertEqual(out, "")                                                        # refused before any input was hashed or read
        code, out, err = self.run_main(runs=self.tmp / "no_such_folder")
        self.assertEqual(code, 2)
        self.assertIn("not a folder", err)
        self.assertEqual(out, "")
        runs = self.clone_runs()
        (runs / EV.RUN_FILES["saturday_events"]).unlink()
        self.assertEqual(self.run_main(runs=runs)[0], 2)
        self.assertEqual(list(self.out.iterdir()), [])

    def test_a_wrong_pin_is_a_refusal_for_every_pinned_input_and_writes_nothing(self):
        for key in self.w.pins:
            code, _, err = self.run_main(pins=dict(self.w.pins, **{key: "0" * 64}))
            self.assertEqual(code, 3, key)
            self.assertIn("REFUSED", err)
            self.assertEqual(list(self.out.iterdir()), [], key)

    def test_an_off_lattice_reading_is_exit_3(self):
        runs = self.clone_runs()
        path = runs / EV.RUN_FILES["run1_receiver"]
        recs = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
        for r in recs:
            if r.get("type") == "sample" and r["seq"] == 5:
                r["measurements"]["cpu_temperature_c"]["value"] += 0.1
        F.write_jsonl(path, recs)
        code, _, err = self.run_main(runs=runs, pins=pins_of(self.w.root, runs))
        self.assertEqual(code, 3)
        self.assertEqual(list(self.out.iterdir()), [])

    def test_a_nan_in_the_report_stops_the_run_and_writes_nothing(self):
        real = Q.build_report

        def with_nan(*args, **kwargs):
            report = real(*args, **kwargs)
            report["something"] = float("nan")
            return report

        with mock.patch.object(Q, "build_report", with_nan), self.assertRaises(ValueError):
            self.run_main()
        self.assertEqual(list(self.out.iterdir()), [])

    def test_the_hash_ignores_the_line_ending_of_the_file(self):
        (self.tmp / "crlf.txt").write_bytes(b"one\r\ntwo\r\n")
        (self.tmp / "lf.txt").write_bytes(b"one\ntwo\n")
        self.assertEqual(Q.sha256_lf(self.tmp / "crlf.txt"), Q.sha256_lf(self.tmp / "lf.txt"))
        self.assertEqual(Q.sha256_lf(self.tmp / "lf.txt"), hashlib.sha256(b"one\ntwo\n").hexdigest())

    def test_a_failed_reader_check_is_exit_3_and_writes_nothing(self):
        bad = dict(self.w.expected_pairs, run1=self.w.expected_pairs["run1"] + 1)
        code, _, err = self.run_main(expected=bad)
        self.assertEqual(code, 3)
        self.assertIn("REFUSED", err)
        self.assertEqual(list(self.out.iterdir()), [])

    def test_a_changed_stored_json_is_exit_3_when_its_pin_matches(self):
        root = self.tmp / "root_copy"
        shutil.copytree(self.w.root, root)
        path = root / STORED_PATH
        stored = json.loads(path.read_text(encoding="utf-8"))
        stored["sessions"]["monday"]["horizons"]["100"]["variants"]["v0"]["F0:all"]["raw"]["bias"] += 1e-6
        path.write_text(json.dumps(stored, indent=2) + "\n", encoding="utf-8", newline="\n")
        code, _, err = self.run_main(root=root, pins=pins_of(root, self.w.runs))
        self.assertEqual(code, 3)
        self.assertEqual(list(self.out.iterdir()), [])

    def test_an_input_that_changes_during_the_run_is_a_refusal(self):
        runs = self.clone_runs()
        pins = pins_of(self.w.root, runs)
        real = Q.analyse_session

        def touch_then_analyse(*a, **k):
            with open(runs / EV.RUN_FILES["run1_receiver"], "a", encoding="utf-8") as handle:
                handle.write("\n")
            return real(*a, **k)

        with mock.patch.object(Q, "analyse_session", touch_then_analyse):
            code, _, err = self.run_main(runs=runs, pins=pins)
        self.assertEqual(code, 3)
        self.assertEqual(list(self.out.iterdir()), [])

    def test_a_failure_while_writing_leaves_no_half_result(self):
        real = Q.render_markdown
        keep = self.js

        def appear(report):
            keep.write_text("keep", encoding="utf-8")                                     # the json output appears during the run
            return real(report)

        with mock.patch.object(Q, "render_markdown", appear):
            code, _, err = self.run_main()
        self.assertEqual(code, 2)
        self.assertFalse(self.md.exists())                                               # the file this run created is removed
        self.assertEqual(self.js.read_text(encoding="utf-8"), "keep")                  # the one that was not ours is left alone

    def test_the_repository_files_are_not_touched(self):
        tracked = [TOOL, ROOT / "scripts" / "eval_pi_next_value.py", ROOT / "scripts" / "pi_interval_stats.py", ROOT / PREREG_PATH, ROOT / STORED_PATH,
                   ROOT / EV.FILES["v0"], ROOT / EV.FILES["v1"]]
        before = [sha(p) for p in tracked]
        self.assertEqual(self.run_main()[0], 0)
        self.assertEqual([sha(p) for p in tracked], before)

    def test_no_network_no_subprocess(self):
        with mock.patch("socket.socket", side_effect=AssertionError("network")), mock.patch("subprocess.Popen", side_effect=AssertionError("subprocess")):
            self.assertEqual(self.run_main()[0], 0)


# ==========================================================================
class OutputTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.w = world()
        cls.tmp = Path(tempfile.mkdtemp(prefix="qi_curve_out_"))
        cls.paths = []
        cls.runs_done = []
        for name in ("a", "b"):
            out = cls.tmp / name
            out.mkdir()
            md, js = out / MD_NAME, out / JSON_NAME
            argv = ["--runs-dir", str(cls.w.runs), "--run-date", "2026-12-09", "--out-md", str(md), "--out-json", str(js)]
            buf, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(err):
                code = Q.main(argv, root=cls.w.root, pins=cls.w.pins, expected_pairs=cls.w.expected_pairs)
            cls.runs_done.append((code, err.getvalue()))
            cls.paths.append((md, js))
        cls.md = cls.paths[0][0].read_text(encoding="utf-8")
        cls.rep = json.loads(cls.paths[0][1].read_text(encoding="utf-8"))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_both_runs_succeeded(self):
        self.assertEqual(self.runs_done, [(0, ""), (0, "")])

    def test_two_runs_give_identical_files(self):
        (md_a, js_a), (md_b, js_b) = self.paths
        self.assertEqual(md_a.read_bytes(), md_b.read_bytes())
        self.assertEqual(js_a.read_bytes(), js_b.read_bytes())

    def test_the_run_date_is_the_only_difference_a_date_makes(self):
        out = self.tmp / "c"
        out.mkdir()
        argv = ["--runs-dir", str(self.w.runs), "--run-date", "2027-01-15", "--out-md", str(out / MD_NAME), "--out-json", str(out / JSON_NAME)]
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(Q.main(argv, root=self.w.root, pins=self.w.pins, expected_pairs=self.w.expected_pairs), 0)
        for old, new in ((self.paths[0][0], out / MD_NAME), (self.paths[0][1], out / JSON_NAME)):
            a = old.read_text(encoding="utf-8").replace("2026-12-09", "DATE")
            b = new.read_text(encoding="utf-8").replace("2027-01-15", "DATE")
            self.assertEqual(a, b)

    def test_the_markdown_is_rendered_from_the_json_alone(self):
        self.assertEqual(Q.render_markdown(self.rep), self.md)

    def test_no_banned_word_no_private_detail(self):
        text = (self.md + json.dumps(self.rep)).lower()
        for word in BANNED:
            self.assertNotIn(word, text)
        own = {n for n in (Path.home().name.lower(), getpass.getuser().lower()) if len(n) >= 4}      # the account name of whoever runs the tests, read at run time
        for private in sorted(own) + ["c:\\", "/users/", "@"]:
            self.assertNotIn(private, text)
        self.assertIsNone(re.search(r"\b\d{1,3}(\.\d{1,3}){3}\b", text))                    # no IP address
        self.assertIsNone(re.search(r"\b([0-9a-f]{2}[:-]){5}[0-9a-f]{2}\b", text))           # no MAC address

    def test_only_the_registered_label_phrases_are_used_for_decisions(self):
        d = self.rep["decisions"]
        classes = [m["class"] for q in ("QI-1", "QI-2") for m in d[q]["models"].values()]
        classes += [m["class"] for m in d["QI-3"]["sign_rule"].values()]
        classes += [m["class"] for key in ("cpu_rank", "temperature_rank") for m in d["QI-5"][key].values()]
        self.assertEqual(len(classes), 10)
        self.assertTrue(all(c in (CON, INC, NOT) for c in classes))
        for phrase in ("CONSISTENT WITH", "NOT DECIDABLE"):
            self.assertIn(phrase, self.md)

    def test_the_json_has_the_registered_structure(self):
        rep = self.rep
        self.assertIn("EXPLORATORY", rep["status"])
        self.assertIn("No electrical-draw measurement exists on a Pi 3 B+", rep["status"])
        self.assertEqual(rep["grid"], list(S.GRID))
        self.assertEqual(rep["bootstrap"]["resamples"], 1000)
        self.assertEqual(rep["bootstrap"]["seed"], 20261204)
        self.assertTrue(rep["no_session_is_blind"])
        self.assertEqual(rep["roles"], EV.ROLES)
        self.assertEqual(rep["oracle_label"], EV.ORACLE_LABEL)
        self.assertEqual(list(rep["sessions"]), list(SESSIONS))
        self.assertEqual(list(rep["decisions"]), ["QI-1", "QI-2", "QI-3", "QI-4", "QI-5"])
        self.assertEqual(rep["reader_check"]["cells_compared"], 3 * 4 * 5 * 13)
        for s in SESSIONS:
            ses = rep["sessions"][s]
            self.assertEqual(ses["label"], EV.SESSION_LABELS[s])
            self.assertEqual(ses["n_blocks"], len(self.w.sd[s].blocks))
            self.assertEqual(list(ses["intervals"]), [str(h) for h in S.GRID])
            for h in S.GRID:
                iv = ses["intervals"][str(h)]
                self.assertEqual(iv["window_crosses_blocks"], h >= 20)
                self.assertEqual(sorted(iv["cells"]), sorted(S.REGISTERED_STRATA))
                self.assertEqual(len(iv["block_values"]["blocks"]), ses["n_blocks"])
                self.assertEqual(iv["cells"], json.loads(json.dumps(self.w.analysis[s]["table"][h]["cells"])))
                self.assertEqual(iv["bootstrap_f0"], json.loads(json.dumps(self.w.analysis[s]["table"][h]["bootstrap_f0"])))

    def test_every_cell_holds_the_registered_quantities(self):
        cell = self.rep["sessions"]["run1"]["intervals"]["5"]["cells"]["F0:all"]
        for v in S.VARIANTS:
            self.assertEqual(sorted(cell["variants"][v]), ["bias", "mae", "n", "p5", "p95", "rmse", "within1"])
        self.assertEqual(sorted(cell["natural_change"]), ["median", "p90"])
        self.assertIn("unchanged", cell)
        self.assertEqual(sorted(cell["derived"]["v0"]), sorted(["ratio", "removed_share", "leftover_ratio", "n_oracle", "scatter", "lean_share"]))

    def test_the_decisions_are_those_of_the_rules_applied_to_the_tables(self):
        want = Q.decisions({s: {"table": self.w.analysis[s]["table"]} for s in SESSIONS})
        self.assertEqual(self.rep["decisions"], json.loads(json.dumps(want)))

    def test_the_markdown_carries_the_numbers_of_the_json(self):
        for s in SESSIONS:
            for h in S.GRID:
                c = self.rep["sessions"][s]["intervals"][str(h)]["cells"]["F0:all"]
                self.assertIn("%.3f" % c["variants"]["hold_last"]["mae"], self.md)
                self.assertIn("| %d | %d |" % (h, c["n"]), self.md)

    def test_the_markdown_states_the_roles_the_limits_and_the_hazards(self):
        md = self.md
        for needle in ("EXPLORATORY", "None of the three sessions is blind", "opened by the Phase 1 benchmark", "Overlapping origins are not independent",
                       "no p-value", "0.538 C", "What could mislead", "QI-1", "QI-2", "QI-3", "QI-4", "QI-5", "too narrow", "of 3 sessions",
                       "Saturday has no origin above 50 percent CPU", "Amendments: none."):
            self.assertIn(needle, md)

    def test_the_saturday_sentence_follows_the_data(self):
        self.assertEqual(Q.saturday_cpu_sentence(0), "Saturday has no origin above 50 percent CPU.")
        self.assertEqual(Q.saturday_cpu_sentence(7), "Saturday has 7 origins above 50 percent CPU at one reading ahead.")
        cells = self.rep["sessions"]["saturday"]["intervals"]["1"]["cells"]
        self.assertEqual(cells["F1:cpu>50"]["n"], 0)
        self.assertGreater(cells["F1:cpu>5"]["n"], 0)                                     # the made-up Saturday does run at 10 to 45 percent
        self.assertIn("Saturday has no origin above 50 percent CPU.", self.md)

    def test_the_hot_origin_sentence_follows_the_data(self):
        self.assertEqual(Q.hot_origin_sentence({"run1": 5, "monday": 0, "saturday": 0}),
                         "At one reading ahead the origins at 70 C or above number: run 1 5, Monday 0, Saturday 0. A stratum with fewer than 100 origins is not evaluable.")
        counts = {s: self.rep["sessions"][s]["intervals"]["1"]["cells"]["F2:T>=70"]["n"] for s in SESSIONS}
        self.assertIn(Q.hot_origin_sentence(counts), self.md)

    def test_the_bootstrap_range_is_flagged_beside_every_long_interval(self):
        rows = [line for line in self.md.splitlines() if line.startswith("| ") and "window crosses blocks" in line]
        self.assertEqual(len(rows), 3 * 5)                                                # three sessions, five intervals of 20 readings or more
        self.assertTrue(all("too narrow" in line for line in rows))                      # the range is said to be too narrow beside every such range
        self.assertEqual(self.md.count("window crosses blocks"), 3 * 5)

    def test_the_rank_lines_list_the_counted_intervals_and_the_ones_with_the_same_ranking(self):
        for key, label in (("cpu_rank", "CPU bands"), ("temperature_rank", "temperature bands")):
            for m, v in self.rep["decisions"]["QI-5"][key].items():
                want = "- %s, %s: **%s** (the ranking is the same in run 1 and Monday at %d of %d counted intervals; counted: %s; same: %s)" % (
                    m, label, v["class"], v["n_agree"], v["n_counted"], ", ".join(str(h) for h in v["counted"]) or "none", ", ".join(str(h) for h in v["agree"]) or "none")
                self.assertIn(want, self.md)

    def test_qi2_is_judged_on_the_four_longest_intervals(self):
        qi2 = self.rep["decisions"]["QI-2"]
        self.assertEqual(qi2["intervals"], [30, 50, 70, 100])
        for m, v in qi2["models"].items():
            for s, c in v["per_session"].items():
                self.assertEqual(c["of"], 4, (m, s))
        self.assertIn("(intervals 30, 50, 70, 100)", self.md)

    def test_the_hazards_follow_the_plan(self):                                       # notes/PI_PHASE1_COMPLETION_PLAN_2026-12-01.md, "what could mislead" of QI-1 to QI-5
        for needle in ("windows cross load changes by construction", "a model that leans warm can look better", "the sensor step helps hold-last at short intervals",
                       "The oracle is not a forecast", "so a mixed answer is likely", "a description, not two causes", "RMSE weights big misses",
                       "NOT DECIDABLE because the continuous truth is not observed", "move together (hot because loaded)", "strata overlap in time"):
            self.assertIn(needle, self.md)

    def test_the_oracle_sentence_reads_as_a_sentence(self):
        self.assertIn("The oracle variants (each model given the CPU realised in the interval) are descriptive only: each uses information not available at prediction time.", self.md)


# ==========================================================================
class SourceHygieneTests(unittest.TestCase):
    def setUp(self):
        self.src = TOOL.read_text(encoding="utf-8")

    def test_no_clock_no_network_no_subprocess_in_the_source(self):
        for needle in ("datetime.now", "datetime.today", ".utcnow(", "time.time", "time.strftime", "time.localtime", "perf_counter", "import time",
                       "import socket", "urllib", "http.client", "import requests", "subprocess", "os.system", "Popen"):
            self.assertNotIn(needle, self.src, needle)

    def test_files_are_only_opened_for_reading_or_exclusive_creation(self):
        for m in re.finditer(r"open\(([^)]*)\)", self.src):
            args = m.group(1)
            self.assertNotRegex(args, r"""['"][wa]b?\+?['"]""", args)
        for needle in ("write_text", "write_bytes", "shutil", "os.remove", "os.rename", "os.replace", "os.makedirs", ".mkdir("):
            self.assertNotIn(needle, self.src, needle)
        self.assertIn('"x"', self.src)

    def test_the_tool_never_runs_the_frozen_programs(self):
        self.assertNotIn("diagnose_pi_errors", self.src)
        self.assertNotIn("EV.main", self.src)
        self.assertNotIn("fit_pi_temp_model_v1", self.src)

    def test_the_text_of_the_tool_has_no_banned_word(self):
        low = self.src.lower()
        for word in ("validated", "proved", "watts"):
            self.assertNotIn(word, low)


if __name__ == "__main__":
    unittest.main()
