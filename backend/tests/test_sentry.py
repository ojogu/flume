"""Sentry gets timings only: no links, tokens, addresses, IPs or error messages.

Run from backend/:  python -m unittest discover tests
"""

import json
import subprocess
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest.mock import patch
from urllib.request import urlopen

import httpx
import sentry_sdk
from celery import Celery
from fastapi import FastAPI
from sentry_sdk.transport import Transport
from sqlalchemy import create_engine, text

from src.utils import log, sentry

DSN = "https://public@o1.ingest.sentry.invalid/1"


class MemoryTransport(Transport):
    """Keeps what would be sent, so nothing leaves the machine."""

    def __init__(self):
        super().__init__({"dsn": DSN})
        self.envelopes = []

    def capture_envelope(self, envelope):
        self.envelopes.append(envelope)


class LocalSite(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()

    def log_message(self, *_args):
        pass


class SentryTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        settings = patch.multiple(
            sentry.config, sentry_dsn=DSN, app_env="prod"
        )
        settings.start()
        self.addCleanup(settings.stop)
        self.transport = MemoryTransport()
        self.assertTrue(sentry.init_sentry("flume-test", transport=self.transport))
        self.addCleanup(sentry_sdk.get_global_scope().set_client, None)

        site = HTTPServer(("127.0.0.1", 0), LocalSite)
        threading.Thread(target=site.serve_forever, daemon=True).start()
        self.addCleanup(site.server_close)
        self.addCleanup(site.shutdown)
        self.site = f"http://127.0.0.1:{site.server_port}"

    def raw(self) -> str:
        sentry_sdk.flush()
        return "\n".join(e.serialize().decode() for e in self.transport.envelopes)

    def spans(self) -> list[dict]:
        sentry_sdk.flush()
        items = [i for e in self.transport.envelopes for i in e.items]
        self.assertEqual({i.type for i in items} - {"span"}, set())
        return [span for item in items for span in item.payload.json["items"]]

    def names(self, op: str) -> list[str]:
        return [s["name"] for s in self.spans() if self.attribute(s, "sentry.op") == op]

    @staticmethod
    def attribute(span: dict, key: str):
        return span["attributes"].get(key, {}).get("value")

    async def get(self, app, path, **kwargs):
        transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
        async with httpx.AsyncClient(transport=transport, base_url="http://flume") as c:
            return await c.get(path, **kwargs)

    def app(self) -> FastAPI:
        public, root = FastAPI(), FastAPI()
        database = create_engine("sqlite://")

        @public.get("/jobs/{job_id}")
        async def job(job_id: str):
            async with httpx.AsyncClient() as client:
                await client.get(f"{self.site}/botTELEGRAM_KEY/send?sig=SIGNATURE")
            with database.connect() as connection:
                connection.execute(text("SELECT :a, 'SQL_LITERAL'"), {"a": "SQL_PARAM"})
            return {"trace": sentry.current_trace_id()}

        @public.get("/boom")
        async def boom():
            raise RuntimeError("failed for jane@example.com")

        @root.get("/health")
        async def health():
            return {}

        root.mount("/v1", public)
        root.add_middleware(log.RequestContextMiddleware)
        return root

    async def test_request_is_timed_without_private_data(self):
        reply = await self.get(
            self.app(),
            "/v1/jobs/JOB_PATH?token=QUERY_TOKEN",
            headers={"Authorization": "Bearer HEADER_TOKEN", "User-Agent": "BROWSER"},
        )

        self.assertEqual(self.names("http.server"), ["/v1/jobs/{job_id}"])
        self.assertIn("GET [host]", self.names("http.client"))
        self.assertEqual(self.names("db"), ["SELECT ?, ?"])
        self.assertEqual({s["trace_id"] for s in self.spans()}, {reply.json()["trace"]})
        for secret in (
            "TELEGRAM_KEY", "SIGNATURE", "SQL_LITERAL", "SQL_PARAM", "JOB_PATH",
            "QUERY_TOKEN", "HEADER_TOKEN", "BROWSER", "127.0.0.1",
        ):
            self.assertNotIn(secret, self.raw())

    async def test_unknown_address_and_error_text_are_not_sent(self):
        await self.get(self.app(), "/v1/reset/PATH_TOKEN")
        self.assertEqual((await self.get(self.app(), "/v1/boom")).status_code, 500)

        self.assertEqual(self.names("http.server"), ["no matching route", "/v1/boom"])
        self.assertNotIn("PATH_TOKEN", self.raw())
        self.assertNotIn("jane@example.com", self.raw())

    async def test_our_own_checks_are_not_traced(self):
        await self.get(self.app(), "/health")
        self.assertEqual(self.spans(), [])

    async def test_callers_cannot_choose_the_trace(self):
        forged = "a" * 32
        await self.get(
            self.app(), "/v1/boom", headers={"sentry-trace": f"{forged}-{'b' * 16}-0"}
        )
        self.assertEqual(len(self.names("http.server")), 1)
        self.assertNotIn(forged, self.raw())

    def test_job_is_timed_without_links_or_commands(self):
        celery = Celery("test", broker="memory://")

        @celery.task(name="celery_app.job")
        def job(link):
            subprocess.run(["/bin/echo", "-i", link], capture_output=True, check=True)
            urlopen(f"{self.site}/video/VIDEO_PATH?sig=SIGNATURE").read()
            raise RuntimeError(f"cannot read {link}")

        job.apply(args=["https://videos.example/USER_LINK"], task_id="the-job-id")

        self.assertEqual(self.names("subprocess"), ["echo"])
        self.assertEqual(self.names("http.client"), ["GET [host]"])
        self.assertIn("celery_app.job", self.names("queue.process"))
        self.assertIn("the-job-id", self.raw())
        for secret in ("USER_LINK", "VIDEO_PATH", "SIGNATURE", "videos.example"):
            self.assertNotIn(secret, self.raw())

    async def test_slow_request_is_logged_with_its_trace(self):
        with patch.object(log, "SLOW_REQUEST_SECONDS", 0), patch.object(log, "get_logger") as logger:
            await self.get(self.app(), "/v1/jobs/1")
        fields = logger.return_value.warning.call_args.kwargs
        self.assertEqual(fields["trace_id"], self.spans()[0]["trace_id"])


class SettingsTest(unittest.TestCase):
    def start(self, **settings) -> bool:
        with patch.multiple(sentry.config, **settings):
            return sentry.init_sentry("flume-test")

    def test_off_without_a_key_in_development_or_with_a_bad_key(self):
        self.assertFalse(self.start(sentry_dsn="", app_env="prod"))
        self.assertFalse(self.start(sentry_dsn="https://a@b.invalid/1", app_env="dev"))
        self.assertFalse(self.start(sentry_dsn="not-a-key", app_env="prod"))
        self.assertIsNone(sentry.current_trace_id())

    def test_only_the_site_is_kept_from_a_link(self):
        for url, kept in (
            ("https://api.telegram.org/botKEY/x", "telegram.org"),
            ("https://ACCOUNT.r2.cloudflarestorage.com/a?b", "cloudflarestorage.com"),
            ("http://10.0.0.1/x", "[host]"),
            ("http://[::1]/x", "[host]"),
            ("nonsense", "[host]"),
        ):
            self.assertEqual(sentry._host(url), kept)

    def test_a_filter_fault_still_hides_everything(self):
        span = {"name": "GET /SECRET", "attributes": ["SECRET"]}
        self.assertNotIn("SECRET", json.dumps(sentry.strip_span(span)))
