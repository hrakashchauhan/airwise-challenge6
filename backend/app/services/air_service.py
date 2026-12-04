"""Air-quality retrieval orchestration with strict source separation and zero production demo fallback."""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone

from app.adapters.base import AdapterHealth, BoundedTTLCache, coarse_cache_key, evaluate_freshness, haversine_km
from app.adapters.data_gov_cpcb import CpcbOgdAdapter, CpcbStationRecord
from app.adapters.imd_weather import ImdWeatherAdapter
from app.adapters.nasa_firms import NasaFirmsAdapter
from app.adapters.open_meteo_cams import OpenMeteoCamsAdapter, ParsedCamsDataset, UpstreamAdapterError
from app.adapters.open_meteo_weather import OpenMeteoWeatherAdapter
from app.adapters.openaq_v3 import OpenAQLocationRecord, OpenAQv3Adapter
from app.adapters.places_geocoder import PlacesGeocoderAdapter
from app.adapters.provider_registry import build_source_status_items
from app.config import Settings
from app.data.city_presets import resolve_coarse_display_name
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
    SourceMetadata,
    SourceStatusResponse,
    WeatherContextSnapshot,
)
from app.services.india_aqi import PollutantAggregateInput, calculate_cpcb_aqi


def cpcb_record_to_map_station(rec: CpcbStationRecord) -> MapStationItem:
    if rec.latitude is None or rec.longitude is None:
        raise ValueError("CPCB station without verified coordinates cannot be mapped.")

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
                    valid_time=reading.observed_at,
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
        latitude=rec.latitude,
        longitude=rec.longitude,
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
        reading_freshness = evaluate_freshness(
            reading.observed_at,
            fresh_max_minutes=120,
            stale_max_minutes=720,
        )
        quality_notes = {
            "delayed": "reading_delayed",
            "stale": "reading_stale",
            "unknown": "reading_time_unknown",
            "future": "reading_timestamp_in_future",
        }
        notes = [quality_notes[reading_freshness]] if reading_freshness in quality_notes else []
        if not rec.is_monitor:
            notes.append("low_cost_sensor")
        pollutants.append(
            PollutantValue(
                pollutant=reading.parameter,  # type: ignore[arg-type]
                value=reading.value,
                unit=reading.unit,
                averaging_period=reading.averaging_period,
                valid_time=reading.observed_at,
                quality_note="; ".join(notes) or None,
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
        imd_adapter: ImdWeatherAdapter | None = None,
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
        self._imd_adapter = imd_adapter or ImdWeatherAdapter(
            enabled=settings.airwise_enable_imd_weather,
            api_key=settings.resolved_imd_api_key(),
            email=settings.resolved_imd_api_email(),
            password=settings.resolved_imd_api_password(),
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
        # A configured adapter is not a verified live provider until this
        # process has completed a successful request.
        initial_status = "disabled" if not cams_enabled else "loading"
        initial_note = (
            "Configured; awaiting first verified Open-Meteo CAMS Global forecast request."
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

    @staticmethod
    def _coarse_provider_coordinates(latitude: float, longitude: float) -> tuple[float, float]:
        """Limit external point lookups to a coarse area (~1 km), retaining the original point locally."""
        return round(latitude, 2), round(longitude, 2)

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

        async def load_dataset() -> tuple[ParsedCamsDataset | None, bool, str | None]:
            try:
                provider_latitude, provider_longitude = self._coarse_provider_coordinates(latitude, longitude)
                dataset = await self._cams_adapter.fetch_dataset(
                    provider_latitude,
                    provider_longitude,
                    request_id=request_id,
                )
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

        return await self._cache.run_coalesced(key, load_dataset)

    async def _get_cams_summary(
        self,
        latitude: float,
        longitude: float,
        *,
        request_id: str | None = None,
    ) -> AirSummary:
        """Return only the CAMS summary path (or an explicit source error)."""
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

    async def _load_cpcb_ground_stations(
        self,
        latitude: float,
        longitude: float,
        *,
        radius_km: float,
    ) -> tuple[list[MapStationItem], str | None, list[str]]:
        """Fetch a bounded CPCB candidate set without masking provider errors."""
        try:
            cpcb_hits, stale = await self._cpcb_adapter.find_nearest_stations(
                latitude=latitude,
                longitude=longitude,
                max_km=radius_km,
                limit=5,
            )
            candidates = [cpcb_record_to_map_station(station) for station, _distance in cpcb_hits]
            stations = [station for station in candidates if any(p.value is not None for p in station.pollutants)]
            limitations = (
                ["Some nearby CPCB station records contained no supported pollutant concentration."]
                if len(stations) < len(candidates)
                else []
            )
            if self._cpcb_adapter.last_fetch_was_truncated:
                limitations.append(
                    "CPCB query reached its bounded raw-record window; stations outside that window may be omitted."
                )
            return stations, "cpcb_ogd" + (" (stale)" if stale else ""), limitations
        except (APIError, UpstreamAdapterError) as exc:
            return [], None, [f"CPCB data.gov.in unavailable: {getattr(exc, 'message', str(exc))}"]

    async def _load_openaq_ground_stations(
        self,
        latitude: float,
        longitude: float,
        *,
        radius_km: float,
    ) -> tuple[list[MapStationItem], str | None, list[str]]:
        """Fetch actual latest OpenAQ readings for only the closest few monitors."""
        try:
            provider_latitude, provider_longitude = self._coarse_provider_coordinates(latitude, longitude)
            openaq_hits, stale = await self._openaq_adapter.fetch_locations_near(
                latitude=provider_latitude,
                longitude=provider_longitude,
                radius_m=min(int(radius_km * 1000), 25000),
                # A wider bounded candidate page lets the service prefer
                # recently reporting monitors over old nearby metadata rows.
                limit=50,
            )
            freshness_rank = {"fresh": 0, "delayed": 1, "unknown": 2, "stale": 3}
            nearest_locations = sorted(
                openaq_hits,
                key=lambda location: (
                    freshness_rank.get(location.freshness, 2),
                    haversine_km(latitude, longitude, location.latitude, location.longitude),
                ),
            )[:3]
            limitations: list[str] = []
            if len(openaq_hits) > len(nearest_locations):
                limitations.append(
                    f"Showing latest OpenAQ values for the nearest {len(nearest_locations)} of {len(openaq_hits)} nearby locations."
                )
            if getattr(self._openaq_adapter, "last_near_fetch_truncated", False):
                limitations.append(
                    "OpenAQ nearby-location results reached the configured page cap; station coverage may be incomplete."
                )

            details = await asyncio.gather(
                *(self._openaq_adapter.fetch_location_detail(location.openaq_location_id) for location in nearest_locations),
                return_exceptions=True,
            )
            stations: list[MapStationItem] = []
            for location, detail in zip(nearest_locations, details, strict=True):
                if isinstance(detail, BaseException):
                    limitations.append(
                        f"OpenAQ latest values unavailable for {location.station_name}: {getattr(detail, 'message', str(detail))}"
                    )
                    continue
                station = openaq_record_to_map_station(detail)
                current_pollutants = [
                    pollutant
                    for pollutant in station.pollutants
                    if evaluate_freshness(
                        pollutant.valid_time,
                        fresh_max_minutes=120,
                        stale_max_minutes=720,
                    )
                    in {"fresh", "delayed"}
                ]
                historical_count = len(station.pollutants) - len(current_pollutants)
                if historical_count:
                    limitations.append(
                        f"OpenAQ returned {historical_count} stale or untimed pollutant reading(s) for {station.name}; "
                        "they were omitted from current observations."
                    )
                station = station.model_copy(update={"pollutants": current_pollutants})
                if not any(p.value is not None for p in station.pollutants):
                    limitations.append(
                        f"OpenAQ returned station metadata for {station.name}, but no supported latest concentration."
                    )
                    continue
                stations.append(station)
            return stations, "openaq_v3" + (" (stale)" if stale else ""), limitations
        except (APIError, UpstreamAdapterError) as exc:
            return [], None, [f"OpenAQ v3 unavailable: {getattr(exc, 'message', str(exc))}"]

    async def _nearby_ground_stations(
        self,
        latitude: float,
        longitude: float,
        *,
        radius_km: float = 50.0,
        prefer_first_verified: bool = False,
    ) -> tuple[list[MapStationItem], list[str], list[str]]:
        """Load bounded, source-labelled ground readings near a requested point.

        A sluggish CPCB call must not hold a verified OpenAQ observation hostage.
        For the daily summary we return the first actual source response; for
        the richer Explore payload we allow both configured providers a short,
        shared deadline and give the second provider a short grace period once
        usable readings are already available.
        """
        tasks: dict[asyncio.Task[tuple[list[MapStationItem], str | None, list[str]]], str] = {}
        limitations: list[str] = []
        if self._openaq_adapter.is_configured():
            task = asyncio.create_task(self._load_openaq_ground_stations(latitude, longitude, radius_km=radius_km))
            tasks[task] = "OpenAQ v3"
        else:
            limitations.append("OpenAQ v3 feed unconfigured or disabled.")
        if self._cpcb_adapter.is_configured():
            task = asyncio.create_task(self._load_cpcb_ground_stations(latitude, longitude, radius_km=radius_km))
            tasks[task] = "CPCB data.gov.in"
        else:
            limitations.append("Official CPCB data.gov.in feed unconfigured; no official Indian NAQI station feed queried.")

        stations: list[MapStationItem] = []
        sources_used: list[str] = []
        if not tasks:
            return stations, sources_used, limitations

        async def collect(done: set[asyncio.Task[tuple[list[MapStationItem], str | None, list[str]]]]) -> None:
            for task in done:
                label = tasks[task]
                try:
                    provider_stations, source_used, provider_limitations = task.result()
                except Exception:  # Defensive boundary for a provider task.
                    limitations.append(f"{label} lookup failed unexpectedly.")
                    continue
                stations.extend(provider_stations)
                limitations.extend(provider_limitations)
                if source_used:
                    sources_used.append(source_used)

        timeout_seconds = min(max(2.0, self._settings.upstream_timeout_seconds + 1.0), 12.0)
        loop = asyncio.get_running_loop()
        hard_deadline = loop.time() + timeout_seconds
        deadline = hard_deadline
        pending = set(tasks)
        while pending:
            done, pending = await asyncio.wait(
                pending,
                timeout=max(0, deadline - loop.time()),
                return_when=asyncio.FIRST_COMPLETED,
            )
            if not done:
                for task in pending:
                    label = tasks[task]
                    if deadline < hard_deadline:
                        limitations.append(f"{label} lookup did not finish before verified station results were returned.")
                    else:
                        message = f"{label} lookup did not finish within the bounded wait."
                        limitations.append(message)
                        adapter = self._cpcb_adapter if label == "CPCB data.gov.in" else self._openaq_adapter
                        adapter.mark_request_timeout(message)
                break
            await collect(done)
            if stations and pending:
                if prefer_first_verified:
                    limitations.extend(f"{tasks[task]} lookup was not needed after a verified source responded." for task in pending)
                    break
                deadline = min(deadline, loop.time() + 2.0)

        for task in pending:
            task.cancel()
        if pending:
            await asyncio.gather(*pending, return_exceptions=True)

        freshness_rank = {"fresh": 0, "delayed": 1, "unknown": 2, "stale": 3}
        stations.sort(
            key=lambda station: (
                freshness_rank.get(station.freshness, 2),
                haversine_km(latitude, longitude, station.latitude, station.longitude),
            )
        )
        return stations, sources_used, limitations

    async def _ground_observation_summary(
        self,
        latitude: float,
        longitude: float,
        *,
        forecast_error: APIError | None = None,
        forecast_summary: AirSummary | None = None,
    ) -> AirSummary | None:
        """Build a truthful station summary, preferring fresh data over model context."""
        stations, _sources_used, limitations = await self._nearby_ground_stations(
            latitude,
            longitude,
            prefer_first_verified=True,
        )
        if not stations:
            return None

        if forecast_summary is not None:
            station = next(
                (
                    candidate
                    for candidate in stations
                    if candidate.freshness == "fresh"
                    and candidate.observed_at is not None
                    and all(
                        pollutant.quality_note != "suspect"
                        for pollutant in candidate.pollutants
                        if pollutant.value is not None
                    )
                ),
                None,
            )
            if station is None:
                return None
        else:
            station = stations[0]

        distance_km = haversine_km(latitude, longitude, station.latitude, station.longitude)
        quality_status = "stale" if station.freshness in {"delayed", "stale"} else "valid"
        if station.observed_at is None or station.freshness == "unknown":
            quality_status = "partial"
        if any(p.quality_note == "suspect" for p in station.pollutants):
            quality_status = "suspect"

        source_limitations: list[str] = []
        if forecast_error is not None:
            source_limitations.append(f"Modelled forecast unavailable: {forecast_error.message}")
        if forecast_summary is not None:
            forecast_pollutants = {p.pollutant: p for p in forecast_summary.pollutants}
            for observed in station.pollutants:
                forecast = forecast_pollutants.get(observed.pollutant)
                if observed.value is None or forecast is None or forecast.value is None or observed.value == forecast.value:
                    continue
                observed_period = observed.averaging_period or "unspecified averaging period"
                forecast_period = forecast.averaging_period or "unspecified averaging period"
                observed_unit = observed.unit or "unit unspecified"
                forecast_unit = forecast.unit or "unit unspecified"
                source_limitations.append(
                    f"Source conflict for {observed.pollutant.upper()}: fresh station observation reports "
                    f"{observed.value:g} {observed_unit} ({observed_period}; observed "
                    f"{station.observed_at.isoformat()}), while {forecast_summary.source.model_name or forecast_summary.source.source_name} "
                    f"model forecast reports {forecast.value:g} {forecast_unit} ({forecast_period}; valid "
                    f"{forecast.valid_time.isoformat() if forecast.valid_time else 'time unspecified'}). "
                    "These different data types and averaging periods are not directly comparable; current-conditions "
                    "guidance prioritizes the station observation, and the forecast must not be used to declare conditions safe."
                )

        return AirSummary(
            location=LocationInfo(
                latitude=round(latitude, 4),
                longitude=round(longitude, 4),
                display_name=resolve_coarse_display_name(latitude, longitude),
            ),
            record_type="observation",
            source=SourceMetadata(
                provider=station.provider,
                source_name=f"{station.name} — {station.agency}",
                data_kind="station_observation",
                source_url=station.source_url,
                licence_note="Nearest reported ground-station concentration; not an area-wide model forecast or a substituted CPCB AQI.",
            ),
            retrieved_at=datetime.now(timezone.utc),
            valid_time=station.observed_at,
            pollutants=station.pollutants,
            quality_status=quality_status,
            limitations=[
                *source_limitations,
                f"Nearest verified station is {round(distance_km, 1)} km from the requested coordinates; readings are station-specific.",
                *(
                    ["The station did not report an observation timestamp; freshness cannot be verified."]
                    if station.observed_at is None or station.freshness == "unknown"
                    else []
                ),
                *(
                    [
                        "Station reading is delayed or stale; its original timestamp is preserved and no newer value was substituted."
                    ]
                    if station.freshness in {"delayed", "stale"}
                    else []
                ),
                *limitations,
            ],
        )

    async def get_air_summary(
        self,
        latitude: float,
        longitude: float,
        *,
        request_id: str | None = None,
    ) -> AirSummary:
        """Prefer a fresh station snapshot for current conditions; otherwise use CAMS.

        When both are available, the station remains the primary current
        observation and the model stays separately identified in limitations.
        A production source failure never becomes a fixture; station distance,
        freshness, quality, and averaging-period limits remain explicit.
        """
        try:
            forecast_summary = await self._get_cams_summary(latitude, longitude, request_id=request_id)
        except APIError as forecast_error:
            ground_summary = await self._ground_observation_summary(
                latitude,
                longitude,
                forecast_error=forecast_error,
            )
            if ground_summary is not None:
                return ground_summary
            raise

        if forecast_summary.record_type == "demo":
            return forecast_summary

        if self._openaq_adapter.is_configured() or self._cpcb_adapter.is_configured():
            ground_summary = await self._ground_observation_summary(
                latitude,
                longitude,
                forecast_summary=forecast_summary,
            )
            if ground_summary is not None:
                return ground_summary
        return forecast_summary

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
                    "quality_status": "stale",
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
        stations, sources_used, limitations = await self._nearby_ground_stations(
            latitude,
            longitude,
            radius_km=radius_km,
        )
        display_name: str | None = None
        try:
            place = await self._geocoder_adapter.reverse_geocode(latitude=latitude, longitude=longitude)
            display_name = place.short_name
        except (APIError, UpstreamAdapterError) as exc:
            limitations.append(f"Location label unavailable: {getattr(exc, 'message', str(exc))}")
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
            # Keep this field semantically model-only. `get_air_summary` can
            # legitimately return a station observation when CAMS is down.
            model_ctx = await self._get_cams_summary(latitude, longitude, request_id=request_id)
            sources_used.append(model_ctx.source.provider)
        except APIError as exc:
            limitations.append(f"Modelled forecast unavailable: {exc.message}")

        weather_snap: WeatherContextSnapshot | None = None
        if self._weather_adapter.is_configured():
            try:
                provider_latitude, provider_longitude = self._coarse_provider_coordinates(latitude, longitude)
                w_data, _ = await self._weather_adapter.fetch_weather(
                    latitude=provider_latitude,
                    longitude=provider_longitude,
                    forecast_days=1,
                )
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
            location=LocationInfo(latitude=latitude, longitude=longitude, display_name=display_name),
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
            imd_adapter=self._imd_adapter,
            firms_adapter=self._firms_adapter,
            geocoder_adapter=self._geocoder_adapter,
        )
        return SourceStatusResponse(sources=sources)
