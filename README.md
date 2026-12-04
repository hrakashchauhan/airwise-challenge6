# AIRWISE — Climate & Clean Energy

AIRWISE is an India-first CleanTech decision assistant that turns source-attributed ambient air information into practical, routine- and budget-aware daily choices. It supports climate adaptation and feasible source-reduction behaviors without claiming that the app measured personal exposure, health outcomes, emissions reductions, or decarbonization.

**Team:** AIRWISE · **Participant:** Akash · **Team size:** solo · **Vertical:** Climate & Clean Energy (CleanTech).

| Try / inspect | Link |
|---|---|
| Deployed guest app | [airwise-web.onrender.com](https://airwise-web.onrender.com) |
| Deployed API | [API v1](https://airwise-api-ixcr.onrender.com/api/v1) · [Health](https://airwise-api-ixcr.onrender.com/api/v1/health) · [OpenAPI docs](https://airwise-api-ixcr.onrender.com/docs) |
| Demo video | [AIRWISE prototype walkthrough](https://drive.google.com/file/d/1fnIb0UZzoNXAwLUn-fJLViGr600Nk9FI/view?usp=sharing) |
| Source repository | [github.com/hrakashchauhan/airwise-challenge6](https://github.com/hrakashchauhan/airwise-challenge6) |
| Android app | **[Download AIRWISE universal APK](https://github.com/hrakashchauhan/airwise-challenge6/raw/main/downloads/AIRWISE-Android-universal-v1.0.0.apk)** · [installation and compatibility guide](DOWNLOAD.md) |
| Evidence ledger | [docs/EVALUATION_EVIDENCE.md](docs/EVALUATION_EVIDENCE.md) |

**Judge route (guest-first):** open Today without signing in, use the preset Delhi city (or choose another covered Indian city), inspect the station/model source and time, then open Daily Plan and choose a persona, routine and budget. Explore shows station locations and readings separately; Trends has an accessible table alternative. If providers are cold, unavailable or have no coverage, AIRWISE shows an explicit status and general preparedness instead of fabricated readings.

**Engineering target:** all six published criteria are tracked below. This is an evidence ledger, not an evaluator score or a guarantee of qualification; live security and provider blockers remain explicit.

## Problem and supported personas

People must decide what to do while keeping school, work, travel, cooking, mobility, time and cost constraints. A reading alone does not explain whether it is a ground-station observation or a coarse model forecast, how current it is, whether the station represents the user's location, or how indoor smoke changes the decision.

The six API/UI personas are `resident`, `student_commuter`, `outdoor_worker`, `caregiver`, `household_cook` and `older_adult`.

| Walkthrough | Context AIRWISE accepts | Actual plan fields returned |
|---|---|---|
| Caregiver | `caregiver`, school/caregiving routine, child-protection goal, household combustion/visible-smoke/ventilation constraints, and selected budget | `title`, `why`, `timing`, `effort`, `cost_band`, `priority`, `evidence_ids`, `relevant_pollutant_or_condition`, `data_source_ref`, `limitations` |
| Outdoor worker | `outdoor_worker`, outdoor-work/commute routine, fixed-shift constraints represented by the chosen routine/time, and a strict no-cost budget | Same fields; no-cost filtering excludes paid equipment and advice does not assume the worker can stop work |
| Commuter | `student_commuter`, commute/school routine, optional safe-commute goal, and selected budget | Same fields; recommendations do not claim a clean route or route-level exposure ranking |

All six personas share deterministic rules and a strict budget filter. See [the persona and plan schemas](backend/app/schemas/api.py) and [recommendation engine](backend/app/services/recommendation_engine.py).

## Approach and decision logic

```mermaid
flowchart LR
  U[Manual city or optional coarse location<br/>persona, routine, budget, indoor context] --> API[React client → FastAPI /api/v1]
  API --> ST[Ground-station adapters<br/>CPCB OGD and OpenAQ]
  API --> CAMS[CAMS regional model forecast]
  API --> WX[Separate weather context]
  API --> FIRMS[Optional satellite fire context]
  ST --> V[Validate source, time, unit, quality, coverage]
  CAMS --> V
  WX --> V
  FIRMS --> V
  V --> RULES[Deterministic, evidence-linked ranking]
  RULES --> OUT[Actions with rationale, timing, effort, cost, priority and limits]
  OUT --> UI[Accessible Today / Daily Plan / Explore / Trends]
  AUTH[Supabase Auth or configured Clerk] --> DB[Supabase Postgres / RLS]
  UI --> AUTH
```

### Evidence precedence and recommendations

- `/api/v1/air/summary` prefers an eligible fresh station observation when one is available; otherwise it returns a verified CAMS forecast. `/api/v1/air/forecast` remains a separate model time series. `/api/v1/air-quality/current` returns ground observations and model/weather context in separate fields.
- When a fresh station and model disagree, AIRWISE preserves the station and forecast as different record types, reports both values/periods and limitations, and does not use a lower model value to declare conditions safe. Incompatible averaging periods are not treated as equivalent.
- Stale, partial, suspect, invalid, missing, unavailable and test-only demo states are not silently converted to current readings. Missing is not zero. A nearby station is not exact personal or indoor exposure.
- Rules rank actions from supported pollutants plus the selected persona, routine, goals, time and budget. Ranking is deterministic; unknown evidence IDs are rejected. Each action includes its rationale, timing, effort, cost band, priority, evidence IDs, relevant condition, source basis and limitations.
- AIRWISE distinguishes **personal exposure-reduction choices** from **source/emissions-reduction choices**. Feasible examples include avoiding waste burning or unnecessary idling, considering transit/carpooling when practical, and lower-smoke cooking practices. These are behavior options, not measured reductions; no numeric CO₂e, PM or health benefit is claimed.
- Indoor-air guidance considers outdoor evidence alongside cooking/combustion, visible smoke and ventilation constraints. It does not blindly advise everyone to open or close windows.
- Runtime AI is optional and limited to grounded explanations; deterministic rules—not an LLM—select actions. The Render Blueprint enables the Responses API with `gpt-5.4-mini`, but it remains unavailable until the private backend `OPENAI_API_KEY` is configured and a request succeeds. AI-assisted development is not product runtime AI.

## How it works

## Six-criterion evidence matrix

Observed **1 December 2026** on Windows 11 / Python 3.12 / Node 24.19.0, commit `e155548`. Backend tests **93 passed**, frontend tests **54 passed**, typecheck and production build passed; GitHub Actions run [`46488624414`](https://github.com/hrakashchauhan/airwise-challenge6/actions/runs/46488624414) passed backend, frontend and secret-scan jobs. These are engineering checks, not a scored evaluation.

| Criterion | Implementation evidence | Verification and observed result |
|---|---|---|
| Code Quality | [Typed API schemas](backend/app/schemas/api.py), [provider boundaries](backend/app/adapters/), [decision engine](backend/app/services/recommendation_engine.py) | Backend tests **93 passed**; frontend tests **54 passed**; TypeScript check and production build passed on the code commit. |
| Security | [JWT validation](backend/app/security/auth.py), [user-scoped store](backend/app/services/supabase_store.py), migrations in `supabase/migrations/` | Auth/ownership tests pass and Google button defaults off. **Live two-account RLS, migration-history and provider configuration checks remain blocked/unverified.** |
| Efficiency | [Bounded caches/timeouts](backend/app/adapters/base.py), [provider fanout](backend/app/services/air_service.py) | Full backend suite includes timeout/cache/concurrency regressions; frontend build passes. No production latency or load benchmark is claimed. |
| Testing | `backend/tests/`, [frontend journeys](frontend/src/ui/App.test.tsx), [auth tests](frontend/src/ui/AccountAuth.test.tsx) | `pytest backend/tests -c backend/pyproject.toml -q`: **93 passed**; `npm test`: **54 passed**; `npm run typecheck`, `npm run build` and GitHub Actions run `46488624414`: passed. |
| Accessibility | [app navigation](frontend/src/app/AppShell.tsx), [trends chart/table](frontend/src/components/TimeSeriesChart.tsx), [journey tests](frontend/src/ui/App.test.tsx) | Keyboard navigation, status announcements and table alternatives have component coverage. **No formal WCAG conformance or full viewport audit is claimed.** |
| Problem Statement Alignment | [source precedence](backend/app/services/air_service.py), [persona/budget rules](backend/app/services/recommendation_engine.py), [Daily Plan](frontend/src/pages/PlanPage.tsx) | Conflict, missing-data, persona and budget regressions pass; latest live Delhi probe verified five providers available, CPCB unavailable, and IMD/OpenAI disabled. |

More detail, proof levels, limitations and the exact live snapshot are in [docs/EVALUATION_EVIDENCE.md](docs/EVALUATION_EVIDENCE.md). The score target is not represented as a result.

### Main routes

| User task | Route |
|---|---|
| Today / source-attributed summary | `/` |
| Explore stations, map and submitted place search | `/explore` |
| Persona, routine, budget and indoor decision helper | `/plan` |
| Forecast history and accessible table | `/trends` |
| Browser/device places | `/saved` |
| Curated learning evidence | `/learning` |
| Settings and account state | `/settings` |
| API health and sanitized source status | `/api/v1/health`, `/api/v1/source-status` |
| Summary, forecast, current multi-source view, plan | `/api/v1/air/summary`, `/api/v1/air/forecast`, `/api/v1/air-quality/current`, `POST /api/v1/plan` |
| Optional grounded explanation | `POST /api/v1/assistant/message`, `POST /api/v1/assistant/explain` |
| Map, station, places and context endpoints | `/api/v1/map/*`, `/api/v1/stations/*`, `/api/v1/places/*`, `/api/v1/context/*`, `/api/v1/coverage` |
| Authenticated profile/history endpoints | `/api/v1/me/*` (verified token required) |

The [OpenAPI contract](contracts/openapi.yaml) is the source of truth for request and response schemas. Contract-parity tests verify that the backend registers every contracted operation; protected `/api/v1/me/*` operations still require a verified managed-auth token, and provider outages remain explicit rather than being filled with invented data. The app is a React + TypeScript + Vite frontend, a FastAPI backend, separate provider adapters and deterministic rules. Optional account data is stored through Supabase PostgREST with the caller's verified JWT and RLS; guest checks and places can remain on the device. Provider credentials stay on the backend. The frontend `VITE_*` values are public build-time configuration, never a place for server secrets.

### Provider state observed

Provider state is process-local and can change after a cold start, a rate limit or a subsequent request. These are observed API probes on **1 December 2026**, not availability guarantees. “Available” means a request succeeded during the probe; “loading” means no verified request yet; an empty valid response is not a failure.

| Provider / data class | Observed state and limit | Relevant backend environment names |
|---|---|---|
| OpenAQ v3 — station metadata and sensor measurements | **Available** in the warm Delhi probe; current summary returned a timestamped station observation. Coverage and station representativeness vary. Not official CPCB AQI. | `AIRWISE_ENABLE_OPENAQ`, `OPENAQ_API_KEY` |
| CPCB OGD — official feed records when reachable | **Unavailable (`network_error`)** in the latest deployed request. A separate bounded local request also timed out; neither probe received an authentication rejection, so the key is not verified. | `AIRWISE_ENABLE_LIVE_CPCB`, `DATA_GOV_IN_API_KEY`, `DATA_GOV_IN_RESOURCE_ID` |
| Open-Meteo / CAMS Global — model forecast | **Available** in the warm probe. Coarse regional model (about 45 km grid; source metadata reports a 3-hour base time step), not a station or street-level observation. | `AIRWISE_ENABLE_CAMS_FORECAST`, `AIRWISE_OPEN_METEO_NON_COMMERCIAL_CONFIRMED` |
| Open-Meteo — meteorological context | **Available** after an explicit live Delhi request; separate weather product, subject to provider quota/terms. A previous 429 was observed; availability is not assumed. | `AIRWISE_ENABLE_OPEN_METEO_WEATHER`, `AIRWISE_OPEN_METEO_NON_COMMERCIAL_CONFIRMED` |
| NASA FIRMS — satellite thermal detections | **Available; empty result** after an explicit Delhi-area request (0 detections returned). This does not establish that no fires or pollution exist, and does not imply causality. | `AIRWISE_ENABLE_FIRMS_FIRE`, `NASA_FIRMS_MAP_KEY`, `NASA_FIRMS_SOURCE` |
| Nominatim — submitted place search/reverse lookup | **Available** in the warm probe; subject to the public service usage policy and required OpenStreetMap attribution. | `GEOCODER_PROVIDER`, `GEOCODER_BASE_URL`, `GEOCODER_USER_AGENT` |
| IMD weather — current station weather context | Adapter is implemented and staged; it remains **disabled until registered IMD credentials are supplied**. It refreshes the documented short-lived JWT, chooses a nearby reporting station, and explicitly falls back to Open-Meteo when unavailable. The IMD API key is IP-bound; Render may require dedicated outbound IP configuration. | `AIRWISE_ENABLE_IMD_WEATHER`, `IMD_API_KEY`, `IMD_API_EMAIL`, `IMD_API_PASSWORD` |
| OpenAI Responses — optional grounded explanation only | **Disabled: deployment key is missing**; Render is configured for `gpt-5.4-mini`. Deterministic explanations remain available until a rotated key is added privately and a request succeeds. | `OPENAI_CHAT_ENABLED`, `OPENAI_API_KEY`, `OPENAI_MODEL` |

Post-deployment probes verified successful health, air-summary, weather-context, FIRMS, Nominatim search/reverse and source-status requests. Across the bounded checks, **five providers returned verified responses** (OpenAQ, CAMS, Open-Meteo weather, NASA FIRMS—valid empty—and Nominatim); CPCB reported `network_error`; IMD and OpenAI remain disabled because credentials are missing. The IMD adapter is deployed with its Render flag on, but an IMD live request requires registered credentials and an allowed egress IP. Health returned `ready` after a successful CAMS-backed air summary; health and source status are process-local, so a cold process can temporarily report `degraded`/`loading` before its first successful provider request. Check [`GET /api/v1/source-status`](https://airwise-api-ixcr.onrender.com/api/v1/source-status) for the current sanitized process state. Never treat a configured key as proof that a provider authenticated or returned usable data.

### Source and provider references

- [OpenAQ API documentation](https://docs.openaq.org/)
- [Open-Meteo Air Quality API and CAMS model information](https://open-meteo.com/en/docs/air-quality-api)
- [Open-Meteo weather API](https://open-meteo.com/en/docs)
- [India data.gov.in CPCB dataset catalogue](https://www.data.gov.in/resource/real-time-air-quality-index-various-locations)
- [NASA FIRMS](https://firms.modaps.eosdis.nasa.gov/)
- [Nominatim usage policy](https://operations.osmfoundation.org/policies/nominatim/) and [OpenStreetMap attribution](https://www.openstreetmap.org/copyright)
- [OpenAI GPT-5.4 mini model and Responses API support](https://developers.openai.com/api/docs/models/gpt-5.4-mini)

## Assumptions, limitations and future work

- A nearby station measures at that station; it does not measure a user's personal dose, home, classroom or workplace.
- CAMS is a coarse grid forecast. It cannot resolve a street, route, room or individual exposure, and is not CPCB AQI.
- Satellite fire detections are thermal observations, not pollutant measurements or proof of local causation.
- No value is inferred when a source is missing. Station averages, units and model steps may not be comparable.
- AIRWISE does not diagnose, treat, prescribe medication, calculate personal disease risk, guarantee that activity is safe, or estimate measured carbon savings.
- Provider coverage, licensing, availability, free-tier quotas and hosting behavior can change. Open-Meteo terms must be rechecked for the intended use; free hosting does not imply a service-level guarantee.
- Account persistence depends on managed Auth configuration, applied migrations, working RLS and provider allowlists. Live two-account isolation has not been verified.
- **Proposed, not deployed:** an Indore pilot could evaluate task success, decision usability, coverage, action feasibility, latency and privacy incidents with consent. No partnership, adoption or outcome is claimed.

## Quick start (Windows PowerShell)

**Runtime evidence:** backend declares Python `>=3.11` in `backend/pyproject.toml`; Render pins Python 3.12.8 and CI tests Python 3.12. CI uses Node 22; the project does not declare a narrower `engines` range. Dependencies are in `backend/requirements.txt`, `frontend/package.json` and `frontend/package-lock.json`.

1. Install Python 3.12, Node 22 and Git. From the repository root:

   ```powershell
   Copy-Item .env.example .env
   Copy-Item frontend\.env.example frontend\.env.local
   py -3.12 -m venv backend\.venv
   .\backend\.venv\Scripts\python -m pip install -r backend\requirements.txt
   Set-Location frontend
   npm ci
   Set-Location ..
   ```

2. Start the API (PowerShell window 1):

   ```powershell
   .\backend\.venv\Scripts\python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
   ```

   Health: <http://127.0.0.1:8000/api/v1/health> · OpenAPI docs: <http://127.0.0.1:8000/docs>.

3. Start the web app (PowerShell window 2):

   ```powershell
   Set-Location frontend
   npm run dev -- --host 127.0.0.1 --port 5173
   ```

   Open <http://127.0.0.1:5173>. Guest mode does not require an account or paid AI key. With the checked-in sample defaults, optional live feeds may be disabled; the app must show unavailable states rather than invent values. CAMS can be enabled only after confirming current provider terms: set `AIRWISE_ENABLE_CAMS_FORECAST=true` and `AIRWISE_OPEN_METEO_NON_COMMERCIAL_CONFIRMED=true` in the ignored repository `.env` only when applicable.

The backend loads the ignored repository-root `.env` independent of working directory. Frontend local configuration is in ignored `frontend/.env.local`; the template uses `VITE_API_BASE_URL=http://localhost:8000` and `VITE_DATA_MODE=live`. The API client adds `/api/v1` to its base URL. `VITE_SUPABASE_URL`, `VITE_SUPABASE_PUBLISHABLE_KEY` and `VITE_CLERK_PUBLISHABLE_KEY` are public build values; all provider/service-role/OpenAI secrets are backend-only. Keep `.env` and `.env.local` untracked.

## Tests and CI

From the repository root:

```powershell
.\backend\.venv\Scripts\python -m pytest backend\tests -c backend\pyproject.toml -q
Set-Location frontend
npm ci
npm run typecheck
npm test
npm run build
```

GitHub Actions uses Python 3.12 and Node 22 and runs backend tests/OpenAPI parity, frontend install/typecheck/tests/build, frontend bundle scanning and `ops/check_submission_size.py`. The latest local rerun passed **90 backend tests**; the frontend suite passed **54 tests**. GitHub Actions run `46479838298` passed secret scan, backend and frontend jobs for commit `720f9d0`. The build has a non-blocking warning for the lazy MapLibre chunk; do not treat a successful build as a bundle-performance benchmark.

Tests use controlled fixtures/mocks and are not live-provider proof. Live probes use only documented public endpoints and authorized existing configuration, one small request at a time; avoid repeated polling or load tests. A proper persistence release check requires two authorized test accounts: create a record as A, attempt list/read/update/delete as B, verify anonymous denial, then verify refresh/logout/account-switch behavior. Static or mocked tests do not establish live RLS isolation.

## Security and privacy

- Guest access remains available. The deployed Supabase project was observed with email enabled and Google disabled. The Google OAuth button is now hidden by default and appears only when the static build explicitly sets `VITE_SUPABASE_GOOGLE_ENABLED=true`; set that only after the provider and redirect allowlist are configured. Clerk UI is used only when `VITE_CLERK_PUBLISHABLE_KEY` is configured. Do not treat either provider configuration as proof of end-to-end account readiness.
- The backend validates signed JWTs against configured JWKS/issuer, expiry, allowed algorithms, audience where applicable and the `authenticated` database role; owner IDs come from verified subjects. Supabase requests forward the user's JWT rather than using a service-role key for normal user data. See [backend auth](backend/app/security/auth.py) and [user data store](backend/app/services/supabase_store.py).
- Migrations under `supabase/migrations/` define identity/history and Clerk persistence. Review current Supabase migration history and policies before applying; do not replay the baseline or run a production migration blindly. Live two-account RLS, OAuth provider configuration and recovery delivery remain external checks.
- API/provider secrets and `SUPABASE_SERVICE_ROLE_KEY` belong only in the backend host's private environment. `VITE_*` values are public. `.env` and `frontend/.env.local` are ignored. Logs should not contain provider keys, raw authorization headers or precise private locations.
- Coordinates are requested only after an explicit browser action or chosen manually; device location/history behavior is described in the UI. Saved account data requires Auth + database/RLS provisioning; guest local data remains browser-local.
- Rate/body/provider limits and bounded external timeouts are configured in `backend/app/config.py`. This project does not claim blanket security, privacy-law or WCAG certification.

## Deployment, support and eligibility

The [Render Blueprint](render.yaml) declares two existing services: `airwise-api` (FastAPI) and `airwise-web` (Vite static site with SPA rewrite). Backend CORS is restricted with `CORS_ORIGINS`; public API and web addresses are listed above. Blueprint deploys are gated by passing checks. Backend keys are private Render environment values; frontend `VITE_*` values are embedded in the public build. Changing a static-site public value requires rebuilding/redeploying the frontend. Roll back through the relevant Render service's previous successful deploy; verify health and a guest journey afterward.

Provider terms and attribution apply independently of hosting tier. The app identifies the source and data kind, links to provider documentation, and keeps station observations, forecasts, weather and FIRMS detections separate. For managed environment setup see [coordination/USER_CONNECTION_GUIDE.md](coordination/USER_CONNECTION_GUIDE.md).

The deployment reports 5/8 listed external providers available in the latest bounded probe. **8/8 requires external configuration:** CPCB's data.gov.in connection is returning `network_error`; IMD needs its registered API key/account credentials and an allowed egress IP; OpenAI needs a newly rotated key entered privately in the Render `airwise-api` environment before the configured model can run. Never paste an API key into chat, commit it, or put it in a `VITE_*` variable. The assistant forwards the user's question and minimized air/evidence context to OpenAI with response storage disabled, so use only with authorization and account billing enabled. See the [provider connection guide](coordination/USER_CONNECTION_GUIDE.md) for exact steps. Separately, the repository is public and the GitHub-reported size is below 10 MB, but the current remote has both `main` and `agent/backend-core-api`; the Build 2036 acceptance matrix requires exactly one remote branch and new-repository/reuse eligibility has not been confirmed. No branch was deleted or history rewritten. Therefore competition eligibility is **not certified**; obtain organizer confirmation before creating or exporting a submission repository. No portal submission has been made.
