"""Documented disabled adapters for CPCB OGD, OpenAQ v3, and IMD Weather."""
from __future__ import annotations

from app.schemas.api import SourceStatusItem


def get_disabled_source_statuses() -> list[SourceStatusItem]:
    """Return honest, sanitized statuses for unverified/unconfigured upstream sources."""
    return [
        SourceStatusItem(
            provider="cpcb_ogd",
            status="disabled",
            last_success_at=None,
            note="Disabled: requires verified OGD India API key, exact resource ID, schema and terms check (raw field-instrument readings may also contain anomalies).",
        ),
        SourceStatusItem(
            provider="openaq_v3",
            status="disabled",
            last_success_at=None,
            note="Disabled: requires verified OpenAQ API credentials and Indian station/sensor coverage audit.",
        ),
        SourceStatusItem(
            provider="imd_weather",
            status="disabled",
            last_success_at=None,
            note="Disabled: requires approved IMD API Management registration; provides weather context only, not pollutant measurements.",
        ),
    ]
