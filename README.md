# AIRWISE — India-First Urban Air Quality Decision Assistant

AIRWISE helps residents, students/commuters, outdoor workers, caregivers, household cooks, and older adults translate ambient air-quality context into practical, affordable daily actions while clearly distinguishing modelled forecasts from ground-station observations and demo fixtures.

## Architecture
- **Frontend:** React + TypeScript + Vite (`frontend/`) with optional `@supabase/supabase-js` PKCE auth & RLS cloud history.
- **Backend:** Python FastAPI + Pydantic modular monolith (`backend/`) implementing `contracts/openapi.yaml` (`1.0.0`).
- **Live Data Source:** Open-Meteo Air Quality API (`CAMS Global`, ~45 km grid, 3-hourly base runs). Never labelled as a CPCB station observation or official Indian CPCB AQI.
- **Fallback & Safety:** Bounded TTL cache -> stale-cache warning -> clearly labelled `DEMO — NOT LIVE DATA` fixture. Runtime AI explanations are disabled by default (`OPENAI_CHAT_ENABLED=false`) and never receive coordinates, profile data, or PII.

## Local Development

### Backend
```bash
python3 -m venv backend/.venv
backend/.venv/bin/pip install -r backend/requirements.txt
backend/.venv/bin/uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
backend/.venv/bin/pytest backend/tests -c backend/pyproject.toml -v
```

### Frontend
```bash
cd frontend
npm install
npm run typecheck
npm test
npm run build
npm run dev
```

## Deployment
- **Backend (Render):** Blueprint in `render.yaml` (`pip install -r backend/requirements.txt`, `uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port $PORT`, health check `/api/v1/health`).
- **Frontend (Cloudflare Pages):** Root directory `frontend`, build command `npm run build`, output directory `dist`. Set `VITE_API_BASE_URL` to your deployed backend URL and add the Cloudflare origin to `CORS_ORIGINS` on Render.
