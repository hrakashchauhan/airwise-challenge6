"""Centralized source-status registry for all AIRWISE environmental and spatial adapters."""
from __future__ import annotations

from app.adapters.base import AdapterHealth
from app.adapters.data_gov_cpcb import CpcbOgdAdapter
from app.adapters.nasa_firms import NasaFirmsAdapter
from app.adapters.open_meteo_weather import OpenMeteoWeatherAdapter
from app.adapters.openaq_v3 import OpenAQv3Adapter
from app.adapters.places_geocoder import PlacesGeocoderAdapter
from app.config import Settings
from app.schemas.api import SourceAuthentication, SourceConfiguration, SourceOutcome, SourceStatusItem


def _source_item(
    health: AdapterHealth,
    *,
    configuration: SourceConfiguration = "configured",
    credential_present: bool | None = None,
) -> SourceStatusItem:
    authentication: SourceAuthentication = "not_required"
    if credential_present is not None:
        if not credential_present:
            authentication = "missing"
        elif getattr(health, "authentication_rejected", False):
            authentication = "rejected"
        elif health.last_success_at is not None:
            authentication = "verified"
        else:
            authentication = "unverified"

    default_outcomes: dict[str, SourceOutcome] = {
        "available": "data",
        "stale": "stale_cache",
        "loading": "pending",
        "unavailable": "provider_error",
        "disabled": "disabled",
    }
    return SourceStatusItem(
        provider=health.provider,
        status=health.status,
        last_success_at=health.last_success_at,
        note=health.note,
        configuration=configuration,
        authentication=authentication,
        outcome=getattr(health, "outcome", None) or default_outcomes[health.status],
    )


def _configuration(enabled: bool, complete: bool) -> SourceConfiguration:
    if not enabled:
        return "disabled"
    return "configured" if complete else "missing"


def openai_initial_source_status(settings: Settings) -> SourceStatusItem:
    configured = settings.is_openai_configured()
    key_present = bool(settings.openai_api_key and settings.openai_api_key.get_secret_value().strip())
    return _source_item(
        AdapterHealth(
            provider="openai_responses",
            status="loading" if configured else "disabled",
            note=(
                "The credential has not yet been verified by a Responses API request."
                if configured
                else "Deterministic evidence explanations are active."
            ),
        ),
        configuration=_configuration(settings.openai_chat_enabled, configured),
        credential_present=key_present,
    )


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
    cpcb_key_present = bool(settings.resolved_data_gov_key())
    openaq_key_present = bool(settings.resolved_openaq_key())
    firms_key_present = bool(settings.resolved_firms_key())
    items: list[SourceStatusItem] = [
        _source_item(
            cpcb_adapter.health(),
            configuration=_configuration(
                settings.airwise_enable_live_cpcb,
                cpcb_key_present and bool(settings.resolved_data_gov_resource_id()),
            ),
            credential_present=cpcb_key_present,
        ),
        _source_item(
            openaq_adapter.health(),
            configuration=_configuration(settings.airwise_enable_openaq, openaq_key_present),
            credential_present=openaq_key_present,
        ),
        _source_item(
            cams_health,
            configuration=_configuration(
                settings.airwise_enable_cams_forecast,
                settings.airwise_open_meteo_non_commercial_confirmed,
            ),
        ),
        _source_item(
            weather_adapter.health(),
            configuration=_configuration(
                settings.airwise_enable_open_meteo_weather,
                settings.airwise_open_meteo_non_commercial_confirmed,
            ),
        ),
        SourceStatusItem(
            provider="imd_weather",
            status="disabled" if not settings.airwise_enable_imd_weather else "unavailable",
            configuration="unsupported",
            authentication="unverified" if settings.imd_api_token else "missing",
            outcome="disabled",
            note=(
                "No approved IMD adapter is active in this deployment. "
                "Open-Meteo can supply separate weather context when enabled."
            ),
        ),
        _source_item(
            firms_adapter.health(),
            configuration=_configuration(settings.airwise_enable_firms_fire, firms_key_present),
            credential_present=firms_key_present,
        ),
        _source_item(geocoder_adapter.health()),
        openai_initial_source_status(settings),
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
