# AIRWISE Backend (Challenge 6)

Modular FastAPI backend implementing `contracts/openapi.yaml` (`1.0.0`).

## Setup & Run (PowerShell from repository root)

```bash
py -3.12 -m venv backend/.venv
.\backend\.venv\Scripts\python -m pip install -r backend/requirements.txt
.\backend\.venv\Scripts\python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

## Test

```bash
.\backend\.venv\Scripts\python -m pytest backend/tests -c backend/pyproject.toml -q
```

## Notes
- `AIRWISE_DATA_MODE=live` enables live adapters when their individual flags and required credentials are configured. CAMS remains a coarse model forecast (`~45 km`, `3-hourly` base runs), never a CPCB observation or official Indian AQI.
- On upstream failure, responses use a verified stale cache when available or return an explicit `503 SOURCE_UNAVAILABLE`; development and production do not fall back to synthetic readings. If CAMS is unavailable while a nearby verified station responds, `/api/v1/air/summary` returns a clearly labelled `observation` record instead of a forecast; `/api/v1/air/forecast` still returns `503`. Fixtures are isolated to `APP_ENV=test`.
- CPCB and OpenAQ station lookups run concurrently behind a bounded wait. CPCB pagination is bounded as well; a raw-record cap is exposed as a coverage limitation rather than silently claiming complete coverage.
- `/api/v1/health` reports liveness separately from readiness and sanitized dependency state. It does not issue provider network probes; readiness requires a fresh CAMS response for the summary/forecast path, not only a successful map provider.
- Runtime OpenAI explanations are disabled by default (`OPENAI_CHAT_ENABLED=false`) and never receive coordinates, profile data, or PII.
