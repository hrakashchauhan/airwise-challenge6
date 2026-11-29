# AIRWISE Phase 1 — Frontend Engineering & Architecture Decisions

**Branch:** `agent/phase1-apple-frontend` (branched from `origin/main` `67cb714`)  
**Strict Constraint:** Backend (`backend/`), Supabase migrations (`supabase/`), API contract (`contracts/openapi.yaml`), and `render.yaml` remained strictly untouched (`0` lines modified). Unstaged root `.env.example` also remained untouched.

---

## 1. Key Architectural Decisions

### ADR-01: Modular Layered Architecture Over Monolithic `App.tsx`
- **Problem:** Baseline `src/ui/App.tsx` packed 1,685 lines of state, API calls, routing, and 6 screens in a single eager bundle (`509.62 kB`), triggering Vite chunk warnings and complicating testing.
- **Decision:** Split into clean layers:
  - `src/domain/`: Pure TypeScript business rules (`airQuality.ts`, `evidence.ts`, `i18n.ts`, `locations.ts`, `validation.ts`) with zero DOM side effects.
  - `src/supabase.ts` + `src/api.ts`: Abortable `fetch` transport with transient GET retry (`502/503/504`, never on `AbortError`) and Supabase Auth PKCE session refresh.
  - `src/app/`: Lightweight zero-dependency History API `router.tsx`, separated `ThemeContext`, `AuthContext`, `AirContext`, shared `AppShell`, and `ErrorBoundary`.
  - `src/components/`: Reusable accessible primitives (`ConfirmDialog` with Tab focus trap, `SegmentedControl`, `PasswordField`), `TimeSeriesChart` (`role="group"` SVG + Table mode), `IndiaAirshedMap` (non-overlapping 13-city SVG + Table mode), `EvidenceExplainerDrawer`, `AirDataComponents`.
  - `src/pages/`: Eager `TodayPage` for fast first paint; `React.lazy` routes for `ExploreMapPage`, `PlanPage`, `TrendsHistoryPage`, `SavedAlertsPage`, `SettingsPage`, `AuthPage`.
- **Measured Outcome:** Initial JS entry dropped from **`509.62 kB` single chunk** (`145.78 kB` gzip) to **`97.10 kB` main entry** (`31.76 kB` gzip) with isolated vendor chunks (`vendor-react`, `vendor-supabase`) and 6 small route chunks (`7.49–14.72 kB`), zero Vite chunk-size warnings.

### ADR-02: Zero-Dependency History API Router + Safe Return-To Validation
- **Problem:** `useState` tabs broke deep linking, browser Back/Forward, and post-login return flows.
- **Decision:** Implemented `src/app/router.tsx` mapping `/`, `/explore`, `/plan`, `/trends`, `/saved`, `/alerts`, `/settings`, `/auth/login`, `/auth/signup`, `/auth/forgot-password`, `/auth/reset-password`, and legacy paths cleanly via `history.pushState` / `popstate` (with `scrollTo` safety guard). `sanitizeInternalRedirect` strips external origins, protocol-relative (`//evil.com`), and `javascript:`/`data:` payloads, returning `/` fallback.

### ADR-03: Separating `ThemeContext`, `AuthContext`, and `AirContext` Without Double Hydration
- **Decision:** Separated theme/locale (`ThemeContext`), Supabase session + cloud sync (`AuthContext`), and environmental location/summary/forecast/plan state (`AirContext`).
- **Concurrency Fix:** Added `hydratedUserIdRef` / `hydratingUserIdRef` in `AuthContext.tsx` so rapid `SIGNED_IN` / `TOKEN_REFRESHED` events trigger only a single initial cloud sync per user ID, and added `planInputsRef` in `AirContext.tsx` so cloud preferences loaded after startup never suffer stale closure overwrites. Also synced theme/locale preference updates cleanly via `ThemeContext`.

### ADR-04: Repositioning Ask AIRWISE Into Secondary Evidence Disclosure
- **Decision:** Demoted Ask AIRWISE from primary sidebar chrome to a secondary `EvidenceExplainerDrawer` inside `TodayPage`, matching the fact that `OPENAI_CHAT_ENABLED` defaults to `false` and AIRWISE's core value is calm, deterministic, verifiable air clarity (`REQ-006`, `REQ-015`).

### ADR-05: Truthful Phase 2 Dependency Boundaries (`DEP-01`–`DEP-06`)
- Rather than simulating live station sensors, computing fake CPCB National AQI integers from CAMS ~45 km forecasts, mocking push/email alerts, or stubbing server account deletion:
  - Kept backend read-only and recorded every blocker in [PHASE_2_BACKEND_DEPENDENCIES.md](./PHASE_2_BACKEND_DEPENDENCIES.md).
  - Surfaced honest concentration readings (`μg/m³`), explicit AQI methodology status boxes, browser-only labels for Saved Places, explicit inactive status on `/alerts`, and local-clear/sign-out controls on `/settings`.

### ADR-06: Non-Overlapping Subcontinent Reference Map Labels
- **Decision:** During browser visual QA (`explore_desktop_1440x900_light.png`), neighboring geographic pairs (`Bengaluru`/`Chennai`, `Mumbai`/`Pune`, `Kochi`/`Thiruvananthapuram`) overlapped when rendered with identical SVG text offsets. Added explicit directional `CITY_LABEL_PLACEMENT` anchors (`start` / `end`) in `IndiaAirshedMap.tsx` so all 13 city markers remain crisp without collisions.
