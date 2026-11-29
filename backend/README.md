# AIRWISE Backend (Challenge 6)

Modular FastAPI backend implementing `contracts/openapi.yaml` (`1.0.0`).

## Setup & Run

```bash
python3 -m venv backend/.venv
backend/.venv/bin/pip install -r backend/requirements.txt
backend/.venv/bin/uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

## Test

```bash
backend/.venv/bin/pytest backend/tests -v
```

## Notes
- `AIRWISE_DATA_MODE=auto` enables the verified Open-Meteo CAMS Global coarse forecast (`~45 km`, `3-hourly` base runs), never labelled as a CPCB observation or official Indian AQI.
- On upstream failure or when `AIRWISE_DATA_MODE=demo`, responses fall back to stale cache or clearly labelled `DEMO — NOT LIVE DATA` fixtures.
- Runtime OpenAI explanations are disabled by default (`OPENAI_CHAT_ENABLED=false`) and never receive coordinates, profile data, or PII.
