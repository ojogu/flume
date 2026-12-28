"""Production logs at INFO without colours, and sign-in never logs secrets.

Run from backend/:  python -m unittest discover tests
"""

import logging
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from src.auth import route as auth_route
from src.auth.service import auth_service
from src.service import user as user_module
from src.utils import log, redis


class LogLevelTest(unittest.TestCase):
    def configure(self, app_env: str):
        root = logging.getLogger()
        saved = (root.handlers[:], root.level)

        def restore():
            for handler in root.handlers:
                handler.close()
            root.handlers[:], root.level = saved[0], saved[1]
            root.setLevel(saved[1])

        self.addCleanup(restore)
        with (
            tempfile.TemporaryDirectory() as logs_dir,
            patch.object(log, "LOGS_DIR", logs_dir),
            patch.object(log.config, "app_env", app_env),
            patch.object(
                log.structlog.dev,
                "ConsoleRenderer",
                wraps=log.structlog.dev.ConsoleRenderer,
            ) as renderer,
        ):
            log.configure_structlog()
        return root.level, renderer.call_args.kwargs["colors"]

    def test_prod_is_info_without_colours(self):
        self.assertEqual(self.configure("prod"), (logging.INFO, False))

    def test_dev_is_debug_with_colours(self):
        self.assertEqual(self.configure("dev"), (logging.DEBUG, True))


class NoSecretsInLogsTest(unittest.IsolatedAsyncioTestCase):
    @staticmethod
    def logged(mock_logger) -> str:
        return repr(mock_logger.mock_calls)

    async def test_google_sign_in_does_not_log_google_tokens(self):
        google = SimpleNamespace(
            handle_callback=lambda _request: {
                "id_token": "SECRET-ID",
                "access_token": "SECRET-ACCESS",
                "refresh_token": "SECRET-REFRESH",
            },
            verify_id=lambda _token: {
                "sub": "1",
                "email": "a@example.com",
                "email_verified": True,
                "name": "A",
            },
        )
        users = SimpleNamespace(
            get_user_by_email=AsyncMock(return_value=None),
            create_user=AsyncMock(
                return_value=SimpleNamespace(
                    id="1", email="a@example.com", onboarded=True
                )
            ),
        )
        with (
            patch("src.core.dependency.google_service", google),
            patch("src.auth.service.logger") as logger,
        ):
            await auth_service.handle_google_callback(None, users)
        self.assertIn("a@example.com", self.logged(logger))
        self.assertNotIn("SECRET", self.logged(logger))

    async def test_callback_route_does_not_log_the_code(self):
        request = SimpleNamespace(query_params={"code": "SECRET-CODE", "state": "s"})
        with (
            patch.object(auth_route, "logger") as logger,
            patch.object(
                auth_route.auth_service, "handle_google_callback", AsyncMock()
            ),
        ):
            await auth_route.oauth(request, test=None, user_service=None)
        self.assertNotIn("SECRET", self.logged(logger))

    async def test_rejected_magic_link_token_is_not_logged(self):
        result = SimpleNamespace(scalar_one_or_none=lambda: None)
        db = SimpleNamespace(execute=AsyncMock(return_value=result))
        with patch.object(user_module, "logger") as logger:
            await user_module.UserService(db).verify_magic_link_token("SECRET-TOKEN")
        self.assertTrue(logger.mock_calls)
        self.assertNotIn("SECRET", self.logged(logger))

    async def test_redis_url_is_not_logged(self):
        with (
            patch.object(redis, "_redis", None),
            patch.object(redis, "REDIS_URL", "redis://:SECRET@cache:6379"),
            patch.object(redis, "logger") as logger,
        ):
            await redis.setup_redis()
        self.assertNotIn("SECRET", self.logged(logger))


if __name__ == "__main__":
    unittest.main()
