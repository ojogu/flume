"""A revoked refresh token must stay blocked until it would have expired anyway.

Run from backend/:  python -m unittest discover tests
"""

import unittest
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import patch

from src.auth.service import auth_service
from src.core.exception_base import InvalidToken

DAY = 24 * 60 * 60


class RefreshTokenBlacklistTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.blacklist: dict[str, int] = {}  # jti -> ttl in seconds

        async def set_cache(key, data, ttl):
            self.blacklist[key] = ttl
            return True

        async def key_exist(key):
            return key in self.blacklist

        for name, fake in (("set_cache", set_cache), ("key_exist", key_exist)):
            patcher = patch(f"src.utils.redis.{name}", fake)
            patcher.start()
            self.addCleanup(patcher.stop)

    def refresh_token(self, lifetime: timedelta) -> dict:
        token = auth_service.create_access_token(
            user_data={"user_id": "u1", "email": "u1@example.com"},
            refresh=True,
            expiry=lifetime,
        )
        return auth_service.decode_token(token)

    async def test_logout_blocks_token_for_its_remaining_life(self):
        details = self.refresh_token(timedelta(days=3))
        await auth_service.blacklist_refresh_token(details)
        self.assertAlmostEqual(self.blacklist[details["jti"]], 3 * DAY, delta=5)

    async def test_refresh_blocks_old_token_for_its_remaining_life(self):
        details = self.refresh_token(timedelta(days=3))
        await auth_service.rotate_refresh_tokens(details)
        self.assertAlmostEqual(self.blacklist[details["jti"]], 3 * DAY, delta=5)

    async def test_logged_out_token_cannot_refresh(self):
        details = self.refresh_token(timedelta(days=3))
        await auth_service.blacklist_refresh_token(details)
        with self.assertRaises(InvalidToken):
            await auth_service.rotate_refresh_tokens(details)

    async def test_new_refresh_token_is_not_blocked(self):
        user = SimpleNamespace(id="u1", email="u1@example.com")
        first = auth_service.decode_token(auth_service.create_token_pair(user).refresh_token)
        pair = await auth_service.rotate_refresh_tokens(first)
        second = auth_service.decode_token(pair.refresh_token)
        await auth_service.rotate_refresh_tokens(second)


if __name__ == "__main__":
    unittest.main()
