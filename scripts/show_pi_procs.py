#!/usr/bin/env python3
"""
Read-only viewer for one process-logger JSONL (schema_version 1; field names from section 4 of
notes/PI_PROC_SAMPLER_DESIGN_2026-11-10.md and from pi/proc_logger.py). Standard library only. It reads the file, prints a plain
ASCII table to stdout and changes nothing.

    python scripts/show_pi_procs.py LOG.jsonl [--every N] [--top K] [--from SECONDS] [--to SECONDS] [--summary] [--out FILE]

One row per shown sample: t_s (seconds since the first sample in the file, from t_mono_ns), temp_c, cpu_pct, mem_pct,
procs.n_active, procs.n_total, the first K entries of the logged top list as name:cpu_pct:rss_pct (in the logged order), and the
per-core percentages as core:busy_pct. A value that is null or missing in the log prints "-", never 0. A row whose log says
warmup is true gets the mark WARMUP; it is not hidden.

Window: --from and --to are inclusive and are compared with t_s as printed (rounded to 0.1 s), so the row you see is the row
you get. --every N then keeps the 1st, (N+1)th, (2N+1)th ... sample of what is left. --summary adds, over the shown samples
only, one line per process name: how many shown samples list it, and the mean cpu_pct and rss_pct over THOSE samples. A name that
is not in a sample's top list is absent for that sample, not 0, so these means are not the name's average load.

--out FILE writes the same text to a new file instead of stdout. The file is created exclusively (an existing file is never
overwritten) and any path inside notes/_pi_runs is refused.

A last line that is not valid JSON is taken for a half-written line: it is skipped and the output says so. An invalid line
anywhere else, an empty file, a missing file, a record whose schema_version is not the integer 1, or a sample without an
integer t_mono_ns is an error. Exit codes: 0 done; 2 the input or an option cannot be used.

Nothing here has run on the Pi. Everything about what the Pi writes is UNVERIFIED-ON-PI.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

SCHEMA_VERSION = 1
DEFAULT_TOP_K = 3
WARMUP_MARK = "WARMUP"
REPO_ROOT = Path(__file__).resolve().parents[1]
PROTECTED_PARTS = ("notes", "_pi_runs")
START_FACTS = ("t_utc", "interval_s", "top_n", "t_active", "hw", "n_cores", "mem_total_kib", "clk_tck")
_NAME_BAD = re.compile(r"[^A-Za-z0-9._+:-]")      # the sampler's own rule for process names (pi/proc_sampler.py)
COLUMNS = ("t_s", "temp_c", "cpu_pct", "mem_pct", "n_active", "n_total", "top", "cores", "flag")
LEFT_COLUMNS = {"top", "cores", "flag"}


class ViewerError(Exception):
    """An input or option that cannot be used: reported on stderr, exit code 2."""


# --------------------------------------------------------------------------
# Printing helpers: every string that came from the file is cleaned before it is printed
# --------------------------------------------------------------------------
def _safe(text: str) -> str:
    return _NAME_BAD.sub("_", text) or "_"


def _num(value: Any) -> Optional[float]:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    return number if math.isfinite(number) else None


def _f2(value: Any) -> str:
    number = _num(value)
    return "-" if number is None else "%.2f" % number


def _count(value: Any) -> str:
    return str(value) if isinstance(value, int) and not isinstance(value, bool) else "-"


def _fact(value: Any) -> str:
    if value is None:
        return "-"
    if isinstance(value, (bool, int, float)):
        return str(value)
    if isinstance(value, str):
        return _safe(value)[:40]
    return "?"


def _describe(record: Dict[str, Any], key: str) -> str:
    if key not in record:
        return "missing"
    return json.dumps(record[key])[:30]


def _dict(value: Any) -> Dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _top_entries(record: Dict[str, Any]) -> List[Dict[str, Any]]:
    top = record.get("top")
    return [e for e in top if isinstance(e, dict)] if isinstance(top, list) else []


# --------------------------------------------------------------------------
# --out protection
# --------------------------------------------------------------------------
def is_protected_out_path(path: Any, repo_root: Any = None) -> bool:
    """True if `path` is, or is inside, a folder called notes/_pi_runs: the repository's own (links followed) or any other
    folder with those two names in a row (case ignored). Nothing is created or touched."""
    root = REPO_ROOT if repo_root is None else Path(repo_root)
    literal = Path(os.path.abspath(os.fspath(path)))             # ".." removed without touching the disk
    candidates = [literal, literal.resolve()]
    for candidate in candidates:
        parts = [part.lower() for part in candidate.parts]
        if any(parts[i] == PROTECTED_PARTS[0] and parts[i + 1] == PROTECTED_PARTS[1] for i in range(len(parts) - 1)):
            return True
    protected = root.joinpath(*PROTECTED_PARTS).resolve()
    return any(candidate == protected or protected in candidate.parents for candidate in candidates)


# --------------------------------------------------------------------------
# Reading the file
# --------------------------------------------------------------------------
class Loaded:
    def __init__(self) -> None:
        self.samples: List[Tuple[int, Dict[str, Any]]] = []
        self.first_start: Optional[Dict[str, Any]] = None
        self.counts = {"start": 0, "end": 0, "other": 0}
        self.incomplete_chars: Optional[int] = None


def load(path: Path) -> Loaded:
    name = _safe(path.name)
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        raise ViewerError("file not found: %s" % name)
    except OSError as exc:
        raise ViewerError("cannot read %s: %s" % (name, type(exc).__name__))
    text = raw.decode("utf-8", errors="replace").lstrip("\ufeff")
    lines = [(number, line.strip()) for number, line in enumerate(text.split("\n"), 1) if line.strip()]
    if not lines:
        raise ViewerError("%s is empty (no records)" % name)

    loaded = Loaded()
    records: List[Tuple[int, Dict[str, Any]]] = []
    for index, (number, line) in enumerate(lines):
        try:
            record = json.loads(line)
            if not isinstance(record, dict):
                raise ValueError("not an object")
        except (ValueError, RecursionError):
            if index == len(lines) - 1:
                loaded.incomplete_chars = len(line)
                break
            raise ViewerError("line %d of %s is not valid JSON and it is not the last line: the file is damaged or is not a "
                              "logger file" % (number, name))
        version = record.get("schema_version")
        if type(version) is not int or version != SCHEMA_VERSION:
            raise ViewerError("line %d of %s: schema_version is %s; this viewer reads only schema_version %d"
                              % (number, name, _describe(record, "schema_version"), SCHEMA_VERSION))
        records.append((number, record))
    if not records:
        raise ViewerError("%s has no complete record (its only line is incomplete)" % name)

    for number, record in records:
        kind = record.get("type")
        if kind == "sample":
            mono = record.get("t_mono_ns")
            if type(mono) is not int:
                raise ViewerError("line %d of %s: a sample without an integer t_mono_ns cannot be placed in time" % (number, name))
            loaded.samples.append((number, record))
        elif kind in ("start", "end"):
            loaded.counts[kind] += 1
            if kind == "start" and loaded.first_start is None:
                loaded.first_start = record
        else:
            loaded.counts["other"] += 1
    return loaded


# --------------------------------------------------------------------------
# Building the text
# --------------------------------------------------------------------------
def _cores_cell(record: Dict[str, Any]) -> str:
    cores = record.get("cores_pct")
    if not isinstance(cores, dict) or not cores:
        return "-"
    ordered = sorted(cores, key=lambda key: (0, int(key), "") if str(key).isdigit() else (1, 0, str(key)))
    return ",".join("%s:%s" % (_safe(str(key)), _f2(cores[key])) for key in ordered)


def _top_cell(record: Dict[str, Any], k: int) -> str:
    cells = []
    for entry in _top_entries(record)[:k]:
        name = entry.get("name")
        cells.append("%s:%s:%s" % (_safe(name) if isinstance(name, str) else "-", _f2(entry.get("cpu_pct")), _f2(entry.get("rss_pct"))))
    return ",".join(cells) if cells else "-"


def _row(record: Dict[str, Any], t_text: str, k: int) -> List[str]:
    procs = _dict(record.get("procs"))
    return [t_text, _f2(record.get("temp_c")), _f2(record.get("cpu_pct")), _f2(record.get("mem_pct")),
            _count(procs.get("n_active")), _count(procs.get("n_total")), _top_cell(record, k), _cores_cell(record),
            WARMUP_MARK if record.get("warmup") is True else ""]


def _table(header: Sequence[str], rows: Sequence[Sequence[str]], left: set) -> List[str]:
    widths = [max(len(header[i]), *(len(r[i]) for r in rows)) if rows else len(header[i]) for i in range(len(header))]
    out = []
    for cells in [header] + list(rows):
        out.append("  ".join(cells[i].ljust(widths[i]) if header[i] in left else cells[i].rjust(widths[i])
                             for i in range(len(header))).rstrip())
    return out


def summarize(shown: Sequence[Dict[str, Any]]) -> List[Tuple[str, int, Optional[float], Optional[float]]]:
    """Per name: (samples listing it, mean cpu_pct, mean rss_pct). Entries with one name in one sample are summed; a null among
    them gives no value for that field in that sample. A name missing from a sample is absent there, never 0."""
    stats: Dict[str, Dict[str, Any]] = {}
    for record in shown:
        per_sample: Dict[str, Dict[str, Any]] = {}
        for entry in _top_entries(record):
            name = entry.get("name")
            if not isinstance(name, str):
                continue
            acc = per_sample.setdefault(_safe(name), {"cpu": [], "rss": [], "cpu_null": False, "rss_null": False})
            for field, key in (("cpu_pct", "cpu"), ("rss_pct", "rss")):
                value = _num(entry.get(field))
                if value is None:
                    acc[key + "_null"] = True
                else:
                    acc[key].append(value)
        for name, acc in per_sample.items():
            st = stats.setdefault(name, {"n": 0, "cpu": [], "rss": []})
            st["n"] += 1
            for key in ("cpu", "rss"):
                if acc[key] and not acc[key + "_null"]:
                    st[key].append(sum(acc[key]))
    out = []
    for name, st in stats.items():
        mean_cpu = sum(st["cpu"]) / len(st["cpu"]) if st["cpu"] else None
        mean_rss = sum(st["rss"]) / len(st["rss"]) if st["rss"] else None
        out.append((name, st["n"], mean_cpu, mean_rss))
    out.sort(key=lambda item: ((0, -item[2]) if item[2] is not None else (1, 0.0), item[0]))
    return out


def build_text(loaded: Loaded, path: Path, args: argparse.Namespace) -> str:
    samples = loaded.samples
    lines = ["# show_pi_procs: read-only view of one process-logger file (schema_version %d). Nothing here ran on the Pi; "
             "what the Pi writes is UNVERIFIED-ON-PI." % SCHEMA_VERSION,
             "# file: %s" % _safe(path.name)]
    if loaded.first_start is not None:
        facts = ["%s=%s" % (key, _fact(loaded.first_start[key])) for key in START_FACTS if key in loaded.first_start]
        lines.append("# start: " + " ".join(facts) if facts else "# start: (no key facts in the start record)")
    c = loaded.counts
    lines.append("# records: %d sample, %d start, %d end, %d other (start, end and other records are not rows)"
                 % (len(samples), c["start"], c["end"], c["other"]))
    if loaded.incomplete_chars is not None:
        lines.append("# NOTE: the last line (%d characters) is incomplete or not valid JSON and was skipped" % loaded.incomplete_chars)

    t0 = samples[0][1]["t_mono_ns"] if samples else 0
    window = []
    for _, record in samples:
        t_text = "%.1f" % ((record["t_mono_ns"] - t0) / 1e9)
        t_value = float(t_text)
        if t_value >= args.from_s and (args.to_s is None or t_value <= args.to_s):
            window.append((t_text, record))
    shown = window[::args.every]
    lines.append("# window: from %g s to %s, every %d sample(s), top %d name(s); %d of %d samples shown"
                 % (args.from_s, "the end" if args.to_s is None else "%g s" % args.to_s, args.every, args.top, len(shown), len(samples)))
    lines.append("# t_s = seconds since the first sample in the file (t_mono_ns). \"-\" = null or missing in the log, never 0. "
                 "top = name:cpu_pct:rss_pct as logged, in the logged order. cores = core:busy_pct. %s = the log says warmup is true."
                 % WARMUP_MARK)
    rows = [_row(record, t_text, args.top) for t_text, record in shown]
    lines.extend(_table(COLUMNS, rows, LEFT_COLUMNS))
    if not rows:
        lines.append("# no sample rows in this window (the file has %d sample(s))" % len(samples))

    if args.summary:
        records = [record for _, record in shown]
        warm = sum(1 for r in records if r.get("warmup") is True)
        lines.append("")
        lines.append("# summary: per process name over the %d shown sample(s) (%d marked %s), after --from, --to and --every."
                     % (len(records), warm, WARMUP_MARK))
        lines.append("# Names come from every entry of each shown sample's logged top list, not only the K printed above.")
        lines.append("# A name that is not in a sample's top list is ABSENT for that sample, not 0: samples_seen counts the samples "
                     "that list it, and the means are over those samples only.")
        lines.append("# So a mean is NOT the name's average load over the window (samples where it is not listed are left out).")
        lines.append("# Two entries with one name in one sample are summed for that sample; a null cpu_pct or rss_pct gives no value "
                     "for that sample.")
        table = [[name, str(seen), _f2(cpu), _f2(rss)] for name, seen, cpu, rss in summarize(records)]
        if table:
            lines.extend(_table(("name", "samples_seen", "mean_cpu_pct", "mean_rss_pct"), table, {"name"}))
        else:
            lines.append("# no process names in the shown samples")
    return "\n".join(lines) + "\n"


# --------------------------------------------------------------------------
# Command line
# --------------------------------------------------------------------------
def _non_negative(value: str) -> float:
    try:
        number = float(value)
    except ValueError:
        raise argparse.ArgumentTypeError("not a number: %s" % _safe(value))
    if not math.isfinite(number) or number < 0:
        raise argparse.ArgumentTypeError("must be a finite number of at least 0")
    return number


def _positive_int(value: str) -> int:
    try:
        number = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError("must be an integer")
    if number < 1:
        raise argparse.ArgumentTypeError("must be an integer of at least 1")
    return number


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(prog="show_pi_procs", description="Read-only ASCII view of one process-logger JSONL (schema_version 1). "
                                "Nothing here ran on the Pi.")
    p.add_argument("file", help="logger JSONL file to read")
    p.add_argument("--every", type=_positive_int, default=1, help="show every Nth sample of the window, starting with its first (default 1)")
    p.add_argument("--top", type=_positive_int, default=DEFAULT_TOP_K, help="processes printed per row, in the logged order (default %d)" % DEFAULT_TOP_K)
    p.add_argument("--from", dest="from_s", type=_non_negative, default=0.0, help="first t_s to show, inclusive (as printed, 0.1 s)")
    p.add_argument("--to", dest="to_s", type=_non_negative, default=None, help="last t_s to show, inclusive (as printed, 0.1 s)")
    p.add_argument("--summary", action="store_true", help="after the rows, one line per process name over the shown samples")
    p.add_argument("--out", default=None, help="write to this new file instead of stdout (never overwritten; notes/_pi_runs refused)")
    args = p.parse_args(argv)
    if args.to_s is not None and args.from_s > args.to_s:
        p.error("--from must not be greater than --to")
    return args


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = parse_args(argv)
    try:
        if args.out is not None and is_protected_out_path(args.out):
            raise ViewerError("refusing to write inside notes/_pi_runs (read-only raw data): %s" % _safe(Path(args.out).name))
        path = Path(args.file)
        text = build_text(load(path), path, args)
        if args.out is None:
            sys.stdout.write(text)
        else:
            try:
                handle = open(args.out, "x", encoding="ascii", newline="\n")
            except FileExistsError:
                raise ViewerError("the output file exists and will not be overwritten: %s" % _safe(Path(args.out).name))
            except OSError as exc:
                raise ViewerError("cannot create the output file: %s" % type(exc).__name__)
            with handle:
                handle.write(text)
    except ViewerError as exc:
        print("ERROR " + str(exc), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
