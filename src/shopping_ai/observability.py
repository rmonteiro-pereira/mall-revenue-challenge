"""Structured logging and correlation identifiers."""

from __future__ import annotations

import logging
import re
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any
from uuid import uuid4

import structlog

request_id_context: ContextVar[str | None] = ContextVar("request_id", default=None)
_SECRET_PATTERN = re.compile(r"(secret|password|token|api[_-]?key)", re.IGNORECASE)


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid4().hex}"


def bind_request_id(value: str | None = None) -> str:
    request_id = value or new_id("req")
    request_id_context.set(request_id)
    structlog.contextvars.bind_contextvars(request_id=request_id)
    return request_id


def redact_secrets(_: Any, __: str, event_dict: dict[str, Any]) -> dict[str, Any]:
    for key in list(event_dict):
        if _SECRET_PATTERN.search(key):
            event_dict[key] = "[REDACTED]"
    return event_dict


def configure_logging(level: str = "INFO", format_name: str = "console") -> None:
    processors: list[Any] = [
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        redact_secrets,
    ]
    renderer: Any = (
        structlog.processors.JSONRenderer()
        if format_name == "json"
        else structlog.dev.ConsoleRenderer(colors=False)
    )
    logging.basicConfig(level=getattr(logging, level.upper(), logging.INFO), format="%(message)s")
    structlog.configure(
        processors=[*processors, renderer],
        wrapper_class=structlog.make_filtering_bound_logger(
            getattr(logging, level.upper(), logging.INFO)
        ),
        logger_factory=structlog.stdlib.LoggerFactory(),
        cache_logger_on_first_use=True,
    )


def get_logger(name: str = "shopping_ai") -> Any:
    return structlog.get_logger(name)


@contextmanager
def agent_trace(enabled: bool, name: str = "agent_request"):
    """Create a Langfuse trace when configured, without making it a runtime dependency."""
    if not enabled:
        yield None
        return
    try:
        from langfuse import get_client

        client = get_client()
        observation = client.start_as_current_observation(as_type="span", name=name)
    except Exception as exc:
        get_logger("shopping_ai.langfuse").warning(
            "langfuse_unavailable", error_type=type(exc).__name__
        )
        yield None
        return
    with observation as span:
        yield span
