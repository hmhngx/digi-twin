#!/usr/bin/env python3
"""
ASK THE PI. A question tool for the Pi digital twin: "what happens to the temperature and the memory if this program runs
on the Pi now?" Standard library only. No network, no subprocess, no Pi, no Ditto, no Grafana. It reads the receiver's
live log read-only, uses the frozen model v0, and prints a verdict that says how far to trust itself.

    python -I -B scripts/ask_pi_twin.py --model notes/PI_MODEL_V0_FROZEN_2026-11-08.json \
        --receiver-log notes/_pi_runs/receiver_<UTC>.jsonl --total-mib 905 \
        --profiles profiles.json --app A1 [--horizon 300] [--threshold 75] [--watch 3] [--answer-log answers.jsonl]
    python -I -B scripts/ask_pi_twin.py ... --app-cpu-pp 40 --app-mem-pp 6      (a hypothetical app, no profiles file)

The professor's question: "Will running Grafana on the Pi now result in overheating? The Pi should be able to use the
current data on the cpu load, memory, current temp, etc. together with the prediction model to answer such a question."

STATUS: EXPLORATORY. Model v0 is frozen, was fitted on ONE run (30 Oct) that had already been analysed, and is NOT
VALIDATED. This tool never says the Pi will or will not overheat; it says what v0 predicts and when it cannot tell.

STATE. The newest complete `sample` record of the receiver log that has a temperature (the log is opened read-only and only
its tail is read; a half-written last line is skipped). Temperature, cpu_utilization and memory_utilization come from that one
record. The age of the state is now minus its received_at_ms; both are on the laptop clock (the receiver stamps
received_at_ms on the laptop). Older than --stale-after seconds (default 9, the repo's FAILURE_TOLERANCE_SEC default,
twin/config.py:25, which twin/pi_staleness.py uses): "STATE IS STALE (age N s): no verdict", no verdict of any kind.
That constant is copied here, not imported: twin/config.py loads the .env file and twin/ditto_client.py imports requests.

PREDICTION. v0 with the load held constant for the whole horizon:
    cpu_future = min(100, cpu_now + app_cpu_pp)   (also floored at 0), mem_future = mem_now + app_mem_pp
    T(t) = T_ss + (T_now - T_ss) * exp(-t / tau),  T_ss = a + b * cpu_future      (freeze note section 1; no memory term)
printed at 0/30/60/120/240/300 s (those within the horizon, and the horizon itself) with the maximum over the horizon.

VERDICTS (pre-registered, fixed before this tool was run on any state):
  MEMORY (its own line, never mixed into the temperature): "FITS IN MEMORY" if mem_future <= 100 - (200 MiB / total_mib) * 100,
    else "MAY NOT FIT IN MEMORY (would leave less than 200 MiB)". Memory is NOT used in the temperature formula.
  TEMPERATURE, in this order:
    (a) predicted maximum >= threshold                                    -> "OVERHEATING PREDICTED"
    (b) current temperature or predicted maximum > the highest temperature in the data (coverage file) -> "CANNOT TELL",
        reason "outside the range of the data"
    (c) cpu_future >= 75 and horizon > the longest hold at >= 75 % CPU in the data (coverage file)   -> "CANNOT TELL",
        reason "longer than any hold seen at this load"
    (d) otherwise                                                         -> "NO OVERHEATING PREDICTED (inside the range of the data)"

WRITES. Only the optional --answer-log, opened in append mode, one JSON object per line, earlier lines never touched. The
receiver log, the model, the coverage file and the profiles are opened for reading only (a test checks the modes).

EXIT CODES. 0 an answer was printed (also "stale" and "no usable sample"); 2 bad input or arguments; 3 the model JSON is not
the frozen one.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, NamedTuple, Optional, Sequence, Tuple

ROOT = Path(__file__).resolve().parents[1]

MODEL_ID = "v0"
FROZEN_MODEL_SHA256 = "d0e9890dd93e8a3d2a839e17349589bbef30bcc663d4d2534639e54578f200ce"   # same constant as score_pi_apps_session.py
DEFAULT_COVERAGE = "notes/PI_ASK_COVERAGE_2026-11-08.json"
DEFAULT_HORIZON_S = 300.0
DEFAULT_THRESHOLD_C = 75.0
DEFAULT_STALE_AFTER_S = 9.0             # twin/config.py:25 FAILURE_TOLERANCE_SEC default "9"; used by twin/pi_staleness.py:79
MEM_RESERVE_MIB = 200.0                 # the runner's memory reserve (pi/run_apps.py DEFAULT_RESERVE_MIB)
HIGH_CPU_PCT = 75.0                     # rule (c)
TRAJECTORY_POINTS_S = (0, 30, 60, 120, 240, 300)
SENSOR_STEP_C = 0.538
PLATEAU_AT_100_C = 68.88                # freeze note section 1 (68.87888... C), as printed in the results note
TAIL_CHUNK_BYTES = 64 * 1024
TAIL_MAX_BYTES = 16 * 1024 * 1024
PROTECTED_DIRS = ("_pi_runs", "_formula")

V_FITS = "FITS IN MEMORY"
V_NOFIT = "MAY NOT FIT IN MEMORY (would leave less than 200 MiB)"
V_HOT = "OVERHEATING PREDICTED"
V_CANNOT = "CANNOT TELL"
V_OK = "NO OVERHEATING PREDICTED (inside the range of the data)"
R_RANGE = "outside the range of the data"
R_HOLD = "longer than any hold seen at this load"

STATUS_LINE = ("Model v0: FROZEN 2026-11-08, fitted on ONE run (30 Oct) that had already been analysed, NOT VALIDATED. Exploratory; "
               "one Pi, one room, one run.")
PLATEAU_LINE = ("v0 levels off at a plateau (%.2f C at 100 %% CPU) that is BELOW the temperatures the same run reached, so it "
                "under-predicts late in sustained high load (expectation E1)." % PLATEAU_AT_100_C)


class InputError(Exception):
    """An input file or argument is not acceptable (the message names the file by its base name only)."""


class Model(NamedTuple):
    a: float
    b: float
    tau: float


class Coverage(NamedTuple):
    max_temp_c: float
    longest_high_hold_s: float
    sources: Dict[str, str]


class Question(NamedTuple):
    label: str
    app_cpu_pp: float
    app_mem_pp: float
    horizon_s: float
    threshold_c: float
    total_mib: float
    stale_after_s: float


class State(NamedTuple):
    seq: Optional[int]
    received_at_ms: int
    temp_c: float
    temp_measured_at_ms: int
    cpu_pct: Optional[float]
    mem_pct: Optional[float]
    ntp_synchronized: Optional[bool]


def _is_num(x: Any) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _is_int(x: Any) -> bool:
    return isinstance(x, int) and not isinstance(x, bool)


def _reject_constant(name: str) -> Any:
    raise ValueError("non-finite constant %s" % name)


def sha256_file(path: Any) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _read_json(path: Any, label: str) -> Any:
    try:
        with open(path, "rb") as handle:
            return json.loads(handle.read().decode("utf-8"), parse_constant=_reject_constant)
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        raise InputError("%s %s: cannot be read as JSON (%s)" % (label, Path(path).name, type(exc).__name__))


# --------------------------------------------------------------------------
# Inputs
# --------------------------------------------------------------------------
def load_model(path: Any) -> Model:
    obj = _read_json(path, "model")
    name = Path(path).name
    if not isinstance(obj, dict) or obj.get("model_id") != MODEL_ID or obj.get("frozen") is not True:
        raise InputError("model %s: not the frozen model v0" % name)
    for key in ("a", "b", "tau_s"):
        if not _is_num(obj.get(key)):
            raise InputError("model %s: %s is missing or not a finite number" % (name, key))
    if obj["tau_s"] <= 0:
        raise InputError("model %s: tau_s must be positive" % name)
    if obj.get("d", 0.0) != 0.0:
        raise InputError("model %s: v0 has no memory term (d must be 0)" % name)
    return Model(float(obj["a"]), float(obj["b"]), float(obj["tau_s"]))


def load_coverage(path: Any, extra_path: Optional[Any] = None) -> Coverage:
    """The highest temperature and the longest hold at >= 75 % CPU in the data. An extra JSON may only widen them:
    {"max_observed_temperature_c": X, "longest_hold_ge_75pct_s": Y} (either key optional)."""
    obj = _read_json(path, "coverage file")
    name = Path(path).name
    try:
        max_temp = obj["max_observed_temperature_c"]["value"]
        hold = obj["longest_hold_ge_75pct_cpu_s"]["value"]
    except (KeyError, TypeError):
        raise InputError("coverage file %s: max_observed_temperature_c.value or longest_hold_ge_75pct_cpu_s.value is missing" % name)
    if not _is_num(max_temp) or not _is_num(hold) or hold < 0:
        raise InputError("coverage file %s: the two values must be finite numbers (hold >= 0)" % name)
    sources = {"coverage_file": name}
    if extra_path is not None:
        extra = _read_json(extra_path, "coverage-extra file")
        if not isinstance(extra, dict):
            raise InputError("coverage-extra %s: not a JSON object" % Path(extra_path).name)
        for key, kind in (("max_observed_temperature_c", "temp"), ("longest_hold_ge_75pct_s", "hold")):
            if key in extra:
                if not _is_num(extra[key]):
                    raise InputError("coverage-extra %s: %s is not a finite number" % (Path(extra_path).name, key))
                if kind == "temp":
                    max_temp = max(max_temp, extra[key])
                else:
                    hold = max(hold, extra[key])
        sources["coverage_extra"] = Path(extra_path).name
    return Coverage(float(max_temp), float(hold), sources)


def load_profile(path: Any, app: str) -> Tuple[float, float]:
    obj = _read_json(path, "profiles file")
    name = Path(path).name
    if not isinstance(obj, dict):
        raise InputError("profiles file %s: not a JSON object {app: {...}}" % name)
    if app not in obj:
        raise InputError("profiles file %s: no app %r (available: %s)" % (name, app, ", ".join(sorted(obj)) or "none"))
    entry = obj[app]
    if not isinstance(entry, dict) or not _is_num(entry.get("cpu_pp")) or not _is_num(entry.get("mem_pp")):
        raise InputError("profiles file %s: app %r needs finite numbers cpu_pp and mem_pp" % (name, app))
    return float(entry["cpu_pp"]), float(entry["mem_pp"])


# --------------------------------------------------------------------------
# The newest sample of the live receiver log (tail only, read-only)
# --------------------------------------------------------------------------
def _usable_sample(rec: Any) -> Optional[State]:
    if not isinstance(rec, dict) or rec.get("type") != "sample" or not _is_int(rec.get("received_at_ms")):
        return None
    meas = rec.get("measurements")
    if not isinstance(meas, dict):
        return None

    def reading(name: str) -> Optional[Tuple[float, int]]:
        e = meas.get(name)
        if isinstance(e, dict) and _is_num(e.get("value")) and _is_int(e.get("measured_at_ms")):
            return float(e["value"]), e["measured_at_ms"]
        return None

    temp, cpu, mem = reading("cpu_temperature_c"), reading("cpu_utilization"), reading("memory_utilization")
    if temp is None:
        return None
    ntp = rec.get("ntp_synchronized")
    return State(rec.get("seq") if _is_int(rec.get("seq")) else None, rec["received_at_ms"], temp[0], temp[1],
                 None if cpu is None else cpu[0], None if mem is None else mem[0], ntp if isinstance(ntp, bool) else None)


def newest_sample(path: Any, chunk: int = TAIL_CHUNK_BYTES, max_bytes: int = TAIL_MAX_BYTES) -> Tuple[Optional[State], Dict[str, int]]:
    """(the newest complete sample record that has a temperature, or None; {"bytes_read", "unparseable_lines_skipped"}).
    Reads backwards from the end of the file in chunks, never more than max_bytes. A line that is not a JSON object (a
    half-written last line) is skipped."""
    name = Path(path).name
    try:
        handle = open(path, "rb")
    except OSError as exc:
        raise InputError("receiver log %s: cannot be opened for reading (%s)" % (name, type(exc).__name__))
    skipped = 0
    with handle:
        handle.seek(0, 2)
        size = handle.tell()
        end = size
        data = b""
        while True:
            start = max(0, end - chunk)
            handle.seek(start)
            data = handle.read(end - start) + data
            end = start
            lines = data.split(b"\n")
            complete = lines if start == 0 else lines[1:]      # the first line of a tail read may be cut off
            for raw in reversed(complete):
                raw = raw.strip()
                if not raw:
                    continue
                try:
                    rec = json.loads(raw.decode("utf-8"), parse_constant=_reject_constant)
                except (UnicodeDecodeError, ValueError):
                    skipped += 1
                    continue
                state = _usable_sample(rec)
                if state is not None:
                    return state, {"bytes_read": size - start, "unparseable_lines_skipped": skipped}
            if start == 0 or size - start >= max_bytes:
                return None, {"bytes_read": size - start, "unparseable_lines_skipped": skipped}
            data = lines[0]


# --------------------------------------------------------------------------
# The prediction and the verdicts
# --------------------------------------------------------------------------
def v0_temperature(model: Model, t_now_c: float, cpu_pct: float, t_s: float) -> float:
    t_ss = model.a + model.b * cpu_pct
    return t_ss + (t_now_c - t_ss) * math.exp(-t_s / model.tau)


def trajectory_times(horizon_s: float) -> List[float]:
    times = [float(t) for t in TRAJECTORY_POINTS_S if t < horizon_s]
    times.append(float(horizon_s))
    return times


def memory_limit_pct(total_mib: float) -> float:
    return 100.0 - (MEM_RESERVE_MIB / total_mib) * 100.0


def memory_verdict(mem_future_pct: float, total_mib: float) -> str:
    return V_FITS if mem_future_pct <= memory_limit_pct(total_mib) else V_NOFIT


def temperature_verdict(t_now_c: float, pred_max_c: float, cpu_future_pct: float, horizon_s: float, threshold_c: float,
                        cov: Coverage) -> Tuple[str, List[str]]:
    if pred_max_c >= threshold_c:
        return V_HOT, []
    reasons: List[str] = []
    if t_now_c > cov.max_temp_c or pred_max_c > cov.max_temp_c:
        reasons.append(R_RANGE)
    if cpu_future_pct >= HIGH_CPU_PCT and horizon_s > cov.longest_high_hold_s:
        reasons.append(R_HOLD)
    if reasons:
        return V_CANNOT, reasons
    return V_OK, []


def compute_answer(state: Optional[State], now_ms: int, model: Model, cov: Coverage, q: Question) -> Dict[str, Any]:
    ans: Dict[str, Any] = {"answered_at_ms": now_ms, "model_id": MODEL_ID, "question": {
        "app": q.label, "app_cpu_pp": q.app_cpu_pp, "app_mem_pp": q.app_mem_pp, "horizon_s": q.horizon_s,
        "threshold_c": q.threshold_c, "total_mib": q.total_mib, "stale_after_s": q.stale_after_s},
        "coverage": {"max_observed_temperature_c": cov.max_temp_c, "longest_hold_ge_75pct_s": cov.longest_high_hold_s,
                     "sources": cov.sources},
        "state": None, "age_s": None, "status": None, "prediction": None, "memory_verdict": None,
        "temperature_verdict": None, "reasons": []}
    if state is None:
        ans["status"] = "no_sample"
        return ans
    age_s = (now_ms - state.received_at_ms) / 1000.0
    ans["state"] = {"seq": state.seq, "received_at_ms": state.received_at_ms, "temperature_c": state.temp_c,
                    "temperature_measured_at_ms": state.temp_measured_at_ms, "cpu_utilization": state.cpu_pct,
                    "memory_utilization": state.mem_pct, "ntp_synchronized": state.ntp_synchronized}
    ans["age_s"] = age_s
    if age_s < 0:
        ans["status"] = "future"
        return ans
    if age_s > q.stale_after_s:
        ans["status"] = "stale"
        return ans
    if state.cpu_pct is None or state.mem_pct is None:
        ans["status"] = "incomplete"
        return ans
    cpu_future = max(0.0, min(100.0, state.cpu_pct + q.app_cpu_pp))
    mem_future = state.mem_pct + q.app_mem_pp
    times = trajectory_times(q.horizon_s)
    traj = [(t, v0_temperature(model, state.temp_c, cpu_future, t)) for t in times]
    pred_max = max(state.temp_c, traj[-1][1])
    verdict, reasons = temperature_verdict(state.temp_c, pred_max, cpu_future, q.horizon_s, q.threshold_c, cov)
    ans.update(status="ok", memory_verdict=memory_verdict(mem_future, q.total_mib), temperature_verdict=verdict, reasons=reasons,
               prediction={"cpu_future_pct": cpu_future, "mem_future_pct": mem_future, "trajectory": [[t, v] for t, v in traj],
                           "predicted_max_c": pred_max, "t_ss_c": model.a + model.b * cpu_future,
                           "memory_limit_pct": memory_limit_pct(q.total_mib)})
    return ans


# --------------------------------------------------------------------------
# Text
# --------------------------------------------------------------------------
def _ntp_text(flag: Optional[bool]) -> str:
    return "unknown" if flag is None else ("yes" if flag else "NO")


def render_answer(ans: Mapping[str, Any]) -> str:
    q = ans["question"]
    L: List[str] = ["=== ASK THE PI ===",
                    "Question: run %s on top of the current load for %g s; overheating limit %g C." % (q["app"], q["horizon_s"], q["threshold_c"]),
                    STATUS_LINE, PLATEAU_LINE,
                    "The future load is ASSUMED constant for the whole horizon (the app adds %+g cpu points and %+g memory points to what is "
                    "running now); a real load will not stay constant." % (q["app_cpu_pp"], q["app_mem_pp"])]
    s = ans["state"]
    if s is None:
        L.append("Inputs: none (no sample with a temperature was found in the receiver log).")
    else:
        L.append("Inputs (newest sample%s, age %.1f s on the laptop clock; limit %g s): temperature %.3f C, cpu_utilization %s, "
                 "memory_utilization %s; Pi clock NTP-synchronized: %s." % (
                     "" if s["seq"] is None else " seq %d" % s["seq"], ans["age_s"], q["stale_after_s"], s["temperature_c"],
                     "missing" if s["cpu_utilization"] is None else "%.2f %%" % s["cpu_utilization"],
                     "missing" if s["memory_utilization"] is None else "%.2f %%" % s["memory_utilization"], _ntp_text(s["ntp_synchronized"])))
    L.append("Sensor step: %g C (a difference smaller than one step is not a difference)." % SENSOR_STEP_C)
    status = ans["status"]
    if status == "no_sample":
        L.append("NO USABLE SAMPLE in the receiver log: no verdict")
    elif status == "future":
        L.append("STATE TIMESTAMP IS IN THE FUTURE (age %.1f s): no verdict" % ans["age_s"])
    elif status == "stale":
        L.append("STATE IS STALE (age %.1f s): no verdict" % ans["age_s"])
    elif status == "incomplete":
        L.append("STATE IS INCOMPLETE (the newest sample has no cpu_utilization or no memory_utilization): no verdict")
    else:
        p = ans["prediction"]
        L.append("Future load assumed: cpu %.2f %% (capped to 0-100), memory %.2f %%." % (p["cpu_future_pct"], p["mem_future_pct"]))
        L.append("Predicted temperature (v0): " + "; ".join("%gs %.2f C" % (t, v) for t, v in p["trajectory"]))
        L.append("Predicted maximum over the horizon: %.2f C (v0 plateau at this load %.2f C)." % (p["predicted_max_c"], p["t_ss_c"]))
        L.append("MEMORY: %s (%.2f %% used after the app; the limit is %.2f %% so that at least %g MiB of %g MiB stay free). Memory is NOT "
                 "used in the temperature formula (memory effect not identified)." % (
                     ans["memory_verdict"], p["mem_future_pct"], p["memory_limit_pct"], MEM_RESERVE_MIB, q["total_mib"]))
        c = ans["coverage"]
        tail = "" if not ans["reasons"] else ", reason: " + "; ".join(ans["reasons"])
        L.append("TEMPERATURE: %s%s" % (ans["temperature_verdict"], tail))
        L.append("Range of the data: highest temperature seen %g C; longest hold at >= %g %% CPU %g s." % (
            c["max_observed_temperature_c"], HIGH_CPU_PCT, c["longest_hold_ge_75pct_s"]))
    return "\n".join(L)


# --------------------------------------------------------------------------
# The command line
# --------------------------------------------------------------------------
def _positive(kind=float):
    def parse(text: str):
        try:
            value = kind(text)
        except ValueError:
            raise argparse.ArgumentTypeError("not a number: %r" % text)
        if not math.isfinite(value) or not value > 0:
            raise argparse.ArgumentTypeError("must be a number greater than 0")
        return value
    return parse


def _finite(text: str) -> float:
    try:
        value = float(text)
    except ValueError:
        raise argparse.ArgumentTypeError("not a number: %r" % text)
    if not math.isfinite(value):
        raise argparse.ArgumentTypeError("must be finite")
    return value


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Ask the Pi twin whether running an app now would overheat it (frozen model v0, read-only).")
    p.add_argument("--model", required=True, help="the frozen model JSON (notes/PI_MODEL_V0_FROZEN_2026-11-08.json)")
    p.add_argument("--receiver-log", required=True, help="the LIVE receiver JSONL (opened read-only; only its tail is read)")
    p.add_argument("--profiles", help="profiles JSON written by scripts/score_pi_apps_session.py --profiles-out")
    p.add_argument("--app", help="the app name in --profiles")
    p.add_argument("--app-cpu-pp", type=_finite, help="a hypothetical app: cpu points added (use with --app-mem-pp)")
    p.add_argument("--app-mem-pp", type=_finite, help="a hypothetical app: memory points added (use with --app-cpu-pp)")
    p.add_argument("--horizon", type=_positive(), default=DEFAULT_HORIZON_S, help="seconds the load is assumed to stay (default 300)")
    p.add_argument("--threshold", type=_finite, default=DEFAULT_THRESHOLD_C, help="overheating limit in C (default 75.0)")
    p.add_argument("--total-mib", type=_positive(), required=True,
                   help="the Pi's total RAM in MiB; it is in neither the receiver nor the stimulus log. MemTotal 926764 kB = 905.04 MiB "
                        "in the 2026-10-11 capture (notes/PI_TELEMETRY_SPEC_2026-10-11.md)")
    p.add_argument("--stale-after", type=_positive(), default=DEFAULT_STALE_AFTER_S, help="seconds after which the state is stale (default 9)")
    p.add_argument("--coverage", help="coverage file (default %s)" % DEFAULT_COVERAGE)
    p.add_argument("--coverage-extra", help="JSON that may widen the coverage: {max_observed_temperature_c, longest_hold_ge_75pct_s}")
    p.add_argument("--watch", type=_positive(), help="ask again every this many seconds until Ctrl+C")
    p.add_argument("--answer-log", help="append one JSON line per answer to this file (append only, never rewritten)")
    return p


def _check_answer_log(raw: Optional[str], others: Sequence[Optional[str]]) -> Optional[Path]:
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


def main(argv: Optional[Sequence[str]] = None, *, now_ms: Optional[Callable[[], int]] = None,
         sleep: Optional[Callable[[float], None]] = None, expected_model_sha256: Optional[str] = None) -> int:
    args = build_parser().parse_args(argv)
    clock = now_ms or (lambda: time.time_ns() // 1_000_000)
    pause = sleep or time.sleep
    expected = FROZEN_MODEL_SHA256 if expected_model_sha256 is None else expected_model_sha256
    try:
        if args.profiles and not args.app:
            raise InputError("--profiles needs --app")
        if args.app and not args.profiles:
            raise InputError("--app needs --profiles")
        manual = args.app_cpu_pp is not None or args.app_mem_pp is not None
        if manual and (args.app_cpu_pp is None or args.app_mem_pp is None):
            raise InputError("--app-cpu-pp and --app-mem-pp go together")
        if manual and args.profiles:
            raise InputError("use either --profiles with --app, or --app-cpu-pp with --app-mem-pp, not both")
        if not manual and not args.profiles:
            raise InputError("say which app: --profiles with --app, or --app-cpu-pp with --app-mem-pp")
        answer_log = _check_answer_log(args.answer_log, [args.receiver_log, args.model, args.profiles, args.coverage, args.coverage_extra])
    except InputError as exc:
        print("input error: %s" % exc)
        return 2
    try:
        model_sha = sha256_file(args.model)
    except OSError as exc:
        print("input error: the model cannot be read (%s)" % type(exc).__name__)
        return 2
    if model_sha != expected:
        print("STOP: the model JSON is not the frozen one (sha256 %s, expected %s)" % (model_sha, expected))
        return 3
    try:
        model = load_model(args.model)
        cov = load_coverage(args.coverage or ROOT / DEFAULT_COVERAGE, args.coverage_extra)
        if manual:
            cpu_pp, mem_pp, label = args.app_cpu_pp, args.app_mem_pp, "a hypothetical app"
        else:
            cpu_pp, mem_pp = load_profile(args.profiles, args.app)
            label = args.app
    except InputError as exc:
        print("input error: %s" % exc)
        return 2
    q = Question(label, cpu_pp, mem_pp, args.horizon, args.threshold, args.total_mib, args.stale_after)

    def once() -> None:
        state, _info = newest_sample(args.receiver_log)
        ans = compute_answer(state, clock(), model, cov, q)
        print(render_answer(ans))
        if answer_log is not None:
            append_answer(answer_log, ans)

    try:
        if args.watch is None:
            once()
        else:
            while True:
                once()
                print("--- next answer in %g s (Ctrl+C to stop) ---" % args.watch)
                pause(args.watch)
    except KeyboardInterrupt:
        print("stopped (Ctrl+C)")
        return 0
    except InputError as exc:
        print("input error: %s" % exc)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
