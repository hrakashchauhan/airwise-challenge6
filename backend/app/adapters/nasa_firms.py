"""Optional NASA FIRMS satellite thermal hotspot detection adapter."""
from __future__ import annotations

import csv
import io
import logging
import math
from dataclasses import dataclass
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

logger = logging.getLogger("airwise.adapters.nasa_firms")
NASA_FIRMS_AREA_CSV = "https://firms.modaps.eosdis.nasa.gov/api/area/csv"
NASA_FIRMS_SOURCES = frozenset(
    {
        "VIIRS_SNPP_NRT",
        "VIIRS_NOAA20_NRT",
        "VIIRS_NOAA21_NRT",
        "MODIS_NRT",
        "VIIRS_SNPP_SP",
        "VIIRS_NOAA20_SP",
        "VIIRS_NOAA21_SP",
        "MODIS_SP",
    }
)
_MAX_RESPONSE_BYTES = 5 * 1024 * 1024
_MAX_CSV_ROWS = 10_000


@dataclass(frozen=True)
class FireHotspotRecord:
    hotspot_id: str
    latitude: float
    longitude: float
    acquired_at: datetime
    satellite: str
    instrument: str
    confidence: str
    frp_mw: float | None
    daynight: str | None
    source_kind: str
    freshness: str
    attribution: str


class NasaFirmsAdapter:
    """Optional NASA FIRMS satellite thermal hotspot context provider."""

    provider_name = "nasa_firms"

    def __init__(
        self,
        *,
        enabled: bool,
        map_key: str | None,
        source: str = "VIIRS_SNPP_NRT",
        timeout_seconds: float = 10.0,
        fresh_ttl_seconds: int = 1800,
        stale_ttl_seconds: int = 21600,
        http_transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._enabled = enabled
        self._map_key = (map_key or "").strip() or None
        normalized_source = (source or "").strip().upper()
        self._source = normalized_source if normalized_source in NASA_FIRMS_SOURCES else None
        self._timeout_seconds = timeout_seconds
        self._http_transport = http_transport
        self._cache: BoundedTTLCache[tuple[list[FireHotspotRecord], bool]] = BoundedTTLCache(
            max_entries=128,
            fresh_ttl_seconds=fresh_ttl_seconds,
            stale_ttl_seconds=stale_ttl_seconds,
        )
        self._breaker = ProviderCircuitBreaker(failure_threshold=3, cooldown_seconds=90.0)
        self._budget = GlobalRateBudget(max_calls=20, window_seconds=60.0)
        self._last_success_at: datetime | None = None
        self._last_fetch_was_truncated = False
        self._result_status: Literal["loading", "available", "stale", "unavailable"] = "loading"
        self._outcome: ProviderOutcome = "pending" if self.is_configured() else "disabled"
        self._authentication_rejected = False
        self._last_note: str = self._initial_note()

    def _initial_note(self) -> str:
        if not self._enabled:
            return "NASA FIRMS hotspot adapter disabled by configuration."
        if not self._map_key:
            return "NASA_FIRMS_MAP_KEY not configured."
        if not self._source:
            return "NASA FIRMS source is unsupported; choose a documented MODIS or VIIRS product."
        return f"Configured for NASA FIRMS {self._source} hotspot detections (non-causal context)."

    @property
    def source(self) -> str:
        """Selected, allowlisted FIRMS product; empty only for invalid config."""
        return self._source or ""

    @property
    def last_fetch_was_truncated(self) -> bool:
        """Whether the last area response exceeded its bounded result window."""
        return self._last_fetch_was_truncated

    def is_configured(self) -> bool:
        return self._enabled and bool(self._map_key and self._source)

    def health(self) -> AdapterHealth:
        if not self.is_configured():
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

    async def fetch_hotspots(
        self,
        *,
        bbox: tuple[float, float, float, float],
        days: int = 1,
        source: str | None = None,
        limit: int = 250,
    ) -> tuple[list[FireHotspotRecord], bool]:
        if not self._enabled:
            self._outcome = "disabled"
            raise UpstreamAdapterError("NASA_FIRMS_NOT_CONFIGURED", self._initial_note())

        selected_source = (source or self._source or "").strip().upper()
        if selected_source not in NASA_FIRMS_SOURCES:
            raise UpstreamAdapterError("NASA_FIRMS_INVALID_SOURCE", "NASA FIRMS source is not an allowlisted product.")
        if not self._map_key:
            self._outcome = "disabled"
            raise UpstreamAdapterError("NASA_FIRMS_NOT_CONFIGURED", self._initial_note())

        min_lon, min_lat, max_lon, max_lat = bbox
        clamped_days = min(max(1, days), 5)
        clamped_limit = min(max(1, limit), 250)
        cache_key = f"firms:{selected_source}:{round(min_lon,2)}:{round(min_lat,2)}:{round(max_lon,2)}:{round(max_lat,2)}:d{clamped_days}"
        fresh = await self._cache.get(cache_key, allow_stale=False)
        if fresh is not None:
            records, provider_truncated = fresh.value
            self._last_fetch_was_truncated = provider_truncated or len(records) > clamped_limit
            return records[:clamped_limit], False

        if self._breaker.is_open():
            stale = await self._cache.get(cache_key, allow_stale=True)
            if stale is not None:
                records, provider_truncated = stale.value
                self._last_fetch_was_truncated = provider_truncated or len(records) > clamped_limit
                self._result_status = "stale"
                self._outcome = "stale_cache"
                self._last_note = "Serving cached NASA FIRMS hotspot context while the upstream circuit is open."
                return records[:clamped_limit], True
            self._result_status = "unavailable"
            self._outcome = "provider_error"
            raise UpstreamAdapterError("UPSTREAM_CIRCUIT_OPEN", "NASA FIRMS circuit breaker open.")

        try:
            await self._budget.acquire_or_raise(self.provider_name)
        except APIError as exc:
            self._record_failure(exc.code)
            self._last_note = exc.message
            raise
        assert self._map_key
        area_expr = f"{round(min_lon, 3)},{round(min_lat, 3)},{round(max_lon, 3)},{round(max_lat, 3)}"
        url = f"{NASA_FIRMS_AREA_CSV}/{self._map_key}/{selected_source}/{area_expr}/{clamped_days}"
        client_kwargs: dict[str, Any] = {"timeout": httpx.Timeout(self._timeout_seconds)}
        if self._http_transport is not None:
            client_kwargs["transport"] = self._http_transport

        try:
            try:
                async with httpx.AsyncClient(**client_kwargs) as client:
                    response = await client.get(url)
            except httpx.TimeoutException as exc:
                self._record_failure("UPSTREAM_TIMEOUT", is_timeout=True)
                self._last_note = "NASA FIRMS request timed out."
                raise UpstreamAdapterError("UPSTREAM_TIMEOUT", self._last_note, is_timeout=True) from exc
            except httpx.HTTPError as exc:
                self._record_failure("UPSTREAM_NETWORK_ERROR")
                self._last_note = "NASA FIRMS request failed."
                raise UpstreamAdapterError("UPSTREAM_ERROR", self._last_note) from exc

            if response.status_code in (401, 403):
                self._record_failure("UPSTREAM_AUTH_ERROR", status_code=response.status_code)
                self._last_note = "NASA FIRMS rejected MAP_KEY."
                raise UpstreamAdapterError("UPSTREAM_AUTH_ERROR", self._last_note)
            if response.status_code >= 400:
                self._record_failure("UPSTREAM_HTTP_ERROR", status_code=response.status_code)
                self._last_note = f"NASA FIRMS returned HTTP {response.status_code}."
                raise UpstreamAdapterError("UPSTREAM_HTTP_ERROR", self._last_note)

            content_length = response.headers.get("Content-Length")
            if content_length and content_length.isdigit() and int(content_length) > _MAX_RESPONSE_BYTES:
                self._record_failure("UPSTREAM_RESPONSE_TOO_LARGE")
                self._last_note = "NASA FIRMS response exceeded the configured size limit."
                raise UpstreamAdapterError("UPSTREAM_RESPONSE_TOO_LARGE", self._last_note)
            if len(response.content) > _MAX_RESPONSE_BYTES:
                self._record_failure("UPSTREAM_RESPONSE_TOO_LARGE")
                self._last_note = "NASA FIRMS response exceeded the configured size limit."
                raise UpstreamAdapterError("UPSTREAM_RESPONSE_TOO_LARGE", self._last_note)

            records, provider_truncated = self._parse_csv_bounded(response.text)
            self._last_fetch_was_truncated = provider_truncated or len(records) > clamped_limit
            await self._cache.set(cache_key, (records, provider_truncated))
            self._breaker.record_success()
            self._last_success_at = datetime.now(timezone.utc)
            self._result_status = "available"
            self._outcome = "data" if records else "empty"
            self._authentication_rejected = False
            self._last_note = (
                f"Fetched {len(records)} NASA FIRMS {selected_source} satellite hotspot detections."
                + (" Bounded result window reached; coverage may be incomplete." if self._last_fetch_was_truncated else "")
            )
            emit_event(logger, logging.INFO, "source_fetch_succeeded", dependency=self.provider_name, status_code=200)
            return records[:clamped_limit], False
        except UpstreamAdapterError as exc:
            self._breaker.record_failure()
            self._record_failure(exc.code, is_timeout=exc.is_timeout)
            stale = await self._cache.get(cache_key, allow_stale=True)
            if stale is not None:
                records, provider_truncated = stale.value
                self._last_fetch_was_truncated = provider_truncated or len(records) > clamped_limit
                self._result_status = "stale"
                self._outcome = "stale_cache"
                self._last_note = "Serving cached NASA FIRMS hotspot context after upstream interruption."
                return records[:clamped_limit], True
            raise

    @staticmethod
    def _parse_csv(csv_text: str) -> list[FireHotspotRecord]:
        records, _ = NasaFirmsAdapter._parse_csv_bounded(csv_text)
        return records

    @staticmethod
    def _parse_csv_bounded(csv_text: str) -> tuple[list[FireHotspotRecord], bool]:
        stripped = (csv_text or "").lstrip("\ufeff").strip()
        if not stripped:
            raise UpstreamAdapterError("UPSTREAM_INVALID_SCHEMA", "NASA FIRMS returned an empty CSV response.")
        reader = csv.DictReader(io.StringIO(stripped))
        required_headers = {"latitude", "longitude", "acq_date", "acq_time", "satellite", "instrument"}
        reader.fieldnames = [str(header or "").strip().lower() for header in (reader.fieldnames or [])]
        headers = set(reader.fieldnames)
        if not required_headers.issubset(headers):
            lowered = stripped[:256].lower()
            if "invalid" in lowered or "map_key" in lowered or "map key" in lowered:
                raise UpstreamAdapterError("UPSTREAM_AUTH_ERROR", "NASA FIRMS rejected MAP_KEY.")
            raise UpstreamAdapterError("UPSTREAM_INVALID_SCHEMA", "NASA FIRMS CSV is missing required detection columns.")
        out: list[FireHotspotRecord] = []
        rows_seen = 0
        truncated = False
        for idx, row in enumerate(reader):
            if idx >= _MAX_CSV_ROWS:
                truncated = True
                break
            rows_seen += 1
            try:
                lat = float(row.get("latitude", ""))
                lon = float(row.get("longitude", ""))
            except ValueError:
                continue
            if not (math.isfinite(lat) and math.isfinite(lon) and -90 <= lat <= 90 and -180 <= lon <= 180):
                continue

            acq_date = (row.get("acq_date") or "").strip()
            raw_acq_time = (row.get("acq_time") or "").strip()
            if not raw_acq_time.isdigit() or len(raw_acq_time) > 4:
                continue
            acq_time = raw_acq_time.zfill(4)
            try:
                dt = datetime.strptime(f"{acq_date} {acq_time}", "%Y-%m-%d %H%M").replace(tzinfo=timezone.utc)
            except ValueError:
                continue

            frp: float | None = None
            raw_frp = (row.get("frp") or "").strip()
            if raw_frp:
                try:
                    parsed = float(raw_frp)
                    if math.isfinite(parsed) and parsed >= 0:
                        frp = round(parsed, 2)
                except ValueError:
                    pass

            sat = (row.get("satellite") or "").strip() or "unreported"
            inst = (row.get("instrument") or "").strip() or "unreported"
            conf = (row.get("confidence") or "").strip() or "unreported"
            dn = (row.get("daynight") or "").strip() or None
            out.append(
                FireHotspotRecord(
                    hotspot_id=f"firms:{acq_date}:{acq_time}:{round(lat,3)}:{round(lon,3)}:{idx}",
                    latitude=round(lat, 5),
                    longitude=round(lon, 5),
                    acquired_at=dt,
                    satellite=sat,
                    instrument=inst,
                    confidence=conf,
                    frp_mw=frp,
                    daynight=dn,
                    source_kind="satellite_detection",
                    freshness=evaluate_freshness(dt, fresh_max_minutes=360, stale_max_minutes=2880),
                    attribution="NASA FIRMS satellite thermal detection only; not air-pollution causality",
                )
            )
        if rows_seen and not out:
            raise UpstreamAdapterError("UPSTREAM_INVALID_SCHEMA", "NASA FIRMS CSV contained no valid detection rows.")
        return out, truncated
