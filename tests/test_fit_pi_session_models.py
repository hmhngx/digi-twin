"""Tests of scripts/fit_pi_session_models.py, the per-session fit and leave-one-session-out tool pre-registered in
notes/PI_PHASE1_PREREG_2026-12-04.md (section 3, cards QW-3 and QW-4).

EVERY INPUT IS SYNTHETIC (made-up receiver, load-runner and logger logs built from tests/blind_fakes.py, made-up series generated from a known
model, made-up tables). Nothing of notes/_pi_runs/ is read and nothing here is a measurement or a result. Expected numbers are worked out by hand
(HAND), recomputed by the frozen tools on the same series (EVAL), or by a second plain implementation of the registered protocol (INDEP).
"""
from __future__ import annotations

import atexit
import contextlib
import copy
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
from types import SimpleNamespace
from typing import Any, Dict, List, Sequence, Tuple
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


TOOL = ROOT / "scripts" / "fit_pi_session_models.py"
Q = _load(TOOL, "fit_pi_session_models_under_test")
S = Q.S                                    # the tool's own module objects, so that a patch in a test reaches the tool
EV = S.EV
V1 = Q.V1
FIT = V1.fit

SESSIONS = ("run1", "monday", "saturday")
STABLE, NOT_STABLE, NOT_DEC, NOT_EVAL = "stable", "not stable", "NOT DECIDABLE", "NOT EVALUABLE"
PREREG_PATH = "notes/PI_PHASE1_PREREG_2026-12-04.md"
STORED_INTERVAL_PATH = "notes/PI_INTERVAL_CURVE_RESULTS_2026-12-04.json"
MD_NAME, JSON_NAME = "PI_SESSION_FITS_RESULTS_2026-12-04.md", "PI_SESSION_FITS_RESULTS_2026-12-04.json"
BANNED = ("validated", "proved", "power", "watts")
FORBIDDEN_NAMES = ("receiver_20261206T213340Z.jsonl", "stimulus_blind.jsonl", "blind_logger.jsonl")
GRID = tuple(FIT.TAU_GRID_S)


def sha(path: Any) -> str:
    return hashlib.sha256(Path(path).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


# --------------------------------------------------------------------------
# An audit hook records every file the program opens while a test asks for it (the "no glob, only the registered files" tests)
# --------------------------------------------------------------------------
_OPENED: List[str] = []
_RECORDING = [False]


def _hook(event: str, args: Tuple[Any, ...]) -> None:
    if _RECORDING[0] and event == "open" and args and isinstance(args[0], (str, bytes, Path)):
        _OPENED.append(str(args[0]))


sys.addaudithook(_hook)


# --------------------------------------------------------------------------
# Series generated from a known model (the held CPU of reading k drives the interval (t_k, t_k+1]; this is exactly the held load of the fit)
# --------------------------------------------------------------------------
def levels_pattern(n: int, seed: int = 5) -> List[float]:
    rng = random.Random(seed)
    out: List[float] = []
    while len(out) < n:
        out += [float(rng.choice([0, 0, 10, 25, 40, 60, 80, 100]))] * rng.randint(8, 30)
    return out[:n]


def exact_readings(levels: Sequence[float], a: float, b: float, tau: float, *, dt_ms: int = 3000, t0: float = 50.0, start: int = 1_000_000,
                   noise: float = 0.0, seed: int = 1) -> List[Any]:
    rng = random.Random(seed)
    temp = t0
    out = []
    for k, cpu in enumerate(levels):
        out.append(EV.Reading(start + k * dt_ms, temp, cpu, 20.0 + (k % 7)))
        e = math.exp(-dt_ms / 1000.0 / tau)
        temp = temp * e + (a + b * cpu) * (1.0 - e) + (rng.gauss(0.0, noise) if noise else 0.0)
    return out


def session_data(readings: Sequence[Any], n_blocks: int = 6, name: str = "saturday") -> Any:
    lo, hi = readings[0].t_ms, readings[-1].t_ms
    step = (hi - lo) // n_blocks
    blocks = [EV.Block("b%d" % i, lo + i * step, "idle") for i in range(n_blocks)]
    return EV.SessionData(name, list(readings), (lo, hi), [], [], blocks, 0)


@functools.lru_cache(maxsize=None)
def known_session(a: float = 51.5, b: float = 0.2, tau: float = 60.0, n: int = 420, noise: float = 0.0, seed: int = 1, n_blocks: int = 6) -> Any:
    return session_data(exact_readings(levels_pattern(n), a, b, tau, noise=noise, seed=seed), n_blocks)


def starts_of(sd: Any) -> List[int]:
    return sorted(b.start_ms for b in sd.blocks)


# --------------------------------------------------------------------------
# Made-up sessions in the three file formats (receiver + phase log; receiver + apps phase log; logger + events), as the interval tool's tests do
# --------------------------------------------------------------------------
SCHED_MAIN = [("open_idle", "idle", 0, 240), ("p01", "cpu", 35, 120), ("p02", "cpu", 85, 90), ("p03", "cpu", 10, 120), ("p04", "cpu", 60, 150),
              ("p05", "cpu", 100, 60), ("p06", "idle", 0, 120), ("p07", "cpu", 20, 120), ("p08", "cpu", 70, 60), ("p09", "cpu", 45, 120),
              ("p10", "cpu", 95, 90), ("close_rest", "idle", 0, 210)]
SCHED_SAT = [("open_idle", "idle", 0, 240), ("t1", "cpu", 35, 150), ("t2", "idle", 0, 120), ("t3", "cpu", 10, 120), ("t4", "cpu", 45, 150),
             ("t5", "idle", 0, 120), ("t6", "cpu", 20, 150), ("t7", "cpu", 30, 120), ("t8", "idle", 0, 150), ("t9", "cpu", 5, 90)]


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


def logger_with_memory(sim: Dict[str, Any]) -> List[Dict[str, Any]]:
    recs = F.logger_records(sim)
    for rec in recs:
        if rec.get("type") == "sample":
            rec["mem_pct"] = 22.0
    return recs


def write_session_files(runs: Path, *, saturday_memory: bool = True) -> None:
    f = EV.RUN_FILES
    sim1 = F.simulate(SCHED_MAIN, seed=31)
    sim2 = F.simulate(SCHED_MAIN, seed=32, a=51.0, b=0.2, tau=30.0)
    sim3 = F.simulate(SCHED_SAT, seed=33, a=50.5, tau=40.0)
    F.write_jsonl(runs / f["run1_receiver"], sim1["receiver"])
    F.write_jsonl(runs / f["run1_phases"], sim1["stimulus"])
    F.write_jsonl(runs / f["monday_receiver"], sim2["receiver"])
    F.write_jsonl(runs / f["monday_phases"], with_apps(sim2["stimulus"]))
    F.write_jsonl(runs / f["saturday_logger"], logger_with_memory(sim3) if saturday_memory else F.logger_records(sim3))
    F.write_jsonl(runs / f["saturday_events"], saturday_events(sim3))


def same_pair(a: Any, b: Any) -> bool:
    keys = ("fold", "horizon_s", "origin_ms", "target_ms", "dt_s", "t_origin", "t_target", "cpu_segs", "mem_segs")
    return all(getattr(a, k) == getattr(b, k) for k in keys)


def raw_sha(path: Any) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def specs_for(runs: Path) -> List[Any]:
    return [s._replace(receiver_sha256=raw_sha(runs / s.receiver), phase_log_sha256=raw_sha(runs / s.phase_log)) for s in V1.POOL_SPECS]


def pins_of(root: Path, runs: Path) -> Dict[str, str]:
    pins = {k: sha(p) for k, p in EV._input_paths(root, runs).items()}
    pins["prereg"] = sha(root / PREREG_PATH)
    pins["stored_interval"] = sha(root / STORED_INTERVAL_PATH)
    return pins


class World:
    """One made-up repository root (model files, placeholder notes, a candidate file written from the made-up pool, the stored interval JSON the
    interval tool would have written), one run folder."""

    def __init__(self, saturday_memory: bool = True) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="qw_fit_world_"))
        atexit.register(shutil.rmtree, str(self.tmp), True)
        self.root = self.tmp / "root"
        (self.root / "notes").mkdir(parents=True)
        shutil.copyfile(ROOT / EV.FILES["v0"], self.root / EV.FILES["v0"])
        (self.root / EV.FILES["design_note"]).write_text("made-up design note\n", encoding="utf-8", newline="\n")
        (self.root / PREREG_PATH).write_text("made-up registration\n", encoding="utf-8", newline="\n")
        self.runs = self.tmp / "runs"
        self.runs.mkdir()
        write_session_files(self.runs, saturday_memory=saturday_memory)
        self.specs = specs_for(self.runs)
        self.pool = V1.load_pool(self.runs, self.specs)
        cfit = V1.fit_full(self.pool, "C1")
        self.candidate_fit = cfit
        self.pairs_by_session = {s.ident: sum(1 for p in self.pool.pairs if p.fold == s.ident) for s in self.specs}
        cand = {"fits": {"C1": V1._fit_json(cfit, True, V1.grid_points("C1"))}, "pool": {"pairs_by_session": self.pairs_by_session}}
        self.write_candidate(self.root, cand)
        self.models = EV.load_models(self.root)
        self.sd = {s: EV.load_session(s, self.runs) for s in SESSIONS}
        self.write_stored_interval(self.root)
        self.expected_pairs = {s: len(S.build_origins(self.sd[s].readings, self.sd[s].span, 1, self.models, self.sd[s].instants_all, self.sd[s].instants_cpu,
                                                      sorted(b.start_ms for b in self.sd[s].blocks))) for s in SESSIONS}
        self.pins = pins_of(self.root, self.runs)

    @staticmethod
    def write_candidate(root: Path, cand: Dict[str, Any]) -> None:
        (root / EV.FILES["v1"]).write_text(json.dumps(cand, indent=2) + "\n", encoding="utf-8", newline="\n")

    def write_stored_interval(self, root: Path) -> None:
        sd = self.sd["saturday"]
        table = S.interval_table(sd.readings, sd.span, self.models, sd.instants_all, sd.instants_cpu, sorted(b.start_ms for b in sd.blocks))
        stored = {"sessions": {"saturday": {"intervals": {str(h): {"n_origins": table[h]["n_origins"], "cells": table[h]["cells"]} for h in S.GRID}}}}
        (root / STORED_INTERVAL_PATH).write_text(json.dumps(stored, indent=2) + "\n", encoding="utf-8", newline="\n")


@functools.lru_cache(maxsize=None)
def world(saturday_memory: bool = True) -> World:
    return World(saturday_memory)


# ==========================================================================
class PinAndConstantTests(unittest.TestCase):
    def test_pins_are_the_files(self):
        self.assertEqual(Q.PIN_PREREG, sha(ROOT / PREREG_PATH))
        self.assertEqual(Q.PIN_STORED_INTERVAL, sha(ROOT / STORED_INTERVAL_PATH))
        self.assertEqual(Q.PIN_STATS, sha(ROOT / "scripts" / "pi_interval_stats.py"))
        self.assertEqual(Q.PIN_V1, sha(ROOT / "scripts" / "fit_pi_temp_model_v1.py"))
        self.assertEqual(Q.PIN_BASELINE, sha(ROOT / "scripts" / "eval_pi_v0_baseline.py"))
        self.assertEqual(Q.PIN_APPS, sha(ROOT / "scripts" / "score_pi_apps_session.py"))
        self.assertEqual(Q.PIN_FORMULA, sha(ROOT / "scripts" / "fit_pi_thermal_formula.py"))
        self.assertEqual(Q.S.PIN_EVAL_TOOL, sha(ROOT / "scripts" / "eval_pi_next_value.py"))
        self.assertEqual(Q.PREREG_PATH, PREREG_PATH)
        self.assertEqual(Q.STORED_INTERVAL_PATH, STORED_INTERVAL_PATH)
        self.assertEqual({k: v for k, v in Q.PINS.items() if k not in ("prereg", "stored_interval")}, dict(EV.PINS))
        self.assertEqual((Q.PINS["prereg"], Q.PINS["stored_interval"]), (Q.PIN_PREREG, Q.PIN_STORED_INTERVAL))

    def test_the_registered_pins_are_the_ones_of_the_note(self):
        text = (ROOT / PREREG_PATH).read_text(encoding="utf-8")
        self.assertIn(Q.PIN_V1, text)                                              # section 1 of the note
        self.assertIn(Q.S.PIN_EVAL_TOOL, text)
        self.assertEqual(Q.PIN_PREREG, "3e2171d383df463ccbd9c77f7e0b270685678c615f4a844d5f28833a875a4e34")

    def test_the_chain_pins_are_listed_by_file_name(self):
        self.assertEqual(Q.CHAIN_PINS, {"fit_pi_temp_model_v1.py": Q.PIN_V1, "eval_pi_v0_baseline.py": Q.PIN_BASELINE, "score_pi_apps_session.py": Q.PIN_APPS,
                                        "fit_pi_thermal_formula.py": Q.PIN_FORMULA, "pi_interval_stats.py": Q.PIN_STATS})
        self.assertEqual(set(Q.CHAIN_DIGESTS), set(Q.CHAIN_PINS))
        self.assertEqual(Q.CHAIN_DIGESTS, Q.CHAIN_PINS)

    def test_a_wrong_pin_of_a_loaded_module_is_refused(self):
        with self.assertRaises(Q.PinError):
            Q._load_pinned("fit_pi_temp_model_v1.py", "fit_v1_wrong_pin_probe_for_session_fit", "0" * 64)

    def test_a_wrong_pin_in_the_chain_is_refused_before_anything_is_imported(self):
        for name in Q.CHAIN_PINS:
            with self.assertRaises(Q.PinError, msg=name):
                Q._check_chain(dict(Q.CHAIN_PINS, **{name: "0" * 64}))
        Q._check_chain(dict(Q.CHAIN_PINS))

    def test_registered_constants(self):
        self.assertEqual(Q.TAU_GRID, (10, 15, 20, 30, 45, 60, 90, 120, 180, 240, 360, 480, 720, 1080, 1620, 2400))
        self.assertEqual(Q.TAU_GRID, GRID)
        self.assertEqual(Q.HORIZONS_S, (15, 30, 60, 120, 240, 300))
        self.assertEqual(Q.TOL_MS, 1500)
        self.assertEqual((Q.BOOT_N, Q.BOOT_SEED, Q.BOOT_PCT), (1000, 20261204, (0.05, 0.95)))
        self.assertEqual((Q.TAU_STABLE_RATIO, Q.TAU_NOT_STABLE_RATIO), ((3, 2), 2))
        self.assertEqual((Q.A_STABLE_C, Q.A_NOT_STABLE_C), (0.538, 1.076))
        self.assertEqual((Q.SKILL_ONE_STEP, Q.SKILL_LONG), (1.05, 0.95))
        self.assertEqual((Q.FOLD_H_ONE, Q.FOLD_H_LONG), (1, 100))
        self.assertEqual((Q.A_MIN_FOLDS, Q.B_MIN_FOLDS, Q.N_FOLDS), (3, 2, 3))
        self.assertEqual(Q.MIN_EVIDENCE, 100)
        self.assertEqual(Q.HIGH_LOAD_STRATA, ("F1:cpu>50", "F2:T>=70"))
        self.assertEqual((Q.HIGH_LOAD_KEY, Q.HIGH_LOAD_KEYS), ("high_load", ("F1:cpu>50", "F2:T>=70", "high_load")))
        self.assertEqual(Q.SESSIONS, SESSIONS)
        self.assertEqual(Q.EXPECTED_PAIRS_H1, {"run1": 660, "monday": 1240, "saturday": 2597})
        self.assertEqual((Q.OUT_MD_NAME, Q.OUT_JSON_NAME), (MD_NAME, JSON_NAME))
        self.assertEqual(Q.REGISTERED_DATE, "2026-12-04")
        self.assertEqual(Q.GRID, (1, 2, 3, 5, 7, 10, 15, 20, 30, 50, 70, 100))
        self.assertEqual(Q.FOLDS, (("i", ("run1", "monday"), "saturday"), ("ii", ("monday", "saturday"), "run1"), ("iii", ("run1", "saturday"), "monday")))
        self.assertEqual(Q.SESSION_PAIRS, (("run1", "monday"), ("run1", "saturday"), ("monday", "saturday")))

    def test_the_same_registered_numbers_are_in_the_note(self):
        text = (ROOT / PREREG_PATH).read_text(encoding="utf-8")
        for needle in ("(10, 15, 20, 30, 45, 60, 90, 120, 180, 240, 360, 480, 720, 1080, 1620, 2400)", "horizons 15, 30, 60, 120, 240 and 300",
                       "within 1.5 s", "1000 resamples, seed 20261204", "<= 1.5", "> 2", "<= 0.538 C", "> 1.076 C", "<= 1.05 in 3 of 3 folds",
                       "<= 0.95 in at least 2 of 3 folds", "Train on run 1 and Monday, test Saturday", "Train on Monday and Saturday, test run 1",
                       "Train on run 1 and Saturday, test Monday"):
            self.assertIn(needle, text)

    def test_the_grid_and_horizons_are_those_of_the_imported_fit_tool(self):
        self.assertEqual(Q.TAU_GRID, tuple(V1.TAU_GRID_S))
        self.assertEqual(Q.HORIZONS_S, tuple(V1.HORIZONS_S))
        self.assertEqual(Q.TOL_MS, V1.TOL_MS)
        self.assertEqual([g.tau for g in V1.grid_points("C1")], list(GRID))

    def test_sessions_are_the_three_registered_ones_and_no_blind_session(self):
        self.assertEqual(len(Q.SESSIONS), 3)
        self.assertEqual(Q.IDENT, {"run1": "run1_2026-10-30", "monday": "apps_session2_2026-11-10", "saturday": "saturday"})
        self.assertEqual([s.ident for s in V1.POOL_SPECS], [Q.IDENT["run1"], Q.IDENT["monday"]])


# ==========================================================================
class TauRuleTests(unittest.TestCase):
    def label(self, t1, t2, e1=False, e2=False):
        return Q.tau_label(t1, e1, t2, e2)["label"]

    def test_ratio_exactly_1_5_is_stable(self):
        for lo, hi in ((20, 30), (30, 45), (60, 90), (720, 1080), (1080, 1620)):
            self.assertEqual(self.label(lo, hi), STABLE, (lo, hi))
            self.assertEqual(self.label(hi, lo), STABLE, (hi, lo))                          # the order of the sessions does not matter

    def test_equal_taus_are_stable(self):
        self.assertEqual(self.label(60, 60), STABLE)

    def test_a_ratio_above_1_5_and_up_to_2_is_not_decidable(self):
        self.assertEqual(self.label(20, 31), NOT_DEC)                                      # 1.55
        self.assertEqual(self.label(45, 90), NOT_DEC)                                      # exactly 2
        self.assertEqual(self.label(30, 60), NOT_DEC)
        self.assertEqual(self.label(240, 480), NOT_DEC)
        self.assertEqual(self.label(60, 120), NOT_DEC)

    def test_a_ratio_above_2_is_not_stable(self):
        self.assertEqual(self.label(30, 61), NOT_STABLE)                                   # 2.0333
        self.assertEqual(self.label(20, 60), NOT_STABLE)
        self.assertEqual(self.label(10, 2400), NOT_STABLE)
        self.assertEqual(self.label(2400, 60), NOT_STABLE)

    def test_either_edge_makes_it_not_decidable_whatever_the_ratio(self):
        self.assertEqual(self.label(10, 10, e1=True, e2=True), NOT_DEC)                    # equal taus on the edge are still not stable
        self.assertEqual(self.label(10, 15, e1=True), NOT_DEC)
        self.assertEqual(self.label(60, 2400, e2=True), NOT_DEC)                           # a ratio of 40 would otherwise be not stable
        self.assertEqual(self.label(30, 60, e1=True), NOT_DEC)

    def test_the_ratio_is_reported_as_larger_over_smaller(self):
        r = Q.tau_label(60, False, 20, False)
        self.assertEqual((r["larger"], r["smaller"]), (60, 20))
        self.assertEqual(r["ratio"], 3.0)

    def test_the_comparison_is_made_in_exact_integers(self):
        # 2 * larger <= 3 * smaller, with no division: 3 / 2 is exactly the boundary, one more grid-unit is not
        self.assertEqual(self.label(1000, 1500), STABLE)
        self.assertEqual(self.label(1000, 1501), NOT_DEC)
        self.assertEqual(self.label(1000, 2000), NOT_DEC)
        self.assertEqual(self.label(1000, 2001), NOT_STABLE)


class AlphaRuleTests(unittest.TestCase):
    def test_a_difference_of_exactly_0_538_is_stable(self):
        self.assertEqual(Q.a_label(50.0, 50.538)["label"], STABLE)
        self.assertEqual(Q.a_label(50.538, 50.0)["label"], STABLE)
        self.assertEqual(Q.a_label(50.0, 50.0)["label"], STABLE)
        self.assertEqual(Q.a_label(50.0, 50.5380000004)["label"], STABLE)                  # nine-decimal guard

    def test_just_above_0_538_is_not_decidable(self):
        self.assertEqual(Q.a_label(50.0, 50.539)["label"], NOT_DEC)
        self.assertEqual(Q.a_label(50.0, 50.5380000006)["label"], NOT_DEC)

    def test_exactly_1_076_is_not_decidable_and_above_it_is_not_stable(self):
        self.assertEqual(Q.a_label(50.0, 51.076)["label"], NOT_DEC)
        self.assertEqual(Q.a_label(50.0, 51.0760000004)["label"], NOT_DEC)                 # nine-decimal guard
        self.assertEqual(Q.a_label(50.0, 51.077)["label"], NOT_STABLE)
        self.assertEqual(Q.a_label(53.5, 50.0)["label"], NOT_STABLE)

    def test_the_difference_is_reported(self):
        self.assertAlmostEqual(Q.a_label(52.0, 50.5)["difference"], 1.5, places=12)


class StructureRuleTests(unittest.TestCase):
    def pair(self, tau, a):
        return {"tau": {"label": tau}, "a": {"label": a}}

    def test_all_six_stable_is_stable(self):
        self.assertEqual(Q.structure_label([self.pair(STABLE, STABLE)] * 3)["label"], STABLE)

    def test_one_not_stable_part_makes_it_not_stable_whatever_the_rest(self):
        for bad in (self.pair(NOT_STABLE, STABLE), self.pair(STABLE, NOT_STABLE), self.pair(NOT_STABLE, NOT_DEC)):
            for rest in (STABLE, NOT_DEC):
                pairs = [bad, self.pair(rest, rest), self.pair(rest, rest)]
                self.assertEqual(Q.structure_label(pairs)["label"], NOT_STABLE, (bad, rest))
                self.assertEqual(Q.structure_label(list(reversed(pairs)))["label"], NOT_STABLE)

    def test_a_single_not_decidable_part_with_no_not_stable_part_is_not_decidable(self):
        for i in range(3):
            for part in ("tau", "a"):
                pairs = [self.pair(STABLE, STABLE) for _ in range(3)]
                pairs[i][part] = {"label": NOT_DEC}
                self.assertEqual(Q.structure_label(pairs)["label"], NOT_DEC, (i, part))

    def test_no_pair_at_all_is_not_decidable_and_never_stable(self):
        r = Q.structure_label([])
        self.assertEqual((r["label"], r["of"]), (NOT_DEC, 0))

    def test_the_counts_are_listed(self):
        r = Q.structure_label([self.pair(STABLE, NOT_STABLE), self.pair(NOT_DEC, STABLE), self.pair(STABLE, STABLE)])
        self.assertEqual((r["stable_parts"], r["not_stable_parts"], r["not_decidable_parts"], r["of"]), (4, 1, 1, 6))


class Qw3DecisionTests(unittest.TestCase):
    def fits(self, **kw):
        base = {"run1": {"tau": 60, "edge": None, "a": 50.0}, "monday": {"tau": 60, "edge": None, "a": 50.0}, "saturday": {"tau": 60, "edge": None, "a": 50.0}}
        for s, v in kw.items():
            base[s] = dict(base[s], **v)
        return base

    def test_the_three_pairs_in_the_registered_order(self):
        d = Q.qw3_decisions(self.fits())
        self.assertEqual([p["sessions"] for p in d["pairs"]], [["run1", "monday"], ["run1", "saturday"], ["monday", "saturday"]])

    def test_everything_alike_is_stable_and_the_prediction_is_not_met(self):
        d = Q.qw3_decisions(self.fits())
        self.assertEqual(d["structure"]["label"], STABLE)
        self.assertFalse(d["prediction"]["met"])

    def test_one_odd_session_marks_the_two_pairs_that_contain_it(self):
        d = Q.qw3_decisions(self.fits(saturday={"a": 52.0}))                               # 2 C away: more than two steps
        labels = {tuple(p["sessions"]): p["a"]["label"] for p in d["pairs"]}
        self.assertEqual(labels, {("run1", "monday"): STABLE, ("run1", "saturday"): NOT_STABLE, ("monday", "saturday"): NOT_STABLE})
        self.assertEqual(d["structure"]["label"], NOT_STABLE)
        self.assertTrue(d["prediction"]["met"])

    def test_the_prediction_is_about_a_only(self):
        d = Q.qw3_decisions(self.fits(saturday={"tau": 300}))                              # tau not stable, a stable
        self.assertEqual(d["structure"]["label"], NOT_STABLE)
        self.assertFalse(d["prediction"]["met"])

    def test_a_not_decidable_part_does_not_meet_the_prediction(self):
        d = Q.qw3_decisions(self.fits(saturday={"a": 50.8}))                               # between one and two steps
        self.assertEqual([p["a"]["label"] for p in d["pairs"]], [STABLE, NOT_DEC, NOT_DEC])
        self.assertFalse(d["prediction"]["met"])
        self.assertEqual(d["structure"]["label"], NOT_DEC)

    def test_the_edge_flag_of_a_session_reaches_its_pairs(self):
        d = Q.qw3_decisions(self.fits(monday={"edge": "last", "tau": 2400}))
        labels = {tuple(p["sessions"]): p["tau"]["label"] for p in d["pairs"]}
        self.assertEqual(labels, {("run1", "monday"): NOT_DEC, ("run1", "saturday"): STABLE, ("monday", "saturday"): NOT_DEC})

    def test_the_prediction_is_worded_as_registered(self):
        d = Q.qw3_decisions(self.fits())
        self.assertIn("not stable", d["prediction"]["statement"])
        self.assertIn("at least one pair", d["prediction"]["statement"])


# ==========================================================================
class Qw4RuleTests(unittest.TestCase):
    def by_fold(self, one, long, n1=500, n100=400):
        return {f: {1: (n1, one[i]), 100: (n100, long[i])} for i, f in enumerate(("i", "ii", "iii"))}

    def test_ratio_exactly_1_05_counts_for_rule_a_and_just_above_does_not(self):
        r = Q.qw4_rules(self.by_fold((1.05, 1.0500000004, 1.0), (2, 2, 2)))
        self.assertEqual((r["a"]["k"], r["a"]["of"], r["a"]["needed"]), (3, 3, 3))
        r = Q.qw4_rules(self.by_fold((1.05, 1.051, 1.0), (2, 2, 2)))
        self.assertEqual(r["a"]["k"], 2)
        r = Q.qw4_rules(self.by_fold((1.05, 1.0500000006, 1.0), (2, 2, 2)))
        self.assertEqual(r["a"]["k"], 2)

    def test_ratio_exactly_0_95_counts_for_rule_b_and_just_above_does_not(self):
        r = Q.qw4_rules(self.by_fold((2, 2, 2), (0.95, 0.9500000004, 0.951)))
        self.assertEqual((r["b"]["k"], r["b"]["of"], r["b"]["needed"]), (2, 3, 2))
        r = Q.qw4_rules(self.by_fold((2, 2, 2), (0.95, 0.951, 0.96)))
        self.assertEqual(r["b"]["k"], 1)

    def test_rule_a_uses_one_reading_and_rule_b_uses_100_readings(self):
        r = Q.qw4_rules(self.by_fold((1.0, 1.0, 1.0), (2.0, 2.0, 2.0)))
        self.assertEqual((r["a"]["k"], r["b"]["k"]), (3, 0))
        r = Q.qw4_rules(self.by_fold((2.0, 2.0, 2.0), (0.5, 0.5, 0.5)))
        self.assertEqual((r["a"]["k"], r["b"]["k"]), (0, 3))

    def test_the_counts_are_per_fold_and_listed(self):
        r = Q.qw4_rules(self.by_fold((1.0, 2.0, 1.0), (0.5, 2.0, 0.5)))
        self.assertEqual(r["a"]["per_fold"], {"i": True, "ii": False, "iii": True})
        self.assertEqual(r["b"]["per_fold"], {"i": True, "ii": False, "iii": True})

    def test_fewer_than_100_origins_is_not_evaluable_and_does_not_count(self):
        r = Q.qw4_rules({"i": {1: (99, 0.5), 100: (99, 0.5)}, "ii": {1: (100, 0.5), 100: (100, 0.5)}, "iii": {1: (100, 0.5), 100: (100, 0.5)}})
        self.assertEqual((r["a"]["k"], r["a"]["evaluable"], r["a"]["per_fold"]["i"]), (2, 2, None))
        self.assertEqual((r["b"]["k"], r["b"]["evaluable"]), (2, 2))
        self.assertTrue(all(r[x]["per_fold"]["i"] is None for x in ("a", "b")))

    def test_a_missing_ratio_is_not_evaluable(self):
        r = Q.qw4_rules({"i": {1: (500, None), 100: (500, None)}, "ii": {1: (500, 1.0), 100: (500, 0.5)}, "iii": {1: (500, 1.0), 100: (500, 0.5)}})
        self.assertEqual((r["a"]["k"], r["a"]["evaluable"]), (2, 2))

    def test_rule_a_needs_all_three_folds_and_rule_b_two(self):
        self.assertEqual(Q.A_MIN_FOLDS, 3)
        self.assertEqual(Q.B_MIN_FOLDS, 2)
        r = Q.qw4_rules(self.by_fold((1.0, 1.0, 1.06), (0.5, 0.5, 2.0)))
        self.assertEqual((r["a"]["k"] >= r["a"]["needed"], r["b"]["k"] >= r["b"]["needed"]), (False, True))

    def test_a_rule_is_met_at_exactly_the_needed_number_of_folds_and_not_below(self):
        r = Q.qw4_rules(self.by_fold((1.0, 1.0, 1.0), (0.5, 0.5, 2.0)))
        self.assertEqual((r["a"]["k"], r["a"]["met"], r["b"]["k"], r["b"]["met"]), (3, True, 2, True))
        r = Q.qw4_rules(self.by_fold((1.0, 1.0, 1.06), (0.5, 2.0, 2.0)))
        self.assertEqual((r["a"]["k"], r["a"]["met"], r["b"]["k"], r["b"]["met"]), (2, False, 1, False))
        r = Q.qw4_rules(self.by_fold((1.0, 1.0, 1.0), (0.5, 0.5, 0.5)))
        self.assertEqual((r["a"]["met"], r["b"]["met"]), (True, True))

    def test_the_stored_fold_i_numbers_make_rule_a_unreachable(self):                      # HAND: 1.185 at one reading is above 1.05 whatever folds ii and iii give
        r = Q.qw4_rules(self.by_fold((1.18543419666382, 0.5, 0.5), (1.307483, 0.5, 0.5)))
        self.assertEqual((r["a"]["k"], r["b"]["k"]), (2, 2))
        self.assertLess(r["a"]["k"], r["a"]["needed"])


class ExtrapolationTests(unittest.TestCase):
    # Made-up counts of origins at one reading ahead. "high_load" is the number of origins in F1:cpu>50 OR F2:T>=70 (each origin once); it is at
    # least the larger of the two strata, so the values below are lower bounds of the stored numbers of notes/PI_NEXT_VALUE_EVAL_DESIGN_2026-11-20.md.
    COUNTS = {"run1": {"F1:cpu>50": 171, "F2:T>=70": 5, "high_load": 171}, "monday": {"F1:cpu>50": 420, "F2:T>=70": 179, "high_load": 430},
              "saturday": {"F1:cpu>50": 0, "F2:T>=70": 0, "high_load": 0}}

    @staticmethod
    def counts(run1, monday, saturday):
        return {"run1": {"high_load": run1}, "monday": {"high_load": monday}, "saturday": {"high_load": saturday}}

    def ex(self, counts, train, test):
        return Q.extrapolation(counts, train, test)

    def test_the_stored_counts_of_the_note_flag_folds_ii_and_iii_and_not_i(self):         # HAND
        i = self.ex(self.COUNTS, ("run1", "monday"), "saturday")
        ii = self.ex(self.COUNTS, ("monday", "saturday"), "run1")
        iii = self.ex(self.COUNTS, ("run1", "saturday"), "monday")
        self.assertEqual((i["flag"], ii["flag"], iii["flag"]), (False, True, True))
        self.assertEqual((i["training_holders"], ii["training_holders"], iii["training_holders"]), (["run1", "monday"], ["monday"], ["run1"]))
        self.assertEqual((i["reading_a"], ii["reading_a"], iii["reading_a"]), (False, True, True))
        self.assertEqual((i["reading_b"], ii["reading_b"], iii["reading_b"]), (False, False, False))

    def test_reading_b_the_held_out_session_has_a_regime_the_training_pool_lacks(self):
        e = self.ex(self.counts(60, 430, 0), ("run1", "saturday"), "monday")
        self.assertEqual((e["training_holders"], e["reading_a"], e["reading_b"], e["flag"]), ([], False, True, True))
        self.assertEqual((e["pool_total"], e["test_count"]), (60, 430))

    def test_no_flag_when_both_training_sessions_hold_the_regime_and_the_test_adds_nothing(self):
        e = self.ex(self.counts(300, 300, 0), ("run1", "monday"), "saturday")
        self.assertEqual((e["flag"], e["reading_a"], e["reading_b"]), (False, False, False))

    def test_the_session_floor_of_reading_a_is_100_origins_inclusive(self):
        self.assertEqual(self.ex(self.counts(100, 99, 0), ("run1", "monday"), "saturday")["training_holders"], ["run1"])
        self.assertEqual(self.ex(self.counts(99, 100, 0), ("run1", "monday"), "saturday")["training_holders"], ["monday"])
        self.assertEqual(self.ex(self.counts(100, 100, 0), ("run1", "monday"), "saturday")["training_holders"], ["run1", "monday"])
        self.assertTrue(self.ex(self.counts(100, 99, 0), ("run1", "monday"), "saturday")["reading_a"])
        self.assertFalse(self.ex(self.counts(100, 100, 0), ("run1", "monday"), "saturday")["reading_a"])
        self.assertFalse(self.ex(self.counts(99, 99, 0), ("run1", "monday"), "saturday")["reading_a"])             # nobody holds it: not reading a

    def test_the_pool_floor_of_reading_b_is_100_origins_and_the_test_floor_is_100(self):
        self.assertTrue(self.ex(self.counts(40, 59, 100), ("run1", "monday"), "saturday")["reading_b"])            # pool 99, test 100
        self.assertFalse(self.ex(self.counts(41, 59, 100), ("run1", "monday"), "saturday")["reading_b"])           # pool 100 reaches the floor
        self.assertFalse(self.ex(self.counts(40, 59, 99), ("run1", "monday"), "saturday")["reading_b"])            # the test itself has only 99

    def test_the_counts_are_listed_for_every_session(self):
        e = self.ex(self.COUNTS, ("run1", "monday"), "saturday")
        self.assertEqual(e["counts"], self.COUNTS)
        self.assertEqual((e["train"], e["test"]), (["run1", "monday"], "saturday"))
        self.assertEqual(e["regime"], "origins in F1:cpu>50 or F2:T>=70 at one reading ahead")


# ==========================================================================
class PairTests(unittest.TestCase):
    def regular(self, n=50):
        return session_data(exact_readings([10.0] * n, 50.0, 0.1, 60.0), 2)

    def test_pair_counts_on_a_regular_series_by_hand(self):                                # HAND: 50 readings, 3 s apart
        pairs, skipped, mem = Q.saturday_pairs(self.regular(50))
        by_h: Dict[int, int] = {}
        for p in pairs:
            by_h[p.horizon_s] = by_h.get(p.horizon_s, 0) + 1
        self.assertEqual(by_h, {15: 45, 30: 40, 60: 30, 120: 10})                           # 240 and 300 s do not fit in 147 s
        self.assertEqual(len(pairs), 125)
        self.assertEqual(skipped["no_target"], 50 * 6 - 125)
        self.assertEqual(mem, "memory readings of the file")

    def test_every_pair_is_inside_the_span_and_never_joins_two_sessions(self):
        sd = self.regular(60)
        pairs, _, _ = Q.saturday_pairs(sd)
        lo, hi = sd.span
        for p in pairs:
            self.assertTrue(lo <= p.origin_ms < p.target_ms <= hi)
            self.assertEqual(p.fold, "saturday")
        short = EV.SessionData("saturday", sd.readings, (sd.readings[10].t_ms, sd.readings[40].t_ms), [], [], sd.blocks, 0)
        pairs2, skipped2, _ = Q.saturday_pairs(short)
        self.assertTrue(all(short.span[0] <= p.origin_ms and p.target_ms <= short.span[1] for p in pairs2))
        self.assertGreater(skipped2["target_outside_fold"], 0)                             # a target past the end of the span is dropped
        self.assertTrue(all(p.origin_ms >= short.span[0] for p in pairs2))

    def indep_pairs(self, sd, load_from):
        """INDEP: the registered pair rule written from the note: every reading in the span is an origin; for each horizon the nearest reading to
        origin + h within 1.5 s (the earlier one on a tie); target after the origin and in the span; the load defined at the origin."""
        times = [r.t_ms for r in sd.readings]
        lo, hi = sd.span
        out = set()
        for r in sd.readings:
            if not lo <= r.t_ms <= hi:
                continue
            if not any(c.t_ms <= r.t_ms for c in sd.readings if load_from(c)):
                continue
            for h in (15, 30, 60, 120, 240, 300):
                want = r.t_ms + h * 1000
                best = None
                for t in times:
                    d = abs(t - want)
                    if d <= 1500 and (best is None or (d, t) < (abs(best - want), best)):
                        best = t
                if best is None or best <= r.t_ms or not lo <= best <= hi:
                    continue
                out.add((r.t_ms, best, h))
        return out

    def test_irregular_series_matches_an_independent_pair_rule(self):                      # INDEP
        rng = random.Random(11)
        t = 2_000_000
        rows = []
        for k in range(160):
            rows.append(EV.Reading(t, 50.0 + 0.01 * k, None if k < 2 else float(rng.choice([0, 20, 70])), None if k < 4 else 21.0))
            t += rng.choice([1200, 2900, 3000, 3100, 4700, 6100])
        sd = session_data(rows, 3)
        pairs, _, _ = Q.saturday_pairs(sd)
        got = {(p.origin_ms, p.target_ms, p.horizon_s) for p in pairs}
        want = self.indep_pairs(sd, lambda c: c.cpu is not None and c.mem is not None)
        self.assertEqual(got, want)
        self.assertGreater(len(got), 100)

    def test_the_target_window_is_inclusive_at_1_5_s_and_ties_go_to_the_earlier_reading(self):     # HAND
        base = 5_000_000
        rows = [EV.Reading(base, 50.0, 10.0, 20.0), EV.Reading(base + 13_500, 50.5, 10.0, 20.0), EV.Reading(base + 16_500, 51.0, 10.0, 20.0),
                EV.Reading(base + 30_000, 51.5, 10.0, 20.0)]
        sd = session_data(rows, 1)
        got = {(p.origin_ms - base, p.target_ms - base, p.horizon_s) for p in Q.saturday_pairs(sd)[0]}
        self.assertIn((0, 13_500, 15), got)                                                # exactly 1.5 s early: inside; the tie goes to the earlier reading
        self.assertNotIn((0, 16_500, 15), got)
        rows2 = [EV.Reading(base, 50.0, 10.0, 20.0), EV.Reading(base + 16_501, 50.5, 10.0, 20.0)]
        self.assertEqual(Q.saturday_pairs(session_data(rows2, 1))[0], [])                  # 1501 ms off: no target

    def test_the_origin_needs_a_load_reading_at_or_before_it(self):
        base = 5_000_000
        rows = [EV.Reading(base + 3000 * k, 50.0 + k, None if k < 3 else 10.0, 20.0) for k in range(30)]
        pairs, skipped, _ = Q.saturday_pairs(session_data(rows, 1))
        self.assertTrue(all(p.origin_ms >= base + 3 * 3000 for p in pairs))
        self.assertGreater(skipped["no_load"], 0)

    def test_the_load_over_the_pair_is_the_held_series_of_the_readings(self):              # HAND
        base = 7_000_000
        cpus = [0.0, 50.0, 100.0, 100.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0]
        rows = [EV.Reading(base + 3000 * k, 50.0, cpus[k], 20.0) for k in range(10)]
        pairs, _, _ = Q.saturday_pairs(session_data(rows, 1))
        p = next(q for q in pairs if q.origin_ms == base and q.horizon_s == 15)
        self.assertEqual(p.cpu_segs, [(0.0, 3.0, 0.0), (3.0, 6.0, 50.0), (6.0, 9.0, 100.0), (9.0, 12.0, 100.0), (12.0, 15.0, 0.0)])

    def test_memory_stand_in_only_when_the_file_has_no_memory_reading_at_all(self):
        base = 5_000_000
        rows = [EV.Reading(base + 3000 * k, 50.0, 10.0, None) for k in range(30)]
        pairs, _, mem = Q.saturday_pairs(session_data(rows, 1))
        self.assertGreater(len(pairs), 0)
        self.assertEqual(mem, "the CPU series (the file holds no memory reading)")
        rows2 = [EV.Reading(base + 3000 * k, 50.0, 10.0, None if k < 20 else 20.0) for k in range(30)]
        pairs2, _, mem2 = Q.saturday_pairs(session_data(rows2, 1))
        self.assertEqual(mem2, "memory readings of the file")
        self.assertTrue(all(p.origin_ms >= base + 20 * 3000 for p in pairs2))              # a memory reading is still needed at the origin

    def test_the_pairs_of_the_imported_pool_are_the_pairs_of_the_fit_tool(self):           # EVAL
        w = world()
        pairs, skipped, info = Q.load_pairs(w.runs, w.specs, w.sd)
        self.assertEqual(sorted(pairs), sorted(SESSIONS))
        for s in ("run1", "monday"):
            want = [p for p in w.pool.pairs if p.fold == Q.IDENT[s]]
            self.assertEqual(len(pairs[s]), len(want))
            self.assertTrue(all(same_pair(a, b) for a, b in zip(pairs[s], want)))
            self.assertEqual(skipped[s], w.pool.skipped[Q.IDENT[s]])
        self.assertTrue(all(p.fold == "saturday" for p in pairs["saturday"]))
        self.assertEqual(info["saturday_memory"], "memory readings of the file")


# ==========================================================================
def indep_fit(readings: Sequence[Any], span: Tuple[int, int], tau_grid: Sequence[int] = GRID) -> Dict[int, Dict[str, Any]]:
    """INDEP: the fit of the note in plain Python, written from the definitions (no helper of the frozen tools): pairs, held load, exact integral of
    the exponentially weighted load, normal equations of two columns, b >= 0 by refitting with b = 0."""
    import bisect
    times = [r.t_ms for r in readings]
    lo, hi = span
    loads = [(c.t_ms, c.cpu) for c in readings if c.cpu is not None and c.mem is not None]
    load_t = [t for t, _ in loads]
    by_time = {r.t_ms: r for r in readings}
    pairs = []                                                  # (dt, T0, T1, [(s0, s1, held value)]) with the times in ms
    for r in readings:
        if not lo <= r.t_ms <= hi or not load_t or load_t[0] > r.t_ms:
            continue
        for h in (15, 30, 60, 120, 240, 300):
            want = r.t_ms + h * 1000
            cand = [(abs(t - want), t) for t in times[max(0, bisect.bisect_left(times, want) - 1): bisect.bisect_left(times, want) + 1] if abs(t - want) <= 1500]
            if not cand:
                continue
            t1 = min(cand)[1]
            if t1 <= r.t_ms or not lo <= t1 <= hi:
                continue
            cuts = [r.t_ms] + [t for t in load_t[bisect.bisect_right(load_t, r.t_ms): bisect.bisect_left(load_t, t1)]] + [t1]
            segs = [(s0, s1, loads[bisect.bisect_right(load_t, s0) - 1][1]) for s0, s1 in zip(cuts, cuts[1:])]
            pairs.append((r.t_ms, t1, r.temp, by_time[t1].temp, segs))
    out: Dict[int, Dict[str, Any]] = {}
    for tau in tau_grid:
        data = []
        for t0, t1, T0, T1, segs in pairs:
            dt = (t1 - t0) / 1000.0
            w = 1.0 - math.exp(-dt / tau)
            integral = sum(v * (math.exp(-(t1 - s1) / 1000.0 / tau) - math.exp(-(t1 - s0) / 1000.0 / tau)) for s0, s1, v in segs)
            data.append((w, integral, T1 - T0 * math.exp(-dt / tau)))
        sxx00 = math.fsum(w * w for w, _, _ in data)
        sxx01 = math.fsum(w * ic for w, ic, _ in data)
        sxx11 = math.fsum(ic * ic for _, ic, _ in data)
        sxy0 = math.fsum(w * y for w, _, y in data)
        sxy1 = math.fsum(ic * y for _, ic, y in data)
        det = sxx00 * sxx11 - sxx01 ** 2
        a = (sxy0 * sxx11 - sxx01 * sxy1) / det
        b = (sxx00 * sxy1 - sxx01 * sxy0) / det
        zero = False
        if b < 0:
            a, b, zero = sxy0 / sxx00, 0.0, True
        sse = math.fsum((y - a * w - b * ic) ** 2 for w, ic, y in data)
        out[tau] = {"a": a, "b": b, "sse": sse, "b_zero": zero, "n": len(data)}
    return out


class FitTests(unittest.TestCase):
    def pairs_of(self, sd):
        return Q.saturday_pairs(sd)[0]

    def test_the_skipped_counts_and_pairs_of_each_pooled_session_are_its_own(self):        # HAND: a made-up pool with different counts per session
        pool = SimpleNamespace(pairs=[SimpleNamespace(fold=Q.IDENT["run1"]), SimpleNamespace(fold=Q.IDENT["monday"]), SimpleNamespace(fold=Q.IDENT["monday"])],
                               skipped={Q.IDENT["run1"]: {"no_target": 1}, Q.IDENT["monday"]: {"no_target": 2}})
        with mock.patch.object(V1, "load_pool", return_value=pool), mock.patch.object(Q, "saturday_pairs", return_value=([], {"no_target": 3}, Q.MEM_FILE)):
            pairs, skipped, info = Q.load_pairs(Path("."), [], {"saturday": None})
        self.assertEqual(skipped, {"run1": {"no_target": 1}, "monday": {"no_target": 2}, "saturday": {"no_target": 3}})
        self.assertEqual({s: len(p) for s, p in pairs.items()}, {"run1": 1, "monday": 2, "saturday": 0})
        self.assertEqual(info, {"saturday_memory": Q.MEM_FILE})

    def test_a_series_generated_by_the_model_gives_the_model_back(self):
        for a, b, tau in ((51.5, 0.2, 60.0), (49.0, 0.35, 20.0), (52.0, 0.1, 240.0)):
            sd = known_session(a, b, tau)
            f = Q.summarise_fit(Q.fit_pairs(self.pairs_of(sd)))
            self.assertTrue(f["usable"])
            self.assertEqual(f["tau"], int(tau))
            self.assertAlmostEqual(f["a"], a, places=6)
            self.assertAlmostEqual(f["b"], b, places=6)
            self.assertLess(f["sse"], 1e-6)
            self.assertIsNone(f["edge"])
            self.assertFalse(f["b_refit_at_zero"])

    def test_the_profile_has_one_value_per_grid_tau_in_grid_order(self):
        f = Q.summarise_fit(Q.fit_pairs(self.pairs_of(known_session(noise=0.2, seed=3))))
        self.assertEqual([e["tau"] for e in f["profile"]], list(GRID))
        self.assertTrue(all(e["sse"] is not None and e["sse"] >= 0 for e in f["profile"]))
        self.assertEqual(f["sse"], min(e["sse"] for e in f["profile"]))
        self.assertEqual(f["tau"], next(e["tau"] for e in f["profile"] if e["sse"] == f["sse"]))

    def test_the_fit_equals_an_independent_plain_python_fit_at_every_tau(self):            # INDEP
        sd = known_session(51.0, 0.18, 45.0, noise=0.25, seed=9)
        f = Q.summarise_fit(Q.fit_pairs(self.pairs_of(sd)))
        ind = indep_fit(sd.readings, sd.span)
        for e in f["profile"]:
            self.assertAlmostEqual(e["sse"], ind[e["tau"]]["sse"], delta=1e-6 * max(1.0, ind[e["tau"]]["sse"]), msg=e["tau"])
        best = min(ind, key=lambda t: (ind[t]["sse"], t))
        self.assertEqual(f["tau"], best)
        self.assertAlmostEqual(f["a"], ind[best]["a"], places=9)
        self.assertAlmostEqual(f["b"], ind[best]["b"], places=9)
        self.assertEqual(f["n_pairs"], ind[best]["n"])

    def test_the_best_three_steady_values_are_a_plus_100_b_of_each_taus_own_fit(self):      # INDEP
        sd = known_session(51.0, 0.18, 45.0, noise=0.25, seed=9)
        f = Q.summarise_fit(Q.fit_pairs(self.pairs_of(sd)))
        ind = indep_fit(sd.readings, sd.span)
        order = sorted(ind, key=lambda t: (ind[t]["sse"], t))[:3]
        self.assertEqual([e["tau"] for e in f["best_three"]], order)
        for e in f["best_three"]:
            self.assertAlmostEqual(e["steady_at_100pct_cpu"], ind[e["tau"]]["a"] + 100.0 * ind[e["tau"]]["b"], places=7)
            self.assertAlmostEqual(e["sse"], ind[e["tau"]]["sse"], delta=1e-6 * max(1.0, ind[e["tau"]]["sse"]))
        vals = [e["steady_at_100pct_cpu"] for e in f["best_three"]]
        self.assertAlmostEqual(f["steady_spread_c"], max(vals) - min(vals), places=12)
        self.assertNotIn("not_well_identified", f)                                         # no label is registered for it

    def test_a_negative_b_is_refitted_at_zero_and_flagged(self):
        sd = known_session(53.0, -0.2, 60.0)
        f = Q.summarise_fit(Q.fit_pairs(self.pairs_of(sd)))
        self.assertTrue(f["b_refit_at_zero"])
        self.assertEqual(f["b"], 0.0)
        ind = indep_fit(sd.readings, sd.span)
        self.assertAlmostEqual(f["a"], ind[f["tau"]]["a"], places=9)
        for e in f["best_three"]:                                                            # each of the best three carries its own flag
            self.assertEqual(e["b_refit_at_zero"], ind[e["tau"]]["b_zero"], e["tau"])
            self.assertAlmostEqual(e["steady_at_100pct_cpu"], e["a"] + 100.0 * e["b"], places=9)
        self.assertTrue(any(e["b_refit_at_zero"] for e in f["best_three"]))

    def test_the_edge_is_flagged_on_the_first_and_the_last_grid_value(self):
        f1 = Q.summarise_fit(Q.fit_pairs(self.pairs_of(known_session(51.5, 0.2, 10.0))))
        self.assertEqual((f1["tau"], f1["edge"]), (10, "first"))
        f2 = Q.summarise_fit(Q.fit_pairs(self.pairs_of(known_session(51.5, 0.2, 2400.0))))
        self.assertEqual((f2["tau"], f2["edge"]), (2400, "last"))
        f3 = Q.summarise_fit(Q.fit_pairs(self.pairs_of(known_session(51.5, 0.2, 15.0))))
        self.assertEqual((f3["tau"], f3["edge"]), (15, None))                             # the second grid value is not an edge
        f4 = Q.summarise_fit(Q.fit_pairs(self.pairs_of(known_session(51.5, 0.2, 1620.0))))
        self.assertEqual((f4["tau"], f4["edge"]), (1620, None))

    def test_a_tie_goes_to_the_smaller_tau(self):
        pairs = self.pairs_of(known_session(noise=0.2, seed=3))
        real = V1.solve_constrained

        def equal_everywhere(st, nonneg):
            out = real(st, nonneg)
            return None if out is None else (out[0], 1.0, out[2])

        with mock.patch.object(V1, "solve_constrained", equal_everywhere):
            f = Q.summarise_fit(Q.fit_pairs(pairs))
        self.assertEqual(f["tau"], 10)
        self.assertEqual(f["edge"], "first")

    def test_too_few_pairs_is_an_unusable_fit_not_a_crash(self):
        f = Q.summarise_fit(Q.fit_pairs([]))
        self.assertFalse(f["usable"])
        self.assertIsNone(f["tau"])
        self.assertEqual(f["profile"], [{"tau": t, "sse": None} for t in GRID])

    def test_the_stored_sse_is_the_sum_of_squared_misses(self):
        pairs = self.pairs_of(known_session(noise=0.3, seed=4))
        f = Q.summarise_fit(Q.fit_pairs(pairs))
        direct = Q.direct_sse(pairs, f["a"], f["b"], f["tau"])
        self.assertAlmostEqual(direct, f["sse"], delta=1e-6 * f["sse"])
        self.assertEqual(Q.direct_sse([], 1.0, 1.0, 60), 0.0)

    def test_a_disagreement_with_the_fit_tools_own_profile_is_a_refusal(self):
        pairs = self.pairs_of(known_session(noise=0.3, seed=4))
        real = V1.fit_scenarios

        def shifted(pool, column, scenarios):
            out = real(pool, column, scenarios)
            sse = list(out["full"].grid_sse)
            sse[3] = sse[3] * (1.0 + 1e-12)                                                # one value of the profile, one part in 10**12 off
            out["full"] = out["full"]._replace(grid_sse=sse)
            return out

        Q.fit_pairs(pairs)
        with mock.patch.object(V1, "fit_scenarios", shifted), self.assertRaises(Q.RefusalError):
            Q.fit_pairs(pairs)

    def test_the_direct_residual_check_stops_a_difference_above_1e_6_and_lets_smaller_ones_pass(self):
        pairs = self.pairs_of(known_session(noise=0.3, seed=4))
        real = Q.direct_sse
        with mock.patch.object(Q, "direct_sse", lambda *args: real(*args) * (1.0 + 1e-4)), self.assertRaises(Q.RefusalError):
            Q.checked_fit(pairs)
        with mock.patch.object(Q, "direct_sse", lambda *args: real(*args) * (1.0 + 1e-8)):
            f, _pf = Q.checked_fit(pairs)
        self.assertTrue(f["usable"])
        self.assertAlmostEqual(f["direct_sse"], f["sse"], delta=1e-6 * f["sse"])

    def test_direct_sse_by_hand(self):                                                     # HAND: one pair, T0 = 50, a = 50, b = 0, cpu 0: the model keeps 50
        rows = [EV.Reading(1_000_000 + 3000 * k, 50.0 + (2.0 if k == 5 else 0.0), 0.0, 20.0) for k in range(10)]
        pairs = Q.saturday_pairs(session_data(rows, 1))[0]
        p = next(q for q in pairs if q.origin_ms == 1_000_000 and q.horizon_s == 15)
        self.assertEqual(p.t_target, 52.0)
        self.assertAlmostEqual(Q.direct_sse([p], 50.0, 0.0, 60), 4.0, places=12)          # (50 - 52)^2

    def test_two_runs_give_identical_fits(self):
        pairs = self.pairs_of(known_session(noise=0.2, seed=3))
        self.assertEqual(Q.summarise_fit(Q.fit_pairs(pairs)), Q.summarise_fit(Q.fit_pairs(list(pairs))))

    def test_a_pooled_fit_is_the_fit_of_both_sessions_pairs_together(self):
        s1, s2 = known_session(51.0, 0.2, 60.0, noise=0.2, seed=2), known_session(51.0, 0.2, 60.0, noise=0.2, seed=3)
        p1, p2 = self.pairs_of(s1), self.pairs_of(s2)
        pooled = Q.summarise_fit(Q.fit_pairs(p1 + p2))
        self.assertEqual(pooled["n_pairs"], len(p1) + len(p2))
        pool = V1.Pool()
        pool.pairs = p1 + p2
        self.assertEqual(pooled["sse"], V1.fit_full(pool, "C1").sse)


# ==========================================================================
class BlockAndBootstrapTests(unittest.TestCase):
    def setUp(self):
        self.sd = known_session(51.0, 0.2, 60.0, noise=0.3, seed=6, n_blocks=7)
        self.pairs = Q.saturday_pairs(self.sd)[0]
        self.starts = starts_of(self.sd)

    def test_a_pair_belongs_to_the_block_that_holds_its_origin_time(self):
        self.assertEqual(Q.block_of(self.starts[0], self.starts), 0)
        self.assertEqual(Q.block_of(self.starts[1] - 1, self.starts), 0)
        self.assertEqual(Q.block_of(self.starts[1], self.starts), 1)
        self.assertEqual(Q.block_of(self.starts[-1] + 10**9, self.starts), len(self.starts) - 1)
        self.assertEqual(Q.block_of(self.starts[0] - 1, self.starts), -1)

    def test_the_registered_draws_match_an_independent_loop(self):                         # INDEP
        rng = random.Random(20261204)
        want = [[int(rng.random() * 7) for _ in range(7)] for _ in range(25)]
        self.assertEqual(Q.draws(7, 25, 20261204), want)
        self.assertTrue(all(0 <= b < 7 for d in want for b in d))

    def test_draws_are_reproducible_and_the_seed_matters(self):
        self.assertEqual(Q.draws(9, 30, 20261204), Q.draws(9, 30, 20261204))
        self.assertNotEqual(Q.draws(9, 30, 20261204), Q.draws(9, 30, 20261205))

    def test_a_fresh_generator_is_used_for_every_call(self):
        first = Q.draws(6, 10, 20261204)
        Q.draws(6, 99, 20261204)
        self.assertEqual(Q.draws(6, 10, 20261204), first)

    def test_block_statistics_add_up_to_the_pairs(self):
        bs = Q.block_statistics(self.pairs, self.starts)
        self.assertEqual(bs["outside"], 0)
        for tau, per_block in bs["stats"].items():
            self.assertEqual(sum(s.n for s in per_block), len(self.pairs))
            self.assertEqual(len(per_block), len(self.starts))
        self.assertEqual(sorted(bs["stats"]), list(GRID))

    def test_pairs_before_the_first_block_are_left_out_and_counted(self):
        late = self.starts[1:]
        bs = Q.block_statistics(self.pairs, late)
        n_before = sum(1 for p in self.pairs if p.origin_ms < late[0])
        self.assertEqual(bs["outside"], n_before)
        self.assertGreater(n_before, 0)
        self.assertEqual(sum(s.n for s in bs["stats"][60]), len(self.pairs) - n_before)

    def test_all_blocks_once_give_the_full_data_fit(self):
        bs = Q.block_statistics(self.pairs, self.starts)
        per_tau = {t: Q.sum_stats([bs["stats"][t][i] for i in range(len(self.starts))]) for t in GRID}
        got = Q.refit_from_stats(per_tau)
        full = Q.summarise_fit(Q.fit_pairs(self.pairs))
        self.assertEqual(got["tau"], full["tau"])
        self.assertAlmostEqual(got["a"], full["a"], places=9)
        self.assertAlmostEqual(got["b"], full["b"], places=9)

    def test_every_resample_equals_a_brute_force_refit_on_the_duplicated_pairs(self):     # INDEP
        n_res = 12
        fits, outside = Q.bootstrap_fits(self.pairs, self.starts, n_res, 20261204)
        self.assertEqual(outside, 0)
        by_block: Dict[int, List[Any]] = {}
        for p in self.pairs:
            by_block.setdefault(Q.block_of(p.origin_ms, self.starts), []).append(p)
        rng = random.Random(20261204)
        nb = len(self.starts)
        for r in range(n_res):
            idx = [int(rng.random() * nb) for _ in range(nb)]
            dup = [p for b in idx for p in by_block.get(b, [])]
            pool = V1.Pool()
            pool.pairs = dup
            ref = V1.fit_full(pool, "C1")
            got = fits[r]
            self.assertIsNotNone(got)
            self.assertEqual(got["tau"], ref.params["tau"], r)
            self.assertAlmostEqual(got["a"], ref.params["a"], places=7, msg=r)
            self.assertAlmostEqual(got["b"], ref.params["b"], places=7, msg=r)
            self.assertEqual(got["b_refit_at_zero"], "b" in ref.dropped)

    def test_whole_blocks_a_block_drawn_twice_counts_twice(self):
        # one block drawn nb times: the resample is that block alone, repeated
        bs = Q.block_statistics(self.pairs, self.starts)
        nb = len(self.starts)
        only = {t: Q.sum_stats([bs["stats"][t][2]] * nb) for t in GRID}
        got = Q.refit_from_stats(only)
        block_pairs = [p for p in self.pairs if Q.block_of(p.origin_ms, self.starts) == 2] * nb
        pool = V1.Pool()
        pool.pairs = block_pairs
        ref = V1.fit_full(pool, "C1")
        self.assertEqual(got["tau"], ref.params["tau"])
        self.assertAlmostEqual(got["a"], ref.params["a"], places=7)

    def test_the_statistics_of_the_blocks_are_added_field_by_field(self):
        bs = Q.block_statistics(self.pairs, self.starts)
        parts = [bs["stats"][60][i] for i in (0, 2, 2, 5)]
        self.assertGreater(len({p.n for p in parts}), 1)
        total = Q.sum_stats(parts)
        self.assertEqual(total.n, sum(p.n for p in parts))
        for i in range(len(total.xtx)):
            self.assertAlmostEqual(total.xtx[i], math.fsum(p.xtx[i] for p in parts), places=9)
        for i in range(len(total.xty)):
            self.assertAlmostEqual(total.xty[i], math.fsum(p.xty[i] for p in parts), places=9)
        self.assertAlmostEqual(total.yy, math.fsum(p.yy for p in parts), places=9)
        self.assertEqual(Q.sum_stats([]).n, 0)

    def test_a_negative_b_is_refitted_at_zero_in_every_resample_and_counted(self):
        sd = known_session(53.0, -0.2, 60.0, n_blocks=7)
        pairs = Q.saturday_pairs(sd)[0]
        fits, _outside = Q.bootstrap_fits(pairs, starts_of(sd), 10, 20261204)
        self.assertTrue(all(f is not None and f["b"] == 0.0 and f["b_refit_at_zero"] for f in fits))
        self.assertEqual(Q.summarise_bootstrap(fits, 0, 7)["b_zero"], 10)

    def test_a_tie_between_time_constants_inside_a_resample_goes_to_the_smaller(self):
        bs = Q.block_statistics(self.pairs, self.starts)
        same = {t: bs["stats"][60][1] for t in GRID}                                       # the same statistics at every tau: equal sums everywhere
        self.assertEqual(Q.refit_from_stats(same)["tau"], 10)

    def test_a_resample_that_cannot_be_fitted_is_none(self):
        empty = {t: Q.sum_stats([V1.stats_of([], 2)]) for t in GRID}
        self.assertIsNone(Q.refit_from_stats(empty))

    def test_the_bootstrap_is_reproducible(self):
        a = Q.bootstrap_fits(self.pairs, self.starts, 15, 20261204)
        b = Q.bootstrap_fits(self.pairs, self.starts, 15, 20261204)
        self.assertEqual(a, b)
        c = Q.bootstrap_fits(self.pairs, self.starts, 15, 1)
        self.assertNotEqual(a[0], c[0])

    def test_the_summary_follows_the_registered_percentile_rule(self):                     # HAND: positions 0.05 * 4 = 0.2 and 0.95 * 4 = 3.8
        fits = [{"tau": t, "a": float(i + 1), "b": 0.1 * (i + 1), "b_refit_at_zero": False} for i, t in enumerate((10, 20, 30, 45, 2400))]
        s = Q.summarise_bootstrap(fits, 0, 5)
        self.assertAlmostEqual(s["a"]["p5"], 1.2, places=12)
        self.assertAlmostEqual(s["a"]["p95"], 4.8, places=12)
        self.assertAlmostEqual(s["b"]["p5"], 0.12, places=12)
        self.assertAlmostEqual(s["tau"]["p5"], 10 + (20 - 10) * 0.2, places=12)
        self.assertAlmostEqual(s["tau"]["p95"], 45 + (2400 - 45) * 0.8, places=9)
        self.assertEqual((s["resamples_used"], s["resamples_requested"], s["resamples_skipped"]), (5, 5, 0))

    def test_the_summary_counts_edges_zero_b_and_skips(self):
        fits = [{"tau": 10, "a": 1.0, "b": 0.0, "b_refit_at_zero": True}, {"tau": 2400, "a": 2.0, "b": 0.1, "b_refit_at_zero": False},
                {"tau": 2400, "a": 3.0, "b": 0.2, "b_refit_at_zero": False}, None, {"tau": 60, "a": 4.0, "b": 0.3, "b_refit_at_zero": False}]
        s = Q.summarise_bootstrap(fits, 2, 7)
        self.assertEqual((s["resamples_used"], s["resamples_skipped"], s["resamples_requested"]), (4, 1, 5))
        self.assertEqual((s["tau_first_edge"], s["tau_last_edge"], s["b_zero"]), (1, 2, 1))                # the two edges are counted apart
        self.assertEqual((s["tau_counts"]["60"], s["tau_counts"]["10"], s["tau_counts"]["2400"]), (1, 1, 2))
        self.assertEqual(sorted(s["tau_counts"], key=int), [str(t) for t in GRID])
        self.assertEqual(s["pairs_outside_blocks"], 2)
        self.assertEqual(s["n_blocks"], 7)

    def test_an_empty_summary_has_no_numbers_not_a_crash(self):
        s = Q.summarise_bootstrap([None, None], 0, 3)
        self.assertEqual(s["resamples_used"], 0)
        self.assertIsNone(s["a"]["p5"])
        self.assertIsNone(s["tau"]["p95"])

    def test_every_value_in_a_summary_is_a_finite_number_or_none(self):
        s = Q.summarise_bootstrap(Q.bootstrap_fits(self.pairs, self.starts, 20, 20261204)[0], 0, len(self.starts))
        json.dumps(s, allow_nan=False)


# ==========================================================================
class ReaderCheckTests(unittest.TestCase):
    def setUp(self):
        w = world()
        self.cfit = w.candidate_fit
        self.counts = dict(w.pairs_by_session)
        self.stored = json.loads((w.root / EV.FILES["v1"]).read_text(encoding="utf-8"))

    def check(self, stored=None, counts=None, cfit=None):
        return Q.check_pooled_fit(cfit or self.cfit, counts or self.counts, stored or self.stored)

    def test_the_stored_candidate_is_reproduced(self):
        r = self.check()
        self.assertEqual(r["n_pairs"], sum(self.counts.values()))
        self.assertLess(r["max_abs_diff_a_b"], 5e-10)
        self.assertEqual(r["profile_points"], 16)

    def test_a_changed_count_of_pairs_is_a_refusal(self):
        s = json.loads(json.dumps(self.stored))
        s["fits"]["C1"]["n_pairs"] += 1
        with self.assertRaises(Q.ReaderCheckError):
            self.check(s)

    def test_the_counts_by_session_must_add_up_to_the_fitted_pairs(self):
        small = {k: 5 for k in self.counts}
        s = json.loads(json.dumps(self.stored))
        s["pool"]["pairs_by_session"] = dict(small)                                        # stored and computed counts agree with each other, not with the fit
        with self.assertRaises(Q.ReaderCheckError):
            self.check(s, counts=small)

    def test_a_changed_count_of_one_session_is_a_refusal(self):
        s = json.loads(json.dumps(self.stored))
        key = sorted(s["pool"]["pairs_by_session"])[0]
        s["pool"]["pairs_by_session"][key] += 1
        with self.assertRaises(Q.ReaderCheckError):
            self.check(s)

    def test_a_changed_tau_is_a_refusal(self):
        s = json.loads(json.dumps(self.stored))
        s["fits"]["C1"]["params"]["tau"] = 90 if s["fits"]["C1"]["params"]["tau"] != 90 else 60
        with self.assertRaises(Q.ReaderCheckError):
            self.check(s)

    def test_a_and_b_are_compared_at_nine_decimals(self):
        for key in ("a", "b"):
            s = json.loads(json.dumps(self.stored))
            s["fits"]["C1"]["params"][key] += 1e-6
            with self.assertRaises(Q.ReaderCheckError, msg=key):
                self.check(s)
            s = json.loads(json.dumps(self.stored))
            s["fits"]["C1"]["params"][key] += 1e-11                                        # below the ninth decimal: passes
            self.check(s)

    def test_the_sse_is_compared_with_a_relative_tolerance(self):
        s = json.loads(json.dumps(self.stored))
        s["fits"]["C1"]["sse"] *= 1.0 + 1e-6
        with self.assertRaises(Q.ReaderCheckError):
            self.check(s)
        s = json.loads(json.dumps(self.stored))
        s["fits"]["C1"]["sse"] *= 1.0 + 1e-11
        self.check(s)

    def test_every_point_of_the_profile_is_checked(self):
        for i in (0, 7, 15):
            s = json.loads(json.dumps(self.stored))
            s["fits"]["C1"]["sse_by_grid_point"][i]["sse"] *= 1.001
            with self.assertRaises(Q.ReaderCheckError, msg=i):
                self.check(s)

    def test_the_grid_order_of_the_stored_profile_is_checked(self):
        s = json.loads(json.dumps(self.stored))
        s["fits"]["C1"]["sse_by_grid_point"][3]["grid"]["tau"] = 31
        with self.assertRaises(Q.ReaderCheckError):
            self.check(s)

    def test_a_stored_edge_or_dropped_coefficient_that_differs_is_a_refusal(self):
        s = json.loads(json.dumps(self.stored))
        s["fits"]["C1"]["edge"] = "first"
        with self.assertRaises(Q.ReaderCheckError):
            self.check(s)
        s = json.loads(json.dumps(self.stored))
        s["fits"]["C1"]["dropped_at_zero"] = ["b"]
        with self.assertRaises(Q.ReaderCheckError):
            self.check(s)

    def test_the_best_three_steady_values_are_checked(self):
        s = json.loads(json.dumps(self.stored))
        s["fits"]["C1"]["identifiability"]["t_ss_at_100pct_cpu"][1] += 1e-6
        with self.assertRaises(Q.ReaderCheckError):
            self.check(s)
        s = json.loads(json.dumps(self.stored))
        s["fits"]["C1"]["identifiability"]["best_grid"][0]["tau"] += 1
        with self.assertRaises(Q.ReaderCheckError):
            self.check(s)

    def test_a_missing_part_of_the_stored_file_is_a_refusal_not_a_crash(self):
        for path in (("fits",), ("fits", "C1", "params"), ("fits", "C1", "sse_by_grid_point"), ("pool",), ("fits", "C1", "identifiability")):
            s = json.loads(json.dumps(self.stored))
            node = s
            for k in path[:-1]:
                node = node[k]
            del node[path[-1]]
            with self.assertRaises(Q.ReaderCheckError, msg=path):
                self.check(s)

    def test_an_unusable_fit_is_a_refusal(self):
        bad = V1.CandFit(False, {}, None, 0, (), False, None, "singular", {}, [None] * 16)
        with self.assertRaises(Q.ReaderCheckError):
            self.check(cfit=bad)

    def test_the_pair_counts_at_one_reading_are_checked(self):
        Q.check_h1_counts({"run1": 660, "monday": 1240, "saturday": 2597}, Q.EXPECTED_PAIRS_H1)
        for s in SESSIONS:
            got = dict(Q.EXPECTED_PAIRS_H1, **{s: Q.EXPECTED_PAIRS_H1[s] + 1})
            with self.assertRaises(Q.ReaderCheckError, msg=s):
                Q.check_h1_counts(got, Q.EXPECTED_PAIRS_H1)


class FoldScoringTests(unittest.TestCase):
    def setUp(self):
        self.w = world()
        self.sd = self.w.sd["saturday"]
        v1 = next(m for m in self.w.models if m.id == "v1")
        self.params = {"a": v1.a, "b": v1.b, "tau": v1.tau}

    def test_the_scoring_is_the_interval_tools_machinery_with_the_fitted_model_in_the_slot(self):      # EVAL
        sd = self.sd
        cells = Q.score_held_out(sd, self.params)
        self.assertEqual(sorted(cells), list(S.GRID))
        m = EV.Model("v1", self.params["a"], self.params["b"], float(self.params["tau"]))
        for h in S.GRID:
            origins = S.build_origins(sd.readings, sd.span, h, [m], sd.instants_all, sd.instants_cpu, sorted(b.start_ms for b in sd.blocks))
            want = S.cell(origins)
            got = cells[h]
            self.assertEqual(got["n"], want["n"])
            self.assertEqual(got["variants"]["hold_last"], want["variants"]["hold_last"])
            self.assertEqual(got["variants"]["model"], want["variants"]["v1"])
            self.assertEqual(got["variants"]["model_oracle"], want["variants"]["v1_oracle"])
            self.assertEqual(got["derived"], want["derived"]["v1"])
            self.assertEqual((got["natural_change"], got["unchanged"]), (want["natural_change"], want["unchanged"]))

    def test_h1_and_h3_equal_a_plain_python_scoring(self):                                 # INDEP
        sd = self.sd
        a, b, tau = self.params["a"], self.params["b"], float(self.params["tau"])
        cells = Q.score_held_out(sd, self.params)
        lo, hi = sd.span
        for h in (1, 3):
            hold, model = [], []
            r = sd.readings
            for k in range(len(r) - h):
                win = r[k:k + h + 1]
                if r[k].cpu is None or win[0].t_ms < lo or win[-1].t_ms > hi:
                    continue
                if any(not 2500 <= y.t_ms - x.t_ms <= 3500 for x, y in zip(win, win[1:])):
                    continue
                dt = (win[-1].t_ms - r[k].t_ms) / 1000.0
                tss = a + b * min(100.0, max(0.0, r[k].cpu))
                pred = tss + (r[k].temp - tss) * math.exp(-dt / tau)
                hold.append(abs(r[k].temp - win[-1].temp))
                model.append(abs(pred - win[-1].temp))
            self.assertEqual(cells[h]["n"], len(hold))
            self.assertAlmostEqual(cells[h]["variants"]["hold_last"]["mae"], math.fsum(hold) / len(hold), places=9)
            self.assertAlmostEqual(cells[h]["variants"]["model"]["mae"], math.fsum(model) / len(model), places=9)
            self.assertAlmostEqual(cells[h]["derived"]["ratio"], (math.fsum(model) / len(model)) / (math.fsum(hold) / len(hold)), places=9)

    def test_the_cell_holds_the_registered_quantities_and_no_v0(self):
        c = Q.score_held_out(self.sd, self.params)[5]
        self.assertEqual(sorted(c["variants"]), ["hold_last", "model", "model_oracle"])
        for v in c["variants"].values():
            self.assertEqual(sorted(v), ["bias", "mae", "n", "p5", "p95", "rmse", "within1"])
        self.assertEqual(sorted(c["derived"]), ["lean_share", "leftover_ratio", "n_oracle", "ratio", "removed_share", "scatter"])

    def test_the_stored_fold_i_cells_are_read_and_equal_the_recomputation(self):
        stored = json.loads((self.w.root / STORED_INTERVAL_PATH).read_text(encoding="utf-8"))
        read = Q.read_stored_fold(stored)
        self.assertEqual(sorted(read), list(S.GRID))
        again = Q.score_held_out(self.sd, self.params)
        Q.check_fold_one(again, read)                                                      # no exception
        self.assertEqual(read[1]["n"], again[1]["n"])
        self.assertEqual(sorted(read[1]["variants"]), ["hold_last", "model", "model_oracle"])

    def test_a_difference_in_the_stored_fold_is_a_refusal_at_nine_decimals(self):
        stored = json.loads((self.w.root / STORED_INTERVAL_PATH).read_text(encoding="utf-8"))
        again = Q.score_held_out(self.sd, self.params)
        for path in (("variants", "model", "mae"), ("variants", "hold_last", "rmse"), ("variants", "model", "bias"), ("derived", "ratio"),
                     ("variants", "model", "within1"), ("n",)):
            read = Q.read_stored_fold(json.loads(json.dumps(stored)))
            node = read[20]
            for k in path[:-1]:
                node = node[k]
            node[path[-1]] += 1e-6 if path != ("n",) else 1
            with self.assertRaises(Q.ReaderCheckError, msg=path):
                Q.check_fold_one(again, read)
        read = Q.read_stored_fold(json.loads(json.dumps(stored)))
        read[20]["variants"]["model"]["mae"] += 1e-11
        Q.check_fold_one(again, read)

    def test_a_value_present_on_one_side_only_is_a_difference(self):
        stored = json.loads((self.w.root / STORED_INTERVAL_PATH).read_text(encoding="utf-8"))
        again = Q.score_held_out(self.sd, self.params)
        read = Q.read_stored_fold(json.loads(json.dumps(stored)))
        read[20]["variants"]["model"]["bias"] = None                                       # stored empty, computed a number
        with self.assertRaises(Q.ReaderCheckError):
            Q.check_fold_one(again, read)
        other = copy.deepcopy(again)
        other[20]["variants"]["hold_last"]["rmse"] = None                                  # computed empty, stored a number
        with self.assertRaises(Q.ReaderCheckError):
            Q.check_fold_one(other, Q.read_stored_fold(json.loads(json.dumps(stored))))
        both = copy.deepcopy(again)
        both[20]["variants"]["model"]["bias"] = None
        Q.check_fold_one(both, read)                                                       # empty on both sides: the same

    def test_the_blocks_of_the_held_out_session_are_passed_to_the_interval_tool(self):
        seen = []
        real = S.build_origins

        def spy(*args):
            seen.append(list(args[-1]))
            return real(*args)

        with mock.patch.object(S, "build_origins", spy):
            Q.score_held_out(self.sd, self.params)
        self.assertEqual(len(seen), len(S.GRID))
        self.assertTrue(all(s == sorted(b.start_ms for b in self.sd.blocks) and len(s) > 1 for s in seen))

    def test_the_union_of_the_two_high_load_strata_counts_each_origin_once(self):          # HAND: four made-up origins
        origins = [SimpleNamespace(strata={"F0:all", "F1:cpu>50"}), SimpleNamespace(strata={"F0:all", "F2:T>=70"}),
                   SimpleNamespace(strata={"F0:all", "F1:cpu>50", "F2:T>=70"}), SimpleNamespace(strata={"F0:all"})]
        with mock.patch.object(S, "build_origins", return_value=origins):
            counts = Q.high_load_counts(self.sd, self.w.models)
        self.assertEqual(counts, {"F1:cpu>50": 2, "F2:T>=70": 2, "high_load": 3, "origins": 4})

    def test_a_missing_interval_in_the_stored_file_is_a_refusal_not_a_crash(self):
        stored = json.loads((self.w.root / STORED_INTERVAL_PATH).read_text(encoding="utf-8"))
        del stored["sessions"]["saturday"]["intervals"]["7"]
        with self.assertRaises(Q.ReaderCheckError):
            Q.read_stored_fold(stored)
        with self.assertRaises(Q.ReaderCheckError):
            Q.read_stored_fold({})

    def test_high_load_counts_are_the_origins_at_one_reading_of_the_registered_strata(self):
        counts = Q.high_load_counts(self.sd, self.w.models)
        origins = S.build_origins(self.sd.readings, self.sd.span, 1, self.w.models, self.sd.instants_all, self.sd.instants_cpu,
                                  sorted(b.start_ms for b in self.sd.blocks))
        self.assertEqual(counts["F1:cpu>50"], sum(1 for o in origins if "F1:cpu>50" in o.strata))
        self.assertEqual(counts["F2:T>=70"], sum(1 for o in origins if "F2:T>=70" in o.strata))
        self.assertEqual(counts["high_load"], sum(1 for o in origins if "F1:cpu>50" in o.strata or "F2:T>=70" in o.strata))
        self.assertGreaterEqual(counts["high_load"], max(counts["F1:cpu>50"], counts["F2:T>=70"]))
        self.assertEqual(counts["origins"], len(origins))


# ==========================================================================
def read_bytes_pair(md: Path, js: Path):
    return md.read_bytes(), js.read_bytes()


class CommandLineTests(unittest.TestCase):
    def setUp(self):
        self.w = world()
        self.tmp = Path(tempfile.mkdtemp(prefix="qw_fit_cli_"))
        self.out = self.tmp / "out"
        self.out.mkdir()
        self.md, self.js = self.out / MD_NAME, self.out / JSON_NAME

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_main(self, *, md=None, js=None, runs=None, root=None, pins=None, expected=None, specs=None, date="2026-12-09", extra=(), boot=30):
        argv = ["--runs-dir", str(runs or self.w.runs), "--run-date", date, "--out-md", str(md or self.md), "--out-json", str(js or self.js)] + list(extra)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), mock.patch.object(Q, "BOOT_N", boot):
            code = Q.main(argv, root=root or self.w.root, pins=pins or self.w.pins, specs=specs or self.w.specs, expected_pairs=expected or self.w.expected_pairs)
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
        for extra in (["--horizon", "5"], ["--model", "v0"], ["--grid", "10,20"], ["--threshold", "0.9"], ["--seed", "1"], ["--session", "run1"],
                      ["--tau", "60"], ["--parameter", "a"], ["--resamples", "5"], ["--fold", "ii"]):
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
        self.assertEqual(rep["registered_note"], {"path": PREREG_PATH, "sha256_lf": self.w.pins["prereg"]})
        self.assertEqual(rep["tool_sha256_lf"], sha(TOOL))
        self.assertEqual(rep["chain"], Q.CHAIN_DIGESTS)
        self.assertEqual(set(rep["inputs"]), set(self.w.pins) - {"prereg"})
        for key, item in rep["inputs"].items():
            self.assertEqual(item["sha256_lf"], self.w.pins[key], key)
            self.assertNotIn("\\", item["name"])
            self.assertNotIn("/_pi_runs", item["name"])
            self.assertIn(item["sha256_lf"], out)                                           # printed before any scoring

    def test_the_hashes_are_printed_before_anything_is_read(self):
        order: List[str] = []
        real_sessions = EV.load_session

        def spy(name, runs):
            order.append("load " + name)
            return real_sessions(name, runs)

        out = io.StringIO()
        with mock.patch.object(EV, "load_session", spy), contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()), mock.patch.object(Q, "BOOT_N", 5):
            argv = ["--runs-dir", str(self.w.runs), "--run-date", "2026-12-09", "--out-md", str(self.md), "--out-json", str(self.js)]
            self.assertEqual(Q.main(argv, root=self.w.root, pins=self.w.pins, specs=self.w.specs, expected_pairs=self.w.expected_pairs), 0)
        self.assertEqual(order, ["load run1", "load monday", "load saturday"])
        first_hash = out.getvalue().index(self.w.pins["v1"])
        self.assertGreaterEqual(first_hash, 0)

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
            Q._write_outputs(self.md, self.js, "fine\n", "a lone surrogate \ud800\n")
        self.assertEqual(list(self.out.iterdir()), [])

    def test_output_paths_with_pi_runs_or_formula_are_refused(self):
        for bad in ("x_pi_runs_y", "x_formula_y", "x_Pi_Runs_z", "x_FORMULA_z"):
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
        self.assertEqual(out, "")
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

    def test_a_fit_that_cannot_be_made_is_a_refusal_with_no_output_not_a_crash(self):
        real = Q.checked_fit
        for which in (1, 3, 5, 6):                                                                  # pooled, the second session, fold (ii), fold (iii)
            calls: List[int] = []

            def unusable_on_call(pairs, which=which, calls=calls):
                calls.append(len(pairs))
                return real([]) if len(calls) == which else real(pairs)

            with mock.patch.object(Q, "checked_fit", unusable_on_call):
                code, out, err = self.run_main(boot=5)
            self.assertEqual(code, 3, (which, err))
            self.assertIn("not usable", err)
            self.assertNotIn("Traceback", err)
            self.assertEqual(list(self.out.iterdir()), [], which)

    def test_the_memory_note_and_the_resample_count_follow_the_data_and_the_run(self):                # INDEP: literals
        w = world(False)                                                                            # a made-up Saturday logger file with no memory reading
        out = self.tmp / "nomem"
        out.mkdir()
        argv = ["--runs-dir", str(w.runs), "--run-date", "2026-12-09", "--out-md", str(out / MD_NAME), "--out-json", str(out / JSON_NAME)]
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()), mock.patch.object(Q, "BOOT_N", 5):
            self.assertEqual(Q.main(argv, root=w.root, pins=w.pins, specs=w.specs, expected_pairs=w.expected_pairs), 0)
        rep = json.loads((out / JSON_NAME).read_text(encoding="utf-8"))
        self.assertEqual({s: rep["qw3"]["sessions"][s]["memory_series"] for s in SESSIONS},
                         {"run1": "memory readings of the file", "monday": "memory readings of the file",
                          "saturday": "the CPU series (the file holds no memory reading)"})
        self.assertEqual(rep["constants"]["bootstrap"]["resamples"], 5)
        self.assertEqual({rep["qw3"]["sessions"][s]["bootstrap"]["resamples_requested"] for s in SESSIONS}, {5})

    def test_the_markdown_is_rendered_from_the_json_that_was_written_not_from_the_report_in_memory(self):
        seen: Dict[str, Any] = {}
        real_build, real_render = Q.build_report, Q.render_markdown

        def build(*args):
            seen["report"] = real_build(*args)
            return seen["report"]

        def render(rep):
            seen["rendered"] = rep
            return real_render(rep)

        with mock.patch.object(Q, "build_report", build), mock.patch.object(Q, "render_markdown", render):
            code, _out, err = self.run_main()
        self.assertEqual(code, 0, err)
        self.assertIsNot(seen["rendered"], seen["report"])
        self.assertEqual(seen["rendered"], json.loads(self.js.read_text(encoding="utf-8")))

    def test_a_wrong_pin_stops_the_run_before_any_recorded_file_is_read_or_any_hash_is_printed(self):
        trap = AssertionError("an input was read before its pin was checked")
        with mock.patch.object(Q, "analyse", side_effect=trap), mock.patch.object(EV, "load_session", side_effect=trap), mock.patch.object(V1, "load_pool", side_effect=trap), \
                mock.patch.object(EV, "load_models", side_effect=trap):
            for key in self.w.pins:
                code, out, err = self.run_main(pins=dict(self.w.pins, **{key: "0" * 64}))
                self.assertEqual(code, 3, key)
                self.assertEqual(out, "", key)
                self.assertEqual(list(self.out.iterdir()), [], key)

    def test_a_missing_pin_key_is_not_a_way_round_the_check(self):
        for key in self.w.pins:
            pins = dict(self.w.pins)
            del pins[key]
            code, _, _ = self.run_main(pins=pins)
            self.assertNotEqual(code, 0, key)
            self.assertEqual(list(self.out.iterdir()), [], key)

    def test_an_off_lattice_reading_is_exit_3(self):
        runs = self.clone_runs()
        path = runs / EV.RUN_FILES["run1_receiver"]
        recs = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
        for r in recs:
            if r.get("type") == "sample" and r["seq"] == 5:
                r["measurements"]["cpu_temperature_c"]["value"] += 0.1
        F.write_jsonl(path, recs)
        specs = specs_for(runs)
        code, _, err = self.run_main(runs=runs, pins=pins_of(self.w.root, runs), specs=specs)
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

    def test_a_failed_pair_count_check_is_exit_3_and_writes_nothing(self):
        bad = dict(self.w.expected_pairs, run1=self.w.expected_pairs["run1"] + 1)
        code, _, err = self.run_main(expected=bad)
        self.assertEqual(code, 3)
        self.assertIn("REFUSED", err)
        self.assertEqual(list(self.out.iterdir()), [])

    def test_a_candidate_that_the_pooled_fit_does_not_reproduce_is_exit_3(self):
        root = self.tmp / "root_copy"
        shutil.copytree(self.w.root, root)
        cand = json.loads((root / EV.FILES["v1"]).read_text(encoding="utf-8"))
        cand["fits"]["C1"]["params"]["a"] += 0.001
        World.write_candidate(root, cand)
        code, _, err = self.run_main(root=root, pins=pins_of(root, self.w.runs))
        self.assertEqual(code, 3)
        self.assertIn("REFUSED", err)
        self.assertEqual(list(self.out.iterdir()), [])

    def test_a_changed_stored_interval_json_is_exit_3_when_its_pin_matches(self):
        root = self.tmp / "root_copy2"
        shutil.copytree(self.w.root, root)
        path = root / STORED_INTERVAL_PATH
        stored = json.loads(path.read_text(encoding="utf-8"))
        stored["sessions"]["saturday"]["intervals"]["100"]["cells"]["F0:all"]["variants"]["v1"]["mae"] += 1e-6
        path.write_text(json.dumps(stored, indent=2) + "\n", encoding="utf-8", newline="\n")
        code, _, err = self.run_main(root=root, pins=pins_of(root, self.w.runs))
        self.assertEqual(code, 3)
        self.assertEqual(list(self.out.iterdir()), [])

    def test_a_spec_that_names_other_files_or_other_sessions_is_refused(self):
        specs = [s._replace(receiver="receiver_other.jsonl") if i == 0 else s for i, s in enumerate(self.w.specs)]
        code, _, err = self.run_main(specs=specs)
        self.assertEqual(code, 2)
        self.assertEqual(list(self.out.iterdir()), [])
        specs = [s._replace(ident="somebody_else") if i == 1 else s for i, s in enumerate(self.w.specs)]
        code, _, err = self.run_main(specs=specs)
        self.assertEqual(code, 2)
        self.assertEqual(list(self.out.iterdir()), [])

    def test_an_input_that_changes_during_the_run_is_a_refusal(self):
        runs = self.clone_runs()
        pins = pins_of(self.w.root, runs)
        specs = specs_for(runs)
        real = Q.fit_pairs

        def touch_then_fit(*a, **k):
            with open(runs / EV.RUN_FILES["run1_receiver"], "a", encoding="utf-8") as handle:
                handle.write("\n")
            return real(*a, **k)

        with mock.patch.object(Q, "fit_pairs", touch_then_fit):
            code, _, err = self.run_main(runs=runs, pins=pins, specs=specs)
        self.assertEqual(code, 3)
        self.assertEqual(list(self.out.iterdir()), [])

    def test_a_failure_while_writing_leaves_no_half_result(self):
        real = Q.render_markdown
        keep = self.js

        def appear(report):
            keep.write_text("keep", encoding="utf-8")
            return real(report)

        with mock.patch.object(Q, "render_markdown", appear):
            code, _, err = self.run_main()
        self.assertEqual(code, 2)
        self.assertFalse(self.md.exists())
        self.assertEqual(self.js.read_text(encoding="utf-8"), "keep")

    def test_the_repository_files_are_not_touched(self):
        names = ["scripts/eval_pi_next_value.py", "scripts/pi_interval_stats.py", "scripts/fit_pi_temp_model_v1.py", "scripts/eval_pi_v0_baseline.py",
                 "scripts/score_pi_apps_session.py", "scripts/fit_pi_thermal_formula.py", "scripts/eval_pi_interval_curve.py", PREREG_PATH, STORED_INTERVAL_PATH,
                 EV.FILES["v0"], EV.FILES["v1"]]
        tracked = [TOOL] + [ROOT / n for n in names]
        before = [sha(p) for p in tracked]
        self.assertEqual(self.run_main()[0], 0)
        self.assertEqual([sha(p) for p in tracked], before)

    def test_no_network_no_subprocess(self):
        with mock.patch("socket.socket", side_effect=AssertionError("network")), mock.patch("subprocess.Popen", side_effect=AssertionError("subprocess")):
            self.assertEqual(self.run_main()[0], 0)

    def test_only_the_six_registered_files_of_the_run_folder_are_opened_and_no_decoy(self):
        runs = self.clone_runs()
        for name in FORBIDDEN_NAMES + ("rehearsal_notes.txt", "sitting_notes.md", "other.jsonl"):
            (runs / name).write_text("decoy that must never be opened\n", encoding="utf-8")
        _OPENED.clear()
        _RECORDING[0] = True
        try:
            code, _, err = self.run_main(runs=runs, pins=pins_of(self.w.root, runs), specs=specs_for(runs))
        finally:
            _RECORDING[0] = False
        self.assertEqual(code, 0, err)
        opened = {Path(p).name for p in _OPENED if Path(p).parent == runs or str(runs) in p}
        self.assertEqual(opened, set(EV.RUN_FILES.values()))
        for name in FORBIDDEN_NAMES:
            self.assertNotIn(name, opened)
        self.assertEqual(sorted(p.name for p in runs.iterdir() if p.name in FORBIDDEN_NAMES), sorted(FORBIDDEN_NAMES))   # untouched

    def test_a_folder_with_extra_files_gives_the_same_report_as_one_without(self):
        runs = self.clone_runs()
        (runs / "decoy.jsonl").write_text("not a log\n", encoding="utf-8")
        a = self.tmp / "a"
        b = self.tmp / "b"
        a.mkdir()
        b.mkdir()
        self.assertEqual(self.run_main(md=a / MD_NAME, js=a / JSON_NAME)[0], 0)
        self.assertEqual(self.run_main(runs=runs, md=b / MD_NAME, js=b / JSON_NAME, pins=pins_of(self.w.root, runs), specs=specs_for(runs))[0], 0)
        self.assertEqual((a / JSON_NAME).read_text(encoding="utf-8"), (b / JSON_NAME).read_text(encoding="utf-8"))


# ==========================================================================
class OutputTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.w = world()
        cls.tmp = Path(tempfile.mkdtemp(prefix="qw_fit_out_"))
        cls.paths = []
        cls.runs_done = []
        for name in ("a", "b"):
            out = cls.tmp / name
            out.mkdir()
            md, js = out / MD_NAME, out / JSON_NAME
            argv = ["--runs-dir", str(cls.w.runs), "--run-date", "2026-12-09", "--out-md", str(md), "--out-json", str(js)]
            buf, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(err):
                code = Q.main(argv, root=cls.w.root, pins=cls.w.pins, specs=cls.w.specs, expected_pairs=cls.w.expected_pairs)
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
            self.assertEqual(Q.main(argv, root=self.w.root, pins=self.w.pins, specs=self.w.specs, expected_pairs=self.w.expected_pairs), 0)
        for old, new in ((self.paths[0][0], out / MD_NAME), (self.paths[0][1], out / JSON_NAME)):
            a = old.read_text(encoding="utf-8").replace("2026-12-09", "DATE")
            b = new.read_text(encoding="utf-8").replace("2027-01-15", "DATE")
            self.assertEqual(a, b)

    def test_each_sessions_bootstrap_in_the_report_is_the_registered_one_1000_resamples_seed_20261204(self):        # INDEP: literals, not the tool's constants
        pairs = Q.load_pairs(self.w.runs, self.w.specs, self.w.sd)[0]
        for s in SESSIONS:
            starts = sorted(b.start_ms for b in self.w.sd[s].blocks)
            fits, outside = Q.bootstrap_fits(pairs[s], starts, 1000, 20261204)
            want = json.loads(json.dumps(Q.summarise_bootstrap(fits, outside, len(starts))))
            self.assertEqual(self.rep["qw3"]["sessions"][s]["bootstrap"], want, s)

    def test_the_markdown_is_rendered_from_the_json_alone(self):
        self.assertEqual(Q.render_markdown(self.rep), self.md)

    def test_no_banned_word_no_private_detail(self):
        text = (self.md + json.dumps(self.rep)).lower()
        for word in BANNED:
            self.assertNotIn(word, text)
        own = {n for n in (Path.home().name.lower(), getpass.getuser().lower()) if len(n) >= 4}
        for private in sorted(own) + ["c:\\", "/users/", "@", "http"]:
            self.assertNotIn(private, text)
        self.assertIsNone(re.search(r"\b\d{1,3}(\.\d{1,3}){3}\b", text))                    # no IP address
        self.assertIsNone(re.search(r"\b([0-9a-f]{2}[:-]){5}[0-9a-f]{2}\b", text))           # no MAC address

    def test_no_forbidden_file_name_in_the_output(self):
        text = self.md + json.dumps(self.rep)
        for name in FORBIDDEN_NAMES:
            self.assertNotIn(name, text)
        cleaned = text.lower()
        for allowed in ("none of the three sessions is blind", "no_session_is_blind", "held out by construction, not blind"):
            cleaned = cleaned.replace(allowed, "")
        self.assertNotIn("blind", cleaned)

    def test_the_json_has_the_registered_structure(self):
        rep = self.rep
        self.assertIn("EXPLORATORY", rep["status"])
        self.assertIn("No electrical-draw measurement exists on a Pi 3 B+", rep["status"])
        self.assertTrue(rep["no_session_is_blind"])
        self.assertEqual(rep["constants"]["tau_grid_s"], list(GRID))
        self.assertEqual(rep["constants"]["horizons_s"], [15, 30, 60, 120, 240, 300])
        self.assertEqual(rep["constants"]["bootstrap"], {"resamples": 1000, "seed": 20261204, "percentiles": [0.05, 0.95]})
        self.assertEqual(list(rep["qw3"]["sessions"]), list(SESSIONS))
        self.assertEqual(sorted(rep["qw3"]), ["b_values", "pairs", "prediction", "sessions", "structure"])
        self.assertEqual([f["id"] for f in rep["qw4"]["folds"]], ["i", "ii", "iii"])
        self.assertEqual(sorted(rep["qw4"]), ["folds", "high_load_counts", "rules"])
        self.assertEqual(rep["reader_check"]["pooled_fit"]["n_pairs"], sum(self.w.pairs_by_session.values()))
        self.assertEqual(rep["reader_check"]["pairs_h1"], {s: {"computed": self.w.expected_pairs[s], "registered": self.w.expected_pairs[s]} for s in SESSIONS})

    def test_every_session_record_holds_the_registered_quantities(self):
        for s in SESSIONS:
            r = self.rep["qw3"]["sessions"][s]
            self.assertEqual(sorted(r["fit"]), sorted(["usable", "tau", "a", "b", "sse", "n_pairs", "edge", "b_refit_at_zero", "profile", "best_three",
                                                       "steady_spread_c", "direct_sse"]))
            self.assertEqual(len(r["fit"]["profile"]), 16)
            self.assertEqual(len(r["fit"]["best_three"]), 3)
            self.assertEqual(r["bootstrap"]["n_blocks"], len(self.w.sd[s].blocks))
            self.assertEqual(r["bootstrap"]["resamples_requested"], 1000)
            self.assertGreater(r["bootstrap"]["resamples_used"], 0)
            self.assertEqual(sorted(r["bootstrap"]["a"]), ["p5", "p95"])
            self.assertEqual(r["bootstrap"]["pairs_outside_blocks"], 0)
            self.assertEqual(r["n_pairs"], r["fit"]["n_pairs"])
            self.assertIn("windows of up to 300 s cross block boundaries", r["bootstrap"]["note"])

    def test_the_session_fits_are_those_of_the_imported_fit_tool_on_the_same_pairs(self):  # EVAL
        pairs, _, _ = Q.load_pairs(self.w.runs, self.w.specs, self.w.sd)
        for s in SESSIONS:
            pool = V1.Pool()
            pool.pairs = pairs[s]
            ref = V1.fit_full(pool, "C1")
            got = self.rep["qw3"]["sessions"][s]["fit"]
            self.assertEqual((got["tau"], got["a"], got["b"], got["sse"]), (ref.params["tau"], ref.params["a"], ref.params["b"], ref.sse))

    def test_the_decisions_are_those_of_the_rules_applied_to_the_fits(self):
        fits = {s: {"tau": self.rep["qw3"]["sessions"][s]["fit"]["tau"], "edge": self.rep["qw3"]["sessions"][s]["fit"]["edge"],
                    "a": self.rep["qw3"]["sessions"][s]["fit"]["a"]} for s in SESSIONS}
        want = json.loads(json.dumps(Q.qw3_decisions(fits)))
        self.assertEqual(self.rep["qw3"]["pairs"], want["pairs"])
        self.assertEqual(self.rep["qw3"]["structure"], want["structure"])
        self.assertEqual(self.rep["qw3"]["prediction"], want["prediction"])
        self.assertEqual(self.rep["qw3"]["b_values"], {s: self.rep["qw3"]["sessions"][s]["fit"]["b"] for s in SESSIONS})

    def test_the_folds_hold_the_registered_training_and_test_sessions(self):
        want = {"i": (["run1", "monday"], "saturday"), "ii": (["monday", "saturday"], "run1"), "iii": (["run1", "saturday"], "monday")}
        for f in self.rep["qw4"]["folds"]:
            self.assertEqual((f["train"], f["test"]), want[f["id"]])
            self.assertEqual(sorted(f["intervals"], key=int), [str(h) for h in S.GRID])
        i = self.rep["qw4"]["folds"][0]
        self.assertEqual(i["source"], "read from the stored interval results; not refitted")
        v1 = next(m for m in self.w.models if m.id == "v1")
        self.assertEqual((i["fit"]["a"], i["fit"]["b"], i["fit"]["tau"]), (v1.a, v1.b, v1.tau))
        for f in self.rep["qw4"]["folds"][1:]:
            self.assertEqual(f["source"], "fitted on the two training sessions pooled")

    def test_fold_i_is_read_from_the_stored_json_and_folds_ii_and_iii_are_scored(self):
        stored = json.loads((self.w.root / STORED_INTERVAL_PATH).read_text(encoding="utf-8"))
        cells = stored["sessions"]["saturday"]["intervals"]["100"]["cells"]["F0:all"]
        got = self.rep["qw4"]["folds"][0]["intervals"]["100"]
        self.assertEqual(got["n"], cells["n"])
        self.assertEqual(got["variants"]["model"], cells["variants"]["v1"])
        self.assertEqual(got["derived"]["ratio"], cells["derived"]["v1"]["ratio"])
        for f in self.rep["qw4"]["folds"][1:]:
            test = f["test"]
            params = {"a": f["fit"]["a"], "b": f["fit"]["b"], "tau": f["fit"]["tau"]}
            want = json.loads(json.dumps(Q.score_held_out(self.w.sd[test], params)))
            self.assertEqual(f["intervals"], {str(h): c for h, c in want.items()})

    def test_the_fold_fits_are_the_pooled_fits_of_the_two_training_sessions(self):         # EVAL
        pairs, _, _ = Q.load_pairs(self.w.runs, self.w.specs, self.w.sd)
        for f in self.rep["qw4"]["folds"][1:]:
            pool = V1.Pool()
            pool.pairs = pairs[f["train"][0]] + pairs[f["train"][1]]
            ref = V1.fit_full(pool, "C1")
            self.assertEqual((f["fit"]["tau"], f["fit"]["a"], f["fit"]["b"], f["fit"]["n_pairs"]), (ref.params["tau"], ref.params["a"], ref.params["b"], ref.n))

    def test_the_rules_are_those_of_the_cells(self):
        by_fold = {f["id"]: {1: (f["intervals"]["1"]["n"], f["intervals"]["1"]["derived"]["ratio"]),
                             100: (f["intervals"]["100"]["n"], f["intervals"]["100"]["derived"]["ratio"])} for f in self.rep["qw4"]["folds"]}
        self.assertEqual(self.rep["qw4"]["rules"], json.loads(json.dumps(Q.qw4_rules(by_fold))))

    def test_the_extrapolation_listing_follows_the_counts(self):
        counts = self.rep["qw4"]["high_load_counts"]
        self.assertEqual(sorted(counts), sorted(SESSIONS))
        for f in self.rep["qw4"]["folds"]:
            want = Q.extrapolation({s: {k: counts[s][k] for k in Q.HIGH_LOAD_KEYS} for s in SESSIONS}, tuple(f["train"]), f["test"])
            self.assertEqual(f["extrapolation"], json.loads(json.dumps(want)))

    def test_only_the_registered_label_phrases_are_used(self):
        labels = {p["tau"]["label"] for p in self.rep["qw3"]["pairs"]} | {p["a"]["label"] for p in self.rep["qw3"]["pairs"]} | {self.rep["qw3"]["structure"]["label"]}
        self.assertTrue(labels <= {STABLE, NOT_STABLE, NOT_DEC})
        for key in ("a", "b"):
            r = self.rep["qw4"]["rules"][key]
            self.assertEqual(r["of"], 3)
            for v in r["per_fold"].values():
                self.assertIn(v, (True, False, None))
        for phrase in ("stable", "of 3 folds", "Prediction written before the data"):
            self.assertIn(phrase, self.md)

    def test_the_markdown_carries_the_numbers_of_the_json(self):
        for s in SESSIONS:
            f = self.rep["qw3"]["sessions"][s]["fit"]
            self.assertIn("%.4f" % f["a"], self.md)
            self.assertIn("%d" % f["tau"], self.md)
            for e in f["profile"]:
                self.assertIn("| %d | %.3f |" % (e["tau"], e["sse"]), self.md)
        for f in self.rep["qw4"]["folds"]:
            for h in S.GRID:
                self.assertIn("| %d | %d |" % (h, f["intervals"][str(h)]["n"]), self.md)

    def test_the_markdown_states_the_status_the_limits_and_the_hazards(self):
        md = self.md
        for needle in ("EXPLORATORY", "None of the three sessions is blind", "Overlapping pairs are not independent", "no p-value", "0.538 C", "What could mislead",
                       "QW-3", "QW-4", "too narrow", "of 3 folds", "extrapolation", "Amendments: none.", "a model fit on sessions that were already seen",
                       "changes no existing model", "The file names keep the registered date 2026-12-04", "run date, as typed on the command line: 2026-12-09"):
            self.assertIn(needle, md)

    def test_the_declared_choices_are_listed_in_both_files(self):
        self.assertEqual(self.rep["declared_choices"], list(Q.DECLARED_CHOICES))
        for text in Q.DECLARED_CHOICES:
            self.assertIn(text, self.md)
        self.assertGreaterEqual(len(Q.DECLARED_CHOICES), 18)

    def test_the_training_versus_scoring_difference_is_stated(self):
        self.assertIn("realised CPU", self.md)
        self.assertIn("CPU of the origin held", self.md)

    def test_the_hazards_follow_the_plan(self):                                            # notes/PI_PHASE1_COMPLETION_PLAN_2026-12-01.md, "what could mislead" of QW-3 and QW-4
        for needle in ("Saturday has no origin above 50 percent CPU", "run 1 holds last 90 s", "error bars from autocorrelated pairs are too small",
                       "the sessions were already used to fit v0 and v1", "a fold whose training pool holds the only high-load data", "held out by construction, not blind"):
            self.assertIn(needle, self.md)

    def test_the_prediction_is_reported_with_the_registered_words(self):
        p = self.rep["qw3"]["prediction"]
        self.assertIn(p["met"], (True, False))
        self.assertIn("Prediction written before the data: `a` will be \"not stable\" for at least one pair of sessions: %s" % ("met" if p["met"] else "not met"), self.md)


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

    def test_no_glob_no_listing_of_a_folder(self):
        for needle in ("glob", "listdir", "iterdir", "scandir", "os.walk", "rglob", "fnmatch"):
            self.assertNotIn(needle, self.src, needle)

    def test_no_name_of_the_blind_session_or_of_any_rehearsal_file(self):
        for name in FORBIDDEN_NAMES + ("receiver_2026120", "stimulus_blind", "blind_logger", "rehearsal", "sitting"):
            self.assertNotIn(name, self.src, name)

    def test_the_tool_never_runs_the_frozen_programs(self):
        self.assertNotIn("diagnose_pi_errors", self.src)
        self.assertNotIn("EV.main", self.src)
        self.assertNotIn("V1.main", self.src)
        self.assertNotIn("score_pi_blind_session", self.src)
        self.assertNotIn("eval_pi_interval_curve", self.src.replace("PI_INTERVAL_CURVE_RESULTS", ""))
        self.assertNotIn("setup_pi_type", self.src)

    def test_the_text_of_the_tool_has_no_banned_word(self):
        low = self.src.lower()
        for word in ("validated", "proved", "watts"):
            self.assertNotIn(word, low)
        self.assertIsNone(re.search(r"\bpower\b", low))

    def test_the_seed_is_not_an_option_and_the_only_random_call_is_random(self):
        self.assertEqual(sorted(set(re.findall(r"rng\.(\w+)\(", self.src))), ["random"])
        self.assertEqual(len(re.findall(r"random\.Random\(", self.src)), 1)

    def test_the_environment_and_the_clock_are_not_read(self):
        for needle in ("os.environ", "getenv", "getpass", "platform.", "socket"):
            self.assertNotIn(needle, self.src, needle)


if __name__ == "__main__":
    unittest.main()
