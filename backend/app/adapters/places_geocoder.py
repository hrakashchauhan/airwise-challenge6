"""Place geocoding (Nominatim 1 req/s + local preset index) and spatial boundary provenance adapter."""
from __future__ import annotations

import logging
import math
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

import httpx

from app.adapters.base import (
    AdapterHealth,
    BoundedTTLCache,
    GlobalRateBudget,
    ProviderOutcome,
    classify_provider_failure,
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
        self._outcome: ProviderOutcome = "pending"
        self._last_note: str = f"Geocoder provider configured as '{provider}' (OSM/ODbL attribution preserved)."

    def _record_failure(
        self,
        code: str,
        *,
        status_code: int | None = None,
        is_timeout: bool = False,
    ) -> None:
        self._outcome = classify_provider_failure(code, status_code=status_code, is_timeout=is_timeout)
        self._last_note = f"Nominatim request failed ({code}); coarse local city fallback may be used."

    def health(self) -> AdapterHealth:
        if self._provider == "local_index":
            return AdapterHealth(
                provider=self.provider_name,
                status="available",
                last_success_at=self._last_success_at,
                note="Local preset geocoder active (offline mode).",
                outcome="data",
            )
        return AdapterHealth(
            provider=self.provider_name,
            status=(
                "unavailable"
                if self._outcome not in {"pending", "data", "empty"}
                else "available"
                if self._outcome in {"data", "empty"}
                else "loading"
            ),
            last_success_at=self._last_success_at,
            note=self._last_note,
            outcome=self._outcome,
        )

    @staticmethod
    def _city_query_params(query: str, *, limit: int) -> tuple[str, dict[str, Any]]:
        """Build a city/state-only India query; never forward address-like text to Nominatim."""
        cleaned = " ".join(query.split())
        if len(cleaned) < 2:
            raise APIError(422, "VALIDATION_ERROR", "Place search query must contain at least 2 characters.")
        address_terms = re.compile(
            r"\b(?:street|st\.?|road|rd\.?|lane|ln\.?|house|flat|apartment|apt\.?|building|"
            r"postcode|pincode|pin\s*code|sector|block|floor|unit|gali|marg)\b",
            re.IGNORECASE,
        )
        if len(cleaned) > 80 or any(char.isdigit() for char in cleaned) or "@" in cleaned or address_terms.search(cleaned):
            raise APIError(
                422,
                "VALIDATION_ERROR",
                "Search by Indian city or state only; street-level addresses are not sent to the geocoder.",
            )

        parts = [part.strip() for part in cleaned.split(",") if part.strip()]
        if not parts or len(parts) > 2:
            raise APIError(422, "VALIDATION_ERROR", "Search by one Indian city or state, optionally followed by its state.")

        states = {preset.state.casefold() for preset in load_city_presets()}
        params: dict[str, Any] = {
            "format": "jsonv2",
            "addressdetails": 1,
            "limit": min(max(1, limit), 8),
            "countrycodes": "in",
        }
        if len(parts) == 1 and parts[0].casefold() in states:
            params.update({"state": parts[0], "featureType": "state"})
        else:
            params.update({"city": parts[0], "featureType": "city"})
            if len(parts) == 2:
                params["state"] = parts[1]
        return cleaned, params

    async def search_places(self, query: str, *, limit: int = 5) -> list[GeocodedPlace]:
        cleaned, search_params = self._city_query_params(query, limit=limit)

        clamped_limit = min(max(1, limit), 8)
        cache_key = f"search:{self._provider}:{cleaned.lower()}:{clamped_limit}"
        cached = await self._cache.get(cache_key, allow_stale=False)
        if cached is not None:
            return cached.value

        local_matches = self._search_local_presets(cleaned, limit=clamped_limit)
        if self._provider == "local_index":
            await self._cache.set(cache_key, local_matches)
            return local_matches

        try:
            await self._budget.acquire_or_raise(self.provider_name)
        except APIError as exc:
            self._record_failure("UPSTREAM_RATE_LIMITED", status_code=429)
            if local_matches:
                await self._cache.set(cache_key, local_matches)
                return local_matches
            raise
        client_kwargs: dict[str, Any] = {"timeout": httpx.Timeout(self._timeout_seconds)}
        if self._http_transport is not None:
            client_kwargs["transport"] = self._http_transport

        try:
            async with httpx.AsyncClient(**client_kwargs) as client:
                response = await client.get(
                    f"{self._base_url}/search",
                    headers={"User-Agent": self._user_agent, "Accept": "application/json"},
                    params=search_params,
                )
            if response.status_code == 429 or response.status_code >= 500:
                self._record_failure(
                    "UPSTREAM_RATE_LIMITED" if response.status_code == 429 else "UPSTREAM_HTTP_ERROR",
                    status_code=response.status_code,
                )
                if local_matches:
                    await self._cache.set(cache_key, local_matches)
                    return local_matches
                raise UpstreamAdapterError("UPSTREAM_HTTP_ERROR", f"Nominatim returned HTTP {response.status_code}.")
            if response.status_code >= 400:
                self._record_failure("UPSTREAM_BAD_RESPONSE", status_code=response.status_code)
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
            self._outcome = "data" if results else "empty"
            self._last_note = f"Nominatim returned {len(results)} place matches."
            emit_event(logger, logging.INFO, "source_fetch_succeeded", dependency=self.provider_name, status_code=200)
            return results
        except UpstreamAdapterError as exc:
            if self._outcome == "pending":
                self._record_failure(exc.code)
            if local_matches:
                await self._cache.set(cache_key, local_matches)
                return local_matches
            raise
        except httpx.HTTPError as exc:
            code = "UPSTREAM_TIMEOUT" if isinstance(exc, httpx.TimeoutException) else "UPSTREAM_NETWORK_ERROR"
            self._record_failure(code, is_timeout=isinstance(exc, httpx.TimeoutException))
            if local_matches:
                await self._cache.set(cache_key, local_matches)
                return local_matches
            raise UpstreamAdapterError(code, "Nominatim geocoding request failed.") from exc
        except ValueError as exc:
            self._record_failure("UPSTREAM_INVALID_JSON")
            if local_matches:
                await self._cache.set(cache_key, local_matches)
                return local_matches
            raise UpstreamAdapterError("UPSTREAM_INVALID_JSON", "Nominatim returned invalid JSON.") from exc

    async def reverse_geocode(self, *, latitude: float, longitude: float) -> GeocodedPlace:
        if (
            not math.isfinite(latitude)
            or not math.isfinite(longitude)
            or latitude < -90.0
            or latitude > 90.0
            or longitude < -180.0
            or longitude > 180.0
        ):
            raise APIError(422, "INVALID_COORDINATES", "Coordinates must be finite WGS84 latitude/longitude values.")

        # Keep the reverse lookup aligned with its cache cell. Coordinates are
        # deliberately coarsened before leaving AIRWISE; this endpoint only
        # needs a city/administrative label, not a household location.
        provider_latitude = round(latitude, 2)
        provider_longitude = round(longitude, 2)
        cache_key = f"rev:{self._provider}:{provider_latitude:.2f}:{provider_longitude:.2f}"
        cached = await self._cache.get(cache_key, allow_stale=False)
        if cached is not None and cached.value:
            return cached.value[0]

        local = self._nearest_local_preset(latitude, longitude)
        if self._provider == "local_index":
            await self._cache.set(cache_key, [local])
            return local

        try:
            await self._budget.acquire_or_raise(self.provider_name)
        except APIError:
            self._record_failure("UPSTREAM_RATE_LIMITED", status_code=429)
            await self._cache.set(cache_key, [local])
            return local
        client_kwargs: dict[str, Any] = {"timeout": httpx.Timeout(self._timeout_seconds)}
        if self._http_transport is not None:
            client_kwargs["transport"] = self._http_transport

        try:
            async with httpx.AsyncClient(**client_kwargs) as client:
                response = await client.get(
                    f"{self._base_url}/reverse",
                    headers={"User-Agent": self._user_agent, "Accept": "application/json"},
                    params={
                        "lat": provider_latitude,
                        "lon": provider_longitude,
                        "format": "jsonv2",
                        "zoom": 11,
                        "addressdetails": 1,
                    },
                )
            if response.status_code >= 400:
                self._record_failure(
                    "UPSTREAM_RATE_LIMITED" if response.status_code == 429 else "UPSTREAM_HTTP_ERROR",
                    status_code=response.status_code,
                )
                await self._cache.set(cache_key, [local])
                return local
            row = response.json()
            parsed = self._parse_nominatim_row(row) or local
            await self._cache.set(cache_key, [parsed])
            self._last_success_at = datetime.now(timezone.utc)
            self._outcome = "data" if parsed.provider == "nominatim" else "empty"
            self._last_note = "Nominatim reverse geocoding succeeded." if parsed.provider == "nominatim" else "Nominatim returned no place; coarse local fallback used."
            return parsed
        except (httpx.HTTPError, ValueError, TypeError) as exc:
            code = (
                "UPSTREAM_TIMEOUT"
                if isinstance(exc, httpx.TimeoutException)
                else "UPSTREAM_INVALID_JSON"
                if isinstance(exc, ValueError)
                else "UPSTREAM_NETWORK_ERROR"
            )
            self._record_failure(code, is_timeout=isinstance(exc, httpx.TimeoutException))
            await self._cache.set(cache_key, [local])
            return local

    @staticmethod
    def _parse_nominatim_row(row: Any) -> GeocodedPlace | None:
        if not isinstance(row, dict):
            return None
        try:
            lat = float(row.get("lat", ""))
            lon = float(row.get("lon", ""))
        except (TypeError, ValueError, OverflowError):
            return None
        if not (math.isfinite(lat) and math.isfinite(lon) and -90 <= lat <= 90 and -180 <= lon <= 180):
            return None
        display = str(row.get("display_name") or "").strip()
        if not display:
            return None
        raw_address = row.get("address")
        address = raw_address if isinstance(raw_address, dict) else {}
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
            # Delhi is commonly searched as "New Delhi". Keep that standard
            # alias available in offline mode and during Nominatim outages.
            city_terms = {preset.city.lower()}
            if preset.city.casefold() == "delhi":
                city_terms.add("new delhi")
            if any(needle in term for term in city_terms) or needle in preset.state.lower():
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
