"""Live two-user RLS isolation verification script for Supabase Postgres and FastAPI /api/v1/me/*.

Run only after applying supabase/migrations/20261129000001_identity_history_schema.sql
and setting environment variables:
  SUPABASE_URL, SUPABASE_PUBLISHABLE_KEY,
  TEST_USER_A_EMAIL, TEST_USER_A_PASSWORD,
  TEST_USER_B_EMAIL, TEST_USER_B_PASSWORD
Optional:
  AIRWISE_API_BASE_URL (e.g. https://airwise-api-ixcr.onrender.com) to also verify FastAPI /api/v1/me/* isolation.
"""
from __future__ import annotations

import os
import sys

import httpx


def _require_env(name: str) -> str:
    val = os.getenv(name, "").strip()
    if not val:
        print(f"MISSING ENV VAR: {name}")
        sys.exit(2)
    return val


def _sign_in(client: httpx.Client, base_url: str, pub_key: str, email: str, password: str) -> tuple[str, str]:
    resp = client.post(
        f"{base_url}/auth/v1/token?grant_type=password",
        headers={"apikey": pub_key, "Content-Type": "application/json"},
        json={"email": email, "password": password},
    )
    if resp.status_code != 200:
        raise RuntimeError(f"Sign-in failed with status {resp.status_code}")
    data = resp.json()
    return data["access_token"], data["user"]["id"]


def main() -> int:
    base_url = _require_env("SUPABASE_URL").rstrip("/")
    pub_key = _require_env("SUPABASE_PUBLISHABLE_KEY")
    a_email = _require_env("TEST_USER_A_EMAIL")
    a_pass = _require_env("TEST_USER_A_PASSWORD")
    b_email = _require_env("TEST_USER_B_EMAIL")
    b_pass = _require_env("TEST_USER_B_PASSWORD")
    api_base = os.getenv("AIRWISE_API_BASE_URL", "").strip().rstrip("/")

    with httpx.Client(timeout=20.0) as client:
        # 1. Anonymous access to private tables must fail
        for table in ("profiles", "user_preferences", "air_check_history", "plan_history", "action_history", "ai_usage_daily"):
            anon_res = client.get(
                f"{base_url}/rest/v1/{table}",
                headers={"apikey": pub_key},
            )
            assert anon_res.status_code in (401, 403), f"Expected anon block on {table}, got {anon_res.status_code}"

        token_a, uid_a = _sign_in(client, base_url, pub_key, a_email, a_pass)
        token_b, uid_b = _sign_in(client, base_url, pub_key, b_email, b_pass)
        assert uid_a != uid_b

        headers_a = {"apikey": pub_key, "Authorization": f"Bearer {token_a}", "Prefer": "return=representation"}
        headers_b = {"apikey": pub_key, "Authorization": f"Bearer {token_b}", "Prefer": "return=representation"}

        # 2. User A inserts own air_check_history row
        ins_a = client.post(
            f"{base_url}/rest/v1/air_check_history",
            headers=headers_a,
            json={
                "user_id": uid_a,
                "location_snapshot": {"city": "Delhi", "state": "Delhi"},
                "data_snapshot": {"record_type": "demo", "rls_probe": True},
                "snapshot_schema_version": "1",
            },
        )
        assert ins_a.status_code in (200, 201), f"User A insert failed: {ins_a.status_code}"
        row_id = ins_a.json()[0]["id"]

        # 3. User B tries to read, delete, and forge insert for User A's row
        read_b = client.get(f"{base_url}/rest/v1/air_check_history?id=eq.{row_id}", headers=headers_b)
        assert read_b.status_code == 200 and read_b.json() == [], "RLS leak: User B read User A row!"

        del_b = client.delete(f"{base_url}/rest/v1/air_check_history?id=eq.{row_id}", headers=headers_b)
        assert del_b.status_code in (200, 204, 403) and (del_b.text in ("", "[]")), "RLS leak: User B deleted User A row!"

        forge_b = client.post(
            f"{base_url}/rest/v1/air_check_history",
            headers=headers_b,
            json={
                "user_id": uid_a,
                "location_snapshot": {"city": "Forged"},
                "data_snapshot": {"forged": True},
                "snapshot_schema_version": "1",
            },
        )
        assert forge_b.status_code in (401, 403), f"RLS leak: User B forged User A row ({forge_b.status_code})"

        # 4. User A reads and deletes own row cleanly
        read_a = client.get(f"{base_url}/rest/v1/air_check_history?id=eq.{row_id}", headers=headers_a)
        assert read_a.status_code == 200 and len(read_a.json()) == 1
        del_a = client.delete(f"{base_url}/rest/v1/air_check_history?id=eq.{row_id}", headers=headers_a)
        assert del_a.status_code in (200, 204)

        # 5. Direct write to ai_usage_daily from authenticated must be denied; RPC allowed
        direct_quota_write = client.post(
            f"{base_url}/rest/v1/ai_usage_daily",
            headers=headers_a,
            json={"user_id": uid_a, "request_count": 0},
        )
        assert direct_quota_write.status_code in (401, 403), "ai_usage_daily direct write should be blocked!"

        # 6. Optional FastAPI /api/v1/me/* verification
        if api_base:
            assert client.get(f"{api_base}/api/v1/me/profile").status_code == 401
            api_save = client.post(
                f"{api_base}/api/v1/me/air-checks",
                headers={"Authorization": f"Bearer {token_a}"},
                json={
                    "location": {"city": "Delhi", "state": "Delhi", "latitude_rounded": 28.6, "longitude_rounded": 77.2},
                    "summary": {
                        "location": {"latitude": 28.6139, "longitude": 77.209, "display_name": "Delhi"},
                        "record_type": "demo",
                        "source": {"provider": "demo_fixture", "source_name": "DEMO — NOT LIVE DATA", "data_kind": "demo_fixture"},
                        "retrieved_at": "2026-11-29T12:00:00Z",
                        "pollutants": [],
                        "quality_status": "demo",
                        "limitations": ["DEMO — NOT LIVE DATA"],
                    },
                },
            )
            assert api_save.status_code == 201, f"FastAPI save failed: {api_save.status_code}"
            saved_id = api_save.json()["id"]
            assert client.get(f"{api_base}/api/v1/me/air-checks/{saved_id}", headers={"Authorization": f"Bearer {token_b}"}).status_code in (403, 404)
            assert client.delete(f"{api_base}/api/v1/me/air-checks/{saved_id}", headers={"Authorization": f"Bearer {token_a}"}).status_code == 200

    print("PASS: Live Supabase two-user RLS isolation verified.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
