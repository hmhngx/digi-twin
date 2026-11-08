#!/usr/bin/env python3
"""
Pi-side application runner for the application-level session (notes/PI_APPS_SESSION_RULES_*.md). Linux only for a
real run, standard library only, no network. Python 3.7 syntax and library calls only.

    python3 pi/run_apps.py --apps APPS.json --schedule SCHEDULE.json --print-plan
    python3 pi/run_apps.py --apps APPS.json --schedule SCHEDULE.json --out apps_<name>.jsonl [--max-temp-c 75]

WHAT IT IS FOR. It starts real programs ("apps") in the order and for the durations of a schedule and logs exactly
when each one started and stopped, so that the receiver's CPU, memory and temperature readings can be read against a
known list of what was running. It does NOT control how much CPU or memory an app uses: the load an app produces is
whatever the app does, and is measured by the sender, not by this tool.

APPS FILE. {"apps": {"A1": {"argv": ["prog", "arg"], "cwd": "...", "env_extra": {"NAME": "value"},
"secret_args": [1], "mem_estimate_mib": 50}, ...}}. `argv` is a LIST of strings and is never given to a shell.
Optional: `cwd`; `env_extra` (non-secret values only; a name that looks like a token, secret, password, credential or
key is refused, and PI_SHARED_TOKEN is removed from the environment the apps inherit); `secret_args` (indexes into
argv whose values are replaced by <REDACTED> in --print-plan and in the log); `mem_estimate_mib` (default 0: how much
memory the app is expected to add, used only by the memory check). An argv, cwd or env value that still contains a
placeholder such as <COMMAND_FOR_A1> is refused by a real run (--print-plan still prints it).

SCHEDULE FILE. {"phases": [{"name": "...", "kind": "idle" | "apps", "duration_s": N, "apps": ["A1", ...]}, ...]}.
An idle phase lists no apps; an apps phase lists at least one; a phase may not list the same app twice; an unknown
app name is an error before anything starts; phase names are unique.

BEHAVIOUR. For each phase the listed apps are started one after the other (each in its own session, so a terminal
signal cannot reach it; stdin, stdout and stderr are /dev/null), the tool waits duration_s counted from the phase_start
record, then stops them: SIGTERM to each app's whole process group, up to 5 s of grace, then SIGKILL to any group that
still has members, and records the return codes. An app that exits by itself before its phase ends is logged and NOT
restarted. An app that detaches (its first process exits and children keep running) is logged as exited_early while
its children run on until the phase ends; apps that leave their process group (setsid) are not reached at all.

SAFETY (first-class).
  * Thermal guard: the SoC temperature (/sys/class/thermal/thermal_zone0/temp) is read about once a second in EVERY
    phase. At or above --max-temp-c (default 80, can only be lowered) the tool logs a guard_stop record with the
    reading, stops every running app and ENDS THE WHOLE SCHEDULE (end reason guard_stop). 80 C is where the Pi 3 B+
    starts progressive throttling (spec section 11). This is a safety stop, not a measurement threshold. If the
    temperature cannot be read at the start, or is already at or above the limit, nothing is started (exit 3, no
    log file). If it becomes unreadable during the run a warning is logged once and the guard is blind from then on.
    The thermal file cannot be redirected from the command line.
  * Memory: before EACH app starts, MemAvailable (/proc/meminfo) minus the app's mem_estimate_mib must leave at least
    --reserve-mib (default 200, can only be raised). Otherwise the app is NOT started (app_skipped, reason low_memory)
    and the phase goes on with the other apps. An unreadable /proc/meminfo skips the app the same way. The check
    sees memory as it is when the app is about to start, not what an app started a moment before will still allocate.
  * Hard cap: a schedule whose total duration exceeds 7200 s is refused (error, nothing starts).
  * SIGINT, SIGTERM and SIGHUP (a dropped SSH session) stop every app and write the end record; they are noticed
    within one 0.2 s slice. A second signal forces nothing; only SIGKILL does, and SIGKILL of this tool leaves the
    apps running (they are in their own sessions): check with pgrep afterwards. Because this tool installs its own
    SIGHUP handler, `nohup` does not make a run survive a dropped session.
  * The output file is created exclusively (mode "x") and never overwritten.
  * Nothing is printed about the environment, and no network is used.

EVENT LOG (JSONL, one object per line, flushed per line). Times are the Pi clock: t_epoch_ms (wall) and t_mono_ns
(monotonic). The names follow pi/stimulus.py, so scripts/fit_pi_thermal_formula.py load_stimulus() reads this log
(phase_start / phase_end with `name`, `kind`, `level`; `start` and `end`).
  start        format, order (phase names), apps_defined (name -> redacted argv, env_keys, mem_estimate_mib; only the
               apps the schedule uses), total_s, n_cpus, reserve_mib, max_temp_c, temp_c_at_start,
               mem_available_kib_at_start, apps_sha256, schedule_sha256
  phase_start  index, name, kind, level (the number of apps listed), duration_s, apps (the listed names)
  app_start    phase, index, name, pid, mem_available_kib_at_start
  app_skipped  phase, index, name, reason (low_memory | spawn_failed), detail, mem_available_kib, reserve_mib
  app_stop     phase, index, name, pid, returncode, stopped_by (duration | guard | signal | exited_early | error)
  guard_stop   phase, index, reading_c, max_temp_c
  warning      message (the guard went blind)
  phase_end    index, name, kind, level, status (completed | interrupted | error), apps (listed), apps_started,
               apps_skipped, wall_s, stop_requested_t_epoch_ms and stop_requested_t_mono_ns (the instant SIGTERM was
               sent, which is phase_start + duration_s unless the phase was cut short; t_epoch_ms of phase_end itself
               is later by the time the apps took to stop)
  end          reason and status (the same value: completed | guard_stop | SIGINT | SIGTERM | SIGHUP | error),
               phases_completed

Exit codes: 0 completed; 1 stopped early (guard_stop or a signal); 2 bad arguments, apps, schedule, platform,
placeholder or an existing output file; 3 a safety refusal before anything started.

Nothing in this file has run on the Pi: process groups, signals and the thermal and memory readers there are
UNVERIFIED.
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import math
import os
import re
import signal
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, NamedTuple, Optional

KINDS = ("idle", "apps")
FORMAT = 1
SLICE_S = 0.2             # longest uninterrupted sleep while waiting, so a stop request is seen within this long
POLL_S = 0.1              # polling step while apps are being stopped
TERM_GRACE_S = 5.0        # SIGTERM first, SIGKILL after this long
KILL_WAIT_S = 2.0         # how long to wait for a SIGKILLed leader to be reaped
DEFAULT_RESERVE_MIB = 200
DEFAULT_MAX_TEMP_C = 80.0
HARD_MAX_TOTAL_S = 7200   # two hours: no schedule may exceed this
MAX_PHASES = 500
THERMAL_CHECK_S = 1.0
THERMAL_PATH = "/sys/class/thermal/thermal_zone0/temp"
MEMINFO_PATH = "/proc/meminfo"
REDACTED = "<REDACTED>"
DROPPED_ENV = ("PI_SHARED_TOKEN",)
SECRET_ENV_NAME = re.compile(r"token|secret|passw|credential|api_?key|private_?key", re.IGNORECASE)
ENV_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
PLACEHOLDER = re.compile(r"<[A-Z][A-Z0-9_]*>")


class ConfigError(ValueError):
    """The apps file or the schedule file is not acceptable."""


class SafetyRefusal(Exception):
    """Starting would be unsafe; nothing was started."""


class AppDef(NamedTuple):
    name: str
    argv: List[str]
    cwd: Optional[str] = None
    env_extra: Optional[Dict[str, str]] = None
    secret_args: Optional[List[int]] = None
    mem_estimate_mib: float = 0


class Phase(NamedTuple):
    name: str
    kind: str
    duration_s: float
    apps: List[str]


class Env(NamedTuple):
    """Everything that touches the machine, injectable so the logic runs without a Pi."""

    now_ms: Callable[[], int]
    mono_ns: Callable[[], int]
    sleep: Callable[[float], None]
    read_mem_available_kib: Callable[[], Optional[int]]
    read_temp_c: Callable[[], Optional[float]]
    spawn: Callable[[AppDef, Dict[str, str]], Any]
    n_cpus: int


# --------------------------------------------------------------------------
# Reading and checking the two files
# --------------------------------------------------------------------------
def _is_number(x: Any) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _reject_constant(name: str) -> Any:
    raise ValueError("non-finite constant %s" % name)


def _no_duplicate_keys(pairs: List[Any]) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for key, value in pairs:
        if key in out:
            raise ValueError("duplicate key %r" % key)
        out[key] = value
    return out


def read_json_file(path: Any, label: str):
    """(parsed object, sha256 of the file's bytes). Raises ConfigError."""
    try:
        with open(path, "rb") as handle:
            raw = handle.read()
    except OSError as exc:
        raise ConfigError("cannot read the %s: %s" % (label, type(exc).__name__))
    try:
        obj = json.loads(raw.decode("utf-8"), parse_constant=_reject_constant, object_pairs_hook=_no_duplicate_keys)
    except (UnicodeDecodeError, ValueError) as exc:
        raise ConfigError("the %s is not valid JSON: %s" % (label, exc))
    return obj, hashlib.sha256(raw).hexdigest()


def parse_apps(obj: Any) -> Dict[str, AppDef]:
    if not isinstance(obj, dict) or not isinstance(obj.get("apps"), dict) or not obj["apps"]:
        raise ConfigError('the apps file must be an object {"apps": {"<name>": {"argv": [...]}, ...}} with at least one app')
    if set(obj) != {"apps"}:
        raise ConfigError("the apps file has keys other than 'apps': %s" % ", ".join(sorted(k for k in obj if k != "apps")))
    allowed = {"argv", "cwd", "env_extra", "secret_args", "mem_estimate_mib"}
    out: Dict[str, AppDef] = {}
    for name, raw in obj["apps"].items():
        where = "app %r" % name
        if not isinstance(name, str) or not name:
            raise ConfigError("an app name must be a non-empty string")
        if not isinstance(raw, dict):
            raise ConfigError(where + ": not an object")
        extra = sorted(set(raw) - allowed)
        if extra:
            raise ConfigError("%s: unknown key(s) %s" % (where, ", ".join(extra)))
        argv = raw.get("argv")
        if isinstance(argv, str):
            raise ConfigError(where + ": argv must be a list of strings, not a shell string")
        if not isinstance(argv, list) or not argv or not all(isinstance(x, str) for x in argv):
            raise ConfigError(where + ": argv must be a non-empty list of strings")
        if not argv[0]:
            raise ConfigError(where + ": argv[0] (the program) must not be empty")
        if any("\0" in x for x in argv):
            raise ConfigError(where + ": argv must not contain a NUL character")
        cwd = raw.get("cwd")
        if cwd is not None and (not isinstance(cwd, str) or not cwd or "\0" in cwd):
            raise ConfigError(where + ": cwd must be a non-empty string")
        env_extra = raw.get("env_extra", {})
        if not isinstance(env_extra, dict):
            raise ConfigError(where + ": env_extra must be an object of strings")
        for key, value in env_extra.items():
            if not ENV_NAME.match(key):
                raise ConfigError("%s: env_extra name %r is not a valid variable name" % (where, key))
            if SECRET_ENV_NAME.search(key):
                raise ConfigError("%s: env_extra name %r looks like a secret; env_extra takes non-secret values only" % (where, key))
            if not isinstance(value, str) or "\0" in value:
                raise ConfigError("%s: env_extra value of %r must be a string" % (where, key))
        secret = raw.get("secret_args", [])
        if (not isinstance(secret, list) or any(isinstance(i, bool) or not isinstance(i, int) for i in secret)
                or any(i < 0 or i >= len(argv) for i in secret) or len(set(secret)) != len(secret)):
            raise ConfigError(where + ": secret_args must be a list of distinct indexes into argv")
        est = raw.get("mem_estimate_mib", 0)
        if not _is_number(est) or not math.isfinite(est) or est < 0:
            raise ConfigError(where + ": mem_estimate_mib must be a number of at least 0")
        out[name] = AppDef(name, list(argv), cwd, dict(env_extra), list(secret), est)
    return out


def parse_schedule(obj: Any, apps: Mapping[str, AppDef]) -> List[Phase]:
    if not isinstance(obj, dict) or not isinstance(obj.get("phases"), list) or not obj["phases"]:
        raise ConfigError('the schedule must be an object {"phases": [...]} with at least one phase')
    if set(obj) != {"phases"}:
        raise ConfigError("the schedule has keys other than 'phases'")
    if len(obj["phases"]) > MAX_PHASES:
        raise ConfigError("more than %d phases" % MAX_PHASES)
    out: List[Phase] = []
    seen = set()
    for i, raw in enumerate(obj["phases"]):
        where = "phase %d" % (i + 1)
        if not isinstance(raw, dict):
            raise ConfigError(where + ": not an object")
        extra = sorted(set(raw) - {"name", "kind", "duration_s", "apps"})
        if extra:
            raise ConfigError("%s: unknown key(s) %s" % (where, ", ".join(extra)))
        name, kind, duration, names = raw.get("name"), raw.get("kind"), raw.get("duration_s"), raw.get("apps")
        if not isinstance(name, str) or not name:
            raise ConfigError(where + ": name must be a non-empty string")
        if name in seen:
            raise ConfigError(where + ": duplicate name %r" % name)
        seen.add(name)
        where = "%s (%s)" % (where, name)
        if kind not in KINDS:
            raise ConfigError("%s: kind must be one of %s" % (where, ", ".join(KINDS)))
        if not _is_number(duration) or not math.isfinite(duration) or not duration > 0:
            raise ConfigError(where + ": duration_s must be a number greater than 0")
        if not isinstance(names, list) or not all(isinstance(x, str) for x in names):
            raise ConfigError(where + ": apps must be a list of app names (an empty list for an idle phase)")
        if kind == "idle" and names:
            raise ConfigError(where + ": an idle phase lists no apps")
        if kind == "apps" and not names:
            raise ConfigError(where + ": an apps phase lists at least one app")
        if len(set(names)) != len(names):
            raise ConfigError(where + ": lists the same app twice")
        unknown = [n for n in names if n not in apps]
        if unknown:
            raise ConfigError("%s: unknown app name(s) %s" % (where, ", ".join(repr(n) for n in unknown)))
        out.append(Phase(name, kind, duration, list(names)))
    return out


def total_duration(plan: List[Phase]) -> float:
    return sum(p.duration_s for p in plan)


def check_total(plan: List[Phase]) -> None:
    total = total_duration(plan)
    if not total <= HARD_MAX_TOTAL_S:  # written so that a NaN total fails too
        raise ConfigError("the schedule lasts %.0f s, more than the hard cap of %d s" % (total, HARD_MAX_TOTAL_S))


def used_app_names(plan: List[Phase]) -> List[str]:
    seen: List[str] = []
    for p in plan:
        for n in p.apps:
            if n not in seen:
                seen.append(n)
    return seen


def redact_argv(app: AppDef) -> List[str]:
    secret = set(app.secret_args or [])
    return [REDACTED if i in secret else x for i, x in enumerate(app.argv)]


def find_placeholders(apps: Mapping[str, AppDef], names: List[str]) -> List[str]:
    """Names of the apps whose argv, cwd or env_extra values still contain a placeholder like <COMMAND_FOR_A1>."""
    found = []
    for n in names:
        a = apps[n]
        texts = list(a.argv) + ([a.cwd] if a.cwd else []) + list((a.env_extra or {}).values())
        if any(PLACEHOLDER.search(t) for t in texts):
            found.append(n)
    return found


def child_env(base: Mapping[str, str], extra: Optional[Mapping[str, str]]) -> Dict[str, str]:
    """The environment an app gets: the runner's own, without the sender's token, plus the app's env_extra."""
    env = dict(base)
    for name in DROPPED_ENV:
        env.pop(name, None)
    env.update(extra or {})
    return env


def mem_verdict(available_kib: Optional[int], estimate_mib: float, reserve_mib: float) -> Optional[str]:
    """None if the app may start, else the reason it may not."""
    if available_kib is None:
        return "MemAvailable cannot be read, so the start cannot be checked"
    left_mib = available_kib / 1024.0 - estimate_mib
    if left_mib < reserve_mib:
        return "MemAvailable is %.0f MiB, so an app estimated at %.0f MiB would leave %.0f MiB, under the %.0f MiB reserve" % (
            available_kib / 1024.0, estimate_mib, left_mib, reserve_mib)
    return None


def plan_text(apps: Mapping[str, AppDef], plan: List[Phase], env: Env, reserve_mib: float, max_temp_c: float) -> str:
    used = used_app_names(plan)
    lines = ["run_apps plan: %d phases, %d apps used" % (len(plan), len(used)), "apps (argv as given, as a JSON list):"]
    placeholders = find_placeholders(apps, used)
    for n in used:
        a = apps[n]
        line = "  %-8s argv=%s  cwd=%s  env_keys=%s  mem_estimate_mib=%g" % (
            n, json.dumps(redact_argv(a)), "set" if a.cwd else "none", json.dumps(sorted(a.env_extra or {})), a.mem_estimate_mib)
        if n in placeholders:
            line += "  [PLACEHOLDER: a real run is refused until this is replaced]"
        lines.append(line)
    lines.append("phases:")
    for i, p in enumerate(plan, 1):
        what = "idle" if p.kind == "idle" else "apps %s (%d running)" % (", ".join(p.apps), len(p.apps))
        lines.append("  %2d. %-16s %-34s %g s" % (i, p.name, what, p.duration_s))
    total = total_duration(plan)
    lines.append("total %g s (%.1f min); hard cap %d s; guard stops everything at %g C; memory reserve %g MiB"
                 % (total, total / 60.0, HARD_MAX_TOTAL_S, max_temp_c, reserve_mib))
    available = env.read_mem_available_kib()
    temp = env.read_temp_c()
    lines.append("now: MemAvailable %s; temperature %s"
                 % ("unavailable here" if available is None else "%.0f MiB" % (available / 1024.0),
                    "unavailable here" if temp is None else "%.3f C" % temp))
    if placeholders:
        lines.append("PLACEHOLDERS in: %s" % ", ".join(placeholders))
    return "\n".join(lines)


# --------------------------------------------------------------------------
# Machine access
# --------------------------------------------------------------------------
def _read_kib(path: str, key: str) -> Optional[int]:
    try:
        with open(path, "r", encoding="utf-8") as handle:
            for line in handle:
                if line.startswith(key + ":"):
                    return int(line.split()[1])
    except (OSError, ValueError, IndexError):
        return None
    return None


def _read_temp_c(path: str = THERMAL_PATH) -> Optional[float]:
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return int(handle.read().strip()) / 1000.0
    except (OSError, ValueError):
        return None


class RealProc:  # pragma: no cover - needs a real Linux
    """A started app. It leads its own session and process group, so signals go to the whole group."""

    def __init__(self, popen: Any):
        self._popen = popen
        self.pid = popen.pid

    def poll(self) -> Optional[int]:
        return self._popen.poll()

    def _signal_group(self, sig: int) -> None:
        try:
            os.killpg(self.pid, sig)
        except (ProcessLookupError, PermissionError):
            pass

    def terminate(self) -> None:
        self._signal_group(signal.SIGTERM)

    def kill(self) -> None:
        self._signal_group(signal.SIGKILL)

    def group_alive(self) -> bool:
        self._popen.poll()  # reap the leader if it has exited: its zombie would keep the group "alive"
        try:
            os.killpg(self.pid, 0)
        except ProcessLookupError:
            return False
        except PermissionError:
            return True
        return True


def real_spawn(app: AppDef, environ: Dict[str, str]) -> RealProc:  # pragma: no cover - needs a real Linux
    popen = subprocess.Popen(list(app.argv), cwd=app.cwd, env=environ, shell=False, close_fds=True,
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             start_new_session=True)
    return RealProc(popen)


def real_env(thermal_path: str = THERMAL_PATH, meminfo_path: str = MEMINFO_PATH) -> Env:
    try:
        n_cpus = len(os.sched_getaffinity(0))
    except AttributeError:
        n_cpus = os.cpu_count() or 1
    return Env(
        now_ms=lambda: time.time_ns() // 1_000_000,
        mono_ns=time.monotonic_ns,
        sleep=time.sleep,
        read_mem_available_kib=lambda: _read_kib(meminfo_path, "MemAvailable"),
        read_temp_c=lambda: _read_temp_c(thermal_path),
        spawn=real_spawn,
        n_cpus=n_cpus,
    )


def open_exclusive(path: Any):
    """Create the file; raises FileExistsError instead of overwriting."""
    return open(path, "x", encoding="utf-8")


# --------------------------------------------------------------------------
# The run
# --------------------------------------------------------------------------
class _Running:
    __slots__ = ("name", "proc", "pid")

    def __init__(self, name: str, proc: Any):
        self.name, self.proc, self.pid = name, proc, getattr(proc, "pid", None)


class Runner:
    def __init__(self, plan: List[Phase], apps: Mapping[str, AppDef], emit: Callable[[Dict[str, Any]], None], env: Env, *,
                 reserve_mib: float = DEFAULT_RESERVE_MIB, max_temp_c: float = DEFAULT_MAX_TEMP_C,
                 environ: Optional[Mapping[str, str]] = None, meta: Optional[Mapping[str, Any]] = None):
        self.plan, self.apps, self.emit, self.env = plan, apps, emit, env
        self.reserve_mib, self.max_temp_c = reserve_mib, max_temp_c
        self.environ = dict(os.environ if environ is None else environ)
        self.meta = dict(meta or {})
        self._stop_reason: Optional[str] = None
        self._thermal_blind = False
        self._next_temp_ns: Optional[int] = None

    # -- control -------------------------------------------------------------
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

    # -- safety --------------------------------------------------------------
    def preflight(self) -> List[str]:
        temp = self.env.read_temp_c()
        if temp is None:
            return ["the SoC temperature cannot be read, so the thermal guard cannot work"]
        if temp >= self.max_temp_c:
            return ["the SoC temperature is %.3f C, at or above the %g C limit" % (temp, self.max_temp_c)]
        return []

    def _check_temp(self, index: int, phase_name: str) -> None:
        temp = self.env.read_temp_c()
        if temp is None:
            if not self._thermal_blind:
                self._thermal_blind = True
                self.emit(self._stamp({"type": "warning", "message": "the temperature became unreadable during the run: "
                                                                      "the thermal guard is blind from now on"}))
            return
        if temp >= self.max_temp_c:
            self.emit(self._stamp({"type": "guard_stop", "phase": phase_name, "index": index, "reading_c": temp,
                                   "max_temp_c": self.max_temp_c}))
            self.request_stop("guard_stop")

    # -- one phase -----------------------------------------------------------
    def _start_apps(self, index: int, p: Phase, running: List[_Running], started: List[str], skipped: List[str]) -> None:
        for name in p.apps:
            if self._stop_reason is not None:
                return
            app = self.apps[name]
            available = self.env.read_mem_available_kib()
            reason = mem_verdict(available, app.mem_estimate_mib, self.reserve_mib)
            if reason is not None:
                skipped.append(name)
                self.emit(self._stamp({"type": "app_skipped", "phase": p.name, "index": index, "name": name,
                                       "reason": "low_memory", "detail": reason, "mem_available_kib": available,
                                       "reserve_mib": self.reserve_mib}))
                continue
            try:
                proc = self.env.spawn(app, child_env(self.environ, app.env_extra))
            except (OSError, ValueError) as exc:
                skipped.append(name)
                self.emit(self._stamp({"type": "app_skipped", "phase": p.name, "index": index, "name": name,
                                       "reason": "spawn_failed", "detail": type(exc).__name__, "mem_available_kib": available,
                                       "reserve_mib": self.reserve_mib}))
                continue
            running.append(_Running(name, proc))
            started.append(name)
            self.emit(self._stamp({"type": "app_start", "phase": p.name, "index": index, "name": name,
                                   "pid": getattr(proc, "pid", None), "mem_available_kib_at_start": available}))

    def _log_stop(self, ra: _Running, p: Phase, index: int, returncode: Optional[int], by: str) -> None:
        self.emit(self._stamp({"type": "app_stop", "phase": p.name, "index": index, "name": ra.name, "pid": ra.pid,
                               "returncode": returncode, "stopped_by": by}))

    def _poll_early_exits(self, p: Phase, index: int, running: List[_Running], finished: List[_Running]) -> None:
        for ra in list(running):
            code = ra.proc.poll()
            if code is not None:
                running.remove(ra)
                finished.append(ra)
                self._log_stop(ra, p, index, code, "exited_early")

    def _wait(self, deadline_ns: int, p: Phase, index: int, running: List[_Running], finished: List[_Running]) -> None:
        while self._stop_reason is None:
            now = self.env.mono_ns()
            if now >= deadline_ns:
                return
            self._poll_early_exits(p, index, running, finished)
            if self._next_temp_ns is None or now >= self._next_temp_ns:
                self._check_temp(index, p.name)
                self._next_temp_ns = now + int(THERMAL_CHECK_S * 1e9)
                if self._stop_reason is not None:
                    return
            self.env.sleep(min(SLICE_S, max(0.0, (deadline_ns - now) / 1e9)))

    def _stop_apps(self, p: Phase, index: int, running: List[_Running], finished: List[_Running], by: str) -> None:
        """SIGTERM to every group (also the groups of apps that exited by themselves, to reach strays), a grace
        period, SIGKILL to any group that still has members, then the return codes."""
        leaders = list(running)
        for ra in leaders:
            code = ra.proc.poll()
            if code is not None:  # exited between the last poll and now
                running.remove(ra)
                finished.append(ra)
                self._log_stop(ra, p, index, code, "exited_early")
        everyone = list(running) + list(finished)
        for ra in everyone:
            ra.proc.terminate()
        deadline = self.env.mono_ns() + int(TERM_GRACE_S * 1e9)
        while any(ra.proc.group_alive() for ra in everyone) and self.env.mono_ns() < deadline:
            self.env.sleep(POLL_S)
        for ra in everyone:
            if ra.proc.group_alive():
                ra.proc.kill()
        deadline = self.env.mono_ns() + int(KILL_WAIT_S * 1e9)
        while any(ra.proc.poll() is None for ra in running) and self.env.mono_ns() < deadline:
            self.env.sleep(POLL_S)
        for ra in list(running):
            self._log_stop(ra, p, index, ra.proc.poll(), by)
            running.remove(ra)

    def _run_phase(self, index: int, p: Phase) -> bool:
        """Returns True if the phase ran to its end."""
        began = self._stamp({"type": "phase_start", "index": index, "name": p.name, "kind": p.kind, "level": len(p.apps),
                             "duration_s": p.duration_s, "apps": list(p.apps)})
        self.emit(began)
        t0 = began["t_mono_ns"]
        running: List[_Running] = []
        finished: List[_Running] = []
        skipped: List[str] = []
        started: List[str] = []
        status = "error"
        stop_ms = stop_ns = None
        try:
            self._start_apps(index, p, running, started, skipped)
            self._wait(t0 + int(p.duration_s * 1e9), p, index, running, finished)
            status = "interrupted" if self._stop_reason is not None else "completed"
        finally:
            stop_ms, stop_ns = self.env.now_ms(), self.env.mono_ns()
            self._stop_apps(p, index, running, finished, self._stopped_by() if status != "error" else "error")
            self.emit(self._stamp({"type": "phase_end", "index": index, "name": p.name, "kind": p.kind,
                                   "level": len(p.apps), "status": status, "apps": list(p.apps),
                                   "apps_started": started, "apps_skipped": skipped,
                                   "wall_s": (self.env.mono_ns() - t0) / 1e9,
                                   "stop_requested_t_epoch_ms": stop_ms, "stop_requested_t_mono_ns": stop_ns}))
        return status == "completed"

    def run(self) -> str:
        refusals = self.preflight()
        if refusals:
            raise SafetyRefusal("; ".join(refusals))
        reason = "error"
        completed = 0
        try:
            used = used_app_names(self.plan)
            self.emit(self._stamp({
                "type": "start", "format": FORMAT, "order": [p.name for p in self.plan],
                "apps_defined": {n: {"argv": redact_argv(self.apps[n]), "env_keys": sorted(self.apps[n].env_extra or {}),
                                     "mem_estimate_mib": self.apps[n].mem_estimate_mib} for n in used},
                "total_s": total_duration(self.plan), "n_cpus": self.env.n_cpus, "reserve_mib": self.reserve_mib,
                "max_temp_c": self.max_temp_c, "temp_c_at_start": self.env.read_temp_c(),
                "mem_available_kib_at_start": self.env.read_mem_available_kib(),
                "apps_sha256": self.meta.get("apps_sha256"), "schedule_sha256": self.meta.get("schedule_sha256")}))
            for index, p in enumerate(self.plan):
                if self._stop_reason is not None:
                    break
                if self._run_phase(index, p):
                    completed += 1
            reason = self._stop_reason or "completed"
            return reason
        finally:
            self.emit(self._stamp({"type": "end", "reason": reason, "status": reason, "phases_completed": completed}))


# --------------------------------------------------------------------------
# Command line
# --------------------------------------------------------------------------
def _bounded(low: Optional[float], high: Optional[float], kind=float):
    def parse(text: str):
        try:
            value = kind(text)
        except ValueError:
            raise argparse.ArgumentTypeError("not a number: %r" % text)
        if not math.isfinite(value) or (low is not None and value < low) or (high is not None and value > high):
            raise argparse.ArgumentTypeError("must be between %s and %s" % (low if low is not None else "-inf", high if high is not None else "inf"))
        return value
    return parse


def _parse_args(argv: Optional[List[str]]) -> argparse.Namespace:
    p = argparse.ArgumentParser(prog="run_apps", description="Start real applications on a schedule with a thermal guard (Linux only).")
    p.add_argument("--apps", required=True, help='JSON file {"apps": {"<name>": {"argv": [...]}}}')
    p.add_argument("--schedule", required=True, help='JSON file {"phases": [{name, kind, duration_s, apps}, ...]}')
    p.add_argument("--out", default=None, help="event log (JSONL); created exclusively, never overwritten")
    p.add_argument("--print-plan", action="store_true", help="print the plan and total duration; start nothing, write nothing")
    p.add_argument("--max-temp-c", type=_bounded(1e-9, DEFAULT_MAX_TEMP_C), default=DEFAULT_MAX_TEMP_C,
                   help="thermal guard limit (default 80; can only be lowered)")
    p.add_argument("--reserve-mib", type=_bounded(DEFAULT_RESERVE_MIB, None), default=DEFAULT_RESERVE_MIB,
                   help="MemAvailable that must remain when an app starts (default 200; can only be raised)")
    return p.parse_args(argv)


def main(argv: Optional[List[str]] = None, *, env: Optional[Env] = None, install_signals: Optional[bool] = None,
         environ: Optional[Mapping[str, str]] = None) -> int:
    args = _parse_args(argv)
    if install_signals is None:
        install_signals = env is None  # real signals only in a real run
    try:
        apps_obj, apps_sha = read_json_file(args.apps, "apps file")
        schedule_obj, schedule_sha = read_json_file(args.schedule, "schedule file")
        apps = parse_apps(apps_obj)
        plan = parse_schedule(schedule_obj, apps)
        check_total(plan)
    except ConfigError as exc:
        print("ERROR " + str(exc), file=sys.stderr)
        return 2
    if env is None:
        if not sys.platform.startswith("linux") and not args.print_plan:
            print("ERROR run_apps runs on Linux only (process groups, signals, /proc, /sys)", file=sys.stderr)
            return 2
        env = real_env()
    if args.print_plan:
        print(plan_text(apps, plan, env, args.reserve_mib, args.max_temp_c))
        return 0
    placeholders = find_placeholders(apps, used_app_names(plan))
    if placeholders:
        print("ERROR the apps %s still contain a placeholder such as <COMMAND_FOR_A1>; a real run needs the real commands"
              % ", ".join(placeholders), file=sys.stderr)
        return 2

    out = Path(args.out) if args.out else Path("apps_%s.jsonl" % datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ"))
    if out.exists():
        print("ERROR the output file exists and will not be overwritten: %s" % out, file=sys.stderr)
        return 2
    runner = Runner(plan, apps, lambda e: None, env, reserve_mib=args.reserve_mib, max_temp_c=args.max_temp_c,
                    environ=environ, meta={"apps_sha256": apps_sha, "schedule_sha256": schedule_sha})
    refusals = runner.preflight()  # before the log is created: a refused run leaves no file
    if refusals:
        print("REFUSED " + "; ".join(refusals), file=sys.stderr)
        return 3
    try:
        handle = open_exclusive(out)
    except FileExistsError:
        print("ERROR the output file exists and will not be overwritten: %s" % out, file=sys.stderr)
        return 2

    def emit(event: Dict[str, Any]) -> None:
        handle.write(json.dumps(event, separators=(",", ":")) + "\n")
        handle.flush()
        if event["type"] in ("phase_end", "end", "guard_stop"):
            try:
                os.fsync(handle.fileno())
            except OSError:
                pass

    runner.emit = emit
    previous = {}
    if install_signals:
        for sig in [signal.SIGINT, signal.SIGTERM] + ([signal.SIGHUP] if hasattr(signal, "SIGHUP") else []):
            previous[sig] = signal.signal(sig, lambda signum, frame: runner.request_stop(signal.Signals(signum).name))
    try:
        reason = runner.run()
    except SafetyRefusal as exc:  # the temperature changed between the two preflight checks
        print("REFUSED " + str(exc), file=sys.stderr)
        return 3
    finally:
        for sig, handler in previous.items():
            signal.signal(sig, handler)
        handle.close()
    print("run_apps finished: %s (log %s)" % (reason, out), file=sys.stderr)
    return 0 if reason == "completed" else 1


if __name__ == "__main__":
    sys.exit(main())
