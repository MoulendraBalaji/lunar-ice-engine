"""Structured logging (structlog) and RFC 7807 Problem+JSON error helpers."""

from __future__ import annotations

import logging
import uuid
from typing import Any

import orjson
import structlog
from fastapi import Request
from fastapi.responses import Response


def configure_logging() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(logging.INFO),
        cache_logger_on_first_use=True,
    )


def problem_response(
    status: int,
    title: str,
    detail: str,
    request: Request | None = None,
    type_uri: str = "about:blank",
    extra: dict[str, Any] | None = None,
) -> Response:
    req_id = getattr(request.state, "request_id", None) if request is not None else None
    body: dict[str, Any] = {
        "type": type_uri,
        "title": title,
        "status": status,
        "detail": detail,
    }
    if req_id:
        body["request_id"] = req_id
    if extra:
        body.update(extra)
    return Response(
        content=orjson.dumps(body),
        status_code=status,
        media_type="application/problem+json",
    )


def new_request_id() -> str:
    return uuid.uuid4().hex[:12]
