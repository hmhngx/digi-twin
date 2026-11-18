#!/usr/bin/env python3
"""
QUERY THE PI TWIN. "If these applications ran on the Pi now, would the temperature stay below this limit for this long, and
would the memory fit?" Standard library only. No network, no subprocess, no Pi, no Ditto. It reads recorded files read-only and
prints a verdict that says how far to trust itself.

    python -I -B scripts/query_pi_twin.py --model v0|v1 --app ffmpeg [--app xz ...] [--limit 75] [--horizon 300] \
        (--receiver-log notes/_pi_runs/receiver_<UTC>.jsonl | --state-temp T --state-cpu C --state-mem M [--state-age-s S]) \
        [--answer-log answers.jsonl]
    python -I -B scripts/query_pi_twin.py ... --app-cpu-pp 40 --app-mem-pp 6      (a hypothetical application, no name)

Applications are named by their stored profile (notes/PI_APPS_PROFILES_2026-11-09.json) or by an alias: ffmpeg (A1), xz (A2),
memory holder (A3), hash loop (A4), 4-core busy loop (burn4). Several --app options, or names joined with "+", are a SUM of
profiles (additivity is an assumption). A name with no stored profile gets NO PROFILE: no verdict, no number, never a guess.

STATUS: EXPLORATORY. NOT VALIDATED. Model v0 is frozen and was fitted on one run; model v1 is the candidate C1, fitted on two
sessions, not well identified, with no memory effect. Neither is validated. The tool never says the Pi will or will not
overheat; it says what the model predicts and when it cannot tell. No power is measured on a Pi 3 B+; every number here is
CPU %, memory % or temperature.

STATE. Either the newest complete sample of a receiver log (the reader of scripts/ask_pi_twin.py, imported read-only after its
sha256 is checked), or three numbers given on the command line. "cpu" and "memory" are the load that is already there; the
profiles are added on top of it, and the load is ASSUMED constant for the whole horizon. A state older than the stale limit
(default 9 s, twin/config.py FAILURE_TOLERANCE_SEC) gets no verdict.

PREDICTION (both models, one time constant, memory not an input):
    cpu_future = clamp(cpu + sum(cpu_pp), 0, 100), mem_future = mem + sum(mem_pp)
    T(t) = T_ss + (T_now - T_ss) * exp(-t / tau),  T_ss = a + b * cpu_future;  predicted maximum = max(T_now, T(horizon)).

VERDICTS (the strings and the rules of scripts/ask_pi_twin.py; the ranges come from the coverage file, one per model):
  MEMORY, its own line: FITS IN MEMORY if mem_future <= 100 - reserve / total * 100, else MAY NOT FIT IN MEMORY.
  TEMPERATURE: (a) predicted maximum >= limit: OVERHEATING PREDICTED; (b) the state or the predicted maximum above the highest
  temperature in the model's data, or (c) cpu_future >= 75 and the horizon longer than the model's longest hold at that load:
  CANNOT TELL with the reasons; (d) otherwise NO OVERHEATING PREDICTED (inside the range of the data).

WRITES. Only the optional --answer-log, opened in append mode, one JSON object per line. Everything else is opened for reading.
EXIT CODES. 0 an answer was printed (also NO PROFILE, stale, no sample); 2 bad input or arguments; 3 a pinned file is not the
pinned one (the model file, or scripts/ask_pi_twin.py).
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import math
import sys
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, NamedTuple, Optional, Sequence, Tuple

ROOT = Path(__file__).resolve().parents[1]

MODEL_FILES = {"v0": "notes/PI_MODEL_V0_FROZEN_2026-11-08.json", "v1": "notes/PI_MODEL_V1_CANDIDATE_2026-11-14.json"}
PINNED_SHA256_LF = {"v0": "d0e9890dd93e8a3d2a839e17349589bbef30bcc663d4d2534639e54578f200ce",
                    "v1": "fbda9d6900f70b35b11ab4720ae02eaf6f55b13ce82ada4f9dda27a161cfd7bd"}
ASK_TOOL_SHA256_LF = "fa08ffd48e480c8e9d522121811a65baa154a049ee83a2e48d7a0420f03bf145"
ASK_TOOL = "scripts/ask_pi_twin.py"
DEFAULT_PROFILES = "notes/PI_APPS_PROFILES_2026-11-09.json"
DEFAULT_COVERAGE = "notes/PI_QUERY_COVERAGE_2026-11-17.json"
DEFAULT_HORIZON_S = 300.0
DEFAULT_LIMIT_C = 75.0
TRAJECTORY_POINTS_S = (0, 30, 60, 120, 240, 300)
PROTECTED_DIRS = ("_pi_runs", "_formula")

# The strings of scripts/ask_pi_twin.py (lines 75-81), plus the one added by this tool.
V_FITS = "FITS IN MEMORY"
V_NOFIT = "MAY NOT FIT IN MEMORY (would leave less than 200 MiB)"
V_HOT = "OVERHEATING PREDICTED"
V_CANNOT = "CANNOT TELL"
V_OK = "NO OVERHEATING PREDICTED (inside the range of the data)"
V_NO_PROFILE = "NO PROFILE"
R_RANGE = "outside the range of the data"
R_HOLD = "longer than any hold seen at this load"

STATUS_LINE = "EXPLORATORY. NOT VALIDATED."
MODEL_STATUS = {
    "v0": ("Model v0: FROZEN 2026-11-08, fitted on ONE run (30 Oct) that had already been analysed, NOT VALIDATED. Exploratory; one Pi, "
           "one room, one run. Memory is not in the temperature formula."),
    "v1": ("Model v1 candidate C1: fitted on run 1 and the Monday 2026-11-09 session, so in-sample on both; the plateau at 100 % CPU is "
           "not well identified; memory effect not identified; NOT VALIDATED. Exploratory; one Pi, one room."),
}

# Names of the applications, normalised (lower case, "-" and "_" as a space, one space). Sources: notes/PI_APPS_CHOSEN_2026-11-09.md
# (what each label is) and pi/proc_trials_apps_2026-11-10.json (the process names of the memory holder and the hash loop).
ALIASES = {
    "A1": ("a1", "ffmpeg"),
    "A2": ("a2", "xz"),
    "A3": ("a3", "memory holder", "memholder", "dtw memhold"),
    "A4": ("a4", "hash loop", "hashloop", "dtw hashloop"),
    "burn4": ("burn4", "4 core busy loop", "four core busy loop", "4core busy loop"),
}


class InputError(Exception):
    """An input file or argument is not acceptable (the message names a file by its base name only)."""


class PinError(Exception):
    """A pinned file is not the pinned one."""


class Model(NamedTuple):
    key: str
    a: float
    b: float
    tau: float
    label: str

    @property
    def level_100(self) -> float:
        """The model's highest steady level: a + b * 100 (future CPU is capped at 100)."""
        return self.a + self.b * 100.0


class RangeInfo(NamedTuple):
    max_temp_c: float
    longest_hold_s: float


class Coverage(NamedTuple):
    ranges: Dict[str, RangeInfo]
    total_mib: float
    reserve_mib: float
    stale_after_s: float
    high_cpu_pct: float
    sensor_step_c: float
    name: str


class Load(NamedTuple):
    labels: List[str]
    unknown: List[str]
    cpu_pp: Optional[float]
    mem_pp: Optional[float]
    text: str


class State(NamedTuple):
    temp_c: float
    cpu_pct: Optional[float]
    mem_pct: Optional[float]
    age_s: Optional[float]


class Question(NamedTuple):
    horizon_s: float
    limit_c: float


def _is_num(x: Any) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _reject_constant(name: str) -> Any:
    raise ValueError("non-finite constant %s" % name)


def sha256_lf(path: Any) -> str:
    """SHA-256 of the file with CRLF replaced by LF (the git blob), so a checkout with either line ending has the same hash."""
    with open(path, "rb") as handle:
        data = handle.read()
    return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()


def _read_json(path: Any, label: str) -> Any:
    try:
        with open(path, "rb") as handle:
            return json.loads(handle.read().decode("utf-8"), parse_constant=_reject_constant)
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        raise InputError("%s %s: cannot be read as JSON (%s)" % (label, Path(path).name, type(exc).__name__))


# --------------------------------------------------------------------------
# Names and profiles
# --------------------------------------------------------------------------
def normalise_name(text: str) -> str:
    return " ".join(text.lower().replace("-", " ").replace("_", " ").split())


def _alias_map(labels: Sequence[str]) -> Dict[str, str]:
    table: Dict[str, str] = {}
    for label in labels:
        table[normalise_name(label)] = label
    for label, names in ALIASES.items():
        for name in names:
            table[name] = label
    return table


def resolve_names(raw_names: Sequence[str], profiles: Mapping[str, Any]) -> Tuple[List[str], List[str]]:
    """(labels in order, unknown names). Names may be joined with "+". An application twice is refused (a copy is not a sum)."""
    table = _alias_map(list(profiles))
    labels: List[str] = []
    unknown: List[str] = []
    for raw in raw_names:
        for part in raw.split("+"):
            text = part.strip()
            if not text:
                raise InputError("an empty application name in %r" % raw)
            label = table.get(normalise_name(text))
            if label is None or label not in profiles:
                unknown.append(text)
                continue
            if label in labels:
                raise InputError("application %s named twice: a sum of two copies is not a profile" % label)
            labels.append(label)
    return labels, unknown


def load_profiles(path: Any) -> Dict[str, Tuple[float, float]]:
    obj = _read_json(path, "profiles file")
    name = Path(path).name
    if not isinstance(obj, dict):
        raise InputError("profiles file %s: not a JSON object {app: {...}}" % name)
    out: Dict[str, Tuple[float, float]] = {}
    for label, entry in obj.items():
        if not isinstance(entry, dict) or not _is_num(entry.get("cpu_pp")) or not _is_num(entry.get("mem_pp")):
            raise InputError("profiles file %s: app %r needs finite numbers cpu_pp and mem_pp" % (name, label))
        out[label] = (float(entry["cpu_pp"]), float(entry["mem_pp"]))
    return out


def build_load(raw_names: Sequence[str], profiles: Mapping[str, Tuple[float, float]], extra_cpu_pp: Optional[float] = None,
               extra_mem_pp: Optional[float] = None) -> Load:
    if (extra_cpu_pp is None) != (extra_mem_pp is None):
        raise InputError("--app-cpu-pp and --app-mem-pp go together")
    if not raw_names and extra_cpu_pp is None:
        raise InputError("say which application: --app NAME, or --app-cpu-pp with --app-mem-pp")
    labels, unknown = resolve_names(raw_names, profiles)
    if unknown:
        return Load(labels, unknown, None, None, "+".join(labels + unknown))
    cpu = sum(profiles[label][0] for label in labels)
    mem = sum(profiles[label][1] for label in labels)
    text = "+".join(labels)
    if extra_cpu_pp is not None:
        cpu += extra_cpu_pp
        mem += extra_mem_pp
        extra = "a hypothetical application (%+g cpu points, %+g memory points)" % (extra_cpu_pp, extra_mem_pp)
        text = extra if not labels else "%s plus %s" % (text, extra)
    return Load(labels, [], float(cpu), float(mem), text)


# --------------------------------------------------------------------------
# Models and coverage
# --------------------------------------------------------------------------
def load_model(key: str, path: Any, expected_sha256_lf: str) -> Model:
    if key not in MODEL_FILES:
        raise InputError("unknown model %r" % key)
    name = Path(path).name
    if sha256_lf(path) != expected_sha256_lf:
        raise PinError("the model file %s is not the pinned one" % name)
    obj = _read_json(path, "model")
    if not isinstance(obj, dict):
        raise InputError("model %s: not a JSON object" % name)
    if key == "v0":
        if obj.get("model_id") != "v0" or obj.get("frozen") is not True:
            raise InputError("model %s: not the frozen model v0" % name)
        a, b, tau = obj.get("a"), obj.get("b"), obj.get("tau_s")
        if obj.get("d", 0.0) != 0.0:
            raise InputError("model %s: v0 has no memory term (d must be 0)" % name)
        label = "frozen model v0"
    else:
        sel = obj.get("selection")
        c1 = (obj.get("fits") or {}).get("C1") if isinstance(obj.get("fits"), dict) else None
        if not isinstance(sel, dict) or sel.get("winner") != "C1" or sel.get("adopted") is not True:
            raise InputError("model %s: C1 is not the adopted v1 candidate" % name)
        if not isinstance(c1, dict) or c1.get("usable") is not True or not isinstance(c1.get("params"), dict):
            raise InputError("model %s: fits.C1 is missing or not usable" % name)
        a, b, tau = c1["params"].get("a"), c1["params"].get("b"), c1["params"].get("tau")
        label = "v1 candidate C1"
    for what, value in (("a", a), ("b", b), ("tau", tau)):
        if not _is_num(value):
            raise InputError("model %s: %s is missing or not a finite number" % (name, what))
    if tau <= 0:
        raise InputError("model %s: tau must be positive" % name)
    return Model(key, float(a), float(b), float(tau), label)


def _entry_value(obj: Any, path: Sequence[str], name: str, minimum: float, strict: bool) -> float:
    cur = obj
    for part in path:
        if not isinstance(cur, dict) or part not in cur:
            raise InputError("coverage file %s: %s is missing" % (name, ".".join(path)))
        cur = cur[part]
    value = cur.get("value") if isinstance(cur, dict) else None
    if not _is_num(value) or (value <= minimum if strict else value < minimum):
        raise InputError("coverage file %s: %s.value must be a finite number %s %g" % (name, ".".join(path), ">" if strict else ">=", minimum))
    return float(value)


def load_coverage(path: Any) -> Coverage:
    obj = _read_json(path, "coverage file")
    name = Path(path).name
    if not isinstance(obj, dict):
        raise InputError("coverage file %s: not a JSON object" % name)
    ranges: Dict[str, RangeInfo] = {}
    for key in ("v0", "v1"):
        ranges[key] = RangeInfo(_entry_value(obj, ("models", key, "max_observed_temperature_c"), name, -273.15, True),
                                _entry_value(obj, ("models", key, "longest_hold_ge_75pct_cpu_s"), name, 0.0, False))
    return Coverage(ranges, _entry_value(obj, ("total_ram_mib",), name, 0.0, True), _entry_value(obj, ("memory_reserve_mib",), name, 0.0, False),
                    _entry_value(obj, ("stale_after_s",), name, 0.0, True), _entry_value(obj, ("high_cpu_pct",), name, 0.0, True),
                    _entry_value(obj, ("sensor_step_c",), name, 0.0, True), name)


# --------------------------------------------------------------------------
# The prediction and the verdicts
# --------------------------------------------------------------------------
def predict_temperature(model: Model, t_now_c: float, cpu_future_pct: float, t_s: float) -> float:
    t_ss = model.a + model.b * cpu_future_pct
    return t_ss + (t_now_c - t_ss) * math.exp(-t_s / model.tau)


def trajectory_times(horizon_s: float) -> List[float]:
    times = [float(t) for t in TRAJECTORY_POINTS_S if t < horizon_s]
    times.append(float(horizon_s))
    return times


def memory_limit_pct(total_mib: float, reserve_mib: float) -> float:
    return 100.0 - (reserve_mib / total_mib) * 100.0


def memory_verdict(mem_future_pct: float, total_mib: float, reserve_mib: float) -> str:
    return V_FITS if mem_future_pct <= memory_limit_pct(total_mib, reserve_mib) else V_NOFIT


def temperature_verdict(t_now_c: float, pred_max_c: float, cpu_future_pct: float, horizon_s: float, limit_c: float, rng: RangeInfo,
                        high_cpu_pct: float) -> Tuple[str, List[str]]:
    if pred_max_c >= limit_c:
        return V_HOT, []
    reasons: List[str] = []
    if t_now_c > rng.max_temp_c or pred_max_c > rng.max_temp_c:
        reasons.append(R_RANGE)
    if cpu_future_pct >= high_cpu_pct and horizon_s > rng.longest_hold_s:
        reasons.append(R_HOLD)
    if reasons:
        return V_CANNOT, reasons
    return V_OK, []


def compute_answer(load: Load, state: Optional[State], model: Model, coverage: Coverage, question: Question,
                   now_ms: Optional[int] = None, stale_after_s: Optional[float] = None, total_mib: Optional[float] = None) -> Dict[str, Any]:
    stale_limit = coverage.stale_after_s if stale_after_s is None else stale_after_s
    total = coverage.total_mib if total_mib is None else total_mib
    rng = coverage.ranges[model.key]
    ans: Dict[str, Any] = {
        "status_line": STATUS_LINE, "answered_at_ms": now_ms, "model_id": model.key, "model_label": model.label,
        "question": {"apps": list(load.labels), "unknown": list(load.unknown), "text": load.text, "cpu_pp": load.cpu_pp, "mem_pp": load.mem_pp,
                     "horizon_s": question.horizon_s, "limit_c": question.limit_c, "total_mib": total, "stale_after_s": stale_limit},
        "coverage": {"max_observed_temperature_c": rng.max_temp_c, "longest_hold_ge_75pct_s": rng.longest_hold_s, "source": coverage.name},
        "state": None, "age_s": None, "status": None, "verdict": None, "prediction": None, "memory_verdict": None,
        "temperature_verdict": None, "reasons": [], "notes": []}
    if load.unknown:
        ans["status"] = "no_profile"
        ans["verdict"] = V_NO_PROFILE
        return ans
    if state is None:
        ans["status"] = "no_sample"
        return ans
    ans["state"] = {"temperature_c": state.temp_c, "cpu_utilization": state.cpu_pct, "memory_utilization": state.mem_pct}
    ans["age_s"] = state.age_s
    if state.age_s is not None and state.age_s < 0:
        ans["status"] = "future"
        return ans
    if state.age_s is not None and state.age_s > stale_limit:
        ans["status"] = "stale"
        return ans
    if state.cpu_pct is None or state.mem_pct is None:
        ans["status"] = "incomplete"
        return ans
    cpu_future = max(0.0, min(100.0, state.cpu_pct + load.cpu_pp))
    mem_future = state.mem_pct + load.mem_pp
    traj = [(t, predict_temperature(model, state.temp_c, cpu_future, t)) for t in trajectory_times(question.horizon_s)]
    pred_end = traj[-1][1]
    pred_max = max(state.temp_c, pred_end)
    verdict, reasons = temperature_verdict(state.temp_c, pred_max, cpu_future, question.horizon_s, question.limit_c, rng, coverage.high_cpu_pct)
    notes: List[str] = []
    if state.temp_c < question.limit_c and model.level_100 < question.limit_c:
        notes.append("At this limit the model cannot predict overheating: its highest level (100 %% CPU) is %.2f C, below the limit of %g C." %
                     (model.level_100, question.limit_c))
    ans.update(status="ok", temperature_verdict=verdict, reasons=reasons, notes=notes,
               memory_verdict=memory_verdict(mem_future, total, coverage.reserve_mib),
               prediction={"cpu_future_pct": cpu_future, "mem_future_pct": mem_future, "trajectory": [[t, v] for t, v in traj],
                           "predicted_max_c": pred_max, "predicted_end_c": pred_end, "t_ss_c": model.a + model.b * cpu_future,
                           "level_100_c": model.level_100, "memory_limit_pct": memory_limit_pct(total, coverage.reserve_mib)})
    return ans


# --------------------------------------------------------------------------
# Text
# --------------------------------------------------------------------------
def render_answer(ans: Mapping[str, Any]) -> str:
    q = ans["question"]
    key = ans["model_id"]
    lines: List[str] = ["=== QUERY THE PI TWIN ===", ans["status_line"], MODEL_STATUS.get(key, ans["model_label"])]
    status = ans["status"]
    if status == "no_profile":
        lines.append("%s: no stored profile for: %s. No verdict and no number are given (a profile exists only for applications that were measured)."
                     % (V_NO_PROFILE, ", ".join(q["unknown"])))
        return "\n".join(lines)
    lines.append("Question: run %s on top of the current load for %g s; temperature limit %g C (model %s)." %
                 (q["text"], q["horizon_s"], q["limit_c"], key))
    lines.append("The future load is ASSUMED constant for the whole horizon (the applications add %+g cpu points and %+g memory points to what "
                 "is running now); a real load will not stay constant." % (q["cpu_pp"], q["mem_pp"]))
    s = ans["state"]
    if s is None:
        lines.append("Inputs: none (no state was given or found).")
    else:
        age = "age %.1f s; limit %g s" % (ans["age_s"], q["stale_after_s"]) if ans["age_s"] is not None else "age not given"
        lines.append("Inputs (%s): temperature %.3f C, cpu_utilization %s, memory_utilization %s." % (
            age, s["temperature_c"], "missing" if s["cpu_utilization"] is None else "%.2f %%" % s["cpu_utilization"],
            "missing" if s["memory_utilization"] is None else "%.2f %%" % s["memory_utilization"]))
    if status == "no_sample":
        lines.append("NO USABLE STATE: no verdict")
    elif status == "future":
        lines.append("STATE TIMESTAMP IS IN THE FUTURE (age %.1f s): no verdict" % ans["age_s"])
    elif status == "stale":
        lines.append("STATE IS STALE (age %.1f s): no verdict" % ans["age_s"])
    elif status == "incomplete":
        lines.append("STATE IS INCOMPLETE (no cpu_utilization or no memory_utilization): no verdict")
    else:
        p = ans["prediction"]
        lines.append("Future load assumed: cpu %.2f %% (capped to 0-100), memory %.2f %%." % (p["cpu_future_pct"], p["mem_future_pct"]))
        lines.append("Predicted temperature: " + "; ".join("%gs %.2f C" % (t, v) for t, v in p["trajectory"]))
        lines.append("Predicted maximum over the horizon: %.2f C (the model's level at this load %.2f C)." % (p["predicted_max_c"], p["t_ss_c"]))
        lines.append("MEMORY: %s (%.2f %% used after the applications; the limit is %.2f %% so that at least %g MiB of %g MiB stay free). Memory is "
                     "NOT used in the temperature formula." % (ans["memory_verdict"], p["mem_future_pct"], p["memory_limit_pct"],
                                                              q["total_mib"] * (100.0 - p["memory_limit_pct"]) / 100.0, q["total_mib"]))
        tail = "" if not ans["reasons"] else ", reason: " + "; ".join(ans["reasons"])
        lines.append("TEMPERATURE: %s%s" % (ans["temperature_verdict"], tail))
        for note in ans["notes"]:
            lines.append("NOTE: " + note)
        c = ans["coverage"]
        lines.append("Range of the data of this model: highest temperature seen %g C; longest hold at >= 75 %% CPU %g s." %
                     (c["max_observed_temperature_c"], c["longest_hold_ge_75pct_s"]))
    return "\n".join(lines)


# --------------------------------------------------------------------------
# The answer log
# --------------------------------------------------------------------------
def check_answer_log(raw: Optional[str], others: Sequence[Optional[str]]) -> Optional[Path]:
    if raw is None:
        return None
    path = Path(raw)
    resolved = path.resolve()
    for part in PROTECTED_DIRS:
        if part in path.parts or part in resolved.parts:
            raise InputError("--answer-log: refusing to write under a directory called %s" % part)
    if not resolved.parent.is_dir():
        raise InputError("--answer-log: the folder of %s does not exist" % path.name)
    for other in others:
        if other is not None and Path(other).resolve() == resolved:
            raise InputError("--answer-log: %s is also an input" % path.name)
    return path


def append_answer(path: Path, ans: Mapping[str, Any]) -> None:
    line = json.dumps(ans, separators=(",", ":"), allow_nan=False) + "\n"
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(line)
        handle.flush()


# --------------------------------------------------------------------------
# The command line
# --------------------------------------------------------------------------
def _positive(text: str) -> float:
    try:
        value = float(text)
    except ValueError:
        raise argparse.ArgumentTypeError("not a number: %r" % text)
    if not math.isfinite(value) or not value > 0:
        raise argparse.ArgumentTypeError("must be a number greater than 0")
    return value


def _finite(text: str) -> float:
    try:
        value = float(text)
    except ValueError:
        raise argparse.ArgumentTypeError("not a number: %r" % text)
    if not math.isfinite(value):
        raise argparse.ArgumentTypeError("must be finite")
    return value


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Query the Pi twin: would these applications keep the Pi below a temperature limit (read-only, offline)?")
    p.add_argument("--model", choices=sorted(MODEL_FILES), default="v0", help="v0 (frozen) or v1 (candidate C1); default v0")
    p.add_argument("--model-file", help="the model JSON (default: the committed file of the model; its sha256 is checked either way)")
    p.add_argument("--profiles", help="profiles JSON (default %s)" % DEFAULT_PROFILES)
    p.add_argument("--coverage", help="coverage JSON (default %s)" % DEFAULT_COVERAGE)
    p.add_argument("--app", action="append", default=[], help="an application name or alias; repeat or join with + for a sum")
    p.add_argument("--app-cpu-pp", type=_finite, help="a hypothetical application: cpu points added (use with --app-mem-pp)")
    p.add_argument("--app-mem-pp", type=_finite, help="a hypothetical application: memory points added (use with --app-cpu-pp)")
    p.add_argument("--limit", type=_finite, default=DEFAULT_LIMIT_C, help="temperature limit in C (default 75.0)")
    p.add_argument("--horizon", type=_positive, default=DEFAULT_HORIZON_S, help="seconds the load is assumed to stay (default 300)")
    p.add_argument("--receiver-log", help="the receiver JSONL; the newest sample is the state (opened read-only)")
    p.add_argument("--state-temp", type=_finite, help="state given by hand: temperature in C")
    p.add_argument("--state-cpu", type=_finite, help="state given by hand: cpu_utilization %%")
    p.add_argument("--state-mem", type=_finite, help="state given by hand: memory_utilization %%")
    p.add_argument("--state-age-s", type=_finite, help="age of the state given by hand, in seconds (default: not checked)")
    p.add_argument("--stale-after", type=_positive, help="seconds after which the state is stale (default: the coverage file's)")
    p.add_argument("--total-mib", type=_positive, help="the Pi's total RAM in MiB (default: the coverage file's)")
    p.add_argument("--answer-log", help="append one JSON line per answer to this file (append only)")
    return p


_ASK_MODULE: Any = None


def _ask_module() -> Any:
    global _ASK_MODULE
    if _ASK_MODULE is None:
        spec = importlib.util.spec_from_file_location("ask_pi_twin_for_query", ROOT / ASK_TOOL)
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        _ASK_MODULE = module
    return _ASK_MODULE


def main(argv: Optional[Sequence[str]] = None, *, now_ms: Optional[Callable[[], int]] = None,
         pins: Optional[Mapping[str, str]] = None) -> int:
    args = build_parser().parse_args(argv)
    clock = now_ms or (lambda: time.time_ns() // 1_000_000)
    pin = dict(PINNED_SHA256_LF, ask_tool=ASK_TOOL_SHA256_LF)
    if pins:
        pin.update(pins)
    by_hand = [args.state_temp, args.state_cpu, args.state_mem]
    try:
        if any(v is not None for v in by_hand) and not all(v is not None for v in by_hand):
            raise InputError("--state-temp, --state-cpu and --state-mem go together")
        if args.state_age_s is not None and args.state_temp is None:
            raise InputError("--state-age-s needs --state-temp, --state-cpu and --state-mem")
        if (args.receiver_log is None) == (args.state_temp is None):
            raise InputError("give the state either with --receiver-log or with --state-temp, --state-cpu and --state-mem, not both and not neither")
        model_path = Path(args.model_file) if args.model_file else ROOT / MODEL_FILES[args.model]
        answer_log = check_answer_log(args.answer_log, [args.receiver_log, args.model_file, args.profiles, args.coverage])
    except InputError as exc:
        print("input error: %s" % exc)
        return 2
    try:
        if sha256_lf(ROOT / ASK_TOOL) != pin["ask_tool"]:
            print("STOP: scripts/ask_pi_twin.py is not the pinned one; the tool reads receiver logs through it")
            return 3
    except OSError as exc:
        print("input error: scripts/ask_pi_twin.py cannot be read (%s)" % type(exc).__name__)
        return 2
    try:
        model = load_model(args.model, model_path, pin[args.model])
        coverage = load_coverage(Path(args.coverage) if args.coverage else ROOT / DEFAULT_COVERAGE)
        profiles = load_profiles(Path(args.profiles) if args.profiles else ROOT / DEFAULT_PROFILES)
        load = build_load(args.app, profiles, args.app_cpu_pp, args.app_mem_pp)
    except PinError as exc:
        print("STOP: %s" % exc)
        return 3
    except InputError as exc:
        print("input error: %s" % exc)
        return 2
    now = clock()
    state: Optional[State] = None
    if not load.unknown:
        if args.state_temp is not None:
            state = State(args.state_temp, args.state_cpu, args.state_mem, args.state_age_s)
        else:
            try:
                ask = _ask_module()
                sample, _info = ask.newest_sample(args.receiver_log)
            except Exception as exc:
                if type(exc).__name__ != "InputError":
                    raise
                print("input error: %s" % exc)
                return 2
            if sample is not None:
                state = State(sample.temp_c, sample.cpu_pct, sample.mem_pct, (now - sample.received_at_ms) / 1000.0)
    ans = compute_answer(load, state, model, coverage, Question(args.horizon, args.limit), now_ms=now, stale_after_s=args.stale_after,
                         total_mib=args.total_mib)
    print(render_answer(ans))
    if answer_log is not None:
        append_answer(answer_log, ans)
    return 0


if __name__ == "__main__":
    sys.exit(main())
