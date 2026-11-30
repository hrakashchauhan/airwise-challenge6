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
    evaluate_freshness,
)
from app.adapters.open_meteo_cams import UpstreamAdapterError
from app.logging_utils import emit_event

logger = logging.getLogger("airwise.adapters.nasa_firms")
NASA_FIRMS_AREA_CSV = "https://firms.modaps.eosdis.nasa.gov/api/area/csv"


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
        timeout_seconds: float = 10.0,
        fresh_ttl_seconds: int = 1800,
        stale_ttl_seconds: int = 21600,
        http_transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._enabled = enabled
        self._map_key = (map_key or "").strip() or None
        self._timeout_seconds = timeout_seconds
        self._http_transport = http_transport
        self._cache: BoundedTTLCache[list[FireHotspotRecord]] = BoundedTTLCache(
            max_entries=128,
            fresh_ttl_seconds=fresh_ttl_seconds,
            stale_ttl_seconds=stale_ttl_seconds,
        )
        self._breaker = ProviderCircuitBreaker(failure_threshold=3, cooldown_seconds=90.0)
        self._budget = GlobalRateBudget(max_calls=20, window_seconds=60.0)
        self._last_success_at: datetime | None = None
        self._result_status: Literal["loading", "available", "stale", "unavailable"] = "loading"
        self._last_note: str = self._initial_note()

    def _initial_note(self) -> str:
        if not self._enabled:
            return "NASA FIRMS hotspot adapter disabled by configuration."
        if not self._map_key:
            return "NASA_FIRMS_MAP_KEY not configured."
        return "Configured for NASA FIRMS VIIRS NRT hotspot detections (non-causal context)."

    def is_configured(self) -> bool:
        return self._enabled and bool(self._map_key)

    def health(self) -> AdapterHealth:
        if not self.is_configured():
            return AdapterHealth(provider=self.provider_name, status="disabled", last_success_at=self._last_success_at, note=self._last_note)
        if self._breaker.is_open() and self._result_status != "stale":
            return AdapterHealth(provider=self.provider_name, status="unavailable", last_success_at=self._last_success_at, note=self._last_note)
        return AdapterHealth(
            provider=self.provider_name,
            status=self._result_status,
            last_success_at=self._last_success_at,
            note=self._last_note,
        )

    async def fetch_hotspots(
        self,
        *,
        bbox: tuple[float, float, float, float],
        days: int = 1,
        source: str = "VIIRS_SNPP_NRT",
        limit: int = 250,
    ) -> tuple[list[FireHotspotRecord], bool]:
        if not self.is_configured():
            raise UpstreamAdapterError("NASA_FIRMS_NOT_CONFIGURED", self._initial_note())

        min_lon, min_lat, max_lon, max_lat = bbox
        clamped_days = min(max(1, days), 5)
        cache_key = f"firms:{source}:{round(min_lon,2)}:{round(min_lat,2)}:{round(max_lon,2)}:{round(max_lat,2)}:d{clamped_days}"
        fresh = await self._cache.get(cache_key, allow_stale=False)
        if fresh is not None:
            return fresh.value[:limit], False

        if self._breaker.is_open():
            stale = await self._cache.get(cache_key, allow_stale=True)
            if stale is not None:
                self._result_status = "stale"
                self._last_note = "Serving cached NASA FIRMS hotspot context while the upstream circuit is open."
                return stale.value[:limit], True
            self._result_status = "unavailable"
            raise UpstreamAdapterError("UPSTREAM_CIRCUIT_OPEN", "NASA FIRMS circuit breaker open.")

        await self._budget.acquire_or_raise(self.provider_name)
        assert self._map_key
        area_expr = f"{round(min_lon, 3)},{round(min_lat, 3)},{round(max_lon, 3)},{round(max_lat, 3)}"
        url = f"{NASA_FIRMS_AREA_CSV}/{self._map_key}/{source}/{area_expr}/{clamped_days}"
        client_kwargs: dict[str, Any] = {"timeout": httpx.Timeout(self._timeout_seconds)}
        if self._http_transport is not None:
            client_kwargs["transport"] = self._http_transport

        try:
            try:
                async with httpx.AsyncClient(**client_kwargs) as client:
                    response = await client.get(url)
            except httpx.TimeoutException as exc:
                self._last_note = "NASA FIRMS request timed out."
                raise UpstreamAdapterError("UPSTREAM_TIMEOUT", self._last_note, is_timeout=True) from exc
            except httpx.HTTPError as exc:
                self._last_note = "NASA FIRMS request failed."
                raise UpstreamAdapterError("UPSTREAM_ERROR", self._last_note) from exc

            if response.status_code in (401, 403):
                self._last_note = "NASA FIRMS rejected MAP_KEY."
                raise UpstreamAdapterError("UPSTREAM_AUTH_ERROR", self._last_note)
            if response.status_code >= 400:
                self._last_note = f"NASA FIRMS returned HTTP {response.status_code}."
                raise UpstreamAdapterError("UPSTREAM_HTTP_ERROR", self._last_note)

            records = self._parse_csv(response.text)
            await self._cache.set(cache_key, records)
            self._breaker.record_success()
            self._last_success_at = datetime.now(timezone.utc)
            self._result_status = "available"
            self._last_note = f"Fetched {len(records)} NASA FIRMS satellite hotspot detections."
            emit_event(logger, logging.INFO, "source_fetch_succeeded", dependency=self.provider_name, status_code=200)
            return records[:limit], False
        except UpstreamAdapterError:
            self._breaker.record_failure()
            self._result_status = "unavailable"
            stale = await self._cache.get(cache_key, allow_stale=True)
            if stale is not None:
                self._result_status = "stale"
                self._last_note = "Serving cached NASA FIRMS hotspot context after upstream interruption."
                return stale.value[:limit], True
            raise

    @staticmethod
    def _parse_csv(csv_text: str) -> list[FireHotspotRecord]:
        stripped = (csv_text or "").strip()
        if not stripped or "invalid" in stripped[:80].lower():
            return []
        reader = csv.DictReader(io.StringIO(stripped))
        out: list[FireHotspotRecord] = []
        for idx, row in enumerate(reader):
            try:
                lat = float(row.get("latitude", ""))
                lon = float(row.get("longitude", ""))
            except ValueError:
                continue
            if not (math.isfinite(lat) and math.isfinite(lon) and -90 <= lat <= 90 and -180 <= lon <= 180):
                continue

            acq_date = (row.get("acq_date") or "").strip()
            acq_time = (row.get("acq_time") or "0000").strip().zfill(4)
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

            sat = (row.get("satellite") or "VIIRS").strip()
            inst = (row.get("instrument") or "VIIRS").strip()
            conf = (row.get("confidence") or "nominal").strip()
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
                    attribution="NASA FIRMS NRT (satellite thermal hotspot detection only; not air-pollution causality)",
                )
            )
        return out
