# AIRWISE — Complete Backend & Production Connection Guide

Follow these 20 steps **in order**. Never paste secrets, API keys, passwords, or service-role tokens into chat or commit them to Git.

---

## 1. Confirming the Supabase Project
- **URL:** `https://supabase.com/dashboard/project/xvwmvolauhtfslylvfmc`
- **Dashboard Path:** Supabase Dashboard → Organizations → Project `xvwmvolauhtfslylvfmc`
- **Expected Values (Public):**
  - Project Reference ID: `xvwmvolauhtfslylvfmc`
  - API URL (`SUPABASE_URL` / `VITE_SUPABASE_URL`): `https://xvwmvolauhtfslylvfmc.supabase.co`
  - JWKS URL (`SUPABASE_JWKS_URL`): `https://xvwmvolauhtfslylvfmc.supabase.co/auth/v1/.well-known/jwks.json`
  - JWT Issuer (`SUPABASE_JWT_ISSUER`): `https://xvwmvolauhtfslylvfmc.supabase.co/auth/v1`
- **Public vs Secret:** Project URL, Issuer, and JWKS URL are **public**. Never share or commit `service_role` keys or database passwords.
- **Success Looks Like:** Project status badge shows `Active` (`ap-northeast-1`), and opening `https://xvwmvolauhtfslylvfmc.supabase.co/auth/v1/.well-known/jwks.json` returns JSON containing `"alg":"ES256"`.
- **Error / Resolution:** If you see `404` or project paused, unpause the project in Supabase Dashboard → Project Settings → General before continuing.

## 2. Confirming Where the SQL Migration Belongs
- **Target Database:** Supabase PostgreSQL for project `xvwmvolauhtfslylvfmc` ONLY.
- **Migration File:** `supabase/migrations/20261129000001_identity_history_schema.sql`
- **Why NOT Render PostgreSQL:** The schema depends on Supabase-managed `auth.users`, `auth.uid()`, `anon`, `authenticated`, and `service_role`. A standard Render PostgreSQL database does not have Supabase's `auth` schema or JWT-bound RLS roles.
- **Success Looks Like:** Zero AIRWISE tables are placed in a separate Render PostgreSQL instance; all user identity and history tables live in Supabase project `xvwmvolauhtfslylvfmc`.
- **Error / Resolution:** If you accidentally created a Render PostgreSQL service for AIRWISE, do not configure `DATABASE_URL` to point to it; delete or ignore that unused Render DB so data is never split.

## 3. Checking Whether the Migration Has Already Been Applied
- **URL:** `https://supabase.com/dashboard/project/xvwmvolauhtfslylvfmc/editor`
- **Dashboard Path:** Supabase Dashboard → **Table Editor** (left sidebar) → schema `public`.
- **Check For Existing Tables:** `profiles`, `user_preferences`, `air_check_history`, `plan_history`, `action_history`, `ai_usage_daily`.
- **CLI Equivalent (optional, after `npx supabase login`):** `npx supabase migration list`
- **Success Looks Like:** You know with 100% certainty whether `public` is empty or already has any of those 6 tables before executing SQL.
- **Error / Resolution:** If unfamiliar tables or existing user rows appear, STOP and export/inspect them before running any SQL. Do **not** run `supabase db reset`.

## 4. Running the Reviewed SQL in the Correct Supabase SQL Editor
- **Prerequisite:** Explicit review and approval of `supabase/migrations/20261129000001_identity_history_schema.sql`.
- **URL:** `https://supabase.com/dashboard/project/xvwmvolauhtfslylvfmc/sql/new`
- **Dashboard Path:** Supabase Dashboard → **SQL Editor** → **New query**
- **Action:** Paste the full contents of `supabase/migrations/20261129000001_identity_history_schema.sql` and click **Run** (`Ctrl+Enter`).
- **Success Looks Like:** Result pane displays `Success. No rows returned`.
- **Error / Resolution:**
  - `relation "auth.users" does not exist`: You are running in the wrong database (not Supabase). Stop and switch to Supabase project `xvwmvolauhtfslylvfmc`.
  - `permission denied` or syntax error: Copy only the PostgreSQL error message (no credentials) to troubleshoot before retrying.

## 5. Checking the Tables and RLS Policies
- **URL:** `https://supabase.com/dashboard/project/xvwmvolauhtfslylvfmc/auth/policies`
- **Dashboard Path:** Supabase Dashboard → **Authentication** → **Policies** (and **Database** → **Functions**).
- **Expected Tables (6) with `RLS Enabled`:**
  1. `public.profiles` (`profiles_select_own`, `profiles_insert_own`, `profiles_update_own`)
  2. `public.user_preferences` (`preferences_select_own`, `preferences_insert_own`, `preferences_update_own`, `preferences_delete_own`)
  3. `public.air_check_history` (`air_check_select_own`, `air_check_insert_own`, `air_check_delete_own`)
  4. `public.plan_history` (`plan_history_select_own`, `plan_history_insert_own`, `plan_history_delete_own`)
  5. `public.action_history` (`action_history_select_own`, `action_history_insert_own`, `action_history_update_own`, `action_history_delete_own`)
  6. `public.ai_usage_daily` (`ai_usage_daily_select_own` only; writes happen exclusively via `consume_ai_daily_quota(integer)`)
- **Success Looks Like:** Every table shows **RLS Enabled**, zero policies target `anon` or `public`, and `public.consume_ai_daily_quota` exists under **Database → Functions**.
- **Error / Resolution:** If RLS shows `Disabled` on any table, re-run the `alter table ... enable row level security;` block from the migration immediately.

## 6. Supabase Auth Email Provider
- **URL:** `https://supabase.com/dashboard/project/xvwmvolauhtfslylvfmc/auth/providers`
- **Dashboard Path:** Supabase Dashboard → **Authentication** → **Sign In / Providers** → **Email**.
- **Fields & Expected Values:**
  - `Enable Email provider`: **ON** (`true`)
  - `Confirm email`: **ON** (`true`)
  - `Secure email change`: **ON** (`true`)
  - Minimum password length (under Auth Settings): `8` or higher.
- **Public vs Secret:** Configuration toggles only (no secrets).
- **Success Looks Like:** Email provider shows `Enabled` and requires email confirmation before issuing an active login session.
- **Error / Resolution:** If new signups auto-login without verifying email, verify `Confirm email` is toggled **ON** and click **Save**.

## 7. Supabase URL Configuration
- **URL:** `https://supabase.com/dashboard/project/xvwmvolauhtfslylvfmc/auth/url-configuration`
- **Dashboard Path:** Supabase Dashboard → **Authentication** → **URL Configuration**.
- **Fields & Expected Values (Public):**
  - `Site URL`: `https://airwise-web.onrender.com`
  - `Redirect URLs` (add each on a new line / entry):
    - `https://airwise-web.onrender.com`
    - `https://airwise-web.onrender.com/**`
    - `http://localhost:5173`
    - `http://localhost:5173/**`
- **Success Looks Like:** Saving succeeds; confirmation and password-reset email links redirect back to `https://airwise-web.onrender.com` (or `http://localhost:5173` locally).
- **Error / Resolution:** `redirect_to not allowed` means the exact origin is missing from `Redirect URLs`; add it and click **Save**.

## 8. Custom SMTP Setup
- **URL:** `https://supabase.com/dashboard/project/xvwmvolauhtfslylvfmc/auth/smtp`
- **Dashboard Path:** Supabase Dashboard → **Authentication** → **SMTP Settings** (or Project Settings → Authentication → SMTP).
- **Why Needed:** Supabase's built-in emailer is strictly rate-limited (e.g., 2 emails/hour) and restricted for public signups.
- **Recommended Fields (e.g., Resend):**
  - `Enable Custom SMTP`: **ON**
  - `Sender email`: verified domain address (e.g., `noreply@yourdomain.com`) — **Public**
  - `Sender name`: `AIRWISE` — **Public**
  - `Host`: `smtp.resend.com` — **Public**
  - `Port number`: `465` (SSL) or `587` (STARTTLS) — **Public**
  - `Username`: `resend` — **Public**
  - `Password`: your Resend SMTP API key (`re_...`) — **SECRET** (enter directly in Supabase Dashboard only; never paste in chat).
- **Success Looks Like:** Sending a test signup or password reset delivers an email to an external inbox within ~30 seconds.
- **Error / Resolution:** `535 Authentication failed` or `domain not verified` means the Resend domain DNS (SPF/DKIM) or API key is incomplete; verify domain records in Resend Dashboard.

## 9. GitHub Authentication and Push (If Pending)
- **Repository:** `https://github.com/hrakashchauhan/airwise-challenge6`
- **Local Repo Path:** `/mnt/d/AGY/AQI Project/AIRWISE_APP`
- **CLI Check:** `gh auth status` (shows logged in as `hrakashchauhan`).
- **Branch Status:** Backend & frontend upgrades are committed on feature branch `agent/backend-core-api` (keep `main` protected until reviewed).
- **Merge / Push Flow (after your review):**
  1. Open a Pull Request from `agent/backend-core-api` → `main`, or merge locally and `git push origin main`.
  2. Check GitHub → **Actions** tab → `AIRWISE CI` run shows green checks for `frontend`, `backend`, and `secret-scan`.
- **Error / Resolution:** If `gh auth` expired, run `gh auth login` (HTTPS → web browser). Never commit `.env`.

## 10. Render Backend Environment Variables
- **URL:** `https://dashboard.render.com` → Service **`airwise-api`** → **Environment**
- **Exact Field-by-Field Inventory (derived from `backend/app/config.py`):**

| Field Name | Expected Value / Format | Secret vs Public | Notes |
|---|---|---|---|
| `PYTHON_VERSION` | `3.12.8` | Public | Pins compatible Python 3.12 runtime |
| `APP_ENV` | `production` | Public | Production logging metadata |
| `CORS_ORIGINS` | `https://airwise-web.onrender.com` | Public | Exact frontend origin; no trailing slash, no `*` |
| `AIRWISE_DATA_MODE` | `auto` | Public | Uses live CAMS with labelled demo fallback |
| `AIRWISE_ENABLE_CAMS_FORECAST` | `true` | Public | Enables Open-Meteo CAMS Global forecast |
| `AIRWISE_DEMO_FALLBACK_ON_ERROR` | `true` | Public | Prevents outage blank states |
| `TRUST_PROXY_HEADERS` | `true` | Public | Paired with `--proxy-headers` from private Render proxy CIDRs |
| `SUPABASE_URL` | `https://xvwmvolauhtfslylvfmc.supabase.co` | Public | Verified Supabase project URL |
| `SUPABASE_JWT_ISSUER` | `https://xvwmvolauhtfslylvfmc.supabase.co/auth/v1` | Public | Must match JWT `iss` claim |
| `SUPABASE_JWKS_URL` | `https://xvwmvolauhtfslylvfmc.supabase.co/auth/v1/.well-known/jwks.json` | Public | ES256 JWKS endpoint |
| `SUPABASE_PUBLISHABLE_KEY` | `sb_publishable_...` (from Supabase Project Settings → API Keys) | Public (browser/API key; RLS enforces access) | Required for FastAPI → Supabase Data API forwarding |
| `AIRWISE_ENABLE_IMD_WEATHER` | `true` | Public | Enables the IMD weather adapter; Open-Meteo remains the explicit fallback |
| `IMD_API_KEY` | Registered IMD API key | **SECRET** | IP-bound provider credential; allowlist the service egress IP |
| `IMD_API_EMAIL` | Registered IMD account email | **SECRET** | Used server-side to obtain the short-lived JWT |
| `IMD_API_PASSWORD` | Registered IMD account password | **SECRET** | Used server-side to obtain the short-lived JWT; never expose in logs or Git |
| `OPENAI_CHAT_ENABLED` | `true` (ONLY after key & model are set) or `false` | Public | Controls runtime OpenAI Responses API |
| `OPENAI_MODEL` | Verified OpenAI model supporting Responses API + Structured Outputs (currently staged as `gpt-5.4-mini`) | Public | Must match an enabled model in your OpenAI project |
| `OPENAI_API_KEY` | Newly rotated `sk-proj-...` key | **SECRET** | Server-side only; never expose in `VITE_*` |
| `MAX_CHAT_REQUESTS_PER_USER_PER_DAY` | `50` | Public | Atomic daily cap per authenticated user |
| `MAX_GLOBAL_CHAT_REQUESTS_PER_MINUTE` | `60` | Public | Global short-window protection |
| `OPENAI_MAX_OUTPUT_TOKENS` | `600` | Public | Bounded output tokens for Structured Outputs |
| `LOG_LEVEL` | `INFO` | Public | Structured JSON logs |

- **Do NOT add:** unused `IMD_API_TOKEN`; the active adapter uses the private IMD API key and account credentials above.
- **Success Looks Like:** All non-secret variables and secrets saved cleanly; `airwise-api` restarts with HTTP 200 on `/api/v1/health`.

## 11. OpenAI Project / Key Configuration (Rotate Compromised Keys First)
- **Immediate Security Action:** Revoke any exposed/old OpenAI key and create a replacement only if you intend to use AI explanations.
  - OpenAI Keys URL: `https://platform.openai.com/api-keys` → Revoke exposed/old key → **Create new secret key** (Project-scoped, restricted permissions).
  - If an OpenAQ key is separately exposed, rotate it in the OpenAQ dashboard; OpenAQ is currently enabled and verified in AIRWISE.
- **Model Check:** Verify in OpenAI Dashboard → Project → **Limits** that `gpt-5.4-mini` or your selected model is enabled and supports the **Responses API** with **Structured Outputs** (`json_schema`).
- **Placement:** Enter the fresh `OPENAI_API_KEY` ONLY inside Render → `airwise-api` → **Environment** (and local untracked `.env` if testing locally). Never paste it in chat.
- **Success Looks Like:** `POST /api/v1/assistant/message` returns `"ai_enabled": true` with `"fallback_reason": null` and valid `E003`/`E004`/`E010`/`E011` citations.
- **Error / Resolution:** `ai_enabled: false` with `"fallback_reason": "ai_auth_error"` -> key invalid/revoked; `"ai_invalid_request"` -> model unsupported/disabled; `"ai_quota_exceeded"` -> billing credit/limit exhausted.

## 12. OpenAI Billing / Spend Controls
- **URL:** `https://platform.openai.com/settings/organization/billing/limits` (and `https://platform.openai.com/usage`)
- **Dashboard Path:** OpenAI Platform → Settings → Organization / Project → **Billing** & **Limits**.
- **Actions:**
  1. Set a **Monthly Budget / Hard Limit** (when supported by your billing tier) AND **Email Usage Notification Threshold** (e.g., $2 alert, $5 limit).
  2. **Important Distinction:** Email budget alerts/notifications are **not** a guaranteed instant hard shutoff; keep AIRWISE's server-side atomic daily quota (`MAX_CHAT_REQUESTS_PER_USER_PER_DAY=50`), `MAX_GLOBAL_CHAT_REQUESTS_PER_MINUTE=60`, and `OPENAI_MAX_OUTPUT_TOKENS=600` enabled in `airwise-api`.
- **Success Looks Like:** Usage alerts and project limits are active in OpenAI Dashboard alongside AIRWISE's database-backed `consume_ai_daily_quota` cap.

## 13. Render Blueprint Synchronization
- **URL:** `https://dashboard.render.com/blueprints`
- **File:** Root `render.yaml` in `hrakashchauhan/airwise-challenge6` (synced from `ops/backend/render.yaml`).
- **Behavior Note:** `render.yaml` uses `sync: false` for `OPENAI_CHAT_ENABLED`, `OPENAI_MODEL`, `OPENAI_API_KEY`, `SUPABASE_PUBLISHABLE_KEY`, and `VITE_SUPABASE_PUBLISHABLE_KEY` so resyncing the Blueprint will **never** overwrite Dashboard-configured toggles or secrets back to `false`/empty.
- **Action:** After merging to `main`, click **Manual Sync** on the Blueprint in Render Dashboard and verify the planned diff does not remove any Dashboard secrets.
- **Success Looks Like:** Blueprint sync completes green with `PYTHON_VERSION=3.12.8`, `--proxy-headers`, `TRUST_PROXY_HEADERS=true`, and `CORS_ORIGINS=https://airwise-web.onrender.com`.

## 14. Frontend API Base URL & Public Environment Variables
- **URL:** `https://dashboard.render.com` → Static Site **`airwise-web`** → **Environment**
- **Fields & Expected Values (ALL Public — NEVER put secret keys in `VITE_*`):**
  - `VITE_DATA_MODE`: `live`
  - `VITE_API_BASE_URL`: `https://airwise-api-ixcr.onrender.com` (exact backend URL, no trailing slash)
  - `VITE_SUPABASE_URL`: `https://xvwmvolauhtfslylvfmc.supabase.co`
  - `VITE_SUPABASE_PUBLISHABLE_KEY`: `sb_publishable_...` (from Supabase Project Settings → API Keys)
- **Success Looks Like:** All 4 `VITE_*` variables are present on `airwise-web`.

## 15. Deploy and Redeploy Sequence
1. Confirm Supabase migration (Step 4), Auth Email/URL/SMTP settings (Steps 6–8).
2. Confirm `airwise-api` Environment Variables (Step 10).
3. Trigger **`airwise-api` → Manual Deploy → Deploy latest commit** and wait for `Live` status (`/api/v1/health` returns 200).
4. Confirm `airwise-web` Environment Variables (Step 14).
5. Trigger **`airwise-web` → Manual Deploy → Clear build cache & deploy** (required whenever `VITE_*` values change because Vite bakes them at build time!).
- **Success Looks Like:** Both services show `Live` in Render Dashboard with latest commit hash.

## 16. Live Endpoint Testing
Run these non-authenticated checks against `https://airwise-api-ixcr.onrender.com`:
1. `GET https://airwise-api-ixcr.onrender.com/api/v1/health` -> `200` `{"status":"ok","api_version":"1.0.0"}`
2. `GET https://airwise-api-ixcr.onrender.com/api/v1/source-status` -> `200` (`open_meteo_cams=available`, disabled adapters explicitly marked `disabled`)
3. `GET https://airwise-api-ixcr.onrender.com/api/v1/air/summary?latitude=28.6139&longitude=77.2090` -> `200` (`record_type="forecast"`, `quality_status="valid"`)
4. `GET https://airwise-api-ixcr.onrender.com/api/v1/air/forecast?latitude=28.6139&longitude=77.2090&hours=24` -> `200` (`points` array with UTC timestamps)
5. `POST https://airwise-api-ixcr.onrender.com/api/v1/plan` with `{"persona":"resident","budget_preference":"no_cost"}` -> `200` (`3` actions with `evidence_ids`)
6. `POST https://airwise-api-ixcr.onrender.com/api/v1/assistant/message` with `{"question":"What does PM2.5 mean?","latitude":28.6139,"longitude":77.2090}` -> `200` (`ai_enabled: true` if OpenAI configured, or honest `ai_enabled: false` fallback).
- **Error / Resolution:** `502`/`503` on first request after idle -> Render free-tier cold start (~20–30s); retry once. `CORS error` in browser -> verify `CORS_ORIGINS=https://airwise-web.onrender.com` on `airwise-api`.

## 17. Authenticated API Testing
1. Open `https://airwise-web.onrender.com` → **Profile & privacy**.
2. Sign up with a real test email → confirm verification link in inbox → sign in.
3. Verify browser Network tab shows calls to:
   - `GET https://airwise-api-ixcr.onrender.com/api/v1/me/profile` (`200`)
   - `GET https://airwise-api-ixcr.onrender.com/api/v1/me/preferences` (`200`)
   - `POST https://airwise-api-ixcr.onrender.com/api/v1/me/air-checks` (`201`) when clicking **Save this air check**
   - `POST https://airwise-api-ixcr.onrender.com/api/v1/me/plans` (`201`) when clicking **Save this plan**
   - `POST https://airwise-api-ixcr.onrender.com/api/v1/me/actions` (`201`) when clicking **Mark done**
   - `DELETE https://airwise-api-ixcr.onrender.com/api/v1/me/air-checks/<id>` (`200`) when clicking **Delete**
4. Verify zero direct `xvwmvolauhtfslylvfmc.supabase.co/rest/v1/*` requests originate from the browser!

## 18. Report and Recommendation Testing
1. Save at least 2 live air checks on `Overview`, save 1 plan on `Daily plan`, and mark 1 action `Done`.
2. Open **History** tab:
   - Confirm **7-day summary** and **30-day summary** toggle cleanly (`GET /api/v1/me/reports/weekly` & `/monthly`).
   - Confirm `COVERAGE`, `LIVE CHECKS`, `SAVED PLANS`, missing-data warnings, and pollutant trend status render accurately.
3. On **Daily plan**, switch personas (`Outdoor worker`, `Household cook`, `Caregiver`) and budgets (`No-cost`, `Low-cost`, `Flexible`) and verify recommendations change deterministically.

## 19. Two-User RLS Testing
Run the automated cross-user isolation script locally using temporary environment variables (never store passwords in files):
```bash
SUPABASE_URL="https://xvwmvolauhtfslylvfmc.supabase.co" \
SUPABASE_PUBLISHABLE_KEY="<your-sb_publishable-key>" \
TEST_USER_A_EMAIL="<test-user-a-email>" \
TEST_USER_A_PASSWORD="<test-user-a-password>" \
TEST_USER_B_EMAIL="<test-user-b-email>" \
TEST_USER_B_PASSWORD="<test-user-b-password>" \
AIRWISE_API_BASE_URL="https://airwise-api-ixcr.onrender.com" \
backend/.venv/bin/python backend/scripts/verify_live_rls.py
```
- **Success Looks Like:** `PASS: Live Supabase two-user RLS isolation verified.` (exit code `0`).
- **Error / Resolution:** Any assertion failure means either a table is missing RLS (`Step 5`) or `SUPABASE_PUBLISHABLE_KEY` / test user confirmation is incomplete.

## 20. Final Production Checklist
- [ ] All 6 tables in Supabase `xvwmvolauhtfslylvfmc` have `RLS Enabled` and verified policies.
- [ ] `consume_ai_daily_quota(integer)` RPC exists and is restricted to `authenticated` / `service_role`.
- [ ] Compromised OpenAI and OpenAQ keys revoked & rotated; fresh `OPENAI_API_KEY` stored only in Render `airwise-api`.
- [ ] `airwise-api` shows `API connected · v1.0.0` in browser via real `GET /api/v1/health`.
- [ ] Zero direct browser calls to Supabase PostgREST (`rest/v1`); all app data goes through FastAPI `/api/v1/me/*`.
- [ ] Two-user RLS test (`verify_live_rls.py`) passes with exit `0`.
- [ ] Guest mode remains fully functional without signing in.
