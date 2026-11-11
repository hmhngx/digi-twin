"""SYNTHETIC trial data for the tests of scripts/analyze_pi_proc_trials.py. NOT MEASUREMENTS. Nothing produced here is a result.

The runner events come from the REAL pi/run_trials.py Runner running against a fake Pi (so their format cannot drift from what
the analysis reads); the logger lines are sampled from the same fake timeline in the format of pi/proc_logger.py. The
temperature follows a made-up, exactly linear model: a ramp of `rise` degrees over the first 120 s of a run, a plateau, and a
40 s linear fall after the run ends. Both start records carry "synthetic": true, which the analysis must carry into its
output as a label.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable, Dict, List, NamedTuple, Optional, Sequence

from tests.test_run_trials import APPS_FILE, World, M as RT

BASE_C = 49.0
EPOCH0_MS = World.EPOCH0_MS
DEFAULT_RISES = {"A1": [9.0, 9.2], "A2": [9.1, 9.3], "A3": [4.0, 4.1], "A4": [11.0, 11.2], "CTL": [0.1, -0.2]}


class Sim(NamedTuple):
    events: List[Dict[str, Any]]
    log: List[Dict[str, Any]]
    schedule: Dict[str, Any]
    apps: Dict[str, Any]
    world: Any
    reason: str

    def write(self, directory: Path, events_name: str = "events.jsonl", log_name: str = "log.jsonl"):
        ev, lg = Path(directory) / events_name, Path(directory) / log_name
        ev.write_bytes(("".join(json.dumps(e, separators=(",", ":")) + "\n" for e in self.events)).encode("utf-8"))
        lg.write_bytes(("".join(json.dumps(r, separators=(",", ":")) + "\n" for r in self.log)).encode("utf-8"))
        return ev, lg


def simulate(programs: Sequence[str] = ("A1", "A2", "A3"), replicates: int = 2, rises: Optional[Dict[str, List[float]]] = None, *,
             interval_s: float = 3.0, drop: Optional[Callable[[float], bool]] = None, wrong_top: Sequence[str] = (),
             mark_synthetic: bool = True, cool_s: float = 40.0, temp_extra: Optional[Callable[[float], Optional[float]]] = None,
             world_kwargs: Optional[Dict[str, Any]] = None, hook: Optional[Callable[[Any, Any], None]] = None,
             proc_options: Optional[Dict[str, Dict[str, Any]]] = None, mem_available_kib: Optional[int] = None) -> Sim:
    rises = rises or DEFAULT_RISES
    apps = RT.parse_apps_obj(json.loads(APPS_FILE.read_text(encoding="utf-8")))
    schedule = RT.build_schedule({"programs": list(programs), "replicates": replicates})
    plan = RT.parse_schedule_obj(schedule, apps)
    world = World(**(world_kwargs or {}))
    if proc_options:
        world.proc_options.update(proc_options)
    if mem_available_kib is not None:
        world.mem_available_kib = mem_available_kib
    events: List[Dict[str, Any]] = []
    log: List[Dict[str, Any]] = []

    def rel(e):
        return (e["t_epoch_ms"] - EPOCH0_MS) / 1000.0

    def level(t: float) -> float:
        starts = [e for e in events if e["type"] == "run_start"]
        if not starts:
            return 0.0
        last = starts[-1]
        trial = plan.trials[last["index"]]
        rise = rises["CTL" if trial.kind == "control" else trial.program][trial.block - 1]
        ends = [e for e in events if e["type"] == "run_end" and e["index"] == last["index"]]
        if not ends:
            return rise * min(1.0, max(0.0, (t - rel(last)) / 120.0))
        return rise * max(0.0, 1.0 - (t - rel(ends[0])) / cool_s)

    def temp(t: float) -> Optional[float]:
        if temp_extra is not None:
            forced = temp_extra(t)
            if forced is not None:
                return forced
        return BASE_C + level(t)

    world.temp_override = temp

    def running_program(tt: float) -> Optional[Any]:
        found = None
        for e in events:
            if e["type"] == "app_start" and rel(e) <= tt:
                found = e
            elif found is not None and e["type"] in ("run_end", "app_stop") and e["index"] == found["index"] and rel(e) <= tt:
                found = None
        return found

    def make_sample(tt: float, seq: int) -> Dict[str, Any]:
        run = running_program(tt)
        quiet = [{"pid": 811, "name": "sshd", "cpu_pct": 0.3, "rss_pct": 0.5, "state": "S"},
                 {"pid": 1, "name": "systemd", "cpu_pct": 0.1, "rss_pct": 1.0, "state": "S"}]
        top, cpu, mem, active = list(quiet), 0.5, 24.0, 0
        if run is not None:
            app = apps[run["program"]]
            name = "python3" if run["id"] in wrong_top else app.expected_comm
            if app.kind == "cpu":
                top = [{"pid": 4001, "name": name, "cpu_pct": 25.0, "rss_pct": 3.0, "state": "R"}] + quiet
                cpu, mem, active = 25.6, 28.0, 1
            else:
                top = [{"pid": 4002, "name": name, "cpu_pct": 0.9, "rss_pct": 17.0, "state": "S"}] + quiet
                cpu, mem, active = 1.4, 40.0, 1
        ms = EPOCH0_MS + int(round(tt * 1000))
        return {"schema_version": 1, "type": "sample", "seq": seq, "t_utc": "SYNTHETIC", "t_epoch_ms": ms,
                "t_mono_ns": int((World.MONO0_S + tt) * 1e9), "dt_s": interval_s if seq else None, "warmup": seq == 0,
                "n_cores": 4, "clk_tck": 100, "cpu_pct": None if seq == 0 else cpu, "mem_pct": mem, "temp_c": temp(tt),
                "freq_khz_reported": 1400000, "procs": {"n_total": 90, "n_active": None if seq == 0 else active, "n_kthreads": 40},
                "top": [] if seq == 0 else top, "other": {"n": 80, "cpu_pct": None if seq == 0 else 0.2},
                "self": {"cpu_pct": None if seq == 0 else 0.05, "children_cpu_pct": None if seq == 0 else 0.0},
                "unattributed_cpu_pct": None if seq == 0 else 0.1, "skipped": {"gone": 0, "denied": 0, "unparsable": 0, "implausible": 0},
                "hw": {"arm_clock_hz": 1400000000, "arm_clock_err": None, "throttled_hex": "0x0", "throttled_err": None}}

    log.append({"schema_version": 1, "type": "start", "t_utc": "SYNTHETIC", "t_epoch_ms": EPOCH0_MS, "t_mono_ns": int(World.MONO0_S * 1e9),
                "interval_s": interval_s, "top_n": 5, "t_active": 1.0, "hw": True, "python": "synthetic"})
    state = {"next": 0.0, "seq": 0}
    runner_box: List[Any] = []

    def on_sleep(w):
        while w.t >= state["next"] - 1e-9:
            tt = state["next"]
            state["next"] += interval_s
            seq = state["seq"]
            state["seq"] += 1
            if drop is not None and drop(tt):
                continue
            log.append(make_sample(tt, seq))
        if hook is not None:
            hook(w, runner_box[0])

    world.sleep_hook = on_sleep
    runner = RT.Runner(plan, apps, events.append, world.env(), environ={"PATH": "/bin"},
                       meta={"apps_sha256": "0" * 64, "schedule_sha256": "1" * 64})
    runner_box.append(runner)
    reason = runner.run()
    on_sleep(world)
    if mark_synthetic:
        events[0]["synthetic"] = True
        log[0]["synthetic"] = True
    return Sim(events, log, schedule, apps, world, reason)
