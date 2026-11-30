"""Public, forecast, multi-source geospatial, and evidence-assistant routes under /api/v1."""
from __future__ import annotations

import math

from fastapi import APIRouter, Depends, Path, Query, Request

from app.errors import APIError
from app.middleware import extract_client_ip
from app.schemas.api import (
    AirSummary,
    AssistantRequest,
    AssistantResponse,
    CoverageAreaResponse,
    CurrentAirQualityResponse,
    FireHotspotsResponse,
    HealthDependencies,
    HealthDependency,
    ForecastResponse,
    HealthResponse,
    MapConfigResponse,
    MapContextResponse,
    MapStationsResponse,
    PlaceSearchResponse,
    PlanRequest,
    PlanResponse,
    PollutantName,
    SourceStatusResponse,
    StationDetailResponse,
    StationObservationsResponse,
    WeatherContextResponse,
)
from app.security.auth import AuthenticatedSession, optional_authenticated_session
from app.services.recommendation_engine import build_daily_plan

router = APIRouter(prefix="/api/v1", tags=["airwise-v1"])


def _validate_coordinates(latitude: float, longitude: float) -> tuple[float, float]:
    if not math.isfinite(latitude) or latitude < -90.0 or latitude > 90.0:
        raise APIError(422, "INVALID_COORDINATES", "Latitude must be finite and between -90 and 90.")
    if not math.isfinite(longitude) or longitude < -180.0 or longitude > 180.0:
        raise APIError(422, "INVALID_COORDINATES", "Longitude must be finite and between -180 and 180.")
    return latitude, longitude


@router.get("/health", response_model=HealthResponse, operation_id="getHealth")
async def get_health(request: Request) -> HealthResponse:
    """Report process liveness separately from readiness and dependency state.

    This endpoint never performs network probes. Provider calls remain on their
    normal request paths, so an inexpensive Render health check cannot exhaust
    third-party quotas or make a configured provider look live.
    """
    settings = request.app.state.settings
    source_items = request.app.state.air_service.get_source_status().sources
    environmental = [
        item
        for item in source_items
        if item.provider in {"cpcb_ogd", "openaq_v3", "open_meteo_cams"}
    ]
    if any(item.status == "available" for item in environmental):
        provider_health = HealthDependency(
            status="healthy",
            note="At least one environmental provider has succeeded in this process.",
        )
    elif any(item.status == "stale" for item in environmental):
        provider_health = HealthDependency(
            status="degraded",
            note="Only stale cached environmental data is currently available.",
        )
    elif any(item.status == "loading" for item in environmental):
        provider_health = HealthDependency(
            status="loading",
            note="Environmental providers are configured but have not yet completed a verified request.",
        )
    elif any(item.status == "unavailable" for item in environmental):
        provider_health = HealthDependency(
            status="unavailable",
            note="No configured environmental provider has a usable response in this process.",
        )
    else:
        provider_health = HealthDependency(
            status="not_configured",
            note="No environmental provider is configured for this process.",
        )

    database_health = HealthDependency(
        status="loading" if settings.is_supabase_db_configured() else "not_configured",
        note=(
            "Supabase configuration is present; connectivity is verified only on protected requests."
            if settings.is_supabase_db_configured()
            else "Persistent account storage is not configured; guest operation remains available."
        ),
    )
    auth_health = HealthDependency(
        status="loading" if settings.is_auth_configured() else "not_configured",
        note=(
            "JWT verification is configured; a valid token is verified on protected requests."
            if settings.is_auth_configured()
            else "Managed authentication is not configured; protected account features are unavailable."
        ),
    )
    # `/air/summary` and `/air/forecast` are the daily-reading paths used by
    # Today and Trends. A successful map-only provider such as OpenAQ must not
    # make the whole app appear ready while CAMS cannot produce that primary
    # environmental context. A stale CAMS cache remains usable, but is
    # deliberately reported as degraded rather than fresh-ready.
    cams_health = next((item for item in source_items if item.provider == "open_meteo_cams"), None)
    readiness = "ready" if cams_health is not None and cams_health.status == "available" else "degraded"
    return HealthResponse(
        status="ok",
        api_version=settings.api_version,
        liveness="healthy",
        readiness=readiness,
        dependencies=HealthDependencies(
            database=database_health,
            authentication=auth_health,
            providers=provider_health,
        ),
    )


@router.get("/air/summary", response_model=AirSummary, operation_id="getAirSummary")
async def get_air_summary(
    request: Request,
    latitude: float = Query(..., ge=-90.0, le=90.0),
    longitude: float = Query(..., ge=-180.0, le=180.0),
) -> AirSummary:
    lat, lon = _validate_coordinates(latitude, longitude)
    air_service = request.app.state.air_service
    request_id = getattr(request.state, "request_id", None)
    return await air_service.get_air_summary(lat, lon, request_id=request_id)


@router.get("/air/forecast", response_model=ForecastResponse, operation_id="getAirForecast")
async def get_air_forecast(
    request: Request,
    latitude: float = Query(..., ge=-90.0, le=90.0),
    longitude: float = Query(..., ge=-180.0, le=180.0),
    hours: int = Query(default=24, ge=3, le=72),
) -> ForecastResponse:
    lat, lon = _validate_coordinates(latitude, longitude)
    air_service = request.app.state.air_service
    request_id = getattr(request.state, "request_id", None)
    return await air_service.get_air_forecast(lat, lon, hours=hours, request_id=request_id)


@router.post("/plan", response_model=PlanResponse, operation_id="createDailyPlan")
async def create_daily_plan(request: Request, payload: PlanRequest) -> PlanResponse:
    forecast: ForecastResponse | None = None
    forecast_unavailable_reason: str | None = None
    if payload.latitude is not None and payload.longitude is not None:
        try:
            forecast = await request.app.state.air_service.get_air_forecast(
                payload.latitude,
                payload.longitude,
                hours=24,
                request_id=getattr(request.state, "request_id", None),
            )
        except APIError:
            # Planning stays available on current verified data, but never
            # disguises a forecast outage or falls back to synthetic values.
            forecast_unavailable_reason = (
                "The backend could not retrieve a verified fresh model forecast; this plan uses available current data only."
            )
    return build_daily_plan(
        payload,
        forecast=forecast,
        forecast_unavailable_reason=forecast_unavailable_reason,
    )


@router.post("/assistant/message", response_model=AssistantResponse, operation_id="postAssistantMessage")
async def post_assistant_message(
    request: Request,
    payload: AssistantRequest,
    session: AuthenticatedSession | None = Depends(optional_authenticated_session),
) -> AssistantResponse:
    assistant_service = request.app.state.assistant_service
    settings = request.app.state.settings
    request_id = getattr(request.state, "request_id", None)
    client_ip = extract_client_ip(
        request,
        trust_proxy_headers=settings.trust_proxy_headers,
        trusted_proxy_cidrs=settings.trusted_proxy_cidrs,
    )
    return await assistant_service.answer_question(
        payload,
        client_ip=client_ip,
        session=session,
        request_id=request_id,
    )


@router.post("/assistant/explain", response_model=AssistantResponse, operation_id="postAssistantExplain")
async def post_assistant_explain(
    request: Request,
    payload: AssistantRequest,
    session: AuthenticatedSession | None = Depends(optional_authenticated_session),
) -> AssistantResponse:
    """AIRWISE v7 evidence explainer endpoint backed by strict schema & numeric claim checks."""
    return await post_assistant_message(request, payload, session)


@router.get("/source-status", response_model=SourceStatusResponse, operation_id="getSourceStatus")
async def get_source_status(request: Request) -> SourceStatusResponse:
    air_service = request.app.state.air_service
    assistant_status = request.app.state.assistant_service.source_status()
    sources = air_service.get_source_status().sources
    return SourceStatusResponse(sources=[
        assistant_status if item.provider == assistant_status.provider else item
        for item in sources
    ])


# ---------------------------------------------------------------------------
# AIRWISE v7 Multi-Source Air Quality & Geospatial Map Routes
# ---------------------------------------------------------------------------


@router.get("/map/config", response_model=MapConfigResponse, operation_id="getMapConfig")
async def get_map_config(request: Request) -> MapConfigResponse:
    return request.app.state.geospatial_service.get_map_config()


@router.get("/map/stations", response_model=MapStationsResponse, operation_id="getMapStations")
async def get_map_stations(
    request: Request,
    bbox: str = Query(..., description="WGS84 bbox: minLon,minLat,maxLon,maxLat"),
    zoom: int = Query(default=10, ge=1, le=20),
    provider: str | None = Query(default=None),
    pollutant: PollutantName | None = Query(default=None),
    limit: int = Query(default=150, ge=1, le=300),
) -> MapStationsResponse:
    return await request.app.state.geospatial_service.get_map_stations(
        bbox_str=bbox,
        zoom=zoom,
        provider=provider,
        pollutant=pollutant,
        limit=limit,
    )


@router.get("/map/context", response_model=MapContextResponse, operation_id="getMapContext")
async def get_map_context(
    request: Request,
    bbox: str = Query(..., description="WGS84 bbox: minLon,minLat,maxLon,maxLat"),
    include_weather: bool = Query(default=True),
    include_fires: bool = Query(default=False),
    days: int = Query(default=1, ge=1, le=5),
) -> MapContextResponse:
    return await request.app.state.geospatial_service.get_map_context(
        bbox_str=bbox,
        include_weather=include_weather,
        include_fires=include_fires,
        days=days,
    )


@router.get("/air-quality/current", response_model=CurrentAirQualityResponse, operation_id="getCurrentAirQuality")
async def get_current_air_quality(
    request: Request,
    latitude: float = Query(..., ge=-90.0, le=90.0),
    longitude: float = Query(..., ge=-180.0, le=180.0),
    radius_km: float = Query(default=50.0, ge=1.0, le=150.0),
) -> CurrentAirQualityResponse:
    lat, lon = _validate_coordinates(latitude, longitude)
    request_id = getattr(request.state, "request_id", None)
    return await request.app.state.air_service.get_current_air_quality(
        lat,
        lon,
        radius_km=radius_km,
        request_id=request_id,
    )


@router.get("/stations/{station_id}", response_model=StationDetailResponse, operation_id="getStationDetail")
async def get_station_detail(
    request: Request,
    station_id: str = Path(..., min_length=3, max_length=160),
) -> StationDetailResponse:
    return await request.app.state.geospatial_service.get_station_detail(station_id)


@router.get(
    "/stations/{station_id}/observations",
    response_model=StationObservationsResponse,
    operation_id="getStationObservations",
)
async def get_station_observations(
    request: Request,
    station_id: str = Path(..., min_length=3, max_length=160),
    parameter: PollutantName = Query(default="pm2_5"),
    mode: str = Query(default="hours"),
    limit: int = Query(default=72, ge=1, le=200),
) -> StationObservationsResponse:
    return await request.app.state.geospatial_service.get_station_observations(
        station_id,
        parameter=parameter,
        mode=mode,
        limit=limit,
    )


@router.get("/forecasts/air-quality", response_model=ForecastResponse, operation_id="getForecastsAirQuality")
async def get_forecasts_air_quality(
    request: Request,
    latitude: float = Query(..., ge=-90.0, le=90.0),
    longitude: float = Query(..., ge=-180.0, le=180.0),
    hours: int = Query(default=24, ge=3, le=72),
) -> ForecastResponse:
    lat, lon = _validate_coordinates(latitude, longitude)
    request_id = getattr(request.state, "request_id", None)
    return await request.app.state.air_service.get_air_forecast(lat, lon, hours=hours, request_id=request_id)


@router.get("/context/weather", response_model=WeatherContextResponse, operation_id="getWeatherContext")
async def get_weather_context(
    request: Request,
    latitude: float = Query(..., ge=-90.0, le=90.0),
    longitude: float = Query(..., ge=-180.0, le=180.0),
    forecast_days: int = Query(default=2, ge=1, le=5),
) -> WeatherContextResponse:
    lat, lon = _validate_coordinates(latitude, longitude)
    return await request.app.state.geospatial_service.get_weather_context(
        latitude=lat,
        longitude=lon,
        forecast_days=forecast_days,
    )


@router.get("/context/fires", response_model=FireHotspotsResponse, operation_id="getFireHotspots")
async def get_fire_hotspots(
    request: Request,
    bbox: str = Query(..., description="WGS84 bbox: minLon,minLat,maxLon,maxLat"),
    days: int = Query(default=1, ge=1, le=5),
    limit: int = Query(default=250, ge=1, le=500),
) -> FireHotspotsResponse:
    return await request.app.state.geospatial_service.get_fire_hotspots(
        bbox_str=bbox,
        days=days,
        limit=limit,
    )


@router.get("/coverage", response_model=CoverageAreaResponse, operation_id="getAreaCoverage")
async def get_area_coverage(
    request: Request,
    latitude: float = Query(..., ge=-90.0, le=90.0),
    longitude: float = Query(..., ge=-180.0, le=180.0),
) -> CoverageAreaResponse:
    lat, lon = _validate_coordinates(latitude, longitude)
    return await request.app.state.geospatial_service.get_coverage(latitude=lat, longitude=lon)


@router.get("/places/search", response_model=PlaceSearchResponse, operation_id="searchPlaces")
async def search_places(
    request: Request,
    q: str = Query(..., min_length=2, max_length=120),
    limit: int = Query(default=5, ge=1, le=8),
) -> PlaceSearchResponse:
    return await request.app.state.geospatial_service.search_places(query=q, limit=limit)


@router.get("/places/reverse", response_model=PlaceSearchResponse, operation_id="reversePlace")
async def reverse_place(
    request: Request,
    latitude: float = Query(..., ge=-90.0, le=90.0),
    longitude: float = Query(..., ge=-180.0, le=180.0),
) -> PlaceSearchResponse:
    lat, lon = _validate_coordinates(latitude, longitude)
    return await request.app.state.geospatial_service.reverse_place(latitude=lat, longitude=lon)
