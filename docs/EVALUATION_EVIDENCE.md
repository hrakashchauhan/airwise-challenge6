# AIRWISE Evaluation Evidence

Observed on 2026-11-30. Environment: Windows 11, Python 3.12, Node 24.19.0.
These are observed checks, not simulated criterion scores.

| Criterion | Requirement | Implementation / symbol | Verification | Observed result | Proof level | Commit / limitation |
|---|---|---|---|---|---|---|
| Code Quality | Source/adapter/decision boundaries remain typed and maintainable | `backend/app/services/air_service.py`, `backend/app/services/recommendation_engine.py`, `frontend/src/app/AirContext.tsx`, `contracts/openapi.yaml` | Backend pytest, frontend Vitest, TypeScript, Vite build | 89 backend tests passed; 53 frontend tests passed; typecheck passed; build passed | Unit + integration + build | Commit `9c42daa`; Vite reports the existing lazy map chunk advisory |
| Security | JWT fail closed, user-owned resources, RLS, secret-free public bundle | `backend/app/security/auth.py`, `backend/app/services/supabase_store.py`, `supabase/migrations/` | Auth/ownership tests and secret/diff scan | JWT negative tests and account-switch tests pass; Google is disabled in the live Supabase provider settings | Static + mocked auth | Live two-account isolation remains BLOCKED until authorized test accounts/database migration verification |
| Efficiency | Bounded providers, coalescing and stale-cache behavior | `backend/app/adapters/base.py`, `backend/app/services/air_service.py`, `backend/app/services/recommendation_engine.py` | Slow-CPCB/OpenAQ concurrency tests and frontend production build | Slow CPCB does not block verified OpenAQ; build succeeds with lazy map chunks | Unit/integration + build | Live concurrent latency is not claimed from mocked tests |
| Testing | Core/failure/async user journeys run reproducibly | `backend/tests/`, `frontend/src/ui/App.test.tsx`, `frontend/src/ui/AccountAuth.test.tsx` | `pytest backend/tests -c backend/pyproject.toml -q`; `npm test`; `npm run typecheck`; `npm run build` | 89 backend and 53 frontend tests passed; build/typecheck passed | Unit + mocked integration + browser component journeys | One Starlette/httpx deprecation warning remains |
| Accessibility | Keyboard, status, mobile and chart/table alternatives | `frontend/src/app/AppShell.tsx`, `frontend/src/pages/TodayPage.tsx`, `frontend/src/components/TimeSeriesChart.tsx`, `frontend/src/ui/App.test.tsx` | Vitest journey and manual code review | 360/390/768/desktop behavior remains in tested source; keyboard and status journeys pass | Component/browser mock + static review | No unsupported WCAG 2.2 conformance claim |
| Problem Alignment | Context-aware plans keep station, forecast and missing evidence separate | `backend/app/services/recommendation_engine.py`, `backend/app/services/air_service.py`, `frontend/src/pages/PlanPage.tsx` | Persona/budget/conflict/no-data tests; live deployed API probes | Six personas and strict no-cost behavior pass; fresh 107.6 station precedence test passes over 47.5 CAMS; Delhi live CAMS returned 200 | Unit/integration + live provider/deployed API | Live CPCB/OpenAQ/Weather/FIRMS statuses remain as separately reported limitations |

## Live deployment observations

- Deployed API health: HTTP 200, `liveness=healthy`, `readiness=ready`.
- Pre-deploy Delhi summary probe: HTTP 200, `record_type=forecast`, provider `open_meteo_cams`, 45 km grid.
- Post-push warm Delhi summary probe: HTTP 200, `record_type=observation`, provider `openaq_v3`; the CAMS process was still `loading`/readiness `degraded` at that instant. This is retained as cold-process evidence, not as a claim that CAMS was unavailable overall.
- GitHub `AIRWISE CI` for commit `6b0dca6`: success.
- Deployed source status: CAMS available; CPCB/OpenAQ/FIRMS/Nominatim process states remain loading or unverified until a successful live request; weather remains loading; IMD and OpenAI disabled.
- Deployed frontend root: HTTP 200.
- Live Supabase public auth settings: email enabled, Google disabled.

## Known limitations and blocked external checks

- Database: live protected-request connectivity is not equivalent to live two-user RLS verification.
- CPCB: network state was observed as unavailable; authentication is not inferred from key presence.
- Open-Meteo weather: live 429 state requires quota-aware behavior, not aggressive retry.
- Runtime AI: disabled; deterministic explanations remain operational.
- Clerk/Supabase: one supported auth path must be configured and allowlisted before account cutover claims.
- Presentation: update only from these observed results; do not add a simulated score or award.
