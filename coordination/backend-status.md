# AIRWISE Backend Status & Integration Handoff

**Updated:** 2026-11-29T13:34:00Z
**Owner:** Antigravity Backend Engineer (`backend/**`, `coordination/backend-status.md`)

## 1. Implemented Endpoints (`contracts/openapi.yaml` v1.0.0 — Exact Parity)
1. `GET /api/v1/health` — Returns `{"status": "ok", "api_version": "1.0.0"}` without secrets or internal topology.
2. `GET /api/v1/air/summary?latitude=...&longitude=...` — Validates coordinates (`-90..90`, `-180..180`), retrieves live Open-Meteo CAMS Global forecast (`record_type="forecast"`, `data_kind="model_forecast"`, `grid_resolution_km=45.0`) when reachable, falls back to stale cache (`quality_status="stale"`) or clearly labelled demo fixture (`record_type="demo"`, `quality_status="demo"`, `DEMO — NOT LIVE DATA`).
3. `GET /api/v1/air/forecast?latitude=...&longitude=...&hours=...` — Validates `hours` (`3..72`, default `24`), returns source-aware forecast points with UTC ISO-8601 timestamps and verbatim provider units (`μg/m³`).
4. `POST /api/v1/plan` — Deterministic rule engine (`airwise-rules-1.0.0`) generating 3 feasible actions tailored to persona (`resident`, `student_commuter`, `outdoor_worker`, `caregiver`, `household_cook`, `older_adult`), `budget_preference` (`no_cost`, `low_cost`, `flexible`), `routine`, and conditional `indoor_context` (never blanket window advice; never medical diagnosis/dose/cleanest-route claims), with verified `evidence_ids`.
5. `POST /api/v1/assistant/message` — Rate-limited, safety-gated grounded assistant. Runs deterministic medical-emergency redirect, diagnosis/medication/dose refusal, and prompt-injection filter first; returns deterministic evidence-grounded explanation when runtime AI is disabled (`ai_enabled=false`), or proxies strictly location-stripped, PII-stripped context to OpenAI Responses API when configured (`OPENAI_CHAT_ENABLED=true` + `OPENAI_API_KEY` + `OPENAI_MODEL`), validating all returned citations against `EVIDENCE_REGISTRY`.
6. `GET /api/v1/source-status` — Returns sanitized status for `open_meteo_cams`, `cpcb_ogd`, `openaq_v3`, `imd_weather`, and `demo_fixture` with no secrets, URLs, or variable names.

## 2. Data Sources Genuinely Connected vs. Disabled
- **Connected & Verified:** `open_meteo_cams` (`https://air-quality-api.open-meteo.com/v1/air-quality`) — verified live HTTP 200 schema, units (`μg/m³`), and UTC hourly series. Explicitly labelled as coarse CAMS Global modelled forecast (`~0.4°` / `~45 km` grid, `3-hourly` base runs), NEVER as a CPCB station observation or official Indian CPCB AQI.
- **Disabled (documented honestly, no fake live data):**
  - `cpcb_ogd` — disabled until OGD India API key, resource ID, schema, and terms are verified.
  - `openaq_v3` — disabled until `OPENAQ_API_KEY` and Indian coverage are verified.
  - `imd_weather` — disabled until IMD registration and schema are verified (weather context only).

## 3. Demo-Only Features
- `demo_fixture` (`backend/app/data/demo_fixtures.py`) provides deterministic fictional sample records for all 13 Indian city presets + generic coordinate fallback whenever `AIRWISE_DATA_MODE=demo`, `AIRWISE_ENABLE_CAMS_FORECAST=false`, or an upstream source fails without a stale cache hit.
- Every demo payload carries `record_type="demo"`, `quality_status="demo"`, `source.data_kind="demo_fixture"`, and explicit `DEMO — NOT LIVE DATA` notices in `source.source_name` and `limitations`.

## 4. Authentication & Database / Migration Status
- **Runtime Auth Status:** Guest-first public API (`contracts/openapi.yaml` defines no `/me/*` routes). `backend/app/security/auth.py` implements `SupabaseJWTVerifier` (JWKS + issuer verification via `PyJWT`) and `assert_resource_owner` (HTTP 403 cross-user guard), failing closed (`503`) while Supabase credentials remain unconfigured. No fake login exists.
- **Database / Migration Status:** No database runtime or migration executed (`supabase/**` not modified; `schemas/001_identity_history_schema.sql` remains untouched and statically audited in tests for RLS, `auth.uid()` binding, and service-role-only internal log tables).

## 5. Environment Variables Required (Names Only)
- Optional runtime tuning: `APP_ENV`, `APP_HOST`, `APP_PORT`, `CORS_ORIGINS`, `AIRWISE_DATA_MODE`, `AIRWISE_ENABLE_CAMS_FORECAST`, `AIRWISE_DEMO_FALLBACK_ON_ERROR`, `UPSTREAM_TIMEOUT_SECONDS`, `UPSTREAM_MAX_RETRIES`, `MAX_CHAT_REQUESTS_PER_MINUTE`, `MAX_REQUEST_BODY_BYTES`, `LOG_LEVEL`.
- Optional disabled integrations (not required for core P0 flow):
  - Runtime AI explanation: `OPENAI_CHAT_ENABLED`, `OPENAI_API_KEY`, `OPENAI_MODEL`
  - Source keys: `CPCB_OGD_API_KEY`, `CPCB_OGD_RESOURCE_ID`, `OPENAQ_API_KEY`, `IMD_API_TOKEN`
  - Supabase Auth/RLS: `SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_JWT_ISSUER`, `SUPABASE_JWKS_URL`

## 6. Test Commands and Actual Results
- **Automated suite:** `backend/.venv/bin/pytest backend/tests -c backend/pyproject.toml -v`
  - **Result:** Exit code `0` — **`21 passed, 2 warnings in 8.99s`** (no failures, no skipped tests).
  - Coverage: health & sanitized source-status, strict OpenAPI parity with `contracts/openapi.yaml`, demo mode labels, invalid coordinates/hours (`422`), mocked live CAMS adapter provenance, null/negative pollutant handling (`null` never converted to `0`), timeout -> stale-cache / demo fallback / `503`, malformed upstream payloads, all 6 personas + strict `no_cost` filtering, conditional indoor smoke/cooking guidance, assistant deterministic fallback + emergency/medical/injection guardrails + `429` rate limit + OpenAI location-stripping & unknown-citation rejection, CORS allowlist, `413` body cap, canary secret/PII/coordinate log redaction, fail-closed JWT & cross-user `403` ownership tests, and static RLS audit of `schemas/001_identity_history_schema.sql`.
- **Live Uvicorn HTTP smoke test:**
  - Verified all 6 endpoints over HTTP on `127.0.0.1:8000` against live Open-Meteo CAMS:
    - `GET /api/v1/health` -> `200` (`{'status': 'ok', 'api_version': '1.0.0'}`)
    - `GET /api/v1/air/summary?latitude=28.6139&longitude=77.2090` -> `200` (`forecast`, `valid`, `open_meteo_cams`, `Delhi, Delhi (approximate city centre)`)
    - `GET /api/v1/air/forecast?latitude=28.6139&longitude=77.2090&hours=6` -> `200` (`forecast`, `6` points)
    - `POST /api/v1/plan` -> `200` (`3` actions, `airwise-rules-1.0.0`)
    - `POST /api/v1/assistant/message` -> `200` (`ai_enabled=False`, verified `evidence_ids`)
    - `GET /api/v1/source-status` -> `200` (`open_meteo_cams=available`, `cpcb_ogd=disabled`, `openaq_v3=disabled`, `imd_weather=disabled`, `demo_fixture=demo`)
- **Submission size check:** `python3 ops/check_submission_size.py` -> Exit code `0` (`6,159,052 bytes / 6.16 MB`, `PASS: under the internal 9 MB safety target`).

## 7. Known Issues & Limitations
- Live station observations (`cpcb_ogd`, `openaq_v3`) and weather (`imd_weather`) remain disabled pending API credentials and verification; primary live air data is the coarse CAMS Global modelled forecast (`~45 km` grid).
- Rate limiting and response caching are in-memory per process (appropriate for single-instance FastAPI modular monolith; resets on process restart).
- Two third-party library deprecation warnings appear in pytest (`starlette.testclient` httpx warning and `pytest_asyncio` Python 3.16 loop policy warning); no runtime errors.

## 8. Backend Run Command
```bash
backend/.venv/bin/uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

## 9. Integration Instructions for Codex (Frontend)
- **Base URL normalization:** `.env.example` specifies `VITE_API_BASE_URL=http://localhost:8000/api/v1`, whereas `contracts/openapi.yaml` uses server `http://localhost:8000` with paths `/api/v1/...`. Normalize `VITE_API_BASE_URL` (e.g., strip trailing `/api/v1` before appending `/api/v1/...`, or strip trailing `/` and append only `/health`, `/air/summary`, etc.) so requests target `http://localhost:8000/api/v1/health`.
- **CORS:** Default `CORS_ORIGINS` allows `http://localhost:5173,http://127.0.0.1:5173` (`allow_credentials=False`, methods `GET, POST, OPTIONS`, headers `Content-Type, X-Request-ID`).
- **Error envelope:** All 4xx/5xx responses return `{"error": {"code": str, "message": str, "request_id": str, "details"?: [...]}}` with `X-Request-ID`.
- **Data provenance UI:** Always inspect `record_type` (`observation` | `forecast` | `model_estimate` | `demo`), `quality_status`, `source`, `valid_time`, `retrieved_at`, and `limitations`. When `record_type === "demo"` or `quality_status === "demo"`, display `DEMO — NOT LIVE DATA`. When `value === null`, display unavailable/unknown (never `0`).

## 10. Deployment Status
- **Render Production Live (Guest + Live CAMS):**
  - Backend: `https://airwise-api-ixcr.onrender.com` (`/api/v1/health` `200`, all 6 endpoints `200`, CORS allowing `https://airwise-web.onrender.com`).
  - Frontend: `https://airwise-web.onrender.com` (`200`, wired to `https://airwise-api-ixcr.onrender.com`).

## 11. Final Integration-Readiness Audit (2026-11-29)

1. **Workspace & Environment State (Verified):**
   - Backend code under `backend/**` is untouched since the passing 21/21 pytest run (`8.99s`) and live 6-endpoint Uvicorn smoke check.
   - No `.env` file exists in the workspace; `.env.example` is unmodified; no secrets are stored in code or environment variables.
   - Note from `coordination/frontend-status.md`: `backend/.venv` was built in Linux/WSL (`backend/.venv/bin/uvicorn`), while Codex's Windows shell lacked `npm` registry access to install `frontend/node_modules`. Run `frontend` install/build in a networked terminal and run the backend in WSL/Linux (or create a Windows venv if running natively on Windows).

2. **Environment Variable Inventory (Names Only; Configure Locally in Gitignored `.env` or Render Environment Settings):**
   - **REQUIRED for local/production startup (safe defaults exist locally; set explicitly on Render):**
     - `CORS_ORIGINS` (`http://localhost:5173,http://127.0.0.1:5173` locally; add exact deployed frontend origin e.g. `https://<site>.pages.dev` on Render) — **CONFIGURED BY DEFAULT LOCALLY / NOT CONFIGURED FOR PRODUCTION ORIGIN**
     - `APP_ENV` (`development` locally; `production` on Render) — **DEFAULTED LOCALLY**
   - **OPTIONAL — Air Data & Tuning (sensible defaults active; no secrets required for P0):**
     - `AIRWISE_DATA_MODE` (default `auto`: uses Open-Meteo CAMS Global + `DEMO — NOT LIVE DATA` fallback)
     - `AIRWISE_ENABLE_CAMS_FORECAST` (default `true`)
     - `AIRWISE_DEMO_FALLBACK_ON_ERROR` (default `true`)
     - `UPSTREAM_TIMEOUT_SECONDS` (default `10.0`), `UPSTREAM_MAX_RETRIES` (default `2`), `MAX_REQUEST_BODY_BYTES` (default `65536`), `MAX_CHAT_REQUESTS_PER_MINUTE` (default `8`), `LOG_LEVEL` (default `INFO`)
     - `AIRWISE_ENABLE_LIVE_CPCB` (`false`), `AIRWISE_ENABLE_OPENAQ` (`false`), `AIRWISE_ENABLE_IMD_WEATHER` (`false`)
   - **OPTIONAL / NOT CONFIGURED — External Credentials (server-side only; never in `VITE_*`):**
     - `OPENAI_CHAT_ENABLED` (default `false`), `OPENAI_API_KEY` (**NOT CONFIGURED**), `OPENAI_MODEL` (**NOT CONFIGURED**; e.g. `gpt-4.1-mini` if enabled)
     - `OPENAQ_API_KEY` (**NOT CONFIGURED**; adapter `openaq_v3` currently remains `disabled` in code until key + India station coverage adapter is implemented/verified)
     - `CPCB_OGD_API_KEY`, `CPCB_OGD_RESOURCE_ID`, `IMD_API_TOKEN` (**NOT CONFIGURED**; adapters remain `disabled`)
   - **OPTIONAL / NOT CONFIGURED — Supabase Auth & RLS (fail-closed until all gates pass):**
     - `SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY`, `SUPABASE_JWT_ISSUER`, `SUPABASE_JWKS_URL`, `SUPABASE_SERVICE_ROLE_KEY` (**NOT CONFIGURED** in backend runtime; project `xvwmvolauhtfslylvfmc` created by user in `ap-northeast-1`, awaiting dashboard Auth/SMTP/SQL setup)

3. **Supabase JWT Verification Status:**
   - Implemented in `backend/app/security/auth.py` (`SupabaseJWTVerifier.verify_bearer_token`): fetches JWKS via `PyJWKClient` from `SUPABASE_JWKS_URL`, verifies `RS256`/`ES256` signatures, `audience="authenticated"`, `issuer` (`SUPABASE_JWT_ISSUER` or `${SUPABASE_URL}/auth/v1`), and required claims `sub`, `exp`, `iss`. Fails closed with HTTP `503` when unconfigured.
   - **Honest verification state:** Tested in unit tests using an ephemeral RSA keypair; **NOT yet tested against a real authenticated Supabase user token** from `https://xvwmvolauhtfslylvfmc.supabase.co`. Also not mounted on HTTP routes because frozen `contracts/openapi.yaml` defines no `/me/*` routes.

4. **Sign-Up, Email Verification, Login, Password Reset, and Session Refresh:**
   - **NOT yet active or tested end-to-end.** Supabase Auth provides these flows on project `xvwmvolauhtfslylvfmc`, but they still require:
     1. Dashboard Auth configuration (Email provider + Confirm email enabled, exact local/deployed Redirect URLs, and custom SMTP such as Resend if public sign-up is enabled).
     2. Frontend wiring in `frontend/` (`@supabase/supabase-js` with `VITE_SUPABASE_URL` and `VITE_SUPABASE_PUBLISHABLE_KEY`), which Codex currently keeps disabled in guest-only mode per `coordination/frontend-status.md`.

5. **Database Schema Migration (`schemas/001_identity_history_schema.sql`):**
   - Inspected and statically verified by `test_rls_schema_static_security_invariants` in `backend/tests/test_security_and_logging.py`.
   - **NOT yet applied to the live Supabase project `xvwmvolauhtfslylvfmc`.**

6. **Live Two-User RLS Isolation Testing:**
   - **NOT yet tested against live Supabase Postgres with two separate user accounts.** Only static SQL inspection (`enable row level security`, `auth.uid()`, revoking `anon`/`authenticated` defaults) and Python `assert_resource_owner` (`403`) unit tests have run.

7. **Persistent Profile, Air-Check, Saved-Plan, and Action-History Operations:**
   - **PENDING for cloud persistence** (excluded from frozen `contracts/openapi.yaml` v1.0.0; backend exposes guest-first public endpoints only).
   - Client-side device-only persistence (`localStorage`, clearly labelled local-device-only) is handled in `frontend/`.

8. **Production CORS Configuration:**
   - Configurable via comma-separated `CORS_ORIGINS`. `Settings.parsed_cors_origins()` strips whitespace and rejects `"*"` wildcards; `CORSMiddleware` sets `allow_credentials=False`, `allow_methods=["GET", "POST", "OPTIONS"]`, and `allow_headers=["Content-Type", "X-Request-ID"]`. Adding the exact Cloudflare Pages origin (e.g. `https://airwise.pages.dev`) works without weakening the allowlist.

9. **Render Deployment Configuration:**
   - **Build Command** (when Root Directory is repo root): `pip install -r backend/requirements.txt`
   - **Start Command** (when Root Directory is repo root): `uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port $PORT`
   - *(Or with Render Root Directory = `backend`: Build `pip install -r requirements.txt`, Start `uvicorn app.main:app --host 0.0.0.0 --port $PORT`)*
   - **Health Check Path:** `/api/v1/health`
   - **Render Environment Variables:**
     - Required: `APP_ENV=production`, `CORS_ORIGINS=https://<your-deployed-frontend-origin>`
     - Recommended: `AIRWISE_DATA_MODE=auto`, `AIRWISE_ENABLE_CAMS_FORECAST=true`, `AIRWISE_DEMO_FALLBACK_ON_ERROR=true`
     - Optional AI (only if budget-approved): `OPENAI_CHAT_ENABLED=true`, `OPENAI_API_KEY=<rotated-key>`, `OPENAI_MODEL=gpt-4.1-mini`

10. **Optional OpenAI State:**
    - `Settings.is_ai_configured()` returns `False` unless `OPENAI_CHAT_ENABLED=true`, `OPENAI_API_KEY`, and `OPENAI_MODEL` are all non-empty. When absent or disabled, `/api/v1/assistant/message` returns deterministic evidence-grounded answers with `ai_enabled=false`.

11. **Immediate Security Action Required (User):**
    - **Revoke and rotate** both the OpenAI project key and OpenAQ API key that were pasted into chat before storing new keys only in local untracked `.env` or Render Environment settings.

12. **Remaining Manual Steps for Public GitHub Repo & Deployment:**
    - Clean GitHub-ready repository prepared at `/mnt/d/AGY/AQI Project/AIRWISE_APP` (see `coordination/FINAL_COMPLETION_REPORT.md` for exact push, Render, Cloudflare Pages, and Supabase migration approval steps).

## 12. Post-Handoff Verification Update (2026-11-29T14:00:00Z)
- **CORS Update (`backend/app/main.py`):** Added `"Authorization"` to `allow_headers` (`["Content-Type", "X-Request-ID", "Authorization"]`) while preserving strict `CORS_ORIGINS` allowlist and `allow_credentials=False`.
- **ES256 JWT Test (`backend/tests/test_security_and_logging.py`):** Verified `SupabaseJWTVerifier` against `ES256` tokens (matching live Supabase project `xvwmvolauhtfslylvfmc` JWKS `alg: ES256`).
- **Migration & Live RLS Script Created (Not Applied Yet):**
  - `supabase/migrations/20261129000001_identity_history_schema.sql` (streamlined to strictly the 5 implemented tables: `profiles`, `user_preferences`, `air_check_history`, `plan_history`, `action_history`, with `auth.uid()` RLS policies; awaiting user approval to apply to `xvwmvolauhtfslylvfmc`).
  - `backend/scripts/verify_live_rls.py` (standalone two-user live RLS verification script using env vars only).
- **Render Blueprint (`ops/backend/render.yaml` & `AIRWISE_APP/render.yaml`):** Updated to deploy BOTH `airwise-api` (Python FastAPI) and `airwise-web` (Vite static site) on Render.
- **Latest Backend Pytest Run:** `backend/.venv/bin/pytest backend/tests -c backend/pyproject.toml -v` -> Exit `0`, **`21 passed, 2 warnings in 1.59s`** (plus `ES256` assertion verified inside `test_supabase_jwt_verifier_fails_closed_and_enforces_ownership`).
- **Latest Local Full-Stack E2E Smoke Test:** Uvicorn (`127.0.0.1:8000`) + Vite preview (`127.0.0.1:5173`) -> `FRONTEND_PREVIEW: 200`, `CORS_CHECK: PASS`, `LIVE_E2E_ALL_6_ENDPOINTS: PASS | SUPABASE_JWKS_KEYS: 1`.
