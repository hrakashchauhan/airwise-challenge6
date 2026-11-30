"""Security tests: CORS, payload limits, log redaction, JWT verification, ownership, and RLS audit."""
from __future__ import annotations

import io
import json
import logging
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from fastapi.testclient import TestClient

from app.config import Settings
from app.errors import APIError
from app.logging_utils import StructuredJsonFormatter
from app.main import create_app
from app.security.auth import AuthUser, SupabaseJWTVerifier, assert_resource_owner


def test_cors_allows_configured_origin_and_blocks_unknown(demo_app) -> None:
    with TestClient(demo_app) as client:
        allowed = client.options(
            "/api/v1/health",
            headers={
                "Origin": "http://localhost:5173",
                "Access-Control-Request-Method": "GET",
            },
        )
        blocked = client.options(
            "/api/v1/health",
            headers={
                "Origin": "https://evil.example",
                "Access-Control-Request-Method": "GET",
            },
        )

    assert allowed.status_code == 200
    assert allowed.headers.get("Access-Control-Allow-Origin") == "http://localhost:5173"
    assert "Access-Control-Allow-Origin" not in blocked.headers


def test_oversized_request_body_rejected_with_413() -> None:
    app = create_app(
        Settings(
            app_env="test",
            airwise_data_mode="demo",
            airwise_enable_cams_forecast=False,
            max_request_body_bytes=1024,
        )
    )
    with TestClient(app) as client:
        resp = client.post(
            "/api/v1/plan",
            content=b"x" * 2048,
            headers={"Content-Type": "application/json"},
        )
    assert resp.status_code == 413
    assert resp.json()["error"]["code"] == "PAYLOAD_TOO_LARGE"


def test_structured_logs_and_errors_redact_canary_secrets_and_pii() -> None:
    app = create_app(
        Settings(
            app_env="test",
            airwise_data_mode="demo",
            airwise_enable_cams_forecast=False,
        )
    )
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(StructuredJsonFormatter(environment="test", release="1.0.0"))
    app.state.logger.handlers = [handler]

    canary_secret = "sk-canarysecret9876543210"
    canary_jwt = "eyJhbGciOiJSUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiJ1c2VyMSJ9.c2lnbmF0dXJlMTIz"
    canary_email = "canary.user@example.com"
    canary_lat = 28.613942
    canary_lon = 77.209018
    canary_question = f"My email is {canary_email} and token {canary_secret}"
    request_id = "308da68fff2a4298983791559315a74d"

    with TestClient(app) as client:
        r1 = client.get(
            "/api/v1/air/summary",
            params={"latitude": canary_lat, "longitude": canary_lon},
            headers={"Authorization": f"Bearer {canary_jwt}", "X-Request-ID": request_id},
        )
        r2 = client.post(
            "/api/v1/assistant/message",
            json={
                "question": canary_question,
                "latitude": canary_lat,
                "longitude": canary_lon,
            },
        )
        r3 = client.get("/api/v1/air/summary", params={"latitude": 999.12345, "longitude": canary_lon})

    assert r1.status_code == 200
    assert r2.status_code == 200
    assert r3.status_code == 422

    log_output = stream.getvalue()
    assert log_output.strip()
    assert request_id in log_output
    for line in log_output.strip().splitlines():
        parsed = json.loads(line)
        assert re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", parsed["timestamp"])
        assert "request_id" in parsed

    for canary in (canary_secret, canary_jwt, canary_email, "28.613942", "77.209018", "999.12345"):
        assert canary not in log_output
        assert canary not in r3.text


def test_supabase_jwt_verifier_fails_closed_and_enforces_ownership() -> None:
    # 1. Unconfigured Supabase fails closed
    unconfigured = SupabaseJWTVerifier(Settings(app_env="test"))
    with pytest.raises(APIError) as exc_unconf:
        unconfigured.verify_bearer_token("Bearer abc.def.ghi")
    assert exc_unconf.value.status_code == 503

    # 2. Signed RSA JWT verification with mock JWK client
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_key = private_key.public_key()

    class _MockSigningKey:
        key = public_key

    class _MockJWKClient:
        def get_signing_key_from_jwt(self, _token: str):
            return _MockSigningKey()

    issuer = "https://example.supabase.co/auth/v1"
    cfg = Settings(
        app_env="test",
        supabase_url="https://example.supabase.co",
        supabase_jwt_issuer=issuer,
        supabase_jwks_url=f"{issuer}/.well-known/jwks.json",
    )
    verifier = SupabaseJWTVerifier(cfg, jwk_client=_MockJWKClient())  # type: ignore[arg-type]

    now = datetime.now(timezone.utc)
    valid_token = jwt.encode(
        {
            "sub": "user-a-uuid",
            "aud": "authenticated",
            "iss": issuer,
            "role": "authenticated",
            "exp": now + timedelta(minutes=10),
        },
        private_key,
        algorithm="RS256",
    )
    expired_token = jwt.encode(
        {
            "sub": "user-a-uuid",
            "aud": "authenticated",
            "iss": issuer,
            "exp": now - timedelta(minutes=1),
        },
        private_key,
        algorithm="RS256",
    )
    wrong_iss_token = jwt.encode(
        {
            "sub": "user-a-uuid",
            "aud": "authenticated",
            "iss": "https://attacker.example/auth/v1",
            "exp": now + timedelta(minutes=10),
        },
        private_key,
        algorithm="RS256",
    )

    user_a = verifier.verify_bearer_token(f"Bearer {valid_token}")
    assert user_a == AuthUser(user_id="user-a-uuid", role="authenticated")

    # Missing / expired / malformed / wrong-issuer tokens fail with 401
    for bad_header in (None, "Basic xyz", "Bearer ", f"Bearer {expired_token}", f"Bearer {wrong_iss_token}"):
        with pytest.raises(APIError) as exc_auth:
            verifier.verify_bearer_token(bad_header)
        assert exc_auth.value.status_code == 401

    # Ownership check: User A allowed own resource, denied User B resource (403)
    assert_resource_owner(user_a, "user-a-uuid")
    with pytest.raises(APIError) as exc_own:
        assert_resource_owner(user_a, "user-b-uuid")
    assert exc_own.value.status_code == 403

    # 3. ES256 (ECDSA P-256) verification matching Supabase Auth JWKS algorithm
    ec_private = ec.generate_private_key(ec.SECP256R1())
    ec_public = ec_private.public_key()

    class _MockECSigningKey:
        key = ec_public

    class _MockECJWKClient:
        def get_signing_key_from_jwt(self, _token: str):
            return _MockECSigningKey()

    ec_verifier = SupabaseJWTVerifier(cfg, jwk_client=_MockECJWKClient())  # type: ignore[arg-type]
    es256_token = jwt.encode(
        {
            "sub": "user-es256-uuid",
            "aud": "authenticated",
            "iss": issuer,
            "role": "authenticated",
            "exp": now + timedelta(minutes=10),
        },
        ec_private,
        algorithm="ES256",
    )
    user_ec = ec_verifier.verify_bearer_token(f"Bearer {es256_token}")
    assert user_ec == AuthUser(user_id="user-es256-uuid", role="authenticated")


def test_rls_schema_static_security_invariants() -> None:
    schema_path = Path(__file__).resolve().parents[2] / "schemas" / "001_identity_history_schema.sql"
    sql = schema_path.read_text(encoding="utf-8")

    user_tables = (
        "profiles",
        "user_preferences",
        "saved_locations",
        "consent_records",
        "air_check_history",
        "plan_history",
        "action_history",
        "user_feedback",
        "chat_conversations",
        "chat_messages",
    )
    internal_tables = ("security_audit_events", "source_ingestion_events", "app_admins")

    for tbl in user_tables + internal_tables:
        assert f"alter table public.{tbl} enable row level security;" in sql

    assert "auth.uid()" in sql
    assert "from anon, authenticated;" in sql
    for internal in internal_tables:
        assert f"grant select, insert on public.{internal} to authenticated" not in sql
        assert f"public.{internal}" in sql
        assert f"to anon" not in sql.split(f"public.{internal}")[-1].splitlines()[0]
    assert "to service_role;" in sql


def test_production_migration_static_security_invariants() -> None:
    mig_path = (
        Path(__file__).resolve().parents[2]
        / "supabase"
        / "migrations"
        / "20261129000001_identity_history_schema.sql"
    )
    sql = mig_path.read_text(encoding="utf-8")

    expected_tables = (
        "profiles",
        "user_preferences",
        "air_check_history",
        "plan_history",
        "action_history",
        "ai_usage_daily",
    )
    for tbl in expected_tables:
        assert f"alter table public.{tbl} enable row level security;" in sql

    assert "auth.uid()" in sql
    assert "from anon, authenticated;" in sql
    assert "revoke all on function public.consume_ai_daily_quota(integer) from public, anon;" in sql
    assert "grant execute on function public.consume_ai_daily_quota(integer) to authenticated" in sql


def test_proxy_header_client_ip_extraction_blocks_spoofing() -> None:
    from starlette.requests import Request

    from app.middleware import extract_client_ip

    def _make_request(peer_ip: str, xff: str | None) -> Request:
        headers = []
        if xff is not None:
            headers.append((b"x-forwarded-for", xff.encode("latin1")))
        scope = {
            "type": "http",
            "method": "GET",
            "path": "/api/v1/assistant/message",
            "headers": headers,
            "client": (peer_ip, 12345),
        }
        return Request(scope)

    # 1. Proxy trust disabled -> always ignore X-Forwarded-For
    req1 = _make_request("10.0.0.5", "203.0.113.9")
    assert (
        extract_client_ip(req1, trust_proxy_headers=False, trusted_proxy_cidrs="10.0.0.0/8")
        == "10.0.0.5"
    )

    # 2. Untrusted direct peer -> ignore spoofed X-Forwarded-For
    req2 = _make_request("198.51.100.77", "203.0.113.9")
    assert (
        extract_client_ip(req2, trust_proxy_headers=True, trusted_proxy_cidrs="10.0.0.0/8")
        == "198.51.100.77"
    )

    # 3. Trusted Render proxy -> walk right-to-left so client-prepended spoofed IP is ignored
    req3 = _make_request("10.0.0.5", "1.1.1.1, 203.0.113.42, 10.0.0.2")
    assert (
        extract_client_ip(req3, trust_proxy_headers=True, trusted_proxy_cidrs="10.0.0.0/8")
        == "203.0.113.42"
    )

