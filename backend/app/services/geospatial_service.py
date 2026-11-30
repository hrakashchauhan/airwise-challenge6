"""Geospatial map configuration, viewport station clustering, weather/fire context, coverage, and geocoding."""
from __future__ import annotations

import logging
import asyncio
from collections import defaultdict

from app.adapters.base import parse_and_validate_bbox
from app.adapters.data_gov_cpcb import CpcbOgdAdapter
from app.adapters.imd_weather import ImdWeatherAdapter
from app.adapters.nasa_firms import NasaFirmsAdapter
from app.adapters.open_meteo_weather import OpenMeteoWeatherAdapter
from app.adapters.openaq_v3 import OpenAQLocationRecord, OpenAQv3Adapter
from app.adapters.places_geocoder import GEOBOUNDARIES_ATTRIBUTION, OSM_ODBL_ATTRIBUTION, PlacesGeocoderAdapter
from app.config import Settings
from app.errors import APIError
from app.schemas.api import (
    BoundaryCoverageSummary,
    CoverageAreaResponse,
    FireHotspotItem,
    FireHotspotsResponse,
    LocationInfo,
    MapClusterItem,
    MapConfigResponse,
    MapContextResponse,
    MapLayerDescriptor,
    MapStationItem,
    MapStationsResponse,
    MapTileConfig,
    PlaceSearchItem,
    PlaceSearchResponse,
    StationDetailResponse,
    StationObservationsResponse,
    StationSeriesPoint,
    WeatherContextResponse,
    WeatherContextSnapshot,
)
from app.services.air_service import cpcb_record_to_map_station, openaq_record_to_map_station
from app.adapters.open_meteo_cams import UpstreamAdapterError
from app.logging_utils import emit_event

_TILE_ATTRIBUTIONS = {
    "osm_standard": OSM_ODBL_ATTRIBUTION,
    "carto_positron": "© OpenStreetMap contributors (ODbL), © CARTO",
    "custom": "Custom tile attribution configured on server",
}


class GeospatialService:
    """Geospatial orchestrator handling map layers, station bbox queries, context overlays, and places."""

    def __init__(
        self,
        *,
        settings: Settings,
        cpcb_adapter: CpcbOgdAdapter,
        openaq_adapter: OpenAQv3Adapter,
        weather_adapter: OpenMeteoWeatherAdapter,
        imd_weather_adapter: ImdWeatherAdapter,
        firms_adapter: NasaFirmsAdapter,
        geocoder_adapter: PlacesGeocoderAdapter,
        logger: logging.Logger,
    ) -> None:
        self._settings = settings
        self._cpcb = cpcb_adapter
        self._openaq = openaq_adapter
        self._weather = weather_adapter
        self._imd_weather = imd_weather_adapter
        self._firms = firms_adapter
        self._geocoder = geocoder_adapter
        self._logger = logger

    def get_map_config(self) -> MapConfigResponse:
        provider = self._settings.map_tile_provider
        tile_url = self._settings.map_tile_url
        if provider == "carto_positron" and "openstreetmap.org" in tile_url:
            tile_url = "https://{s}.basemaps.cartocdn.com/light_all/{z}/{x}/{y}{r}.png"
        basemap = MapTileConfig(
            provider=provider,
            tile_url=tile_url,
            style_url=self._settings.map_style_url or None,
            attribution=_TILE_ATTRIBUTIONS.get(provider, OSM_ODBL_ATTRIBUTION),
            geocoder_provider=self._settings.geocoder_provider,
            geocoder_attribution=OSM_ODBL_ATTRIBUTION,
        )
        layers = [
            MapLayerDescriptor(
                layer_id="ground_stations",
                label="Measured Air Monitoring Stations",
                source_kind="ground_observation",
                default_enabled=True,
                available=self._cpcb.is_configured() or self._openaq.is_configured(),
                attribution="CPCB / data.gov.in OGD and OpenAQ v3 station contributors",
                note="Ground-measured station readings separated strictly by agency and sensor type.",
            ),
            MapLayerDescriptor(
                layer_id="reported_official_aqi",
                label="India CPCB Official NAQI Stations",
                source_kind="reported_official_aqi",
                default_enabled=False,
                available=self._cpcb.is_configured(),
                attribution="CPCB / State Pollution Control Boards via data.gov.in OGD",
                note="Official CPCB AQI only where 16h/8h rules & >=3 pollutants qualify.",
            ),
            MapLayerDescriptor(
                layer_id="forecast_grid",
                label="Atmospheric Model Forecast Grid (CAMS)",
                source_kind="model_forecast",
                default_enabled=False,
                available=(
                    self._settings.airwise_enable_cams_forecast
                    and self._settings.airwise_open_meteo_non_commercial_confirmed
                ),
                attribution="Open-Meteo Air Quality API / Copernicus CAMS Global (non-commercial)",
                note="Coarse ~45 km modelled surface estimates; never direct ground measurements.",
            ),
            MapLayerDescriptor(
                layer_id="weather_context",
                label="Wind & Meteorology Dispersal Context",
                source_kind="weather_context",
                default_enabled=False,
                available=self._weather.is_configured() or self._imd_weather.is_configured(),
                attribution="IMD station observations or Open-Meteo model weather context",
                note="The response identifies the selected provider and distinguishes station conditions from model-grid context.",
            ),
            MapLayerDescriptor(
                layer_id="fire_hotspots",
                label="Satellite Thermal Hotspots (NASA FIRMS)",
                source_kind="satellite_detection",
                default_enabled=False,
                available=self._firms.is_configured(),
                attribution=f"NASA FIRMS {getattr(self._firms, 'source', 'VIIRS_SNPP_NRT')} detections",
                note=(
                    f"{getattr(self._firms, 'source', 'VIIRS_SNPP_NRT')} satellite thermal detections only; "
                    "does not confirm local air pollution causality."
                ),
            ),
            MapLayerDescriptor(
                layer_id="admin_boundaries",
                label="Administrative Boundaries & OSM Spatial Context",
                source_kind="spatial_context",
                default_enabled=True,
                available=True,
                attribution=f"{GEOBOUNDARIES_ATTRIBUTION}; {OSM_ODBL_ATTRIBUTION}",
                note="Administrative areas for spatial reference.",
            ),
        ]
        return MapConfigResponse(
            basemap=basemap,
            default_center=LocationInfo(latitude=22.9734, longitude=78.6569, display_name="India"),
            default_zoom=5,
            layers=layers,
        )

    async def get_map_stations(
        self,
        *,
        bbox_str: str,
        zoom: int = 10,
        provider: str | None = None,
        pollutant: str | None = None,
        limit: int = 150,
    ) -> MapStationsResponse:
        bbox = parse_and_validate_bbox(bbox_str, max_lon_span=35.0, max_lat_span=35.0)
        stations: list[MapStationItem] = []
        sources_queried: list[str] = []
        limitations: list[str] = []
        any_stale = False

        want_cpcb = provider in (None, "", "all", "cpcb_ogd")
        want_openaq = provider in (None, "", "all", "openaq_v3")
        center_lat = (bbox[1] + bbox[3]) / 2
        center_lon = (bbox[0] + bbox[2]) / 2

        async def load_cpcb() -> tuple[list[MapStationItem], bool, list[str]]:
            cpcb_rows, stale = await self._cpcb.fetch_stations(bbox=bbox, limit=min(limit, 300))
            located_rows = [row for row in cpcb_rows if row.latitude is not None and row.longitude is not None]
            out = [cpcb_record_to_map_station(row) for row in located_rows]
            notes: list[str] = []
            if len(located_rows) < len(cpcb_rows):
                notes.append("CPCB station records without verified coordinates were omitted from the map.")
            if self._cpcb.last_fetch_was_truncated:
                notes.append("CPCB query reached its bounded raw-record window; stations outside that window may be omitted.")
            return out, stale, notes

        async def load_openaq() -> tuple[list[MapStationItem], bool, list[str]]:
            oaq_rows, stale = await self._openaq.fetch_locations_in_bbox(bbox=bbox, limit=min(limit, 200))
            notes: list[str] = []
            if self._openaq.last_bbox_fetch_truncated:
                notes.append("OpenAQ bbox results reached the configured page cap; station coverage may be incomplete.")

            freshness_rank = {"fresh": 0, "delayed": 1, "unknown": 2, "stale": 3}
            candidates = sorted(
                oaq_rows,
                key=lambda row: (
                    freshness_rank.get(row.freshness, 2),
                    ((row.latitude - center_lat) ** 2 + (row.longitude - center_lon) ** 2),
                ),
            )
            enrichment_limit = min(8, len(candidates))
            if len(candidates) > enrichment_limit:
                notes.append(
                    f"Latest readings were checked for {enrichment_limit} OpenAQ locations; remaining map markers show station metadata only."
                )

            latest_results = await asyncio.gather(
                *(
                    self._openaq.enrich_location_with_latest(location)
                    for location in candidates[:enrichment_limit]
                ),
                return_exceptions=True,
            )
            enriched_by_id: dict[int, OpenAQLocationRecord] = {}
            for location, latest in zip(candidates[:enrichment_limit], latest_results, strict=True):
                if isinstance(latest, BaseException):
                    notes.append(
                        f"OpenAQ latest readings unavailable for {location.station_name}: "
                        f"{getattr(latest, 'message', str(latest))}"
                    )
                    continue
                enriched_by_id[location.openaq_location_id] = latest

            out: list[MapStationItem] = []
            for location in candidates:
                latest = enriched_by_id.get(location.openaq_location_id, location)
                station = openaq_record_to_map_station(latest)
                out.append(station)
            return out, stale, notes

        source_tasks: dict[asyncio.Task[tuple[list[MapStationItem], bool, list[str]]], str] = {}
        if want_cpcb:
            if self._cpcb.is_configured():
                task = asyncio.create_task(load_cpcb())
                source_tasks[task] = "cpcb_ogd"
            else:
                limitations.append("CPCB data.gov.in adapter disabled or API key/resource ID unconfigured.")
        if want_openaq:
            if self._openaq.is_configured():
                task = asyncio.create_task(load_openaq())
                source_tasks[task] = "openaq_v3"
            else:
                limitations.append("OpenAQ v3 adapter disabled or API key unconfigured.")

        if source_tasks:
            deadline = min(max(2.0, self._settings.upstream_timeout_seconds + 2.0), 15.0)
            done, pending = await asyncio.wait(set(source_tasks), timeout=deadline)
            for task in done:
                source_name = source_tasks[task]
                try:
                    source_stations, stale, source_notes = task.result()
                except (APIError, UpstreamAdapterError) as exc:
                    limitations.append(f"{source_name} station query error: {getattr(exc, 'message', str(exc))}")
                    continue
                stations.extend(source_stations)
                sources_queried.append(source_name)
                any_stale = any_stale or stale
                limitations.extend(source_notes)
            for task in pending:
                source_name = source_tasks[task]
                if source_name == "cpcb_ogd":
                    self._cpcb.mark_request_timeout("CPCB query exceeded the shared map-station deadline.")
                elif source_name == "openaq_v3":
                    self._openaq.mark_request_timeout("OpenAQ query exceeded the shared map-station deadline.")
                limitations.append(f"{source_name} station query did not finish within the shared deadline.")
                task.cancel()
            if pending:
                await asyncio.gather(*pending, return_exceptions=True)

        if pollutant:
            filtered = [st for st in stations if any(p.pollutant == pollutant for p in st.pollutants)]
            stations = filtered

        stations = stations[:limit]

        clusters: list[MapClusterItem] = []
        clustered = zoom < 8 and len(stations) > 12
        if clustered:
            cell_deg = 2.0 if zoom <= 4 else (1.0 if zoom <= 6 else 0.5)
            groups: dict[tuple[int, int], list[MapStationItem]] = defaultdict(list)
            for st in stations:
                gx = int((st.longitude + 180.0) / cell_deg)
                gy = int((st.latitude + 90.0) / cell_deg)
                groups[(gx, gy)].append(st)
            for (gx, gy), group in groups.items():
                avg_lat = round(sum(s.latitude for s in group) / len(group), 4)
                avg_lon = round(sum(s.longitude for s in group) / len(group), 4)
                clusters.append(
                    MapClusterItem(
                        cluster_id=f"cluster:z{zoom}:{gx}:{gy}",
                        latitude=avg_lat,
                        longitude=avg_lon,
                        station_count=len(group),
                        providers=sorted({s.provider for s in group}),
                        sample_names=[s.name for s in group[:3]],
                    )
                )

        return MapStationsResponse(
            bbox=[bbox[0], bbox[1], bbox[2], bbox[3]],
            zoom=zoom,
            clustered=clustered,
            clusters=clusters,
            stations=[] if clustered else stations,
            stale=any_stale,
            sources_queried=sources_queried,
            limitations=limitations,
        )

    async def get_station_detail(self, station_id: str) -> StationDetailResponse:
        if station_id.startswith("openaq:"):
            raw_id = station_id[len("openaq:") :]
            if not raw_id.isdigit():
                raise APIError(422, "VALIDATION_ERROR", "Invalid OpenAQ station identifier.")
            try:
                loc = await self._openaq.fetch_location_detail(int(raw_id))
            except UpstreamAdapterError as exc:
                code = 404 if exc.code == "UPSTREAM_NOT_FOUND" else 503
                raise APIError(code, exc.code, exc.message) from exc
            station = openaq_record_to_map_station(loc)
            return StationDetailResponse(
                station=station,
                methodology="OpenAQ v3 continuous station metadata and latest reported sensor snapshot.",
                provenance_note=f"Measured station operated by {loc.provider_name}. Attribution preserved.",
                limitations=[
                    "Single latest reading shown; compute Indian CPCB NAQI only with >=16h multi-pollutant series.",
                ],
            )

        if station_id.startswith("cpcb:"):
            if not self._cpcb.is_configured():
                raise APIError(503, "SOURCE_UNAVAILABLE", "CPCB data.gov.in adapter is not configured.")
            try:
                rows, _ = await self._cpcb.fetch_stations(limit=500)
            except UpstreamAdapterError as exc:
                raise APIError(503, exc.code, exc.message) from exc
            for r in rows:
                if r.station_id == station_id:
                    station = cpcb_record_to_map_station(r)
                    return StationDetailResponse(
                        station=station,
                        methodology="Official CPCB 2014 NAQI sub-index rules (minimum 3 pollutants incl. PM2.5 or PM10).",
                        provenance_note="Data sourced via official registered data.gov.in OGD CPCB dataset.",
                        limitations=[] if station.computed_cpcb_aqi else ["Station metrics reflect latest OGD bulletin only."],
                    )
            raise APIError(404, "STATION_NOT_FOUND", f"CPCB station '{station_id}' not found in current bulletin.")

        raise APIError(422, "VALIDATION_ERROR", "Station ID must carry a valid 'cpcb:' or 'openaq:' namespace prefix.")

    async def get_station_observations(
        self,
        station_id: str,
        *,
        parameter: str = "pm2_5",
        mode: str = "hours",
        limit: int = 72,
    ) -> StationObservationsResponse:
        if station_id.startswith("openaq:"):
            raw_id = station_id[len("openaq:") :]
            if not raw_id.isdigit():
                raise APIError(422, "VALIDATION_ERROR", "Invalid OpenAQ station ID.")
            try:
                detail = await self._openaq.fetch_location_detail(int(raw_id))
            except UpstreamAdapterError as exc:
                raise APIError(503, exc.code, exc.message) from exc
            sensor = detail.sensors.get(parameter)
            if sensor is None:
                if not detail.sensors:
                    raise APIError(404, "SENSOR_NOT_FOUND", f"No supported pollutant sensors on station {station_id}.")
                sensor = next(iter(detail.sensors.values()))
            series_mode = "measurements" if mode == "measurements" else "hours"
            pts = await self._openaq.fetch_sensor_observations(
                sensor.sensor_id,
                parameter=sensor.parameter,
                unit=sensor.unit,
                mode=series_mode,
                limit=limit,
            )
            return StationObservationsResponse(
                station_id=station_id,
                provider="openaq_v3",
                parameter=sensor.parameter,
                unit=sensor.unit,
                averaging_period="1h" if series_mode == "hours" else "raw_sample",
                points=[
                    StationSeriesPoint(
                        observed_at=p.observed_at,
                        value=p.value,
                        unit=p.unit,
                        parameter=p.parameter,
                        averaging_period=p.averaging_period,
                        sensor_id=p.sensor_id,
                    )
                    for p in pts
                ],
                attribution=f"{detail.provider_name} via OpenAQ v3",
                limitations=["Station series represents ground measurements at monitor coordinates only."],
            )

        if station_id.startswith("cpcb:"):
            detail_resp = await self.get_station_detail(station_id)
            st = detail_resp.station
            match = next((p for p in st.pollutants if p.pollutant == parameter), st.pollutants[0] if st.pollutants else None)
            points: list[StationSeriesPoint] = []
            if match is not None and st.observed_at is not None:
                points.append(
                    StationSeriesPoint(
                        observed_at=st.observed_at,
                        value=match.value,
                        unit=match.unit,
                        parameter=match.pollutant,
                        averaging_period=match.averaging_period,
                    )
                )
            return StationObservationsResponse(
                station_id=station_id,
                provider="cpcb_ogd",
                parameter=match.pollutant if match else parameter,
                unit=match.unit if match else "µg/m³",
                averaging_period=match.averaging_period if match else "latest_ogd",
                points=points,
                attribution=st.agency,
                limitations=["data.gov.in OGD returns latest station snapshot; multi-hour rolling archive requires historical ingestion."],
            )

        raise APIError(422, "VALIDATION_ERROR", "Unsupported station namespace.")

    async def get_weather_context(self, *, latitude: float, longitude: float, forecast_days: int = 2) -> WeatherContextResponse:
        dataset = None
        stale = False
        fallback_note: str | None = None
        if self._imd_weather.is_configured():
            try:
                dataset, stale = await self._imd_weather.fetch_weather(
                    latitude=latitude,
                    longitude=longitude,
                )
            except UpstreamAdapterError as exc:
                fallback_note = f"IMD weather unavailable ({exc.code}); using Open-Meteo when configured."
                emit_event(
                    self._logger,
                    logging.WARNING,
                    "source_fetch_failed",
                    dependency="imd_weather",
                    error_code=exc.code,
                )
        elif self._settings.airwise_enable_imd_weather:
            fallback_note = "IMD weather is enabled but its API key/account credentials are incomplete."

        if dataset is None:
            try:
                dataset, stale = await self._weather.fetch_weather(
                    latitude=round(latitude, 2),
                    longitude=round(longitude, 2),
                    forecast_days=forecast_days,
                )
            except UpstreamAdapterError as exc:
                if fallback_note:
                    raise APIError(
                        503,
                        "WEATHER_CONTEXT_UNAVAILABLE",
                        "IMD and Open-Meteo weather context are unavailable.",
                    ) from exc
                raise APIError(503, exc.code, exc.message) from exc
        assert dataset is not None

        def _snap(pt) -> WeatherContextSnapshot:
            return WeatherContextSnapshot(
                timestamp=pt.timestamp,
                temperature_2m_c=pt.temperature_2m_c,
                relative_humidity_2m_pct=pt.relative_humidity_2m_pct,
                precipitation_mm=pt.precipitation_mm,
                wind_speed_10m_kmh=pt.wind_speed_10m_kmh,
                wind_direction_10m_deg=pt.wind_direction_10m_deg,
            )

        return WeatherContextResponse(
            location=LocationInfo(
                latitude=dataset.latitude,
                longitude=dataset.longitude,
                display_name=dataset.display_name,
            ),
            provider=dataset.provider,
            attribution=dataset.attribution,
            retrieved_at=dataset.retrieved_at,
            freshness=dataset.freshness,
            stale=stale,
            current=_snap(dataset.current) if dataset.current else None,
            hourly=[_snap(pt) for pt in dataset.hourly],
            limitations=[
                *(
                    dataset.limitations
                    or (
                        ["Meteorological model-grid context only; not ground weather station telemetry."]
                        if dataset.provider == "open_meteo_weather"
                        else ["Weather context is not air-quality measurement or precise personal exposure."]
                    )
                ),
                *([fallback_note] if fallback_note else []),
            ],
        )

    async def get_fire_hotspots(self, *, bbox_str: str, days: int = 1, limit: int = 250) -> FireHotspotsResponse:
        bbox = parse_and_validate_bbox(bbox_str, max_lon_span=30.0, max_lat_span=30.0)
        try:
            rows, stale = await self._firms.fetch_hotspots(bbox=bbox, days=days, limit=limit)
        except UpstreamAdapterError as exc:
            raise APIError(503, exc.code, exc.message) from exc

        selected_source = getattr(self._firms, "source", "VIIRS_SNPP_NRT")
        limitations = ["Cloud cover and satellite overpass gaps can omit active fires."]
        if getattr(self._firms, "last_fetch_was_truncated", False):
            limitations.append("NASA FIRMS results reached the configured row cap; additional detections may be omitted.")

        return FireHotspotsResponse(
            bbox=[bbox[0], bbox[1], bbox[2], bbox[3]],
            days=days,
            hotspots=[
                FireHotspotItem(
                    hotspot_id=h.hotspot_id,
                    latitude=h.latitude,
                    longitude=h.longitude,
                    acquired_at=h.acquired_at,
                    satellite=h.satellite,
                    instrument=h.instrument,
                    confidence=h.confidence,
                    frp_mw=h.frp_mw,
                    daynight=h.daynight,
                    freshness=h.freshness,
                )
                for h in rows
            ],
            attribution=f"NASA FIRMS {selected_source}",
            stale=stale,
            advisory_note="Thermal hotspot detections from orbital imagery only; do not infer direct local pollution causality.",
            limitations=limitations,
        )

    async def get_map_context(
        self,
        *,
        bbox_str: str,
        include_weather: bool = True,
        include_fires: bool = False,
        days: int = 1,
    ) -> MapContextResponse:
        min_lon, min_lat, max_lon, max_lat = parse_and_validate_bbox(bbox_str, max_lon_span=30.0, max_lat_span=30.0)
        center_lat = round((min_lat + max_lat) / 2.0, 4)
        center_lon = round((min_lon + max_lon) / 2.0, 4)
        limitations: list[str] = []

        weather_resp: WeatherContextResponse | None = None
        if include_weather:
            if self._weather.is_configured():
                try:
                    weather_resp = await self.get_weather_context(latitude=center_lat, longitude=center_lon, forecast_days=1)
                except APIError as exc:
                    limitations.append(f"Weather overlay unavailable: {exc.message}")
            else:
                limitations.append("Weather overlay disabled on server.")

        fires_resp: FireHotspotsResponse | None = None
        if include_fires:
            if self._firms.is_configured():
                try:
                    fires_resp = await self.get_fire_hotspots(bbox_str=bbox_str, days=days, limit=150)
                except APIError as exc:
                    limitations.append(f"Satellite fire overlay unavailable: {exc.message}")
            else:
                limitations.append("NASA FIRMS satellite fire overlay disabled or MAP_KEY not configured.")

        boundaries = BoundaryCoverageSummary(
            country_code=None,
            admin_levels=["ADM0", "ADM1", "ADM2"],
            attribution=f"{GEOBOUNDARIES_ATTRIBUTION}; {OSM_ODBL_ATTRIBUTION}",
            license="CC BY 4.0 (geoBoundaries) / ODbL (OpenStreetMap)",
            limitations=["Vector boundary tiles/GeoJSON metadata must display source attribution permanently."],
        )
        return MapContextResponse(
            bbox=[min_lon, min_lat, max_lon, max_lat],
            weather=weather_resp,
            fires=fires_resp,
            boundaries=boundaries,
            limitations=limitations,
        )

    async def get_coverage(self, *, latitude: float, longitude: float) -> CoverageAreaResponse:
        place = await self._geocoder.reverse_geocode(latitude=latitude, longitude=longitude)
        providers: list[str] = []
        limitations: list[str] = []
        nearest_count = 0
        has_cpcb = False
        has_openaq = False

        if self._cpcb.is_configured():
            try:
                hits, _ = await self._cpcb.find_nearest_stations(latitude=latitude, longitude=longitude, max_km=50.0, limit=10)
                if hits:
                    has_cpcb = True
                    nearest_count += len(hits)
                    providers.append("cpcb_ogd")
            except UpstreamAdapterError as exc:
                limitations.append(f"CPCB coverage lookup failed: {exc.message}")

        if self._openaq.is_configured():
            try:
                hits_oaq, _ = await self._openaq.fetch_locations_near(latitude=latitude, longitude=longitude, radius_m=25000, limit=10)
                if hits_oaq:
                    has_openaq = True
                    nearest_count += len(hits_oaq)
                    providers.append("openaq_v3")
                if getattr(self._openaq, "last_near_fetch_truncated", False):
                    limitations.append("OpenAQ coverage results reached the configured page cap; station count may be incomplete.")
            except UpstreamAdapterError as exc:
                limitations.append(f"OpenAQ coverage lookup failed: {exc.message}")

        has_cams = self._settings.airwise_enable_cams_forecast and self._settings.airwise_open_meteo_non_commercial_confirmed
        if has_cams:
            providers.append("open_meteo_cams")
        if self._weather.is_configured():
            providers.append("open_meteo_weather")
        if self._firms.is_configured():
            providers.append("nasa_firms")

        return CoverageAreaResponse(
            location=LocationInfo(latitude=latitude, longitude=longitude, display_name=place.display_name),
            nearest_stations_count=nearest_count,
            providers_available=providers,
            has_official_cpcb=has_cpcb,
            has_openaq=has_openaq,
            has_forecast_grid=has_cams,
            has_weather_context=self._weather.is_configured(),
            has_fire_hotspots=self._firms.is_configured(),
            boundary_metadata=BoundaryCoverageSummary(
                country_code=place.country_code,
                admin_levels=["ADM0", "ADM1", "ADM2"],
                attribution=f"{GEOBOUNDARIES_ATTRIBUTION}; {OSM_ODBL_ATTRIBUTION}",
                license="CC BY 4.0 / ODbL",
                limitations=[],
            ),
            limitations=limitations,
        )

    async def search_places(self, *, query: str, limit: int = 5) -> PlaceSearchResponse:
        try:
            places = await self._geocoder.search_places(query, limit=limit)
        except UpstreamAdapterError as exc:
            raise APIError(503, exc.code, exc.message) from exc
        return PlaceSearchResponse(
            query=query,
            results=[
                PlaceSearchItem(
                    display_name=p.display_name,
                    short_name=p.short_name,
                    latitude=p.latitude,
                    longitude=p.longitude,
                    country_code=p.country_code,
                    admin_area=p.admin_area,
                    provider=p.provider,
                    attribution=p.attribution,
                )
                for p in places
            ],
            attribution=OSM_ODBL_ATTRIBUTION,
            limitations=["Explicit place submission only (autocomplete disabled to honor Nominatim 1 req/s rate rules)."],
        )

    async def reverse_place(self, *, latitude: float, longitude: float) -> PlaceSearchResponse:
        p = await self._geocoder.reverse_geocode(latitude=latitude, longitude=longitude)
        return PlaceSearchResponse(
            query=f"{latitude:.4f},{longitude:.4f}",
            results=[
                PlaceSearchItem(
                    display_name=p.display_name,
                    short_name=p.short_name,
                    latitude=p.latitude,
                    longitude=p.longitude,
                    country_code=p.country_code,
                    admin_area=p.admin_area,
                    provider=p.provider,
                    attribution=p.attribution,
                )
            ],
            attribution=OSM_ODBL_ATTRIBUTION,
            limitations=[],
        )
