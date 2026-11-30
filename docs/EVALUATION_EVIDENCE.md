# AIRWISE Evaluation Evidence

Observed **30 November 2026** on Windows 11, Python 3.12 and Node 24.19.0. Backend tests were rerun after staging the OpenAI readiness guard; GitHub Actions is pending for these changes. Evidence is factual and does not imply a contest score.

| Criterion | Requirement and implementation evidence | Verification and observed result | Gate / limitation |
|---|---|---|---|
| Code Quality | Typed API schemas in `backend/app/schemas/api.py`; provider adapters under `backend/app/adapters/`; air decision logic in `backend/app/services/air_service.py` and `backend/app/services/recommendation_engine.py`; frontend `frontend/src/app/AirContext.tsx`; OpenAPI contract parity | Backend tests **90 passed**; frontend tests **54 passed**; `npm run typecheck` passed; `npm run build` passed on the preceding code commit | **PASS for these checks.** Vite reports a non-blocking MapLibre chunk over 500 kB. |
| Security | JWT validation in `backend/app/security/auth.py`; ownership-scoped account storage in `backend/app/services/supabase_store.py`; database policies/migrations under `supabase/migrations/`; Google OAuth build flag defaults false | Automated authentication/ownership tests pass; live Supabase settings showed email enabled and Google disabled | **PARTIAL.** No authorized two-account live RLS test, current migration-ledger verification or account recovery delivery check. |
| Efficiency | Bounded timeouts, cache, stale handling and coalescing in `backend/app/adapters/base.py`; bounded provider fanout in `backend/app/services/air_service.py` | Backend suite includes delayed-provider, cache and concurrency regressions; frontend production build passed | **PARTIAL.** No production latency distribution, concurrent load benchmark or comparative bundle benchmark was run. |
| Testing | `backend/tests/`, `frontend/src/ui/App.test.tsx`, `frontend/src/ui/AccountAuth.test.tsx` | `.\backend\.venv\Scripts\python.exe -m pytest backend\tests -c backend\pyproject.toml -q`: **90 passed**. `npm test`: **54 passed**. `npm run typecheck`: passed. `npm run build`: passed on the preceding code commit. | **PENDING CI for these changes.** Backend emitted one Starlette/httpx deprecation warning; prior GitHub Actions emitted non-blocking Node.js 20 deprecation annotations. |
| Accessibility | App navigation in `frontend/src/app/AppShell.tsx`; status/source information in Today; chart/table alternative in `frontend/src/components/TimeSeriesChart.tsx`; component journeys in `frontend/src/ui/App.test.tsx` | Tests cover keyboard completion, mobile navigation, status announcements and chart/table access | **PARTIAL.** No full viewport audit or formal WCAG conformance/third-party scan is claimed. |
| Problem Statement Alignment | Evidence precedence in `backend/app/services/air_service.py`; persona/budget selection in `backend/app/services/recommendation_engine.py`; Daily Plan UI in `frontend/src/pages/PlanPage.tsx` | Automated tests cover conflicting station/model values, missing data, personas and budget. Live Delhi probes verified OpenAQ, CAMS, weather, FIRMS and geocoder requests. | **PARTIAL.** Five of eight listed providers operational in the latest probe; CPCB degraded and IMD/OpenAI disabled. Personal exposure and measured impact are not claimed. |

## Live deployment observations

All provider requests were bounded, one-off checks to documented public endpoints for Delhi on 30 November 2026. Provider health is process-local and can reset on a cold start.

| Provider | Latest observed state | Evidence / limitation |
|---|---|---|
| OpenAQ v3 | **Available** | Deployed source status recorded a verified success and six supported latest sensor readings. |
| CAMS Global forecast | **Available** | Deployed `/api/v1/air/summary` and forecast checks returned a live model response; regional grid, not a station. |
| Open-Meteo weather | **Available** | `/api/v1/context/weather` returned a fresh response for Delhi. This is separate meteorological context. |
| NASA FIRMS | **Available (empty)** | `/api/v1/context/fires` succeeded and returned zero detections in the requested area/time window. Empty is not evidence that fires or pollution are absent. |
| Nominatim geocoder | **Available** | Deployed reverse-lookup status was successful. |
| CPCB / data.gov.in | **Degraded (`network_error`)** | Deployed request had no successful retrieval. A separate local request using existing configured values timed out at both configured retries and one bounded 25-second attempt; authentication was not rejected or verified. |
| IMD weather | **Disabled / unsupported** | No approved adapter is active in this deployment and no token is configured. Open-Meteo is not IMD. |
| OpenAI Responses | **Disabled pending secret** | Render is configured with `OPENAI_CHAT_ENABLED=true` and `OPENAI_MODEL=gpt-5.4-mini`; `OPENAI_API_KEY` is not present in the supplied environment. No runtime AI request was made. |

The resulting observed count was **5 operational, 1 degraded, 2 disabled**. The deployed API health endpoint returned HTTP 200 with `liveness=healthy` and `readiness=ready`; this process-level state does not guarantee every optional provider works. The current sanitized status can be checked at [`GET /api/v1/source-status`](https://airwise-api-ixcr.onrender.com/api/v1/source-status).

Additional observations:

- GitHub `AIRWISE CI` run `46476297212` passed `secret-scan`, backend and frontend jobs for `6f4a79b`; the OpenAI configuration guard and Blueprint update are pending.
- Deployed frontend root returned HTTP 200.
- Supabase public auth settings were observed with email enabled and Google disabled. The live two-user isolation and migration state remain unverified.
- GitHub About metadata points to the deployed guest app and describes the Climate & Clean Energy / CleanTech vertical.

## Blockers and release-gate status

- **8/8 providers is not verified or currently attainable from the existing configuration.** CPCB is timing out; IMD has no active approved adapter or token; OpenAI still requires its private API key.
- OpenAI activation is staged for `gpt-5.4-mini`, whose official model page lists Responses API support. Add the key only to the private Render backend environment; do not provide it in chat or commit it. The bounded validation request has not been made because the key is missing.
- Do not mark the CPCB credential authenticated merely because it exists in a local environment; no successful or rejected-auth response was observed.
- Live protected-request connectivity is not equivalent to a two-user RLS check. Verify the migration ledger before any production migration; do not replay existing migrations.
- The remote repository has both `main` and `agent/backend-core-api`; the acceptance matrix requires one remote branch and new-repository/reuse eligibility is not confirmed. No branch was deleted or history rewritten.
- The demo's anonymous playback, portal submission and organizer eligibility confirmation have not been verified. No portal submission was made.
- No evaluation score, emissions reduction, health outcome, WCAG certification, service-level guarantee or qualification claim is made.

## Reproducible local checks

```powershell
.\backend\.venv\Scripts\python.exe -m pytest backend\tests -c backend\pyproject.toml -q
Set-Location frontend
npm test
npm run typecheck
npm run build
```

Tests use controlled fixtures/mocks unless a live endpoint is explicitly described above. Keep provider credentials out of terminal captures, logs, screenshots, tracked files and frontend bundles.
