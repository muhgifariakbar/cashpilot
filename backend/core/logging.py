from __future__ import annotations

import logging
import sys
import uuid
from contextvars import ContextVar

import structlog

_request_id_ctx: ContextVar[str] = ContextVar("request_id", default="")


def bind_request_id(request_id: str | None = None) -> str:
    """TDD §11 — a request_id/trace_id follows a message from webhook ->
    intent classification -> domain service -> outbox -> Sheets sync."""

    rid = request_id or str(uuid.uuid4())
    _request_id_ctx.set(rid)
    return rid


def _add_request_id(logger: object, method_name: str, event_dict: dict) -> dict:
    rid = _request_id_ctx.get()
    if rid:
        event_dict["request_id"] = rid
    return event_dict


def configure_logging(level: str = "info") -> None:
    logging.basicConfig(
        format="%(message)s",
        stream=sys.stdout,
        level=getattr(logging, level.upper(), logging.INFO),
    )
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            _add_request_id,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.processors.JSONRenderer(),
        ],
        logger_factory=structlog.stdlib.LoggerFactory(),
        cache_logger_on_first_use=True,
    )


def get_logger(name: str) -> structlog.stdlib.BoundLogger:
    return structlog.get_logger(name)
