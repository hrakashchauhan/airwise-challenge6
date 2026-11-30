# AIRWISE v7 Execution Status

## Forecast-aware planning and place-search fit — 2026-11-30

- `/api/v1/plan` now accepts a validated latitude/longitude pair and retrieves the next 24 hours of forecast from the backend CAMS adapter. Deterministic planning compares supported pollutant bands, includes the peak time and source in precautions, and limits particulate masks/HEPA and indoor window advice to particulate-specific signals. Stale, partial, suspect, demo, and unavailable forecasts are identified and cannot justify paid gear; ambient CO stays unclassified for planning.
- Today and Daily Plan explain when guidance uses the regional CAMS model and keep it distinct from official CPCB AQI and station observations. Current readings remain primary when they indicate the higher supported band.
- Explore place search now gives the text field the full card width and puts the search action below it; Chrome's duplicate native clear icon is hidden so it does not overlap the app's clear control.
- **Local verification:** backend `88 passed` (one existing Starlette/httpx deprecation warning); frontend `51 passed` using the CI single-worker command; TypeScript typecheck and production build passed. The build retains a non-blocking large map-chunk warning. These changes await GitHub CI and Render's existing `checksPass` auto-deploy.

## Recovery mission continuation — 2026-11-30

- **Live core path:** `/api/v1/health` returned HTTP 200 with `status=ok` and `readiness=ready`. Guest mode remains available. Supabase and JWT settings are present; database access and a signed-in auth flow are only verified on protected requests, and this live check did not use test accounts. The deployed frontend bundle contains the Supabase public configuration but not `VITE_CLERK_PUBLISHABLE_KEY`; Supabase Auth fallback is available, while Clerk primary sign-in needs that value in the static-site environment and a rebuild.
- **Google login diagnosis:** production Supabase `/auth/v1/settings` returns `external.email=true` and `external.google=false`. The live Google OAuth request returns `Unsupported provider: provider is not enabled`; frontend code targets Supabase Google OAuth and `/auth/callback`. The remaining fix is to create/configure the Google OAuth web client and enable Google in Supabase Authentication > Sign In / Providers, then allowlist the AIRWISE callback. No Google OAuth credentials are present in the repo's frontend environment, and no Render or source-code change can enable a disabled Supabase Auth provider.
- **Live sources:** OpenAQ v3 and CAMS forecast returned data. NASA FIRMS authenticated and returned a valid empty result for the tested area. CPCB/data.gov.in reports `network_error`, not credential rejection; a one-row local API request also timed out after 25 seconds, so authentication remains unverified. Open-Meteo weather returned HTTP 429. Nominatim search and reverse-geocode requests both succeeded after deployment. IMD has no active approved adapter. OpenAI is disabled while deterministic explanations remain active. The final source-status check reported 4 operational, 2 unavailable/degraded, and 2 disabled.
- **Fixes in this continuation:** the source-health coverage heading and metric labels now have explicit spacing/layout; CPCB transient connection errors use the configured bounded retries and duplicate identical catalogue reads share one request; duplicate identical weather requests share one in-flight fetch; local geocoder defaults now match the valid deployed AIRWISE identity. Provider errors remain visible as unavailable/rate-limited and are not relabelled as operational.
- **Verification:** backend suite `84 passed` (one existing Starlette/httpx deprecation warning); frontend suite `51 passed`; TypeScript production build passed. The Vite build still warns that the lazy map chunk exceeds 500 kB; it is non-blocking and does not prevent serving the app.
- **Release:** commit `ac7ec97` passed GitHub CI and both Render services deployed it. The Blueprint already declares `VITE_CLERK_PUBLISHABLE_KEY` as manually supplied, but the deployed static bundle still contains no Clerk key; set it in `airwise-web → Environment` and rebuild if Clerk primary sign-in is required. The provider-side CPCB network error and Open-Meteo 429 cannot be cleared by a code change alone.

## Recovery integration - 2026-11-30

- **Blueprint correction:** `render.yaml` now enables the primary no-key CAMS forecast adapter (`AIRWISE_ENABLE_CAMS_FORECAST=true`) and pins both services to `autoDeployTrigger: checksPass`. Optional Open-Meteo weather, IMD, OpenAI, and other credentialed/context-only adapters remain opt-in; this avoids presenting unavailable services as active.

- Integrated backend configuration, provider-adapter, and geospatial recovery work on `main`.
- Added safe aliases for the supplied `ENVIRONMENT` / `CORS_ALLOWED_ORIGINS` names, validated official Open-Meteo endpoints, wired the supplied FIRMS source setting, fixed OpenAQ v3 longitude/latitude ordering, bounded provider payloads, preserved coarse coordinate privacy, and removed invalid `0,0` station markers.
- The frontend now preserves a sanitized backend `503 SOURCE_UNAVAILABLE` reason instead of presenting every provider/configuration failure as a cold-start message.
- Verification: backend `70 passed`; focused geospatial/provider suites `14 passed` and `10 passed`; frontend `46 passed`, typecheck passed, and production build passed. Pack validation passed with Python 3.13. One existing Starlette/httpx deprecation warning remains.
- Local live evidence: OpenAQ key authentication/schema verified but no stations in the tested coarse Patna/Delhi areas; NASA FIRMS authentication/schema verified with zero detections in the tested Patna day; CPCB/data.gov.in timed out at 8s and 18s, so its authentication is unverified. CAMS/weather/IMD/OpenAI remain intentionally off in the local env.
- The first post-push production check observed the old Render process; after Blueprint sync, the current production check is healthy: `/api/v1/health` is `200` with `readiness=ready`, `/air/summary` and `/air/forecast` return `200` with `record_type=forecast` and `provider=open_meteo_cams`, `/plan` and deterministic `/assistant/message` return `200`, and `/source-status` reports CAMS `available`. The API is now operational for the guest/core path.
- Optional adapters remain intentionally disabled until their own credentials/terms are provisioned: CPCB, OpenAQ, NASA FIRMS, IMD, weather context, and OpenAI. Persistent database storage is still `not_configured`; guest operation remains available.

## Recovery verification — 2026-11-30

- **Working branch:** `main`; clean and synchronized with `origin/main` at commit `8aef3c6`. GitHub Actions `AIRWISE CI` passed for that revision.
- **Completed locally:** no-demo error handling across the browser and API, truthful provider lifecycle status (`loading`, `available`, `stale`, `unavailable`), liveness/readiness health output, map cluster rendering with bounded integer queries, a new Local Learning curated evidence library, and account-saved-place UI boundaries that distinguish browser pins from conditional cloud storage.
- **Configuration template:** `.env.example` now documents the canonical `DATA_GOV_IN_*` names and the older `CPCB_OGD_*` compatibility aliases. It contains no runtime secrets.
- **Latest local verification:** backend suite: 70 passed (one Starlette/httpx deprecation warning); frontend: 46 tests passed, typecheck passed, and production build passed. The build retains a non-blocking Vite warning for the large lazy map chunk (about 1.1 MB minified / 312 kB gzip).
- **Direct provider-path check:** OpenAQ and NASA FIRMS authentication/schema were verified with the supplied local credentials; tested coarse Patna/Delhi coverage was empty and the Patna FIRMS sample had zero detections. CPCB/data.gov.in timed out at 8s and 18s, so its authentication remains unverified. No source was relabelled or replaced with synthetic data.
- **External state:** code and the corrected Blueprint were pushed, but no Render deploy, Supabase migration, or Clerk/Render dashboard setting can be performed from this workspace because no connected Render account/deploy hook is available. `render.yaml` is now ready for a sync; the currently running service is still stale.
- **Provider evidence:** source availability is process-local and only becomes `available` after a verified request. A provider configured in a new process begins as `loading`; a failure is shown as `unavailable` or a clearly labelled stale-cache result.

## Implemented platform surface (code inventory, not external deployment proof)
1. **Configuration & No-Demo Production Policy** ([config.py](backend/app/config.py), [render.yaml](render.yaml))
   - Defaults to `AIRWISE_DATA_MODE="live"` and `AIRWISE_DEMO_FALLBACK_ON_ERROR=False`.
   - `is_demo_allowed()` strictly restricted to `APP_ENV="test"` and omitted from `/api/v1/source-status` in non-test environments.
   - Added typed v7 credential & provider settings (`DATA_GOV_IN_*`, `OPENAQ_API_KEY`, `NASA_FIRMS_MAP_KEY`, `CLERK_*`, `MAP_TILE_*`, `GEOCODER_*`) wrapped in `SecretStr`.
2. **India CPCB 2014 NAQI Engine** ([india_aqi.py](backend/app/services/india_aqi.py))
   - Exact piecewise linear sub-indices across `pm2_5`, `pm10`, `no2`, `o3`, `co` (`mg/m³`), `so2`, `nh3`, `pb`.
   - Strict gate enforcing `>= 3` pollutants, `PM2.5` or `PM10` inclusion, `>= 16h` (`8h` for `CO`/`O3`) completeness, and `source_kind == "ground_observation"`.
3. **Environmental & Spatial Providers** (`backend/app/adapters/`)
   - [data_gov_cpcb.py](backend/app/adapters/data_gov_cpcb.py): Official `api.data.gov.in` OGD CPCB station grouping, IST-to-UTC conversion, bounded pagination before bbox filtering, explicit raw-window truncation disclosure, statistical anomaly flagging, circuit breaker & bounded TTL cache.
   - [openaq_v3.py](backend/app/adapters/openaq_v3.py): Separate OpenAQ v3 adapter preserving monitor/sensor/unit/provider provenance, `GlobalRateBudget(55, 60.0)`, and `429 Retry-After` handling.
   - [open_meteo_weather.py](backend/app/adapters/open_meteo_weather.py): Separated `weather_context` dispersal adapter with explicit non-commercial terms guard.
   - [nasa_firms.py](backend/app/adapters/nasa_firms.py): Optional NASA FIRMS VIIRS NRT hotspot CSV parser labeled `satellite_detection` with non-causality warning.
   - [places_geocoder.py](backend/app/adapters/places_geocoder.py): Nominatim `1 req/s` (`GlobalRateBudget(1, 1.1)`) & `local_index` switchable geocoder with permanent OSM/ODbL attribution.
   - [provider_registry.py](backend/app/adapters/provider_registry.py): Unified provider health status builder.
4. **Geospatial, Multi-Source Orchestration & Grounded AI** ([air_service.py](backend/app/services/air_service.py), [geospatial_service.py](backend/app/services/geospatial_service.py), [assistant_service.py](backend/app/services/assistant_service.py), [v1.py](backend/app/routers/v1.py))
   - Added `/api/v1/map/config`, `/api/v1/map/stations` (grid clustering for `zoom < 8` & `> 12` stations), `/api/v1/map/context`, `/api/v1/air-quality/current`, `/api/v1/stations/{station_id}`, `/api/v1/stations/{station_id}/observations`, `/api/v1/forecasts/air-quality`, `/api/v1/context/weather`, `/api/v1/context/fires`, `/api/v1/coverage`, `/api/v1/places/search`, `/api/v1/places/reverse`, `/api/v1/assistant/explain`.
   - CPCB and OpenAQ ground-station lookups run concurrently under a shared bound. When CAMS cannot serve a daily summary, the first verified ground reading can be returned only as a station `observation`, with distance, freshness, and source limitations; it is never converted into a model forecast or official AQI.
   - Upgraded OpenAI Responses output validation to reject ungrounded numeric concentration claims not matching retrieved pollutants or verified evidence thresholds.
5. **Clerk Primary Auth, Svix Webhooks, Saved Places & Account Deletion** ([auth.py](backend/app/security/auth.py), [webhooks.py](backend/app/routers/webhooks.py), [me.py](backend/app/routers/me.py), [supabase_store.py](backend/app/services/supabase_store.py))
   - Dual-issuer RS256/ES256 JWKS verification supporting Clerk (`sub` as `TEXT`, optional `azp` allowlist) alongside legacy Supabase JWT compatibility.
   - `POST /api/v1/webhooks/clerk` verifying Svix `v1,<b64>` HMAC-SHA256 + `+/-300s` replay guard and idempotent event handling.
   - `GET`/`POST`/`DELETE /api/v1/me/saved-places` and `DELETE /api/v1/me`.
   - Browser pins remain local. Signed-in account places are requested separately, clear before a user change can expose a prior list, and remain conditional on the provisioned authenticated database/RLS path.
6. **OpenAPI Contract & Staged PostGIS/Clerk-RLS Migration** ([openapi.yaml](contracts/openapi.yaml), [20261130000001_v7_clerk_postgis_multi_source.sql](supabase/migrations/20261130000001_v7_clerk_postgis_multi_source.sql), [20261130000001_v7_clerk_postgis_multi_source.rollback.sql](supabase/rollbacks/20261130000001_v7_clerk_postgis_multi_source.rollback.sql))
   - Synchronized OpenAPI spec (38 paths / 48 operations).
   - Staged PostGIS + GiST + `(select auth.jwt() ->> 'sub')` TEXT RLS policies and paired rollback script.

## External Provisioning Required for Production Cutover (Non-Code Owner Actions)
1. Provision Clerk Issuer URL, JWKS URL, Secret Key, and Svix Webhook Signing Secret, and configure Clerk third-party JWT trust inside Supabase Auth.
2. Review and apply `supabase/migrations/20261130000001_v7_clerk_postgis_multi_source.sql` via Supabase SQL Editor or linked CLI.
3. Supply registered `DATA_GOV_IN_API_KEY` + resource ID, `OPENAQ_API_KEY`, optional `NASA_FIRMS_MAP_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, and OpenAI key in Render Dashboard.
