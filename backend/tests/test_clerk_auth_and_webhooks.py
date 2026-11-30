"""Tests for Clerk RS256 JWKS verification, TEXT sub RLS, Svix webhooks, Saved Places, and v7 SQL hygiene."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from app.main import create_app
from app.security.auth import AuthUser, SupabaseJWTVerifier
from tests.conftest import make_test_settings


def _sign_svix(secret_b64_key: str, svix_id: str, ts: int, raw_body: bytes) -> str:
    raw_secret = base64.b64decode(secret_b64_key)
    signed = f"{svix_id}.{ts}.".encode("utf-8") + raw_body
    digest = base64.b64encode(hmac.new(raw_secret, signed, hashlib.sha256).digest()).decode("utf-8")
    return f"v1,{digest}"


def test_clerk_rs256_jwt_with_text_subject_and_azp_allowlist() -> None:
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_key = private_key.public_key()

    class _Key:
        key = public_key

    class _MockJwk:
        def get_signing_key_from_jwt(self, _tok: str):
            return _Key()

    issuer = "https://clerk.airwise.test"
    settings = make_test_settings(
        app_env="production",
        clerk_issuer_url=issuer,
        clerk_jwks_url=f"{issuer}/.well-known/jwks.json",
        clerk_authorized_parties="https://airwise.app",
    )
    verifier = SupabaseJWTVerifier(settings, jwk_client=_MockJwk())  # type: ignore[arg-type]

    now = datetime.now(timezone.utc)
    good_tok = jwt.encode(
        {
            "sub": "user_2nK9xClerkTextId",
            "iss": issuer,
            "role": "authenticated",
            "azp": "https://airwise.app",
            "exp": now + timedelta(minutes=10),
            "nbf": now - timedelta(seconds=5),
        },
        private_key,
        algorithm="RS256",
    )
    bad_azp_tok = jwt.encode(
        {
            "sub": "user_2nK9xClerkTextId",
            "iss": issuer,
            "role": "authenticated",
            "azp": "https://evil.example",
            "exp": now + timedelta(minutes=10),
        },
        private_key,
        algorithm="RS256",
    )

    session = verifier.verify_bearer_session(f"Bearer {good_tok}")
    assert session.user == AuthUser(user_id="user_2nK9xClerkTextId")
    assert session.user.auth_provider == "clerk"

    from app.errors import APIError

    with pytest.raises(APIError) as exc_azp:
        verifier.verify_bearer_session(f"Bearer {bad_azp_tok}")
    assert exc_azp.value.status_code == 401

    elevated_tok = jwt.encode(
        {
            "sub": "user_2nK9xClerkTextId",
            "iss": issuer,
            "role": "service_role",
            "azp": "https://airwise.app",
            "exp": now + timedelta(minutes=10),
        },
        private_key,
        algorithm="RS256",
    )
    missing_role_tok = jwt.encode(
        {
            "sub": "user_2nK9xClerkTextId",
            "iss": issuer,
            "azp": "https://airwise.app",
            "exp": now + timedelta(minutes=10),
        },
        private_key,
        algorithm="RS256",
    )
    for unsafe_token in (elevated_tok, missing_role_tok):
        with pytest.raises(APIError) as exc_role:
            verifier.verify_bearer_session(f"Bearer {unsafe_token}")
        assert exc_role.value.status_code == 401


def test_clerk_webhook_svix_verification_replay_and_idempotency() -> None:
    secret_bytes = b"0123456789abcdef0123456789abcdef"
    secret_b64 = base64.b64encode(secret_bytes).decode("utf-8")
    settings = make_test_settings(
        app_env="production",
        clerk_webhook_signing_secret=f"whsec_{secret_b64}",
    )
    app = create_app(settings)

    payload_bytes = json.dumps(
        {
            "type": "user.created",
            "data": {"id": "user_2abcWebhookTest", "first_name": "Riya"},
        }
    ).encode("utf-8")
    now_ts = int(time.time())
    sig = _sign_svix(secret_b64, "msg_001", now_ts, payload_bytes)

    with TestClient(app) as client:
        # 1) Wrong signature rejected
        bad_sig = client.post(
            "/api/v1/webhooks/clerk",
            content=payload_bytes,
            headers={"svix-id": "msg_001", "svix-timestamp": str(now_ts), "svix-signature": "v1,deadbeef"},
        )
        assert bad_sig.status_code == 401

        # 2) Replay timestamp >5 minutes old rejected
        old_ts = now_ts - 600
        old_sig = _sign_svix(secret_b64, "msg_old", old_ts, payload_bytes)
        replay = client.post(
            "/api/v1/webhooks/clerk",
            content=payload_bytes,
            headers={"svix-id": "msg_old", "svix-timestamp": str(old_ts), "svix-signature": old_sig},
        )
        assert replay.status_code == 401

        # 3) Valid delivery accepted
        ok = client.post(
            "/api/v1/webhooks/clerk",
            content=payload_bytes,
            headers={"svix-id": "msg_001", "svix-timestamp": str(now_ts), "svix-signature": sig},
        )
        assert ok.status_code == 200
        assert ok.json()["duplicate"] is False

        # 4) Duplicate delivery with identical svix-id handled idempotently
        dup = client.post(
            "/api/v1/webhooks/clerk",
            content=payload_bytes,
            headers={"svix-id": "msg_001", "svix-timestamp": str(now_ts), "svix-signature": sig},
        )
        assert dup.status_code == 200
        assert dup.json()["duplicate"] is True


def test_saved_places_and_account_delete_with_clerk_text_sub() -> None:
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_key = private_key.public_key()

    class _Key:
        key = public_key

    class _MockJwk:
        def get_signing_key_from_jwt(self, _tok: str):
            return _Key()

    issuer = "https://clerk.airwise.test"
    settings = make_test_settings(
        app_env="production",
        clerk_issuer_url=issuer,
        clerk_jwks_url=f"{issuer}/.well-known/jwks.json",
        supabase_url="https://example.supabase.co",
        supabase_publishable_key="sb_publishable_test",
        supabase_service_role_key="test-supabase-admin-key",
        clerk_secret_key="test-clerk-admin-key",
    )

    saved_db: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if request.url.host == "api.clerk.com" and request.method == "DELETE":
            assert path == "/v1/users/user_2clerkTenantA"
            return httpx.Response(204)
        if path == "/rest/v1/app_profiles" and request.method == "POST":
            data = json.loads(request.content)
            assert data["user_id"] == "user_2clerkTenantA"
            assert "id" not in data
            return httpx.Response(201, json=[data])
        if path == "/rest/v1/clerk_air_check_history" and request.method == "GET":
            assert request.url.params["user_id"] == "eq.user_2clerkTenantA"
            return httpx.Response(200, json=[])
        if path.endswith("/rest/v1/saved_places"):
            if request.method == "GET":
                return httpx.Response(200, json=saved_db)
            if request.method == "POST":
                body = json.loads(request.content.decode("utf-8"))
                row = {
                    "id": "11111111-1111-4111-8111-111111111111",
                    **body,
                    "created_at": "2026-11-29T20:00:00Z",
                }
                saved_db.append(row)
                return httpx.Response(201, json=[row])
            if request.method == "DELETE":
                return httpx.Response(200, json=list(saved_db))
        if "/rest/v1/" in path and request.method == "DELETE":
            return httpx.Response(200, json=[])
        return httpx.Response(404)

    token = jwt.encode(
        {
            "sub": "user_2clerkTenantA",
            "iss": issuer,
            "role": "authenticated",
            "exp": datetime.now(timezone.utc) + timedelta(minutes=10),
        },
        private_key,
        algorithm="RS256",
    )
    app = create_app(settings, http_transport=httpx.MockTransport(handler), jwk_client=_MockJwk())  # type: ignore[arg-type]

    with TestClient(app) as client:
        auth_headers = {"Authorization": f"Bearer {token}"}
        profile = client.post("/api/v1/me/profile", headers=auth_headers, json={"display_name": "Test"})
        assert profile.status_code == 201
        assert profile.json()["user_id"] == "user_2clerkTenantA"
        history = client.get("/api/v1/me/air-checks", headers=auth_headers)
        assert history.status_code == 200
        created = client.post(
            "/api/v1/me/saved-places",
            headers=auth_headers,
            json={"label": "Home Kochi", "latitude": 9.9312, "longitude": 76.2673, "country_code": "IN"},
        )
        assert created.status_code == 201
        assert created.json()["user_id"] == "user_2clerkTenantA"

        listed = client.get("/api/v1/me/saved-places", headers=auth_headers)
        assert listed.status_code == 200
        assert listed.json()["total"] == 1

        deleted = client.delete("/api/v1/me/saved-places/11111111-1111-4111-8111-111111111111", headers=auth_headers)
        assert deleted.status_code == 200
        assert deleted.json()["deleted"] is True

        acct_del = client.delete("/api/v1/me", headers=auth_headers)
        assert acct_del.status_code == 200
        assert acct_del.json()["deleted"] is True
        assert "saved_places" in acct_del.json()["deleted_tables"]
        assert "clerk_air_check_history" in acct_del.json()["deleted_tables"]
        assert acct_del.json()["clerk_deleted"] is True


def test_staged_v7_sql_migration_uses_postgis_text_sub_rls_and_has_rollback() -> None:
    mig_dir = Path(__file__).resolve().parents[2] / "supabase" / "migrations"
    up_sql = (mig_dir / "20261130000001_v7_clerk_postgis_multi_source.sql").read_text(encoding="utf-8")
    rb_sql = (mig_dir.parent / "rollbacks" / "20261130000001_v7_clerk_postgis_multi_source.rollback.sql").read_text(encoding="utf-8")

    assert "CREATE EXTENSION IF NOT EXISTS postgis" in up_sql
    assert "user_id TEXT" in up_sql
    assert "(select auth.jwt() ->> 'sub')" in up_sql
    assert "USING GIST (location)" in up_sql
    assert "SET search_path = ''" in up_sql
    assert "DROP TABLE IF EXISTS public.saved_places" in rb_sql
    assert "DROP TABLE IF EXISTS public.air_quality_stations" in rb_sql
