# AIRWISE — Step-by-Step User Connection & Deployment Guide

Follow these steps **in order**. Never paste secrets, passwords, or API keys into chat or commit them to Git.

## Restore the existing Render services

Use the services already linked to this repository: [`airwise-api`](https://airwise-api-ixcr.onrender.com/api/v1/health) and [`airwise-web`](https://airwise-web.onrender.com). In the [Render Dashboard](https://dashboard.render.com/), open each service's **Environment** page. An existing Blueprint sync ignores variables marked `sync: false`, so it cannot recover a missing value by itself.

### Latest production check — 2026-12-01

- The production Supabase Auth settings endpoint returned `external.email=true` and `external.google=false`. The Google button calls Supabase OAuth, but Supabase rejects it with `Unsupported provider: provider is not enabled`. This is a provider configuration issue, not a Render API outage. Google OAuth Client ID/Secret are not in the repository or frontend environment; complete the Google provider steps below in the existing Supabase and Google Cloud projects.
- The API health endpoint returns `200`, `status=ok`, and `readiness=ready`. The health response says Supabase and JWT verification are configured, but their connectivity is verified only on protected requests; this check was made in guest mode.
- The deployed frontend bundle contains the Supabase project URL and publishable key, but no Clerk publishable key. The app can use its Supabase Auth fallback; Clerk primary sign-in is not active or verified. To use Clerk, get the publishable key for the same Clerk instance as the backend issuer, set `VITE_CLERK_PUBLISHABLE_KEY` in `airwise-web → Environment`, and rebuild the static site. The Blueprint already declares this manual variable.
- OpenAQ v3 and CAMS forecast returned live data. NASA FIRMS authenticated and returned a valid empty result for the tested area; zero detections is not an authentication failure.
- CPCB/data.gov.in is configured but currently reports `network_error`; it did not reject the credentials. A direct one-row request from the local environment also timed out after 25 seconds, so CPCB authentication is still unverified. Do not rotate the key just because of a timeout. If Render reports the adapter as `disabled`, verify `AIRWISE_ENABLE_LIVE_CPCB=true`, `DATA_GOV_IN_API_KEY`, and `DATA_GOV_IN_RESOURCE_ID` in `airwise-api → Environment`; if it remains `network_error`, check data.gov.in availability/network reachability first.
- Open-Meteo weather context is enabled and returned a successful response in the latest bounded probe. No API key is required; retain the provider's terms and non-commercial confirmation.
- Nominatim is configured with the live AIRWISE user-agent in Render, and live Kochi search and reverse-geocode requests both succeeded. Local development now uses the same valid default user-agent.
- After exercising the live paths, source status showed 5 of 8 available (OpenAQ, CAMS, Open-Meteo weather, NASA FIRMS, Nominatim), CPCB unavailable (`network_error`), and IMD/OpenAI disabled for missing credentials.
- The IMD adapter is implemented and staged, including automatic JWT refresh and explicit Open-Meteo fallback. Its API key/account credentials are not configured in Render, and an IP-allowlisted egress address may be required. OpenAI explanations stay disabled until a replacement API key is configured; deterministic evidence-based explanations continue to work.
- Commit `e155548` is deployed. GitHub Actions run `46488624414` passed backend, frontend, and secret-scan jobs. Post-deployment requests verified the air summary, weather context, FIRMS, and Nominatim search/reverse routes. Health reached `ready` after a successful summary; readiness/source status can show `loading` or `degraded` in a cold process before its first successful provider request.
- The source-health panel reflects successful retrievals, not whether a key merely exists. Recheck it after using Explore and a place search.

| Service | Environment variables | Value source |
| --- | --- | --- |
| `airwise-api` | `OPENAQ_API_KEY`, `DATA_GOV_IN_API_KEY`, `NASA_FIRMS_MAP_KEY` | The matching authorized server credentials. |
| `airwise-api` | `DATA_GOV_IN_RESOURCE_ID`, `NASA_FIRMS_SOURCE` | The CPCB resource and allowlisted FIRMS product in the Blueprint. Verify the CPCB key can access the specified resource. |
| `airwise-api` | `IMD_API_KEY`, `IMD_API_EMAIL`, `IMD_API_PASSWORD` | Registered IMD API account. Keep all three as private environment values; the adapter obtains and refreshes the short-lived JWT automatically. |
| `airwise-api` | `SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY` | The Supabase project URL and public Data API key. |
| `airwise-api` | `CLERK_ISSUER_URL`, `CLERK_JWKS_URL`, `CLERK_AUTHORIZED_PARTIES` | The same Clerk instance as the frontend, with `https://airwise-web.onrender.com` as the frontend origin. |
| `airwise-api` | `SUPABASE_SERVICE_ROLE_KEY`, `CLERK_SECRET_KEY`, `CLERK_WEBHOOK_SIGNING_SECRET` | Dashboard values for server account deletion and webhook processing. |
| `airwise-web` | `VITE_CLERK_PUBLISHABLE_KEY`, `VITE_SUPABASE_PUBLISHABLE_KEY` | Public Clerk and Supabase keys. Supabase is the legacy sign-in fallback. |
| `airwise-web` | `VITE_API_BASE_URL`, `VITE_SUPABASE_URL` | The backend service URL and Supabase project URL. |

Save and deploy the backend environment changes. Rebuild and deploy the static site after changing any `VITE_*` value. Configure Clerk third-party trust in the existing Supabase project and set `role: authenticated` on Clerk session tokens. Inspect Supabase migration history and existing tables first; apply only migrations that are still pending, in this order:

1. `supabase/migrations/20261129000001_identity_history_schema.sql` (legacy Supabase Auth history tables and policies).
2. `supabase/migrations/20261130000001_v7_clerk_postgis_multi_source.sql` (PostGIS, Clerk text identity, and per-user saved places).
3. `supabase/migrations/20261130000002_clerk_account_persistence.sql` (Clerk-owned history, quota, and account persistence).
4. `supabase/migrations/20261130144519_revoke_unneeded_exec_on_auth_trigger.sql` (revoke direct RPC execution of the auth-user bootstrap trigger helper from `anon` and `authenticated`; applied to the linked production project).

Do not skip the PostGIS/Clerk migration or run a database reset. The linked project currently records the v7/PostGIS and Clerk-persistence migrations plus the trigger-function privilege hardening; the legacy identity-history tables exist with RLS enabled, but the baseline migration version is absent from remote migration history. Reconcile that ledger state before attempting to mark or reapply the baseline; do not replay it blindly.

## Configure the remaining providers

1. **OpenAI:** create a replacement key at [OpenAI API keys](https://platform.openai.com/api-keys), revoke any exposed/old key, then open [Render](https://dashboard.render.com/) → `airwise-api` → **Environment** and set `OPENAI_API_KEY`. The Blueprint already sets `OPENAI_CHAT_ENABLED=true` and `OPENAI_MODEL=gpt-5.4-mini`. Save/deploy. A test request to `/api/v1/assistant/explain` can incur API usage charges.
2. **CPCB / data.gov.in:** the Blueprint already enables the adapter and declares the dataset resource ID. Register or manage API access at [data.gov.in](https://www.data.gov.in/user/register); set `DATA_GOV_IN_API_KEY` privately in `airwise-api`. The latest failure was `network_error`, not a rejected key. Check Render logs and upstream reachability before replacing credentials; a key alone cannot fix a network timeout.
3. **IMD:** register at the [IMD API portal](https://api.imd.gov.in/public/index.php) and review its [API reference](https://api.imd.gov.in/public/api_reference.html) and [user guide](https://api.imd.gov.in/public/IMD_API_Portal_User_Guide.pdf). The production Blueprint enables `AIRWISE_ENABLE_IMD_WEATHER`; set `IMD_API_KEY`, `IMD_API_EMAIL`, and `IMD_API_PASSWORD` privately in `airwise-api → Environment`. The adapter refreshes the one-hour JWT and falls back explicitly to Open-Meteo if IMD fails. IMD binds its key to an IP; configure a stable allowlisted egress IP using [Render's outbound-IP options](https://render.com/docs/outbound-ip-addresses). Dedicated egress may cost extra; do not purchase it without authorization.
4. After saving the values and deploying, check [health](https://airwise-api-ixcr.onrender.com/api/v1/health), [source status](https://airwise-api-ixcr.onrender.com/api/v1/source-status), and [API docs](https://airwise-api-ixcr.onrender.com/docs). A provider is operational only after a successful authenticated request; `loading`, `empty`, `network_error`, and `disabled` are not equivalent states.

After deployment, use [health](https://airwise-api-ixcr.onrender.com/api/v1/health) to verify the API process. Open Today and Explore, select Delhi, submit a place search, and inspect the map and FIRMS layer. Check [source status](https://airwise-api-ixcr.onrender.com/api/v1/source-status) again after these requests. A verified empty result means the source responded successfully for that request. A timeout or missing credential has its own status and does not establish coverage. Sign in with two authorized test accounts to verify Saved Places visibility, reload persistence, and account isolation. Inspect Render logs using request IDs.

The steps below also cover initial setup for a separate instance.

---

## Step 1. GitHub CLI Authentication (Completed / Verify)
- **Command:** `gh auth status`
- **If ever logged out:** run `gh auth login`, choose `GitHub.com` → `HTTPS` → `Login with a web browser`.
- **Success check:** Shows `Logged in to github.com account hrakashchauhan` with `repo` and `workflow` scopes.

## Step 2. Repository Review & CI Checks
- **Repository:** `https://github.com/hrakashchauhan/airwise-challenge6` (private by default until competition submission).
- **Menu:** GitHub repository page → **Actions** tab → latest `AIRWISE CI` workflow run.
- **Success check:** `frontend` (`typecheck`, `test`, `build`, bundle secret scan), `backend` (`pytest` + OpenAPI parity + repo size < 9 MB), and `secret-scan` all show green checkmarks.
- **If it fails:** Open the failing job log on GitHub Actions and share the error text (never secret values) with AGY.

## Step 3. Render Account Connection & Blueprint Deployment (Backend + Frontend)
- **URL:** `https://dashboard.render.com/blueprints`
- **Page / Menu:** Click **New Blueprint Instance** → connect GitHub account `hrakashchauhan` → select `airwise-challenge6` (`main` branch, uses root `render.yaml`).
- **Services created (Free tier):**
  1. `airwise-api` (Python FastAPI web service)
  2. `airwise-web` (React/Vite static site)
- **Fields to enter during Blueprint setup (or immediately after first deploy under each service's *Environment* tab):**
  - On **`airwise-web` → Environment**:
    - `VITE_API_BASE_URL`: `https://<your-airwise-api>.onrender.com` (copy exact URL from `airwise-api` service header; no trailing slash)
    - `VITE_SUPABASE_URL`: `https://xvwmvolauhtfslylvfmc.supabase.co`
    - `VITE_SUPABASE_PUBLISHABLE_KEY`: your project's `sb_publishable_...` key from Supabase **Project Settings → API Keys**
  - On **`airwise-api` → Environment**:
    - `CORS_ORIGINS`: `https://<your-airwise-web>.onrender.com` (exact Render static site URL, no wildcard `*`)
- **Trigger rebuild after setting `VITE_*` variables:** On `airwise-web` → **Manual Deploy → Clear build cache & deploy**.
- **Success check:** `https://<your-airwise-api>.onrender.com/api/v1/health` returns `{"status":"ok","api_version":"1.0.0"}`, and `https://<your-airwise-web>.onrender.com` loads the AIRWISE dashboard with `API connected · v1.0.0`.
- **If it fails:** Check **Logs** on the failing Render service and confirm `CORS_ORIGINS` and `VITE_API_BASE_URL` match the exact `https://...onrender.com` URLs without trailing slashes.

## Step 4. Supabase CLI Authentication & Project Linking (Optional CLI Path)
- **Project Ref:** `xvwmvolauhtfslylvfmc` (`https://xvwmvolauhtfslylvfmc.supabase.co`)
- **Commands (official interactive login — never paste access tokens in chat):**
  ```bash
  npx supabase login
  npx supabase link --project-ref xvwmvolauhtfslylvfmc
  ```
- **Success check:** `npx supabase migration list` connects cleanly and shows remote migration history.

## Step 5. Production Migration Review & Execution
- **Dashboard URL:** `https://supabase.com/dashboard/project/xvwmvolauhtfslylvfmc/sql/new`
- **Pre-check:** Inspect **Table Editor** and migration history first. The baseline history tables may already exist; never rerun a migration that the project records as applied.
- **Apply only pending files, in order:** `20261129000001_identity_history_schema.sql`, `20261130000001_v7_clerk_postgis_multi_source.sql`, then `20261130000002_clerk_account_persistence.sql`.
- **Success check:** The intended migration versions appear in remote migration history; Clerk tables and `saved_places` exist, PostGIS is in the `extensions` schema, and each user-owned table has RLS enabled. Confirm the legacy baseline ledger entry is reconciled before claiming migration-history parity.
- **If a migration fails:** Stop, retain the SQL error text (without credentials), inspect what committed, and do **not** run `db reset` or replay a migration blindly.

## Step 6. Supabase Custom SMTP Setup (For Public Registration)
- **Dashboard URL:** `https://supabase.com/dashboard/project/xvwmvolauhtfslylvfmc/auth/smtp`
- **Recommended provider:** Resend (`https://resend.com`) with a verified domain, or keep Guest Mode active if you do not have a domain yet.
- **Fields:** Enable Custom SMTP → enter Resend SMTP host (`smtp.resend.com`), port (`465` or `587`), username (`resend`), SMTP password/API key (entered directly in Supabase Dashboard), and verified sender email.
- **Success check:** Test sign-up delivers a confirmation email to an external inbox.

## Step 7. Supabase Auth Redirect Configuration
- **Dashboard URL:** `https://supabase.com/dashboard/project/xvwmvolauhtfslylvfmc/auth/url-configuration`
- **Production Site URL:** `https://airwise-web.onrender.com`
- **Redirect URLs:** keep `http://localhost:5173` and `https://airwise-web.onrender.com`; add `http://localhost:5173/auth/callback*` and `https://airwise-web.onrender.com/auth/callback*` for the app's OAuth callback route and its `next` query parameter.
- **Success check:** Email confirmation and password reset links return to AIRWISE without invalid-redirect errors. After Google is enabled, the Google callback returns to `/auth/callback` and completes sign-in.

### Enable Google sign-in for the deployed app

The code is already wired to Supabase Google OAuth. The hosted Supabase provider must be enabled with Google OAuth credentials; Render environment variables cannot activate this provider.

1. In the [Google Auth Platform](https://console.cloud.google.com/auth/overview), configure the consent screen and create an OAuth client with application type **Web application**. Add `https://airwise-web.onrender.com` under **Authorized JavaScript origins**. If the consent screen is in Testing mode, add the Google account you will use as a test user.
2. Under **Authorized redirect URIs**, add `https://xvwmvolauhtfslylvfmc.supabase.co/auth/v1/callback`.
3. In [Supabase Authentication → Sign In / Providers](https://supabase.com/dashboard/project/xvwmvolauhtfslylvfmc/auth/providers), expand **Google**, turn it on, enter that OAuth client's **Client ID** and **Client Secret**, and save.
4. Confirm the Step 7 URL configuration includes the production callback allowlist entry. Do not put the Google client secret in Render, a `VITE_*` variable, or Git.
5. Verify `/auth/v1/settings` reports Google enabled, then click **Continue with Google** on `https://airwise-web.onrender.com/auth/login`. It should open Google's consent/sign-in page and return to AIRWISE.

## Step 8. Environment Variable Locations Summary
- **Local untracked files (gitignored):** root `.env` (for backend), `frontend/.env.local` (for frontend).
- **Render Dashboard:** `airwise-api → Environment` (server-side only) and `airwise-web → Environment` (public `VITE_*` only — **never** put `SUPABASE_SERVICE_ROLE_KEY`, DB password, `OPENAI_API_KEY`, or `OPENAQ_API_KEY` in `VITE_*` or `airwise-web`).

## Step 9. Secure API Key Rotation (Compromised Keys)
- **OpenAI:** `https://platform.openai.com/api-keys` — revoke any exposed/old project key; generate a new restricted key only if you want `OPENAI_CHAT_ENABLED=true` on `airwise-api` (with spend limit set at `https://platform.openai.com/usage`). Set `OPENAI_API_KEY` and the Blueprint's `OPENAI_MODEL=gpt-5.4-mini` only inside Render `airwise-api → Environment` or local `.env`.
- **OpenAQ:** `https://explore.openaq.org` — the adapter is enabled and currently verified in production. If the key was exposed, revoke/regenerate it in the OpenAQ dashboard, then replace `OPENAQ_API_KEY` in `airwise-api → Environment` and redeploy. Keep it server-side; never add it to a `VITE_*` variable.

## Step 10. Two-User RLS & Live Production Verification
1. Create two separate test accounts (`User A` and `User B`) in the deployed app (or Supabase Auth Users dashboard) and confirm both emails.
2. Run the live two-user RLS isolation check locally (passing credentials via temporary shell env vars, never committed):
   ```bash
   SUPABASE_URL="https://xvwmvolauhtfslylvfmc.supabase.co" \
   SUPABASE_PUBLISHABLE_KEY="<your-publishable-key>" \
   TEST_USER_A_EMAIL="<user-a>" TEST_USER_A_PASSWORD="<pass-a>" \
   TEST_USER_B_EMAIL="<user-b>" TEST_USER_B_PASSWORD="<pass-b>" \
   backend/.venv/bin/python backend/scripts/verify_live_rls.py
   ```
   Expected: `PASS: Live Supabase two-user RLS isolation verified.`
3. Verify in browser on `https://<your-airwise-web>.onrender.com`: guest mode, live Open-Meteo CAMS forecast + provenance, plan & indoor helper, sign-up/login/logout/password reset, saved checks/plans persistence after refresh, mobile viewport, and zero browser console errors.
