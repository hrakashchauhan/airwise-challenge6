"""Integration tests for authenticated /api/v1/me/* routes, JWT enforcement, RLS forwarding, and DB AI quota."""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx
import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


class _FakeAuthEnv:
    def __init__(self) -> None:
        self.private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self.public_key = self.private_key.public_key()
        self.issuer = "https://example.supabase.co/auth/v1"

        class _SigningKey:
            def __init__(self, key):
                self.key = key

        class _JWKClient:
            def __init__(self, key):
                self._key = key

            def get_signing_key_from_jwt(self, _token: str):
                return _SigningKey(self._key)

        self.jwk_client = _JWKClient(self.public_key)

    def make_token(
        self,
        *,
        sub: str = "11111111-1111-1111-1111-111111111111",
        aud: str = "authenticated",
        iss: str | None = None,
        role: str = "authenticated",
        exp_delta: timedelta = timedelta(minutes=15),
    ) -> str:
        now = datetime.now(timezone.utc)
        return jwt.encode(
            {
                "sub": sub,
                "aud": aud,
                "iss": iss or self.issuer,
                "role": role,
                "exp": now + exp_delta,
            },
            self.private_key,
            algorithm="RS256",
        )


def _settings(
    *,
    supabase_configured: bool = True,
    openai_enabled: bool = False,
    daily_limit: int = 50,
) -> Settings:
    if not supabase_configured:
        return Settings(app_env="test", airwise_data_mode="demo", airwise_enable_cams_forecast=False)
    return Settings(
        app_env="test",
        airwise_data_mode="demo",
        airwise_enable_cams_forecast=False,
        supabase_url="https://example.supabase.co",
        supabase_publishable_key="sb_publishable_test_key",
        supabase_jwt_issuer="https://example.supabase.co/auth/v1",
        supabase_jwks_url="https://example.supabase.co/auth/v1/.well-known/jwks.json",
        openai_chat_enabled=openai_enabled,
        openai_api_key="sk-test-key-123456" if openai_enabled else None,
        openai_model="gpt-4.1-mini" if openai_enabled else None,
        max_chat_requests_per_user_per_day=daily_limit,
        upstream_retry_base_delay_seconds=0.0,
    )


def test_me_routes_fail_closed_when_unconfigured_or_unauthenticated() -> None:
    app_unconf = create_app(_settings(supabase_configured=False))
    with TestClient(app_unconf) as client:
        r_unconf = client.get("/api/v1/me/profile", headers={"Authorization": "Bearer abc"})
    assert r_unconf.status_code == 503

    auth_env = _FakeAuthEnv()
    app = create_app(_settings(), jwk_client=auth_env.jwk_client)
    with TestClient(app) as client:
        # Missing token
        assert client.get("/api/v1/me/profile").status_code == 401
        # Invalid JWT
        assert client.get("/api/v1/me/profile", headers={"Authorization": "Bearer invalid.jwt.here"}).status_code == 401
        # Expired JWT
        exp_tok = auth_env.make_token(exp_delta=timedelta(minutes=-5))
        assert client.get("/api/v1/me/profile", headers={"Authorization": f"Bearer {exp_tok}"}).status_code == 401
        # Wrong issuer
        iss_tok = auth_env.make_token(iss="https://evil.example/auth/v1")
        assert client.get("/api/v1/me/profile", headers={"Authorization": f"Bearer {iss_tok}"}).status_code == 401
        # Wrong audience
        aud_tok = auth_env.make_token(aud="anon")
        assert client.get("/api/v1/me/profile", headers={"Authorization": f"Bearer {aud_tok}"}).status_code == 401
        elevated_tok = auth_env.make_token(role="service_role")
        assert client.get("/api/v1/me/profile", headers={"Authorization": f"Bearer {elevated_tok}"}).status_code == 401
        # Forged user_id rejected by extra=forbid
        valid_tok = auth_env.make_token()
        r_forge = client.put(
            "/api/v1/me/preferences",
            headers={"Authorization": f"Bearer {valid_tok}"},
            json={"user_id": "22222222-2222-2222-2222-222222222222", "persona": "resident", "budget_preference": "no_cost"},
        )
        assert r_forge.status_code == 422


def test_authenticated_crud_forwards_user_jwt_and_enforces_cross_user_isolation() -> None:
    auth_env = _FakeAuthEnv()
    uid_a = "11111111-1111-1111-1111-111111111111"
    uid_b = "22222222-2222-2222-2222-222222222222"
    tok_a = auth_env.make_token(sub=uid_a)
    tok_b = auth_env.make_token(sub=uid_b)

    check_id = str(uuid.uuid4())
    plan_id = str(uuid.uuid4())
    action_id = str(uuid.uuid4())
    seen_auth_headers: list[str] = []

    def postgrest_handler(request: httpx.Request) -> httpx.Response:
        seen_auth_headers.append(request.headers.get("Authorization", ""))
        assert request.headers.get("apikey") == "sb_publishable_test_key"
        path = request.url.path

        if path.endswith("/profiles"):
            if request.method == "POST":
                body = json.loads(request.content.decode("utf-8"))
                assert body["id"] == uid_a
                return httpx.Response(201, json=[{"id": uid_a, "display_name": body["display_name"], "locale": "en", "onboarding_completed": True}])
            if request.method == "PATCH":
                return httpx.Response(200, json=[{"id": uid_a, "display_name": "Akash", "locale": "en", "onboarding_completed": True}])
            return httpx.Response(200, json=[{"id": uid_a, "display_name": "Akash", "locale": "en", "onboarding_completed": True}])

        if path.endswith("/user_preferences"):
            if request.method == "POST":
                body = json.loads(request.content.decode("utf-8"))
                assert body["user_id"] == uid_a
            return httpx.Response(
                200,
                json=[
                    {
                        "user_id": uid_a,
                        "persona": "student_commuter",
                        "schedule_context": "student_commuter",
                        "budget_preference": "low_cost",
                        "routine": ["commute"],
                        "goals": ["safe_commute"],
                        "history_enabled": True,
                    }
                ],
            )

        if path.endswith("/air_check_history"):
            if request.method == "POST":
                body = json.loads(request.content.decode("utf-8"))
                assert body["user_id"] == uid_a
                return httpx.Response(
                    201,
                    json=[
                        {
                            "id": check_id,
                            "user_id": uid_a,
                            "saved_at": "2026-11-29T10:00:00Z",
                            "location_snapshot": body["location_snapshot"],
                            "data_snapshot": body["data_snapshot"],
                            "snapshot_schema_version": "1",
                        }
                    ],
                )
            if request.method == "DELETE":
                # Simulate User B attempting to delete User A's row -> RLS returns empty
                if request.headers.get("Authorization") == f"Bearer {tok_b}":
                    return httpx.Response(200, json=[])
                return httpx.Response(200, json=[{"id": check_id}])
            # GET single or list: simulate row owned by uid_a even if queried by uid_b to verify backend assert_resource_owner
            return httpx.Response(
                200,
                json=[
                    {
                        "id": check_id,
                        "user_id": uid_a,
                        "saved_at": "2026-11-29T10:00:00Z",
                        "location_snapshot": {"city": "Delhi", "state": "Delhi"},
                        "data_snapshot": {"record_type": "forecast", "source": {"provider": "open_meteo_cams"}, "pollutants": []},
                        "snapshot_schema_version": "1",
                    }
                ],
            )

        if path.endswith("/plan_history"):
            if request.method == "POST":
                return httpx.Response(
                    201,
                    json=[
                        {
                            "id": plan_id,
                            "user_id": uid_a,
                            "saved_at": "2026-11-29T10:05:00Z",
                            "location_snapshot": {"city": "Delhi", "state": "Delhi"},
                            "plan_snapshot": {"plan_id": "p1", "rule_version": "airwise-rules-1.0.0", "actions": []},
                            "snapshot_schema_version": "1",
                        }
                    ],
                )
            if request.method == "DELETE":
                return httpx.Response(200, json=[{"id": plan_id}])
            return httpx.Response(200, json=[])

        if path.endswith("/action_history"):
            if request.method in ("POST", "PATCH"):
                return httpx.Response(
                    200 if request.method == "PATCH" else 201,
                    json=[
                        {
                            "id": action_id,
                            "user_id": uid_a,
                            "action_id": "ACT_1",
                            "rule_id": "ACT_1",
                            "rule_version": "airwise-rules-1.0.0",
                            "title_snapshot": "Vent smoke",
                            "status": "completed",
                            "reason_code": None,
                            "status_updated_at": "2026-11-29T10:10:00Z",
                        }
                    ],
                )
            return httpx.Response(200, json=[])

        if path.endswith("/ai_usage_daily"):
            return httpx.Response(200, json=[{"request_count": 2}])

        return httpx.Response(404, json={"message": "Not found"})

    app = create_app(
        _settings(),
        http_transport=httpx.MockTransport(postgrest_handler),
        jwk_client=auth_env.jwk_client,
    )
    headers_a = {"Authorization": f"Bearer {tok_a}"}
    headers_b = {"Authorization": f"Bearer {tok_b}"}

    with TestClient(app) as client:
        assert client.post("/api/v1/me/profile", headers=headers_a, json={"display_name": "Akash", "onboarding_completed": True}).status_code == 201
        assert client.get("/api/v1/me/profile", headers=headers_a).status_code == 200
        assert client.patch("/api/v1/me/profile", headers=headers_a, json={"display_name": "Akash"}).status_code == 200

        prefs_res = client.put(
            "/api/v1/me/preferences",
            headers=headers_a,
            json={"persona": "student_commuter", "budget_preference": "low_cost", "routine": ["commute"], "goals": ["safe_commute"]},
        )
        assert prefs_res.status_code == 200
        assert prefs_res.json()["user_id"] == uid_a

        chk_res = client.post(
            "/api/v1/me/air-checks",
            headers=headers_a,
            json={
                "location": {"city": "Delhi", "state": "Delhi", "latitude_rounded": 28.6, "longitude_rounded": 77.2},
                "summary": {
                    "location": {"latitude": 28.6139, "longitude": 77.209, "display_name": "Delhi"},
                    "record_type": "forecast",
                    "source": {"provider": "open_meteo_cams", "source_name": "CAMS", "data_kind": "model_forecast"},
                    "retrieved_at": "2026-11-29T10:00:00Z",
                    "pollutants": [{"pollutant": "pm2_5", "value": 80.0, "unit": "μg/m³", "averaging_period": "1h"}],
                    "limitations": ["Coarse model"],
                },
            },
        )
        assert chk_res.status_code == 201
        assert client.get("/api/v1/me/air-checks", headers=headers_a).status_code == 200
        assert client.get(f"/api/v1/me/air-checks/{check_id}", headers=headers_a).status_code == 200

        # Cross-user defense: User B cannot read or delete User A's check
        assert client.get(f"/api/v1/me/air-checks/{check_id}", headers=headers_b).status_code == 403
        assert client.delete(f"/api/v1/me/air-checks/{check_id}", headers=headers_b).status_code == 404

        assert client.delete(f"/api/v1/me/air-checks/{check_id}", headers=headers_a).status_code == 200

        # Plans & Actions
        assert client.post(
            "/api/v1/me/plans",
            headers=headers_a,
            json={
                "location": {"city": "Delhi", "state": "Delhi"},
                "plan": {"plan_id": "p1", "rule_version": "airwise-rules-1.0.0", "record_type": "forecast", "actions": [], "limitations": []},
            },
        ).status_code == 201
        assert client.get("/api/v1/me/plans", headers=headers_a).status_code == 200
        assert client.delete(f"/api/v1/me/plans/{plan_id}", headers=headers_a).status_code == 200

        act_res = client.post(
            "/api/v1/me/actions",
            headers=headers_a,
            json={"action_id": "ACT_1", "rule_id": "ACT_1", "rule_version": "airwise-rules-1.0.0", "title_snapshot": "Vent smoke", "status": "saved"},
        )
        assert act_res.status_code == 201
        assert client.patch(f"/api/v1/me/actions/{action_id}", headers=headers_a, json={"status": "completed"}).status_code == 200

        usage_res = client.get("/api/v1/me/ai-usage", headers=headers_a)
        assert usage_res.status_code == 200
        assert usage_res.json()["used_today"] == 2
        assert usage_res.json()["remaining_today"] == 48

    assert all(h in (f"Bearer {tok_a}", f"Bearer {tok_b}") for h in seen_auth_headers)


def test_authenticated_assistant_uses_atomic_supabase_quota_rpc() -> None:
    auth_env = _FakeAuthEnv()
    tok = auth_env.make_token()
    rpc_calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal rpc_calls
        if request.url.path.endswith("/rpc/consume_ai_daily_quota"):
            rpc_calls += 1
            assert request.headers.get("Authorization") == f"Bearer {tok}"
            return httpx.Response(
                200,
                json={"allowed": rpc_calls == 1, "used_count": rpc_calls, "daily_limit": 1, "reset_at": "2026-11-30T00:00:00Z"},
            )
        if request.url.host == "api.openai.com":
            return httpx.Response(
                200,
                json={
                    "status": "completed",
                    "output_text": json.dumps(
                        {"answer": "AI explained context.", "evidence_ids": ["E003"], "limitations": ["Demo fixture."]}
                    ),
                },
            )
        return httpx.Response(404, json={})

    app = create_app(
        _settings(openai_enabled=True, daily_limit=1),
        http_transport=httpx.MockTransport(handler),
        jwk_client=auth_env.jwk_client,
    )
    with TestClient(app) as client:
        first = client.post(
            "/api/v1/assistant/message",
            headers={"Authorization": f"Bearer {tok}"},
            json={"question": "What is shown here?", "latitude": 28.6139, "longitude": 77.2090},
        )
        second = client.post(
            "/api/v1/assistant/message",
            headers={"Authorization": f"Bearer {tok}"},
            json={"question": "What is shown here again?", "latitude": 28.6139, "longitude": 77.2090},
        )

    assert first.status_code == 200 and first.json()["ai_enabled"] is True
    assert second.status_code == 200 and second.json()["ai_enabled"] is False
    assert second.json()["fallback_reason"] == "ai_daily_limit_exceeded"
    assert rpc_calls == 2
