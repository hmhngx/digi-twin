#!/usr/bin/env python3
"""
Copies the stored accuracy of hold_last, v0 and v1 out of the results JSON of the next-value evaluation into ONE new markdown note: one
row per session and interval, with n, MAE and signed bias in C, and the method with the lowest MAE. It runs no model and computes no new
error. Standard library only. No network, no subprocess, no Pi. It reads only --in-json and writes only --out-md.

    python -I -B scripts/tabulate_pi_interval_accuracy.py --in-json notes/PI_NEXT_VALUE_EVAL_RESULTS_2026-11-20.json \
        --out-md notes/PI_ACCURACY_BY_INTERVAL_2026-11-29.md

KEYS READ, as written by scripts/eval_pi_next_value.py (stratum F0:all, raw errors, errors being prediction minus actual):

    1 reading ahead            sessions.<session>.one_step.variants.<method>.F0:all          .n  .raw.mae  .raw.bias
    5, 20, 100 readings ahead  sessions.<session>.horizons.<h>.variants.<method>.F0:all      .n  .raw.mae  .raw.bias
    also                       sessions.<session>.label, sessions.<session>.horizons.<h>.h, roles.<session>.<model>

The output is created with open(path, "x"): an existing file is refused. The source must have the pinned SHA-256 (CRLF replaced by LF).

EXIT CODES. 0 done; 2 bad input or arguments (a file that cannot be read or written, not JSON, a cell that is missing or not a finite
number, methods of one row scored on different n); 3 a refusal (the source differs from the pinned file, or the output exists).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence

EXPECTED_SHA256_LF = "82583e668d0f54499cb3acf2a04c62d7f85800881541516f0065d9c6d4107b0f"
SESSIONS = ("run1", "monday", "saturday")
INTERVALS = (1, 5, 20, 100)                       # in readings; 1 is the one_step block, the others are the horizons blocks
METHODS = ("hold_last", "v0", "v1")               # the oracle variants of the source are not tabulated
MODELS = ("v0", "v1")
STRATUM = "F0:all"
SECONDS_PER_READING = 3
ROUND = 9                                         # float-fuzz guard for ties, as in the evaluation
STATUS_WORDS = "exploratory; in these recorded sessions; not a blind test"


class InputError(Exception):
    pass


def _digest_lf(data: bytes) -> str:
    return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()


def sha256_lf(path: Path) -> str:
    return _digest_lf(Path(path).read_bytes())


def _get(report: Any, *keys: str) -> Any:
    node = report
    for i, key in enumerate(keys):
        if not isinstance(node, dict) or key not in node:
            raise InputError("missing key: " + ".".join(keys[:i + 1]))
        node = node[key]
    return node


def _number(report: Any, *keys: str) -> float:
    value = _get(report, *keys)
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise InputError("not a finite number: " + ".".join(keys))
    return value


def extract_rows(report: Mapping[str, Any]) -> List[Dict[str, Any]]:
    rows = []
    for session in SESSIONS:
        label = _get(report, "sessions", session, "label")
        for h in INTERVALS:
            if h == 1:
                block = ("sessions", session, "one_step")
            else:
                block = ("sessions", session, "horizons", str(h))
                if _get(report, *block, "h") != h:
                    raise InputError("%s records another horizon" % ".".join(block))
            cells = {m: block + ("variants", m, STRATUM) for m in METHODS}
            n = {m: _number(report, *cells[m], "n") for m in METHODS}
            if len(set(n.values())) != 1:
                raise InputError("%s: the methods are not scored on the same number of pairs" % ".".join(block))
            mae = {m: _number(report, *cells[m], "raw", "mae") for m in METHODS}
            bias = {m: _number(report, *cells[m], "raw", "bias") for m in METHODS}
            smallest = min(round(x, ROUND) for x in mae.values())
            rows.append({"session": session, "label": label, "h": h, "n": n[METHODS[0]], "mae": mae, "bias": bias,
                         "lowest": [m for m in METHODS if round(mae[m], ROUND) == smallest]})
    return rows


def render_markdown(report: Mapping[str, Any], source_name: str, digest: str) -> str:
    rows = extract_rows(report)
    head = (["session", "readings ahead", "about s", "n"] + ["%s MAE" % m for m in METHODS] + ["%s bias" % m for m in METHODS]
            + ["lowest MAE"])
    L = ["# Pi twin temperature accuracy by interval: hold_last, v0 and v1", "",
         "**%s**" % STATUS_WORDS, "",
         "- source file: `%s`" % source_name,
         "- source sha256 (CRLF replaced by LF): `%s`" % digest,
         "- made by `scripts/tabulate_pi_interval_accuracy.py`, which copies stored numbers. It runs no model and computes no new error; "
         "it rounds for display and names the smallest of the three stored MAE values.", "",
         "## How to read the table", "",
         "- All scored pairs (stratum `%s`), raw errors: predictions are not rounded to the sensor step. MAE and bias are in C." % STRATUM,
         "- Bias is signed, prediction minus actual: a positive value means the predictions were on average warmer than the readings.",
         "- hold_last predicts that the last reading stays. v0 and v1 use the CPU %% known at prediction time and hold it for the whole "
         "interval. One reading is about %d s." % SECONDS_PER_READING,
         "- n is the number of scored pairs, the same for the three methods in a row. Neighbouring pairs are not independent samples.",
         "- \"lowest MAE\" compares the stored values before display rounding. It is a ranking, not a test of whether a gap is larger "
         "than sampling noise.",
         "- Sessions are not pooled. The oracle variants of the source, which use information not available at prediction time, are "
         "left out.", "",
         "Data roles recorded in the source (in-sample: the session was used to fit that model, so the score there is not a score on "
         "unseen data; out-of-sample sessions are still not blind):", ""]
    labels = {r["session"]: r["label"] for r in rows}
    for session in SESSIONS:
        L.append("- %s: %s" % (labels[session], ", ".join("%s %s" % (m, _get(report, "roles", session, m)) for m in MODELS)))
    L += ["", "## Table", "", "| " + " | ".join(head) + " |", "|" + "|".join("---" for _ in head) + "|"]
    for r in rows:
        cells = ([r["label"], str(r["h"]), str(r["h"] * SECONDS_PER_READING), str(r["n"])] + ["%.3f" % r["mae"][m] for m in METHODS]
                 + ["%+.3f" % r["bias"][m] for m in METHODS] + [" = ".join(r["lowest"])])
        L.append("| " + " | ".join(cells) + " |")
    return "\n".join(L) + "\n"


def _stop(code: int, message: str) -> int:
    print(message, file=sys.stderr)
    return code


def main(argv: Optional[Sequence[str]] = None, *, expected_sha: str = EXPECTED_SHA256_LF) -> int:
    parser = argparse.ArgumentParser(description="Tabulate stored accuracy by interval into one new markdown note.", allow_abbrev=False)
    parser.add_argument("--in-json", required=True, help="the results JSON of the next-value evaluation (read only)")
    parser.add_argument("--out-md", required=True, help="the new markdown note; an existing file is refused")
    args = parser.parse_args(argv)
    source, out = Path(args.in_json), Path(args.out_md)
    try:
        data = source.read_bytes()
    except OSError:
        return _stop(2, "error: %s cannot be read" % source.name)
    digest = _digest_lf(data)
    if digest != expected_sha:
        return _stop(3, "refused: %s differs from the pinned file (sha256 LF %s)" % (source.name, digest))
    try:
        text = render_markdown(json.loads(data.decode("utf-8")), source.name, digest)
    except (ValueError, InputError) as error:
        return _stop(2, "error: %s: %s" % (source.name, error))
    try:
        with open(out, "x", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
    except FileExistsError:
        return _stop(3, "refused: %s exists; nothing is overwritten" % out.name)
    except OSError:
        return _stop(2, "error: %s cannot be written" % out.name)
    print("wrote %s from sha256 (LF) %s" % (out.name, digest))
    return 0


if __name__ == "__main__":
    sys.exit(main())
