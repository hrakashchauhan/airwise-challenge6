# AIRWISE Frontend Status & Verification Report

**Updated:** 2026-11-29T15:40:00Z
**Owner:** Antigravity (Full-Stack Execution)

> **Superseded live-state note (2026-11-30):** This historical report predates the recovery commits. The current deployed frontend still serves the pre-recovery asset hash and must be redeployed from `main`; local typecheck, 46 tests, and production build pass. See `AIRWISE_EXECUTION_STATUS.md` for authoritative current evidence.

---

## 1. Architectural Migration Completed
- **Removed direct Supabase PostgREST queries** from `frontend/src/supabase.ts` and `frontend/src/ui/App.tsx`.
- **Supabase JS client** (`frontend/src/supabase.ts`) now handles ONLY Supabase Auth (`signUp`, `signInWithPassword`, `resetPasswordForEmail`, `updateUser`, `signOut`, `getSession`, `refreshSession`, `onAuthStateChange`).
- **FastAPI API client** (`frontend/src/api.ts`) now owns all application-data operations (`api.me.*` calling `/api/v1/me/*` with `Authorization: Bearer <token>` and automatic single refresh retry on `401`).
- **Timeout & retry budgets:** Updated from `9s` to `30s` (GET/health), `35s` (assistant), and `25s` (authenticated writes) to accommodate Render free-tier cold starts (~25s observed).
- **Truthful health badge:** `App.tsx` initializes live status as `'Checking AIRWISE API…'` and shows `'API connected · v1.0.0'` ONLY after a real `GET /api/v1/health` `200` response with `status === 'ok'`.
- **History Reports UI:** Added `7 days` / `30 days` report panel in the `History` tab backed by `/api/v1/me/reports/weekly` and `/api/v1/me/reports/monthly`.

---

## 2. Verification Results
- `cd frontend && npm run typecheck` -> Exit `0`
- `cd frontend && npm test` -> Exit `0` (**2 passed test files, 13 passed tests**, 0 failures, 0 skips)
- `cd frontend && npm run build` -> Exit `0` (`dist/index.html`, `dist/assets/*.css`, `dist/assets/*.js`)
- Production bundle secret scan (`grep -rnE "sk-proj|service_role|OPENAI_API_KEY|OPENAQ_API_KEY" dist/`) -> Clean (`BUNDLE_SECRET_SCAN_CLEAN`)

---

## 3. Live Deployment Status
- `https://airwise-web.onrender.com`: `COMPLETE AND VERIFIED` for guest mode + live CAMS forecast (`HTTP 200`).
- Authenticated FastAPI flows & 7/30-day cloud reports on Render: `IMPLEMENTED BUT NOT VERIFIED` in production (code verified locally with mocked Fetch/Auth; production verification awaits merging/deploying `agent/backend-core-api`, Supabase migration approval, and `VITE_SUPABASE_PUBLISHABLE_KEY` / `SUPABASE_PUBLISHABLE_KEY` setup).
