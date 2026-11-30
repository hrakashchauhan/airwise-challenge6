"""Place geocoding (Nominatim 1 req/s + local preset index) and spatial boundary provenance adapter."""
from __future__ import annotations

import logging
import math
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

import httpx

from app.adapters.base import (
    AdapterHealth,
    BoundedTTLCache,
    GlobalRateBudget,
    haversine_km,
)
from app.adapters.open_meteo_cams import UpstreamAdapterError
from app.data.city_presets import load_city_presets
from app.errors import APIError
from app.logging_utils import emit_event

logger = logging.getLogger("airwise.adapters.geocoder")

OSM_ODBL_ATTRIBUTION = "© OpenStreetMap contributors (ODbL)"
GEOBOUNDARIES_ATTRIBUTION = "geoBoundaries ADM boundaries (CC BY 4.0)"


@dataclass(frozen=True)
class GeocodedPlace:
    display_name: str
    short_name: str
    latitude: float
    longitude: float
    country_code: str | None
    admin_area: str | None
    provider: str
    attribution: str
    source_kind: str


class PlacesGeocoderAdapter:
    """Rate-limited place lookup and reverse geocoding without autocomplete hammering."""

    provider_name = "nominatim_geocoder"

    def __init__(
        self,
        *,
        provider: str = "nominatim",
        base_url: str = "https://nominatim.openstreetmap.org",
        user_agent: str = "AIRWISE-Platform/1.0 (https://airwise.local)",
        timeout_seconds: float = 8.0,
        http_transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._provider = provider
        self._base_url = base_url.rstrip("/")
        self._user_agent = user_agent
        self._timeout_seconds = timeout_seconds
        self._http_transport = http_transport
        self._budget = GlobalRateBudget(max_calls=1, window_seconds=1.1)
        self._cache: BoundedTTLCache[list[GeocodedPlace]] = BoundedTTLCache(
            max_entries=256,
            fresh_ttl_seconds=86400,
            stale_ttl_seconds=259200,
        )
        self._last_success_at: datetime | None = None
        self._last_note: str = f"Geocoder provider configured as '{provider}' (OSM/ODbL attribution preserved)."

    def health(self) -> AdapterHealth:
        if self._provider == "local_index":
            return AdapterHealth(
                provider=self.provider_name,
                status="available",
                last_success_at=self._last_success_at,
                note="Local preset geocoder active (offline mode).",
            )
        return AdapterHealth(
            provider=self.provider_name,
            status="available" if self._last_success_at else "loading",
            last_success_at=self._last_success_at,
            note=self._last_note,
        )

    async def search_places(self, query: str, *, limit: int = 5) -> list[GeocodedPlace]:
        cleaned = query.strip()
        if len(cleaned) < 2:
            raise APIError(422, "VALIDATION_ERROR", "Place search query must contain at least 2 characters.")

        clamped_limit = min(max(1, limit), 8)
        cache_key = f"search:{self._provider}:{cleaned.lower()}:{clamped_limit}"
        cached = await self._cache.get(cache_key, allow_stale=False)
        if cached is not None:
            return cached.value

        local_matches = self._search_local_presets(cleaned, limit=clamped_limit)
        if self._provider == "local_index":
            await self._cache.set(cache_key, local_matches)
            return local_matches

        await self._budget.acquire_or_raise(self.provider_name)
        client_kwargs: dict[str, Any] = {"timeout": httpx.Timeout(self._timeout_seconds)}
        if self._http_transport is not None:
            client_kwargs["transport"] = self._http_transport

        try:
            async with httpx.AsyncClient(**client_kwargs) as client:
                response = await client.get(
                    f"{self._base_url}/search",
                    headers={"User-Agent": self._user_agent, "Accept": "application/json"},
                    params={
                        "q": cleaned,
                        "format": "jsonv2",
                        "addressdetails": 1,
                        "limit": clamped_limit,
                    },
                )
            if response.status_code == 429 or response.status_code >= 500:
                if local_matches:
                    return local_matches
                raise UpstreamAdapterError("UPSTREAM_HTTP_ERROR", f"Nominatim returned HTTP {response.status_code}.")
            if response.status_code >= 400:
                raise UpstreamAdapterError("UPSTREAM_BAD_RESPONSE", f"Nominatim rejected query HTTP {response.status_code}.")

            rows = response.json()
            if not isinstance(rows, list):
                raise UpstreamAdapterError("UPSTREAM_INVALID_SCHEMA", "Nominatim search did not return a list.")

            results: list[GeocodedPlace] = []
            for row in rows:
                parsed = self._parse_nominatim_row(row)
                if parsed is not None:
                    results.append(parsed)
            if not results and local_matches:
                results = local_matches
            await self._cache.set(cache_key, results)
            self._last_success_at = datetime.now(timezone.utc)
            self._last_note = f"Nominatim returned {len(results)} place matches."
            emit_event(logger, logging.INFO, "source_fetch_succeeded", dependency=self.provider_name, status_code=200)
            return results
        except UpstreamAdapterError:
            if local_matches:
                return local_matches
            raise
        except httpx.HTTPError as exc:
            if local_matches:
                return local_matches
            raise UpstreamAdapterError("UPSTREAM_ERROR", "Nominatim geocoding request failed.") from exc

    async def reverse_geocode(self, *, latitude: float, longitude: float) -> GeocodedPlace:
        cache_key = f"rev:{self._provider}:{round(latitude,2)}:{round(longitude,2)}"
        cached = await self._cache.get(cache_key, allow_stale=False)
        if cached is not None and cached.value:
            return cached.value[0]

        local = self._nearest_local_preset(latitude, longitude)
        if self._provider == "local_index":
            await self._cache.set(cache_key, [local])
            return local

        await self._budget.acquire_or_raise(self.provider_name)
        client_kwargs: dict[str, Any] = {"timeout": httpx.Timeout(self._timeout_seconds)}
        if self._http_transport is not None:
            client_kwargs["transport"] = self._http_transport

        try:
            async with httpx.AsyncClient(**client_kwargs) as client:
                response = await client.get(
                    f"{self._base_url}/reverse",
                    headers={"User-Agent": self._user_agent, "Accept": "application/json"},
                    params={
                        "lat": round(latitude, 5),
                        "lon": round(longitude, 5),
                        "format": "jsonv2",
                        "zoom": 11,
                        "addressdetails": 1,
                    },
                )
            if response.status_code >= 400:
                await self._cache.set(cache_key, [local])
                return local
            row = response.json()
            parsed = self._parse_nominatim_row(row) or local
            await self._cache.set(cache_key, [parsed])
            self._last_success_at = datetime.now(timezone.utc)
            return parsed
        except httpx.HTTPError:
            return local

    @staticmethod
    def _parse_nominatim_row(row: Any) -> GeocodedPlace | None:
        if not isinstance(row, dict):
            return None
        try:
            lat = float(row.get("lat", ""))
            lon = float(row.get("lon", ""))
        except ValueError:
            return None
        if not (math.isfinite(lat) and math.isfinite(lon) and -90 <= lat <= 90 and -180 <= lon <= 180):
            return None
        display = str(row.get("display_name") or "").strip()
        if not display:
            return None
        address = row.get("address") or {}
        short = (
            address.get("city")
            or address.get("town")
            or address.get("state_district")
            or address.get("state")
            or display.split(",")[0]
        )
        country_code = str(address.get("country_code") or "").upper() or None
        admin_area = str(address.get("state") or address.get("county") or "").strip() or None
        return GeocodedPlace(
            display_name=display,
            short_name=str(short).strip(),
            latitude=round(lat, 5),
            longitude=round(lon, 5),
            country_code=country_code,
            admin_area=admin_area,
            provider="nominatim",
            attribution=OSM_ODBL_ATTRIBUTION,
            source_kind="spatial_context",
        )

    @staticmethod
    def _search_local_presets(query: str, *, limit: int) -> list[GeocodedPlace]:
        needle = query.lower()
        matches: list[GeocodedPlace] = []
        for preset in load_city_presets():
            display = f"{preset.city}, {preset.state}, India"
            if needle in preset.city.lower() or needle in preset.state.lower():
                matches.append(
                    GeocodedPlace(
                        display_name=display,
                        short_name=preset.city,
                        latitude=preset.latitude,
                        longitude=preset.longitude,
                        country_code="IN",
                        admin_area=preset.state,
                        provider="local_index",
                        attribution="Curated AIRWISE city preset index",
                        source_kind="spatial_context",
                    )
                )
        return matches[:limit]

    @staticmethod
    def _nearest_local_preset(latitude: float, longitude: float) -> GeocodedPlace:
        presets = load_city_presets()
        nearest = min(presets, key=lambda c: haversine_km(latitude, longitude, c.latitude, c.longitude))
        dist = haversine_km(latitude, longitude, nearest.latitude, nearest.longitude)
        if dist <= 30.0:
            name = f"{nearest.city}, {nearest.state}, India"
            short = nearest.city
            admin = nearest.state
            country = "IN"
        else:
            name = f"Selected coordinates ({latitude:.2f}, {longitude:.2f})"
            short = name
            admin = None
            country = None
        return GeocodedPlace(
            display_name=name,
            short_name=short,
            latitude=round(latitude, 5),
            longitude=round(longitude, 5),
            country_code=country,
            admin_area=admin,
            provider="local_index",
            attribution="Coarse coordinate resolution",
            source_kind="spatial_context",
        )
