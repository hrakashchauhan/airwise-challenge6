"""OpenAQ v3 separate global ground-observation adapter."""
from __future__ import annotations

import asyncio
import logging
import math
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Literal

import httpx

from app.adapters.base import (
    AdapterHealth,
    BoundedTTLCache,
    GlobalRateBudget,
    ProviderCircuitBreaker,
    ProviderOutcome,
    classify_provider_failure,
    evaluate_freshness,
)
from app.errors import APIError
from app.adapters.open_meteo_cams import UpstreamAdapterError
from app.logging_utils import emit_event

logger = logging.getLogger("airwise.adapters.openaq_v3")
OPENAQ_V3_BASE = "https://api.openaq.org/v3"
_MAX_RESPONSE_BYTES = 2 * 1024 * 1024

_PARAM_NORMALIZE: dict[str, str] = {
    "pm25": "pm2_5",
    "pm2.5": "pm2_5",
    "pm10": "pm10",
    "no2": "no2",
    "o3": "o3",
    "so2": "so2",
    "co": "co",
    "nh3": "nh3",
}


def _parse_utc(value: Any) -> datetime | None:
    if not value:
        return None
    if isinstance(value, dict):
        value = value.get("utc") or value.get("local")
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)
    except ValueError:
        return None


@dataclass(frozen=True)
class OpenAQSensorReading:
    sensor_id: int
    parameter: str
    value: float | None
    unit: str
    averaging_period: str
    observed_at: datetime | None


@dataclass(frozen=True)
class OpenAQLocationRecord:
    station_id: str
    openaq_location_id: int
    station_name: str
    locality: str | None
    country: str | None
    latitude: float
    longitude: float
    provider_name: str
    owner_name: str | None
    is_monitor: bool
    is_mobile: bool
    source_kind: str
    source_url: str
    observed_at: datetime | None
    freshness: str
    sensors: dict[str, OpenAQSensorReading] = field(default_factory=dict)


@dataclass(frozen=True)
class OpenAQSeriesPoint:
    observed_at: datetime
    value: float
    unit: str
    parameter: str
    averaging_period: str
    sensor_id: int


class OpenAQv3Adapter:
    """Client for OpenAQ API v3 preserving station, sensor, unit, and upstream attribution."""

    provider_name = "openaq_v3"

    def __init__(
        self,
        *,
        enabled: bool,
        api_key: str | None,
        timeout_seconds: float = 10.0,
        max_retries: int = 1,
        retry_base_delay_seconds: float = 0.25,
        fresh_ttl_seconds: int = 600,
        stale_ttl_seconds: int = 7200,
        http_transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._enabled = enabled
        self._api_key = (api_key or "").strip() or None
        self._timeout_seconds = timeout_seconds
        self._max_retries = max_retries
        self._retry_base_delay_seconds = retry_base_delay_seconds
        self._http_transport = http_transport
        self._cache: BoundedTTLCache[Any] = BoundedTTLCache(
            max_entries=256,
            fresh_ttl_seconds=fresh_ttl_seconds,
            stale_ttl_seconds=stale_ttl_seconds,
        )
        self._breaker = ProviderCircuitBreaker(failure_threshold=3, cooldown_seconds=60.0)
        # OpenAQ public API key tier defaults around 60 requests / minute.
        self._budget = GlobalRateBudget(max_calls=55, window_seconds=60.0)
        self._last_success_at: datetime | None = None
        self._last_bbox_fetch_truncated = False
        self._last_near_fetch_truncated = False
        self._result_status: Literal["loading", "available", "stale", "unavailable"] = "loading"
        self._outcome: ProviderOutcome = "pending" if self.is_configured() else "disabled"
        self._authentication_rejected = False
        self._last_note: str = self._initial_note()

    @property
    def last_bbox_fetch_truncated(self) -> bool:
        """Whether the last bbox query reached its bounded result window."""
        return self._last_bbox_fetch_truncated

    @property
    def last_near_fetch_truncated(self) -> bool:
        """Whether the last nearby query reached its bounded result window."""
        return self._last_near_fetch_truncated

    @staticmethod
    def _has_more_results(payload: dict[str, Any], returned_count: int, requested_limit: int) -> bool:
        meta = payload.get("meta")
        found = meta.get("found") if isinstance(meta, dict) else None
        try:
            found_count = int(found) if found is not None else None
        except (TypeError, ValueError):
            found_count = None
        if found_count is not None:
            return found_count > returned_count
        # If an upstream response omits its total, a full page cannot prove that
        # the geographic result set is complete.
        return returned_count >= requested_limit

    def _initial_note(self) -> str:
        if not self._enabled:
            return "OpenAQ v3 adapter disabled by configuration."
        if not self._api_key:
            return "OPENAQ_API_KEY not configured."
        return "Configured; awaiting verified OpenAQ v3 request."

    def is_configured(self) -> bool:
        return self._enabled and bool(self._api_key)

    def health(self) -> AdapterHealth:
        if not self._enabled or not self._api_key:
            return AdapterHealth(
                provider=self.provider_name,
                status="disabled",
                last_success_at=self._last_success_at,
                note=self._last_note,
                outcome="disabled",
                authentication_rejected=self._authentication_rejected,
            )
        if self._breaker.is_open() and self._result_status != "stale":
            return AdapterHealth(
                provider=self.provider_name,
                status="unavailable",
                last_success_at=self._last_success_at,
                note=self._last_note,
                outcome=self._outcome,
                authentication_rejected=self._authentication_rejected,
            )
        return AdapterHealth(
            provider=self.provider_name,
            status=self._result_status,
            last_success_at=self._last_success_at,
            note=self._last_note,
            outcome=self._outcome,
            authentication_rejected=self._authentication_rejected,
        )

    def _record_failure(
        self,
        code: str,
        *,
        is_timeout: bool = False,
        status_code: int | None = None,
    ) -> None:
        self._result_status = "unavailable"
        self._outcome = classify_provider_failure(code, is_timeout=is_timeout, status_code=status_code)
        self._authentication_rejected = code == "UPSTREAM_AUTH_ERROR"

    def mark_request_timeout(self, note: str) -> None:
        """Record a caller's shared deadline expiring while an OpenAQ query is pending."""
        self._breaker.record_failure()
        self._record_failure("UPSTREAM_TIMEOUT", is_timeout=True)
        self._last_note = note

    async def _request_json(self, path: str, *, params: dict[str, Any] | None = None) -> dict[str, Any]:
        # Concurrent dashboard/map requests often ask for the same coarse
        # viewport or location. Share one HTTP read so they do not multiply
        # provider quota use during a cache miss.
        params_key = tuple(sorted((str(key), str(value)) for key, value in (params or {}).items()))
        request_key = f"inflight:openaq:{path}:{params_key!r}"
        return await self._cache.run_coalesced(
            request_key,
            lambda: self._request_json_uncached(path, params=params),
        )

    async def _request_json_uncached(self, path: str, *, params: dict[str, Any] | None = None) -> dict[str, Any]:
        if not self.is_configured():
            self._outcome = "disabled"
            raise UpstreamAdapterError("OPENAQ_NOT_CONFIGURED", self._initial_note())
        if self._breaker.is_open():
            raise UpstreamAdapterError("UPSTREAM_CIRCUIT_OPEN", "OpenAQ v3 circuit breaker open.")
        try:
            await self._budget.acquire_or_raise(self.provider_name)
        except APIError as exc:
            self._record_failure(exc.code)
            self._last_note = exc.message
            raise
        assert self._api_key

        url = f"{OPENAQ_V3_BASE}{path}"
        headers = {"X-API-Key": self._api_key, "Accept": "application/json"}
        client_kwargs: dict[str, Any] = {"timeout": httpx.Timeout(self._timeout_seconds)}
        if self._http_transport is not None:
            client_kwargs["transport"] = self._http_transport

        async with httpx.AsyncClient(**client_kwargs) as client:
            for attempt in range(self._max_retries + 1):
                try:
                    response = await client.get(url, headers=headers, params=params)
                except httpx.TimeoutException as exc:
                    if attempt < self._max_retries:
                        await asyncio.sleep(self._retry_base_delay_seconds * (2**attempt))
                        continue
                    self._breaker.record_failure()
                    self._record_failure("UPSTREAM_TIMEOUT", is_timeout=True)
                    self._last_note = "OpenAQ v3 request timed out."
                    raise UpstreamAdapterError("UPSTREAM_TIMEOUT", self._last_note, is_timeout=True) from exc
                except httpx.HTTPError as exc:
                    self._breaker.record_failure()
                    self._record_failure("UPSTREAM_NETWORK_ERROR")
                    self._last_note = "OpenAQ v3 network request failed."
                    raise UpstreamAdapterError("UPSTREAM_ERROR", self._last_note) from exc

                content_length = response.headers.get("Content-Length")
                if content_length and content_length.isdigit() and int(content_length) > _MAX_RESPONSE_BYTES:
                    self._breaker.record_failure()
                    self._record_failure("UPSTREAM_RESPONSE_TOO_LARGE")
                    self._last_note = "OpenAQ v3 response exceeded the configured size limit."
                    raise UpstreamAdapterError("UPSTREAM_RESPONSE_TOO_LARGE", self._last_note)
                if len(response.content) > _MAX_RESPONSE_BYTES:
                    self._breaker.record_failure()
                    self._record_failure("UPSTREAM_RESPONSE_TOO_LARGE")
                    self._last_note = "OpenAQ v3 response exceeded the configured size limit."
                    raise UpstreamAdapterError("UPSTREAM_RESPONSE_TOO_LARGE", self._last_note)

                if response.status_code in (401, 403):
                    self._breaker.record_failure()
                    self._record_failure("UPSTREAM_AUTH_ERROR", status_code=response.status_code)
                    self._last_note = "OpenAQ v3 rejected API key."
                    raise UpstreamAdapterError("UPSTREAM_AUTH_ERROR", self._last_note)
                if response.status_code == 404:
                    self._record_failure("UPSTREAM_NOT_FOUND", status_code=404)
                    self._last_note = f"OpenAQ v3 resource not found: {path}"
                    raise UpstreamAdapterError("UPSTREAM_NOT_FOUND", f"OpenAQ v3 resource not found: {path}")
                if response.status_code == 429 or response.status_code >= 500:
                    if attempt < self._max_retries:
                        retry_after = response.headers.get("Retry-After")
                        delay = self._retry_base_delay_seconds * (2**attempt)
                        if retry_after and retry_after.isdigit():
                            delay = min(float(retry_after), 2.0)
                        await asyncio.sleep(delay)
                        continue
                    self._breaker.record_failure()
                    self._record_failure("UPSTREAM_HTTP_ERROR", status_code=response.status_code)
                    self._last_note = f"OpenAQ v3 returned HTTP {response.status_code}."
                    raise UpstreamAdapterError("UPSTREAM_HTTP_ERROR", self._last_note)
                if response.status_code >= 400:
                    self._breaker.record_failure()
                    self._record_failure("UPSTREAM_BAD_RESPONSE", status_code=response.status_code)
                    self._last_note = f"OpenAQ v3 rejected query with HTTP {response.status_code}."
                    raise UpstreamAdapterError("UPSTREAM_BAD_RESPONSE", self._last_note)

                self._authentication_rejected = False
                try:
                    payload = response.json()
                except ValueError as exc:
                    self._breaker.record_failure()
                    self._record_failure("UPSTREAM_INVALID_JSON")
                    raise UpstreamAdapterError("UPSTREAM_INVALID_JSON", "OpenAQ v3 returned invalid JSON.") from exc

                if not isinstance(payload, dict) or not isinstance(payload.get("results"), list):
                    self._breaker.record_failure()
                    self._record_failure("UPSTREAM_INVALID_SCHEMA")
                    raise UpstreamAdapterError("UPSTREAM_INVALID_SCHEMA", "OpenAQ v3 payload missing 'results' list.")

                self._breaker.record_success()
                self._last_success_at = datetime.now(timezone.utc)
                self._result_status = "available"
                self._outcome = "data" if payload["results"] else "empty"
                self._authentication_rejected = False
                self._last_note = f"OpenAQ v3 returned {len(payload['results'])} result records."
                return payload

        self._result_status = "unavailable"
        self._outcome = "provider_error"
        raise UpstreamAdapterError("UPSTREAM_ERROR", "OpenAQ v3 request failed.")

    async def fetch_locations_in_bbox(
        self,
        *,
        bbox: tuple[float, float, float, float],
        limit: int = 100,
    ) -> tuple[list[OpenAQLocationRecord], bool]:
        min_lon, min_lat, max_lon, max_lat = bbox
        cache_key = f"openaq:bbox:{round(min_lon,2)}:{round(min_lat,2)}:{round(max_lon,2)}:{round(max_lat,2)}:{limit}"
        fresh = await self._cache.get(cache_key, allow_stale=False)
        if fresh is not None:
            cached_rows, was_truncated = fresh.value
            self._last_bbox_fetch_truncated = bool(was_truncated)
            return cached_rows, False
        try:
            requested_limit = min(max(1, limit), 200)
            payload = await self._request_json(
                "/locations",
                params={
                    "bbox": f"{min_lon},{min_lat},{max_lon},{max_lat}",
                    "limit": requested_limit,
                },
            )
            result_rows = payload["results"]
            records = [r for r in (self._parse_location(item) for item in result_rows) if r is not None]
            self._last_bbox_fetch_truncated = self._has_more_results(payload, len(result_rows), requested_limit)
            await self._cache.set(cache_key, (records, self._last_bbox_fetch_truncated))
            self._last_note = (
                f"Fetched {len(records)} OpenAQ v3 locations inside bbox."
                + (" Bounded result window reached; geographic coverage may be incomplete." if self._last_bbox_fetch_truncated else "")
            )
            return records, False
        except UpstreamAdapterError:
            stale = await self._cache.get(cache_key, allow_stale=True)
            if stale is not None:
                cached_rows, was_truncated = stale.value
                self._last_bbox_fetch_truncated = bool(was_truncated)
                self._result_status = "stale"
                self._outcome = "stale_cache"
                return cached_rows, True
            raise

    async def fetch_locations_near(
        self,
        *,
        latitude: float,
        longitude: float,
        radius_m: int = 25000,
        limit: int = 15,
    ) -> tuple[list[OpenAQLocationRecord], bool]:
        cache_key = f"openaq:near:{round(latitude,2)}:{round(longitude,2)}:{radius_m}:{limit}"
        fresh = await self._cache.get(cache_key, allow_stale=False)
        if fresh is not None:
            cached_rows, was_truncated = fresh.value
            self._last_near_fetch_truncated = bool(was_truncated)
            return cached_rows, False
        try:
            requested_limit = min(max(1, limit), 100)
            payload = await self._request_json(
                "/locations",
                params={
                    # OpenAQ point queries use latitude,longitude. Bboxes remain
                    # minLon,minLat,maxLon,maxLat per the API's WGS84 convention.
                    "coordinates": f"{round(latitude, 4)},{round(longitude, 4)}",
                    "radius": min(max(1000, radius_m), 25000),
                    "limit": requested_limit,
                    "order_by": "id",
                    "sort_order": "desc",
                },
            )
            result_rows = payload["results"]
            records = [r for r in (self._parse_location(item) for item in result_rows) if r is not None]
            self._last_near_fetch_truncated = self._has_more_results(payload, len(result_rows), requested_limit)
            await self._cache.set(cache_key, (records, self._last_near_fetch_truncated))
            self._last_note = (
                f"Fetched {len(records)} nearby OpenAQ v3 stations."
                + (" Bounded result window reached; geographic coverage may be incomplete." if self._last_near_fetch_truncated else "")
            )
            return records, False
        except UpstreamAdapterError:
            stale = await self._cache.get(cache_key, allow_stale=True)
            if stale is not None:
                cached_rows, was_truncated = stale.value
                self._last_near_fetch_truncated = bool(was_truncated)
                self._result_status = "stale"
                self._outcome = "stale_cache"
                return cached_rows, True
            raise

    async def fetch_location_detail(self, location_id: int) -> OpenAQLocationRecord:
        cache_key = f"openaq:loc:{location_id}"
        fresh = await self._cache.get(cache_key, allow_stale=False)
        if fresh is not None:
            return fresh.value

        loc_payload = await self._request_json(f"/locations/{location_id}")
        results = loc_payload.get("results") or []
        if not results:
            self._record_failure("UPSTREAM_NOT_FOUND")
            raise UpstreamAdapterError("UPSTREAM_NOT_FOUND", f"OpenAQ location {location_id} not found.")
        base_loc = self._parse_location(results[0])
        if base_loc is None:
            self._record_failure("UPSTREAM_INVALID_SCHEMA")
            raise UpstreamAdapterError("UPSTREAM_INVALID_SCHEMA", f"OpenAQ location {location_id} missing valid coordinates.")

        try:
            return await self.enrich_location_with_latest(base_loc)
        except UpstreamAdapterError:
            # Location metadata remains useful, but an upstream failure must
            # never be turned into a pollutant measurement.
            return base_loc

    async def enrich_location_with_latest(self, location: OpenAQLocationRecord) -> OpenAQLocationRecord:
        """Fetch a location's latest readings without re-fetching its metadata."""
        cache_key = f"openaq:latest:{location.openaq_location_id}"
        fresh = await self._cache.get(cache_key, allow_stale=False)
        if fresh is not None:
            return fresh.value

        try:
            latest_payload = await self._request_json(f"/locations/{location.openaq_location_id}/latest")
        except UpstreamAdapterError:
            stale = await self._cache.get(cache_key, allow_stale=True)
            if stale is not None:
                self._result_status = "stale"
                self._outcome = "stale_cache"
                return stale.value
            raise

        sensors_by_id = {sensor.sensor_id: sensor for sensor in location.sensors.values()}
        updated_sensors = dict(location.sensors)
        latest_obs: datetime | None = None
        usable_reading_count = 0

        for item in latest_payload["results"]:
            if not isinstance(item, dict):
                continue
            sid = item.get("sensorsId")
            val = item.get("value")
            obs = _parse_utc(item.get("datetime"))
            if (
                not isinstance(sid, int)
                or sid not in sensors_by_id
                or obs is None
                or not isinstance(val, (int, float))
                or not math.isfinite(float(val))
                or float(val) < 0
            ):
                continue
            existing = sensors_by_id[sid]
            updated_sensors[existing.parameter] = OpenAQSensorReading(
                sensor_id=sid,
                parameter=existing.parameter,
                value=round(float(val), 2),
                unit=existing.unit,
                averaging_period="latest_reported",
                observed_at=obs,
            )
            usable_reading_count += 1
            if latest_obs is None or obs > latest_obs:
                latest_obs = obs

        observed_at = latest_obs or location.observed_at
        enriched = OpenAQLocationRecord(
            station_id=location.station_id,
            openaq_location_id=location.openaq_location_id,
            station_name=location.station_name,
            locality=location.locality,
            country=location.country,
            latitude=location.latitude,
            longitude=location.longitude,
            provider_name=location.provider_name,
            owner_name=location.owner_name,
            is_monitor=location.is_monitor,
            is_mobile=location.is_mobile,
            source_kind=location.source_kind,
            source_url=location.source_url,
            observed_at=observed_at,
            freshness=evaluate_freshness(observed_at, fresh_max_minutes=120, stale_max_minutes=720),
            sensors=updated_sensors,
        )
        self._outcome = "data" if usable_reading_count else "empty"
        self._last_note = (
            f"OpenAQ v3 returned {usable_reading_count} supported latest sensor readings."
            if usable_reading_count
            else "OpenAQ v3 returned no supported latest sensor readings for this location."
        )
        await self._cache.set(cache_key, enriched)
        await self._cache.set(f"openaq:loc:{location.openaq_location_id}", enriched)
        return enriched

    async def fetch_sensor_observations(
        self,
        sensor_id: int,
        *,
        parameter: str,
        unit: str = "µg/m³",
        mode: Literal["hours", "measurements"] = "hours",
        limit: int = 72,
    ) -> list[OpenAQSeriesPoint]:
        endpoint = f"/sensors/{sensor_id}/hours" if mode == "hours" else f"/sensors/{sensor_id}/measurements"
        payload = await self._request_json(endpoint, params={"limit": min(max(1, limit), 200)})
        points: list[OpenAQSeriesPoint] = []
        for item in payload.get("results", []):
            if not isinstance(item, dict):
                continue
            val = item.get("value")
            if not isinstance(val, (int, float)) or not math.isfinite(float(val)) or float(val) < 0:
                continue
            period = item.get("period") or {}
            obs = _parse_utc(period.get("datetimeTo") or period.get("datetimeFrom") or item.get("datetime"))
            if obs is None:
                continue
            param_obj = item.get("parameter") or {}
            p_name = _PARAM_NORMALIZE.get(str(param_obj.get("name", parameter)).lower(), parameter)
            p_unit = str(param_obj.get("units") or unit)
            avg_label = "1h" if mode == "hours" else "raw_sample"
            points.append(
                OpenAQSeriesPoint(
                    observed_at=obs,
                    value=round(float(val), 2),
                    unit=p_unit,
                    parameter=p_name,
                    averaging_period=avg_label,
                    sensor_id=sensor_id,
                )
            )
        points.sort(key=lambda pt: pt.observed_at)
        emit_event(logger, logging.INFO, "source_fetch_succeeded", dependency=self.provider_name, status_code=200)
        return points

    @staticmethod
    def _parse_location(item: Any) -> OpenAQLocationRecord | None:
        if not isinstance(item, dict):
            return None
        loc_id = item.get("id")
        coords = item.get("coordinates") or {}
        lat = coords.get("latitude")
        lon = coords.get("longitude")
        if not isinstance(loc_id, int) or not isinstance(lat, (int, float)) or not isinstance(lon, (int, float)):
            return None
        if not (-90.0 <= float(lat) <= 90.0 and -180.0 <= float(lon) <= 180.0):
            return None

        provider_obj = item.get("provider") or {}
        owner_obj = item.get("owner") or {}
        country_obj = item.get("country") or {}
        obs_dt = _parse_utc(item.get("datetimeLast"))

        sensors: dict[str, OpenAQSensorReading] = {}
        for s in item.get("sensors") or []:
            if not isinstance(s, dict):
                continue
            sid = s.get("id")
            p_obj = s.get("parameter") or {}
            raw_name = str(p_obj.get("name") or "").strip().lower()
            canon = _PARAM_NORMALIZE.get(raw_name)
            if not isinstance(sid, int) or canon is None:
                continue
            sensors[canon] = OpenAQSensorReading(
                sensor_id=sid,
                parameter=canon,
                value=None,
                unit=str(p_obj.get("units") or "µg/m³"),
                averaging_period="1h",
                observed_at=obs_dt,
            )

        return OpenAQLocationRecord(
            station_id=f"openaq:{loc_id}",
            openaq_location_id=loc_id,
            station_name=str(item.get("name") or f"OpenAQ Station {loc_id}").strip(),
            locality=str(item.get("locality") or "").strip() or None,
            country=str(country_obj.get("code") or country_obj.get("name") or "").strip() or None,
            latitude=round(float(lat), 5),
            longitude=round(float(lon), 5),
            provider_name=str(provider_obj.get("name") or "OpenAQ Contributor").strip(),
            owner_name=str(owner_obj.get("name") or "").strip() or None,
            is_monitor=bool(item.get("isMonitor", True)),
            is_mobile=bool(item.get("isMobile", False)),
            source_kind="ground_observation",
            source_url=f"https://explore.openaq.org/locations/{loc_id}",
            observed_at=obs_dt,
            freshness=evaluate_freshness(obs_ts := obs_dt, fresh_max_minutes=120, stale_max_minutes=720),
            sensors=sensors,
        )
