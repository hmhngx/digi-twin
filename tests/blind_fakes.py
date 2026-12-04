"""Synthetic builders for the tests of scripts/pi_interval_stats.py and scripts/score_pi_blind_session.py.

EVERYTHING HERE IS MADE UP. No line of notes/_pi_runs/ is read; nothing is a measurement or a result. Temperatures are simulated from a
simple first-order model plus noise and put on the sensor ladder (46.160 + 0.538 * n), CPU values are the declared levels of the phases.
"""
from __future__ import annotations

import json
import math
import random
from typing import Any, Dict, List, Optional, Sequence, Tuple

LATTICE_ANCHOR = 46.160
STEP = 0.538


def on_lattice(temp: float) -> float:
    return LATTICE_ANCHOR + STEP * round((temp - LATTICE_ANCHOR) / STEP)


# The registered schedule of the blind session (notes/PI_PHASE1_PREREG_2026-12-04.md, section 4.3): name, kind, level, seconds.
SCHEDULE: List[Tuple[str, str, int, int]] = [
    ("open_idle", "idle", 0, 600), ("p01", "cpu", 35, 150), ("p02", "cpu", 85, 40), ("p03", "cpu", 10, 120), ("p04", "cpu", 60, 240),
    ("p05", "cpu", 100, 25), ("p06", "idle", 0, 90), ("p07", "cpu", 20, 200), ("p08", "cpu", 70, 60), ("p09", "cpu", 45, 180),
    ("p10", "cpu", 95, 120), ("p11", "cpu", 5, 60), ("p12", "idle", 0, 360), ("p13", "cpu", 55, 30), ("p14", "cpu", 30, 270),
    ("p15", "cpu", 80, 90), ("p16", "idle", 0, 300), ("hot_hold", "cpu", 100, 300), ("close_rest", "idle", 0, 600),
]


def simulate(schedule: Sequence[Tuple[str, str, int, int]] = SCHEDULE, *, seed: int = 7, start_ms: int = 1_800_000_000_000,
             step_ms: int = 3000, a: float = 52.0, b: float = 0.17, tau: float = 25.0, t0: float = 48.0, noise: float = 0.15,
             gaps: Optional[Dict[int, int]] = None, no_cpu: Sequence[int] = (), tail_ms: int = 30_000, lead_ms: int = 30_000,
             freq_fn: Any = None) -> Dict[str, Any]:
    """Receiver sample records, stimulus-log records, and the true reading list, for one made-up session.

    gaps: {sample index: extra ms before that sample}; no_cpu: sample indices without a CPU value."""
    rng = random.Random(seed)
    phases = []
    t = start_ms
    for i, (name, kind, level, secs) in enumerate(schedule):
        phases.append({"index": i, "name": name, "kind": kind, "level": level, "duration_s": secs, "start": t, "end": t + secs * 1000})
        t += secs * 1000
    end_ms = t
    stim: List[Dict[str, Any]] = [{"type": "start", "format": 1, "t_epoch_ms": start_ms - 1000}]
    for p in phases:
        stim.append({"type": "phase_start", "index": p["index"], "name": p["name"], "kind": p["kind"], "level": p["level"],
                     "duration_s": p["duration_s"], "t_epoch_ms": p["start"]})
        stim.append({"type": "phase_end", "index": p["index"], "name": p["name"], "kind": p["kind"], "level": p["level"],
                     "status": "completed", "t_epoch_ms": p["end"]})
    stim.append({"type": "end", "reason": "completed", "phases_completed": len(phases), "t_epoch_ms": end_ms})

    def level_at(ms: int) -> float:
        for p in phases:
            if p["start"] <= ms < p["end"]:
                return float(p["level"]) if p["kind"] == "cpu" else 0.0
        return 0.0

    samples: List[Dict[str, Any]] = []
    readings: List[Dict[str, Any]] = []
    ms = start_ms - lead_ms
    temp = t0
    i = 0
    while ms <= end_ms + tail_ms:
        if gaps and i in gaps:
            ms += gaps[i]
        cpu = level_at(ms)
        t_ss = a + b * cpu
        temp = t_ss + (temp - t_ss) * math.exp(-step_ms / 1000.0 / tau) + rng.gauss(0.0, noise)
        value = on_lattice(temp)
        has_cpu = i not in set(no_cpu) and i > 0
        m = {"cpu_temperature_c": {"value": value, "measured_at_ms": ms}}
        if has_cpu:
            m["cpu_utilization"] = {"value": cpu, "measured_at_ms": ms}
        m["memory_utilization"] = {"value": 22.0, "measured_at_ms": ms}
        if freq_fn is not None:
            m["cpu_frequency_khz"] = {"value": freq_fn(ms, value), "measured_at_ms": ms}
        samples.append({"type": "sample", "seq": i, "received_at_ms": ms + 1489, "measurements": m})
        readings.append({"t_ms": ms, "temp": value, "cpu": cpu if has_cpu else None})
        ms += step_ms
        i += 1
    header = {"type": "start", "started_at_ms": start_ms - lead_ms, "protocol": 1, "thing_id": "made-up", "dry_run": False}
    return {"receiver": [header] + samples, "stimulus": stim, "readings": readings, "start_ms": start_ms, "end_ms": end_ms, "phases": phases}


def logger_records(session: Dict[str, Any], *, hw_every: int = 5, hw_fn: Any = None) -> List[Dict[str, Any]]:
    """Made-up logger records: one sample per reading with temp_c, and an hw dict every hw_every samples (hw_fn(t_ms, temp) -> dict)."""
    out: List[Dict[str, Any]] = [{"schema_version": 1, "type": "start", "t_epoch_ms": session["start_ms"] - 31_000, "hw": True, "hw_every_s": 15}]
    for i, r in enumerate(session["readings"]):
        rec: Dict[str, Any] = {"schema_version": 1, "type": "sample", "seq": i, "t_epoch_ms": r["t_ms"], "temp_c": r["temp"],
                               "cpu_pct": r["cpu"], "freq_khz_reported": 1400000}
        if i % hw_every == 0:
            rec["hw"] = hw_fn(r["t_ms"], r["temp"]) if hw_fn else {"arm_clock_hz": 1400000000, "arm_clock_err": None,
                                                                     "throttled_hex": "0x0", "throttled_err": None}
        out.append(rec)
    return out


def write_jsonl(path: Any, records: Sequence[Dict[str, Any]]) -> None:
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        for rec in records:
            handle.write(json.dumps(rec) + "\n")
