"""HTTP middleware for request IDs, body size caps, security headers, and safe logging."""
from __future__ import annotations

import logging
import re
import time
import uuid

from fastapi import Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint

from app.errors import error_payload
from app.logging_utils import emit_event

_SAFE_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def _resolve_request_id(header_value: str | None) -> str:
    if header_value and _SAFE_REQUEST_ID_RE.match(header_value.strip()):
        return header_value.strip()
    return uuid.uuid4().hex


class RequestContextMiddleware(BaseHTTPMiddleware):
    """Assigns correlation ID, enforces body cap, sets security headers, and logs safely."""

    def __init__(self, app, *, logger: logging.Logger, max_body_bytes: int = 65536) -> None:
        super().__init__(app)
        self.logger = logger
        self.max_body_bytes = max_body_bytes

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        start = time.perf_counter()
        request_id = _resolve_request_id(request.headers.get("X-Request-ID"))
        request.state.request_id = request_id

        content_length = request.headers.get("Content-Length")
        if content_length is not None:
            try:
                declared_len = int(content_length)
            except ValueError:
                declared_len = -1
            if declared_len < 0 or declared_len > self.max_body_bytes:
                duration_ms = (time.perf_counter() - start) * 1000.0
                emit_event(
                    self.logger,
                    logging.WARNING,
                    "request_failed",
                    request_id=request_id,
                    route_template=request.url.path,
                    http_method=request.method,
                    status_code=413,
                    duration_ms=duration_ms,
                    error_code="PAYLOAD_TOO_LARGE",
                )
                return JSONResponse(
                    status_code=413,
                    content=error_payload(
                        code="PAYLOAD_TOO_LARGE",
                        message="Request body exceeds maximum allowed size.",
                        request_id=request_id,
                    ),
                    headers={
                        "X-Request-ID": request_id,
                        "X-Content-Type-Options": "nosniff",
                        "X-Frame-Options": "DENY",
                        "Referrer-Policy": "no-referrer",
                    },
                )

        if request.method in {"POST", "PUT", "PATCH"}:
            body = await request.body()
            if len(body) > self.max_body_bytes:
                duration_ms = (time.perf_counter() - start) * 1000.0
                emit_event(
                    self.logger,
                    logging.WARNING,
                    "request_failed",
                    request_id=request_id,
                    route_template=request.url.path,
                    http_method=request.method,
                    status_code=413,
                    duration_ms=duration_ms,
                    error_code="PAYLOAD_TOO_LARGE",
                )
                return JSONResponse(
                    status_code=413,
                    content=error_payload(
                        code="PAYLOAD_TOO_LARGE",
                        message="Request body exceeds maximum allowed size.",
                        request_id=request_id,
                    ),
                    headers={
                        "X-Request-ID": request_id,
                        "X-Content-Type-Options": "nosniff",
                        "X-Frame-Options": "DENY",
                        "Referrer-Policy": "no-referrer",
                    },
                )

        response = await call_next(request)
        duration_ms = (time.perf_counter() - start) * 1000.0

        route = request.scope.get("route")
        route_template = getattr(route, "path", "unmatched")

        response.headers["X-Request-ID"] = request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"

        emit_event(
            self.logger,
            logging.INFO if response.status_code < 500 else logging.ERROR,
            "request_completed" if response.status_code < 500 else "request_failed",
            request_id=request_id,
            route_template=route_template,
            http_method=request.method,
            status_code=response.status_code,
            duration_ms=duration_ms,
        )
        return response
