"""Metrics endpoint for StatLite (statlite-metrics/v1 JSON).

StatLite polls GET /statlite/metrics over the private Docker network. The payload
is totals only: no paths, users, headers or bodies.

Health is refreshed by a background loop and served from memory, so a poll never
touches the database. Counters live in this process, so they are only right while
the API runs a single uvicorn worker (it does, see compose.prod.yaml).
"""

import asyncio
import os
import threading
import time
from datetime import datetime, timezone

from starlette.responses import JSONResponse

from src.utils import health
from src.utils.log import get_logger

logger = get_logger(__name__)

METRICS_PATH = "/statlite/metrics"
HEALTH_INTERVAL = 30.0  # seconds between health refreshes
HEALTH_MAX_AGE = 120.0  # older than this and the cached result is not trusted
WORKER_PING_TIMEOUT = 2.0

# Probes, not traffic.
_IGNORED_PATHS = {METRICS_PATH, "/health", "/health/ready"}
# Nginx adds these to everything it forwards. StatLite calls the container directly.
_PROXY_HEADERS = {b"x-forwarded-for", b"x-real-ip"}


def _rss_bytes() -> int | None:
    try:
        with open("/proc/self/statm") as f:
            return int(f.read().split()[1]) * os.sysconf("SC_PAGE_SIZE")
    except (OSError, ValueError, IndexError):
        return None


def _ping_workers() -> bool:
    """True if at least one Celery worker answers. Blocking."""
    from celery_app.celery import bg_task

    return bool(bg_task.control.ping(timeout=WORKER_PING_TIMEOUT, limit=1))


class StatLiteMetrics:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._started_at = datetime.now(timezone.utc)
        self._started = time.monotonic()
        self._last_wall = self._started
        self._last_cpu = time.process_time()
        self._requests = 0
        self._r404 = 0
        self._r4xx = 0
        self._r5xx = 0
        self._duration = 0.0
        self._status = "STARTING"
        self._database_status: str | None = None
        self._checked_at = self._started

    def record(self, status_code: int, duration: float) -> None:
        with self._lock:
            self._requests += 1
            self._duration += max(0.0, duration)
            self._r404 += status_code == 404
            self._r4xx += 400 <= status_code < 500
            self._r5xx += status_code >= 500

    async def refresh_health(self) -> None:
        """Run the readiness checks and a worker ping, then cache the outcome."""
        healthy, results = await health.run_readiness()
        try:
            workers_up = await asyncio.to_thread(_ping_workers)
        except Exception as e:
            logger.warning(f"Celery worker ping failed: {type(e).__name__}")
            workers_up = False

        status = "UP" if healthy and workers_up else "DOWN"
        if status != self._status:
            failed = [k for k, v in results.items() if k != "r2" and v != "ok"]
            if not workers_up:
                failed.append("worker")
            logger.info(f"Health changed: {self._status} -> {status}, failing={failed}")
        self._status = status
        self._database_status = "UP" if results.get("db") == "ok" else "DOWN"
        self._checked_at = time.monotonic()

    async def health_loop(self) -> None:
        while True:
            try:
                await self.refresh_health()
            except Exception as e:
                logger.error(f"StatLite health refresh failed: {e!r}")
            await asyncio.sleep(HEALTH_INTERVAL)

    def snapshot(self) -> dict:
        now = time.monotonic()
        with self._lock:
            cpu = time.process_time()
            wall_delta = now - self._last_wall
            cpu_usage = (cpu - self._last_cpu) / wall_delta if wall_delta > 0 else 0.0
            self._last_wall, self._last_cpu = now, cpu
            metrics = {
                "requests_total": self._requests,
                "responses_404_total": self._r404,
                "responses_4xx_total": self._r4xx,
                "responses_5xx_total": self._r5xx,
                "request_duration_seconds_total": self._duration,
                "process_cpu_usage": max(0.0, cpu_usage),
                "uptime_seconds": now - self._started,
            }
        rss = _rss_bytes()
        if rss is not None:
            metrics["runtime_heap_used_bytes"] = rss  # resident memory, not heap

        # A stuck refresh loop must not keep reporting the last good result.
        stale = now - self._checked_at > HEALTH_MAX_AGE
        body = {
            "schema": "statlite-metrics/v1",
            "integration": "flume-api",
            "status": "DOWN" if stale else self._status,
            "started_at": self._started_at.isoformat().replace("+00:00", "Z"),
            "metrics": metrics,
        }
        if self._database_status and not stale:
            body["database_status"] = self._database_status
        return body


class StatLiteMiddleware:
    """Counts requests and serves the metrics route. Add it last, so it is outermost."""

    def __init__(self, app, metrics: StatLiteMetrics) -> None:
        self.app = app
        self.metrics = metrics

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = scope["path"]
        if path == METRICS_PATH:
            await self._serve(scope, receive, send)
            return
        if path in _IGNORED_PATHS:
            await self.app(scope, receive, send)
            return

        status_code = 500  # nothing sent means the app raised
        started = time.perf_counter()

        async def send_and_note_status(message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
            await send(message)

        try:
            await self.app(scope, receive, send_and_note_status)
        finally:
            self.metrics.record(status_code, time.perf_counter() - started)

    async def _serve(self, scope, receive, send) -> None:
        proxied = any(name in _PROXY_HEADERS for name, _ in scope["headers"])
        if proxied or scope["method"] != "GET":
            response = JSONResponse({"detail": "Not Found"}, status_code=404)
        else:
            response = JSONResponse(
                self.metrics.snapshot(), headers={"Cache-Control": "no-store"}
            )
        await response(scope, receive, send)


statlite_metrics = StatLiteMetrics()
