#!/usr/bin/env python3
"""
Trial runner for the controlled per-program trials (notes/PI_PROC_SAMPLER_DESIGN_2026-11-10.md, section 5). Linux only for a
real run, standard library only, no network. It IMPORTS the frozen pi/run_apps.py (spawner, argv checks, memory check) and
never edits it; it needs pi/run_apps.py and pi/proc_sampler.py next to it.

    python3 pi/run_trials.py --spec SPEC.json --make-schedule SCHEDULE.json      # laptop or Pi: writes the schedule, prints its sha256
    python3 pi/run_trials.py --apps APPS.json --schedule SCHEDULE.json --print-plan
    python3 pi/run_trials.py --apps APPS.json --schedule SCHEDULE.json --out trials_<name>.jsonl [--max-temp-c 75] [--max-mem-pct 70]

WHAT IT IS FOR. It runs one program at a time, in the order of a schedule fixed beforehand, and logs exactly when each trial,
program, rest and guard event happened on the Pi clock (t_epoch_ms and t_mono_ns, the same two names the logger uses), so the
local logger file (pi/proc_logger.py) can be read against it. It does not control how much CPU or memory a program uses.

A TRIAL is: a pre-window (nothing launched, the trial's own baseline), a run window (the program runs; a CONTROL trial has the
identical timeline and launches nothing), then a rest that ends when the temperature has stayed within the band of the
session-start baseline for rest_stable_s seconds, or at rest_cap_s (the trial is then flagged rest_incomplete and the
session goes on; the next trial uses its own pre-window as its baseline). The session starts with an opening idle window
whose mean temperature (readings from 60 s after its start) is that baseline.

SAFETY (first-class; never weaker than pi/run_apps.py). The SoC temperature and the memory use are read about once a second in
EVERY phase. At or above --max-temp-c (default 80, can only be lowered) or --max-mem-pct (default 75, memory used by the
sender's definition, can only be lowered) the runner logs guard_stop, stops the program (SIGTERM to its process group, 5 s grace,
then SIGKILL) and ENDS THE WHOLE SESSION. A reading that is unreadable 10 checks in a row also ends the session (guard_blind);
the frozen runner only warns once and then runs blind. If either reading is unreadable or already over its limit at the start
nothing is started (exit 3, no log file). Before each program starts, MemAvailable minus its estimate must leave
--reserve-mib (default 200, can only be raised), else the program is skipped (app_skipped) and the trial is flagged
app_not_started. SIGINT, SIGTERM and SIGHUP stop everything and write the end record. The output file is created exclusively
and never overwritten. A schedule over 14400 s worst case is refused.

EVENT LOG (JSONL, flushed per line): start, opening_start, opening_end, trial_start, run_start, app_start | app_skipped,
run_end, app_stop, rest_start, rest_end, trial_end, guard_stop, warning, end. run_start is stamped just BEFORE the program is
spawned; run_end is the instant the stop was requested.

Exit codes: 0 completed; 1 stopped early (guard or signal); 2 bad arguments, files, platform, placeholder or an existing output
file; 3 a safety refusal before anything started.

Nothing in this file has run on the Pi: process groups, signals and the thermal and memory readers there are UNVERIFIED-ON-PI.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import signal
import sys
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, NamedTuple, Optional, Sequence

sys.path.insert(0, str(Path(__file__).resolve().parent))

import proc_sampler as P  # noqa: E402
import run_apps as RA  # noqa: E402

ConfigError = RA.ConfigError
SafetyRefusal = RA.SafetyRefusal

FORMAT = 1
HARD_MAX_TOTAL_S = 14400          # four hours (OUR CHOICE; the frozen runner's cap is 7200 s)
DEFAULT_MAX_TEMP_C = RA.DEFAULT_MAX_TEMP_C
DEFAULT_MAX_MEM_PCT = 75.0
DEFAULT_RESERVE_MIB = RA.DEFAULT_RESERVE_MIB
GUARD_CHECK_S = 1.0
BLIND_LIMIT = 10
MIN_BASELINE_SHARE = 0.5          # at least half of the one-per-second readings expected after the first 60 s of the opening window
SLICE_S = 0.2
POLL_S = 0.1
TERM_GRACE_S = 5.0
KILL_WAIT_S = 2.0
PR_SET_NAME = 15
PROGRAM_NAME = "dtw_runner"
CONTROL = "CTL"
KINDS = ("cpu", "mem")

SPEC_DEFAULTS = {"opening_s": 300, "pre_s": 60, "run_s": 300, "rest_stable_s": 60, "rest_cap_s": 600, "rest_band_c": 1.0}
_SPEC_KEYS = {"programs", "replicates"} | set(SPEC_DEFAULTS)
_PROGRAM_NAME = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,15}")
_COMM = re.compile(r"[A-Za-z0-9._+:-]{1,15}")
_SCHEDULE_KEYS = {"format", "spec", "worst_case_s", "best_case_s", "trials"} | set(SPEC_DEFAULTS)
_TRIAL_KEYS = {"index", "id", "kind", "program", "block"}


def _is_linux() -> bool:
    return sys.platform.startswith("linux")


def _is_number(x: Any) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _seconds(x: Any) -> Any:
    """An integral float such as 300.0 is written as the integer 300, so equal specs give equal text."""
    return int(x) if isinstance(x, float) and x.is_integer() else x


# --------------------------------------------------------------------------
# The schedule: generated deterministically from a small spec, then frozen
# --------------------------------------------------------------------------
class Trial(NamedTuple):
    index: int
    id: str
    kind: str                 # "program" | "control"
    program: Optional[str]
    block: int


class Plan(NamedTuple):
    opening_s: float
    pre_s: float
    run_s: float
    rest_stable_s: float
    rest_cap_s: float
    rest_band_c: float
    trials: List[Trial]


def worst_case_s(plan: Plan) -> float:
    return plan.opening_s + len(plan.trials) * (plan.pre_s + plan.run_s + plan.rest_cap_s)


def best_case_s(plan: Plan) -> float:
    return plan.opening_s + len(plan.trials) * (plan.pre_s + plan.run_s + plan.rest_stable_s)


def validate_spec(obj: Any) -> Dict[str, Any]:
    if not isinstance(obj, dict):
        raise ConfigError("the spec must be a JSON object")
    extra = sorted(set(obj) - _SPEC_KEYS)
    if extra:
        raise ConfigError("the spec has unknown key(s): %s" % ", ".join(extra))
    programs = obj.get("programs")
    if not isinstance(programs, list) or not programs:
        raise ConfigError("programs must be a non-empty list of program names")
    for name in programs:
        if not isinstance(name, str) or _PROGRAM_NAME.fullmatch(name) is None or name == CONTROL:
            raise ConfigError("bad program name %r (letters, digits, underscore; not %s)" % (name, CONTROL))
    if len(set(programs)) != len(programs):
        raise ConfigError("programs lists the same program twice")
    reps = obj.get("replicates")
    if isinstance(reps, bool) or not isinstance(reps, int) or reps < 2:
        raise ConfigError("replicates must be an integer of at least 2 (the design needs two replicates and two controls)")
    spec: Dict[str, Any] = {"programs": list(programs), "replicates": reps}
    for key, default in SPEC_DEFAULTS.items():
        value = obj.get(key, default)
        if not _is_number(value):
            raise ConfigError("%s must be a finite number" % key)
        spec[key] = float(value) if key == "rest_band_c" else _seconds(value)
    if spec["run_s"] != 300:
        raise ConfigError("run_s must be exactly 300: the primary metric is named temp_rise_300")
    if spec["pre_s"] < 60:
        raise ConfigError("pre_s must be at least 60 (the metric uses the last 60 s of the pre-window)")
    if spec["opening_s"] < 120:
        raise ConfigError("opening_s must be at least 120")
    if not spec["rest_stable_s"] > 0:
        raise ConfigError("rest_stable_s must be greater than 0")
    if spec["rest_cap_s"] < spec["rest_stable_s"]:
        raise ConfigError("rest_cap_s must be at least rest_stable_s")
    if not spec["rest_band_c"] > 0:
        raise ConfigError("rest_band_c must be greater than 0")
    return spec


def build_schedule(spec_obj: Any) -> Dict[str, Any]:
    spec = validate_spec(spec_obj)
    programs = spec["programs"]
    trials: List[Dict[str, Any]] = []
    for block in range(1, spec["replicates"] + 1):
        order = programs if block % 2 == 1 else list(reversed(programs))      # forward, reverse, forward, ...
        for program in order + [None]:                                         # a control closes every block
            index = len(trials)
            trials.append({"index": index, "id": "T%02d_%s_b%d" % (index + 1, program or CONTROL, block),
                           "kind": "program" if program else "control", "program": program, "block": block})
    n = len(trials)
    worst = spec["opening_s"] + n * (spec["pre_s"] + spec["run_s"] + spec["rest_cap_s"])
    best = spec["opening_s"] + n * (spec["pre_s"] + spec["run_s"] + spec["rest_stable_s"])
    if worst > HARD_MAX_TOTAL_S:
        raise ConfigError("the schedule lasts at most %s s, more than the hard cap of %d s" % (_seconds(worst), HARD_MAX_TOTAL_S))
    schedule: Dict[str, Any] = {"format": FORMAT, "spec": spec, "worst_case_s": _seconds(worst), "best_case_s": _seconds(best),
                                "trials": trials}
    for key in SPEC_DEFAULTS:
        schedule[key] = spec[key]
    return schedule


def schedule_text(schedule: Mapping[str, Any]) -> str:
    return json.dumps(schedule, indent=2, sort_keys=True) + "\n"


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


# --------------------------------------------------------------------------
# The apps file: run_apps.py's format plus three required keys per program
# --------------------------------------------------------------------------
class TrialApp(NamedTuple):
    app: RA.AppDef
    expected_comm: str
    kind: str
    expected_peak_mem_pct: float


_EXTRA_APP_KEYS = ("expected_comm", "kind", "expected_peak_mem_pct")


def parse_apps_obj(obj: Any) -> Dict[str, TrialApp]:
    if not isinstance(obj, dict) or not isinstance(obj.get("apps"), dict) or not obj["apps"]:
        raise ConfigError('the apps file must be an object {"apps": {"<name>": {"argv": [...], ...}}} with at least one app')
    if set(obj) != {"apps"}:
        raise ConfigError("the apps file has keys other than 'apps'")
    stripped: Dict[str, Any] = {}
    for name, raw in obj["apps"].items():
        stripped[name] = {k: v for k, v in raw.items() if k not in _EXTRA_APP_KEYS} if isinstance(raw, dict) else raw
    defs = RA.parse_apps({"apps": stripped})
    out: Dict[str, TrialApp] = {}
    seen_comm: Dict[str, str] = {}
    for name, raw in obj["apps"].items():
        where = "app %r" % name
        for key in _EXTRA_APP_KEYS:
            if key not in raw:
                raise ConfigError("%s: %s is required" % (where, key))
        comm, kind, peak = raw["expected_comm"], raw["kind"], raw["expected_peak_mem_pct"]
        if not isinstance(comm, str) or _COMM.fullmatch(comm) is None:
            raise ConfigError("%s: expected_comm must be 1 to 15 characters from [A-Za-z0-9._+:-]" % where)
        if comm in seen_comm:
            raise ConfigError("%s: expected_comm %r is also used by %s; names must be unique" % (where, comm, seen_comm[comm]))
        seen_comm[comm] = name
        if kind not in KINDS:
            raise ConfigError("%s: kind must be one of %s" % (where, ", ".join(KINDS)))
        if not _is_number(peak) or not 0 < peak < 60:
            raise ConfigError("%s: expected_peak_mem_pct must be a number above 0 and below 60" % where)
        out[name] = TrialApp(defs[name], comm, kind, float(peak))
    return out


def parse_schedule_obj(obj: Any, apps: Mapping[str, TrialApp]) -> Plan:
    if not isinstance(obj, dict):
        raise ConfigError("the schedule must be a JSON object")
    extra = sorted(set(obj) - _SCHEDULE_KEYS)
    if extra or obj.get("format") != FORMAT:
        raise ConfigError("the schedule has unknown key(s) %s or the wrong format" % (", ".join(extra) or "-"))
    numbers = {}
    for key in SPEC_DEFAULTS:
        if not _is_number(obj.get(key)) or not obj[key] > 0:
            raise ConfigError("%s must be a number greater than 0" % key)
        numbers[key] = obj[key]
    raw_trials = obj.get("trials")
    if not isinstance(raw_trials, list) or not raw_trials:
        raise ConfigError("the schedule needs at least one trial")
    trials: List[Trial] = []
    seen = set()
    for i, raw in enumerate(raw_trials):
        where = "trial %d" % (i + 1)
        if not isinstance(raw, dict) or set(raw) != _TRIAL_KEYS:
            raise ConfigError(where + ": must have exactly the keys " + ", ".join(sorted(_TRIAL_KEYS)))
        if raw["index"] != i or not isinstance(raw["id"], str) or not raw["id"] or raw["id"] in seen:
            raise ConfigError(where + ": bad index or id")
        seen.add(raw["id"])
        if raw["kind"] == "control" and raw["program"] is None:
            pass
        elif raw["kind"] == "program" and isinstance(raw["program"], str):
            if raw["program"] not in apps:
                raise ConfigError("%s: unknown program %r (not in the apps file)" % (where, raw["program"]))
        else:
            raise ConfigError(where + ": kind must be 'program' with a program name or 'control' with null")
        trials.append(Trial(i, raw["id"], raw["kind"], raw["program"], raw["block"]))
    plan = Plan(numbers["opening_s"], numbers["pre_s"], numbers["run_s"], numbers["rest_stable_s"], numbers["rest_cap_s"],
                numbers["rest_band_c"], trials)
    if not worst_case_s(plan) <= HARD_MAX_TOTAL_S:
        raise ConfigError("the schedule lasts at most %.0f s, more than the hard cap of %d s" % (worst_case_s(plan), HARD_MAX_TOTAL_S))
    if obj.get("worst_case_s") != _seconds(worst_case_s(plan)) or obj.get("best_case_s") != _seconds(best_case_s(plan)):
        raise ConfigError("worst_case_s or best_case_s does not match the trials: the file was edited by hand")
    return plan


# --------------------------------------------------------------------------
# The machine
# --------------------------------------------------------------------------
class Env(NamedTuple):
    """Everything that touches the machine, injectable so the logic runs without a Pi."""

    now_ms: Callable[[], int]
    mono_ns: Callable[[], int]
    sleep: Callable[[float], None]
    read_temp_c: Callable[[], Optional[float]]
    read_mem_pct: Callable[[], Optional[float]]            # memory used by the sender's definition
    read_mem_available_kib: Callable[[], Optional[int]]
    spawn: Callable[[Any, Dict[str, str]], Any]
    n_cpus: int
    own_pid: int


def real_env(proc_root: str = "/proc", sys_root: str = "/sys") -> Env:
    fs = P.Fs(proc_root, sys_root)

    def meminfo() -> Optional[Any]:
        try:
            return P.parse_meminfo(fs.read_proc("meminfo").decode("utf-8", "replace"))
        except (OSError, ValueError):
            return None

    def temp() -> Optional[float]:
        try:
            value, _ = P.parse_thermal(fs.read_sys("class/thermal/thermal_zone0/type").decode("utf-8", "replace"),
                                       fs.read_sys("class/thermal/thermal_zone0/temp").decode("utf-8", "replace"))
        except (OSError, ValueError):
            return None
        return value

    def mem_pct() -> Optional[float]:
        mem = meminfo()
        return None if mem is None else P.mem_used_percent(*mem)

    def avail() -> Optional[int]:
        mem = meminfo()
        return None if mem is None else mem[1]

    try:
        n_cpus = len(os.sched_getaffinity(0))
    except AttributeError:
        n_cpus = os.cpu_count() or 1
    return Env(now_ms=lambda: time.time_ns() // 1_000_000, mono_ns=time.monotonic_ns, sleep=time.sleep, read_temp_c=temp,
               read_mem_pct=mem_pct, read_mem_available_kib=avail, spawn=RA.real_spawn, n_cpus=n_cpus, own_pid=os.getpid())


def set_process_name(name: str, prctl: Optional[Callable[[int, bytes], int]] = None) -> bool:
    """Best effort, as in pi/proc_logger.py: lets the sampler's list tell the runner from other python3 processes."""
    raw = name.encode("ascii", "replace")[:15]
    try:
        if prctl is None:
            if not _is_linux():
                return False
            import ctypes

            libc = ctypes.CDLL(None, use_errno=True)

            def prctl(option: int, value: bytes) -> int:  # noqa: F811
                return libc.prctl(option, value, 0, 0, 0)

        return prctl(PR_SET_NAME, raw) == 0
    except Exception:
        return False


# --------------------------------------------------------------------------
# The run
# --------------------------------------------------------------------------
class _Running:
    __slots__ = ("program", "proc", "pid", "exited")

    def __init__(self, program: str, proc: Any):
        self.program, self.proc, self.pid, self.exited = program, proc, getattr(proc, "pid", None), False


class Runner:
    def __init__(self, plan: Plan, apps: Mapping[str, TrialApp], emit: Callable[[Dict[str, Any]], None], env: Env, *,
                 max_temp_c: float = DEFAULT_MAX_TEMP_C, max_mem_pct: float = DEFAULT_MAX_MEM_PCT,
                 reserve_mib: float = DEFAULT_RESERVE_MIB, environ: Optional[Mapping[str, str]] = None,
                 meta: Optional[Mapping[str, Any]] = None):
        self.plan, self.apps, self.emit, self.env = plan, apps, emit, env
        self.max_temp_c, self.max_mem_pct, self.reserve_mib = max_temp_c, max_mem_pct, reserve_mib
        self.environ = dict(os.environ if environ is None else environ)
        self.meta = dict(meta or {})
        self._stop_reason: Optional[str] = None
        self._baseline: Optional[float] = None
        self._next_check_ns: Optional[int] = None
        self._blind = {"temperature": 0, "memory": 0}
        self._warned = {"temperature": False, "memory": False}
        self._app: Optional[_Running] = None
        self._flags: List[str] = []

    # -- control ------------------------------------------------------------
    def request_stop(self, reason: str) -> None:
        """Safe to call from a signal handler. The first reason wins."""
        if self._stop_reason is None:
            self._stop_reason = reason

    def _stamp(self, event: Dict[str, Any]) -> Dict[str, Any]:
        event["t_epoch_ms"] = self.env.now_ms()
        event["t_mono_ns"] = self.env.mono_ns()
        return event

    def _stopped_by(self) -> str:
        if self._stop_reason is None:
            return "duration"
        return "guard" if self._stop_reason == "guard_stop" else "signal"

    # -- safety -------------------------------------------------------------
    def preflight(self) -> List[str]:
        problems = []
        temp, mem = self.env.read_temp_c(), self.env.read_mem_pct()
        if temp is None:
            problems.append("the SoC temperature cannot be read, so the thermal guard cannot work")
        elif temp >= self.max_temp_c:
            problems.append("the SoC temperature is %.3f C, at or above the %g C limit" % (temp, self.max_temp_c))
        if mem is None:
            problems.append("the memory use cannot be read, so the memory guard cannot work")
        elif mem >= self.max_mem_pct:
            problems.append("the memory use is %.2f %%, at or above the %g %% limit" % (mem, self.max_mem_pct))
        return problems

    def _trip(self, phase: str, trial: Optional[Trial], reason: str, reading: Optional[float], limit: Optional[float],
              sensor: Optional[str] = None) -> None:
        event = {"type": "guard_stop", "reason": reason, "reading": reading, "limit": limit, "phase": phase,
                 "index": trial.index if trial else None, "id": trial.id if trial else None,
                 "program": trial.program if trial else None}
        if reason == "temperature":
            event["reading_c"] = reading
        if sensor:
            event["sensor"] = sensor
        self.emit(self._stamp(event))
        self.request_stop("guard_stop")

    def _note_blind(self, sensor: str, blind: bool) -> None:
        if not blind:
            self._blind[sensor] = 0               # the warning is not re-armed: once per sensor per session, as in run_apps.py
            return
        self._blind[sensor] += 1
        if not self._warned[sensor]:
            self._warned[sensor] = True
            self.emit(self._stamp({"type": "warning", "sensor": sensor,
                                   "message": "the %s cannot be read: %d unreadable checks in a row end the session" % (sensor, BLIND_LIMIT)}))

    def _tick(self, phase: str, trial: Optional[Trial]) -> Optional[float]:
        """One guard check: read both sensors, trip on a limit or a long blind spell. Returns the temperature or None."""
        temp, mem = self.env.read_temp_c(), self.env.read_mem_pct()
        self._note_blind("temperature", temp is None)
        self._note_blind("memory", mem is None)
        if self._stop_reason is None:
            if temp is not None and temp >= self.max_temp_c:
                self._trip(phase, trial, "temperature", temp, self.max_temp_c)
            elif mem is not None and mem >= self.max_mem_pct:
                self._trip(phase, trial, "memory", mem, self.max_mem_pct)
            else:
                for sensor in ("temperature", "memory"):
                    if self._blind[sensor] >= BLIND_LIMIT:
                        self._trip(phase, trial, "guard_blind", None, None, sensor)
                        break
        return temp

    # -- waiting ------------------------------------------------------------
    def _poll_app(self, trial: Optional[Trial]) -> None:
        app = self._app
        if app is not None and not app.exited and app.proc.poll() is not None:
            app.exited = True
            self._flags.append("exited_early")
            self.emit(self._stamp({"type": "app_stop", "index": trial.index if trial else None, "id": trial.id if trial else None,
                                   "program": app.program, "pid": app.pid, "returncode": app.proc.poll(), "stopped_by": "exited_early"}))

    def _wait(self, deadline_ns: int, phase: str, trial: Optional[Trial],
              on_tick: Optional[Callable[[Optional[float], int], None]] = None) -> None:
        while self._stop_reason is None:
            now = self.env.mono_ns()
            if now >= deadline_ns:
                return
            self._poll_app(trial)
            if self._next_check_ns is None or now >= self._next_check_ns:
                temp = self._tick(phase, trial)
                self._next_check_ns = now + int(GUARD_CHECK_S * 1e9)
                if on_tick is not None:
                    on_tick(temp, now)
                if self._stop_reason is not None:
                    return
            self.env.sleep(min(SLICE_S, max(0.0, (deadline_ns - now) / 1e9)))

    # -- programs -----------------------------------------------------------
    def _start_app(self, trial: Trial) -> None:
        program = trial.program
        entry = self.apps[program]
        available = self.env.read_mem_available_kib()
        reason = RA.mem_verdict(available, entry.app.mem_estimate_mib, self.reserve_mib)
        base = {"index": trial.index, "id": trial.id, "program": program}
        if reason is not None:
            self._flags.append("app_not_started")
            self.emit(self._stamp(dict(base, type="app_skipped", reason="low_memory", detail=reason,
                                       mem_available_kib=available, reserve_mib=self.reserve_mib)))
            return
        try:
            proc = self.env.spawn(entry.app, RA.child_env(self.environ, entry.app.env_extra))
        except (OSError, ValueError) as exc:
            self._flags.append("app_not_started")
            self.emit(self._stamp(dict(base, type="app_skipped", reason="spawn_failed", detail=type(exc).__name__,
                                       mem_available_kib=available, reserve_mib=self.reserve_mib)))
            return
        self._app = _Running(program, proc)
        self.emit(self._stamp(dict(base, type="app_start", pid=self._app.pid, mem_available_kib_at_start=available)))

    def _stop_app(self, trial: Trial, by: str) -> None:
        """SIGTERM to the program's whole process group (also after an early exit, to reach strays), a grace period,
        SIGKILL if anything is left, then the return code."""
        app, self._app = self._app, None
        if app is None:
            return
        app.proc.terminate()
        deadline = self.env.mono_ns() + int(TERM_GRACE_S * 1e9)
        while app.proc.group_alive() and self.env.mono_ns() < deadline:
            self.env.sleep(POLL_S)
        if app.proc.group_alive():
            app.proc.kill()
        deadline = self.env.mono_ns() + int(KILL_WAIT_S * 1e9)
        while app.proc.poll() is None and self.env.mono_ns() < deadline:
            self.env.sleep(POLL_S)
        if not app.exited:
            self.emit(self._stamp({"type": "app_stop", "index": trial.index, "id": trial.id, "program": app.program,
                                   "pid": app.pid, "returncode": app.proc.poll(), "stopped_by": by}))

    # -- phases -------------------------------------------------------------
    def _opening(self) -> bool:
        plan = self.plan
        began = self._stamp({"type": "opening_start", "opening_s": plan.opening_s})
        self.emit(began)
        skip = min(60.0, plan.opening_s / 2.0)
        readings: List[float] = []

        def collect(temp: Optional[float], now_ns: int) -> None:
            if temp is not None and (now_ns - began["t_mono_ns"]) / 1e9 >= skip:
                readings.append(temp)

        self._wait(began["t_mono_ns"] + int(plan.opening_s * 1e9), "opening", None, collect)
        if self._stop_reason is not None:
            return False
        needed = max(1, int(MIN_BASELINE_SHARE * (plan.opening_s - skip)))         # of the one-per-second readings expected
        if len(readings) < needed:
            self.emit(self._stamp({"type": "warning", "message": "only %d usable temperature readings in the opening window "
                                                                  "(%d needed): no baseline, the session ends" % (len(readings), needed)}))
            self.request_stop("no_baseline")
            return False
        self._baseline = math.fsum(readings) / len(readings)
        self.emit(self._stamp({"type": "opening_end", "baseline_c": round(self._baseline, 3), "n_readings": len(readings),
                               "skipped_s": skip}))
        return True

    def _rest(self, trial: Trial) -> None:
        plan = self.plan
        began = self._stamp({"type": "rest_start", "index": trial.index, "id": trial.id, "baseline_c": round(self._baseline, 3),
                             "band_c": plan.rest_band_c, "temp_c": self.env.read_temp_c()})
        self.emit(began)
        start_ns = began["t_mono_ns"]
        cap_ns = start_ns + int(plan.rest_cap_s * 1e9)
        stable_ns = int(plan.rest_stable_s * 1e9)
        stable_since: Optional[int] = None
        last_temp: Optional[float] = None
        reason = "cap"
        while True:
            if self._stop_reason is not None:
                reason = "guard" if self._stop_reason == "guard_stop" else "interrupted"
                break
            now = self.env.mono_ns()
            if now >= cap_ns:
                reason = "cap"
                break
            if self._next_check_ns is None or now >= self._next_check_ns:
                temp = self._tick("rest", trial)
                self._next_check_ns = now + int(GUARD_CHECK_S * 1e9)
                if self._stop_reason is not None:
                    continue
                last_temp = temp
                if temp is not None and abs(temp - self._baseline) <= plan.rest_band_c:
                    stable_since = now if stable_since is None else stable_since
                    if now - stable_since >= stable_ns:
                        reason = "criterion"
                        break
                else:
                    stable_since = None
            self.env.sleep(min(SLICE_S, max(0.0, (cap_ns - now) / 1e9)))
        ended = self._stamp({"type": "rest_end", "index": trial.index, "id": trial.id, "reason": reason,
                             "rest_s": (self.env.mono_ns() - start_ns) / 1e9, "rest_incomplete": reason == "cap",
                             "last_temp_c": last_temp})
        self.emit(ended)
        if reason == "cap":
            self._flags.append("rest_incomplete")

    def _run_trial(self, trial: Trial) -> bool:
        """True if the trial ran to its end."""
        plan = self.plan
        self._flags = []
        self.emit(self._stamp({"type": "trial_start", "index": trial.index, "id": trial.id, "kind": trial.kind,
                               "program": trial.program, "temp_c": self.env.read_temp_c(), "mem_pct": self.env.read_mem_pct()}))
        try:
            self._wait(self.env.mono_ns() + int(plan.pre_s * 1e9), "pre", trial)
            if self._stop_reason is None:
                began = self._stamp({"type": "run_start", "index": trial.index, "id": trial.id, "program": trial.program,
                                     "control": trial.kind == "control", "run_s": plan.run_s})
                self.emit(began)                                   # stamped before the program is spawned
                if trial.program is not None:
                    self._start_app(trial)
                self._wait(began["t_mono_ns"] + int(plan.run_s * 1e9), "run", trial)
                self.emit(self._stamp({"type": "run_end", "index": trial.index, "id": trial.id, "program": trial.program,
                                       "status": "completed" if self._stop_reason is None else "interrupted"}))
        finally:
            self._stop_app(trial, self._stopped_by())
        if self._stop_reason is None:
            self._rest(trial)
        if self._stop_reason is not None:
            self._flags.append("guard" if self._stop_reason == "guard_stop" else "interrupted")
        self.emit(self._stamp({"type": "trial_end", "index": trial.index, "id": trial.id, "flags": list(self._flags)}))
        return self._stop_reason is None

    def run(self) -> str:
        refusals = self.preflight()
        if refusals:
            raise SafetyRefusal("; ".join(refusals))
        plan = self.plan
        used: List[str] = []
        for t in plan.trials:
            if t.program is not None and t.program not in used:
                used.append(t.program)
        reason, completed = "error", 0
        try:
            self.emit(self._stamp({
                "type": "start", "format": FORMAT, "own_pid": self.env.own_pid, "n_cpus": self.env.n_cpus,
                "max_temp_c": self.max_temp_c, "max_mem_pct": self.max_mem_pct, "reserve_mib": self.reserve_mib,
                "guard_blind_limit": BLIND_LIMIT, "opening_s": plan.opening_s, "pre_s": plan.pre_s, "run_s": plan.run_s,
                "rest_stable_s": plan.rest_stable_s, "rest_cap_s": plan.rest_cap_s, "rest_band_c": plan.rest_band_c,
                "n_trials": len(plan.trials), "order": [t.id for t in plan.trials], "worst_case_s": worst_case_s(plan),
                "programs": {n: {"argv": RA.redact_argv(self.apps[n].app), "env_keys": sorted(self.apps[n].app.env_extra or {}),
                                 "mem_estimate_mib": self.apps[n].app.mem_estimate_mib, "expected_comm": self.apps[n].expected_comm,
                                 "kind": self.apps[n].kind, "expected_peak_mem_pct": self.apps[n].expected_peak_mem_pct}
                             for n in used},
                "temp_c_at_start": self.env.read_temp_c(), "mem_pct_at_start": self.env.read_mem_pct(),
                "mem_available_kib_at_start": self.env.read_mem_available_kib(),
                "apps_sha256": self.meta.get("apps_sha256"), "schedule_sha256": self.meta.get("schedule_sha256")}))
            if self._opening():
                for trial in plan.trials:
                    if self._stop_reason is not None:
                        break
                    if self._run_trial(trial):
                        completed += 1
            reason = self._stop_reason or "completed"
            return reason
        finally:
            self._stop_app(Trial(-1, "-", "program", None, 0), "error")
            self.emit(self._stamp({"type": "end", "reason": reason, "status": reason, "trials_completed": completed}))


# --------------------------------------------------------------------------
# Command line
# --------------------------------------------------------------------------
def _bounded(low: float, high: Optional[float]) -> Callable[[str], float]:
    def parse(text: str) -> float:
        try:
            value = float(text)
        except ValueError:
            raise argparse.ArgumentTypeError("not a number: %r" % text)
        if not math.isfinite(value) or value < low or (high is not None and value > high):
            raise argparse.ArgumentTypeError("must be between %g and %s" % (low, "infinity" if high is None else "%g" % high))
        return value
    return parse


def _parse_args(argv: Optional[Sequence[str]]) -> argparse.Namespace:
    p = argparse.ArgumentParser(prog="run_trials", description="Run controlled per-program trials with temperature and memory guards "
                                                                "(Linux only for a real run).")
    p.add_argument("--spec", help="trial spec (JSON); with --make-schedule")
    p.add_argument("--make-schedule", metavar="OUT", help="write the schedule generated from --spec to OUT (never overwritten) and print its sha256")
    p.add_argument("--apps", help="apps file (JSON): run_apps.py's format plus expected_comm, kind, expected_peak_mem_pct")
    p.add_argument("--schedule", help="schedule file (JSON) made by --make-schedule")
    p.add_argument("--out", help="event log (JSONL); created exclusively, never overwritten")
    p.add_argument("--print-plan", action="store_true", help="print the plan and the worst-case length; start nothing, write nothing")
    p.add_argument("--max-temp-c", type=_bounded(1e-9, DEFAULT_MAX_TEMP_C), default=DEFAULT_MAX_TEMP_C,
                   help="thermal guard limit (default 80; can only be lowered)")
    p.add_argument("--max-mem-pct", type=_bounded(1e-9, DEFAULT_MAX_MEM_PCT), default=DEFAULT_MAX_MEM_PCT,
                   help="memory guard limit, percent used by the sender's definition (default 75; can only be lowered)")
    p.add_argument("--reserve-mib", type=_bounded(DEFAULT_RESERVE_MIB, None), default=DEFAULT_RESERVE_MIB,
                   help="MemAvailable that must remain when a program starts (default 200; can only be raised)")
    args = p.parse_args(argv)
    if args.make_schedule:
        if not args.spec:
            p.error("--make-schedule needs --spec")
    else:
        if not args.apps or not args.schedule:
            p.error("--apps and --schedule are required (or --spec with --make-schedule)")
        if not args.print_plan and not args.out:
            p.error("--out is required for a real run")
    return args


def plan_text(apps: Mapping[str, TrialApp], plan: Plan, env: Env, args: argparse.Namespace) -> str:
    used = []
    for t in plan.trials:
        if t.program is not None and t.program not in used:
            used.append(t.program)
    n_control = sum(1 for t in plan.trials if t.kind == "control")
    lines = ["run_trials plan: %d trials (%d programs, %d controls)" % (len(plan.trials), len(used), n_control), "programs:"]
    placeholders = RA.find_placeholders({n: a.app for n, a in apps.items()}, used)
    for n in used:
        a = apps[n]
        line = "  %-6s expect=%-12s kind=%-3s peak_mem=%.1f%%  argv=%s" % (n, a.expected_comm, a.kind, a.expected_peak_mem_pct,
                                                                         json.dumps(RA.redact_argv(a.app)))
        if n in placeholders:
            line += "  [PLACEHOLDER: a real run is refused until this is replaced]"
        lines.append(line)
    lines.append("trials:")
    for t in plan.trials:
        lines.append("  %2d. %-14s %s" % (t.index + 1, t.id, "control (nothing launched)" if t.kind == "control" else "program " + str(t.program)))
    w, b = worst_case_s(plan), best_case_s(plan)
    lines.append("opening %g s; per trial: pre %g s + run %g s + rest until within %g C of the baseline for %g s (cap %g s)"
                 % (plan.opening_s, plan.pre_s, plan.run_s, plan.rest_band_c, plan.rest_stable_s, plan.rest_cap_s))
    lines.append("worst case %.0f s (%d h %02d min); best case %.0f s (%.0f min); hard cap %d s"
                 % (w, w // 3600, (w % 3600) // 60, b, b / 60.0, HARD_MAX_TOTAL_S))
    lines.append("guard stops everything at %g C or %g %% memory used; unreadable 10 checks in a row also stops; program reserve %g MiB"
                 % (args.max_temp_c, args.max_mem_pct, args.reserve_mib))
    temp, mem = env.read_temp_c(), env.read_mem_pct()
    lines.append("now: temperature %s; memory used %s" % ("unavailable here" if temp is None else "%.3f C" % temp,
                                                         "unavailable here" if mem is None else "%.2f %%" % mem))
    if placeholders:
        lines.append("PLACEHOLDERS in: %s" % ", ".join(placeholders))
    return "\n".join(lines)


def _make_schedule(args: argparse.Namespace) -> int:
    try:
        spec_obj, _ = RA.read_json_file(args.spec, "spec file")
        text = schedule_text(build_schedule(spec_obj))
    except ConfigError as exc:
        print("ERROR " + str(exc), file=sys.stderr)
        return 2
    try:
        with open(args.make_schedule, "xb") as handle:
            handle.write(text.encode("utf-8"))
    except FileExistsError:
        print("ERROR the schedule file exists and will not be overwritten: %s" % Path(args.make_schedule).name, file=sys.stderr)
        return 2
    except OSError as exc:
        print("ERROR cannot create the schedule file: %s" % type(exc).__name__, file=sys.stderr)
        return 2
    schedule = json.loads(text)
    print("schedule written: %s" % Path(args.make_schedule).name)
    print("sha256 %s" % sha256_text(text))
    print("%d trials, worst case %s s, best case %s s" % (len(schedule["trials"]), schedule["worst_case_s"], schedule["best_case_s"]))
    return 0


def main(argv: Optional[Sequence[str]] = None, *, env: Optional[Env] = None, install_signals: Optional[bool] = None,
         environ: Optional[Mapping[str, str]] = None) -> int:
    args = _parse_args(argv)
    if args.make_schedule:
        return _make_schedule(args)
    real = env is None
    if install_signals is None:
        install_signals = real
    try:
        apps_obj, apps_sha = RA.read_json_file(args.apps, "apps file")
        schedule_obj, schedule_sha = RA.read_json_file(args.schedule, "schedule file")
        apps = parse_apps_obj(apps_obj)
        plan = parse_schedule_obj(schedule_obj, apps)
    except ConfigError as exc:
        print("ERROR " + str(exc), file=sys.stderr)
        return 2
    if env is None:
        if not _is_linux() and not args.print_plan:
            print("ERROR run_trials runs on Linux only (process groups, signals, /proc, /sys)", file=sys.stderr)
            return 2
        env = real_env()
    if args.print_plan:
        print(plan_text(apps, plan, env, args))
        return 0
    used = sorted({t.program for t in plan.trials if t.program})
    placeholders = RA.find_placeholders({n: a.app for n, a in apps.items()}, used)
    if placeholders:
        print("ERROR the programs %s still contain a placeholder such as <COMMAND_FOR_A1>; a real run needs the real commands"
              % ", ".join(placeholders), file=sys.stderr)
        return 2
    out = Path(args.out)
    if out.exists():
        print("ERROR the output file exists and will not be overwritten: %s" % out.name, file=sys.stderr)
        return 2
    runner = Runner(plan, apps, lambda e: None, env, max_temp_c=args.max_temp_c, max_mem_pct=args.max_mem_pct,
                    reserve_mib=args.reserve_mib, environ=environ, meta={"apps_sha256": apps_sha, "schedule_sha256": schedule_sha})
    refusals = runner.preflight()                       # before the log is created: a refused run leaves no file
    if refusals:
        print("REFUSED " + "; ".join(refusals), file=sys.stderr)
        return 3
    try:
        handle = open(out, "x", encoding="utf-8")
    except FileExistsError:
        print("ERROR the output file exists and will not be overwritten: %s" % out.name, file=sys.stderr)
        return 2
    except OSError as exc:
        print("ERROR cannot create the output file: %s" % type(exc).__name__, file=sys.stderr)
        return 2

    def emit(event: Dict[str, Any]) -> None:
        handle.write(json.dumps(event, separators=(",", ":"), allow_nan=False) + "\n")
        handle.flush()
        if event["type"] in ("trial_end", "guard_stop", "end"):
            try:
                os.fsync(handle.fileno())
            except OSError:
                pass

    runner.emit = emit
    if real:
        set_process_name(PROGRAM_NAME)
    previous: Dict[Any, Any] = {}
    if install_signals:
        names = ["SIGINT", "SIGTERM"] + (["SIGHUP"] if hasattr(signal, "SIGHUP") else [])
        for name in names:
            sig = getattr(signal, name)
            previous[sig] = signal.signal(sig, lambda signum, frame: runner.request_stop(signal.Signals(signum).name))
    try:
        reason = runner.run()
    except SafetyRefusal as exc:                        # a reading changed between the two preflight checks
        print("REFUSED " + str(exc), file=sys.stderr)
        return 3
    finally:
        for sig, handler in previous.items():
            signal.signal(sig, handler)
        handle.close()
    print("run_trials finished: %s (log %s)" % (reason, out.name), file=sys.stderr)
    return 0 if reason == "completed" else 1


if __name__ == "__main__":
    sys.exit(main())
