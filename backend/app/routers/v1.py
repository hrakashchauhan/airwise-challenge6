"""Frozen OpenAPI v1.0.0 routes under /api/v1."""
from __future__ import annotations

import math

from fastapi import APIRouter, Depends, Query, Request

from app.errors import APIError
from app.middleware import extract_client_ip
from app.schemas.api import (
    AirSummary,
    AssistantRequest,
    AssistantResponse,
    ForecastResponse,
    HealthResponse,
    PlanRequest,
    PlanResponse,
    SourceStatusResponse,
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
    settings = request.app.state.settings
    return HealthResponse(status="ok", api_version=settings.api_version)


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
async def create_daily_plan(payload: PlanRequest) -> PlanResponse:
    return build_daily_plan(payload)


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


@router.get("/source-status", response_model=SourceStatusResponse, operation_id="getSourceStatus")
async def get_source_status(request: Request) -> SourceStatusResponse:
    air_service = request.app.state.air_service
    return air_service.get_source_status()
