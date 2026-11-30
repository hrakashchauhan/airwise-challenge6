"""Authenticated India Meteorological Department current-weather adapter."""
from __future__ import annotations

import asyncio
import logging
import math
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Literal

import httpx

from app.adapters.base import (
    AdapterHealth,
    BoundedTTLCache,
    ProviderOutcome,
    ProviderCircuitBreaker,
    classify_provider_failure,
    evaluate_freshness,
    haversine_km,
)
from app.adapters.open_meteo_cams import UpstreamAdapterError
from app.adapters.weather_context import WeatherContextDataset, WeatherContextPoint
from app.logging_utils import emit_event

logger = logging.getLogger("airwise.adapters.imd_weather")
IMD_TOKEN_URL = "https://api.imd.gov.in/api/oauth/token.php"
IMD_CURRENT_WEATHER_URL = "https://api.imd.gov.in/api/v1/current_wx"
_MAX_TOKEN_BYTES = 16 * 1024
_MAX_WEATHER_BYTES = 4 * 1024 * 1024
_MAX_STATION_ROWS = 2_000
_MAX_STATION_DISTANCE_KM = 50.0
_CACHE_KEY = "imd:current-weather"


@dataclass(frozen=True)
class _AccessToken:
    value: str
    refresh_at: datetime


def _pick(row: dict[str, Any], *keys: str) -> Any:
    lower_map = {str(key).strip().lower(): value for key, value in row.items()}
    for key in keys:
        value = row.get(key)
        if value not in (None, ""):
            return value
        value = lower_map.get(key.lower())
        if value not in (None, ""):
            return value
    return None


def _number(value: Any, *, minimum: float, maximum: float) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        parsed = float(str(value).strip())
    except (TypeError, ValueError):
        return None
    if not math.isfinite(parsed) or not minimum <= parsed <= maximum:
        return None
    return parsed


def _timestamp(row: dict[str, Any]) -> datetime | None:
    raw_date = _pick(row, "DATE", "Date of Observation", "date")
    raw_time = _pick(row, "TIME", "Time of Observation", "time")
    if raw_date is None:
        return None

    date_text = str(raw_date).strip()
    if raw_time is None:
        combined = date_text
    else:
        time_text = str(raw_time).strip().upper().removesuffix(" UTC").strip()
        if time_text.isdigit() and len(time_text) <= 4:
            time_text = time_text.zfill(4)
            time_text = f"{time_text[:-2]}:{time_text[-2:]}"
        combined = f"{date_text}T{time_text}"

    try:
        parsed = datetime.fromisoformat(combined.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed.astimezone(timezone.utc)


class ImdWeatherAdapter:
    """Fetch IMD current conditions using the documented API key and expiring JWT."""

    provider_name = "imd_weather"

    def __init__(
        self,
        *,
        enabled: bool,
        api_key: str | None,
        email: str | None,
        password: str | None,
        timeout_seconds: float = 10.0,
        max_retries: int = 1,
        retry_base_delay_seconds: float = 0.25,
        fresh_ttl_seconds: int = 900,
        stale_ttl_seconds: int = 21600,
        http_transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._enabled = enabled
        self._api_key = (api_key or "").strip() or None
        self._email = (email or "").strip() or None
        self._password = (password or "").strip() or None
        self._timeout_seconds = timeout_seconds
        self._max_retries = max_retries
        self._retry_base_delay_seconds = retry_base_delay_seconds
        self._http_transport = http_transport
        self._cache: BoundedTTLCache[list[dict[str, Any]]] = BoundedTTLCache(
            max_entries=8,
            fresh_ttl_seconds=fresh_ttl_seconds,
            stale_ttl_seconds=stale_ttl_seconds,
        )
        self._breaker = ProviderCircuitBreaker(failure_threshold=3, cooldown_seconds=60.0)
        self._token: _AccessToken | None = None
        self._token_lock = asyncio.Lock()
        self._last_success_at: datetime | None = None
        self._result_status: Literal["available", "stale", "disabled", "unavailable", "loading"] = (
            "loading" if self.is_configured() else "disabled"
        )
        self._outcome: ProviderOutcome = "pending" if self.is_configured() else "disabled"
        self._authentication_rejected = False
        self._last_note = self._initial_note()

    def _initial_note(self) -> str:
        if not self._enabled:
            return "IMD weather adapter disabled by configuration."
        if not self._api_key or not self._email or not self._password:
            return "IMD_API_KEY, IMD_API_EMAIL, and IMD_API_PASSWORD are required."
        return "Configured; awaiting a verified IMD current-weather request."

    def is_configured(self) -> bool:
        return self._enabled and bool(self._api_key and self._email and self._password)

    def health(self) -> AdapterHealth:
        if not self._enabled or not (self._api_key and self._email and self._password):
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

    async def fetch_weather(
        self,
        *,
        latitude: float,
        longitude: float,
    ) -> tuple[WeatherContextDataset, bool]:
        if not self.is_configured():
            raise UpstreamAdapterError("IMD_NOT_CONFIGURED", self._initial_note())

        rows, stale = await self._fetch_station_rows()
        stations: list[tuple[float, datetime, WeatherContextDataset]] = []
        for row in rows:
            dataset = self._parse_station(row)
            if dataset is None:
                continue
            distance = haversine_km(latitude, longitude, dataset.latitude, dataset.longitude)
            if distance <= _MAX_STATION_DISTANCE_KM and dataset.current is not None:
                stations.append((distance, dataset.current.timestamp, dataset))

        if not stations:
            self._result_status = "available"
            self._outcome = "empty"
            self._last_note = (
                f"IMD responded successfully but no valid reporting station was within "
                f"{_MAX_STATION_DISTANCE_KM:g} km of the requested location."
            )
            raise UpstreamAdapterError("UPSTREAM_EMPTY", self._last_note)

        distance, _, selected = min(stations, key=lambda item: (item[0], -item[1].timestamp()))
        selected = WeatherContextDataset(
            latitude=selected.latitude,
            longitude=selected.longitude,
            retrieved_at=selected.retrieved_at,
            source_kind=selected.source_kind,
            provider=selected.provider,
            attribution=selected.attribution,
            freshness=selected.freshness,
            current=selected.current,
            hourly=selected.hourly,
            display_name=selected.display_name,
            limitations=[
                f"Nearest reporting IMD weather station is approximately {distance:.1f} km away.",
                "Station weather is not local air-quality measurement or precise personal exposure.",
                "IMD last-24-hour rainfall is omitted because it is not an hourly precipitation value.",
            ],
        )
        return selected, stale

    async def _fetch_station_rows(self) -> tuple[list[dict[str, Any]], bool]:
        fresh = await self._cache.get(_CACHE_KEY, allow_stale=False)
        if fresh is not None:
            return fresh.value, False
        return await self._cache.run_coalesced(
            f"inflight:{_CACHE_KEY}",
            self._fetch_station_rows_uncached,
        )

    async def _fetch_station_rows_uncached(self) -> tuple[list[dict[str, Any]], bool]:
        if self._breaker.is_open():
            stale = await self._cache.get(_CACHE_KEY, allow_stale=True)
            if stale is not None:
                self._result_status = "stale"
                self._outcome = "stale_cache"
                self._last_note = "Serving cached IMD weather observations while the upstream circuit is open."
                return stale.value, True
            self._result_status = "unavailable"
            self._outcome = "provider_error"
            raise UpstreamAdapterError("UPSTREAM_CIRCUIT_OPEN", "IMD weather circuit breaker is open.")

        try:
            rows = await self._fetch_remote()
        except UpstreamAdapterError as exc:
            self._breaker.record_failure()
            self._result_status = "unavailable"
            self._outcome = classify_provider_failure(exc.code, is_timeout=exc.is_timeout)
            self._authentication_rejected = exc.code == "UPSTREAM_AUTH_ERROR"
            self._last_note = exc.message
            stale = await self._cache.get(_CACHE_KEY, allow_stale=True)
            if stale is not None:
                self._result_status = "stale"
                self._outcome = "stale_cache"
                self._last_note = "Serving stale cached IMD weather after an upstream interruption."
                return stale.value, True
            raise

        await self._cache.set(_CACHE_KEY, rows)
        self._breaker.record_success()
        self._last_success_at = datetime.now(timezone.utc)
        self._authentication_rejected = False
        self._result_status = "available"
        self._outcome = "data" if rows else "empty"
        self._last_note = (
            "Fetched current observations from the India Meteorological Department."
            if rows
            else "IMD responded successfully with no current weather station records."
        )
        emit_event(
            logger,
            logging.INFO,
            "source_fetch_succeeded",
            dependency=self.provider_name,
            status_code=200,
        )
        return rows, False

    async def _get_access_token(self) -> str:
        now = datetime.now(timezone.utc)
        if self._token is not None and now < self._token.refresh_at:
            return self._token.value

        async with self._token_lock:
            now = datetime.now(timezone.utc)
            if self._token is not None and now < self._token.refresh_at:
                return self._token.value
            self._token = await self._request_access_token()
            return self._token.value

    async def _invalidate_access_token(self, value: str) -> None:
        async with self._token_lock:
            if self._token is not None and self._token.value == value:
                self._token = None

    def _client_kwargs(self) -> dict[str, Any]:
        kwargs: dict[str, Any] = {
            "timeout": httpx.Timeout(self._timeout_seconds),
            "follow_redirects": False,
        }
        if self._http_transport is not None:
            kwargs["transport"] = self._http_transport
        return kwargs

    @staticmethod
    def _check_size(response: httpx.Response, max_bytes: int) -> None:
        content_length = response.headers.get("Content-Length")
        if content_length and content_length.isdigit() and int(content_length) > max_bytes:
            raise UpstreamAdapterError("UPSTREAM_INVALID_SCHEMA", "IMD response exceeded the size limit.")
        if len(response.content) > max_bytes:
            raise UpstreamAdapterError("UPSTREAM_INVALID_SCHEMA", "IMD response exceeded the size limit.")

    @staticmethod
    def _decode_json(response: httpx.Response, *, description: str) -> Any:
        try:
            return response.json()
        except ValueError as exc:
            raise UpstreamAdapterError("UPSTREAM_INVALID_JSON", f"IMD {description} returned invalid JSON.") from exc

    async def _request_access_token(self) -> _AccessToken:
        assert self._email and self._password
        async with httpx.AsyncClient(**self._client_kwargs()) as client:
            for attempt in range(self._max_retries + 1):
                try:
                    response = await client.post(
                        IMD_TOKEN_URL,
                        json={"email": self._email, "password": self._password},
                        headers={"Accept": "application/json"},
                    )
                except httpx.TimeoutException as exc:
                    if attempt < self._max_retries:
                        await asyncio.sleep(self._retry_base_delay_seconds * (2**attempt))
                        continue
                    raise UpstreamAdapterError(
                        "UPSTREAM_TIMEOUT",
                        "IMD token request timed out.",
                        is_timeout=True,
                    ) from exc
                except httpx.HTTPError as exc:
                    raise UpstreamAdapterError("UPSTREAM_NETWORK_ERROR", "IMD token service connection failed.") from exc

                if response.status_code == 429 or response.status_code >= 500:
                    if attempt < self._max_retries:
                        await asyncio.sleep(self._retry_base_delay_seconds * (2**attempt))
                        continue
                    code = "UPSTREAM_RATE_LIMITED" if response.status_code == 429 else "UPSTREAM_HTTP_ERROR"
                    raise UpstreamAdapterError(code, f"IMD token service returned HTTP {response.status_code}.")
                if response.status_code in (401, 403):
                    raise UpstreamAdapterError(
                        "UPSTREAM_AUTH_ERROR",
                        f"IMD rejected the registered account credentials (HTTP {response.status_code}).",
                    )
                if response.status_code >= 400:
                    raise UpstreamAdapterError(
                        "UPSTREAM_BAD_RESPONSE",
                        f"IMD token service rejected the request (HTTP {response.status_code}).",
                    )

                self._check_size(response, _MAX_TOKEN_BYTES)
                payload = self._decode_json(response, description="token service")
                if not isinstance(payload, dict):
                    raise UpstreamAdapterError("UPSTREAM_INVALID_SCHEMA", "IMD token response must be an object.")
                token = payload.get("access_token")
                expires_in = payload.get("expires_in")
                if not isinstance(token, str) or not token.strip():
                    raise UpstreamAdapterError("UPSTREAM_INVALID_SCHEMA", "IMD token response omitted access_token.")
                try:
                    lifetime = float(expires_in)
                except (TypeError, ValueError) as exc:
                    raise UpstreamAdapterError("UPSTREAM_INVALID_SCHEMA", "IMD token response has invalid expires_in.") from exc
                if not math.isfinite(lifetime) or lifetime <= 0 or lifetime > 86_400:
                    raise UpstreamAdapterError("UPSTREAM_INVALID_SCHEMA", "IMD token response has invalid expires_in.")

                refresh_at = datetime.now(timezone.utc) + timedelta(seconds=max(0.0, lifetime - 60.0))
                return _AccessToken(value=token.strip(), refresh_at=refresh_at)

        raise UpstreamAdapterError("UPSTREAM_ERROR", "IMD token request retries exhausted.")

    async def _fetch_remote(self) -> list[dict[str, Any]]:
        assert self._api_key
        async with httpx.AsyncClient(**self._client_kwargs()) as client:
            for auth_attempt in range(2):
                token = await self._get_access_token()
                for attempt in range(self._max_retries + 1):
                    try:
                        response = await client.get(
                            IMD_CURRENT_WEATHER_URL,
                            headers={
                                "Accept": "application/json",
                                "X-API-KEY": self._api_key,
                                "Authorization": f"Bearer {token}",
                            },
                        )
                    except httpx.TimeoutException as exc:
                        if attempt < self._max_retries:
                            await asyncio.sleep(self._retry_base_delay_seconds * (2**attempt))
                            continue
                        raise UpstreamAdapterError(
                            "UPSTREAM_TIMEOUT",
                            "IMD current-weather request timed out.",
                            is_timeout=True,
                        ) from exc
                    except httpx.HTTPError as exc:
                        raise UpstreamAdapterError(
                            "UPSTREAM_NETWORK_ERROR",
                            "IMD current-weather connection failed.",
                        ) from exc

                    if response.status_code in (401, 403):
                        if auth_attempt == 0:
                            await self._invalidate_access_token(token)
                            break
                        raise UpstreamAdapterError(
                            "UPSTREAM_AUTH_ERROR",
                            f"IMD rejected its API key, account token, or source IP (HTTP {response.status_code}).",
                        )
                    if response.status_code == 429 or response.status_code >= 500:
                        if attempt < self._max_retries:
                            await asyncio.sleep(self._retry_base_delay_seconds * (2**attempt))
                            continue
                        code = "UPSTREAM_RATE_LIMITED" if response.status_code == 429 else "UPSTREAM_HTTP_ERROR"
                        raise UpstreamAdapterError(
                            code,
                            f"IMD current-weather service returned HTTP {response.status_code}.",
                        )
                    if response.status_code >= 400:
                        raise UpstreamAdapterError(
                            "UPSTREAM_BAD_RESPONSE",
                            f"IMD current-weather service rejected the request (HTTP {response.status_code}).",
                        )

                    self._check_size(response, _MAX_WEATHER_BYTES)
                    rows = self._extract_rows(self._decode_json(response, description="current-weather service"))
                    self._authentication_rejected = False
                    return rows
                else:
                    continue
            raise UpstreamAdapterError(
                "UPSTREAM_AUTH_ERROR",
                "IMD rejected the refreshed account token, API key, or source IP.",
            )

    @staticmethod
    def _extract_rows(payload: Any) -> list[dict[str, Any]]:
        rows: Any = payload
        if isinstance(payload, dict):
            for key in ("data", "records", "results"):
                candidate = payload.get(key)
                if isinstance(candidate, list):
                    rows = candidate
                    break
        if not isinstance(rows, list) or len(rows) > _MAX_STATION_ROWS:
            raise UpstreamAdapterError(
                "UPSTREAM_INVALID_SCHEMA",
                "IMD current-weather response must contain a bounded station list.",
            )
        if any(not isinstance(row, dict) for row in rows):
            raise UpstreamAdapterError("UPSTREAM_INVALID_SCHEMA", "IMD station records must be objects.")
        return rows

    @staticmethod
    def _parse_station(row: dict[str, Any]) -> WeatherContextDataset | None:
        latitude = _number(_pick(row, "Latitude", "LATITUDE", "lat"), minimum=-90.0, maximum=90.0)
        longitude = _number(_pick(row, "Longitude", "LONGITUDE", "lon"), minimum=-180.0, maximum=180.0)
        observed_at = _timestamp(row)
        if latitude is None or longitude is None or observed_at is None:
            return None

        point = WeatherContextPoint(
            timestamp=observed_at,
            temperature_2m_c=_number(
                _pick(row, "CURR_TEMP", "Temperature", "temperature"),
                minimum=-90.0,
                maximum=70.0,
            ),
            relative_humidity_2m_pct=_number(
                _pick(row, "RH", "Humidity", "humidity"),
                minimum=0.0,
                maximum=100.0,
            ),
            precipitation_mm=None,
            wind_speed_10m_kmh=_number(
                _pick(row, "WIND_SPEED", "Wind Speed", "wind_speed"),
                minimum=0.0,
                maximum=400.0,
            ),
            wind_direction_10m_deg=_number(
                _pick(row, "WIND_DIRECTION", "Wind Direction", "wind_direction"),
                minimum=0.0,
                maximum=360.0,
            ),
        )
        if not any(
            value is not None
            for value in (
                point.temperature_2m_c,
                point.relative_humidity_2m_pct,
                point.wind_speed_10m_kmh,
                point.wind_direction_10m_deg,
            )
        ):
            return None

        station_name = _pick(row, "STATION", "Station", "station")
        station_id = _pick(row, "ID", "Station Id", "STATION_ID")
        station_label = str(station_name or station_id or "IMD station").strip()
        retrieved_at = datetime.now(timezone.utc)
        return WeatherContextDataset(
            latitude=latitude,
            longitude=longitude,
            retrieved_at=retrieved_at,
            source_kind="weather_context",
            provider="imd_weather",
            attribution=f"India Meteorological Department (IMD), {station_label}",
            freshness=evaluate_freshness(observed_at, fresh_max_minutes=120, stale_max_minutes=720),
            current=point,
            hourly=[],
            display_name=station_label,
        )
