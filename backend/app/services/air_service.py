"""Air-quality retrieval orchestration with strict source separation and zero production demo fallback."""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from app.adapters.base import AdapterHealth, BoundedTTLCache, coarse_cache_key, evaluate_freshness, haversine_km
from app.adapters.data_gov_cpcb import CpcbOgdAdapter, CpcbStationRecord
from app.adapters.nasa_firms import NasaFirmsAdapter
from app.adapters.open_meteo_cams import OpenMeteoCamsAdapter, ParsedCamsDataset, UpstreamAdapterError
from app.adapters.open_meteo_weather import OpenMeteoWeatherAdapter
from app.adapters.openaq_v3 import OpenAQLocationRecord, OpenAQv3Adapter
from app.adapters.places_geocoder import PlacesGeocoderAdapter
from app.adapters.provider_registry import build_source_status_items
from app.config import Settings
from app.data.demo_fixtures import build_demo_forecast, build_demo_summary
from app.errors import APIError
from app.logging_utils import emit_event
from app.schemas.api import (
    AirSummary,
    CurrentAirQualityResponse,
    ForecastResponse,
    LocationInfo,
    MapStationItem,
    PollutantValue,
    SourceStatusResponse,
    WeatherContextSnapshot,
)
from app.services.india_aqi import PollutantAggregateInput, calculate_cpcb_aqi


def cpcb_record_to_map_station(rec: CpcbStationRecord) -> MapStationItem:
    pollutants: list[PollutantValue] = []
    agg_inputs: list[PollutantAggregateInput] = []
    for reading in rec.readings.values():
        if reading.pollutant in ("pm2_5", "pm10", "no2", "o3", "so2", "co"):
            pollutants.append(
                PollutantValue(
                    pollutant=reading.pollutant,  # type: ignore[arg-type]
                    value=reading.value,
                    unit=reading.unit,
                    averaging_period=reading.averaging_period,
                    quality_note="suspect" if reading.anomaly_flag else None,
                )
            )
        if not reading.anomaly_flag and reading.observed_at is not None:
            agg_inputs.append(
                PollutantAggregateInput(
                    pollutant=reading.pollutant,
                    value=reading.value,
                    unit=reading.unit,
                    averaging_period_hours=24.0 if reading.pollutant in ("pm2_5", "pm10", "no2", "so2", "nh3") else 8.0,
                    valid_hours_in_window=None,
                    source_kind="ground_observation",
                )
            )

    cpcb_calc = calculate_cpcb_aqi(agg_inputs) if agg_inputs else None
    is_calc_valid = bool(cpcb_calc and cpcb_calc.status == "calculated_cpcb_method")
    computed_aqi = cpcb_calc.aqi if is_calc_valid and cpcb_calc else None
    cat = cpcb_calc.category if is_calc_valid and cpcb_calc else rec.reported_aqi_category
    note = (
        cpcb_calc.reason
        if cpcb_calc
        else "Reported official values only; CPCB 24h sub-index eligibility unverified."
    )
    return MapStationItem(
        station_id=rec.station_id,
        name=rec.station_name,
        latitude=rec.latitude if rec.latitude is not None else 0.0,
        longitude=rec.longitude if rec.longitude is not None else 0.0,
        provider="cpcb_ogd",
        agency=rec.agency,
        source_kind="ground_observation",
        country=rec.country,
        city=rec.city,
        state=rec.state,
        is_monitor=True,
        observed_at=rec.observed_at,
        freshness=rec.freshness,
        reported_official_aqi=rec.reported_official_aqi,
        computed_cpcb_aqi=computed_aqi,
        cpcb_category=cat,
        aqi_methodology_note=note,
        dominant_pollutant=(cpcb_calc.prominent_pollutant if is_calc_valid and cpcb_calc else rec.dominant_pollutant),
        pollutants=pollutants,
        source_url=rec.source_url,
    )


def openaq_record_to_map_station(rec: OpenAQLocationRecord) -> MapStationItem:
    pollutants: list[PollutantValue] = []
    for reading in rec.sensors.values():
        if reading.value is None or reading.parameter not in ("pm2_5", "pm10", "no2", "o3", "so2", "co"):
            continue
        pollutants.append(
            PollutantValue(
                pollutant=reading.parameter,  # type: ignore[arg-type]
                value=reading.value,
                unit=reading.unit,
                averaging_period=reading.averaging_period,
                quality_note=None if rec.is_monitor else "low_cost_sensor",
            )
        )
    return MapStationItem(
        station_id=rec.station_id,
        name=rec.station_name,
        latitude=rec.latitude,
        longitude=rec.longitude,
        provider="openaq_v3",
        agency=rec.provider_name + (f" / {rec.owner_name}" if rec.owner_name else ""),
        source_kind="ground_observation",
        country=rec.country,
        city=rec.locality,
        state=None,
        is_monitor=rec.is_monitor,
        observed_at=rec.observed_at,
        freshness=rec.freshness,
        reported_official_aqi=None,
        computed_cpcb_aqi=None,
        cpcb_category=None,
        aqi_methodology_note="Latest sensor snapshot; compute 16h/8h CPCB NAQI only when full multi-hour history qualifies.",
        dominant_pollutant=None,
        pollutants=pollutants,
        source_url=rec.source_url,
    )


class AirService:
    """Single source-of-truth orchestrator keeping observation, forecast, weather, and test fixtures separated."""

    def __init__(
        self,
        *,
        settings: Settings,
        cams_adapter: OpenMeteoCamsAdapter,
        logger: logging.Logger,
        cpcb_adapter: CpcbOgdAdapter | None = None,
        openaq_adapter: OpenAQv3Adapter | None = None,
        weather_adapter: OpenMeteoWeatherAdapter | None = None,
        firms_adapter: NasaFirmsAdapter | None = None,
        geocoder_adapter: PlacesGeocoderAdapter | None = None,
    ) -> None:
        self._settings = settings
        self._cams_adapter = cams_adapter
        self._logger = logger
        self._cpcb_adapter = cpcb_adapter or CpcbOgdAdapter(
            enabled=settings.airwise_enable_live_cpcb,
            api_key=settings.resolved_data_gov_key(),
            resource_id=settings.resolved_data_gov_resource_id(),
        )
        self._openaq_adapter = openaq_adapter or OpenAQv3Adapter(
            enabled=settings.airwise_enable_openaq,
            api_key=settings.resolved_openaq_key(),
        )
        self._weather_adapter = weather_adapter or OpenMeteoWeatherAdapter(
            enabled=settings.airwise_enable_open_meteo_weather,
            non_commercial_confirmed=settings.airwise_open_meteo_non_commercial_confirmed,
        )
        self._firms_adapter = firms_adapter or NasaFirmsAdapter(
            enabled=settings.airwise_enable_firms_fire,
            map_key=settings.resolved_firms_key(),
        )
        self._geocoder_adapter = geocoder_adapter or PlacesGeocoderAdapter(
            provider=settings.geocoder_provider,
            base_url=settings.geocoder_base_url,
            user_agent=settings.geocoder_user_agent,
        )
        self._cache: BoundedTTLCache[ParsedCamsDataset] = BoundedTTLCache(
            max_entries=settings.cache_max_entries,
            fresh_ttl_seconds=settings.cache_fresh_ttl_seconds,
            stale_ttl_seconds=settings.cache_stale_ttl_seconds,
        )
        cams_enabled = self._is_cams_enabled()
        initial_status = "disabled" if not cams_enabled else "available"
        initial_note = (
            "Configured: Open-Meteo CAMS Global coarse (~45 km, 3-hourly) non-commercial model forecast."
            if cams_enabled
            else (
                "Test-only fixture mode active (APP_ENV=test)."
                if settings.is_demo_allowed()
                else "Open-Meteo CAMS forecast disabled or non-commercial terms unconfirmed."
            )
        )
        self._cams_health = AdapterHealth(
            provider="open_meteo_cams",
            status=initial_status,
            last_success_at=None,
            note=initial_note,
        )

    def _is_cams_enabled(self) -> bool:
        if self._settings.is_demo_allowed():
            return False
        return self._settings.airwise_enable_cams_forecast and self._settings.airwise_open_meteo_non_commercial_confirmed

    async def _resolve_cams_dataset(
        self,
        latitude: float,
        longitude: float,
        *,
        request_id: str | None = None,
    ) -> tuple[ParsedCamsDataset | None, bool, str | None]:
        """Return `(dataset, is_stale, fallback_reason)`. Never returns demo data in production."""
        if not self._is_cams_enabled():
            if self._settings.is_demo_allowed():
                return None, False, "Test-only fixture active (APP_ENV=test)."
            raise APIError(
                503,
                "SOURCE_UNAVAILABLE",
                "Verified forecast source is disabled on this server and synthetic demo mode is prohibited.",
            )

        key = coarse_cache_key("cams", latitude, longitude)
        fresh = await self._cache.get(key, allow_stale=False)
        if fresh is not None:
            return fresh.value, False, None

        try:
            dataset = await self._cams_adapter.fetch_dataset(latitude, longitude, request_id=request_id)
            await self._cache.set(key, dataset)
            self._cams_health = AdapterHealth(
                provider="open_meteo_cams",
                status="available",
                last_success_at=dataset.retrieved_at,
                note="Live CAMS global forecast operational.",
            )
            return dataset, False, None
        except UpstreamAdapterError as exc:
            stale = await self._cache.get(key, allow_stale=True)
            if stale is not None:
                self._cams_health = AdapterHealth(
                    provider="open_meteo_cams",
                    status="stale",
                    last_success_at=stale.cached_at,
                    note=f"Serving stale cached forecast after upstream error ({exc.code}).",
                )
                return stale.value, True, f"Upstream temporary failure ({exc.code})"

            self._cams_health = AdapterHealth(
                provider="open_meteo_cams",
                status="unavailable",
                last_success_at=self._cams_health.last_success_at,
                note=f"Upstream unavailable ({exc.code}).",
            )
            if self._settings.is_test_error_fallback_allowed():
                return None, False, f"Upstream unavailable ({exc.code}); serving test-only fixture."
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
        """Retrieve modelled summary or stale cached summary; test fixtures allowed only when APP_ENV=test."""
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
        """Retrieve modelled forecast time-series or stale cached series."""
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

    async def get_current_air_quality(
        self,
        latitude: float,
        longitude: float,
        *,
        radius_km: float = 50.0,
        request_id: str | None = None,
    ) -> CurrentAirQualityResponse:
        """Return multi-source air quality with ground observations strictly separated from model forecasts."""
        stations: list[MapStationItem] = []
        sources_used: list[str] = []
        limitations: list[str] = []

        place = await self._geocoder_adapter.reverse_geocode(latitude=latitude, longitude=longitude)

        if self._cpcb_adapter.is_configured():
            try:
                cpcb_hits, stale = await self._cpcb_adapter.find_nearest_stations(
                    latitude=latitude,
                    longitude=longitude,
                    max_km=radius_km,
                    limit=5,
                )
                stations.extend(cpcb_record_to_map_station(st) for st, _ in cpcb_hits)
                sources_used.append("cpcb_ogd" + (" (stale)" if stale else ""))
            except UpstreamAdapterError as exc:
                limitations.append(f"CPCB data.gov.in unavailable: {exc.message}")
        else:
            limitations.append("Official CPCB data.gov.in feed unconfigured; no official Indian NAQI station feed queried.")

        if self._openaq_adapter.is_configured():
            try:
                oaq_hits, stale = await self._openaq_adapter.fetch_locations_near(
                    latitude=latitude,
                    longitude=longitude,
                    radius_m=min(int(radius_km * 1000), 25000),
                    limit=8,
                )
                for loc in oaq_hits:
                    stations.append(openaq_record_to_map_station(loc))
                sources_used.append("openaq_v3" + (" (stale)" if stale else ""))
            except UpstreamAdapterError as exc:
                limitations.append(f"OpenAQ v3 unavailable: {exc.message}")
        else:
            limitations.append("OpenAQ v3 feed unconfigured or disabled.")

        stations.sort(key=lambda s: haversine_km(latitude, longitude, s.latitude, s.longitude))
        nearest = stations[0] if stations else None

        computed_cpcb_aqi: int | None = None
        cpcb_category: str | None = None
        cpcb_reason = "No verified ground monitoring station found within search radius."
        if nearest is not None:
            if nearest.reported_official_aqi is not None:
                computed_cpcb_aqi = nearest.reported_official_aqi
                cpcb_category = nearest.cpcb_category or "Reported Official CPCB AQI"
                cpcb_reason = f"Official AQI reported by {nearest.agency} at station '{nearest.name}'."
            elif nearest.computed_cpcb_aqi is not None:
                computed_cpcb_aqi = nearest.computed_cpcb_aqi
                cpcb_category = nearest.cpcb_category
                cpcb_reason = nearest.aqi_methodology_note or "Computed strictly under CPCB 2014 rules."
            else:
                cpcb_reason = nearest.aqi_methodology_note or "Station lacks minimum 3 qualified pollutants including PM2.5/PM10."

        model_ctx: AirSummary | None = None
        try:
            model_ctx = await self.get_air_summary(latitude, longitude, request_id=request_id)
            sources_used.append(model_ctx.source.provider)
        except APIError as exc:
            limitations.append(f"Modelled forecast unavailable: {exc.message}")

        weather_snap: WeatherContextSnapshot | None = None
        if self._weather_adapter.is_configured():
            try:
                w_data, _ = await self._weather_adapter.fetch_weather(latitude=latitude, longitude=longitude, forecast_days=1)
                if w_data.current is not None:
                    weather_snap = WeatherContextSnapshot(
                        timestamp=w_data.current.timestamp,
                        temperature_2m_c=w_data.current.temperature_2m_c,
                        relative_humidity_2m_pct=w_data.current.relative_humidity_2m_pct,
                        precipitation_mm=w_data.current.precipitation_mm,
                        wind_speed_10m_kmh=w_data.current.wind_speed_10m_kmh,
                        wind_direction_10m_deg=w_data.current.wind_direction_10m_deg,
                    )
                sources_used.append("open_meteo_weather")
            except UpstreamAdapterError as exc:
                limitations.append(f"Weather dispersal context unavailable: {exc.message}")

        if not stations and model_ctx is None:
            raise APIError(
                503,
                "SOURCE_UNAVAILABLE",
                "All air-quality providers are disabled or unavailable for this location.",
            )

        emit_event(
            self._logger,
            logging.INFO,
            "source_fetch_succeeded",
            request_id=request_id,
            dependency="multi_source_air",
            source_status=",".join(sources_used) if sources_used else "partial",
        )
        return CurrentAirQualityResponse(
            location=LocationInfo(latitude=latitude, longitude=longitude, display_name=place.short_name),
            ground_observations=stations[:12],
            nearest_station=nearest,
            computed_cpcb_aqi=computed_cpcb_aqi,
            cpcb_category=cpcb_category,
            cpcb_eligibility_reason=cpcb_reason,
            model_forecast_context=model_ctx,
            weather_context=weather_snap,
            sources_used=sources_used,
            limitations=limitations,
        )

    def get_source_status(self) -> SourceStatusResponse:
        """Return sanitized provider statuses without secrets or internal topology."""
        sources = build_source_status_items(
            settings=self._settings,
            cams_health=self._cams_health,
            cpcb_adapter=self._cpcb_adapter,
            openaq_adapter=self._openaq_adapter,
            weather_adapter=self._weather_adapter,
            firms_adapter=self._firms_adapter,
            geocoder_adapter=self._geocoder_adapter,
        )
        return SourceStatusResponse(sources=sources)
