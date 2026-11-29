"""Air-quality retrieval orchestration with bounded cache and explicit fallback hierarchy."""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from app.adapters.base import AdapterHealth, BoundedTTLCache, coarse_cache_key
from app.adapters.disabled_sources import get_disabled_source_statuses
from app.adapters.open_meteo_cams import OpenMeteoCamsAdapter, ParsedCamsDataset, UpstreamAdapterError
from app.config import Settings
from app.data.demo_fixtures import build_demo_forecast, build_demo_summary
from app.errors import APIError
from app.logging_utils import emit_event
from app.schemas.api import AirSummary, ForecastResponse, SourceStatusItem, SourceStatusResponse


class AirService:
    """Single source-of-truth orchestrator keeping observation/forecast/demo strictly separated."""

    def __init__(
        self,
        *,
        settings: Settings,
        cams_adapter: OpenMeteoCamsAdapter,
        logger: logging.Logger,
    ) -> None:
        self._settings = settings
        self._cams_adapter = cams_adapter
        self._logger = logger
        self._cache: BoundedTTLCache[ParsedCamsDataset] = BoundedTTLCache(
            max_entries=settings.cache_max_entries,
            fresh_ttl_seconds=settings.cache_fresh_ttl_seconds,
            stale_ttl_seconds=settings.cache_stale_ttl_seconds,
        )
        initial_status = (
            "disabled"
            if (settings.airwise_data_mode == "demo" or not settings.airwise_enable_cams_forecast)
            else "available"
        )
        initial_note = (
            "Disabled by AIRWISE_DATA_MODE=demo or AIRWISE_ENABLE_CAMS_FORECAST=false."
            if initial_status == "disabled"
            else "Configured: Open-Meteo CAMS Global coarse (~45 km, 3-hourly) model forecast."
        )
        self._cams_health = AdapterHealth(
            provider="open_meteo_cams",
            status=initial_status,
            last_success_at=None,
            note=initial_note,
        )

    def _is_cams_enabled(self) -> bool:
        return self._settings.airwise_data_mode != "demo" and self._settings.airwise_enable_cams_forecast

    async def _resolve_cams_dataset(
        self,
        latitude: float,
        longitude: float,
        *,
        request_id: str | None = None,
    ) -> tuple[ParsedCamsDataset | None, bool, str | None]:
        """Return (dataset, is_stale, fallback_reason) without fabricating live records."""
        if not self._is_cams_enabled():
            return None, False, "Live model forecast adapter is disabled; serving deterministic demo fixture."

        cache_key = coarse_cache_key("cams", latitude, longitude)
        fresh_hit = await self._cache.get(cache_key, allow_stale=False)
        if fresh_hit is not None:
            emit_event(
                self._logger,
                logging.INFO,
                "cache_hit",
                request_id=request_id,
                dependency="open_meteo_cams",
                source_status="available",
            )
            return fresh_hit.value, False, None

        emit_event(
            self._logger,
            logging.INFO,
            "cache_miss",
            request_id=request_id,
            dependency="open_meteo_cams",
        )

        try:
            dataset = await self._cams_adapter.fetch_dataset(latitude, longitude, request_id=request_id)
            await self._cache.set(cache_key, dataset)
            self._cams_health.status = "available"
            self._cams_health.last_success_at = datetime.now(timezone.utc)
            self._cams_health.note = "Open-Meteo CAMS Global coarse (~45 km) model forecast active."
            return dataset, False, None
        except UpstreamAdapterError as exc:
            stale_hit = await self._cache.get(cache_key, allow_stale=True)
            if stale_hit is not None:
                self._cams_health.status = "stale"
                self._cams_health.note = f"Serving stale cached forecast after upstream error ({exc.code})."
                return stale_hit.value, True, f"Upstream unavailable ({exc.code}); serving stale cached forecast."

            self._cams_health.status = "unavailable"
            self._cams_health.note = f"Upstream error ({exc.code}); no cached forecast available."

            if self._settings.airwise_demo_fallback_on_error and self._settings.airwise_data_mode != "live":
                return None, False, f"Upstream source unavailable ({exc.code}); showing explicitly labelled demo fallback."

            raise APIError(
                503,
                "SOURCE_UNAVAILABLE",
                "Verified air-quality source is temporarily unavailable and demo fallback is disabled.",
            ) from exc

    async def get_air_summary(
        self,
        latitude: float,
        longitude: float,
        *,
        request_id: str | None = None,
    ) -> AirSummary:
        """Retrieve current modelled summary or clearly labelled stale/demo fallback."""
        dataset, is_stale, fallback_reason = await self._resolve_cams_dataset(
            latitude,
            longitude,
            request_id=request_id,
        )
        if dataset is None:
            return build_demo_summary(latitude, longitude, fallback_reason=fallback_reason)

        summary = self._cams_adapter.to_summary(dataset, latitude, longitude)
        if is_stale:
            summary = summary.model_copy(
                update={
                    "quality_status": "stale",
                    "limitations": [
                        f"STALE CACHE WARNING: {fallback_reason} Original model valid time and retrieval time are preserved.",
                        *summary.limitations,
                    ],
                }
            )
        return summary

    async def get_air_forecast(
        self,
        latitude: float,
        longitude: float,
        *,
        hours: int = 24,
        request_id: str | None = None,
    ) -> ForecastResponse:
        """Retrieve modelled forecast time-series or clearly labelled stale/demo fallback."""
        dataset, is_stale, fallback_reason = await self._resolve_cams_dataset(
            latitude,
            longitude,
            request_id=request_id,
        )
        if dataset is None:
            return build_demo_forecast(latitude, longitude, hours=hours, fallback_reason=fallback_reason)

        forecast = self._cams_adapter.to_forecast(dataset, hours=hours)
        if is_stale:
            forecast = forecast.model_copy(
                update={
                    "limitations": [
                        f"STALE CACHE WARNING: {fallback_reason} Original model retrieval time is preserved.",
                        *forecast.limitations,
                    ]
                }
            )
        return forecast

    def get_source_status(self) -> SourceStatusResponse:
        """Return sanitized provider statuses without secrets or internal topology."""
        sources: list[SourceStatusItem] = [
            SourceStatusItem(
                provider=self._cams_health.provider,
                status=self._cams_health.status,
                last_success_at=self._cams_health.last_success_at,
                note=self._cams_health.note,
            ),
            *get_disabled_source_statuses(),
            SourceStatusItem(
                provider="demo_fixture",
                status="demo",
                last_success_at=None,
                note="Deterministic fictional sample fixture (DEMO — NOT LIVE DATA) used when live sources are disabled or unavailable.",
            ),
        ]
        return SourceStatusResponse(sources=sources)
