"""Fake /proc and /sys trees for the tests of pi/proc_sampler.py and pi/proc_logger.py (standard library only).

Nothing here touches the real /proc. Every process directory also holds DECOY files (cmdline, environ, exe, cwd, maps,
status, smaps, fd/, task/) whose content is the marker DECOY_MARKER, so a test can prove that the sampler never opens
them and that no decoy content ever reaches an output line.
"""
from __future__ import annotations

import shutil
from pathlib import Path
from typing import Dict, List, Optional, Sequence

DECOY_MARKER = "SECRET-DECOY-must-never-be-read"
PF_KTHREAD = 0x00200000


class FakeClock:
    """epoch_ns() and mono_ns() as the sampler's Clock expects. advance() moves both by the same amount."""

    def __init__(self, epoch_ms: int = 1_794_281_214_000, mono_s: float = 1000.0, tick_ns: int = 0):
        self._epoch = epoch_ms * 1_000_000
        self._mono = int(mono_s * 1e9)
        self.tick_ns = tick_ns  # added to the monotonic clock on every mono_ns() call (to give scans a duration)

    def epoch_ns(self) -> int:
        return self._epoch

    def mono_ns(self) -> int:
        value = self._mono
        self._mono += self.tick_ns
        return value

    def advance(self, seconds: float) -> None:
        ns = int(round(seconds * 1e9))
        self._epoch += ns
        self._mono += ns

    def jump_mono(self, seconds: float) -> None:
        """Move only the monotonic clock (a negative value makes it go backwards)."""
        self._mono += int(round(seconds * 1e9))


def stat_text(pid: int, comm: str, state: str = "S", ppid: int = 1, flags: int = 0, utime: int = 0, stime: int = 0,
              cutime: int = 0, cstime: int = 0, starttime: int = 1000, rss_pages: int = 0) -> str:
    """One /proc/PID/stat line with the real 52-field layout (proc(5)); fields we do not model are zeros."""
    fields: List[object] = [pid, "(" + comm + ")", state, ppid, pid, pid, 0, -1, flags,
                            0, 0, 0, 0,                      # 10-13 minflt cminflt majflt cmajflt
                            utime, stime, cutime, cstime,    # 14-17
                            20, 0, 1, 0,                     # 18 priority 19 nice 20 num_threads 21 itrealvalue
                            starttime, 4096 * 100, rss_pages,  # 22 starttime 23 vsize 24 rss
                            18446744073709551615]            # 25 rsslim
    fields += [0] * (52 - len(fields))
    return " ".join(str(f) for f in fields) + "\n"


class FakeProcTree:
    def __init__(self, root: Path, ncores: int = 4, mem_total_kib: int = 1_024_000):
        self.root = Path(root)
        self.proc = self.root / "proc"
        self.sys = self.root / "sys"
        self.proc.mkdir(parents=True, exist_ok=True)
        self.sys.mkdir(parents=True, exist_ok=True)
        self.ncores = ncores
        self.cores: List[List[int]] = [[0] * 10 for _ in range(ncores)]  # user nice system idle iowait irq softirq steal guest guest_nice
        self.procs: Dict[int, dict] = {}
        self.self_pid: Optional[int] = None
        self.mem_total_kib = mem_total_kib
        self.write_cpu()
        self.write_meminfo(mem_total_kib, mem_total_kib // 2)
        self.write_loadavg()
        self.write_sys()

    # -- text files ---------------------------------------------------------
    def _write(self, path: Path, text: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))  # bytes: no newline translation on Windows

    def write_cpu(self) -> None:
        agg = [sum(c[i] for c in self.cores) for i in range(10)]
        lines = ["cpu  " + " ".join(str(v) for v in agg)]
        for n, c in enumerate(self.cores):
            lines.append("cpu%d %s" % (n, " ".join(str(v) for v in c)))
        lines += ["intr 1000 1 2 3", "ctxt 5000", "btime 1794000000", "processes 1234", "procs_running 1",
                  "procs_blocked 0", "softirq 100 1 2 3"]
        self._write(self.proc / "stat", "\n".join(lines) + "\n")

    def tick_cpu(self, busy, total: int = 300, **columns: int) -> None:
        """Advance every core by `total` ticks, `busy[i]` of them as user time on core i; extra columns (system, irq,
        iowait, steal, ...) are added to every core as given and counted as part of `total`."""
        names = ["user", "nice", "system", "idle", "iowait", "irq", "softirq", "steal", "guest", "guest_nice"]
        for i, core in enumerate(self.cores):
            used = busy[i] if not isinstance(busy, int) else busy
            extra = sum(columns.values())
            core[0] += used
            for key, value in columns.items():
                core[names.index(key)] += value
            core[3] += total - used - extra
        self.write_cpu()

    def write_meminfo(self, total_kib: int, avail_kib: int) -> None:
        self.mem_total_kib = total_kib
        text = "MemTotal:       %d kB\nMemFree:        %d kB\nMemAvailable:   %d kB\nBuffers:        1000 kB\n" % (
            total_kib, avail_kib // 2, avail_kib)
        self._write(self.proc / "meminfo", text)

    def write_loadavg(self, text: str = "0.52 0.40 0.31 2/180 4321\n") -> None:
        self._write(self.proc / "loadavg", text)

    def write_sys(self, temp_milli: Optional[int] = 45000, ztype: str = "cpu-thermal", freq_khz: Optional[int] = 600000) -> None:
        zone = self.sys / "class" / "thermal" / "thermal_zone0"
        self._write(zone / "type", ztype + "\n")
        if temp_milli is not None:
            self._write(zone / "temp", "%d\n" % temp_milli)
        if freq_khz is not None:
            self._write(self.sys / "devices" / "system" / "cpu" / "cpu0" / "cpufreq" / "scaling_cur_freq", "%d\n" % freq_khz)

    def remove_proc_file(self, rel: str) -> None:
        (self.proc / rel).unlink()

    def remove_sys_file(self, rel: str) -> None:
        (self.sys / rel).unlink()

    # -- processes ----------------------------------------------------------
    def proc_dir(self, pid) -> Path:
        return self.proc / str(pid)

    def proc_entry(self, pid: int, comm: str, state: str = "S", ppid: int = 1, flags: int = 0, utime: int = 0,
                   stime: int = 0, cutime: int = 0, cstime: int = 0, starttime: int = 1000, rss_pages: int = 0,
                   decoys: bool = True) -> None:
        self.procs[pid] = dict(comm=comm, state=state, ppid=ppid, flags=flags, utime=utime, stime=stime, cutime=cutime,
                               cstime=cstime, starttime=starttime, rss_pages=rss_pages)
        self._write_proc(pid, decoys=decoys)

    def kthread(self, pid: int, comm: str, ppid: int = 2, stime: int = 0, starttime: int = 5) -> None:
        self.proc_entry(pid, comm, ppid=ppid, flags=PF_KTHREAD | 0x04000000, stime=stime, starttime=starttime)

    def bump(self, pid: int, utime: int = 0, stime: int = 0, cutime: int = 0, cstime: int = 0) -> None:
        p = self.procs[pid]
        p["utime"] += utime
        p["stime"] += stime
        p["cutime"] += cutime
        p["cstime"] += cstime
        self._write_proc(pid, decoys=False)

    def set_rss(self, pid: int, rss_pages: int) -> None:
        self.procs[pid]["rss_pages"] = rss_pages
        self._write_proc(pid, decoys=False)

    def drop(self, pid: int) -> None:
        self.procs.pop(pid, None)
        shutil.rmtree(self.proc_dir(pid), ignore_errors=True)

    def self_entry(self, pid: int, utime: int = 0, stime: int = 0, cutime: int = 0, cstime: int = 0) -> None:
        """The sampler's own process: /proc/self/stat and its numbered directory."""
        self.self_pid = pid
        self.proc_entry(pid, "dtw_logger", state="R", utime=utime, stime=stime, cutime=cutime, cstime=cstime, starttime=900)

    def _write_proc(self, pid: int, decoys: bool = True) -> None:
        p = self.procs[pid]
        zombie = p["state"] == "Z"
        stat = stat_text(pid, p["comm"], p["state"], p["ppid"], p["flags"], p["utime"], p["stime"], p["cutime"],
                         p["cstime"], p["starttime"], p["rss_pages"])
        d = self.proc_dir(pid)
        self._write(d / "stat", stat)
        rss = 0 if zombie else p["rss_pages"]
        self._write(d / "statm", "%d %d %d 1 0 %d 0\n" % (rss * 4, rss, rss // 2, rss) if not zombie else "0 0 0 0 0 0 0\n")
        if decoys:
            for decoy in ("cmdline", "environ", "exe", "cwd", "maps", "smaps", "status", "root"):
                self._write(d / decoy, DECOY_MARKER + " " + decoy + "\n")
            self._write(d / "fd" / "0", DECOY_MARKER + "\n")
            # a different, valid-looking stat for the thread directory: if it were ever read, the numbers would be wrong
            self._write(d / "task" / str(pid) / "stat", stat_text(pid, "decoy", "S", 1, 0, 999999, 999999))
        if pid == self.self_pid:
            self._write(self.proc / "self" / "stat", stat)
