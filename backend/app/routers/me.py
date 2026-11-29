"""Authenticated user-owned routes under /api/v1/me (strict JWT + RLS ownership)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Query, Request

from app.schemas.api import (
    AccountDeleteResponse,
    ActionHistoryItem,
    ActionListResponse,
    AirCheckHistoryItem,
    AirCheckListResponse,
    AiUsageStatusResponse,
    CoverageReportResponse,
    CreateSavedPlaceRequest,
    DeleteResultResponse,
    HistoryReportResponse,
    ImportAirChecksRequest,
    ImportAirChecksResponse,
    PlanHistoryItem,
    PlanListResponse,
    PollutantName,
    RecordActionRequest,
    SaveAirCheckRequest,
    SavePlanRequest,
    SavedPlaceItem,
    SavedPlaceListResponse,
    TrendsReportResponse,
    UpdateActionStatusRequest,
    UserPreferencesResponse,
    UserPreferencesUpdateRequest,
    UserProfileCreateRequest,
    UserProfileResponse,
    UserProfileUpdateRequest,
)
from app.security.auth import AuthenticatedSession, require_authenticated_session
from app.services.report_service import ReportService
from app.services.supabase_store import SupabaseUserDataStore

router = APIRouter(prefix="/api/v1/me", tags=["airwise-me"])


def _store(request: Request) -> SupabaseUserDataStore:
    return request.app.state.supabase_store


def _reports(request: Request) -> ReportService:
    return request.app.state.report_service


def _req_id(request: Request) -> str | None:
    return getattr(request.state, "request_id", None)


def _clamp_page_size(request: Request, page_size: int) -> int:
    max_allowed = request.app.state.settings.max_history_page_size
    return min(page_size, max_allowed)


@router.get("/profile", response_model=UserProfileResponse, operation_id="getMyProfile")
async def get_my_profile(
    request: Request,
    session: AuthenticatedSession = Depends(require_authenticated_session),
) -> UserProfileResponse:
    return await _store(request).get_profile(session, request_id=_req_id(request))


@router.post("/profile", response_model=UserProfileResponse, status_code=201, operation_id="createMyProfile")
async def create_my_profile(
    request: Request,
    payload: UserProfileCreateRequest,
    session: AuthenticatedSession = Depends(require_authenticated_session),
) -> UserProfileResponse:
    return await _store(request).create_profile(session, payload, request_id=_req_id(request))


@router.patch("/profile", response_model=UserProfileResponse, operation_id="updateMyProfile")
async def update_my_profile(
    request: Request,
    payload: UserProfileUpdateRequest,
    session: AuthenticatedSession = Depends(require_authenticated_session),
) -> UserProfileResponse:
    return await _store(request).update_profile(session, payload, request_id=_req_id(request))


@router.get("/preferences", response_model=UserPreferencesResponse, operation_id="getMyPreferences")
async def get_my_preferences(
    request: Request,
    session: AuthenticatedSession = Depends(require_authenticated_session),
) -> UserPreferencesResponse:
    return await _store(request).get_preferences(session, request_id=_req_id(request))


@router.put("/preferences", response_model=UserPreferencesResponse, operation_id="updateMyPreferences")
async def update_my_preferences(
    request: Request,
    payload: UserPreferencesUpdateRequest,
    session: AuthenticatedSession = Depends(require_authenticated_session),
) -> UserPreferencesResponse:
    return await _store(request).update_preferences(session, payload, request_id=_req_id(request))


@router.post("/air-checks", response_model=AirCheckHistoryItem, status_code=201, operation_id="createAirCheck")
async def create_air_check(
    request: Request,
    payload: SaveAirCheckRequest,
    session: AuthenticatedSession = Depends(require_authenticated_session),
) -> AirCheckHistoryItem:
    return await _store(request).create_air_check(session, payload, request_id=_req_id(request))


@router.post("/air-checks/import", response_model=ImportAirChecksResponse, status_code=201, operation_id="importAirChecks")
async def import_air_checks(
    request: Request,
    payload: ImportAirChecksRequest,
    session: AuthenticatedSession = Depends(require_authenticated_session),
) -> ImportAirChecksResponse:
    return await _store(request).import_air_checks(session, payload, request_id=_req_id(request))


@router.get("/air-checks", response_model=AirCheckListResponse, operation_id="listAirChecks")
async def list_air_checks(
    request: Request,
    page: int = Query(default=0, ge=0, le=500),
    page_size: int = Query(default=20, ge=1, le=50),
    days: int | None = Query(default=None, ge=1, le=365),
    session: AuthenticatedSession = Depends(require_authenticated_session),
) -> AirCheckListResponse:
    since = (
        datetime.now(timezone.utc) - timedelta(days=days)
        if days is not None
        else None
    )
    return await _store(request).list_air_checks(
        session,
        page=page,
        page_size=_clamp_page_size(request, page_size),
        since=since,
        request_id=_req_id(request),
    )


@router.get("/air-checks/{check_id}", response_model=AirCheckHistoryItem, operation_id="getAirCheck")
async def get_air_check(
    request: Request,
    check_id: str,
    session: AuthenticatedSession = Depends(require_authenticated_session),
) -> AirCheckHistoryItem:
    return await _store(request).get_air_check(session, check_id, request_id=_req_id(request))


@router.delete("/air-checks/{check_id}", response_model=DeleteResultResponse, operation_id="deleteAirCheck")
async def delete_air_check(
    request: Request,
    check_id: str,
    session: AuthenticatedSession = Depends(require_authenticated_session),
) -> DeleteResultResponse:
    return await _store(request).delete_air_check(session, check_id, request_id=_req_id(request))


@router.delete("/air-checks", response_model=DeleteResultResponse, operation_id="clearAirChecks")
async def clear_air_checks(
    request: Request,
    session: AuthenticatedSession = Depends(require_authenticated_session),
) -> DeleteResultResponse:
    return await _store(request).clear_air_checks(session, request_id=_req_id(request))


@router.post("/plans", response_model=PlanHistoryItem, status_code=201, operation_id="createSavedPlan")
async def create_saved_plan(
    request: Request,
    payload: SavePlanRequest,
    session: AuthenticatedSession = Depends(require_authenticated_session),
) -> PlanHistoryItem:
    return await _store(request).create_plan(session, payload, request_id=_req_id(request))


@router.get("/plans", response_model=PlanListResponse, operation_id="listSavedPlans")
async def list_saved_plans(
    request: Request,
    page: int = Query(default=0, ge=0, le=500),
    page_size: int = Query(default=20, ge=1, le=50),
    session: AuthenticatedSession = Depends(require_authenticated_session),
) -> PlanListResponse:
    return await _store(request).list_plans(
        session,
        page=page,
        page_size=_clamp_page_size(request, page_size),
        request_id=_req_id(request),
    )


@router.get("/plans/{plan_id}", response_model=PlanHistoryItem, operation_id="getSavedPlan")
async def get_saved_plan(
    request: Request,
    plan_id: str,
    session: AuthenticatedSession = Depends(require_authenticated_session),
) -> PlanHistoryItem:
    return await _store(request).get_plan(session, plan_id, request_id=_req_id(request))


@router.delete("/plans/{plan_id}", response_model=DeleteResultResponse, operation_id="deleteSavedPlan")
async def delete_saved_plan(
    request: Request,
    plan_id: str,
    session: AuthenticatedSession = Depends(require_authenticated_session),
) -> DeleteResultResponse:
    return await _store(request).delete_plan(session, plan_id, request_id=_req_id(request))


@router.get("/actions", response_model=ActionListResponse, operation_id="listActions")
async def list_actions(
    request: Request,
    page: int = Query(default=0, ge=0, le=500),
    page_size: int = Query(default=20, ge=1, le=50),
    session: AuthenticatedSession = Depends(require_authenticated_session),
) -> ActionListResponse:
    return await _store(request).list_actions(
        session,
        page=page,
        page_size=_clamp_page_size(request, page_size),
        request_id=_req_id(request),
    )


@router.post("/actions", response_model=ActionHistoryItem, status_code=201, operation_id="recordAction")
async def record_action(
    request: Request,
    payload: RecordActionRequest,
    session: AuthenticatedSession = Depends(require_authenticated_session),
) -> ActionHistoryItem:
    return await _store(request).record_action(session, payload, request_id=_req_id(request))


@router.patch("/actions/{action_record_id}", response_model=ActionHistoryItem, operation_id="updateActionStatus")
async def update_action_status(
    request: Request,
    action_record_id: str,
    payload: UpdateActionStatusRequest,
    session: AuthenticatedSession = Depends(require_authenticated_session),
) -> ActionHistoryItem:
    return await _store(request).update_action(session, action_record_id, payload, request_id=_req_id(request))


@router.get("/reports/summary", response_model=HistoryReportResponse, operation_id="getReportSummary")
async def get_report_summary(
    request: Request,
    days: int = Query(default=7, ge=1, le=90),
    tz: str = Query(default="Asia/Kolkata", min_length=1, max_length=64),
    session: AuthenticatedSession = Depends(require_authenticated_session),
) -> HistoryReportResponse:
    kind = "daily" if days == 1 else ("weekly" if days == 7 else ("monthly" if days == 30 else "custom"))
    return await _reports(request).get_history_report(
        session,
        days=days,
        tz_name=tz,
        report_kind=kind,
        request_id=_req_id(request),
    )


@router.get("/reports/weekly", response_model=HistoryReportResponse, operation_id="getWeeklyReport")
async def get_weekly_report(
    request: Request,
    tz: str = Query(default="Asia/Kolkata", min_length=1, max_length=64),
    session: AuthenticatedSession = Depends(require_authenticated_session),
) -> HistoryReportResponse:
    return await _reports(request).get_history_report(
        session,
        days=7,
        tz_name=tz,
        report_kind="weekly",
        request_id=_req_id(request),
    )


@router.get("/reports/monthly", response_model=HistoryReportResponse, operation_id="getMonthlyReport")
async def get_monthly_report(
    request: Request,
    tz: str = Query(default="Asia/Kolkata", min_length=1, max_length=64),
    session: AuthenticatedSession = Depends(require_authenticated_session),
) -> HistoryReportResponse:
    return await _reports(request).get_history_report(
        session,
        days=30,
        tz_name=tz,
        report_kind="monthly",
        request_id=_req_id(request),
    )


@router.get("/reports/trends", response_model=TrendsReportResponse, operation_id="getReportTrends")
async def get_report_trends(
    request: Request,
    days: int = Query(default=30, ge=2, le=90),
    tz: str = Query(default="Asia/Kolkata", min_length=1, max_length=64),
    pollutant: PollutantName | None = Query(default=None),
    session: AuthenticatedSession = Depends(require_authenticated_session),
) -> TrendsReportResponse:
    return await _reports(request).get_trends_report(
        session,
        days=days,
        tz_name=tz,
        pollutant=pollutant,
        request_id=_req_id(request),
    )


@router.get("/reports/coverage", response_model=CoverageReportResponse, operation_id="getReportCoverage")
async def get_report_coverage(
    request: Request,
    days: int = Query(default=30, ge=1, le=90),
    tz: str = Query(default="Asia/Kolkata", min_length=1, max_length=64),
    session: AuthenticatedSession = Depends(require_authenticated_session),
) -> CoverageReportResponse:
    return await _reports(request).get_coverage_report(
        session,
        days=days,
        tz_name=tz,
        request_id=_req_id(request),
    )


@router.get("/ai-usage", response_model=AiUsageStatusResponse, operation_id="getAiUsage")
async def get_ai_usage(
    request: Request,
    session: AuthenticatedSession = Depends(require_authenticated_session),
) -> AiUsageStatusResponse:
    return await _store(request).get_ai_usage_today(session, request_id=_req_id(request))


@router.get("/saved-places", response_model=SavedPlaceListResponse, operation_id="listSavedPlaces")
async def list_saved_places(
    request: Request,
    session: AuthenticatedSession = Depends(require_authenticated_session),
) -> SavedPlaceListResponse:
    return await _store(request).list_saved_places(session, request_id=_req_id(request))


@router.post("/saved-places", response_model=SavedPlaceItem, operation_id="createSavedPlace", status_code=201)
async def create_saved_place(
    request: Request,
    payload: CreateSavedPlaceRequest,
    session: AuthenticatedSession = Depends(require_authenticated_session),
) -> SavedPlaceItem:
    return await _store(request).create_saved_place(session, payload, request_id=_req_id(request))


@router.delete("/saved-places/{place_id}", response_model=DeleteResultResponse, operation_id="deleteSavedPlace")
async def delete_saved_place(
    request: Request,
    place_id: str,
    session: AuthenticatedSession = Depends(require_authenticated_session),
) -> DeleteResultResponse:
    return await _store(request).delete_saved_place(session, place_id, request_id=_req_id(request))


@router.delete("", response_model=AccountDeleteResponse, operation_id="deleteAccount")
async def delete_account(
    request: Request,
    session: AuthenticatedSession = Depends(require_authenticated_session),
) -> AccountDeleteResponse:
    return await _store(request).delete_user_account(session, request_id=_req_id(request))
