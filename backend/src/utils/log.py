import logging
import os
import sys
import time
import uuid
from logging.handlers import WatchedFileHandler

import structlog
from fastapi import Request
from opentelemetry._logs import get_logger_provider
from opentelemetry.sdk._logs import LoggingHandler
from starlette.middleware.base import BaseHTTPMiddleware
from structlog.contextvars import bind_contextvars, clear_contextvars

from .config import config
from .sentry import current_trace_id

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
ROOT_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
LOGS_DIR = os.path.join(ROOT_DIR, "logs")

# A request that takes longer than this to answer is logged as slow.
SLOW_REQUEST_SECONDS = 3.0


def stringify_uuid_values(logger, method_name: str, event_dict: dict) -> dict:
    """Recursively coerce UUID values to str.

    The OTel LoggingHandler ships the structlog event dict as the log body,
    and its encoder rejects raw ``uuid.UUID`` (including asyncpg's
    ``pgproto.UUID`` subclass). This processor runs before the stdlib handoff
    so UUIDs never reach the exporter.
    """
    def _coerce(value):
        if isinstance(value, uuid.UUID):
            return str(value)
        if isinstance(value, (list, tuple)):
            return [_coerce(v) for v in value]
        if isinstance(value, dict):
            return {k: _coerce(v) for k, v in value.items()}
        return value

    return {k: _coerce(v) for k, v in event_dict.items()}

# ---------------------------------------------------------------------------
# Shared pre-render processors (run before the final renderer)
# These are format-agnostic — they add metadata to the event dict.
# ---------------------------------------------------------------------------
SHARED_PROCESSORS = [
    structlog.contextvars.merge_contextvars,      # Inject request-scoped context
    stringify_uuid_values,                        # OTLP exporter rejects raw UUIDs
    structlog.stdlib.add_log_level,               # "level": "info"
    structlog.stdlib.add_logger_name,             # "logger": "src.v1.service.user"
    structlog.processors.TimeStamper(fmt="iso"),  # "timestamp": "2026-02-28T..."
    structlog.processors.StackInfoRenderer(),     # Stack info if present
    structlog.processors.format_exc_info,         # Clean exception formatting
]


def configure_structlog() -> None:
    """
    Configure structlog with two output pipelines:
      - Console (stdout): ConsoleRenderer with colors (dev) or plain JSON (prod)
      - File (logs/app.log): Always clean JSON, no ANSI codes

    The key pattern: structlog renders nothing itself. It hands off to
    ProcessorFormatter which runs the final renderer per-handler.
    """
    is_dev = config.app_env == "dev"

    # structlog defers rendering via wrap_for_formatter — each handler's
    # ProcessorFormatter does the final render (console gets colors, file gets JSON)
    structlog.configure(
        processors=[
            *SHARED_PROCESSORS,
            # Hand off to stdlib logging — ProcessorFormatter takes it from here
            structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
        ],
        wrapper_class=structlog.stdlib.BoundLogger,
        logger_factory=structlog.stdlib.LoggerFactory(),
        cache_logger_on_first_use=True,
    )

    # ── Three output pipelines ──────────────────────────────────────
    # Console: colorful in dev, plain in prod
    # File: always JSON (for log aggregation tools)
    # OTel: bridges to OpenTelemetry → Loki/Tempo for trace correlation

    # --- Console handler ---
    console_formatter = structlog.stdlib.ProcessorFormatter(
        # foreign_pre_chain applies SHARED_PROCESSORS to logs from stdlib loggers
        # (uvicorn, httpx, etc.) that don't go through structlog natively
        foreign_pre_chain=SHARED_PROCESSORS,
        processors=[
            structlog.stdlib.ProcessorFormatter.remove_processors_meta,
            structlog.dev.ConsoleRenderer(colors=is_dev),  # No colors in prod
        ],
    )
    # The real stdout: Celery swaps sys.stdout for a proxy that logs what it is given,
    # so writing there would log every line a second time as a warning.
    console_handler = logging.StreamHandler(sys.__stdout__)
    console_handler.setFormatter(console_formatter)

    # --- File handler: always clean JSON, never ANSI ---
    os.makedirs(LOGS_DIR, exist_ok=True)
    file_formatter = structlog.stdlib.ProcessorFormatter(
        foreign_pre_chain=SHARED_PROCESSORS,
        processors=[
            structlog.stdlib.ProcessorFormatter.remove_processors_meta,
            structlog.processors.JSONRenderer(),  # Pure JSON, no color codes
        ],
    )
    # Watched: ops/log_alerts.py renames the file daily, and the API and worker must
    # both move to the new one instead of writing on to the old.
    file_handler = WatchedFileHandler(os.path.join(LOGS_DIR, "app.log"))
    file_handler.setFormatter(file_formatter)

    # --- OTel handler ---
    # Re-added explicitly after handlers.clear() to ensure the OTel LoggingHandleris not wiped. 
    # setup_telemetry() runs at module level before this function, so get_logger_provider() returns the already-registered OTel LoggerProvider.
    otel_handler = LoggingHandler(logger_provider=get_logger_provider())

    # --- Root logger: wire all three handlers ---
    root_logger = logging.getLogger()
    root_logger.handlers.clear()  # Remove any handlers added before this call
    root_logger.addHandler(console_handler)
    root_logger.addHandler(file_handler)
    root_logger.addHandler(otel_handler)
    root_logger.setLevel(logging.DEBUG if is_dev else logging.INFO)

    # Quiet noisy third-party loggers
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    logging.getLogger("celery").setLevel(logging.WARNING)
    logging.getLogger("amqp").setLevel(logging.WARNING)
    # The collector is being retired; "can't reach it" is not an app error.
    logging.getLogger("opentelemetry").setLevel(logging.CRITICAL)
    logging.getLogger("asyncio").setLevel(logging.WARNING)
    logging.getLogger("botocore").setLevel(logging.WARNING)
    print("Handlers:", root_logger.handlers)



# ---------------------------------------------------------------------------
# Middleware
# ---------------------------------------------------------------------------
# Binds request-scoped fields (request_id, method, path) to every log line in this request,
# enabling trace correlation across services without passing context explicitly
class RequestContextMiddleware(BaseHTTPMiddleware):
    """Binds request-scoped context to structlog for the lifetime of each request."""

    async def dispatch(self, request: Request, call_next):
        # Use incoming X-Request-ID if provided (e.g., from a reverse proxy), else generate
        request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())[:8]

        bind_contextvars(
            request_id=request_id,
            method=request.method,
            path=request.url.path,
        )
        started = time.perf_counter()
        status_code = 500  # no response means the app raised
        try:
            # Returns when the response starts, so a long file download isn't "slow"
            response = await call_next(request)
            status_code = response.status_code
            return response
        finally:
            duration = time.perf_counter() - started
            if duration > SLOW_REQUEST_SECONDS:
                get_logger(__name__).warning(
                    "Slow request",
                    duration_ms=round(duration * 1000),
                    status_code=status_code,
                    trace_id=current_trace_id(),
                )
            # Clear context so the next request doesn't inherit stale values
            clear_contextvars()


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------
def get_logger(name: str) -> structlog.stdlib.BoundLogger:
    """
    Get a structlog logger. Context bound via middleware or bind_context() is automatically merged into every log line.

    Usage:
        log = get_logger(__name__)
        log.info("user.created", user_id=42)
    """
    return structlog.get_logger(name)


def bind_context(**kwargs) -> None:
    """Bind extra key-value pairs to the current request context."""
    bind_contextvars(**kwargs)


def clear_context() -> None:
    """Clear all context variables (called automatically by middleware)."""
    clear_contextvars()