"""StatLite metrics: counts, health, and never public through Nginx.

Run from backend/:  python -m unittest discover tests
"""

import json
import unittest
from unittest.mock import AsyncMock, patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.utils import statlite
from src.utils.exception import register_error_handlers
from src.utils.statlite import METRICS_PATH, StatLiteMetrics, StatLiteMiddleware

OK = {"db": "ok", "redis": "ok", "broker": "ok", "migrations": "ok", "r2": "ok"}


class EndpointTest(unittest.TestCase):
    def setUp(self):
        self.metrics = StatLiteMetrics()
        sub = FastAPI()
        register_error_handlers(sub)

        @sub.get("/ok/{item}")
        def ok(item: str):
            return {"item": item}

        @sub.get("/boom")
        def boom():
            raise RuntimeError("SECRET-ERROR")

        app = FastAPI()
        app.mount("/v1", sub)
        app.add_middleware(StatLiteMiddleware, metrics=self.metrics)
        self.client = TestClient(app, raise_server_exceptions=False)

    def test_counts_each_request_once(self):
        self.client.get("/v1/ok/1")
        self.client.get("/v1/missing")
        self.assertEqual(self.client.get("/v1/boom").status_code, 500)
        self.client.get("/health")
        self.client.get(METRICS_PATH)
        got = self.client.get(METRICS_PATH).json()["metrics"]
        self.assertEqual(got["requests_total"], 3)
        self.assertEqual(got["responses_404_total"], 1)
        self.assertEqual(got["responses_4xx_total"], 1)
        self.assertEqual(got["responses_5xx_total"], 1)
        self.assertGreater(got["request_duration_seconds_total"], 0)
        self.assertGreater(got["runtime_heap_used_bytes"], 0)

    def test_hidden_from_requests_that_came_through_nginx(self):
        for header in ("X-Forwarded-For", "X-Real-IP"):
            response = self.client.get(METRICS_PATH, headers={header: "1.2.3.4"})
            self.assertEqual(response.status_code, 404)
            self.assertNotIn("metrics", response.json())

    def test_payload_holds_no_request_data(self):
        self.client.get(
            "/v1/ok/SECRET-PATH?token=SECRET-QUERY",
            headers={"Authorization": "SECRET-HEADER"},
        )
        self.client.get("/v1/boom")
        self.assertNotIn("SECRET", json.dumps(self.client.get(METRICS_PATH).json()))


class HealthTest(unittest.IsolatedAsyncioTestCase):
    async def status(self, healthy, results, ping):
        metrics = StatLiteMetrics()
        with (
            patch.object(
                statlite.health,
                "run_readiness",
                AsyncMock(return_value=(healthy, results)),
            ),
            patch.object(statlite, "_ping_workers", **ping),
        ):
            await metrics.refresh_health()
        body = metrics.snapshot()
        return body["status"], body["database_status"]

    async def test_up_when_everything_answers(self):
        got = await self.status(True, OK, {"return_value": True})
        self.assertEqual(got, ("UP", "UP"))

    async def test_down_when_no_worker_answers(self):
        got = await self.status(True, OK, {"return_value": False})
        self.assertEqual(got, ("DOWN", "UP"))

    async def test_down_when_the_worker_ping_raises(self):
        got = await self.status(True, OK, {"side_effect": OSError("broker gone")})
        self.assertEqual(got, ("DOWN", "UP"))

    async def test_down_when_the_database_fails(self):
        got = await self.status(False, {**OK, "db": "fail"}, {"return_value": True})
        self.assertEqual(got, ("DOWN", "DOWN"))

    async def test_stale_result_is_not_reported_as_up(self):
        metrics = StatLiteMetrics()
        metrics._status = "UP"
        metrics._checked_at -= statlite.HEALTH_MAX_AGE + 1
        self.assertEqual(metrics.snapshot()["status"], "DOWN")


if __name__ == "__main__":
    unittest.main()
