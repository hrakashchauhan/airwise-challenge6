# AIRWISE Backend Status & Verification Report

**Updated:** 2026-11-29T15:40:00Z
**Owner:** Antigravity Backend Engineer (`backend/**`, `contracts/openapi.yaml`, `supabase/migrations/**`, `ops/backend/render.yaml`)

> **Superseded live-state note (2026-11-30):** This historical report predates the recovery commits. The current Render process reports all environmental providers disabled and `/air/summary` returns `503` until the pushed Blueprint/environment is deployed. Local backend verification is 70 passed; see `AIRWISE_EXECUTION_STATUS.md` for authoritative current evidence.

---

## 1. Architecture Ownership Summary
FastAPI is now the single authoritative backend owner for:
- Air-quality retrieval (`OpenMeteoCamsAdapter`) and provenance/quality validation (`observation` vs `forecast` vs `demo`, physical range bounds, `null` preservation).
- Deterministic recommendation engine (`airwise-rules-1.0.0`) with unit validation, persona/goal/time-of-day tailoring, conditional indoor smoke/ventilation rules, and per-action `relevant_pollutant_or_condition`, `priority`, and `data_source_ref`.
- Deterministic report generation (`ReportService`) over real saved `air_check_history`, `plan_history`, and `action_history` records (`/api/v1/me/reports/{summary,weekly,monthly,trends,coverage}`).
- Authenticated user persistence (`SupabaseUserDataStore`) forwarding the verified user's Bearer JWT + publishable key to Supabase Data API (PostgREST) so PostgreSQL RLS enforces tenant ownership in the original user context (zero `service_role` bypass).
- OpenAI Responses API (`AssistantService`) with `text.format = json_schema (strict=true)`, refusal/incomplete/invalid-schema handling, curated `EVIDENCE_REGISTRY` citation validation, safe HTTP status/request-ID diagnostics, and atomic database-backed daily quota (`consume_ai_daily_quota` RPC) + short-window rate limits.

---

## 2. Implemented API Endpoints (`contracts/openapi.yaml` — Exact Parity)

### Public Endpoints (Live on `https://airwise-api-ixcr.onrender.com`)
| Endpoint | Status | Notes |
|---|---|---|
| `GET /api/v1/health` | `COMPLETE AND VERIFIED` | Live HTTP `200` `{"status":"ok","api_version":"1.0.0"}` (cold start ~25s observed). |
| `GET /api/v1/source-status` | `COMPLETE AND VERIFIED` | Live HTTP `200`: `open_meteo_cams=available`, `cpcb_ogd/openaq_v3/imd_weather=disabled`, `demo_fixture=demo`. |
| `GET /api/v1/air/summary` | `COMPLETE AND VERIFIED` | Live HTTP `200`: CAMS Global (~45 km grid) labelled `record_type="forecast"`, `quality_status="valid"`. |
| `GET /api/v1/air/forecast` | `COMPLETE AND VERIFIED` | Verified locally + live CAMS forecast series; unit-tested for stale/demo/`503`. |
| `POST /api/v1/plan` | `COMPLETE AND VERIFIED` | Live HTTP `200`; local tests cover all 6 personas, stale/demo, incompatible units, and overlapping prefs. |
| `POST /api/v1/assistant/message` | `COMPLETE AND VERIFIED` (deterministic); `IMPLEMENTED BUT NOT VERIFIED` (live OpenAI) | Live HTTP `200` (`ai_enabled=false` while key/model unconfigured on Render). Responses API Structured Outputs, failures, and concurrent quota tested locally. |

### Authenticated Endpoints (`/api/v1/me/*`, JWT + RLS Required)
- `GET/POST/PATCH /api/v1/me/profile` — `IMPLEMENTED BUT NOT VERIFIED` against live Supabase (unit-tested with mocked RS256/ES256 JWKS + PostgREST transport; awaits production migration + Render env vars).
- `GET/PUT /api/v1/me/preferences` — `IMPLEMENTED BUT NOT VERIFIED` live (unit-tested).
- `POST/GET/DELETE /api/v1/me/air-checks`, `POST /api/v1/me/air-checks/import`, `GET/DELETE /api/v1/me/air-checks/{check_id}` — `IMPLEMENTED BUT NOT VERIFIED` live (unit-tested).
- `POST/GET /api/v1/me/plans`, `GET/DELETE /api/v1/me/plans/{plan_id}` — `IMPLEMENTED BUT NOT VERIFIED` live (unit-tested).
- `GET/POST /api/v1/me/actions`, `PATCH /api/v1/me/actions/{action_record_id}` — `IMPLEMENTED BUT NOT VERIFIED` live (unit-tested).
- `GET /api/v1/me/reports/{summary,weekly,monthly,trends,coverage}` — `IMPLEMENTED BUT NOT VERIFIED` live (unit-tested across empty, single-point, comparable, mixed-unit, mixed-source, and IST/UTC boundary cases).
- `GET /api/v1/me/ai-usage` — `IMPLEMENTED BUT NOT VERIFIED` live (unit-tested).

---

## 3. Source Adapters & External Integrations
- **Active live source:** `open_meteo_cams` (`https://air-quality-api.open-meteo.com/v1/air-quality`) — CAMS Global modelled forecast (~45 km grid, 3-hourly base runs). Never labelled as CPCB AQI or station observation.
- **Explicitly disabled adapters:**
  - `cpcb_ogd` (`disabled`): requires verified OGD India API key, resource ID, schema, and terms verification.
  - `openaq_v3` (`disabled`): requires rotated OpenAQ API key and Indian station coverage/metadata verification.
  - `imd_weather` (`disabled`): requires approved IMD API Management registration; weather context only.
- **OpenAI status:** `NOT IMPLEMENTED` in live Render env (disabled until user rotates compromised key and sets `OPENAI_CHAT_ENABLED=true`, `OPENAI_API_KEY`, `OPENAI_MODEL` on `airwise-api`); Responses API + Structured Outputs + atomic daily cap (`50/user/day`, `60/min` global) verified in local test suite.

---

## 4. Database, Migration & Render Configuration
- **Supabase Migration (`supabase/migrations/20261129000001_identity_history_schema.sql`):** `AWAITING APPROVAL` — reviewed and hardened for 6 user-owned tables (`profiles`, `user_preferences` with `routine`/`goals`, `air_check_history`, `plan_history`, `action_history`, `ai_usage_daily`) + atomic `consume_ai_daily_quota(integer)` RPC, separate per-operation RLS policies (`to authenticated`, `auth.uid()`), and triggers. Not yet applied to `xvwmvolauhtfslylvfmc`.
- **Live Two-User RLS (`backend/scripts/verify_live_rls.py`):** `AWAITING APPROVAL` / `BLOCKED BY EXTERNAL ACCESS` until migration is applied and two confirmed test accounts exist.
- **Render Blueprint (`ops/backend/render.yaml` & `AIRWISE_APP/render.yaml`):** Updated with `PYTHON_VERSION: "3.12.8"`, `--proxy-headers --forwarded-allow-ips=10.0.0.0/8,172.16.0.0/12,192.168.0.0/16,127.0.0.1`, `TRUST_PROXY_HEADERS: "true"`, `MAX_CHAT_REQUESTS_PER_USER_PER_DAY: "50"`, exact `CORS_ORIGINS=https://airwise-web.onrender.com`, and `sync: false` for `OPENAI_*` and `SUPABASE_PUBLISHABLE_KEY`.

---

## 5. Exact Verification Commands
- `backend/.venv/bin/pytest backend/tests -c backend/pyproject.toml -v`
- `python3 ops/check_submission_size.py`
