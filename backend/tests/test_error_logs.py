"""ERROR means Flume broke: 5xx carry a traceback, callers' mistakes are warnings.

Run from backend/:  python -m unittest discover tests
"""

import unittest
import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import httpx
from celery.exceptions import Retry
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from sqlalchemy.exc import IntegrityError, OperationalError

from celery_app import email as email_task
from celery_app import operations
from src.core import email_service
from src.core.exception_base import (
    DatabaseError,
    ExternalAPIError,
    NotFoundError,
    TokenExpired,
)
from src.model.job import JobStatus
from src.service.downloader import is_user_side_failure
from src.utils import exception, log


class Body(BaseModel):
    n: int


def build_app() -> FastAPI:
    app = FastAPI()
    exception.register_error_handlers(app)

    def route(path, exc):
        @app.get(path)
        async def _raise():
            raise exc

    route("/missing", NotFoundError("Job not found"))
    route("/expired", TokenExpired("token has expired"))
    route("/http404", HTTPException(404, "nope"))
    route("/http503", HTTPException(503, "down"))
    route("/conflict", IntegrityError("x", {}, Exception("dup")))
    route("/db", OperationalError("x", {}, Exception("gone")))
    route("/external", ExternalAPIError("upstream broke"))
    route("/crash", RuntimeError("boom"))

    @app.get("/wrapped")
    async def wrapped():
        try:
            raise ValueError("the real cause")
        except ValueError:
            raise DatabaseError()

    @app.get("/own-bug")
    async def own_bug():
        Body(n="not a number")

    @app.post("/body")
    async def body(_: Body):
        return {}

    return app


class RequestLogLevelTest(unittest.IsolatedAsyncioTestCase):
    async def call(self, path, method="GET", **kwargs):
        transport = httpx.ASGITransport(app=build_app(), raise_app_exceptions=False)
        with patch.object(exception, "exception_logger") as logger:
            async with httpx.AsyncClient(
                transport=transport, base_url="http://test"
            ) as client:
                response = await client.request(method, path, **kwargs)
        return response.status_code, logger

    async def test_caller_mistakes_are_warnings(self):
        for path, status in (
            ("/missing", 404), ("/expired", 401), ("/http404", 404), ("/conflict", 409),
        ):
            with self.subTest(path):
                code, logger = await self.call(path)
                self.assertEqual(code, status)
                logger.warning.assert_called_once()
                logger.error.assert_not_called()

    async def test_bad_body_is_a_warning(self):
        code, logger = await self.call("/body", "POST", json={"n": "x"})
        self.assertEqual(code, 422)
        logger.warning.assert_called_once()
        logger.error.assert_not_called()

    async def test_server_failures_are_one_error_with_the_exception(self):
        for path, status in (
            ("/http503", 503), ("/db", 500), ("/external", 502), ("/crash", 500),
            ("/wrapped", 500), ("/own-bug", 422),
        ):
            with self.subTest(path):
                code, logger = await self.call(path)
                self.assertEqual(code, status)
                logger.error.assert_called_once()
                exc = logger.error.call_args.kwargs["exc_info"]
                self.assertIsNotNone(exc.__traceback__)

    async def test_wrapped_error_keeps_the_real_cause(self):
        _, logger = await self.call("/wrapped")
        exc = logger.error.call_args.kwargs["exc_info"]
        self.assertEqual(str(exc.__context__), "the real cause")


class SlowRequestTest(unittest.IsolatedAsyncioTestCase):
    async def call(self, threshold):
        app = FastAPI()
        app.add_middleware(log.RequestContextMiddleware)

        @app.get("/")
        async def ok():
            return {}

        with (
            patch.object(log, "SLOW_REQUEST_SECONDS", threshold),
            patch.object(log, "get_logger") as get_logger,
        ):
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://test"
            ) as client:
                await client.get("/")
        return get_logger.return_value.warning

    async def test_only_requests_over_the_limit_are_logged(self):
        (await self.call(3.0)).assert_not_called()
        warning = await self.call(0.0)
        warning.assert_called_once()
        self.assertEqual(warning.call_args.args, ("Slow request",))
        self.assertEqual(warning.call_args.kwargs["status_code"], 200)


class EmailTest(unittest.TestCase):
    ARGS = ("a@example.com", "s", "<p>")

    def test_failed_send_is_retried_and_not_logged_as_sent(self):
        with (
            patch.object(email_service.resend.Emails, "send", side_effect=OSError("x")),
            patch.object(email_task, "logger") as logger,
            patch.object(email_task.send_email_task, "retry", return_value=Retry()) as retry,
            self.assertRaises(Retry),
        ):
            email_task.send_email_task.run(*self.ARGS)
        retry.assert_called_once()
        logger.info.assert_not_called()
        logger.warning.assert_called_once()

    def test_gives_up_after_four_attempts_and_fails(self):
        with patch.object(
            email_service.resend.Emails, "send", side_effect=OSError("x")
        ) as send:
            result = email_task.send_email_task.apply(args=self.ARGS)
        self.assertEqual(send.call_count, 4)
        self.assertEqual(result.state, "FAILURE")

    def test_successful_send_is_logged_once(self):
        with (
            patch.object(email_service.resend.Emails, "send", return_value={"id": "1"}),
            patch.object(email_task, "logger") as logger,
        ):
            email_task.send_email_task.run(*self.ARGS)
        logger.info.assert_called_once()


class JobFailureTest(unittest.IsolatedAsyncioTestCase):
    def test_link_problems_are_user_side(self):
        for message, expected in (
            ("ERROR: Unsupported URL: http://x", True),
            ("You do not have permission to view this post", True),
            ("Downloaded file exceeds size limit", True),
            ("Unable to connect to proxy", False),
            ("Sign in to confirm you're not a bot", False),
            ("HTTP Error 403: Forbidden", False),
        ):
            with self.subTest(message):
                self.assertIs(is_user_side_failure(Exception(message)), expected)

    async def fail(self, status=JobStatus.PROCESSING.value, **kwargs):
        jobs = AsyncMock()
        jobs.get_status.return_value = status
        job = SimpleNamespace(id=uuid.uuid4(), api_key_id=None)
        with patch.object(operations, "logger") as logger:
            await operations._handle_failure(
                jobs, AsyncMock(), job, SimpleNamespace(id=1), 1, "gif", "bad", 1.0,
                **kwargs,
            )
        return logger

    async def test_operation_failure_levels(self):
        exc = RuntimeError("boom")
        logger = await self.fail(exc=exc)
        logger.error.assert_called_once()
        self.assertIs(logger.error.call_args.kwargs["exc_info"], exc)

        logger = await self.fail(user_side=True)
        logger.error.assert_not_called()
        logger.warning.assert_called_once()

        logger = await self.fail(status=JobStatus.CANCELLED.value, exc=exc)
        logger.error.assert_not_called()


if __name__ == "__main__":
    unittest.main()
