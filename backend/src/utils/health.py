"""Liveness and readiness checks.

Liveness (/health): the process answers. No dependencies are touched.
Readiness (/health/ready): the app can do its job. Checks the DB, Redis,
the Celery broker (RabbitMQ) and that the DB schema is at the code's head
migration. R2 is reported but never turns the response into a 503.

Slow first-time work (parsing the alembic scripts, building the boto3 client)
runs once at startup in a background thread via `warm_up()`, so no request
ever pays for it and the event loop is never blocked.
"""

import asyncio
from pathlib import Path

from alembic.config import Config as AlembicConfig
from alembic.script import ScriptDirectory
from kombu import Connection
from sqlalchemy import text

from src.service.storage import storage
from src.utils.config import config
from src.utils.db import engine
from src.utils.log import get_logger
from src.utils.redis import get_redis

logger = get_logger(__name__)

CHECK_TIMEOUT = 2.0  # seconds, per check
_ALEMBIC_INI = Path(__file__).resolve().parents[2] / "alembic.ini"

# Filled in by warm_up(); None means "not ready yet".
_expected_heads: set[str] | None = None


def _load_expected_heads() -> set[str]:
    """Parse the migration scripts. Blocking and slow, so run it in a thread."""
    script = ScriptDirectory.from_config(AlembicConfig(str(_ALEMBIC_INI)))
    return set(script.get_heads())


async def warm_up() -> None:
    """Do the slow first-time work off the event loop. Never raises."""
    global _expected_heads
    try:
        _expected_heads = await asyncio.to_thread(_load_expected_heads)
        logger.info(f"Health warm-up: expected migration heads {_expected_heads}")
    except Exception as e:
        logger.error(f"Health warm-up: could not read migration heads: {e!r}")

    if config.s3_url:
        try:
            await asyncio.to_thread(storage._get_client)
        except Exception as e:
            logger.error(f"Health warm-up: could not build R2 client: {e!r}")


# ── Individual checks: each returns "ok" or "fail: <reason>" ──────────────────

async def _check_db() -> str:
    async with engine.connect() as conn:
        await conn.execute(text("SELECT 1"))
    return "ok"


async def _check_redis() -> str:
    redis = await get_redis()
    await redis.ping()
    return "ok"


def _ping_broker() -> None:
    with Connection(config.celery_broker_url, connect_timeout=CHECK_TIMEOUT) as conn:
        conn.connect()


async def _check_broker() -> str:
    await asyncio.to_thread(_ping_broker)
    return "ok"


async def _check_migrations() -> str:
    if _expected_heads is None:
        return "fail: warming up"
    async with engine.connect() as conn:
        rows = await conn.execute(text("SELECT version_num FROM alembic_version"))
        current = {r[0] for r in rows}
    if not current:
        return "fail: database not stamped"
    if current != _expected_heads:
        return "fail: schema is not at head"
    return "ok"


async def _check_r2() -> str:
    if not (config.s3_url and config.access_key_id):
        return "skipped"

    def _head() -> None:
        storage._get_client().head_bucket(Bucket=config.r2_bucket_name)

    await asyncio.to_thread(_head)
    return "ok"


async def _run(name: str, check) -> tuple[str, str]:
    try:
        return name, await asyncio.wait_for(check(), timeout=CHECK_TIMEOUT)
    except asyncio.TimeoutError:
        return name, "fail: timeout"
    except Exception as e:
        # Log the detail, but keep error text (hosts, creds) out of the body.
        logger.warning(f"Readiness check '{name}' failed: {e!r}")
        return name, "fail"


async def run_readiness() -> tuple[bool, dict[str, str]]:
    """Run all checks in parallel. Returns (healthy, per-check results)."""
    results = dict(
        await asyncio.gather(
            _run("db", _check_db),
            _run("redis", _check_redis),
            _run("broker", _check_broker),
            _run("migrations", _check_migrations),
            _run("r2", _check_r2),
        )
    )
    # R2 is informational only.
    healthy = all(v == "ok" for k, v in results.items() if k != "r2")
    return healthy, results
