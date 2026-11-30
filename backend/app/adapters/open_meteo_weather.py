"""Open-Meteo Weather Context adapter strictly separated from air-quality measurements/CAMS."""
from __future__ import annotations

import asyncio
import logging
import math
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Literal
from urllib.parse import urlsplit

import httpx

from app.adapters.base import (
    AdapterHealth,
    BoundedTTLCache,
    ProviderCircuitBreaker,
    classify_provider_failure,
    coarse_cache_key,
    evaluate_freshness,
)
from app.adapters.open_meteo_cams import UpstreamAdapterError
from app.logging_utils import emit_event

logger = logging.getLogger("airwise.adapters.open_meteo_weather")
OPEN_METEO_WEATHER_URL = "https://api.open-meteo.com/v1/forecast"
_OPEN_METEO_HOSTS = {"api.open-meteo.com", "customer-api.open-meteo.com"}
_MAX_RESPONSE_BYTES = 2 * 1024 * 1024


def _is_allowed_open_meteo_endpoint(endpoint_url: str) -> bool:
    """Restrict configurable weather endpoint to the official HTTPS API host/path."""
    try:
        parsed = urlsplit(endpoint_url)
        return (
            parsed.scheme == "https"
            and parsed.hostname in _OPEN_METEO_HOSTS
            and parsed.port is None
            and parsed.path.rstrip("/") == "/v1/forecast"
            and not parsed.username
            and not parsed.password
            and not parsed.query
            and not parsed.fragment
        )
    except ValueError:
        return False


@dataclass(frozen=True)
class WeatherContextPoint:
    timestamp: datetime
    temperature_2m_c: float | None
    relative_humidity_2m_pct: float | None
    precipitation_mm: float | None
    wind_speed_10m_kmh: float | None
    wind_direction_10m_deg: float | None


@dataclass(frozen=True)
class WeatherContextDataset:
    latitude: float
    longitude: float
    retrieved_at: datetime
    source_kind: str
    provider: str
    attribution: str
    freshness: str
    current: WeatherContextPoint | None
    hourly: list[WeatherContextPoint]


class OpenMeteoWeatherAdapter:
    """Weather dispersal/meteorology context adapter with non-commercial terms guard."""

    provider_name = "open_meteo_weather"

    def __init__(
        self,
        *,
        enabled: bool,
        non_commercial_confirmed: bool,
        timeout_seconds: float = 10.0,
        max_retries: int = 1,
        retry_base_delay_seconds: float = 0.25,
        fresh_ttl_seconds: int = 900,
        stale_ttl_seconds: int = 21600,
        endpoint_url: str = OPEN_METEO_WEATHER_URL,
        http_transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._enabled = enabled
        self._non_commercial_confirmed = non_commercial_confirmed
        self._timeout_seconds = timeout_seconds
        self._max_retries = max_retries
        self._retry_base_delay_seconds = retry_base_delay_seconds
        self._endpoint_url = (endpoint_url or "").strip()
        self._http_transport = http_transport
        self._cache: BoundedTTLCache[WeatherContextDataset] = BoundedTTLCache(
            max_entries=256,
            fresh_ttl_seconds=fresh_ttl_seconds,
            stale_ttl_seconds=stale_ttl_seconds,
        )
        self._breaker = ProviderCircuitBreaker(failure_threshold=3, cooldown_seconds=60.0)
        self._last_success_at: datetime | None = None
        self._result_status: Literal["loading", "available", "stale", "unavailable"] = "loading"
        self._outcome = "pending"
        self._last_note: str = self._initial_note()

    def _initial_note(self) -> str:
        if not self._enabled:
            return "Open-Meteo weather context disabled by configuration."
        if not self._non_commercial_confirmed:
            return "Open-Meteo free weather endpoint blocked until AIRWISE_OPEN_METEO_NON_COMMERCIAL_CONFIRMED=true."
        return "Configured for non-commercial meteorological context (model grid)."

    def is_configured(self) -> bool:
        return self._enabled and self._non_commercial_confirmed

    def health(self) -> AdapterHealth:
        if not self.is_configured():
            return AdapterHealth(
                provider=self.provider_name,
                status="disabled",
                last_success_at=self._last_success_at,
                note=self._last_note,
                outcome="disabled",
            )
        if self._breaker.is_open() and self._result_status != "stale":
            return AdapterHealth(
                provider=self.provider_name,
                status="unavailable",
                last_success_at=self._last_success_at,
                note=self._last_note,
                outcome=self._outcome,
            )
        return AdapterHealth(
            provider=self.provider_name,
            status=self._result_status,
            last_success_at=self._last_success_at,
            note=self._last_note,
            outcome=self._outcome,
        )

    async def fetch_weather(self, *, latitude: float, longitude: float, forecast_days: int = 2) -> tuple[WeatherContextDataset, bool]:
        if not self.is_configured():
            raise UpstreamAdapterError("WEATHER_CONTEXT_DISABLED", self._initial_note())
        if not _is_allowed_open_meteo_endpoint(self._endpoint_url):
            raise UpstreamAdapterError(
                "OPEN_METEO_ENDPOINT_INVALID",
                "Open-Meteo weather endpoint must use an official HTTPS host and the documented path.",
            )

        key = coarse_cache_key("omw", latitude, longitude, f"d{forecast_days}")
        fresh = await self._cache.get(key, allow_stale=False)
        if fresh is not None:
            return fresh.value, False

        return await self._cache.run_coalesced(
            f"inflight:{key}",
            lambda: self._fetch_weather_uncached(
                key=key,
                latitude=latitude,
                longitude=longitude,
                forecast_days=forecast_days,
            ),
        )

    async def _fetch_weather_uncached(
        self,
        *,
        key: str,
        latitude: float,
        longitude: float,
        forecast_days: int,
    ) -> tuple[WeatherContextDataset, bool]:
        if self._breaker.is_open():
            stale = await self._cache.get(key, allow_stale=True)
            if stale is not None:
                self._result_status = "stale"
                self._last_note = "Serving cached Open-Meteo weather context while the upstream circuit is open."
                return stale.value, True
            self._result_status = "unavailable"
            raise UpstreamAdapterError("UPSTREAM_CIRCUIT_OPEN", "Open-Meteo Weather circuit breaker open.")

        try:
            dataset = await self._fetch_remote(latitude=latitude, longitude=longitude, forecast_days=forecast_days)
            await self._cache.set(key, dataset)
            self._breaker.record_success()
            self._last_success_at = dataset.retrieved_at
            self._result_status = "available"
            self._outcome = "data"
            self._last_note = "Served Open-Meteo meteorological dispersal context."
            return dataset, False
        except UpstreamAdapterError as exc:
            self._breaker.record_failure()
            self._result_status = "unavailable"
            self._outcome = classify_provider_failure(exc.code, is_timeout=exc.is_timeout)
            self._last_note = exc.message
            stale = await self._cache.get(key, allow_stale=True)
            if stale is not None:
                self._result_status = "stale"
                self._outcome = "stale_cache"
                self._last_note = "Serving stale Open-Meteo weather context after upstream interruption."
                return stale.value, True
            raise

    async def _fetch_remote(self, *, latitude: float, longitude: float, forecast_days: int) -> WeatherContextDataset:
        params = {
            "latitude": round(latitude, 4),
            "longitude": round(longitude, 4),
            "hourly": "temperature_2m,relative_humidity_2m,precipitation,wind_speed_10m,wind_direction_10m",
            "timezone": "GMT",
            "forecast_days": min(max(1, forecast_days), 5),
        }
        client_kwargs: dict[str, Any] = {"timeout": httpx.Timeout(self._timeout_seconds)}
        if self._http_transport is not None:
            client_kwargs["transport"] = self._http_transport

        async with httpx.AsyncClient(**client_kwargs) as client:
            for attempt in range(self._max_retries + 1):
                try:
                    response = await client.get(self._endpoint_url, params=params)
                except httpx.TimeoutException as exc:
                    if attempt < self._max_retries:
                        await asyncio.sleep(self._retry_base_delay_seconds * (2**attempt))
                        continue
                    self._last_note = "Open-Meteo weather timed out."
                    raise UpstreamAdapterError("UPSTREAM_TIMEOUT", self._last_note, is_timeout=True) from exc
                except httpx.HTTPError as exc:
                    self._last_note = "Open-Meteo weather network failure."
                    raise UpstreamAdapterError("UPSTREAM_ERROR", self._last_note) from exc

                if response.status_code >= 500 or response.status_code == 429:
                    if attempt < self._max_retries:
                        await asyncio.sleep(self._retry_base_delay_seconds * (2**attempt))
                        continue
                    code = "UPSTREAM_RATE_LIMITED" if response.status_code == 429 else "UPSTREAM_HTTP_ERROR"
                    raise UpstreamAdapterError(code, f"Open-Meteo weather returned HTTP {response.status_code}.")
                if response.status_code >= 400:
                    raise UpstreamAdapterError("UPSTREAM_BAD_RESPONSE", f"Open-Meteo weather rejected request HTTP {response.status_code}.")

                content_length = response.headers.get("Content-Length")
                if content_length and content_length.isdigit() and int(content_length) > _MAX_RESPONSE_BYTES:
                    raise UpstreamAdapterError("UPSTREAM_INVALID_SCHEMA", "Open-Meteo weather response exceeded the size limit.")
                if len(response.content) > _MAX_RESPONSE_BYTES:
                    raise UpstreamAdapterError("UPSTREAM_INVALID_SCHEMA", "Open-Meteo weather response exceeded the size limit.")

                try:
                    payload = response.json()
                except ValueError as exc:
                    raise UpstreamAdapterError("UPSTREAM_INVALID_JSON", "Open-Meteo weather returned invalid JSON.") from exc

                return self._parse_payload(payload, latitude=latitude, longitude=longitude)

        raise UpstreamAdapterError("UPSTREAM_ERROR", "Open-Meteo weather retries exhausted.")

    @staticmethod
    def _parse_payload(payload: Any, *, latitude: float, longitude: float) -> WeatherContextDataset:
        if not isinstance(payload, dict):
            raise UpstreamAdapterError("UPSTREAM_INVALID_SCHEMA", "Open-Meteo weather payload root must be an object.")
        hourly = payload.get("hourly")
        if not isinstance(hourly, dict) or not isinstance(hourly.get("time"), list) or not hourly.get("time"):
            raise UpstreamAdapterError("UPSTREAM_INVALID_SCHEMA", "Open-Meteo weather payload missing hourly array.")

        times = hourly["time"]
        temps = hourly.get("temperature_2m") or []
        hums = hourly.get("relative_humidity_2m") or []
        precips = hourly.get("precipitation") or []
        winds = hourly.get("wind_speed_10m") or []
        wind_dirs = hourly.get("wind_direction_10m") or []

        def _val(arr: list[Any], idx: int) -> float | None:
            if idx >= len(arr):
                return None
            raw = arr[idx]
            if isinstance(raw, (int, float)) and math.isfinite(float(raw)):
                return round(float(raw), 1)
            return None

        points: list[WeatherContextPoint] = []
        for idx, raw_ts in enumerate(times):
            try:
                ts = datetime.fromisoformat(str(raw_ts)).replace(tzinfo=timezone.utc)
            except ValueError:
                continue
            points.append(
                WeatherContextPoint(
                    timestamp=ts,
                    temperature_2m_c=_val(temps, idx),
                    relative_humidity_2m_pct=_val(hums, idx),
                    precipitation_mm=_val(precips, idx),
                    wind_speed_10m_kmh=_val(winds, idx),
                    wind_direction_10m_deg=_val(wind_dirs, idx),
                )
            )

        if not points:
            raise UpstreamAdapterError("UPSTREAM_EMPTY", "Open-Meteo weather returned zero valid hourly steps.")
        if not any(
            value is not None
            for point in points
            for value in (
                point.temperature_2m_c,
                point.relative_humidity_2m_pct,
                point.precipitation_mm,
                point.wind_speed_10m_kmh,
                point.wind_direction_10m_deg,
            )
        ):
            raise UpstreamAdapterError("UPSTREAM_EMPTY", "Open-Meteo weather returned no valid meteorological values.")

        now = datetime.now(timezone.utc)
        current = min(points, key=lambda pt: abs((pt.timestamp - now).total_seconds()))
        emit_event(logger, logging.INFO, "source_fetch_succeeded", dependency=OpenMeteoWeatherAdapter.provider_name, status_code=200)
        return WeatherContextDataset(
            latitude=round(float(payload.get("latitude", latitude)), 4),
            longitude=round(float(payload.get("longitude", longitude)), 4),
            retrieved_at=now,
            source_kind="weather_context",
            provider="open_meteo_weather",
            attribution="Open-Meteo Weather API (non-commercial model grid)",
            freshness=evaluate_freshness(now, fresh_max_minutes=90, stale_max_minutes=720),
            current=current,
            hourly=points[:48],
        )
