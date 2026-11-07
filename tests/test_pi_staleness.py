"""twin/pi_staleness.py: the read-only staleness monitor for the pi_0 Thing.

Four groups of tests:
  1. classify(): every state, the precedence order, the exact boundary.
  2. The poll loop with a fake client and a fake clock: transitions only, session
     change event, Ditto failure -> UNKNOWN and back.
  3. The read-only guarantee: only GET ever reaches the client, and the module
     source has no write call to Ditto.
  4. REPLAY: the two real receiver logs (git-ignored, so skipped on a clean
     checkout) fed through classify() as a simulated 1 s poll. The Ditto `link`
     timestamp is simulated by each record's received_at_ms.
"""
from __future__ import annotations

import ast
import contextlib
import importlib.util
import io
import json
import math
import tempfile
import unittest
from pathlib import Path

from tests.helpers import FakeDitto, ditto_pointed_at, good_message
from twin import pi_protocol as pp
from twin import pi_receiver as pr
from twin import pi_staleness as ps
from twin.config import FAILURE_TOLERANCE_SEC, thing

ROOT = Path(__file__).resolve().parents[1]
NOW = 1_800_000_000_000          # an arbitrary epoch-ms "now" for the pure tests
TOL = 9.0
SESSION = "aaaa1111bbbb2222"
VALUES = {
    "cpu_utilization": 1.24,
    "memory_utilization": 31.12,
    "cpu_temperature_c": 40.78,
    "cpu_frequency_khz": 600000,
}
FEATURE_NAMES = tuple(VALUES)


# ---------------------------------------------------------------------------
# Builders for Ditto-shaped data
# ---------------------------------------------------------------------------
def feat(value):
    return {"properties": {"value": value}}


def features_obj(last_received=NOW - 1000, session=SESSION, values=None, omit=(), link="default"):
    """The Thing's `features` object as pi_0 holds it after the receiver's PATCH."""
    vals = dict(VALUES if values is None else values)
    out = {name: feat(v) for name, v in vals.items() if name not in omit}
    if link == "default":
        props = {"last_seq": 41}
        if session is not None:
            props["session_id"] = session
        if last_received is not None:
            props["last_received_epoch_ms"] = last_received
        out["link"] = {"properties": props}
    elif link is not None:
        out["link"] = link
    return out


def ok(**kw):
    return ps.Snapshot("ok", features=features_obj(**kw))


def thing_body(**kw):
    return {"thingId": thing("pi_0"), "features": features_obj(**kw)}


class Reply:
    """Minimal stand-in for requests.Response."""

    def __init__(self, status=200, body=None, bad_json=False):
        self.status_code = status
        self._body = body
        self._bad = bad_json

    def json(self):
        if self._bad:
            raise ValueError("not json")
        return self._body


class FakeClient:
    """Stands in for twin.ditto_client.ditto and records every call."""

    def __init__(self, responder):
        self.responder = responder
        self.calls = []

    def __call__(self, method, path, **kwargs):
        self.calls.append((method, path, kwargs))
        out = self.responder(len(self.calls))
        if isinstance(out, Exception):
            raise out
        return out


class FakeTime:
    """One fake clock for the wall clock, the monotonic clock and sleep."""

    def __init__(self, start_ms=NOW):
        self.start = start_ms
        self.ms = start_ms

    def clock_ms(self):
        return int(round(self.ms))

    def monotonic(self):
        return (self.ms - self.start) / 1000.0

    def sleep(self, seconds):
        self.ms += seconds * 1000.0


# ---------------------------------------------------------------------------
# 1. classify()
# ---------------------------------------------------------------------------
class ClassifyStateTests(unittest.TestCase):
    def test_synchronized(self):
        v = ps.classify(ok(), NOW, TOL)
        self.assertEqual(v.state, ps.SYNCHRONIZED)
        self.assertAlmostEqual(v.age_s, 1.0)

    def test_age_equal_to_tolerance_is_synchronized(self):
        v = ps.classify(ok(last_received=NOW - 9000), NOW, TOL)
        self.assertEqual(v.state, ps.SYNCHRONIZED)
        self.assertAlmostEqual(v.age_s, 9.0)

    def test_one_millisecond_over_tolerance_is_stale(self):
        v = ps.classify(ok(last_received=NOW - 9001), NOW, TOL)
        self.assertEqual(v.state, ps.STALE)
        self.assertAlmostEqual(v.age_s, 9.001)

    def test_boundary_survives_float_representation(self):
        # 1.1 * 1000 is 1100.0000000000002 in binary floating point
        self.assertEqual(ps.classify(ok(last_received=NOW - 1100), NOW, 1.1).state, ps.SYNCHRONIZED)
        self.assertEqual(ps.classify(ok(last_received=NOW - 1101), NOW, 1.1).state, ps.STALE)

    def test_zero_age_is_synchronized(self):
        self.assertEqual(ps.classify(ok(last_received=NOW), NOW, TOL).state, ps.SYNCHRONIZED)

    def test_stale_reason_names_age_and_tolerance(self):
        v = ps.classify(ok(last_received=NOW - 30000), NOW, TOL)
        self.assertEqual(v.state, ps.STALE)
        self.assertIn("30.0", v.reason)
        self.assertIn("9.0", v.reason)

    def test_each_missing_feature_is_incomplete_and_named(self):
        for name in FEATURE_NAMES:
            with self.subTest(missing=name):
                v = ps.classify(ok(omit=(name,)), NOW, TOL)
                self.assertEqual(v.state, ps.INCOMPLETE)
                self.assertIn(name, v.reason)
                for other in FEATURE_NAMES:
                    if other != name:
                        self.assertNotIn(other, v.reason)

    def test_several_missing_features_are_all_named(self):
        v = ps.classify(ok(omit=("cpu_utilization", "cpu_frequency_khz")), NOW, TOL)
        self.assertEqual(v.state, ps.INCOMPLETE)
        self.assertIn("cpu_utilization", v.reason)
        self.assertIn("cpu_frequency_khz", v.reason)

    def test_non_numeric_values_are_incomplete(self):
        for bad in ("41.0", None, True, False, float("nan"), float("inf"), [1], {"a": 1}):
            with self.subTest(value=repr(bad)):
                vals = dict(VALUES, cpu_temperature_c=bad)
                v = ps.classify(ok(values=vals), NOW, TOL)
                self.assertEqual(v.state, ps.INCOMPLETE)
                self.assertIn("cpu_temperature_c", v.reason)

    def test_feature_without_properties_or_value_is_missing(self):
        feats = features_obj()
        feats["cpu_utilization"] = {}
        feats["memory_utilization"] = {"properties": {}}
        v = ps.classify(ps.Snapshot("ok", features=feats), NOW, TOL)
        self.assertEqual(v.state, ps.INCOMPLETE)
        self.assertIn("cpu_utilization", v.reason)
        self.assertIn("memory_utilization", v.reason)

    def test_integer_and_float_values_are_numeric(self):
        vals = dict(VALUES, cpu_utilization=0, cpu_frequency_khz=600000.0)
        self.assertEqual(ps.classify(ok(values=vals), NOW, TOL).state, ps.SYNCHRONIZED)

    def test_negative_age_is_clock_anomaly(self):
        v = ps.classify(ok(last_received=NOW + 1), NOW, TOL)
        self.assertEqual(v.state, ps.CLOCK_ANOMALY)
        self.assertLess(v.age_s, 0)

    def test_no_thing_is_no_link(self):
        self.assertEqual(ps.classify(ps.Snapshot("no_thing", "HTTP 404"), NOW, TOL).state, ps.NO_LINK)

    def test_thing_without_features_is_no_link(self):
        for feats in (None, {}):
            with self.subTest(features=feats):
                self.assertEqual(ps.classify(ps.Snapshot("ok", features=feats), NOW, TOL).state, ps.NO_LINK)

    def test_missing_or_empty_link_is_no_link(self):
        for link in (None, {}, {"properties": {}}, {"properties": None}):
            with self.subTest(link=link):
                feats = features_obj(link=None)
                if link is not None:
                    feats["link"] = link
                self.assertEqual(ps.classify(ps.Snapshot("ok", features=feats), NOW, TOL).state, ps.NO_LINK)

    def test_link_without_session_id_is_no_link(self):
        for session in (None, ""):
            with self.subTest(session=session):
                v = ps.classify(ok(session=session), NOW, TOL)
                self.assertEqual(v.state, ps.NO_LINK)
                self.assertIn("session_id", v.reason)

    def test_link_without_receipt_time_is_no_link(self):
        v = ps.classify(ok(last_received=None), NOW, TOL)
        self.assertEqual(v.state, ps.NO_LINK)
        self.assertIn("last_received_epoch_ms", v.reason)

    def test_unreachable_and_malformed_are_unknown(self):
        for kind in ("unreachable", "malformed"):
            with self.subTest(kind=kind):
                v = ps.classify(ps.Snapshot(kind, "detail"), NOW, TOL)
                self.assertEqual(v.state, ps.UNKNOWN)
                self.assertIsNone(v.age_s)

    def test_malformed_shapes_inside_an_ok_reply_are_unknown(self):
        cases = {
            "features is a list": ps.Snapshot("ok", features=[1, 2]),
            "link is a string": ps.Snapshot("ok", features=features_obj(link="x")),
            "link properties is a list": ps.Snapshot("ok", features=features_obj(link={"properties": [1]})),
            "receipt time is a string": ok(last_received="1800000000000"),
            "receipt time is a bool": ok(last_received=True),
            "receipt time is NaN": ok(last_received=float("nan")),
            "session id is a number": ok(session=7),
        }
        for label, snap in cases.items():
            with self.subTest(label):
                self.assertEqual(ps.classify(snap, NOW, TOL).state, ps.UNKNOWN)

    def test_unknown_is_never_stale_or_synchronized(self):
        for kind in ("unreachable", "malformed"):
            v = ps.classify(ps.Snapshot(kind, "x", features=features_obj(last_received=NOW - 60000)), NOW, TOL)
            self.assertNotIn(v.state, (ps.STALE, ps.SYNCHRONIZED))
            v = ps.classify(ps.Snapshot(kind, "x", features=features_obj()), NOW, TOL)
            self.assertNotIn(v.state, (ps.STALE, ps.SYNCHRONIZED))

    def test_invalid_tolerance_is_rejected(self):
        for bad in (-1.0, float("nan"), float("inf"), "9"):
            with self.subTest(tolerance=bad):
                with self.assertRaises(ValueError):
                    ps.classify(ok(), NOW, bad)

    def test_default_tolerance_is_the_repo_value(self):
        self.assertEqual(ps.DEFAULT_TOLERANCE_S, FAILURE_TOLERANCE_SEC)


class ClassifyPrecedenceTests(unittest.TestCase):
    """UNKNOWN, NO_LINK, CLOCK_ANOMALY, STALE, INCOMPLETE, SYNCHRONIZED."""

    def test_stale_beats_incomplete(self):
        v = ps.classify(ok(last_received=NOW - 20000, omit=("cpu_utilization",)), NOW, TOL)
        self.assertEqual(v.state, ps.STALE)

    def test_clock_anomaly_beats_incomplete(self):
        v = ps.classify(ok(last_received=NOW + 5000, omit=("cpu_utilization",)), NOW, TOL)
        self.assertEqual(v.state, ps.CLOCK_ANOMALY)

    def test_clock_anomaly_beats_stale_by_construction(self):
        # a negative age can never also be "older than the tolerance"; check the tolerance 0 edge
        v = ps.classify(ok(last_received=NOW + 1), NOW, 0.0)
        self.assertEqual(v.state, ps.CLOCK_ANOMALY)

    def test_unknown_beats_no_link(self):
        v = ps.classify(ps.Snapshot("malformed", "x", features=None), NOW, TOL)
        self.assertEqual(v.state, ps.UNKNOWN)

    def test_no_link_beats_incomplete(self):
        feats = features_obj(link=None, omit=("cpu_utilization",))
        self.assertEqual(ps.classify(ps.Snapshot("ok", features=feats), NOW, TOL).state, ps.NO_LINK)

    def test_incomplete_beats_synchronized(self):
        self.assertEqual(ps.classify(ok(omit=("cpu_frequency_khz",)), NOW, TOL).state, ps.INCOMPLETE)

    def test_incomplete_is_reported_even_when_other_features_are_fresh_looking(self):
        v = ps.classify(ok(values={"cpu_utilization": 1.0}), NOW, TOL)
        self.assertEqual(v.state, ps.INCOMPLETE)


# ---------------------------------------------------------------------------
# 2. read_snapshot(): how a Ditto reply becomes a Snapshot
# ---------------------------------------------------------------------------
class ReadSnapshotTests(unittest.TestCase):
    def snap(self, out):
        return ps.read_snapshot(FakeClient(lambda n: out), thing("pi_0"))

    def test_200_with_thing(self):
        s = self.snap(Reply(200, thing_body()))
        self.assertEqual(s.kind, "ok")
        self.assertIn("link", s.features)

    def test_404_is_no_thing(self):
        self.assertEqual(self.snap(Reply(404, {"status": 404})).kind, "no_thing")

    def test_other_http_errors_are_unreachable(self):
        for code in (401, 403, 500, 502, 503):
            with self.subTest(code=code):
                s = self.snap(Reply(code, {}))
                self.assertEqual(s.kind, "unreachable")
                self.assertIn(str(code), s.detail)

    def test_exceptions_are_unreachable_and_leak_no_message(self):
        class Boom(Exception):
            pass

        s = self.snap(Boom("LEAKMARKER-5521 connection detail"))
        self.assertEqual(s.kind, "unreachable")
        self.assertIn("Boom", s.detail)
        self.assertNotIn("LEAKMARKER-5521", s.detail)

    def test_bad_json_and_non_object_are_malformed(self):
        self.assertEqual(self.snap(Reply(200, bad_json=True)).kind, "malformed")
        for body in ([1], "text", 5, None):
            with self.subTest(body=body):
                self.assertEqual(self.snap(Reply(200, body)).kind, "malformed")

    def test_the_request_is_one_get_of_the_thing_with_a_timeout(self):
        client = FakeClient(lambda n: Reply(200, thing_body()))
        ps.read_snapshot(client, thing("pi_0"))
        self.assertEqual(len(client.calls), 1)
        method, path, kwargs = client.calls[0]
        self.assertEqual(method, "GET")
        self.assertEqual(path, "/api/2/things/" + thing("pi_0").replace(":", "%3A"))
        self.assertEqual(set(kwargs), {"timeout"})
        self.assertGreater(kwargs["timeout"], 0)


# ---------------------------------------------------------------------------
# 3. Monitor / poll loop with a fake client and clock
# ---------------------------------------------------------------------------
def pi_sending(times_ms, session_at=None):
    """Responder factory: the Pi's messages arrive at the given epoch-ms times.
    `session_at(t_ms)` picks the session id of the latest message."""

    def make(ft):
        def responder(n):
            now = ft.clock_ms()
            seen = [t for t in times_ms if t <= now]
            if not seen:
                return Reply(200, {"thingId": "x", "features": {}})
            last = max(seen)
            session = session_at(last) if session_at else SESSION
            return Reply(200, thing_body(last_received=last, session=session))

        return responder

    return make


def make_monitor(responder, ft, tmp=None, tolerance=TOL, lines=None):
    client = FakeClient(responder)
    mon = ps.Monitor(
        ditto_fn=client,
        thing_id=thing("pi_0"),
        tolerance_s=tolerance,
        clock_ms=ft.clock_ms,
        emit=(lines.append if lines is not None else (lambda s: None)),
        state_path=(Path(tmp) / "state.json") if tmp else None,
        log_path=(Path(tmp) / "transitions.jsonl") if tmp else None,
    )
    return mon, client


def read_jsonl(path):
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]


class MonitorLoopTests(unittest.TestCase):
    def run_loop(self, responder_factory, duration=60, tmp=None, lines=None, interval=1.0):
        ft = FakeTime()
        mon, client = make_monitor(responder_factory(ft), ft, tmp=tmp, lines=lines)
        ps.run(mon, interval_s=interval, duration_s=duration, monotonic=ft.monotonic, sleep=ft.sleep)
        return mon, client, ft

    def test_transitions_only_and_a_session_change_event(self):
        # messages every 3 s for 30 s, then silence, then a restarted Pi (new session) at 50 s
        msgs = [NOW + s * 1000 for s in list(range(0, 31, 3)) + [50, 53, 56, 59]]
        sess = lambda t: SESSION if t < NOW + 50000 else "cccc3333dddd4444"
        with tempfile.TemporaryDirectory() as tmp:
            lines = []
            mon, client, ft = self.run_loop(pi_sending(msgs, sess), duration=60, tmp=tmp, lines=lines)
            self.assertEqual(len(client.calls), 60)
            records = read_jsonl(Path(tmp) / "transitions.jsonl")
        transitions = [r for r in records if r["event"] == "transition"]
        self.assertEqual([(r["from"], r["to"]) for r in transitions],
                         [(None, ps.SYNCHRONIZED), (ps.SYNCHRONIZED, ps.STALE), (ps.STALE, ps.SYNCHRONIZED)])
        # last message at +30 s: age is 9.0 s at +39 (not stale), 10.0 s at +40 (stale)
        self.assertEqual(transitions[1]["at_ms"], NOW + 40000)
        self.assertEqual(transitions[2]["at_ms"], NOW + 50000)
        events = [r for r in records if r["event"] == "session_changed"]
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["at_ms"], NOW + 50000)
        self.assertEqual(len(records), 4)
        self.assertEqual(len(lines), 4)   # printed lines match logged lines: nothing printed per poll

    def test_no_duplicate_transition_lines_for_a_steady_state(self):
        msgs = [NOW + s * 1000 for s in range(0, 120, 3)]
        with tempfile.TemporaryDirectory() as tmp:
            self.run_loop(pi_sending(msgs), duration=100, tmp=tmp)
            records = read_jsonl(Path(tmp) / "transitions.jsonl")
        self.assertEqual([r["event"] for r in records], ["transition"])
        self.assertEqual(records[0]["to"], ps.SYNCHRONIZED)

    def test_age_growth_alone_is_not_a_transition(self):
        # one message, then silence for 100 s: SYNCHRONIZED -> STALE once, no repeats
        with tempfile.TemporaryDirectory() as tmp:
            self.run_loop(pi_sending([NOW]), duration=100, tmp=tmp)
            records = read_jsonl(Path(tmp) / "transitions.jsonl")
        self.assertEqual([r["to"] for r in records], [ps.SYNCHRONIZED, ps.STALE])

    def test_ditto_failure_is_unknown_then_recovers(self):
        msgs = [NOW + s * 1000 for s in range(0, 200, 3)]

        def factory(ft):
            inner = pi_sending(msgs)(ft)

            def responder(n):
                t = (ft.clock_ms() - NOW) / 1000.0
                if 20 <= t < 70:   # a 50 s outage, much longer than the tolerance
                    return ConnectionError("refused")
                return inner(n)

            return responder

        with tempfile.TemporaryDirectory() as tmp:
            self.run_loop(factory, duration=100, tmp=tmp)
            records = read_jsonl(Path(tmp) / "transitions.jsonl")
        self.assertEqual([(r["from"], r["to"]) for r in records],
                         [(None, ps.SYNCHRONIZED), (ps.SYNCHRONIZED, ps.UNKNOWN), (ps.UNKNOWN, ps.SYNCHRONIZED)])
        self.assertTrue(all(r["to"] != ps.STALE for r in records))
        self.assertEqual(records[1]["at_ms"], NOW + 20000)
        self.assertEqual(records[2]["at_ms"], NOW + 70000)

    def test_unknown_reason_never_contains_the_exception_text(self):
        ft = FakeTime()
        mon, _ = make_monitor(lambda n: ConnectionError("LEAKMARKER-5522 connection detail"), ft)
        v = mon.poll()
        self.assertEqual(v.state, ps.UNKNOWN)
        self.assertIn("ConnectionError", v.reason)
        self.assertNotIn("LEAKMARKER-5522", v.reason)

    def test_session_change_is_seen_across_an_unknown_gap(self):
        ft = FakeTime()
        replies = [
            Reply(200, thing_body(last_received=NOW, session="aaaa0001bbbb0001")),
            ConnectionError("x"),
            Reply(200, thing_body(last_received=NOW + 2000, session="aaaa0002bbbb0002")),
        ]
        mon, _ = make_monitor(lambda n: replies[n - 1], ft)
        with tempfile.TemporaryDirectory() as tmp:
            mon.log_path = Path(tmp) / "t.jsonl"
            for _ in replies:
                mon.poll()
                ft.sleep(1.0)
            records = read_jsonl(mon.log_path)
        self.assertEqual(sum(1 for r in records if r["event"] == "session_changed"), 1)

    def test_session_id_is_not_written_to_the_log_or_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            ft = FakeTime()
            mon, _ = make_monitor(lambda n: Reply(200, thing_body(last_received=NOW, session="sessionmarker0001")), ft, tmp=tmp)
            mon.poll()
            text = (Path(tmp) / "state.json").read_text(encoding="utf-8") + (Path(tmp) / "transitions.jsonl").read_text(encoding="utf-8")
        self.assertNotIn("sessionmarker0001", text)

    def test_state_file_holds_the_latest_verdict(self):
        msgs = [NOW + s * 1000 for s in range(0, 12, 3)]
        with tempfile.TemporaryDirectory() as tmp:
            ft = FakeTime()
            mon, _ = make_monitor(pi_sending(msgs)(ft), ft, tmp=tmp)
            ps.run(mon, interval_s=1.0, duration_s=30, monotonic=ft.monotonic, sleep=ft.sleep)
            state = json.loads((Path(tmp) / "state.json").read_text(encoding="utf-8"))
        self.assertEqual(state["state"], ps.STALE)
        self.assertEqual(state["tolerance_s"], TOL)
        self.assertEqual(state["polls"], 30)
        self.assertIn("age_s", state)
        self.assertIn("checked_at_ms", state)
        self.assertIn("state_since_ms", state)
        self.assertEqual(state["state_since_ms"], NOW + 19000)   # last message +9 s; age is 9.0 s at +18 s, 10.0 s at +19 s

    def test_no_paths_means_no_files(self):
        ft = FakeTime()
        mon, _ = make_monitor(lambda n: Reply(200, thing_body(last_received=NOW)), ft)
        before = set(Path.cwd().glob("*"))
        mon.poll()
        self.assertEqual(set(Path.cwd().glob("*")), before)

    def test_unwritable_outputs_do_not_stop_the_monitor(self):
        ft = FakeTime()
        lines = []
        with tempfile.TemporaryDirectory() as tmp:
            blocker = Path(tmp) / "afile"
            blocker.write_text("x", encoding="utf-8")
            mon = ps.Monitor(
                ditto_fn=FakeClient(lambda n: Reply(200, thing_body(last_received=NOW))),
                thing_id=thing("pi_0"), tolerance_s=TOL, clock_ms=ft.clock_ms, emit=lines.append,
                state_path=blocker / "state.json", log_path=blocker / "log.jsonl",
            )
            v = mon.poll()
            v2 = mon.poll()
        self.assertEqual(v.state, ps.SYNCHRONIZED)
        self.assertEqual(v2.state, ps.SYNCHRONIZED)
        self.assertEqual(sum(1 for line in lines if line.startswith("WARN")), 1)   # warned once, not per poll

    def test_loop_does_not_burst_after_a_slow_poll(self):
        ft = FakeTime()
        started = []

        def responder(n):
            started.append(ft.clock_ms())
            if n == 2:
                ft.sleep(2.5)    # the second GET takes 2.5 s
            return Reply(200, thing_body(last_received=ft.clock_ms()))

        mon, client = make_monitor(responder, ft)
        ps.run(mon, interval_s=1.0, duration_s=10, monotonic=ft.monotonic, sleep=ft.sleep)
        gaps = [b - a for a, b in zip(started, started[1:])]
        self.assertEqual(len(started), 9)                # 0, 1, then 3.5 s onward: the missed grid points are skipped
        self.assertTrue(all(g >= 1000 for g in gaps), gaps)


# ---------------------------------------------------------------------------
# 4. Command line
# ---------------------------------------------------------------------------
class CommandLineTests(unittest.TestCase):
    def run_main(self, argv, responder, tmp=None):
        ft = FakeTime()
        lines = []
        client = FakeClient(responder)
        code = ps.main(
            argv, ditto_fn=client, clock_ms=ft.clock_ms, emit=lines.append,
            state_path=(Path(tmp) / "s.json") if tmp else None,
            log_path=(Path(tmp) / "l.jsonl") if tmp else None,
            monotonic=ft.monotonic, sleep=ft.sleep,
        )
        return code, lines, client

    def test_once_synchronized_exits_0(self):
        code, lines, client = self.run_main(["--once"], lambda n: Reply(200, thing_body(last_received=NOW - 1000)))
        self.assertEqual(code, 0)
        self.assertEqual(len(client.calls), 1)
        self.assertEqual(len(lines), 1)
        self.assertIn(ps.SYNCHRONIZED, lines[0])

    def test_once_every_other_state_exits_1(self):
        cases = {
            ps.STALE: Reply(200, thing_body(last_received=NOW - 60000)),
            ps.INCOMPLETE: Reply(200, thing_body(last_received=NOW - 1000, omit=("cpu_utilization",))),
            ps.NO_LINK: Reply(404, {}),
            ps.UNKNOWN: ConnectionError("x"),
            ps.CLOCK_ANOMALY: Reply(200, thing_body(last_received=NOW + 60000)),
        }
        for state, out in cases.items():
            with self.subTest(state=state):
                code, lines, _ = self.run_main(["--once"], lambda n, out=out: out)
                self.assertEqual(code, 1)
                self.assertIn(state, lines[0])

    def test_tolerance_override(self):
        reply = Reply(200, thing_body(last_received=NOW - 15000))
        self.assertEqual(self.run_main(["--once"], lambda n: reply)[0], 1)
        self.assertEqual(self.run_main(["--once", "--tolerance", "20"], lambda n: reply)[0], 0)

    def test_default_tolerance_is_the_repo_value(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.run_main(["--once"], lambda n: Reply(200, thing_body(last_received=NOW)), tmp=tmp)
            state = json.loads((Path(tmp) / "s.json").read_text(encoding="utf-8"))
        self.assertEqual(state["tolerance_s"], FAILURE_TOLERANCE_SEC)

    def test_once_writes_state_but_appends_no_transition(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.run_main(["--once"], lambda n: Reply(200, thing_body(last_received=NOW)), tmp=tmp)
            self.assertTrue((Path(tmp) / "s.json").exists())
            self.assertFalse((Path(tmp) / "l.jsonl").exists())

    def test_usage_errors_exit_2(self):
        bad = (["--interval", "0"], ["--interval", "-1"], ["--tolerance", "0"], ["--tolerance", "x"],
               ["--duration", "0"], ["--duration", "abc"], ["--nope"], ["--interval", "nan"], ["--tolerance", "inf"])
        for argv in bad:
            with self.subTest(argv=argv):
                with contextlib.redirect_stderr(io.StringIO()):
                    with self.assertRaises(SystemExit) as cm:
                        self.run_main(argv, lambda n: Reply(200, thing_body()))
                self.assertEqual(cm.exception.code, 2)

    def test_loop_mode_runs_for_the_duration_and_returns_0(self):
        code, lines, client = self.run_main(["--interval", "1", "--duration", "5"],
                                            lambda n: Reply(200, thing_body(last_received=NOW)))
        self.assertEqual(code, 0)
        self.assertEqual(len(client.calls), 5)
        self.assertEqual(len(lines), 1)    # one initial transition, nothing per poll

    def test_default_output_files_are_git_ignored_names(self):
        for path in (ps.DEFAULT_STATE_PATH, ps.DEFAULT_LOG_PATH):
            self.assertEqual(path.parent, ROOT / "notes")
            self.assertTrue(path.name.startswith("_"))
        gitignore = ROOT / ".gitignore"
        if not gitignore.exists():
            self.skipTest(".gitignore not present")
        self.assertIn("notes/_*", gitignore.read_text(encoding="utf-8").splitlines())

    def test_nothing_is_written_to_the_run_log_directory(self):
        for path in (ps.DEFAULT_STATE_PATH, ps.DEFAULT_LOG_PATH):
            self.assertNotIn("_pi_runs", path.parts)


# ---------------------------------------------------------------------------
# 5. Read-only guarantee
# ---------------------------------------------------------------------------
class ReadOnlyTests(unittest.TestCase):
    def test_only_get_reaches_the_client_in_a_long_mixed_run(self):
        ft = FakeTime()
        replies = [
            lambda: Reply(200, thing_body(last_received=ft.clock_ms())),
            lambda: Reply(404, {}),
            lambda: ConnectionError("x"),
            lambda: Reply(200, bad_json=True),
            lambda: Reply(500, {}),
            lambda: Reply(200, thing_body(last_received=ft.clock_ms() - 99999)),
        ]
        mon, client = make_monitor(lambda n: replies[n % len(replies)](), ft)
        ps.run(mon, interval_s=1.0, duration_s=120, monotonic=ft.monotonic, sleep=ft.sleep)
        self.assertGreater(len(client.calls), 100)
        self.assertEqual({m for m, _, _ in client.calls}, {"GET"})
        for _, _, kwargs in client.calls:
            self.assertNotIn("json", kwargs)
            self.assertNotIn("content_type", kwargs)

    def test_only_get_on_the_wire_through_the_real_client(self):
        fake = FakeDitto(lambda method, path, body: (200, json.dumps(thing_body(last_received=NOW)).encode()))
        fake.start()
        self.addCleanup(fake.stop)
        from twin import ditto_client

        with ditto_pointed_at(fake):
            snap = ps.read_snapshot(ditto_client.ditto, thing("pi_0"))
        self.assertEqual(snap.kind, "ok")
        self.assertEqual(ps.classify(snap, NOW + 500, TOL).state, ps.SYNCHRONIZED)
        self.assertEqual([r["method"] for r in fake.requests], ["GET"])
        self.assertEqual(fake.requests[0]["path"], "/api/2/things/" + thing("pi_0").replace(":", "%3A"))
        self.assertEqual(fake.requests[0]["body"], b"")

    def test_real_client_http_errors_become_unknown_or_no_link(self):
        for status, expected in ((500, "unreachable"), (401, "unreachable"), (404, "no_thing")):
            with self.subTest(status=status):
                fake = FakeDitto(lambda method, path, body, s=status: (s, b"{}"))
                fake.start()
                try:
                    from twin import ditto_client

                    with ditto_pointed_at(fake):
                        snap = ps.read_snapshot(ditto_client.ditto, thing("pi_0"))
                    self.assertEqual(snap.kind, expected)
                    self.assertEqual({r["method"] for r in fake.requests}, {"GET"})
                finally:
                    fake.stop()

    def test_source_has_no_write_call_to_ditto(self):
        source = (ROOT / "twin" / "pi_staleness.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        write_words = {"PATCH", "PUT", "POST", "DELETE"}
        write_attrs = {"patch", "put", "post", "delete", "request"}
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                self.assertNotIn(node.value.strip().upper(), write_words, "write method name as a string literal")
            if isinstance(node, ast.Attribute):
                self.assertNotIn(node.attr, write_attrs, "write-like attribute %s" % node.attr)
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                names = [a.name for a in node.names]
                module = getattr(node, "module", None) or ""
                self.assertNotIn("requests", names + [module], "the monitor must use twin.ditto_client only")
                self.assertNotIn("ext", names, "the Extended API helper must not be imported")
                self.assertNotIn("ensure_ok", names)
                self.assertNotIn("urllib", module)
                self.assertNotIn("http", module.split("."))
            if isinstance(node, ast.Name):
                self.assertNotIn(node.id, {"ext", "requests", "httpx"})

    def test_every_client_call_in_the_source_passes_the_literal_get(self):
        tree = ast.parse((ROOT / "twin" / "pi_staleness.py").read_text(encoding="utf-8"))
        seen = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "ditto_fn":
                self.assertTrue(node.args, "ditto_fn called without a method")
                first = node.args[0]
                self.assertIsInstance(first, ast.Constant)
                self.assertEqual(first.value, "GET")
                seen.append(node)
        self.assertGreaterEqual(len(seen), 1)

    def test_names_match_what_the_receiver_writes(self):
        self.assertEqual(ps.LINK_FEATURE, pr.PI_LINK_FEATURE)
        self.assertEqual(ps.FEATURE_NAMES, tuple(pp.FEATURES))
        self.assertEqual(ps.PI_THING_ID, pr.PI_THING_ID)
        built = pr.build_patch_body(pp.validate_telemetry(good_message()), 123456)
        link_props = built[pr.PI_LINK_FEATURE]["properties"]
        self.assertEqual(set(link_props), {"session_id", "last_seq", "last_received_epoch_ms"})
        self.assertEqual(set(ps.LINK_FIELDS), {"session_id", "last_received_epoch_ms"})

    def test_a_real_receiver_patch_body_classifies_as_synchronized(self):
        t = pp.validate_telemetry(good_message())
        body = pr.build_patch_body(t, NOW - 2000)   # exactly what the receiver PATCHes
        snap = ps.Snapshot("ok", features=body)
        v = ps.classify(snap, NOW, TOL)
        self.assertEqual(v.state, ps.SYNCHRONIZED)
        self.assertAlmostEqual(v.age_s, 2.0)


# ---------------------------------------------------------------------------
# 6. REPLAY of the two real receiver logs (read-only)
# ---------------------------------------------------------------------------
RUN_DIR = ROOT / "notes" / "_pi_runs"
DRY_LOG = RUN_DIR / "receiver_20261012T222821Z.jsonl"
LIVE_LOG = RUN_DIR / "receiver_20261013T044037Z.jsonl"


def load_applied(path):
    out = []
    with open(path, "r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            if rec.get("type") == "sample" and rec.get("status") == "applied":
                out.append(rec)
    out.sort(key=lambda r: (r["received_at_ms"], r["seq"]))
    return out


def replay(applied, tolerance_s=TOL, interval_ms=1000, phase_ms=0):
    """Simulate a monitor polling every `interval_ms`, starting `phase_ms` after the first
    message. At each poll the simulated Ditto holds what the receiver would have PATCHed so
    far: the features accumulate (merge-patch: an omitted feature keeps its old value) and
    `link.last_received_epoch_ms` is the latest received_at_ms. Returns a summary dict.
    """
    t0 = applied[0]["received_at_ms"]
    t_end = applied[-1]["received_at_ms"]
    features = {}
    link_ms = None
    i = 0
    polls = []
    t = t0 + phase_ms
    while t <= t_end:
        while i < len(applied) and applied[i]["received_at_ms"] <= t:
            rec = applied[i]
            for name, m in (rec.get("measurements") or {}).items():
                features[name] = feat(m["value"])
            link_ms = rec["received_at_ms"]
            features["link"] = {"properties": {"session_id": rec["session_id"], "last_seq": rec["seq"],
                                               "last_received_epoch_ms": link_ms}}
            i += 1
        verdict = ps.classify(ps.Snapshot("ok", features=dict(features)), t, tolerance_s)
        polls.append((t, verdict.state, link_ms))
        t += interval_ms
    received = [r["received_at_ms"] for r in applied]
    episodes = []
    k = 0
    while k < len(polls):
        if polls[k][1] != ps.STALE:
            k += 1
            continue
        start = k
        while k < len(polls) and polls[k][1] == ps.STALE:
            k += 1
        t_flag = polls[start][0]
        last_before = max(r for r in received if r <= t_flag)
        ended = k < len(polls)
        t_clear = polls[k][0] if ended else None
        next_msg = min((r for r in received if r > t_flag), default=None)
        episodes.append({
            "start_offset_s": (t_flag - t0) / 1000.0,
            "end_offset_s": ((t_clear - t0) / 1000.0) if ended else None,
            "last_message_offset_s": (last_before - t0) / 1000.0,
            "detection_delay_s": (t_flag - last_before) / 1000.0,
            "recovery_delay_s": ((t_clear - next_msg) / 1000.0) if (ended and next_msg is not None) else None,
            "gap_s": ((next_msg - last_before) / 1000.0) if next_msg is not None else None,
        })
    first_sync = next((p[0] for p in polls if p[1] == ps.SYNCHRONIZED), None)
    counts = {}
    for _, state, _ in polls:
        counts[state] = counts.get(state, 0) + 1
    return {
        "polls": len(polls),
        "state_counts": counts,
        "episodes": episodes,
        "first_synchronized_offset_s": ((first_sync - t0) / 1000.0) if first_sync is not None else None,
    }


def analyzer_episodes(path, threshold_s=TOL):
    spec = importlib.util.spec_from_file_location("analyze_pi_run_for_replay", ROOT / "scripts" / "analyze_pi_run.py")
    ap = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ap)
    records, _ = ap.load_run(path)
    samples = [r for r in records if r.get("type") == "sample"]
    applied = [s for s in samples if s.get("status") == "applied"]
    return ap._detectability(samples, applied, threshold_s)["silence_episodes"]


class ReplayLogicTests(unittest.TestCase):
    """The replay helper itself, on a tiny synthetic log with a known answer."""

    def make(self, times_s, drop_cpu_first=True):
        rows = []
        for n, s in enumerate(times_s):
            meas = {name: {"value": v, "measured_at_ms": 0} for name, v in VALUES.items()}
            if n == 0 and drop_cpu_first:
                del meas["cpu_utilization"]
            rows.append({"type": "sample", "status": "applied", "session_id": SESSION, "seq": n,
                         "received_at_ms": NOW + int(s * 1000), "measurements": meas})
        return rows

    def test_steady_messages_have_no_episode(self):
        out = replay(self.make([0, 3, 6, 9, 12, 15]))
        self.assertEqual(out["episodes"], [])

    def test_first_synchronized_waits_for_the_cpu_bearing_message(self):
        out = replay(self.make([0, 2.7, 5.4, 8.1]))
        self.assertEqual(out["first_synchronized_offset_s"], 3.0)   # seq 1 at 2.7 s, first poll after it at 3.0 s
        self.assertEqual(out["state_counts"][ps.INCOMPLETE], 3)

    def test_one_gap_gives_one_episode_with_a_bounded_detection_delay(self):
        out = replay(self.make([0, 3, 6, 9, 35, 38, 41]))
        self.assertEqual(len(out["episodes"]), 1)
        ep = out["episodes"][0]
        self.assertEqual(ep["last_message_offset_s"], 9.0)
        self.assertEqual(ep["start_offset_s"], 19.0)          # 9 + 9 s tolerance, +1 s: first poll with age > 9 s
        self.assertEqual(ep["detection_delay_s"], 10.0)
        self.assertEqual(ep["end_offset_s"], 35.0)
        self.assertEqual(ep["gap_s"], 26.0)

    def test_a_gap_shorter_than_tolerance_plus_interval_can_be_missed_or_seen_depending_on_phase(self):
        rows = self.make([0, 3, 6, 9, 18.5, 21.5])           # 9.5 s gap, 0.5 s over the tolerance
        seen = [len(replay(rows, phase_ms=p)["episodes"]) for p in (0, 250, 500, 750)]
        self.assertEqual(seen, [0, 1, 0, 0])   # only a poll inside (18.0 s, 18.5 s) sees the gap
        self.assertEqual(len(replay(rows, interval_ms=250)["episodes"]), 1)


@unittest.skipUnless(DRY_LOG.exists(), "dry-run receiver log not present (notes/_pi_runs/ is git-ignored)")
class DryRunReplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.applied = load_applied(DRY_LOG)

    def test_log_is_the_expected_run(self):
        self.assertEqual(len(self.applied), 384)

    def test_one_stale_episode_matching_the_analyzer(self):
        out = replay(self.applied)
        self.assertEqual(len(out["episodes"]), 1)
        theirs = analyzer_episodes(DRY_LOG)
        self.assertEqual(len(theirs), 1)
        self.assertAlmostEqual(out["episodes"][0]["gap_s"], theirs[0]["gap_s"], places=3)

    def test_detection_delay_is_between_tolerance_and_tolerance_plus_interval(self):
        ep = replay(self.applied)["episodes"][0]
        self.assertGreater(ep["detection_delay_s"], TOL)
        self.assertLessEqual(ep["detection_delay_s"], TOL + 1.0)
        self.assertLessEqual(ep["recovery_delay_s"], 1.0)
        self.assertGreaterEqual(ep["recovery_delay_s"], 0.0)

    def test_the_episode_count_does_not_depend_on_the_poll_phase(self):
        for phase in range(0, 1000, 100):
            with self.subTest(phase_ms=phase):
                out = replay(self.applied, phase_ms=phase)
                self.assertEqual(len(out["episodes"]), 1)
                self.assertTrue(TOL < out["episodes"][0]["detection_delay_s"] <= TOL + 1.0)

    def test_the_first_message_has_no_cpu_so_the_twin_starts_incomplete(self):
        out = replay(self.applied)
        self.assertGreater(out["state_counts"].get(ps.INCOMPLETE, 0), 0)
        self.assertLessEqual(out["first_synchronized_offset_s"], 3.0)


@unittest.skipUnless(LIVE_LOG.exists(), "live-run receiver log not present (notes/_pi_runs/ is git-ignored)")
class LiveRunReplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.applied = load_applied(LIVE_LOG)

    def test_log_is_the_expected_run(self):
        self.assertEqual(len(self.applied), 854)

    def test_no_stale_episode_matching_the_analyzer(self):
        self.assertEqual(replay(self.applied)["episodes"], [])
        self.assertEqual(analyzer_episodes(LIVE_LOG), [])

    def test_no_episode_at_any_poll_phase(self):
        for phase in range(0, 1000, 100):
            with self.subTest(phase_ms=phase):
                self.assertEqual(replay(self.applied, phase_ms=phase)["episodes"], [])

    def test_only_the_first_poll_period_is_not_synchronized(self):
        out = replay(self.applied)
        self.assertEqual(set(out["state_counts"]), {ps.INCOMPLETE, ps.SYNCHRONIZED})
        self.assertLessEqual(out["state_counts"][ps.INCOMPLETE], 3)


if __name__ == "__main__":
    unittest.main()
