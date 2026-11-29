"""Authenticated server-to-server webhook endpoints (Clerk Svix signature verified)."""
from __future__ import annotations

import json
import logging

from fastapi import APIRouter, Request

from app.errors import APIError
from app.logging_utils import emit_event
from app.schemas.api import ClerkWebhookResponse
from app.security.auth import verify_clerk_webhook_signature

router = APIRouter(prefix="/api/v1/webhooks", tags=["airwise-webhooks"])
logger = logging.getLogger("airwise.webhooks")


@router.post("/clerk", response_model=ClerkWebhookResponse, operation_id="handleClerkWebhook")
async def handle_clerk_webhook(request: Request) -> ClerkWebhookResponse:
    """Verify Clerk Svix HMAC signature, prevent replays, and sync identity lifecycle idempotently."""
    settings = request.app.state.settings
    signing_secret = settings.resolved_clerk_webhook_secret()
    if not signing_secret:
        raise APIError(503, "WEBHOOK_NOT_CONFIGURED", "Clerk webhook signing secret is not configured.")

    raw_body = await request.body()
    svix_id = request.headers.get("svix-id")
    svix_timestamp = request.headers.get("svix-timestamp")
    svix_signature = request.headers.get("svix-signature")

    verify_clerk_webhook_signature(
        raw_body,
        svix_id=svix_id,
        svix_timestamp=svix_timestamp,
        svix_signature=svix_signature,
        signing_secret=signing_secret,
    )

    try:
        payload = json.loads(raw_body.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise APIError(400, "INVALID_JSON", "Webhook body must contain valid JSON.") from exc

    if not isinstance(payload, dict):
        raise APIError(400, "INVALID_PAYLOAD", "Webhook body must be a JSON object.")

    event_type = str(payload.get("type") or "").strip() or "unknown"
    assert svix_id is not None

    store = request.app.state.supabase_store
    seen_events: set[str] = request.app.state.seen_webhook_events
    result = await store.process_clerk_webhook_event(
        event_id=svix_id.strip(),
        event_type=event_type,
        payload=payload,
        seen_events=seen_events,
    )
    emit_event(
        logger,
        logging.INFO,
        "request_completed",
        route_template="/api/v1/webhooks/clerk",
        dependency="clerk_webhook",
        status_code=200,
        source_status=result.action_taken,
    )
    return result
