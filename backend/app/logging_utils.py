"""Privacy-safe structured JSON logging and defense-in-depth redaction."""
from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timezone
from typing import Any

ALLOWED_EVENT_NAMES = frozenset(
    {
        "request_completed",
        "request_failed",
        "dependency_timeout",
        "auth_verification_failed",
        "rate_limit_triggered",
        "source_fetch_started",
        "source_fetch_succeeded",
        "source_fetch_failed",
        "source_payload_rejected",
        "cache_hit",
        "cache_miss",
        "ai_request_started",
        "ai_request_succeeded",
        "ai_request_failed",
        "ai_quota_exceeded",
        "db_request_failed",
    }
)

FORBIDDEN_LOG_KEYS = frozenset(
    {
        "password",
        "token",
        "access_token",
        "refresh_token",
        "secret",
        "authorization",
        "api_key",
        "openai_api_key",
        "supabase_service_role_key",
        "latitude",
        "longitude",
        "lat",
        "lon",
        "question",
        "email",
        "phone",
        "cookie",
        "profile",
        "health",
        "body",
        "payload",
        "query",
    }
)

_BEARER_RE = re.compile(r"(?i)bearer\s+[A-Za-z0-9\-._~+/]+=*")
_JWT_RE = re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{4,}\b")
_API_KEY_RE = re.compile(r"\bsk-[A-Za-z0-9_-]{10,}\b")
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_PHONE_RE = re.compile(r"(?<![\w-])(?:\+?\d[\d\s-]{8,}\d)(?![\w-])")
_COORD_RE = re.compile(r"-?\d{1,3}\.\d{4,}")


def redact_text(value: str) -> str:
    """Scrub potential tokens, API keys, emails, phones, and precise decimals."""
    text = _BEARER_RE.sub("Bearer [REDACTED]", value)
    text = _JWT_RE.sub("[REDACTED_JWT]", text)
    text = _API_KEY_RE.sub("[REDACTED_KEY]", text)
    text = _EMAIL_RE.sub("[REDACTED_EMAIL]", text)
    text = _PHONE_RE.sub("[REDACTED_PHONE]", text)
    text = _COORD_RE.sub("[REDACTED_COORD]", text)
    return text[:300]


def sanitize_log_fields(fields: dict[str, Any]) -> dict[str, Any]:
    """Keep only non-forbidden, scrubbed scalar log fields."""
    clean: dict[str, Any] = {}
    for key, val in fields.items():
        lowered = key.lower()
        if lowered in FORBIDDEN_LOG_KEYS:
            continue
        if isinstance(val, str):
            clean[key] = redact_text(val)
        elif isinstance(val, (int, float, bool)) or val is None:
            clean[key] = val
        else:
            clean[key] = redact_text(str(val))
    return clean


class StructuredJsonFormatter(logging.Formatter):
    """Formats operational log records as single-line UTC JSON objects."""

    def __init__(self, *, service: str = "airwise-api", environment: str = "development", release: str = "1.0.0") -> None:
        super().__init__()
        self.service = service
        self.environment = environment
        self.release = release

    def format(self, record: logging.LogRecord) -> str:
        event_name = getattr(record, "event_name", None)
        if event_name not in ALLOWED_EVENT_NAMES:
            event_name = "request_failed" if record.levelno >= logging.ERROR else "request_completed"

        payload: dict[str, Any] = {
            "level": record.levelname,
            "service": self.service,
            "environment": self.environment,
            "release": self.release,
            "event_name": event_name,
            "request_id": getattr(record, "request_id", None),
            "route_template": getattr(record, "route_template", None),
            "http_method": getattr(record, "http_method", None),
            "status_code": getattr(record, "status_code", None),
            "duration_ms": getattr(record, "duration_ms", None),
            "error_code": getattr(record, "error_code", None),
            "error_class": getattr(record, "error_class", None),
            "dependency": getattr(record, "dependency", None),
            "retry_count": getattr(record, "retry_count", None),
            "source_status": getattr(record, "source_status", None),
            "upstream_request_id": getattr(record, "upstream_request_id", None),
        }
        timestamp = datetime.fromtimestamp(record.created, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        return json.dumps({
            "timestamp": timestamp,
            **sanitize_log_fields({k: v for k, v in payload.items() if v is not None}),
        })


def configure_logging(*, level: str = "INFO", environment: str = "development", release: str = "1.0.0") -> logging.Logger:
    """Configure the airwise logger with structured JSON output."""
    logger = logging.getLogger("airwise")
    logger.setLevel(getattr(logging, level.upper(), logging.INFO))
    logger.propagate = False

    handler = logging.StreamHandler()
    handler.setFormatter(StructuredJsonFormatter(environment=environment, release=release))
    logger.handlers.clear()
    logger.addHandler(handler)
    return logger


def emit_event(
    logger: logging.Logger,
    level: int,
    event_name: str,
    *,
    request_id: str | None = None,
    route_template: str | None = None,
    http_method: str | None = None,
    status_code: int | None = None,
    duration_ms: float | None = None,
    error_code: str | None = None,
    error_class: str | None = None,
    dependency: str | None = None,
    retry_count: int | None = None,
    source_status: str | None = None,
    upstream_request_id: str | None = None,
) -> None:
    """Emit a single structured operational event using the allow-listed schema."""
    safe_event = event_name if event_name in ALLOWED_EVENT_NAMES else "request_failed"
    logger.log(
        level,
        safe_event,
        extra={
            "event_name": safe_event,
            "request_id": request_id,
            "route_template": route_template,
            "http_method": http_method,
            "status_code": status_code,
            "duration_ms": round(duration_ms, 2) if duration_ms is not None else None,
            "error_code": error_code,
            "error_class": error_class,
            "dependency": dependency,
            "retry_count": retry_count,
            "source_status": source_status,
            "upstream_request_id": upstream_request_id,
        },
    )
