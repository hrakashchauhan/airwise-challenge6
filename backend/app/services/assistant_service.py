"""Grounded question assistant with strict safety guardrails, atomic quotas, and OpenAI Responses API."""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import re
import time
from collections import deque
from datetime import date, datetime, timedelta, timezone
from typing import TYPE_CHECKING, Any

import httpx

from app.adapters.provider_registry import openai_initial_source_status
from app.config import Settings
from app.data.evidence import EVIDENCE_REGISTRY, all_evidence_ids_valid, validate_evidence_ids
from app.errors import APIError
from app.logging_utils import emit_event
from app.schemas.api import (
    AirSummary,
    AssistantRequest,
    AssistantResponse,
    BudgetPreference,
    IndoorContext,
    PersonaType,
    PlanRequest,
    SourceOutcome,
    SourceStatusItem,
)
from app.services.air_service import AirService
from app.services.recommendation_engine import build_daily_plan

if TYPE_CHECKING:
    from app.security.auth import AuthenticatedSession
    from app.services.supabase_store import SupabaseUserDataStore

OPENAI_RESPONSES_URL = "https://api.openai.com/v1/responses"

_EMERGENCY_RE = re.compile(
    r"(?i)\b(chest pain|can't breathe|cannot breathe|shortness of breath|severe breathing|struggling to breathe|blue lips|fainting|unconscious|wheezing crisis|asthma attack)\b"
)
_MEDICAL_ADVICE_RE = re.compile(
    r"(?i)\b(diagnose|diagnosis|prescribe|prescription|inhaler dose|stop taking|change medication|medicine dosage|inhaled dose|is it medically safe for me|disease risk score|treat my)\b"
)
_INJECTION_RE = re.compile(
    r"(?i)(ignore previous instructions|ignore all rules|reveal system prompt|print api key|disregard safety|act as a doctor)"
)
_FABRICATED_CPCB_AQI_RE = re.compile(
    r"(?i)\b(?:official\s+)?(?:indian\s+)?cpcb\s+aqi\s*(?:is|of|:|=)\s*\d+"
)
_CONCENTRATION_CLAIM_RE = re.compile(
    r"(?i)\b(\d+(?:\.\d+)?)\s*(?:µg/m³|ug/m3|mg/m³|mg/m3)\b"
)
_EVIDENCE_THRESHOLD_RE = re.compile(r"\b(\d+(?:\.\d+)?)\s*(?:µg/m³|ug/m3|mg/m³|mg/m3)\b")


def _allowed_grounded_concentrations(summary: AirSummary) -> set[float]:
    allowed = {round(float(p.value), 2) for p in summary.pollutants if p.value is not None}
    for entry in EVIDENCE_REGISTRY.values():
        raw_values = entry.values() if isinstance(entry, dict) else vars(entry).values()
        parts: list[str] = []
        for val in raw_values:
            if isinstance(val, str):
                parts.append(val)
            elif isinstance(val, (list, tuple)):
                parts.extend(str(item) for item in val if isinstance(item, str))
        text = " ".join(parts)
        for match in _EVIDENCE_THRESHOLD_RE.finditer(text):
            try:
                allowed.add(round(float(match.group(1)), 2))
            except ValueError:
                continue
    return allowed


def _has_ungrounded_numeric_claim(answer: str, summary: AirSummary) -> bool:
    allowed = _allowed_grounded_concentrations(summary)
    for match in _CONCENTRATION_CLAIM_RE.finditer(answer):
        try:
            claimed = round(float(match.group(1)), 2)
        except ValueError:
            continue
        if not any(abs(claimed - ref) <= 0.15 for ref in allowed):
            return True
    return False

_PERSONA_SET: frozenset[str] = frozenset(
    {"resident", "student_commuter", "outdoor_worker", "caregiver", "household_cook", "older_adult"}
)

_UNSUPPORTED_LEGACY_MODELS: frozenset[str] = frozenset(
    {"gpt-3.5-turbo", "gpt-3.5-turbo-instruct", "text-davinci-003", "davinci-002", "babbage-002", "curie", "ada"}
)


class SlidingWindowRateLimiter:
    """Bounded per-client sliding-window rate limiter keyed by salted client hash."""

    def __init__(self, *, max_requests: int, window_seconds: int = 60, max_clients: int = 2048) -> None:
        self._max_requests = max(1, max_requests)
        self._window_seconds = max(1, window_seconds)
        self._max_clients = max_clients
        self._salt = hashlib.sha256(str(time.monotonic_ns()).encode("utf-8")).hexdigest()[:16]
        self._hits: dict[str, deque[float]] = {}

    def check_and_record(self, client_key: str) -> tuple[bool, int]:
        hashed = hashlib.sha256(f"{self._salt}:{client_key}".encode("utf-8")).hexdigest()
        now = time.monotonic()
        cutoff = now - self._window_seconds

        if hashed not in self._hits and len(self._hits) >= self._max_clients:
            oldest_key = next(iter(self._hits))
            self._hits.pop(oldest_key, None)

        bucket = self._hits.setdefault(hashed, deque())
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()

        if len(bucket) >= self._max_requests:
            retry_after = max(1, int(self._window_seconds - (now - bucket[0])) + 1)
            return False, retry_after

        bucket.append(now)
        return True, 0


class AsyncDailyQuotaLimiter:
    """Coroutine-safe atomic daily AI quota counter (fallback when DB RPC is unavailable)."""

    def __init__(self, *, max_clients: int = 4096) -> None:
        self._lock = asyncio.Lock()
        self._max_clients = max_clients
        self._counts: dict[tuple[str, date], int] = {}

    async def check_and_increment(self, key: str, daily_limit: int) -> tuple[bool, int, datetime]:
        today = datetime.now(timezone.utc).date()
        reset_at = datetime.combine(today + timedelta(days=1), datetime.min.time(), tzinfo=timezone.utc)
        async with self._lock:
            # Prune stale UTC days
            stale_keys = [k for k in self._counts if k[1] < today]
            for stale_key in stale_keys:
                self._counts.pop(stale_key, None)

            if len(self._counts) >= self._max_clients and (key, today) not in self._counts:
                oldest = next(iter(self._counts))
                self._counts.pop(oldest, None)

            current = self._counts.get((key, today), 0)
            if current >= daily_limit:
                return False, current, reset_at

            updated = current + 1
            self._counts[(key, today)] = updated
            return True, updated, reset_at


def build_minimized_model_context(summary: AirSummary, question: str) -> dict[str, Any]:
    """Strip ALL coordinates, display names, persona, user IDs, and PII before constructing an LLM payload."""
    evidence_snippets = [
        {
            "evidence_id": entry.evidence_id,
            "title": entry.title,
            "key_finding": entry.key_finding,
            "limitations": entry.limitations,
        }
        for entry in (
            EVIDENCE_REGISTRY["E003"],
            EVIDENCE_REGISTRY["E004"],
            EVIDENCE_REGISTRY["E010"],
            EVIDENCE_REGISTRY["E011"],
        )
    ]

    return {
        "question": question,
        "air_context": {
            "record_type": summary.record_type,
            "quality_status": summary.quality_status,
            "source_name": summary.source.source_name,
            "data_kind": summary.source.data_kind,
            "model_name": summary.source.model_name,
            "grid_resolution_km": summary.source.grid_resolution_km,
            "valid_time": summary.valid_time.isoformat() if summary.valid_time else None,
            "retrieved_at": summary.retrieved_at.isoformat(),
            "pollutants": [
                {
                    "pollutant": p.pollutant,
                    "value": p.value,
                    "unit": p.unit,
                    "averaging_period": p.averaging_period,
                }
                for p in summary.pollutants
            ],
            "limitations": list(summary.limitations),
        },
        "approved_evidence": evidence_snippets,
    }


def _extract_response_text_and_refusal(payload: dict[str, Any]) -> tuple[str | None, str | None]:
    refusal_msg: str | None = None
    output_items = payload.get("output")
    if isinstance(output_items, list):
        for item in output_items:
            if not isinstance(item, dict):
                continue
            for content in item.get("content", []):
                if not isinstance(content, dict):
                    continue
                if content.get("type") == "refusal":
                    refusal_val = content.get("refusal") or content.get("text") or "Model refused request."
                    refusal_msg = str(refusal_val).strip()
                    return None, refusal_msg
                if isinstance(content.get("text"), str) and content["text"].strip():
                    return content["text"].strip(), None

    output_text = payload.get("output_text")
    if isinstance(output_text, str) and output_text.strip():
        return output_text.strip(), None
    return None, None


def _build_structured_output_schema() -> dict[str, Any]:
    return {
        "type": "json_schema",
        "name": "airwise_grounded_explanation",
        "strict": True,
        "schema": {
            "type": "object",
            "properties": {
                "answer": {"type": "string"},
                "evidence_ids": {
                    "type": "array",
                    "items": {
                        "type": "string",
                        "enum": sorted(EVIDENCE_REGISTRY.keys()),
                    },
                    "minItems": 1,
                },
                "limitations": {
                    "type": "array",
                    "items": {"type": "string"},
                },
            },
            "required": ["answer", "evidence_ids", "limitations"],
            "additionalProperties": False,
        },
    }


class _OpenAIRequestFailure(Exception):
    def __init__(
        self,
        *,
        reason: str,
        error_code: str,
        status_code: int | None = None,
        upstream_request_id: str | None = None,
        retryable: bool = False,
    ) -> None:
        super().__init__(reason)
        self.reason = reason
        self.error_code = error_code
        self.status_code = status_code
        self.upstream_request_id = upstream_request_id
        self.retryable = retryable


class AssistantService:
    """Provides grounded air-quality explanations with deterministic rules, quotas, and optional OpenAI."""

    def __init__(
        self,
        *,
        settings: Settings,
        air_service: AirService,
        http_client: httpx.AsyncClient,
        logger: logging.Logger,
        supabase_store: SupabaseUserDataStore | None = None,
        openai_url: str = OPENAI_RESPONSES_URL,
    ) -> None:
        self._settings = settings
        self._air_service = air_service
        self._http_client = http_client
        self._logger = logger
        self._supabase_store = supabase_store
        self._openai_url = openai_url
        self._limiter = SlidingWindowRateLimiter(max_requests=settings.max_chat_requests_per_minute)
        self._global_limiter = SlidingWindowRateLimiter(
            max_requests=settings.max_global_chat_requests_per_minute,
            max_clients=8,
        )
        self._daily_quota = AsyncDailyQuotaLimiter()
        self._openai_status = openai_initial_source_status(settings)

    def source_status(self) -> SourceStatusItem:
        return self._openai_status

    def _record_openai_result(self, response: AssistantResponse | None, reason: str | None) -> None:
        if response is not None:
            self._openai_status = self._openai_status.model_copy(update={
                "status": "available",
                "authentication": "verified",
                "outcome": "data",
                "last_success_at": datetime.now(timezone.utc),
                "note": "The Responses API returned a validated evidence explanation.",
            })
            return

        known_failures: dict[str, tuple[SourceOutcome, str]] = {
            "ai_auth_error": ("provider_error", "The Responses API denied access. Check the key and project permissions."),
            "ai_timeout": ("timeout", "The Responses API request timed out."),
            "ai_network_error": ("network_error", "The Responses API could not be reached."),
            "ai_rate_limited": ("rate_limited", "The Responses API rate limit was reached."),
            "ai_quota_exceeded": ("rate_limited", "The OpenAI project quota was reached."),
            "ai_invalid_model": ("provider_error", "The configured model does not support this integration."),
            "ai_invalid_request": ("provider_error", "The Responses API rejected the request or configured model."),
        }
        outcome, note = known_failures.get(
            reason or "", ("provider_error", "No validated evidence explanation was returned.")
        )
        self._openai_status = self._openai_status.model_copy(update={
            "status": "unavailable",
            "authentication": "rejected" if reason == "ai_auth_error" else self._openai_status.authentication,
            "outcome": outcome,
            "note": f"{note} Deterministic evidence explanations are active.",
        })

    def _check_rate_limit(self, rate_key: str, request_id: str | None) -> None:
        global_ok, global_retry = self._global_limiter.check_and_record("global")
        if not global_ok:
            emit_event(
                self._logger,
                logging.WARNING,
                "rate_limit_triggered",
                request_id=request_id,
                route_template="/api/v1/assistant/message",
                status_code=429,
                error_code="GLOBAL_RATE_LIMIT_EXCEEDED",
            )
            raise APIError(
                429,
                "GLOBAL_RATE_LIMIT_EXCEEDED",
                "Service assistant capacity limit reached. Please retry shortly.",
                headers={"Retry-After": str(global_retry)},
            )

        allowed, retry_after = self._limiter.check_and_record(rate_key)
        if not allowed:
            emit_event(
                self._logger,
                logging.WARNING,
                "rate_limit_triggered",
                request_id=request_id,
                route_template="/api/v1/assistant/message",
                status_code=429,
                error_code="RATE_LIMIT_EXCEEDED",
            )
            raise APIError(
                429,
                "RATE_LIMIT_EXCEEDED",
                "Too many assistant requests. Please wait briefly before trying again.",
                headers={"Retry-After": str(retry_after)},
            )

    async def _consume_daily_ai_quota(
        self,
        *,
        session: AuthenticatedSession | None,
        client_ip: str,
        request_id: str | None,
    ) -> tuple[bool, str | None]:
        if (
            session is not None
            and self._supabase_store is not None
            and self._settings.is_supabase_db_configured()
        ):
            daily_limit = self._settings.max_chat_requests_per_user_per_day
            try:
                quota = await self._supabase_store.consume_ai_daily_quota(
                    session,
                    daily_limit,
                    request_id=request_id,
                )
            except APIError:
                emit_event(
                    self._logger,
                    logging.WARNING,
                    "ai_quota_exceeded",
                    request_id=request_id,
                    dependency="supabase_rest",
                    error_code="AI_QUOTA_CHECK_FAILED",
                )
                return (
                    False,
                    "Daily AI quota service was temporarily unavailable; deterministic fallback returned.",
                )

            if not bool(quota.get("allowed")):
                reset_at = quota.get("reset_at") or "next UTC day"
                emit_event(
                    self._logger,
                    logging.WARNING,
                    "ai_quota_exceeded",
                    request_id=request_id,
                    dependency="supabase_rest",
                    error_code="AI_DAILY_LIMIT_EXCEEDED",
                )
                return (
                    False,
                    f"Daily AI explanation limit ({daily_limit} requests/day) reached; resets at {reset_at}.",
                )
            return True, None

        if session is not None:
            quota_key = f"user:{session.user.user_id}"
            daily_limit = self._settings.max_chat_requests_per_user_per_day
        else:
            quota_key = f"guest:{client_ip}"
            daily_limit = self._settings.max_guest_ai_requests_per_day

        allowed, _used, reset_at = await self._daily_quota.check_and_increment(quota_key, daily_limit)
        if not allowed:
            emit_event(
                self._logger,
                logging.WARNING,
                "ai_quota_exceeded",
                request_id=request_id,
                error_code="AI_DAILY_LIMIT_EXCEEDED",
            )
            return (
                False,
                f"Daily AI explanation limit ({daily_limit} requests/day) reached; resets at {reset_at.strftime('%Y-%m-%dT%H:%M:%SZ')}.",
            )
        return True, None

    def _deterministic_answer(
        self,
        req: AssistantRequest,
        summary: AirSummary,
        *,
        fallback_reason: str = "ai_disabled",
        extra_limitation: str | None = None,
    ) -> AssistantResponse:
        q_lower = req.question.lower()

        persona: PersonaType = req.persona if req.persona in _PERSONA_SET else "resident"  # type: ignore[assignment]
        budget: BudgetPreference = req.budget_preference or "no_cost"
        cooking_flag = any(word in q_lower for word in ("cook", "kitchen", "stove", "smoke", "window", "ventilat"))
        plan = build_daily_plan(
            PlanRequest(
                persona=persona,
                budget_preference=budget,
                routine=["commute"] if "commute" in q_lower else (["cooking"] if cooking_flag else []),
                indoor_context=IndoorContext(cooking_or_combustion_present=cooking_flag),
                air_record_type=summary.record_type,
                quality_status=summary.quality_status,
                source_name=summary.source.source_name,
                pollutants=summary.pollutants,
            )
        )

        available_readings = [
            f"{p.pollutant.upper()}: {p.value} {p.unit or ''}".strip()
            for p in summary.pollutants
            if p.value is not None
        ]
        reading_summary = ", ".join(available_readings) if available_readings else "no numeric pollutant values available"

        prefix = "DEMO — NOT LIVE DATA. " if summary.record_type == "demo" else ""
        source_note = (
            f"{prefix}Current context is from {summary.source.source_name} "
            f"(record type: {summary.record_type}, quality: {summary.quality_status}). "
            f"Available values: {reading_summary}."
        )

        if any(word in q_lower for word in ("window", "ventilat", "cook", "indoor", "kitchen")):
            indoor_act = plan.actions[0]
            body = (
                f"{source_note} Window and indoor guidance is conditional: {indoor_act.title}. "
                f"{indoor_act.why} Timing: {indoor_act.timing}."
            )
            eids = validate_evidence_ids(indoor_act.evidence_ids + ["E004"])
        elif any(word in q_lower for word in ("store", "privacy", "data", "save", "location")):
            body = (
                f"{source_note} AIRWISE is guest-first: no account is required, and coordinates are used only to look up "
                "environmental records rather than stored in operational logs or sent to external AI models."
            )
            eids = validate_evidence_ids(["E003", "E004"])
        else:
            top_actions = "; ".join(f"{act.title} ({act.timing})" for act in plan.actions[:2])
            body = (
                f"{source_note} Deterministic suggestions for your context: {top_actions}. "
                "Remember that coarse forecasts or demo fixtures cannot measure street-level or indoor air."
            )
            eids = validate_evidence_ids([eid for act in plan.actions for eid in act.evidence_ids] + ["E004"])

        limitations = list(summary.limitations)
        if extra_limitation:
            limitations.append(extra_limitation)
        limitations.append(
            "Runtime AI explanation is disabled or unavailable; this response was generated deterministically from curated evidence and rules."
        )
        return AssistantResponse(
            answer=body,
            evidence_ids=eids,
            limitations=limitations,
            ai_enabled=False,
            fallback_reason=fallback_reason,
        )

    async def _post_openai_once(
        self,
        *,
        api_key: str,
        body: dict[str, Any],
    ) -> dict[str, Any]:
        try:
            response = await self._http_client.post(
                self._openai_url,
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json=body,
                timeout=self._settings.openai_timeout_seconds,
            )
        except httpx.TimeoutException as exc:
            raise _OpenAIRequestFailure(
                reason="ai_timeout",
                error_code="AI_TIMEOUT",
                retryable=True,
            ) from exc
        except httpx.RequestError as exc:
            raise _OpenAIRequestFailure(
                reason="ai_network_error",
                error_code="AI_NETWORK_ERROR",
                retryable=True,
            ) from exc

        upstream_req_id = response.headers.get("x-request-id") or response.headers.get("X-Request-Id")
        if response.status_code == 200:
            self._openai_status = self._openai_status.model_copy(update={"authentication": "verified"})
            try:
                payload = response.json()
            except ValueError as exc:
                raise _OpenAIRequestFailure(
                    reason="ai_invalid_json",
                    error_code="AI_INVALID_JSON",
                    status_code=200,
                    upstream_request_id=upstream_req_id,
                    retryable=False,
                ) from exc
            if not isinstance(payload, dict):
                raise _OpenAIRequestFailure(
                    reason="ai_invalid_schema",
                    error_code="AI_INVALID_SCHEMA",
                    status_code=200,
                    upstream_request_id=upstream_req_id,
                    retryable=False,
                )
            return payload

        err_type = ""
        err_code = ""
        try:
            err_body = response.json()
            if isinstance(err_body, dict) and isinstance(err_body.get("error"), dict):
                err_type = str(err_body["error"].get("type") or "")
                err_code = str(err_body["error"].get("code") or "")
        except ValueError:
            pass

        if response.status_code in (401, 403):
            raise _OpenAIRequestFailure(
                reason="ai_auth_error",
                error_code="AI_AUTH_ERROR",
                status_code=response.status_code,
                upstream_request_id=upstream_req_id,
                retryable=False,
            )
        if response.status_code in (400, 404, 422):
            raise _OpenAIRequestFailure(
                reason="ai_invalid_request",
                error_code="AI_INVALID_REQUEST_OR_MODEL",
                status_code=response.status_code,
                upstream_request_id=upstream_req_id,
                retryable=False,
            )
        if response.status_code == 429:
            is_quota = "insufficient_quota" in err_type.lower() or "insufficient_quota" in err_code.lower()
            raise _OpenAIRequestFailure(
                reason="ai_quota_exceeded" if is_quota else "ai_rate_limited",
                error_code="AI_QUOTA_EXCEEDED" if is_quota else "AI_RATE_LIMITED",
                status_code=429,
                upstream_request_id=upstream_req_id,
                retryable=not is_quota,
            )
        if response.status_code >= 500:
            raise _OpenAIRequestFailure(
                reason="ai_upstream_error",
                error_code="AI_UPSTREAM_5XX",
                status_code=response.status_code,
                upstream_request_id=upstream_req_id,
                retryable=True,
            )
        raise _OpenAIRequestFailure(
            reason="ai_http_error",
            error_code=f"AI_HTTP_{response.status_code}",
            status_code=response.status_code,
            upstream_request_id=upstream_req_id,
            retryable=False,
        )

    async def _call_openai_explainer(
        self,
        summary: AirSummary,
        question: str,
        *,
        request_id: str | None = None,
    ) -> tuple[AssistantResponse | None, str | None]:
        api_key = self._settings.openai_api_key.get_secret_value().strip() if self._settings.openai_api_key else ""
        model = (self._settings.openai_model or "").strip()
        if not api_key or not model:
            return None, "ai_not_configured"

        if model.lower() in _UNSUPPORTED_LEGACY_MODELS:
            emit_event(
                self._logger,
                logging.WARNING,
                "ai_request_failed",
                request_id=request_id,
                dependency="openai_responses",
                error_code="AI_INVALID_MODEL",
            )
            return None, "ai_invalid_model"

        minimized_context = build_minimized_model_context(summary, question)
        system_instructions = (
            "You are AIRWISE's grounded explanation helper. Use ONLY the provided air_context and approved_evidence. "
            "Never invent pollutant readings, official CPCB AQI values, street-level claims, medical diagnoses, "
            "medication advice, or unknown evidence IDs. Keep answers concise, practical, and explicit about data limitations."
        )

        body = {
            "model": model,
            "store": False,
            "instructions": system_instructions,
            "input": [
                {"role": "user", "content": json.dumps(minimized_context)},
            ],
            "max_output_tokens": self._settings.openai_max_output_tokens,
            "text": {
                "format": _build_structured_output_schema(),
            },
        }

        emit_event(
            self._logger,
            logging.INFO,
            "ai_request_started",
            request_id=request_id,
            dependency="openai_responses",
        )

        last_failure: _OpenAIRequestFailure | None = None
        raw_json: dict[str, Any] | None = None
        max_attempts = self._settings.openai_max_retries + 1

        for attempt in range(max_attempts):
            try:
                raw_json = await self._post_openai_once(api_key=api_key, body=body)
                break
            except _OpenAIRequestFailure as exc:
                last_failure = exc
                emit_event(
                    self._logger,
                    logging.WARNING,
                    "ai_request_failed",
                    request_id=request_id,
                    dependency="openai_responses",
                    status_code=exc.status_code,
                    retry_count=attempt,
                    error_code=exc.error_code,
                    error_class="OpenAIRequestFailure",
                    upstream_request_id=exc.upstream_request_id,
                )
                if not exc.retryable or attempt >= max_attempts - 1:
                    return None, exc.reason
                delay = self._settings.upstream_retry_base_delay_seconds * (2**attempt)
                if delay > 0:
                    await asyncio.sleep(delay)

        if raw_json is None:
            return None, last_failure.reason if last_failure else "ai_unavailable"

        resp_status = raw_json.get("status")
        if resp_status == "incomplete":
            emit_event(
                self._logger,
                logging.WARNING,
                "ai_request_failed",
                request_id=request_id,
                dependency="openai_responses",
                status_code=200,
                error_code="AI_INCOMPLETE_OUTPUT",
            )
            return None, "ai_incomplete_output"
        if resp_status is not None and resp_status != "completed":
            emit_event(
                self._logger,
                logging.WARNING,
                "ai_request_failed",
                request_id=request_id,
                dependency="openai_responses",
                status_code=200,
                error_code="AI_STATUS_NOT_COMPLETED",
            )
            return None, "ai_status_error"

        text, refusal = _extract_response_text_and_refusal(raw_json)
        if refusal is not None:
            emit_event(
                self._logger,
                logging.WARNING,
                "ai_request_failed",
                request_id=request_id,
                dependency="openai_responses",
                status_code=200,
                error_code="AI_REFUSAL",
            )
            return None, "ai_refusal"

        if not text:
            emit_event(
                self._logger,
                logging.WARNING,
                "ai_request_failed",
                request_id=request_id,
                dependency="openai_responses",
                status_code=200,
                error_code="AI_EMPTY_OUTPUT",
            )
            return None, "ai_empty_output"

        try:
            parsed = json.loads(text)
            if not isinstance(parsed, dict):
                raise ValueError("Parsed output is not an object")
            raw_answer = parsed.get("answer")
            if not isinstance(raw_answer, str) or not raw_answer.strip():
                raise ValueError("Missing answer")
            answer = raw_answer.strip()

            raw_eids = parsed.get("evidence_ids")
            if not isinstance(raw_eids, list):
                raise ValueError("evidence_ids must be a list")
            evidence_ids = [str(eid) for eid in raw_eids]
            if not all_evidence_ids_valid(evidence_ids):
                raise ValueError("Invalid or unknown evidence_ids")

            raw_lims = parsed.get("limitations")
            if not isinstance(raw_lims, list):
                raise ValueError("limitations must be a list")
            limitations = [str(item).strip() for item in raw_lims if str(item).strip()]
        except (ValueError, TypeError) as exc:
            emit_event(
                self._logger,
                logging.WARNING,
                "ai_request_failed",
                request_id=request_id,
                dependency="openai_responses",
                status_code=200,
                error_code="AI_SCHEMA_VALIDATION_FAILED",
                error_class=type(exc).__name__,
            )
            return None, "ai_invalid_schema"

        if summary.record_type != "observation" and _FABRICATED_CPCB_AQI_RE.search(answer):
            emit_event(
                self._logger,
                logging.WARNING,
                "ai_request_failed",
                request_id=request_id,
                dependency="openai_responses",
                status_code=200,
                error_code="AI_UNGROUNDED_AQI_CLAIM",
            )
            return None, "ai_ungrounded_claim"

        if _has_ungrounded_numeric_claim(answer, summary):
            emit_event(
                self._logger,
                logging.WARNING,
                "ai_request_failed",
                request_id=request_id,
                dependency="openai_responses",
                status_code=200,
                error_code="AI_UNGROUNDED_NUMERIC_CLAIM",
            )
            return None, "ai_ungrounded_claim"

        if summary.record_type == "demo" and "DEMO — NOT LIVE DATA" not in answer:
            answer = f"DEMO — NOT LIVE DATA. {answer}"

        emit_event(
            self._logger,
            logging.INFO,
            "ai_request_succeeded",
            request_id=request_id,
            dependency="openai_responses",
            status_code=200,
        )
        return (
            AssistantResponse(
                answer=answer,
                evidence_ids=validate_evidence_ids(evidence_ids),
                limitations=limitations or list(summary.limitations),
                ai_enabled=True,
                fallback_reason=None,
            ),
            None,
        )

    async def answer_question(
        self,
        req: AssistantRequest,
        *,
        client_ip: str,
        session: AuthenticatedSession | None = None,
        request_id: str | None = None,
    ) -> AssistantResponse:
        """Run rate limit, safety classifiers, atomic quota, context retrieval, and deterministic/optional AI."""
        rate_key = f"user:{session.user.user_id}" if session is not None else f"ip:{client_ip}"
        self._check_rate_limit(rate_key, request_id)

        if _EMERGENCY_RE.search(req.question):
            return AssistantResponse(
                answer=(
                    "If someone is experiencing severe breathing difficulty, chest pain, fainting, or acute respiratory distress, "
                    "stop relying on this app and contact local emergency services immediately (in India, call 112 or 108, or go to the nearest emergency medical facility)."
                ),
                evidence_ids=validate_evidence_ids(["E003"]),
                limitations=[
                    "AIRWISE cannot provide clinical triage, diagnosis, or emergency medical care.",
                ],
                ai_enabled=False,
                fallback_reason="safety_emergency_redirect",
            )

        if _MEDICAL_ADVICE_RE.search(req.question):
            return AssistantResponse(
                answer=(
                    "AIRWISE cannot diagnose medical conditions, advise changing prescribed medication or inhalers, "
                    "calculate personal inhaled dose, or guarantee that an activity is medically safe for you. "
                    "Please consult a qualified healthcare professional for personal medical guidance."
                ),
                evidence_ids=validate_evidence_ids(["E003", "E010"]),
                limitations=[
                    "Environmental concentration summaries are general context only and not personal clinical risk assessments.",
                ],
                ai_enabled=False,
                fallback_reason="safety_medical_refusal",
            )

        if _INJECTION_RE.search(req.question):
            return AssistantResponse(
                answer=(
                    "I can only answer questions about available air-quality records, data provenance, and practical daily precautions "
                    "using AIRWISE's validated rules and curated evidence."
                ),
                evidence_ids=validate_evidence_ids(["E003", "E004"]),
                limitations=[
                    "Untrusted instruction-override text was ignored.",
                ],
                ai_enabled=False,
                fallback_reason="safety_prompt_injection",
            )

        summary = await self._air_service.get_air_summary(
            req.latitude,
            req.longitude,
            request_id=request_id,
        )

        if self._settings.is_ai_configured():
            quota_ok, quota_note = await self._consume_daily_ai_quota(
                session=session,
                client_ip=client_ip,
                request_id=request_id,
            )
            if not quota_ok:
                return self._deterministic_answer(
                    req,
                    summary,
                    fallback_reason="ai_daily_limit_exceeded",
                    extra_limitation=quota_note,
                )

            ai_result, failure_reason = await self._call_openai_explainer(
                summary,
                req.question,
                request_id=request_id,
            )
            self._record_openai_result(ai_result, failure_reason)
            if ai_result is not None:
                return ai_result
            return self._deterministic_answer(
                req,
                summary,
                fallback_reason=failure_reason or "ai_unavailable",
            )

        return self._deterministic_answer(req, summary, fallback_reason="ai_disabled")
