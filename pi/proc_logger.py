#!/usr/bin/env python3
"""
Standalone local logger around pi/proc_sampler.py (Stage A of notes/PI_PROC_SAMPLER_DESIGN_2026-11-10.md, D13).

    python3 pi/proc_logger.py --out proc_<name>.jsonl [--duration 3600] [--interval 3.0] [--top-n 5] [--hw]
    python3 pi/proc_logger.py --selftest

Writes one JSON object per line to a LOCAL file on the machine it runs on: no network, no token, no firewall rule, no
receiver, no Ditto. Needs only this file and pi/proc_sampler.py in the same directory. Standard library only, Python 3.9
syntax. A real run needs Linux (it reads /proc and /sys); --selftest does not read the real ones.

RECORDS. start (options, core count, MemTotal, clock tick rate, page size, own pid, whether vcgencmd was found, Python
version, sha256 of the two source files; never the output path), sample (see the design note, section 4), end (reason,
number of samples). Times are the Pi clock: t_epoch_ms (wall) and t_mono_ns (monotonic), the same two names the runner
uses, so the logs can be joined. The file is created exclusively and never overwritten; every line is flushed, and the
file is fsynced every 10 lines and at the end.

TIMING. A monotonic grid like the sender's: the next cycle is due `interval` after the previous one was due; a cycle that
runs late is followed by the next one at once, never by a burst of catch-up cycles. `--duration` runs the cycles whose
scheduled start is inside it. Ctrl+C, SIGTERM and SIGHUP end the run with an end record.

Exit codes: 0 finished; 1 stopped early by a signal or a failed selftest; 2 bad arguments, not Linux, or an output file
that exists or cannot be created.

Nothing in this file has run on the Pi: everything about /proc, /sys and vcgencmd there is UNVERIFIED-ON-PI.
"""
from __future__ import annotations

import argparse
import hashlib
import math
import os
import signal
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, NamedTuple, Optional, Sequence

sys.path.insert(0, str(Path(__file__).resolve().parent))

import proc_sampler as P  # noqa: E402

DEFAULT_INTERVAL_S = 3.0
SLICE_S = 0.2                    # longest uninterrupted wait, so a stop request is noticed within this long
FSYNC_EVERY = 10
MAX_TOP_N = 20
PROGRAM_NAME = "dtw_logger"
DEFAULT_EXCLUDE_COMMS = ("dtw_runner",)
PR_SET_NAME = 15
LINE_BOUND_BYTES = 1700          # the design note's bound for --top-n 5 with hardware readings on


class Env(NamedTuple):
    """Everything that touches the machine, injectable so the CLI runs without a Pi."""

    clock: Any                                     # .epoch_ns() and .mono_ns()
    sleep: Callable[[float], None]
    sysinfo: P.SysInfo
    self_pid: int
    vcgencmd_path: Optional[str]
    run_vcgencmd: Callable[[str, List[str]], str]
    sync: Callable[[Any], None]


def _is_linux() -> bool:
    return sys.platform.startswith("linux")


def _fsync_handle(handle: Any) -> None:
    try:
        os.fsync(handle.fileno())
    except (OSError, ValueError, AttributeError):
        pass


def set_process_name(name: str, prctl: Optional[Callable[[int, bytes], int]] = None) -> bool:
    """Best effort: give this process a recognisable name (15 bytes at most) so the sampler's list can tell it from other
    python3 processes. Failure is silent. `prctl(option, name_bytes)` is injectable for tests."""
    raw = name.encode("ascii", "replace")[:15]
    try:
        if prctl is None:
            if not _is_linux():
                return False
            import ctypes  # only here, never at module level

            libc = ctypes.CDLL(None, use_errno=True)

            def prctl(option: int, value: bytes) -> int:  # noqa: F811
                return libc.prctl(option, value, 0, 0, 0)

        return prctl(PR_SET_NAME, raw) == 0
    except Exception:
        return False


# --------------------------------------------------------------------------
# The logging loop
# --------------------------------------------------------------------------
class Logger:
    def __init__(self, sampler: Any, handle: Any, clock: Any, sleep: Callable[[float], None], interval_s: float,
                 start_extra: Dict[str, Any], sync: Callable[[Any], None]):
        self.sampler = sampler
        self.handle = handle
        self.clock = clock
        self.sleep = sleep
        self.interval_s = interval_s
        self.start_extra = dict(start_extra)
        self.sync = sync
        self.samples = 0
        self._lines = 0
        self._stop: Optional[str] = None

    def request_stop(self, reason: str) -> None:
        """Safe to call from a signal handler. The first reason wins."""
        if self._stop is None:
            self._stop = reason

    def _stamped(self, kind: str) -> Dict[str, Any]:
        epoch_ms = self.clock.epoch_ns() // 1_000_000
        return {"schema_version": P.SCHEMA_VERSION, "type": kind, "t_utc": P.utc_string(epoch_ms),
                "t_epoch_ms": epoch_ms, "t_mono_ns": self.clock.mono_ns()}

    def _line(self, record: Dict[str, Any]) -> None:
        import json

        self.handle.write(json.dumps(record, separators=(",", ":"), allow_nan=False) + "\n")
        self.handle.flush()
        self._lines += 1
        if self._lines % FSYNC_EVERY == 0:
            self.sync(self.handle)

    def _wait_until(self, due_ns: int) -> None:
        while self._stop is None:
            remaining = due_ns - self.clock.mono_ns()
            if remaining <= 0:
                return
            self.sleep(min(SLICE_S, remaining / 1e9))

    def run(self, count: Optional[int] = None, duration_s: Optional[float] = None) -> str:
        """Returns the end reason: "completed" or the reason given to request_stop. An exception from the sampler or the
        file still gets an end record (reason "error") and is re-raised."""
        start = self._stamped("start")
        start["interval_s"] = self.interval_s
        start.update(self.start_extra)
        self._line(start)
        t0 = self.clock.mono_ns()
        interval_ns = int(round(self.interval_s * 1e9))
        due = t0
        reason = "error"
        try:
            while True:
                if self._stop is not None:
                    reason = self._stop
                    break
                self._line(self.sampler.sample())
                self.samples += 1
                if count is not None and self.samples >= count:
                    reason = "completed"
                    break
                due += interval_ns
                if duration_s is not None and due - t0 >= duration_s * 1e9:
                    reason = "completed"
                    break
                now = self.clock.mono_ns()
                if due <= now:
                    due = now                    # behind schedule: no catch-up burst
                else:
                    self._wait_until(due)
        finally:
            try:
                end = self._stamped("end")
                end["reason"] = reason
                end["samples"] = self.samples
                self._line(end)
                self.sync(self.handle)
            except (OSError, ValueError):
                pass
        return reason


# --------------------------------------------------------------------------
# Selftest: a made-up /proc tree in a temp directory, one real pass through the sampler
# --------------------------------------------------------------------------
class _SelftestClock:
    def __init__(self) -> None:
        self.epoch = 1_794_281_214_000_000_000
        self.mono = 1_000_000_000_000

    def epoch_ns(self) -> int:
        return self.epoch

    def mono_ns(self) -> int:
        return self.mono

    def advance(self, seconds: float) -> None:
        ns = int(round(seconds * 1e9))
        self.epoch += ns
        self.mono += ns


def _stat_line(pid: int, comm: str, state: str, ppid: int, flags: int, utime: int, stime: int, starttime: int) -> str:
    fields: List[Any] = [pid, "(" + comm + ")", state, ppid, pid, pid, 0, -1, flags, 0, 0, 0, 0, utime, stime, 0, 0,
                         20, 0, 1, 0, starttime, 4096 * 100, 2000]
    fields += [0] * (52 - len(fields))
    return " ".join(str(f) for f in fields) + "\n"


def _write_selftest_tree(root: Path, step: int, self_pid: int) -> None:
    """step 0 is the baseline; step 1 adds 3.0 s of made-up activity on 2 cores (capacity 600 ticks, 150 of them busy)."""
    proc, sysd = root / "proc", root / "sys"
    cores = [[100 + 90 * step, 0, 0, 900 + 210 * step, 0, 0, 0, 0, 0, 0],
             [100 + 60 * step, 0, 0, 900 + 240 * step, 0, 0, 0, 0, 0, 0]]
    agg = [sum(c[i] for c in cores) for i in range(10)]
    lines = ["cpu  " + " ".join(map(str, agg))] + ["cpu%d %s" % (n, " ".join(map(str, c))) for n, c in enumerate(cores)]
    files = {proc / "stat": "\n".join(lines) + "\nintr 1\nctxt 1\n",
             proc / "meminfo": "MemTotal:       1000000 kB\nMemAvailable:    600000 kB\n",
             proc / "loadavg": "0.10 0.20 0.30 1/50 999\n",
             sysd / "class" / "thermal" / "thermal_zone0" / "type": "cpu-thermal\n",
             sysd / "class" / "thermal" / "thermal_zone0" / "temp": "45000\n",
             sysd / "devices" / "system" / "cpu" / "cpu0" / "cpufreq" / "scaling_cur_freq": "600000\n"}
    procs = {1: ("init", "S", 0, 0, 5, 5, 10), 2: ("kthreadd", "S", 0, 0x00200000, 0, 0, 20),
             3: ("kworker/0:0", "S", 2, 0x00200000, 0, 100 + 15 * step, 30),
             100: ("a b)c", "R", 1, 0, 1000 + 75 * step, 0, 40), 101: ("defunct", "Z", 1, 0, 3, 3, 50),
             self_pid: ("dtw_logger", "R", 1, 0, 10 + 10 * step, 5 * step, 60)}
    for pid, (comm, state, ppid, flags, utime, stime, starttime) in procs.items():
        text = _stat_line(pid, comm, state, ppid, flags, utime, stime, starttime)
        files[proc / str(pid) / "stat"] = text
        files[proc / str(pid) / "statm"] = "0 0 0 0 0 0 0\n" if state == "Z" else "10000 2000 100 1 0 1900 0\n"
        files[proc / str(pid) / "cmdline"] = "SELFTEST-DECOY\n"          # must never be read
        if pid == self_pid:
            files[proc / "self" / "stat"] = text
    for path, text in files.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))


def run_selftest(out: Callable[[str], None] = print) -> int:
    import json

    failures: List[str] = []
    checks = 0
    seen: List[str] = []

    def check(name: str, ok: bool) -> None:
        nonlocal checks
        checks += 1
        if not ok:
            failures.append(name)

    def recording_read(path: str) -> bytes:
        seen.append(path)
        return P.default_read_bytes(path)

    self_pid = 4242
    with tempfile.TemporaryDirectory(prefix="proc_selftest_") as tmp:
        root = Path(tmp)
        clock = _SelftestClock()
        sampler = P.Sampler(P.Fs(str(root / "proc"), str(root / "sys"), read_bytes=recording_read),
                            P.SysInfo(100, 4096), clock, self_pid=self_pid, top_n=5)
        _write_selftest_tree(root, 0, self_pid)
        first = sampler.sample()
        _write_selftest_tree(root, 1, self_pid)
        clock.advance(3.0)
        rec = sampler.sample()
    top = rec["top"][0] if rec["top"] else {}
    check("first sample is a warmup", first["warmup"] is True and first["cpu_pct"] is None)
    check("overall cpu is 25.0", rec["cpu_pct"] == 25.0)
    check("per-core busy", rec["cores_pct"] == {"0": 30.0, "1": 20.0})
    check("memory is 40.0", rec["mem_pct"] == 40.0)
    check("temperature and frequency", rec["temp_c"] == 45.0 and rec["freq_khz_reported"] == 600000)
    check("name with a space and a parenthesis", top.get("name") == "a_b_c" and top.get("pid") == 100)
    check("per-process share is 12.5", top.get("cpu_pct") == 12.5)
    check("resident memory is 0.8", top.get("rss_pct") == 0.8)
    check("kernel threads are separate", rec["procs"]["n_kthreads"] == 2 and rec["kernel_threads_cpu_pct"] == 2.5)
    check("one ordinary process counted besides the zombie", rec["procs"]["n_total"] == 3 and rec["procs"]["n_zombie"] == 1)
    check("self share", rec["self"]["cpu_pct"] == 2.5)
    parts = sum(e["cpu_pct"] for e in rec["top"]) + (rec["other"]["cpu_pct"] or 0) + (rec["kernel_threads_cpu_pct"] or 0) \
        + (rec["self"]["cpu_pct"] or 0) + (rec["self"]["children_cpu_pct"] or 0) + (rec["unattributed_cpu_pct"] or 0)
    check("shares add up to the overall figure", rec["cpu_pct"] is not None and abs(parts - rec["cpu_pct"]) <= 0.05)
    size = len(json.dumps(rec, separators=(",", ":"), allow_nan=False).encode("utf-8")) + 1
    check("line size under the bound", size <= LINE_BOUND_BYTES)
    check("no decoy file was read", not any("cmdline" in p for p in seen) and "SELFTEST-DECOY" not in json.dumps(rec))
    check("it read only its own temporary tree", bool(seen) and all(Path(p).resolve().is_relative_to(Path(tempfile.gettempdir()).resolve()) for p in seen))
    if failures:
        out("selftest: FAILED: " + "; ".join(failures))
        return 1
    out("selftest: OK (%d checks)" % checks)
    return 0


# --------------------------------------------------------------------------
# Command line
# --------------------------------------------------------------------------
def _finite(value: str) -> float:
    try:
        number = float(value)
    except ValueError:
        raise argparse.ArgumentTypeError("not a number: %r" % value)
    if not math.isfinite(number):
        raise argparse.ArgumentTypeError("must be a finite number")
    return number


def _positive_float(value: str) -> float:
    number = _finite(value)
    if not number > 0:
        raise argparse.ArgumentTypeError("must be a number greater than 0")
    return number


def _non_negative_float(value: str) -> float:
    number = _finite(value)
    if number < 0:
        raise argparse.ArgumentTypeError("must be a number of at least 0")
    return number


def _top_n(value: str) -> int:
    try:
        number = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError("must be an integer")
    if not 1 <= number <= MAX_TOP_N:
        raise argparse.ArgumentTypeError("must be an integer from 1 to %d" % MAX_TOP_N)
    return number


def _pid(value: str) -> int:
    try:
        number = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError("must be an integer")
    if number < 1:
        raise argparse.ArgumentTypeError("must be a process id of at least 1")
    return number


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(prog="proc_logger", description="Log per-process and per-core load to a local JSONL file "
                                                                "(no network, no token). Linux only for a real run.")
    p.add_argument("--out", default=None, help="JSONL file to create (never overwritten)")
    p.add_argument("--interval", type=_positive_float, default=DEFAULT_INTERVAL_S, help="seconds between samples (default 3.0)")
    p.add_argument("--duration", type=_positive_float, default=None, help="stop after this many seconds (default: until stopped)")
    p.add_argument("--top-n", type=_top_n, default=P.DEFAULT_TOP_N, help="processes listed individually, 1 to %d (default %d)" % (MAX_TOP_N, P.DEFAULT_TOP_N))
    p.add_argument("--t-active", type=_non_negative_float, default=P.DEFAULT_T_ACTIVE,
                   help="a process is active at this percent of ONE core or more (default %g)" % P.DEFAULT_T_ACTIVE)
    p.add_argument("--hw", action="store_true", help="also read vcgencmd measure_clock arm and get_throttled (raw values)")
    p.add_argument("--hw-every", type=_positive_float, default=P.DEFAULT_HW_EVERY_S, help="seconds between hardware readings (default %g)" % P.DEFAULT_HW_EVERY_S)
    p.add_argument("--proc-root", default="/proc", help="where /proc is (default /proc)")
    p.add_argument("--sys-root", default="/sys", help="where /sys is (default /sys)")
    p.add_argument("--exclude-pid", type=_pid, action="append", default=[], help="not counted as active (repeatable)")
    p.add_argument("--exclude-comm", action="append", default=[],
                   help="process name not counted as active (repeatable); %s is always excluded" % ", ".join(DEFAULT_EXCLUDE_COMMS))
    p.add_argument("--selftest", action="store_true", help="run against a made-up tree in a temp directory and exit")
    args = p.parse_args(argv)
    if not args.selftest and args.out is None:
        p.error("--out is required unless --selftest is given")
    return args


def _source_hashes() -> Dict[str, str]:
    out = {}
    for path in (Path(P.__file__), Path(__file__)):
        out[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
    return out


def main(argv: Optional[Sequence[str]] = None, *, env: Optional[Env] = None, install_signals: Optional[bool] = None) -> int:
    args = parse_args(argv)
    if args.selftest:
        return run_selftest()
    real = env is None
    if install_signals is None:
        install_signals = real
    if real:
        if not _is_linux():
            print("ERROR proc_logger runs on Linux only (it reads /proc and /sys); use --selftest elsewhere", file=sys.stderr)
            return 2
        try:
            sysinfo = P.read_sysinfo()
        except P.SysInfoError as exc:
            print("ERROR " + str(exc), file=sys.stderr)
            return 2
        env = Env(clock=P.real_clock(), sleep=time.sleep, sysinfo=sysinfo, self_pid=os.getpid(),
                  vcgencmd_path=P.find_vcgencmd(), run_vcgencmd=P.run_vcgencmd, sync=_fsync_handle)
    assert env is not None
    try:
        handle = open(args.out, "x", encoding="utf-8", newline="\n")
    except FileExistsError:
        print("ERROR the output file exists and will not be overwritten: %s" % Path(args.out).name, file=sys.stderr)
        return 2
    except OSError as exc:
        print("ERROR cannot create the output file: %s" % type(exc).__name__, file=sys.stderr)
        return 2

    if real:
        set_process_name(PROGRAM_NAME)
    hw = None
    if args.hw:
        vcg_path = env.vcgencmd_path
        hw = P.VcgencmdReader(vcg_path, lambda a: env.run_vcgencmd(vcg_path, a))
    exclude_comms = sorted(set(DEFAULT_EXCLUDE_COMMS) | set(args.exclude_comm))
    exclude_pids = sorted(set(args.exclude_pid))
    sampler = P.Sampler(P.Fs(args.proc_root, args.sys_root), env.sysinfo, env.clock, self_pid=env.self_pid, top_n=args.top_n,
                        t_active=args.t_active, exclude_pids=exclude_pids, exclude_comms=exclude_comms, hw=hw,
                        hw_every_s=args.hw_every)
    facts = sampler.describe()
    start_extra = {"top_n": args.top_n, "t_active": args.t_active, "hw": args.hw, "hw_every_s": args.hw_every,
                   "exclude_comms": exclude_comms, "exclude_pids": exclude_pids,
                   "roots_default": args.proc_root == "/proc" and args.sys_root == "/sys",
                   "n_cores": facts["n_cores"], "mem_total_kib": facts["mem_total_kib"], "clk_tck": env.sysinfo.clk_tck,
                   "page_size": env.sysinfo.page_size, "pid": env.self_pid, "vcgencmd_found": env.vcgencmd_path is not None,
                   "python": sys.version.split()[0], "source_sha256": _source_hashes()}
    logger = Logger(sampler, handle, env.clock, env.sleep, args.interval, start_extra, env.sync)

    previous: Dict[Any, Any] = {}
    if install_signals:
        names = ["SIGINT", "SIGTERM"] + (["SIGHUP"] if hasattr(signal, "SIGHUP") else [])
        for name in names:
            sig = getattr(signal, name)
            previous[sig] = signal.signal(sig, lambda signum, frame: logger.request_stop(signal.Signals(signum).name))
    print("proc_logger started: every %g s%s" % (args.interval, ", hardware readings on" if args.hw else ""), file=sys.stderr)
    try:
        reason = logger.run(duration_s=args.duration)
    finally:
        for sig, handler in previous.items():
            signal.signal(sig, handler)
        handle.close()
    print("proc_logger finished: %s (%d samples)" % (reason, logger.samples), file=sys.stderr)
    return 0 if reason == "completed" else 1


if __name__ == "__main__":
    sys.exit(main())
