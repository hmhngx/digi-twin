"""Tests of scripts/tabulate_pi_interval_accuracy.py, which copies the stored F0:all raw MAE and signed bias of hold_last, v0 and v1 out of
the next-value evaluation results into one markdown table by interval.

Every input is synthetic except in RealResultsTest, which reads the committed results JSON and changes nothing. No synthetic number here
is a measurement. Every synthetic F0:all cell has its own value, and every place the tool must NOT read (oracle variants, other strata,
the rounded block, the all-pairs sensitivity table) holds a decoy, so a wrong key shows as a wrong number.
"""
from __future__ import annotations

import ast
import contextlib
import copy
import hashlib
import importlib.util
import io
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "tabulate_pi_interval_accuracy.py"
REAL_JSON = ROOT / "notes" / "PI_NEXT_VALUE_EVAL_RESULTS_2026-11-20.json"

PHRASE = "exploratory; in these recorded sessions; not a blind test"
SESSIONS = ("run1", "monday", "saturday")
INTERVALS = (1, 5, 20, 100)
METHODS = ("hold_last", "v0", "v1")


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def mae_of(session: str, h: int, method: str) -> float:
    return (SESSIONS.index(session) + 1) * 10 + h / 1000 * 3 + (METHODS.index(method) + 1) / 10


def bias_of(session: str, h: int, method: str) -> float:
    sign = -1 if method == "v0" else 1
    return sign * (mae_of(session, h, method) / 100)


def n_of(session: str, h: int) -> int:
    return 1000 * (SESSIONS.index(session) + 1) - h


def _cell(n, mae, bias):
    return {"n": n, "raw": {"mae": mae, "rmse": 777.0, "bias": bias, "within1": 0.5},
            "rounded": {"mae": 888.0, "rmse": 888.0, "bias": 888.0, "within1": 0.5, "exact": 0.5}}


def _variants(session, h):
    out = {}
    for m in METHODS:
        out[m] = {"F0:all": _cell(n_of(session, h), mae_of(session, h, m), bias_of(session, h, m)),
                  "F1:cpu>50": _cell(3, 0.001, 999.0)}
    for m in ("v0_oracle", "v1_oracle"):
        out[m] = {"F0:all": _cell(n_of(session, h), 0.0001, 999.0)}
    return out


def make_report():
    sessions = {}
    for s in SESSIONS:
        sessions[s] = {
            "label": "label of " + s,
            "one_step": {"n_pairs": n_of(s, 1), "variants": _variants(s, 1)},
            "horizons": {str(h): {"h": h, "n_pairs": n_of(s, h), "variants": _variants(s, h)} for h in (5, 20, 100)},
            "sensitivity_all_pairs": {"variants": {m: {"F0:all": _cell(1, 0.002, 999.0)} for m in METHODS}},
        }
    roles = {s: {"hold_last": "reference", "v0": "role-v0-" + s, "v1": "role-v1-" + s} for s in SESSIONS}
    return {"format": 1, "status": "EXPLORATORY. NOT VALIDATED.", "roles": roles, "sessions": sessions}


def set_mae(report, session, h, method, value):
    block = report["sessions"][session]["one_step"] if h == 1 else report["sessions"][session]["horizons"][str(h)]
    block["variants"][method]["F0:all"]["raw"]["mae"] = value


def table_rows(markdown: str):
    """The data rows of the one table of the note, each as a list of cell strings."""
    lines = [ln for ln in markdown.splitlines() if ln.startswith("|")]
    return [[c.strip() for c in ln.strip("|").split("|")] for ln in lines[2:]]


class _Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.T = _load(SCRIPT, "tabulate_pi_interval_accuracy_under_test")


class ExtractTest(_Base):
    def test_twelve_rows_in_session_then_interval_order(self):
        rows = self.T.extract_rows(make_report())
        self.assertEqual([(r["session"], r["h"]) for r in rows], [(s, h) for s in SESSIONS for h in INTERVALS])

    def test_every_cell_comes_from_the_documented_key(self):
        for r in self.T.extract_rows(make_report()):
            s, h = r["session"], r["h"]
            self.assertEqual(r["label"], "label of " + s)
            self.assertEqual(r["n"], n_of(s, h))
            self.assertEqual(r["mae"], {m: mae_of(s, h, m) for m in METHODS})
            self.assertEqual(r["bias"], {m: bias_of(s, h, m) for m in METHODS})

    def test_lowest_is_the_smallest_mae_and_never_an_oracle_variant(self):
        report = make_report()
        set_mae(report, "monday", 20, "v1", 0.5)
        lowest = {(r["session"], r["h"]): r["lowest"] for r in self.T.extract_rows(report)}
        self.assertEqual(lowest[("monday", 20)], ["v1"])
        self.assertEqual(lowest[("monday", 5)], ["hold_last"])

    def test_lowest_uses_the_stored_values_not_the_displayed_ones(self):
        report = make_report()
        set_mae(report, "run1", 5, "hold_last", 1.2344)
        set_mae(report, "run1", 5, "v0", 1.2341)
        set_mae(report, "run1", 5, "v1", 9.0)
        self.assertEqual(self.T.extract_rows(report)[1]["lowest"], ["v0"])

    def test_an_exact_tie_names_every_tied_method(self):
        report = make_report()
        set_mae(report, "run1", 1, "hold_last", 0.25)
        set_mae(report, "run1", 1, "v1", 0.25)
        self.assertEqual(self.T.extract_rows(report)[0]["lowest"], ["hold_last", "v1"])

    def test_a_missing_cell_is_an_error_that_names_its_key(self):
        report = make_report()
        del report["sessions"]["saturday"]["horizons"]["100"]["variants"]["v1"]["F0:all"]
        with self.assertRaises(self.T.InputError) as ctx:
            self.T.extract_rows(report)
        self.assertIn("sessions.saturday.horizons.100.variants.v1.F0:all", str(ctx.exception))

    def test_a_null_or_non_finite_value_is_an_error(self):
        for field, bad in (("mae", None), ("bias", None), ("mae", float("nan")), ("bias", float("inf")), ("mae", "0.4")):
            report = make_report()
            report["sessions"]["run1"]["one_step"]["variants"]["v0"]["F0:all"]["raw"][field] = bad
            with self.subTest(field=field, bad=bad), self.assertRaises(self.T.InputError):
                self.T.extract_rows(report)

    def test_methods_scored_on_a_different_number_of_pairs_are_an_error(self):
        report = make_report()
        report["sessions"]["monday"]["horizons"]["5"]["variants"]["v0"]["F0:all"]["n"] -= 1
        with self.assertRaises(self.T.InputError):
            self.T.extract_rows(report)

    def test_a_horizon_block_that_records_another_horizon_is_an_error(self):
        report = make_report()
        horizons = report["sessions"]["run1"]["horizons"]
        horizons["5"] = copy.deepcopy(horizons["20"])
        with self.assertRaises(self.T.InputError):
            self.T.extract_rows(report)


class NoteTest(_Base):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.source = self.dir / "synthetic_results.json"
        self.out = self.dir / "note.md"
        self.source.write_bytes((json.dumps(make_report(), indent=2) + "\n").encode("utf-8"))
        self.digest = hashlib.sha256(self.source.read_bytes()).hexdigest()

    def run_main(self, expected=None):
        err, out = io.StringIO(), io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(out):
            code = self.T.main(["--in-json", str(self.source), "--out-md", str(self.out)],
                               expected_sha=self.digest if expected is None else expected)
        return code, err.getvalue()

    def note(self):
        return self.out.read_bytes().decode("utf-8")

    def test_writes_one_new_note_and_leaves_the_source_unchanged(self):
        before = self.source.read_bytes()
        self.assertEqual(self.run_main()[0], 0)
        self.assertEqual(self.source.read_bytes(), before)
        self.assertEqual(sorted(p.name for p in self.dir.iterdir()), ["note.md", "synthetic_results.json"])

    def test_table_has_n_mae_signed_bias_and_lowest_for_each_row(self):
        self.run_main()
        header = next(ln for ln in self.note().splitlines() if ln.startswith("|"))
        self.assertEqual([c.strip() for c in header.strip("|").split("|")],
                         ["session", "readings ahead", "about s", "n", "hold_last MAE", "v0 MAE", "v1 MAE",
                          "hold_last bias", "v0 bias", "v1 bias", "lowest MAE"])
        rows = table_rows(self.note())
        self.assertEqual(len(rows), 12)
        for row, (s, h) in zip(rows, [(s, h) for s in SESSIONS for h in INTERVALS]):
            self.assertEqual(row, ["label of " + s, str(h), str(3 * h), str(n_of(s, h))]
                             + ["%.3f" % mae_of(s, h, m) for m in METHODS]
                             + ["%+.3f" % bias_of(s, h, m) for m in METHODS] + ["hold_last"])

    def test_note_states_the_source_hash_the_sign_convention_and_the_status_words(self):
        self.run_main()
        text = self.note()
        self.assertIn(self.digest, text)
        self.assertIn(PHRASE, text)
        self.assertIn("prediction minus actual", text)
        self.assertIn("synthetic_results.json", text)

    def test_note_copies_the_recorded_data_roles(self):
        self.run_main()
        for s in SESSIONS:
            self.assertIn("label of %s: v0 role-v0-%s, v1 role-v1-%s" % (s, s, s), self.note())

    def test_note_has_no_banned_word_and_no_local_path(self):
        self.run_main()
        low = self.note().lower()
        for word in ("validated", "proved", "power", "watts"):
            self.assertNotIn(word, low)
        self.assertNotIn(self.dir.name.lower(), low)
        self.assertIsNone(re.search(r"\b\d{1,3}(\.\d{1,3}){3}\b", low))
        self.assertIsNone(re.search(r"\b([0-9a-f]{2}[:-]){5}[0-9a-f]{2}\b", low))

    def test_the_hash_is_the_same_for_a_crlf_checkout(self):
        self.source.write_bytes(self.source.read_bytes().replace(b"\n", b"\r\n"))
        self.assertEqual(self.run_main()[0], 0)
        self.assertIn(self.digest, self.note())
        self.assertNotIn(b"\r", self.out.read_bytes())

    def test_refuses_to_overwrite(self):
        self.out.write_bytes(b"kept\n")
        code, err = self.run_main()
        self.assertEqual(code, 3)
        self.assertEqual(self.out.read_bytes(), b"kept\n")
        self.assertIn("exists", err)

    def test_refuses_a_source_with_another_hash(self):
        code, err = self.run_main(expected="0" * 64)
        self.assertEqual(code, 3)
        self.assertFalse(self.out.exists())
        self.assertIn("differs", err)

    def test_a_missing_cell_writes_nothing(self):
        report = make_report()
        del report["sessions"]["saturday"]["horizons"]["100"]
        self.source.write_bytes(json.dumps(report).encode("utf-8"))
        self.digest = hashlib.sha256(self.source.read_bytes()).hexdigest()
        self.assertEqual(self.run_main()[0], 2)
        self.assertFalse(self.out.exists())

    def test_an_unreadable_or_non_json_source_writes_nothing(self):
        self.source.write_bytes(b"not json\n")
        self.digest = hashlib.sha256(b"not json\n").hexdigest()
        self.assertEqual(self.run_main()[0], 2)
        self.source.unlink()
        self.assertEqual(self.run_main()[0], 2)
        self.assertFalse(self.out.exists())


class StaticTest(unittest.TestCase):
    def test_imports_only_the_standard_library(self):
        names = set()
        for node in ast.walk(ast.parse(SCRIPT.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                names.update(a.name.split(".")[0] for a in node.names)
            elif isinstance(node, ast.ImportFrom):
                names.add(node.module.split(".")[0])
        self.assertEqual(sorted(n for n in names if n not in sys.stdlib_module_names), [])


class RealResultsTest(_Base):
    def test_the_pinned_hash_is_the_committed_results_file_and_all_cells_are_there(self):
        self.assertEqual(self.T.sha256_lf(REAL_JSON), self.T.EXPECTED_SHA256_LF)
        self.assertTrue(self.T.EXPECTED_SHA256_LF.startswith("82583e66"))
        rows = self.T.extract_rows(json.loads(REAL_JSON.read_text(encoding="utf-8")))
        self.assertEqual(len(rows), 12)


if __name__ == "__main__":
    unittest.main()
