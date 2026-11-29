"""Grounded question assistant with strict safety guardrails, rate limit, and optional OpenAI proxy."""
from __future__ import annotations

import hashlib
import json
import logging
import re
import time
from collections import deque
from typing import Any

import httpx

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
)
from app.services.air_service import AirService
from app.services.recommendation_engine import build_daily_plan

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

_PERSONA_SET: frozenset[str] = frozenset(
    {"resident", "student_commuter", "outdoor_worker", "caregiver", "household_cook", "older_adult"}
)


class SlidingWindowRateLimiter:
    """Bounded per-client sliding-window rate limiter keyed by salted IP hash."""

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
            # Evict oldest idle entry to keep memory bounded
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


def build_minimized_model_context(summary: AirSummary, question: str) -> dict[str, Any]:
    """Strip ALL coordinates, display names, persona, and PII before constructing an LLM payload."""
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


def _extract_response_text(payload: dict[str, Any]) -> str | None:
    output_text = payload.get("output_text")
    if isinstance(output_text, str) and output_text.strip():
        return output_text.strip()
    output_items = payload.get("output")
    if isinstance(output_items, list):
        for item in output_items:
            if not isinstance(item, dict):
                continue
            for content in item.get("content", []):
                if isinstance(content, dict) and isinstance(content.get("text"), str):
                    return content["text"].strip()
    return None


class AssistantService:
    """Provides grounded air-quality explanations with deterministic rules and safety gates."""

    def __init__(
        self,
        *,
        settings: Settings,
        air_service: AirService,
        http_client: httpx.AsyncClient,
        logger: logging.Logger,
        openai_url: str = OPENAI_RESPONSES_URL,
    ) -> None:
        self._settings = settings
        self._air_service = air_service
        self._http_client = http_client
        self._logger = logger
        self._openai_url = openai_url
        self._limiter = SlidingWindowRateLimiter(max_requests=settings.max_chat_requests_per_minute)

    def _check_rate_limit(self, client_ip: str, request_id: str | None) -> None:
        allowed, retry_after = self._limiter.check_and_record(client_ip)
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

    def _deterministic_answer(self, req: AssistantRequest, summary: AirSummary) -> AssistantResponse:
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
        limitations.append("Runtime AI explanation is disabled or unavailable; this response was generated deterministically from curated evidence and rules.")
        return AssistantResponse(
            answer=body,
            evidence_ids=eids,
            limitations=limitations,
            ai_enabled=False,
        )

    async def _call_openai_explainer(
        self,
        summary: AirSummary,
        question: str,
        *,
        request_id: str | None = None,
    ) -> AssistantResponse | None:
        api_key = self._settings.openai_api_key.get_secret_value().strip() if self._settings.openai_api_key else ""
        model = (self._settings.openai_model or "").strip()
        if not api_key or not model:
            return None

        minimized_context = build_minimized_model_context(summary, question)
        system_instructions = (
            "You are AIRWISE's grounded explanation helper. Use ONLY the provided air_context and approved_evidence. "
            "Never invent pollutant readings, CPCB AQI, street-level claims, medical diagnoses, medication advice, or unknown evidence IDs. "
            "Respond strictly as JSON with keys: answer (string), evidence_ids (array of known evidence_id strings), limitations (array of strings)."
        )

        body = {
            "model": model,
            "input": [
                {"role": "system", "content": system_instructions},
                {"role": "user", "content": json.dumps(minimized_context)},
            ],
            "max_output_tokens": 350,
        }

        emit_event(
            self._logger,
            logging.INFO,
            "ai_request_started",
            request_id=request_id,
            dependency="openai_responses",
        )

        try:
            response = await self._http_client.post(
                self._openai_url,
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json=body,
                timeout=self._settings.upstream_timeout_seconds,
            )
            if response.status_code != 200:
                raise RuntimeError(f"AI HTTP {response.status_code}")

            raw_json = response.json()
            text = _extract_response_text(raw_json)
            if not text:
                raise ValueError("Empty AI output text")
            parsed = json.loads(text)
            answer = str(parsed["answer"]).strip()
            evidence_ids = [str(eid) for eid in parsed.get("evidence_ids", [])]
            limitations = [str(item) for item in parsed.get("limitations", [])]

            if not answer or not all_evidence_ids_valid(evidence_ids):
                raise ValueError("AI output failed schema or known-evidence validation")

            emit_event(
                self._logger,
                logging.INFO,
                "ai_request_succeeded",
                request_id=request_id,
                dependency="openai_responses",
            )
            return AssistantResponse(
                answer=answer,
                evidence_ids=evidence_ids,
                limitations=limitations or list(summary.limitations),
                ai_enabled=True,
            )
        except Exception as exc:
            emit_event(
                self._logger,
                logging.WARNING,
                "ai_request_failed",
                request_id=request_id,
                dependency="openai_responses",
                error_code="AI_FALLBACK",
                error_class=type(exc).__name__,
            )
            return None

    async def answer_question(
        self,
        req: AssistantRequest,
        *,
        client_ip: str,
        request_id: str | None = None,
    ) -> AssistantResponse:
        """Run rate limit, safety classifiers, context retrieval, and deterministic/optional AI explanation."""
        self._check_rate_limit(client_ip, request_id)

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
            )

        summary = await self._air_service.get_air_summary(
            req.latitude,
            req.longitude,
            request_id=request_id,
        )

        if self._settings.is_ai_configured():
            ai_result = await self._call_openai_explainer(summary, req.question, request_id=request_id)
            if ai_result is not None:
                return ai_result

        return self._deterministic_answer(req, summary)
