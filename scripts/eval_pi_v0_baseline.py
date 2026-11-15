#!/usr/bin/env python3
"""Offline evaluation of the FROZEN Pi temperature model v0 on logged data (Phase 0 baseline for model v1).

READ-ONLY. Nothing is fitted. v0 is used exactly as frozen (notes/PI_MODEL_V0_FROZEN_2026-11-08.json, sha256 pinned below)
and is given the CPU load that actually happened, so every number is a what-if with known load, not a forecast.

Three protocols, all with the sign convention error = prediction minus actual (negative = v0 predicted too low):
  one_step       origin = a reading, target = the next reading (about 3 s later); the actual temperature at the origin is used.
  free_run       per phase: origin = the first reading of the phase that has a cpu reading before it; every later reading in
                 the phase is predicted from that one origin with the realised CPU load. The origin itself is not scored.
  horizon_pairs  the committed scorer's pairs (scripts/score_pi_apps_session.py build_session_pairs): horizons 15, 30, 60, 120,
                 240 and 300 s, target = nearest reading within +/-1.5 s. This is the protocol of the 5.119 C figure of
                 notes/PI_APPS_SESSION_RESULTS_2026-11-09.md (n 1182, targets above 69.0 C, pooled over the six horizons).

HOLDOUT GUARD. The Thursday files (smoke_1.jsonl, thu_logger.jsonl, thu_events.jsonl and notes/PI_PROC_TRIALS_REPORT_2026-11-15.*)
are refused by NAME before any file is opened. The tool never writes into notes/_pi_runs or notes/_formula and never overwrites.
Standard library only. The committed scorer and fit tool are imported read-only (parsers, held-load integral, pair builder).
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import math
import statistics
import sys
from pathlib import Path
from typing import Any, Dict, List, NamedTuple, Optional, Sequence, Tuple

ROOT = Path(__file__).resolve().parents[1]
SCORER = "scripts/score_pi_apps_session.py"
V0_FILE = "notes/PI_MODEL_V0_FROZEN_2026-11-08.json"
V0_SHA256 = "d0e9890dd93e8a3d2a839e17349589bbef30bcc663d4d2534639e54578f200ce"    # notes/PI_APPS_SESSION_SCORE_2026-11-09.stdout.txt line 2
ABOVE_C = 69.0                                                                       # E1 threshold, freeze note section 5
HOLDOUT_NAMES = ("smoke_1.jsonl", "thu_logger.jsonl", "thu_events.jsonl")
HOLDOUT_PREFIX = "PI_PROC_TRIALS_REPORT_2026-11-15"
PROTECTED_DIRS = ("_pi_runs", "_formula")
GAP_LIMIT_S = 3.5                                                                    # the results note counts gaps longer than this
STATUS_TEXT = ("Phase 0 baseline. Frozen model v0 is evaluated as it is; nothing is fitted; v0 is given the realised CPU load "
               "(what-if, not a forecast). Holdout files are never opened.")


def _load_scorer() -> Any:
    spec = importlib.util.spec_from_file_location("score_pi_apps_session_for_eval_v0", ROOT / SCORER)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


S = _load_scorer()
fit = S.fit
HORIZONS_S = tuple(fit.HORIZONS_S)


class InputError(Exception):
    """An input is not acceptable. The message names the file by its base name only."""


class HoldoutError(InputError):
    """A holdout file was named. Raised before anything is opened."""


class Segment(NamedTuple):
    name: str
    kind: str
    level: Any
    start_ms: int
    end_ms: int


class Spec(NamedTuple):
    ident: str
    receiver: str
    receiver_sha256: Optional[str]
    phase_log: Optional[str]
    phase_kind: Optional[str]        # "stimulus" | "runner" | None
    phase_log_sha256: Optional[str]
    origin_after: Optional[str]      # phase whose stop request starts the scored span (the scorer's rule for the apps session)
    note: str


# ----------------------------------------------------------------------------------------------------------------------
# Guards and inputs
# ----------------------------------------------------------------------------------------------------------------------
def refuse_holdout(path: Any) -> None:
    name = Path(path).name
    if name in HOLDOUT_NAMES or name.startswith(HOLDOUT_PREFIX):
        raise HoldoutError("%s is a holdout file and is never opened" % name)


def sha256_file(path: Any) -> str:
    return S.sha256_file(path)


def _check_pinned(path: Path, expected: Optional[str], label: str) -> str:
    digest = sha256_file(path)
    if expected is not None and digest != expected:
        raise InputError("%s %s: sha256 %s differs from the pinned %s" % (label, path.name, digest, expected))
    return digest


def load_v0(path: Any = ROOT / V0_FILE, expected_sha: str = V0_SHA256) -> Any:
    path = Path(path)
    refuse_holdout(path)
    digest = sha256_file(path)
    if digest != expected_sha:
        raise InputError("model %s: sha256 %s is not the frozen v0 (%s)" % (path.name, digest, expected_sha))
    return S.load_model(path)


def load_receiver_series(path: Any) -> Any:
    refuse_holdout(path)
    return S.load_receiver(path)


def load_segments(path: Any, kind: str, origin_after: Optional[str]) -> Tuple[List[Segment], Tuple[int, int]]:
    """(phases as segments, scored span). Span: first phase start to the end record; with origin_after it starts at that
    phase's end (stimulus log) or stop request (runner log), the scorer's whole-session rule."""
    refuse_holdout(path)
    if kind == "stimulus":
        phases, _, end_ms = fit.load_stimulus(path)
        segs = [Segment(p.name, p.kind, p.level, p.start_ms, p.end_ms) for p in phases]
        lo = segs[0].start_ms
        hi = end_ms
    elif kind == "runner":
        run = S.load_runlog(path)
        if run.end is None or not isinstance(run.end.get("t_epoch_ms"), int) or not run.phases:
            raise InputError("runner log %s: no end record or no phase" % Path(path).name)
        hi = run.end["t_epoch_ms"]
        segs = []
        for p in run.phases:
            end = p.stop_ms if p.stop_ms is not None else (p.end_ms if p.end_ms is not None else hi)
            segs.append(Segment(p.name, str(p.kind), p.level_listed, p.start_ms, end))
        lo = segs[0].start_ms
    else:
        raise InputError("phase log kind %r is not 'stimulus' or 'runner'" % (kind,))
    if origin_after is not None:
        match = [s for s in segs if s.name == origin_after]
        if not match:
            raise InputError("phase log %s: no phase named %s" % (Path(path).name, origin_after))
        lo = match[0].end_ms
    return segs, (lo, hi)


# ----------------------------------------------------------------------------------------------------------------------
# Errors
# ----------------------------------------------------------------------------------------------------------------------
def _stats(errs: Sequence[float]) -> Dict[str, Any]:
    n = len(errs)
    if n == 0:
        return {"n": 0, "mean_error": None, "rmse": None, "mae": None}
    return {"n": n, "mean_error": math.fsum(errs) / n, "rmse": math.sqrt(math.fsum(e * e for e in errs) / n),
            "mae": math.fsum(abs(e) for e in errs) / n}


def summarise(obs: Sequence[Tuple[float, float]]) -> Dict[str, Any]:
    """obs = [(error, actual target temperature)], error = prediction minus actual. above_69: targets strictly above 69.0 C."""
    out = _stats([e for e, _ in obs])
    above = _stats([e for e, t in obs if t > ABOVE_C])
    out["above_69"] = {"n": above["n"], "mean_error": above["mean_error"], "rmse": above["rmse"]}
    return out


def _pair(origin: Any, target: Any, load: Any, label: str) -> Optional[Any]:
    segs = load.segments(origin.t_ms, target.t_ms)
    if segs is None:
        return None
    return fit.Pair(label, 0, origin.t_ms, target.t_ms, (target.t_ms - origin.t_ms) / 1000.0, origin.value, target.value, segs, segs)


def one_step_observations(model: Any, rx: Any, span: Tuple[int, int]) -> List[Tuple[float, float]]:
    load = fit.LoadSeries(rx.cpu.readings)
    lo, hi = span
    out: List[Tuple[float, float]] = []
    readings = rx.temp.readings
    for r0, r1 in zip(readings, readings[1:]):
        if r0.t_ms < lo or r1.t_ms > hi:
            continue
        pair = _pair(r0, r1, load, "one_step")
        if pair is not None:
            out.append((S.predict_v0(model, pair) - r1.value, r1.value))
    return out


def free_run_observations(model: Any, rx: Any, seg: Segment) -> List[Tuple[float, float]]:
    load = fit.LoadSeries(rx.cpu.readings)
    inside = rx.temp.window(seg.start_ms, seg.end_ms)
    origin_index = next((i for i, r in enumerate(inside) if load.at(r.t_ms) is not None), None)
    if origin_index is None:
        return []
    origin = inside[origin_index]
    out: List[Tuple[float, float]] = []
    for target in inside[origin_index + 1:]:
        pair = _pair(origin, target, load, "free_run")
        if pair is not None:
            out.append((S.predict_v0(model, pair) - target.value, target.value))
    return out


def horizon_observations(model: Any, rx: Any, span: Tuple[int, int]) -> Dict[int, List[Tuple[float, float]]]:
    pairs, _ = S.build_session_pairs(rx.temp, rx.cpu, span[0], span[1])
    out: Dict[int, List[Tuple[float, float]]] = {h: [] for h in HORIZONS_S}
    for p in pairs:
        out[p.horizon_s].append((S.predict_v0(model, p) - p.t_target, p.t_target))
    return out


# ----------------------------------------------------------------------------------------------------------------------
# One dataset
# ----------------------------------------------------------------------------------------------------------------------
def _range(values: Sequence[float]) -> Dict[str, Optional[float]]:
    return {"min": min(values) if values else None, "max": max(values) if values else None}


def _complete_samples(path: Path) -> Tuple[int, int]:
    """(sample records, samples carrying all three of temperature, cpu and memory)."""
    records, _ = S.read_jsonl(path, "receiver log")
    samples = [r for r in records if r.get("type") == "sample"]
    paired = 0
    for r in samples:
        meas = r.get("measurements") if isinstance(r.get("measurements"), dict) else {}
        if all(isinstance(meas.get(f), dict) and S._is_num(meas[f].get("value")) for f in S.FEATURES[:3]):
            paired += 1
    return len(samples), paired


def _inventory(rx: Any, rec_path: Path, receiver_sha: str, log_sha: Optional[str], segs: Sequence[Segment], spec: Spec) -> Dict[str, Any]:
    temp = rx.temp.readings
    dts = [(b.t_ms - a.t_ms) / 1000.0 for a, b in zip(temp, temp[1:])]
    n_samples, paired = _complete_samples(rec_path)
    return {"receiver": spec.receiver, "receiver_sha256": receiver_sha, "phase_log": spec.phase_log, "phase_log_sha256": log_sha,
            "sample_records": n_samples, "paired_samples": paired, "temperature_readings": len(temp),
            "cpu_readings": len(rx.cpu.readings), "memory_readings": len(rx.mem.readings),
            "first_ms": temp[0].t_ms if temp else None, "last_ms": temp[-1].t_ms if temp else None,
            "duration_s": (temp[-1].t_ms - temp[0].t_ms) / 1000.0 if len(temp) > 1 else 0.0,
            "sampling_interval_s": {"median": statistics.median(dts) if dts else None, "max": max(dts) if dts else None,
                                    "n_gaps_over_3_5_s": sum(1 for d in dts if d > GAP_LIMIT_S)},
            "temperature_c": _range([r.value for r in temp]), "cpu_pct": _range([r.value for r in rx.cpu.readings]),
            "memory_pct": _range([r.value for r in rx.mem.readings]),
            "n_temperature_above_69": sum(1 for r in temp if r.value > ABOVE_C),
            "phases": [{"name": s.name, "kind": s.kind, "level": s.level, "start_ms": s.start_ms, "end_ms": s.end_ms,
                        "duration_s": (s.end_ms - s.start_ms) / 1000.0} for s in segs]}


def evaluate_dataset(model: Any, runs_dir: Any, spec: Spec) -> Dict[str, Any]:
    runs_dir = Path(runs_dir)
    refuse_holdout(spec.receiver)
    if spec.phase_log is not None:
        refuse_holdout(spec.phase_log)
    rec_path = runs_dir / spec.receiver
    receiver_sha = _check_pinned(rec_path, spec.receiver_sha256, "receiver log")
    log_sha: Optional[str] = None
    if spec.phase_log is not None:
        log_path = runs_dir / spec.phase_log
        log_sha = _check_pinned(log_path, spec.phase_log_sha256, "phase log")
    rx = load_receiver_series(rec_path)
    temp = rx.temp.readings
    if spec.phase_log is None:
        segs = [Segment("whole_log", "none", None, temp[0].t_ms, temp[-1].t_ms)] if temp else []
        span = (segs[0].start_ms, segs[0].end_ms) if segs else (0, 0)
    else:
        segs, span = load_segments(runs_dir / spec.phase_log, spec.phase_kind or "", spec.origin_after)
    rows: List[Dict[str, Any]] = []
    free_all: List[Tuple[float, float]] = []
    for seg in segs:
        window = rx.temp.window(seg.start_ms, seg.end_ms)
        cpu_in = [r.value for r in rx.cpu.window(seg.start_ms, seg.end_ms)]
        fr = free_run_observations(model, rx, seg)
        free_all.extend(fr)
        rows.append({"name": seg.name, "kind": seg.kind, "level": seg.level, "start_ms": seg.start_ms, "end_ms": seg.end_ms,
                     "duration_s": (seg.end_ms - seg.start_ms) / 1000.0, "n_readings": len(window),
                     "temperature_c": {**_range([r.value for r in window]),
                                       "mean": math.fsum(r.value for r in window) / len(window) if window else None},
                     "cpu_mean_pct": math.fsum(cpu_in) / len(cpu_in) if cpu_in else None,
                     "one_step": summarise(one_step_observations(model, rx, (seg.start_ms, seg.end_ms))),
                     "free_run": summarise(fr)})
    by_h = horizon_observations(model, rx, span)
    pooled = [o for h in HORIZONS_S for o in by_h[h]]
    return {"dataset": spec.ident, "note": spec.note, "span_ms": list(span), "inventory": _inventory(rx, rec_path, receiver_sha, log_sha, segs, spec),
            "protocols": {"one_step": summarise(one_step_observations(model, rx, span)), "free_run": summarise(free_all),
                          "horizon_pairs": {"pooled": summarise(pooled), "per_horizon": {str(h): summarise(by_h[h]) for h in HORIZONS_S}}},
            "phases": rows}


# ----------------------------------------------------------------------------------------------------------------------
# The datasets of Phase 0 (every non-holdout receiver log that holds temperature readings; inputs pinned by sha256)
# ----------------------------------------------------------------------------------------------------------------------
REGISTRY: List[Spec] = [
    Spec('tiny_2026-10-12_2220', 'receiver_20261012T222025Z.jsonl', '536a71fff881c7cbe5dab6641a3285561435d2322de32c9642aa342a80fafdf5',
         None, None, None, None,
         '5 samples; purpose not verified'),
    Spec('dry_run_2026-10-12', 'receiver_20261012T222821Z.jsonl', 'e110edbe2c10418da8f0a1998c56badf27b1fddb6e1c364dfa3717fee9a67739',
         None, None, None, None,
         'receiver --dry-run, idle (notes/PI_RUNS_2026-10-12_DRYRUN_AND_LIVE.md); no phase log'),
    Spec('tiny_2026-10-13_0432', 'receiver_20261013T043219Z.jsonl', 'dacc7e70880002a60a43732bafb0a1605e85fcd0387673cd813cdf1daf35598c',
         None, None, None, None,
         '5 samples; purpose not verified'),
    Spec('live_idle_2026-10-13', 'receiver_20261013T044037Z.jsonl', '30faf4039c1b1dc104977f468a9ba2853de46520c61b3dd9138c098c3983fc8a',
         None, None, None, None,
         'live run, idle (notes/PI_RUNS_2026-10-12_DRYRUN_AND_LIVE.md); no phase log'),
    Spec('tiny_2026-10-27_1920', 'receiver_20261027T192004Z.jsonl', '7974d8d7eb068316c5839a9bbf52201253e3973274019bf5b25678dac5476045',
         None, None, None, None,
         '5 samples; purpose not verified'),
    Spec('session1_2026-10-27', 'receiver_20261027T193146Z.jsonl', '12a9ae1ce968588aca94547bf13219c11baa6f6d2193d82be53a6e2475b31011',
         'stimulus_session1.jsonl', 'stimulus', '3151dc8e7d610b50de049120f286a4ca0ee40203a8147851e673be0469181bfd', None,
         'session 1 (notes/PI_SESSION1_RESULTS_2026-10-27.md); stimulus log covers 90 s of a 1434 s receiver log'),
    Spec('tiny_2026-10-30_0510', 'receiver_20261030T051057Z.jsonl', '142396b5e0eea30a7fe64c8d858cb3f1538ac759d00fdc45a1783f58d80a7ad4',
         None, None, None, None,
         '5 samples; purpose not verified'),
    Spec('run1_2026-10-30', 'receiver_20261030T051323Z.jsonl', '80542581cbc3ff3f621c8df9861c24d6a213cab699f1304fd23da077989e4104',
         'stimulus_pred1.jsonl', 'stimulus', 'feaea8fbe9d2805e4b57121eeb40db73ecfb6d09ec8afeb403ca301ae3278386', None,
         'prediction run 1; the data v0 was fitted on (in-sample for v0)'),
    Spec('idle_2026-11-02', 'receiver_20261102T000724Z.jsonl', '0796e80e99e41ad52e028b8d334998e778eec34dea8f46644e1596a4c0c7f531',
         None, None, None, None,
         'idle-level log (cpu max 3.36 %); no phase log; purpose not verified'),
    Spec('apps_attempt1_2026-11-10', 'receiver_20261110T024333Z.jsonl', 'f297b9ed580891881a8031bee227b6864c7f98711dc3b903ac0c3ec0dd54e660',
         'apps_session.jsonl', 'runner', 'cd1e1cdb65a178ee1873aeee6a4386816961b00efa7174b70afcdd396eaf4f12', None,
         'apps session attempt 1, ABORTED by SIGINT during A2_alone (notes/PI_APPS_SESSION_RESULTS_2026-11-09.md section 2)'),
    Spec('apps_session2_2026-11-10', 'receiver_20261110T030822Z.jsonl', 'bee5ec9d6a6ffb2f231151473365ead30a95197f8e04c7e721382f03c20ebdc0',
         'apps_session_2.jsonl', 'runner', 'eec7a6aab6343fc5a978f38d59ff893fb0e16fc645f7672a82e99fe12a10dc95', 'idle_baseline',
         "apps session attempt 2, completed; v0's test set on 2026-11-09/10; span = the scorer's whole-session span"),
]


def _check_out(raw: str) -> Path:
    out = Path(raw)
    parts = {p for p in out.resolve().parts}
    if any(d in parts for d in PROTECTED_DIRS):
        raise InputError("--out %s is inside a protected run folder (%s)" % (out.name, ", ".join(PROTECTED_DIRS)))
    if out.exists():
        raise InputError("--out %s exists; this tool never overwrites" % out.name)
    refuse_holdout(out)
    return out


def main(argv: Optional[Sequence[str]] = None, *, registry: Optional[Sequence[Spec]] = None) -> int:
    ap = argparse.ArgumentParser(description="Evaluate frozen Pi temperature model v0 on logged data (read-only; nothing is fitted).")
    ap.add_argument("--runs-dir", default=str(ROOT / "notes" / "_pi_runs"))
    ap.add_argument("--model", default=str(ROOT / V0_FILE))
    ap.add_argument("--out", required=True, help="JSON report to create (never inside notes/_pi_runs or notes/_formula; never overwritten)")
    args = ap.parse_args(argv)
    specs = list(REGISTRY if registry is None else registry)
    out = _check_out(args.out)
    model = load_v0(args.model)
    reports = [evaluate_dataset(model, args.runs_dir, spec) for spec in specs]
    doc = {"status": STATUS_TEXT, "v0": {"path": V0_FILE, "sha256": sha256_file(args.model), "a": model.a, "b": model.b, "tau_s": model.tau},
           "sign_convention": "error = prediction minus actual; above_69 = targets strictly above 69.0 C",
           "holdout_guard": {"names": list(HOLDOUT_NAMES), "prefix": HOLDOUT_PREFIX}, "datasets": reports}
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "x", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(doc, indent=2, sort_keys=False) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
