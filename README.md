# AIRWISE — India-First Urban Air Quality Decision Assistant

AIRWISE helps residents, students/commuters, outdoor workers, caregivers, household cooks, and older adults translate source-attributed ambient air-quality context into practical daily actions. It keeps station observations, model forecasts, stale cache responses, and unavailable states distinct.

## About

AIRWISE is an India-first environmental intelligence product for understanding local air quality. It brings verified nearby monitor readings, clearly separated CAMS forecasts and weather context, satellite fire detections, location search, and practical daily guidance into a map-centred experience. Every reading carries its source and time; limited coverage, stale measurements, and unavailable providers are shown explicitly rather than filled with invented values.

- **Try the guest preview:** [airwise-web.onrender.com](https://airwise-web.onrender.com)
- **API base URL:** [airwise-api-ixcr.onrender.com/api/v1](https://airwise-api-ixcr.onrender.com/api/v1)
- **API health:** [airwise-api-ixcr.onrender.com/api/v1/health](https://airwise-api-ixcr.onrender.com/api/v1/health)
- **Source repository:** [github.com/hrakashchauhan/airwise-challenge6](https://github.com/hrakashchauhan/airwise-challenge6)

The guest preview can be explored without an account. Select an Indian location to inspect the latest source-attributed monitor readings and CAMS forecast, open Explore to filter real station markers, or submit a place name for geocoding. Provider availability is reported by the deployed service and can change with its live credentials and upstream coverage.

## Architecture
- **GitHub:** [Central source repository and CI](https://github.com/hrakashchauhan/airwise-challenge6) (`main` branch).
- **Render (Frontend & Backend):** Single Blueprint (`render.yaml`) hosting both `airwise-api` (Python FastAPI) and `airwise-web` (React/Vite static site).
- **Clerk + Supabase (`xvwmvolauhtfslylvfmc`):** Clerk is the primary sign-in path; Supabase PostgreSQL stores per-user history behind RLS. Apply the baseline, PostGIS/Clerk, and Clerk-persistence migrations before enabling production accounts.
- **Environmental sources:** CAMS model forecasts, CPCB/data.gov.in, and OpenAQ are separate adapters. NASA FIRMS is contextual satellite information only. None is relabelled as another source or as official CPCB AQI.
- **Fallback & Safety:** A bounded TTL cache may be served with a stale warning. If a CAMS forecast is unavailable but a nearby verified ground station responds, the daily summary is explicitly returned as a station `observation`, never relabelled as a forecast or area-wide/official AQI; the model time-series endpoint remains unavailable. When no verified response is usable, the API returns an unavailable error and the UI shows no environmental reading; it never substitutes demo data in development or production. Runtime AI explanations are disabled by default (`OPENAI_CHAT_ENABLED=false`) and never receive coordinates, profile data, or PII.

## Local Development

### Backend (PowerShell)

Copy the template first and populate only credentials you are authorized to use. `DATA_GOV_IN_API_KEY`, `OPENAQ_API_KEY`, and `NASA_FIRMS_MAP_KEY` stay server-side; never put them in `VITE_*` variables.

```bash
Copy-Item .env.example .env
py -3.12 -m venv backend/.venv
.\backend\.venv\Scripts\python -m pip install -r backend/requirements.txt
.\backend\.venv\Scripts\python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
.\backend\.venv\Scripts\python -m pytest backend/tests -c backend/pyproject.toml -q
```

The backend resolves the repository-level `.env` consistently whether it is started from the repository root or from `backend/`.

### Frontend
```bash
cd frontend
npm install
npm run typecheck
npm test
npm run build
npm run dev -- --host 0.0.0.0 --port 5173
```

Set `VITE_DATA_MODE=live` and `VITE_API_BASE_URL=http://localhost:8000/api/v1` for local browser-to-backend requests. If the API base URL is absent or a provider fails, the UI intentionally shows an unavailable state and general, non-environmental preparedness guidance.

## Verification

- `GET /api/v1/health` distinguishes process liveness, readiness, and sanitized dependency status without probing providers or exposing credentials. Readiness requires a fresh CAMS response for the daily summary/forecast path; a map-only provider response is not enough.
- `GET /api/v1/source-status` reports `loading`, `available`, `stale`, `disabled`, or `unavailable` source state; a configured provider remains `loading` until this process has verified a request. `demo` is test-only.
- The summary path queries CPCB and OpenAQ concurrently with a bounded wait, so a slow official-feed page does not block a verified station response. CPCB pagination has a bounded raw-record window and exposes a coverage limitation if it truncates.
- Explore shows separately attributed nearby station concentrations and optional NASA FIRMS satellite context; hotspots are never presented as AQI or proof of causation. Account-saved places require the authenticated backend and migration to be provisioned before they can persist across devices.
- Local Learning is a curated source library backed by the application evidence catalog; its review checkboxes persist only on the current browser.
- Production deployment and managed-service provisioning require explicit operator action in Render/Supabase/Clerk. See `coordination/USER_CONNECTION_GUIDE.md`.

## Deployment (Render Blueprint)
See `coordination/USER_CONNECTION_GUIDE.md` for step-by-step Render, Supabase migration/SMTP/RLS, and verification instructions.
