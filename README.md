# AIRWISE — India-First Urban Air Quality Decision Assistant

AIRWISE helps residents, students/commuters, outdoor workers, caregivers, household cooks, and older adults translate ambient air-quality context into practical, affordable daily actions while clearly distinguishing modelled forecasts from ground-station observations and demo fixtures.

## Architecture
- **GitHub:** Central private source repository & CI (`main` branch).
- **Render (Frontend & Backend):** Single Blueprint (`render.yaml`) hosting both `airwise-api` (Python FastAPI) and `airwise-web` (React/Vite static site).
- **Supabase (`xvwmvolauhtfslylvfmc`):** Authentication (PKCE), PostgreSQL, and RLS-protected persistent user history (`supabase/migrations/20261129000001_identity_history_schema.sql`).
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
npm run dev -- --host 0.0.0.0 --port 5173
```

## Deployment (Render Blueprint)
See `coordination/USER_CONNECTION_GUIDE.md` for step-by-step Render, Supabase migration/SMTP/RLS, and verification instructions.
