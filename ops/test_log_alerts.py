"""Run from the repo root:  python3 -m unittest discover ops"""

import gzip
import json
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

import log_alerts as la

JOB = "e832d8a8-3a10-4a5f-a2c8-bbbd14721063"
TRACE = (
    'Traceback (most recent call last):\n  File "/app/src/service/x.py", line {n}, in run\n'
    "    go()\nRuntimeError: boom"
)


def error(event="it broke", **extra):
    return {"level": "error", "logger": "src.x", "event": event, "timestamp": "t", **extra}


class DescribeTest(unittest.TestCase):
    def test_only_errors_and_slow_requests_alert(self):
        self.assertIsNone(la.describe({"level": "warning", "event": "Job not found"}))
        self.assertIsNone(la.describe(error(logger="opentelemetry.exporter.x")))
        self.assertEqual(la.describe(error())["kind"], "error")
        slow = la.describe({"level": "warning", "event": "Slow request", "method": "GET",
                            "path": f"/v1/job/{JOB}", "duration_ms": 4210, "request_id": "ab12"})
        self.assertEqual(slow["title"], f"GET /v1/job/{JOB} took 4.2s")
        self.assertNotIn("trace", slow)

    def test_slow_request_carries_its_trace_id(self):
        def trace(value):
            return la.describe({"level": "warning", "event": "Slow request", "method": "GET",
                                "path": "/v1/root", "duration_ms": 4200, "trace_id": value}).get("trace")

        self.assertEqual(trace("a1" * 16), "a1" * 16)
        self.assertIsNone(trace(None))
        self.assertIsNone(trace("https://example.com"))

    def test_error_keeps_what_an_agent_needs_to_find_it(self):
        fault = la.describe(error(f"Job {JOB} failed", exception=TRACE.format(n=7)))
        self.assertEqual(fault["title"], "RuntimeError: boom")
        self.assertEqual(fault["where"], "src/service/x.py:7 in run")
        self.assertEqual(fault["ref"], f"job {JOB}")

    def test_same_fault_groups_across_jobs_and_different_faults_do_not(self):
        a = la.describe(error("Job 1 failed", exception=TRACE.format(n=7)))
        b = la.describe(error("Job 2 failed", exception=TRACE.format(n=9)))
        c = la.describe(error("Job 2 failed", exception=TRACE.replace("boom", "other").format(n=9)))
        self.assertEqual(a["key"], b["key"])
        self.assertNotEqual(a["key"], c["key"])

    def test_personal_data_and_secrets_are_removed(self):
        for text, secret in (
            ("Error sending to jane.doe@example.com: x", "jane"),
            ("GET https://x.com/user/status/1?token=abc failed", "x.com"),
            ("proxy http://bob:hunter2@10.0.0.1:80 down", "hunter2"),
            ("bad key flume_AbCd1234efGh5678IjKl9012mnOp3456", "AbCd"),
            ("jwt eyJhbGciOi1234567890abcdef.eyJzdWIiOiIxMjM0.sig", "eyJ"),
            ("Authorization: Bearer abc", "abc"),
            ("callback?code=xyz&state=1", "xyz"),
            ("password=short", "short"),
            ("client 192.168.4.20 refused", "192.168"),
            ("dup key\nDETAIL:  Key (name)=(Jane) already exists", "Jane"),
            ("oops [SQL: SELECT 1]\n[parameters: ('Jane',)]", "Jane"),
            ("Input should be a string [type=x, input_value='Jane', y]", "Jane"),
        ):
            with self.subTest(text):
                self.assertNotIn(secret, la.clean(text))
        self.assertIn(JOB, la.clean(f"Job {JOB} failed"))
        self.assertEqual(la.clean("error code 500, HTTP Error 403"), "error code 500, HTTP Error 403")
        self.assertIn("scaled_width_not_divisible", la.clean("scaled_width_not_divisible_by_two"))


class NoticeTest(unittest.TestCase):
    def notices(self, state):
        return [(n["title"], n["count"], n["again"]) for n in state["notices"]]

    def test_repeats_are_one_notice_then_an_hourly_count(self):
        state, fault = {}, la.describe(error())
        la.update_notices(state, [fault] * 50, 10_000)
        self.assertEqual(self.notices(state), [("it broke", 50, False)])
        la.update_notices(state, [fault] * 5, 10_060)
        self.assertEqual(len(state["notices"]), 1)
        la.update_notices(state, [], 10_000 + la.REPEAT_SECONDS)
        self.assertEqual(self.notices(state)[1], ("it broke", 5, True))
        la.update_notices(state, [], 10_000 + 3 * la.REPEAT_SECONDS)
        self.assertEqual(len(state["notices"]), 2)

    def test_web_servers_copy_of_a_crash_is_not_counted(self):
        ours = la.describe(error("Internal server error", exception=TRACE.format(n=7)))
        copy = la.describe(error("Exception in ASGI application", logger="uvicorn.error",
                                 exception=TRACE.format(n=7)))
        state = {}
        la.update_notices(state, [ours, copy], 10_000)
        self.assertEqual(self.notices(state), [("RuntimeError: boom", 1, False)])
        state = {}
        la.update_notices(state, [copy], 10_000)  # a crash only uvicorn saw
        self.assertEqual(len(state["notices"]), 1)

    def test_a_flood_of_different_errors_is_capped(self):
        state = {}
        faults = [la.describe(error("broke " + "x" * i)) for i in range(1, 40)]
        la.update_notices(state, faults, 10_000)
        self.assertEqual(len(state["notices"]), la.MAX_NEW_NOTICES + 1)
        self.assertIn("29 more kinds", state["notices"][-1]["title"])

    def test_payload_stays_under_jarvis_limit_and_old_notices_expire(self):
        state = {}
        for hour in range(20):
            faults = [la.describe(error("é" * 280 + "x" * i)) for i in range(20)]
            la.update_notices(state, faults, 10_000 + hour * 3600)
        self.assertLess(len(json.dumps(state["notices"])), 64 * 1024)
        la.update_notices(state, [], 10_000 + 60 * 3600)
        self.assertEqual((state["notices"], state["faults"]), ([], {}))


class HostTest(unittest.TestCase):
    def test_usage_is_a_sensible_percentage(self):
        for name, percent in la.host_usage().items():
            with self.subTest(name):
                self.assertTrue(0 < percent <= 100)

    def highs(self, *percents):
        state, seen = {}, []
        for percent in percents:
            la.update_host(state, {"memory": percent})
            seen.append(state["host"]["memory"]["high"])
        return seen

    def test_a_short_spike_does_not_warn(self):
        self.assertNotIn(True, self.highs(95, 95, 95, 95, 60, 95, 95))

    def test_warns_when_it_lasts_and_clears_only_below_85(self):
        self.assertEqual(self.highs(*[90] * 5, 88, 91, 86, 84),
                         [False] * 4 + [True] * 4 + [False])


class FileTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.logs = Path(tmp.name)
        self.log = self.logs / "app.log"

    def write(self, *events, end="\n"):
        with self.log.open("a") as f:
            f.write("\n".join(json.dumps(error(e)) for e in events) + end)

    def read(self, state):
        return [json.loads(line)["event"] for line in la.read_new_lines(self.logs, state)]

    def test_history_is_skipped_and_half_written_lines_wait(self):
        self.write("old")
        state = {}
        self.assertEqual(self.read(state), [])
        self.write("a", "b", end="")
        self.assertEqual(self.read(state), ["a"])
        with self.log.open("a") as f:
            f.write("\n")
        self.assertEqual(self.read(state), ["b"])

    def test_no_line_is_lost_or_repeated_across_a_rotation(self):
        today, state = date(2027, 1, 10), {}
        self.write("old")
        la.rotate(self.logs, today)
        self.read(state)
        self.write("before midnight")
        la.rotate(self.logs, today + timedelta(days=1))
        self.write("after midnight")
        self.assertEqual(self.read(state), ["before midnight", "after midnight"])
        self.assertEqual(self.read(state), [])
        la.rotate(self.logs, today + timedelta(days=1))
        self.assertEqual(len(list(self.logs.glob("app-*"))), 1)

    def test_old_days_are_compressed_then_deleted(self):
        today = date(2027, 1, 31)
        for days in (1, 2, 30, 31):
            (self.logs / f"app-{today - timedelta(days=days)}.log").write_text(f"day {days}")
        self.write("x")
        la.rotate(self.logs, today)
        names = sorted(p.name for p in self.logs.glob("app-*"))
        self.assertEqual(names, ["app-2027-01-01.log.gz", "app-2027-01-29.log.gz", "app-2027-01-30.log"])
        with gzip.open(self.logs / names[1], "rt") as f:
            self.assertEqual(f.read(), "day 2")


if __name__ == "__main__":
    unittest.main()
