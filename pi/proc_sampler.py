"""
Per-process and per-core load sampling for the Raspberry Pi (pure functions plus one Sampler class).

Design and definitions: notes/PI_PROC_SAMPLER_DESIGN_2026-11-10.md (D1 to D13 are cited below). Standard library only,
Python 3.9 syntax, no import of twin/ or pi_sender: the overall cpu% and memory% reproduce the sender's definition
(twin/pi_protocol.py) and a test checks that they agree on the same inputs.

THE ONLY DOOR TO THE FILESYSTEM is Fs. It reads exactly these files and refuses every other path before any I/O:
  <proc_root>/stat, meminfo, loadavg, self/stat, <pid>/stat, <pid>/statm          (proc_root defaults to /proc)
  <sys_root>/class/thermal/thermal_zone0/{type,temp}, devices/system/cpu/cpu0/cpufreq/scaling_cur_freq
  a directory listing of <proc_root> (numeric names only)
Nothing else is ever read: no command line, no environment, no executable path, no working directory, no memory maps,
no file descriptors, no status file, no per-thread files. Argument strings never enter this program.

Every access goes through the injected Fs, a SysInfo (clock ticks per second, page size) and a clock, so the tests use a
fake tree under a temp directory and run on Windows. No Linux-only module is imported at the top level.

Nothing here has run on the Pi: kernel-thread detection, tick accounting and the hardware readings there are
UNVERIFIED-ON-PI until smoke-test output comes back.
"""
from __future__ import annotations

import math
import os
import re
import shutil
import subprocess
import time
from typing import Any, Callable, Dict, Iterable, List, NamedTuple, Optional, Sequence, Set, Tuple

SCHEMA_VERSION = 1
PF_KTHREAD = 0x00200000          # stat flags field (9): "I am a kernel thread" (D4)
COMM_MAX = 15                    # the kernel keeps 15 characters of a process name (D3)
READ_LIMIT = 1 << 20
DEFAULT_TOP_N = 5
DEFAULT_T_ACTIVE = 1.0           # percent of ONE core (D7)
DEFAULT_HW_EVERY_S = 15.0        # D10
MIN_WINDOW_NS = 1_000_000        # a window under 1 ms is not a window (the sender's rule)
PLAUSIBLE_FACTOR = 1.2           # a delta above 1.2 x the machine's capacity (+ slack) is not credible (D1)
PLAUSIBLE_SLACK_TICKS = 2
VCGENCMD_TIMEOUT_S = 3.0
THERMAL_ZONE_TYPE = "cpu-thermal"
TEMP_RANGE_C = (-50.0, 150.0)    # the sender's sanity bounds, not Raspberry Pi limits
FREQ_MAX_KHZ = 10_000_000

_PROC_ALLOWED = re.compile(r"stat|meminfo|loadavg|self/stat|[0-9]+/stat|[0-9]+/statm")
_SYS_ALLOWED = re.compile(r"class/thermal/thermal_zone0/(?:type|temp)|devices/system/cpu/cpu0/cpufreq/scaling_cur_freq")
_NAME_BAD = re.compile(r"[^A-Za-z0-9._+:-]")
_UINT_B = re.compile(rb"[0-9]+")
_UINT_S = re.compile(r"[0-9]+")
_INT_S = re.compile(r"-?[0-9]+")
_FLOAT_S = re.compile(r"[0-9]+(?:\.[0-9]+)?")
_STATE_B = re.compile(rb"[A-Za-z]")
_CORE_LABEL = re.compile(r"cpu([0-9]+)")
_VCG_CLOCK = re.compile(r"frequency\([0-9]+\)=([0-9]+)")
_VCG_THROTTLED = re.compile(r"throttled=(0x[0-9a-fA-F]+)")


class ForbiddenPath(Exception):
    """A path outside the allow-list was asked for. Raised before any file is touched."""


class SysInfoError(Exception):
    """Clock ticks per second or the page size cannot be determined."""


class SysInfo(NamedTuple):
    clk_tck: int
    page_size: int


class Clock(NamedTuple):
    epoch_ns: Callable[[], int]
    mono_ns: Callable[[], int]


def real_clock() -> Clock:
    return Clock(time.time_ns, time.monotonic_ns)


def read_sysinfo(sysconf: Optional[Callable[[str], int]] = None) -> SysInfo:
    """Clock ticks per second and page size. `sysconf` is injectable; the default is os.sysconf (Unix only)."""
    if sysconf is None:
        sysconf = getattr(os, "sysconf", None)
        if sysconf is None:
            raise SysInfoError("os.sysconf is not available on this platform")
    try:
        clk = int(sysconf("SC_CLK_TCK"))
        page = int(sysconf("SC_PAGE_SIZE"))
    except (ValueError, TypeError, KeyError, OSError) as exc:
        raise SysInfoError("cannot read the clock tick rate or the page size: %s" % type(exc).__name__)
    if clk <= 0 or page <= 0:
        raise SysInfoError("clock tick rate or page size is not positive")
    return SysInfo(clk, page)


# --------------------------------------------------------------------------
# The only door to the filesystem
# --------------------------------------------------------------------------
def default_read_bytes(path: str) -> bytes:
    with open(path, "rb") as handle:
        return handle.read(READ_LIMIT)


def default_listdir(path: str) -> List[str]:
    return os.listdir(path)


class Fs:
    def __init__(self, proc_root: str = "/proc", sys_root: str = "/sys",
                 read_bytes: Optional[Callable[[str], bytes]] = None,
                 listdir: Optional[Callable[[str], List[str]]] = None):
        self.proc_root = proc_root
        self.sys_root = sys_root
        self._read = read_bytes or default_read_bytes
        self._listdir = listdir or default_listdir

    @staticmethod
    def _join(root: str, rel: str) -> str:
        return os.path.join(root, *rel.split("/"))

    def read_proc(self, rel: str) -> bytes:
        if _PROC_ALLOWED.fullmatch(rel) is None:
            raise ForbiddenPath("not an allowed /proc path: %r" % rel[:60])
        return self._read(self._join(self.proc_root, rel))

    def read_sys(self, rel: str) -> bytes:
        if _SYS_ALLOWED.fullmatch(rel) is None:
            raise ForbiddenPath("not an allowed /sys path: %r" % rel[:60])
        return self._read(self._join(self.sys_root, rel))

    def list_pids(self) -> List[int]:
        names = self._listdir(self.proc_root)
        return sorted({int(n) for n in names if _UINT_S.fullmatch(n)})


# --------------------------------------------------------------------------
# Parsers: text or bytes in, value or None out. Nothing is clamped or defaulted.
# --------------------------------------------------------------------------
def sanitize_name(raw: str) -> str:
    """D3: characters outside [A-Za-z0-9._+:-] become "_"; at most 15 characters; never empty."""
    return _NAME_BAD.sub("_", raw)[:COMM_MAX] or "_"


class ProcStat(NamedTuple):
    pid: int
    name: str
    state: str
    ppid: int
    flags: int
    utime: int
    stime: int
    cutime: int
    cstime: int
    starttime: int
    rss_pages: int


def _uint_b(token: bytes) -> Optional[int]:
    return int(token) if _UINT_B.fullmatch(token) else None


def parse_stat_line(raw: bytes, expected_pid: Optional[int] = None) -> Optional[ProcStat]:
    """/proc/PID/stat. The name is the text between the FIRST "(" and the LAST ")", because it may itself contain
    spaces and parentheses; the fields are read after that last ")" (field n of proc(5) is rest[n - 3])."""
    first = raw.find(b"(")
    last = raw.rfind(b")")
    if first < 1 or last < first:
        return None
    pid = _uint_b(raw[:first].strip())
    if pid is None or (expected_pid is not None and pid != expected_pid):
        return None
    rest = raw[last + 1:].split()
    if len(rest) < 22 or _STATE_B.fullmatch(rest[0]) is None:
        return None
    numbers = [_uint_b(rest[i]) for i in (1, 6, 11, 12, 13, 14, 19, 21)]  # ppid flags utime stime cutime cstime starttime rss
    if any(n is None for n in numbers):
        return None
    ppid, flags, utime, stime, cutime, cstime, starttime, rss = numbers
    name = sanitize_name(raw[first + 1:last].decode("utf-8", "replace"))
    return ProcStat(pid, name, rest[0].decode("ascii"), ppid, flags, utime, stime, cutime, cstime, starttime, rss)


def parse_statm_resident(raw: bytes) -> Optional[int]:
    """/proc/PID/statm field 2: resident pages."""
    fields = raw.split()
    if len(fields) < 2:
        return None
    return _uint_b(fields[1])


class Ticks(NamedTuple):
    total: int   # user + nice + system + idle + iowait + irq + softirq + steal (the sender's definition)
    idle: int    # idle + iowait


class CpuSnapshot(NamedTuple):
    all: Ticks
    cores: Dict[int, Ticks]


def _ticks_from(parts: Sequence[str]) -> Optional[Ticks]:
    if len(parts) < 9:
        return None
    cols = []
    for raw in parts[1:9]:
        if _UINT_S.fullmatch(raw) is None:
            return None
        cols.append(int(raw))
    return Ticks(total=sum(cols), idle=cols[3] + cols[4])


def parse_cpu_stat(text: str) -> Optional[CpuSnapshot]:
    """The aggregate "cpu" line and every "cpuN" line of /proc/stat, first 8 columns each (D8). A malformed core line is
    left out; a missing or malformed aggregate line gives None."""
    aggregate: Optional[Ticks] = None
    cores: Dict[int, Ticks] = {}
    for line in text.splitlines():
        parts = line.split()
        if not parts:
            continue
        if parts[0] == "cpu":
            aggregate = _ticks_from(parts)
            if aggregate is None:
                return None
            continue
        match = _CORE_LABEL.fullmatch(parts[0])
        if match:
            ticks = _ticks_from(parts)
            if ticks is not None:
                cores[int(match.group(1))] = ticks
    if aggregate is None:
        return None
    return CpuSnapshot(aggregate, cores)


def busy_percent_exact(prev: Ticks, cur: Ticks) -> Optional[float]:
    """Busy percent between two reads, unrounded: 100 * (d_total - d_idle) / d_total, or None (the sender's rule)."""
    d_total = cur.total - prev.total
    d_idle = cur.idle - prev.idle
    if d_total <= 0 or d_idle < 0:
        return None
    busy = d_total - d_idle
    if busy < 0:
        return None
    return 100.0 * busy / d_total


def busy_percent(prev: Ticks, cur: Ticks) -> Optional[float]:
    exact = busy_percent_exact(prev, cur)
    return None if exact is None else round(exact, 2)


def parse_meminfo(text: str) -> Optional[Tuple[int, int]]:
    """(MemTotal, MemAvailable) in kB, or None. No MemFree fallback: it would silently change the definition."""
    values: Dict[str, int] = {}
    for line in text.splitlines():
        key, sep, rest = line.partition(":")
        if not sep or key not in ("MemTotal", "MemAvailable"):
            continue
        fields = rest.split()
        if not fields or _UINT_S.fullmatch(fields[0]) is None:
            return None
        values[key] = int(fields[0])
    if "MemTotal" not in values or "MemAvailable" not in values:
        return None
    total, avail = values["MemTotal"], values["MemAvailable"]
    if total <= 0 or avail > total:
        return None
    return total, avail


def mem_used_percent(total_kib: int, avail_kib: int) -> float:
    return round(100.0 * (total_kib - avail_kib) / total_kib, 2)


def parse_loadavg(text: str) -> Optional[List[float]]:
    parts = text.split()
    if len(parts) < 3 or any(_FLOAT_S.fullmatch(p) is None for p in parts[:3]):
        return None
    return [float(p) for p in parts[:3]]


def parse_thermal(type_text: str, temp_text: str) -> Tuple[Optional[float], Optional[str]]:
    """(degrees C, None) or (None, reason). Same rules as the sender: the zone must be cpu-thermal, the value an integer
    in millidegrees, and credible (-50 to 150 C)."""
    if type_text.strip() != THERMAL_ZONE_TYPE:
        return None, "type_mismatch"
    raw = temp_text.strip()
    if _INT_S.fullmatch(raw) is None:
        return None, "unparsable"
    value = round(int(raw) / 1000.0, 3)
    if not TEMP_RANGE_C[0] <= value <= TEMP_RANGE_C[1]:
        return None, "not_credible"
    return value, None


def parse_freq_khz(text: str) -> Tuple[Optional[int], Optional[str]]:
    raw = text.strip()
    if _UINT_S.fullmatch(raw) is None:
        return None, "unparsable"
    value = int(raw)
    if not 0 < value <= FREQ_MAX_KHZ:
        return None, "not_credible"
    return value, None


def utc_string(epoch_ms: int) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(epoch_ms // 1000)) + ".%03dZ" % (epoch_ms % 1000)


# --------------------------------------------------------------------------
# Optional hardware readings (D10): raw values, fail soft, never decoded
# --------------------------------------------------------------------------
def find_vcgencmd(which: Callable[[str], Optional[str]] = shutil.which) -> Optional[str]:
    return which("vcgencmd")


def run_vcgencmd(path: str, args: List[str]) -> str:
    return subprocess.run([path] + list(args), capture_output=True, text=True, timeout=VCGENCMD_TIMEOUT_S,
                          check=True).stdout


class VcgencmdReader:
    """Two fixed commands, never through a shell: `measure_clock arm` and `get_throttled`. `run(args)` receives the
    arguments without the program name and returns its output text. Each reading is (value, None) or (None, reason);
    the throttled value is the hex token exactly as printed, and no bit of it is interpreted here."""

    def __init__(self, path: Optional[str], run: Callable[[List[str]], str]):
        self._path = path
        self._run = run

    def _one(self, args: List[str], parse: Callable[[str], Any]) -> Tuple[Any, Optional[str]]:
        if self._path is None:
            return None, "not_found"
        try:
            text = self._run(list(args))
        except subprocess.TimeoutExpired:
            return None, "timeout"
        except subprocess.CalledProcessError:
            return None, "exit_nonzero"
        except FileNotFoundError:
            return None, "not_found"
        except PermissionError:
            return None, "denied"
        except Exception:
            return None, "error"
        value = parse(text)
        if value is None:
            return None, "unparsable"
        return value, None

    def read(self) -> Dict[str, Any]:
        def clock(text: str) -> Optional[int]:
            m = _VCG_CLOCK.search(text)
            return int(m.group(1)) if m else None

        def throttled(text: str) -> Optional[str]:
            m = _VCG_THROTTLED.search(text)
            return m.group(1) if m else None

        hz, hz_err = self._one(["measure_clock", "arm"], clock)
        hexv, hex_err = self._one(["get_throttled"], throttled)
        return {"arm_clock_hz": hz, "arm_clock_err": hz_err, "throttled_hex": hexv, "throttled_err": hex_err}


# --------------------------------------------------------------------------
# The sampler
# --------------------------------------------------------------------------
class _Proc(NamedTuple):
    pid: int
    name: str
    state: str
    ppid: int
    ticks: int           # utime + stime
    starttime: int
    rss_pages: int


class _Prev(NamedTuple):
    mono_ns: int
    cpu: CpuSnapshot
    ticks: Dict[Tuple[int, int], int]     # (pid, starttime) -> utime + stime, kernel threads included
    own: Optional[Tuple[int, int]]        # the sampler's own (utime + stime, cutime + cstime)


def _round2(value: float) -> float:
    return round(value, 2) + 0.0          # + 0.0 turns -0.0 into 0.0


class Sampler:
    def __init__(self, fs: Fs, sysinfo: SysInfo, clock: Any, self_pid: int, top_n: int = DEFAULT_TOP_N,
                 t_active: float = DEFAULT_T_ACTIVE, exclude_pids: Iterable[int] = (), exclude_comms: Iterable[str] = (),
                 hw: Optional[Any] = None, hw_every_s: float = DEFAULT_HW_EVERY_S):
        self.fs = fs
        self.sysinfo = sysinfo
        self.clock = clock
        self.self_pid = self_pid
        self.top_n = top_n
        self.t_active = t_active
        self.exclude_pids: Set[int] = set(exclude_pids)
        self.exclude_comms: Set[str] = set(exclude_comms)
        self.hw = hw
        self.hw_every_ns = int(hw_every_s * 1e9)
        self._seq = 0
        self._prev: Optional[_Prev] = None
        self._hw_last: Optional[int] = None

    # -- helpers ------------------------------------------------------------
    def describe(self) -> Dict[str, Any]:
        """Static facts for the log's start record: core count and MemTotal (None where unreadable)."""
        n_cores = mem_total = None
        try:
            snap = parse_cpu_stat(self.fs.read_proc("stat").decode("utf-8", "replace"))
            n_cores = len(snap.cores) if snap and snap.cores else None
        except (OSError, ValueError):
            pass
        try:
            mem = parse_meminfo(self.fs.read_proc("meminfo").decode("utf-8", "replace"))
            mem_total = mem[0] if mem else None
        except (OSError, ValueError):
            pass
        return {"n_cores": n_cores, "mem_total_kib": mem_total}

    def _text(self, reader: Callable[[str], bytes], rel: str) -> Optional[str]:
        try:
            return reader(rel).decode("utf-8", "replace")
        except (OSError, ValueError):
            return None

    def _scan(self, skipped: Dict[str, int], errors: Dict[str, str]) -> Tuple[List[_Proc], List[_Proc]]:
        """Every readable process: (ordinary processes, kernel threads). A process that cannot be read is counted in
        `skipped` and left out."""
        ordinary: List[_Proc] = []
        kernel: List[_Proc] = []
        try:
            pids = self.fs.list_pids()
        except OSError:
            errors["scan"] = "read_failed"
            return ordinary, kernel
        for pid in pids:
            if pid == self.self_pid:
                continue
            try:
                raw = self.fs.read_proc("%d/stat" % pid)
            except (FileNotFoundError, ProcessLookupError):
                skipped["gone"] += 1
                continue
            except PermissionError:
                skipped["denied"] += 1
                continue
            except (OSError, ValueError):
                skipped["unparsable"] += 1
                continue
            st = parse_stat_line(raw, pid)
            if st is None:
                skipped["unparsable"] += 1
                continue
            if st.flags & PF_KTHREAD:
                kernel.append(_Proc(pid, st.name, st.state, st.ppid, st.utime + st.stime, st.starttime, 0))
                continue
            rss = 0
            if st.state != "Z":                                  # a zombie has no memory: its statm is not read
                try:
                    resident = parse_statm_resident(self.fs.read_proc("%d/statm" % pid))
                except (FileNotFoundError, ProcessLookupError):
                    skipped["gone"] += 1
                    continue
                except PermissionError:
                    skipped["denied"] += 1
                    continue
                except (OSError, ValueError):
                    skipped["unparsable"] += 1
                    continue
                if resident is None:
                    skipped["unparsable"] += 1
                    continue
                rss = resident
            ordinary.append(_Proc(pid, st.name, st.state, st.ppid, st.utime + st.stime, st.starttime, rss))
        return ordinary, kernel

    # -- one cycle ----------------------------------------------------------
    def sample(self) -> Dict[str, Any]:
        errors: Dict[str, str] = {}
        sysinfo = self.sysinfo

        # 1. /proc/stat, then the stamp (D11): the instant of the counters
        stat_text = self._text(self.fs.read_proc, "stat")
        epoch_ns = self.clock.epoch_ns()
        mono_ns = self.clock.mono_ns()
        cpu: Optional[CpuSnapshot] = None
        if stat_text is None:
            errors["stat"] = "read_failed"
        else:
            cpu = parse_cpu_stat(stat_text)
            if cpu is None:
                errors["stat"] = "unparsable"
        n_cores = len(cpu.cores) if cpu is not None and cpu.cores else None
        if cpu is not None and n_cores is None:
            errors["cores"] = "no_cores"

        # 2. the sampler's own counters, right after the stamp so that its window matches the overall one (D12)
        own: Optional[Tuple[int, int]] = None
        own_raw = self._text_bytes("self/stat")
        if own_raw is None:
            errors["self"] = "read_failed"
        else:
            st = parse_stat_line(own_raw, self.self_pid)
            if st is None:
                errors["self"] = "unparsable"
            else:
                own = (st.utime + st.stime, st.cutime + st.cstime)

        # 3. levels
        mem_total = mem_avail = mem_pct = None
        mem_text = self._text(self.fs.read_proc, "meminfo")
        if mem_text is None:
            errors["meminfo"] = "read_failed"
        else:
            mem = parse_meminfo(mem_text)
            if mem is None:
                errors["meminfo"] = "unparsable"
            else:
                mem_total, mem_avail = mem
                mem_pct = mem_used_percent(mem_total, mem_avail)
        temp_c = None
        type_text = self._text(self.fs.read_sys, "class/thermal/thermal_zone0/type")
        temp_raw = self._text(self.fs.read_sys, "class/thermal/thermal_zone0/temp")
        if type_text is None or temp_raw is None:
            errors["temp"] = "read_failed"
        else:
            temp_c, err = parse_thermal(type_text, temp_raw)
            if err:
                errors["temp"] = err
        freq = None
        freq_text = self._text(self.fs.read_sys, "devices/system/cpu/cpu0/cpufreq/scaling_cur_freq")
        if freq_text is None:
            errors["freq"] = "read_failed"
        else:
            freq, err = parse_freq_khz(freq_text)
            if err:
                errors["freq"] = err
        loadavg = None
        load_text = self._text(self.fs.read_proc, "loadavg")
        if load_text is None:
            errors["loadavg"] = "read_failed"
        else:
            loadavg = parse_loadavg(load_text)
            if loadavg is None:
                errors["loadavg"] = "unparsable"

        # 4. the process scan
        skipped = {"gone": 0, "denied": 0, "unparsable": 0, "implausible": 0}
        scan_t0 = self.clock.mono_ns()
        ordinary, kernel = self._scan(skipped, errors)
        scan_t1 = self.clock.mono_ns()

        # 5. the window
        prev = self._prev
        warmup = prev is None
        dt_s: Optional[float] = None
        rates_ok = False
        if prev is not None and cpu is not None:
            dt_ns = mono_ns - prev.mono_ns
            dt_s = dt_ns / 1e9
            if dt_ns < MIN_WINDOW_NS:
                errors["window"] = "bad_window"
            elif n_cores:
                rates_ok = True

        clk = sysinfo.clk_tck
        overall_exact: Optional[float] = None
        d_total: Optional[int] = None
        cores_pct: Dict[str, Optional[float]] = {}
        if cpu is not None:
            for core in sorted(cpu.cores):
                value = None
                if rates_ok and prev is not None and core in prev.cpu.cores:
                    value = busy_percent(prev.cpu.cores[core], cpu.cores[core])
                cores_pct[str(core)] = value
        if rates_ok and prev is not None and cpu is not None:
            d_total = cpu.all.total - prev.cpu.all.total
            overall_exact = busy_percent_exact(prev.cpu.all, cpu.all)
            if overall_exact is None:
                errors["stat"] = "not_credible"

        # 6. per-process and kernel-thread shares (D1, D2, D4)
        listed: List[Dict[str, Any]] = []          # ordinary processes with a credible share
        exact_sum = 0.0
        kernel_exact = 0.0
        active_names: Set[str] = set()
        n_active = 0
        if rates_ok and prev is not None:
            capacity = clk * dt_s * n_cores           # ticks the whole machine can supply in this window
            cap = PLAUSIBLE_FACTOR * capacity + PLAUSIBLE_SLACK_TICKS
            for p in ordinary:
                before = prev.ticks.get((p.pid, p.starttime))
                delta = p.ticks if before is None else p.ticks - before
                if delta < 0 or delta > cap:
                    skipped["implausible"] += 1
                    continue
                share = 100.0 * delta / capacity
                exact_sum += share
                rss_exact = None
                if mem_total:
                    rss_exact = 100.0 * p.rss_pages * sysinfo.page_size / (mem_total * 1024.0)
                listed.append({"pid": p.pid, "name": p.name, "cpu_pct": _round2(share),
                               "rss_pct": None if rss_exact is None else _round2(rss_exact), "state": p.state, "_exact": share})
                if 100.0 * delta / (clk * dt_s) >= self.t_active and p.pid not in self.exclude_pids \
                        and p.name not in self.exclude_comms:
                    n_active += 1
                    active_names.add(p.name)
            for k in kernel:
                before = prev.ticks.get((k.pid, k.starttime))
                delta = k.ticks if before is None else k.ticks - before
                if delta < 0 or delta > cap:
                    skipped["implausible"] += 1
                    continue
                kernel_exact += 100.0 * delta / capacity
        # without rates (first cycle, a bad window, a failed read) the list stays empty and the folded entry
        # counts everyone and carries no share

        listed.sort(key=lambda e: (-e["cpu_pct"], -(e["rss_pct"] if e["rss_pct"] is not None else 0.0), e["name"], e["pid"]))
        top = listed[:self.top_n]
        rest = listed[self.top_n:]
        if rates_ok:
            other: Dict[str, Any] = {"n": len(rest), "cpu_pct": _round2(sum(e["_exact"] for e in rest))}
        else:
            other = {"n": len(ordinary), "cpu_pct": None}
        top_out = [{k: v for k, v in e.items() if k != "_exact"} for e in top]

        # 7. the sampler's own share and the unattributed remainder (D5, D12)
        own_pct = children_pct = None
        if rates_ok and prev is not None and own is not None:
            if prev.own is None:
                pass
            else:
                d_own, d_children = own[0] - prev.own[0], own[1] - prev.own[1]
                if d_own < 0 or d_children < 0:
                    errors["self"] = "not_credible"
                else:
                    capacity = clk * dt_s * n_cores
                    own_pct = 100.0 * d_own / capacity
                    children_pct = 100.0 * d_children / capacity
        unattributed = None
        if overall_exact is not None and own_pct is not None and children_pct is not None:
            unattributed = _round2(overall_exact - (exact_sum + kernel_exact + own_pct + children_pct))

        # 8. hardware readings, after everything above is stamped (D10)
        hw_out = None
        if self.hw is not None and (self._hw_last is None or mono_ns - self._hw_last >= self.hw_every_ns):
            self._hw_last = mono_ns
            try:
                hw_out = dict(self.hw.read())
            except Exception:
                hw_out = {"arm_clock_hz": None, "arm_clock_err": "error", "throttled_hex": None, "throttled_err": "error"}

        # 9. the counts (D7); the sampler itself is excluded from all of them
        counts = {
            "n_total": len(ordinary),
            "n_active": n_active if rates_ok else None,
            "n_distinct_names_active": len(active_names) if rates_ok else None,
            "n_state_R": sum(1 for p in ordinary if p.state == "R"),
            "n_zombie": sum(1 for p in ordinary if p.state == "Z"),
            "n_kthreads": len(kernel),
            "n_ppid2": sum(1 for p in ordinary + kernel if p.ppid == 2),
        }

        # 10. the baseline for the next cycle
        if cpu is not None:
            ticks = {(p.pid, p.starttime): p.ticks for p in ordinary}
            ticks.update({(k.pid, k.starttime): k.ticks for k in kernel})
            self._prev = _Prev(mono_ns, cpu, ticks, own)
        else:
            self._prev = None

        record: Dict[str, Any] = {
            "schema_version": SCHEMA_VERSION,
            "type": "sample",
            "seq": self._seq,
            "t_utc": utc_string(epoch_ns // 1_000_000),
            "t_epoch_ms": epoch_ns // 1_000_000,
            "t_mono_ns": mono_ns,
            "dt_s": None if dt_s is None else round(dt_s, 4),
            "scan_ms": round((scan_t1 - scan_t0) / 1e6, 1),
            "warmup": warmup,
            "n_cores": n_cores,
            "clk_tck": clk,
            "d_total_ticks": d_total,
            "cpu_pct": None if overall_exact is None else round(overall_exact, 2),
            "mem_pct": mem_pct,
            "mem_total_kib": mem_total,
            "mem_avail_kib": mem_avail,
            "temp_c": temp_c,
            "freq_khz_reported": freq,
            "loadavg": loadavg,
            "cores_pct": cores_pct,
            "procs": counts,
            "kernel_threads_cpu_pct": _round2(kernel_exact) if rates_ok else None,
            "unattributed_cpu_pct": unattributed,
            "top": top_out,
            "other": other,
            "self": {"cpu_pct": None if own_pct is None else _round2(own_pct),
                     "children_cpu_pct": None if children_pct is None else _round2(children_pct)},
            "skipped": skipped,
        }
        if hw_out is not None:
            record["hw"] = hw_out
        if errors:
            record["errors"] = errors
        self._seq += 1
        return record

    def _text_bytes(self, rel: str) -> Optional[bytes]:
        try:
            return self.fs.read_proc(rel)
        except (OSError, ValueError):
            return None
