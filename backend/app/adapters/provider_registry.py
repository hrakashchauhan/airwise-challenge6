"""Centralized source-status registry for all AIRWISE environmental and spatial adapters."""
from __future__ import annotations

from app.adapters.base import AdapterHealth
from app.adapters.data_gov_cpcb import CpcbOgdAdapter
from app.adapters.nasa_firms import NasaFirmsAdapter
from app.adapters.open_meteo_weather import OpenMeteoWeatherAdapter
from app.adapters.openaq_v3 import OpenAQv3Adapter
from app.adapters.places_geocoder import PlacesGeocoderAdapter
from app.config import Settings
from app.schemas.api import SourceStatusItem


def build_source_status_items(
    *,
    settings: Settings,
    cams_health: AdapterHealth,
    cpcb_adapter: CpcbOgdAdapter,
    openaq_adapter: OpenAQv3Adapter,
    weather_adapter: OpenMeteoWeatherAdapter,
    firms_adapter: NasaFirmsAdapter,
    geocoder_adapter: PlacesGeocoderAdapter,
) -> list[SourceStatusItem]:
    """Assemble explicit, honest provider statuses with zero hidden demo defaults in production."""
    openai_configured = settings.is_openai_configured()
    items: list[SourceStatusItem] = [
        SourceStatusItem(
            provider=cpcb_adapter.provider_name,
            status=cpcb_adapter.health().status,
            last_success_at=cpcb_adapter.health().last_success_at,
            note=cpcb_adapter.health().note,
        ),
        SourceStatusItem(
            provider=openaq_adapter.provider_name,
            status=openaq_adapter.health().status,
            last_success_at=openaq_adapter.health().last_success_at,
            note=openaq_adapter.health().note,
        ),
        SourceStatusItem(
            provider=cams_health.provider,
            status=cams_health.status,
            last_success_at=cams_health.last_success_at,
            note=cams_health.note,
        ),
        SourceStatusItem(
            provider=weather_adapter.provider_name,
            status=weather_adapter.health().status,
            last_success_at=weather_adapter.health().last_success_at,
            note=weather_adapter.health().note,
        ),
        SourceStatusItem(
            provider="imd_weather",
            status="disabled" if not settings.airwise_enable_imd_weather else "unavailable",
            last_success_at=None,
            note=(
                "IMD direct token unprovisioned; meteorological context provided via Open-Meteo when enabled."
                if not settings.airwise_enable_imd_weather
                else "IMD adapter flagged enabled but public unauthenticated endpoint is disallowed."
            ),
        ),
        SourceStatusItem(
            provider=firms_adapter.provider_name,
            status=firms_adapter.health().status,
            last_success_at=firms_adapter.health().last_success_at,
            note=firms_adapter.health().note,
        ),
        SourceStatusItem(
            provider=geocoder_adapter.provider_name,
            status=geocoder_adapter.health().status,
            last_success_at=geocoder_adapter.health().last_success_at,
            note=geocoder_adapter.health().note,
        ),
        SourceStatusItem(
            provider="openai_responses",
            status="loading" if openai_configured else "disabled",
            last_success_at=None,
            note=(
                "Configured; the credential has not yet been verified by a Responses API request."
                if openai_configured
                else "OpenAI assistant disabled; deterministic evidence fallback active."
            ),
        ),
    ]
    if settings.is_demo_allowed():
        items.append(
            SourceStatusItem(
                provider="demo_fixture",
                status="demo",
                last_success_at=None,
                note="Test-only deterministic sample fixture (APP_ENV=test only; disabled in live production).",
            )
        )
    return items
