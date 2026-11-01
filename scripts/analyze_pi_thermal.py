#!/usr/bin/env python3
"""
Read-only facts about cpu_temperature_c in one Pi run (Pi prediction run 1): how far the next readings lie from a given
reading, how long and how often the temperature was at or above fixed levels, and what each stimulus phase looked like.
Standard library only. No network, no subprocess, nothing written (the report goes to stdout).

    python -I -B scripts/analyze_pi_thermal.py --receiver notes/_pi_runs/receiver_<UTC>.jsonl \
        --stimulus notes/_pi_runs/stimulus_<name>.jsonl --rules notes/PI_PREDICTION_RULES_2026-10-29.md \
        --results notes/PI_PREDICTION_RESULTS_2026-10-30.md

SOURCE TAGS printed next to every number: [R] receiver log, [S] stimulus log, [RU] rules note, [RN] results note.

READING THE LOGS
  Files are read as bytes, NUL bytes are removed (counted), the rest is split into lines, and a line that is not a JSON
  object is skipped and listed with its line number. The files themselves are only read. Only receiver records of type
  "sample" are used; "start" and "probe_served" records are ignored.
  A reading of a feature is real if measurements[feature] exists, its value is a finite number (not a bool) and its
  measured_at_ms is an integer. A sample lacking a feature is left out of that feature only.
  Time axis: measurements[feature].measured_at_ms (the Pi clock), as in the results note (implementation choice 1).

CONVENTIONS (each stated in the report)
  Hold-last (section 1). Every temperature reading from the 10th on is an origin (rules note: window and "once 10 real
    readings exist"); targets are later readings, horizon = target - origin in ms, scored when 0 < horizon <= 240 s;
    error = |target - origin|. Buckets 0-15 | 15-30 | 30-60 | 60-120 | 120-240 s come from the rules note; the rules note
    does not say on which side of an edge a pair lies, so the left-closed choice of the results note (implementation
    choice 5: [0,15) [15,30) [30,60) [60,120) [120,240]) is the one compared, and right-closed is shown as a sensitivity.
    The first half is origins before the start of the phase named in the rules note (cpu25_r2), the second half the
    rest (rules note; results note implementation choice 8). MAE = fsum of the errors / their number.
  Thresholds (section 2). A reading counts if value >= threshold. Minutes = readings counted x median spacing of the
    series / 60 000 ms (a reading stands for one spacing). Raw episode = a run of consecutive readings >= threshold.
    Debounced episode = readings >= threshold stay in one episode until a reading is strictly below threshold - 0.54 C
    (differences rounded to 9 decimals), and a new episode can then start with the next reading >= threshold.
  Phases (section 3). A reading belongs to the phase with start <= measured_at_ms < end (phase_start / phase_end
    t_epoch_ms of the same index); each feature is assigned by its own measured_at_ms. "Change over the last 15 s" =
    last temperature of the phase minus the earlier temperature of the phase nearest to (last time - 15 s), only if that
    reading is within 1.5 s of that time; the span actually used is printed.
"""
from __future__ import annotations

import argparse
import bisect
import datetime
import hashlib
import json
import math
import re
import statistics
import sys
from pathlib import Path
from typing import Any, Dict, List, NamedTuple, Optional, Sequence, Tuple

HEADLINE = "cpu_temperature_c"
CPU = "cpu_utilization"
MEM = "memory_utilization"
THRESHOLDS = (55, 60, 65, 70, 75, 80)     # brief
DEBOUNCE_C = 0.54                         # brief; also the tie constant of the rules note
CHANGE_WINDOW_MS = 15_000
CHANGE_TOLERANCE_MS = 1_500
ROUND_PLACES = 9
INT_BOUND = 2 ** 63
HALVES = (("first", "first_half"), ("second", "second_half"), ("all", "all"))


class InputError(Exception):
    """An input is not acceptable; the message names the file where there is one."""


class Reading(NamedTuple):
    t_ms: int
    value: float


class Loaded(NamedTuple):
    records: List[dict]
    nul_bytes: int
    malformed: List[Tuple[int, str]]
    blank_lines: int
    size_bytes: int
    sha256: str


class Series(NamedTuple):
    readings: List[Reading]
    absent_seq: List[Any]
    unusable_seq: List[Any]
    out_of_order: int


class Rules(NamedTuple):
    window: int
    max_horizon_ms: int
    edges_ms: Tuple[int, ...]
    labels: Tuple[str, ...]
    tie_c: float
    half_phase: str


class Episode(NamedTuple):
    start_ms: int
    end_ms: int
    n_readings: int
    peak: float


class Phase(NamedTuple):
    index: int
    name: str
    kind: str
    level: Any
    start_ms: int
    end_ms: int


# --------------------------------------------------------------------------
# Reading the logs
# --------------------------------------------------------------------------
def load_jsonl(path: Path) -> Loaded:
    """Bytes in, NUL bytes out (counted), JSON-object lines kept. The file is only read."""
    raw = Path(path).read_bytes()
    nul = raw.count(b"\x00")
    lines = raw.replace(b"\x00", b"").split(b"\n")
    if lines and lines[-1] == b"":
        lines.pop()                       # the empty piece after the final newline is not a line
    records: List[dict] = []
    malformed: List[Tuple[int, str]] = []
    blank = 0
    for number, line in enumerate(lines, 1):
        if not line.strip():
            blank += 1
            continue
        try:
            obj = json.loads(line.decode("utf-8"))
        except UnicodeDecodeError:
            malformed.append((number, "not valid UTF-8"))
            continue
        except ValueError as exc:
            malformed.append((number, "not valid JSON: %s" % exc))
            continue
        if not isinstance(obj, dict):
            malformed.append((number, "not a JSON object"))
            continue
        records.append(obj)
    return Loaded(records, nul, malformed, blank, len(raw), hashlib.sha256(raw).hexdigest())


def sample_records(records: Sequence[Any]) -> List[dict]:
    return [r for r in records if isinstance(r, dict) and r.get("type") == "sample"]


def _usable(entry: Any) -> Optional[Reading]:
    if not isinstance(entry, dict):
        return None
    value, t = entry.get("value"), entry.get("measured_at_ms")
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if isinstance(t, bool) or not isinstance(t, int) or abs(t) >= INT_BOUND:
        return None
    try:
        value = float(value)
    except OverflowError:
        return None
    if not math.isfinite(value):
        return None
    return Reading(t, value)


def feature_series(samples: Sequence[dict], feature: str) -> Series:
    """Real readings of one feature sorted by time; samples lacking or with an unusable entry are listed by seq."""
    readings: List[Reading] = []
    absent: List[Any] = []
    unusable: List[Any] = []
    for rec in samples:
        measurements = rec.get("measurements")
        if not isinstance(measurements, dict) or feature not in measurements:
            absent.append(rec.get("seq"))
            continue
        reading = _usable(measurements[feature])
        if reading is None:
            unusable.append(rec.get("seq"))
        else:
            readings.append(reading)
    out_of_order = sum(1 for a, b in zip(readings, readings[1:]) if b.t_ms < a.t_ms)
    readings.sort(key=lambda r: r.t_ms)
    return Series(readings, absent, unusable, out_of_order)


def cpu_window_values(samples: Sequence[dict]) -> set:
    """The distinct window_ms values that cpu_utilization entries carry."""
    found = set()
    for rec in samples:
        measurements = rec.get("measurements")
        entry = measurements.get(CPU) if isinstance(measurements, dict) else None
        if isinstance(entry, dict) and "window_ms" in entry:
            found.add(entry["window_ms"])
    return found


# --------------------------------------------------------------------------
# Rules note and results note
# --------------------------------------------------------------------------
def parse_rules(text: str) -> Rules:
    def need(pattern: str, what: str):
        m = re.search(pattern, text)
        if not m:
            raise InputError("rules note: cannot find %s" % what)
        return m

    window = int(need(r"once (\d+) real readings exist", "the window ('once N real readings exist')").group(1))
    max_ms = int(need(r"up to (\d+) s ahead", "the longest horizon ('up to N s ahead')").group(1)) * 1000
    tie = float(need(r"\(about ([0-9.]+) C for temperature\)", "the temperature sensor step").group(1))
    half = need(r"origins before the start of phase (\w+)", "the half-split phase").group(1)
    buckets = need(r"Horizon buckets \(seconds ahead\):\s*([0-9, \-]+)\.", "the horizon buckets").group(1)
    pairs = []
    labels = []
    for token in buckets.split(","):
        token = token.strip()
        m = re.fullmatch(r"(\d+)-(\d+)", token)
        if not m:
            raise InputError("rules note: bucket %r is not 'a-b'" % token)
        pairs.append((int(m.group(1)), int(m.group(2))))
        labels.append(token)
    contiguous = all(a[1] == b[0] for a, b in zip(pairs, pairs[1:]))
    if not pairs or pairs[0][0] != 0 or not contiguous or pairs[-1][1] * 1000 != max_ms:
        raise InputError("rules note: the buckets do not run from 0 to the longest horizon without gaps")
    return Rules(window, max_ms, tuple(b * 1000 for _, b in pairs[:-1]), tuple(labels), tie, half)


def parse_note_hold_last(text: str, feature: str) -> Dict[str, Dict[str, Tuple[str, int]]]:
    """hold_last rows of the 'view: all origins' table of one feature in the results note: label -> half -> (MAE text, n)."""
    lines = text.splitlines()
    start = next((i for i, l in enumerate(lines) if re.match(r"#### %s(\s|$)" % re.escape(feature), l)), None)
    if start is None:
        raise InputError("results note: no section for %s" % feature)
    view = next((i for i in range(start + 1, len(lines))
                 if lines[i].startswith("#### ") is False and lines[i].startswith("##### view: all origins")), None)
    end_of_feature = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("#### ")), len(lines))
    if view is None or view >= end_of_feature:
        raise InputError("results note: no 'view: all origins' table for %s" % feature)
    row = re.compile(r"^\|\s*(\S+)\s*\|\s*hold_last\s*\|\s*([0-9.]+)\s*\|\s*(\d+)\s*\|\s*([0-9.]+)\s*\|\s*(\d+)\s*\|"
                     r"\s*([0-9.]+)\s*\|\s*(\d+)\s*\|")
    out: Dict[str, Dict[str, Tuple[str, int]]] = {}
    for line in lines[view + 1:end_of_feature]:
        if line.startswith("#"):
            break
        m = row.match(line)
        if m:
            out[m.group(1)] = {"first": (m.group(2), int(m.group(3))), "second": (m.group(4), int(m.group(5))),
                               "all": (m.group(6), int(m.group(7)))}
    if not out:
        raise InputError("results note: no hold_last rows for %s" % feature)
    return out


def compare_hold_last(mine: Dict[str, list], note: Dict[str, Dict[str, Tuple[str, int]]],
                      labels: Sequence[str]) -> List[dict]:
    """Per bucket and half: does my n equal the note's, and does my MAE equal the note's at 3 decimals."""
    rows = []
    for i, label in enumerate(labels):
        for half, key in HALVES:
            if key not in mine:
                continue
            n, mae = mine[key][i]
            theirs = note.get(label, {}).get(half)
            rows.append({"bucket": label, "half": half, "n": n, "mae": mae,
                         "note_n": theirs[1] if theirs else None, "note_mae": theirs[0] if theirs else None,
                         "same_n": bool(theirs) and n == theirs[1],
                         "same_mae": bool(theirs) and mae is not None and "%.3f" % mae == theirs[0]})
    return rows


# --------------------------------------------------------------------------
# 1. Hold-last by horizon bucket
# --------------------------------------------------------------------------
def bucket_index(horizon_ms: int, edges_ms: Sequence[int], max_ms: int, closed: str = "left") -> Optional[int]:
    """Left-closed: [0,15) [15,30) ... [120,240]. Right-closed: (0,15] (15,30] ... (120,240]. None = not scored."""
    if horizon_ms <= 0 or horizon_ms > max_ms:
        return None
    return bisect.bisect_right(edges_ms, horizon_ms) if closed == "left" else bisect.bisect_left(edges_ms, horizon_ms)


def hold_last_buckets(readings: Sequence[Reading], rules: Rules, closed: str = "left",
                      split_ms: Optional[int] = None) -> Dict[str, List[Tuple[int, Optional[float]]]]:
    """Per bucket (n, MAE) of |later - origin|; origins are readings from the window-th on. Halves only with split_ms."""
    groups = ["all"] + ([] if split_ms is None else ["first_half", "second_half"])
    errors = {g: [[] for _ in range(len(rules.edges_ms) + 1)] for g in groups}
    for oi in range(rules.window - 1, len(readings)):
        origin = readings[oi]
        half = None if split_ms is None else ("first_half" if origin.t_ms < split_ms else "second_half")
        for target in readings[oi + 1:]:
            horizon = target.t_ms - origin.t_ms
            if horizon > rules.max_horizon_ms:
                break                       # readings are sorted by time: everything further is later still
            b = bucket_index(horizon, rules.edges_ms, rules.max_horizon_ms, closed)
            if b is None:
                continue
            e = abs(target.value - origin.value)
            errors["all"][b].append(e)
            if half:
                errors[half][b].append(e)
    return {g: [(len(v), math.fsum(v) / len(v) if v else None) for v in buckets] for g, buckets in errors.items()}


# --------------------------------------------------------------------------
# 2. Thresholds
# --------------------------------------------------------------------------
def median_spacing_ms(readings: Sequence[Reading]) -> Optional[float]:
    if len(readings) < 2:
        return None
    return statistics.median(b.t_ms - a.t_ms for a, b in zip(readings, readings[1:]))


def _episode(run: List[Reading]) -> Episode:
    return Episode(run[0].t_ms, run[-1].t_ms, len(run), max(r.value for r in run))


def threshold_report(readings: Sequence[Reading], threshold: float, debounce_c: float) -> dict:
    above = [r for r in readings if r.value >= threshold]
    spacing = median_spacing_ms(readings)
    raw: List[Episode] = []
    run: List[Reading] = []
    for r in readings:
        if r.value >= threshold:
            run.append(r)
        elif run:
            raw.append(_episode(run))
            run = []
    if run:
        raw.append(_episode(run))
    debounced: List[Episode] = []
    run = []
    rearm = threshold - debounce_c
    for r in readings:
        if r.value >= threshold:
            run.append(r)
        elif run and round(r.value - rearm, ROUND_PLACES) < 0:
            debounced.append(_episode(run))
            run = []
    if run:
        debounced.append(_episode(run))
    return {"threshold": threshold, "count": len(above), "spacing_ms": spacing,
            "minutes": None if spacing is None else len(above) * spacing / 60_000,
            "peak": max((r.value for r in above), default=None), "raw_episodes": raw, "debounced_episodes": debounced}


# --------------------------------------------------------------------------
# 3. Phases
# --------------------------------------------------------------------------
def parse_phases(records: Sequence[dict]) -> List[Phase]:
    starts: Dict[Any, dict] = {}
    ends: Dict[Any, dict] = {}
    for r in records:
        kind = r.get("type")
        if kind not in ("phase_start", "phase_end"):
            continue
        table = starts if kind == "phase_start" else ends
        if r.get("index") in table:
            raise InputError("stimulus log: two %s records with index %r" % (kind, r.get("index")))
        table[r.get("index")] = r
    if not starts:
        raise InputError("stimulus log: no phase_start records")
    phases = []
    for index in sorted(starts, key=lambda i: (not isinstance(i, int), i)):
        s, e = starts[index], ends.get(index)
        if e is None:
            raise InputError("stimulus log: phase_start index %r has no phase_end" % (index,))
        t0, t1 = s.get("t_epoch_ms"), e.get("t_epoch_ms")
        if not all(isinstance(t, int) and not isinstance(t, bool) for t in (t0, t1)) or t1 < t0:
            raise InputError("stimulus log: phase index %r has unusable times" % (index,))
        if s.get("name") != e.get("name"):
            raise InputError("stimulus log: phase index %r has different names in start and end" % (index,))
        phases.append(Phase(index, str(s.get("name")), str(s.get("kind")), s.get("level"), t0, t1))
    return phases


def phase_at(phases: Sequence[Phase], t_ms: int) -> Optional[Phase]:
    return next((p for p in phases if p.start_ms <= t_ms < p.end_ms), None)


def _mean(values: Sequence[float]) -> Optional[float]:
    return math.fsum(values) / len(values) if values else None


def phase_table(phases: Sequence[Phase], series: Dict[str, Series]) -> List[dict]:
    rows = []
    for p in phases:
        inside = {f: [r for r in series[f].readings if p.start_ms <= r.t_ms < p.end_ms] for f in (HEADLINE, CPU, MEM)}
        temp, cpu, mem = inside[HEADLINE], inside[CPU], inside[MEM]
        change = span = None
        if len(temp) >= 2:
            last = temp[-1]
            want = last.t_ms - CHANGE_WINDOW_MS
            ref = min(temp[:-1], key=lambda r: abs(r.t_ms - want))
            if abs(ref.t_ms - want) <= CHANGE_TOLERANCE_MS:
                change, span = last.value - ref.value, (last.t_ms - ref.t_ms) / 1000
        rows.append({"index": p.index, "name": p.name, "kind": p.kind, "level": p.level, "n": len(temp),
                     "n_cpu": len(cpu), "n_mem": len(mem),
                     "first": temp[0].value if temp else None, "last": temp[-1].value if temp else None,
                     "max": max((r.value for r in temp), default=None), "change15": change, "change15_span_s": span,
                     "cpu_mean": _mean([r.value for r in cpu]), "mem_mean": _mean([r.value for r in mem]),
                     "mem_min": min((r.value for r in mem), default=None),
                     "mem_max": max((r.value for r in mem), default=None)})
    return rows


# --------------------------------------------------------------------------
# Report
# --------------------------------------------------------------------------
def f(x: Optional[float], places: int = 3) -> str:
    return "n/a" if x is None else "%.*f" % (places, x)


def utc(ms: int) -> str:
    return datetime.datetime.fromtimestamp(ms / 1000, tz=datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def plural_lines(numbers: Sequence[int]) -> str:
    return ("line %s" if len(numbers) == 1 else "lines %s") % ", ".join(str(n) for n in numbers)


def describe_file(tag: str, label: str, path: Path, loaded: Loaded) -> List[str]:
    types: Dict[str, int] = {}
    for r in loaded.records:
        types[str(r.get("type"))] = types.get(str(r.get("type")), 0) + 1
    bad = [n for n, _ in loaded.malformed]
    out = ["- %s %s: `%s` sha256 `%s`, %d bytes" % (tag, label, Path(path).name, loaded.sha256, loaded.size_bytes),
           "  - NUL bytes stripped: %d" % loaded.nul_bytes,
           "  - malformed lines: %d%s" % (len(bad), " (%s)" % plural_lines(bad) if bad else ""),
           "  - blank lines: %d" % loaded.blank_lines,
           "  - JSON objects by type: %s" % (", ".join("%s %d" % kv for kv in sorted(types.items())) or "none")]
    for n, why in loaded.malformed:
        out.append("  - line %d skipped: %s" % (n, why))
    return out


def build_report(receiver: Path, stimulus: Path, rules_path: Path, results_path: Path) -> str:
    rules = parse_rules(Path(rules_path).read_text(encoding="utf-8"))
    note_text = Path(results_path).read_text(encoding="utf-8")
    rec = load_jsonl(receiver)
    stim = load_jsonl(stimulus)
    samples = sample_records(rec.records)
    if not samples:
        raise InputError("receiver log has no sample records")
    phases = parse_phases(stim.records)
    series = {name: feature_series(samples, name) for name in (HEADLINE, CPU, MEM)}
    temp = series[HEADLINE].readings
    if not temp:
        raise InputError("receiver log has no usable %s reading" % HEADLINE)
    split = [p for p in phases if p.name == rules.half_phase]
    if len(split) != 1:
        raise InputError("stimulus log: expected exactly one phase named %s, found %d" % (rules.half_phase, len(split)))
    split_ms = split[0].start_ms
    note = parse_note_hold_last(note_text, HEADLINE)

    out: List[str] = ["# cpu_temperature_c facts of one Pi run (scripts/analyze_pi_thermal.py output)", ""]
    me = Path(__file__)
    out += ["Tool: `scripts/%s` sha256 `%s`" % (me.name, hashlib.sha256(me.read_bytes()).hexdigest()), "",
            "Source tags: [R] receiver log, [S] stimulus log, [RU] rules note, [RN] results note. A tag in a column "
            "header applies to every number in the column.", "", "## Inputs", ""]
    out += describe_file("[R]", "receiver log", receiver, rec)
    out.append("  - sample records: %d" % len(samples))
    out += describe_file("[S]", "stimulus log", stimulus, stim)
    for tag, label, path in (("[RU]", "rules note", rules_path), ("[RN]", "results note", results_path)):
        raw = Path(path).read_bytes()
        out.append("- %s %s: `%s` sha256 `%s`, %d bytes" % (tag, label, Path(path).name, hashlib.sha256(raw).hexdigest(),
                                                              len(raw)))
    out += ["", "Readings per feature [R] (a sample lacking a feature is left out of that feature only):", "",
            "| feature | real readings [R] | absent in seq [R] | unusable in seq [R] | out of time order in file [R] |",
            "|---|---:|---|---|---:|"]
    for name in (HEADLINE, CPU, MEM):
        s = series[name]
        out.append("| %s | %d | %s | %s | %d |" % (name, len(s.readings), s.absent_seq or "none", s.unusable_seq or "none",
                                                  s.out_of_order))
    spacing = [b.t_ms - a.t_ms for a, b in zip(temp, temp[1:])]
    out += ["", "- %s readings [R]: first %s, last %s (Pi clock, measured_at_ms); spacing ms min / median / max "
            "%s / %s / %s [R]" % (HEADLINE, utc(temp[0].t_ms), utc(temp[-1].t_ms),
                                  min(spacing) if spacing else "n/a", f(median_spacing_ms(temp), 1) if spacing else "n/a",
                                  max(spacing) if spacing else "n/a"),
            "- %s value first / last / min / max [R]: %s / %s / %s / %s" % (
                HEADLINE, f(temp[0].value), f(temp[-1].value), f(min(r.value for r in temp)), f(max(r.value for r in temp))),
            "- %s window_ms values in the entries [R]: %s" % (CPU, sorted(cpu_window_values(samples)) or "none")]

    # ---- 1
    mine = hold_last_buckets(temp, rules, "left", split_ms)
    rows = compare_hold_last(mine, note, rules.labels)
    out += ["", "## 1. cpu_temperature_c: mean |later reading - origin reading| by horizon", "",
            "Origins: every reading from the %d-th on [RU], %d origins [R]. Targets: later readings up to %d s ahead [RU]. "
            "Buckets (s ahead) %s [RU], left-closed [0,15) [15,30) [30,60) [60,120) [120,240] as in the results note "
            "(implementation choice 5) [RN]. The result of this section is the hold-last method of the results note "
            "(the error of repeating the origin reading)."
            % (rules.window, max(0, len(temp) - rules.window + 1), rules.max_horizon_ms // 1000, ", ".join(rules.labels)),
            "", "All origins (hold-last column of 'cpu_temperature_c, view: all origins, all MAE / n' in [RN]):", "",
            "| bucket (s ahead) [RU] | n [R] | mean abs diff C [R] | n [RN] | hold-last MAE C [RN] | n equal | MAE equal at 3 decimals |",
            "|---|---:|---:|---:|---:|:--:|:--:|"]
    for r in (r for r in rows if r["half"] == "all"):
        out.append("| %s | %d | %s | %s | %s | %s | %s |" % (
            r["bucket"], r["n"], f(r["mae"], 6), r["note_n"] if r["note_n"] is not None else "n/a",
            r["note_mae"] or "n/a", "yes" if r["same_n"] else "NO", "yes" if r["same_mae"] else "NO"))
    all_rows = [r for r in rows if r["half"] == "all"]
    out += ["", "Buckets where both n and MAE equal the note: %d of %d [R vs RN]."
            % (sum(1 for r in all_rows if r["same_n"] and r["same_mae"]), len(all_rows)), "",
            "Halves (first half = origins before the start of %s at %s [S], second half = from then on; compared with the "
            "first-half and second-half columns of [RN]):" % (rules.half_phase, utc(split_ms)), "",
            "| bucket (s ahead) [RU] | half | n [R] | mean abs diff C [R] | n [RN] | hold-last MAE C [RN] | n equal | MAE equal at 3 decimals |",
            "|---|---|---:|---:|---:|---:|:--:|:--:|"]
    for r in (r for r in rows if r["half"] != "all"):
        out.append("| %s | %s | %d | %s | %s | %s | %s | %s |" % (
            r["bucket"], r["half"], r["n"], f(r["mae"], 6), r["note_n"] if r["note_n"] is not None else "n/a",
            r["note_mae"] or "n/a", "yes" if r["same_n"] else "NO", "yes" if r["same_mae"] else "NO"))
    half_rows = [r for r in rows if r["half"] != "all"]
    out += ["", "Half cells where both n and MAE equal the note: %d of %d [R vs RN]."
            % (sum(1 for r in half_rows if r["same_n"] and r["same_mae"]), len(half_rows))]
    right = hold_last_buckets(temp, rules, "right")["all"]
    out += ["", "Sensitivity, not compared with the note: right-closed buckets (0,15] (15,30] (30,60] (60,120] (120,240], "
            "all origins:", "", "| bucket (s ahead) [RU] | n [R] | mean abs diff C [R] |", "|---|---:|---:|"]
    for label, (n, mae) in zip(rules.labels, right):
        out.append("| %s | %d | %s |" % (label, n, f(mae, 6)))

    # ---- 2
    out += ["", "## 2. cpu_temperature_c at or above fixed levels", "",
            "Minutes = readings at or above x median spacing of the series (%s ms [R]) / 60 000 ms: each reading stands for "
            "one spacing; the sensor is sampled, not integrated, so this is an estimate of the time above the level, not "
            "a measurement of it. Raw episode = a run of consecutive readings at or above the level. Debounced episode = "
            "readings at or above the level stay in one episode until a reading is strictly below level - %.2f C; the next "
            "reading at or above the level then starts a new episode." % (f(median_spacing_ms(temp), 1), DEBOUNCE_C), "",
            "| level C | readings at or above [R] | minutes [R] | peak C [R] | raw episodes [R] | debounced episodes [R] |",
            "|---:|---:|---:|---:|---:|---:|"]
    reports = [threshold_report(temp, t, DEBOUNCE_C) for t in THRESHOLDS]
    for r in reports:
        out.append("| %d | %d | %s | %s | %d | %d |" % (r["threshold"], r["count"], f(r["minutes"], 2),
                                                         f(r["peak"]) if r["peak"] is not None else "none",
                                                         len(r["raw_episodes"]), len(r["debounced_episodes"])))
    t_first = temp[0].t_ms
    for r in reports:
        if not r["debounced_episodes"]:
            continue
        out += ["", "Debounced episodes at or above %d C (times in s after the first %s reading [R]; phase = the stimulus "
                "phase [S] containing the first reading of the episode):" % (r["threshold"], HEADLINE), "",
                "| # | start s [R] | last reading at or above s [R] | readings [R] | peak C [R] | phase at start [S] |",
                "|---:|---:|---:|---:|---:|---|"]
        for i, e in enumerate(r["debounced_episodes"], 1):
            p = phase_at(phases, e.start_ms)
            out.append("| %d | %.1f | %.1f | %d | %s | %s |" % (i, (e.start_ms - t_first) / 1000, (e.end_ms - t_first) / 1000,
                                                              e.n_readings, f(e.peak), p.name if p else "outside all phases"))

    # ---- 3
    table = phase_table(phases, series)
    out += ["", "## 3. Per phase (stimulus phases [S], readings [R])", "",
            "A reading is in a phase if phase start <= measured_at_ms < phase end. 'Change last 15 s' = last temperature "
            "minus the earlier temperature of the phase nearest 15 s before the last one (only if within %.1f s of that "
            "time); cpu_utilization is the measured value in the receiver log, not the stimulus level. Its entries carry "
            "a window_ms field (values listed under Inputs); this report does not check what span a value averages over, "
            "so the first samples of a phase may include time from the previous phase." % (CHANGE_TOLERANCE_MS / 1000), "",
            "| phase [S] | kind [S] | level [S] | temp first C [R] | temp last C [R] | temp max C [R] | change last 15 s C [R] "
            "| span s [R] | mean cpu_utilization % [R] | mean memory_utilization % [R] | memory min - max % [R] | samples [R] |",
            "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|"]
    for r in table:
        out.append("| %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %d |" % (
            r["name"], r["kind"], r["level"], f(r["first"]), f(r["last"]), f(r["max"]),
            ("%+.3f" % r["change15"]) if r["change15"] is not None else "n/a", f(r["change15_span_s"], 3),
            f(r["cpu_mean"], 2), f(r["mem_mean"], 2),
            "n/a" if r["mem_min"] is None else "%s - %s" % (f(r["mem_min"], 2), f(r["mem_max"], 2)), r["n"]))
    differ = [r for r in table if r["n"] != r["n_cpu"] or r["n"] != r["n_mem"]]
    covered = sum(r["n"] for r in table)
    gaps = [abs(b.start_ms - a.end_ms) for a, b in zip(phases, phases[1:])]
    out += ["", "- Phases where the cpu_utilization or memory_utilization reading count differs from the temperature count "
            "[R]: %s" % (", ".join("%s (temp %d, cpu %d, mem %d)" % (r["name"], r["n"], r["n_cpu"], r["n_mem"])
                                   for r in differ) or "none"),
            "- Temperature readings in some phase [R]: %d of %d; outside every phase (before the first start, after the last "
            "end, or between phases) [R, S]: %d" % (covered, len(temp), len(temp) - covered),
            "- Largest difference between a phase_end time and the next phase_start time [S]: %s ms" % (max(gaps) if gaps else "n/a")]
    return "\n".join(out) + "\n"


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Read-only cpu_temperature_c facts of one Pi run; prints markdown to stdout.")
    ap.add_argument("--receiver", required=True, type=Path)
    ap.add_argument("--stimulus", required=True, type=Path)
    ap.add_argument("--rules", required=True, type=Path)
    ap.add_argument("--results", required=True, type=Path)
    args = ap.parse_args(argv)
    try:
        text = build_report(args.receiver, args.stimulus, args.rules, args.results)
    except InputError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2
    except OSError as exc:
        print("error: cannot read %s: %s" % (Path(exc.filename).name if exc.filename else "a file", exc.strerror),
              file=sys.stderr)
        return 2
    sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
