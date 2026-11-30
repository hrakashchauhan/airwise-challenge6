"""Supabase Data API (PostgREST) persistence client forwarding verified user JWTs for RLS."""
from __future__ import annotations

import logging
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Any
from urllib.parse import quote

import httpx

from app.config import Settings
from app.errors import APIError
from app.logging_utils import emit_event
from app.schemas.api import (
    AccountDeleteResponse,
    ActionHistoryItem,
    ActionListResponse,
    AirCheckHistoryItem,
    AirCheckListResponse,
    AiUsageStatusResponse,
    BudgetPreference,
    ClerkWebhookResponse,
    CreateSavedPlaceRequest,
    DeleteResultResponse,
    GoalType,
    ImportAirChecksRequest,
    ImportAirChecksResponse,
    PersonaType,
    PlanHistoryItem,
    PlanListResponse,
    RecordActionRequest,
    RoutineActivity,
    SaveAirCheckRequest,
    SavePlanRequest,
    SavedPlaceItem,
    SavedPlaceListResponse,
    UpdateActionStatusRequest,
    UserPreferencesResponse,
    UserPreferencesUpdateRequest,
    UserProfileCreateRequest,
    UserProfileResponse,
    UserProfileUpdateRequest,
)
from app.security.auth import AuthenticatedSession, assert_resource_owner

_VALID_PERSONAS: frozenset[str] = frozenset(
    {"resident", "student_commuter", "outdoor_worker", "caregiver", "household_cook", "older_adult"}
)
_VALID_ROUTINES: frozenset[str] = frozenset(
    {"commute", "outdoor_work", "school", "cooking", "exercise", "caregiving", "home"}
)
_VALID_GOALS: frozenset[str] = frozenset(
    {
        "protect_children",
        "safe_commute",
        "cleaner_cooking",
        "outdoor_fitness",
        "reduce_dust",
        "general_awareness",
    }
)

_CLERK_ACCOUNT_RESOURCES = {
    "profiles": "app_profiles",
    "user_preferences": "clerk_user_preferences",
    "air_check_history": "clerk_air_check_history",
    "plan_history": "clerk_plan_history",
    "action_history": "clerk_action_history",
    "ai_usage_daily": "clerk_ai_usage_daily",
    "rpc/consume_ai_daily_quota": "rpc/consume_clerk_ai_daily_quota",
}
_ACCOUNT_HISTORY_TABLES = ("action_history", "plan_history", "air_check_history", "user_preferences")


def _profile_owner_column(session: AuthenticatedSession) -> str:
    return "user_id" if session.user.auth_provider == "clerk" else "id"


def _from_db_persona(raw_persona: str | None, schedule_context: str | None = None) -> PersonaType:
    if schedule_context and schedule_context in _VALID_PERSONAS:
        return schedule_context  # type: ignore[return-value]
    mapping: dict[str, PersonaType] = {
        "home": "resident",
        "resident": "resident",
        "commuter": "student_commuter",
        "student": "student_commuter",
        "student_commuter": "student_commuter",
        "outdoor_worker": "outdoor_worker",
        "caregiver": "caregiver",
        "household_cook": "household_cook",
        "older_adult": "older_adult",
    }
    return mapping.get(raw_persona or "", "resident")


def _from_db_budget(raw_budget: str | None) -> BudgetPreference:
    if raw_budget in ("free_only", "no_cost", "not_set", None, ""):
        return "no_cost"
    if raw_budget == "low_cost":
        return "low_cost"
    if raw_budget == "flexible":
        return "flexible"
    return "no_cost"


def _validate_uuid(value: str, label: str = "resource ID") -> str:
    try:
        return str(uuid.UUID(value))
    except ValueError as exc:
        raise APIError(422, "INVALID_UUID", f"Invalid {label} format.") from exc


def _parse_iso_dt(raw: Any) -> datetime | None:
    if not raw or not isinstance(raw, str):
        return None
    text = raw.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    dt = datetime.fromisoformat(text)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


class SupabaseUserDataStore:
    """User-scoped PostgREST persistence preserving PostgreSQL RLS via forwarded Bearer JWT."""

    def __init__(
        self,
        *,
        settings: Settings,
        http_client: httpx.AsyncClient,
        logger: logging.Logger,
    ) -> None:
        self._settings = settings
        self._client = http_client
        self._logger = logger

    def _require_configured(self) -> tuple[str, str]:
        if not self._settings.is_supabase_db_configured():
            raise APIError(
                503,
                "DATABASE_NOT_CONFIGURED",
                "Persistent account storage is not configured on this server.",
            )
        base_url = (self._settings.supabase_url or "").strip().rstrip("/")
        pub_key = (self._settings.supabase_publishable_key or "").strip()
        return base_url, pub_key

    def _headers(
        self,
        session: AuthenticatedSession,
        pub_key: str,
        *,
        prefer: str | None = None,
    ) -> dict[str, str]:
        headers = {
            "apikey": pub_key,
            "Authorization": f"Bearer {session.access_token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        if prefer:
            headers["Prefer"] = prefer
        return headers

    async def _request(
        self,
        method: str,
        path: str,
        *,
        session: AuthenticatedSession,
        params: list[tuple[str, str]] | dict[str, str] | None = None,
        json_body: Any = None,
        prefer: str | None = None,
        request_id: str | None = None,
        route_template: str | None = None,
    ) -> httpx.Response:
        base_url, pub_key = self._require_configured()
        resource = path.lstrip("/")
        if session.user.auth_provider == "clerk":
            resource = _CLERK_ACCOUNT_RESOURCES.get(resource, resource)
        url = f"{base_url}/rest/v1/{resource}"
        try:
            response = await self._client.request(
                method,
                url,
                headers=self._headers(session, pub_key, prefer=prefer),
                params=params,
                json=json_body,
                timeout=self._settings.upstream_timeout_seconds,
            )
        except httpx.TimeoutException as exc:
            emit_event(
                self._logger,
                logging.WARNING,
                "db_request_failed",
                request_id=request_id,
                route_template=route_template,
                dependency="supabase_rest",
                error_code="DB_TIMEOUT",
                error_class=type(exc).__name__,
            )
            raise APIError(503, "DATABASE_UNAVAILABLE", "Account database request timed out.") from exc
        except httpx.RequestError as exc:
            emit_event(
                self._logger,
                logging.WARNING,
                "db_request_failed",
                request_id=request_id,
                route_template=route_template,
                dependency="supabase_rest",
                error_code="DB_NETWORK_ERROR",
                error_class=type(exc).__name__,
            )
            raise APIError(503, "DATABASE_UNAVAILABLE", "Account database could not be reached.") from exc

        if response.status_code < 400:
            return response

        pg_code = ""
        try:
            err_json = response.json()
            if isinstance(err_json, dict):
                pg_code = str(err_json.get("code") or "")
        except ValueError:
            err_json = None

        emit_event(
            self._logger,
            logging.WARNING,
            "db_request_failed",
            request_id=request_id,
            route_template=route_template,
            status_code=response.status_code,
            dependency="supabase_rest",
            error_code=pg_code or f"DB_HTTP_{response.status_code}",
        )

        if response.status_code == 401:
            if session.user.auth_provider == "clerk":
                raise APIError(
                    503, "DATABASE_AUTH_REJECTED",
                    "Account storage did not accept this Clerk session. Check the database identity integration.",
                )
            raise APIError(401, "AUTH_INVALID", "Authentication token was rejected by the database.")
        if response.status_code == 403 or pg_code == "42501":
            raise APIError(403, "FORBIDDEN", "Access to this account resource is denied.")
        if pg_code in {"PGRST202", "PGRST205", "42P01", "42883"}:
            raise APIError(503, "DATABASE_SCHEMA_NOT_READY", "Account storage has not finished provisioning.")
        if response.status_code == 404:
            raise APIError(404, "NOT_FOUND", "Requested record was not found.")
        if response.status_code == 409 or pg_code == "23505":
            raise APIError(409, "CONFLICT", "Record already exists.")
        if response.status_code == 400 or pg_code in {"22P02", "23514", "23502"}:
            raise APIError(422, "VALIDATION_ERROR", "Database rejected invalid or out-of-range fields.")
        raise APIError(503, "DATABASE_UNAVAILABLE", "Account database returned an upstream error.")

    def _to_profile_response(self, row: dict[str, Any], session: AuthenticatedSession) -> UserProfileResponse:
        owner_id = str(row.get(_profile_owner_column(session)) or "")
        assert_resource_owner(session.user, owner_id)
        locale = row.get("locale") if row.get("locale") in ("en", "hi") else "en"
        return UserProfileResponse(
            user_id=owner_id,
            display_name=row.get("display_name"),
            locale=locale,  # type: ignore[arg-type]
            onboarding_completed=bool(row.get("onboarding_completed", False)),
            created_at=_parse_iso_dt(row.get("created_at")),
            updated_at=_parse_iso_dt(row.get("updated_at")),
        )

    def _to_preferences_response(self, row: dict[str, Any], session: AuthenticatedSession) -> UserPreferencesResponse:
        owner_id = str(row.get("user_id") or "")
        assert_resource_owner(session.user, owner_id)
        raw_routine = row.get("routine") if isinstance(row.get("routine"), list) else []
        raw_goals = row.get("goals") if isinstance(row.get("goals"), list) else []
        routine: list[RoutineActivity] = [r for r in raw_routine if isinstance(r, str) and r in _VALID_ROUTINES]  # type: ignore[misc]
        goals: list[GoalType] = [g for g in raw_goals if isinstance(g, str) and g in _VALID_GOALS]  # type: ignore[misc]
        return UserPreferencesResponse(
            user_id=owner_id,
            persona=_from_db_persona(row.get("persona"), row.get("schedule_context")),
            budget_preference=_from_db_budget(row.get("budget_preference")),
            routine=routine,
            goals=goals,
            history_enabled=bool(row.get("history_enabled", False)),
            updated_at=_parse_iso_dt(row.get("updated_at")),
        )

    def _to_air_check_item(self, row: dict[str, Any], session: AuthenticatedSession) -> AirCheckHistoryItem:
        owner_id = str(row.get("user_id") or session.user.user_id)
        assert_resource_owner(session.user, owner_id)
        saved_at = _parse_iso_dt(row.get("saved_at")) or datetime.now(timezone.utc)
        return AirCheckHistoryItem(
            id=str(row["id"]),
            saved_at=saved_at,
            location_snapshot=dict(row.get("location_snapshot") or {}),
            data_snapshot=dict(row.get("data_snapshot") or {}),
            snapshot_schema_version=str(row.get("snapshot_schema_version") or "1"),
        )

    def _to_plan_item(self, row: dict[str, Any], session: AuthenticatedSession) -> PlanHistoryItem:
        owner_id = str(row.get("user_id") or session.user.user_id)
        assert_resource_owner(session.user, owner_id)
        saved_at = _parse_iso_dt(row.get("saved_at")) or datetime.now(timezone.utc)
        return PlanHistoryItem(
            id=str(row["id"]),
            saved_at=saved_at,
            location_snapshot=dict(row.get("location_snapshot") or {}),
            plan_snapshot=dict(row.get("plan_snapshot") or {}),
            snapshot_schema_version=str(row.get("snapshot_schema_version") or "1"),
        )

    def _to_action_item(self, row: dict[str, Any], session: AuthenticatedSession) -> ActionHistoryItem:
        owner_id = str(row.get("user_id") or session.user.user_id)
        assert_resource_owner(session.user, owner_id)
        updated_at = _parse_iso_dt(row.get("status_updated_at")) or datetime.now(timezone.utc)
        return ActionHistoryItem(
            id=str(row["id"]),
            action_id=str(row["action_id"]),
            rule_id=str(row["rule_id"]),
            rule_version=str(row["rule_version"]),
            title_snapshot=str(row["title_snapshot"]),
            status=row["status"],
            reason_code=row.get("reason_code"),
            created_at=_parse_iso_dt(row.get("created_at")),
            status_updated_at=updated_at,
        )

    async def get_profile(
        self, session: AuthenticatedSession, *, request_id: str | None = None
    ) -> UserProfileResponse:
        owner_col = _profile_owner_column(session)
        resp = await self._request(
            "GET",
            "profiles",
            session=session,
            params={
                "select": f"{owner_col},display_name,locale,onboarding_completed,created_at,updated_at",
                owner_col: f"eq.{session.user.user_id}",
                "limit": "1",
            },
            request_id=request_id,
            route_template="/api/v1/me/profile",
        )
        rows = resp.json()
        if not rows:
            raise APIError(404, "PROFILE_NOT_FOUND", "User profile has not been created yet.")
        return self._to_profile_response(rows[0], session)

    async def create_profile(
        self,
        session: AuthenticatedSession,
        payload: UserProfileCreateRequest,
        *,
        request_id: str | None = None,
    ) -> UserProfileResponse:
        display_name = payload.display_name.strip() if payload.display_name else None
        resp = await self._request(
            "POST",
            "profiles",
            session=session,
            json_body={
                _profile_owner_column(session): session.user.user_id,
                "display_name": display_name or None,
                "locale": payload.locale,
                "onboarding_completed": payload.onboarding_completed,
            },
            prefer="return=representation",
            request_id=request_id,
            route_template="/api/v1/me/profile",
        )
        rows = resp.json()
        if not rows:
            raise APIError(503, "DATABASE_UNAVAILABLE", "Profile creation returned no record.")
        return self._to_profile_response(rows[0], session)

    async def update_profile(
        self,
        session: AuthenticatedSession,
        payload: UserProfileUpdateRequest,
        *,
        request_id: str | None = None,
    ) -> UserProfileResponse:
        body: dict[str, Any] = {}
        if "display_name" in payload.model_fields_set:
            trimmed = payload.display_name.strip() if payload.display_name else None
            body["display_name"] = trimmed or None
        if payload.locale is not None:
            body["locale"] = payload.locale
        if payload.onboarding_completed is not None:
            body["onboarding_completed"] = payload.onboarding_completed
        if not body:
            return await self.get_profile(session, request_id=request_id)

        owner_col = _profile_owner_column(session)
        resp = await self._request(
            "PATCH",
            "profiles",
            session=session,
            params={
                owner_col: f"eq.{session.user.user_id}",
                "select": f"{owner_col},display_name,locale,onboarding_completed,created_at,updated_at",
            },
            json_body=body,
            prefer="return=representation",
            request_id=request_id,
            route_template="/api/v1/me/profile",
        )
        rows = resp.json()
        if not rows:
            raise APIError(404, "PROFILE_NOT_FOUND", "User profile was not found.")
        return self._to_profile_response(rows[0], session)

    async def get_preferences(
        self, session: AuthenticatedSession, *, request_id: str | None = None
    ) -> UserPreferencesResponse:
        resp = await self._request(
            "GET",
            "user_preferences",
            session=session,
            params={
                "select": "user_id,persona,schedule_context,budget_preference,routine,goals,history_enabled,updated_at",
                "user_id": f"eq.{session.user.user_id}",
                "limit": "1",
            },
            request_id=request_id,
            route_template="/api/v1/me/preferences",
        )
        rows = resp.json()
        if not rows:
            return UserPreferencesResponse(
                user_id=session.user.user_id,
                persona="resident",
                budget_preference="no_cost",
                routine=[],
                goals=[],
                history_enabled=False,
                updated_at=None,
            )
        return self._to_preferences_response(rows[0], session)

    async def update_preferences(
        self,
        session: AuthenticatedSession,
        payload: UserPreferencesUpdateRequest,
        *,
        request_id: str | None = None,
    ) -> UserPreferencesResponse:
        resp = await self._request(
            "POST",
            "user_preferences",
            session=session,
            params={
                "on_conflict": "user_id",
                "select": "user_id,persona,schedule_context,budget_preference,routine,goals,history_enabled,updated_at",
            },
            json_body={
                "user_id": session.user.user_id,
                "persona": payload.persona,
                "schedule_context": payload.persona,
                "budget_preference": payload.budget_preference,
                "routine": list(dict.fromkeys(payload.routine)),
                "goals": list(dict.fromkeys(payload.goals)),
                "history_enabled": payload.history_enabled,
            },
            prefer="return=representation,resolution=merge-duplicates",
            request_id=request_id,
            route_template="/api/v1/me/preferences",
        )
        rows = resp.json()
        if not rows:
            raise APIError(503, "DATABASE_UNAVAILABLE", "Preference update returned no record.")
        return self._to_preferences_response(rows[0], session)

    async def create_air_check(
        self,
        session: AuthenticatedSession,
        payload: SaveAirCheckRequest,
        *,
        request_id: str | None = None,
    ) -> AirCheckHistoryItem:
        resp = await self._request(
            "POST",
            "air_check_history",
            session=session,
            json_body={
                "user_id": session.user.user_id,
                "location_snapshot": payload.location.model_dump(mode="json"),
                "data_snapshot": payload.summary.model_dump(mode="json"),
                "snapshot_schema_version": "1",
            },
            prefer="return=representation",
            request_id=request_id,
            route_template="/api/v1/me/air-checks",
        )
        rows = resp.json()
        if not rows:
            raise APIError(503, "DATABASE_UNAVAILABLE", "Air check insert returned no record.")
        return self._to_air_check_item(rows[0], session)

    async def import_air_checks(
        self,
        session: AuthenticatedSession,
        payload: ImportAirChecksRequest,
        *,
        request_id: str | None = None,
    ) -> ImportAirChecksResponse:
        rows_to_insert = [
            {
                "user_id": session.user.user_id,
                "location_snapshot": {
                    "city": item.city,
                    "state": "Imported from device",
                    "latitude_rounded": None,
                    "longitude_rounded": None,
                },
                "data_snapshot": {
                    "imported_from_device": True,
                    "mode": item.mode,
                    "saved_at": item.saved_at.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "actions_completed": item.actions,
                },
                "snapshot_schema_version": "1",
                "saved_at": item.saved_at.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            }
            for item in payload.items[:50]
        ]
        resp = await self._request(
            "POST",
            "air_check_history",
            session=session,
            json_body=rows_to_insert,
            prefer="return=representation",
            request_id=request_id,
            route_template="/api/v1/me/air-checks/import",
        )
        inserted = resp.json()
        return ImportAirChecksResponse(imported_count=len(inserted) if isinstance(inserted, list) else len(rows_to_insert))

    async def list_air_checks(
        self,
        session: AuthenticatedSession,
        *,
        page: int = 0,
        page_size: int = 20,
        since: datetime | None = None,
        until: datetime | None = None,
        request_id: str | None = None,
    ) -> AirCheckListResponse:
        offset = page * page_size
        params: list[tuple[str, str]] = [
            ("select", "id,user_id,saved_at,location_snapshot,data_snapshot,snapshot_schema_version"),
            ("user_id", f"eq.{session.user.user_id}"),
            ("order", "saved_at.desc"),
            ("limit", str(page_size + 1)),
            ("offset", str(offset)),
        ]
        if since is not None:
            params.append(("saved_at", f"gte.{since.astimezone(timezone.utc).isoformat()}"))
        if until is not None:
            params.append(("saved_at", f"lte.{until.astimezone(timezone.utc).isoformat()}"))

        resp = await self._request(
            "GET",
            "air_check_history",
            session=session,
            params=params,
            request_id=request_id,
            route_template="/api/v1/me/air-checks",
        )
        rows = resp.json() or []
        has_more = len(rows) > page_size
        items = [self._to_air_check_item(r, session) for r in rows[:page_size]]
        return AirCheckListResponse(items=items, page=page, page_size=page_size, has_more=has_more)

    async def get_air_check(
        self,
        session: AuthenticatedSession,
        check_id: str,
        *,
        request_id: str | None = None,
    ) -> AirCheckHistoryItem:
        clean_id = _validate_uuid(check_id, "check_id")
        resp = await self._request(
            "GET",
            "air_check_history",
            session=session,
            params={
                "select": "id,user_id,saved_at,location_snapshot,data_snapshot,snapshot_schema_version",
                "id": f"eq.{clean_id}",
                "limit": "1",
            },
            request_id=request_id,
            route_template="/api/v1/me/air-checks/{check_id}",
        )
        rows = resp.json() or []
        if not rows:
            raise APIError(404, "NOT_FOUND", "Saved air check was not found.")
        return self._to_air_check_item(rows[0], session)

    async def delete_air_check(
        self,
        session: AuthenticatedSession,
        check_id: str,
        *,
        request_id: str | None = None,
    ) -> DeleteResultResponse:
        clean_id = _validate_uuid(check_id, "check_id")
        resp = await self._request(
            "DELETE",
            "air_check_history",
            session=session,
            params={"id": f"eq.{clean_id}", "user_id": f"eq.{session.user.user_id}"},
            prefer="return=representation",
            request_id=request_id,
            route_template="/api/v1/me/air-checks/{check_id}",
        )
        rows = resp.json() or []
        if not rows:
            raise APIError(404, "NOT_FOUND", "Saved air check was not found.")
        return DeleteResultResponse(deleted=True, id=clean_id)

    async def clear_air_checks(
        self,
        session: AuthenticatedSession,
        *,
        request_id: str | None = None,
    ) -> DeleteResultResponse:
        resp = await self._request(
            "DELETE",
            "air_check_history",
            session=session,
            params={"user_id": f"eq.{session.user.user_id}"},
            prefer="return=representation",
            request_id=request_id,
            route_template="/api/v1/me/air-checks",
        )
        rows = resp.json() or []
        return DeleteResultResponse(deleted=True, deleted_count=len(rows))

    async def create_plan(
        self,
        session: AuthenticatedSession,
        payload: SavePlanRequest,
        *,
        request_id: str | None = None,
    ) -> PlanHistoryItem:
        resp = await self._request(
            "POST",
            "plan_history",
            session=session,
            json_body={
                "user_id": session.user.user_id,
                "location_snapshot": payload.location.model_dump(mode="json"),
                "plan_snapshot": payload.plan.model_dump(mode="json"),
                "snapshot_schema_version": "1",
            },
            prefer="return=representation",
            request_id=request_id,
            route_template="/api/v1/me/plans",
        )
        rows = resp.json() or []
        if not rows:
            raise APIError(503, "DATABASE_UNAVAILABLE", "Plan insert returned no record.")
        return self._to_plan_item(rows[0], session)

    async def list_plans(
        self,
        session: AuthenticatedSession,
        *,
        page: int = 0,
        page_size: int = 20,
        since: datetime | None = None,
        until: datetime | None = None,
        request_id: str | None = None,
    ) -> PlanListResponse:
        offset = page * page_size
        params: list[tuple[str, str]] = [
            ("select", "id,user_id,saved_at,location_snapshot,plan_snapshot,snapshot_schema_version"),
            ("user_id", f"eq.{session.user.user_id}"),
            ("order", "saved_at.desc"),
            ("limit", str(page_size + 1)),
            ("offset", str(offset)),
        ]
        if since is not None:
            params.append(("saved_at", f"gte.{since.astimezone(timezone.utc).isoformat()}"))
        if until is not None:
            params.append(("saved_at", f"lte.{until.astimezone(timezone.utc).isoformat()}"))

        resp = await self._request(
            "GET",
            "plan_history",
            session=session,
            params=params,
            request_id=request_id,
            route_template="/api/v1/me/plans",
        )
        rows = resp.json() or []
        has_more = len(rows) > page_size
        items = [self._to_plan_item(r, session) for r in rows[:page_size]]
        return PlanListResponse(items=items, page=page, page_size=page_size, has_more=has_more)

    async def get_plan(
        self,
        session: AuthenticatedSession,
        plan_id: str,
        *,
        request_id: str | None = None,
    ) -> PlanHistoryItem:
        clean_id = _validate_uuid(plan_id, "plan_id")
        resp = await self._request(
            "GET",
            "plan_history",
            session=session,
            params={
                "select": "id,user_id,saved_at,location_snapshot,plan_snapshot,snapshot_schema_version",
                "id": f"eq.{clean_id}",
                "limit": "1",
            },
            request_id=request_id,
            route_template="/api/v1/me/plans/{plan_id}",
        )
        rows = resp.json() or []
        if not rows:
            raise APIError(404, "NOT_FOUND", "Saved plan was not found.")
        return self._to_plan_item(rows[0], session)

    async def delete_plan(
        self,
        session: AuthenticatedSession,
        plan_id: str,
        *,
        request_id: str | None = None,
    ) -> DeleteResultResponse:
        clean_id = _validate_uuid(plan_id, "plan_id")
        resp = await self._request(
            "DELETE",
            "plan_history",
            session=session,
            params={"id": f"eq.{clean_id}", "user_id": f"eq.{session.user.user_id}"},
            prefer="return=representation",
            request_id=request_id,
            route_template="/api/v1/me/plans/{plan_id}",
        )
        rows = resp.json() or []
        if not rows:
            raise APIError(404, "NOT_FOUND", "Saved plan was not found.")
        return DeleteResultResponse(deleted=True, id=clean_id)

    async def list_actions(
        self,
        session: AuthenticatedSession,
        *,
        page: int = 0,
        page_size: int = 20,
        since: datetime | None = None,
        until: datetime | None = None,
        request_id: str | None = None,
    ) -> ActionListResponse:
        offset = page * page_size
        params: list[tuple[str, str]] = [
            (
                "select",
                "id,user_id,action_id,rule_id,rule_version,title_snapshot,status,reason_code,created_at,status_updated_at",
            ),
            ("user_id", f"eq.{session.user.user_id}"),
            ("order", "status_updated_at.desc"),
            ("limit", str(page_size + 1)),
            ("offset", str(offset)),
        ]
        if since is not None:
            params.append(("status_updated_at", f"gte.{since.astimezone(timezone.utc).isoformat()}"))
        if until is not None:
            params.append(("status_updated_at", f"lte.{until.astimezone(timezone.utc).isoformat()}"))

        resp = await self._request(
            "GET",
            "action_history",
            session=session,
            params=params,
            request_id=request_id,
            route_template="/api/v1/me/actions",
        )
        rows = resp.json() or []
        has_more = len(rows) > page_size
        items = [self._to_action_item(r, session) for r in rows[:page_size]]
        return ActionListResponse(items=items, page=page, page_size=page_size, has_more=has_more)

    async def record_action(
        self,
        session: AuthenticatedSession,
        payload: RecordActionRequest,
        *,
        request_id: str | None = None,
    ) -> ActionHistoryItem:
        resp = await self._request(
            "POST",
            "action_history",
            session=session,
            json_body={
                "user_id": session.user.user_id,
                "action_id": payload.action_id,
                "rule_id": payload.rule_id,
                "rule_version": payload.rule_version,
                "title_snapshot": payload.title_snapshot,
                "status": payload.status,
                "reason_code": payload.reason_code,
                "status_updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            },
            prefer="return=representation",
            request_id=request_id,
            route_template="/api/v1/me/actions",
        )
        rows = resp.json() or []
        if not rows:
            raise APIError(503, "DATABASE_UNAVAILABLE", "Action insert returned no record.")
        return self._to_action_item(rows[0], session)

    async def update_action(
        self,
        session: AuthenticatedSession,
        action_record_id: str,
        payload: UpdateActionStatusRequest,
        *,
        request_id: str | None = None,
    ) -> ActionHistoryItem:
        clean_id = _validate_uuid(action_record_id, "action_record_id")
        resp = await self._request(
            "PATCH",
            "action_history",
            session=session,
            params={
                "id": f"eq.{clean_id}",
                "user_id": f"eq.{session.user.user_id}",
                "select": "id,user_id,action_id,rule_id,rule_version,title_snapshot,status,reason_code,created_at,status_updated_at",
            },
            json_body={
                "status": payload.status,
                "reason_code": payload.reason_code,
                "status_updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            },
            prefer="return=representation",
            request_id=request_id,
            route_template="/api/v1/me/actions/{action_record_id}",
        )
        rows = resp.json() or []
        if not rows:
            raise APIError(404, "NOT_FOUND", "Action record was not found.")
        return self._to_action_item(rows[0], session)

    async def consume_ai_daily_quota(
        self,
        session: AuthenticatedSession,
        daily_limit: int,
        *,
        request_id: str | None = None,
    ) -> dict[str, Any]:
        resp = await self._request(
            "POST",
            "rpc/consume_ai_daily_quota",
            session=session,
            json_body={"p_daily_limit": daily_limit},
            request_id=request_id,
            route_template="/api/v1/assistant/message",
        )
        data = resp.json()
        if not isinstance(data, dict):
            raise APIError(503, "DATABASE_UNAVAILABLE", "Quota RPC returned unexpected format.")
        return data

    async def get_ai_usage_today(
        self,
        session: AuthenticatedSession,
        *,
        request_id: str | None = None,
    ) -> AiUsageStatusResponse:
        today_utc = datetime.now(timezone.utc).date()
        reset_at = datetime.combine(today_utc + timedelta(days=1), datetime.min.time(), tzinfo=timezone.utc)
        resp = await self._request(
            "GET",
            "ai_usage_daily",
            session=session,
            params={
                "select": "request_count",
                "user_id": f"eq.{session.user.user_id}",
                "usage_date": f"eq.{today_utc.isoformat()}",
                "limit": "1",
            },
            request_id=request_id,
            route_template="/api/v1/me/ai-usage",
        )
        rows = resp.json() or []
        used = int(rows[0]["request_count"]) if rows else 0
        limit = self._settings.max_chat_requests_per_user_per_day
        return AiUsageStatusResponse(
            usage_date_utc=today_utc,
            used_today=used,
            daily_limit=limit,
            remaining_today=max(0, limit - used),
            reset_at_utc=reset_at,
            per_minute_limit=self._settings.max_chat_requests_per_minute,
            ai_configured=self._settings.is_ai_configured(),
        )

    # ------------------------------------------------------------------
    # Saved Places CRUD (RLS user-forwarded JWT)
    # ------------------------------------------------------------------

    @staticmethod
    def _to_saved_place(row: dict[str, Any], session: AuthenticatedSession) -> SavedPlaceItem:
        owner_id = str(row.get("user_id") or "")
        assert_resource_owner(session.user, owner_id)
        return SavedPlaceItem(
            id=str(row["id"]),
            user_id=owner_id,
            label=str(row.get("label") or "Saved Location"),
            latitude=float(row["latitude"]),
            longitude=float(row["longitude"]),
            admin_area=row.get("admin_area"),
            country_code=row.get("country_code"),
            notes=row.get("notes"),
            created_at=_parse_iso_dt(row.get("created_at")),
        )

    async def list_saved_places(
        self,
        session: AuthenticatedSession,
        *,
        request_id: str | None = None,
    ) -> SavedPlaceListResponse:
        resp = await self._request(
            "GET",
            "saved_places",
            session=session,
            params={
                "select": "*",
                "user_id": f"eq.{session.user.user_id}",
                "order": "created_at.desc",
                "limit": "20",
            },
            request_id=request_id,
            route_template="/api/v1/me/saved-places",
        )
        rows = resp.json() or []
        items = [self._to_saved_place(row, session) for row in rows]
        return SavedPlaceListResponse(items=items, total=len(items))

    async def create_saved_place(
        self,
        session: AuthenticatedSession,
        payload: CreateSavedPlaceRequest,
        *,
        request_id: str | None = None,
    ) -> SavedPlaceItem:
        existing = await self.list_saved_places(session, request_id=request_id)
        if existing.total >= 20:
            raise APIError(422, "SAVED_PLACES_LIMIT_REACHED", "Maximum of 20 saved places allowed per account.")
        body = {
            "user_id": session.user.user_id,
            "label": payload.label.strip(),
            "latitude": round(payload.latitude, 5),
            "longitude": round(payload.longitude, 5),
            "admin_area": payload.admin_area.strip() if payload.admin_area else None,
            "country_code": payload.country_code.strip().upper() if payload.country_code else None,
            "notes": payload.notes.strip() if payload.notes else None,
        }
        resp = await self._request(
            "POST",
            "saved_places",
            session=session,
            json_body=body,
            prefer="return=representation",
            request_id=request_id,
            route_template="/api/v1/me/saved-places",
        )
        rows = resp.json() or []
        if not rows:
            raise APIError(503, "DATABASE_UNAVAILABLE", "Database did not return saved place record.")
        return self._to_saved_place(rows[0], session)

    async def delete_saved_place(
        self,
        session: AuthenticatedSession,
        place_id: str,
        *,
        request_id: str | None = None,
    ) -> DeleteResultResponse:
        clean_id = _validate_uuid(place_id, "saved place ID")
        resp = await self._request(
            "DELETE",
            "saved_places",
            session=session,
            params={
                "id": f"eq.{clean_id}",
                "user_id": f"eq.{session.user.user_id}",
            },
            prefer="return=representation",
            request_id=request_id,
            route_template="/api/v1/me/saved-places/{place_id}",
        )
        rows = resp.json() or []
        if not rows:
            raise APIError(404, "NOT_FOUND", "Saved place record was not found.")
        return DeleteResultResponse(deleted=True, id=clean_id)

    # ------------------------------------------------------------------
    # Account Deletion & Privileged Clerk Webhook Sync
    # ------------------------------------------------------------------

    async def _admin_rest_request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, str] | None = None,
        json_body: Any = None,
        prefer: str | None = None,
    ) -> httpx.Response:
        """Privileged server-only PostgREST helper (NEVER exposed to normal user CRUD)."""
        base_url = (self._settings.supabase_url or "").strip().rstrip("/")
        service_key = self._settings.resolved_service_role_key()
        if not base_url or not service_key:
            raise APIError(
                503,
                "PRIVILEGED_STORE_NOT_CONFIGURED",
                "Service-role database credentials are required for server-side lifecycle management.",
            )
        headers = {
            "apikey": service_key,
            "Authorization": f"Bearer {service_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        if prefer:
            headers["Prefer"] = prefer
        return await self._client.request(
            method,
            f"{base_url}/rest/v1/{path.lstrip('/')}",
            headers=headers,
            params=params,
            json=json_body,
            timeout=self._settings.upstream_timeout_seconds,
        )

    async def delete_user_account(
        self,
        session: AuthenticatedSession,
        *,
        request_id: str | None = None,
    ) -> AccountDeleteResponse:
        """Remove account data before deleting the verified login identity."""
        uid = session.user.user_id
        is_clerk = session.user.auth_provider == "clerk"
        self._require_configured()
        service_key = self._settings.resolved_service_role_key()
        clerk_secret = self._settings.resolved_clerk_secret_key()
        if not service_key or (is_clerk and not clerk_secret):
            raise APIError(503, "ACCOUNT_DELETE_NOT_CONFIGURED", "Account deletion is not configured on this server.")

        deleted_tables: list[str] = []
        await self._request(
            "DELETE", "saved_places", session=session, params={"user_id": f"eq.{uid}"},
            request_id=request_id, route_template="/api/v1/me",
        )
        deleted_tables.append("saved_places")

        if is_clerk:
            # Ordinary account tables remain protected by the user's own RLS session.
            for table in (*_ACCOUNT_HISTORY_TABLES, "profiles"):
                await self._request(
                    "DELETE", table, session=session, params={"user_id": f"eq.{uid}"},
                    request_id=request_id, route_template="/api/v1/me",
                )
                deleted_tables.append(_CLERK_ACCOUNT_RESOURCES[table])
            for table, owner_column in (("clerk_ai_usage_daily", "user_id"), ("auth_identity_map", "subject_id")):
                try:
                    response = await self._admin_rest_request("DELETE", table, params={owner_column: f"eq.{uid}"})
                except httpx.RequestError as exc:
                    raise APIError(503, "ACCOUNT_DELETE_UNAVAILABLE", "Account cleanup could not finish. Please retry.") from exc
                if response.status_code >= 400:
                    raise APIError(503, "ACCOUNT_DELETE_UNAVAILABLE", "Account cleanup could not finish. Please retry.")
                deleted_tables.append(table)
            identity_url = f"https://api.clerk.com/v1/users/{quote(uid, safe='')}"
            identity_headers = {"Authorization": f"Bearer {clerk_secret}"}
        else:
            # Supabase Auth cascades to legacy UUID-owned tables, including profiles and quota.
            validated_uid = _validate_uuid(uid, "Supabase user ID")
            base_url = (self._settings.supabase_url or "").strip().rstrip("/")
            identity_url = f"{base_url}/auth/v1/admin/users/{validated_uid}"
            identity_headers = {"apikey": service_key, "Authorization": f"Bearer {service_key}"}

        try:
            response = await self._client.request(
                "DELETE",
                identity_url,
                headers=identity_headers,
                timeout=self._settings.upstream_timeout_seconds,
            )
        except httpx.RequestError as exc:
            raise APIError(503, "ACCOUNT_DELETE_UNAVAILABLE", "The login provider did not confirm deletion. Please retry.") from exc
        if response.status_code not in (200, 204, 404):
            raise APIError(503, "ACCOUNT_DELETE_UNAVAILABLE", "The login provider did not confirm deletion. Please retry.")
        if not is_clerk:
            deleted_tables.extend((*_ACCOUNT_HISTORY_TABLES, "profiles", "ai_usage_daily"))

        return AccountDeleteResponse(
            deleted=True,
            user_id=uid,
            provider=session.user.auth_provider,
            deleted_tables=deleted_tables,
            clerk_deleted=is_clerk,
        )

    async def process_clerk_webhook_event(
        self,
        *,
        event_id: str,
        event_type: str,
        payload: dict[str, Any],
        seen_events: set[str],
    ) -> ClerkWebhookResponse:
        """Process Clerk user lifecycle events idempotently without auto-merging unverified identities."""
        if event_id in seen_events:
            return ClerkWebhookResponse(
                received=True,
                event_id=event_id,
                event_type=event_type,
                duplicate=True,
                action_taken="ignored_duplicate_memory",
            )

        data = payload.get("data") or {}
        clerk_user_id = str(data.get("id") or "").strip()
        if not clerk_user_id:
            return ClerkWebhookResponse(
                received=True,
                event_id=event_id,
                event_type=event_type,
                duplicate=False,
                action_taken="ignored_missing_subject",
            )

        has_db_admin = bool((self._settings.supabase_url or "").strip() and self._settings.resolved_service_role_key())
        if has_db_admin:
            check = await self._admin_rest_request(
                "GET",
                "webhook_events",
                params={"select": "event_id", "event_id": f"eq.{event_id}", "limit": "1"},
            )
            if check.status_code == 200 and (check.json() or []):
                seen_events.add(event_id)
                return ClerkWebhookResponse(
                    received=True,
                    event_id=event_id,
                    event_type=event_type,
                    duplicate=True,
                    action_taken="ignored_duplicate_db",
                )

        action_taken = "recorded_event"
        if event_type in ("user.created", "user.updated") and has_db_admin:
            emails = data.get("email_addresses") or []
            primary_email_id = data.get("primary_email_address_id")
            verified_email: str | None = None
            for item in emails:
                if isinstance(item, dict) and item.get("id") == primary_email_id:
                    ver = item.get("verification") or {}
                    if ver.get("status") == "verified":
                        verified_email = item.get("email_address")
                    break
            display_name = " ".join(
                part for part in (data.get("first_name"), data.get("last_name")) if isinstance(part, str) and part.strip()
            ).strip() or None
            await self._admin_rest_request(
                "POST",
                "auth_identity_map",
                json_body={
                    "subject_id": clerk_user_id,
                    "provider": "clerk",
                    "verified_email": verified_email,
                    "display_name": display_name,
                },
                prefer="resolution=merge-duplicates,return=minimal",
            )
            action_taken = "upserted_identity_map"
        elif event_type == "user.deleted" and has_db_admin:
            account_tables = [
                ("saved_places", "user_id"),
                *[(_CLERK_ACCOUNT_RESOURCES[table], "user_id") for table in (*_ACCOUNT_HISTORY_TABLES, "profiles", "ai_usage_daily")],
                ("auth_identity_map", "subject_id"),
            ]
            for table, col in account_tables:
                response = await self._admin_rest_request("DELETE", table, params={col: f"eq.{clerk_user_id}"})
                if response.status_code >= 400:
                    raise APIError(503, "ACCOUNT_DELETE_UNAVAILABLE", "Account cleanup could not finish. Retry the event.")
            action_taken = "deleted_clerk_user_records"

        if has_db_admin:
            await self._admin_rest_request(
                "POST",
                "webhook_events",
                json_body={"event_id": event_id, "event_type": event_type, "subject_id": clerk_user_id},
                prefer="resolution=ignore-duplicates,return=minimal",
            )

        seen_events.add(event_id)
        if len(seen_events) > 2048:
            seen_events.clear()

        return ClerkWebhookResponse(
            received=True,
            event_id=event_id,
            event_type=event_type,
            duplicate=False,
            action_taken=action_taken,
        )
