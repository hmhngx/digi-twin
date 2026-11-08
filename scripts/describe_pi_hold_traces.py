#!/usr/bin/env python3
"""
Read-only DESCRIPTION of the heating and cooling traces in the Pi run-1 data: the temperature at fixed offsets into each CPU
hold and into the rests after the 100 % holds, the slope over the last 30 s of each hold, how many readings reach 69.0 and
70.0 C, the quantisation step of the sensor, and the highest reading. Standard library only. No network, no subprocess.
NOTHING IS FITTED here, and no function of the fit tool that fits or scores is called.

    python -I -B scripts/describe_pi_hold_traces.py --receiver notes/_pi_runs/receiver_<UTC>.jsonl \
        --stimulus notes/_pi_runs/stimulus_<name>.jsonl [--fit-json notes/_formula/fit_run1_2026-11-07.json] \
        [--out notes/_formula/hold_traces_run1_2026-11-07.json]

LOADERS. The receiver log and the stimulus log are read with `load_data` of scripts/fit_pi_thermal_formula.py, imported by
path and used as it is (read-only); the same readings and phase boundaries as the fit saw. The temperature at an offset is the
reading nearest to phase start + offset within +/- 1.5 s (equally near: the earlier one), else "none". This nearest-reading
rule is re-implemented here (a few lines) so that the pure functions can be tested without the logs.

WRITES. Nothing, except the optional --out file, created with open(path, "x") (an existing file is refused) and never under a
directory called _pi_runs. Inputs are opened for reading only. --fit-json is read only, to print the three fitted levels next
to the highest reading.

EXIT CODES. 0 done; 2 bad input, bad --fit-json or bad --out.
"""
from __future__ import annotations

import argparse
import bisect
import hashlib
import importlib.util
import json
import math
import sys
from pathlib import Path
from typing import Any, Dict, List, NamedTuple, Optional, Sequence

ROOT = Path(__file__).resolve().parents[1]
FIT_TOOL = "scripts/fit_pi_thermal_formula.py"
HOLD_LEVELS = (25, 50, 75, 100)
REPEATS = (1, 2)
HOLD_OFFSETS_S = (0, 10, 20, 30, 45, 60, 75, 90)
REST_OFFSETS_S = (0, 5, 10, 15, 20, 30)
TOLERANCE_MS = 1500                       # inclusive
SLOPE_WINDOW_S = 30
THRESHOLDS_C = ((69.0, "69_0"), (70.0, "70_0"))
MULTIPLE_TOLERANCE_C = 0.01
DISTINCT_PLACES = 6
FIT_KEYS = ("R1", "R2", "both")
STATUS = ("DESCRIPTIVE ONLY. Nothing is fitted here: this script prints what the run-1 traces show. The data was already "
          "analysed in earlier notes; nothing here is a validation.")
T_SS_STATEMENT = "T_ss here is the plateau of the fitted single-timescale model; it is not a measured steady state"


class InputError(Exception):
    """An input file or argument is not acceptable."""


class Reading(NamedTuple):
    t_ms: int
    value: float


# --------------------------------------------------------------------------
# Pure functions (tested on synthetic series)
# --------------------------------------------------------------------------
class Series:
    """Temperature readings in time order. Any objects with t_ms and value attributes are accepted."""

    def __init__(self, readings: Sequence[Any]) -> None:
        self.r = list(readings)
        self.t = [x.t_ms for x in self.r]

    def nearest(self, t_ms: int, tol_ms: int = TOLERANCE_MS) -> Optional[Any]:
        """The reading nearest to t_ms within +/- tol_ms (inclusive); equally near readings: the earlier one."""
        i = bisect.bisect_left(self.t, t_ms)
        candidates = []
        if i < len(self.t):
            candidates.append((self.t[i] - t_ms, i))
        if i > 0:
            candidates.append((t_ms - self.t[i - 1], i - 1))
        if not candidates:
            return None
        distance, index = min(candidates)
        return self.r[index] if distance <= tol_ms else None

    def window(self, start_ms: int, end_ms: int) -> List[Any]:
        """Readings with start_ms <= t < end_ms."""
        return self.r[bisect.bisect_left(self.t, start_ms):bisect.bisect_left(self.t, end_ms)]


def trace(series: Series, start_ms: int, offsets_s: Sequence[int]) -> List[Dict[str, Any]]:
    out = []
    for off in offsets_s:
        r = series.nearest(start_ms + off * 1000)
        out.append({"offset_s": off, "value": None if r is None else r.value,
                    "reading_offset_s": None if r is None else (r.t_ms - start_ms) / 1000.0})
    return out


def last_window_slope(series: Series, end_ms: int, window_s: int = SLOPE_WINDOW_S) -> Dict[str, Any]:
    """Least-squares slope (C/s) and endpoint slope of the readings with end - window <= t < end."""
    rs = series.window(end_ms - window_s * 1000, end_ms)
    out: Dict[str, Any] = {"window_s": window_s, "n": len(rs), "ls_slope_c_per_s": None, "endpoint_slope_c_per_s": None}
    if len(rs) < 2:
        return out
    ts = [(x.t_ms - rs[0].t_ms) / 1000.0 for x in rs]
    vs = [x.value for x in rs]
    mt, mv = math.fsum(ts) / len(ts), math.fsum(vs) / len(vs)
    den = math.fsum((t - mt) ** 2 for t in ts)
    if den > 0:
        out["ls_slope_c_per_s"] = math.fsum((t - mt) * (v - mv) for t, v in zip(ts, vs)) / den
        out["endpoint_slope_c_per_s"] = (vs[-1] - vs[0]) / ts[-1]
    return out


def count_at_or_above(series: Series, threshold: float) -> int:
    return sum(1 for x in series.r if x.value >= threshold)


def phase_of(t_ms: int, phases: Sequence[Any]) -> Optional[Any]:
    """The phase that started last at or before t_ms (the stimulus phases run back to back); None before the first."""
    starts = sorted(phases, key=lambda p: p.start_ms)
    i = bisect.bisect_right([p.start_ms for p in starts], t_ms) - 1
    return None if i < 0 else starts[i]


def maximum_reading(series: Series, phases: Sequence[Any]) -> Dict[str, Any]:
    top = max(x.value for x in series.r)
    first = next(x for x in series.r if x.value == top)
    ph = phase_of(first.t_ms, phases)
    return {"value": top, "time_ms": first.t_ms, "phase": None if ph is None else ph.name,
            "offset_s": None if ph is None else (first.t_ms - ph.start_ms) / 1000.0,
            "n_equal_to_maximum": sum(1 for x in series.r if x.value == top)}


def quantisation(values: Sequence[float]) -> Optional[Dict[str, Any]]:
    """The sensor step: the smallest positive difference between two distinct readings, and the share of the differences
    between ADJACENT distinct values that lie within MULTIPLE_TOLERANCE_C of a whole multiple (at least 1) of that step."""
    distinct = sorted({round(v, DISTINCT_PLACES) for v in values})
    if len(distinct) < 2:
        return None
    diffs = [round(b - a, DISTINCT_PLACES) for a, b in zip(distinct, distinct[1:])]
    step = min(diffs)
    on = 0
    for d in diffs:
        k = round(d / step)
        if k >= 1 and abs(d - k * step) <= MULTIPLE_TOLERANCE_C + 1e-9:
            on += 1
    return {"step": step, "n_distinct": len(distinct), "n_differences": len(diffs), "n_on_multiples": on,
            "fraction_on_multiples": on / len(diffs), "tolerance_c": MULTIPLE_TOLERANCE_C}


# --------------------------------------------------------------------------
# Inputs
# --------------------------------------------------------------------------
def sha256_file(path: Any) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def load_inputs(receiver: Any, stimulus: Any) -> Any:
    """The fit tool's own loader, imported by path and used as it is."""
    spec = importlib.util.spec_from_file_location("fit_pi_thermal_formula_for_traces", ROOT / FIT_TOOL)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    try:
        return module.load_data(receiver, stimulus)
    except (module.InputError, OSError) as exc:
        raise InputError(str(exc))


def read_fit_json(path: Any) -> Dict[str, Any]:
    """The M1 coefficients of the three fits, read from the fit tool's JSON (read-only)."""
    try:
        with open(path, "rb") as fh:
            doc = json.loads(fh.read().decode("utf-8"))
        fits = doc["analysis"]["fits"]
        coeffs = {k: {"a": float(fits[k]["M1"]["a"]), "b": float(fits[k]["M1"]["b"]), "tau": float(fits[k]["M1"]["tau"])} for k in FIT_KEYS}
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise InputError("fit json %s: cannot read the M1 coefficients (%s)" % (Path(path).name, type(exc).__name__))
    return {"name": Path(path).name, "sha256": sha256_file(path), "coefficients": coeffs}


# --------------------------------------------------------------------------
# The description
# --------------------------------------------------------------------------
def _find(phases: Sequence[Any], name: str) -> Any:
    for p in phases:
        if p.name == name:
            return p
    raise InputError("stimulus log: no phase named %s" % name)


def _series_in(series: Series, p: Any) -> List[Dict[str, Any]]:
    return [{"offset_s": (x.t_ms - p.start_ms) / 1000.0, "value": x.value} for x in series.window(p.start_ms, p.end_ms)]


def describe(data: Any, fit: Optional[Mapping_like] = None) -> Dict[str, Any]:
    temp = Series(data.temp)
    phases = list(data.phases)
    holds: Dict[str, Any] = {}
    for rep in REPEATS:
        for level in HOLD_LEVELS:
            name = "cpu%d_r%d" % (level, rep)
            p = _find(phases, name)
            holds[name] = {"level": level, "repeat": rep, "start_ms": p.start_ms, "end_ms": p.end_ms,
                           "trace": trace(temp, p.start_ms, HOLD_OFFSETS_S), "slope_last_30_s": last_window_slope(temp, p.end_ms),
                           "series": _series_in(temp, p)}
    rests: Dict[str, Any] = {}
    for rep in REPEATS:
        name = "rest_cpu100_r%d" % rep
        p = _find(phases, name)
        rests[name] = {"repeat": rep, "start_ms": p.start_ms, "end_ms": p.end_ms, "trace": trace(temp, p.start_ms, REST_OFFSETS_S),
                       "series": _series_in(temp, p)}
    counts: Dict[str, Any] = {"readings": len(temp.r)}
    for thr, label_key in THRESHOLDS_C:
        key = "at_or_above_" + label_key
        counts[key] = count_at_or_above(temp, thr)
        by_phase: Dict[str, int] = {}
        for x in temp.r:
            if x.value >= thr:
                ph = phase_of(x.t_ms, phases)
                label = "before the first phase" if ph is None else ph.name
                by_phase[label] = by_phase.get(label, 0) + 1
        counts[key + "_by_phase"] = by_phase
    top = maximum_reading(temp, phases)
    doc: Dict[str, Any] = {"holds": holds, "rests_after_cpu100": rests, "counts": counts,
                           "quantisation": quantisation([x.value for x in temp.r]), "maximum": top, "fit_json": None}
    if fit is not None:
        levels = {k: fit["coefficients"][k]["a"] + 100.0 * fit["coefficients"][k]["b"] for k in FIT_KEYS}
        doc["fit_json"] = {"name": fit["name"], "sha256": fit["sha256"], "coefficients": fit["coefficients"],
                           "t_ss_at_100pct_cpu": levels,
                           "maximum_minus_t_ss": {k: top["value"] - levels[k] for k in FIT_KEYS},
                           "readings_at_or_above": {k: count_at_or_above(temp, levels[k]) for k in FIT_KEYS},
                           "statement": T_SS_STATEMENT}
    return doc


Mapping_like = Dict[str, Any]


def _v(x: Any, nd: int = 3) -> str:
    return "none" if x is None else ("%.*f" % (nd, x) if isinstance(x, float) else str(x))


def render(doc: Dict[str, Any]) -> str:
    out: List[str] = [STATUS, ""]
    inputs = doc.get("inputs") or {}
    for key in ("receiver", "stimulus", "fit_json"):
        if inputs.get(key):
            out.append("%-9s %s  sha256 %s" % (key, inputs[key]["name"], inputs[key]["sha256"]))
    if doc.get("script"):
        out.append("script    sha256 %s" % doc["script"]["sha256"])
    out.append("")
    out.append("== HOLD TRACES ==  temperature (C) at seconds after the phase start; 'none' = no reading within 1.5 s")
    out.append("  %-10s" % "phase" + "".join("%8s" % ("%ds" % o) for o in HOLD_OFFSETS_S) + "   last-30-s slope C/s: least squares / endpoints (n)")
    for name, h in doc["holds"].items():
        s = h["slope_last_30_s"]
        out.append("  %-10s" % name + "".join("%8s" % _v(t["value"]) for t in h["trace"]) +
                   "   %s / %s (%d)" % (_v(s["ls_slope_c_per_s"], 4), _v(s["endpoint_slope_c_per_s"], 4), s["n"]))
    out.append("")
    out.append("== RESTS AFTER THE 100% HOLDS ==  temperature (C) at seconds after the rest start")
    out.append("  %-16s" % "phase" + "".join("%8s" % ("%ds" % o) for o in REST_OFFSETS_S))
    for name, r in doc["rests_after_cpu100"].items():
        out.append("  %-16s" % name + "".join("%8s" % _v(t["value"]) for t in r["trace"]))
    out.append("")
    c = doc["counts"]
    out.append("== READINGS AT OR ABOVE ==  of %d readings: >= 69.0 C: %d; >= 70.0 C: %d" % (c["readings"], c["at_or_above_69_0"], c["at_or_above_70_0"]))
    out.append("  >= 69.0 C by phase: %s" % c["at_or_above_69_0_by_phase"])
    out.append("  >= 70.0 C by phase: %s" % c["at_or_above_70_0_by_phase"])
    out.append("")
    q = doc["quantisation"]
    out.append("== QUANTISATION ==")
    if q is None:
        out.append("  fewer than two distinct readings")
    else:
        out.append("  step (smallest positive difference between two distinct readings) %.3f C; %d distinct values; %d of %d differences between adjacent distinct values are within %.2f C of a whole multiple of the step (fraction %.3f)" % (
            q["step"], q["n_distinct"], q["n_on_multiples"], q["n_differences"], q["tolerance_c"], q["fraction_on_multiples"]))
    out.append("")
    m = doc["maximum"]
    out.append("== HIGHEST READING ==  %.3f C at %d ms, in phase %s at %s s into it (%d reading(s) equal to it)" % (
        m["value"], m["time_ms"], m["phase"], _v(m["offset_s"]), m["n_equal_to_maximum"]))
    out.append("")
    fj = doc.get("fit_json")
    if fj:
        out.append("== FITTED LEVEL AGAINST THE HIGHEST READING ==  (M1, a + 100 * b, from %s)" % fj["name"])
        for k in FIT_KEYS:
            out.append("  fit on %-5s T_ss(100%% CPU) %.3f C; maximum reading %.3f C is %.3f C above it; %d readings are at or above it" % (
                k, fj["t_ss_at_100pct_cpu"][k], m["value"], fj["maximum_minus_t_ss"][k], fj["readings_at_or_above"][k]))
        out.append(T_SS_STATEMENT)
    return "\n".join(out)


# --------------------------------------------------------------------------
# Command line
# --------------------------------------------------------------------------
def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Read-only description of the Pi run-1 hold and rest traces (nothing is fitted).")
    p.add_argument("--receiver", required=True)
    p.add_argument("--stimulus", required=True)
    p.add_argument("--fit-json", help="the fit tool's JSON, read only, to print the fitted levels next to the highest reading")
    p.add_argument("--out", help="JSON file to create (an existing file is refused; never under _pi_runs)")
    return p


def _check_out(raw: Optional[str]) -> Optional[Path]:
    if raw is None:
        return None
    path = Path(raw)
    if "_pi_runs" in path.parts or "_pi_runs" in path.resolve().parts:
        raise InputError("--out: refusing to write under a directory called _pi_runs")
    if path.exists():
        raise InputError("--out: %s exists; an existing file is never overwritten" % path.name)
    if not path.resolve().parent.is_dir():
        raise InputError("--out: the folder of %s does not exist" % path.name)
    return path


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        out_path = _check_out(args.out)
        data = load_inputs(args.receiver, args.stimulus)
        fit = read_fit_json(args.fit_json) if args.fit_json else None
        inputs = {"receiver": {"name": Path(args.receiver).name, "sha256": sha256_file(args.receiver)},
                  "stimulus": {"name": Path(args.stimulus).name, "sha256": sha256_file(args.stimulus)},
                  "fit_json": None if fit is None else {"name": fit["name"], "sha256": fit["sha256"]}}
    except (InputError, OSError) as exc:
        print("input error: %s" % exc)
        return 2
    doc = describe(data, fit)
    doc = dict({"status": STATUS, "inputs": inputs, "script": {"file": Path(__file__).name, "sha256": sha256_file(__file__)}}, **doc)
    if out_path is not None:
        text = json.dumps(doc, indent=2, allow_nan=False)
        try:
            with open(out_path, "x", encoding="utf-8") as fh:
                fh.write(text)
        except FileExistsError:
            print("input error: --out: %s exists; an existing file is never overwritten" % out_path.name)
            return 2
    print(render(doc))
    return 0


if __name__ == "__main__":
    sys.exit(main())
