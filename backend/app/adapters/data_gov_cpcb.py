"""India Official Air Quality adapter via data.gov.in OGD CPCB Real-Time AQI dataset."""
from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Literal
from zoneinfo import ZoneInfo

import httpx

from app.adapters.base import (
    AdapterHealth,
    BoundedTTLCache,
    GlobalRateBudget,
    ProviderCircuitBreaker,
    ProviderOutcome,
    classify_provider_failure,
    evaluate_freshness,
    haversine_km,
)
from app.errors import APIError
from app.adapters.open_meteo_cams import UpstreamAdapterError
from app.logging_utils import emit_event
from app.schemas.api import PollutantName

logger = logging.getLogger("airwise.adapters.cpcb_ogd")
IST = ZoneInfo("Asia/Kolkata")

DATA_GOV_RESOURCE_BASE = "https://api.data.gov.in/resource"

_OGD_POLLUTANT_MAP: dict[str, tuple[PollutantName, str]] = {
    "PM2.5": ("pm2_5", "µg/m³"),
    "PM25": ("pm2_5", "µg/m³"),
    "PM10": ("pm10", "µg/m³"),
    "NO2": ("no2", "µg/m³"),
    "OZONE": ("o3", "µg/m³"),
    "O3": ("o3", "µg/m³"),
    "SO2": ("so2", "µg/m³"),
    "CO": ("co", "mg/m³"),
    "NH3": ("nh3", "µg/m³"),
}

_PHYSICAL_MAX_LIMITS: dict[str, float] = {
    "pm2_5": 2500.0,
    "pm10": 3500.0,
    "no2": 2000.0,
    "o3": 1500.0,
    "so2": 3000.0,
    "co": 100.0,  # mg/m³
    "nh3": 2000.0,
}


def _pick(row: dict[str, Any], *keys: str) -> Any:
    for key in keys:
        if key in row and row[key] not in (None, ""):
            return row[key]
    lower_map = {str(k).lower(): v for k, v in row.items()}
    for key in keys:
        val = lower_map.get(key.lower())
        if val not in (None, ""):
            return val
    return None


def _parse_float(value: Any) -> float | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text or text.upper() in {"NA", "N/A", "NULL", "NONE", "-"}:
        return None
    try:
        parsed = float(text)
    except ValueError:
        return None
    if not math.isfinite(parsed):
        return None
    return parsed


def _parse_ogd_timestamp(raw: Any) -> datetime | None:
    if not raw:
        return None
    text = str(raw).strip()
    for fmt in (
        "%d-%m-%Y %H:%M:%S",
        "%d-%m-%Y %H:%M",
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%dT%H:%M:%S",
    ):
        try:
            naive = datetime.strptime(text, fmt)
            return naive.replace(tzinfo=IST).astimezone(timezone.utc)
        except ValueError:
            continue
    try:
        normalized = text.replace("Z", "+00:00")
        parsed = datetime.fromisoformat(normalized)
        return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed.astimezone(timezone.utc)
    except ValueError:
        return None


@dataclass(frozen=True)
class CpcbPollutantReading:
    pollutant: str
    value: float
    min_value: float | None
    max_value: float | None
    unit: str
    averaging_period: str
    observed_at: datetime | None
    anomaly_flag: bool = False


@dataclass(frozen=True)
class CpcbStationRecord:
    station_id: str
    station_name: str
    city: str | None
    state: str | None
    country: str
    latitude: float | None
    longitude: float | None
    agency: str
    source_kind: str
    provider: str
    source_url: str
    observed_at: datetime | None
    freshness: str
    reported_official_aqi: int | None = None
    reported_aqi_category: str | None = None
    dominant_pollutant: str | None = None
    readings: dict[str, CpcbPollutantReading] = field(default_factory=dict)
    has_anomalies: bool = False


class CpcbOgdAdapter:
    """Adapter querying registered data.gov.in OGD CPCB AQI resource endpoints."""

    provider_name = "cpcb_ogd"

    def __init__(
        self,
        *,
        enabled: bool,
        api_key: str | None,
        resource_id: str | None,
        timeout_seconds: float = 10.0,
        max_retries: int = 2,
        retry_base_delay_seconds: float = 0.25,
        fresh_ttl_seconds: int = 600,
        stale_ttl_seconds: int = 7200,
        http_transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._enabled = enabled
        self._api_key = (api_key or "").strip() or None
        self._resource_id = (resource_id or "").strip() or None
        self._timeout_seconds = timeout_seconds
        self._max_retries = max_retries
        self._retry_base_delay_seconds = retry_base_delay_seconds
        self._http_transport = http_transport
        self._cache: BoundedTTLCache[list[CpcbStationRecord]] = BoundedTTLCache(
            max_entries=128,
            fresh_ttl_seconds=fresh_ttl_seconds,
            stale_ttl_seconds=stale_ttl_seconds,
        )
        self._breaker = ProviderCircuitBreaker(failure_threshold=3, cooldown_seconds=60.0)
        self._budget = GlobalRateBudget(max_calls=30, window_seconds=60.0)
        self._last_success_at: datetime | None = None
        self._last_fetch_truncated = False
        self._cache_truncated: dict[str, bool] = {}
        self._result_status: Literal["loading", "available", "stale", "unavailable"] = "loading"
        self._outcome: ProviderOutcome = "pending" if self.is_configured() else "disabled"
        self._authentication_rejected = False
        self._last_note: str = self._initial_note()

    def _initial_note(self) -> str:
        if not self._enabled:
            return "CPCB data.gov.in adapter disabled by configuration."
        if not self._api_key or not self._resource_id:
            return "CPCB data.gov.in API key or dataset resource ID not configured."
        return "Configured; awaiting verified data.gov.in request."

    def is_configured(self) -> bool:
        return self._enabled and bool(self._api_key and self._resource_id)

    @property
    def last_fetch_was_truncated(self) -> bool:
        """Whether the most recently served bounded OGD window reached its raw-row cap."""
        return self._last_fetch_truncated

    def health(self) -> AdapterHealth:
        if not self._enabled:
            return AdapterHealth(
                provider=self.provider_name,
                status="disabled",
                last_success_at=self._last_success_at,
                note=self._last_note,
                outcome="disabled",
                authentication_rejected=self._authentication_rejected,
            )
        if not self._api_key or not self._resource_id:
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

    def _record_failure(self, code: str, *, is_timeout: bool = False) -> None:
        self._result_status = "unavailable"
        self._outcome = classify_provider_failure(code, is_timeout=is_timeout)
        self._authentication_rejected = code == "UPSTREAM_AUTH_ERROR"

    def mark_request_timeout(self, note: str) -> None:
        """Record a caller's shared deadline expiring while an OGD request is pending."""
        self._breaker.record_failure()
        self._record_failure("UPSTREAM_TIMEOUT", is_timeout=True)
        self._last_note = note

    async def fetch_stations(
        self,
        *,
        bbox: tuple[float, float, float, float] | None = None,
        city: str | None = None,
        state: str | None = None,
        limit: int = 500,
    ) -> tuple[list[CpcbStationRecord], bool]:
        """Fetch verified CPCB/SPCB station readings from data.gov.in OGD API.

        Returns `(records, served_from_stale_cache)`.
        """
        if not self.is_configured():
            self._outcome = "disabled"
            raise UpstreamAdapterError("CPCB_OGD_NOT_CONFIGURED", self._initial_note())

        cache_key = f"cpcb:{city or ''}:{state or ''}:{limit}"
        fresh_hit = await self._cache.get(cache_key, allow_stale=False)
        if fresh_hit is not None:
            self._last_fetch_truncated = self._cache_truncated.get(cache_key, False)
            return self._filter_bbox(fresh_hit.value, bbox), False

        records, stale = await self._cache.run_coalesced(
            f"inflight:{cache_key}",
            lambda: self._fetch_stations_uncached(
                cache_key=cache_key,
                city=city,
                state=state,
                limit=limit,
            ),
        )
        return self._filter_bbox(records, bbox), stale

    async def _fetch_stations_uncached(
        self,
        *,
        cache_key: str,
        city: str | None,
        state: str | None,
        limit: int,
    ) -> tuple[list[CpcbStationRecord], bool]:
        if self._breaker.is_open():
            stale_hit = await self._cache.get(cache_key, allow_stale=True)
            if stale_hit is not None:
                self._result_status = "stale"
                self._outcome = "stale_cache"
                self._last_fetch_truncated = self._cache_truncated.get(cache_key, False)
                self._last_note = "Serving cached CPCB OGD snapshot while the upstream circuit is open."
                return stale_hit.value, True
            self._result_status = "unavailable"
            raise UpstreamAdapterError("UPSTREAM_CIRCUIT_OPEN", "CPCB OGD circuit breaker open; retry shortly.")

        try:
            records, truncated = await self._fetch_from_ogd(city=city, state=state, limit=limit)
            await self._cache.set(cache_key, records)
            self._cache_truncated[cache_key] = truncated
            self._last_fetch_truncated = truncated
            self._breaker.record_success()
            self._last_success_at = datetime.now(timezone.utc)
            self._result_status = "available"
            self._outcome = "data" if records else "empty"
            self._authentication_rejected = False
            self._last_note = (
                f"Served {len(records)} official CPCB/SPCB stations via data.gov.in OGD."
                + (" Bounded raw-row window reached; coverage may be incomplete." if truncated else "")
            )
            return records, False
        except (APIError, UpstreamAdapterError) as exc:
            self._breaker.record_failure()
            self._record_failure(exc.code, is_timeout=getattr(exc, "is_timeout", False))
            stale_hit = await self._cache.get(cache_key, allow_stale=True)
            if stale_hit is not None:
                self._result_status = "stale"
                self._outcome = "stale_cache"
                self._last_fetch_truncated = self._cache_truncated.get(cache_key, False)
                self._last_note = "Serving cached CPCB OGD snapshot due to upstream interruption."
                return stale_hit.value, True
            raise

    async def find_nearest_stations(
        self,
        *,
        latitude: float,
        longitude: float,
        max_km: float = 50.0,
        limit: int = 5,
    ) -> tuple[list[tuple[CpcbStationRecord, float]], bool]:
        stations, stale = await self.fetch_stations(limit=500)
        scored: list[tuple[CpcbStationRecord, float]] = []
        for st in stations:
            if st.latitude is None or st.longitude is None:
                continue
            dist = haversine_km(latitude, longitude, st.latitude, st.longitude)
            if dist <= max_km:
                scored.append((st, dist))
        scored.sort(key=lambda item: item[1])
        return scored[:limit], stale

    @staticmethod
    def _filter_bbox(
        stations: list[CpcbStationRecord],
        bbox: tuple[float, float, float, float] | None,
    ) -> list[CpcbStationRecord]:
        if bbox is None:
            return stations
        min_lon, min_lat, max_lon, max_lat = bbox
        return [
            st
            for st in stations
            if st.latitude is not None
            and st.longitude is not None
            and min_lon <= st.longitude <= max_lon
            and min_lat <= st.latitude <= max_lat
        ]

    async def _fetch_from_ogd(
        self,
        *,
        city: str | None,
        state: str | None,
        limit: int,
    ) -> tuple[list[CpcbStationRecord], bool]:
        assert self._api_key and self._resource_id
        url = f"{DATA_GOV_RESOURCE_BASE}/{self._resource_id}"
        base_params: dict[str, Any] = {
            "api-key": self._api_key,
            "format": "json",
        }
        if city:
            base_params["filters[city]"] = city.strip()
        if state:
            base_params["filters[state]"] = state.strip()

        import asyncio

        client_kwargs: dict[str, Any] = {"timeout": httpx.Timeout(self._timeout_seconds)}
        if self._http_transport is not None:
            client_kwargs["transport"] = self._http_transport

        # The OGD endpoint is paginated and a station has multiple pollutant
        # rows. Fetch a bounded window rather than filtering only offset zero;
        # that previously made valid map areas appear empty when their station
        # fell beyond the first page. The cap protects the provider and keeps
        # an individual map/current request finite when the catalogue is large.
        page_size = 250
        raw_row_target = min(max(500, max(1, limit) * 4), 1000)
        max_pages = 4
        raw_rows: list[dict[str, Any]] = []
        offset = 0

        async with httpx.AsyncClient(**client_kwargs) as client:
            for _page in range(max_pages):
                await self._budget.acquire_or_raise(self.provider_name)
                params = {
                    **base_params,
                    "limit": page_size,
                    "offset": offset,
                }
                for attempt in range(self._max_retries + 1):
                    try:
                        response = await client.get(url, params=params)
                    except httpx.TimeoutException as exc:
                        if attempt < self._max_retries:
                            await asyncio.sleep(self._retry_base_delay_seconds * (2**attempt))
                            continue
                        self._last_note = "data.gov.in CPCB request timed out."
                        raise UpstreamAdapterError("UPSTREAM_TIMEOUT", self._last_note, is_timeout=True) from exc
                    except httpx.HTTPError as exc:
                        if attempt < self._max_retries:
                            await asyncio.sleep(self._retry_base_delay_seconds * (2**attempt))
                            continue
                        self._last_note = "data.gov.in CPCB connection failed."
                        raise UpstreamAdapterError("UPSTREAM_ERROR", self._last_note) from exc

                    if response.status_code in (401, 403):
                        self._last_note = "data.gov.in CPCB rejected credentials or resource permission."
                        raise UpstreamAdapterError("UPSTREAM_AUTH_ERROR", self._last_note)
                    if response.status_code == 429 or response.status_code >= 500:
                        if attempt < self._max_retries:
                            await asyncio.sleep(self._retry_base_delay_seconds * (2**attempt))
                            continue
                        self._last_note = f"data.gov.in CPCB returned HTTP {response.status_code}."
                        code = "UPSTREAM_RATE_LIMITED" if response.status_code == 429 else "UPSTREAM_HTTP_ERROR"
                        raise UpstreamAdapterError(code, self._last_note)
                    if response.status_code >= 400:
                        self._last_note = f"data.gov.in CPCB rejected query with HTTP {response.status_code}."
                        raise UpstreamAdapterError("UPSTREAM_BAD_RESPONSE", self._last_note)

                    self._authentication_rejected = False
                    try:
                        payload = response.json()
                    except ValueError as exc:
                        self._last_note = "data.gov.in CPCB returned invalid JSON."
                        raise UpstreamAdapterError("UPSTREAM_INVALID_JSON", self._last_note) from exc

                    if not isinstance(payload, dict):
                        self._last_note = "data.gov.in CPCB response root was not an object."
                        raise UpstreamAdapterError("UPSTREAM_INVALID_SCHEMA", self._last_note)
                    rows = payload.get("records")
                    if not isinstance(rows, list):
                        error = payload.get("error")
                        if isinstance(error, dict):
                            error = error.get("message") or error.get("detail") or error.get("code")
                        if isinstance(error, str) and any(
                            term in error.casefold()
                            for term in ("api key", "api-key", "apikey", "unauthorized", "not authorized")
                        ):
                            self._last_note = "data.gov.in CPCB rejected credentials or resource permission."
                            raise UpstreamAdapterError("UPSTREAM_AUTH_ERROR", self._last_note)
                        self._last_note = "data.gov.in CPCB response missing 'records' array."
                        raise UpstreamAdapterError("UPSTREAM_INVALID_SCHEMA", self._last_note)
                    typed_rows = [row for row in rows if isinstance(row, dict)]
                    raw_rows.extend(typed_rows)
                    offset += len(rows)
                    break
                else:
                    raise UpstreamAdapterError("UPSTREAM_ERROR", "data.gov.in CPCB request exhausted retries.")

                if len(rows) < page_size or len(raw_rows) >= raw_row_target:
                    break

        records = self._group_rows(raw_rows)
        emit_event(
            logger,
            logging.INFO,
            "source_fetch_succeeded",
            dependency=self.provider_name,
            status_code=200,
        )
        truncated = len(raw_rows) >= raw_row_target and len(rows) == page_size
        return records[:limit], truncated

    def _group_rows(self, rows: list[dict[str, Any]]) -> list[CpcbStationRecord]:
        grouped: dict[str, dict[str, Any]] = {}
        source_url = f"{DATA_GOV_RESOURCE_BASE}/{self._resource_id}"

        for row in rows:
            if not isinstance(row, dict):
                continue
            station_name = str(_pick(row, "station", "station_name", "location") or "").strip()
            if not station_name:
                continue
            city = str(_pick(row, "city", "district") or "").strip() or None
            state = str(_pick(row, "state") or "").strip() or None
            lat = _parse_float(_pick(row, "latitude", "lat"))
            lon = _parse_float(_pick(row, "longitude", "lon", "lng"))
            if lat is not None and not (-90.0 <= lat <= 90.0):
                lat = None
            if lon is not None and not (-180.0 <= lon <= 180.0):
                lon = None

            station_key = f"cpcb:{(state or 'in').lower()}:{(city or 'unknown').lower()}:{station_name.lower()}"
            bucket = grouped.setdefault(
                station_key,
                {
                    "station_id": station_key,
                    "station_name": station_name,
                    "city": city,
                    "state": state,
                    "latitude": lat,
                    "longitude": lon,
                    "observed_at": None,
                    "reported_official_aqi": None,
                    "reported_aqi_category": None,
                    "dominant_pollutant": None,
                    "readings": {},
                    "has_anomalies": False,
                },
            )
            if bucket["latitude"] is None and lat is not None:
                bucket["latitude"] = lat
            if bucket["longitude"] is None and lon is not None:
                bucket["longitude"] = lon

            obs_ts = _parse_ogd_timestamp(_pick(row, "last_update", "observed_at", "timestamp"))
            if obs_ts is not None and (bucket["observed_at"] is None or obs_ts > bucket["observed_at"]):
                bucket["observed_at"] = obs_ts

            reported_aqi = _parse_float(_pick(row, "aqi", "aqi_value", "index_value"))
            if reported_aqi is not None and 0 <= reported_aqi <= 1000:
                bucket["reported_official_aqi"] = round(reported_aqi)
                dom = _pick(row, "predominant_parameter", "prominent_pollutant")
                if dom:
                    bucket["dominant_pollutant"] = str(dom).strip()

            raw_pol = str(_pick(row, "pollutant_id", "pollutant", "parameter") or "").strip().upper()
            mapped = _OGD_POLLUTANT_MAP.get(raw_pol)
            if mapped is None:
                continue
            canonical_pol, default_unit = mapped
            avg_val = _parse_float(_pick(row, "pollutant_avg", "avg_value", "value"))
            if avg_val is None:
                continue
            min_val = _parse_float(_pick(row, "pollutant_min", "min_value"))
            max_val = _parse_float(_pick(row, "pollutant_max", "max_value"))

            anomaly = avg_val < 0 or avg_val > _PHYSICAL_MAX_LIMITS.get(canonical_pol, 5000.0)
            if anomaly:
                bucket["has_anomalies"] = True

            bucket["readings"][canonical_pol] = CpcbPollutantReading(
                pollutant=canonical_pol,
                value=round(avg_val, 2),
                min_value=round(min_val, 2) if min_val is not None else None,
                max_value=round(max_val, 2) if max_val is not None else None,
                unit=default_unit,
                averaging_period="24h_or_latest_ogd",
                observed_at=obs_ts,
                anomaly_flag=anomaly,
            )

        out: list[CpcbStationRecord] = []
        for entry in grouped.values():
            obs_ts = entry["observed_at"]
            out.append(
                CpcbStationRecord(
                    station_id=entry["station_id"],
                    station_name=entry["station_name"],
                    city=entry["city"],
                    state=entry["state"],
                    country="IN",
                    latitude=entry["latitude"],
                    longitude=entry["longitude"],
                    agency="CPCB / State Pollution Control Board (data.gov.in OGD)",
                    source_kind="ground_observation",
                    provider=self.provider_name,
                    source_url=source_url,
                    observed_at=obs_ts,
                    freshness=evaluate_freshness(obs_ts, fresh_max_minutes=120, stale_max_minutes=720),
                    reported_official_aqi=entry["reported_official_aqi"],
                    dominant_pollutant=entry["dominant_pollutant"],
                    readings=entry["readings"],
                    has_anomalies=entry["has_anomalies"],
                )
            )
        return out
