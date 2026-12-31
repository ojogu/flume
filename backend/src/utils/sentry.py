"""Sentry: traces only, to show which step of a slow request or job took the time.

Off in development and without ``SENTRY_DSN``. Errors are not sent: ops/log_alerts.py
reports them to Jarvis from app.log. See docs/design/observability.md.

The SDK records full URLs, command lines and IP addresses by default. Those hold our
Telegram token, users' links and signed file addresses, so spans are rebuilt from a list
of allowed fields instead of having known secrets removed.
"""

import logging
import re
from typing import Any
from urllib.parse import urlsplit

from src.utils.config import config

logger = logging.getLogger(__name__)  # log.py imports this module

# Polled every few seconds or minutes by our own monitoring; never worth a trace.
UNTRACED_PATHS = ("/health", "/statlite")

# Everything else on a span is dropped. "sentry." fields are the SDK's own bookkeeping.
ALLOWED_ATTRIBUTES = {
    "sentry.op",
    "sentry.origin",
    "sentry.platform",
    "sentry.sample_rate",
    "sentry.segment.id",
    "sentry.segment.name.source",
    "sentry.sdk.name",
    "sentry.sdk.version",
    "sentry.environment",
    "sentry.trace_lifecycle",
    "server.address",  # our own service name, set below
    "http.request.method",
    "http.response.status_code",
    "db.system.name",
    "messaging.system",
    "messaging.destination.name",
    "messaging.message.id",  # the job id, so a job's trace can be found
    "messaging.message.retry.count",
    "messaging.message.receive.latency",
}

_ROUTE_NAME = re.compile(r"/[\w/{}.-]*")
_TASK_NAME = re.compile(r"[\w.]+")
_QUOTED = re.compile(r"'(?:[^']|'')*'")


def _host(url: str) -> str:
    """The last two parts of a URL's host. The rest can name a customer or our account."""
    host = urlsplit(url).hostname or ""
    if not host or re.fullmatch(r"[\d.]+|.*:.*", host):
        return "[host]"
    return ".".join(host.split(".")[-2:])


def _name(name: str, op: str, attributes: dict[str, Any]) -> str:
    """Describe the step without any of the user's data."""

    def value(key: str) -> str:
        return str(attributes.get(key) or "")

    if op == "http.server":
        # Without a matching route the name is the raw path, which can hold anything.
        if value("sentry.segment.name.source") != "route" or not _ROUTE_NAME.fullmatch(name):
            return "no matching route"
        # Both sub-apps have /jobs/{job_id}; put back the prefix that tells them apart.
        prefix = re.match(r"/(v1|internal)/", value("url.path"))
        return prefix.group(0).rstrip("/") + name if prefix else name
    if op == "http.client":
        method, _, url = name.partition(" ")
        return f"{method} {_host(url)}"
    if op == "db" or op.startswith("db.sql"):
        return _QUOTED.sub("?", name)
    if op.startswith("queue."):
        return name if _TASK_NAME.fullmatch(name) else op
    if op == "subprocess":
        return (name.split() or [op])[0].rsplit("/", 1)[-1]  # "ffmpeg", not its arguments
    return op  # Redis keys, S3 object names and anything the SDK adds later


def strip_span(span: Any, _hint: Any = None) -> Any:
    """Keep the timing, the kind of step and a safe name. Runs on every span sent."""
    try:
        attributes = span.get("attributes") or {}
        op = str(attributes.get("sentry.op") or "")
        name = _name(str(span.get("name") or ""), op, attributes)
        kept = {k: v for k, v in attributes.items() if k in ALLOWED_ATTRIBUTES}
    except Exception:
        # The SDK sends the original span if this raises.
        name, kept = "unknown", {}
    span["name"] = name
    span["attributes"] = kept
    return span


def _drop_event(_event: Any, _hint: Any) -> None:
    return None


def _traces_sampler(context: dict[str, Any]) -> float:
    path = (context.get("asgi_scope") or {}).get("path", "")
    if path.startswith(UNTRACED_PATHS):
        return 0.0
    if context.get("parent_sampled") is not None:
        return float(context["parent_sampled"])  # a job follows the request that started it
    return config.sentry_traces_sample_rate


def init_sentry(service_name: str, **overrides: Any) -> bool:
    """Start tracing if it is configured; returns whether it started.

    ``overrides`` replaces SDK options in tests.
    """
    if not config.sentry_dsn or config.app_env == "dev":
        return False

    import sentry_sdk
    from sentry_sdk.integrations.boto3 import Boto3Integration
    from sentry_sdk.integrations.celery import CeleryIntegration
    from sentry_sdk.integrations.fastapi import FastApiIntegration
    from sentry_sdk.integrations.httpx import HttpxIntegration
    from sentry_sdk.integrations.logging import LoggingIntegration
    from sentry_sdk.integrations.redis import RedisIntegration
    from sentry_sdk.integrations.sqlalchemy import SqlalchemyIntegration
    from sentry_sdk.integrations.starlette import StarletteIntegration
    from sentry_sdk.utils import BadDsn

    options: dict[str, Any] = {
        "dsn": config.sentry_dsn,
        "environment": config.app_env,
        "server_name": service_name,
        # Listed by hand: auto-enabling would import every supported library we have
        # installed, including the AI ones, into each worker process.
        "auto_enabling_integrations": False,
        "integrations": [
            StarletteIntegration(),
            FastApiIntegration(),
            CeleryIntegration(),
            HttpxIntegration(),
            Boto3Integration(),
            SqlalchemyIntegration(),
            RedisIntegration(),
            LoggingIntegration(level=None, event_level=None),
        ],
        "traces_sampler": _traces_sampler,
        "before_send_span": strip_span,
        "before_send": _drop_event,
        "auto_session_tracking": False,
        "trace_propagation_targets": [],  # send no trace headers to other services
        "strict_trace_continuation": True,  # and accept none from callers
    }
    try:
        sentry_sdk.init(**(options | overrides))
    except BadDsn:
        # A mistyped key must not take the site down.
        logger.error("SENTRY_DSN is not valid; tracing is off")
        return False
    return True


def current_trace_id() -> str | None:
    """The id of the trace being recorded, or None when this work isn't traced."""
    import sentry_sdk

    if not sentry_sdk.get_client().is_active():
        return None
    trace_id, _, rest = (sentry_sdk.get_traceparent() or "").partition("-")
    return trace_id if rest.endswith("-1") else None
