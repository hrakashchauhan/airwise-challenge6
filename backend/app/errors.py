"""Predictable, privacy-safe HTTP error envelope and exception handlers."""
from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.logging_utils import emit_event, redact_text


class APIError(Exception):
    """Domain or integration error rendered with a predictable JSON envelope."""

    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        *,
        headers: dict[str, str] | None = None,
        details: list[dict[str, Any]] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.headers = headers or {}
        self.details = details


def _get_request_id(request: Request) -> str:
    return getattr(request.state, "request_id", "unknown")


def error_payload(
    *,
    code: str,
    message: str,
    request_id: str,
    details: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "error": {
            "code": code,
            "message": message,
            "request_id": request_id,
        }
    }
    if details is not None:
        body["error"]["details"] = details
    return body


def register_exception_handlers(app: FastAPI, logger: logging.Logger) -> None:
    """Attach safe exception handlers that never leak stack traces, secrets, or raw input."""

    @app.exception_handler(APIError)
    async def handle_api_error(request: Request, exc: APIError) -> JSONResponse:
        req_id = _get_request_id(request)
        headers = {"X-Request-ID": req_id, **exc.headers}
        return JSONResponse(
            status_code=exc.status_code,
            content=error_payload(
                code=exc.code,
                message=redact_text(exc.message),
                request_id=req_id,
                details=exc.details,
            ),
            headers=headers,
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        req_id = _get_request_id(request)
        # Expose only field location and generic message; never echo raw input values
        # that might contain PII, precise coordinates, or injected canary strings.
        safe_details = [
            {
                "loc": [str(part) for part in err.get("loc", ())],
                "msg": redact_text(str(err.get("msg", "Invalid input"))),
                "type": str(err.get("type", "validation_error")),
            }
            for err in exc.errors()
        ]
        return JSONResponse(
            status_code=422,
            content=error_payload(
                code="VALIDATION_ERROR",
                message="Request parameters or payload failed validation.",
                request_id=req_id,
                details=safe_details,
            ),
            headers={"X-Request-ID": req_id},
        )

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        req_id = _get_request_id(request)
        return JSONResponse(
            status_code=exc.status_code,
            content=error_payload(
                code=f"HTTP_{exc.status_code}",
                message=redact_text(str(exc.detail)),
                request_id=req_id,
            ),
            headers={"X-Request-ID": req_id},
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_exception(request: Request, exc: Exception) -> JSONResponse:
        req_id = _get_request_id(request)
        route = request.scope.get("route")
        route_template = getattr(route, "path", "unmatched")
        emit_event(
            logger,
            logging.ERROR,
            "request_failed",
            request_id=req_id,
            route_template=route_template,
            http_method=request.method,
            status_code=500,
            error_code="INTERNAL_ERROR",
            error_class=type(exc).__name__,
        )
        return JSONResponse(
            status_code=500,
            content=error_payload(
                code="INTERNAL_ERROR",
                message="An unexpected server error occurred.",
                request_id=req_id,
            ),
            headers={"X-Request-ID": req_id},
        )
