#!/usr/bin/env python3
"""
Pass/fail checks of the 10-minute smoke test of pi/proc_logger.py (notes/PI_PROC_SAMPLER_DESIGN_2026-11-10.md, section 8). Standard
library only; it READS one logger file and changes nothing. Run it on the laptop after the file has been copied back, or on the Pi.

    python scripts/check_proc_smoke.py --logger smoke_<name>.jsonl

The smoke test the file comes from: the logger runs for 600 s with --hw; the operator leaves it idle for a while, then runs the
three workloads one after the other (dtw_hashloop, dtw_memhold, ffmpeg, each started by hand for about 90, 90 and 60 s) with
idle gaps between them. The checker finds each workload by its NAME in the logger's process list, so nothing needs to be
timed by hand.

Every threshold below is OUR CHOICE (the design note says so); none is derived from anything. Exit codes: 0 every check passes;
1 at least one fails; 2 the file cannot be used.

Nothing here says anything about the Pi until it is run on a file the Pi produced.
"""
from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

LOGGER_SCHEMA = 1
MIN_SAMPLES = 20
SKIP_S = 10.0                      # the first 10 s of a workload's range are not judged
NAME_SHARE = 0.9
MIN_JUDGED = 5
KERNEL_PREFIXES = ("kworker", "ksoftirqd", "migration", "rcu")
KERNEL_RELATION_TOLERANCE = 2
UNATTRIBUTED_IDLE_MEDIAN = 0.5
UNATTRIBUTED_IDLE_MAX = 3.0
RECONCILIATION_MEDIAN = 3.0
MIN_IDLE_SAMPLES = 10
TICK_RATIO_RANGE = (0.95, 1.05)
SELF_OVERHEAD_MAX = 1.0
DT_TOLERANCE_S = 0.05
LINE_MAX_BYTES = 1700
PRESENT_SHARE = 0.99
HW_SHARE = 0.8
WORKLOADS = (("dtw_hashloop", "cpu"), ("dtw_memhold", "mem"), ("ffmpeg", "cpu"))
ROUND = 9


class InputError(Exception):
    """The file cannot be used."""


def _num(x: Any) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _crit(cid: str, ok: bool, detail: str) -> Dict[str, Any]:
    return {"id": cid, "pass": bool(ok), "detail": detail}


def _median(values: Sequence[float]) -> Optional[float]:
    return statistics.median(values) if values else None


def _judged_name(sample: Mapping[str, Any], kind: str) -> Optional[str]:
    top = [e for e in (sample.get("top") or []) if isinstance(e, dict) and isinstance(e.get("name"), str)]
    if not top:
        return None
    if kind == "mem":
        top = [e for e in top if _num(e.get("rss_pct"))]
        if not top:
            return None
        return sorted(top, key=lambda e: (-e["rss_pct"], -(e["cpu_pct"] if _num(e.get("cpu_pct")) else 0.0), e["name"]))[0]["name"]
    return top[0]["name"]


def _present(sample: Mapping[str, Any], name: str) -> bool:
    return any(isinstance(e, dict) and e.get("name") == name for e in (sample.get("top") or []))


def check(records: Sequence[Mapping[str, Any]], line_lengths: Optional[Sequence[int]] = None) -> Dict[str, Any]:
    start = next((r for r in records if r.get("type") == "start"), None)
    if start is None or start.get("schema_version") != LOGGER_SCHEMA:
        raise InputError("the file has no logger start record of schema version %d" % LOGGER_SCHEMA)
    rows = sorted((r for r in records if r.get("type") == "sample" and isinstance(r.get("t_epoch_ms"), int)), key=lambda r: r["t_epoch_ms"])
    ids = [("names_" + n) for n, _ in WORKLOADS] + ["kernel_threads", "unattributed_idle", "reconciliation_load", "tick_ratio",
                                                     "self_overhead", "hardware", "cadence_and_size", "always_present"]
    info = {"samples": len(rows), "interval_s": start.get("interval_s"), "python": start.get("python"), "hw": start.get("hw"),
            "vcgencmd_found": start.get("vcgencmd_found")}
    if len(rows) < MIN_SAMPLES:
        msg = "too few samples (%d; at least %d are needed)" % (len(rows), MIN_SAMPLES)
        return {"criteria": [_crit(i, False, msg) for i in ids], "info": info, "overall": False}

    times = [r["t_epoch_ms"] for r in rows]
    crits: List[Dict[str, Any]] = []

    # 1. names seen, and the ranges the workloads occupy
    ranges: Dict[str, Tuple[int, int]] = {}
    for name, kind in WORKLOADS:
        idx = [i for i, r in enumerate(rows) if _present(r, name)]
        if not idx:
            crits.append(_crit("names_" + name, False, "%s never appeared in the process list" % name))
            continue
        lo_t, hi_t = times[idx[0]], times[idx[-1]]
        ranges[name] = (lo_t, hi_t)
        judged = [r for r in rows if lo_t + SKIP_S * 1000 <= r["t_epoch_ms"] <= hi_t and not r.get("warmup")]
        hits = sum(1 for r in judged if _judged_name(r, kind) == name)
        share = hits / len(judged) if judged else 0.0
        how = "first by cpu %" if kind == "cpu" else "largest resident memory among the listed processes"
        crits.append(_crit("names_" + name, len(judged) >= MIN_JUDGED and share >= NAME_SHARE,
                           "%s was %s in %d of %d samples (%.0f %%; need %.0f %%) over %.0f s" % (
                               name, how, hits, len(judged), 100 * share, 100 * NAME_SHARE, (hi_t - lo_t) / 1000.0)))

    def in_a_range(t: int) -> bool:
        return any(lo <= t <= hi for lo, hi in ranges.values())

    # 2. kernel threads
    both = [r for r in rows if not r.get("warmup") and isinstance(r.get("procs"), dict)
            and isinstance(r["procs"].get("n_kthreads"), int) and isinstance(r["procs"].get("n_ppid2"), int)]
    leaked = sorted({e["name"] for r in rows for e in (r.get("top") or []) if isinstance(e, dict) and isinstance(e.get("name"), str)
                     and e["name"].startswith(KERNEL_PREFIXES)})
    if both:
        relation = _median([r["procs"]["n_kthreads"] - (r["procs"]["n_ppid2"] + 1) for r in both])
        flagged = _median([r["procs"]["n_kthreads"] for r in both])
        ok = abs(relation) <= KERNEL_RELATION_TOLERANCE and flagged >= 1 and not leaked
        crits.append(_crit("kernel_threads", ok, "median flagged %.0f; median of flagged minus (ppid-2 count + 1) is %.1f (allowed +-%d); "
                                                 "kernel-looking names in the process list: %s" % (
                                                     flagged, relation, KERNEL_RELATION_TOLERANCE, ", ".join(leaked) or "none")))
    else:
        crits.append(_crit("kernel_threads", False, "no sample carries both counts"))

    # 3. attribution at idle and under load
    idle = [r for r in rows if not r.get("warmup") and not in_a_range(r["t_epoch_ms"]) and _num(r.get("unattributed_cpu_pct"))]
    if len(idle) >= MIN_IDLE_SAMPLES:
        vals = [abs(r["unattributed_cpu_pct"]) for r in idle]
        med, mx = _median(vals), max(vals)
        crits.append(_crit("unattributed_idle", med <= UNATTRIBUTED_IDLE_MEDIAN and mx <= UNATTRIBUTED_IDLE_MAX,
                           "idle samples %d: median |unattributed| %.2f pp (limit %.1f), maximum %.2f pp (limit %.1f)" % (
                               len(idle), med, UNATTRIBUTED_IDLE_MEDIAN, mx, UNATTRIBUTED_IDLE_MAX)))
    else:
        crits.append(_crit("unattributed_idle", False, "only %d idle samples (at least %d are needed)" % (len(idle), MIN_IDLE_SAMPLES)))
    if "dtw_hashloop" in ranges:
        lo_t, hi_t = ranges["dtw_hashloop"]
        diffs, unat = [], []
        for r in rows:
            if not (lo_t + SKIP_S * 1000 <= r["t_epoch_ms"] <= hi_t) or r.get("warmup"):
                continue
            try:
                parts = (math.fsum(e["cpu_pct"] for e in r["top"]) + r["other"]["cpu_pct"] + r["kernel_threads_cpu_pct"]
                         + r["self"]["cpu_pct"] + r["self"]["children_cpu_pct"] + r["unattributed_cpu_pct"])
                diffs.append(abs(r["cpu_pct"] - parts))
                unat.append(abs(r["unattributed_cpu_pct"]))
            except (KeyError, TypeError):
                continue
        if diffs:
            med = _median(diffs)
            crits.append(_crit("reconciliation_load", med <= RECONCILIATION_MEDIAN,
                               "under dtw_hashloop, %d samples: median |overall - sum of its parts| %.2f pp (limit %.1f); median |unattributed| %.2f pp "
                               "(for information)" % (len(diffs), med, RECONCILIATION_MEDIAN, _median(unat))))
        else:
            crits.append(_crit("reconciliation_load", False, "no complete sample under dtw_hashloop"))
    else:
        crits.append(_crit("reconciliation_load", False, "cannot be evaluated: dtw_hashloop never appeared"))

    # 4. tick ratio
    ratios = []
    for r in rows:
        if all(_num(r.get(k)) for k in ("d_total_ticks", "n_cores", "clk_tck", "dt_s")) and r["dt_s"] > 0 and r["n_cores"] > 0:
            ratios.append(r["d_total_ticks"] / (r["n_cores"] * r["clk_tck"] * r["dt_s"]))
    if ratios:
        med = _median(ratios)
        crits.append(_crit("tick_ratio", TICK_RATIO_RANGE[0] <= med <= TICK_RATIO_RANGE[1],
                           "median d_total / (cores x tick rate x window) %.4f over %d samples (allowed %.2f to %.2f)" % (
                               med, len(ratios), TICK_RATIO_RANGE[0], TICK_RATIO_RANGE[1])))
    else:
        crits.append(_crit("tick_ratio", False, "no sample has the counters to compute it"))

    # 5. the sampler's own cost
    own = [r["self"]["cpu_pct"] + r["self"]["children_cpu_pct"] for r in rows if isinstance(r.get("self"), dict)
           and _num(r["self"].get("cpu_pct")) and _num(r["self"].get("children_cpu_pct"))]
    if own:
        med = _median(own)
        crits.append(_crit("self_overhead", round(med, ROUND) <= SELF_OVERHEAD_MAX,
                           "median own share (itself plus its children) %.2f pp of the machine over %d samples (limit %.1f)" % (
                               med, len(own), SELF_OVERHEAD_MAX)))
    else:
        crits.append(_crit("self_overhead", False, "no sample carries the sampler's own share"))

    # 6. hardware readings
    if not start.get("hw"):
        crits.append(_crit("hardware", False, "the logger was started without --hw: run the smoke test again with --hw"))
    else:
        hw_every = start.get("hw_every_s") if _num(start.get("hw_every_s")) and start["hw_every_s"] > 0 else 15.0
        objs = [r["hw"] for r in rows if isinstance(r.get("hw"), dict)]
        expected = int((times[-1] - times[0]) / 1000.0 / hw_every) + 1
        bad = 0
        values = {"arm_clock": 0, "throttled": 0}
        reasons: Dict[str, int] = {}
        for h in objs:
            for label, v, e in (("arm_clock", h.get("arm_clock_hz"), h.get("arm_clock_err")),
                                ("throttled", h.get("throttled_hex"), h.get("throttled_err"))):
                if v is not None:
                    values[label] += 1
                elif isinstance(e, str) and e:
                    reasons[label + ":" + e] = reasons.get(label + ":" + e, 0) + 1
                else:
                    bad += 1
        ok = len(objs) >= HW_SHARE * expected and bad == 0
        crits.append(_crit("hardware", ok, "%d readings of about %d expected; arm clock value in %d, throttled value in %d; null with a reason: %s; "
                                           "null without a reason: %d" % (len(objs), expected, values["arm_clock"], values["throttled"],
                                                                          ", ".join("%s x%d" % kv for kv in sorted(reasons.items())) or "none", bad)))

    # 7. cadence and size
    interval = start.get("interval_s") if _num(start.get("interval_s")) else 3.0
    dts = [r["dt_s"] for r in rows if _num(r.get("dt_s"))]
    lengths = list(line_lengths) if line_lengths is not None else [len(json.dumps(r, separators=(",", ":")).encode("utf-8")) + 1 for r in records]
    longest = max(lengths) if lengths else 0
    med_dt = _median(dts)
    ok = med_dt is not None and abs(med_dt - interval) <= DT_TOLERANCE_S and longest <= LINE_MAX_BYTES
    crits.append(_crit("cadence_and_size", ok, "median window %s s (interval %s s, allowed +-%.2f); longest line %d bytes (limit %d)" % (
        "n/a" if med_dt is None else "%.4f" % med_dt, interval, DT_TOLERANCE_S, longest, LINE_MAX_BYTES)))

    # 8. always present
    n = len(rows)
    temp = sum(1 for r in rows if _num(r.get("temp_c"))) / n
    freq = sum(1 for r in rows if _num(r.get("freq_khz_reported"))) / n
    crits.append(_crit("always_present", temp >= PRESENT_SHARE and freq >= PRESENT_SHARE,
                       "temperature present in %.1f %% of samples, reported frequency in %.1f %% (need %.0f %%)" % (
                           100 * temp, 100 * freq, 100 * PRESENT_SHARE)))

    order = {cid: i for i, cid in enumerate(ids)}
    crits.sort(key=lambda c: order[c["id"]])
    return {"criteria": crits, "info": info, "overall": all(c["pass"] for c in crits)}


def render(res: Mapping[str, Any]) -> str:
    info = res["info"]
    lines = ["Smoke test checks (design note section 8; every threshold is our choice, not derived from anything)",
             "samples %s, interval %s s, python %s, hardware readings asked for: %s, vcgencmd found: %s" % (
                 info["samples"], info["interval_s"], info["python"], info["hw"], info["vcgencmd_found"]), ""]
    for c in res["criteria"]:
        lines.append("%-5s %-22s %s" % ("PASS" if c["pass"] else "FAIL", c["id"], c["detail"]))
    lines += ["", "OVERALL: %s" % ("PASS" if res["overall"] else "FAIL"), ""]
    return "\n".join(lines)


def main(argv: Optional[Sequence[str]] = None) -> int:
    p = argparse.ArgumentParser(prog="check_proc_smoke", description="Pass/fail checks of the proc logger smoke test (reads one file).")
    p.add_argument("--logger", required=True, help="the smoke-test file written by pi/proc_logger.py")
    args = p.parse_args(argv)
    try:
        try:
            with open(args.logger, "rb") as handle:
                raw = handle.read()
        except OSError as exc:
            raise InputError("logger file %s: cannot be read (%s)" % (Path(args.logger).name, type(exc).__name__))
        records: List[Dict[str, Any]] = []
        lengths: List[int] = []
        for line in raw.split(b"\n"):
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line.decode("utf-8"))
            except (UnicodeDecodeError, ValueError):
                continue
            if isinstance(rec, dict):
                records.append(rec)
                lengths.append(len(line) + 1)
        res = check(records, line_lengths=lengths)
    except InputError as exc:
        print("ERROR " + str(exc), file=sys.stderr)
        return 2
    sys.stdout.write(render(res))
    return 0 if res["overall"] else 1


if __name__ == "__main__":
    sys.exit(main())
